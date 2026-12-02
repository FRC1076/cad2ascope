"""The sweep log: a short .wpilog in which every mechanism moves through its range (docs/sweep-log-plan.md, PLAN §6.7).

A student opens it in AdvantageScope's 3D Field with the robot model and watches the CAD move, with no robot code.
It is built from manifest.json alone, with the same kinematics as the previews and the generated RobotModel.java
(render.component_poses), sampled at 50 Hz:

1. hold the export pose for 1 s;
2. spin the robot one full turn counterclockwise in place over 8 s, mechanisms still;
3. each signal on its own, in manifest order, over 4 s: export pose, lowest limit, highest limit, export pose
   (a rotating joint with no limits makes one full turn; a sliding joint with no limits stays put);
4. all signals together, the same way;
5. hold the export pose for 1 s.

Entries: RobotPose (struct:Pose3d), ComponentPoses (struct:Pose3d[], in config.json's component order) and
Signals/<name> (double), plus the four Pose3d schemas.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from cad2ascope.errors import CadError
from cad2ascope.render import component_poses, signal_ranges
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

DEFAULT_SWEEP_LOG = "cad/previews/sweep.wpilog"
STEP_US = 20_000  # 50 Hz
HOLD_US = 1_000_000
SPIN_US = 8_000_000
MOTION_US = 4_000_000
EXTRA_HEADER = "cad2ascope sweep log"

# Field length and width in meters, from the `field` object of WPILib's default AprilTag layout for each season
# (apriltag/src/main/native/resources/edu/wpi/first/apriltag/ at allwpilib tag v2026.2.1, checked 2026-12-02).
# AprilTagFields.kDefaultField is k2026RebuiltWelded in 2026.2.1. A new season adds one row.
FIELDS: dict[int, tuple[float, float, str]] = {
    2025: (17.548, 8.052, "2025-reefscape-welded.json"),
    2026: (16.541, 8.069, "2026-rebuilt-welded.json"),
}


@dataclass
class Position:
    x: float  # meters, WPILib field coordinates (blue origin)
    y: float
    heading: float  # degrees; 0 faces downfield toward the red alliance


@dataclass
class SweepLog:
    data: bytes
    duration_s: float
    records: int  # data records, schemas included
    position: Position
    season: int  # the field the default position came from
    notes: list[str] = field(default_factory=list)  # what the sweep could not show, or which field it used
    warnings: list[str] = field(default_factory=list)  # a position off the field


def field_size(season: int | None) -> tuple[int, float, float, list[str]]:
    """(season used, length, width, notes). A season with no row falls back to the newest one, with a note."""
    newest = max(FIELDS)
    if season in FIELDS:
        return season, FIELDS[season][0], FIELDS[season][1], []
    notes = []
    if season is not None:
        notes.append(
            f"cad2ascope does not know the size of the WPILib {season} field yet, so the sweep log uses the "
            f"{newest} field to find the center."
        )
    return newest, FIELDS[newest][0], FIELDS[newest][1], notes


def default_position(season: int | None) -> tuple[Position, int, list[str]]:
    used, length, width, notes = field_size(season)
    return Position(length / 2, width / 2, 0.0), used, notes


def _ease(u: float) -> float:
    return (1 - math.cos(math.pi * u)) / 2


def export_values(manifest: dict) -> list[float]:
    """Each signal's value at the export pose, in manifest order: its first joint's zero offset."""
    out = []
    for name in manifest.get("signals") or []:
        comps = [c for c in manifest["components"] if c["signal"] == name]
        out.append(float(comps[0].get("zero_offset", 0.0)) if comps else 0.0)
    return out


def _motions(manifest: dict, notes: list[str]) -> tuple[list[float], list[Callable[[float], float]]]:
    """Each signal's export-pose value and its 4-second motion, as a function of u from 0 to 1."""
    ranges = signal_ranges(manifest)
    export, motions = export_values(manifest), []
    for name, e in zip(manifest.get("signals") or [], export, strict=True):
        comps = [c for c in manifest["components"] if c["signal"] == name]
        if name in ranges:
            lo, hi = ranges[name]

            def motion(u, e=e, lo=lo, hi=hi):
                if u < 0.25:
                    return e + (lo - e) * _ease(u / 0.25)
                if u < 0.75:
                    return lo + (hi - lo) * _ease((u - 0.25) / 0.5)
                return hi + (e - hi) * _ease((u - 0.75) / 0.25)

        elif comps and comps[0]["type"] != "prismatic":
            turn = 2 * math.pi / abs(float(comps[0]["ratio"]) or 1.0)  # one full turn of the joint

            def motion(u, e=e, turn=turn):
                return e + turn * _ease(u)

        else:
            if comps:
                notes.append(
                    f"The signal {name} does not move in the sweep log, because its sliding joint {comps[0]['joint']} "
                    "has no limits. Give that mate limits in Onshape to see it move."
                )

            def motion(u, e=e):
                return e

        motions.append(motion)
    return export, motions


