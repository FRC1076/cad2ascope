# Plan: WPILib 2027 and Systemcore

> **Historical record.** First written on 2026-12-02, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: item 1 and the Java version of item 2 were built on 2026-12-23; see "As built" below. Bill accepted the proposals for decisions 25, 26, 27 and 29 that day. Decision 28 (vision) is open, so item 3 is not built. This note replaces pull request 30, which had the plan alone.

## As built (2026-12-23)

- **Checked again in the WPILib 2027 beta** (`v2027.1-1.0-beta`, 2026-12-19). `fields/README.md` there gives the same system: origin at the center of the field, +X toward the blue wall. There is still no 2027 field file, so cad2ascope uses the 2026 field's size for the edges and says so.
- **One place decides.** `sweep.field_for` gives a robot with `codegen.wpilib: 2027` a centered field. The sweep log, `cad2ascope drive`, the page and the app all use it. An FTC robot keeps its FTC field, whatever the WPILib year.
- **The robot starts at X 0, Y 0, heading 180**, which faces the red alliance as before. The stick still means toward red and to the left as seen from the blue driver station; `drive.py` turns that into field coordinates.
- **The page says how to read its position boxes**, in one sentence that comes from the same `Field`.
- **A note goes with every 2027 build:** which field to pick in AdvantageScope. Its 2026 field still uses the old system unless Coordinate System is set to Center/Red. AdvantageScope reads the setting, not the log, so cad2ascope can't choose it for the student.
- **Java:** `cad2ascope ci` tells the workflow which version the robot project needs, so `setup-java` now runs after it. The workflow falls back to 17 when an older release gives no answer. The Gradle 9 check in item 2 is not done.
- **Tests** (`tests/test_field_2027.py`): a 2026 sweep and drive, converted with the formula in WPILib's `fields/README.md`, land exactly on the 2027 ones.
- **Item 4:** in AdvantageScope 27.0.0-beta-1 the whole sweep log plays, so the `/Robot/ProgramStartTime` rule doesn't affect it. A 2027 robot stands at midfield on the Evergreen field with no options, and a live drive with the stick up goes to the red wall. The camera view was not compared with a real camera.
- **Item 5:** done for WPILib. CI tests the generated Java and the sweep log against `2027.1-1.0-beta`, and nothing in the templates had to change. AdvantageKit has no version for the beta yet. The visualizer compiles with its newest, 27.0.0-alpha-7, but that version calls two WPILib methods the beta removed, so a robot program should fail as it starts ([readiness-checks.md](../maintainers/readiness-checks.md) §5).

The rest of this note is the plan as it was on 2026-12-02, with the file paths and decision numbers of today.

cad2ascope already supports `codegen.wpilib: 2027` against WPILib 2027 alpha-8 (`docs/maintainers/readiness-checks.md`). This plan covers what has changed since then, and what Systemcore changes for the rest of the tool. It rests on read-only checks of four repositories on 2026-12-02. Every claim below names where it was confirmed.

## Short answer

- **One real breaking change: the field coordinate system.** WPILib moved the field origin to the field center after alpha-8. The sweep log, `cad2ascope drive`, the app's position boxes and the P4 docs all assume a corner origin, so for a 2027 robot they would put the robot in the wrong place. This is work item 1.
- **The generated Java survives everything found so far.** The renames since alpha-8 hit classes and methods cad2ascope's templates don't use. The log and NetworkTables formats are unchanged.
- **The robot-repo workflow pins Java 17.** A 2027 robot project needs Java 25. That's a one-line fix, keyed on the year.
- **Systemcore's built-in vision takes the camera pose as a `Pose3d` in robot space.** cad2ascope already has those numbers, so it can offer them in that form.
- **AdvantageScope's asset format is unchanged in v27.** The FOV rule from Phase 0 still holds.

## What changed, and where it was confirmed

### WPILib (allwpilib)

