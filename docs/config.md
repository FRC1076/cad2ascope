# The robot config: `cad/advantagescope.yaml`

Each robot repo has one settings file, `cad/advantagescope.yaml`. It tells cad2ascope which mates move, which values the robot code sends for them, how detailed the model is, and where the cameras are. `cad2ascope init` writes a starter file from an export, and the cad2ascope page can make one for a new robot. You then edit it so it matches the robot code.

A full example is [spec/advantagescope.example.yaml](../spec/advantagescope.example.yaml). cad2ascope checks the file against [spec/advantagescope.schema.json](../spec/advantagescope.schema.json) and names any setting that is wrong.

The file has eight sections. Only `robot`, `signals` and `joints` are required.

## `robot`

| Setting | Required | Default | What it does |
| --- | --- | --- | --- |
| `name` | yes | | The robot's name in AdvantageScope's robot list, for example `"1234 2027"`. It must be different from every other robot model on the computer. |
| `folder` | yes | | The model's folder under `assets/advantagescope/`. It must start with `Robot_` and use only letters, digits, `_` and `-`, for example `Robot_1234_2027`. |
| `origin_frame` | yes | `ascope_origin` | The mate connector that marks the robot's origin: on the drivetrain, at the center of the frame on the floor plane, with +X toward the front and +Z up. AdvantageScope places the robot on the field by this point. |
| `ftc` | no | `false` | Set to `true` for an FTC robot. AdvantageScope then lists the robot on FTC fields, and the sweep log and the drive use the FTC field. |
| `configuration` | no | | Only for exporting through the Onshape API, which is set aside for now. |
| `version` | no | `latest` | Only for exporting through the Onshape API. |
| `onshape_url` | no | | Only for exporting through the Onshape API. |

## `signals`

A signal is one value that the robot code sends for a mechanism, such as the elevator's height. Give each signal a lowercase name and its units: `m` for a part that slides, `rad` for a part that turns.

```yaml
signals:
  elevator: {units: m}
  wrist:    {units: rad}
```

The robot code sends each signal with `visualizer.set(Signal.ELEVATOR, value)`. Several joints can use the same signal, for example the stages of an elevator that one motor drives. For a new robot, you can link mates to one signal and set their ratios on the cad2ascope page before it makes the config.

## `joints`

Each entry is a mate in Onshape whose name starts with `j_`. Only the mates listed here move in AdvantageScope. Every other mate is frozen where it was exported.

| Setting | Required | Default | What it does |
| --- | --- | --- | --- |
| `signal` | yes | | The signal that moves this joint. A Slider needs a signal in `m`, and a Revolute needs a signal in `rad`. |
| `ratio` | no | `1.0` | How far the joint moves for each unit of its signal. The ratio is measured against the part that the joint is mated to, not the drivetrain. In a two-stage elevator with the carriage mated to stage 1, both stages use `0.5`. |
| `direction` | no | `1` | Set to `-1` when the CAD and the code move opposite ways. |
| `zero_offset_deg` | no | | For a Revolute: the angle, in degrees, that the code reports when the robot is in the export pose. |
| `zero_offset_m` | no | | For a Slider: the position, in meters, that the code reports when the robot is in the export pose. |

