# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Mate connectors that the export leaves off their part are put back (connectors.py).

Each made-up robot is written from the true place of every part and connector. A connector is written either the way
URDF says, or as Onshape sometimes does: its frame in its part's mesh file, as if the part were at the root.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import trimesh

from cad2ascope.build import build, read_model
from cad2ascope.config import load_config
from cad2ascope.connectors import distance_to_surface
from cad2ascope.export import load_export
from cad2ascope.transforms import axis_rotation, invert, make_transform, matrix_to_sequence

CONFIG = """
robot: {name: Connectors, folder: Robot_Connectors, origin_frame: ascope_origin}
signals:
  arm: {units: rad}
joints:
  j_arm: {signal: arm}
cameras:
  fallback: {resolution: [1280, 800], fov_deg: 70}
"""


def pose(xyz=(0, 0, 0), yaw=0.0, pitch=0.0, roll=0.0) -> np.ndarray:
    d = np.radians
    return make_transform(axis_rotation("z", d(yaw)) @ axis_rotation("y", d(pitch)) @ axis_rotation("x", d(roll)), xyz)


def _origin(t: np.ndarray) -> str:
    rpy = [np.radians(step["degrees"]) for step in matrix_to_sequence(t[:3, :3])]  # x, y, z: the same as URDF's rpy
    xyz, rpy = (" ".join(repr(float(v)) for v in vals) for vals in (t[:3, 3], rpy))
    return f'<origin xyz="{xyz}" rpy="{rpy}"/>'


# Mesh -> its size, and where the middle of the box is in the mesh file. A real part is rarely drawn around zero.
MESHES = {
    "pan": ((0.6, 0.6, 0.01), (0.0, 0.0, 0.0)),
    "bumper": ((0.7, 0.05, 0.12), (0.0, 0.0, 0.0)),
    "tower": ((0.1, 0.1, 0.8), (0.0, 0.0, 0.4)),
    "housing": ((0.04, 0.04, 0.04), (0.3, 0.1, 0.2)),
    "wheel": ((0.1, 0.02, 0.1), (0.0, 0.0, 0.0)),
    "lens": ((0.02, 0.02, 0.02), (0.03, -0.01, 0.02)),
    "cube": ((0.05, 0.05, 0.05), (0.02, 0.01, 0.03)),
}
FACE = pose((0.04, -0.01, 0.02))  # the middle of the lens's front, in the mesh file

# Part -> (its link frame on the robot, [(mesh, where the mesh sits in the link frame)])
ROBOT = {
    "pan": (pose((0.0, 0.0, 0.1)), [("pan", np.eye(4))]),
    "bumper_front": (pose((0.35, 0.0, 0.1), yaw=90), [("bumper", np.eye(4))]),
    "bumper_rear": (pose((-0.35, 0.0, 0.1), yaw=-90), [("bumper", np.eye(4))]),
    "wheel": (pose((0.25, 0.25, 0.05)), [("wheel", np.eye(4))]),
    "tower": (pose((0.2, -0.2, 0.1), yaw=70), [("tower", np.eye(4))]),
    "arm": (pose((0.0, 0.1, 0.9)), [("bumper", np.eye(4))]),
    # Tilted, turned right round, and with the mesh itself turned inside the link.
    "lens_front": (pose((0.3, 0.2, 0.25), yaw=20, pitch=-25), [("lens", pose((0.01, 0.0, -0.02), yaw=40, roll=10))]),
    "lens_rear": (pose((-0.3, 0.2, 0.25), yaw=170, pitch=-25), [("lens", pose((0.0, 0.03, 0.0)))]),
}


def on(part: str, local: np.ndarray, mesh: int = 0, robot=ROBOT) -> tuple[str, int, np.ndarray]:
    """A connector at ``local`` in one of the part's mesh files: (part, mesh number, true place on the robot)."""
    frame, visuals = robot[part]
    return part, mesh, frame @ visuals[mesh][1] @ local


