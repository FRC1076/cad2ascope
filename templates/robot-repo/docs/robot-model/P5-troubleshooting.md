# P5. Troubleshooting

Find the message, or the symptom, and do what the right column says. Errors stop the run; warnings let it finish but should be fixed. Every message names the mate or part involved.

## Messages from cad2ascope

| Message contains | What it means | Fix |
| --- | --- | --- |
| `is not in the export. Add a mate connector named` | The `ascope_origin` connector is missing, on a suppressed part, or inside a subassembly that was exported as a single link | Add it on the drivetrain (P1 A2), turn off "Export rigid subassemblies as a single link", and export again |
| `exports as several joints (Planar, Cylindrical, Parallel, or` | A `j_` mate is a Planar, Cylindrical, Parallel, or Ball mate | Change it to a Revolute or Slider mate |
| `Change it to Revolute or Slider in Onshape` | A listed `j_` mate is Fastened (or another type that cannot move) | Change the mate type, or remove it from `cad/advantagescope.yaml` |
| `is grounded (Fixed) in Onshape` | A part that is not on the drivetrain is Fixed, so things mounted on it stop moving with their mechanism | Unfix it and mate it (P1 A3) |
| `are not mated to anything` | Some parts have no mates, so they stay stuck to the base | Mate them (Fastened is fine) or suppress them in `AdvantageScope` |
| `closed loop(s) of mates to export a tree` | Onshape cut closed loops; a mechanism may come apart when it moves | Fasten all but one joint of the loop in `AdvantageScope` (P1 A5) |
| `can move in Onshape but is not a j_ mate` | A mate moves in CAD but is frozen in the model | Expected for mates you do not animate; otherwise rename it `j_…` and add it to the config |
| `Did you mean` | A joint name in the config does not match any mate | Fix the spelling in `cad/advantagescope.yaml` or in Onshape |
| `turns, so its signal must be in rad` | A joint and its signal disagree on units | Use `rad` for Revolutes and `m` for Sliders under `signals` |
| `has no mate limits` | A `j_` mate has no limits | Set limits on the mate in Onshape |
| `was exported outside its own mate limits` | The robot was not at `ascope_zero` when it was exported | Pose at `ascope_zero` and export again |
| `Drop one Onshape export at a time` | More than one zip is in `cad/drops/` | Delete the extra zips on your branch and push |
| `over mesh.triangle_budget` | The model is too detailed to load fast | Add patterns to `mesh.exclude_names`; `manifest.json` lists the largest parts |
| `Robot code changes needed` | A mechanism was added or removed | Do [P3](P3-add-mechanism.md) |
| `probably a robot simulator, is already using port` | `cad2ascope drive` can't start, because another program, usually a robot simulator or another drive, already serves NetworkTables on this computer | Close that program (or the other drive window) and run the drive again |
| `No gamepad found` | The drive didn't find a gamepad when it started, or it was unplugged | Plug the gamepad in; the drive picks it up without restarting. Or click the drive window and use the keyboard (P4) |
| `needs the drive extra` | This install of cad2ascope doesn't have the gamepad and NetworkTables packages | Run the command it prints, which adds them. On the check page, a mentor starts the app with the install command the page shows |

## Symptoms

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| The sweep log spins the robot, but no mechanism moves | `ComponentPoses` was not added to the robot as a Component in the 3D Field. Less often, AdvantageScope's custom assets folder holds an older build with no moving components | Drag `ComponentPoses` onto `RobotPose` and set its type to **Component** (P4). If it still doesn't move, check that the custom assets folder is the latest build, and that the build summary listed the moving components |
| The 3D Field shows no robot after switching between the sweep log and a drive | The tab was set up with a sweep log from cad2ascope v0.2.0 or earlier, whose entries were not under **NT** | Remove the robot from **Poses** and set it up again from the entries under **NT** in the sidebar (P4). Rebuild to get a new sweep log with the matching names |
| In a drive (`cad2ascope drive`), the robot moves but no mechanism does | The same missing step: `ComponentPoses` is not on the robot as a Component. Or the triggers are moving a different mechanism than the one you watch | Drag `ComponentPoses` onto `RobotPose` and set its type to **Component** (P4). Check which mechanism the drive window says is picked; the bumpers (or 1 to 9) change it |
| In a drive, AdvantageScope shows nothing new | It is not connected, or it is connected to a robot instead | In AdvantageScope choose **File > Connect to Simulator**; the drive window says "AdvantageScope: connected" when it works |
| In a drive, the keyboard does nothing | The drive window is not in front | Click the drive window first. A gamepad works with any window in front |
| A mechanism does not move | Its mate has no `j_` prefix, is not in the config, or rides on a grounded part | Check the run's warnings; rename the mate and add it to the config |
| A mechanism moves the wrong way | CAD and code disagree on direction | Set `direction: -1` for that joint |
| A mechanism is offset at zero | The export was not made at `ascope_zero`, or code zero differs from CAD zero | Re-export from `ascope_zero`, or set `zero_offset_deg` / `zero_offset_m` |
| A mechanism comes apart when it moves | A closed loop was cut by Onshape | Fasten all but one joint of the loop (P1 A5) |
| Zero-pose check is not Pass | A component would jump when poses are published | Pose at `ascope_zero`, export again, and upload the new zip |
| Model loads slowly or parts are missing | Too many triangles, or small parts dropped | Tune `mesh.triangle_budget`, `mesh.exclude_names`, `mesh.keep_detail` |
| A camera moved a lot in the report | The `cam_` connector or the camera mount changed in CAD | Check with the vision lead before merging |
| The pull request fails `./gradlew test` | A joint or signal changed | Do [P3](P3-add-mechanism.md) |

## Emails from the robot model form

Only if your team uses the form (P2, step 2B). A "build failed" email quotes one of the messages above.

| Email subject | What it means | Fix |
| --- | --- | --- |
| `we could not use your file` | The upload was not one zip with a `.urdf` inside, or was too big. The email says which. Nothing reached GitHub | Upload the zip Onshape downloaded (URDF, GLTF, Coarse), unchanged |
| `not sent` | Your address is not on the form's list of team members | Ask a mentor to add it |
| `build failed` | cad2ascope stopped with one of the messages above | Fix it in Onshape and submit again |
| `robot code test failed` | The model built, but the robot code's tests failed with it | Forward the email to a programmer |
| `something went wrong` | The form could not send the zip to GitHub | Tell a mentor the submission number; they check the script's Executions page |
| `no result` | The build did not report back within an hour | Tell a mentor the submission number; they check Actions in the robot repo |

## Only for the Onshape API route (set aside for now)

These come only from the route that exports with an API key, which teams do not use yet.

| Message contains | What it means | Fix |
| --- | --- | --- |
| `has no Versions yet` | The document has no Version to export | Create a Version, or run with the workspace box ticked for a preview |
| `There is no Version named` | The Version name typed in Run workflow (or in the config) is wrong | Check the name in Onshape's version history |
| `rejected the API key` | The repo's Onshape key is wrong or expired | A mentor updates the repository secrets |
| `could not open the document` | Wrong URL, or the document is not shared with the key's owner | Check `robot.onshape_url`; share the document |
| `could not export the assembly as URDF` | Onshape failed to export | Fix red errors in the assembly's feature list, then make a new Version |
