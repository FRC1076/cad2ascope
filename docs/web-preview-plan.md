# Plan: a browser version that builds the model with no GitHub

*Proposal, 2026-11-29. Nothing here is built yet. It goes alongside [drop-form-plan.md](drop-form-plan.md), and does not replace it. See "Decisions for Bill" at the end.*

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
| fast-simplification | **Not available.** It is C++ and Cython, with no WebAssembly wheel | Must be compiled for Pyodide; see step 0 |

**The robot's config, with no token.** The robot repos are public, so the page can read their files directly. `raw.githubusercontent.com` answers with `Access-Control-Allow-Origin: *` (checked 2026-11-29), which lets a page on another site fetch from it. The page keeps a short list, for example "2026 robot = `FRC1076/2026-Competition`, `main`". For each robot it reads:
- `cad/advantagescope.yaml`;
- the last `manifest.json`, so the report can say what moved since the merged model;
- the camera baseline, if one is set.

There are two other ways in:
- **Upload a config file**, for a branch, an unlisted robot, or another team.
- **No config:** the page runs `init`'s logic to make a starter config from the export (every `j_` mate becomes a signal) and offers it for download. That's useful at the start of a season.

**Hosting.** A static site on GitHub Pages, from the public cad2ascope repo:
- It needs no server, keeps no data, and has no analytics.
- Pyodide's files load from its CDN (jsDelivr), or from the site itself if the district blocks the CDN (step 0 checks this).
- Pages builds on a public repo use free Actions minutes, and Pages can also publish from a branch with no build step.

## Hard parts, and how the plan handles them

1. **fast-simplification.** The plan, in order of preference:
   - (a) compile it for Pyodide with Pyodide's build tools from its source release, and host the wheel on the site;
   - (b) if that fails, use the vertex-clustering fallback already in `reduce.py`. The browser model would then differ from the workflow's, and the page would label it "preview quality".
2. **Memory.** The 2026 export is 43 MB zipped and 212 MB unzipped, about 6.3 million triangles. The 2025 export is 101 MB zipped and 379 MB unzipped (`docs/phase0-findings.md`). The Pyodide docs checked do not state a memory limit, so this has to be measured (step 0). If the 2025 robot doesn't fit, a Coarse export may help. Otherwise the page says the export is too large and to use the form.
3. **Speed.** Natively, the 2026 build takes about 20 s, and each preview about 12 s (`docs/phase5-notes.md`). WebAssembly will be slower. The work runs in a Web Worker with a progress bar, so the page stays responsive. Previews render at a smaller size, and a box can skip all but the zero preview. Step 0 measures it.
4. **Same output.** The repo's rule is that output is identical byte for byte on every platform. Pyodide's numpy (2.4.6) differs from the pinned one (2.5.5), and WebAssembly math may differ in the last bits. Step 0 compares the browser build of each test fixture with the golden files:
   - **If they match:** the downloaded model is the same model the workflow would build.
   - **If not:** the page says its model is for viewing only, and the workflow's model is the one that counts. Its output never goes into the robot repo, so that's acceptable.

## Steps

Each step is a pull request, with a stop for Bill's review.

**0. Spike (mostly Claude Code, plus one check on the district network).**
- Load Pyodide with trimesh, and run `build()` and `render_folder()` on the five synthetic fixtures in Node, using Pyodide's Node.js support. Compare with the golden `config.json` files.
- Try compiling fast-simplification for Pyodide.
- Build the real 2026 export, and then the 2025 one, in Chrome on a laptop like the team's. Record time and peak memory.
- Open a test page that loads Pyodide from jsDelivr on the district network (school Wi-Fi, district MacBook), to see whether the filter blocks it.
- Write the results into this plan, and decide (a) or (b) for fast-simplification.

**1. A browser entry point in cad2ascope.**
- Add `cad2ascope.web.build_preview(zip_path, config_text, previous_manifest, baseline, out_dir)`. It calls `build()` and `render_folder()`, writes `report.md` and `report.html` with relative image links, and never calls code generation.
- Add tests in the normal pytest run, plus a pytest test that runs it under Pyodide in Node. That test skips without Node, the way the Java tests skip without a JDK, and CI requires it.

**2. The page.** It lives in `web/` in the cad2ascope repo:
- `index.html` and a small `app.js`, with no framework;
- a Web Worker that loads Pyodide and the cad2ascope wheel;
- the robot list, the file pickers, a progress bar, the report and previews on the page, and the Download button.

Errors show cad2ascope's own message, with a link to the matching P5 row. The page has to work on a phone-width screen and on a district MacBook.

**3. Publish and document.**
- GitHub Pages for `web/`, and the wheel built by a release job.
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

1. Build this after step 0, before the form, after it, or not at all?
2. Host it on the public cad2ascope repo's GitHub Pages, so other teams can use it too?
3. If the browser output can't match the workflow's byte for byte, is "viewing only" acceptable?
4. Which robots go in the page's built-in list (for example the 2025 and 2026 repos), and from which branch?
