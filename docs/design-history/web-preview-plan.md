# Plan: a browser version that builds the model with no GitHub

> **Historical record.** First written on 2026-11-29, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

*Proposal, 2026-11-29. Step 0 (the spike) is done; its results are in "Step 0 results" below. A test page for the district network checks is published (2026-12-06; see "Test page"). Bill approved building the real page on 2026-12-07 (decisions 1 and 3), and steps 1 to 3 are built; see "As built (2026-12-07)". Step 4, the pilot, needs students. It goes alongside [drop-form-plan.md](drop-form-plan.md), and does not replace it. See "Decisions for Bill" at the end.*

## Goal

A web page where anyone drops an Onshape URDF export and, a few minutes later, downloads:
1. **the AdvantageScope model**: `Robot_<name>/` with `model.glb`, `model_N.glb`, `config.json` and `manifest.json`;
2. **the preview images**: zero, plus each signal at its lowest and highest limit;
3. **the report**: `report.md`, plus `report.html` with the previews shown inline, and the zero-pose check.

These are parts 1, 3 and 4 of what the workflow produces. It makes **no robot code** (no `RobotModel.java`), opens no pull request, and needs **no GitHub account, no token and no API key**. Everything runs inside the student's browser. The zip is never uploaded anywhere.

## What it is for, next to the form

| | Browser version (this plan) | Google Form (other plan) |
| --- | --- | --- |
| Produces | Model, previews, report, for download | The same, plus `RobotModel.java`, in a pull request |
| Changes the robot code | No | Yes, after review |
| Needs | A browser | A district Google account, and a token kept by a mentor |
| Good for | Checking an export before submitting it; viewing a CAD change in AdvantageScope today; teams with no robot repo set up | Updating the model the team uses |

The page is a "check and look" tool. The form, or a programmer, is still how a model gets into the robot code. A student could use the page first, fix what the report flags, and then submit.

