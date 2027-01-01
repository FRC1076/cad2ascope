# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Phase 3: RobotModel.java generation.

Three independent checks:
1. The numpy reference (codegen.fk) against a separate forward-kinematics walk of each fixture's robot.urdf with the
   joints actually moved (scipy rotations, link by link), including cameras and frames on moving parts.
2. Golden RobotModel.java per fixture (CAD2ASCOPE_UPDATE_GOLDEN=1 rewrites them; review the diff).
3. The generated Java compiled with -Werror against real WPILib jars and its JUnit test run (skipped if no WPILib
   or JDK is found; see tests/java_harness.py).
"""

from __future__ import annotations

import dataclasses
import math
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml
from scipy.spatial.transform import Rotation

import java_harness
from cad2ascope.build import analyze
from cad2ascope.codegen import _joints, _signals, fk, generate, java_const, java_method, quaternion
from cad2ascope.config import load_config, parse_config
from cad2ascope.errors import Warnings
from test_fixtures import FIXTURES, VALID, robot_from_world

GOLDEN = Path(__file__).resolve().parent / "golden"


def _model(name, wpilib: int = 2026):
    """The golden files are the 2026 output, so that is the year here. The fixtures name none."""
    cfg = load_config(FIXTURES / name / "advantagescope.yaml")
    cfg = dataclasses.replace(cfg, codegen=dataclasses.replace(cfg.codegen, wpilib=wpilib))
    return analyze(FIXTURES / f"{name}.zip", cfg, FIXTURES)


def _java_skip(year: int):
    return pytest.mark.skipif(
        not java_harness.available(year) and not java_harness.required(year),
        reason=f"no WPILib {year} Maven folder or JDK found (see tests/java_harness.py)",
    )


YEARS = [pytest.param(y, marks=_java_skip(y), id=f"wpilib{y}") for y in java_harness.YEARS]


def _urdf_fk(name: str, joint_values: dict[str, float]) -> dict[str, np.ndarray]:
    """Link frames in the URDF world with the named joints moved; written without cad2ascope code."""
    robot = ET.parse(FIXTURES / name / "robot.urdf").getroot()

    def origin(j):
        o = j.find("origin")
        xyz = [float(v) for v in o.get("xyz").split()]
        rpy = [float(v) for v in o.get("rpy").split()]
        t = np.eye(4)
        t[:3, :3] = Rotation.from_euler("xyz", rpy).as_matrix()  # lowercase = extrinsic = URDF rpy
        t[:3, 3] = xyz
        return t

    joints = robot.findall("joint")
    children = {j.find("child").get("link") for j in joints}
    root = next(link.get("name") for link in robot.findall("link") if link.get("name") not in children)
    world = {root: np.eye(4)}
    pending = list(joints)
    while pending:
        for j in list(pending):
            parent = j.find("parent").get("link")
            if parent not in world:
                continue
            q = joint_values.get(j.get("name"), 0.0)
            motion = np.eye(4)
            if j.get("type") in ("revolute", "continuous"):
                axis = np.array([float(v) for v in j.find("axis").get("xyz").split()])
                motion[:3, :3] = Rotation.from_rotvec(axis / np.linalg.norm(axis) * q).as_matrix()
            elif j.get("type") == "prismatic":
                axis = np.array([float(v) for v in j.find("axis").get("xyz").split()])
                motion[:3, 3] = axis / np.linalg.norm(axis) * q
            world[j.find("child").get("link")] = world[parent] @ origin(j) @ motion
            pending.remove(j)
    return world


@pytest.mark.parametrize("name", VALID)
def test_reference_fk_matches_urdf_with_joints_moved(name):
    model, cams, frames = _model(name)
    w = Warnings()
    signals = _signals(model, w)
    joints = _joints(model, {s.name: i for i, s in enumerate(signals)})
    rng = np.random.default_rng(1076)
    for trial in range(5):
        values = [s.min + rng.random() * (s.max - s.min) if s.max > s.min else rng.uniform(-1, 1) for s in signals]
        if trial == 0:
            values = [0.0] * len(signals)
        poses = fk(joints, values)
        q_joint = {j.name: j.scale * (values[j.signal] - j.zero_offset) for j in joints}
        world = _urdf_fk(name, q_joint)
        rfw = robot_from_world(name, world, model.config.robot.origin_frame)
        for comp, pose in zip(model.components, poses, strict=True):
            np.testing.assert_allclose(pose, rfw @ world[comp.root_link], atol=1e-9)
        for item in cams + frames:
            if item.component is not None:
                local = np.linalg.inv(model.components[item.component].T0) @ item.T
                np.testing.assert_allclose(poses[item.component] @ local, rfw @ world[item.link], atol=1e-9)


@pytest.mark.parametrize("name", VALID)
def test_generated_java_matches_golden(name):
    model, cams, frames = _model(name)
    java, test = generate(model, cams, frames, f"{name}.zip (fixture)")
    golden_dir = GOLDEN / name
    if os.environ.get("CAD2ASCOPE_UPDATE_GOLDEN"):
        golden_dir.mkdir(parents=True, exist_ok=True)
        (golden_dir / "RobotModel.java").write_text(java, encoding="utf-8", newline="\n")
        (golden_dir / "RobotModelTest.java").write_text(test, encoding="utf-8", newline="\n")
    assert (golden_dir / "RobotModel.java").is_file(), "run with CAD2ASCOPE_UPDATE_GOLDEN=1 and review the files"
    assert java == (golden_dir / "RobotModel.java").read_text(encoding="utf-8")
    assert test == (golden_dir / "RobotModelTest.java").read_text(encoding="utf-8")


@pytest.mark.parametrize("year", YEARS)
def test_formatters_leave_generated_java_alone(year):
    """AdvantageKit's project templates format every Java file in each build, except between these two comments."""
    from cad2ascope.codegen import robot_code_templates

    model, cams, frames = _model("nested_chain", year)
    for java in generate(model, cams, frames, "x.zip"):
        lines = java.splitlines()
        assert "spotless:off" in lines[0] and "spotless:on" in lines[-1]
        assert java.count("spotless:off") == java.count("spotless:on") == 1
    # The team owns these, so its formatter may change them.
    assert "spotless" not in "".join(robot_code_templates("first.robot.generated", year).values())


