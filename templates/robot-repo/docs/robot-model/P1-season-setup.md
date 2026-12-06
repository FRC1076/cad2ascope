# P1. Season setup

**Who:** Design leads with a programmer. **When:** once per robot, early in the season. **Time:** about 1 hour.

This teaches the main assembly a few habits so every later update is one export and one upload. Do it in the main assembly the whole team uses; nothing here changes how the robot looks in the normal design view.

## A. In Onshape (Design leads)

1. **Export configuration.** Add a configuration input named `Export` with the values `Full` and `AdvantageScope`. In `AdvantageScope`, **suppress** (do not just hide) game pieces, field elements, wiring, chain, belts, and cosmetic parts. Hidden parts still get exported.
2. **Robot origin.** On the drivetrain, add a mate connector named `ascope_origin` at the center of the frame perimeter, on the floor plane (bottom of the wheels), with +X toward the robot front and +Z up. If the Z arrow comes out pointing down, that's fine; cad2ascope turns it over. The X arrow must point to the front.
3. **One Fixed part.** Only one part on the drivetrain may be Fixed. Every other part must be mated to something; Fastened is fine.
4. **Moving mates.** For each mechanism that should move in AdvantageScope, use one **Revolute** or **Slider** mate (not Planar, Cylindrical, Parallel, or Ball). Name it `j_` plus a lowercase name with underscores, like `j_elevator_stage1`, unique in the whole assembly. Give it mate limits.
5. **No loops.** If a moving mechanism is a closed loop (a four-bar), fasten all but one of its joints in the `AdvantageScope` configuration.
6. **Linked stages.** Where one motor drives several stages, link the stage Sliders with an Onshape linear relation.
7. **Cameras and measured points.** At each camera's lens center, add a mate connector `cam_` plus its PhotonVision name (+X out of the lens, +Z up). At points the code measures from, add `frame_` plus a name, like `frame_turret_pivot`.
8. **Zero pose.** Move every `j_` mate to the position the robot code calls zero. Save it as a Named Position `ascope_zero`.

## B. On a team laptop (programmer)

Needs [uv](https://docs.astral.sh/uv/) (no admin rights) and the robot repo.

1. In Onshape, with the `AdvantageScope` configuration selected, right-click the assembly tab, choose **Export**, pick **URDF**, geometry **GLTF**, resolution **Coarse**, leave "Export rigid subassemblies as a single link" **off**, and download the zip.
2. List what the export contains:
   ```
   uvx --from git+https://github.com/FRC1076/cad2ascope@v0.4.0 cad2ascope inspect export.zip
   ```
   Every `j_` mate should show as "MOVES". The Notes at the end flag grounded or unmated parts and cut loops; fix those in Onshape (P5).
3. Write a starter config:
   ```
   uvx --from git+https://github.com/FRC1076/cad2ascope@v0.4.0 cad2ascope init export.zip --name "1076 2027"
   ```
   It writes `cad/advantagescope.yaml` with one signal per `j_` mate.
4. Edit `cad/advantagescope.yaml` with the software lead: signal names that match the code, `ratio` (relative to the part it rides on), `direction: -1` where CAD and code disagree, and `zero_offset_deg` or `zero_offset_m` if needed. If the robot code uses WPILib 2027, add `wpilib: 2027` under `codegen` (2027 renamed WPILib's packages). For an FTC robot, add `ftc: true` under `robot`, so AdvantageScope lists it on FTC fields; skip `codegen` for now, because the generated Java needs WPILib (see `docs/ftc-plan.md` in cad2ascope).
5. Build once locally to check: `uvx --from git+https://github.com/FRC1076/cad2ascope@v0.4.0 cad2ascope run --zip export.zip`. It writes the model, `RobotModel.java`, and, the first time only, `RobotVisualizer.java` and `SweepRobotModel.java`.
6. Wire `RobotVisualizer` into `RobotContainer` and add `visualizer.set(Signal.X, position)` in each subsystem's `periodic()`. Run `./gradlew test`.
7. **Repo settings (a mentor, once):**
   - Copy `update-robot-model.yml` into `.github/workflows/`.
   - Under Settings > Actions > General, allow read and write permissions and allow Actions to create pull requests.
   - Add an empty `cad/drops/.gitkeep`.
   - Add the line `!cad/drops/*.zip` at the end of `.gitignore`. WPILib's `.gitignore` ignores every `.zip`, so without it a dropped export cannot be committed from a laptop.
8. Commit everything, then do [P2](P2-update-model.md) once to confirm the workflow works.