CONNECTORS = {
    "ascope_origin": ("pan", 0, np.eye(4)),
    "cam_front": on("lens_front", FACE),
    "cam_rear": on("lens_rear", FACE),
    "cam_arm": on("arm", pose((0.1, 0.025, 0.0), yaw=90)),
    "frame_turret": on("tower", pose((0.05, 0.0, 0.7))),
}


def write(folder: Path, connectors=CONNECTORS, off: set[str] = frozenset(), robot=ROBOT, root=None) -> Path:
    """The robot's URDF. Connectors in ``off`` are written in their mesh file's coordinates."""
    folder.mkdir(parents=True)
    for name, (size, middle) in MESHES.items():
        box = trimesh.creation.box(size)
        box.apply_translation(middle)
        box.export(folder / f"{name}.stl")
    links, joints = ['<link name="root"/>'], []

    def joint(name, kind, parent, child, origin, extra=""):
        joints.append(
            f'<joint name="{name}" type="{kind}">{_origin(origin)}<parent link="{parent}"/><child link="{child}"/>{extra}</joint>'
        )

    world = np.eye(4) if root is None else root  # the robot's place in the export's own frame
    for name, (frame, visuals) in robot.items():
        body = "".join(
            f'<visual>{_origin(t)}<geometry><mesh filename="{m}.stl"/></geometry></visual>' for m, t in visuals
        )
        links.append(f'<link name="{name}">{body}</link>')
        if name == "arm":
            joint("j_arm", "revolute", "root", name, world @ frame, '<axis xyz="0 1 0"/><limit lower="0" upper="1"/>')
        else:
            joint(f"mate_{name}", "fixed", "root", name, world @ frame)
    for name, (part, mesh, place) in connectors.items():
        links.append(f'<link name="{name}"/>')
        frame, visuals = robot[part]
        placed = frame @ visuals[mesh][1] if visuals else frame
        # In the root's frame: its true place, or its place in the mesh file.
        joint(name, "fixed", part, name, invert(world @ frame) @ (invert(placed) if name in off else world) @ place)
    path = folder / "robot.urdf"
    path.write_text(f'<robot name="r">{"".join(links + joints)}</robot>', encoding="utf-8", newline="\n")
    return path


def read(path: Path):
    """Every link's place on the robot, and the warnings about connectors."""
    config = path.parent / "c.yaml"
    config.write_text(CONFIG, encoding="utf-8", newline="\n")
    with load_export(path) as export:
        model = read_model(export, load_config(config))
    notes = [w for w in model.warnings if "mate connector" in w]
    return {name: model.link_pose(name) for name in model.robot.links}, notes


def check(places: dict, connectors=CONNECTORS, robot=ROBOT) -> None:
    for name, (_part, _mesh, place) in connectors.items():
        np.testing.assert_allclose(places[name], place, atol=1e-9, err_msg=name)
    for name, (frame, _visuals) in robot.items():
        np.testing.assert_allclose(places[name], frame, atol=1e-9, err_msg=name)


CAMERAS = {"cam_front", "cam_rear", "cam_arm"}


def test_right_connectors_do_not_move(tmp_path):
    places, notes = read(write(tmp_path / "r"))
    check(places)
    assert notes == []


@pytest.mark.parametrize("off", [{"cam_front"}, CAMERAS, CAMERAS | {"frame_turret"}], ids=["one", "cameras", "all"])
def test_misplaced_connectors_go_back(tmp_path, off):
    places, notes = read(write(tmp_path / "r", off=off))
    check(places)
    assert len(notes) == 1
    s = "s" if len(off) > 1 else ""
    assert f"seems to have left {len(off)} mate connector{s} off the part" in notes[0]
    for name in off:  # with how far each one moved, from its place in the mesh file
        part, mesh, place = CONNECTORS[name]
        frame, visuals = ROBOT[part]
        written = invert(frame @ visuals[mesh][1]) @ place
        assert f"{name} by {np.linalg.norm((place - written)[:3, 3]) * 1000:.0f} mm" in notes[0]


