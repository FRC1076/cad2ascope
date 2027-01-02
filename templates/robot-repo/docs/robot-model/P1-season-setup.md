# P1. Season setup

**Who:** CAD leads with a programmer. **When:** once per robot, early in the season. **Time:** about 1 hour.

This procedure prepares the Onshape main assembly so that cad2ascope can build the robot's AdvantageScope model from it. After this setup, each model update is one export and one upload (P2). Do this setup in the main assembly that the whole team uses. Nothing here changes how the robot looks in the normal design view.

## A. In Onshape (CAD leads)

1. **Export configuration.** Add a configuration input named `Export` with the values `Full` and `AdvantageScope`. In `AdvantageScope`, **suppress** game pieces, field elements, wiring, chain, belts and cosmetic parts. Do not just hide them: Onshape exports hidden parts too.
2. **Robot origin.** On the drivetrain, add a mate connector named `ascope_origin`. Put it at the center of the frame perimeter, on the floor plane (the bottom of the wheels), with +X toward the front of the robot and +Z up. AdvantageScope uses this connector to place the robot on the field. If the Z arrow points down, that is fine, because cad2ascope turns it over. The X arrow must point to the front.
3. **One Fixed part.** Only one part on the drivetrain can be Fixed. Every other part must be mated to something. A Fastened mate is fine.
4. **Moving mates.** Give each mechanism that moves in AdvantageScope one **Revolute** or **Slider** mate. Do not use Planar, Cylindrical, Parallel or Ball mates, because they cannot move in the model. Name the mate `j_` plus a lowercase name with underscores, such as `j_elevator_stage1`. Each name must be unique in the whole assembly. Give each mate limits.
5. **No loops.** A closed loop is a linkage, such as a four-bar, whose parts connect back to each other. If a moving mechanism is a closed loop, fasten all but one of its joints in the `AdvantageScope` configuration.
6. **Linked stages.** If one motor drives several stages, link the stage Sliders with an Onshape linear relation.
7. **Cameras.** For each camera, add a mate connector at the center of the front face of the lens. Name it `cam_` plus the camera's PhotonVision name. The blue Z arrow must point out of the lens, which is where Onshape puts it. You don't have to turn the connector, because cad2ascope works out which way is up.

   ![Two side views of a camera. Right: the connector is on the front of the lens and its blue Z arrow points out of the lens. Wrong: the connector is on top of the camera, so its Z arrow points at the ceiling.](images/p1-camera-connector.svg)

   - If a camera is mounted sideways or upside down, or looks straight up or down, tell the programmer (B4).
   - If the robot already has a `cad/advantagescope.yaml` with no `view_axis: z` in it, that robot uses the older rule: +X out of the lens and +Z up. To switch, place every camera connector again and add `view_axis: z` under `cameras`, both in the same update.
8. **Measured points.** At each point that the robot code measures from, add a mate connector named `frame_` plus a name, such as `frame_turret_pivot`.
9. **Zero pose.** Move every `j_` mate to the position that the robot code calls zero. Save this position as a Named Position called `ascope_zero`.

## B. On a team laptop (programmer)

You need [uv](https://docs.astral.sh/uv/), which installs without admin rights, and a copy of the robot repo.

1. In Onshape, select the `AdvantageScope` configuration. Right-click the assembly tab and choose **Export**. Pick **URDF**, geometry **GLTF** and resolution **Coarse**. Leave "Export rigid subassemblies as a single link" **off**. Download the zip.
2. List what the export contains:
   ```
   uvx --python 3.12 --from https://github.com/FRC1076/cad2ascope/archive/refs/tags/v0.10.7.zip cad2ascope inspect export.zip
   ```
   Every `j_` mate must show as "MOVES". The notes at the end list parts that are grounded or not mated, and closed loops that Onshape cut. Fix these in Onshape (P5).
3. Write a starter settings file:
   ```
   uvx --python 3.12 --from https://github.com/FRC1076/cad2ascope/archive/refs/tags/v0.10.7.zip cad2ascope init export.zip --name "1234 2027"
   ```
   This command writes `cad/advantagescope.yaml`, with one signal for each `j_` mate.
4. Edit `cad/advantagescope.yaml` with whoever owns the robot code:
   - Make the signal names match the names in the robot code.
   - Set each `ratio`. A ratio is measured against the part that the joint is mated to.
   - Set `direction: -1` where the CAD and the code turn opposite ways.
   - Set `zero_offset_deg` or `zero_offset_m` if the code's zero is not the CAD's zero. [P3](P3-add-mechanism.md#match-the-codes-zero-and-direction-to-the-cads) shows how to find this number and the direction.
   - If a camera is mounted sideways or upside down, or looks straight up or down, add it under `cameras`, `roll`. Give the degrees that it is turned clockwise, seen from behind the camera. For example: `roll: {FRONT_LEFT: 90}`. Upside down is 180.
   - Make sure `codegen` has the line `wpilib: 2027`, and add it if it isn't there. (cad2ascope 0.8.0 leaves it out and then writes code for 2026.) WPILib 2027 renamed its packages, needs Java 25, and measures field positions from the center of the field. This one setting covers all three. If the robot code still uses WPILib 2026, write `wpilib: 2026`.
   - For logging with AdvantageKit on WPILib 2027, use AdvantageKit `27.0.0-beta-1` or newer. To log with WPILib's `Telemetry` instead, follow the comment at the top of `RobotVisualizer.java`.
   - For an FTC robot, add `ftc: true` under `robot`, so that AdvantageScope lists the robot on FTC fields. Leave out `codegen` for now, because the generated Java needs WPILib (see `docs/config.md` in cad2ascope).
5. Build the model once on the laptop to check it: `uvx --python 3.12 --from https://github.com/FRC1076/cad2ascope/archive/refs/tags/v0.10.7.zip cad2ascope run --zip export.zip`. This command writes the model and `RobotModel.java`. The first time only, it also writes `RobotVisualizer.java` and `SweepRobotModel.java`, for the version of WPILib's commands that your project has (Commands v2 or Commands v3).
6. Connect `RobotVisualizer` to the robot code, so that it gets every mechanism's position in every loop:
   - Make one, in `RobotContainer` with Commands v2 or in `Robot` with Commands v3.
   - For each mechanism, call `visualizer.set(Signal.X, position)` in every loop. [P3](P3-add-mechanism.md#where-the-calls-go-in-the-robot-code) shows where the call goes for each version.

   Then run `./gradlew test`.
7. **Repo settings (a mentor does these once):**
   - Copy `update-robot-model.yml` into `.github/workflows/`.
   - Under Settings > Actions > General, allow read and write permissions, and allow Actions to create pull requests.
   - Add an empty file `cad/drops/.gitkeep`.
   - Add the line `!cad/drops/*.zip` at the end of `.gitignore`. WPILib's `.gitignore` ignores every `.zip` file. Without this line, you cannot commit an export from a laptop.
8. Commit everything. Then do [P2](P2-update-model.md) once to make sure that the workflow works.
