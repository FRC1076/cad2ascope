# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Subassemblies whose meshes the export already placed on the robot are put back (moved_twice.py).

Each made-up robot is written twice from the same true positions: the way URDF says, and with some subassemblies'
meshes in robot coordinates, as Onshape sometimes writes them. After the repair both must be the same robot.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh

from cad2ascope.build import build, read_model
from cad2ascope.config import load_config
from cad2ascope.export import load_export
from cad2ascope.meshes import load_cached
from cad2ascope.moved_twice import repair_moved_twice
from cad2ascope.transforms import axis_rotation, invert, make_transform

CONFIG = """
robot:
  name: Moved
  folder: Robot_Moved
  origin_frame: ascope_origin
signals:
  arm: {units: rad}
joints:
  j_arm: {signal: arm}
"""


def _pose(xyz, yaw=0.0, roll=0.0) -> np.ndarray:
    return make_transform(axis_rotation("z", yaw) @ axis_rotation("x", roll), xyz)


# Subassembly -> (its mesh files, the true frame of each copy, where the meshes sit in that frame). As in the real
# exports, a wheel's own frame is a little way off the wheel.
WHEEL = [_pose((0.02, 0.08, 0.0)), _pose((0.04, 0.08, 0.0))]
WHEELS = {
    f"wheel_{i}": ("wheel", _pose((x, y, 0.1), yaw, 1.2), WHEEL)
    for i, (x, y, yaw) in enumerate([(0.3, 0.3, 0.4), (-0.3, 0.3, 2.0), (0.3, -0.3, -1.0), (-0.3, -0.3, 3.0)])
}
# As big as the robot, so it is never far from its own frame.
GEARBOX = {"gearbox": ("gearbox", _pose((0.34, 0.3, 0.1), 0.2), [_pose((0.0, 0.0, 0.0)), _pose((-0.75, -0.45, 0.0))])}


def _origin(t: np.ndarray) -> str:
    # atan2 forms of fixed-axis roll, pitch, yaw
    r, p, y = np.arctan2(t[2, 1], t[2, 2]), -np.arcsin(np.clip(t[2, 0], -1, 1)), np.arctan2(t[1, 0], t[0, 0])
    xyz, rpy = (" ".join(repr(float(v)) for v in vals) for vals in (t[:3, 3], (r, p, y)))
    return f'<origin xyz="{xyz}" rpy="{rpy}"/>'


