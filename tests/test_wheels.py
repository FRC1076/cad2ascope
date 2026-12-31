# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The wheels in manifest.json (wheels.py), on made-up robots whose wheels are known."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest
import trimesh

from cad2ascope.build import build
from cad2ascope.config import MeshConfig
from cad2ascope.meshes import GroupMesh, Part
from cad2ascope.wheels import find_wheels
from test_fixtures import FIXTURES

GREY = (128, 128, 128, 255)
RADIUS = 0.05
SPARES = 60  # wheels carried on top, which use up the triangles that the config allows
SPOTS = [(0.28, 0.25), (0.28, -0.25), (-0.28, 0.25), (-0.28, -0.25)]
CONFIG = """
robot: {{name: "rolling", folder: Robot_rolling, origin_frame: ascope_origin}}
signals: {{}}
joints: {{}}
mesh: {{triangle_budget: {budget}, exclude_names: ["*screw*"]}}
"""


def _tire(turn: float = 0.0, sides: int = 180) -> trimesh.Trimesh:
    """A wheel 10 cm across and 4 cm wide, with its axle along Y, turned about Z like a swerve module's."""
    tire = trimesh.creation.cylinder(RADIUS, 0.04, sections=sides).subdivide()
    tire.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (1, 0, 0)))
    tire.apply_transform(trimesh.transformations.rotation_matrix(turn, (0, 0, 1)))
    return tire


def _part(name: str, mesh: trimesh.Trimesh, at=(0.0, 0.0, 0.0)) -> Part:
    mesh = mesh.copy()
    mesh.apply_translation(at)
    return Part(name, mesh, GREY, source=(name, 0))


def _box(name: str, size, at) -> Part:
    return _part(name, trimesh.creation.box(size), at)


FRAME = _box("frame", (0.7, 0.65, 0.05), (0, 0, 0.1))


def _find(*parts: Part, **config):
    return find_wheels(GroupMesh("model.glb", [], list(parts)), MeshConfig(**config))


def _tires(spots=SPOTS, floor: float = 0.0, turn: float = 0.0) -> list[Part]:
    return [_part(f"tire_{i}", _tire(turn), (x, y, floor + RADIUS)) for i, (x, y) in enumerate(spots)]


@pytest.mark.parametrize("turn", [0.0, 0.8])
@pytest.mark.parametrize("floor", [0.0, -0.0031, 0.006])
def test_four_wheels(floor, turn):
    found = _find(FRAME, *_tires(floor=floor, turn=turn))
    assert found.lowest == pytest.approx(floor, abs=1e-6)
    np.testing.assert_allclose(found.positions, SPOTS, atol=1e-6)


def test_six_wheels_with_the_middle_ones_lower():
    """The outer wheels of a tank drive sit a little higher. The height is the lowest wheel's."""
    middle = [(0.0, 0.27), (0.0, -0.27)]
    found = _find(FRAME, *_tires(floor=0.0018), *_tires(middle))
    assert found.lowest == pytest.approx(0, abs=1e-6) and len(found.positions) == 6
    np.testing.assert_allclose(found.positions[2:4], middle, atol=1e-6)


def test_other_low_parts_are_not_wheels():
    """A roller across the middle, and a small tab that hangs a little below the wheels."""
    roller = _box("roller", (0.06, 0.4, 0.05), (-0.17, 0, 0.028))
    tab = _box("tab", (0.02, 0.01, 0.05), (0.0, 0.2, 0.023))
    assert tab.mesh.bounds[0][2] == pytest.approx(-0.002)
    found = _find(FRAME, *_tires(), roller, tab)
    assert found.lowest == pytest.approx(0, abs=1e-6) and len(found.positions) == 4


@pytest.mark.parametrize("name, config", [("long_screw", {"exclude_names": ("*screw*",)}), ("Origin_Cube_2", {})])
def test_parts_that_are_not_in_the_model_do_not_count(name, config):
    """They stick out 1 cm below the wheels, which would hide the wheels."""
    low = _box(name, (0.05, 0.05, 0.05), (0, 0.1, 0.015))
    assert _find(FRAME, *_tires(), low, **config) == _find(FRAME, *_tires())
    low.name = "skid"
    low.label = ""
    assert _find(FRAME, *_tires(), low) is None


@pytest.mark.parametrize("parts", [[], [FRAME], [FRAME, *_tires(SPOTS[:3])], [FRAME, *_tires([*SPOTS[:3], (0, 0.25)])]])
def test_no_wheels(parts):
    """Nothing, a plain box, three wheels, or three on one side."""
    assert _find(*parts) is None


def _export(folder: Path, sides: int) -> Path:
    """An export of a robot on four wheels, 3 mm below its origin connector."""
    (folder / "meshes").mkdir(parents=True)
    _tire(0.8, sides).export(folder / "meshes" / "tire.stl")
    FRAME.mesh.export(folder / "meshes" / "frame.stl")

    def link(name, mesh=None):
        shape = f'<visual><geometry><mesh filename="meshes/{mesh}.stl"/></geometry></visual>' if mesh else ""
        return f'<link name="{name}">{shape}</link>'

    def fixed(child, x=0.0, y=0.0, z=0.0):
        return (
            f'<joint name="fix_{child}" type="fixed"><parent link="frame"/><child link="{child}"/>'
            f'<origin xyz="{x} {y} {z}" rpy="0 0 0"/></joint>'
        )

    places = [(x, y, RADIUS - 0.003) for x, y in SPOTS] + [(0, 0, 0.5)] * SPARES
    links = [link("frame", "frame"), link("ascope_origin"), *(link(f"tire_{i}", "tire") for i in range(len(places)))]
    joints = [fixed("ascope_origin"), *(fixed(f"tire_{i}", *at) for i, at in enumerate(places))]
    (folder / "robot.urdf").write_text(f'<robot name="rolling">{"".join(links + joints)}</robot>', encoding="utf-8")
    return folder


@pytest.mark.parametrize("sides, side", [(100, "below"), (180, "above")])
def test_the_manifest_has_the_real_wheels(sides, side, tmp_path):
    """However much the model is simplified, and wherever that puts the wheels' lowest corner."""
    export, off = _export(tmp_path / "export", sides), {}
    for budget in (1000, 1000000):
        out = tmp_path / str(budget)
        out.mkdir()
        (out / "advantagescope.yaml").write_text(CONFIG.format(budget=budget), encoding="utf-8")
        folder = build(export, out / "advantagescope.yaml", out, repo_root=out, sweep_log=None).folder
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["wheels"]["lowest"] == pytest.approx(-0.003, abs=1e-4)
        np.testing.assert_allclose(manifest["wheels"]["positions"], SPOTS, atol=1e-6)
        off[budget] = trimesh.load(folder / "model.glb", force="mesh").bounds[0][2] + 0.003
    assert off[1000000] == pytest.approx(0, abs=1e-4)
    assert off[1000] < -0.002 if side == "below" else off[1000] > 0.002


def test_a_robot_without_wheels(tmp_path):
    built = build(FIXTURES / "coupled.zip", FIXTURES / "coupled" / "advantagescope.yaml", tmp_path, sweep_log=None)
    manifest = json.loads((built.folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["wheels"] is None
