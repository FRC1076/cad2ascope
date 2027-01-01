# What needs a person

Status as of 2027-01-01. The latest release is v0.10.7. Everything below needs a person: an action, a check on a real computer, or a decision.

**Exporting by hand is the supported route (Bill, 2026-11-29).** A student exports a URDF zip from Onshape and drops it in `cad/drops/`. The direct Onshape API route is set aside, so the items that only it needed are under "Deferred" at the end and block nothing.

## Where to start

Most items wait on items 1 and 2. The Onshape edits on the 2026 copy unblock:
- a student updating the model from a MacBook browser (5);
- the full robot-code wiring (6);
- the sweep check (7);
- match-log replay (8);
- the camera review (9);
- Phase 0's last two answers.

The decisions (12, 14, 16, 22, 23) can be made any time. Item 18 is done for the WPILib 2027 beta; it comes back with the next WPILib version.

## Checklist

**CAD (student and Design leads)**
- [ ] 1. Share the CAD prep sheet with the student
- [ ] 2. Make the Onshape edits on the 2026 copy
- [ ] 3. Make the Onshape edits on the 2025 copy
- [ ] 4. Approve the proposed CAD conventions (PLAN §4 C1 to C4)

**Robot repo and robot code (Bill and Software lead)**
- [ ] 5. Have a student update the model from a MacBook browser by dropping a zip (P2); the drop route already passes when pushed with git
- [ ] 6. Wire the visualizer into a branch of the 2026 robot code; the hood alone already works
- [ ] 7. Run the joint sweep in simulation and watch it; the hood alone already passes
- [ ] 8. Replay 2026 match logs with the model
- [ ] 9. Review the 2026 camera comparison with the vision lead

**Checks on a team laptop**
- [ ] 10. Load the model in AdvantageScope on a team laptop and time it
- [ ] 11. Have a new student follow P2 and P4 without help
- [ ] 20. Drive the elevator robot with a gamepad in AdvantageScope (`cad2ascope drive`): Mac done 2026-12-02; a team Windows laptop left
- [ ] 21. Pilot the cad2ascope page in the browser (P6) on a district MacBook and a team Windows laptop on school Wi-Fi

