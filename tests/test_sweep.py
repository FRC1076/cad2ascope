# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The sweep log (docs/design-history/sweep-log-plan.md): a .wpilog in which every mechanism moves through its range.

The main check reads the file back with WPILib's own DataLogReader and Pose3d.struct (tests/java/SweepLogDump.java)
and compares every pose to the Python kinematics (render.component_poses), so the file is tested against WPILib's
code rather than our reading of the spec. The rest uses the small Python reader in cad2ascope.wpilog.
"""

from __future__ import annotations

import math
import os
import struct
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import java_harness
from cad2ascope import wpilog
from cad2ascope.build import build
from cad2ascope.cli import SWEEP_DEFAULT, main
from cad2ascope.codegen import quaternion
from cad2ascope.errors import CadError
from cad2ascope.render import component_poses, signal_ranges
from cad2ascope.sweep import (
    DEFAULT_SWEEP_LOG,
    FIELDS,
    HOLD_US,
    SPIN_US,
    STEP_US,
    Position,
    read_manifest,
    sweep_log,
    timeline,
)
from test_fixtures import FIXTURES, VALID

GOLDEN = Path(__file__).resolve().parent / "golden"
GOLDEN_FIXTURE = "single_revolute"


def _built(name: str, out: Path) -> Path:
    return build(
        FIXTURES / f"{name}.zip", FIXTURES / name / "advantagescope.yaml", out, FIXTURES, sweep_log=None
    ).folder


@pytest.fixture(scope="module")
def folders(tmp_path_factory):
    out = tmp_path_factory.mktemp("assets")
    return {name: _built(name, out) for name in VALID}


def _matrix(p: tuple[float, ...]) -> np.ndarray:
    x, y, z, qw, qx, qy, qz = p
    m = np.eye(4)
    m[:3, :3] = Rotation.from_quat([qx, qy, qz, qw]).as_matrix()
    m[:3, 3] = [x, y, z]
    return m


def _seven(pose: np.ndarray) -> list[float]:
    """x, y, z, qw, qx, qy, qz of a 4x4 pose, with qw >= 0 as WPILib's Pose3d.struct holds it after our packing."""
    return [*pose[:3, 3], *quaternion(pose[:3, :3])]


def _yaw(yaw: float) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3] = Rotation.from_euler("z", yaw).as_matrix()
    return m


def _entries(data: bytes) -> dict[str, wpilog.Entry]:
    return wpilog.read(data)[1]


# ------------------------------------------------------------------------------------------------- format
def test_header_matches_the_spec_example():
    # datalog.adoc: "The entire header for a version 1.0 file with no extra header string will be
    # 57 50 49 4c 4f 47 00 01 00 00 00 00".
    assert wpilog.Writer().to_bytes() == bytes.fromhex("5750494c4f47000100000000")


def test_records_use_fixed_field_widths():
    w = wpilog.Writer()
    entry = w.start("x", "double")
    w.append(entry, 1_000_000, wpilog.double_bytes(3.0))
    data = w.to_bytes()[12:]
    start_len = 1 + 4 + 4 + 8 + 1 + 4 + (4 + 1) + (4 + 6) + 4
    rec = data[start_len:]
    assert rec[0] == 0x7F  # 4-byte entry ID, 4-byte size, 8-byte timestamp
    assert rec[1:5] == (1).to_bytes(4, "little") and rec[5:9] == (8).to_bytes(4, "little")
    assert rec[9:17] == (1_000_000).to_bytes(8, "little")
    _, entries = wpilog.read(w.to_bytes())
    assert entries["x"].type == "double" and entries["x"].records == [(1_000_000, wpilog.double_bytes(3.0))]


def test_pose_packing_rounds_and_keeps_w_positive():
    m = np.eye(4)
    m[:3, :3] = Rotation.from_euler("z", 270, degrees=True).as_matrix()
    m[:3, 3] = [1.0000000000004, -2e-12, 3]
    x, y, z, qw, qx, qy, qz = wpilog.unpack_poses(wpilog.pose3d_bytes(m))[0]
    assert (x, y, z) == (1.0, 0.0, 3.0) and math.copysign(1, y) == 1  # no -0.0
    assert qw >= 0 and (qw, qz) == pytest.approx((math.cos(math.radians(45)), -math.sin(math.radians(45))))


