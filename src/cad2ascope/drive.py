# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""`cad2ascope drive`: drive the robot model around the field with a gamepad, live in AdvantageScope
(docs/design-history/drive-plan.md, PLAN §6.8).

AdvantageScope can't read a gamepad; it shows the poses something else sends it. This command is that something: it
reads a gamepad (or the keyboard), moves the robot and its mechanisms, and serves the poses over NetworkTables on
127.0.0.1, port 5810, where AdvantageScope's "Connect to Simulator" looks. It is for checking CAD before any robot code
exists; a team whose robot code runs in WPILib simulation can drive that instead.

This module is the driving logic, with no window, gamepad or network, so tests can feed it made-up input. The thin
layers around it are `drive_nt` (the NetworkTables server, needs pyntcore) and `drive_window` (the window, gamepad and
keyboard, needs pygame-ce). Both come from the optional `drive` extra and are imported only when the command runs, so
cad2ascope without the extra still works.

What is published, under the sweep log's names so the AdvantageScope setup is the same:
/RobotPose (struct:Pose3d), /ComponentPoses (struct:Pose3d[], in config.json's component order) and
/Signals/<name> (double), plus the four Pose3d schemas.
"""

from __future__ import annotations

import contextlib
import faulthandler
import importlib.util
import math
import signal
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from cad2ascope import __version__
from cad2ascope.errors import CadError
from cad2ascope.render import component_poses, signal_ranges
from cad2ascope.sweep import Position, export_values, field_for, read_manifest
from cad2ascope.wpilog import (
    COMPONENTS_TOPIC,
    POSE3D,
    POSE3D_ARRAY,
    ROBOT_TOPIC,
    Writer,
    double_bytes,
    log_name,
    pose3d_bytes,
    signal_topic,
    yaw_pose_bytes,
)

PORT = 5810  # NT4_PORTS_DEFAULT in AdvantageScope's src/hub/dataSources/nt4/NT4.ts
DRIVE_SPEED = 4.0  # m/s at full stick in the full speed range (Bill, 2026-12-02)
FTC_DRIVE_SPEED = 1.5  # m/s for an FTC robot, on its 3.6 m field (Bill, 2026-12-02; docs/design-history/ftc-plan.md)
TURN_SPEED = 2 * math.pi  # rad/s (360°/s) at full stick in the full speed range
SPEED_RANGES = ((1.0, "Full"), (0.5, "1/2"), (0.25, "1/4"), (0.125, "1/8"))
DEADBAND = 0.10  # stick and trigger values smaller than this count as zero; WPILib 2027's default for sticks
MECHANISM_SECONDS = 2.0  # a mechanism crosses its full range in this long at full trigger
STEP_S = 0.02  # 50 Hz
EXTRA_HEADER = "cad2ascope drive"
EXTRAS = ("ntcore", "pygame")  # what pyntcore and pygame-ce install


def install_command(command: str = "drive <folder>") -> str:
    return (
        f'uvx --python 3.12 --from "cad2ascope[drive] @ https://github.com/FRC1076/cad2ascope/archive/refs/tags/v{__version__}.zip" '
        f"cad2ascope {command}"
    )


def drive_available() -> bool:
    """Whether the `drive` extra (pyntcore and pygame-ce) is installed."""
    return all(importlib.util.find_spec(m) is not None for m in EXTRAS)


def require_extra() -> None:
    if not drive_available():
        raise CadError(
            "cad2ascope drive needs the drive extra (pyntcore and pygame-ce), which this install doesn't have. "
            f"Run it this way instead, which adds them:\n  {install_command()}\n"
            "In a checkout of cad2ascope, run 'uv sync --extra drive' first. "
            "On Linux it needs Ubuntu 22.04 or newer."
        )


def port_message(port: int) -> str:
    return (
        f"Another program, probably a robot simulator, is already using port {port}. "
        "Close it and run cad2ascope drive again."
    )


# ----------------------------------------------------------------------------------------------- driving logic


@dataclass
class Inputs:
    """One step of gamepad and keyboard input, already turned into field terms by the window layer."""

    drive_x: float = 0.0  # -1 to 1, + is downfield (toward the red alliance), like pushing the left stick forward
    drive_y: float = 0.0  # -1 to 1, + is to the left as seen from the blue driver station
    turn: float = 0.0  # -1 to 1, + turns counterclockwise (seen from above)
    mechanism: float = 0.0  # -1 to 1, + moves the picked mechanism up (right trigger), - down (left trigger)
    # Presses: true only in the step where the button went down.
    next_mechanism: bool = False
    previous_mechanism: bool = False
    select: int | None = None  # pick a mechanism by number, from 0 (keyboard 1 to 9)
    reset_mechanisms: bool = False
    reset_robot: bool = False
    slower: bool = False
    faster: bool = False


def deadband(value: float, band: float = DEADBAND) -> float:
    """Zero inside the band, then rescaled so the output still reaches 1 at full input. Clamped to [-1, 1]."""
    v = max(-1.0, min(1.0, float(value)))
    if abs(v) < band:
        return 0.0
    return math.copysign((abs(v) - band) / (1 - band), v)


@dataclass
class Signal:
    name: str
    unit: str  # "rad" or "m"
    export: float  # the value at the export pose
    low: float | None  # None when the joint has no limits
    high: float | None
    rate: float  # change per second at full trigger; 0 for a sliding joint with no limits


def signals_of(manifest: dict, notes: list[str] | None = None) -> list[Signal]:
    """Each signal's limits and speed. A rotating joint with no limits turns freely, once around in
    MECHANISM_SECONDS; a sliding one with no limits can't be moved, with a note (as in the sweep log)."""
    notes = notes if notes is not None else []
    ranges = signal_ranges(manifest)
    out = []
    for name, export in zip(manifest.get("signals") or [], export_values(manifest), strict=True):
        comps = [c for c in manifest["components"] if c["signal"] == name]
        unit = "m" if comps and comps[0]["type"] == "prismatic" else "rad"
        if name in ranges:
            lo, hi = ranges[name]
            out.append(Signal(name, unit, export, lo, hi, (hi - lo) / MECHANISM_SECONDS))
        elif comps and comps[0]["type"] != "prismatic":
            turn = 2 * math.pi / abs(float(comps[0]["ratio"]) or 1.0)  # one full turn of the joint
            out.append(Signal(name, unit, export, None, None, turn / MECHANISM_SECONDS))
        else:
            if comps:
                notes.append(
                    f"The signal {name} can't be moved in the drive, because its sliding joint {comps[0]['joint']} "
                    "has no limits. Give that mate limits in Onshape to move it."
                )
            out.append(Signal(name, unit, export, None, None, 0.0))
    return out


@dataclass
class Frame:
    """What gets published for one step: packed exactly as the sweep log packs it (wpilog.py)."""

    robot: bytes  # struct:Pose3d
    components: bytes  # struct:Pose3d[]
    signals: list[float]


class Driver:
    """The robot's field position, heading and signal values, stepped by Inputs. No window, gamepad or network."""

    def __init__(self, manifest: dict, start: Position | None = None, season: int | None = None):
        self.manifest = manifest
        self.field, self.notes = field_for(manifest, season)
        self.season = self.field.season
        self.top_speed = FTC_DRIVE_SPEED if self.field.ftc else DRIVE_SPEED  # m/s at full stick, full range
        self.warnings: list[str] = []
        start = start or self.field.center
        for v in (start.x, start.y, start.heading):
            if not math.isfinite(v):
                raise CadError("The start position needs three numbers: X and Y in meters, and a heading in degrees.")
        x, y = self._on_field(start.x, start.y)
        if (x, y) != (start.x, start.y):
            self.warnings.append(
                f"The start position X {start.x:g} m, Y {start.y:g} m is off the {self.field.name} "
                f"({self.field.bounds()}), so the robot starts at X {x:g} m, Y {y:g} m."
            )
        self.start = Position(x, y, start.heading)
        self.signals = signals_of(manifest, self.notes)
        self.speed_range = 0  # index into SPEED_RANGES
        self.selected = 0  # index into self.signals
        self.reset_robot()
        self.reset_mechanisms()

    def _on_field(self, x: float, y: float) -> tuple[float, float]:
        return self.field.clamp(x, y)

    def reset_robot(self) -> None:
        self.x, self.y = self.start.x, self.start.y
        self.heading = math.radians(self.start.heading)

    def reset_mechanisms(self) -> None:
        self.values = [s.export for s in self.signals]

    @property
    def scale(self) -> float:
        return SPEED_RANGES[self.speed_range][0]

    def step(self, inp: Inputs, dt: float) -> None:
        dt = max(0.0, float(dt))
        if inp.faster:
            self.speed_range = max(0, self.speed_range - 1)
        if inp.slower:
            self.speed_range = min(len(SPEED_RANGES) - 1, self.speed_range + 1)
        if self.signals:
            n = len(self.signals)
            if inp.next_mechanism:
                self.selected = (self.selected + 1) % n
            if inp.previous_mechanism:
                self.selected = (self.selected - 1) % n
            if inp.select is not None and 0 <= inp.select < n:
                self.selected = inp.select
        if inp.reset_robot:
            self.reset_robot()
        if inp.reset_mechanisms:
            self.reset_mechanisms()

        # Field-relative driving, like swerve: the left stick says which way on the field, whatever the heading.
        # One deadband on the stick's distance from center, so diagonals aren't faster than straight.
        dx, dy = float(inp.drive_x), float(inp.drive_y)
        r = math.hypot(dx, dy)
        if r > 0:
            k = deadband(min(r, 1.0)) / r
            dx, dy = dx * k, dy * k
        if self.field.red_is_minus_x:  # the stick still means toward red and to the left (DECISIONS #26)
            dx, dy = -dx, -dy
        speed = self.top_speed * self.scale
        self.x, self.y = self._on_field(self.x + dx * speed * dt, self.y + dy * speed * dt)
        self.heading = math.remainder(self.heading + deadband(inp.turn) * TURN_SPEED * self.scale * dt, 2 * math.pi)

        move = deadband(inp.mechanism)
        if self.signals and move:
            s = self.signals[self.selected]
            v = self.values[self.selected] + move * s.rate * dt
            if s.low is not None:
                v = min(max(v, s.low), s.high)
            self.values[self.selected] = v

    def frame(self) -> Frame:
        poses = component_poses(self.manifest, self.values)
        return Frame(
            yaw_pose_bytes(self.x, self.y, self.heading),
            b"".join(pose3d_bytes(p) for p in poses),
            list(self.values),
        )

    def status(self) -> dict:
        """What the window shows."""
        scale, label = SPEED_RANGES[self.speed_range]
        out = {
            "x": self.x,
            "y": self.y,
            "heading_deg": math.degrees(self.heading),
            "range": label,
            "drive_speed": self.top_speed * scale,
            "turn_speed_deg": math.degrees(TURN_SPEED) * scale,
            "mechanism": None,
        }
        if self.signals:
            s = self.signals[self.selected]
            out["mechanism"] = {
                "number": self.selected + 1,
                "count": len(self.signals),
                "name": s.name,
                "value": self.values[self.selected],
                "unit": s.unit,
            }
        return out


# ----------------------------------------------------------------------------------------------- recording


class Recorder:
    """Writes what was published to a .wpilog as the drive goes, so a crash loses at most the last moment.
    Timestamps start at zero. Uses the sweep log's writer, so the file opens the same way in AdvantageScope."""

    def __init__(self, path: str | Path, signal_names: list[str]):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._log = Writer(EXTRA_HEADER)
        self._log.add_pose3d_schemas()
        self._robot = self._log.start(log_name(ROBOT_TOPIC), POSE3D)
        self._components = self._log.start(log_name(COMPONENTS_TOPIC), POSE3D_ARRAY)
        self._signals = [self._log.start(log_name(signal_topic(n)), "double") for n in signal_names]
        try:
            self._file = self.path.open("wb")
        except OSError as e:
            raise CadError(
                f"cad2ascope can't write the recording {self.path} ({e.strerror}). Pick another place."
            ) from None
        self._flush()

    def _flush(self) -> None:
        self._file.write(self._log.drain())
        self._file.flush()

    def write(self, timestamp_us: int, frame: Frame) -> None:
        self._log.append(self._robot, timestamp_us, frame.robot)
        self._log.append(self._components, timestamp_us, frame.components)
        for entry, value in zip(self._signals, frame.signals, strict=True):
            self._log.append(entry, timestamp_us, double_bytes(value))
        self._flush()

    def close(self) -> None:
        if not self._file.closed:
            self._flush()
            self._file.close()


# ----------------------------------------------------------------------------------------------- the loop


class Frontend(Protocol):
    """The window (drive_window.Window), or a stand-in in tests."""

    def frame(self, status: dict) -> tuple[Inputs, float] | None:
        """Show the status, wait for the next step, and return its input and length in seconds; None to stop."""

    def close(self) -> None: ...


class Publisher(Protocol):
    """The NetworkTables server (drive_nt.Server), or a stand-in in tests."""

    def publish(self, frame: Frame) -> None: ...

    def connected(self) -> bool: ...

    def close(self) -> None: ...


@dataclass
class DriveResult:
    steps: int
    seconds: float
    record: Path | None
    notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def run(
    driver: Driver,
    frontend: Frontend,
    publisher: Publisher,
    recorder: Recorder | None = None,
    stop: Callable[[], bool] = lambda: False,
) -> DriveResult:
    """Publish the start, then step at the frontend's pace until it closes, stop() says so, or Ctrl+C."""
    t_us, steps = 0, 0
    try:
        while True:
            frame = driver.frame()
            publisher.publish(frame)
            if recorder is not None:
                recorder.write(t_us, frame)
            status = driver.status()
            status["advantagescope"] = publisher.connected()
            got = None if stop() else frontend.frame(status)
            if got is None:
                break
            inputs, dt = got
            driver.step(inputs, dt)
            t_us += round(dt * 1e6)
            steps += 1
    except KeyboardInterrupt:
        pass  # Ctrl+C in the terminal stops the drive the same way closing the window does
    finally:
        try:
            frontend.close()
        finally:
            try:
                publisher.close()
            finally:
                if recorder is not None:
                    recorder.close()
    return DriveResult(
        steps, t_us / 1e6, recorder.path if recorder else None, list(driver.notes), list(driver.warnings)
    )


def drive(
    folder: str | Path,
    position: Position | None = None,
    record: str | Path | None = None,
    port: int = PORT,
    log: Callable[[str], None] = lambda m: print(m, file=sys.stderr),
) -> DriveResult:
    """`cad2ascope drive`: open the window and serve the poses until the window closes."""
    require_extra()
    manifest = read_manifest(Path(folder))
    driver = Driver(manifest, position)
    for w in driver.warnings:
        log(f"Warning: {w}")
    for n in driver.notes:
        log(f"Note: {n}")

    # A crash inside one of these packages ends Python at once, with no error. This makes it print what was running.
    if not faulthandler.is_enabled():
        with contextlib.suppress(OSError, RuntimeError, ValueError, AttributeError):  # no usable stderr
            faulthandler.enable()

    from cad2ascope.drive_nt import Server  # lazy: needs the drive extra
    from cad2ascope.drive_window import Window

    server = Server(manifest.get("signals") or [], port)
    recorder = window = None
    stopping = []

    def on_terminate(_signum, _frame):  # the app's Stop driving button: finish cleanly, like closing the window
        stopping.append(True)

    try:
        recorder = Recorder(record, manifest.get("signals") or []) if record else None
        window = Window(manifest.get("robot", {}).get("name") or Path(folder).name, record, log)
        if hasattr(signal, "SIGTERM"):
            signal.signal(signal.SIGTERM, on_terminate)
        log(
            f"Serving the robot on 127.0.0.1 port {port}. In AdvantageScope choose File > Connect to Simulator. "
            "Close the drive window to stop."
        )
    except BaseException:
        for part in (window, server, recorder):
            if part is not None:
                part.close()
        raise
    return run(driver, window, server, recorder, stop=lambda: bool(stopping))
