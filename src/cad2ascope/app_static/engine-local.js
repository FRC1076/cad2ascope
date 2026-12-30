// SPDX-License-Identifier: BSD-3-Clause
// Copyright (c) 2026, The Pioneer Robotics Developers
// Engine for `cad2ascope app`: does the work in native Python through the local server.
// The page (app.js) only talks to window.cad2ascopeEngine, so a Pyodide engine can replace this file for the
// browser version (docs/design-history/web-preview-plan.md) without changing the page.
(function () {
  "use strict";
  const token = new URLSearchParams(location.search).get("t") || "";

  async function call(path, options = {}) {
    const headers = Object.assign({ "X-Token": token }, options.headers || {});
    const res = await fetch(path, Object.assign({}, options, { headers }));
    let data = {};
    try { data = await res.json(); } catch (e) { /* not JSON */ }
    if (!res.ok) throw new Error(data.error || `The app answered ${res.status}.`);
    return data;
  }

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  window.cad2ascopeEngine = {
    name: "local",

    // { version, repo_config, repo_robot, capabilities: { open_folder, drive }, drive_install }
    info: () => call("/api/info"),

    // The export's moving mates: { mates: [{ joint, units, with }], suggestions: [{ name, joints }] }.
    async mechanisms(zipFile) {
      const up = await call("/api/upload?name=" + encodeURIComponent(zipFile.name), {
        method: "POST", headers: { "Content-Type": "application/zip" }, body: zipFile,
      });
      return call("/api/mechanisms", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ upload: up.upload }),
      });
    },

    // configMode: "repo" | "text" | "starter" (options.robotName and options.wpilib name a starter's robot and season, and
    // options.links says which of its mates move together: { joint: { with, reverse } }). options.fullQuality keeps more
    // detail. onStage(text, seconds)
    // is called while it runs. Resolves to the finished check; rejects with an Error whose message is cad2ascope's own.
    async check(zipFile, configMode, configText, onStage, options = {}) {
      onStage("Copying the export to the app", 0);
      const up = await call("/api/upload?name=" + encodeURIComponent(zipFile.name), {
        method: "POST", headers: { "Content-Type": "application/zip" }, body: zipFile,
      });
      const started = await call("/api/check", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          upload: up.upload, config: configMode, config_text: configText || "", robot_name: options.robotName || "",
          links: options.links || null, wpilib: options.wpilib || null, full_quality: !!options.fullQuality,
        }),
      });
      for (;;) {
        await sleep(500);
        const job = await call("/api/jobs/" + started.job);
        if (job.state === "running") { onStage(job.stage, job.seconds); continue; }
        if (job.state === "error") throw new Error(job.error);
        job.url = (rel) => `/out/${job.id}/${rel}?t=${encodeURIComponent(token)}`;
        return job;
      }
    },

    // Writes the check's sweep log again with the robot at (x, y) meters, heading degrees, without rebuilding.
    // Resolves to { position, warnings, notes }.
    sweepLog: (job, x, y, heading) => call("/api/sweep-log", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job: job.id, x, y, heading }),
    }),

    // The robot's mass and inertia, at its real mass in kg, or the CAD's when null (robot_numbers.py).
    numbers: (job, robotMass) => call("/api/numbers", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job: job.id, robot_mass: robotMass }),
    }),

    // How far the robot reaches and how tall it gets (reach.py). `options` are in meters.
    reach: (job, options) => call("/api/reach", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ job: job.id, options }),
    }),

    // A picture of the robot with its signals at these values, as a data URL.
    reachPicture: async (job, signals) => (await call("/api/reach-picture", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ job: job.id, signals }),
    })).picture,

    // Whether parts run into each other (touching.py). crashStart begins, and each crashAdvance does about a second of
    // work. Both resolve to everything found so far. crashPicture is a data URL of a mechanism's first crash.
    crashStart: (job) => call("/api/crashes/start", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ job: job.id }),
    }),
    crashAdvance: (job) => call("/api/crashes", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ job: job.id }),
    }),
    crashPicture: async (job, signal) => (await call("/api/crashes/picture", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ job: job.id, signal }),
    })).picture,

    // Starts `cad2ascope drive` on the check's model at (x, y) meters, heading degrees, recording if asked.
    // drive, stopDrive and driveStatus resolve to { running, job, record, error }.
    drive: (job, x, y, heading, record) => call("/api/drive", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job: job.id, x, y, heading, record: !!record }),
    }),
    stopDrive: () => call("/api/drive/stop", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
    }),
    driveStatus: () => call("/api/drive"),

    openFolder: (job) => call("/api/open-folder", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ job: job.id }),
    }),
  };
})();
