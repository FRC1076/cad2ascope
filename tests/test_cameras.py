# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The camera connector rule (docs/design-history/camera-rule-plan.md): Z out of the lens, and cad2ascope finds up.

Each camera is written from its true WPILib frame, once as an old connector (that frame itself) and once as a new one:
Z out of the lens and X and Y turned any way at all, as Onshape leaves them. Both must give the same camera.
"""

from __future__ import annotations

import json

import numpy as np
import pytest
import yaml

from cad2ascope.build import analyze, build
from cad2ascope.cameras import looks
from cad2ascope.config import load_config, parse_config
from cad2ascope.errors import CadError
from cad2ascope.export import load_export
from cad2ascope.inspect_cmd import init_text
from test_connectors import CONFIG, CONNECTORS, ROBOT, pose, write

Z_OUT = pose(pitch=90)  # camera frame -> a connector whose Z is the camera's X
FRONT = (0.3, 0.2, 0.25)


def config_text(**cameras) -> str:
    data = yaml.safe_load(CONFIG)
    data["cameras"].update(cameras)
    return yaml.safe_dump(data, sort_keys=False)


def robot_with(camera: np.ndarray, connector: np.ndarray = None, **more):
    """The made-up robot, with a lens right behind the camera's place: (robot, connectors)."""
    lens = camera @ pose((-0.04, 0.01, -0.02))  # so the camera is at the middle of the front of the lens
    robot = {k: v for k, v in ROBOT.items() if not k.startswith("lens")} | {"lens": (lens, [("lens", np.eye(4))])}
    connectors = {k: v for k, v in CONNECTORS.items() if not k.startswith("cam_")}
    return robot | more, connectors | {"cam_test": ("lens", 0, camera if connector is None else connector)}


def cameras(tmp_path, robot, connectors, **settings):
    """The cameras in the export, and the warnings about them."""
    path = write(tmp_path / "r", connectors, robot=robot)
    config = tmp_path / "c.yaml"
    config.write_text(config_text(**settings), encoding="utf-8", newline="\n")
    model, cams, _frames = analyze(path, load_config(config), tmp_path)
    return {c.name: c.T for c in cams}, [w for w in model.warnings if "amera" in w]


TILTED = {
    "level": pose((0.4, 0.2, 0.25)),
    "front": pose((0.4, 0.2, 0.25), yaw=10, pitch=-25),
    "rear": pose((-0.4, -0.2, 0.25), yaw=180, pitch=-25),
    "corner": pose((0.4, 0.3, 0.25), yaw=50, pitch=20),
    "left": pose((0.0, 0.4, 0.25), yaw=90, pitch=-10),
}


@pytest.mark.parametrize("spin", [0, 37, -90, 180])
@pytest.mark.parametrize("true", TILTED.values(), ids=TILTED)
def test_old_and_new_connectors_give_the_same_camera(tmp_path, true, spin):
    robot, old = robot_with(true)
    _robot, new = robot_with(true, true @ Z_OUT @ pose(yaw=spin))
    (tmp_path / "old").mkdir()
    (tmp_path / "new").mkdir()
    was, _ = cameras(tmp_path / "old", robot, old)
    now, warnings = cameras(tmp_path / "new", robot, new, view_axis="z")
    np.testing.assert_allclose(was["test"], true, atol=1e-9)
    np.testing.assert_allclose(now["test"], true, atol=1e-9)
    assert warnings == []


@pytest.mark.parametrize("roll", [90, -90, 180, 12.5])
def test_roll_turns_a_camera_that_is_mounted_sideways(tmp_path, roll):
    level = pose((0.4, 0.2, 0.25), yaw=10, pitch=-25)
    robot, connectors = robot_with(level, level @ Z_OUT)
    found, warnings = cameras(tmp_path, robot, connectors, view_axis="z", roll={"test": roll})
    np.testing.assert_allclose(found["test"], level @ pose(roll=roll), atol=1e-9)
    assert warnings == []


