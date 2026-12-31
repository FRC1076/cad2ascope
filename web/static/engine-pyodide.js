// SPDX-License-Identifier: BSD-3-Clause
// Copyright (c) 2026, The Pioneer Robotics Developers
// Engine for the browser page: does the work in Pyodide, in a Web Worker (worker.js), on the student's computer.
// It has the same interface as engine-local.js, so the page (app.js) is the same one `cad2ascope app` serves.
// Nothing is uploaded: the export is read in the browser and the results stay there until downloaded.
(function () {
  "use strict";
  const site = new URL(".", location.href).href;
  let worker = null;
  let nextId = 1;
  const waiting = new Map(); // id -> {resolve, reject, onStage}
  let siteInfo = null;
  let blobs = []; // object URLs of the last check, freed when the next one starts
  let spare = null; // the last check's download, kept while a crash check runs in case that uses up the memory

  function startWorker() {
    worker = new Worker(site + "static/worker.js", { type: "module" });
    worker.onmessage = (e) => {
      const msg = e.data;
      const w = waiting.get(msg.id);
      if (!w) return;
      if (msg.type === "stage") { w.onStage && w.onStage(msg.text); return; }
      waiting.delete(msg.id);
      if (msg.type === "done") w.resolve(msg);
      else {
        const err = Object.assign(new Error(msg.message), { fatal: !!msg.fatal, download: !!msg.download });
        w.reject(err);
        // After out-of-memory or a crash, Python can't be trusted: the next check starts a fresh worker.
        if (msg.fatal) stopWorker(err);
      }
    };
    worker.onerror = (e) => {
      // Without a message, the worker's own file did not load.
      const text = e.message ? `The page's worker stopped (${e.message}). Reload the page and try again.` : "Could not download the page's worker. Check the network, then try again. If it keeps happening, use a current Chrome, Edge, Firefox or Safari.";
      stopWorker(Object.assign(new Error(text), { download: !e.message }));
    };
  }

  // Whatever still waits for this worker would never get an answer, so it fails too.
  function stopWorker(err) {
    if (worker) worker.terminate();
    worker = null;
    waiting.forEach((w) => w.reject(err));
    waiting.clear();
  }

  function send(cmd, data = {}, onStage = null, transfer = []) {
    if (!worker) startWorker();
    const id = nextId++;
    return new Promise((resolve, reject) => {
      waiting.set(id, { resolve, reject, onStage });
      worker.postMessage(Object.assign({ id, cmd, site }, data), transfer);
    });
  }

  async function getJson(url, what) {
    let r;
    try { r = await fetch(url, { cache: "no-cache" }); } catch (e) { throw new Error(`${what} could not be downloaded. Check the network.`); }
    if (!r.ok) throw new Error(`${what} could not be downloaded (HTTP ${r.status}).`);
    return r.json();
  }

  async function loadSiteInfo() {
    if (!siteInfo) siteInfo = await getJson(site + "site-info.json", "The page's settings");
    return siteInfo;
  }

  // Each robot in robots.json: {name, repo: "owner/name", branch, config: "cad/advantagescope.yaml"}.
  async function robotConfig(robot) {
    const base = `https://raw.githubusercontent.com/${robot.repo}/${robot.branch || "main"}/`;
    let r;
    try { r = await fetch(base + (robot.config || "cad/advantagescope.yaml"), { cache: "no-cache" }); } catch (e) {
      throw new Error(`${robot.name}'s config could not be downloaded from GitHub. Check the network, or upload the config file instead.`);
    }
    if (!r.ok) throw new Error(`${robot.name}'s config was not found in ${robot.repo} (HTTP ${r.status}). Upload the config file instead.`);
    const configText = await r.text();
    // The committed manifest.json, if there is one, so the report says what moved since the last merged model.
    let previousManifest = null;
    const { folder } = await send("robot-folder", { configText });
    if (folder) {
      try {
        const m = await fetch(`${base}assets/advantagescope/${folder}/manifest.json`, { cache: "no-cache" });
        if (m.ok) previousManifest = await m.arrayBuffer();
      } catch (e) { /* no comparison then */ }
    }
    return { configText, previousManifest };
  }

  // A crash check that stops Python takes the model with it, but not its files or the spare download.
  async function crash(cmd, data) {
    try {
      return await send(cmd, data);
    } catch (e) {
      if (!e.fatal) throw e;
      throw new Error("The browser stopped the crash check, probably because it used up its memory. You can still download your model. To change its settings or check again, build it again, or use cad2ascope app on a laptop.");
    }
  }

  function freeBlobs() {
    blobs.forEach((u) => URL.revokeObjectURL(u));
    blobs = [];
  }

  function blobUrl(data, type) {
    const u = URL.createObjectURL(new Blob([data], { type }));
    blobs.push(u);
    return u;
  }

  const safeName = (file) => file.name.replace(/[^A-Za-z0-9 ._()\-]/g, "_") || "export.zip";
  const typeOf = (rel) => (rel.endsWith(".png") ? "image/png" : rel.endsWith(".yaml") ? "text/yaml" : "application/octet-stream");

  window.cad2ascopeEngine = {
    name: "pyodide",

    async info() {
      const s = await loadSiteInfo();
      let robots = [];
      try { robots = await getJson(site + "robots.json", "The robot list"); } catch (e) { /* no list */ }
      // Start loading Python now, so it's ready by the time the student has picked the files.
      send("load").catch(() => {});
      return {
        version: s.cad2ascope,
        repo_config: null,
        capabilities: { open_folder: false, drive: false, download: true },
        robots,
        sample: !!s.sample,
        time_hint: "A big robot can take a few minutes in the browser.",
        footer: `Built from commit ${s.commit}. The model is for viewing only; the robot code uses the model from the robot repo's workflow.`,
      };
    },

    async sample() {
      const s = await loadSiteInfo();
      const [zip, config] = await Promise.all([
        fetch(site + s.sample.zip).then((r) => r.blob()),
        fetch(site + s.sample.config).then((r) => r.text()),
      ]);
      return { file: new File([zip], s.sample.zip.split("/").pop(), { type: "application/zip" }), configText: config, configName: s.sample.name };
    },

    async mechanisms(zipFile) {
      const zip = await zipFile.arrayBuffer();
      return (await send("mechanisms", { zip, zipName: safeName(zipFile) }, null, [zip])).found;
    },

    async check(zipFile, configMode, configText, onStage, options = {}) {
      const t0 = performance.now();
      const stage = (text) => onStage(text, (performance.now() - t0) / 1000);
      freeBlobs();
      spare = null;
      let mode = configMode;
      let previousManifest = null;
      if (configMode === "list") {
        if (!options.robot) throw new Error("Choose the robot from the list.");
        stage(`Getting ${options.robot.name}'s config from GitHub`);
        ({ configText, previousManifest } = await robotConfig(options.robot));
        mode = "text";
      }
      stage("Reading the export file");
      const zip = await zipFile.arrayBuffer();
      const transfer = [zip];
      if (previousManifest) transfer.push(previousManifest);
      const res = await send("check", {
        zip, zipName: safeName(zipFile),
        mode, configText, robotName: options.robotName || "", previousManifest,
        links: options.links ? JSON.stringify(options.links) : "", wpilib: options.wpilib || 0, fullQuality: !!options.fullQuality,
      }, stage, transfer);
      const job = res.job;
      const urls = {};
      for (const [rel, data] of Object.entries(res.files)) urls[rel] = blobUrl(data, typeOf(rel));
      job.id = String(Date.now());
      job.seconds = (performance.now() - t0) / 1000;
      job.assets = ""; // no folder on disk: the page offers the download instead
      job.url = (rel) => urls[rel] || "";
      job._urls = urls;
      return job;
    },

    async sweepLog(job, x, y, heading) {
      const res = await send("sweep", { x, y, heading, rel: job.sweep_log });
      const old = job._urls[job.sweep_log];
      job._urls[job.sweep_log] = blobUrl(res.data, "application/octet-stream");
      if (old) URL.revokeObjectURL(old);
      if (spare) spare = await send("download");
      return { position: res.position, warnings: res.warnings, notes: res.notes };
    },

    async numbers(job, robotMass) {
      return (await send("numbers", { robotMass })).numbers;
    },

    async reach(job, options) {
      return (await send("reach", { options: JSON.stringify(options) })).reach;
    },

    async reachPicture(job, signals) {
      return (await send("reach-picture", { signals: JSON.stringify(signals) })).picture;
    },

    // The crash check does about a second of work for each call, so the page can show what it has found, and stop.
    async crashStart() {
      spare = spare || (await send("download"));
      return (await crash("crash-start")).report;
    },
    crashAdvance: async () => (await crash("crash-advance")).report,
    crashPicture: async (job, signal) => (await crash("crash-picture", { signal })).picture,

    async download() {
      const res = worker || !spare ? await send("download") : spare;
      const u = URL.createObjectURL(new Blob([res.data], { type: "application/zip" }));
      const a = document.createElement("a");
      a.href = u;
      a.download = res.name;
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(u), 60000);
      return res.name;
    },
  };
})();
