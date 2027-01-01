# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""docs/simulation-numbers.md: its formulas and examples, in WPILib 2027's own simulation classes.

The right answers come from potential energy and inertia worked out here from the pivot_elevator fixture's URDF, not
from cad2ascope's code. The inputs come from the page's numbers, as the guide says to use them.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import java_harness
from cad2ascope.build import build
from cad2ascope.robot_numbers import robot_numbers
from cad2ascope.sweep import read_manifest
from test_codegen import _java_skip
from test_fixtures import FIXTURES

GUIDE = Path(__file__).resolve().parents[1] / "docs" / "simulation-numbers.md"
ROBOT = FIXTURES / "pivot_elevator"
G = 9.8  # WPILib's value
MOVING = ("pivot", "stage", "carriage", "wrist")


def _parts(pivot: float, height: float, wrist: float = 0.0) -> dict[str, tuple[float, np.ndarray]]:
    """Each moving part's mass, and the pose of its balance point, with the mechanisms at these positions."""
    robot = ET.parse(ROBOT / "robot.urdf").getroot()
    at = {"j_pivot": pivot, "j_elevator_stage": height / 2, "j_elevator": height / 2, "j_wrist": wrist}

    def origin(element):
        o = element.find("origin")
        t = np.eye(4)
        t[:3, :3] = Rotation.from_euler("xyz", [float(v) for v in o.get("rpy").split()]).as_matrix()
        t[:3, 3] = [float(v) for v in o.get("xyz").split()]
        return t

    world = {"drivetrain": np.eye(4)}
    for j in robot.findall("joint"):  # the fixture lists parents first
        move = np.eye(4)
        if j.get("type") != "fixed":
            axis = np.array([float(v) for v in j.find("axis").get("xyz").split()]) * at[j.get("name")]
            if j.get("type") == "revolute":
                move[:3, :3] = Rotation.from_rotvec(axis).as_matrix()
            else:
                move[:3, 3] = axis
        world[j.find("child").get("link")] = world[j.find("parent").get("link")] @ origin(j) @ move
    out = {}
    for link in robot.findall("link"):
        if link.get("name") in MOVING:
            i = link.find("inertial")
            out[link.get("name")] = (float(i.find("mass").get("value")), world[link.get("name")] @ origin(i))
    return out


def _load(index: int, at: list[float]) -> float:
    """Gravity's pull on one mechanism (N m or N): how fast the potential energy grows as it moves."""
    step = np.eye(3)[index] * 1e-5

    def energy(q):
        return sum(m * G * t[2, 3] for m, t in _parts(*q).values())

    return (energy(at + step) - energy(at - step)) / 2e-5


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    """The page's row for each joint."""
    out = tmp_path_factory.mktemp("guide")
    result = build(ROBOT, ROBOT / "advantagescope.yaml", out / "robot", repo_root=out, sweep_log=None)
    return {m["joint"]: m for m in robot_numbers(read_manifest(result.folder), result.masses)["mechanisms"]}


def _arm(row: dict) -> tuple[float, float]:
    """The guide's j and armLength."""
    return row["pivot_inertia"], 1.5 * row["pivot_inertia"] / (row["mass_kg"] * row["pivot_distance_m"])


@_java_skip(2027)
def test_the_guides_examples_hold_still(tmp_path):
    lines = [
        "arm 50 0.5 0.625 true 0 0.39",
        "elevator 10 5 0.04 true 0.5 0.33",
        "arm 50 0.5 0.3 true 0 0.39",  # the trap
    ]
    (kt, r), (arm, elevator, trap) = _run(lines, tmp_path)
    assert abs(arm[2]) < 0.01 and abs(elevator[2]) < 0.001 and abs(trap[2]) > 0.3
    text = GUIDE.read_text(encoding="utf-8")
    assert "= **0.625**" in text and 1.5 * 0.5 / (4 * 0.3) == pytest.approx(0.625)
    for torque, gearing, cells in (
        (4 * G * 0.3, 50, "4.00 × 9.8 × 0.300 = {:.2f} N·m | {:.1f} A | {:.2f} V |"),
        (5 * G * 0.04, 10, "5.00 × 9.8 × 0.040 = {:.2f} N·m | {:.1f} A | {:.2f} V |"),
    ):
        amps = torque / (gearing * kt)
        assert cells.format(torque, amps, amps * r) in text


