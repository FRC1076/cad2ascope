# P6. Build a model in the browser

**Who:** any student, on any computer with a web browser, including a school-managed laptop where you can't install software. **When:** before you upload an export (P2), or any time you want a quick look at the CAD. **Time:** about a minute. The first time, the page also downloads Python, about 40 MB.

The cad2ascope page builds the robot's AdvantageScope model from an Onshape export, inside your web browser. It also makes preview images and a report. The export is never uploaded. You need no GitHub account, and you install nothing.

Open **https://ascope.cad2tools.org** in Chrome, Edge, Safari or Firefox. If your network blocks it, use the copy at https://cad2ascope.pages.dev.

1. **Export from Onshape** as in P2, step 1: configuration `AdvantageScope`, Named Position `ascope_zero`, **URDF**, **GLTF**, **Coarse**. Keep the zip in your Downloads folder.
2. **Pick the robot's config.** The config is the settings file that says which mates move and what the robot is called. Pick one of these:
   - **New robot.** cad2ascope makes a config from the export. This is the first choice, and the page picks it for you. Use it for a robot that has no repo or config yet, or for a quick look. Type the robot's name, such as `2027 Robot`, and pick its **Season**. Pick 2026 if the robot code uses WPILib 2026, or if you will look at the robot in AdvantageScope 2026. Every mate named `j_…` moves.
   - **Robot with a repo**: upload the robot repo's `cad/advantagescope.yaml`.
   - **A robot from the list**, if the page shows a list and your robot is in it. The page reads the config from the robot repo on GitHub. The report then says what changed since the model that the robot code uses now.
3. **Choose the export zip**, or drag it onto the page. For a new robot, review what moves first (see below). If you want more detail, such as the rows of small holes in a tube, tick **Export at full quality**. The model's files are bigger, and a slow laptop may take longer to show the robot. Then click **Build the model**. Keep the tab open and in front while it works, because a background tab runs slower. A big robot can take a few minutes.

   ![The cad2ascope page before a build. New robot is selected, the robot is named Demo Robot, and the export Demo Robot.zip is chosen. Under Review what moves, 17 mates are listed as 6 mechanisms: a climber, an elevator, an arm, 6 grabber wheels, 4 steering mates and 4 drive wheels.](images/p6-before-build.jpg)

4. **Read the result** as P2, step 4, says. Look at the preview images, the zero-pose check (it must say pass), the warnings and the full report. If the build stops, a box under the build button says what to fix. Look up the message in [P5](P5-troubleshooting.md), fix the problem in Onshape, export again, and build the model again.

   ![The result of a build of Demo Robot: the robot on a turntable, how long the build took, the zero-pose check, and 4 warnings. Under them are the buttons to download the model and the config, the steps for AdvantageScope, and the sweep log.](images/p6-result.jpg)

   ![The preview images: the robot with every mechanism at zero, then the elevator and the arm, each at its lowest and highest limit.](images/p6-previews.jpg)

5. **To look at the model in AdvantageScope**, use a computer that has AdvantageScope installed. Click **Download the model (zip)**. Then follow [P7](P7-see-model-in-advantagescope.md), which gives every step. The zip also has the sweep log, which moves every mechanism with no robot code.
6. **For a new robot**, click **Download the config** and give it to whoever owns the robot code. They edit its signals and ratios, and commit it to the robot repo as `cad/advantagescope.yaml` (P1).

## Review what moves

For a new robot, the page lists the robot's mechanisms under **Review what moves** after you choose the zip. A mechanism is one row, however many mates it has. Copies of one mate, such as `j_wheel`, `j_wheel_1` and `j_wheel_2`, share a row. Click a row to open it.

- **Compare it with the CAD.** The row says whether the mechanism slides, turns or spins freely, and how far. Open it to see what it rides on and how many parts move with it. If something is wrong, fix it in Onshape and export again.
- **Look at the rows marked Check the CAD.** They have a problem to fix in Onshape, such as a mate with no limits.
- **Answer the rows marked Question.** One motor often drives several copies, such as the wheels of an intake. Click **Yes, move them together** if it does. They get one signal in the config, so the robot code sets one value for all of them. Click **No, each has its own motor** for copies such as the steering of four swerve modules. If you don't answer, each one moves on its own.
- **For an elevator with stages**, the question is whether one motor moves them all at the same time. If it does, click **Yes, move them together**. They get one signal, which is how far the whole elevator moves, and the page divides it between the stages. If they move one after another, click **No, set each one**.
- **To link other mates**, open the row and pick the mate to follow under **Moves with**. You can link a mate that turns only to another mate that turns, and a mate that slides only to another mate that slides.
- **If a part moves the wrong way**, tick **Reverse** for it. This sets `direction: -1` in the config.

