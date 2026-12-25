# Plan: put back mate connectors that the export leaves off their part

> **Historical record.** First written on 2026-12-25, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: implemented 2026-12-25 on the `misplaced-connectors` branch, waiting for review.

## Why

All four cameras of our demo robot came out at one spot near the robot's center, level and facing forward. In Onshape the connectors are on the lenses.

A mate connector reaches the URDF as an empty link on a fixed joint. For many connectors, Onshape writes that joint so that the connector lands where it would be if its part had never been placed on the robot. Its numbers are right, but they are in the coordinates of the part's own mesh file. The missing step is:

> true place = part's link frame × visual origin × the connector's frame as written (from the root link)

Nothing in the export marks these connectors, and others in the same export are right.

## What twelve real exports show

For each connector we measured the distance to the surface of its part, first as the export places it and then read in the part's own coordinates.

| Export | Connectors | As written | In the part's coordinates |
| --- | --- | --- | --- |
| Demo robot, newest | 4 cameras | 360 to 397 mm | 0 to 1.8 mm |
| 2026 Kitbot | 12 of 14 | 508 to 690 mm | 6.6 mm (the center of a shaft collar's hole) |
| 2026 Kitbot | 2 of 14 | 6.6 mm | 694 mm |
| Our 2025 robot | 6 | 260 to 616 mm | 16 to 19 mm |
| Our 2026 robot | 3 shaft connectors | 621 to 730 mm | 2.5 to 6.5 mm |
| Another robot | 1 camera | 4.7 mm | 8.3 mm (the two are 17 mm apart) |

The two kinds are far apart. The last row is the only connector of a kind cad2ascope uses that can't be told apart. It stays where the export puts it, with a warning.

With the fix, the demo robot's cameras come out as two matching pairs, each tilted up 25.0°, at (362, ±165, 133) and (-364, ±165, 133) mm. The calculation was never told about the matching or the tilt.

**We don't know why it happens.** Our guess is that connectors made in a Part Studio lose their place, and connectors made in the assembly keep it. Nobody has checked that in Onshape yet.

## What changes

A new module, `connectors.py`, runs in `build.read_model` right after the subassembly repair, because it measures against the parts. It looks at the origin and at every `cam_` and `frame_` connector.

1. If both readings are the same place (1 mm, 0.1°), nothing happens. This is normal for a part at the root.
2. A connector moves if the other reading is near its part's surface, and the reading as written is outside the box around the part, at least 5 cm further away and at least 3 times as far. Inside the box counts as on the part, because a connector can sit at the center of a hole or of a cube.
3. A connector is right, with no message, if the same test comes out the other way, or if it touches the surface and the other reading doesn't.
4. Anything else stays as written, and a warning says how far off it could be.

A part with several meshes gives one reading for each mesh. If the numbers fit two meshes that would put the connector in different places, it stays as written with a warning.

### The robot origin

`ascope_origin` places everything else, and it is often off its part on purpose: P1 asks for it on the floor. An origin on the floor, whose part was drawn around its own middle, can look exactly like a misplaced one. So the robot has to agree too. A sensible origin is within 20% of the robot's size from its middle, and within 20% of its height from its bottom (or its top, because an origin with Z down is turned over later).

- It moves only if its part says so, the new place is sensible, and the old one isn't.
- If the old place is sensible and the new one isn't, it stays, with no message.
- If both are sensible, the one on the floor wins if it is the one in the export. Otherwise it stays, with a warning.

The check for Z pointing down ([origin-flip-plan.md](origin-flip-plan.md)) runs afterward, on the repaired origin.

## Also changed

The joint names and the origin in the config are now checked before any mesh is read. Before, `build_model` did it, which would now be too late to report a config mistake first.

The warning gives how far each connector moved, and says what to do if it was off its part on purpose.

## Limits

- **A right connector can be moved.** If a connector is off its part on purpose and near the export's root, and its part was drawn around its own middle, the export is the same as for a misplaced one. For example, a `frame_` at the middle of the robot that belongs to a wheel is moved onto the wheel. The robot origin has an extra check for this. Cameras and frames don't, because nothing about the robot says where they should be. The way out is to add the connector on a part that is right at that spot.
- We considered moving a `frame_` only when other connectors in the same export are misplaced too. We didn't, because it settles little: the Kitbot has right and misplaced connectors in one export, and a lone misplaced frame would stay wrong. In the real exports, misplaced connectors are far more common than right ones.
- A `frame_` point far out in the air, away from its part, can't be told apart by distance alone. It stays, with a warning.
- A connector on a very large part can land inside the part's box by chance when it is misplaced. It stays, with a warning.
- `cad2ascope inspect` doesn't mention the fault, because it reads no meshes.
