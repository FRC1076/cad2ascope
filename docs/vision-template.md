# Use your CAD's cameras in AdvantageKit's 2027 vision template

AdvantageKit's [vision template](https://docs.advantagekit.org/getting-started/template-projects/vision-template) is a robot project that finds the robot's place on the field with cameras and AprilTags. It works with PhotonVision and with Limelight, including USB cameras plugged into Systemcore. It needs to know where each camera is on the robot. cad2ascope already has that from your CAD, so you don't have to measure it.

This page shows how to connect the two. Tuning the vision code for your robot is still your team's job.

**You need:**
- a 2027 robot project made from `AdvantageKit_VisionTemplate.zip`. Don't use the one with `CommandsV3` in its name: cad2ascope's `RobotVisualizer.java` and `SweepRobotModel.java` don't build with Commands v3 yet;
- a robot model from cad2ascope with at least one `cam_` connector, and `wpilib: 2027` in `cad/advantagescope.yaml` ([P1](../templates/robot-repo/docs/robot-model/P1-season-setup.md)).

> **A camera on a moving mechanism doesn't work with the template as it is.** The template reads each camera's position once, when the robot code starts. A camera on a turret or an elevator moves after that, so the robot's position would come out wrong. Use these steps only for cameras that are fixed to the robot.

## Steps

1. **Put the generated code in the template's package.** The template's code is in `first.robot`. In `cad/advantagescope.yaml`, set:
   ```yaml
   codegen:
     java_package: first.robot.generated
     wpilib: 2027
   ```
   Then run cad2ascope again. `RobotModel.java` goes in `src/main/java/first/robot/generated`.
2. **Use the CAD positions.** Open `VisionConstants.java`. Add this line with the other imports:
   ```java
   import first.robot.generated.RobotModel;
   ```
   Then replace each example position with one of your cameras. For a camera named `cam_front_left` in the CAD:
   ```java
   public static Transform3d robotToCamera0 = RobotModel.Cameras.FRONT_LEFT;
   ```
   The names are in `RobotModel.java`, under `Cameras`. Use `Cameras` for both PhotonVision and Limelight. You don't need `CameraPoses` here, because the template converts the position for a Limelight itself. If a camera is there as a method, such as `turret(signals)`, it is on a moving mechanism. Leave it out.
3. **Set each camera's name**, in `camera0Name` and `camera1Name`:
   - PhotonVision: the camera's name on PhotonVision's web page, with the same capital letters. Onshape's export can change capital letters, so don't copy the name from the model.
   - A USB camera on Systemcore: `Limelight.SYSTEMCORE_USB0` to `Limelight.SYSTEMCORE_USB3`, for the port it is plugged into. Add `import org.wpilib.drivers.vision.limelight.Limelight;` at the top.
   - A Limelight: the name that is set on the Limelight.
4. **Choose PhotonVision or Limelight.** In `RobotContainer.java`, find `case REAL`. The template uses Limelight there and has the PhotonVision lines just below, as comments. For PhotonVision, switch which lines are comments and import `VisionIOPhotonVision`. In simulation, the template always uses PhotonVision's simulator, so keep PhotonVision's library in the project either way.
5. **Match the number of cameras.** The template has two. If your robot has a different number, change all of these:
   - in `VisionConstants.java`: the names, the positions, the `robotToCameras` list and the `cameraStdDevFactors` list;
   - in `RobotContainer.java`: the cameras in all three places that make a `new Vision(...)`.
6. **PhotonVision only: rename the calibration files.** This is for AdvantageScope's view through the camera, and the robot code doesn't use it. PhotonVision downloads a file named like `photon_calibration_..._1280x800.json`. Rename it to the camera's name plus `Calibration.json`, such as `FRONT_LEFT Calibration.json`. Put it in the folder that `photonvision_calibrations` names in `cad/advantagescope.yaml` ([config.md](config.md#cameras)).

With a Limelight or a USB camera on Systemcore, don't also type the position on the camera's web page. The position in the code replaces it.

## Check it

1. Run `./gradlew test`. It builds the project and checks the camera positions in `RobotModel.java` against the CAD.
2. Run the robot code in simulation, and look at it in AdvantageScope. The template logs each camera's place on the field as `CameraPose`, under `Vision/Camera0`, `Vision/Camera1` and so on. Each one should be where that camera is on the robot, and point the same way.
3. On the real robot, put the robot at a spot you have measured, where a camera can see AprilTags. Compare the position that the code finds with the tape measure. Mounts bend and get moved, so the CAD is only a starting value.

If a camera points the wrong way, fix its connector in Onshape instead of changing the Java. cad2ascope writes `RobotModel.java` again every time the model is updated.

## What has been tested

Tested on 2027-01-01 with AdvantageKit `27.0.0-beta-1`, PhotonLib `v2027.0.0-beta-1` and the WPILib 2027 beta (`2027.1-1.0-beta`). These are early versions, and newer ones may change.

- **The build:** the downloaded template builds after these steps, with one PhotonVision camera, and the tests pass.
- **PhotonVision, in simulation:** a small made-up robot was put in many places on a simulated field. When its camera saw two or more tags, the template found the robot to within 1 mm.
- **Limelight:** the template sent the camera position from the CAD to the right camera name. What the camera does with it was not tested.
- **Not tested yet:** real cameras, a real robot, and a calibration file saved by the PhotonVision 2027 beta.
