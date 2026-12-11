# Plan: a local app started with `uv`

> **Historical record.** First written on 2026-11-29, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

*Proposal, 2026-11-29. Bill chose this approach for laptops and approved step 1 (2026-11-29); step 1 is pull request #16. It goes with [web-preview-plan.md](web-preview-plan.md), whose interface it shares, and [drop-form-plan.md](drop-form-plan.md).*

## Decided (Bill, 2026-11-29)

- **Command name:** `cad2ascope app`.
- **Preview only.** The app and the browser page exist to check CAD in AdvantageScope quickly. They never write into a robot repo checkout; the full route (the workflow, or `cad2ascope run`) generates the Java and does the code work. So "Update my robot repo" and step 2 below are dropped.
- **Desktop shortcuts:** a mentor or the student lead makes them.
- **Release tag:** pin one (DECISIONS #15, decided 2026-11-29). The shortcuts pin `v0.1.0`, the first release (pull request #17).

## Goal

On a team Windows or Linux laptop, or a mentor's computer such as Bill's M5 MacBook, a student or mentor runs one command (or double-clicks a shortcut). A page opens in their browser where they:
1. pick an Onshape export zip;
2. pick the robot;
3. get the report and preview images in a minute or less;
4. click **Open folder**, and point AdvantageScope at the model;

All the work runs in **native Python on the laptop, the same code CI runs**, so the output is byte-for-byte what the workflow would produce. There is nothing to package, sign or notarize.

## Why this route

- **No admin rights, no signing.** `uv` installs per user with no admin rights, which the stack already assumes (CLAUDE.md). A packaged `.exe` or `.app` would need code signing to avoid Windows SmartScreen warnings and Gatekeeper blocks on macOS (Apple notarization needs a paid developer account), plus builds for three operating systems. This route needs none of that.
- **Exact output.** It runs the tested `build()`, `render_folder()` and code generation directly. Unlike the browser version, there is no 0.06% drift and no 4 GB ceiling: the 2026 robot builds in about 20 s natively, using up to 2.3 GB.
- **It shares its interface with the browser page.** One set of HTML and JavaScript runs against two engines (below), so building one makes the other cheaper.

**Who it is not for:** district MacBook students, who cannot install `uv`. The browser page or the form covers them. Laptops are where AdvantageScope runs anyway (decision #11).

## What the student does

**Once per laptop (a mentor or the student, 5 minutes):**
- Install `uv`: one line from its docs, no admin rights.
- Optionally, a mentor creates a desktop shortcut that runs the command (step 3 supplies one for each operating system).
- The first run downloads cad2ascope and its libraries, about 150 MB, which `uv` then caches. Later runs start in seconds.

**Each time:**
1. Export from Onshape as P2 step 1 says.
2. Double-click **cad2ascope** on the desktop, or run:
   ```
   uvx --from git+https://github.com/FRC1076/cad2ascope cad2ascope app
   ```
   with `@v0.1.0` after the repo URL, the pinned release. The browser opens at a local address.
3. Choose the export zip and the robot's config: the robot repo's config if the app was started inside a checkout, an uploaded config, or a starter config made from the export. *(As built in #16. A built-in list of the team's public robot repos can come once those repos have configs.)*
4. Watch the progress bar, then read the report and previews on the page.
5. Click **Open folder** (or **Copy** the path), and point AdvantageScope's custom assets folder at it.
6. Close the browser tab and press Ctrl+C in the window (or close it) to stop the app.

## How it works

```
Laptop
------
uvx … cad2ascope app
  (options: --repo-root, --config, --port, --no-browser)
  └─ Python stdlib HTTP server on 127.0.0.1, random port, random token in the URL
       ├─ serves the shared interface (index.html, app.js, style.css)
       ├─ POST /api/build      zip + robot choice → runs build() and render_folder() in a worker thread
       ├─ GET  /api/progress   stage and percent (polled)
       ├─ GET  /out/…          the report, previews and model files for the page
       ├─ POST /api/write-repo writes into the checkout (same as run --zip, plus render)
       └─ POST /api/open-folder opens Explorer, Finder or the file manager
  └─ opens the default browser at http://127.0.0.1:<port>/?t=<token>
```

**The shared interface.** It lives in `src/cad2ascope/app/static/` and ships inside the wheel. The page talks to an **engine** with one small interface (`build(zip, robot, options) → result`, plus progress events), which has two implementations:
- `engine-local.js` calls the local server above;
- `engine-pyodide.js` runs Pyodide in a Web Worker (the browser plan).

The page hides **Open folder** when the engine can't do it. GitHub Pages serves the same files with the Pyodide engine.

**No new dependencies.** The server uses Python's standard library (`http.server`, `threading`, `webbrowser`), so the lock file and the no-admin install stay as they are.

**Progress.** `build()` has no progress hook today. Step 1 adds an optional callback that reports stages (reading the export, grouping, reducing meshes, writing, rendering preview n of m). The CLI ignores it; both engines show it.

**Where output goes.**
- **Preview mode** (no checkout): a new folder under the user's cache directory, for example `~/.cache/cad2ascope/app/<time>/`, with `advantagescope/Robot_<name>/`, `previews/`, `report.md` and `report.html`. This is the same layout the browser page downloads. The app keeps the last 10 and deletes older ones.
- **Started inside a robot repo** (a folder with `cad/advantagescope.yaml`): the page offers that config, and the report compares with the committed model. The output still goes to the cache folder; nothing in the checkout changes.

## Security

- **Local only.** The server binds only to `127.0.0.1`, never to the network, so other computers can't reach it.
- **Token.** Every request must carry the random token from the opening URL, so another web page open in the same browser can't drive the app.
- **Host check.** The server checks the `Host` header is `127.0.0.1:<port>` or `localhost:<port>`, which blocks DNS-rebinding tricks.
- **Files.** Writes go only to its own output folders and, after the button press, to the checkout's known paths: `assets/advantagescope/`, the codegen paths from the config, and `cad/previews/`. It never runs git and never needs a key. The Onshape API route stays set aside.

## Steps

Each step is a pull request, with a stop for Bill's review.

**1. The `app` command and the shared interface, preview mode.**
- Add `cad2ascope app`, the server, the token and host checks, and the build and progress endpoints.
- Add the progress callback in `build()` and `render_folder()`.
- Add the interface with the local engine: the robot list, the file picker, progress, the report and previews, and **Open folder**.
- Also round normals in `meshes.glb_bytes` (web-preview-plan, step 0 result 2), because it makes macOS, Linux and Windows output match.
- **Tests (pytest):**
  - start the server on a free port and drive the API with `urllib`;
  - a request without the token, or with a wrong `Host`, is refused;
  - a fixture build through the API gives files identical to `cad2ascope build` plus `render`;
  - a bad export returns cad2ascope's own error message;
  - `tests/test_docs.py` covers the new command.

**2. Repo mode.** *Dropped (Bill, 2026-11-29): the app is preview only.*
- Add **Update my robot repo** and the write endpoint, and detect the checkout from the working folder or `--repo`.
- Tests: the written files equal what `cad2ascope run --zip export.zip` plus `render` writes; hand-owned `RobotVisualizer.java` and `SweepRobotModel.java` are kept as now; nothing outside the known paths changes.

**3. Shortcuts and procedures.**
- Templates for a desktop shortcut that runs the `uvx` command: `cad2ascope.bat` for Windows, `cad2ascope.command` for macOS, and `cad2ascope.desktop` for Linux. Each pins the release tag.
- A new procedure, "P6. Check or update the model on a laptop", plus its lab sheet. P1 part B mentions the app as the easy way to do steps 2 to 5. P5 gets any new messages.
- README, PLAN §8.2 and DECISIONS get notes.

**4. Pilot.** On a team Windows laptop and on Bill's M5 MacBook, a student who did not help build it uses the shortcut to check the 2026 export, opens the model in AdvantageScope, and, in a checkout, updates the repo. Note where they get stuck. This can also take the load-time measurement on a team laptop (HUMAN-CHECKLIST item 10).

**5. Later: the browser page reuses the interface.** Step 2 of the browser plan becomes "add `engine-pyodide.js` and publish the static folder to GitHub Pages", using the fast-simplification wheel from its step 0.

## Suggested order across the three plans

1. **The local app (this plan).** It has no unknowns: native code, no tokens, no Actions minutes, and Bill favors it. It covers laptops and mentor computers, where AdvantageScope runs.
2. **The browser page**, reusing this interface, for district MacBooks and other teams. Its spike is done.
3. **The Google Form**, if students without GitHub accounts still need a way to get a model into the robot code. Or if the Coarse exports don't fit through GitHub's 25 MiB browser upload, so P2's drop doesn't work for the real robots.

## What it will not do

- No Onshape API, no GitHub writes, no commits or pushes.
- It doesn't run on district MacBooks.
- It doesn't replace review: the merged pull request is still what the team's robot code uses.

## Decisions for Bill

None open. All five (go ahead, the name, preview only, who makes shortcuts, the release tag) are recorded under "Decided" at the top.
