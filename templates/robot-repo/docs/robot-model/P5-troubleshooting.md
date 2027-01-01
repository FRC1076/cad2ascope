# P5. Troubleshooting

This page lists the messages and problems that you can see when cad2ascope builds a robot model. Find the message or the symptom, and do what the right column says. An error stops the build. A warning lets the build finish, but you should still fix it. Every message names the mate or part that has the problem.

## Messages from cad2ascope

| Message contains | What it means | Fix |
| --- | --- | --- |
| `is not in the export. Add a mate connector named` | The `ascope_origin` connector is missing, on a suppressed part, or inside a subassembly that was exported as a single link | Add it on the drivetrain (P1 A2), turn off "Export rigid subassemblies as a single link", and export again |
| `exports as several joints (Planar, Cylindrical, Parallel, or` | A `j_` mate is a Planar, Cylindrical, Parallel, or Ball mate | Change it to a Revolute or Slider mate |
| `Change it to Revolute or Slider in Onshape` | A listed `j_` mate is Fastened (or another type that cannot move) | Change the mate type, or remove it from `cad/advantagescope.yaml` |
| `is grounded (Fixed) in Onshape` | A part that is not on the drivetrain is Fixed, so things mounted on it stop moving with their mechanism | Unfix it and mate it (P1 A3) |
| `are not mated to anything` | Some parts have no mates, so they stay stuck to the base | Mate them (Fastened is fine) or suppress them in `AdvantageScope` |
| `in the wrong place (` | Onshape's export put some subassemblies far from where they belong, and cad2ascope moved them back | Nothing in Onshape. Look at those parts in the preview images; if one is still out of place, tell a mentor |
| `off the part` | Onshape's export seems to have left a `cam_`, `frame_` or `ascope_origin` connector off its part, and cad2ascope moved it back onto the part. The message says how far | Usually nothing in Onshape. Look through the camera in AdvantageScope (P4) to check it. If you put the connector away from its part on purpose, add it again in Onshape on a part that is right at that spot. If `ascope_origin` is named, check that the robot stands on the floor in the preview images |
| `cannot tell whether the mate connector` | The connector might be off its part, and cad2ascope can't tell. It left the connector where the export says | Check it in AdvantageScope (P4). If it is wrong, delete it in Onshape, add it again on a small part right next to it, and export again |
| `so cad2ascope cannot tell how it is turned` | A camera looks straight up or down, so nothing says where the top of its image is | Add the camera under `cameras`, `roll` in the config (P1 B4). Use `0` if the top of the image is toward the front of the robot |
| `looks steeply up` | The camera connector's blue Z arrow points up instead of out of the lens. Often the connector was placed with the older rule | Put the connector on the front of the lens again (P1 A7). If every camera on the robot was placed with the red X arrow out of the lens, set `view_axis: x` under `cameras` instead |
| `, the part its connector is on` | A camera connector is far from its part | Put it on the front of the lens (P1 A7) |
| `looks into the robot` | Most of the camera's view is blocked by the robot, often because its connector points backward | Check that the arrow points out of the lens. If a mechanism really is in front of the camera at `ascope_zero`, ignore this |
| `cameras.roll works only with` | `cameras.roll` is for the newer camera rule | Remove `roll`, or switch the robot to `view_axis: z` (P1 A7) |
| `closed loop(s) of mates to export a tree` | Onshape cut closed loops; a mechanism may come apart when it moves | Fasten all but one joint of the loop in `AdvantageScope` (P1 A5) |
| `can move in Onshape but is not a j_ mate` | A mate moves in CAD but is frozen in the model | Expected for mates you do not animate; otherwise rename it `j_…` and add it to the config |
| `Did you mean` | A joint name in the config does not match any mate | Fix the spelling in `cad/advantagescope.yaml` or in Onshape |
| `turns, so its signal must be in rad` | A joint and its signal disagree on units | Use `rad` for Revolutes and `m` for Sliders under `signals` |
| `has no mate limits` | A `j_` mate has no limits | Set limits on the mate in Onshape |
| `leave no range in which` | Mates that share a signal have limits that do not overlap, often because one of them moves the opposite way | Tick or untick **Reverse** for one of them (P6), or change its `direction` in the config. Otherwise fix the mate limits in Onshape |
| `was exported outside its own mate limits` | The robot was not at `ascope_zero` when it was exported | Pose at `ascope_zero` and export again |
| `Drop one Onshape export at a time` | More than one zip is in `cad/drops/` | Delete the extra zips on your branch and push |
| `over mesh.triangle_budget` | The model is too detailed to load fast | Add patterns to `mesh.exclude_names`; `manifest.json` lists the largest parts |
| `Robot code changes needed` | A mechanism was added or removed | Do [P3](P3-add-mechanism.md) |
| `probably a robot simulator, is already using port` | `cad2ascope drive` can't start, because another program, usually a robot simulator or another drive, already serves NetworkTables on this computer | Close that program (or the other drive window) and run the drive again |
| `No gamepad found` | The drive didn't find a gamepad when it started, or it was unplugged | Plug the gamepad in; the drive picks it up without restarting. Or click the drive window and use the keyboard (P4) |
| `The robot name is too long` | On the cad2ascope page (P6), the name typed for a new robot is over 60 characters | Use a shorter name, like `2027 Robot` |
| `The browser ran out of memory` | The cad2ascope page (P6) used all the memory that the browser gives a tab | Export again at **Coarse**, close other tabs, and build the model again. Or use `cad2ascope app` on a team laptop |
| `needs the drive extra` | This install of cad2ascope doesn't have the gamepad and NetworkTables packages | Run the command it prints, which adds them. On the cad2ascope page, a mentor starts the app with the install command the page shows |
| `cad2ascope found no WPILib command library` | The robot project has neither Commands v2 nor Commands v3 in its `vendordeps` folder, so cad2ascope wrote two files for Commands v2 | If the robot code uses Commands v3, add that library. Then delete `RobotVisualizer.java` and `SweepRobotModel.java`, and run cad2ascope again |
| `has both Commands v2 and Commands v3` | Both library files are in `vendordeps`, and WPILib allows only one | Remove the one that the robot code doesn't use, and do what the message says |
| `The project has Commands v` | The project changed from one version of commands to the other, and your team's `RobotVisualizer.java` or `SweepRobotModel.java` is still for the old one | Copy any code your team added to those files. Delete the files that the message names, run cad2ascope again, and put your code back |

