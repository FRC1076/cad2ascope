# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""A first Elastic dashboard for the robot, and the Java that fills it (docs/design-history/elastic-plan.md).

The layout has the field, with the robot at its CAD size, and a gauge for each mechanism that has limits. Elastic shows
a gauge's value only when robot code publishes one under the same name, so the code to paste comes with it.

The file's format was read in Elastic's source at v2026.1.2 and v2027.0.0-beta1 on 2026-12-28. Both write version 1.0.
Where robot code's values land was read in WPILib's source: SmartDashboard in 2026, and in 2027 Telemetry, which
replaced it (NetworkTablesTelemetryBackend, allwpilib tag v2027.1-1.0-beta).
"""

from __future__ import annotations

import json
import math

import numpy as np

from cad2ascope.codegen import java_method
from cad2ascope.reach import Shape
from cad2ascope.render import signal_ranges
from cad2ascope.sweep import CENTERED_FROM

GRID = 128  # Elastic's own grid, in pixels
COLUMNS = 10  # 1280 px, which fits a laptop's screen
FIELD = (6, 3)  # columns, rows
TURNS = (2, 2)  # a round gauge
SLIDES = (2, 1)  # a bar
TABLE = "Mechanisms"
IMPORTS = {  # by whether the robot is for WPILib 2027 or later
    False: ("edu.wpi.first.wpilibj.smartdashboard.Field2d", "edu.wpi.first.wpilibj.smartdashboard.SmartDashboard"),
    True: ("org.wpilib.smartdashboard.Field2d", "org.wpilib.telemetry.Telemetry"),
}
NONE = {"layout": "", "file": "", "code": "", "size": None, "gauges": [], "warnings": []}


class _Spots:
    """Puts boxes on the grid, row by row, in the first place each one fits."""

    def __init__(self) -> None:
        self.taken: set[tuple[int, int]] = set()

    def place(self, size: tuple[int, int]) -> dict[str, float]:
        row = 0
        while True:
            for column in range(COLUMNS - size[0] + 1):
                cells = {(column + i, row + j) for i in range(size[0]) for j in range(size[1])}
                if not cells & self.taken:
                    self.taken |= cells
                    where = {"x": column, "y": row, "width": size[0], "height": size[1]}
                    return {k: float(v * GRID) for k, v in where.items()}
            row += 1


def _size(shape: Shape | None) -> tuple[float, float] | None:
    """The frame's length and width in meters, or None when the CAD doesn't show one."""
    if shape is None or not len(shape.frame):
        return None
    length, width = np.ptp(shape.frame, axis=0)
    return round(float(length), 3), round(float(width), 3)


def _gauges(manifest: dict) -> list[dict]:
    """Each signal with limits, in meters or degrees with the robot code's zero."""
    ranges = signal_ranges(manifest)
    slides = {c["signal"]: c["type"] == "prismatic" for c in manifest["components"]}
    out = []
    for name in manifest.get("signals") or []:
        if name not in ranges:
            continue
        lo, hi = ranges[name]
        if not slides[name]:
            lo, hi = math.degrees(lo), math.degrees(hi)
        places = 3 if slides[name] else 1
        lo, hi = round(lo, places) + 0.0, round(hi, places) + 0.0  # + 0.0 turns -0.0 into 0.0
        if lo < hi:
            out.append({"name": name, "slides": slides[name], "min": lo, "max": hi})
    return out


def _layout(gauges: list[dict], size: tuple[float, float] | None, table: str, centered: bool) -> str:
    spots = _Spots()
    field = {"topic": f"{table}/Field", "field_game": "Rebuilt"}
    if size:
        field |= {"robot_width": size[1], "robot_length": size[0]}
    if centered:  # Elastic 2026 doesn't read this
        field["coordinate_system"] = "center"
    boxes = [{"title": "Field", **spots.place(FIELD), "type": "Field", "properties": field}]
    for g in gauges:
        looks = (
            {"divisions": 5, "inverted": False, "orientation": "horizontal"}
            if g["slides"]
            else {"start_angle": -140.0, "end_angle": 140.0, "number_of_labels": 8, "wrap_value": False}
        )
        boxes.append(
            {
                "title": f"{g['name']} ({'m' if g['slides'] else 'degrees'})",
                **spots.place(SLIDES if g["slides"] else TURNS),
                "type": "Number Bar" if g["slides"] else "Radial Gauge",
                "properties": {
                    "topic": f"{table}/{TABLE}/{g['name']}",
                    "data_type": "double",
                    "min_value": g["min"],
                    "max_value": g["max"],
                    **looks,
                },
            }
        )
    tabs = [{"name": "Robot", "grid_layout": {"layouts": [], "containers": boxes}}]
    return json.dumps({"version": 1.0, "grid_size": GRID, "tabs": tabs}, indent=2, ensure_ascii=False) + "\n"


def _code(gauges: list[dict], centered: bool) -> str:
    number, thing = (
        ("Telemetry.log", "Telemetry.log") if centered else ("SmartDashboard.putNumber", "SmartDashboard.putData")
    )
    lines = ["// At the top of Robot.java, with the other imports:", *(f"import {c};" for c in IMPORTS[centered]), ""]
    lines += [
        "// With the other variables in Robot.java:",
        "private final Field2d field = new Field2d();",
        "",
        "// In robotPeriodic(). Change robotPose and the other values to your robot's own:",
        "field.setRobotPose(robotPose);",
        f'{thing}("Field", field);',
    ]
    for g in gauges:
        value = java_method(g["name"] + ("_meters" if g["slides"] else "_degrees"))
        lines.append(f"{number}({json.dumps(f'{TABLE}/{g["name"]}')}, {value});")
    return "\n".join(lines)


def elastic(manifest: dict, shape: Shape | None) -> dict:
    """{"layout": the file's text, "file": its name, "code": Java, "size": [length, width] in meters or None, "gauges":
    [{name, slides, min, max}], "warnings": [...]}. All empty for an FTC robot, whose code has no WPILib."""
    robot = manifest.get("robot") or {}
    if robot.get("ftc"):
        return dict(NONE)
    centered = (manifest.get("wpilib") or 0) >= CENTERED_FROM
    gauges, size = _gauges(manifest), _size(shape)
    missing = [n for n in manifest.get("signals") or [] if n not in {g["name"] for g in gauges}]
    warnings = []
    if size is None:
        warnings.append(
            "The CAD has no visible part that stays still, so the layout uses Elastic's own robot size. Set the real "
            "size in Elastic, in the Field widget's properties."
        )
    if missing:
        shown = (
            missing if len(missing) <= 4 else [*missing[:3], f"{len(missing) - 3} more"]
        )  # a robot can have many rollers
        names = " and ".join([", ".join(shown[:-1]), shown[-1]] if len(shown) > 1 else shown)
        warnings.append(
            f"No gauge for {names}, because the CAD has no limits there. A wheel or roller doesn't need "
            "them. For an arm or an elevator, set the mate's limits in Onshape and export again."
        )
    return {
        "layout": _layout(gauges, size, "/Telemetry" if centered else "/SmartDashboard", centered),
        "file": "elastic-layout.json",
        "code": _code(gauges, centered),
        "size": list(size) if size else None,
        "gauges": gauges,
        "warnings": warnings,
    }
