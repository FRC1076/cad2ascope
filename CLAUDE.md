# CLAUDE.md: cad2ascope

`cad2ascope` is a tool for creating AdvantageScope-compatible robot models from an Onshape robot assembly. The model's mechanisms move, and cad2ascope also generates Java that computes component poses and camera transforms. It is built for FRC Team 1076 PiHi Samurai and published publicly so other teams can use it. Describe it this way in user-facing text: as a tool that creates robot models, not as something that "checks an export".

## Status

As of 2027-01-01: Phases 0 to 6 are merged (PLAN §11 has each phase's exit status), and v0.10.7 is the latest release. Later work added `cad2ascope drive`, FTC robots, the browser page and part weights; `docs/design-history/` has a note on each. Phase 7 (pilots) still needs the student's Onshape edits and team decisions. `docs/maintainers/HUMAN-CHECKLIST.md` lists what waits on a person and where to start.

**WPILib 2027 moves the field origin to the center, with +X toward blue.** `codegen.wpilib: 2027` picks that system for the sweep log, `drive` and the page; `sweep.field_for` is the one place that decides (`docs/design-history/wpilib-2027-plan.md`). Robots set to 2026 keep the blue-corner origin.

**The drop route is the supported route (Bill, 2026-11-29).** A student exports a URDF zip from Onshape and drops it in `cad/drops/`. The direct Onshape API route (`onshape.py`, `fetch`, the workflow's Run workflow button) stays in the code and its tests but is set aside: do not add features to it, and do not ask for the Onshape secrets, until Bill brings it back (PLAN §8.1, DECISIONS #17).

## Read first, in this order

1. `docs/README.md`: how the docs are organized. User docs are in `docs/` and `templates/robot-repo/docs/robot-model/`, maintainer docs in `docs/maintainers/`, and the records of how cad2ascope was built in `docs/design-history/`.
2. `docs/design-history/PLAN.md`: the original plan, frozen as a record. Sections marked "As built in Phase N" or "Proposed after Phase 0" record what changed from the original plan.
3. `docs/maintainers/DECISIONS.md`: what is decided and what is still open.
4. `docs/design-history/phase0-findings.md`: what the real Onshape export and AdvantageScope's source actually do. Most design choices rest on it.
5. `docs/maintainers/HUMAN-CHECKLIST.md`: what is blocked on a person.
5. `private/TEAM-CONTEXT.md`: facts about the team's robots, code, Onshape (including the URLs of the working copies), and machines. Not in git.
6. `spec/`: the config example and JSON schema, the camera baseline example, and a summary of AdvantageScope's asset format.

## How we work

- Each piece of work is a branch that ends in a pull request. Then **stop and wait for Bill's review**. Merge only when Bill says. (The original build went phase by phase, in the order in PLAN §11; that is now history.)
- When a change touches only a few files, show each changed file to Bill one by one before producing a bundle or a large diff.
- `docs/design-history/` is a record: do not rewrite it to match the current tool. A new feature's design goes in a new note there (for example `docs/design-history/<feature>-plan.md`), starting with the same "Historical record" line as the others; `tests/test_docs.py` checks for it. Update the user docs (`README.md`, `docs/config.md`, the student procedures) to match what is built.
- When a decision in a design note turns out wrong, say so and propose the change. Do not quietly work around it.
- Open decisions in `docs/maintainers/DECISIONS.md` are for their owners. If one blocks you, ask; do not decide it.

## Hard rules

- Never modify the team's original Onshape documents. Work only on copies Bill provides. The API key is read-only; keep it that way.
- Never commit, print, or log API keys. Read them from `ONSHAPE_ACCESS_KEY` and `ONSHAPE_SECRET_KEY`.
- This repo is public. Never commit team Onshape document URLs, document IDs, or anything else from `private/`. The `private/` folder is gitignored; keep it that way.
- Do not invent Onshape API parameters or AdvantageScope behavior. Verify against the server's OpenAPI spec (`GET /api/openapi`, which is how A1 was answered), real exports, or the AdvantageScope source, and record where you confirmed it. Check parameter limits too: `getDocumentVersions` rejects `limit` above 20.
- Nothing in the tool may need admin rights to install. Students run it from GitHub Actions or with `uv` on team laptops.

## Stack and layout

- Python 3.12, managed with `uv`. Dependencies pinned in `uv.lock`.
- Libraries: numpy, scipy, trimesh, fast-simplification, pyyaml, jsonschema, requests, jinja2. Tests with pytest. Lint and format with ruff.
- License: BSD 3-Clause, copyright "The Pioneer Robotics Developers" (contributor-owned copyright: each contributor owns what they write; `CONTRIBUTORS.md` acknowledges people who choose to be listed, and git history is the official record). Every source file we write starts with this header, in the file's comment syntax and after any `#!` or `<!doctype html>` line:
  ```
  // SPDX-License-Identifier: BSD-3-Clause
  // Copyright (c) 2026, The Pioneer Robotics Developers
  ```
  Do not put it on files that came from others (ask Keith), on golden files, or in the codegen templates: generated Java belongs to the robot repo that generates it.
- Package layout under `src/cad2ascope/`, as built:

| Module | Responsibility |
| --- | --- |
| `cli.py` | Commands: `inspect`, `init`, `build`, `codegen`, `render`, `ci`, `fetch`, `run`, `app` |
| `config.py` | Load and validate `cad/advantagescope.yaml`. A copy of the schema ships in `data/`; a test keeps it equal to `spec/` |
| `export.py` | Read a zip, folder or `.urdf`. **Every assumption about Onshape's export layout lives here**, plus `onshape_notes` (grounded, unmated, cut loops) |
| `urdf.py` | Parse standard URDF and check the tree (one root, no link with two parents) |
| `transforms.py` | 4x4 math and AdvantageScope rotation sequences (fixed axes, list order; Phase 0 B1) |
| `grouping.py` | Articulated vs frozen joints, component groups and order, T0, checks on listed joints, warning summaries |
| `cameras.py` | `cam_` and `frame_` connectors, PhotonVision calibration, the FOV rule (Phase 0 B5) |
| `connectors.py` | Put back camera, frame and origin connectors that the export left off their part (docs/design-history/connectors-plan.md) |
| `meshes.py` | Load and place meshes in robot frame; write `.glb` with normals and base-color materials |
| `moved_twice.py` | Find and put back subassemblies whose meshes the export already placed on the robot (docs/design-history/moved-twice-plan.md) |
| `reduce.py` | Filter parts, weld, per-part triangle cap, merge by color, `NOSIMPLIFY` (Phase 2) |
| `mass.py` | Mass, center of mass and inertia of the base and each component from the URDF's `<inertial>`, for simulators; uses the weights in the config's `mass.parts` and in `data/part-weights.yaml` in place of the export's; finds parts with no material |
| `wheels.py` | The wheels' lowest point and positions, measured before the meshes are simplified, for simulators |
| `ascope.py` | Write `config.json` and `manifest.json` (numbers rounded to 1e-9, inertia to 1e-12) |
| `report.py` | `report.md`: breaking-change line, camera and frame movement, baseline comparison |
| `build.py` | Ties the above together; writes nothing unless every check passes |
| `codegen/` | Jinja templates and context for `RobotModel.java`, its test, `RobotVisualizer`, `SweepRobotModel` |
| `onshape.py` | API client: export, poll with backoff, download, cache by version ID, call counter (route set aside for now) |
| `render.py` | Numpy rasterizer for preview PNGs and the zero-pose check |
| `touching.py` | The page's crash check: moves each mechanism through its limits and finds the parts it runs into (docs/design-history/crash-check-plan.md) |
| `ci.py` | The robot-repo workflow's job: drop or API, build, codegen, render, report, `$GITHUB_OUTPUT` |
| `check.py` | One check of an export (config from the repo, an upload or made from the export; build, render, report, sweep log), shared by the app and the browser page; and the download zip |
| `app.py` | `cad2ascope app`: a stdlib HTTP server on 127.0.0.1 (token and Host checks) behind the cad2ascope page in `app_static/`; builds and renders, never writes robot code (docs/design-history/local-app-plan.md) |
| `app_static/` | The page. `tokens.css` (the colors and fonts, which style nothing by themselves), `theme.css`, `mechanisms.js` and `fonts/` are the look that the cad2 tools share. cad2yaps takes them from the cad2ascope release it pins, so change them only here (docs/design-history/new-look-plan.md) |
| `web.py` | What the browser page's Pyodide worker calls: JSON and bytes in and out (docs/design-history/web-preview-plan.md) |

- `templates/robot-repo/`: the workflow, the Gradle task, and the student procedures (`docs/robot-model/`) that teams copy into robot repos.
- `web/`: the browser page's Pyodide engine and worker (`static/`), its robot list (`robots.json`), and the test page (`pyodide-test/`). `scripts/build-web.py` builds the site from them and `app_static/`; `.github/workflows/pages.yml` tests it under Pyodide in Node and publishes it to https://cad2ascope.pages.dev and GitHub Pages.

## Conventions that matter

- Robot frame is WPILib's: +X front, +Y left, +Z up, origin at frame center on the floor. All output geometry is in robot frame, so the robot-level `rotations` is `[]` and `position` is `[0, 0, 0]`.
- Component order is depth-first from the URDF root with children visited in joint-name order. It must be stable across runs.
- A joint's ratio is relative to its parent link in the URDF tree (PLAN §6.5).
- Units: meters and radians internally. Degrees appear only where AdvantageScope's `config.json` wants them.
- Every error message names the mate, part, or link, says what is wrong, and says what to change in Onshape, in words a ninth-grade CAD student understands. Errors exit non-zero; warnings exit zero. When there are many of one kind (frozen joints, default part names), summarize instead of listing each.
- The P5 troubleshooting page quotes fragments of these messages; `tests/test_docs.py` fails if a quoted fragment no longer appears in the source, so update both together.
- Output must be byte-for-byte repeatable and identical across platforms: generated Java numbers use 12 significant digits, JSON numbers 1e-9. Every text file is read and written as UTF-8, and written with `\n` line endings (`encoding="utf-8"`, `newline="\n"`); `tests/test_encoding.py` fails on a call without them, and CI runs the tests on Windows as well as Linux.

## Testing

- `uv run pytest` must pass on every pull request. Every test runs from its own temporary folder (`tests/conftest.py`), so nothing a test runs can write into this repo.
- `tests/fixtures/make_fixtures.py` builds synthetic URDF robots with independently computed `expected.json`. Treat `expected.json` as the oracle; if the generator changes, regenerate rather than editing outputs by hand.
- Golden files live in `tests/golden/<fixture>/` (`config.json`, `RobotModel.java`, `RobotModelTest.java`). After an intended change, run with `CAD2ASCOPE_UPDATE_GOLDEN=1` and review the diff before committing.
- `tests/ascope_reference.py` ports AdvantageScope's own placement math; transform tests check against it, not an assumed version.
- Generated Java is compiled with `-Werror` against real WPILib jars and its JUnit test is run (`tests/java_harness.py`). Locally it uses the WPILib installer's Maven folder (`~/wpilib/<year>/maven`); CI downloads the pinned jars with `scripts/fetch-java-deps.py` and sets `CAD2ASCOPE_REQUIRE_JAVA=1` so a missing JDK fails instead of skipping. The same tests also run against WPILib 2027 (`codegen.wpilib: 2027`, JDK 25): set `WPILIB_MAVEN_2027` and `JAVA_HOME_2027` locally, and CI sets `CAD2ASCOPE_REQUIRE_JAVA_2027=1`.
- The Onshape client is tested against a fake server (`tests/test_onshape.py`); never call the real API from tests.
- The page's list of mechanisms is clicked in Node (`tests/test_mechanisms_page.py`), which needs `node` on the PATH.
- The browser page's Python is tested natively (`tests/test_web.py`) and under Pyodide in Node (`tests/test_web_pyodide.py`), which needs a site built by `scripts/build-web.py`: set `CAD2ASCOPE_PYODIDE_SITE` to it. The Pages workflow builds one and sets `CAD2ASCOPE_REQUIRE_PYODIDE=1`. Building the site needs the fast-simplification wheel from `scripts/build-pyodide-wheel.sh`.

## Releasing

Robot repos and laptop shortcuts install a pinned release tag, never `main` (DECISIONS #15). To make a release:
1. On a branch, set the new version in `pyproject.toml` and `src/cad2ascope/__init__.py`, run `uv lock`, and change every pin to the new tag: `CAD2ASCOPE_REF` in the workflow template, `cad2ascopeRef` in the Gradle task, the `uvx --python 3.12 --from …/archive/refs/tags/vX.Y.Z.zip` commands in the README and student procedures, and the setup script's `-From` default and download link. `tests/test_release.py` fails until they all agree. (Students' commands use the release zip because a `git+https` address needs Git installed, and the internet on every run.)
2. Regenerate the golden files (`CAD2ASCOPE_UPDATE_GOLDEN=1`); only the version line in each generated Java header should change.
3. Open a pull request, and merge it when Bill says.
4. Only when Bill says, tag that merge commit (`git tag -a vX.Y.Z -m "cad2ascope X.Y.Z"`, then `git push origin vX.Y.Z`) and create a GitHub release with notes on what changed. Never move or delete a tag that has been pushed: robot repos depend on it.

## Definition of done for a pull request

1. What the work set out to do is done and shown (test output, screenshots, or numbers).
2. Tests pass and lint is clean.
3. `docs/maintainers/DECISIONS.md` and the user docs reflect anything learned, and a new design note records the reasons.
4. The pull request description says what changed, what was verified and how, and what Bill needs to decide.
