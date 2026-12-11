# FTC robots in AdvantageScope

> **Historical record.** First written on 2026-12-02, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: items 1 and 2 are built on the `ftc-support` branch, and `codegen` warns for an FTC robot. Items 3 to 5 wait for the 2027-28 FTC control system (DECISIONS #22). Bill decided #19 to #22 in `docs/maintainers/DECISIONS.md` on 2026-12-02.

## The question

Can a team export an FTC robot from Onshape and view it on an FTC field in AdvantageScope? The model itself works as it is. The Onshape export, the `ascope_origin`, `j_` and `cam_` connectors, grouping, meshes and the `.glb` file don't depend on the program. The parts around the model assume FRC. This plan lists those parts.

## What AdvantageScope does (verified)

Sources:
- AdvantageScope `main` at commit `75ff689` (2026-11-29).
- The `default-assets-v2` release of `Mechanical-Advantage/AdvantageScopeAssets`, read on 2026-12-02.

**`isFTC` on a robot decides which fields it can be used on.**
- `parseRobot` in `src/main/assetUtil.ts` reads `isFTC` from a robot's `config.json` and defaults it to false.
- In `src/hub/controllers/Field3dController.ts`, the 3D Field filters the robot list with `robot.isFTC === isFTC`, where `isFTC` comes from the selected field.
- So a robot with `isFTC: false` doesn't appear in the robot list on an FTC field. If no robot matches, AdvantageScope lists only "KitBot".
- `isFTC` also scales the simplification radii by `FTC_MULTIPLIER = 0.25` (`src/shared/renderers/field3d/OptimizeGeometries.ts`). This rarely matters for cad2ascope, because it merges each group's parts by color into a few large meshes (phase0-findings).

**FTC field size.** All three FTC season fields in the assets release have the same size and coordinate system:
- The fields: `Field3d_20242025FTCFieldV3`, `Field3d_20252026FTCFieldV2` and `Field3d_20262027FTCFieldV1`.
- Each has `widthInches: 143.182`, `heightInches: 143.182` (3.6368 m square) and `coordinateSystem: "center-rotated"`.
- AdvantageScope's built-in FTC fields (Evergreen, Axes) are `FTC_STANDARD_FIELD_LENGTH` = 12 ft square, with `coordinateSystem: "center-red"` (`src/shared/AdvantageScopeAssets.ts`).
- For comparison, the 2026 FRC field is `wall-blue`.

**Where a pose lands on an FTC field.** Both FTC coordinate systems put the origin at the center of the field:
- `center-rotated` turns pose (x, y, θ) into (y, −x, θ − 90°) about the center (`convertFromCoordinateSystem` in `src/shared/geometry.ts`; the 3D renderer turns its WPILib coordinate group −90° about Z at position 0 in `Field3dRendererImpl.ts`).
- `center-red` uses the pose as it is, at the center.
- So (0, 0) is the field center on every FTC field, and a heading only turns the robot in place.
- Which coordinate system applies is the field's own unless the user picks one in Preferences ("automatic" is the default).

**Units.** WPILOG and NT4 `struct:Pose3d` values are meters and radians on every field. AdvantageScope's FTC Dashboard source is different: it reads `x`/`y` in inches and `heading` in radians. cad2ascope's sweep log and drive write `Pose3d`, so they stay in meters.

**Robot frame.** It is the same as for FRC: +X front, +Y left, +Z up, origin on the floor. AdvantageScope's own FTC robot, `Robot_FTCDriveBaseV2`, is a normal robot `config.json` with `isFTC: true`. So `ascope_origin` and robot frame need no change.

## The five items

### 1. Mark the model as an FTC robot (built)

- **Config:** `robot.ftc: true` in `cad/advantagescope.yaml`. The default is false. The JSON schema changes in both `spec/` and the copy in `data/`.
- **Output:** `config.json` gets `isFTC: true`, and `manifest.json` records `robot.ftc`.
- **What it changes:** the robot appears in AdvantageScope's list on FTC fields and disappears from FRC fields.
- **The key's name:** `robot.ftc` (Bill, DECISIONS #19).

### 2. Sweep log and drive on an FTC field (built)

**What changes for an FTC robot** (`robot.ftc` true in the manifest):
- **Default position:** the field center, (0, 0) at heading 0.
- **"Off the field" checks:** they use X and Y from −1.818 to 1.818 m. That's the sweep log's warning, and the drive's start check and edge stops.
- **Messages:** they say "the FTC field".

**What doesn't change:**
- `--position X Y HEADING` and the check page's X, Y and heading boxes work as before. X and Y are measured from the field center on an FTC field, and from the blue corner on an FRC field.
- FRC robots behave exactly as before, so the golden sweep log is unchanged.

**Field size:** one constant for every FTC season (Bill, DECISIONS #20). All three seasons are the same size today.

**Drive speed:** 1.5 m/s at full stick for an FTC robot, instead of FRC's 4 m/s (Bill, 2026-12-02). Turning stays at 360°/s. The drive's "up on the stick is toward the red alliance" wording comes from FRC and is unchanged.

### 3. Generated Java (future work, researched 2026-12-02)

**The problem:** the generated code won't compile in an FTC SDK project.
- `RobotModel.java`, its JUnit test, `RobotVisualizer` and `SweepRobotModel` use WPILib geometry (`Pose3d`, `Transform3d`, `Rotation3d`, `Quaternion`).
- The visualizer also uses AdvantageKit's `Logger` and `SubsystemBase`, and the sweep uses `TimedRobot`.
- The FTC SDK has none of these.

**Until then:** `codegen` warns when `robot.ftc` is true and still writes the WPILib Java (Bill, DECISIONS #21). The warning is in the command's output and, from the robot-repo workflow, in the run's warnings.

#### What an FTC project is (verified)

These facts come from `FIRST-Tech-Challenge/FtcRobotController` at `e14c2ae` (2026-09-12, SDK 12.0.0), and from the SDK's `RobotCore` and `Vision` 12.0.0 artifacts on Maven Central, read with `javap`.

- **Build:** Android Studio with the Android Gradle Plugin 8.13.2 and Gradle 9.1.0.
  - `build.common.gradle` compiles Java 8 (`sourceCompatibility JavaVersion.VERSION_1_8`), with `compileSdkVersion 30` and `minSdkVersion 24`.
  - Team code lives in the `TeamCode` module, package `org.firstinspires.ftc.teamcode`. Its `build.gradle` has no test dependencies.
- **Geometry the SDK has:** `org.firstinspires.ftc.robotcore.external.navigation` has `Pose3D`, `Position`, `YawPitchRollAngles`, `Quaternion`, `Pose2D` and `DistanceUnit`/`AngleUnit`.
  - These are data holders. `Pose3D` has only a constructor and getters, with no compose, inverse or transform.
  - So the generated code must do its own matrix and quaternion math.
- **Camera pose:** the SDK's vision library takes a camera's mount as `AprilTagProcessor.Builder.setCameraPose(Position, YawPitchRollAngles)`. That is the FTC counterpart of PhotonVision's robot-to-camera `Transform3d`.
- **Language level:** our generated `RobotModel.java` already uses only Java 8 features: an enum, nested static classes, arrays and the ternary operator. No records, `var` or `List.of`. The language level is not the obstacle; the WPILib types are.
- **Logging:**
  - AdvantageScope's docs list no official FTC logger.
  - FTC teams use third-party WPILOG writers, which log a `struct:Pose3d[]` from seven doubles per pose. Examples are KoalaLog, corbelsflightlog (whose core module has no dependencies), and the Mona Shores FTC team's own writer in their `biobuzz` repo.
  - biobuzz (PR 294, 2026-10-31) already moves CAD components in AdvantageScope from an FTC match log, with its own Onshape script and its own pose math in TeamCode. It is a useful reference for what an FTC team needs.

#### What FTC codegen would need

1. **A dependency-free `RobotModel`.**
   - **Math:** the same kinematics as today, with 4×4 matrices or quaternion plus translation in plain `double` arrays.
   - **Output:** `componentPoses(double[] signals)` returns each component as seven doubles (x, y, z, qw, qx, qy, qz), in AdvantageScope's `Pose3d` struct order, so any WPILOG or NT4 writer can log it as `struct:Pose3d[]`.
   - **Byte helper:** an optional one that packs those seven doubles little-endian, 56 bytes per pose, for writers that take raw struct bytes.
   - **Scope:** this also works under OnBotJava, the FTC SDK's browser editor, because it imports nothing.
2. **Cameras and frames in FTC's types.**
   - **Cameras:** for each `cam_` connector, a `Position` (inches or meters via `DistanceUnit`) plus a `YawPitchRollAngles` ready for `setCameraPose`.
   - **Frames:** `frame_` connectors could use the same pair, or plain arrays.
   - **Needs checking:** FTC's camera-pose angle convention against the FTC docs and a real camera before it is built. It differs from WPILib's, and getting it wrong rotates every AprilTag fix.
3. **A JUnit 4 test** in place of the JUnit 5 one.
   - TeamCode has no test setup, so P1 would tell teams to add `testImplementation 'junit:junit:4.13.2'` to `TeamCode/build.gradle`.
   - JUnit 4 runs as a plain local unit test with no Android device or plugin. biobuzz runs its tests this way.
4. **FTC versions of the two helpers:**
   - **Visualizer:** logger-agnostic, handing the pose array to whatever the team logs with.
   - **Sweep:** a `@TeleOp` OpMode that steps each signal through its range, in place of `SweepRobotModel`'s `TimedRobot`.
5. **Config and paths.**
   - **New key:** a `codegen.target: ftc` key, or `robot.ftc` alone.
   - **Defaults:** `java_package: org.firstinspires.ftc.teamcode.generated` and outputs under `TeamCode/src/main/java/org/firstinspires/ftc/teamcode/generated/`.
6. **Tests here.** The generated FTC Java needs a compile check in this repo, as the WPILib output has today.
   - **Dependency-free output:** `javac --release 8` plus JUnit 4 compiles and runs it, with no Android SDK.
   - **Using `Position`/`YawPitchRollAngles`:** compile against `RobotCore-12.0.0.aar`'s `classes.jar` from Maven Central.
7. **The robot-repo workflow (item 5):** it follows once the Java exists.

#### Other ways, not recommended

- **Using WPILib's `wpimath` jar inside TeamCode.**
  - **Why it might work:** corbelsflightlog's optional `-wpilib` module depends on WPILib geometry, so it may work.
  - **Why not:** whether `wpimath` loads cleanly on the Control Hub's Android is unverified. It is a large dependency for a few transforms.
- **Waiting for Systemcore.**
  - **The plan:** FTC moves to Systemcore (with a companion MotionCore) in 2027-28, per secondary sources. AdvantageScope 2027 already supports the Center/Red coordinate system that "FTC fields starting in 2027-2028" use.
  - **What would follow:** if FTC teams on Systemcore write WPILib Java, today's `codegen.wpilib: 2027` output may serve them with little change.
  - **What isn't known:** FIRST hasn't published, in anything checked here, what software FTC teams run on Systemcore. The Android FTC SDK reportedly stays legal for some years after.
  - **So:** both targets may matter. A dependency-free FTC output covers the Android SDK now.

**Decided (Bill, 2026-12-02, DECISIONS #22):** wait for the 2027-28 FTC control system before building FTC codegen. Revisit when FIRST publishes what FTC teams program Systemcore with: if it is WPILib Java, check whether `codegen.wpilib: 2027` output works as it is; if teams stay on the Android SDK, build the dependency-free version above. Which logger to document for FTC teams waits with it.

### 4. Live data from an FTC robot (needs research)

**The limit:** AdvantageScope's FTC Dashboard source accepts a robot pose only as separate `x`, `y` and `heading` values (AdvantageScope docs, 3D Field). It has no struct format, so it can't carry `Pose3d[]` component poses. Live mechanism motion from an FTC robot needs another way to log.

**What to research:**
- Which logging libraries FTC teams use that write WPILOG or publish NT4 structs. Found so far: KoalaLog, corbelsflightlog, and team-written writers like biobuzz's. See item 3.
- Whether one of them is common enough to target.

**Not affected:** the sweep log and `cad2ascope drive` don't depend on this. They work on an FTC field today with items 1 and 2.

### 5. Robot-repo workflow and Gradle task (future work)

`templates/robot-repo/` assumes an FRC GradleRIO project:
- the folder layout, `src/main/java/frc/robot/generated`;
- the Gradle task;
- the workflow's paths.

An FTC SDK project (TeamCode module) is laid out differently. This waits for item 3, because the workflow's main job is to place the generated Java.

## What an FTC team can do with items 1 and 2

1. Export the robot from Onshape as described in P1 and P2.
2. Set `robot.ftc: true`.
3. Build with `cad2ascope build`, or with the check page (`cad2ascope app`).
4. View it in AdvantageScope on an FTC field:
   - with the sweep log, which centers the robot on the FTC field;
   - or with `cad2ascope drive`.

Skip `codegen` and the robot-repo workflow until items 3 and 5 exist.