def write_robot(folder: Path, groups: dict, moved: set[str], stray: np.ndarray | None = None) -> Path:
    """A frame of 24 blocks and an arm, plus ``groups``; the ones in ``moved`` have meshes in robot coordinates."""
    folder.mkdir(parents=True)
    for name, size in {"block": (0.1, 0.1, 0.05), "wheel": (0.02, 0.15, 0.15), "gearbox": (0.05, 0.1, 0.25)}.items():
        for i in (0, 1):
            trimesh.creation.box(np.array(size) * (1 - 0.2 * i)).export(folder / f"{name}{i}.stl")
    links, joints = ['<link name="root"/>'], []

    def add(name: str, pose: np.ndarray, visuals: list[tuple[str, np.ndarray]], joint: str = 'type="fixed"') -> None:
        body = "".join(f'<visual>{_origin(t)}<geometry><mesh filename="{m}"/></geometry></visual>' for m, t in visuals)
        if visuals:
            i = '<inertia ixx="0.01" iyy="0.02" izz="0.03" ixy="0" ixz="0" iyz="0"/>'
            body += f'<inertial>{_origin(visuals[0][1])}<mass value="1"/>{i}</inertial>'
        links.append(f'<link name="{name}">{body}</link>')
        axis = '<axis xyz="0 0 1"/><limit lower="0" upper="1"/>' if "revolute" in joint else ""
        mate = "j_arm" if name == "arm" else f"mate_{name}"
        joints.append(
            f'<joint name="{mate}" {joint}>{_origin(pose)}<parent link="root"/><child link="{name}"/>{axis}</joint>'
        )

    add("ascope_origin", np.eye(4), [])
    for i in range(24):
        x, y, z = (i % 4 - 1.5) * 0.2, (i // 4 % 3 - 1) * 0.3, 0.1 + 0.4 * (i // 12)
        add(f"plate{'abcdefghijklmnopqrstuvwx'[i]}", _pose((x, y, z)), [("block0.stl", np.eye(4))])
    add("arm", _pose((0.0, 0.0, 0.6)), [("block0.stl", np.eye(4))], 'type="revolute"')
    for name, (mesh, pose, places) in groups.items():
        first = pose if name in moved else np.eye(4)
        add(name, pose, [(f"{mesh}{i}.stl", first @ p) for i, p in enumerate(places)])
    if stray is not None:
        add("stray", stray, [("block0.stl", np.eye(4)), ("block1.stl", _pose((0.1, 0.0, 0.0)))])
    path = folder / "robot.urdf"
    path.write_text(f'<robot name="r">{"".join(links + joints)}</robot>', encoding="utf-8", newline="\n")
    return path


def places(path: Path, repair: bool) -> tuple[dict[str, np.ndarray], list[str]]:
    """Every link's mesh corners and center of mass on the robot, and the warnings."""
    with load_export(path) as export:
        notes = repair_moved_twice(export) if repair else []
        world, out = export.robot.world_poses(), {}
        for name, link in export.robot.links.items():
            points = [link.inertial.origin[:3, 3][None]] if link.inertial else []
            for v in link.visuals:
                for mesh, _color in load_cached(export, export.resolve_mesh(v.mesh)):
                    points.append(np.asarray(mesh.vertices) @ v.origin[:3, :3].T + v.origin[:3, 3])
            if points:
                out[name] = np.vstack(points) @ world[name][:3, :3].T + world[name][:3, 3]
        return out, notes


def same(a: dict, b: dict) -> bool:
    return a.keys() == b.keys() and all(np.allclose(a[n], b[n], atol=1e-9) for n in a)


def test_moved_subassemblies_go_back(tmp_path):
    groups = WHEELS | GEARBOX
    truth, _ = places(write_robot(tmp_path / "good", groups, set()), repair=False)
    bad = write_robot(tmp_path / "bad", groups, set(groups))
    assert not same(places(bad, repair=False)[0], truth)
    fixed, notes = places(bad, repair=True)
    assert same(fixed, truth)
    assert len(notes) == 1
    assert "put 5 subassemblies in the wrong place ('wheel' x4, 'gearbox')" in notes[0]


def test_a_good_export_is_left_alone(tmp_path):
    path = write_robot(tmp_path / "good", WHEELS | GEARBOX, set())
    before, _ = places(path, repair=False)
    after, notes = places(path, repair=True)
    assert notes == []
    assert same(before, after)


def test_only_the_moved_copies_change(tmp_path):
    truth, _ = places(write_robot(tmp_path / "good", WHEELS, set()), repair=False)
    fixed, notes = places(write_robot(tmp_path / "bad", WHEELS, {"wheel_1"}), repair=True)
    assert same(fixed, truth)
    assert "put 1 subassembly in the wrong place ('wheel')" in notes[0]


def test_a_part_that_is_really_off_the_robot_stays_there(tmp_path):
    """A loose subassembly someone left beside the robot is not Onshape's mistake, even next to ones that are."""
    stray = _pose((2.0, 0.0, 0.1))
    truth, _ = places(write_robot(tmp_path / "good", WHEELS, set(), stray), repair=False)
    fixed, _ = places(write_robot(tmp_path / "bad", WHEELS, set(WHEELS), stray), repair=True)
    assert same(fixed, truth)


def test_a_big_subassembly_alone_is_not_guessed(tmp_path):
    """Nothing else in the export was moved, so the position of the gearbox is not proof enough."""
    path = write_robot(tmp_path / "bad", GEARBOX, set(GEARBOX))
    assert places(path, repair=True)[1] == []


def test_build_repairs_and_warns(tmp_path):
    config = tmp_path / "advantagescope.yaml"
    config.write_text(CONFIG, encoding="utf-8", newline="\n")
    built = {}
    for kind, moved in (("good", set()), ("bad", set(WHEELS))):
        path = write_robot(tmp_path / kind, WHEELS, moved)
        built[kind] = build(path, config, tmp_path / f"out_{kind}", tmp_path, sweep_log=None)
    bounds = {k: trimesh.load(r.folder / "model.glb", force="scene").bounds for k, r in built.items()}
    np.testing.assert_allclose(bounds["bad"], bounds["good"], atol=1e-6)
    assert not any("wrong place" in w for w in built["good"].warnings)
    assert any("in the wrong place" in w for w in built["bad"].warnings)
    assert "in the wrong place" in (built["bad"].folder / "report.md").read_text(encoding="utf-8")


def test_poses_in_this_file_are_rigid():
    for _mesh, pose, _places in (WHEELS | GEARBOX).values():
        np.testing.assert_allclose(invert(pose) @ pose, np.eye(4), atol=1e-12)


def test_read_model_repairs_for_other_tools(tmp_path):
    """cad2mosim-mod and others read an export without build(), and must get the same repair."""
    config = tmp_path / "advantagescope.yaml"
    config.write_text(CONFIG, encoding="utf-8", newline="\n")
    with load_export(write_robot(tmp_path / "bad", WHEELS, set(WHEELS))) as export:
        model = read_model(export, load_config(config))
    assert any("in the wrong place" in w for w in model.warnings)
