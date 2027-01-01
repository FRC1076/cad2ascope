# AdvantageKit's 2027 vision template

> **Historical record.** First written on 2027-01-01, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: built 2027-01-01. Bill approved the guide, the formatter marks and the test with PhotonLib's beta that day.

AdvantageKit added its vision template to release `v27.0.0-beta-1` on 2027-01-01 (UTC), after PhotonVision released `v2027.0.0-beta-1`. The guide for teams is [vision-template.md](../vision-template.md).

## What the template takes

- **Each camera is a name and a `Transform3d` from robot to camera.** That is what `RobotModel.Cameras` has. `VisionIOLimelight` turns the same transform into a `Pose3d`, so the template doesn't need `RobotModel.CameraPoses`.
- **A fixed position only.** `VisionIOPhotonVision`, `VisionIOLimelight`, the simulator and the `CameraPose` log each use the transform from `VisionConstants`, and nothing updates it. Supporting a turret camera means changing the template's own code, which belongs to the team.
- **Calibration files have not changed for us.** PhotonVision replaced the library that writes them, but `resolution` and `cameraIntrinsics` have the same names. `read_calibration` reads all six sample calibrations in PhotonVision's beta source. The download is still named `photon_calibration_<camera>_<width>x<height>.json`. The camera part is PhotonVision's own ID and not the name a team gives, so cad2ascope doesn't try to match it.

## Generated Java and the template's formatter

AdvantageKit's templates, in 2026 and 2027, run a formatter called Spotless before every compile. It rewrites every `.java` and `.json` file in the project.

**Seen in the downloaded 2027 template, on a GitHub Linux computer, with cad2ascope 0.10.6 and the made-up `nested_chain` robot:**
- One build changed the layout of `RobotModel.java` and `RobotModelTest.java`, and three lines of `manifest.json`.
- Running cad2ascope again put its own layout back, so the files looked changed when the CAD had not.
- The robot-repo workflow was not affected. It builds the project before it commits, so it commits the formatted files each time.

**The fix:**
- Generated Java starts with `// spotless:off` and ends with `// spotless:on`. The templates already turn on Spotless's `toggleOffOn()`, which looks for both. In any other project they are only comments.
- `manifest.json` has `°` written directly and not as `\u00b0`. Nothing else in the file changes.
- `RobotVisualizer.java` and `SweepRobotModel.java` are not marked. cad2ascope writes them once, and then the team owns them.

With the fix, the same build leaves all three files alone.

## What was run

- **The build:** `AdvantageKit_VisionTemplate.zip` (SHA-256 `6d0a40bb…`) changed as the guide says for one PhotonVision camera, then `./gradlew test`. It passes, and neither another cad2ascope run nor another build changes a generated file.
- **The Commands v3 template:** it does not build with cad2ascope's `RobotVisualizer.java` and `SweepRobotModel.java`, which use Commands v2. Without those two files it builds, and `RobotModelTest` passes. Deleting them is not a way around it for a team, because cad2ascope writes them again when they are missing. So the guide says to use the Commands v2 template.
- **PhotonVision:** the template's classes with PhotonLib `v2027.0.0-beta-1` and its camera simulator, on a Mac. A fixed camera and a turret camera held still looked at the default field from 280 robot positions each. With two or more tags in view, the worst error was 0.0002 m and 0.001°. Every tag seen was within 43.5° of the CAD's lens direction, and the simulated camera sees 45° at most.
- **Limelight:** the position that `VisionIOLimelight` publishes for `limelightsc0` matches the CAD.

**Not run:** real cameras, a Limelight or Systemcore, and a calibration saved by the PhotonVision beta.
