# Plan: a sweep log, so AdvantageScope can show the CAD moving without robot code

Status: proposed 2026-12-01, waiting for Bill's review.

## Why

Today, the only way to see a cad2ascope robot move in AdvantageScope is through robot code: the generated `RobotModel.java` and `RobotVisualizer`, run on a robot or in simulation. A Design student checking an export has no robot code to run. The previews (`cad2ascope render`) show each mechanism at its limits, but only as still pictures, and not in AdvantageScope itself.

AdvantageScope can open a log file without any robot. If cad2ascope writes a short log in which every mechanism sweeps through its range, a student can open the model in AdvantageScope's 3D Field and watch it move. That checks the robot asset itself: `config.json`, the zeroed transforms and the meshes, in the program the team will actually use.

## What already exists

- **`render.component_poses(manifest, signals)`** (`src/cad2ascope/render.py`) computes every component's pose from `manifest.json`. It runs the same chain as the generated `RobotModel.componentPoses`, and `tests/test_codegen.py` already checks the Python and Java against each other.
- **`render.signal_ranges(manifest)`** gives each signal's range in robot-code units, from the Onshape mate limits.
- **The Java test harness** (`tests/java_harness.py`) compiles and runs Java against real WPILib jars. Locally that's WPILib 2026; in CI it's 2026 and 2027. Those jars include WPILib's own log reader.

So the new work is a log-file writer, a timeline, and a command to run it.

## The file format, as confirmed in WPILib's source

Checked on 2026-12-01 against allwpilib `main` (a341871207) and tag `v2026.2.1`:

- **File layout** (`datalog/doc/datalog.adoc`):
  - The header is `WPILOG`, then the version `0x0100` as 2 bytes, then a 4-byte length, then an extra header string.
  - Records follow. Each has a 1-byte bitfield giving the size of the entry ID, payload-size and timestamp fields, then those fields, then the payload. Timestamps are in microseconds, and everything is little-endian.
  - Entry ID 0 is for control records. A Start record (type 0) gives an entry's ID, name, type string and metadata. It must come before that entry's data.
- **Struct types** (`wpiutil/doc/struct.adoc`, and the Java `Struct` interface): an entry holding a struct uses the type string `struct:<Name>`, and an array uses `struct:<Name>[]`. The data is the members packed in order, little-endian, with no padding. An array is the elements back to back, and its length comes from the payload size.
- **Schemas** (`DataLog.addSchema` in C++ and Java, the same in 2026 and on main): each struct type used is published as an entry named `/.schema/struct:<Name>`, of type `structschema`, whose payload is the schema text.
- **The four geometry schemas** (`wpimath/.../geometry/struct/*Struct.java`):

  | Type | Schema |
  | --- | --- |
  | `Pose3d` | `Translation3d translation;Rotation3d rotation` |
  | `Translation3d` | `double x;double y;double z` |
  | `Rotation3d` | `Quaternion q` |
  | `Quaternion` | `double w;double x;double y;double z` |

  So a `Pose3d` is 7 doubles, 56 bytes: x, y, z, then the quaternion w, x, y, z.

AdvantageScope reads these files with `src/hub/dataSources/wpilog/WPILOGDecoder.ts`. That decoder is the reference if anything about how AdvantageScope reads them turns out unclear during implementation.

## What changes

### 1. `wpilog.py`: a minimal log writer

- Writes the header, Start records, and data records with fixed field widths: a 4-byte entry ID, a 4-byte payload size and an 8-byte timestamp. That's allowed by the spec, simple, and makes the bytes predictable.
- Supports only the types the sweep needs: `double`, `struct:Pose3d`, `struct:Pose3d[]`, and the four `structschema` entries.
- Converts a 4×4 pose into a translation and a quaternion. To keep the output byte-for-byte repeatable across platforms, the same rule as the JSON files applies:
  - the quaternion is normalized with w ≥ 0;
  - every number is rounded to 1e-9 before packing.
- About 150 lines with no new dependencies; Python's `struct` module covers the binary packing.

### 2. The sweep timeline (`sweep.py`, or a function in `render.py`)

It's built from `manifest.json` alone, so it works on any built robot folder, at 50 Hz (every 20,000 µs):