@pytest.mark.parametrize("year", YEARS)
@pytest.mark.parametrize("name", VALID)
def test_generated_java_compiles_and_its_tests_pass(name, year, tmp_path):
    model, cams, frames = _model(name, year)
    java, test = generate(model, cams, frames, f"{name}.zip (fixture)")
    result = java_harness.compile_and_test(java, test, model.config.codegen.java_package, tmp_path, year)
    assert result.returncode == 0, result.stdout + result.stderr


def _non_import_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if not line.startswith("import ")]


CAMERA_POSES = re.compile(
    r"  /\*\*\n   \* The same cameras as poses.*?\n  }\n\n|^    assertPose\(\"\w+ pose\",[^\n]*CameraPoses[^\n]*\n",
    re.S | re.M,
)


@pytest.mark.parametrize("name", VALID)
def test_wpilib_2027_changes_only_imports_and_adds_camera_poses(name):
    """2027 output is the 2026 output (golden-checked above) with WPILib's org.wpilib names in the imports, plus each
    camera as a Pose3d."""
    model, cams, frames = _model(name)
    old = generate(model, cams, frames, f"{name}.zip (fixture)")
    model, cams, frames = _model(name, 2027)
    new = generate(model, cams, frames, f"{name}.zip (fixture)")
    for a, b in zip(old, new, strict=True):
        assert "CameraPoses" not in a
        assert ("CameraPoses" in b) == bool(cams)
        assert _non_import_lines(a) == _non_import_lines(CAMERA_POSES.sub("", b))
        assert "edu.wpi.first" not in b and "import org.wpilib.math.geometry.Pose3d;" in b


def test_every_camera_has_a_pose_in_2027():
    """The generated JUnit test checks each pose against the CAD: the fixed camera once, the moving one in every sample."""
    model, cams, frames = _model("nested_chain", 2027)
    java, test = generate(model, cams, frames, "nested_chain.zip (fixture)")
    assert "public static final Pose3d FRONT_LEFT =" in java
    assert "public static Pose3d turret(double[] signals)" in java
    assert test.count("RobotModel.CameraPoses.FRONT_LEFT)") == 1
    assert test.count("RobotModel.CameraPoses.turret(signals)") == test.count("RobotModel.Cameras.turret(signals)") == 4


