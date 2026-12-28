# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The numbers other tools ask for: the robot's mass, turning inertia and balance point, and each mechanism's
(docs/design-history/robot-numbers-plan.md).

A student copies them from the page into PathPlanner, Choreo or WPILib's simulation classes. They are worked out from
manifest.json and the build's masses. Nothing is added to manifest.json, which other tools read.

- Turning inertia is about the vertical axis through the robot's balance point, at the export pose. Its range comes
  from moving each signal through its limits on its own, as the sweep log does (DECISIONS #23).
- A real weight replaces the CAD's total. Missing weight first goes to the parts with no material, where they are
  on the robot, up to what they plausibly weigh (mass.FULL_DENSITY). Without that limit, one small bracket could get
  the weight of all the wiring. Whatever is still missing, or extra, scales everything alike.
"""

from __future__ import annotations

import math

import numpy as np

from cad2ascope.errors import CadError
from cad2ascope.mass import GroupMass, combine, is_bumper
from cad2ascope.render import component_poses, signal_ranges
from cad2ascope.report import POUND
from cad2ascope.sweep import export_values

STEPS = 25  # positions tried across each signal's range
GUESSED_SHARE = 0.2  # warn when more of the robot's weight than this was not in the CAD
Body = tuple[float, np.ndarray, np.ndarray]  # mass, center of mass, inertia about it, in robot frame


def _weighed(masses: list[GroupMass], target: float | None) -> list[Body]:
    """Each group as one body, brought to the robot's real weight if it is given."""
    light = [g.no_material_body for g in masses]
    full = sum(b[0] for b in light if b is not None)
    share = 0.0  # how much of their full weight the parts with no material get
    if target is not None and full > 0:
        share = min(max((target - sum(g.mass for g in masses)) / full, 0.0), 1.0)
    out = []
    for g, body in zip(masses, light, strict=True):
        if g.center is None:
            out.append((0.0, np.zeros(3), np.zeros((3, 3))))
            continue
        bodies = [(g.mass, g.center, g.inertia)]
        if body is not None and share > 0:
            bodies.append((body[0] * share, body[1], body[2] * share))
        out.append(combine(bodies))
    if target is not None:
        scale = target / sum(m for m, _, _ in out)
        out = [(m * scale, c, i * scale) for m, c, i in out]
    return out


def _bodies(manifest: dict, groups: list[Body], signals: list[float]) -> list[Body]:
    """Every group's mass, moved from the export pose to where these signals put it."""
    moves = [np.eye(4)]
    for c, pose in zip(manifest["components"], component_poses(manifest, signals), strict=True):
        moves.append(pose @ np.linalg.inv(np.array(c["T0"], dtype=float)))
    out = []
    for (mass, center, inertia), move in zip(groups, moves, strict=True):
        r = move[:3, :3]
        out.append((mass, r @ center + move[:3, 3], r @ inertia @ r.T))
    return out


def _turning_range(manifest: dict, groups: list[Body], export: list[float]) -> tuple[float, float]:
    """The lowest and highest turning inertia as each signal moves through its limits on its own."""
    ranges = signal_ranges(manifest)
    found = [combine(_bodies(manifest, groups, export))[2][2, 2]]
    for i, name in enumerate(manifest.get("signals") or []):
        if name in ranges:
            values = np.linspace(*ranges[name], STEPS)
        else:  # an endless joint makes one full turn; a sliding joint with no limits stays put
            comp = next((c for c in manifest["components"] if c["signal"] == name), None)
            if comp is None or comp["type"] == "prismatic":
                continue
            turn = 2 * math.pi / abs(float(comp["ratio"]) or 1.0)
            values = export[i] + np.linspace(0, turn, STEPS)
        for v in values:
            signals = [*export[:i], float(v), *export[i + 1 :]]
            found.append(combine(_bodies(manifest, groups, signals))[2][2, 2])
    return float(min(found)), float(max(found))


def _mechanisms(manifest: dict, bodies: list[Body]) -> list[dict]:
    """Each joint with everything it carries, at the export pose."""
    comps = manifest["components"]
    out = []
    for i, c in enumerate(comps):
        carried = []
        for k in range(len(comps)):
            up = k
            while up is not None and up != i:
                up = comps[up]["parent_component"]
            if up == i:
                carried.append(bodies[k + 1])
        mass, center, inertia = combine(carried)
        limits = c["limits"] if c.get("limits") and None not in c["limits"] else None
        item = {
            "joint": c["joint"],
            "slides": c["type"] == "prismatic",
            "carries": len(carried) - 1,
            "mass_kg": mass,
            "travel": None if limits is None else [float(v) for v in limits],  # m or rad, 0 as exported
            "pivot_distance_m": None,
            "pivot_inertia": None,
        }
        if not item["slides"] and mass > 0:
            t0 = np.array(c["T0"], dtype=float)
            axis = t0[:3, :3] @ np.array(c["axis"], dtype=float)
            axis /= np.linalg.norm(axis)
            arm = center - t0[:3, 3]
            away = float(np.linalg.norm(arm - (arm @ axis) * axis))
            item["pivot_distance_m"] = away
            item["pivot_inertia"] = float(axis @ inertia @ axis) + mass * away**2
        out.append(item)
    return out


def _weight(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        kg = float(value)
    except (TypeError, ValueError):
        kg = math.nan
    if not (math.isfinite(kg) and kg > 0):
        raise CadError("The robot's weight must be a number above 0.")
    return kg


def _said(kg: float) -> str:
    return f"{kg:.1f} kg ({kg / POUND:.1f} lb)"


def _warnings(manifest: dict, groups: list[Body], cad: float, target: float | None) -> list[str]:
    mass = manifest["mass"]
    out = []
    light, missing = mass["parts_without_material"], mass["parts_without_mass"]
    if target is None:
        if light or missing:
            out.append(
                f"{light + missing} of {mass['parts']} parts have no usable weight in the CAD, so these numbers are too "
                "low. Type the robot's real weight above."
            )
    elif target < cad:
        out.append(
            f"The CAD weighs more than you typed: {_said(cad)}. Every part was made lighter to match. Check for parts "
            "with the wrong material, or parts that aren't on the real robot."
        )
    elif (guess := 1 - cad / target) > GUESSED_SHARE:
        out.append(
            f"{guess:.0%} of the weight isn't in the CAD, so where it sits is a guess. The turning inertia is a rough "
            "estimate until more parts have a material or a weight."
        )
    links = [*manifest["base"]["links"], *(n for c in manifest["components"] for n in c["links"])]
    if not (manifest.get("robot") or {}).get("ftc") and not any(is_bumper(n) for n in links):
        out.append(
            "No part is named bumper. If the bumpers aren't in the CAD, the turning inertia is too low, because they sit "
            "far from the center."
        )
    empty = [
        "the frame" if i == 0 else manifest["components"][i - 1]["joint"] for i, g in enumerate(groups) if g[0] <= 0
    ]
    if empty:
        out.append(f"The CAD gives no weight at all for {', '.join(empty)}, so its weight isn't counted there.")
    return out


def robot_numbers(manifest: dict, masses: list[GroupMass], robot_mass=None) -> dict:
    """The page's Robot numbers section, as plain values.

    ``masses`` are the build's (mass.group_masses). ``robot_mass`` is the robot's real mass in kg, if known.

    Raises CadError when the weight is not usable, or the CAD has no mass to work from.
    """
    target = _weight(robot_mass)
    cad = sum(g.mass for g in masses)
    if cad <= 0:
        raise CadError("The export has no mass in it. Give the parts materials in Onshape, then export again.")
    groups = _weighed(masses, target)
    export = export_values(manifest)
    bodies = _bodies(manifest, groups, export)
    mass, center, inertia = combine(bodies)
    return {
        "mass_kg": mass,
        "cad_mass_kg": cad,
        "inertia": float(inertia[2, 2]),  # kg m^2, about the vertical axis through the balance point
        "inertia_range": list(_turning_range(manifest, groups, export)),
        "center_of_mass": [float(v) for v in center],  # m, robot frame, at the export pose
        "mechanisms": _mechanisms(manifest, bodies),
        "warnings": _warnings(manifest, groups, cad, target),
    }
