# P7. See the robot model in AdvantageScope

**Who:** anyone. **Where:** any computer with AdvantageScope. AdvantageScope runs on Windows, macOS and Linux, and comes with the WPILib installer. School-managed laptops often can't install it. With a Systemcore robot, Part G needs only a web browser. **Time:** about 10 minutes the first time, and 2 minutes after that.

This procedure opens a robot model that cad2ascope built, and shows its mechanisms moving in AdvantageScope. It works for a model from the web page (P6), from a laptop (`cad2ascope run` or `cad2ascope app`), or from the robot repo (P2). You do not need robot code. A short log file, called the sweep log, moves every mechanism for you.

## Part A. Install AdvantageScope (once per computer)

1. If the computer has the WPILib installer for this season, AdvantageScope is already installed. Look for **AdvantageScope** in the Start menu (Windows), the Applications folder (Mac) or the applications menu (Linux).
2. If it is not installed, download it from the AdvantageScope releases page: https://github.com/Mechanical-Advantage/AdvantageScope/releases. Pick the file for your computer, and install it.

## Part B. Get the model folder

AdvantageScope loads robot models from a folder that you choose, called the custom assets folder. cad2ascope writes this folder. It is always named `advantagescope`, and it holds one folder for each robot, named `Robot_<name>`. Find it the way that matches where the model came from.

- **From the web page (P6):**
  1. After the build, click **Download the model (zip)**. The browser saves a zip file named `cad2ascope-Robot_<name>.zip` in your Downloads folder.
  2. Unzip it. On Windows, right-click the zip and choose **Extract All**. On a Mac, double-click the zip. On Linux, right-click it and choose **Extract** or **Extract Here**.
  3. Open the unzipped folder. The model folder is the `advantagescope` folder inside it. The sweep log is `previews/sweep.wpilog`.
- **From `cad2ascope app` on a laptop:** after the build, the page shows the path of the model folder. Click **Copy** to copy the path, or **Open folder** to open it. Click **Download sweep log** to save the sweep log.
- **From `cad2ascope run` or `cad2ascope build` on a laptop:** the model folder is `assets/advantagescope` in the robot repo. The sweep log is `cad/previews/sweep.wpilog`.
- **From the robot repo (P2):** pull the latest robot code, or download the repo from GitHub. The model folder is `assets/advantagescope`, and the sweep log is `cad/previews/sweep.wpilog`.

## Part C. Tell AdvantageScope where the model is

1. Open AdvantageScope.
2. Choose **App > Use Custom Assets Folder**.
3. Select the `advantagescope` folder from Part B, and confirm. Select the `advantagescope` folder itself, not a `Robot_<name>` folder inside it.

AdvantageScope remembers this folder. You only do this again when you want a different model. To go back to the robot repo's model after you look at a downloaded model, do Part C again and select the repo's `assets/advantagescope` folder.

## Part D. Open the sweep log

1. Choose **File > Open Log(s)...** and select `sweep.wpilog`. You can also drag the file onto the AdvantageScope window.
2. The sidebar on the left now lists the log's entries. The entries for the model are under **NT**. AdvantageScope 2027 has no **NT** group and lists them right away.

## Part E. Show the robot on the 3D field

1. Add a **3D Field** tab. Click the **+** button at the top of the window, and choose **3D Field**.
2. Pick the field for this season. An FTC robot appears only on FTC fields, and an FRC robot appears only on FRC fields. If the config says `wpilib: 2027`, or has no `wpilib` line, pick **Evergreen**: the 2026 field and older ones measure positions from a corner, so the robot would stand in the wrong place. P4 says how to use an older field.
3. In the sidebar, open **NT** if it is there, and drag `RobotPose` to the **Poses** section of the tab.
4. Click the colored icon next to `RobotPose` in **Poses**, or right-click its name. Choose the robot model. Its name is the robot name in the config, for example `2027 Robot`. AdvantageScope may start with a different robot, such as its own **KitBot**.
5. **Do not skip this step.** Drag `ComponentPoses` from the sidebar onto `RobotPose` in the **Poses** list. Then set its type to **Component**. Without this step, the robot turns, but no mechanism moves, because AdvantageScope has no positions for the moving parts.

## Part F. Watch the mechanisms move