# A small cube at the middle of the robot, but the export's own frame is off to the side and turned.
CUBE = ROBOT | {"origin_cube": (pose((-0.02, -0.01, -0.03)), [("cube", np.eye(4))])}
ON_CUBE = CONNECTORS | {"ascope_origin": on("origin_cube", pose((0.02, 0.01, 0.03)), robot=CUBE)}
ELSEWHERE = pose((1.0, 0.7, 0.4), yaw=50, roll=30)


@pytest.mark.parametrize(
    "off", [set(), {"ascope_origin"}, {"ascope_origin"} | CAMERAS], ids=["right", "origin", "both"]
)
def test_a_misplaced_origin_goes_back(tmp_path, off):
    places, notes = read(write(tmp_path / "r", ON_CUBE, off, CUBE, ELSEWHERE))
    check(places, ON_CUBE, CUBE)
    assert len(notes) == bool(off)
    if off:
        assert "ascope_origin places the whole robot" in notes[0]


def test_a_misplaced_origin_with_z_down_goes_back_and_is_turned_over(tmp_path):
    part, mesh, place = ON_CUBE["ascope_origin"]
    down = ON_CUBE | {"ascope_origin": (part, mesh, place @ pose(roll=180))}
    places, _notes = read(write(tmp_path / "r", down, {"ascope_origin"}, CUBE, ELSEWHERE))
    check(places | {"ascope_origin": down["ascope_origin"][2]}, down, CUBE)


def test_an_origin_on_the_floor_under_its_part_stays(tmp_path):
    """Read in the pan's own coordinates it would touch the pan, but it is where P1 says to put it."""
    places, notes = read(write(tmp_path / "r"))
    np.testing.assert_allclose(places["pan"], ROBOT["pan"][0], atol=1e-9)
    assert notes == []


def test_an_origin_that_could_be_either_warns_and_stays(tmp_path):
    """Both places are near the middle of the robot, at the bottom."""
    robot = CUBE | {"origin_cube": (pose((0.08, 0.0, 0.0)), [("cube", np.eye(4))])}
    connectors = CONNECTORS | {"ascope_origin": ("origin_cube", 0, np.eye(4))}
    places, notes = read(write(tmp_path / "r", connectors, robot=robot))
    check(places, connectors, robot)
    assert len(notes) == 1 and "cannot tell whether the mate connector ascope_origin" in notes[0]


def test_a_connector_off_its_part_on_purpose_can_move_and_the_warning_says_so(tmp_path):
    """Right in Onshape: a point at the middle of the robot, on a wheel that was drawn around its own middle.

    The export is the same as for a connector at the middle of the wheel that lost its place, so it can't be told
    apart. This pins what happens, and that the student hears how far it moved and how to fix it.
    """
    connectors = CONNECTORS | {"frame_mid": ("wheel", 0, np.eye(4))}
    places, notes = read(write(tmp_path / "r", connectors))
    np.testing.assert_allclose(places["frame_mid"], ROBOT["wheel"][0], atol=1e-9)  # moved onto the wheel
    assert len(notes) == 1
    assert "frame_mid by 357 mm" in notes[0]
    assert "If you put a connector away from its part on purpose, it is now in the wrong place" in notes[0]
    assert "nothing needs to change" not in notes[0]
    # The fix in the warning works: the same point, on a part that is there.
    robot = ROBOT | {"hub": (np.eye(4), [("housing", pose((-0.3, -0.1, -0.2)))])}
    places, notes = read(write(tmp_path / "fixed", CONNECTORS | {"frame_mid": ("hub", 0, np.eye(4))}, robot=robot))
    np.testing.assert_allclose(places["frame_mid"], np.eye(4), atol=1e-9)
    assert not any("frame_mid by" in n for n in notes)


