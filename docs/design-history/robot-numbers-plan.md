# Plan: robot numbers on the page

> **Historical record.** First written on 2026-12-28, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: approved by Bill on 2026-12-28, and built the same day. It uses the mass data from [mass-plan.md](mass-plan.md) and [part-weights-plan.md](part-weights-plan.md).

## Why

PathPlanner and Choreo need the robot's mass and its moment of inertia. PathPlanner's page says the inertia can come from CAD, but neither tool reads CAD, so students work it out by hand or guess. cad2ascope already writes the mass, balance point and inertia of every moving group to `manifest.json`.

## What it does

After a build, the page's **Robot numbers** section shows:

- the mass, turning inertia and balance point of the whole robot, with a Copy button for the first two;
- the range of the turning inertia as mechanisms move;
- for each mechanism, its moving mass and travel, and its inertia about the pivot if it turns.

The student can type the robot's real weight, and everything is worked out again.

## Choices

- **Copy, not write.** cad2ascope doesn't change a team's PathPlanner or Choreo files.
- **`manifest.json` doesn't change**, so cad2yaps and cad2mosim-mod are not affected. The build keeps what else is needed in memory.
- **Missing weight goes to the parts with no material first, where those parts are.** cad2yaps scales each group in place, because the manifest doesn't say where in the group they are. That isn't good enough here. In FIRST's 2026 Kitbot, 217 of 311 parts have no material, bumpers and battery included. Scaling in place gave a 60 kg Kitbot 4.0 kg·m². With the weight where the parts are, it is 5.5 kg·m². A flat plate of the same size and weight would be 7.0 kg·m².
- **Those parts get at most what they plausibly weigh:** the density of aluminum (2700 kg/m³), or 300 kg/m³ for a part named "bumper", which is mostly foam and wood. Without a limit, one small part can get everything: in one test robot a 1.5 liter part got 28 kg. The Kitbot's bumpers would get about 38 kg of a 60 kg robot. Past the limit, the whole robot is scaled alike. Both densities are our estimates. At 2700 kg/m³ the Kitbot's battery weighs 5.8 kg.
- **The range moves one signal at a time**, like the sweep log (DECISIONS #23), because the robot may never reach a pose with every mechanism at a limit. Two mechanisms together can go past the range.
- **A mechanism counts everything it carries**, at the export pose. That is what `ElevatorSim` and `SingleJointedArmSim` need.
- **Bumpers are found by name.** With no part named "bumper", the page says the inertia is probably too low. FTC robots don't get this warning.

## Not done

- Gear ratios, wheel sizes and motors are not in the export.
- The numbers are only on the page. There is no command for them, and they are not in `report.md`.