# ------------------------------------------------------------------------------------------------- content
@pytest.mark.parametrize("name", VALID)
def test_component_poses_follow_the_python_kinematics(name, folders):
    manifest = read_manifest(folders[name])
    log = sweep_log(manifest)
    entries = _entries(log.data)
    steps = timeline(manifest)
    assert [t for t, _ in entries["NT:/ComponentPoses"].records] == [t for t, _, _ in steps]
    for (_t, payload), (_, _, values) in zip(entries["NT:/ComponentPoses"].records, steps, strict=True):
        got = wpilog.unpack_poses(payload)
        want = component_poses(manifest, values)
        assert len(got) == len(want) == len(manifest["components"])
        for g, w in zip(got, want, strict=True):
            np.testing.assert_allclose(_matrix(g), w, atol=1e-8)
    for i, name_ in enumerate(manifest["signals"]):
        recs = entries[f"NT:/Signals/{name_}"].records
        assert [struct.unpack("<d", p)[0] for _, p in recs] == pytest.approx([v[i] for _, _, v in steps])


@pytest.mark.parametrize("name", VALID)
def test_each_signal_reaches_its_limits(name, folders):
    manifest = read_manifest(folders[name])
    entries = _entries(sweep_log(manifest).data)
    for sig, (lo, hi) in signal_ranges(manifest).items():
        values = [struct.unpack("<d", p)[0] for _, p in entries[f"NT:/Signals/{sig}"].records]
        assert min(values) == pytest.approx(lo, abs=1e-9) and max(values) == pytest.approx(hi, abs=1e-9)


def test_timing_matches_the_plan(folders):
    manifest = read_manifest(folders["coupled"])  # two signals
    log = sweep_log(manifest)
    assert log.duration_s == 1 + 8 + 4 + 4 + 1
    steps = timeline(manifest)
    assert all(b[0] - a[0] == STEP_US for a, b in zip(steps, steps[1:], strict=False))
    assert log.records == 4 + len(steps) * (2 + len(manifest["signals"]))


@pytest.mark.parametrize("name", VALID)
def test_signals_never_move_at_the_same_time(name, folders):
    values = [v for _, _, v in timeline(read_manifest(folders[name]))]
    for a, b in zip(values, values[1:], strict=False):
        assert sum(x != y for x, y in zip(a, b, strict=True)) <= 1


def test_spin_turns_once_counterclockwise_and_nothing_else_moves(folders):
    manifest = read_manifest(folders["nested_chain"])
    entries = _entries(sweep_log(manifest).data)
    robot = [(t, wpilog.unpack_poses(p)[0]) for t, p in entries["NT:/RobotPose"].records]
    comps = dict(entries["NT:/ComponentPoses"].records)
    export = b"".join(
        wpilog.pose3d_bytes(p)
        for p in component_poses(manifest, [0.0] * len(manifest["signals"]), use_zero_offset=False)
    )
    yaws = []
    for t, (x, y, z, qw, qx, qy, qz) in robot:
        assert (x, y, z) == pytest.approx((FIELDS[2026][0] / 2, FIELDS[2026][1] / 2, 0.0), abs=1e-9)
        assert qx == qy == 0.0
        yaw = 2 * math.atan2(qz, qw)
        if t <= HOLD_US + SPIN_US:
            assert comps[t] == export, t  # mechanisms hold the export pose through the spin
            if t >= HOLD_US:
                yaws.append(yaw)
        else:
            assert yaw == 0.0
    unwrapped = np.unwrap(yaws)
    assert unwrapped[0] == 0.0 and unwrapped[-1] == pytest.approx(2 * math.pi)
    assert np.all(np.diff(unwrapped) > 0)
    assert robot[0][1] == robot[-1][1]


def test_default_position_is_the_field_center_and_can_be_moved(folders):
    manifest = read_manifest(folders["prismatic"])
    log = sweep_log(manifest)
    assert manifest["wpilib"] == 2026 and log.season == 2026 and not log.warnings
    first = wpilog.unpack_poses(_entries(log.data)["NT:/RobotPose"].records[0][1])[0]
    assert first[:2] == pytest.approx((8.2705, 4.0345), abs=1e-9)

    moved = sweep_log(manifest, Position(2.0, 3.0, 90.0))
    x, y, _, qw, _, _, qz = wpilog.unpack_poses(_entries(moved.data)["NT:/RobotPose"].records[0][1])[0]
    assert (x, y) == (2.0, 3.0) and 2 * math.degrees(math.atan2(qz, qw)) == pytest.approx(90)
    assert not moved.warnings

    off = sweep_log(manifest, Position(-1.0, 3.0, 0.0))
    assert off.warnings and "off the 2026 field" in off.warnings[0]
    with pytest.raises(CadError, match="three numbers"):
        sweep_log(manifest, Position(math.nan, 0, 0))


