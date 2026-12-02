# P4. View the robot in AdvantageScope

**Who:** anyone. **Where:** a team Windows PC, a personal device, or a mentor or faculty computer. District MacBooks do not have AdvantageScope. **Time:** 5 minutes the first time.

1. Pull the latest robot code (or download the repo), so you have the newest `assets/advantagescope` folder.
2. In AdvantageScope, choose **App > Use Custom Assets Folder** and select the repo's `assets/advantagescope` folder. You only do this once per computer.
3. Open a log file or connect to the robot or simulator.
4. Add a **3D Field** tab. Choose this season's robot model from the robot list.
5. Drag the robot's pose onto the field: the `Pose2d` or `Pose3d` the drive code logs (ask the software lead for its name).
6. Drag `RobotModel/Measured` onto that robot as its **components**. The mechanisms now move with the logged positions.
7. Optional: drag the robot pose on again as a **ghost**, and give it `RobotModel/Setpoint` as components to see where each mechanism is trying to go.
8. Camera views: in the 3D field's camera menu, each `cam_` connector appears as a fixed camera view. Compare it with the PhotonVision stream to catch a wrong mount angle.

Save the layout so the next person can skip steps 4 to 7. Where the shared layout file lives is still being decided (decision #12).

## Watch the CAD move without robot code: the sweep log

Every model update comes with `cad/previews/sweep.wpilog`, next to the preview images. It is a short log (about 20 seconds) in which the robot spins once in place at the center of the field, then each mechanism moves from its lowest to its highest limit, one at a time and then all together. It is the quickest way to check a new export: if a part comes apart or moves the wrong way here, it will do the same with the real robot code. The local check page (`cad2ascope app`) has a **Download sweep log** link for the same file.

1. Do steps 1 and 2 above, so AdvantageScope has this model.
2. Open the log: **File > Open Log(s)...** and choose `sweep.wpilog`, or drag the file onto the AdvantageScope window.
3. Add a **3D Field** tab. Drag `RobotPose` to the **Poses** section, then click its colored icon (or right-click its name) and choose this season's robot model.
4. **Don't skip this step.** Add `ComponentPoses` to that robot as a child: drag it onto `RobotPose` in the **Poses** list, then set its type to **Component**. Without it, the robot spins but no mechanism moves, because AdvantageScope has no positions for the moving parts.
5. Move through the log with the timeline at the top of the tab (click and drag on it), or play it. The `Signals` entries hold each mechanism's value at each moment.

To put the robot somewhere else on the field, change the X, Y and heading boxes on the check page, or run `cad2ascope sweep-log assets/advantagescope/Robot_1076_2027 --position 2 4 90` with your robot's folder name (X and Y in meters from the blue corner, heading in degrees), and open the new file.