@_java_skip(2027)
def test_the_guides_formulas_match_the_full_physics(page, tmp_path):
    """At the volts that hold the real mechanism still, WPILib's simulated one holds still too."""
    pivot, wrist = _arm(page["j_pivot"]), _arm(page["j_wrist"])
    mass = (page["j_elevator_stage"]["mass_kg"] + page["j_elevator"]["mass_kg"]) / 2
    radius = 2 * 0.02
    # WPILib's 0 is where the balance point is level with the pivot.
    low = math.atan2(-_load(0, np.array([math.pi / 2, 0, 0])), _load(0, np.array([0.0, 0, 0])))
    (kt, r), _ = _run([], tmp_path)

    def volts(load, gearing):
        return load / (gearing * kt) * r

    cases = [  # label, inputs, start, volts
        *(
            (f"arm 60 {pivot[0]} {pivot[1]} true {a + low}", volts(_load(0, np.array([a, 0, 0])), 60))
            for a in (0.0, 0.8, 1.4)
        ),
        (f"elevator 8 {mass} {radius} true 0.3", volts(_load(1, np.array([math.pi / 2, 0.3, 0])) * radius, 8)),
        (f"arm 30 {wrist[0]} {wrist[1]} true 0.3", volts(_load(2, np.array([0, 0.3, 0.3])), 30)),
    ]
    # Part 4: gravity off, and the holding volts taken away with the angle from the floor.
    tilt = 0.7
    hold = volts(mass * G * radius, 8)
    left = volts(_load(1, np.array([tilt, 0.3, 0])) * radius, 8) - hold * math.sin(tilt)
    cases.append((f"elevator 8 {mass} {radius} false 0.3", left))
    row = page["j_wrist"]
    hold = volts(row["mass_kg"] * G * row["pivot_distance_m"], 30)
    left = volts(_load(2, np.array([tilt, 0.3, 0.3])), 30) - hold * math.cos(tilt + 0.3)
    cases.append((f"arm 30 {wrist[0]} {wrist[1]} false 0.3", left))

    _, results = _run([f"{line} {v}" for line, v in cases], tmp_path)
    for (line, _), (acceleration, _, _) in zip(cases, results, strict=True):
        assert abs(acceleration) < 0.02, line  # free fall is 9.8 or more


def test_inertia_about_the_pivot_grows_as_the_guide_says(page):
    def inertia(height):
        total = 0.0
        robot = ET.parse(ROBOT / "robot.urdf").getroot()
        for name, (m, t) in _parts(0, height).items():
            i = robot.find(f"link[@name='{name}']/inertial/inertia").attrib
            own = np.array([[float(i["i" + "".join(sorted(a + b))]) for b in "xyz"] for a in "xyz"])
            away = t[:3, 3] - [-0.2, 0, 0.35]  # the pivot; it turns about Y
            total += (t[:3, :3] @ own @ t[:3, :3].T)[1, 1] + m * (away[0] ** 2 + away[2] ** 2)
        return total

    assert page["j_pivot"]["pivot_inertia"] == pytest.approx(inertia(0), rel=1e-6)
    assert f"from {inertia(0):.2f} to {inertia(1.0668):.2f} kg·m²" in GUIDE.read_text(encoding="utf-8")


def _run(lines: list[str], folder: Path):
    result = java_harness.run_guide_numbers("\n".join(lines), folder)
    assert result.returncode == 0, result.stdout + result.stderr
    first, *rest = [[float(v) for v in line.split()] for line in result.stdout.splitlines()]
    return first, rest