AdvantageScope is not on district MacBooks (decision #11). On a MacBook the page is useful for the previews and report. Viewing the downloaded model needs a team PC, a personal computer, or a mentor's computer.

## How it works

```
Browser tab (nothing leaves it)
-------------------------------
Page (static HTML + JS, GitHub Pages)
 ├─ loads Pyodide (Python compiled to WebAssembly) and cad2ascope as a wheel
 ├─ student picks: the robot (or uploads a config), and the export zip
 ├─ fetches that robot's public files with no token:
 │     cad/advantagescope.yaml, the last manifest.json, the camera baseline
 └─ in a Web Worker:  build()  →  render_folder()  →  report
        ↓
    shows the report and previews on the page
    "Download" → cad2ascope-<robot>-<date>.zip
                   advantagescope/Robot_<name>/...   (point AdvantageScope here)
                   previews/*.png
                   report.md, report.html
```

**Pyodide runs the same Python, not a rewrite.** The browser runs the tested `build()` and `render_folder()` code, so its rules, error messages and P5 troubleshooting all stay the same. The only new Python is one small entry function that skips code generation and writes relative image links in the report.

**What the build needs in the browser.** The build, render and report steps import only `numpy`, `trimesh`, `fast_simplification`, `pyyaml` and `jsonschema`; they do not import `requests` or the Onshape client. From the [Pyodide package list](https://pyodide.org/en/stable/usage/packages-in-pyodide.html) and PyPI (checked 2026-11-29):

| Library | In the browser | How |
| --- | --- | --- |
| numpy | Built into Pyodide (2.4.6) | `uv.lock` pins 2.5.5, so the versions differ; see "Same output" below |
| pyyaml, jsonschema | Built into Pyodide | |
| trimesh | Not built in, but PyPI has a pure-Python wheel (`trimesh-5.2.2-py3-none-any.whl`, the version `uv.lock` pins) | Install it with micropip, which [installs pure-Python wheels](https://pyodide.org/en/stable/usage/loading-packages.html) from PyPI or a URL |
| fast-simplification | Not built in: it is C++ with no WebAssembly wheel on PyPI | **Compiled for Pyodide in the spike** (a 98 KB wheel); see "Step 0 results" |
| scipy | Built into Pyodide (1.18.0) | Not imported by cad2ascope, but trimesh needs it (or networkx) for mesh graph steps; without either the build stops with "no graph engines available" |

**The robot's config, with no token.** The robot repos are public, so the page can read their files directly. `raw.githubusercontent.com` answers with `Access-Control-Allow-Origin: *` (checked 2026-11-29), which lets a page on another site fetch from it. The page keeps a short list, for example "2026 robot = `FRC1076/2026-Competition`, `main`". For each robot it reads:
- `cad/advantagescope.yaml`;
- the last `manifest.json`, so the report can say what moved since the merged model;
- the camera baseline, if one is set.

There are two other ways in:
- **Upload a config file**, for a branch, an unlisted robot, or another team.
- **No config:** the page runs `init`'s logic to make a starter config from the export (every `j_` mate becomes a signal) and offers it for download. That's useful at the start of a season.

**Hosting.** A static site on Cloudflare Pages (`cad2ascope.pages.dev`), built from the public cad2ascope repo, with a mirror on GitHub Pages (`frc1076.github.io/cad2ascope`) for other teams. *Changed 2026-12-07: the district filter blocks github.io but not pages.dev; see "On the district network". This plan first said GitHub Pages.*
- It needs no server, keeps no data, and has no analytics.
- Pyodide's files load from its CDN (jsDelivr), or from the site itself if the district blocks the CDN (step 0 checks this).
- The repo's Actions workflow builds the site, with free minutes on a public repo, and publishes it with wrangler. It needs two repo secrets, `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`; [cloudflare-secrets.md](../maintainers/cloudflare-secrets.md) says how to add them. Cloudflare's free plan allows 25 MiB per file and 20,000 files; the largest file is scipy at about 14 MB.

## Step 0 results (2026-11-29)

Run in Node 24 with Pyodide 314.0.8 on the Mac used for the other checks (Apple M5, 16 GB). Node and Chrome use the same JavaScript and WebAssembly engine, but a browser tab and a team laptop are still to be measured. The spike scripts were kept in a scratch folder, not in the repo; step 1 turns them into tests.

**1. It runs.** cad2ascope's unchanged `build()` and `render_folder()` work under Pyodide with numpy, scipy, pyyaml and jsonschema from Pyodide, trimesh 5.2.2 from PyPI, and the compiled fast-simplification. Nothing in cad2ascope had to change to run.

**2. The five test robots match native byte for byte, after one small fix.** Of 47 output files, the previews, `config.json` and `report.md` matched at once. The `.glb` files differed only in normals, by about 1e-16: the last bits of a value that should be zero. One `manifest.json` differed only because it records the `.glb` file sizes. Rounding normals to 6 decimal places before writing (a two-line change in `meshes.glb_bytes`) made all 47 files identical. This also suggests the same noise could make native builds differ between macOS and Linux today; rounding fixes that too. The change goes in step 1.

**3. fast-simplification compiles for Pyodide.** `pyodide build` (pyodide-build 0.39.4) on its source release failed at first: nanobind's headers call `fprintf(stderr, …)` without including `<cstdio>`, which only shows up under the WebAssembly compiler. Building with `CXXFLAGS="-include cstdio"` worked and gave a 98 KB wheel that loads with micropip.

**4. The real robots build in the browser engine.**

| Export | Native: build / render / peak memory | Pyodide: build / render / WebAssembly memory |
| --- | --- | --- |
| 2026 (43 MB zip) | 9.2 s / 10.7 s / 2.3 GB | 14.8 s / 18.2 s / 1.6 GB |
| 2025 (101 MB zip) | 13.7 s / 5.8 s / 3.0 GB | 25.4 s / 8.8 s / 2.3 GB (with the clustering fallback) |

Configs had no joints yet (the CAD edits are not done), so each run made one preview plus the zero-pose check. With joints, each extra preview adds about one render's time. Pyodide is about 1.6 to 1.9 times slower than native, so the whole check takes well under a minute on this Mac.

**5. Real-robot output is close to native, not identical.** With the compiled wheel, the 2026 model kept 296,025 triangles against native's 295,844 (0.06% more), and the zero preview differs from native in 0.41% of pixels: edge pixels where the reduced meshes differ slightly. With the vertex-clustering fallback (option (b)), it is 280,300 triangles and 14.6% of pixels, a visibly coarser model. So **option (a), the compiled wheel, is the way**; (b) is not good enough. Whether native macOS and Linux decimate identically is not known either; it can't be checked in CI, because the real exports are private.

**6. What the page downloads the first time:** about 30 MB. That's Pyodide's core (12 MB), numpy (3 MB), scipy (14 MB), trimesh (under 1 MB) and the small packages. Browsers cache it after the first visit. Using networkx instead of scipy for trimesh's graph steps could save about 13 MB, if it gives the same results; step 1 can check that.

**Still open from step 0:**
- timing and memory in Chrome on a team laptop (the 2025 robot's 2.3 GB is the one to watch);
- whether the district network blocks jsDelivr;
- what Coarse exports change (needs a person in Onshape). *Answered 2026-12-06: about half the zip size and half the source triangles, with the same built model; see `docs/design-history/phase0-findings.md`.*

## Test page (2026-12-06)

A small page, `web/pyodide-test/`, answers the network and laptop questions above without building the real page first. It is published in two places, so it also shows which host the district filter lets through:
- GitHub Pages: https://frc1076.github.io/cad2ascope/pyodide-test/
- Cloudflare Pages: https://cad2ascope.pages.dev/pyodide-test/

When it opens, the page checks it can reach jsDelivr, its own copy of Pyodide, `raw.githubusercontent.com` and the other copy of itself. **Run the test** then loads Pyodide in a Web Worker, builds and draws the `nested_chain` test robot with the unchanged `build()` and `render_folder()`, and compares every file with the native build made when the site was built. It also checks fast-simplification on a 20,480-triangle sphere, because the test robot's meshes are too small to need reducing. The last box holds the results as text to paste back.

**How it is built.**
- `scripts/build-pyodide-wheel.sh` compiles fast-simplification for Pyodide, from the source release checked against PyPI's hash. pyodide-build downloads its cross-build files and Emscripten by itself, so it runs on a GitHub runner or a Mac with no admin rights.
- `scripts/build-web-test.py` (now `scripts/build-web.py`, which also builds the check page) assembled the site: the page, the cad2ascope wheel from the checkout, trimesh's wheel as pinned in `uv.lock`, the compiled wheel, the test robot, the native file hashes, and a 31 MB copy of the Pyodide files the page uses (each package checked against `pyodide-lock.json`). The copy is what the page falls back to if jsDelivr is blocked.
- `.github/workflows/pages.yml` runs both scripts and publishes to GitHub Pages. If the repo has `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` secrets, it also publishes to Cloudflare Pages with wrangler. Without them it skips that step, and the pages.dev copy only changes when someone runs wrangler by hand.

**Changes from step 0, found while building it:**
- Pyodide 314 runs only in **module** workers (`new Worker(url, {type: "module"})`); a classic worker fails with "Classic web workers are not supported". The core file is now `pyodide.asm.mjs`, not `pyodide.asm.js`.
- The build now imports **jinja2**: the sweep log, added after step 0, imports `cad2ascope.codegen` for its quaternion rule. Pyodide includes jinja2, so the page loads it too (about 0.2 MB).
- The cad2ascope wheel says `Requires-Python <3.13`, and Pyodide is Python 3.14, so micropip refuses it. The page unpacks the wheel onto `sys.path` instead. The code runs unchanged.

**Results in the desktop app's browser pane (Chromium, Apple M5), served from a local copy of the site:** with Pyodide from jsDelivr, the whole test took 16.0 s, of which the build was 0.02 s and five previews 3.5 s; Python's memory was 470 MB. All 11 files matched the native macOS build byte for byte, and so did the fast-simplification check (2,000 triangles, same faces and points). Loading Pyodide from the site's own copy worked as well. A first run with the pane in the background drew the previews about 5 times more slowly, so a background tab is not a fair timing.

**Native Linux and native macOS build different `.glb` files.** On github.io the native hashes come from the Linux runner that built the site; on pages.dev (deployed by hand) they came from the Mac. The browser matched the Mac on all 11 files, but on github.io the three `.glb` files differed. Comparing the two `build-info.json` files shows that native Linux and native macOS agree on `config.json`, `manifest.json` (which records the `.glb` sizes, so the sizes are equal), `report.md`, all five previews and the fast-simplification check, and differ only in the `.glb` bytes. This was already true before this page: the workflow builds on Linux, so its `.glb` files are not byte for byte what `cad2ascope build` makes on a team Mac, against the rule in CLAUDE.md. The golden-file tests don't catch it, because they check `config.json` and the Java, not the `.glb` files. It is likely last-bit differences in vertex positions or normals; the step 0 normal rounding fixed the same kind of noise between Pyodide and macOS. It needs its own fix and a test that hashes the `.glb` files on both CI platforms.

*Fixed 2026-12-06 in #38: `meshes.glb_bytes` now writes each mesh in a canonical order, and CI checks the `.glb` hashes on Linux and Windows.*

**On the district network (2026-12-07).** A student tried both links on the district network:
- **github.io was blocked** by the filter.
- **pages.dev opened**, and the test passed: 11 of 11 files matched byte for byte, the fast-simplification check matched, and the zero-pose check was clean.
- From pages.dev the page reached **jsDelivr**, its own copy of Python, and **raw.githubusercontent.com**. Only the github.io copy was "not reached".
- The computer was a Mac with 10 cores and 16 GB reporting Chrome 158. Python loaded from jsDelivr in 1.2 s, and the whole test took 8.5 s: the build 0.02 s, five previews 3.6 s, and 470 MB of WebAssembly memory.

So **the real page goes on Cloudflare Pages (pages.dev)**, with github.io kept as a mirror for other teams (decision 2, decided 2026-12-07). jsDelivr gets through, so the site's own copy of Pyodide isn't needed on this network. It stays as a fallback for other schools' filters. raw.githubusercontent.com gets through too, so reading robot configs from the public repos works as planned.

**Still to do with the test page:**
- A team laptop (Windows) on school Wi-Fi has not been tried yet.
- The page builds only the tiny test robot. Timing a real robot needs its config. A next version could take a zip and a config file, as the real page will.

## As built (2026-12-07)

The page is at **https://cad2ascope.pages.dev** (the main site; the district network allows it), mirrored at https://frc1076.github.io/cad2ascope. The test page moved under it, to `/pyodide-test/`. Students follow the new procedure [P6](../../templates/robot-repo/docs/robot-model/P6-check-in-browser.md).

**One page, two engines.** As [local-app-plan.md](local-app-plan.md) step 5 proposed, the browser page *is* the `cad2ascope app` page (`src/cad2ascope/app_static/`). `scripts/build-web.py` copies it and swaps `engine-local.js` for `web/static/engine-pyodide.js`, which runs Pyodide in a module worker (`web/static/worker.js`). The page asks the engine what it can do (`info()`), and shows only those parts: the browser has a Download button, a sample robot and a robot list, and no Open folder or Drive.

**One check, two callers.** `cad2ascope.check.run_check` does what the app's `run_job` did: make or load the config, build, render, write `report.md` and the sweep log. The app and the browser both call it, so they cannot drift apart. `cad2ascope.web` is the thin layer the worker calls, with JSON and bytes in and out, so JavaScript never holds Python objects.

**What changed from the steps above:**
- **New robot from the upload** (Bill, 2026-12-07). The "starter config" choice is now **New robot: make a config from the export**, with a box for the robot's name (what `--name` does for `cad2ascope init`). After the check, **Download the config** gives the generated `advantagescope.yaml` to commit to a new robot repo. The app has the same box and link.
- **One zip instead of `report.html`.** **Download the model (zip)** gives `advantagescope/Robot_…/`, `previews/` (with `sweep.wpilog`), `report.md`, the config and a `README.txt` that says how to open it in AdvantageScope. The page itself shows the report and previews, so a separate `report.html` added nothing. The zip has fixed file times and order, so the same check zips to the same bytes.
- **Robot list from `web/robots.json`.** Each entry names a public GitHub repo, branch and config path. The page fetches the config from raw.githubusercontent.com, and the robot's committed `manifest.json` if there is one, so the report says what changed since the model the robot code uses. **The list ships empty: decision 4 is still open**, and the team's robot repos are private, so raw.githubusercontent.com cannot read them. Checked with a temporary list pointing at this repo's own fixture config: the config loaded and the build matched; a missing repo gave "…config was not found in … (HTTP 404). Upload the config file instead."
- **A sample robot** (the `coupled` fixture) is on the site, so a student can see a check before having an export.
- **Uploaded configs** lose their camera baseline (its path is in the robot repo), with a note, as in the app.
- **Out of memory** or a crash inside Python ends that worker; the next check starts a new one. The page says to export at Coarse or use `cad2ascope app`.

**Tests.**
- `tests/test_web.py` runs `cad2ascope.web` natively: every file equals `cad2ascope build` plus `render`; the new-robot config, the name check, error messages, the baseline note, the committed-manifest comparison, the sweep-log rewrite, the download zip, and that every element `app.js` looks up is in the page.
- `tests/test_web_pyodide.py` runs the same calls **under Pyodide in Node** against the built site (`tests/pyodide_runner.mjs`, the same loading steps as the worker) and compares with native Python: for every valid fixture, a new robot and an invalid export, **every file and the download zip match byte for byte**, and the error text is the same. It skips without a built site, like the Java tests without a JDK. The Pages workflow builds the site, sets `CAD2ASCOPE_REQUIRE_PYODIDE=1` and runs it before publishing; on a pull request it builds and tests but publishes nothing.

**Measured in the desktop app's browser pane** (Chromium, Apple M5, 16 GB, served from a local build of the site; whole check including previews, Python already loaded):

| Export | Config | Time |
| --- | --- | --- |
| `coupled` sample | its own | 4 s |
| 2026 working copy, Coarse (11.7 MB) | new robot | 20 s |
| 2026 working copy, Medium (20 MB) | new robot | 25 s |
| 2025 robot, Fine (101 MB, the largest export the team has) | made from the export, with the root link as origin | 32 s |

**Browser against native, on a real robot (2026 working copy, Coarse, 2026-12-07).** Checked both as a new robot and with the elevator trial config. In the browser each took about 20 s (natively about 11 s), with the zero-pose check passing and the same 5 warnings. The browser's zip was identical to the one from Pyodide in Node, so the browser result is repeatable. Against native Python, 5 of the 11 files were identical: `config.json`, both copies of `report.md`, the sweep log and the config. The other 6 differed: the two `.glb` meshes, `manifest.json` and the three previews.
- `manifest.json` differed only in mesh sizes: the same triangle counts, with the meshes about 0.02% smaller in the browser (slightly fewer shared vertices after simplifying).
- About 0.8% of each 960×720 preview's pixels differed, as speckles on the base frame and a few small parts. Side by side, the images look the same.

So the test fixtures match byte for byte, and a real robot differs only by the mesh simplifier's last-bit choices. That is within what decision 3 accepts for a viewing-only model.

The 2025 Fine export fit in the browser's memory, so the 4 GB ceiling from step 0 is not reached on this computer. A team Windows laptop with less memory is still to be tried (pilot). The team's original 2026 export at Fine stopped at once with the right message, because it has no `ascope_origin` yet. Several checks in a row in one tab worked. At phone width (375 px) the page fits with no sideways scrolling.

## Hard parts, and how the plan handles them

1. **fast-simplification.** *Settled by step 0: (a) works, (b) is too coarse.* The plan was, in order of preference:
   - (a) compile it for Pyodide with Pyodide's build tools from its source release, and host the wheel on the site;
   - (b) if that fails, use the vertex-clustering fallback already in `reduce.py`. The browser model would then differ from the workflow's, and the page would label it "preview quality".
2. **Memory.** *Step 0: 1.6 GB for 2026 and 2.3 GB for 2025, in WebAssembly memory, which is limited to 4 GB.* The 2026 export is 43 MB zipped and 212 MB unzipped, about 6.3 million triangles. The 2025 export is 101 MB zipped and 379 MB unzipped (`docs/design-history/phase0-findings.md`). The Pyodide docs checked do not state a memory limit, so this has to be measured (step 0). If the 2025 robot doesn't fit, a Coarse export may help. Otherwise the page says the export is too large and to use the form.
3. **Speed.** *Step 0: about 1.6 to 1.9 times native.* Natively, the 2026 build takes about 20 s, and each preview about 12 s (`docs/design-history/phase5-notes.md`). WebAssembly will be slower. The work runs in a Web Worker with a progress bar, so the page stays responsive. Previews render at a smaller size, and a box can skip all but the zero preview. Step 0 measures it.
4. **Same output.** *Step 0: the test robots match byte for byte once normals are rounded; the real robots are within 0.06% of the triangles.* The repo's rule is that output is identical byte for byte on every platform. Pyodide's numpy (2.4.6) differs from the pinned one (2.5.5), and WebAssembly math may differ in the last bits. Step 0 compares the browser build of each test fixture with the golden files:
   - **If they match:** the downloaded model is the same model the workflow would build.
   - **If not:** the page says its model is for viewing only, and the workflow's model is the one that counts. Its output never goes into the robot repo, so that's acceptable.

## Steps

Each step is a pull request, with a stop for Bill's review.

**0. Spike (mostly Claude Code, plus one check on the district network).** *Done 2026-11-29, apart from the Chrome, team laptop and district network checks; see "Step 0 results".*
- Load Pyodide with trimesh, and run `build()` and `render_folder()` on the five synthetic fixtures in Node, using Pyodide's Node.js support. Compare with the golden `config.json` files.
- Try compiling fast-simplification for Pyodide.
- Build the real 2026 export, and then the 2025 one, in Chrome on a laptop like the team's. Record time and peak memory.
- Open a test page that loads Pyodide from jsDelivr on the district network (school Wi-Fi, district MacBook), to see whether the filter blocks it.
- Write the results into this plan, and decide (a) or (b) for fast-simplification.

**1. A browser entry point in cad2ascope.**
- Add `cad2ascope.web.build_preview(zip_path, config_text, previous_manifest, baseline, out_dir)`. It calls `build()` and `render_folder()`, writes `report.md` and `report.html` with relative image links, and never calls code generation.
- Round normals in `meshes.glb_bytes` (step 0, result 2), and build the fast-simplification wheel with `CXXFLAGS="-include cstdio"`, in a script so it can be rebuilt.
- Add tests in the normal pytest run, plus a pytest test that runs it under Pyodide in Node. That test skips without Node, the way the Java tests skip without a JDK, and CI requires it.

**2. The page.** *Changed 2026-11-29: the interface is shared with the local app ([local-app-plan.md](local-app-plan.md)), so if that is built first, this step only adds a Pyodide engine and publishes the shared static folder.* It lives in `web/` in the cad2ascope repo:
- `index.html` and a small `app.js`, with no framework;
- a Web Worker that loads Pyodide and the cad2ascope wheel;
- the robot list, the file pickers, a progress bar, the report and previews on the page, and the Download button.

Errors show cad2ascope's own message, with a link to the matching P5 row. The page has to work on a phone-width screen and on a district MacBook.

**3. Publish and document.**
- Cloudflare Pages for `web/`, and the wheel built by a release job.
- A new procedure, "P6. Check an export in the browser", plus a lab sheet.
- P4 gets a note on viewing a downloaded model.
- The README gets a link, so other teams can use the page without setting anything up.
- PLAN §8 and DECISIONS get notes.

**4. Pilot.** A CAD student uses the page on a district MacBook to check an export, and someone views the downloaded model in AdvantageScope on a team PC. Note where they get stuck.

## What it will not do

- No `RobotModel.java` or other robot code, and nothing written to GitHub.
- No Onshape API: the student still exports by hand.
- It does not become the team's official model. Only the workflow's output, reviewed and merged, does.

## Decisions for Bill

1. ~~Build this after step 0, before the form, after it, or not at all?~~ *Decided by Bill, 2026-12-07:* build the real page now, with an option to make a new robot and config from the upload.
2. ~~Where to host it?~~ *Decided by Bill, 2026-12-07:* Cloudflare Pages (`cad2ascope.pages.dev`) is the main site, because the district blocks github.io. The github.io copy stays as a mirror for other teams. `.github/workflows/pages.yml` publishes both from the same build.
3. ~~The browser output for real robots is within about 0.06% of the workflow's, not identical. Is "viewing only" acceptable for the downloaded model?~~ *Decided by Bill, 2026-12-07:* yes. The page and its zip say the model is for viewing only.
4. Which robots go in the page's built-in list (for example the 2025 and 2026 repos), and from which branch? *Still open.* The list is `web/robots.json` and ships empty. A repo must be public for the page to read its config; the team's robot repos are private today. Until then, students upload the config file.