def timeline(manifest: dict, notes: list[str] | None = None) -> list[tuple[int, float, list[float]]]:
    """Every step of the sweep as (timestamp in microseconds, spin yaw in radians, signal values)."""
    notes = notes if notes is not None else []
    export, motions = _motions(manifest, notes)
    n = len(export)

    def hold(_u):
        return 0.0, list(export)

    def spin(u):
        return 2 * math.pi * _ease(u), list(export)

    def one(i):
        def f(u):
            values = list(export)
            values[i] = motions[i](u)
            return 0.0, values

        return f

    def together(u):
        return 0.0, [m(u) for m in motions]

    phases: list[tuple[int, Callable]] = [(HOLD_US, hold), (SPIN_US, spin)]
    phases += [(MOTION_US, one(i)) for i in range(n)]
    if n:
        phases.append((MOTION_US, together))
    phases.append((HOLD_US, hold))

    steps = []
    start = 0
    for duration, f in phases:
        for t in range(0, duration, STEP_US):
            yaw, values = f(t / duration)
            steps.append((start + t, yaw, values))
        start += duration
    yaw, values = hold(1.0)
    steps.append((start, yaw, values))  # the last step closes the final hold
    return steps


def sweep_log(manifest: dict, position: Position | None = None, season: int | None = None) -> SweepLog:
    """The sweep log's bytes for a built robot's manifest. With no position, the robot sits at the field center."""
    center, used, notes = default_position(season if season is not None else manifest.get("wpilib"))
    pos = position or center
    for v in (pos.x, pos.y, pos.heading):
        if not math.isfinite(v):
            raise CadError("The sweep log position needs three numbers: X and Y in meters, and a heading in degrees.")
    _, length, width, _ = field_size(used)
    warnings = []
    if not (0 <= pos.x <= length and 0 <= pos.y <= width):
        warnings.append(
            f"The sweep log puts the robot at X {pos.x:g} m, Y {pos.y:g} m, which is off the {used} field "
            f"(X 0 to {length:g} m, Y 0 to {width:g} m). That is fine if you meant to put it there."
        )
    steps = timeline(manifest, notes)
    names = list(manifest.get("signals") or [])
    heading = math.radians(pos.heading)

    log = Writer(EXTRA_HEADER)
    log.add_pose3d_schemas()
    robot = log.start(log_name(ROBOT_TOPIC), POSE3D)
    comps = log.start(log_name(COMPONENTS_TOPIC), POSE3D_ARRAY)
    sigs = [log.start(log_name(signal_topic(name)), "double") for name in names]
    for t, yaw, values in steps:
        log.append(robot, t, yaw_pose_bytes(pos.x, pos.y, heading + yaw))
        poses = component_poses(manifest, values)
        log.append(comps, t, b"".join(pose3d_bytes(p) for p in poses))
        for entry, value in zip(sigs, values, strict=True):
            log.append(entry, t, double_bytes(value))
    return SweepLog(log.to_bytes(), steps[-1][0] / 1e6, log.records, pos, used, notes, warnings)


def read_manifest(folder: Path) -> dict:
    try:
        return json.loads((Path(folder) / "manifest.json").read_text())
    except (OSError, ValueError):
        raise CadError(
            f"{folder} does not look like a cad2ascope build (manifest.json missing). Run 'cad2ascope build' first."
        ) from None


def write_sweep_log(
    manifest: dict, out: str | Path, position: Position | None = None, season: int | None = None
) -> SweepLog:
    """Write the sweep log to ``out``, replacing any earlier one in one step."""
    result = sweep_log(manifest, position, season)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_bytes(result.data)
    tmp.replace(out)
    return result
