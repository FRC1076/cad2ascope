# Plan: a first Elastic dashboard

> **Historical record.** First written on 2026-12-29, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: approved by Bill on 2026-12-28 (Eastern time), and built the same night. Its size comes from the frame in [reach-plan.md](reach-plan.md), so it was built on top of that work.

## Why

[Elastic](https://github.com/Gold872/elastic_dashboard) is the dashboard many FRC drivers use. A new layout starts empty, with a robot 0.85 m square. Someone has to add a gauge for each mechanism and type its limits, which are already in the CAD.

## What it does

After a build of an FRC robot, the page's **Start a driver dashboard** section gives:

- a layout file to download, with the field and a gauge for each mechanism;
- the Java that sends the values, to copy into `Robot.java`.

## Choices

- **The code comes with the layout.** A gauge with no value looks broken. The Java that cad2ascope writes sends the poses of the parts, not each mechanism's position, so the layout alone would show nothing.
- **2026 and 2027 robots get different code and names.** WPILib 2027 has no `SmartDashboard`. `Telemetry` replaces it, and its values land under `/Telemetry` (read at allwpilib tag v2027.1-1.0-beta). The layout for a 2027 robot also tells Elastic that positions start at the center of the field.
- **One file format for both.** Elastic v2026.1.2 and v2027.0.0-beta1 both write layout version 1.0, with the same names for gauge settings. The 2026 release ignores `coordinate_system`.
- **Turning mechanisms get a round gauge in degrees, and sliding ones a bar in meters**, both with the robot code's zero. A mechanism with no limits gets none, and the page names it.
- **The robot's size is the frame without bumpers**, because the CAD often has no bumpers. The page says so.
- **The field picture is 2026's.** Elastic 2027.0.0-beta1 has no 2027 FRC field. Look again when it does.
- **Nothing for FTC robots.** Their code has no WPILib.
- **`manifest.json` doesn't change**, and the page counts nothing new.

## Checked

On 2026-12-29, Elastic v2027.0.0-beta1 was built from its source for the web, and opened the layout of a small 2027 test robot. With values sent under the names in the code, the field showed the robot in the right place at its size, and both gauges showed their values and limits. Elastic v2026.1.2 did the same with a 2026 layout. The code was compiled against WPILib 2026 and 2027, which `tests/test_elastic.py` does in CI.

## Not done

- Limits that change with the season, or colors for "at the limit".
- Putting the layout in the robot repo, so Elastic can load it from the robot.
