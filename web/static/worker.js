// SPDX-License-Identifier: BSD-3-Clause
// Copyright (c) 2026, The Pioneer Robotics Developers
// The browser page's worker: loads Pyodide and cad2ascope once, then runs checks with cad2ascope.web.
// A module worker, because Pyodide 314 no longer runs in classic workers (docs/design-history/web-preview-plan.md, "Test page").
//
// The page sends {id, cmd, ...} and gets back {id, type: "stage", text} while it works, then {id, type: "done", ...}
// or {id, type: "error", message, fatal, download}. After a fatal error (out of memory, a crash inside Python, or a
// failed start) the page throws this worker away and starts a new one for the next check. With download, this worker
// could not start, so trying again may be all it takes.

const NO_DOWNLOAD =
  "Could not download everything this page needs. Check the network, then try again. If it keeps happening, use a current Chrome, Edge, Firefox or Safari.";
let py = null;
let loading = null;
let stageTo = () => {}; // loading steps go to whichever request is waiting, not only the one that started it

async function bytes(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`Could not download ${url} (HTTP ${r.status}).`);
  return new Uint8Array(await r.arrayBuffer());
}

// When Pyodide's main file fails to download, loadPyodide only writes a warning and never answers. That file goes
// through WebAssembly.instantiateStreaming, so a failure there ends the wait.
function startPyodide(loadPyodide, options) {
  const real = WebAssembly.instantiateStreaming;
  return new Promise((resolve, reject) => {
    WebAssembly.instantiateStreaming = (...args) => {
      const started = real.apply(WebAssembly, args);
      started.catch(reject);
      return started;
    };
    loadPyodide(options).then(resolve, reject);
  }).finally(() => (WebAssembly.instantiateStreaming = real));
}

async function load(site, stage) {
  const info = await (await fetch(site + "site-info.json", { cache: "no-cache" })).json();
  // jsDelivr first, then this site's own copy, in case a school filter blocks jsDelivr.
  let loadPyodide = null;
  let indexURL = "";
  for (const url of [info.pyodide_cdn, site + "pyodide/"]) {
    try {
      stage(url.startsWith(site) ? "Loading Python from this site" : "Loading Python");
      ({ loadPyodide } = await import(url + "pyodide.mjs"));
      indexURL = url;
      break;
    } catch (e) {
      /* try the next copy */
    }
  }
  if (!loadPyodide) throw new Error("Python could not be downloaded.");
  const p = await startPyodide(loadPyodide, { indexURL });
  stage("Loading numpy, scipy and the other libraries");
  // Pyodide goes on without a package that fails to download, and only says so here.
  const failed = [];
  await p.loadPackage(info.pyodide_packages, { messageCallback: () => {}, errorCallback: (text) => failed.push(text) });
  if (failed.length) throw new Error(failed.join("\n"));
  stage("Installing cad2ascope");
  const micropip = p.pyimport("micropip");
  await micropip.install([site + info.wheels.trimesh, site + info.wheels.fast_simplification]);
  micropip.destroy();
  // cad2ascope's wheel says Python 3.12 (what the workflow pins); Pyodide is newer, so unpack the wheel onto
  // sys.path instead of letting micropip refuse it. The code runs unchanged.
  p.unpackArchive(await bytes(site + info.wheels.cad2ascope), "zip", { extractDir: "/lib/cad2ascope" });
  p.runPython("import sys; sys.path.insert(0, '/lib/cad2ascope'); import cad2ascope.web");
  p.FS.mkdirTree("/work/in");
  return p;
}

function readFile(web, rel) {
  const proxy = web.read(rel);
  const data = proxy.toJs();
  proxy.destroy();
  return data;
}

function call(fn, ...args) {
  // cad2ascope.web returns JSON text; turn {"error": …} into a thrown Error the page can show.
  const out = JSON.parse(fn(...args));
  if (out.error) {
    const err = new Error(out.error);
    err.fatal = !!out.fatal;
    throw err;
  }
  return out;
}

