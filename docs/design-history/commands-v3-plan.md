# Robot code for Commands v3

> **Historical record.** First written on 2027-01-01, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: built 2027-01-01. Bill approved building it that day.

WPILib 2027 has a second command library, Commands v3, next to Commands v2. AdvantageKit has a v3 version of each command-based template. In those projects, cad2ascope's `RobotVisualizer.java` and `SweepRobotModel.java` did not build, because they used classes from v2. Nothing else that cad2ascope writes uses commands.

## How cad2ascope knows the version

It reads the files in the project's `vendordeps` folder and looks for WPILib's own IDs for the two libraries. There is no setting, for three reasons:
- A project can't use either library without its file there.
- Each file says that it conflicts with the other, so a project has one answer.
- A setting could disagree with the project, and students would have one more thing to get right.

Commands v2 has the same ID in 2026 and 2027. Everyone who has v2, and every 2026 project, gets the same two files as before, byte for byte. With neither library or with both, the files are for v2 and a warning says what to do. The warning comes only in the run that writes the files.

**A team that changes version** keeps its old files, because they are written once and then belong to the team. cad2ascope reads their imports, and warns when they don't match the project's library.

## What the v3 files do

- **`RobotVisualizer` is a plain class.** In v2 it is a subsystem only to get a `periodic()` call. A v3 `Mechanism` has no `periodic()`, and WPILib's comments give `Scheduler.addPeriodic` for code that logs and controls nothing.
- **It has to be made in `Robot`.** v3 ends a callback when the opmode or the robot mode that it was made in ends. WPILib reports no mode until the robot program has started, so a callback made in `Robot`'s constructor runs in every mode.
- **`SweepRobotModel.sweep(...)` returns a command.** v3 commands are functions that pause with `coroutine.yield()`, so the sweep is one loop over the signals. `whenExited` clears the drawing when it ends or is canceled.
- **The sweep requires no mechanism.** So it also runs while the robot is disabled, as in v2.

Both versions count loops and not time, draw the same poses, and end by themselves. The v3 command takes one more loop to end.

## Where a mechanism sends its position

Both calls go right after `Logger.processInputs`, because that is the one place that has the position in every loop, in both versions and in replay. In v3 that code is a method that the mechanism gives to `addPeriodic`, as AdvantageKit's v3 templates do. P3 says this, and how to match the code's zero and direction to the CAD's.

The visualizer has to be made before the mechanisms, so its callback runs first and the model is one robot loop (20 ms) behind. That is too little to see.

## What was run

On the WPILib 2027 beta (`2027.1-1.0-beta`) with AdvantageKit `27.0.0-beta-1`, in simulation:
- **The same robot in both schedulers:** every drawn frame was the same in v2 and v3, for a full sweep, a second sweep and a canceled one.
- **AdvantageKit's vision templates, v2 and v3,** on a GitHub Linux computer. With cad2ascope's files and the steps in [vision-template.md](../vision-template.md), both build and their tests pass. Then the sweep ran inside each robot program. Each mechanism moved, the drawing went back to the measured positions, and it followed them while disabled, in teleop, in autonomous and in teleop again.
- **A v3 project with opmodes,** on a Mac: the same result.
- **A longer chain in that project:** a pivot that carries a two-stage elevator, with a wrist on top (the `pivot_elevator` fixture: four joints, three signals). In the sweep, each joint covered its full travel, and the parts after it rode along.
- **One mechanism at a time:** stand-in mechanisms with AdvantageKit IO classes, each on a branch of its own. Each branch built, passed its tests and moved only its own mechanism. Merged together, all three moved.
- **AdvantageKit's log replay:** with empty IO classes, so that the positions could come only from the log, the replay drew the same poses at the same times as the first run.

`tests/test_codegen.py` keeps this true. It runs the two v3 files in the real v3 scheduler and compares each frame with poses worked out in numpy.

**Not run:** a real robot, and the result seen in AdvantageScope.