## Symptoms

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| The sweep log spins the robot, but no mechanism moves | `ComponentPoses` was not added to the robot as a Component in the 3D Field. Less often, AdvantageScope's custom assets folder holds an older build with no moving components | Drag `ComponentPoses` onto `RobotPose` and set its type to **Component** (P4). If it still doesn't move, check that the custom assets folder is the latest build, and that the build summary listed the moving components |
| The robot stands in a corner of the field, or off it, when it should be at the center | WPILib 2027 measures field positions from the center of the field, and 2026 from the blue corner. The robot and the field in AdvantageScope use different ones | For a config with `wpilib: 2027`, pick the **Evergreen** field in AdvantageScope 2027, or set **Coordinate System** to **Center/Red** in the preferences. For a 2026 robot, pick the **2026** field, not Evergreen in AdvantageScope 2027, and set **Coordinate System** to **Automatic**. If the robot code uses WPILib 2027, check that the config says so. For a new robot on the cad2ascope page, set **Season** and build again |
| The 3D Field shows no robot after switching between the sweep log and a drive | The tab was set up with a sweep log from cad2ascope v0.2.0 or earlier, whose entries were not under **NT** | Remove the robot from **Poses** and set it up again from the entries under **NT** in the sidebar (P4). Rebuild to get a new sweep log with the matching names |
| In a drive (`cad2ascope drive`), the robot moves but no mechanism does | The same missing step: `ComponentPoses` is not on the robot as a Component. Or the triggers are moving a different mechanism than the one you watch | Drag `ComponentPoses` onto `RobotPose` and set its type to **Component** (P4). Check which mechanism the drive window says is picked; the bumpers (or 1 to 9) change it |
| In a drive, AdvantageScope shows nothing new | It is not connected, or it is connected to a robot instead | In AdvantageScope choose **File > Connect to Simulator**; the drive window says "AdvantageScope: connected" when it works |
| `uvx` is not recognized in PowerShell | The window was open before uv was installed, or uv's folder is not on your PATH | Open a new PowerShell window and try again. If that doesn't help, run `setup-windows.ps1` again, then open another new window |
| On Windows, a drive ends right away with no window, or prints `Windows fatal exception` | A package that the drive uses crashed. In cad2ascope 0.10.5 and older, this happens when Windows has an old copy of a Microsoft file, `msvcp140.dll` | Ask a programmer to update cad2ascope. If it still happens, send them everything that the window printed |
| In a drive, the keyboard does nothing | The drive window is not in front | Click the drive window first. A gamepad works with any window in front |
| A mechanism does not move | Its mate has no `j_` prefix, is not in the config, or rides on a grounded part | Check the run's warnings; rename the mate and add it to the config |
| A mechanism moves the wrong way | CAD and code disagree on direction | Set `direction: -1` for that joint. [P3](P3-add-mechanism.md#match-the-codes-zero-and-direction-to-the-cads) shows how to check it |
| A mechanism is offset at zero | The export was not made at `ascope_zero`, or code zero differs from CAD zero | Re-export from `ascope_zero`, or set `zero_offset_deg` / `zero_offset_m` |
| A mechanism comes apart when it moves | A closed loop was cut by Onshape | Fasten all but one joint of the loop (P1 A5) |
| Zero-pose check is not Pass | A component would jump when poses are published | Pose at `ascope_zero`, export again, and upload the new zip |
| Tubes look dented, or round parts look jagged | The model has too few triangles for the robot | Set `mesh.triangle_budget` to `500000` or more in `cad/advantagescope.yaml`, or tick **Export at full quality** on the cad2ascope page. Keep the Onshape export at **Coarse**: Medium makes this worse |
| Colors look faded: black parts are grey, purple looks lavender | The model was made with cad2ascope 0.10.3 or older, which wrote colors too light for AdvantageScope. The pictures in the report looked right | Ask a programmer to update cad2ascope, then upload your export again to rebuild the model |
| White parts are dark grey | The model was made with cad2ascope 0.10.4 or older, which didn't know how Onshape marks a pure white part | Ask a programmer to update cad2ascope, then upload your export again to rebuild the model |
| Model loads slowly or parts are missing | Too many triangles, or small parts dropped | Tune `mesh.triangle_budget`, `mesh.exclude_names`, `mesh.keep_detail` |
| A camera moved a lot in the report | The `cam_` connector or the camera mount changed in CAD | Ask whoever owns the cameras to check it before merging |
| The pull request fails `./gradlew test` | A joint or signal changed | Do [P3](P3-add-mechanism.md) |

## Only for the Onshape API route (set aside for now)

These come only from the route that exports with an API key, which teams do not use yet.

| Message contains | What it means | Fix |
| --- | --- | --- |
| `has no Versions yet` | The document has no Version to export | Create a Version, or run with the workspace box ticked for a preview |
| `There is no Version named` | The Version name typed in Run workflow (or in the config) is wrong | Check the name in Onshape's version history |
| `rejected the API key` | The repo's Onshape key is wrong or expired | A mentor updates the repository secrets |
| `could not open the document` | Wrong URL, or the document is not shared with the key's owner | Check `robot.onshape_url`; share the document |
| `could not export the assembly as URDF` | Onshape failed to export | Fix red errors in the assembly's feature list, then make a new Version |
