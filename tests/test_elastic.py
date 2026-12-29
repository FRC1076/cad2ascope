# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The first Elastic dashboard on the page, and the Java that fills it (elastic.py)."""

from __future__ import annotations

import itertools
import json
import math
import os
import re
import subprocess
from pathlib import Path

import numpy as np
import pytest

import java_harness as jh
from cad2ascope import web
from cad2ascope.elastic import elastic
from cad2ascope.reach import Shape
from test_app import app as app  # the running app, as a fixture

FIXTURES = Path(__file__).parent / "fixtures"
FRAME = np.array([[-0.35, -0.3], [0.35, -0.3], [0.35, 0.3], [-0.35, 0.3]])  # 0.7 m long, 0.6 m wide


def _joint(signal, kind="revolute", limits=(0.0, 1.0), **more):
    return {
        "signal": signal,
        "type": kind,
        "limits": limits and list(limits),
        "direction": 1,
        "ratio": 1,
        "zero_offset": 0.0,
        **more,
    }


def _robot(*joints, wpilib=2027, ftc=False):
    names = list(dict.fromkeys(j["signal"] for j in joints))
    return {"wpilib": wpilib, "robot": {"ftc": ftc}, "signals": names, "components": list(joints)}


def _shape(frame=FRAME):
    return Shape(fixed=np.zeros((0, 3)), top=0.3, frame=frame, at_bumpers=True)


def _boxes(got):
    (tab,) = json.loads(got["layout"])["tabs"]
    return tab["grid_layout"]["containers"]


ARM = _joint("arm", limits=(-math.pi / 6, math.pi / 2))
LIFT = _joint("lift", "prismatic", (0.0, 0.7))


def test_gauges_have_the_limits_in_degrees_and_meters():
    field, arm, lift = _boxes(elastic(_robot(ARM, LIFT), _shape()))
    assert field["type"] == "Field"
    assert field["properties"]["robot_length"] == 0.7 and field["properties"]["robot_width"] == 0.6
    assert (arm["type"], arm["title"]) == ("Radial Gauge", "arm (degrees)")
    assert (arm["properties"]["min_value"], arm["properties"]["max_value"]) == (-30.0, 90.0)
    assert (lift["type"], lift["title"]) == ("Number Bar", "lift (m)")
    assert (lift["properties"]["min_value"], lift["properties"]["max_value"]) == (0.0, 0.7)


def test_the_range_is_the_robot_codes_not_the_cads():
    # The code's zero is at 10 degrees, and it turns the other way at half the speed.
    joint = _joint("arm", limits=(0.0, math.pi / 4), direction=-1, ratio=0.5, zero_offset=math.radians(10))
    (gauge,) = elastic(_robot(joint), _shape())["gauges"]
    assert (gauge["min"], gauge["max"]) == (-80.0, 10.0)


@pytest.mark.parametrize("season", [2026, 2027])
def test_the_code_sends_every_value_the_layout_shows(season):
    got = elastic(_robot(ARM, LIFT, wpilib=season), _shape())
    table = "/Telemetry" if season == 2027 else "/SmartDashboard"
    sent = {f"{table}/{name}" for name in re.findall(r'(?:log|putNumber|putData)\("([^"]+)"', got["code"])}
    assert sent == {b["properties"]["topic"] for b in _boxes(got)}
    assert ("SmartDashboard" in got["code"]) == (season == 2026)
    # Elastic must know where the field's zero is: 2026's field picture measures from the blue corner.
    assert _boxes(got)[0]["properties"].get("coordinate_system") == ("center" if season == 2027 else None)


def test_numbers_are_written_with_a_decimal_point():
    # Elastic is written in Dart, where 0 is not a double: a whole number would be dropped for the default.
    text = elastic(_robot(_joint("arm", limits=(0.0, math.pi)), LIFT), _shape())["layout"]
    for key in ("x", "y", "width", "height", "min_value", "max_value", "robot_width", "robot_length"):
        found = re.findall(rf'"{key}": ([^,\n]+)', text)
        assert found and all("." in v for v in found), key


