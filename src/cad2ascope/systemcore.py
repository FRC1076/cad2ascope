# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The robot's cameras as Systemcore's built-in vision takes them (docs/design-history/systemcore-cameras-plan.md).

Limelight's software runs on Systemcore. It takes a camera's place on the robot as forward, left and up in meters, then
roll, pitch and yaw in degrees, about fixed X, then Y, then Z. That is cad2ascope's robot frame and WPILib's order, read
in LimelightLib 2027.1.9's source on 2026-12-28.
"""

from __future__ import annotations

import math

from cad2ascope.codegen import java_method
from cad2ascope.sweep import CENTERED_FROM

USB_PORTS = 4
SHOWN_M = 0.0005  # less than this, and the words say 0
SHOWN_DEG = 0.05


def _angles(t: list[list[float]]) -> tuple[float, float, float]:
    """(roll, pitch, yaw) in degrees, as WPILib's Rotation3d gives them."""
    level = math.hypot(t[0][0], t[1][0])
    pitch = math.degrees(math.atan2(-t[2][0], level))
    if level < 1e-6:  # straight up or down: roll and yaw turn the same way, so it is all called yaw
        return 0.0, pitch, math.degrees(math.atan2(-t[0][1], t[1][1]))
    return math.degrees(math.atan2(t[2][1], t[2][2])), pitch, math.degrees(math.atan2(t[1][0], t[0][0]))


def _round(v: float, places: int) -> float:
    return round(v, places) + 0.0  # + 0.0 turns -0.0 into 0.0


def _words(at: list[float], roll: float, pitch: float, yaw: float) -> str:
    """The same numbers in words, because a wrong sign is easy to miss."""
    out = []
    for v, plus, minus in zip(at, ("forward", "left", "up"), ("back", "right", "below the floor"), strict=True):
        if abs(v) >= SHOWN_M:
            out.append(f"{abs(v):.3f} m {plus if v > 0 else minus}")
    where = ", ".join(out) or "at the robot's center"
    turns = []
    if abs(pitch) >= SHOWN_DEG:
        turns.append(f"tilted {abs(pitch):.1f}° {'down' if pitch > 0 else 'up'}")
    if abs(yaw) >= SHOWN_DEG:
        turns.append(f"turned {abs(yaw):.1f}° {'left' if yaw > 0 else 'right'}")
    if abs(roll) >= SHOWN_DEG:
        turns.append(f"rolled {abs(roll):.1f}° {'clockwise' if roll > 0 else 'counterclockwise'}, seen from behind")
    return f"{where}; {', '.join(turns) or 'level, facing forward'}"


def _code(name: str, port: int, at: list[float], angles: list[float]) -> str:
    x, y, z = at
    roll, pitch, yaw = angles
    return (
        f"Limelight {java_method(name)} = new Limelight(Limelight.SYSTEMCORE_USB{port},\n"
        f"    new Pose3d({x}, {y}, {z},\n"
        f"        new Rotation3d(Math.toRadians({roll}), Math.toRadians({pitch}), Math.toRadians({yaw}))));"
    )


def systemcore_cameras(manifest: dict) -> dict:
    """{"cameras": [{name, position, angles, words, code}], "warnings": [...]}, with no cameras unless the robot is a
    2027 FRC robot: earlier robots have no Systemcore, and FTC robot code has no WPILib.

    ``code`` is "" for a camera on a mechanism, because one fixed pose would be wrong as soon as it moves.
    """
    found = manifest.get("cameras") or []
    if (manifest.get("wpilib") or 0) < CENTERED_FROM or (manifest.get("robot") or {}).get("ftc") or not found:
        return {"cameras": [], "warnings": []}
    cameras, moving = [], []
    for i, c in enumerate(found):
        t = c["T"]
        at = [_round(row[3], 4) for row in t[:3]]
        angles = [_round(a, 2) for a in _angles(t)]
        if c["component"] is not None:
            moving.append(c["name"])
        fixed = c["component"] is None
        cameras.append(
            {
                "name": c["name"],
                "position": at,
                "angles": angles,
                "words": _words(at, *angles),
                "code": _code(c["name"], i % USB_PORTS, at, angles) if fixed else "",
            }
        )
    warnings = []
    if len(found) > USB_PORTS:
        warnings.append(f"This robot has {len(found)} cameras, and Systemcore's vision takes {USB_PORTS} USB cameras.")
    if moving:
        warnings.append(
            f"{', '.join(moving)}: on a moving mechanism, so these numbers are right only in the exported position. "
            "Robot code has to send the position again as the mechanism moves. The RobotModel.java that cad2ascope writes "
            "into a robot repo works it out."
        )
    return {"cameras": cameras, "warnings": warnings}


def report_section(manifest: dict) -> list[str]:
    """The same numbers for report.md, or nothing."""
    found = systemcore_cameras(manifest)
    if not found["cameras"]:
        return []
    lines = ["## Cameras for Systemcore's vision", ""]
    lines.append(
        "Only for robots that use Systemcore's built-in vision. Type these on its camera page, or use "
        "`RobotModel.CameraPoses` in robot code, not both: a position set in code replaces the one on the page."
    )
    lines += ["", "| Camera | Forward (m) | Left (m) | Up (m) | Roll (°) | Pitch (°) | Yaw (°) | In words |"]
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for c in found["cameras"]:
        numbers = " | ".join(str(v) for v in c["position"] + c["angles"])
        lines.append(f"| {c['name']} | {numbers} | {c['words']} |")
    lines.append("")
    for w in found["warnings"]:
        lines += [w, ""]
    return lines