cad2ascope moves each joint by `direction × ratio × (signal − zero_offset)`. Procedure [P3](../templates/robot-repo/docs/robot-model/P3-add-mechanism.md#match-the-codes-zero-and-direction-to-the-cads) shows how to find the direction and the offset, and how to check them.

```yaml
joints:
  j_elevator_stage1:   {signal: elevator, ratio: 0.5}
  j_elevator_carriage: {signal: elevator, ratio: 0.5}
  j_wrist:             {signal: wrist, direction: -1}
```

## `mesh`

These settings control how detailed the model is, so that it loads quickly in AdvantageScope.

| Setting | Default | What it does |
| --- | --- | --- |
| `triangle_budget` | `500000` | The most triangles the whole model can have. cad2ascope simplifies the parts until the model fits. For full quality, use `800000`. Configs made by version 0.9.0 or older say `300000`; change it to `500000` if the robot's tubes look dented. |
| `exclude_names` | none | Parts to leave out, by name, with `*` as a wildcard, for example `"*screw*"`. Case does not matter. A short word can hide inside a longer one: "drivetrain" contains "rivet", so the starter config uses `"rivet*"` and `"*[!d]rivet*"`, where `[!d]` is any character except d. The starter config also leaves out `"origin_cube*"`, the helper cubes at the origin, because they can stick out below the wheels. |
| `min_part_size_mm` | `6` | Parts smaller than this, in millimeters, are left out. |
| `keep_detail` | none | Parts that are never simplified and never left out for being small, by name with `*` wildcards, for example `"*bumper*"` to keep the bumper numbers readable. A part that matches `exclude_names` is still left out. |

`manifest.json`, next to the model, lists the largest parts. Look there first if the model is over its budget.

## `mass`

These settings correct the weight of parts. Only a robot simulator uses them, so you can leave this section out if you only want the AdvantageScope model.

| Setting | Default | What it does |
| --- | --- | --- |
| `parts` | none | The weight of one part, by name, with `*` as a wildcard. Case does not matter. Always give the unit: `kg`, `g`, `lb` or `oz`. If two names match the same part, the first one counts. |
| `known_parts` | `true` | Also use cad2ascope's own list of common FRC parts, such as motors. Your `parts` come first. Set it to `false` to use only the weights from Onshape and from `parts`. |

```yaml
mass:
  parts:
    "shooter_flywheel*": 1.9 lb
    "origin_cube*": 0 kg          # a helper part that is not on the real robot
```

Use this for parts from a library such as FRCDesignLib. You can't change their material or mass in Onshape, and an export can lose the weight that Onshape shows. `report.md` names the parts to look at and lists every weight that was used. The names are the ones in `report.md` and in the export's `.urdf` file.

The list of common parts is [part-weights.yaml](../src/cad2ascope/data/part-weights.yaml). Each weight has a link to the page it came from. To suggest another part, open an issue with its name from an export and a link to its published weight.

## Mass in `manifest.json`

AdvantageScope does not use mass, so none of this changes the model. It is there for tools that simulate the robot. The `base` and each entry in `components` have a `mass` block:

| Field | What it is |
| --- | --- |
| `mass_kg` | Mass in kilograms. |
| `center_of_mass` | `[x, y, z]` in meters, in robot frame at the export pose, like the rest of the file. |
| `inertia` | 3x3 matrix in kg·m², about the center of mass, along the robot frame's axes. |
| `parts` | Number of parts in the group. |
| `parts_with_set_mass` | Parts that use a weight from the config or from cad2ascope's list. |
| `parts_without_mass` | Parts the export gives no usable mass for. They are not in `mass_kg`. |
| `parts_without_material` | Parts that weigh almost nothing for their size. They have no material in Onshape, or the export lost their weight. |
| `volume_without_material_m3` | The volume of those parts, in cubic meters. |
| `without_material` | The same parts as one body: `center_of_mass`, `inertia`, and `plausible_kg`, about the most they weigh in real life. When you know the robot's real weight, put the missing part of it here first. `null` when there are none. |

`center_of_mass` and `inertia` are `null` when nothing in the group has mass. Parts left out of the picture by `exclude_names` or `min_part_size_mm` still count. The `mass` block at the end of the file has the totals for the whole robot, the weights that were used (`set_masses`), and the names under `mass.parts` that matched nothing (`unused_masses`).

**Check the total before you trust it.** Onshape exports a part with no material at almost no mass, so a battery can weigh 2 grams. `report.md` lists the largest ones. To fix a part your team drew, right-click it in its Part Studio, choose **Assign material**, and export again. For a part from a library, add its weight under `mass`.

The cad2ascope page adds these groups up under **Robot numbers** after a build: the robot's mass, turning inertia and balance point, to copy into PathPlanner or Choreo, and each mechanism's numbers for [WPILib's simulation classes](simulation-numbers.md). Procedure [P6](../templates/robot-repo/docs/robot-model/P6-check-in-browser.md) explains them.

## Wheels in `manifest.json`

This is also for tools that simulate the robot, and nothing in the model or the robot code uses it. Simplifying the model can move the bottom of a wheel by a centimeter, so cad2ascope measures the wheels first, on the parts as Onshape exported them. The `wheels` block has two fields, in meters, in robot frame at the export pose:

| Field | What it is |
| --- | --- |
| `lowest` | The height of the lowest point of any wheel, measured from `ascope_origin`. `-0.003` means that the wheels reach 3 mm below it. |
| `positions` | `[x, y]` for the middle of each wheel, from front to back and then from left to right. |

`wheels` is `null` when cad2ascope can't tell where the wheels are. It looks at the bottom 2 cm of the chassis and expects at least four wheels, half of them on each side. Parts that `exclude_names` or `min_part_size_mm` leaves out don't count. Files made by version 0.10.1 or older have no `wheels` at all.

## `cameras`

Each camera is a mate connector named `cam_` plus the camera's PhotonVision name, at the center of the front face of the lens. With `view_axis: z`, its Z arrow points out of the lens, which is where Onshape puts it, and cad2ascope works out which way is up. AdvantageScope and the generated Java always get WPILib's camera frame: +X out of the lens, +Z up.

| Setting | Default | What it does |
| --- | --- | --- |
| `frame_prefix` | `cam_` | The start of every camera connector's name. |
| `view_axis` | `x` | Which arrow of the connector points out of the lens: `z` or `x`. `cad2ascope init` and the cad2ascope page write `z` in a new config. `x` is the older rule, where the connector also has to be turned so that Z points up. It is the default so that older robots don't change. |
| `roll` | none | For cameras that are not mounted upright, with `view_axis: z` only: each camera's name and the degrees it is turned clockwise, seen from behind the camera. For example `{FRONT_LEFT: 90, REAR: 180}`. Capital letters in the names don't matter. A camera that looks straight up or down needs an entry too. There, `0` means that the top of the image is toward the front of the robot. |
| `photonvision_calibrations` | none | A folder of PhotonVision calibration files named `<NAME> Calibration.json`. cad2ascope reads each camera's resolution and field of view from its file. PhotonVision downloads the file with a longer name, `photon_calibration_..._1280x800.json`, so rename it. Capital letters don't matter. |
| `fallback` | 1280 × 800, 70° | The resolution and horizontal field of view for a camera that has no calibration file, for example `{resolution: [1280, 800], fov_deg: 70}`. |
| `baseline` | none | A file of the camera positions that are typed by hand in the robot code. The report then says how far CAD and code disagree. [spec/camera-baseline.example.yaml](../spec/camera-baseline.example.yaml) shows the format. Remove it once CAD and code agree. |

## `frames`

A frame is a point that the robot code measures from, such as a turret pivot. Mark it with a mate connector named `frame_` plus a name. Each one becomes a `Transform3d` in `RobotModel.Frames`.

| Setting | Default | What it does |
| --- | --- | --- |
| `frame_prefix` | `frame_` | The start of every frame connector's name. |

## `codegen`

These settings control the Java code that cad2ascope writes into the robot repo.

| Setting | Default | What it does |
| --- | --- | --- |
| `java_package` | `frc.robot.generated` | The Java package of the generated code. For a project made from a 2027 WPILib or AdvantageKit template, use `first.robot.generated`, because those projects keep their code in `first.robot`. |
| `output` | the folder of `java_package`, under `src/main/java` | Where `RobotModel.java` goes. If the repo already has the file in `frc/robot/generated`, it stays there, and cad2ascope says how to move it. |
| `test_output` | the folder of `java_package`, under `src/test/java` | Where its test goes, with the same rule. |
| `wpilib` | `2027` | The WPILib year of the robot code: `2027` or `2026`. Always write it: up to cad2ascope 0.8.0, leaving it out meant `2026`. WPILib 2027 renamed its packages, needs Java 25, and measures field positions from the center of the field. So `2027` changes the generated Java, the Java version that the workflow uses, and where the sweep log and `cad2ascope drive` put the robot. |

**On the WPILib 2027 beta (checked 2026-12-28, in simulation):**
- **Works:** the model, the sweep log and `cad2ascope drive` in AdvantageScope 2027, and the generated `RobotModel.java` and its test.
- **Works in a running robot program:** `RobotVisualizer.java` with AdvantageKit `27.0.0-beta-1` or newer, exactly as cad2ascope writes it. It also works with WPILib's `Telemetry`. The comment at the top of the file gives the lines to swap in.
- **Commands v2 and Commands v3:** `RobotVisualizer.java` and `SweepRobotModel.java` run with both (checked 2027-01-01).
- **AdvantageKit's log replay:** works with Commands v3 (checked 2027-01-01). Not tried with Commands v2.
- **Not tried yet:** a real robot.

The generated Java needs WPILib, so an FTC robot leaves out `codegen` for now.

### Commands v2 or Commands v3

WPILib 2027 has two versions of its command library, and a robot project uses one of them. cad2ascope looks in the project's `vendordeps` folder to see which, so there is no setting for it. `RobotModel.java` is the same for both. Only the two files that your team owns are different:

| | Commands v2 | Commands v3 |
| --- | --- | --- |
| `RobotVisualizer.java` shows the mechanisms' positions | Make one in `RobotContainer` | Make one in `Robot`, not in an opmode |
| `SweepRobotModel.java` moves every mechanism, as a demo | `CommandScheduler.getInstance().schedule(new SweepRobotModel(visualizer))` | `Scheduler.getDefault().schedule(SweepRobotModel.sweep(visualizer))` |

- **A WPILib 2026 project** always gets Commands v2.
- **No command library in the project:** the files are for Commands v2, and cad2ascope says so.
- **Both libraries:** WPILib doesn't allow this. The files are for Commands v2, and cad2ascope says to remove one library.

**To change an existing project from v2 to v3:** cad2ascope never changes these two files after it writes them, so the old ones stay and the robot code won't build. cad2ascope's next run says so. Copy any code that your team added to them, delete both files, and run cad2ascope again. Then put your code back, and change the places that use them, as in the table.

### Cameras in Systemcore's vision

Systemcore has Limelight's vision built in, and it needs each camera's position on the robot. For WPILib 2027, `RobotModel.CameraPoses` has them. Limelight's code is part of the WPILib 2027 beta, so there is no library to add. Import `org.wpilib.drivers.vision.limelight.Limelight`. Then choose the USB port that each camera is plugged into, because the CAD doesn't know it:

```java
Limelight frontLeft = new Limelight(Limelight.SYSTEMCORE_USB0, RobotModel.CameraPoses.FRONT_LEFT);
```

For a camera on a mechanism, such as a turret, send the pose again every loop. `signals` is the same array that `componentPoses` takes:

```java
turretCamera.setCameraPoseRobotSpaceOverride(RobotModel.CameraPoses.turret(signals));
```

- A pose set in code replaces the one on Systemcore's camera page.
- The CAD gives a starting value. Check it on the real robot, because mounts bend and get moved.
- These lines match the WPILib 2027 beta (`2027.1-1.0-beta`). Nobody has tried them on a real Systemcore yet.
- With PhotonVision, use the transforms in `RobotModel.Cameras` instead. AdvantageKit's vision template takes those too, for both PhotonVision and Limelight: see [Use your CAD's cameras in AdvantageKit's 2027 vision template](vision-template.md).
- `report.md` and the cad2ascope page list the same positions as six numbers, to type on Systemcore's camera page. Use the page or the code, not both.