def test_boxes_do_not_overlap_and_fit_a_laptop():
    joints = [_joint(f"j{i}", "prismatic" if i % 3 == 0 else "revolute") for i in range(14)]
    boxes = _boxes(elastic(_robot(*joints), _shape()))
    assert len(boxes) == 15
    for b in boxes:
        assert b["x"] + b["width"] <= 1280 and b["x"] % 128 == b["y"] % 128 == 0
    for a, b in itertools.combinations(boxes, 2):
        apart = (
            a["x"] + a["width"] <= b["x"]
            or b["x"] + b["width"] <= a["x"]
            or a["y"] + a["height"] <= b["y"]
            or b["y"] + b["height"] <= a["y"]
        )
        assert apart, (a["title"], b["title"])


def test_a_mechanism_without_limits_is_named():
    got = elastic(_robot(ARM, _joint("roller", "continuous", None)), _shape())
    assert [g["name"] for g in got["gauges"]] == ["arm"] and "roller" not in got["layout"] + got["code"]
    (warning,) = got["warnings"]
    assert "roller" in warning


@pytest.mark.parametrize(
    ("count", "words"), [(2, "No gauge for r0 and r1, because"), (8, "No gauge for r0, r1, r2 and 5 more, because")]
)
def test_many_rollers_make_a_short_warning(count, words):
    (warning,) = elastic(_robot(*(_joint(f"r{i}", "continuous", None) for i in range(count))), _shape())["warnings"]
    assert warning.startswith(words)


@pytest.mark.parametrize("shape", [None, _shape(np.zeros((0, 2)))])
def test_no_frame_in_the_cad(shape):
    got = elastic(_robot(ARM), shape)
    assert got["size"] is None and "robot_width" not in got["layout"]
    assert "robot size" in got["warnings"][0]


def test_nothing_for_ftc():
    assert elastic(_robot(ARM, ftc=True), _shape())["layout"] == ""


def test_the_app_and_the_browser_page_get_the_same_layout(app, tmp_path):
    config = (FIXTURES / "coupled" / "advantagescope.yaml").read_text(encoding="utf-8")
    job = app.check(FIXTURES / "coupled.zip", "text", config)
    web.set_work(str(tmp_path / "web"))
    try:
        got = json.loads(web.check(str(FIXTURES / "coupled.zip"), "text", config))
    finally:
        web.set_work("/work")
        web._last = None
    assert job["elastic"] == got["elastic"] and len(got["elastic"]["gauges"]) == 2


POSE = {2026: "edu.wpi.first.math.geometry.Pose2d", 2027: "org.wpilib.math.geometry.Pose2d"}


@pytest.mark.parametrize("season", [2026, 2027])
def test_the_code_compiles_against_wpilib(season, tmp_path):
    if not jh.available(season):
        if jh.required(season):
            pytest.fail(f"no WPILib {season} jars or JDK")
        pytest.skip(f"no WPILib {season} Maven folder or JDK found (see tests/java_harness.py)")
    code = elastic(_robot(ARM, LIFT, wpilib=season), _shape())["code"]
    imports, rest = code.split("// With the other variables")
    variables, periodic = rest.split("// In robotPeriodic()")
    source = "\n".join(
        [
            f"import {POSE[season]};",  # for this test's own robotPose
            imports,
            "public class Dashboard {",
            "// " + variables,
            "void robotPeriodic(Pose2d robotPose, double armDegrees, double liftMeters) {",
            "// " + periodic,
            "}}",
        ]
    )
    file = tmp_path / "Dashboard.java"
    file.write_text(source, encoding="utf-8", newline="\n")
    jars = jh.classpath(jh.maven_root(season), jh.ROBOT_ARTIFACTS[season], season)
    done = subprocess.run(
        [str(jh.jdk_bin(season) / "javac"), "-d", str(tmp_path), "-cp", os.pathsep.join(map(str, jars)), str(file)],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
