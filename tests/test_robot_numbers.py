# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The page's robot numbers (robot_numbers.py), checked against point masses moved by scipy's rotations."""

from __future__ import annotations

import copy
import json
import shutil

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from cad2ascope import web
from cad2ascope.build import build
from cad2ascope.errors import CadError
from cad2ascope.mass import BUMPER_DENSITY, FULL_DENSITY, GroupMass, combine
from cad2ascope.robot_numbers import robot_numbers
from test_app import app as app  # the running app, as a fixture
from test_fixtures import FIXTURES, VALID

POUND = 0.45359237


def _build(tmp_path, name):
    """A fixture's manifest, and the masses its build worked out."""
    folder = FIXTURES / name
    result = build(folder, folder / "advantagescope.yaml", tmp_path / "out", repo_root=tmp_path)
    return json.loads((result.folder / "manifest.json").read_text(encoding="utf-8")), result.masses


def _points(mass: dict) -> tuple[np.ndarray, np.ndarray]:
    """Six point masses with a group's mass, center and inertia: (masses, positions)."""
    inertia = np.array(mass["inertia"])
    size, axes = np.linalg.eigh(np.trace(inertia) / 2 * np.eye(3) - inertia)  # the second moments, sum of m p p^T
    arms = axes * np.sqrt(3 * np.maximum(size, 0) / mass["mass_kg"])
    return np.full(6, mass["mass_kg"] / 6), np.array(mass["center_of_mass"]) + np.vstack([arms.T, -arms.T])


def _moved(manifest: dict, joints: list[float]) -> tuple[np.ndarray, np.ndarray]:
    """The whole robot as point masses, with each joint moved this far from the export pose."""
    comps = manifest["components"]
    masses, places = _points(manifest["base"]["mass"])
    for i, c in enumerate(comps):
        m, p = _points(c["mass"])
        k = i
        while k is not None:  # turn or slide about this joint where the export has it, then its parent's, and so on
            t0 = np.array(comps[k]["T0"])
            axis = t0[:3, :3] @ np.array(comps[k]["axis"])
            if comps[k]["type"] == "prismatic":
                p = p + axis * joints[k]
            else:
                p = Rotation.from_rotvec(axis * joints[k]).apply(p - t0[:3, 3]) + t0[:3, 3]
            k = comps[k]["parent_component"]
        masses, places = np.append(masses, m), np.vstack([places, p])
    return masses, places


def _turning(masses: np.ndarray, places: np.ndarray) -> float:
    center = masses @ places / masses.sum()
    return float(masses @ ((places - center)[:, :2] ** 2).sum(axis=1))


def _joints(manifest: dict, signal: str, u: float) -> list[float]:
    """Joint positions with one signal a share ``u`` of the way through its limits, and the rest as exported."""
    gain = [c["direction"] * c["ratio"] for c in manifest["components"]]
    moved = [c["signal"] == signal for c in manifest["components"]]
    ends = [
        sorted(v / g for v in c["limits"]) for c, g, m in zip(manifest["components"], gain, moved, strict=True) if m
    ]
    lo, hi = max(e[0] for e in ends), min(e[1] for e in ends)
    return [g * (lo + (hi - lo) * u) if m else 0.0 for g, m in zip(gain, moved, strict=True)]


@pytest.mark.parametrize("name", VALID)
def test_whole_robot_matches_point_masses(name, tmp_path):
    manifest, masses = _build(tmp_path, name)
    n = robot_numbers(manifest, masses)
    weights, places = _moved(manifest, [0.0] * len(manifest["components"]))
    assert n["mass_kg"] == n["cad_mass_kg"] == pytest.approx(manifest["mass"]["total_kg"], abs=1e-6)
    np.testing.assert_allclose(n["center_of_mass"], weights @ places / weights.sum(), atol=1e-7)
    assert n["inertia"] == pytest.approx(_turning(weights, places), rel=1e-6)

    tried = [_turning(weights, places)]
    for signal in manifest["signals"]:
        tried += [_turning(*_moved(manifest, _joints(manifest, signal, u))) for u in np.linspace(0, 1, 25)]
    assert n["inertia_range"] == pytest.approx([min(tried), max(tried)], rel=1e-6)


