# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The sweep log: a short .wpilog in which every mechanism moves through its range (docs/design-history/sweep-log-plan.md, PLAN §6.7).

A student opens it in AdvantageScope's 3D Field with the robot model and watches the CAD move, with no robot code.
It is built from manifest.json alone, with the same kinematics as the previews and the generated RobotModel.java
(render.component_poses), sampled at 50 Hz:

1. hold the export pose for 1 s;
2. spin the robot one full turn counterclockwise in place over 8 s, mechanisms still;
3. each signal on its own, in manifest order, over 4 s: export pose, lowest limit, highest limit, export pose
   (a rotating joint with no limits makes one full turn; a sliding joint with no limits stays put);
4. hold the export pose for 1 s.

Signals never move at the same time: a pose with every mechanism at a limit is one the robot may never reach
(DECISIONS #23).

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

# An FTC field's side in meters. Every FTC season field in AdvantageScope's assets (2024-25, 2025-26 and 2026-27, in
# the default-assets-v2 release of Mechanical-Advantage/AdvantageScopeAssets, checked 2026-12-02) is 143.182 in square
# with coordinateSystem "center-rotated", whose origin is the field center (geometry.ts convertFromCoordinateSystem in
# AdvantageScope 75ff689). The built-in FTC fields are centered too ("center-red"). docs/design-history/ftc-plan.md, DECISIONS #20.
FTC_FIELD_M = 143.182 * 0.0254

# From 2027, WPILib's field origin is the center of the field on the floor, +X toward the blue alliance wall and +Y to
# the left when facing +X (fields/README.md at allwpilib tag v2027.1-1.0-beta, checked 2026-12-23). AdvantageScope 27
# calls it Center/Red. Up to 2026 the origin is the blue corner and +X points away from the blue wall
# (docs/design-history/wpilib-2027-plan.md, DECISIONS #25).
CENTERED_FROM = 2027
CENTERED_NOTE = (
    "This robot uses WPILib 2027 field positions, measured from the center of the field. In AdvantageScope 2027, pick "
    "the Evergreen field. On the 2026 field or an older one, set Coordinate System to Center/Red in AdvantageScope's "
    "preferences first, or the robot stands in the wrong place. AdvantageScope 2026 can't show it in the right place."
)
# AdvantageScope 27.0.0-beta-1 reads positions on its Evergreen field from the center ("center-red"). AdvantageScope
# 26.0.0 has a field with the same name that reads them from the blue corner ("wall-blue"), and it leaves
# Center/Red out of its preferences. Both checked 2026-12-28.
BLUE_CORNER_NOTE = (
    "This robot uses WPILib 2026 field positions, measured from the blue corner. In AdvantageScope, pick the 2026 field. "
    "On AdvantageScope 2027's Evergreen field, the robot would stand in the far corner, by the blue wall."
)


@dataclass
class Position:
    x: float  # meters, in the robot's field coordinates (Field): from the blue corner, or from the center of the field
    y: float
    heading: float  # degrees, counterclockwise from the field's +X


@dataclass
class SweepLog:
    data: bytes
    duration_s: float
    records: int  # data records, schemas included
    position: Position
    season: int | None  # the FRC season of the field the robot is on; None for an FTC robot
    position_help: str = ""  # how to read the position: where X and Y start, and which way the heading counts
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
            f"cad2ascope does not know the size of the WPILib {season} field yet, so it uses the size of the "
            f"{newest} field."
        )
    return newest, FIELDS[newest][0], FIELDS[newest][1], notes


@dataclass(frozen=True)
class Field:
    """The field the sweep log and drive put the robot on, in the coordinates AdvantageScope reads poses in."""

    name: str  # as messages say it: "2026 field" or "FTC field"
    season: int | None
    x_min: float
    x_max: float
    y_min: float
    y_max: float
    ftc: bool = False
    red_is_minus_x: bool = False  # WPILib 2027: +X points to the blue wall, so the red alliance is at -X

    @property
    def center(self) -> Position:
        """The middle of the field, facing the red alliance (along +X on an FTC field)."""
        heading = 180.0 if self.red_is_minus_x else 0.0
        return Position((self.x_min + self.x_max) / 2, (self.y_min + self.y_max) / 2, heading)

    def help(self) -> str:
        """What the page says about its position boxes."""
        if self.ftc:
            return "X and Y are measured from the center of the field."
        if self.red_is_minus_x:
            return "X and Y are measured from the center of the field, as in WPILib 2027. Heading 180 faces the red alliance."
        return "X and Y are measured from the blue corner. Heading 0 faces the red alliance."

    def contains(self, x: float, y: float) -> bool:
        return self.x_min <= x <= self.x_max and self.y_min <= y <= self.y_max

    def clamp(self, x: float, y: float) -> tuple[float, float]:
        return min(max(x, self.x_min), self.x_max), min(max(y, self.y_min), self.y_max)

    def bounds(self) -> str:
        return f"X {self.x_min:g} to {self.x_max:g} m, Y {self.y_min:g} to {self.y_max:g} m"


def field_for(manifest: dict, season: int | None = None) -> tuple[Field, list[str]]:
    """The field for a built robot: the FTC field when its config says robot.ftc, else the FRC field for the season
    (the manifest's WPILib year unless ``season`` is given), in that year's WPILib field coordinates. Notes say which
    AdvantageScope field fits those coordinates, and when the size of an unknown season's field fell back."""
    if (manifest.get("robot") or {}).get("ftc"):
        half = FTC_FIELD_M / 2
        return Field("FTC field", None, -half, half, -half, half, ftc=True), []
    year = season if season is not None else manifest.get("wpilib")
    used, length, width, notes = field_size(year)
    if year is not None and year >= CENTERED_FROM:
        x, y = length / 2, width / 2
        return Field(f"{year} field", year, -x, x, -y, y, red_is_minus_x=True), [CENTERED_NOTE, *notes]
    return Field(f"{used} field", used, 0.0, length, 0.0, width), [BLUE_CORNER_NOTE, *notes]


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

    phases: list[tuple[int, Callable]] = [(HOLD_US, hold), (SPIN_US, spin)]
    phases += [(MOTION_US, one(i)) for i in range(n)]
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
    """The sweep log's bytes for a built robot's manifest. With no position, the robot sits at the field center, facing
    the red alliance."""
    fld, notes = field_for(manifest, season)
    pos = position or fld.center
    for v in (pos.x, pos.y, pos.heading):
        if not math.isfinite(v):
            raise CadError("The sweep log position needs three numbers: X and Y in meters, and a heading in degrees.")
    warnings = []
    if not fld.contains(pos.x, pos.y):
        warnings.append(
            f"The sweep log puts the robot at X {pos.x:g} m, Y {pos.y:g} m, which is off the {fld.name} "
            f"({fld.bounds()}). That is fine if you meant to put it there."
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
    return SweepLog(log.to_bytes(), steps[-1][0] / 1e6, log.records, pos, fld.season, fld.help(), notes, warnings)


def read_manifest(folder: Path) -> dict:
    try:
        return json.loads((Path(folder) / "manifest.json").read_text(encoding="utf-8"))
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
