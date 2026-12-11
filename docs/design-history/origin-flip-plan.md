# Plan: turn an upside-down `ascope_origin` right side up

> **Historical record.** First written on 2026-12-01, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: approved by Bill and implemented on 2026-12-01 (branch `origin-flip`). As built, `build_model` takes the heights as a function it calls after its own joint and origin checks, so a config mistake is still reported before any mesh is read.

## Why

On 2026-12-01 Bill exported a new robot with `ascope_origin` on a cube on the bellypan. The connector's +X pointed to the front, but its +Z pointed down. cad2ascope built it without a complaint, and the robot rendered upside down: the drivetrain on top, the elevator hanging below. In Onshape, a mate connector's Z axis is the easiest thing to get backward, because it follows the face it snaps to.

Bill's call: don't warn about it. cad2ascope should flip the frame and build the robot right side up.

The same export also answered Phase 0 A6, which asked how Onshape exports mate connectors. They come through as an empty link named after the connector. Onshape adds a tiny `<inertial>` to that link but no visual. The link hangs on a fixed joint with the same name, whose parent is the part the connector sits on. That is what `export.py` assumed. The connector is lost if "Export rigid subassemblies as a single link" is on, because the rigid subassembly is merged into one link.

## What changes

### 1. Decide whether the origin is upside down (new, in `grouping.py` or a small `origin.py`)

- Place every visible part of the robot at the export pose, in the `ascope_origin` frame, the same way `place_groups` does. Use all parts, including moving components and frozen mechanisms.
- Take the lowest and highest vertex heights, `z_min` and `z_max`.
- A robot stands on the floor and rises from it. With the connector right side up, most of the robot is above it: `z_max > -z_min`. With +Z pointing down, it is the other way around.
- **Upside down if `-z_min > z_max`.** Then the robot frame is the connector frame turned 180° about its own +X axis. This keeps +X to the front and flips +Y and +Z, so the frame stays right-handed and +Y still points left.
- **Too close to call:** if the two heights are within 10% of the robot's height, the robot is not flipped, and the build adds a warning. This happens only when the connector sits near mid-height. The warning tells the student to put the connector on the floor plane with the blue Z arrow up.
- Only the 180° case is handled. A Z axis pointing sideways, or an X axis pointing backward, can't be told from the geometry alone: a robot's front and back look alike to a bounding box. Those stay the student's job, and the procedures keep saying so.

### 2. Apply the flip in one place

`build_model` computes `robot_from_world = invert(world[origin])`. With the flip it becomes `Rx(π) @ invert(world[origin])`.

Everything downstream reads robot frame from that one matrix:
- component T0;
- the base and component meshes;
- `cameras` entries and `frame_` frames;
- the PhotonVision `robotToCamera` transforms;
- the generated Java.

So no other module needs a change, and the output is the same as if the student had flipped the connector in Onshape.

### 3. Load each mesh only once

The check needs vertices before `build_model`, and `place_groups` loads the same files afterward. Move the per-path mesh cache from `place_groups` onto the `Export` object, so the check and `place_groups` share it. `analyze()`, which `codegen` uses, runs the same check, so generated Java and the robot folder always agree.

### 4. Say what happened, without a warning

- The build output gets one line: "ascope_origin's Z axis pointed down in the export, so cad2ascope turned the robot frame over. Nothing needs to change in Onshape."
- `report.md` and `manifest.json` record `origin_flipped: true`.
- This is not a warning, and it doesn't count in the warning total.
- `report.md`'s camera-and-frame movement comparison already uses the robot frame. A student who later fixes the connector in Onshape sees no change in the output. That's the point.

### 5. Error message for a missing connector

Add one sentence to the "not in the export" error: "If it is inside a subassembly, export with 'Export rigid subassemblies as a single link' turned off." Update P5's quoted fragment with it; `test_docs.py` checks the two match.

## Tests

- **Oracle test:** a new fixture, `flipped_origin`, is `single_revolute` with `ascope_origin` turned 180° about X. Its expected output is the upright fixture's `config.json` and generated Java, to 1e-9. The fixture generator also builds a check that the flip is detected. No hand-edited outputs.
- **Too-close-to-call test:** a fixture with the origin at mid-height is not flipped and produces the warning.
- **Unchanged fixtures:** the existing fixtures and golden files must not change, since their origins are already right side up.
- **The real exports:** the 2025 and 2026 builds are unchanged. Bill's upside-down export builds right side up, and the zero-pose render shows it standing on its wheels.

## Docs

- **PLAN §4 C2:** "[Changed 2026-12-01, Bill:] If +Z points down, cad2ascope flips the frame. +X must still point to the front."
- **DECISIONS:** a new entry for the flip, decided by Bill.
- **phase0-findings.md:** A6 answered, with the URDF excerpt and the rigid-subassembly finding.
- **The `export.py` header:** the A6 assumption moves from "still unverified" to "confirmed".
- **P1 and P2:** add "If the Z arrow comes out pointing down, that's fine; cad2ascope turns it over."

## Not in this change

- **Moving the origin down to the floor:** a connector placed on the bellypan, not the floor plane, still leaves the robot floating by that height. cad2ascope could also lower the robot so its lowest point touches the floor. That's a separate decision for Bill: it changes what the connector means, and a robot whose bumpers hang lower than its wheels would sit wrong.
- **Version:** the release stays 0.1.0 until Bill asks for a new one. Robot repos keep the pinned tag.