def test_mechanism_counts_what_it_carries(tmp_path):
    """The hood rides on the turret, so the turret's numbers are both of them, about the turret's pivot."""
    manifest, masses = _build(tmp_path, "nested_chain")
    turret, hood = robot_numbers(manifest, masses)["mechanisms"]
    assert (turret["joint"], turret["carries"], hood["carries"]) == ("j_turret", 1, 0)
    parts = [_points(c["mass"]) for c in manifest["components"]]
    weights, places = np.concatenate([m for m, _ in parts]), np.vstack([p for _, p in parts])
    away = (places - np.array(manifest["components"][0]["T0"])[:3, 3])[:, :2]  # the turret turns about vertical
    assert turret["mass_kg"] == pytest.approx(weights.sum())
    assert turret["pivot_inertia"] == pytest.approx(float(weights @ (away**2).sum(axis=1)), rel=1e-6)
    assert turret["pivot_distance_m"] == pytest.approx(np.linalg.norm(weights @ away / weights.sum()), rel=1e-6)
    assert turret["travel"] == manifest["components"][0]["limits"]


def test_sliding_mechanism_has_no_pivot(tmp_path):
    manifest, masses = _build(tmp_path, "prismatic")
    (lift,) = robot_numbers(manifest, masses)["mechanisms"]
    assert lift["slides"] and lift["pivot_distance_m"] is None and lift["pivot_inertia"] is None
    assert lift["travel"] == [0.0, 1.2]


def test_real_weight_scales_everything_when_all_parts_have_a_material(tmp_path):
    manifest, masses = _build(tmp_path, "nested_chain")
    cad, real = robot_numbers(manifest, masses), robot_numbers(manifest, masses, 50)
    assert real["mass_kg"] == pytest.approx(50) and real["cad_mass_kg"] == cad["cad_mass_kg"]
    assert real["inertia"] == pytest.approx(cad["inertia"] * 50 / cad["mass_kg"])
    np.testing.assert_allclose(real["center_of_mass"], cad["center_of_mass"], atol=1e-9)
    light = robot_numbers(manifest, masses, 10)
    assert light["mass_kg"] == pytest.approx(10) and "weighs more than you typed" in light["warnings"][0]


def test_missing_weight_goes_to_parts_with_no_material_first(tmp_path):
    """The wrist has no material: 1.5 liters that weigh 1.5 g."""
    manifest, masses = _build(tmp_path, "coupled")
    total = manifest["mass"]["total_kg"]
    was = [m["mass_kg"] for m in robot_numbers(manifest, masses)["mechanisms"]]
    some = robot_numbers(manifest, masses, total + 2)["mechanisms"]
    assert [m["mass_kg"] - w for m, w in zip(some, was, strict=True)] == pytest.approx([2, 2, 2])  # all carry it

    # It can't weigh 28 kg, so it stops at the density of aluminum and the rest of the robot gets heavier too.
    full = 0.0015 * FULL_DENSITY
    heavy = robot_numbers(manifest, masses, 50)
    assert heavy["mass_kg"] == pytest.approx(50)
    assert heavy["mechanisms"][2]["mass_kg"] == pytest.approx((was[2] + full) * 50 / (total + full))


def test_missing_weight_sits_where_the_part_is(tmp_path):
    """The wrist and a block of steel in one group: new weight belongs at the wrist, not spread over the steel."""
    manifest, masses = _build(tmp_path, "coupled")
    total = manifest["mass"]["total_kg"]
    steel = (10.0, np.array([0.0, 0.0, 0.1]), np.eye(3))
    full, wrist, _ = masses[3].no_material_body
    np.testing.assert_allclose(wrist, masses[3].center)
    masses[3].mass, masses[3].center, masses[3].inertia = combine([steel, (masses[3].mass, wrist, masses[3].inertia)])

    n = robot_numbers(manifest, masses, total + 10 + 3)
    others = sum(g.mass * g.center for g in masses[:3])
    light = 0.0015 + 3  # what the wrist weighs in the export, and what was missing
    assert full == pytest.approx(0.0015 * FULL_DENSITY)
    np.testing.assert_allclose(n["center_of_mass"], (others + 10 * steel[1] + light * wrist) / (total + 13), atol=1e-6)