def test_a_quarter_turn_clockwise_puts_the_top_of_the_camera_on_the_right(tmp_path):
    level = pose((0.4, 0.2, 0.25))
    robot, connectors = robot_with(level, level @ Z_OUT)
    found, _ = cameras(tmp_path, robot, connectors, view_axis="z", roll={"test": 90})
    np.testing.assert_allclose(found["test"][:3, 2], [0, -1, 0], atol=1e-9)  # seen from behind, right is robot -Y


@pytest.mark.parametrize(("pitch", "way"), [(90, "down"), (-90, "up")])
def test_straight_up_or_down_needs_roll(tmp_path, pitch, way):
    true = pose((0.45, 0.0, 0.5), pitch=pitch)
    robot, connectors = robot_with(true, true @ Z_OUT)
    found, warnings = cameras(tmp_path, robot, connectors, view_axis="z")
    np.testing.assert_allclose(found["test"][:3, 0], true[:3, 0], atol=1e-9)
    np.testing.assert_allclose(found["test"][:3, 2], [1, 0, 0], atol=1e-9)  # the front of the robot
    assert any(f"looks straight {way}, so cad2ascope cannot tell how it is turned" in w for w in warnings)


@pytest.mark.parametrize("roll", [0, 90])
def test_roll_settles_a_straight_down_camera(tmp_path, roll):
    true = pose((0.45, 0.0, 0.5), pitch=90)
    robot, connectors = robot_with(true, true @ Z_OUT @ pose(yaw=70))
    found, warnings = cameras(tmp_path, robot, connectors, view_axis="z", roll={"test": roll})
    np.testing.assert_allclose(found["test"], true @ pose(roll=roll), atol=1e-9)
    assert warnings == []


@pytest.mark.parametrize("pitch", [0, -25, 90, -90], ids=["level", "tilted", "down", "up"])
def test_roll_finds_the_camera_whatever_the_capital_letters(tmp_path, pitch):
    """Onshape's export writes names in lowercase, and PhotonVision names are often in capitals."""
    true = pose((0.45, 0.0, 0.5), pitch=pitch)
    robot, connectors = robot_with(true, true @ Z_OUT @ pose(yaw=70))
    if pitch == -90:
        true = true @ pose(roll=180)  # looking straight up, roll 0 has the top of the image toward the front
    found, warnings = cameras(tmp_path, robot, connectors, view_axis="z", roll={"TEST": 90})
    np.testing.assert_allclose(found["test"], true @ pose(roll=90), atol=1e-9)
    assert warnings == []  # for the camera that looks straight up, not even that it looks steeply up


def test_a_steep_camera_still_warns_with_a_roll_entry(tmp_path):
    robot, connectors = robot_with(TILTED["front"])  # an old connector: Z is 65 degrees up
    _, warnings = cameras(tmp_path, robot, connectors, view_axis="z", roll={"test": 90})
    assert any("looks steeply up" in w for w in warnings)


def test_up_is_the_robots_up_when_the_origin_was_upside_down(tmp_path):
    true = TILTED["front"]
    robot, connectors = robot_with(true, true @ Z_OUT @ pose(yaw=37))
    part, mesh, place = connectors["ascope_origin"]
    found, _ = cameras(
        tmp_path, robot, connectors | {"ascope_origin": (part, mesh, place @ pose(roll=180))}, view_axis="z"
    )
    np.testing.assert_allclose(found["test"], true, atol=1e-9)


def test_frames_keep_their_rule(tmp_path):
    robot, connectors = robot_with(TILTED["level"], TILTED["level"] @ Z_OUT)
    config = tmp_path / "c.yaml"
    config.write_text(config_text(view_axis="z"), encoding="utf-8", newline="\n")
    _model, _cams, frames = analyze(write(tmp_path / "r", connectors, robot=robot), load_config(config), tmp_path)
    np.testing.assert_allclose(frames[0].T, connectors["frame_turret"][2], atol=1e-9)


# ------------------------------------------------------------------------------------------------- settings


def test_a_config_that_does_not_say_means_x(tmp_path):
    assert parse_config(yaml.safe_load(config_text())).cameras.view_axis == "x"


def test_a_new_config_says_z(tmp_path):
    with load_export(write(tmp_path / "r")) as export:
        text = init_text(export.robot)
    assert parse_config(yaml.safe_load(text)).cameras.view_axis == "z"


