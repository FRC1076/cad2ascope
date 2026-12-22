# Plan: mass and inertia in manifest.json

> **Historical record.** First written on 2026-12-21, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: implemented 2026-12-21 on the `mass-and-inertia` branch.

## Why

Onshape writes a mass, center of mass and inertia for every part, and cad2ascope threw them away. A physics simulator needs them for each moving group, and only cad2ascope knows which parts belong to which group. PLAN §1 put simulation itself out of scope, and it still is. This adds simulator-neutral data only. A tool for one simulator stays in its own repo and reads the published `manifest.json`, the way cad2mosim does.

## What it does

`urdf.py` reads `<inertial>`. `mass.py` combines the parts of each group with the parallel axis theorem. `ascope.py` writes the result. docs/config.md lists the fields.

- Robot frame at the export pose, because `T0` and the meshes already use it. To get a component's values in its own joint frame, use the inverse of `T0`.
- Parts that are filtered out of the meshes still count.
- A missing or impossible `<inertial>` never stops a build. The part is counted in `parts_without_mass`.
- Mass problems go in their own section of `report.md`, not under Warnings, because most users only want the AdvantageScope model.

## What Onshape writes (three real exports, 2026-12-21)

Every visible part had an `<inertial>`. Parts with no material are the catch: Onshape's own Mass Properties panel leaves them out, but the URDF gives them a density of about 1 kg/m³. In a 34 kg robot, a 2.28 liter battery had a mass of 2.28 grams, and the roboRIO, power hub and motors were the same.

The file does not say which parts those are, so `mass.py` compares each part's mass with the volume of its mesh and flags anything below 5 kg/m³.

| Export | Total mass | Visible parts | Below 5 kg/m³ | Between 5 and 20 kg/m³ |
| --- | --- | --- | --- | --- |
| 2026 robot | 30.2 kg | 1,069 | 211 | 2 |
| 2025 robot | 69.9 kg | 1,166 | 251 | 2 (bumper foam, 9.6) |
| Demo robot | 34.5 kg | 553 | 59 | 0 |

cad2ascope does not guess the missing mass. Whoever uses the numbers decides, for example by scaling to the weight measured at inspection.

## Not done

- Whether a mass override in Onshape reaches the URDF has not been checked.
- Parts with a wrong material, or a simplified supplier model with the wrong density, cannot be found this way.