Under the list, the page names the mates that will stay still because their names don't start with `j_`.

![Review what moves, with the grabber wheels open. One motor drives all 6, so j_grabber_wheel_1 to j_grabber_wheel_5 move with j_grabber_wheel. Reverse is ticked for j_grabber_wheel_3.](images/p6-moving-parts.jpg)

Linked mates move by the same amount. If one should move further, such as a roller that turns twice as fast, type **2** in the **times as far** box next to it. This sets its `ratio` in the config. If you skip this step, you can still make the same changes in the config later.

If you export the same robot again, the page keeps your choices. If you choose another robot's export, they start over. To change something after a build, click **Change the settings**. **Back to the result** returns to the last build until you start a new one.

## Copy the robot numbers

PathPlanner and Choreo ask for the robot's mass and its moment of inertia (MOI), which says how hard the robot is to turn. After a build, the page works them out from the CAD under **Robot numbers**.

1. **Type the robot's real weight**, with bumpers and battery. If the robot isn't built yet, type the weight you are aiming for. The CAD is almost always too light, because it leaves out wiring and some parts have no material.
2. **Read the warnings.** If much of the weight isn't in the CAD, or the bumpers aren't, the turning inertia is only a rough estimate.
3. **Click Copy** next to the mass and the turning inertia, and paste each one into PathPlanner or Choreo.
4. **For simulation code**, open **Numbers for each mechanism**. It gives each mechanism's moving mass and travel, and for one that turns, its inertia about the pivot. [This guide](https://github.com/FRC1076/cad2ascope/blob/main/docs/simulation-numbers.md) shows which number goes into which WPILib input. Some need a small calculation first.

