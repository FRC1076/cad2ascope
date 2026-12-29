# Plan: camera poses for Systemcore's built-in vision

> **Historical record.** First written on 2026-12-28, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: part 1 (branch `systemcore-camera-poses`) and part 2 (branch `systemcore-camera-page`) are built, waiting for review. This is item 3 of [wpilib-2027-plan.md](wpilib-2027-plan.md). Bill approved building it on 2026-12-28, before the vision lead decides what our team uses (decision 28, still open), because other teams use cad2ascope and nothing changes for teams on PhotonVision.

## Why

Systemcore runs Limelight's vision for up to four USB cameras. It needs to know where each camera is on the robot, as a `Pose3d` in robot code or as six numbers on its web page. cad2ascope already has those numbers from the CAD, as a `Transform3d`, which is what PhotonVision takes.

## Part 1: the generated code

With `codegen.wpilib: 2027`, `RobotModel.java` has a `CameraPoses` class beside `Cameras`:
- a camera on the robot base is a `Pose3d` constant;
- a camera on a mechanism is a method that takes `signals`, to call every loop.

Each pose is made from the transform in `Cameras`, so the two can't disagree. The generated JUnit test checks both against the CAD. A robot without cameras has no `CameraPoses`, and 2026 output does not change, because Limelight's library for Systemcore needs WPILib 2027.

**The file makes no Limelight calls.** They would stop it compiling for a team without that library. The library is also still changing: the call for a moving camera was `setCameraPose_RobotSpaceOverride(pose, flush)` in 2027.1.0, was renamed `setCameraPoseRobotSpaceOverride` in 2027.1.1 (2026-12-12), and lost its `flush` input in 2027.1.7 (2026-12-16). The lines that a team writes are in [config.md](../config.md), where they are easy to correct.

## Part 2: the page and `report.md`

After a build, the page's **Cameras for Systemcore** section shows each camera's six numbers and the same numbers in words. `report.md` has them as a table. Both are only for 2027 FRC robots that have cameras.

- **The words are there because a wrong sign is easy to miss.** Limelight changed two signs for 2027.
- **A fixed camera also gets code to copy**, with the numbers written out, because the page doesn't give a student `RobotModel.java`. The code names a USB port, and the student changes it.
- **A camera on a mechanism gets no code on the page.** One fixed pose would be wrong as soon as it moves. The page points to `RobotModel.java`.
- **Numbers are rounded** to 0.1 mm and 0.01°.
- **`manifest.json` does not change.** `systemcore.py` works from `cameras[].T`.

## What was confirmed, and where

- **Axes.** Limelight 2027 uses X forward, Y left, Z up, with camera +X out of the lens ([LimelightVision.md](https://github.com/wpilibsuite/SystemcoreTesting/blob/main/LimelightVision.md), "Coordinate systems" and the migration guide). That is the frame of a `cam_` connector. Versions before 2027 had the opposite signs for the sideways position and the pitch.
- **Order of the angles.** The 2027 plan said not to assume WPILib's order. LimelightLib 2027.1.9's source jar ([limelightlib-public](https://github.com/LimelightVision/limelightlib-public)) shows it in three places:
  - `Limelight.java` sends `getRotation().getX()`, `getY()` and `getZ()` in degrees;
  - `MsgPackReader.readPose3d` builds the poses that a camera reports with `new Rotation3d(roll, pitch, yaw)`;
  - `LimelightSim.currentCameraPose` reads the pose that robot code sent in the same way.

  So Limelight's own library uses WPILib's order, about fixed X, then Y, then Z.
- **Run against Limelight's simulator (2026-12-28).** On WPILib 2027.1-1.0-beta with Java 25, the test robot's fixed camera and its turret camera at three positions went through LimelightLib 2027.1.9 and its `LimelightSim`. The poses that came back matched the CAD. So did a camera that was rolled, tilted and turned at once. The simulator is Limelight's library on both ends, so this does not test the camera software.
- **An all-zero pose clears the override** instead of placing the camera at the robot's origin. No real camera is there.

## Not confirmed

- **A real Systemcore.** The camera software itself is not public. Someone with a Systemcore should set a camera that is both tilted and turned, and compare the web page's 3D view with the CAD. A camera with only one angle can't show a wrong order.
