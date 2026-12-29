# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The cameras the page puts in a frc-camera-pose link (camera_link.py)."""

from __future__ import annotations

import json

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from cad2ascope import web
from cad2ascope.build import build
from cad2ascope.camera_link import camera_link
from test_app import app as app  # the running app, as a fixture
from test_fixtures import FIXTURES


def _camera(yaw=0.0, tilt=0.0, roll=0.0, at=(0.3, 0.1, 0.5), name="FRONT", **more) -> dict:
    t = np.eye(4)
    # WPILib's order: roll about the lens, then tilt (up is a negative turn about +Y), then yaw.
    t[:3, :3] = Rotation.from_euler("xyz", [roll, -tilt, yaw], degrees=True).as_matrix()
    t[:3, 3] = at
    given = {"name": name, "component": None, "resolution": [1280, 800], "hfov_true": 70.0, "source": "calibration: x"}
    return {**given, "T": t.tolist(), **more}


@pytest.mark.parametrize(("yaw", "tilt"), [(0, 0), (45, 10), (-135, 30), (170, -20)])
def test_position_and_angles(yaw, tilt):
    found = camera_link({"cameras": [_camera(yaw, tilt)]})
    assert found["warnings"] == []
    (cam,) = found["cameras"]
    assert (cam["forwardMeters"], cam["leftMeters"], cam["upMeters"]) == (0.3, 0.1, 0.5)
    assert (cam["yawDegrees"], cam["tiltUpDegrees"]) == pytest.approx((yaw, tilt), abs=1e-3)
    assert (cam["fovDegrees"], cam["fovAcross"], cam["widthPixels"], cam["heightPixels"]) == (
        70.0,
        "horizontal",
        1280,
        800,
    )


def test_a_built_robot_points_its_cameras_the_same_way(tmp_path):
    folder = FIXTURES / "nested_chain"
    result = build(folder, folder / "advantagescope.yaml", tmp_path / "out", repo_root=tmp_path)
    manifest = json.loads((result.folder / "manifest.json").read_text(encoding="utf-8"))
    found = camera_link(manifest)["cameras"]
    assert [c["name"] for c in found] == [c.name for c in result.cameras] and found
    for cam, real in zip(found, result.cameras, strict=True):
        yaw, tilt = np.radians([cam["yawDegrees"], cam["tiltUpDegrees"]])
        looks = [np.cos(tilt) * np.cos(yaw), np.cos(tilt) * np.sin(yaw), np.sin(tilt)]
        np.testing.assert_allclose(looks, real.T[:3, 0], atol=2e-5)
        np.testing.assert_allclose(
            [cam["forwardMeters"], cam["leftMeters"], cam["upMeters"]], real.T[:3, 3], atol=1.1e-5
        )


@pytest.mark.parametrize(
    ("camera", "says"),
    [
        (_camera(roll=90), "Rolled onto its side"),
        (_camera(tilt=75), "Too far from the robot's center"),
        (_camera(at=(1.2, 0, 0.5)), "Too far from the robot's center"),
        (_camera(at=(0, 0, -0.2)), "Too far from the robot's center"),
        (_camera(component=1), "On a moving mechanism"),
        (_camera(source="default"), "Pick the real lens there"),
        (_camera(source="fallback"), "Pick the real lens there"),
    ],
)
def test_says_what_the_other_page_cannot_show(camera, says):
    (warning,) = camera_link({"cameras": [_camera(name="FINE"), camera]})["warnings"]
    assert says in warning and "FRONT" in warning and "FINE" not in warning


def test_a_new_robot_is_told_its_lenses_are_a_stand_in(tmp_path):
    """The config made for a new robot has a fallback lens, so no camera's source is "default"."""
    web.set_work(str(tmp_path / "web"))
    try:
        job = json.loads(web.check(str(FIXTURES / "nested_chain.zip"), "starter"))
    finally:
        web.set_work("/work")
        web._last = None
    names = [c["name"] for c in job["camera_link"]["cameras"]]
    (lens,) = [w for w in job["camera_link"]["warnings"] if "real lens" in w]
    assert len(names) == 2 and all(name in lens for name in names)


def test_most_cameras():
    found = camera_link({"cameras": [_camera(name=f"C{i}") for i in range(10)]})
    assert len(found["cameras"]) == 8 and "left out: C8, C9." in found["warnings"][0]


def test_no_link_without_cameras_or_for_ftc():
    none = {"cameras": [], "warnings": []}
    assert camera_link({"cameras": []}) == none
    assert camera_link({"robot": {"ftc": True}, "cameras": [_camera()]}) == none


def test_the_app_and_the_browser_page_get_the_same_cameras(app, tmp_path):
    config = (FIXTURES / "nested_chain" / "advantagescope.yaml").read_text(encoding="utf-8")
    job = app.check(FIXTURES / "nested_chain.zip", "text", config)
    web.set_work(str(tmp_path / "web"))
    try:
        got = json.loads(web.check(str(FIXTURES / "nested_chain.zip"), "text", config))
    finally:
        web.set_work("/work")
        web._last = None
    assert job["camera_link"] == got["camera_link"] and len(got["camera_link"]["cameras"]) == 2
