# Plan: warn about misplaced subassemblies

> **Historical record.** First written on 2026-12-23, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: implemented 2026-12-23 on the `warn-misplaced-parts` branch, then replaced the same day, before any release. [moved-twice-plan.md](moved-twice-plan.md) repairs these subassemblies instead of only warning, and this check was removed.

## Why

In Onshape's export of FIRST's 2026 Kitbot, the six wheels and the gearboxes are in the wrong place, up to 0.46 m below the floor. The assembly looks right in Onshape. cad2ascope built the model anyway. The only related warning said that `ascope_origin` might be at the wrong height, which was not the cause.

Each of the seven is one link with 14 to 202 meshes. The meshes are already in whole-assembly coordinates, but the link has its own placement too, so they are moved twice. With the meshes hung on the URDF root instead, all seven land where they belong. It is not known why Onshape does this, or which export settings that Kitbot export used.

## What it does

`meshes.misplaced_links` looks at links with several meshes. It flags one when the middle of the link is outside the robot as placed, but inside it with the meshes at the root. "The robot" is the middle 96% of the parts with one mesh, plus 5 cm. `place_groups` turns that into one warning. cad2yaps and cad2mosim-mod call cad2ascope for this step, so they get the warning when they move to a release that has it.

The idea of comparing the two placements came from the cad2mosim-mod work.

## Checked on real exports

| Export | Links with several meshes | Flagged |
| --- | --- | --- |
| 2026 Kitbot, with only `ascope_origin` added | 28 | 7, all correct |
| The same, with those parts put back | 28 | 0 |
| 1076 Demo Robot, two versions | 0 | 0 |
| Another robot, with a turret, three exports | 5 each | 0 |

## Choices

- **It warns and does not repair.** Moving the meshes fixed the Kitbot, but one robot is not enough to trust that on every export.
- **It compares middles, not whole parts.** Requiring the whole part to fit inside the robot missed all seven, because wheels and gearboxes sit at its edges.
- **It needs at least 10 parts with one mesh.** With fewer, it can't tell where the robot is.

## Not done

- A part with one mesh is never flagged. The cad2mosim-mod work saw misplaced parts of that kind in the 2025 robot.
- The 2025 robot was not tested here. That work reports 23 suspects in it.
- Nobody has tried whether turning off "Export rigid subassemblies as a single link" fixes the Kitbot. The warning suggests it because each misplaced part is a whole subassembly in one link.