def test_signal_ranges_follow_ratio_direction_and_offset():
    model, _, _ = _model("coupled")
    signals = {s.name: s for s in _signals(model, Warnings())}
    # stage1 and carriage both 0..0.7 m in CAD with ratio 0.5, so the elevator signal may go 0..1.4 m
    assert (signals["elevator"].min, signals["elevator"].max) == pytest.approx((0.0, 1.4))
    # wrist -1.5..1.5 rad in CAD, zero_offset 10 degrees
    off = math.radians(10)
    assert (signals["wrist"].min, signals["wrist"].max) == pytest.approx((-1.5 + off, 1.5 + off))
    model, _, _ = _model("nested_chain")
    hood = {s.name: s for s in _signals(model, Warnings())}["hood"]
    assert (hood.min, hood.max) == pytest.approx((-0.8, 0.0))  # direction -1 flips 0..0.8


def test_names():
    assert java_const("front_left") == "FRONT_LEFT"
    assert java_const("FRONT-LEFT cam") == "FRONT_LEFT_CAM"
    assert java_const("2nd") == "N_2ND"
    assert java_method("FRONT_LEFT") == "frontLeft"
    assert java_method("turret") == "turret"


def test_quaternion_is_normalized_with_positive_w():
    for r in Rotation.random(50, random_state=7):
        w, x, y, z = quaternion(r.as_matrix())
        assert w >= 0 and math.isclose(w * w + x * x + y * y + z * z, 1.0, abs_tol=1e-12)
        np.testing.assert_allclose(Rotation.from_quat([x, y, z, w]).as_matrix(), r.as_matrix(), atol=1e-12)


@pytest.mark.parametrize("year", YEARS)
def test_visualizer_and_sweep_templates_compile(year, tmp_path):
    """Compiles only. docs/maintainers/readiness-checks.md section 6 has the check in a running 2027 robot program."""
    from cad2ascope.codegen import robot_code_templates, visualizer_package

    model, cams, frames = _model("coupled", year)
    java, _ = generate(model, cams, frames, "coupled.zip (fixture)")
    pkg = model.config.codegen.java_package
    templates = robot_code_templates(pkg, year)
    result = java_harness.compile_robot_code(java, templates, pkg, visualizer_package(pkg), tmp_path, year)
    assert result.returncode == 0, result.stdout + result.stderr


@_java_skip(2027)
def test_visualizer_compiles_with_wpilib_telemetry_2027(tmp_path):
    """DECISIONS #8: the Telemetry lines the 2027 template suggests in its header comment compile as written."""
    from cad2ascope.codegen import robot_code_templates, visualizer_package

    model, cams, frames = _model("coupled", 2027)
    java, _ = generate(model, cams, frames, "coupled.zip (fixture)")
    pkg = model.config.codegen.java_package
    templates = robot_code_templates(pkg, 2027)
    vis = templates["RobotVisualizer.java"]
    suggested = [line.strip().removeprefix("//").strip() for line in vis.splitlines() if "Telemetry.log(" in line]
    assert len(suggested) == 2
    body = [line for line in vis.splitlines() if "Logger.recordOutput(" not in line or line.lstrip().startswith("//")]
    body = "\n".join(body).replace(
        "import org.littletonrobotics.junction.Logger;",
        "import org.wpilib.math.geometry.Pose3d;\nimport org.wpilib.telemetry.Telemetry;",
    )
    anchor = "measured.clone();\n"
    assert anchor in body
    body = body.replace(anchor, anchor + "".join(f"    {s}\n" for s in suggested), 1)
    templates["RobotVisualizer.java"] = body
    result = java_harness.compile_robot_code(java, templates, pkg, visualizer_package(pkg), tmp_path, 2027)
    assert result.returncode == 0, result.stdout + result.stderr