def test_bumpers_are_not_filled_like_metal(tmp_path):
    """The same robot with its wrist called a bumper, which is mostly foam and wood."""
    export = tmp_path / "export"
    shutil.copytree(FIXTURES / "coupled", export)
    urdf = export / "robot.urdf"
    text = urdf.read_text(encoding="utf-8").replace('"wrist"', '"Front_Bumper"')
    urdf.write_text(text, encoding="utf-8", newline="\n")
    result = build(export, export / "advantagescope.yaml", tmp_path / "out", repo_root=tmp_path)
    assert result.masses[3].no_material_body[0] == pytest.approx(0.0015 * BUMPER_DENSITY)


def test_warnings_say_what_to_do(tmp_path):
    manifest, masses = _build(tmp_path, "coupled")
    low, bumpers = robot_numbers(manifest, masses)["warnings"]
    assert "1 of 6 parts have no usable weight" in low and "real weight" in low
    assert "No part is named bumper" in bumpers
    assert "56% of the weight isn't in the CAD" in robot_numbers(manifest, masses, 50)["warnings"][0]
    assert robot_numbers(manifest, masses, manifest["mass"]["total_kg"] * 1.1)["warnings"] == [bumpers]

    has = copy.deepcopy(manifest)
    has["base"]["links"].append("Front_Bumper_1")
    ftc = copy.deepcopy(manifest)
    ftc["robot"]["ftc"] = True  # FTC robots have no bumpers
    assert robot_numbers(has, masses)["warnings"] == robot_numbers(ftc, masses)["warnings"] == [low]


def test_group_with_no_weight_is_named(tmp_path):
    manifest, masses = _build(tmp_path, "coupled")
    masses[3] = GroupMass(parts=1, no_mass=["wrist"])
    n = robot_numbers(manifest, masses, 50)
    assert n["mass_kg"] == pytest.approx(50)
    assert n["mechanisms"][2]["mass_kg"] == 0 and n["mechanisms"][2]["pivot_inertia"] is None
    assert "no weight at all for j_wrist" in n["warnings"][-1]


@pytest.mark.parametrize("bad", [0, -5, "heavy", float("nan"), float("inf"), [50]])
def test_bad_weight(bad, tmp_path):
    manifest, masses = _build(tmp_path, "coupled")
    with pytest.raises(CadError, match="number above 0"):
        robot_numbers(manifest, masses, bad)


def test_no_mass_to_work_from(tmp_path):
    manifest, masses = _build(tmp_path, "coupled")
    masses = [GroupMass() for _ in masses]
    with pytest.raises(CadError, match="no mass in it"):
        robot_numbers(manifest, masses, 50)


def test_the_app_and_the_browser_page_give_the_same_numbers(app, tmp_path):
    config = (FIXTURES / "coupled" / "advantagescope.yaml").read_text(encoding="utf-8")
    job = app.check(FIXTURES / "coupled.zip", "text", config)
    web.set_work(str(tmp_path / "web"))
    try:
        assert "Build a model first" in web.numbers()
        web.check(str(FIXTURES / "coupled.zip"), "text", config)
        for weight in (None, 120 * POUND):
            status, got = app.json("/api/numbers", {"job": job["id"], "robot_mass": weight})
            assert status == 200 and got == json.loads(web.numbers(weight))
        assert "number above 0" in json.loads(web.numbers(-1))["error"]
    finally:
        web.set_work("/work")
        web._last = None
    status, got = app.json("/api/numbers", {"job": job["id"], "robot_mass": 0})
    assert status == 400 and "number above 0" in got["error"]
    assert app.json("/api/numbers", {"job": "nope"})[0] == 404