def test_unknown_season_uses_the_newest_fields_size(folders):
    manifest = dict(read_manifest(folders["prismatic"]), wpilib=2027)
    log = sweep_log(manifest)
    assert log.season == 2027 and any("size of the WPILib 2027 field" in n for n in log.notes)
    assert sweep_log(dict(manifest, wpilib=2025)).position.x == FIELDS[2025][0] / 2


def test_robot_with_no_moving_parts_still_spins(folders):
    manifest = dict(read_manifest(folders["prismatic"]), components=[], signals=[])
    log = sweep_log(manifest)
    entries = _entries(log.data)
    assert log.duration_s == 10
    assert all(p == b"" for _, p in entries["NT:/ComponentPoses"].records)
    assert not [k for k in entries if k.startswith("NT:/Signals/")]
    mid = wpilog.unpack_poses(dict(entries["NT:/RobotPose"].records)[HOLD_US + SPIN_US // 2])[0]
    assert mid[3] == pytest.approx(0.0, abs=1e-9)  # half way through the spin it faces the other way


def test_joints_without_limits(folders):
    manifest = read_manifest(folders["single_revolute"])
    (comp,) = manifest["components"]
    turning = dict(manifest, components=[dict(comp, type="continuous", limits=None)])
    values = [v[0] for _, _, v in timeline(turning)]
    # one full turn, less the last 20 ms step, which the next phase starts in place of
    assert max(values) - min(values) == pytest.approx(2 * math.pi / abs(comp["ratio"]), rel=1e-3)
    sliding = dict(manifest, components=[dict(comp, type="prismatic", limits=None)])
    notes: list[str] = []
    values = [v[0] for _, _, v in timeline(sliding, notes)]
    assert len(set(values)) == 1 and "has no limits" in notes[0] and comp["joint"] in notes[0]


# ------------------------------------------------------------------------------------------------- repeatable
def test_same_folder_gives_same_bytes_and_matches_golden(folders, tmp_path):
    manifest = read_manifest(folders[GOLDEN_FIXTURE])
    data = sweep_log(manifest).data
    again = read_manifest(_built(GOLDEN_FIXTURE, tmp_path))
    assert sweep_log(again).data == data
    golden = GOLDEN / GOLDEN_FIXTURE / "sweep.wpilog"
    if os.environ.get("CAD2ASCOPE_UPDATE_GOLDEN"):
        golden.write_bytes(data)
    assert golden.is_file(), "run with CAD2ASCOPE_UPDATE_GOLDEN=1 and review the change"
    assert data == golden.read_bytes()


# ------------------------------------------------------------------------------------------------- commands
def test_build_writes_the_same_log_as_sweep_log(tmp_path, capsys):
    cfg = FIXTURES / "coupled" / "advantagescope.yaml"
    assert DEFAULT_SWEEP_LOG == SWEEP_DEFAULT
    assert main(["build", str(FIXTURES / "coupled.zip"), "-c", str(cfg), "--repo-root", str(FIXTURES)]) == 0
    out = capsys.readouterr().out
    assert f"Sweep log: {Path('cad/previews/sweep.wpilog')}." in out  # the console shows the platform's own separators
    built = Path("cad/previews/sweep.wpilog").read_bytes()
    folder = next(Path("assets/advantagescope").iterdir())
    assert main(["sweep-log", str(folder), "-o", str(tmp_path / "again.wpilog")]) == 0
    assert (tmp_path / "again.wpilog").read_bytes() == built
    assert main(["sweep-log", str(folder), "-o", str(tmp_path / "moved.wpilog"), "--position", "1", "2", "180"]) == 0
    assert (tmp_path / "moved.wpilog").read_bytes() != built
    assert "X 1 m, Y 2 m, heading 180" in capsys.readouterr().out
    assert main(["sweep-log", str(folder), "-o", str(tmp_path / "off.wpilog"), "--position", "30", "2", "0"]) == 0
    assert "Warning: The sweep log puts the robot at X 30 m" in capsys.readouterr().err


def test_failed_build_keeps_the_earlier_log(tmp_path):
    log = tmp_path / "sweep.wpilog"
    log.write_bytes(b"earlier")
    with pytest.raises(CadError):
        build(
            FIXTURES / "missing_origin.zip",
            FIXTURES / "missing_origin" / "advantagescope.yaml",
            tmp_path / "out",
            tmp_path,
            sweep_log=log,
        )
    assert log.read_bytes() == b"earlier"


def test_sweep_log_needs_a_built_folder(tmp_path, capsys):
    assert main(["sweep-log", str(tmp_path)]) == 1
    assert "does not look like a cad2ascope build" in capsys.readouterr().err


# ------------------------------------------------------------------------------------------------- WPILib reads it
def _java_skip(year: int):
    return pytest.mark.skipif(
        not java_harness.available(year) and not java_harness.required(year),
        reason=f"no WPILib {year} Maven folder or JDK found (see tests/java_harness.py)",
    )


YEARS = [pytest.param(y, marks=_java_skip(y), id=f"wpilib{y}") for y in java_harness.YEARS]


def _read_with_wpilib(log: Path, workdir: Path, year: int) -> list[list[str]]:
    result = java_harness.run_sweep_log_dump(log, workdir, year)
    assert result.returncode == 0, result.stdout + result.stderr
    return [line.split("\t") for line in result.stdout.splitlines()]


@pytest.mark.parametrize("year", YEARS)
@pytest.mark.parametrize("name", ["nested_chain", "coupled"])
def test_wpilib_reads_the_log(name, year, folders, tmp_path):
    manifest = read_manifest(folders[name])
    log = sweep_log(manifest)
    path = tmp_path / "sweep.wpilog"
    path.write_bytes(log.data)
    lines = _read_with_wpilib(path, tmp_path / "java", year)

    assert lines[0] == ["header", str(wpilog.VERSION), "cad2ascope sweep log"]
    # Our schema text is exactly what WPILib's own structs say, for Pose3d and everything inside it.
    theirs = {row[1]: row[2] for row in lines if row[0] == "wpilib-schema"}
    ours = {row[1].removeprefix("/.schema/struct:"): row[3] for row in lines if row[0] == "schema"}
    assert theirs == ours == wpilog.SCHEMAS
    starts = {row[2]: row[3] for row in lines if row[0] == "start"}
    assert starts == {
        **{f"/.schema/struct:{n}": "structschema" for n in wpilog.SCHEMAS},
        "NT:/RobotPose": "struct:Pose3d",
        "NT:/ComponentPoses": "struct:Pose3d[]",
        **{f"NT:/Signals/{s}": "double" for s in manifest["signals"]},
    }

    steps = timeline(manifest)
    poses = [row for row in lines if row[0] == "poses"]
    robots = [row for row in lines if row[0] == "pose"]
    assert len(poses) == len(robots) == len(steps)
    center = (FIELDS[2026][0] / 2, FIELDS[2026][1] / 2, 0.0)
    # The file stores microseconds in every year (datalog.adoc). WPILib 2027's Java DataLogReader multiplies each
    # timestamp by 1000 and returns nanoseconds from getTimestamp() (DataLogReader.java and DataLogRecord.java at
    # allwpilib v2027.0.0-alpha-8); 2026's returns microseconds.
    per_microsecond = 1000 if year >= 2027 else 1
    for row, robot, (t, yaw, values) in zip(poses, robots, steps, strict=True):
        assert int(row[2]) == int(robot[2]) == t * per_microsecond
        want = component_poses(manifest, values)
        assert int(row[3]) == len(want)
        nums = [float(v) for v in row[4:]]
        for i, w in enumerate(want):
            np.testing.assert_allclose(nums[7 * i : 7 * i + 7], _seven(w), rtol=0, atol=1e-9)
        r = [float(v) for v in robot[3:]]
        assert tuple(r[:3]) == pytest.approx(center, abs=1e-9)
        np.testing.assert_allclose(r[3:], _seven(_yaw(yaw))[3:], rtol=0, atol=1e-9)


def test_log_names_are_the_live_keys():
    """AdvantageScope keys a live NetworkTables topic as "NT:" + its name (NT4Source.getKeyFromTopic) and a log entry
    as its own name, so the sweep log names its entries "NT:" + the drive's topics. One 3D Field setup then works for
    the sweep log, a --record file and a live drive."""
    assert wpilog.log_name(wpilog.ROBOT_TOPIC) == "NT:/RobotPose"
    assert wpilog.log_name(wpilog.COMPONENTS_TOPIC) == "NT:/ComponentPoses"
    assert wpilog.log_name(wpilog.signal_topic("elevator")) == "NT:/Signals/elevator"