def test_run_writes_code_and_keeps_hand_owned_files(tmp_path, capsys):
    from cad2ascope.cli import main

    args = [
        "run",
        "-c",
        str(FIXTURES / "coupled" / "advantagescope.yaml"),
        "--zip",
        str(FIXTURES / "coupled.zip"),
        "-o",
        str(tmp_path / "assets"),
        "--repo-root",
        str(tmp_path),
    ]
    assert main(args) == 0
    gen = tmp_path / "src/main/java/frc/robot/generated/RobotModel.java"
    vis = tmp_path / "src/main/java/frc/robot/visualization/RobotVisualizer.java"
    assert gen.is_file() and (tmp_path / "src/test/java/frc/robot/generated/RobotModelTest.java").is_file()
    assert "j_elevator_carriage" in gen.read_text(encoding="utf-8") and "coupled.zip (sha256 " in gen.read_text(
        encoding="utf-8"
    )
    assert "(yours to edit from now on)" in capsys.readouterr().out
    vis.write_text("// edited by the software team", encoding="utf-8", newline="\n")
    assert main(args) == 0
    assert vis.read_text(encoding="utf-8") == "// edited by the software team"


def test_a_config_without_a_year_gets_2027_and_a_warning(tmp_path):
    from cad2ascope.codegen import write

    data = yaml.safe_load((FIXTURES / "prismatic" / "advantagescope.yaml").read_text(encoding="utf-8"))
    code = {k: v for k, v in (data.get("codegen") or {}).items() if k != "wpilib"}
    cfg = parse_config({**data, "codegen": code})
    written = write("java", "test", cfg, tmp_path)
    assert cfg.codegen.wpilib == 2027 and any("WPILib 2027" in w and "wpilib: 2026" in w for w in written.warnings)
    assert "org.wpilib" in next(tmp_path.rglob("SweepRobotModel.java")).read_text(encoding="utf-8")
    for year in (2026, 2027):
        named = parse_config({**data, "codegen": {**code, "wpilib": year}})
        assert not [w for w in write("java", "test", named, tmp_path).warnings if "WPILib year" in w]
    ftc = parse_config({**data, "robot": {**data["robot"], "ftc": True}, "codegen": code})
    assert not [w for w in write("java", "test", ftc, tmp_path).warnings if "WPILib year" in w]


@pytest.mark.parametrize("already_there", [False, True])
def test_files_follow_java_package_unless_the_repo_has_them(already_there, tmp_path):
    from cad2ascope.codegen import output_paths, write
    from cad2ascope.config import CodegenConfig

    codegen = CodegenConfig(java_package="first.robot.generated")
    main_java, test_java = tmp_path / "src/main/java", tmp_path / "src/test/java"
    if already_there:  # written by cad2ascope 0.8.0
        old = CodegenConfig(
            output="src/main/java/frc/robot/generated/RobotModel.java", java_package="frc.robot.generated"
        )
        assert write("old", "old", SimpleNamespace(codegen=old), tmp_path).warnings == []
    written = write("new", "new", SimpleNamespace(codegen=codegen), tmp_path)
    robot = "frc/robot" if already_there else "first/robot"
    assert written.generated == [
        main_java / robot / "generated/RobotModel.java",
        test_java / robot / "generated/RobotModelTest.java",
    ]
    assert len(list(tmp_path.rglob("RobotModel.java"))) == len(list(tmp_path.rglob("RobotVisualizer.java"))) == 1
    if not already_there:
        assert written.warnings == []
        return
    assert len(written.warnings) == 1 and "from frc/robot to first/robot" in written.warnings[0]
    # After the move that the warning describes, the files follow the package.
    for root in (main_java, test_java):
        (root / "first").mkdir()
        (root / "frc/robot").rename(root / "first/robot")
    moved = write("new", "new", SimpleNamespace(codegen=codegen), tmp_path)
    assert moved.warnings == [] and moved.created == []
    assert moved.generated[0] == main_java / "first/robot/generated/RobotModel.java"
    # A path in the config always wins.
    typed = CodegenConfig(java_package="first.robot.generated", output="a/RobotModel.java")
    assert output_paths(typed, tmp_path)[0] == tmp_path / "a/RobotModel.java"