1. **Hold the export pose for 1 second.** Every signal is at its zero offset, so the components sit exactly where Onshape exported them.
2. **A slow spin in place.** *[Added 2026-12-01, Bill:]* `RobotPose` turns one full 360° turn about the robot's vertical axis, counterclockwise seen from above (positive yaw in WPILib's frame). It takes about 8 seconds, easing in and out, the way a swerve drive spins in place. The position stays fixed, and the mechanisms hold the export pose, so the student sees the whole robot from every side before anything moves. The spin ends facing the start direction.
3. **Each signal on its own**, in manifest order: ease from the export pose to the signal's minimum, then to its maximum, then back, over about 4 seconds. Continuous joints, which have no limits, make one full turn. A prismatic joint with no limits stays put, and the command says so.
4. **All signals together**, the same way, so linked mechanisms such as a cascade elevator and a wrist move at once.
5. **Hold the export pose for 1 second.**

For a robot with one or two signals, that's about 23 seconds.

The log entries:

| Entry | Type | What it holds |
| --- | --- | --- |
| `RobotPose` | `struct:Pose3d` | A fixed spot on the field, so the robot isn't half off the edge at the field corner, turning only during the spin |
| `ComponentPoses` | `struct:Pose3d[]` | `component_poses(...)` at each step, in component order, the same order as `config.json` |
| `Signals/<name>` | `double` | Each signal's value, so a line graph shows what's moving |

### 3. A command: `cad2ascope sweep-log <folder> [-o FILE]`

- It reads a built robot folder, like `render` does, and writes `cad/previews/sweep.wpilog` by default, next to the preview PNGs.
- The build doesn't write it automatically. Keeping it a separate command keeps the robot folder exactly what AdvantageScope loads.
- **Local app:** `cad2ascope app` gets a "Download sweep log" link next to the asset folder.
- **The robot-repo workflow:** it could write the log next to the previews in the same step. That's a one-line change to the template, left as an option.

### 4. Student procedure

Add a short section to P4 (view the model) on opening `sweep.wpilog` in AdvantageScope:
1. Open the 3D Field tab.
2. Choose the robot model.
3. Drag `RobotPose` onto the robot and `ComponentPoses` onto its components.
4. Press play.

The exact clicks are to be confirmed in the current AdvantageScope during the manual check, not written from memory.

## Tests

- **Read back with WPILib's own reader.** A Java test in the existing harness opens the file with WPILib's log reader (`DataLogReader`, `edu.wpi.first.util.datalog` in 2026 and `org.wpilib.datalog` in 2027). It decodes each `ComponentPoses` record with `Pose3d.struct`, and compares each pose to the Python `component_poses` at that timestamp, to 1e-9. It also checks the entry names and types and the schema entries. This tests the file against WPILib's code, not against our reading of the spec. It runs for 2026 locally and for both years in CI.
- **Fixtures:**
  - `nested_chain`: a turret with a hood on it, plus a camera on each;
  - `coupled`: a cascade elevator, linked by a relation, with a wrist.
- **Repeatability:** writing the same folder twice gives identical bytes. A golden `sweep.wpilog` for one fixture catches accidental format changes.
- **The spin:** `RobotPose`'s yaw only ever increases, from 0 to 360°, its position never changes, it ends where it started, and the components hold the export pose throughout. The Java read-back checks this with `Pose3d.struct` too.
- **Edge cases:** a robot with no moving components still gets a valid log, holding just `RobotPose`, which still spins, and an empty `ComponentPoses`.
- **Real export:** the team's test robot, built from today's export with `j_elevator` listed, sweeps its elevator over the 1.63 m of travel the previews show.
- **Manual check (Bill):** open the log in AdvantageScope, the current release that robot repos use, and confirm the mechanisms move as in the previews.

## Docs

- PLAN: a new subsection under §6, and a row in §11.
- README: the command in its table.
- P4: the section above.
- The P5 troubleshooting page, if the command has error messages worth listing.

## Decisions for Bill

1. **Field position:** where `RobotPose` puts the robot. The proposal is a fixed spot a couple of meters in from the blue alliance wall, facing downfield. It could also be a `sweep_log:` option in the config.
2. **When it's written:** a separate command, as proposed, or by every build, which would add a file outside the robot folder.
3. **The workflow template:** whether CI writes the log next to the previews and links it in the report.
4. **Timing:** an 8-second spin, then about 4 seconds per signal, eased, as proposed.

## Not in this change

- **An AdvantageScope layout file** that sets up the 3D Field tab automatically. AdvantageScope's layout format is not documented, so cad2ascope shouldn't write one.
- **Live NetworkTables playback.** That would mean depending on robotpy's NT library and running a server, which is too much for a CAD check.
- **Realistic motion.** The sweep shows range of motion, not match behavior; for that, use robot code in simulation.
- **Moving cameras.** AdvantageScope's camera views come from `config.json` and are fixed to the robot, as today.