**Decisions**
- [ ] 12. Software lead: open decisions #5, #6, #7, #8, #12
- [ ] 23. Vision lead: which vision the 2027 robot uses (decision #28)
- [ ] 14. Bill: plan doc or `PLAN.md` as the source of truth (decision #16)
- [x] 15. Bill: say when to create the first release tag (`v0.1.0`, done 2026-11-30)
- [ ] 16. Bill: agree to the camera FOV rule (decision #14); the mismatch is reported upstream
- [ ] 22. Bill: which robots go in the browser page's list, and whether those repos can be public (web-preview-plan, decision 4)

**At and after the 2027 kickoff**
- [ ] 17. Set up the 2027 robot repo with `wpilib: 2027` under `codegen`
- [ ] 18. Ask for the WPILib 2027 pins to be updated: WPILib is on the beta (done 2026-12-23), and so is AdvantageKit (done 2026-12-27); next, a newer beta or the release

**Deferred: the Onshape API route (set aside 2026-11-29)**
- [ ] 13. Bill: decision #10 (which laptops may hold the key)
- [ ] 19. Add the Onshape secrets to a robot repo and run the workflow's Onshape route

---

## 1. Share the CAD prep sheet with the student

The general rules are in [P1, part A](../../templates/robot-repo/docs/robot-model/P1-season-setup.md#a-in-onshape-design-leads). The robot-specific steps for the 2025 and 2026 copies name the team's Onshape documents and parts, so they are not in this public repo. Bill shares that sheet with the student directly. Steps marked "check this" in it were inferred from the exports, so the student should confirm them in Onshape and report anything that differs.

## 2. Make the Onshape edits on the 2026 copy

Work only in the copy in the Onshape folder `cad2ascope` (its URL is in `private/TEAM-CONTEXT.md`, which is not in the repo).
- Unfix `fixed_turret_plate_neo` so the hood rides on the turret.
- Change the turret's Planar mate to a Revolute `j_turret`.
- Name the hood, slapdown, climber and hook mates `j_…`, with limits.
- Add `ascope_origin`, four `cam_…` connectors and `frame_turret_pivot`.
- Add the `Export` configuration, then pose at `ascope_zero` and save that Named Position.
- Export the URDF zip (P2 step 1) and send it to Bill or drop it in the test repo.

This also answers Phase 0 A7 (relations), and checks A6 (mate connectors, already answered from another export on 2026-12-01) on the pilot robot. See [phase0-findings.md](../design-history/phase0-findings.md).

## 3. Make the Onshape edits on the 2025 copy

The elevator stages in "Three Stage w Grabber Pivot" are Planar mates.
- **Elevator:** the stages become Sliders `j_elevator_stage1/2/3`, linked with relations.
- **Pivot:** it becomes `j_grabber_pivot`.
- **Limits:** the stages and the pivot all need mate limits.
- **Also add:**
  - the origin;
  - the camera connectors (the 2025 CAD has camera mounts but no camera bodies);
  - the export configuration.

The mate table is in [phase0-findings.md](../design-history/phase0-findings.md) under A4.

## 4. Approve the proposed CAD conventions

[PLAN.md §4](../design-history/PLAN.md) C1 to C4 carry changes marked "Proposed after Phase 0", learned from the real exports:
- suppress (not hide) what the model leaves out, including game pieces;
- only the drivetrain is Fixed, and every part is mated;
- Revolute or Slider mates only, always with limits;
- Onshape cuts closed loops itself.

Bill and the Design leads own these conventions (DECISIONS #3; open as #13). Once approved, remove the "Proposed" markers and add them to the team's CAD standards.

## 5. Have a student update the model from a MacBook browser

This is the rest of Phase 5's exit check: PLAN §9 P2 working from a MacBook browser.

**Already done (2026-11-25 and 26):** in the test repo [FRC1076/cad2ascope-test-robot](https://github.com/FRC1076/cad2ascope-test-robot) (private), both drop routes pass, and its [pull request #1](https://github.com/FRC1076/cad2ascope-test-robot/pull/1) shows the five preview images. Those drops were pushed with git. See [phase5-notes.md](../design-history/phase5-notes.md). The same route passed with v0.7.2 on 2026-12-23 ([pull request #4](https://github.com/FRC1076/cad2ascope-test-robot/pull/4)), and all 17 generated files matched a build on a Mac byte for byte.

**What is left:** a student follows [P2](../../templates/robot-repo/docs/robot-model/P2-update-model.md) on a district MacBook. They export the zip from Onshape, upload it to `cad/drops/` on a new branch in the GitHub web page, and open the pull request. Note anything they get stuck on. This works best after item 2, so the export has real joints.

## 6. Wire the visualizer into a branch of the 2026 robot code

**Already done (2026-11-25):** a trial with the hood alone, on a local branch of [FRC1076/2026-Competition](https://github.com/FRC1076/2026-Competition) that was not pushed. Its six lines of wiring and what to watch for are in [phase3-notes.md](../design-history/phase3-notes.md), under "Trial on the 2026 robot code".

**After item 2**, on a branch of the 2026 code, run `cad2ascope run --zip export.zip` with the new export (or `./gradlew updateRobotModel -Pzip=export.zip`, from [updateRobotModel.gradle](../../templates/robot-repo/updateRobotModel.gradle)). Then:
- create the visualizer in `RobotContainer`;
- add `visualizer.set(Signal.X, …)` in each subsystem's `periodic()`;
- use `RobotModel.Cameras` in place of the hand-typed `PhotonConfig` transforms once item 9 agrees;
- confirm the hood direction. `direction: -1` was a guess: hood up should look up.

## 7. Run the joint sweep in simulation and watch it

Schedule `SweepRobotModel` in simulation (with `CommandScheduler.getInstance().schedule(…)`, or the Commands v3 line in [config.md](../config.md#commands-v2-or-commands-v3)) and open the log in AdvantageScope, with the custom assets folder set to `assets/advantagescope`. Every component must stay attached at its joint through its whole range (PLAN §10.3 item 3).
- **Already passes:** the hood alone.
- **Waits on item 2:** the turret, slapdown, climber and hooks.

The build already checks item 2 of §10.3 automatically, by comparing zero poses against no poses in the previews.

## 8. Replay 2026 match logs with the model

Using the branch from item 6 and AdvantageKit replay, replay real 2026 match logs. Check that the mechanisms move correctly against what happened in the match (PLAN §10.3 item 4). 2025 has no logs, so 2025 relies on item 7 only.

## 9. Review the 2026 camera comparison with the vision lead

Point `cameras.baseline` in the robot repo's config at a copy of [camera-baseline.example.yaml](../../spec/camera-baseline.example.yaml), which holds the current `PhotonConfig` values. The next build's `report.md` then compares each CAD camera against them. Anything beyond 10 mm or 1° needs a reason, traced to either the CAD or the code (PLAN §10.3 item 7).

Watch in particular:
- the non-mirrored yaws (50° vs −61°, −147° vs 140°);
- the two different rear heights.

This needs the `cam_…` connectors from item 2.

## 10. Load the model in AdvantageScope on a team laptop and time it

**Already done (2026-11-26):** on an Apple M5 Mac, AdvantageScope v26.0.2's own model loader takes about 0.16 s per robot ([readiness-checks.md](readiness-checks.md) §4). So the 10-second draft target (DECISIONS #5, PLAN §1 criterion 4) looks comfortable.

**Still needed:** a team Windows laptop, not a district MacBook. Point AdvantageScope's custom assets folder at the built model and time the load from opening the 3D tab to seeing the robot. Also check that the model looks right, including the transparent panels and bumper numbers. The built models are 13 to 15 MB ([phase2-results.md](../design-history/phase2-results.md)).

## 11. Have a new student follow P2 and P4 without help

A student who did not help build the tool runs "Update the model" and "View the robot in AdvantageScope" from the printed [lab sheets](../../templates/robot-repo/docs/robot-model/lab-sheets.html) (PLAN §10.3 item 6), after the sheets are copied into the robot repo. Note anything they get stuck on and fix the procedure.

## 20. Drive the elevator robot with a gamepad

With a gamepad plugged in, run `cad2ascope drive` on the elevator robot's built folder (P4, "Drive the model with a gamepad"), connect AdvantageScope with **File > Connect to Simulator**, drive around the field in a 3D Field tab, and raise the elevator. Do it on a Mac and a team Windows laptop, and on Linux if a team laptop runs Ubuntu 22.04 or newer. Note whether the gamepad's layout matched the table, since controllers report differently. Everything else was checked without a gamepad on 2026-12-02 (PLAN §6.8).

**Mac: done, 2026-12-02 (Bill).** With a gamepad in AdvantageScope on his Mac, it works as expected. Still to do: the same check on a team Windows laptop, using the install command in P4 (scripts/setup-windows.ps1 sets it up), and Linux if a team laptop runs Ubuntu 22.04 or newer.

## 21. Pilot the cad2ascope page in the browser

**What is done:** the page is built and published at https://ascope.cad2tools.org, with a copy at https://cad2ascope.pages.dev (docs/design-history/web-preview-plan.md, "As built"). In a Chromium browser on an M5 Mac, it built the model of the 2026 working copy (Coarse export) in 20 s and of the 2025 robot (Fine export, 101 MB) in 32 s. A student on the district network already ran the test page there (2026-12-07).

**What is left:** a CAD student who didn't help build it follows [P6](../../templates/robot-repo/docs/robot-model/P6-check-in-browser.md) on a district MacBook with a real export, and then on a team Windows laptop on school Wi-Fi (the laptop has less memory, so note the time and whether it finished). Someone opens the downloaded zip in AdvantageScope on a team PC. Note where they get stuck.

## 22. Bill: robots in the browser page's list

The page can offer robots by name and read their config from GitHub, and compare with the model the robot code uses now. It reads only public repos (raw.githubusercontent.com). Decide which robot repos go in `web/robots.json`, and which branch, once they are public; until then students upload the config file.

## 12. Software lead: open decisions

From [DECISIONS.md](DECISIONS.md):
- **#5 load-time target:** the Mac measurement is in; the team laptop measurement is item 10.
- **#6 plain commits or Git LFS:** each update adds about 13 to 15 MB.
- **#7 whether to animate swerve steering.**
- **#8 AdvantageKit `Logger` or WPILib `Telemetry` for 2027:** both work in a simulated robot program on the WPILib 2027 beta, AdvantageKit from `27.0.0-beta-1`. The generated 2027 `RobotVisualizer` uses AdvantageKit, and its header comment gives the two `Telemetry` lines to swap in ([readiness-checks.md](readiness-checks.md) §6).
- **#12 where the shared AdvantageScope layout file lives.**

## 23. Vision lead: vision in 2027 (decision #28)

Systemcore has built-in vision for up to four USB cameras. For a 2027 robot, `RobotModel.CameraPoses` has each camera's pose in the form it takes ([config.md](../config.md#cameras-in-systemcores-vision)). With PhotonVision, use `RobotModel.Cameras` as before.

**Needs a real Systemcore:** nobody has tried these poses on one. Set a camera that is both tilted and turned, then compare the 3D view on Systemcore's camera page with the CAD. The reasons are in [systemcore-cameras-plan.md](../design-history/systemcore-cameras-plan.md).

## 14. Bill: plan doc or `PLAN.md` as the source of truth (decision #16)

The [README](../../README.md) leaves open whether the living Claude Doc plan or `docs/design-history/PLAN.md` is authoritative. `PLAN.md` has had many updates through 2026-11-26 since the snapshot. Either copy those changes back into the doc, or retire the doc.

## 15. Bill: tag a cad2ascope release (decision #15): done

Decided 2026-11-29: robot repos and laptop shortcuts pin a release tag, so a later change to `main` cannot break them mid-season. `v0.1.0` was tagged on 2026-11-30, and the latest release is `v0.10.7` (2027-01-01). The workflow template, the Gradle task, the README and the student procedures all pin the latest release. CLAUDE.md, "Releasing", has the steps for the next one; each release still needs Bill's yes.

## 16. Bill: the camera FOV rule (decision #14)

AdvantageScope's docs describe a camera's `fov` as horizontal, but the renderer uses `fov / aspect` as the vertical FOV, so the view is narrower than documented. cad2ascope compensates (Phase 0 B5, in [phase0-findings.md](../design-history/phase0-findings.md)).
- **Still true** in AdvantageScope v26.0.2 and v27.0.0-beta-1 ([readiness-checks.md](readiness-checks.md) §2).
- **Reported upstream** on 2026-12-01 as [issue 597](https://github.com/Mechanical-Advantage/AdvantageScope/issues/597), which is open with no reply (2026-12-29). If AdvantageScope changes how it uses `fov`, cad2ascope's rule must change with it.

What's left is Bill's agreement to the rule.

## 17. Set up the 2027 robot repo with `wpilib: 2027`

At kickoff, follow [P1-season-setup.md](../../templates/robot-repo/docs/robot-model/P1-season-setup.md) for the 2027 robot. WPILib 2027 renamed its Java packages, so `codegen` in `cad/advantagescope.yaml` needs `wpilib: 2027`. That is the default from v0.9.0 on. In v0.8.0, a config without that line made 2026 code.

**What `wpilib: 2027` also changes:**
- **Field position.** WPILib 2027 measures from the center of the field. The sweep log, `cad2ascope drive` and the page do the same for this robot. In AdvantageScope 27, pick the Evergreen field. On the 2026 field, set Coordinate System to Center/Red in the preferences first, or the robot stands in the corner by the blue wall. Checked in 27.0.0-beta-1 on a Mac, 2026-12-23.
- **Java.** The workflow uses Java 25 by itself. Copy `update-robot-model.yml` from the release that the robot repo pins.

**Still to check:** the vision lead's decision #28. (`updateRobotModel.gradle` runs under Gradle 9 in a new 2027 robot project: [readiness-checks.md](readiness-checks.md) §6.)

## 18. Ask for the WPILib 2027 pins to be updated

cad2ascope's CI tests the generated code against the WPILib 2027 beta, `2027.1-1.0-beta` (`scripts/fetch-java-deps.py`), since 2026-12-23. It has used AdvantageKit `27.0.0-beta-1`, the first version for that beta, since 2026-12-27. The results are in [readiness-checks.md](readiness-checks.md) §5 and §6. Each time one of them has a newer version, ask Claude Code to move the pin and rerun the tests:
- **AdvantageKit publishes a newer version.** WPILib's [list of library versions](https://github.com/wpilibsuite/SystemcoreTesting#third-party-library-compatibility-by-wpilib-version) says which one goes with which WPILib.
- **WPILib publishes a newer beta or the 2027 release.** A renamed class or method then shows up in cad2ascope's CI, not in the robot code.

## Deferred: the Onshape API route

Bill set this route aside on 2026-11-29 (PLAN §8.1, DECISIONS #17). An export by hand takes a student about a minute, and the API route needs more development and setup. The code (`cad2ascope fetch`, the workflow's Run workflow button) stays and is tested against a fake server. Pick these up only if the route comes back.

### 13. Bill: decision #10

Decide which laptops may hold the local API key (draft: mentor-managed laptops only), per [DECISIONS.md](DECISIONS.md) #10. The key's owner and creation date are recorded under decision #1; rotate it each August (PLAN §5).

### 19. Add the Onshape secrets and run the workflow's Onshape route

- Add the secrets `ONSHAPE_ACCESS_KEY` and `ONSHAPE_SECRET_KEY` and the variable `ONSHAPE_BASE_URL` to the robot repo. Use the read-only key, and enter it yourself.
- Set `robot.onshape_url` in its `cad/advantagescope.yaml`, and create a Version in Onshape.
- Run the workflow once from the Actions tab. That checks the Onshape route, the Version route of Phase 4, and the export cache.
