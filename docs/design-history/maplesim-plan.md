# Plan: from Onshape to maple-sim

> **Historical record.** First written on 2026-12-18, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: proposed 2026-12-18. Nothing is built. The decisions for Bill are listed at the end.

## Why

[maple-sim](https://github.com/Shenzhen-Robotics-Alliance/maple-sim) is a physics library for FRC robot code in simulation. It pushes the drivetrain around a field with real collisions, and it simulates intakes, game pieces and shots. To set it up, a team types in numbers about its robot: the bumper size, where the swerve modules are, the wheel size, the mass, how wide the intake is and where game pieces leave the shooter. Today a programmer measures these by hand from CAD, and they go stale when the CAD changes.

cad2ascope already reads the Onshape export, puts every part in the WPILib robot frame, and knows which parts move. It can measure most of these numbers from the same export and write them into the robot code, the same way it writes the camera transforms. A student who changes the CAD then gets an updated simulation from the same pull request that updates the AdvantageScope model.

## What maple-sim is

Facts below were read on 2026-12-18 from the maple-sim docs and repo. They come from the docs, not from maple-sim's source code, and must be checked against the source before anything is built (step 0 below).

- A Java library for WPILib robot code, installed as a vendordep from `https://shenzhen-robotics-alliance.github.io/maple-sim/vendordep/maple-sim.json` ([install page](https://shenzhen-robotics-alliance.github.io/maple-sim/installing-maple-sim/)). The current vendordep is `0.4.0-beta-obstacles-fix` for 2026 (WPILib 2026.2.1). There is no 2027 version yet.
- License: BSD-3-Clause, with dyn4j and WPILib licenses alongside ([repo](https://github.com/Shenzhen-Robotics-Alliance/maple-sim)).
- **2D physics only.** It uses dyn4j, which simulates "2D forces and collisions between rigid shapes" ([home page](https://shenzhen-robotics-alliance.github.io/maple-sim/)). The robot is a rectangle the size of its bumpers. Arms, elevators, the center of gravity and tipping are not simulated. Game pieces and shots are reported as `Pose3d` with a fixed or ballistic height.
- **Configured only in Java.** It reads no URDF, JSON or other robot file. So cad2ascope would write Java, as it already does.
- It does not use or log a 3D robot model. The robot code logs the `Pose2d` that maple-sim computes, and the cad2ascope model is drawn there in AdvantageScope. The two fit together already: maple-sim moves the robot, and `RobotModel.componentPoses()` moves its mechanisms.

## What maple-sim needs, and where each number can come from

| maple-sim input (API) | Units | Can cad2ascope get it from CAD? |
| --- | --- | --- |
| Bumper size, `DriveTrainSimulationConfig.withBumperSize(length X, width Y)` | m | **Yes.** The size of the bumper parts, front to back and side to side, in robot frame. |
| Module spacing, `withTrackLengthTrackWidth(...)` | m | **Yes.** From four mate connectors on the module axles (see below). |
| Wheel radius, `SwerveModuleSimulationConfig` `wheelRadius` | m | **Yes.** The axle connector's height above the floor. The robot origin is on the floor, so the height is the wheel radius when the wheel touches the floor. |
| Robot mass, `withRobotMass(...)` | kg | **Only as a check.** See "What a real export says about mass". |
| Intake shape, `new IntakeSimulation(type, drive, Shape, capacity)`, or the width and extension of `InTheFrameIntake` and `OverTheBumperIntake` | m | **Yes.** The floor outline of the intake's parts, with its mechanism deployed. |
| Shot start: offset from robot center, height and launch angle (`GamePieceProjectile` subclasses) | m, rad | **Yes, already.** A `frame_` connector at the shooter exit, with +X along the shot. `RobotModel.Frames` already gives its transform, and on a moving hood the transform follows the hood's signal. |
| Drive and steer motors, gear ratios, friction voltages, steer inertia, wheel friction (COF), gyro | | **No.** These are in the config, or the robot code keeps them. |
| Game piece type and capacity | | **No.** They belong to the game. |

PathPlanner's `RobotConfig` wants the same mass, module positions and wheel radius, plus the robot's moment of inertia about the vertical axis. cad2ascope can compute that from the export too, with the same mass caveat.

### What a real export says about mass

Onshape puts each part's mass in the URDF `<inertial>` element. Summed over three real exports in `private/exports/`:

| Export | Links | Total mass in CAD | Links with no mass |
| --- | --- | --- | --- |
| 2026 robot | 1,126 | 30.2 kg | 124 |
| 2026 robot, rigid subassemblies as one link | 63 | 30.2 kg | 19 |
| 2025 robot | 1,443 | 69.9 kg | 354 |

A real FRC robot with bumpers and battery weighs about 55 to 65 kg. The 2026 CAD is far too light, because many parts have no material, and wiring, bumpers and the battery are usually not modeled. So the mass must be a config value. cad2ascope reports the CAD mass beside it and warns when they differ by a lot. The moment of inertia can be scaled from the CAD's mass distribution to the config mass, and the report says it is an estimate.

## Design

### In Onshape

The CAD students add, in the AdvantageScope export configuration:

- Four mate connectors on the swerve module axles, at the wheel center: `swerve_FL`, `swerve_FR`, `swerve_BL`, `swerve_BR`. Their X and Y give the module positions. Their height gives the wheel radius.
- A `frame_shooter` connector at the shooter exit, with +X along the shot, if the robot shoots. This already works today.
- Nothing for the bumpers or intake, if the config names their parts.

### In `cad/advantagescope.yaml`

A new, optional section. Without it, nothing changes.

```yaml
physics:
  mass_kg: 61.0                 # with bumpers and battery; the CAD mass is only a check
  bumper_parts: "Bumper"        # parts whose name contains this make the bumper outline
  intake:
    joint: j_intake             # the intake's mechanism
    deployed: 1.2               # its signal value when it is down
  maplesim:                     # only if the team wants MapleSimConfig.java
    drive_motor: KrakenX60
    steer_motor: KrakenX60
    drive_gear_ratio: 6.12
    steer_gear_ratio: 12.8
    wheel_cof: 1.2
```

### What cad2ascope writes

1. **`RobotPhysics.java`**, written on every build like `RobotModel.java`. It uses only WPILib classes, so it compiles in any robot repo. It holds the bumper size, module translations, track length and width, wheel radius, config mass, CAD mass, estimated moment of inertia, and the intake outline as `Translation2d[]`. PathPlanner and other libraries can use it too, not only maple-sim.
2. **`MapleSimConfig.java`**, only when `physics.maplesim` is set. It builds the `DriveTrainSimulationConfig` and the intake from `RobotPhysics` and the config's motor and gear values. It needs the maple-sim vendordep. It is written on every build, because it only holds measured numbers; the team's own simulation code calls it.
3. **The report** gets a "Physics" section: the measured values, the CAD mass against the config mass, and checks. The checks: the four modules form a rectangle centered on the robot, the wheel radius is between 1.5 and 3 inches, and the modules sit inside the bumpers.
4. **The cad2ascope page** shows the same section, so a CAD student sees the numbers with no robot code.

The tests compile `RobotPhysics.java` with the existing Java harness. `MapleSimConfig.java` needs the maple-sim jar in that harness, fetched and pinned like the WPILib jars.

## What this does not do

- It does not simulate the mechanisms. maple-sim is 2D. Elevators, arms and tipping stay in the team's own simulation code, as they are today.
- It does not make motor or gear ratio values up. CAD doesn't know them.
- It does not add to the Onshape API route, which is set aside. Everything comes from the drop route's zip.

## Risks

- **maple-sim changes often.** Its 2026 release is still a beta, and it has no 2027 version. cad2ascope also supports WPILib 2027. `MapleSimConfig.java` would be for 2026 only until maple-sim supports 2027. `RobotPhysics.java` doesn't depend on maple-sim, so it works for both years.
- **The docs may not match the code.** The maple-sim repo's own `CLAUDE.md` still describes 2025, and a docs example gives two speeds for the same shot. The rule is to check maple-sim's source code at the pinned version, not the docs, before writing code against it.
- **Swerve only, at first.** The maple-sim docs cover swerve drives. Whether it has a tank-drive class was not checked.
- **CAD mass.** Covered above: the config mass is required, and the CAD mass is only a check.

## Steps

0. **Check against the source (half a day).** Read maple-sim's source at the 2026 tag: the `Default()` values, the order of `withBumperSize`'s arguments, how the chassis inertia comes from mass and bumper size, and which frame the intake `Shape` uses. Check for a tank drive class. Record what was found here, with file and line.
1. **Measure and report only.** Read the `swerve_` connectors and bumper parts, and compute the intake outline, mass and inertia. Show them in the report and on the page. No new Java. Add the connectors to procedure P1 and the settings to docs/config.md.
2. **`RobotPhysics.java`.** Codegen, golden files and a compile test.
3. **`MapleSimConfig.java`.** Add the maple-sim jar to the Java harness, compile against it, and write a short procedure for the robot code.
4. **Pilot.** Try it on 1076's 2026 robot code in simulation, and compare the measured numbers with the ones the programmers typed in by hand.

## Decisions for Bill

1. **Where does this live?** Recommended: in cad2ascope, because it reads the same export and runs in the same build and workflow. The other choice is a separate repo, like cad2mosim.
2. **Connector names for the modules:** `swerve_FL` and the rest, or `frame_module_FL`, which would reuse the frame prefix.
3. **Bumper size:** measured from bumper parts in the CAD, or typed into the config? Many teams don't model bumpers.
4. **How far to go:** stop at `RobotPhysics.java`, which has no maple-sim dependency, or also write `MapleSimConfig.java`?
5. **Mass:** is a config mass required, or may the build use the CAD mass with a warning?
