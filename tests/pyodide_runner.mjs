// SPDX-License-Identifier: BSD-3-Clause
// Copyright (c) 2026, The Pioneer Robotics Developers
// Runs cad2ascope.web under Pyodide in Node, the way the browser page's worker does (web/static/worker.js), using
// the files of a built site (scripts/build-web.py). tests/test_web_pyodide.py starts it and compares the results
// with the same calls in native Python.
//
// Usage: node tests/pyodide_runner.mjs <site folder> <jobs.json> [raster_reference.py]
// jobs.json: [{"zip": path, "mode": ..., "config_text": ..., "robot_name": ...}, ...]
// With tests/raster_reference.py, also draws its hard triangles the old and the new way here.
// Prints one JSON object: {"python": version, "int_bytes": 4, "raster_differences": [...], "results": [{"job": {...} | "error": ..., "files": {rel: sha256}}]}

import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [site, jobsPath, rasterPath] = process.argv.slice(2).map((p) => resolve(p));
const info = JSON.parse(readFileSync(`${site}/site-info.json`, "utf8"));
const { loadPyodide } = await import(pathToFileURL(`${site}/pyodide/pyodide.mjs`).href);
const py = await loadPyodide({ indexURL: `${site}/pyodide/` });
await py.loadPackage(info.pyodide_packages, { messageCallback: () => {} });

// micropip installs from Pyodide's own file system in Node.
py.FS.mkdirTree("/wheels");
const local = [];
for (const key of ["trimesh", "fast_simplification"]) {
  const name = info.wheels[key].split("/").pop();
  py.FS.writeFile(`/wheels/${name}`, new Uint8Array(readFileSync(`${site}/${info.wheels[key]}`)));
  local.push(`emfs:/wheels/${name}`);
}
const micropip = py.pyimport("micropip");
await micropip.install(local);
py.unpackArchive(new Uint8Array(readFileSync(`${site}/${info.wheels.cad2ascope}`)), "zip", { extractDir: "/lib/cad2ascope" });
py.runPython("import sys; sys.path.insert(0, '/lib/cad2ascope'); import cad2ascope.web");
const web = py.pyimport("cad2ascope.web");
py.FS.mkdirTree("/work/in");

const REACH = { length: 0.5, width: 0.4, max_reach: 0.3048 };
const results = [];
for (const job of JSON.parse(readFileSync(jobsPath, "utf8"))) {
  const zipPath = "/work/in/" + job.zip.split(/[\\/]/).pop();
  py.FS.writeFile(zipPath, new Uint8Array(readFileSync(job.zip)));
  const out = JSON.parse(web.check(zipPath, job.mode, job.config_text || "", job.robot_name || "", "", null, job.links || "", job.wpilib || 0, !!job.full_quality));
  py.FS.unlink(zipPath);
  if (out.error) { results.push({ error: out.error }); continue; }
  // As web/static/worker.js calls it: with no argument when no weight is typed.
  const numbers = [JSON.parse(web.numbers()), JSON.parse(web.numbers(50))];
  const reach = JSON.parse(web.reach(JSON.stringify(REACH)));
  const picture = JSON.parse(web.reach_picture(JSON.stringify(reach.reach.signals)));
  let crashes = JSON.parse(web.crash_start());
  while (!crashes.error && !crashes.done) crashes = JSON.parse(web.crash_advance());
  const files = {};
  const walk = (dir, rel) => {
    for (const name of py.FS.readdir(dir).sort()) {
      if (name === "." || name === "..") continue;
      const path = `${dir}/${name}`;
      const r = rel ? `${rel}/${name}` : name;
      if (py.FS.isDir(py.FS.stat(path).mode)) walk(path, r);
      else files[r] = createHash("sha256").update(py.FS.readFile(path)).digest("hex");
    }
  };
  walk("/work/out", "");
  const pair = web.download();
  const [name, data] = pair.toJs();
  pair.destroy();
  results.push({ job: out, numbers, reach, crashes, picture: picture.picture.length, files, download: { name, sha256: createHash("sha256").update(data).digest("hex") } });
}
const summary = { python: py.runPython("import sys; sys.version.split()[0]"), results };
if (rasterPath) {
  py.FS.writeFile("/lib/cad2ascope/raster_reference.py", readFileSync(rasterPath, "utf8"));
  summary.int_bytes = py.runPython("import numpy; numpy.dtype(int).itemsize");
  summary.raster_differences = JSON.parse(py.runPython("import json, raster_reference; json.dumps(raster_reference.differences())"));
}
console.log(JSON.stringify(summary));
