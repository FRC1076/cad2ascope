# Plan: drive the robot model in AdvantageScope with a gamepad

> **Historical record.** First written on 2026-12-02, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: proposed 2026-12-02. Bill made every decision the same day (listed at the end). Built on the `drive` branch the same day; PLAN §6.8 records it as built. The preferred publishing route (raw topics with `struct:` type strings and `addSchema`) works, so the fallback wasn't needed. The manual check with a gamepad is HUMAN-CHECKLIST item 20.

## Why

The sweep log shows every mechanism moving, but on a fixed script. Students want to drive the robot model around the field and move its mechanisms themselves, before any robot code exists. AdvantageScope can't read a joystick; it only shows the poses something else sends it. So cad2ascope needs a small live program that reads a gamepad and sends the poses to AdvantageScope over NetworkTables, the way a robot or the WPILib simulator does.

If the team's robot code runs in WPILib simulation, students can already drive it from the simulator, with its real controls and limits, and this command isn't needed. This plan is for Design students checking CAD before that code exists.

## What already exists

- **`render.component_poses(manifest, signals)`** gives every component's pose from signal values. The sweep log uses it, and tests check it against the generated Java.
- **`render.signal_ranges(manifest)`** gives each signal's limits.
- **`sweep.py`** has the field-size table, taken from WPILib's AprilTag layouts, and the field center.
- **`wpilog.py`** packs `Pose3d` structs and holds the four struct schemas.

## Facts confirmed on 2026-12-02

- **AdvantageScope's "Connect to Simulator"** connects to `127.0.0.1` (`src/hub/hub.ts`, line 465 on main) on NetworkTables 4 port 5810 (`NT4_PORTS_DEFAULT` in `src/hub/dataSources/nt4/NT4.ts`). So a NetworkTables server on this computer, on port 5810, is all AdvantageScope needs.
- **robotpy's NetworkTables library, `pyntcore`,** exposes `getStructTopic`, `getStructArrayTopic`, `getRawTopic` and `addSchema` on `NetworkTableInstance`. That's in its wrapper definition, `subprojects/pyntcore/semiwrap/NetworkTableInstance.yml` in robotpy/mostrobotpy.
- **Python 3.12 wheels on PyPI**, so students install with no admin rights:

  | Package | Version | Wheels |
  | --- | --- | --- |
  | `pyntcore` | 2026.2.2 | macOS arm64 and x86_64 (13+), Windows x64, Linux x86_64 and aarch64 |
  | `robotpy-wpimath` | 2026.2.2 | the same |
  | `pygame-ce` | 2.5.8 | macOS universal, Windows x64, x86 and arm64, Linux |

  robotpy's Linux wheels need glibc 2.35, which means Ubuntu 22.04 or newer. Older Linux laptops can't run this command, but they can still use the sweep log.

## What changes

### 1. A new command: `cad2ascope drive <folder>`, optionally with `--position X Y HEADING`

- It reads a built robot folder's `manifest.json`, like `sweep-log`.
- It opens a small window that shows the controls, the selected mechanism, and whether a gamepad and AdvantageScope are connected. The window also gives the keyboard somewhere to send its keys.
- It starts a NetworkTables server and loops at 50 Hz until the window closes:
  1. read the gamepad, or the keyboard;
  2. update the robot's field position and each signal;
  3. publish the poses.

### 2. Controls (Xbox-style gamepad, with a keyboard fallback)

*[Decided 2026-12-02, Bill:]* Use this table for now.

| Action | Gamepad | Keyboard |
| --- | --- | --- |
| Drive across the field, field-relative, like swerve | Left stick | W A S D |
| Turn in place | Right stick, left and right | Q and E |
| Pick which mechanism to move | Left and right bumpers | 1 to 9 |
| Move the picked mechanism down or up | Left and right triggers | Down and Up arrows |
| Put every mechanism back at the export pose | A | Z |
| Put the robot back at its start | B | R |
| Slower or faster speed range | D-pad left and right | `-` and `=` |

- **Speeds:** *[Changed 2026-12-02, Bill:]* the top speed is 4 m/s and 360°/s at full stick, with a small deadband.
  - **A speed-range control** steps the top speed down and back up. D-pad left lowers it and D-pad right raises it; on the keyboard, `-` and `=` do the same. There are four ranges:

    | Range | Drive | Turn |
    | --- | --- | --- |
    | Full (the start) | 4 m/s | 360°/s |
    | 1/2 | 2 m/s | 180°/s |
    | 1/4 | 1 m/s | 90°/s |
    | 1/8 | 0.5 m/s | 45°/s |

  - The stick still gives smooth control within the range. A lower range makes small, careful moves easier, such as lining up with a field element.
  - The window shows the current range, and it can't go above 4 m/s.
  - The mechanisms keep their own speed, crossing their full range in 2 seconds at full trigger.
- **Limits:** the robot stays inside the field edges, using the same field table as the sweep log. Each signal stays inside its mate limits. Continuous joints with no limits turn freely.
- **Gamepad layout:** read through SDL's game-controller layer (`pygame._sdl2.controller`), which maps common controllers to the same Xbox-style layout on macOS, Windows and Linux. A raw joystick fallback with a printed axis list is used only if that fails. This needs a check on each system, because controllers report differently.

### 3. What it publishes

Under the same names as the sweep log, so the AdvantageScope setup is the same, including adding `ComponentPoses` to the robot as a Component:

| Topic | Type |
| --- | --- |
| `/RobotPose` | `struct:Pose3d` |
| `/ComponentPoses` | `struct:Pose3d[]` |
| `/Signals/<name>` | `double` |

