# P4. View the robot in AdvantageScope

**Who:** anyone. **Where:** any computer with AdvantageScope. AdvantageScope runs on Windows, macOS and Linux, and comes with the WPILib installer. School-managed laptops often can't install it. **Time:** 5 minutes the first time.

This procedure shows the robot's cad2ascope model in AdvantageScope, with its mechanisms moving. The first part uses the robot code's logs. The later parts show the model moving with no robot code.

1. Pull the latest robot code (or download the repo), so you have the newest `assets/advantagescope` folder.
2. In AdvantageScope, choose **App > Use Custom Assets Folder** and select the repo's `assets/advantagescope` folder. You only do this once per computer.
3. Open a log file or connect to the robot or simulator. To start the simulator, run `./gradlew simulateJava` in the robot repo, or `./gradlew run` for WPILib 2027.
4. Add a **3D Field** tab. Choose this season's robot model from the robot list.
5. Drag the robot's pose onto the field: the `Pose2d` or `Pose3d` the drive code logs (ask whoever owns the robot code for its name).
6. Drag `RobotModel/Measured` onto that robot as its **components**. The mechanisms now move with the logged positions. In the sidebar, it is in **RealOutputs** (under **AdvantageKit** when you are connected to a robot or simulator). If the robot code logs with WPILib's `Telemetry`, it is under **Telemetry**.
7. Optional: drag the robot pose on again as a **ghost**, and give it `RobotModel/Setpoint` as components to see where each mechanism is trying to go.
8. Camera views: right-click the 3D field to look through a robot camera (see [Look through a robot camera](#look-through-a-robot-camera) below). Compare it with the PhotonVision stream to catch a wrong mount angle.

To look at an export before it is merged, build its model in the browser ([P6](P6-check-in-browser.md)) and download the zip. In step 2, use the zip's `advantagescope` folder as the custom assets folder. Afterward, switch back to the repo's folder. If you do not, AdvantageScope keeps showing the model from the zip.

Save the layout so the next person can skip steps 4 to 7. Where the shared layout file lives is still being decided (decision #12).

## Watch the CAD move without robot code: the sweep log

Every model update comes with `cad/previews/sweep.wpilog`, next to the preview images. It is a short log in which the robot spins once in place at the center of the field, then each mechanism moves from its lowest to its highest limit, one at a time. It lasts 10 seconds, plus 4 seconds for each signal in the config. It is the quickest way to look at a new model. If a part comes apart or moves the wrong way in the sweep log, it will do the same with the real robot code. The cad2ascope page (P6, or `cad2ascope app` on a laptop) has a **Download sweep log** link for the same file.

[P7](P7-see-model-in-advantagescope.md) gives the steps to open the sweep log and set up the 3D Field, one click at a time.

To put the robot somewhere else on the field, change the X, Y and heading boxes on the cad2ascope page, or run `cad2ascope sweep-log assets/advantagescope/Robot_1234_2027 --position 2 4 90` with your robot's folder name (X and Y in meters, heading in degrees), and open the new file.

Where X and Y start depends on the robot:

| Robot | X and Y start at | Heading that faces the red alliance |
| --- | --- | --- |
| WPILib 2026 | The blue corner | 0 |
| WPILib 2027 (`wpilib: 2027` in the config) | The center of the field. X gets bigger toward the blue alliance. | 180 |

For a WPILib 2027 robot, pick the **Evergreen** field in AdvantageScope 2027. To use the 2026 field or an older one, first open the preferences and set **Coordinate System** to **Center/Red**. Otherwise the robot stands in a corner. AdvantageScope 2026 can't show a 2027 robot in the right place.

For a WPILib 2026 robot, pick the **2026** field and leave **Coordinate System** on **Automatic**. Don't pick Evergreen in AdvantageScope 2027: the robot would stand in the far corner, by the blue wall.

An FTC robot (`ftc: true` in the config) starts at the center of the FTC field instead, and its X and Y are measured from that center; pick this season's FTC field in the 3D Field tab.

## Drive the model with a gamepad

The sweep log moves every mechanism on a fixed script. To drive the robot around the field and move its mechanisms yourself, still with no robot code, use `cad2ascope drive`. It opens a small window that reads a gamepad (an Xbox-style one works best) or the keyboard, and sends the robot's position to AdvantageScope live, the way a robot simulator does. If your team's robot code already runs in WPILib simulation, drive that instead: it has the real controls and limits.

It needs the `drive` extra, which a mentor installs once per computer. On Linux it needs Ubuntu 22.04 or newer.

**WPILib 2027 needs a newer computer than cad2ascope does:** 64-bit Windows 11, macOS 15 or newer, or Ubuntu 26.04 ([WPILib's release notes](https://github.com/wpilibsuite/allwpilib/releases/tag/v2027.1-1.0-beta), checked 2026-12-28). You need WPILib to write and simulate robot code, but not to drive the model.

1. Start it on the built robot folder, with your robot's folder name:
   ```
   uvx --python 3.12 --from "cad2ascope[drive] @ https://github.com/FRC1076/cad2ascope/archive/refs/tags/v0.10.7.zip" cad2ascope drive assets/advantagescope/Robot_1234_2027
   ```
   The first run needs the internet. To drive without it later, such as at a competition, put `--offline` right after `uvx`.
   Or open the cad2ascope page on a laptop with the same command, but with `cad2ascope app` at the end, and click **Drive**. It starts where the X, Y and heading boxes say; the command takes `--position X Y HEADING` for the same thing. Tick **Record this drive** (or add `--record drive.wpilog` to the command) to save the drive as a log you can share or replay.
2. Do steps 1 and 2 at the top of this page, so AdvantageScope has this model.
3. In AdvantageScope, choose **File > Connect to Simulator** (then **Default** if it asks). The drive window says "AdvantageScope: connected" when it works.
4. Set up the 3D Field exactly as for the sweep log ([P7](P7-see-model-in-advantagescope.md), Part E): `RobotPose` in **Poses** with this season's robot model, and **don't skip** adding `ComponentPoses` to it as a **Component**. The entries are in the sidebar, under **NT** or, in AdvantageScope 2027, right at the top level, with the same names as in the sweep log, so a tab you set up for the sweep log works for a drive too, and the other way round.
5. Drive. The gamepad works even while AdvantageScope is in front; the keyboard works only while the drive window is in front, so click it first.

   The drive window shows whether AdvantageScope is connected, which gamepad it found, the speed range, the picked mechanism and its value, and where the robot is. It also lists the controls.

   ![The drive window for Elevator Robot. AdvantageScope is connected, no gamepad is plugged in so the keyboard is used, the elevator is picked at 0.650 m, and the controls are listed for the gamepad and the keyboard.](images/p4-drive-window.png)


| Action | Gamepad | Keyboard |
| --- | --- | --- |
| Drive across the field (field-relative, like swerve: up on the stick is always toward the red alliance, in every season) | Left stick | W A S D |
| Turn in place | Right stick, left and right | Q and E |
| Pick which mechanism to move | Left and right bumpers | 1 to 9 |
| Move the picked mechanism down or up | Left and right triggers | Down and Up arrows |
| Put every mechanism back at the export pose | A | Z |
| Put the robot back at its start | B | R |
| Slower or faster speed range | D-pad left and right | `-` and `=` |

The top speed is 4 m/s (1.5 m/s for an FTC robot) and 360°/s at full stick. Each step down the speed range halves both, to 1/2, 1/4 and 1/8, for small, careful moves such as lining up with a field element. A mechanism crosses its whole range in 2 seconds at full trigger and stops at its mate limits; the robot stops at the field edges. Close the drive window, or press Esc, to stop.

## Look through a robot camera

Each `cam_NAME` connector in the CAD becomes a fixed camera view named `NAME`, the same name PhotonVision uses. This works with robot code, the sweep log, or a drive.

1. Set up the 3D Field as above, with the robot and its `ComponentPoses` (or `RobotModel/Measured`).
2. Right-click the field view, and let go without moving the mouse (a right-click drag pans the view instead). The menu lists **Orbit Field**, **Orbit Robot**, the **Driver Station** views, and then this robot's cameras.
3. Pick the camera, for example **driver_cam**. Play the log, or drive: the view moves with the robot.

If the camera is not in the menu:

- AdvantageScope lists only the cameras of the **first** robot in the **Poses** list. Drag this season's robot to the top.
- The custom assets folder may be older than the export that added the camera. Pull the latest robot code (step 1 at the top).

Good to know:

- The view is fixed to the robot frame. A camera on a moving mechanism (an elevator or turret) will not follow the mechanism. To see it move, the robot code has to log the camera's place on the field, and you add that to the **Poses** list. In AdvantageScope `27.0.0-beta-2` and newer, add it as a **Camera**. In `27.0.0-beta-1` and in AdvantageScope 2026, add it as a **Camera Override**. The sweep log and the drive don't log it.
- The view's width is set so it frames the scene the way the real camera does, so you can hold it next to the camera's stream.
- If the view points the wrong way, fix the `cam_` connector in Onshape: put it on the front of the lens, with the blue Z arrow pointing out (P1 A7). If the picture is sideways or upside down, add the camera under `roll` in the config (P1 B4). `report.md` says in words which way each camera looks.
- If the config has no `view_axis: z`, the robot uses the older rule: +X out of the lens, +Z toward the top of the image.
- Each AdvantageScope window keeps its own view. Pop out a second 3D Field window to watch the field and the camera at the same time.
