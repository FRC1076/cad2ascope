// SPDX-License-Identifier: BSD-3-Clause
// Copyright (c) 2026, The Pioneer Robotics Developers
// Runs the test in a Web Worker so the page stays responsive: load Pyodide, install cad2ascope, build and render
// the test robot, and hash every file it wrote. Messages to the page: {type: "step" | "done" | "error", ...}.
// A module worker: Pyodide 314 no longer runs in classic workers.

let t0 = 0;
const step = (msg) => postMessage({ type: "step", msg, ms: Math.round(performance.now() - t0) });

async function bytes(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return new Uint8Array(await r.arrayBuffer());
}

// Keep equal to simplify_check() in scripts/build-web.py.
const SIMPLIFY_CHECK = `
import hashlib, fast_simplification, numpy as np, trimesh
sphere = trimesh.creation.icosphere(subdivisions=5)
points, faces = fast_simplification.simplify(
    np.asarray(sphere.vertices, dtype=np.float64), np.asarray(sphere.faces, dtype=np.int64), target_count=2000
)
simplify = {
    "input_triangles": len(sphere.faces),
    "triangles": int(len(faces)),
    "faces_sha256": hashlib.sha256(np.ascontiguousarray(faces, dtype=np.int64).tobytes()).hexdigest(),
    "points_sha256": hashlib.sha256((np.round(points, 6) + 0.0).astype(np.float64).tobytes()).hexdigest(),
}
`;

const BUILD = `
import hashlib, json, time
from pathlib import Path
from cad2ascope.build import build
from cad2ascope.render import render_folder
work = Path("/work")
timing = {}
t = time.perf_counter()
result = build(work / zip_name, work / "advantagescope.yaml", work / "out", repo_root=work, progress=progress, sweep_log=None)
timing["build_s"] = round(time.perf_counter() - t, 2)
t = time.perf_counter()
rendered = render_folder(result.folder, work / "previews", progress=progress)
timing["render_s"] = round(time.perf_counter() - t, 2)
files = {}
for path in sorted([*result.folder.iterdir(), *(work / "previews").iterdir()]):
    files[str(path.relative_to(work))] = hashlib.sha256(path.read_bytes()).hexdigest()
json.dumps({"files": files, "zero_check_pixels": rendered.zero_check_pixels, "simplify": simplify, "timing": timing,
            "report": (result.folder / "report.md").read_text(), "folder": str(result.folder.relative_to(work))})
`;

onmessage = async (e) => {
  const { indexURL, site } = e.data;
  t0 = performance.now();
  try {
    step(`Loading Pyodide from ${indexURL}`);
    const { loadPyodide } = await import(indexURL + "pyodide.mjs");
    const py = await loadPyodide({ indexURL });
    const info = await (await fetch(site + "build-info.json", { cache: "no-cache" })).json();
    step(`Python ${py.runPython("import sys; sys.version.split()[0]")} is running`);

    step(`Loading ${info.pyodide_packages.join(", ")}`);
    await py.loadPackage(info.pyodide_packages, { messageCallback: () => {} });

    step("Installing trimesh and fast-simplification");
    const micropip = py.pyimport("micropip");
    await micropip.install([site + info.wheels.trimesh, site + info.wheels.fast_simplification]);
    micropip.destroy();

    // cad2ascope's wheel says Python 3.12 (the version the workflow pins); Pyodide is newer, so unpack the wheel
    // onto sys.path instead of letting micropip refuse it. The code itself runs unchanged.
    step("Installing cad2ascope");
    py.unpackArchive(await bytes(site + info.wheels.cad2ascope), "zip", { extractDir: "/lib/cad2ascope" });
    py.runPython("import sys; sys.path.insert(0, '/lib/cad2ascope')");

    step("Checking fast-simplification on a 20,480-triangle sphere");
    py.runPython(SIMPLIFY_CHECK);

    const zipName = `${info.fixture}.zip`;
    py.FS.mkdirTree("/work");
    py.FS.writeFile(`/work/${zipName}`, await bytes(`${site}fixture/${zipName}`));
    py.FS.writeFile("/work/advantagescope.yaml", await bytes(`${site}fixture/advantagescope.yaml`));
    py.globals.set("zip_name", zipName);
    py.globals.set("progress", (msg) => step(msg));
    step(`Building the test robot (${info.fixture})`);
    const out = JSON.parse(py.runPython(BUILD));

    const previews = {};
    for (const name of Object.keys(out.files).filter((n) => n.endsWith(".png"))) {
      previews[name] = py.FS.readFile(`/work/${name}`);
    }
    out.wasm_memory_mb = Math.round(py._module.HEAP8.length / 1048576);
    out.total_ms = Math.round(performance.now() - t0);
    out.python = py.runPython("import sys; sys.version.split()[0]");
    postMessage({ type: "done", out, previews, info });
  } catch (err) {
    postMessage({ type: "error", msg: String(err && err.message ? err.message : err), ms: Math.round(performance.now() - t0) });
  }
};