- **Preferred:** publish raw bytes with the `struct:` type strings, and register the four schemas with `addSchema`, reusing `wpilog.py`'s packing. That needs only `pyntcore`.
- **Fallback:** if raw topics with struct type strings don't show up in AdvantageScope as poses, use `getStructArrayTopic` with `robotpy-wpimath`'s `Pose3d`.
- **The server listens only on 127.0.0.1, port 5810.** That keeps it off the network, and it shouldn't trigger the Windows firewall prompt that would need an administrator. Its persistence file goes in a temporary folder, not the student's working folder.
- **If port 5810 is already in use,** usually because a robot simulator is running, the command stops with a plain message: "Another program, probably a robot simulator, is already using port 5810. Close it and run cad2ascope drive again."

### 4. Installing it

These packages are much bigger than anything cad2ascope needs now, so they go in an optional extra, and the normal install stays lean:

```toml
[project.optional-dependencies]
drive = ["pyntcore==2026.*", "pygame-ce>=2.5"]
```

Students run it with `uvx --from "cad2ascope[drive] @ git+https://github.com/FRC1076/cad2ascope@vX.Y.Z" cad2ascope drive <folder>`. Without the extra, `cad2ascope drive` stops and prints that command. The exact uvx syntax for an extra from a git URL gets checked during implementation, and `test_release.py` checks the pin like the other install commands.

### 5. Record the drive

*[Decided 2026-12-02, Bill: include it.]* `--record FILE` writes what was published to a `.wpilog`, using the existing writer, so a student can share a drive or replay it later. The file is written as the drive goes, and finished when the window closes, so a crash loses at most the last moment. The timestamps start at zero.

### 6. A "Drive" button in the local app

*[Decided 2026-12-02, Bill:]* `cad2ascope app` gets a **Drive** button next to "Download sweep log", using the X, Y and heading boxes for the start position.

- **What it does:** it starts `cad2ascope drive` on the checked build as a separate process, so the gamepad window opens next to the browser. The button becomes **Stop driving** while it runs. Only one drive runs at a time, and closing the app stops it.
- **Without the extra:** if `cad2ascope[drive]` isn't installed, the button is greyed out, and the page shows the install command. A mentor installs it once per laptop, and the desktop shortcut then uses that install.
- **Safety:** the endpoint keeps the app's token and Host checks, like the others, and it starts only `cad2ascope drive` on a job folder the app made itself. A path from the page is never passed through.
- **Recording from the app:** a "Record this drive" checkbox saves the `.wpilog` in the job's previews folder, with a download link afterward.

## Tests

- **Driving logic, with fake gamepad input and no window:**
  - stick input moves the robot field-relative, at the right speeds;
  - the speed-range control steps through the four ranges, can't go above 4 m/s or below 0.5 m/s, and scales turning the same way;
  - the robot can't leave the field;
  - each signal stops at its limits;
  - A and B reset the mechanisms and the robot;
  - the bumpers cycle through the signals.
- **Read-back through NetworkTables:** a test starts the server on a free port, connects a `pyntcore` client in the same process, subscribes to `/ComponentPoses` as `struct:Pose3d[]` using `robotpy-wpimath`'s `Pose3d` (a test-only dependency), and compares each pose to `component_poses` to 1e-9. That checks our packing through WPILib's own decoder, as the Java test does for the sweep log.
- **Without the extra:** the command prints the install hint and exits non-zero.
- **The app:** the Drive endpoint starts and stops a drive process (with a stand-in command in tests). It refuses a second drive, refuses a job it didn't make, and keeps the token and Host checks. When the extra is missing, the page shows the install hint.
- **Recording:** `--record` writes a `.wpilog` that our reader reads back with the same poses as were published, and closing the window finishes the file.
- **CI:** these tests run where the wheels install: Linux in CI, and macOS locally. They skip with a clear reason where the extra isn't installed.
- **Manual check (Bill or a student):** with a gamepad, drive the elevator robot around the field in AdvantageScope's 3D Field and raise the elevator. Do it on a Mac and a team Windows laptop, and on Linux if a team laptop runs Ubuntu 22.04 or newer.

## Docs

- **PLAN:** a new subsection under §6 and a row in §11.
- **README:** the command and the install line.
- **P4:** a "Drive the model with a gamepad" section, with the controls table and AdvantageScope's **Connect to Simulator**. The setup is the same as for the sweep log, live instead of from a file.
- **P5:** the port-in-use message, the "no gamepad found" message, and "the robot moves but no mechanism does", which is the same Component step.

## Decisions

Decided on 2026-12-02:

1. **Controls:** the table above, for now.
2. **Speeds:** 4 m/s and 360°/s at most, with a speed-range control to step down to 1/2, 1/4 and 1/8 of that. Mechanisms take 2 seconds for their full range. (First set at 10 m/s, then changed to 4 m/s with the range control.)
3. **Recording:** include `--record`.
4. **The local app:** add a **Drive** button (section 6).
5. **Linux:** Linux laptops older than Ubuntu 22.04 can't use it, and that's accepted.

## Not in this change

- **Realistic swerve behavior:** acceleration limits, wheel slip, module angles and collisions.
- **Spinning wheels or swerve modules,** unless they're listed as `j_` joints like any other mechanism.
- **Moving the camera view.** AdvantageScope's camera views still come from `config.json` and stay where the robot was exported.
- **Driving the real robot.** This never connects to a robot; it serves only on 127.0.0.1.
