# cad2ascope

cad2ascope is a utility that makes it faster and easier to turn an [Onshape](https://www.onshape.com) robot assembly into an [AdvantageScope](https://github.com/Mechanical-Advantage/AdvantageScope) 3D robot model whose mechanisms move. It also produces generated [WPILib](https://docs.wpilib.org) Java that computes the component poses and camera transforms.

AdvantageScope is a great tool for visualization and simulation, but the manual workflow on the [AdvantageScope custom assets page](https://docs.advantagescope.org/more-features/custom-assets/) can be time-consuming and error prone: exporting each mechanism separately, converting files, and tuning `zeroedRotations` and `zeroedPosition` by trial and error. cad2ascope reads every number from the CAD instead.

By default, cad2ascope produces a [WPILog](https://docs.wpilib.org/en/stable/docs/software/telemetry/datalog.html) that rotates the robot model 360 degrees, then runs each mechanism in the robot to its limits and back. This is useful for early validation of robot CAD ([how to open it in AdvantageScope](templates/robot-repo/docs/robot-model/P7-see-model-in-advantagescope.md)).

![The sweep of a robot with one elevator: the robot turns once, then the elevator carriage rises to the top of the mast and comes back down. Drawn by cad2ascope's preview renderer.](templates/robot-repo/docs/robot-model/images/sweep-elevator-robot.gif)

 There's also an option that allows your team to [drive and operate the robot model](#drive-the-model-before-robot-code-exists) in AdvantageScope using a controller, which requires running a small Python script. This is an idealized simulation with no physics, but it can be useful for baseline tests of mechanisms.

## Three ways to make a model

All three ways start from the same file: an Onshape export. To make one, right-click the assembly tab in Onshape, choose **Export**, and pick **URDF** with **GLTF** meshes at **Coarse** resolution. Onshape downloads a zip file.

1. **In a web browser, with nothing to install.** Open **https://ascope.cad2tools.org** (a copy is at https://cad2ascope.pages.dev). Choose a config for the robot, or let cad2ascope make one from the export. Then choose the export zip. The page builds the model, preview images and a report inside the browser tab. The export is never uploaded. Click **Download the model (zip)** to get a folder for AdvantageScope. After a build, the page can also show the robot's mass and balance point, check its reach and height, and look for mechanisms that run into the robot. This model is for viewing only. Students follow procedure [P6](templates/robot-repo/docs/robot-model/P6-check-in-browser.md).

   ![The result of a build on the cad2ascope page: the robot on a turntable, the zero-pose check, the warnings, and the Download the model (zip) button.](templates/robot-repo/docs/robot-model/images/p6-result.jpg)

2. **In a robot repo on GitHub.** This is the supported way to update the model that the robot code uses. A student drops the export zip into the repo's `cad/drops/` folder on a branch. A GitHub Actions workflow then builds the model, the Java code and the preview images, and commits them back to that branch. No API key is needed. Copy the [workflow template](templates/robot-repo/.github/workflows/update-robot-model.yml) into the robot repo, and give students procedure [P2](templates/robot-repo/docs/robot-model/P2-update-model.md).
3. **On a laptop, from the command line.** The commands are in the quick start below. `cad2ascope app` opens the same page as the website, but it runs on the laptop. It has no browser memory limit, and it can drive the model with a gamepad.

## What cad2ascope makes

From one Onshape export and a short settings file, `cad/advantagescope.yaml`, cad2ascope makes these files:

- `assets/advantagescope/Robot_<name>/`: the model files `model.glb`, `model_0.glb`, `model_1.glb` and so on, and `config.json`. AdvantageScope loads this folder. Each moving part is in the correct place when every mechanism is at zero. cad2ascope simplifies the 3D shapes so that the model loads quickly. A detailed robot's model has up to 500,000 triangles. The 1076 Demo Robot's model is 19 MB. For more detail, tick **Export at full quality** on the page, or add `--full-quality` to `cad2ascope build`. The Demo Robot's model is then 29 MB.
- `RobotModel.java`: a `Signal` enum, a `componentPoses(double[] signals)` method, and `Cameras` and `Frames` transforms for PhotonVision. For WPILib 2027, it also has `CameraPoses` for Systemcore's built-in vision. All of the numbers come from the CAD. The method handles a mechanism that rides on another mechanism, such as a hood on a turret. The code needs only WPILib geometry, not a logging library.
- `RobotModelTest.java`, so that `./gradlew test` finds a model that is out of date or broken.
- `RobotVisualizer.java` and `SweepRobotModel.java`, for WPILib's Commands v2 or Commands v3. cad2ascope writes these once, and then your team owns them.
- `report.md` and preview images. The report lists warnings, sizes, and how far each camera moved. It is ready to use as a pull request description.

## Quick start on a laptop

You need [uv](https://docs.astral.sh/uv/), which installs without admin rights. Run the commands from the root folder of the robot repo.

On Windows, a setup script does the installation for you. It installs uv, Python and Git for your user only, with no admin rights. It also downloads this release, checks for WPILib 2027 and AdvantageScope, and puts a **cad2ascope app** shortcut on the desktop. In PowerShell, run:
```
irm https://raw.githubusercontent.com/FRC1076/cad2ascope/v0.10.7/scripts/setup-windows.ps1 -OutFile setup-windows.ps1
powershell -ExecutionPolicy Bypass -File setup-windows.ps1
```
When it's done, open a new PowerShell window before you use `uvx`. A window that was already open may not find it.

To check the computer without installing anything, run the script again with `-Check`. To also set up for work on cad2ascope itself, run it with `-Dev` from a clone of this repo. On a Mac, `scripts/setup-mac.sh` sets up for development.

1. Prepare the assembly in Onshape. Each moving mechanism needs one Revolute or Slider mate, named `j_…`, with limits. The drivetrain needs a mate connector named `ascope_origin`. Each camera lens needs a mate connector named `cam_<NAME>`. Procedure [P1, Season setup](templates/robot-repo/docs/robot-model/P1-season-setup.md), gives the full list.
2. Export the assembly from Onshape as a URDF zip, as described above.
3. List what the export contains, and write a starter settings file:
   ```
   uvx --python 3.12 --from https://github.com/FRC1076/cad2ascope/archive/refs/tags/v0.10.7.zip cad2ascope inspect export.zip
   uvx --python 3.12 --from https://github.com/FRC1076/cad2ascope/archive/refs/tags/v0.10.7.zip cad2ascope init export.zip --name "1234 2027"
   ```
4. Edit `cad/advantagescope.yaml`. Set the signal names, ratios and directions. Then build everything:
   ```
   uvx --python 3.12 --from https://github.com/FRC1076/cad2ascope/archive/refs/tags/v0.10.7.zip cad2ascope run --zip export.zip
   ```
5. In AdvantageScope, choose **App > Use Custom Assets Folder** and pick `assets/advantagescope`. Procedure [P7](templates/robot-repo/docs/robot-model/P7-see-model-in-advantagescope.md) gives every step to see the model move.

To open the cad2ascope page on the laptop, run:
```
uvx --python 3.12 --from https://github.com/FRC1076/cad2ascope/archive/refs/tags/v0.10.7.zip cad2ascope app
```
The page opens in your browser, but only your computer can reach it. It builds the same model that the workflow builds.

## Drive the model before robot code exists

You can drive the model around the field in AdvantageScope with a gamepad or the keyboard. This needs the `drive` extra, which adds the NetworkTables and gamepad packages:
```
uvx --python 3.12 --from "cad2ascope[drive] @ https://github.com/FRC1076/cad2ascope/archive/refs/tags/v0.10.7.zip" cad2ascope drive assets/advantagescope/Robot_1234_2027
```
Then choose **File > Connect to Simulator** in AdvantageScope. Procedure [P4](templates/robot-repo/docs/robot-model/P4-view-model.md) explains the rest. If you start `cad2ascope app` with the same `--from` text, the page gets a **Drive** button. On Linux, the `drive` extra needs Ubuntu 22.04 or newer.

The first run of `app` or `drive` needs the internet. To run it without internet later, such as at a competition, put `--offline` right after `uvx`.

**WPILib 2027 needs a newer computer than cad2ascope does:** 64-bit Windows 11, macOS 15 or newer, or Ubuntu 26.04 ([WPILib's release notes](https://github.com/wpilibsuite/allwpilib/releases/tag/v2027.1-1.0-beta), checked 2026-12-28). You need WPILib to write and simulate robot code, but not to use cad2ascope.

The command opens a small drive window. It shows whether AdvantageScope is connected, which gamepad it found, the picked mechanism and where the robot is, and it lists the controls.

![The drive window for Elevator Robot. AdvantageScope is connected, no gamepad is plugged in so the keyboard is used, the elevator is picked at 0.650 m, and the controls are listed for the gamepad and the keyboard.](templates/robot-repo/docs/robot-model/images/p4-drive-window.png)

## Exporting straight from Onshape (set aside)

cad2ascope can also export the assembly straight from Onshape with a read-only API key (`cad2ascope fetch`, and the workflow's **Run workflow** button). This route is built and tested against a fake server. It is set aside for now and has not run against the real Onshape API in a robot repo.

## Commands

| Command | What it does |
| --- | --- |
| `inspect <zip>` | Lists the joints, limits and parts in an export. It also notes parts that are grounded or not mated, and closed loops that Onshape cut. |
| `init <zip>` | Writes a starter `cad/advantagescope.yaml`. |
| `build <zip>` | Builds the AdvantageScope folder, `manifest.json`, `report.md` and the sweep log `cad/previews/sweep.wpilog`. Use `--sweep-log` to write the sweep log somewhere else. |
| `codegen <zip>` | Writes `RobotModel.java` and its test. |
| `fetch` | Exports the assembly through the Onshape API, with keys from `ONSHAPE_ACCESS_KEY` and `ONSHAPE_SECRET_KEY`. This route is set aside for now. |
| `run` | Reads the export from `--zip` (or from `fetch`), then does `build` and `codegen`. |
| `render <folder>` | Makes the preview images and runs the zero-pose check, which makes sure that no part jumps when the robot code starts. |
| `sweep-log <folder>` | Writes the sweep log again without a rebuild. Use `--position X Y HEADING` to put the robot somewhere else on the field. The sweep log moves every mechanism in AdvantageScope with no robot code (P4). |
| `drive <folder>` | Lets you drive the model around the field in AdvantageScope and move its mechanisms, with a gamepad or the keyboard. Use `--position X Y HEADING` to set the start and `--record FILE` to save a `.wpilog`. It needs the `drive` extra. |
| `ci` | Does everything that the GitHub Actions workflow runs. |
| `app` | Opens the cad2ascope page on this computer. The page builds the model, preview images and report for AdvantageScope. It writes no robot code. |

To see the options of a command, run `cad2ascope <command> --help`. An error stops the command, exits with code 1, and says what to change in Onshape or in the config. A warning lets the command finish and exits with code 0.

## Documentation

- [Student procedures](templates/robot-repo/docs/robot-model/README.md) (P1 to P7) and [printable lab sheets](templates/robot-repo/docs/robot-model/lab-sheets.html). Teams copy these into the `docs/` folder of their robot repo.
- [The robot config](docs/config.md): every setting in `cad/advantagescope.yaml`.
- [Cameras in AdvantageKit's vision template](docs/vision-template.md): use the camera positions from your CAD with PhotonVision or Limelight in 2027.
- [Troubleshooting](templates/robot-repo/docs/robot-model/P5-troubleshooting.md): what each message means and how to fix it.

[docs/README.md](docs/README.md) lists all the documentation. The plans and notes from when cad2ascope was built are kept in [docs/design-history](docs/design-history/README.md). They explain why the design is the way it is, but they may not match how cad2ascope works now.

## Status

cad2ascope is tested on small made-up robots and on real exports of FRC Team 1076's 2025 and 2026 robots. The next step is for Team 1076 to try it with students on those robots. cad2ascope supports robot code on WPILib 2027, and on 2026 with `wpilib: 2026` under `codegen`, and FRC and FTC robots. On the WPILib 2027 beta, logging with AdvantageKit needs its version `27.0.0-beta-1` or newer ([what works today](docs/config.md#codegen)). Robot repos should install a release tag, as the commands above do, and not `main`, which can change at any time. To report a problem, open an issue on [GitHub](https://github.com/FRC1076/cad2ascope/issues).

## Development

```
uv sync
uv run pytest        # also compiles and runs the generated Java if WPILib is installed
uv run ruff check . && uv run ruff format --check .
```

[CLAUDE.md](CLAUDE.md) describes how the code is laid out and the rules it follows.

## AI assistance

cad2ascope was built by [FRC Team 1076 PiHi Samurai](https://github.com/FRC1076) using [Claude Code](https://claude.com/claude-code). It is released under a [BSD 3-Clause license](LICENSE) (copyright The Pioneer Robotics Developers; see [CONTRIBUTORS.md](CONTRIBUTORS.md)), and is free for any team to use. Please don't use cad2ascope if you're uncomfortable using tools built with AI assistance.