onmessage = async (e) => {
  const msg = e.data;
  const stage = (text) => postMessage({ id: msg.id, type: "stage", text });
  stageTo = stage;
  try {
    if (!py) {
      loading = loading || load(msg.site, (text) => stageTo(text));
      py = await loading;
    }
    const web = py.pyimport("cad2ascope.web");
    if (msg.cmd === "load") {
      postMessage({ id: msg.id, type: "done", version: py.runPython("import cad2ascope; cad2ascope.__version__") });
    } else if (msg.cmd === "check") {
      for (const f of py.FS.readdir("/work/in")) if (f !== "." && f !== "..") py.FS.unlink("/work/in/" + f);
      const zipPath = "/work/in/" + msg.zipName;
      py.FS.writeFile(zipPath, new Uint8Array(msg.zip));
      msg.zip = null;
      stage("Reading the export");
      let manifestPath = "";
      if (msg.previousManifest) {
        manifestPath = "/work/in/previous-manifest.json";
        py.FS.writeFile(manifestPath, new Uint8Array(msg.previousManifest));
      }
      let job;
      try {
        job = call(web.check, zipPath, msg.mode, msg.configText || "", msg.robotName || "", manifestPath, stage, msg.links || "", msg.wpilib || 0, !!msg.fullQuality);
      } finally {
        try { py.FS.unlink(zipPath); } catch (_) { /* already gone */ }
      }
      const files = {};
      for (const rel of [...job.previews.map((p) => p.file), job.sweep_log, job.config_file, job.picture].filter(Boolean)) {
        files[rel] = readFile(web, rel);
      }
      postMessage({ id: msg.id, type: "done", job, files });
    } else if (msg.cmd === "mechanisms") {
      py.FS.mkdirTree("/work/list");
      const zipPath = "/work/list/" + msg.zipName;
      py.FS.writeFile(zipPath, new Uint8Array(msg.zip));
      msg.zip = null;
      let found;
      try {
        found = call(web.mechanisms, zipPath);
      } finally {
        py.FS.unlink(zipPath);
      }
      postMessage({ id: msg.id, type: "done", found });
    } else if (msg.cmd === "sweep") {
      const res = call(web.sweep_log, msg.x, msg.y, msg.heading);
      res.data = readFile(web, msg.rel);
      postMessage({ id: msg.id, type: "done", ...res });
    } else if (msg.cmd === "numbers") {
      // Leave the argument out for "no weight typed", because Python does not see JavaScript's null as None.
      const numbers = msg.robotMass === null ? call(web.numbers) : call(web.numbers, msg.robotMass);
      postMessage({ id: msg.id, type: "done", numbers });
    } else if (msg.cmd === "reach") {
      postMessage({ id: msg.id, type: "done", reach: call(web.reach, msg.options) });
    } else if (msg.cmd === "reach-picture") {
      postMessage({ id: msg.id, type: "done", picture: call(web.reach_picture, msg.signals).picture });
    } else if (msg.cmd === "crash-start") {
      postMessage({ id: msg.id, type: "done", report: call(web.crash_start) });
    } else if (msg.cmd === "crash-advance") {
      postMessage({ id: msg.id, type: "done", report: call(web.crash_advance) });
    } else if (msg.cmd === "crash-picture") {
      postMessage({ id: msg.id, type: "done", picture: call(web.crash_picture, msg.signal).picture });
    } else if (msg.cmd === "download") {
      const pair = web.download();
      const [name, data] = pair.toJs();
      pair.destroy();
      postMessage({ id: msg.id, type: "done", name, data }, [data.buffer]);
    } else if (msg.cmd === "robot-folder") {
      postMessage({ id: msg.id, type: "done", folder: web.robot_folder(msg.configText) });
    } else {
      throw new Error(`Unknown command ${msg.cmd}`);
    }
    web.destroy();
  } catch (err) {
    const text = String((err && err.message) || err);
    // A WebAssembly out-of-memory error ends Pyodide; nothing more can run in this worker.
    // While it starts, Pyodide also says "Aborted(" when a file of its own fails to download.
    const oom = /out of memory|Aborted\(OOM|memory access out of bounds|RangeError/i.test(text) || (!!py && text.includes("Aborted("));
    const download = !py && !oom;
    if (download) console.error(err); // the page shows no details
    postMessage({
      id: msg.id,
      type: "error",
      download,
      message: oom ? "The browser ran out of memory building this export. Export again with Coarse chosen in Onshape's export dialog, close other tabs and try again, or build it on a laptop with cad2ascope app." : download ? NO_DOWNLOAD : text,
      fatal: oom || !!(err && err.fatal) || !py,
    });
    if (!py) loading = null;
  }
};