1. Click the play button, or drag along the timeline at the top of the tab.
2. The sweep log lasts 10 seconds, plus 4 seconds for each signal in the config. The robot turns once in place at the center of the field. Then each mechanism moves from its lowest limit to its highest limit, one at a time. Parts that share a signal move together.

   ![The sweep of a robot with one elevator: the robot turns once, then the elevator carriage rises to the top of the mast and comes back down.](images/sweep-elevator-robot.gif)

   This animation shows the same motion as the sweep log. cad2ascope's preview renderer drew it, so it looks simpler than AdvantageScope.

3. Look for these problems:
   - A part that comes apart from its mechanism, or stays still when its mechanism moves.
   - A mechanism that moves the wrong way.
   - A mechanism that starts in the wrong place.

   [P5](P5-troubleshooting.md) says what causes each problem and how to fix it in Onshape or in the config.
4. To look through a robot camera, right-click the 3D field without moving the mouse, and pick the camera. P4 explains camera views.

AdvantageScope can save the tab setup as a layout, so the next person can skip Part E. Where the team keeps the shared layout file is still being decided.

## Part G. See the model in AdvantageScope Lite (Systemcore robots)

AdvantageScope Lite runs on the robot's Systemcore and opens in a web browser, so the computer needs nothing installed. That helps on a school-managed laptop. It uses the same model zip and the same sweep log.

These steps were tried with a test copy of AdvantageScope Lite 27.0.0-beta-2 on a computer. Nobody has tried them on a real Systemcore yet, so tell us what you find.

1. Connect the computer to the robot, and open the Systemcore web page. Click the **AdvantageScope Lite** card. If there is no card, ask a mentor to add the "Systemcore" file from the AdvantageScope releases page with **Add Package**. Use a new version: the 2027 betas stop working after a date.
2. Choose **File > Upload Asset**, and pick `cad2ascope-Robot_<name>.zip`, the zip from the web page (P6). Do not unzip it. If you have a model folder instead, zip the `advantagescope` folder and pick that zip.
3. Lite opens logs only from the robot, not from your computer. Unzip a copy of the zip on your computer. Put `sweep.wpilog`, from its `previews` folder, on a USB drive, in a folder named `logs`. Plug the drive into the Systemcore.
4. Choose **File > Open Log**, and pick `sweep.wpilog`. Lite looks in `/U/logs`, which is the `logs` folder on the USB drive. **App > Show Preferences** changes the folder, in the box for the robot's log folder.
5. Do Parts E and F. The steps are the same. Lite starts on the 2026 field, so pick **Evergreen**, unless the config says `wpilib: 2026`. If **Play** does nothing, click the start of the timeline, then click **Play** again. That happens when robot code is running while you open the log.

The AdvantageScope Lite that opens from the FIRST Driver Station is a different version. It has no **Upload Asset**, so you cannot add your robot model to it.

## If something is wrong

| What you see | What to do |
| --- | --- |
| The robot is not in the list in Part E, step 4 | Make sure that you selected the `advantagescope` folder in Part C, not a folder inside it or above it. Make sure that the field matches the robot: an FTC field for an FTC robot, an FRC field for an FRC robot. |
| The robot stands in a corner, not at the center of the field | The field in AdvantageScope and the robot use different positions. For a config with `wpilib: 2027`, or with no `wpilib` line, pick the **Evergreen** field (Part E, step 2). For a 2026 robot, pick the **2026** field, not Evergreen in AdvantageScope 2027, and set **Coordinate System** to **Automatic** in the preferences. The season is `wpilib` in the config, and 2027 if that line isn't there. For a new robot on the cad2ascope page, it is the **Season** box. |
| The robot turns, but no mechanism moves | Do Part E, step 5. If you did, make sure that the custom assets folder holds the newest model. |
| AdvantageScope shows an older model | The custom assets folder still points at another model. Do Part C again with the right folder. |
| AdvantageScope Lite says "Failed to open log folder", or the sweep log is missing | Make sure that `sweep.wpilog` is in a folder named `logs` on the USB drive, not at the top of the drive or in another folder. |
| AdvantageScope Lite has no **Upload Asset** | You opened the one from the Driver Station. Open it from the Systemcore web page (Part G). |
| There is no `sweep.wpilog` | Build the model again. Every build writes a sweep log. |

## Next steps

- To see the mechanisms move with the real robot code, or to drive the model with a gamepad, see [P4](P4-view-model.md).
- To put the robot somewhere else on the field in the sweep log, change the X, Y and heading boxes on the cad2ascope page. Or run `cad2ascope sweep-log assets/advantagescope/Robot_1234_2027 --position 2 4 90` with your robot's folder name. X and Y are in meters, and the heading is in degrees. P4 says where X and Y start for your robot.
