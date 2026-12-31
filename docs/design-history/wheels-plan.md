# Plan: the wheels in manifest.json

> **Historical record.** First written on 2026-12-30, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: implemented 2026-12-30 on the `wheels-in-manifest` branch. Bill approved the idea the same day.

## Why

A simulator has to know how high the robot's origin is above the floor, and how far apart the wheels are. It could only measure the finished model, and there the wheels are simplified. A round wheel with a few dozen triangles left is a block, and its lowest corner lands somewhere else each time the triangle limit changes. On one swerve robot whose wheels really reach 3.1 mm below the origin:

| Triangle limit | Lowest point of the model |
| --- | --- |
| 300,000 | -0.1 mm |
| 500,000 | -7.4 mm |
| 800,000 | -4.8 mm |
| not simplified | -3.1 mm |

The distance between the left and right wheels, measured the same way, went from 0.55 m to 0.53 m.

## What it does

`wheels.py` measures the chassis after its parts are placed and before `reduce.py` simplifies them. `ascope.py` writes the `wheels` block. [docs/config.md](../config.md) describes it.

- **Finding the wheels.** The export doesn't say which parts are wheels, and names differ from team to team. So it cuts a 2 cm slice off the bottom of the chassis and sorts what is there into pieces at least 6 cm apart. A piece is a wheel if it comes within 4 mm of the lowest point and is at least 4 cm long.
- **When it isn't sure, it says so.** The block is `null` unless there are at least four wheels with half on each side. A wrong number is worse than none.
- **A piece that crosses the robot's center line is skipped.** Two exports of a real robot have an intake roller 3 mm off the floor, across the middle.
- **`lowest` is the lowest wheel,** not the lowest part. Something that hangs 2 mm lower doesn't change it.
- **Only parts that are in the model count,** by the same filter that `reduce.py` uses. Onshape's `origin_cube` helper parts never count, because configs from older versions don't name them.

## What doesn't change

The model files, `config.json`, the generated Java, `report.md` and the page. The rest of `manifest.json` is the same too, so a tool that doesn't know the block can ignore it.

## Not done

- Robots with three wheels, or with one wheel in the middle, get `null`.
- A wheel's radius and which way it points. No tool needs them yet.
- A robot with something on its chassis that hangs more than 4 mm below the wheels gets `null`.
