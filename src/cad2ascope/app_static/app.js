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
  // The web page's counter (web/static/count.js). `cad2ascope app` doesn't have it, and counts nothing.
  const count = (what, ...about) => window.cad2Count && window.cad2Count[what](...about);
  let sampleFile = null;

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
    $("robot-name-row").hidden = $("season-row").hidden = $("season-help").hidden = mode !== "starter";
    $("config-repo").hidden = mode !== "repo";
    if (mode === "starter" && zipFile && listedZip !== zipFile) listMechanisms();
    showMechanisms();
    const ready = zipFile && mode && (mode !== "text" || configText) && (mode !== "list" || $("robot-list").value !== "");
    $("check").disabled = !ready;
    $("check-hint").textContent = !zipFile ? "Choose an export zip first." : mode === "list" ? "Choose the robot in step 1 first." : "Choose the config file in step 1 first.";
  }

  document.querySelectorAll('input[name="config"]').forEach((r) => r.addEventListener("change", updateButton));
  $("robot-list").addEventListener("change", updateButton);

  $("sample").addEventListener("click", async () => {
    $("sample").disabled = true;
    try {
      const sample = await engine.sample();
      sampleFile = sample.file;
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
    count("file");
    $("drop-text").textContent = `${f.name}, ${Math.max(0.1, f.size / 1e6).toFixed(1)} MB`;
    $("drop").classList.add("has-file");
    updateButton();
  }
  $("zip-file").addEventListener("change", (e) => setZip(e.target.files[0]));
  const drop = $("drop");
  ["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((t) => drop.addEventListener(t, () => drop.classList.remove("over")));
  drop.addEventListener("drop", (e) => { e.preventDefault(); setZip(e.dataTransfer.files[0]); });

  // ---------------------------------------------------------------------------------------------- moving parts
  // For a new robot, the page lists the export's mechanisms (mechanisms.js), so the student can compare them with the CAD
  // and link the mates that move together before the config is made (docs/design-history/new-look-plan.md).
  const list = window.cad2Mechanisms($("mechanisms"), { ratios: true });
  let listedZip = null; // the export whose mechanisms are listed, or being listed
  let listed = false; // whether they are on the page
  let listProblem = "";
  let canRetry = false; // whether listProblem is a failed download, which may work the next time
  let nameBefore = ""; // the robot name typed for the export listed last

  async function listMechanisms() {
    const zip = zipFile;
    listedZip = zip;
    listed = false;
    listProblem = "";
    canRetry = false;
    try {
      const found = await engine.mechanisms(zip);
      if (listedZip !== zip) return; // another export was chosen meanwhile
      // Another robot starts over. A name typed since the last robot is for this one, so it stays.
      if (list.show(found) && $("robot-name").value === nameBefore) $("robot-name").value = "";
      nameBefore = $("robot-name").value;
      listed = true;
      count("listed");
    } catch (e) {
      if (listedZip !== zip) return;
      listProblem = e.message;
      canRetry = !!e.download;
      if (canRetry) listedZip = null; // so the next change, or Try again, lists them after all
      count("unreadable", e.message);
    }
    showMechanisms();
  }

  function showMechanisms() {
    const starter = configMode() === "starter";
    const show = starter && !!zipFile && listed;
    $("mechanisms").hidden = !show;
    $("mech-hint").hidden = !starter;
    $("mech-status").hidden = show;
    $("mech-retry").hidden = show || !starter || !zipFile || !canRetry;
    if (!starter) $("mech-status").textContent = "The robot's config already says how each mechanism moves, so there is nothing to set here.";
    else if (!zipFile) $("mech-status").textContent = "Your robot's mechanisms will be listed here.";
    else $("mech-status").textContent = listProblem || "Reading the mechanisms from the export. You can build without waiting.";
  }

  $("mech-retry").addEventListener("click", updateButton);

  // The choices as the engine takes them, or null if the mechanisms are not listed (then the export decides).
  function chosenLinks() {
    return configMode() === "starter" && listedZip === zipFile && listed ? list.links() : null;
  }

  // The page shows either the steps or the finished robot. Going back keeps every choice.
  function show(what) {
    const done = what === "result";
    $("result").hidden = !done;
    $("inputs").hidden = $("cover").hidden = $("check").hidden = done;
    window.scrollTo(0, 0);
  }
  $("again").addEventListener("click", () => {
    show("inputs");
    $("back").hidden = false;
    $("back").focus({ preventScroll: true });
  });
  $("back").addEventListener("click", () => {
    show("result");
    $("result-title").focus({ preventScroll: true });
  });

  // ---------------------------------------------------------------------------------------------- check
  $("check").addEventListener("click", async () => {
    $("check").disabled = true;
    $("error").hidden = true;
    $("check").hidden = true;
    $("back").hidden = true; // the engine deletes the last result when a build starts
    nameBefore = $("robot-name").value;
    $("inputs").inert = true;
    $("progress").hidden = false;
    $("progress").scrollIntoView({ behavior: "smooth", block: "nearest" });
    const built = zipFile;
    count("started", built === sampleFile);
    try {
      const mode = configMode();
      const options = { links: chosenLinks(), robotName: $("robot-name").value.trim(), wpilib: Number($("season").value), fullQuality: $("full-quality").checked, robot: robots[Number($("robot-list").value)] };
      const job = await engine.check(zipFile, mode, configText, (stage, seconds) => {
        $("stage").textContent = stage || "Working";
        $("elapsed").textContent = seconds ? `${Math.round(seconds)} s so far. ${info.time_hint || "A big robot takes about a minute."}` : "";
      }, options);
      checkedMode = mode;
      showResult(job);
      count("finished", built === sampleFile, job.seconds, built.size, mode === "starter" ? options.wpilib : 0);
    } catch (err) {
      count("failed", err.message);
      $("check").hidden = false;
      $("error-text").textContent = err.message;
      $("error-advice").hidden = !!err.download; // the export is fine
      $("error").hidden = false;
      $("error").scrollIntoView({ behavior: "smooth", block: "start" });
    } finally {
      $("progress").hidden = true;
      $("inputs").inert = false;
      updateButton();
    }
  });

  function showResult(job) {
    lastJob = job;
    const pass = job.zero_check_pixels === 0;
    $("result-title").textContent = `${job.robot_name} is ready`;
    const facts = [
      ["info", `Built in ${Math.round(job.seconds)} s`],
      [pass ? "ok" : "bad", pass ? "Zero-pose check: pass" : `Zero-pose check: ${job.zero_check_pixels} pixels differ (see the report)`],
      [job.warnings ? "warn" : "ok", job.warnings ? `${job.warnings} ${job.warnings === 1 ? "warning" : "warnings"} to read in the report below` : "No warnings"],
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
    $("download").hidden = $("download-all").hidden = !(info.capabilities && info.capabilities.download);
    $("picture").src = job.url(job.picture);
    $("picture").alt = `${job.robot_name} on a turntable, with every mechanism at zero`;
    $("download-status").textContent = "";
    const madeConfig = checkedMode === "starter" && job.config_file;
    $("config-out").hidden = $("config-link").hidden = !madeConfig;
    if (madeConfig) $("config-link").href = job.url(job.config_file);
    showSweep(job);
    $("robot-weight").value = ""; // the last robot's weight is not this one's
    showNumbers();
    resetReach();
    resetCrashes();
    $("robot-length").value = $("robot-width").value = "";
    showCameras();
    showSystemcore();
    showElastic();
    $("previews").replaceChildren(...job.previews.map((p) => {
      const fig = document.createElement("figure");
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
    show("result");
    $("result-title").focus({ preventScroll: true });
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
    $("pos-help").textContent = job.position_help;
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
      const said = res.warnings.length ? res.warnings : ["Ready: the robot is where the boxes say."];
      $("sweep-status").textContent = [...said, ...res.notes].join(" ");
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

  // ---------------------------------------------------------------------------------------------- robot numbers
  // Mass and inertia to copy into other tools (docs/design-history/robot-numbers-plan.md).
  const POUND = 0.45359237; // kg
  let numbersAsked = 0;

  function element(tag, text, ...children) {
    const el = document.createElement(tag);
    if (text) el.textContent = text;
    el.append(...children);
    return el;
  }

  function copyButton(value, what, use) {
    const b = element("button", "Copy");
    b.type = "button";
    b.setAttribute("aria-label", `Copy the ${what}`);
    b.addEventListener("click", async () => {
      if (use) count("used", use);
      try {
        await navigator.clipboard.writeText(value);
        b.textContent = "Copied";
        setTimeout(() => (b.textContent = "Copy"), 1500);
      } catch (e) { /* clipboard blocked: the number is still selectable */ }
    });
    return b;
  }

  async function showNumbers() {
    const job = lastJob;
    const asked = ++numbersAsked; // only the newest answer is shown
    const box = $("robot-weight");
    $("numbers-status").textContent = "";
    // A number box gives "" for text it can't read, so ask the box whether something is wrong with it.
    const typed = box.value.trim();
    try {
      if (box.validity.badInput) throw new Error("The robot's weight must be a number above 0.");
      const kg = typed === "" ? null : Number(typed) * ($("weight-unit").value === "lb" ? POUND : 1);
      const n = await engine.numbers(job, kg);
      if (asked === numbersAsked) fillNumbers(n);
    } catch (e) {
      if (asked !== numbersAsked) return;
      // Old numbers next to a new weight would be wrong, so take them away.
      $("numbers-main").replaceChildren();
      $("numbers-warnings").replaceChildren();
      $("numbers-mechanisms").hidden = true;
      $("numbers-status").textContent = e.message;
    }
  }

  function fillNumbers(n) {
    const mass = n.mass_kg.toFixed(2);
    const inertia = n.inertia.toFixed(3);
    const [low, high] = n.inertia_range;
    const cm = (v) => Math.abs(v * 100).toFixed(1);
    const side = (v, plus, minus) => (Math.abs(v) < 0.0005 ? "" : `${cm(v)} cm ${v > 0 ? plus : minus}`);
    const [x, y, z] = n.center_of_mass;
    const off = [side(x, "forward", "back"), side(y, "left", "right")].filter(Boolean).join(" and ");
    const moves = high - low >= 0.0005 ? `${low.toFixed(3)} to ${high.toFixed(3)} as each mechanism moves on its own` : "";
    const rows = [
      ["Mass", `${mass} kg`, `${(n.mass_kg / POUND).toFixed(1)} lb`, copyButton(mass, "mass", "copy-number")],
      ["Turning inertia (MOI)", `${inertia} kg·m²`, moves, copyButton(inertia, "turning inertia", "copy-number")],
      ["Balance point", `${cm(z)} cm up`, off ? `${off} of the robot's center` : "at the robot's center", ""],
    ];
    $("numbers-main").replaceChildren(...rows.map(([name, value, more, copy]) => {
      const dd = element("dd", "", element("b", value));
      if (more) dd.append(element("small", more));
      return element("div", "", element("dt", name), dd, copy);
    }));
    $("numbers-warnings").replaceChildren(...n.warnings.map((w) => element("li", w)));

    const deg = (rad) => `${((rad * 180) / Math.PI).toFixed(1)}°`;
    const travel = (m) => (m.travel ? m.travel.map((v) => (m.slides ? `${v.toFixed(3)} m` : deg(v))).join(" to ") : "no limits in the CAD");
    const table = element("table", "",
      element("thead", "", element("tr", "", ...["Mechanism", "Moving mass", "Travel, 0 as exported", "Pivot to balance point", "Inertia about the pivot"].map((t) => element("th", t)))),
      element("tbody", "", ...n.mechanisms.map((m) => {
        const name = element("th", "", element("code", m.joint));
        name.scope = "row";
        const none = m.slides ? "it slides" : "no weight";
        return element("tr", "", name, ...[
          `${m.mass_kg.toFixed(3)} kg`, travel(m),
          m.pivot_distance_m === null ? none : `${m.pivot_distance_m.toFixed(3)} m`,
          m.pivot_inertia === null ? none : `${m.pivot_inertia.toPrecision(3)} kg·m²`,
        ].map((t) => element("td", t)));
      })));
    $("numbers-table").replaceChildren(table);
    $("numbers-mechanisms").hidden = !n.mechanisms.length;
  }
  $("robot-weight").addEventListener("change", showNumbers);
  $("weight-unit").addEventListener("change", () => $("robot-weight").value && showNumbers());

  // ---------------------------------------------------------------------------------------------- reach and height
  // How far the mechanisms go past the frame, and how tall they get (docs/design-history/reach-plan.md).
  const LIMITS_2026 = { "reach-limit": 12, "height-limit": 30, "around-limit": 110 }; // inches: rules R105, R107, R104
  const REACH_BOXES = { "reach-limit": "max_reach", "height-limit": "max_height", "around-limit": "max_perimeter", "frame-length": "length", "frame-width": "width" };
  const UNIT = { in: 0.0254, cm: 0.01 }; // meters
  let reachAsked = 0;
  let reachUnit = "in"; // the unit the boxes are in now
  let drawn = {}; // this robot's pictures, by the position they show

  function resetReach() {
    $("reach-unit").value = reachUnit = "in";
    Object.keys(REACH_BOXES).forEach((id) => ($(id).value = LIMITS_2026[id] || ""));
    drawn = {};
    ["reach", "height"].forEach((what) => delete $(`${what}-picture`).dataset.position);
    $("reach-pictures").hidden = true;
    showReach(true);
  }

  async function showReach(first) {
    const job = lastJob;
    const asked = ++reachAsked; // only the newest answer is shown
    $("reach-status").textContent = "";
    try {
      const options = {};
      for (const [id, key] of Object.entries(REACH_BOXES)) {
        const box = $(id);
        if (box.validity.badInput) throw new Error("The sizes and limits must be numbers above 0.");
        if (box.value.trim() !== "") options[key] = Number(box.value) * UNIT[reachUnit];
      }
      if ("length" in options !== "width" in options) throw new Error("Type both the frame's length and its width, or leave both empty to use the CAD's.");
      const r = await engine.reach(job, options);
      if (asked !== reachAsked) return;
      if (first === true && r.ftc) { // the limits are FRC's
        Object.keys(LIMITS_2026).forEach((id) => ($(id).value = ""));
        await showReach();
        return;
      }
      fillReach(r);
      const inside = r.reach.distance < 0.0005; // a robot that stays inside its frame needs one picture
      $("reach-figure").hidden = inside;
      // A picture can take several seconds, so draw each position once and say that it's coming.
      for (const [what, words] of inside ? [["height", "tallest"]] : [["reach", "farthest"], ["height", "tallest"]]) {
        const key = JSON.stringify(r[what].signals);
        const picture = $(`${what}-picture`);
        if (picture.dataset.position !== key) {
          if (!drawn[key]) {
            $("reach-pictures").hidden = true; // the old picture doesn't match the new words
            $("reach-status").textContent = "Drawing the pictures";
            const made = await engine.reachPicture(job, r[what].signals);
            if (asked !== reachAsked) return;
            drawn[key] = made;
          }
          picture.src = drawn[key];
          picture.alt = `The robot at its ${words}`;
          picture.dataset.position = key;
        }
      }
      $("reach-status").textContent = "";
      $("reach-pictures").hidden = false;
    } catch (e) {
      if (asked !== reachAsked) return;
      // Old results next to new limits would be wrong, so take them away.
      $("reach-main").replaceChildren();
      $("reach-warnings").replaceChildren();
      $("reach-pictures").hidden = true;
      $("reach-status").textContent = e.message;
    }
  }

  function fillReach(r) {
    const size = (m) => `${(m / UNIT[reachUnit]).toFixed(1)} ${reachUnit}`;
    const at = (value) => (value.slides ? `${value.value.toFixed(3)} m` : `${((value.value * 180) / Math.PI).toFixed(1)}°`);
    const where = (p) => (p.moved.length ? `with ${p.moved.map((v) => `${v.signal} at ${at(v)}`).join(", ")}` : "in the position you exported");
    const limit = (ok, id) => (ok === null ? "" : `${ok ? "Within" : "Over"} the ${Number($(id).value)} ${reachUnit} limit`);
    const sides = Object.entries(r.sides).filter(([, far]) => far >= 0.0005).map(([name, far]) => `${name} ${size(far)}`);
    const past = (m) => (m < 0.0005 ? "Inside the frame" : `${size(m)} past the frame`);
    const none = r.reach.distance < 0.0005;
    const rows = [
      ["Farthest reach", past(r.reach.distance), limit(r.reach.ok, "reach-limit"), r.reach.ok, none ? "" : where(r.reach), sides.length ? `Farthest on each side: ${sides.join(", ")}` : ""],
      ["Tallest", size(r.height.distance), limit(r.height.ok, "height-limit"), r.height.ok, where(r.height)],
      ["As exported", `${size(r.start.height)} tall`, `${past(r.start.reach)}${r.start.reach_ok || r.ftc ? "" : ". The 2026 rules want the robot inside its frame at the start of a match"}`, r.start.reach_ok || r.ftc,
        r.start.height_ok === false ? "Over the height limit" : ""],
      [r.frame.typed ? "Frame, as typed" : "Frame, from the CAD", `${size(r.frame.length)} × ${size(r.frame.width)}`, `${size(r.frame.around)} around. ${limit(r.frame.ok, "around-limit")}`, r.frame.ok],
    ];
    $("reach-main").replaceChildren(...rows.map(([name, value, verdict, ok, ...more]) => {
      const dd = element("dd", "", element("b", value));
      if (verdict) {
        const line = element("small", verdict);
        if (ok === false) line.className = "over";
        dd.append(line);
      }
      dd.append(...more.filter(Boolean).map((t) => element("small", t)));
      return element("div", "", element("dt", name), dd);
    }));
    $("reach-warnings").replaceChildren(...r.warnings.map((w) => element("li", w)));
    $("reach-caption").textContent = `Farthest: ${past(r.reach.distance)}, ${where(r.reach)}`;
    $("height-caption").textContent = `Tallest: ${size(r.height.distance)}, ${where(r.height)}`;
  }
  Object.keys(REACH_BOXES).forEach((id) => $(id).addEventListener("change", showReach));
  $("reach-unit").addEventListener("change", () => {
    const unit = $("reach-unit").value;
    Object.keys(REACH_BOXES).forEach((id) => {
      if ($(id).value !== "") $(id).value = String(Number(((Number($(id).value) * UNIT[reachUnit]) / UNIT[unit]).toFixed(2)));
    });
    reachUnit = unit;
    showReach();
  });

  // ---------------------------------------------------------------------------------------------- crashes
  // Whether a mechanism runs into another part (docs/design-history/crash-check-plan.md). The engine does about a second
  // of work at a time, so the page can show what it has found so far, and stop.
  const PAIRS_SHOWN = 4; // for each mechanism, before "Show all"
  let crashRun = 0; // the newest check. An older one stops when it sees that it isn't the newest

  function resetCrashes() {
    crashRun++;
    $("crashes-start").disabled = false;
    $("crashes-start").textContent = "Check for crashes";
    $("crashes-stop").hidden = $("crashes-pictures").hidden = true;
    ["crashes-status", "crashes-skipped"].forEach((id) => ($(id).textContent = ""));
    ["crashes-main", "crashes-previews"].forEach((id) => $(id).replaceChildren());
  }

  const crashAt = (c, value) => (c.slides ? `${value.toFixed(3)}\u00a0m` : `${((value * 180) / Math.PI).toFixed(1)}°`);

  $("crashes-start").addEventListener("click", async () => {
    const job = lastJob;
    resetCrashes();
    const run = crashRun;
    const current = () => run === crashRun;
    let r = null;
    $("crashes-start").disabled = true;
    $("crashes-stop").hidden = false;
    $("crashes-status").textContent = "Getting the parts ready";
    try {
      r = await engine.crashStart(job);
      while (current() && !r.done) {
        $("crashes-status").textContent = r.stage || "Getting the parts ready";
        fillCrashes(r);
        r = await engine.crashAdvance(job);
      }
      if (!current()) return;
      fillCrashes(r);
      $("crashes-stop").hidden = true;
      for (const [i, c] of r.crashes.entries()) {
        $("crashes-status").textContent = `Drawing picture ${i + 1} of ${r.crashes.length}`;
        const picture = await engine.crashPicture(job, c.signal);
        if (!current()) return;
        const img = element("img");
        img.src = picture;
        img.alt = "The robot see-through, with the parts that hit each other in red and blue";
        $("crashes-previews").append(element("figure", "", img, element("figcaption", `${c.signal} at ${crashAt(c, c.first)}. The parts that hit are red and blue.`)));
        $("crashes-pictures").hidden = false;
      }
      $("crashes-status").textContent = "";
    } catch (e) {
      if (!current()) return;
      $("crashes-status").textContent = e.message;
    }
    $("crashes-stop").hidden = true;
    $("crashes-start").disabled = false;
    $("crashes-start").textContent = "Check again";
  });
  $("crashes-stop").addEventListener("click", () => {
    crashRun++; // the part being worked on now finishes, and its answer is not shown
    $("crashes-stop").hidden = true;
    $("crashes-start").disabled = false;
    $("crashes-status").textContent = "Stopped. This is what it found before that.";
  });

  function fillCrashes(r) {
    const found = Object.fromEntries(r.crashes.map((c) => [c.signal, c]));
    $("crashes-main").replaceChildren(...r.checked.map((name) => {
      const c = found[name];
      const dd = element("dd", "");
      if (!c) {
        dd.append(element("b", r.done ? "No crash found" : "Nothing yet"));
        if (r.done) dd.append(element("small", `At the ${r.positions} positions tried`));
      } else {
        dd.append(element("b", `Hits at ${crashAt(c, c.first)}`));
        const lines = c.pairs.map((p) => element("li", "", element("code", p.parts[0]), " and ", element("code", p.parts[1]), p.first === c.first ? "" : `, from ${crashAt(c, p.first)}`));
        dd.append(element("ul", "", ...lines.slice(0, PAIRS_SHOWN)));
        if (lines.length > PAIRS_SHOWN) {
          const more = lines.length - PAIRS_SHOWN;
          dd.append(element("details", "", element("summary", `${more} more ${more === 1 ? "pair" : "pairs"}`), element("ul", "", ...lines.slice(PAIRS_SHOWN))));
        }
      }
      return element("div", "", element("dt", name), dd);
    }));
    const none = r.checked.length ? "" : "There is nothing to check, because no mechanism has limits in the CAD. ";
    const skipped = [...r.skipped, ...r.unlimited];
    $("crashes-skipped").textContent = none + (skipped.length ? `Not checked, because the CAD gives no limits: ${skipped.join(", ")}.` : "");
  }

  // ---------------------------------------------------------------------------------------------- cameras
  // A link that opens frc-camera-pose with the robot's cameras placed (docs/design-history/camera-link-plan.md). Its
  // setup goes after the #, which browsers don't send to the server.
  const CAMERA_POSE = "https://mikegrundvig.github.io/frc-camera-pose/";
  const SIZE = { in: { meters: 0.0254, normal: 35.5 }, cm: { meters: 0.01, normal: 90 } };

  function showCameras() {
    const found = lastJob.camera_link;
    $("cameras").hidden = !(found && found.cameras.length);
    if ($("cameras").hidden) return;
    $("cameras-warnings").replaceChildren(...found.warnings.map((w) => element("li", w)));
    const { meters, normal } = SIZE[$("size-unit").value];
    const robot = {};
    let problem = "";
    for (const [key, id] of [["lengthMeters", "robot-length"], ["widthMeters", "robot-width"]]) {
      const box = $(id);
      box.placeholder = String(normal);
      const size = box.value.trim() === "" ? normal * meters : Number(box.value) * meters;
      // frc-camera-pose takes 10 to 60 inches, and changes any other size without saying so.
      if (box.validity.badInput || !(size >= 0.254 && size <= 1.524)) problem = "The length and width must be between 10 and 60 inches (25.4 and 152.4 cm).";
      robot[key] = Number(size.toFixed(4));
    }
    const link = $("cameras-link");
    if (problem) link.removeAttribute("href");
    else link.href = `${CAMERA_POSE}#${encodeURIComponent(JSON.stringify({ robot, cameras: found.cameras }))}`;
    $("cameras-status").textContent = problem;
  }
  ["robot-length", "robot-width"].forEach((id) => $(id).addEventListener("input", showCameras));
  $("size-unit").addEventListener("change", showCameras);

  // ---------------------------------------------------------------------------------------------- systemcore
  // Each camera's place on the robot for Systemcore's vision (docs/design-history/systemcore-cameras-plan.md).
  function showSystemcore() {
    const found = lastJob.systemcore;
    $("systemcore").hidden = !(found && found.cameras.length);
    if ($("systemcore").hidden) return;
    $("systemcore-warnings").replaceChildren(...found.warnings.map((w) => element("li", w)));
    const row = (names, values) => names.map((n, i) => element("div", "", element("dt", n), element("dd", String(values[i]))));
    $("systemcore-cameras").replaceChildren(...found.cameras.map((c) => {
      const numbers = element("dl", "", ...row(["Forward, m", "Left, m", "Up, m"], c.position), ...row(["Roll, °", "Pitch, °", "Yaw, °"], c.angles));
      numbers.className = "six";
      const card = element("div", "", element("h3", c.name), element("p", c.words), numbers);
      card.className = "camera";
      if (c.code) card.append(element("pre", "", element("code", c.code)), copyButton(c.code, `code for ${c.name}`, "copy-camera"));
      return card;
    }));
  }

  // ---------------------------------------------------------------------------------------------- elastic
  // A first layout for the Elastic dashboard, and the code that fills it (docs/design-history/elastic-plan.md).
  function showElastic() {
    const made = lastJob.elastic;
    $("elastic").hidden = !(made && made.layout);
    if ($("elastic").hidden) return;
    $("elastic-warnings").replaceChildren(...made.warnings.map((w) => element("li", w)));
    const travel = (g) => (g.slides ? `${g.min} to ${g.max} m` : `${g.min}° to ${g.max}°`);
    const gauges = made.gauges.map((g) => `${g.name} (${travel(g)})`);
    const robot = made.size ? `Robot: ${made.size[0]} × ${made.size[1]} m, without bumpers. ` : "";
    $("elastic-has").textContent = `${robot}${gauges.length ? `Gauges: ${gauges.join(", ")}.` : "No gauges."}`;
    $("elastic-code").replaceChildren(element("pre", "", element("code", made.code)), copyButton(made.code, "robot code for the dashboard"));
  }
  $("elastic-download").addEventListener("click", () => {
    const url = URL.createObjectURL(new Blob([lastJob.elastic.layout], { type: "application/json" }));
    const a = element("a");
    a.href = url;
    a.download = lastJob.elastic.file;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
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
      count("used", "model");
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

  // ---------------------------------------------------------------------------------------------- links
  $("config-link").addEventListener("click", () => count("used", "config"));
  $("sweep-link").addEventListener("click", () => pending || count("used", "log")); // it clicks itself again when it waited
  $("cameras-link").addEventListener("click", () => $("cameras-link").href && count("used", "camera-link"));
  document.querySelectorAll('a[href*="/docs/robot-model/"]').forEach((a) => a.addEventListener("click", () => count("used", "guide")));
  document.querySelectorAll('nav a:not([href="https://cad2tools.org"])').forEach((a) => a.addEventListener("click", () => count("used", "other-tool")));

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