These are starting values. When the robot can drive, measure its inertia the way [PathPlanner](https://pathplanner.dev/robot-config.html) or [Choreo](https://choreo.autos/usage/estimating-moi/) describes, and use that instead.

## Check the reach and height

FRC rules limit how far a robot can reach past its frame, and how tall it can get. After a build, **Reach and height** shows the farthest and the tallest your CAD allows, with a picture of each.

1. **Type this season's limits.** The boxes start with the 2026 rules: 12 inches past the frame, 30 inches tall, and 110 inches around the frame. Your season's manual has the right numbers. For an FTC robot, the boxes start empty.
2. **Check the frame size.** The frame is every part that doesn't move, at the height of the bumpers. If it's wrong, type the real length and width, which are centered on `ascope_origin`. Put "bumper" in the name of each bumper part, so that the page leaves it out.
3. **Look at the pictures.** The words under each one say where every mechanism is. The page moves all the mechanisms together, so your robot code may never go there. If it could, set limits in the code.
4. **Fix missing limits.** A sliding mate with no limits stays where it is. Set its limits in Onshape and export again. A turning mate with no limits is tried all the way around, and the page names it if that changes an answer.

This checks the CAD, not the real robot. Cables, soft parts and parts that aren't in the CAD can reach farther. Measure the real robot before inspection.

## Check for crashes

After a build, **Check for crashes** looks for mechanisms that run into another part of the robot. It moves each one through its limits. On a big robot that can take a minute or two.

1. **Set limits first.** A mechanism with no limits in the CAD isn't checked, and the page names it. Set the limits on its mate in Onshape and export again.
2. **Click Check for crashes.** For each mechanism, the page says where it first hits something and which parts hit. You can click **Stop** at any time.
3. **Look at the pictures.** The robot is see-through, and the parts that hit are red and blue.
4. **Look at the same place in Onshape.** If the parts really hit, change the mate's limits or the part. If they don't, tell your mentor, because the check is new.

"No crash found" doesn't mean the robot is safe. The check tries 49 positions for each mechanism, one mechanism at a time, with the others where you exported them. It can't see cables or parts that aren't in the CAD, and it leaves out parts that already touch in the export. It also leaves out the parts that `exclude_names` in your config names, such as screws.

## Check your cameras

If the CAD has `cam_` connectors (P1, step 7), the page shows **Check your cameras** after a build.

1. **Type the robot's length and width**, with bumpers. If you leave them blank, the page uses 35.5 inches.
2. **Read the warnings**, if there are any. They say what the next page can't show.
3. **Click Check my cameras.** It opens [frc-camera-pose](https://github.com/mikegrundvig/frc-camera-pose), a free page by Michael Grundvig, with your cameras already placed. It shows which AprilTags each camera sees and how much of the field they cover.
4. **If you find a better spot**, move the `cam_` connector in Onshape. Changes you make on that page don't come back to the CAD.

It has the 2024 to 2026 fields. The link holds your cameras' names, positions and lenses, and the robot's size, but no CAD.

## Cameras for Systemcore's vision

Systemcore has Limelight's vision built in, and it needs to know where each camera is on the robot. If the season is 2027 and the CAD has `cam_` connectors, the page shows **Cameras for Systemcore** after a build. For PhotonVision, skip this.

1. **Compare the words with the real robot**, such as "tilted 20.0° down". They say the same as the numbers.
2. **Choose one way to use the numbers:**
   - In robot code: click **Copy** under the camera, paste the code, and change the USB number to the port the camera is plugged into.
   - On Systemcore's camera page: type the six numbers. Code replaces what is typed there, so don't use both.
3. **For a camera on a mechanism**, such as a turret, there is no code to copy, because the position changes. Robot code can use `RobotModel.CameraPoses` ([config.md](https://github.com/FRC1076/cad2ascope/blob/main/docs/config.md#cameras-in-systemcores-vision)).
4. **Check it on the real robot.** Mounts bend and get moved.

Limelight's older software used the opposite sign for left and for pitch. These numbers are for the 2027 software. Nobody has tried them on a real Systemcore yet.

## Start a driver dashboard

[Elastic](https://github.com/Gold872/elastic_dashboard) is a free dashboard for drivers. After a build of an FRC robot, **Start a driver dashboard** gives you a first layout for it: the field with your robot at its CAD size, and a gauge for each mechanism, set to its limits.

1. **Click Download the layout.** The file is `elastic-layout.json`.
2. **Open it in Elastic** with **File > Open Layout**. That replaces the layout you have open, so save yours first. If you don't see the gauges, make Elastic's window wider.
3. **Click Copy and paste the code** into `Robot.java`. Its comments say where each part goes. A gauge shows nothing until robot code sends its value. Change the values on the right to your own, in meters or degrees. For example, change `elevatorMeters` to your elevator's height.
4. **Run the robot code in simulation** and move each mechanism. If a gauge starts in the wrong place, the code's zero is different from the CAD's.

**Keep the layout with the robot code,** so that any computer can get it from the robot:

1. Put `elastic-layout.json` in the robot project's `src/main/deploy` folder, not in a folder inside it.
2. Add this to `Robot.java`:

   ```java
   // At the top of Robot.java, for WPILib 2027:
   import org.wpilib.net.WebServer;
   import org.wpilib.system.Filesystem;
   // For WPILib 2026, use these two instead:
   // import edu.wpi.first.net.WebServer;
   // import edu.wpi.first.wpilibj.Filesystem;

   // In the Robot() constructor:
   WebServer.start(5800, Filesystem.getDeployDirectory().getPath());
   ```

3. Deploy the code, or run it in simulation. In Elastic, choose **File > Download From Robot**, pick `elastic-layout`, and click **Download**. Elastic's own guide calls this menu item **Load Layout From Robot**.
4. **Click the Robot tab.** Elastic adds it, but stays on the tab you were on.
5. **Choose File > Save.** Without it, the layout is gone the next time you open Elastic.

If you change the layout in Elastic, export it and put the new file in `src/main/deploy`, or the robot keeps the old one.

A mechanism with no limits in the CAD gets no gauge. The robot's size is the frame without bumpers. Change it in the Field widget's properties if you want bumpers. The field picture is 2026's until Elastic has 2027's.

**What the page does not do.** It writes no robot code and changes nothing on GitHub. Its model is for viewing only. The robot code always uses the model that the robot repo's workflow builds from a merged pull request (P2). To change that model, do P2.

**Tips.**

- To see what a build looks like before you have an export, click **Try a small sample robot**.
- If the page says that the browser ran out of memory, export again at **Coarse**, close other tabs, and try again. On a team laptop, `cad2ascope app` opens the same page without the browser's memory limit.
- If the page says that it could not download everything it needs, check the network, then click **Try again** or build again. Your export is fine.
- The X, Y and heading boxes under the sweep log move the robot on the field, in the sweep log only. To drive the model with a gamepad, use `cad2ascope app` on a laptop (P4).