def test_a_part_at_the_root_reads_the_same_both_ways(tmp_path):
    robot = ROBOT | {"lens_front": (np.eye(4), [("lens", np.eye(4))])}
    connectors = CONNECTORS | {"cam_front": on("lens_front", FACE, robot=robot)}
    for off in (set(), {"cam_front"}):
        places, notes = read(write(tmp_path / f"r{len(off)}", connectors, off, robot))
        check(places, connectors, robot)
        assert notes == []


def test_two_close_readings_warn_and_do_not_guess(tmp_path):
    robot = ROBOT | {"lens_front": (pose((0.015, 0.0, 0.0)), [("lens", np.eye(4))])}
    connectors = CONNECTORS | {"cam_front": on("lens_front", pose((0.03, -0.01, 0.02)), robot=robot)}
    places, notes = read(write(tmp_path / "r", connectors, robot=robot))
    check(places, connectors, robot)
    assert len(notes) == 1
    assert "cannot tell whether the mate connector cam_front is in the right place" in notes[0]
    assert "off by 15 mm and 0°" in notes[0]


def test_a_part_with_several_meshes(tmp_path):
    """The connector is on the second mesh, and only that one fits."""
    robot = ROBOT | {
        "lens_front": (ROBOT["lens_front"][0], [("housing", pose((-0.3, 0, 0))), ("lens", pose((0.02, 0, 0), yaw=30))])
    }
    connectors = CONNECTORS | {"cam_front": on("lens_front", FACE, 1, robot)}
    for off in (set(), {"cam_front"}):
        places, notes = read(write(tmp_path / f"r{len(off)}", connectors, off, robot))
        check(places, connectors, robot)
        assert len(notes) == len(off)


def test_two_copies_of_one_mesh_in_a_part_are_not_guessed(tmp_path):
    robot = ROBOT | {
        "lens_front": (ROBOT["lens_front"][0], [("lens", np.eye(4)), ("lens", pose((0.0, 0.2, 0.0)))]),
    }
    connectors = CONNECTORS | {"cam_front": on("lens_front", FACE, 1, robot)}
    _places, notes = read(write(tmp_path / "r", connectors, {"cam_front"}, robot))
    assert len(notes) == 1 and "cannot tell whether the mate connector cam_front" in notes[0]


def test_a_part_with_no_shape_warns(tmp_path):
    robot = ROBOT | {"lens_front": (ROBOT["lens_front"][0], [])}
    places, notes = read(write(tmp_path / "r", robot=robot))
    check(places, robot=robot)
    assert len(notes) == 1 and "has no shape in the export" in notes[0]


def test_build_gives_the_same_robot_either_way(tmp_path):
    out = {}
    for kind, off in (("right", set()), ("off", CAMERAS | {"frame_turret"})):
        path = write(tmp_path / kind, off=off)
        config = tmp_path / "c.yaml"
        config.write_text(CONFIG, encoding="utf-8", newline="\n")
        out[kind] = build(path, config, tmp_path / f"out_{kind}", tmp_path, sweep_log=None).folder
    right, off = (json.loads((f / "config.json").read_text(encoding="utf-8")) for f in out.values())
    assert right == off and len(right["cameras"]) == 3
    assert "off the part" in (out["off"] / "report.md").read_text(encoding="utf-8")


def test_distance_to_surface():
    box = trimesh.creation.box((2.0, 2.0, 2.0)).triangles
    for point, want in [
        ((0, 0, 0), 1.0),
        ((0.3, 0.2, 1.0), 0.0),
        ((0.3, 0.2, 1.5), 0.5),
        ((2, 2, 0.1), 2**0.5),
        ((2, 2, 2), 3**0.5),
    ]:
        assert distance_to_surface(np.array(point, dtype=float), box) == pytest.approx(want)
