# cad2ascope

Turn an Onshape robot assembly into an [AdvantageScope](https://github.com/Mechanical-Advantage/AdvantageScope) 3D robot model whose mechanisms move, plus generated WPILib Java that computes the component poses and camera transforms. Built by FRC Team 1076 Pi Hi Samurai; BSD 3-Clause, free for any team to use.

What it replaces is the manual workflow on the [AdvantageScope custom assets page](https://docs.advantagescope.org/more-features/custom-assets/): exporting each mechanism separately, converting files, and tuning `zeroedRotations` and `zeroedPosition` by trial and error. cad2ascope reads every number from the CAD instead.

## What you get

From one Onshape URDF export and a short `cad/advantagescope.yaml`:

- `assets/advantagescope/Robot_<name>/`: `model.glb`, `model_0.glb` and on, and `config.json`. Every component lines up exactly at zero; meshes are reduced to fit a triangle budget (the 1076 pilots: about 300,000 triangles, 13 to 15 MB).
- `RobotModel.java`: a `Signal` enum, `componentPoses(double[] signals)` that chains nested mechanisms (a hood on a turret), and `Cameras` / `Frames` transforms for PhotonVision, all from CAD. It depends only on WPILib geometry, not on a logging library.
- `RobotModelTest.java`, so `./gradlew test` catches a stale or broken model.
- `RobotVisualizer.java` and `SweepRobotModel.java` once, for your team to own.
- `report.md` (camera movement, warnings, sizes) and preview PNGs, ready to be a pull request body.

## Quick start

Needs [uv](https://docs.astral.sh/uv/) (no admin rights). Run from the robot repo's root.

On Windows, the setup script installs uv, Python and Git for your user only (no admin rights), fetches this release, checks for WPILib and AdvantageScope, and puts a **cad2ascope app** shortcut on the desktop. In PowerShell:
```
irm https://raw.githubusercontent.com/FRC1076/cad2ascope/v0.4.1/scripts/setup-windows.ps1 -OutFile setup-windows.ps1
powershell -ExecutionPolicy Bypass -File setup-windows.ps1
```
Re-run it with `-Check` to check without installing, or with `-Dev` from a clone of this repo to also set up for working on cad2ascope. On a Mac, `scripts/setup-mac.sh` sets up for development.

1. Prepare the assembly in Onshape. The rules are short: one Revolute or Slider mate per moving mechanism named `j_…` with limits, a mate connector `ascope_origin` on the drivetrain, `cam_<NAME>` connectors at camera lenses. See [P1 Season setup](templates/robot-repo/docs/robot-model/P1-season-setup.md).
2. Export it: right-click the assembly tab, Export, URDF with GLTF meshes.
3. Look at what was exported, and write a starter config:
   ```
   uvx --from git+https://github.com/FRC1076/cad2ascope@v0.4.1 cad2ascope inspect export.zip
   uvx --from git+https://github.com/FRC1076/cad2ascope@v0.4.1 cad2ascope init export.zip --name "1234 2027"
   ```
4. Edit `cad/advantagescope.yaml` (signal names, ratios, directions), then build everything:
   ```
   uvx --from git+https://github.com/FRC1076/cad2ascope@v0.4.1 cad2ascope run --zip export.zip
   ```
5. In AdvantageScope, choose App > Use Custom Assets Folder and pick `assets/advantagescope`.

In GitHub Actions, the [workflow template](templates/robot-repo/.github/workflows/update-robot-model.yml) takes a hand-exported zip dropped into `cad/drops/` on a branch and commits the model, code and previews back to it. No API key is needed. This is the supported route: an export takes a student about a minute.

The tool can also export straight from Onshape with a read-only API key (`cad2ascope fetch`, and the workflow's Run workflow button). That route is built and tested against a fake server but set aside for now; it has not run against the real API in a robot repo.

To just look at a CAD change, with nothing to install, open the check page in a browser: **https://cad2ascope.pages.dev** (mirror: https://frc1076.github.io/cad2ascope). Pick the robot's config, or make one for a new robot, and choose the Onshape export zip. It builds the model, previews and report inside the browser tab; the export is never uploaded. **Download the model (zip)** gives a folder to point AdvantageScope at. The model is for viewing only. Students follow [P6](templates/robot-repo/docs/robot-model/P6-check-in-browser.md).

The same page runs natively on a laptop, with no browser memory limit and a Drive button:
```
uvx --from git+https://github.com/FRC1076/cad2ascope@v0.4.1 cad2ascope app
```
It opens in your browser, works only on your computer, and builds the same model the workflow would.

To drive the model around the field in AdvantageScope with a gamepad (or the keyboard), before any robot code exists, add the `drive` extra, which brings the NetworkTables and gamepad packages:
```
uvx --from "cad2ascope[drive] @ git+https://github.com/FRC1076/cad2ascope@v0.4.1" cad2ascope drive assets/advantagescope/Robot_1076_2027
```
Then choose **File > Connect to Simulator** in AdvantageScope ([P4](templates/robot-repo/docs/robot-model/P4-view-model.md)). Starting the check page the same way, with `cad2ascope app` at the end, gives it a **Drive** button. On Linux the extra needs Ubuntu 22.04 or newer.

## Commands

| Command | What it does |
| --- | --- |
| `inspect <zip>` | Print the joints, limits and parts in an export, plus notes on grounded or unmated parts and cut loops |
| `init <zip>` | Write a starter `cad/advantagescope.yaml` |
| `build <zip>` | Build the AdvantageScope folder, `manifest.json` and `report.md`, plus the sweep log `cad/previews/sweep.wpilog` (`--sweep-log` moves it) |
| `codegen <zip>` | Write `RobotModel.java` and its test |
| `fetch` | Export through the Onshape API (keys from `ONSHAPE_ACCESS_KEY` / `ONSHAPE_SECRET_KEY`; set aside for now) |
| `run` | `--zip` (or `fetch`), then `build` and `codegen` |
| `render <folder>` | Preview PNGs and the zero-pose check |
| `sweep-log <folder>` | Write the sweep log again without rebuilding, for example with `--position X Y HEADING` to put the robot somewhere else on the field. Open it in AdvantageScope to watch every mechanism move (P4) |
| `drive <folder>` | Drive the built robot around the field live in AdvantageScope, with a gamepad or the keyboard, and move its mechanisms (`--position X Y HEADING` for the start, `--record FILE` to save a `.wpilog`). Needs the `drive` extra (above) |
| `ci` | Everything the GitHub Actions workflow runs |
| `app` | Open a page on this computer for checking an export: model, previews and report, ready for AdvantageScope. No robot code is written |

`cad2ascope <command> --help` lists the options. Errors exit 1 and say what to change in Onshape or in the config; warnings exit 0.

## Documentation

- [Student procedures](templates/robot-repo/docs/robot-model/README.md) (P1 to P5) and [printable lab sheets](templates/robot-repo/docs/robot-model/lab-sheets.html), meant to be copied into a robot repo's `docs/`.
- [Implementation plan](docs/PLAN.md) and [decisions](docs/DECISIONS.md).
- How it was verified: [Phase 0 findings](docs/phase0-findings.md) (Onshape export format, AdvantageScope's math, read from its source), [mesh reduction](docs/phase2-results.md), [API fetch](docs/phase4-notes.md), [generated code](docs/phase3-notes.md), [CI](docs/phase5-notes.md).
- [Items that still need a person](docs/HUMAN-CHECKLIST.md).

## Status

Phases 0 to 6 of the [plan](docs/PLAN.md) (code and documentation) are built and tested against synthetic robots and against real exports of 1076's 2025 and 2026 robots. The pilot runs on those robots (Phase 7) are next; what they wait on is in the [checklist of items that need a person](docs/HUMAN-CHECKLIST.md). Robot code on WPILib 2026 or 2027 is supported (`codegen.wpilib`). Until the first release tag, `main` may change; pin a commit or tag in robot repos.

## Development

```
uv sync
uv run pytest        # also compiles and runs the generated Java if WPILib is installed
uv run ruff check . && uv run ruff format --check .
```

See [CLAUDE.md](CLAUDE.md) for how the code is laid out and the rules it follows.
