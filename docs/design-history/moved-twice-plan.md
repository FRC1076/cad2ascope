# Plan: put back subassemblies that the export moves twice

> **Historical record.** First written on 2026-12-23, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: Bill asked for a check and repair on 2026-12-23. Implemented on branch `moved-twice-parts`, waiting for review.

## Why

FIRST's 2026 Kitbot builds with its wheels and gearboxes up to 0.5 m from the frame, and cad2ascope says nothing. The session that works on cad2yaps found it. Our own robots' exports have the same fault.

Onshape can export a whole subassembly as one link with many meshes, even with "Export rigid subassemblies as a single link" off. Normally those meshes are placed in the link's own frame. In the faulty links they are already placed in the robot's frame, and so is the center of mass. The link's frame then moves everything a second time.

We don't know why Onshape does this, or how a team could avoid it.

## What six real exports show

| Export | Links with many meshes | Moved twice |
| --- | --- | --- |
| 2026 Kitbot | 27 | 7: six wheels and the gearboxes |
| Our 2025 robot | 58 | 42: chain, pulley and clamping blocks, and five `uc_844` subassemblies |
| Our 2026 robot | 12 | 1: a turret subassembly |
| Our 2026 robot, rigid subassemblies as single links | 22 | 0 |
| 2025 Kitbot | 2 | 0 |
| Demo robot | 0 | 0 |

The counts leave out links whose frame is the robot's own frame, since moving them twice changes nothing.

The two kinds are far apart. Take the distance from the link's frame to the box around its meshes:

- Good links: 0 in all of them, because the frame sits on the part.
- Moved links: 0.20 m or more. The one exception is the Kitbot's gearbox subassembly, which spans the whole robot, so the frame is always inside its box.

**Check that the repair is right.** For each repaired link we measured the distance from its surface to the closest other part. Real neighbors touch, so it should be a few millimeters.

| Subassembly | Links | As exported (median) | Repaired (worst) |
| --- | --- | --- | --- |
| Kitbot wheels | 6 | 114 to 186 mm | 2.9 mm |
| Kitbot gearboxes | 1 | 156 mm | 2.0 mm |
| 2025 elevator clamping blocks | 24 | 112 mm | 2.6 mm |
| 2025 cascade pulley blocks | 8 | 50 to 58 mm | 2.2 mm |
| 2025 .35 chain turnbuckles | 4 | 85 mm | 1.2 mm |
| 2025 .25 chain turnbuckle | 1 | 329 mm | 25.2 mm |
| 2025 `uc_844` subassemblies | 5 | 40 mm | 0.7 mm |
| 2026 turret subassembly | 1 | 9.5 mm | 1.8 mm |

The .25 turnbuckle is much closer than before but still not touching anything. We don't know why. The turret result is weaker evidence than the others, because that subassembly was already near other parts.

With the repair, the whole Kitbot is 0.83 m square and its lowest point is 3 mm below the floor.

## What changes

A new module, `moved_twice.py`, runs right after the export is read and before anything looks at where parts are. A repaired link gets its meshes and center of mass turned back into its own frame, so placement, mass, the origin check and the generated Java need no change.

A link counts as moved when it has more than one mesh and:

1. its meshes are over 5 cm from its own frame, and at least twice as close to the spot where that frame is on the robot, **and**
2. it, or another copy of the same subassembly, is within 10 cm of that spot, or lands off the robot as exported and on it when moved once.

A subassembly as big as the robot can't pass the first test. It counts only if it lands off the robot, would land on it when moved once, and the same export has another moved link.

"On the robot" is the box that holds the middle 96% of the parts with one mesh, plus 5 cm. With fewer than 20 such parts, that test isn't used.

The build adds one warning that names the subassemblies. It is a warning, not a note, because the repair is a judgment and someone should look at the preview.

`build.read_model` does the repair and then builds the model. Other tools that read an export through cad2ascope should call it instead of `build_model`. cad2mosim-mod calls `build_model` itself today, so it needs that change to get the repair.

## What this replaces

Pull request #67 added a warning about the same fault a few hours earlier ([misplaced-parts-plan.md](misplaced-parts-plan.md)). It flagged a link that lands off the robot but would land on it at the root. We ran that check after the repair on all six exports, to see if it still added anything. It flagged one link, a camera at the edge of the 2026 robot that is where it belongs, so the check was removed.

On the 2025 robot, that check found 21 of the 42 moved links. The rest land inside the robot, where only the distance from their own frame gives them away.

The cad2yaps work compared this repair with its own hand-made repair of the 2026 Kitbot, and reports that every part's bounding box matches.

## What was tried and dropped

**Correcting parts on a raised mechanism.** The link frames of the 2025 elevator parts are 0.33 m higher than their meshes say. That looked like a raised elevator with out-of-date meshes, so we tried moving each copy to match the copy closest to its own frame. Measured against their neighbors, that put parts up to 0.3 m off. The meshes were right and the link frames were wrong.

**Checking only for parts below the floor.** That finds the Kitbot, but the 2025 robot's parts land as high as 2.2 m, not below the floor.

## Limits

- A link with one mesh is never repaired. We haven't seen a faulty one that we could prove.
- A robot-sized subassembly that is the only faulty link in an export is not repaired.
- `cad2ascope inspect` doesn't mention the fault, because it reads no meshes.
- `mesh.exclude_names` can still leave out a part that is wrong after the repair.
