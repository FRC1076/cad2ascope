// The check page. It works with whichever engine is loaded as window.cad2ascopeEngine (engine-local.js for
// `cad2ascope app`; a Pyodide engine later for the browser version).
(function () {
  "use strict";
  const engine = window.cad2ascopeEngine;
  const $ = (id) => document.getElementById(id);
  let zipFile = null;
  let configText = "";
  let lastJob = null;

  // ---------------------------------------------------------------------------------------------- choices
  function configMode() {
    const picked = document.querySelector('input[name="config"]:checked');
    return picked ? picked.value : "";
  }

  function updateButton() {
    const mode = configMode();
    $("config-file").hidden = mode !== "text";
    $("config-picked").hidden = mode !== "text" || !configText;
    const ready = zipFile && mode && (mode !== "text" || configText);
    $("check").disabled = !ready;
  }

  document.querySelectorAll('input[name="config"]').forEach((r) => r.addEventListener("change", updateButton));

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

  // ---------------------------------------------------------------------------------------------- check
  $("check").addEventListener("click", async () => {
    $("check").disabled = true;
    $("error").hidden = true;
    $("result").hidden = true;
    $("progress").hidden = false;
    try {
      const job = await engine.check(zipFile, configMode(), configText, (stage, seconds) => {
        $("stage").textContent = stage || "Working";
        $("elapsed").textContent = seconds ? `${Math.round(seconds)} s so far. A big robot takes about a minute.` : "";
      });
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
    $("assets-path").textContent = job.assets;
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
  engine.info().then((info) => {
    $("version").textContent = info.version;
    $("open-folder").hidden = !(info.capabilities && info.capabilities.open_folder);
    canDrive = !!(info.capabilities && info.capabilities.drive);
    $("drive-install").hidden = canDrive;
    $("drive-install-command").textContent = info.drive_install || "";
    showDrive({ running: false });
    if (canDrive) pollDrive();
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
