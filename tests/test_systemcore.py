# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The cameras the page and report.md give for Systemcore's vision (systemcore.py)."""

from __future__ import annotations

import json

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from cad2ascope import web
from cad2ascope.build import build
from cad2ascope.report import render
from cad2ascope.systemcore import report_section, systemcore_cameras
from test_app import app as app  # the running app, as a fixture
from test_fixtures import FIXTURES

NONE = {"cameras": [], "warnings": []}


def _camera(roll=0.0, pitch=0.0, yaw=0.0, at=(0.3, 0.1, 0.5), name="FRONT_LEFT", component=None) -> dict:
    t = np.eye(4)
    t[:3, :3] = Rotation.from_euler("xyz", [roll, pitch, yaw], degrees=True).as_matrix()  # lowercase = fixed axes
    t[:3, 3] = at
    return {"name": name, "component": component, "T": t.tolist()}


def _robot(*cameras, wpilib=2027, ftc=False) -> dict:
    return {"wpilib": wpilib, "robot": {"ftc": ftc}, "cameras": list(cameras)}


@pytest.mark.parametrize("pitch", [0, 20, -35, 90, -90])
@pytest.mark.parametrize("yaw", [0, 40, -130, 180])
@pytest.mark.parametrize("roll", [0, 90, -12.5])
def test_angles_put_the_camera_back(roll, pitch, yaw):
    camera = _camera(roll, pitch, yaw)
    (got,) = systemcore_cameras(_robot(camera))["cameras"]
    back = Rotation.from_euler("xyz", got["angles"], degrees=True).as_matrix()
    np.testing.assert_allclose(back, np.array(camera["T"])[:3, :3], atol=5e-4)
    assert got["position"] == [0.3, 0.1, 0.5]


@pytest.mark.parametrize(
    ("camera", "words"),
    [
        (_camera(0, 20, -40, (0.348, -0.186, 0.333)), "0.348 m forward, 0.186 m right, 0.333 m up; tilted 20.0° down, turned 40.0° right"),
        (_camera(0, -15, 90, (-0.2, 0.1, 0.5)), "0.200 m back, 0.100 m left, 0.500 m up; tilted 15.0° up, turned 90.0° left"),
        (_camera(90, at=(0, 0, 0.5)), "0.500 m up; rolled 90.0° clockwise, seen from behind"),
        (_camera(at=(0, 0, 0)), "at the robot's center; level, facing forward"),
    ],
)  # fmt: skip
def test_words_match_the_signs(camera, words):
    assert systemcore_cameras(_robot(camera))["cameras"][0]["words"] == words


def test_code_to_copy_has_the_same_numbers():
    (got,) = systemcore_cameras(_robot(_camera(0, 20, -40, (0.348, -0.186, 0.333))))["cameras"]
    assert got["code"] == (
        "Limelight frontLeft = new Limelight(Limelight.SYSTEMCORE_USB0,\n"
        "    new Pose3d(0.348, -0.186, 0.333,\n"
        "        new Rotation3d(Math.toRadians(0.0), Math.toRadians(20.0), Math.toRadians(-40.0))));"
    )


def test_a_moving_camera_has_a_warning_and_no_code():
    got = systemcore_cameras(_robot(_camera(), _camera(name="TURRET", component=1)))
    assert [bool(c["code"]) for c in got["cameras"]] == [True, False]
    (warning,) = got["warnings"]
    assert "TURRET" in warning and "FRONT_LEFT" not in warning


def test_more_cameras_than_ports():
    got = systemcore_cameras(_robot(*(_camera(name=f"C{i}") for i in range(5))))
    assert len(got["cameras"]) == 5 and "has 5 cameras" in got["warnings"][0]


def test_only_for_2027_frc_robots_with_cameras():
    for robot in (_robot(), _robot(_camera(), wpilib=2026), _robot(_camera(), ftc=True), {"cameras": [_camera()]}):
        assert systemcore_cameras(robot) == NONE and report_section(robot) == []


def _config_2027() -> str:
    text = (FIXTURES / "nested_chain" / "advantagescope.yaml").read_text(encoding="utf-8")
    assert "codegen" not in text
    return text + "\ncodegen:\n  wpilib: 2027\n"


def test_report_of_a_built_robot(tmp_path):
    config = tmp_path / "advantagescope.yaml"
    config.write_text(_config_2027(), encoding="utf-8", newline="\n")
    result = build(FIXTURES / "nested_chain", config, tmp_path / "out", repo_root=tmp_path)
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert "| FRONT_LEFT | 0.348 | -0.186 | 0.333 | 0.0 | 20.0 | -40.0 | 0.348 m forward, 0.186 m right," in report
    manifest = json.loads((result.folder / "manifest.json").read_text(encoding="utf-8"))
    assert "Systemcore" not in render({**manifest, "wpilib": 2026}, None)


def test_the_app_and_the_browser_page_get_the_same_cameras(app, tmp_path):
    job = app.check(FIXTURES / "nested_chain.zip", "text", _config_2027())
    web.set_work(str(tmp_path / "web"))
    try:
        got = json.loads(web.check(str(FIXTURES / "nested_chain.zip"), "text", _config_2027()))
    finally:
        web.set_work("/work")
        web._last = None
    assert job["systemcore"] == got["systemcore"] and len(got["systemcore"]["cameras"]) == 2