def test_roll_without_the_new_rule_is_an_error():
    with pytest.raises(CadError, match="cameras.roll works only with view_axis: z"):
        parse_config(yaml.safe_load(config_text(roll={"test": 90})))


def test_one_camera_twice_under_roll_is_an_error():
    with pytest.raises(CadError, match="lists the same camera twice, as FRONT and front"):
        parse_config(yaml.safe_load(config_text(view_axis="z", roll={"FRONT": 90, "front": 0})))


def test_roll_for_a_camera_that_is_not_there_warns(tmp_path):
    robot, connectors = robot_with(TILTED["level"], TILTED["level"] @ Z_OUT)
    _, warnings = cameras(tmp_path, robot, connectors, view_axis="z", roll={"tset": 90})
    assert any("cameras.roll in the config names tset, but the export has no cam_tset" in w for w in warnings)


# ------------------------------------------------------------------------------------------------- mistakes


def test_an_old_connector_under_the_new_rule_warns(tmp_path):
    robot, connectors = robot_with(TILTED["front"])
    _, warnings = cameras(tmp_path, robot, connectors, view_axis="z")
    assert any("Camera test looks steeply up" in w and "view_axis: x" in w for w in warnings)


def test_a_connector_far_from_its_part_warns(tmp_path):
    true = TILTED["level"]
    robot, connectors = robot_with(true, true @ pose((0.1, 0, 0)))
    _, warnings = cameras(tmp_path, robot, connectors)
    assert any("Camera test is 100 mm away from 'lens', the part its connector is on" in w for w in warnings)


def test_a_camera_that_looks_into_the_robot_warns(tmp_path):
    robot, connectors = robot_with(TILTED["level"], near=(pose((0.45, 0.2, 0.25), yaw=90), [("bumper", np.eye(4))]))
    _, warnings = cameras(tmp_path, robot, connectors)
    assert any("Camera test looks into the robot: 'near' is 25 mm in front of the lens" in w for w in warnings)


def test_a_thin_part_across_the_view_is_fine(tmp_path):
    robot, connectors = robot_with(TILTED["level"], strip=(pose((0.6, 0.2, 0.25)), [("wheel", np.eye(4))]))
    _, warnings = cameras(tmp_path, robot, connectors)
    assert warnings == []


# ------------------------------------------------------------------------------------------------- report


@pytest.mark.parametrize(
    ("camera", "words"),
    [
        (pose(), "forward, level"),
        (pose(pitch=-25), "forward, 25° up"),
        (pose(yaw=180, pitch=-25), "backward, 25° up"),
        (pose(yaw=-180, pitch=10), "backward, 10° down"),
        (pose(yaw=90), "left, level"),
        (pose(yaw=-90), "right, level"),
        (pose(yaw=50, pitch=20), "50° left of forward, 20° down"),
        (pose(yaw=-147), "147° right of forward, level"),
        (pose(pitch=90), "straight down"),
        (pose(pitch=-90, roll=180), "straight up"),
        (pose(roll=90), "forward, level, turned 90° clockwise"),
        (pose(yaw=180) @ pose(roll=-90), "backward, level, turned 90° counterclockwise"),
        (pose(roll=180), "forward, level, upside down"),
    ],
)
def test_directions_in_words(camera, words):
    assert looks(camera) == words


@pytest.mark.parametrize("axis", ["x", "z"])
def test_report_says_where_each_camera_looks(tmp_path, axis):
    true = TILTED["rear"]
    robot, connectors = robot_with(true, true if axis == "x" else true @ Z_OUT)
    config = tmp_path / "c.yaml"
    config.write_text(config_text(**({"view_axis": "z"} if axis == "z" else {})), encoding="utf-8", newline="\n")
    result = build(write(tmp_path / "r", connectors, robot=robot), config, tmp_path / "out", tmp_path, sweep_log=None)
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert "| test | backward, 25° up | -400 | -200 | 250 |" in report
    assert ("uses the older camera rule" in report) == (axis == "x")
    manifest = json.loads((result.folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["camera_view_axis"] == axis
