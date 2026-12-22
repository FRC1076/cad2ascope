// SPDX-License-Identifier: BSD-3-Clause
// Copyright (c) 2026, The Pioneer Robotics Developers
// The check page. It works with whichever engine is loaded as window.cad2ascopeEngine: engine-local.js for
// `cad2ascope app`, engine-pyodide.js for the browser page (docs/design-history/web-preview-plan.md). The engine's info() says
// what it can do, and the page shows only those parts.
(function () {
  "use strict";
  const engine = window.cad2ascopeEngine;
  const $ = (id) => document.getElementById(id);
  let zipFile = null;
  let configText = "";
  let lastJob = null;
  let checkedMode = "";
  let info = {};
  let robots = [];

  // ---------------------------------------------------------------------------------------------- choices
  function configMode() {
    const picked = document.querySelector('input[name="config"]:checked');
    return picked ? picked.value : "";
  }

  function updateButton() {
    const mode = configMode();
    $("config-file").hidden = mode !== "text";
    $("config-picked").hidden = mode !== "text" || !configText;
    $("robot-list").hidden = mode !== "list";
    $("robot-name-row").hidden = mode !== "starter";
    if (mode === "starter" && zipFile && listedZip !== zipFile) listMechanisms();
    $("mechanisms").hidden = mode !== "starter" || !zipFile;
    const ready = zipFile && mode && (mode !== "text" || configText) && (mode !== "list" || $("robot-list").value !== "");
    $("check").disabled = !ready;
  }

  document.querySelectorAll('input[name="config"]').forEach((r) => r.addEventListener("change", updateButton));
  $("robot-list").addEventListener("change", updateButton);

  $("sample").addEventListener("click", async () => {
    $("sample").disabled = true;
    try {
      const sample = await engine.sample();
      setZip(sample.file);
      configText = sample.configText;
      $("config-picked").textContent = `Config: ${sample.configName}, from the sample`;
      document.querySelector('input[value="text"]').checked = true;
      updateButton();
    } catch (e) {
      $("error-text").textContent = e.message;
      $("error").hidden = false;
    } finally {
      $("sample").disabled = false;
    }
  });

  $("config-file").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    configText = f ? await f.text() : "";
    $("config-picked").textContent = f ? `Config: ${f.name}` : "";
    updateButton();
  });

  function setZip(f) {
    if (!f) return;
    zipFile = f;
    $("drop-text").textContent = `${f.name} (${(f.size / 1e6).toFixed(1)} MB)`;
    $("drop").classList.add("has-file");
    updateButton();
  }
  $("zip-file").addEventListener("change", (e) => setZip(e.target.files[0]));
  const drop = $("drop");
  ["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((t) => drop.addEventListener(t, () => drop.classList.remove("over")));
  drop.addEventListener("drop", (e) => { e.preventDefault(); setZip(e.dataTransfer.files[0]); });

  // ---------------------------------------------------------------------------------------------- moving parts
  // For a new robot, the page lists the export's j_ mates, so the student can link the ones that move together before
  // the config is made (docs/design-history/link-mechanisms-plan.md).
  let listedZip = null; // the export whose mates are listed, or being listed
  let mates = []; // [{ joint, units, with }]: `with` is the mate it moves with, or ""
  let reversed = new Set();
  let suggestions = [];

  async function listMechanisms() {
    const zip = zipFile;
    listedZip = zip;
    // A new export of the same robot keeps the choices made for mates that are still there.
    const before = new Map(mates.map((m) => [m.joint, m]));
    $("mech-choices").hidden = true;
    $("mech-status").hidden = false;
    $("mech-status").textContent = "Reading the moving parts from the export. You can build without waiting.";
    try {
      const found = await engine.mechanisms(zip);
      if (listedZip !== zip) return; // another export was chosen meanwhile
      const units = new Map(found.mates.map((m) => [m.joint, m.units]));
      mates = found.mates.map((m) => {
        const old = before.get(m.joint);
        return old && old.units === m.units && (!old.with || units.get(old.with) === m.units) ? { ...m, with: old.with } : m;
      });
      reversed = new Set([...reversed].filter((j) => units.has(j)));
      suggestions = found.suggestions;
      $("mech-status").textContent = mates.length ? "" : "No mates move. Name a mate j_ and the mechanism, for example j_arm, to make it move.";
      $("mech-status").hidden = mates.length > 0;
      $("mech-choices").hidden = !mates.length;
      showMates();
    } catch (e) {
      if (listedZip !== zip) return;
      mates = [];
      suggestions = [];
      $("mech-status").textContent = e.message;
    }
  }

  const mate = (joint) => mates.find((m) => m.joint === joint);

  function moveWith(joint, other) {
    mate(joint).with = other;
    // The mates that moved with this one now move with the mate it joined, so nothing follows a follower.
    if (other) mates.forEach((m) => { if (m.with === joint) m.with = other; });
  }

  function showMates() {
    $("mech-suggestions").replaceChildren(...suggestions.map((s) => {
      const [first, ...rest] = s.joints;
      const linked = rest.every((j) => mate(j).with === first);
      const b = document.createElement("button");
      b.type = "button";
      b.className = "secondary";
      b.textContent = `${linked ? "Unlink" : "Link"} the ${s.joints.length} ${s.name} mates`;
      b.addEventListener("click", () => {
        moveWith(first, "");
        rest.forEach((j) => moveWith(j, linked ? "" : first));
        showMates();
        const again = $("mech-suggestions").children[suggestions.indexOf(s)];
        if (again) again.focus();
      });
      return b;
    }));
    $("mech-rows").replaceChildren(...mates.map((m) => {
      const row = document.createElement("tr");
      const cell = (child) => { const td = document.createElement("td"); td.append(child); row.append(td); };
      const name = document.createElement("code");
      name.textContent = m.joint;
      cell(name);
      cell(m.units === "m" ? "slides" : "turns");
      const pick = document.createElement("select");
      pick.setAttribute("aria-label", `${m.joint} moves with`);
      const leaders = mates.filter((o) => o !== m && !o.with && o.units === m.units);
      pick.replaceChildren(new Option("On its own", ""), ...leaders.map((o) => new Option(o.joint, o.joint)));
      pick.value = m.with;
      pick.addEventListener("change", () => {
        moveWith(m.joint, pick.value);
        showMates();
        document.querySelector(`#mech-rows select[aria-label="${m.joint} moves with"]`).focus();
      });
      cell(pick);
      const box = document.createElement("input");
      box.type = "checkbox";
      box.checked = reversed.has(m.joint);
      box.setAttribute("aria-label", `Reverse ${m.joint}`);
      box.addEventListener("change", () => (box.checked ? reversed.add(m.joint) : reversed.delete(m.joint)));
      cell(box);
      return row;
    }));
  }

  // The choices as the engine takes them, or null if the mates are not listed (then the export decides).
  function chosenLinks() {
    if (configMode() !== "starter" || listedZip !== zipFile || $("mech-choices").hidden) return null;
    return Object.fromEntries(mates.map((m) => [m.joint, { with: m.with, reverse: reversed.has(m.joint) }]));
  }

  // ---------------------------------------------------------------------------------------------- check
  $("check").addEventListener("click", async () => {
    $("check").disabled = true;
    $("error").hidden = true;
    $("result").hidden = true;
    $("progress").hidden = false;
    try {
      const mode = configMode();
      const options = { links: chosenLinks(), robotName: $("robot-name").value.trim(), robot: robots[Number($("robot-list").value)] };
      const job = await engine.check(zipFile, mode, configText, (stage, seconds) => {
        $("stage").textContent = stage || "Working";
        $("elapsed").textContent = seconds ? `${Math.round(seconds)} s so far. ${info.time_hint || "A big robot takes about a minute."}` : "";
      }, options);
      checkedMode = mode;
      showResult(job);
    } catch (err) {
      $("error-text").textContent = err.message;
      $("error").hidden = false;
      $("error").scrollIntoView({ behavior: "smooth", block: "start" });
    } finally {
      $("progress").hidden = true;
      updateButton();
    }
  });

  function showResult(job) {
    lastJob = job;
    const pass = job.zero_check_pixels === 0;
    $("result-title").textContent = `${job.robot_name}: built in ${Math.round(job.seconds)} s`;
    const facts = [
      [pass ? "ok" : "bad", pass ? "Zero-pose check: pass" : `Zero-pose check: ${job.zero_check_pixels} pixels differ (see the report)`],
      [job.warnings ? "warn" : "ok", job.warnings ? `${job.warnings} warning(s): read them in the report below` : "No warnings"],
      ["info", `${job.previews.length} preview image(s)`],
      ...(job.notes || []).map((n) => ["info", n]),
    ];
    $("facts").replaceChildren(...facts.map(([kind, text]) => {
      const li = document.createElement("li");
      li.className = kind;
      li.textContent = text;
      return li;
    }));
    $("local-assets").hidden = !job.assets;
    $("assets-path").textContent = job.assets || "";
    $("download").hidden = !(info.capabilities && info.capabilities.download);
    $("download-status").textContent = "";
    const madeConfig = checkedMode === "starter" && job.config_file;
    $("config-out").hidden = !madeConfig;
    if (madeConfig) $("config-link").href = job.url(job.config_file);
    showSweep(job);
    $("previews").replaceChildren(...job.previews.map((p) => {
      const fig = document.createElement("figure");
      fig.className = "card";
      const img = document.createElement("img");
      img.src = job.url(p.file);
      img.alt = p.caption;
      img.loading = "lazy";
      const cap = document.createElement("figcaption");
      cap.textContent = p.caption;
      fig.append(img, cap);
      return fig;
    }));
    // The previews are already shown above, so the page shows the report without its Previews section.
    $("report").innerHTML = markdown(job.report.split("\n## Previews")[0], job.url);
    $("result").hidden = false;
    $("result").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // ---------------------------------------------------------------------------------------------- sweep log
  const round = (v) => String(Math.round(v * 1e4) / 1e4);
  const boxes = { x: "pos-x", y: "pos-y", heading: "pos-heading" };

  function showSweep(job) {
    $("sweep").hidden = !job.sweep_log;
    if (!job.sweep_log) return;
    $("sweep-text").hidden = !job.assets;
    $("sweep-text-zip").hidden = !!job.assets;
    Object.entries(boxes).forEach(([key, id]) => ($(id).value = round(job.position[key])));
    $("sweep-link").href = job.url(job.sweep_log);
    $("sweep-status").textContent = "";
    $("drive-status").textContent = "";
    $("drive-record-link").hidden = true;
  }

  async function rewriteSweep() {
    if (!lastJob) return;
    const raw = Object.values(boxes).map((id) => $(id).value.trim());
    const [x, y, heading] = raw.map(Number);
    if (raw.some((v) => v === "") || ![x, y, heading].every(Number.isFinite)) {
      $("sweep-status").textContent = "X, Y and heading must be numbers.";
      return;
    }
    $("sweep-link").classList.add("busy");
    $("sweep-status").textContent = "Writing the sweep log again";
    try {
      const res = await engine.sweepLog(lastJob, x, y, heading);
      lastJob.position = res.position;
      $("sweep-link").href = lastJob.url(lastJob.sweep_log);
      const said = [...res.warnings, ...res.notes];
      $("sweep-status").textContent = said.length ? said.join(" ") : "Ready: the robot is where the boxes say.";
    } catch (e) {
      $("sweep-status").textContent = e.message;
    } finally {
      $("sweep-link").classList.remove("busy");
    }
  }
  // A box's "change" fires when it loses focus, which can be the same click that starts the download. Hold that
  // download until the log has been written again, so it never gets the old one.
  let pending = null;
  Object.values(boxes).forEach((id) => $(id).addEventListener("change", () => {
    pending = rewriteSweep().finally(() => (pending = null));
  }));
  $("sweep-link").addEventListener("click", async (e) => {
    if (!pending) return;
    e.preventDefault();
    await pending;
    $("sweep-link").click();
  });

  // ---------------------------------------------------------------------------------------------- drive
  // The Drive button starts `cad2ascope drive` in its own window; the app allows one drive at a time.
  let canDrive = false;
  let driving = false;
  let drivePoll = null;

  function showDrive(state) {
    const wasDriving = driving;
    driving = !!state.running;
    $("drive").textContent = driving ? "Stop driving" : "Drive";
    $("drive").disabled = !canDrive;
    $("drive-record").disabled = !canDrive || driving;
    const link = $("drive-record-link");
    link.hidden = !(state.record && lastJob && state.job === lastJob.id);
    if (!link.hidden) link.href = lastJob.url(state.record);
    if (state.error) $("drive-status").textContent = state.error;
    else if (driving) $("drive-status").textContent = "Driving. Close the drive window, or click Stop driving, when you are done.";
    else if (wasDriving) $("drive-status").textContent = link.hidden ? "The drive stopped." : "The drive stopped. Its recording is ready.";
    if (driving && !drivePoll) drivePoll = setInterval(pollDrive, 1000);
    if (!driving && drivePoll) { clearInterval(drivePoll); drivePoll = null; }
  }

  async function pollDrive() {
    try { showDrive(await engine.driveStatus()); } catch (e) { /* the app stopped; leave the page as it is */ }
  }

  $("drive").addEventListener("click", async () => {
    if (!lastJob || !canDrive) return;
    $("drive").disabled = true;
    try {
      if (driving) {
        showDrive(await engine.stopDrive());
        return;
      }
      if (pending) await pending;
      const raw = Object.values(boxes).map((id) => $(id).value.trim());
      const [x, y, heading] = raw.map(Number);
      if (raw.some((v) => v === "") || ![x, y, heading].every(Number.isFinite)) {
        $("drive-status").textContent = "X, Y and heading must be numbers.";
        $("drive").disabled = false;
        return;
      }
      $("drive-status").textContent = "Starting the drive window";
      showDrive(await engine.drive(lastJob, x, y, heading, $("drive-record").checked));
    } catch (e) {
      $("drive-status").textContent = e.message;
      $("drive").disabled = !canDrive;
    }
  });

  $("copy-path").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText($("assets-path").textContent);
      $("copy-path").textContent = "Copied";
      setTimeout(() => ($("copy-path").textContent = "Copy"), 1500);
    } catch (e) { /* clipboard blocked: the path is still selectable */ }
  });
  $("download-all").addEventListener("click", async () => {
    if (!lastJob) return;
    $("download-all").disabled = true;
    $("download-status").textContent = "Making the zip";
    try {
      if (pending) await pending;
      const name = await engine.download(lastJob);
      $("download-status").textContent = `Saved ${name} to your downloads.`;
    } catch (e) {
      $("download-status").textContent = e.message;
    } finally {
      $("download-all").disabled = false;
    }
  });
  $("open-folder").addEventListener("click", () => lastJob && engine.openFolder(lastJob).catch((e) => alert(e.message)));

  // ---------------------------------------------------------------------------------------------- report
  // A small Markdown renderer for what report.md uses: headings, tables, lists, paragraphs, bold, code, images.
  function escapeHtml(s) {
    return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function inline(s, url) {
    return escapeHtml(s)
      .replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (_, alt, src) => `<img alt="${alt}" src="${escapeHtml(url(src))}">`)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  }
  function markdown(text, url) {
    const out = [];
    const lines = text.split("\n");
    for (let i = 0; i < lines.length; ) {
      const line = lines[i];
      const h = line.match(/^(#{1,4})\s+(.*)/);
      if (h) { const n = h[1].length + 1; out.push(`<h${n}>${inline(h[2], url)}</h${n}>`); i++; continue; }
      if (line.startsWith("|")) {
        const rows = [];
        while (i < lines.length && lines[i].startsWith("|")) rows.push(lines[i++]);
        const cells = (r) => r.replace(/^\||\|$/g, "").split("|").map((c) => inline(c.trim(), url));
        const body = rows.filter((r, k) => k !== 1 || !/^\|[\s:-]+\|/.test(r));
        const [head, ...rest] = body;
        out.push('<div class="table"><table><thead><tr>' + cells(head).map((c) => `<th>${c}</th>`).join("") +
          "</tr></thead><tbody>" + rest.map((r) => "<tr>" + cells(r).map((c) => `<td>${c}</td>`).join("") + "</tr>").join("") +
          "</tbody></table></div>");
        continue;
      }
      if (/^\s*[-*] /.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*[-*] /.test(lines[i])) items.push(lines[i++].replace(/^\s*[-*] /, ""));
        out.push("<ul>" + items.map((t) => `<li>${inline(t, url)}</li>`).join("") + "</ul>");
        continue;
      }
      if (line.startsWith(">")) { out.push(`<blockquote>${inline(line.replace(/^>\s?/, ""), url)}</blockquote>`); i++; continue; }
      if (!line.trim()) { i++; continue; }
      const para = [];
      while (i < lines.length && lines[i].trim() && !/^(#|\||>|\s*[-*] )/.test(lines[i])) para.push(lines[i++]);
      out.push(`<p>${inline(para.join(" "), url)}</p>`);
    }
    return out.join("\n");
  }

  // ---------------------------------------------------------------------------------------------- start
  engine.info().then((got) => {
    info = got;
    $("version").textContent = info.version;
    if (info.footer) $("footer-text").textContent = info.footer;
    $("sample-row").hidden = !info.sample;
    $("open-folder").hidden = !(info.capabilities && info.capabilities.open_folder);
    canDrive = !!(info.capabilities && info.capabilities.drive);
    // An engine that can never drive (the browser) hides the Drive controls; the app explains how to add them.
    const driveShown = canDrive || !!info.drive_install;
    ["drive", "drive-record-label"].forEach((id) => ($(id).hidden = !driveShown));
    document.querySelector(".drive-help").hidden = !driveShown;
    $("drive-install").hidden = canDrive || !info.drive_install;
    $("drive-install-command").textContent = info.drive_install || "";
    showDrive({ running: false });
    if (canDrive) pollDrive();
    robots = info.robots || [];
    if (robots.length) {
      $("choice-list").hidden = false;
      const blank = new Option("Choose the robot", "");
      $("robot-list").replaceChildren(blank, ...robots.map((r, i) => new Option(r.name, String(i))));
    }
    if (info.repo_config) {
      $("choice-repo").hidden = false;
      $("repo-robot").textContent = (info.repo_robot ? `${info.repo_robot}, from ` : "") + info.repo_config;
      document.querySelector('input[value="repo"]').checked = true;
    } else {
      document.querySelector('input[value="starter"]').checked = true;
    }
    updateButton();
  }).catch((e) => {
    $("error-text").textContent = e.message;
    $("error").hidden = false;
  });
})();