- **No release since alpha-8.** The newest tag is still `v2027.0.0-alpha-8` (2026-10-30). There are 161 commits on `main` since then. Commit 99982fd90 (2026-11-10) moves vendordeps to `"wpilibYear": "2027_beta1"`, so beta 1 is next, but it isn't tagged.
- **Field coordinates** (commit c656bb814, PR #9590, 2026-11-07, "Change the field coordinate system to 2027 standard"):
  - **New system:** the origin is the field center on the floor. +X points toward the blue alliance wall, +Y to the left, +Z up. That's a 180° turn from 2026. The commit calls it "a silently breaking change" for tools that show field poses.
  - **Layouts migrated:** every historical layout was converted, 2022 to 2026 included.
  - **Conversion** (`fields/README.md`): `x = L/2 − old_x`, `y = W/2 − old_y`, heading + 180°.
  - **Origin setting:** `Field.OriginPosition.FIELD_CENTER` is the new default.
  - **No 2027 field file yet.** The newest FRC layouts are 2026's.
- **Renames since alpha-8:**
  - `org.wpilib.math.util.Units` → `UnitConversions` (454059ce9).
  - Robot mode methods `xxxInit`/`xxxExit` → `xxxStart`/`xxxEnd` (a167efb92). These are methods like `teleopInit`.
  - **No effect on cad2ascope:** a grep of `src/cad2ascope/codegen/templates/` shows the generated code uses neither. Pose3d, Quaternion, Rotation3d, Transform3d, Translation3d and VecBuilder have no public API change. `TimedRobot.DEFAULT_PERIOD` is unchanged.
- **WPILOG, unchanged:**
  - Still version 0x0100, with microseconds in the file (`DataLog.cpp:49-51,88`; `datalog.adoc` revision 1.0).
  - The nanosecond change is in the Java API only, which `tests/test_sweep.py` already handles.
  - The Pose3d, Rotation3d, Quaternion and Translation3d struct schemas are unchanged.
- **NetworkTables, unchanged:** still NT4 (`v4.1.networktables.first.wpi.edu`) on port 5810. NT3 is gone in 2027, and `cad2ascope drive` already turns NT3 off.
- **Telemetry:** `Telemetry.log(String, T[], Struct)` is unchanged since alpha-8, so decision #8's two options both still stand.
- **Java version:** WPILib 2027 is built for Java 25 (`build.gradle:184`).

### AdvantageScope and AdvantageKit

- **Releases:** AdvantageScope `v27.0.0-beta-1` (2026-11-25) and AdvantageKit `v27.0.0-alpha-7` (2026-10-23).
- **"center-red" coordinates:**
  - **Meaning:** AdvantageScope's name for the 2027 system: origin at field center, +X away from the red wall (`docs/docs/more-features/coordinate-systems.md:17-21`). The renderer draws it with no rotation or offset (`Field3dRendererImpl.ts:680-683`).
  - **When it applies:** it is the fallback when a field's config gives no system (`Field3dController.ts:250-253`). An FRC field that isn't center-red shows a "legacy coordinate system" alert.
  - **No 2027 game field yet.** The 2026 field stays on `wall-blue`, so a 2026-convention log on the 2026 field still draws correctly in v27.
- **Robot asset `config.json`:**
  - The only change is optional translated `locales` names (`assetUtil.ts` `parseRobot`, diffed against v26.0.2).
  - Components, cameras and their defaults are unchanged.
  - `fov` is still horizontal, and the renderer still divides it by the aspect ratio (`Field3dRendererImpl.ts:962-963`). Phase 0 B5's rule still holds.
- **WPILOG reading:**
  - Still accepts only 0x0100, with microsecond timestamps (`WPILOGShared.ts:9`, `wpilogWorker.ts:224`).
  - **New:** data logged before `/Robot/ProgramStartTime` is dropped (`wpilogWorker.ts:191-194`). The sweep log has no such entry. Whether v27 then shows the whole log is the first thing to check (work item 4).
- **Connect to Simulator:** still 127.0.0.1:5810 (`hub.ts:472-473`, `NT4.ts:10`). Systemcore Diagnostics uses port 6810. The default robot address is now robot.local.
- **Log download:** from Systemcore over SFTP, with default path `/U/logs` (`ElectronConstants.ts:49-50`, `Preferences.ts:60`).
- **AdvantageKit 2027:**
  - `Logger.recordOutput(String, T...)` is unchanged (`Logger.java:1352`).
  - The package is still `org.littletonrobotics.junction`, on Java 25.
  - Logs go to `/U/logs`, and timestamps are now in nanoseconds.
  - The generated `RobotVisualizer` needs no change.
- **Nothing makes cad2ascope redundant.** There is no URDF import or Mechanism3d. AdvantageScope's docs now point people to `Mechanism2d` because component setup is "complex", which is the gap cad2ascope fills. **AdvantageScope Lite** runs on Systemcore and accepts uploaded robot assets (beta-1 notes, #411).

### Systemcore (wpilibsuite/SystemcoreTesting, LimelightVision/systemcore-os-public)

- **Status:** Systemcore is still alpha and beta, paired with WPILib alpha-7 or alpha-8. The 2027 season requires it (SystemcoreTesting discussion #364).
- **Logs:**
  - WPILOG, on a USB drive at `/U/logs`. Without a drive they go to `/home/systemcore/logs`.
  - Downloads use SFTP with user `systemcore`.
  - Open issues: #341, logs miss the drive on first boot; #423, internal storage deletes the oldest logs.
- **Built-in vision:**
  - Up to four USB cameras (`limelightsc0` to `limelightsc3`), plus Limelight cameras.
  - PhotonVision isn't built in.
  - WPILib's CameraServer and AprilTag code are moving to optional vendor libraries "in favor of the integrated Limelight pieces" (discussion #336).
- **Camera pose in robot space** (`LimelightVision.md`):
  - It is set in the web UI or in code as a `Pose3d`, for example `new Limelight(Limelight.SYSTEMCORE_USB0, new Pose3d(...))`.
  - `setCameraPose_RobotSpaceOverride(pose, flush)` can be called every loop for a camera on a turret or elevator.
  - Frames are NWU and right-handed, with camera +X the boresight, which matches cad2ascope's `cam_` convention.
  - The web UI takes meters and degrees (roll, pitch, yaw).
  - Limelight still uses its own field origins and says it will move to the unified centered system later (line 290).
- **Robot projects:**
  - The deploy target is `systemcore` and the deploy folder is `/home/systemcore/deploy`.
  - AdvantageKit needs Java 25 and moved to Gradle 9 at alpha-7.
  - Opening an old project runs an importer that makes a new 2027 project.
- **Not found:** any Systemcore issue or discussion about 3D robot models, components or mechanisms.

## Work items

Ordered by what a 2027 robot needs first.

### 1. Field coordinates for 2027 (needed before kickoff)

**What changes:** a robot built with `codegen.wpilib: 2027` uses the 2027 field system everywhere cad2ascope places it on the field.

- **`sweep.py`:**
  - `field_for` returns a centered `Field` for a 2027 FRC robot, as it already does for an FTC one.
  - For 2027, the default position is (0, 0) with heading 180°, so the robot faces the red wall as today's sweep does. `Field` gets the start heading, because a centered FRC field and an FTC field don't share it.
  - The "off the field" check then uses X in [−L/2, L/2] and Y in [−W/2, W/2] with no other change.
  - The field-size table gets a column saying which system the season uses. 2027 gets a row when WPILib publishes its field; until then the 2026 size is used, with a note, as the table already does for unknown seasons.
- **`drive.py`:** the same start position and field-edge clamp. The stick stays "up is toward the red alliance", which becomes −X in 2027 coordinates (decision #26). Recordings use the same system.
- **App:** the X, Y and heading boxes default to the right center for the model's year, with a one-line hint about which system they're in.
- **Docs:**
  - P4's "X and Y in meters from the blue corner" sentence and the drive table say which system applies to which year.
  - PLAN §6.7 and §6.8 point here.
- **Tests:**
  - A 2027 fixture's sweep and drive start at (0, 0) and face the red wall.
  - The off-field warning uses the centered bounds.
  - A 2027 pose converted with WPILib's `fields/README.md` formula lands on the 2026 pose for the same physical spot.
  - The sweep golden for the 2026 fixture doesn't change.
- **Builds on the merged FTC code (PR #29):** `sweep.py` already has a `Field` with bounds, `center`, `contains` and `clamp`, used by both the sweep log and `drive`, and `field_for(manifest)` already returns a centered field for an FTC robot. A 2027 FRC robot then needs only a centered `Field` (X −L/2 to L/2, Y −W/2 to W/2) with a centered start that faces the red wall (heading 180°, since 2027's +X points to blue). AdvantageScope's alpha-1 notes call the 2027 system unified for FRC and FTC, so this is one code path, not two.

### 2. Robot-repo workflow and Gradle task for 2027

- **Java version:** `update-robot-model.yml` pins `java-version: "17"`. A 2027 robot project needs 25. Change it to read the year from the config (`codegen.wpilib`), or have P1 tell the setup person to change it. Decision #27.
- **Gradle 9:** check that `updateRobotModel.gradle` (an `Exec` task) runs under Gradle 9 in a fresh 2027 robot project from the WPILib 2027 template. Fix it if it doesn't. This needs the 2027 GradleRIO, which isn't in allwpilib, so it waits for beta 1 or a WPILib installer.
- **HUMAN-CHECKLIST items 17 and 18:** add the Java 25 change, and note that a 2027 project made by the importer needs the cad2ascope files copied in again.

### 3. Camera poses for Systemcore's built-in vision

Only if the team plans to use Systemcore's built-in vision in 2027 (decision #28).

- **Generated code:** each camera gets a `Pose3d` beside its `Transform3d`, in the form `new Limelight(..., pose)` takes. Moving cameras get a `Pose3d` method for `setCameraPose_RobotSpaceOverride`, to call every loop. Both are the same numbers in a different type.
- **`report.md`:** each camera's pose as the web UI wants it: meters, then roll, pitch and yaw in degrees. A student can then type it in or check it.
- **Docs:** P1 step 7 and P4 say "the camera's name in your vision software" in place of "its PhotonVision name".
- **Before building it:** confirm in Limelight's docs or SDK the order the web UI applies roll, pitch and yaw in. Don't assume WPILib's order. Record where it was confirmed.

### 4. Re-check AdvantageScope v27 by hand

- **The sweep log:** open `sweep.wpilog` in AdvantageScope `v27.0.0-beta-1` on the 2026 field and on the Evergreen (center-red) field. Check the whole log plays, given the new `/Robot/ProgramStartTime` rule. If it doesn't, add that entry to the writer. Check `cad2ascope drive` with Connect to Simulator too.
- **The FOV rule:** compare a camera view with the real stream once, to confirm it still holds in v27. The source says it does.
- **readiness-checks.md:** add a v27 section with the results.

### 5. Move the pins as WPILib releases

When `v2027.0.0-beta-1` (and later the release) is tagged:
- Move `WPI_2027` in `scripts/fetch-java-deps.py`, and the AdvantageKit 2027 pin, and let CI compile every fixture against it.
- Add the 2027 field size to `sweep.py`'s table, from the new `fields/.../frc/2027-*.json`.

This is HUMAN-CHECKLIST item 18, already planned.

### 6. Docs for Systemcore (small)

- **P4:** logs come from Systemcore over SFTP (AdvantageScope's log download), from `/U/logs` on the USB drive.
- **P4:** AdvantageScope Lite on Systemcore can take the custom assets folder. Check how, then write it up.
- **P5:** a symptom row for a log with no robot moving because its poses are in the other coordinate system.

### Not needed (checked)

- **WPILOG writer:** no change. The file format and struct schemas are unchanged.
- **NetworkTables:** no protocol or port change for Connect to Simulator. `pyntcore==2026.*` speaks the same NT4.
- **Generated `RobotModel.java` and its test:** no API they use was renamed after alpha-8.
- **AdvantageScope `config.json`:** no change needed. `locales` is optional.

## Decisions

These are #25 to #29 in `docs/maintainers/DECISIONS.md`. Pull request 30 called them #23 to #27.

- **#25. What picks the field system:** `codegen.wpilib`, where 2027 means the centered system. The other choice was a separate setting.
- **#26. Drive stick direction in 2027:** up is toward the red alliance, unchanged for drivers. The other choice was to follow +X, toward blue.
- **#27. Java 25 in the robot-repo workflow:** chosen automatically from `codegen.wpilib`. The other choice was a line that P1 tells the setup person to edit.
- **#28. Vision in 2027:** Systemcore's built-in vision, PhotonVision, or both. This decides whether item 3 is built. It is the vision lead's call, and it is open.
- **#29. When to build:** item 1 now. The other choice was to wait for beta 1, which came out on 2026-12-19.
