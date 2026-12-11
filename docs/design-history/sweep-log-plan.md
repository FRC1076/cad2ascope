# Plan: a sweep log, so AdvantageScope can show the CAD moving without robot code

> **Historical record.** First written on 2026-12-01, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: implemented 2026-12-02 on the `sweep-log` branch (PLAN §6.7). Proposed 2026-12-01; Bill made every decision on 2026-12-02 (listed at the end).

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
| `RobotPose` | `struct:Pose3d` | The robot's spot on the field, by default the center (below). It turns only during the spin |
| `ComponentPoses` | `struct:Pose3d[]` | `component_poses(...)` at each step, in component order, the same order as `config.json` |
| `Signals/<name>` | `double` | Each signal's value, so a line graph shows what's moving |

### Where the robot sits on the field

*[Decided 2026-12-02, Bill:]* By default, the robot sits at the **center of the field**, facing downfield toward the red alliance (heading 0).

- **The center comes from WPILib's own field size.** WPILib's default field (`AprilTagFields.kDefaultField`, `k2026RebuiltWelded` in 2026.2.1) is 16.541 m × 8.069 m (`2026-rebuilt-welded.json`), so the center is (8.2705, 4.0345). The center is the same point whether the field's origin is at the blue or the red corner, so the robot lands in the middle whichever way AdvantageScope draws the field.
- **The size is a small table in cad2ascope, one row per season**, copied from WPILib's AprilTag layout files (the `field` length and width), with the source recorded. A new season adds one row. The default uses the season that matches `codegen.wpilib` in the config.
- **A different position** is given as x and y in meters and a heading in degrees, in WPILib field coordinates (blue origin):
  - **In the web UI** (`cad2ascope app`): three optional boxes, X, Y and heading, next to the "Download sweep log" link, filled in with the field center and 0°. Changing them and downloading again writes a new log; the robot build isn't redone.
  - **On the command line:** `--position X Y HEADING`.
  - The robot-repo workflow always uses the default.
- An out-of-range position (off the field) is allowed but gets a warning, since a student might want the robot next to the field on purpose.

### 3. Every build writes the log, and a command rewrites it

- **`cad2ascope build` writes it every time.** *[Decided 2026-12-02, Bill:]* After the robot folder is written, the build writes `cad/previews/sweep.wpilog` with the robot at the default position, next to the preview PNGs. It's never written inside the robot folder, so that folder stays exactly what AdvantageScope loads.
  - A `--sweep-log PATH` option changes where it goes. The workflow and the app point it at their own previews folder.
  - It costs a second or two per build. Like the robot folder, it's written only if every check passes.
  - The build's summary line says where the log went.
- **`cad2ascope sweep-log <folder>`** (with `-o FILE` and `--position X Y HEADING`) rewrites the log from an already-built robot folder, without rebuilding. It reads `manifest.json`, the way `render` does. It's for a different position, and it's what the app's position boxes use.
- **Local app:** each check's build writes the log, and the page gets a "Download sweep log" link next to the asset folder, with the position boxes above it. Changing a box rewrites the log with `sweep-log`; the robot isn't rebuilt.
- **The robot-repo workflow:** *[Decided 2026-12-02, Bill:]* the build step writes `sweep.wpilog` next to the preview PNGs, and the report links it, so every model update comes with a log to open.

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
- **Build writes it:** `cad2ascope build` writes the same bytes as `cad2ascope sweep-log` at the default position. A build that fails a check writes no log, and leaves any earlier log in place.
- **Position:** the default `RobotPose` is the center of the season's field to 1e-9, using the table's size. `--position` and the app's boxes move it and set its heading. A season with no row in the table, such as 2027 before WPILib publishes its field, falls back to the newest row, and the command says so.
- **Edge cases:** a robot with no moving components still gets a valid log, holding just `RobotPose`, which still spins, and an empty `ComponentPoses`.
- **Real export:** the team's test robot, built from today's export with `j_elevator` listed, sweeps its elevator over the 1.63 m of travel the previews show.
- **Manual check (Bill):** open the log in AdvantageScope, the current release that robot repos use, and confirm the mechanisms move as in the previews.

## Docs

- PLAN: a new subsection under §6, and a row in §11.
- README: the command in its table.
- P4: the section above.
- The P5 troubleshooting page, if the command has error messages worth listing.

## As built (2026-12-02)

What the implementation settled that the plan left open:

- **The season reaches `sweep-log` through the manifest.** `manifest.json` now records `"wpilib"` (the config's `codegen.wpilib`), so `cad2ascope sweep-log` and the app find the field without the config. A manifest without it uses the newest field.
- **Legs within a signal's 4 seconds:** 1 s to the lowest limit, 2 s to the highest, 1 s back, each eased with a cosine. The "all together" step runs whenever there is at least one signal, so a one-signal robot's log is 18 s and a two-signal robot's 22 s.
- **Timestamps start at 0** and every entry is logged at every 20 ms step. The extra header is `cad2ascope sweep log`, with no version in it, so a release does not change the bytes.
- **The 1e-9 comparison is on the packed numbers** (x, y, z and the quaternion), which WPILib's `Pose3d.struct` decodes. Rebuilt rotation matrices can differ by about 1.2e-9, because each quaternion part is rounded to 1e-9.
- **Notes and warnings:** a position off the field prints `Warning:`; a season with no field row, or a sliding joint with no limits, prints `Note:`. None of them is an error, so P5 gets no new rows.
- **P4's AdvantageScope steps** go only as far as AdvantageScope's own docs confirm (Open Log(s), the Poses section, the robot model from the colored icon, the Component type, the timeline). The manual check should confirm them in the current release.
- **Tests run from a temporary folder for the whole session** (`tests/conftest.py`), because `build` now writes `cad/previews/sweep.wpilog` by default and module-scoped fixtures run before the per-test folder exists.

## Decisions for Bill

Decided on 2026-12-02:

- **Field position:** the center of the field by default, with X, Y and heading boxes in the web UI (and `--position` on the command line).
- **The workflow:** writes the log next to the previews.
- **Timing:** an 8-second spin, then about 4 seconds per signal.
- **When it's written:** every `cad2ascope build` writes it, next to the previews. `cad2ascope sweep-log` rewrites it for a different position without rebuilding.

## Not in this change

- **An AdvantageScope layout file** that sets up the 3D Field tab automatically. AdvantageScope's layout format is not documented, so cad2ascope shouldn't write one.
- **Live NetworkTables playback.** That would mean depending on robotpy's NT library and running a server, which is too much for a CAD check.
- **Realistic motion.** The sweep shows range of motion, not match behavior; for that, use robot code in simulation.
- **Moving cameras.** AdvantageScope's camera views come from `config.json` and are fixed to the robot, as today.
