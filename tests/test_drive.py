# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""`cad2ascope drive` (docs/design-history/drive-plan.md): drive the robot model in AdvantageScope with a gamepad.

The driving logic is tested with made-up input and no window, gamepad or network. The NetworkTables check starts the
real server on a free port and reads it back with a pyntcore client in this process, decoding with robotpy-wpimath's
own Pose3d, so our packing is checked through WPILib's decoder. Those tests, and the window's, skip where the drive
extra isn't installed. No test opens a real window: the window test uses SDL's dummy video driver.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from cad2ascope import wpilog
from cad2ascope.build import build
from cad2ascope.cli import main
from cad2ascope.drive import (
    DRIVE_SPEED,
    SPEED_RANGES,
    STEP_S,
    TURN_SPEED,
    Driver,
    Frame,
    Inputs,
    Recorder,
    deadband,
    install_command,
    run,
)
from cad2ascope.errors import CadError
from cad2ascope.render import component_poses
from cad2ascope.sweep import FIELDS, Position
from test_fixtures import FIXTURES, config_2026

HAS_EXTRA = all(importlib.util.find_spec(m) for m in ("ntcore", "pygame"))
needs_extra = pytest.mark.skipif(not HAS_EXTRA, reason="the drive extra is not installed (uv sync --extra drive)")
LENGTH, WIDTH, _ = FIELDS[2026]


@pytest.fixture(scope="module")
def folders(tmp_path_factory):
    out = tmp_path_factory.mktemp("assets")
    return {
        name: build(FIXTURES / f"{name}.zip", config_2026(name, out), out, FIXTURES, sweep_log=None).folder
        for name in ("coupled", "nested_chain", "prismatic")
    }


def _manifest(folders, name: str) -> dict:
    return json.loads((folders[name] / "manifest.json").read_text(encoding="utf-8"))


def _hold(driver: Driver, inputs: Inputs, seconds: float) -> None:
    for _ in range(round(seconds / STEP_S)):
        driver.step(inputs, STEP_S)


def _matrix(p) -> np.ndarray:
    """A pose as (x, y, z, qw, qx, qy, qz) or a wpimath Pose3d, as a 4x4 matrix."""
    from scipy.spatial.transform import Rotation

    if not isinstance(p, tuple):
        q = p.rotation().getQuaternion()
        p = (p.X(), p.Y(), p.Z(), q.W(), q.X(), q.Y(), q.Z())
    x, y, z, qw, qx, qy, qz = p
    m = np.eye(4)
    m[:3, :3] = Rotation.from_quat([qx, qy, qz, qw]).as_matrix()
    m[:3, 3] = [x, y, z]
    return m


# ------------------------------------------------------------------------------------------------- driving
def test_starts_at_the_field_center_facing_red(folders):
    d = Driver(_manifest(folders, "coupled"))
    assert (d.x, d.y, d.heading) == (LENGTH / 2, WIDTH / 2, 0.0)
    assert d.values == [0.0, math.radians(10)]  # the wrist's zero offset is its export pose


def test_left_stick_drives_field_relative_at_full_speed(folders):
    d = Driver(_manifest(folders, "coupled"), Position(5, 4, 90))  # facing the left side of the field
    _hold(d, Inputs(drive_x=1.0), 1.0)
    assert d.x == pytest.approx(5 + DRIVE_SPEED)  # still downfield, whatever the heading
    assert d.y == pytest.approx(4)
    assert d.heading == pytest.approx(math.pi / 2)
    _hold(d, Inputs(drive_y=1.0), 0.5)
    assert d.y == pytest.approx(4 + DRIVE_SPEED / 2)


def test_diagonal_is_no_faster_than_straight(folders):
    d = Driver(_manifest(folders, "coupled"), Position(5, 4, 0))
    _hold(d, Inputs(drive_x=1.0, drive_y=1.0), 0.5)
    assert math.hypot(d.x - 5, d.y - 4) == pytest.approx(DRIVE_SPEED / 2)


def test_right_stick_turns_at_360_degrees_per_second(folders):
    d = Driver(_manifest(folders, "coupled"))
    _hold(d, Inputs(turn=1.0), 0.2)
    assert d.heading == pytest.approx(TURN_SPEED / 5)
    assert (d.x, d.y) == (LENGTH / 2, WIDTH / 2)


def test_small_stick_values_are_ignored():
    assert deadband(0.05) == deadband(-0.09) == 0.0  # WPILib 2027 ignores a stick's first 10% too
    assert deadband(-1.3) == -1.0
    assert deadband(1.0) == 1.0
    assert 0 < deadband(0.5) < 0.5


def test_speed_range_steps_down_to_an_eighth_and_back(folders):
    d = Driver(_manifest(folders, "coupled"), Position(5, 4, 0))
    d.step(Inputs(faster=True), 0)
    assert d.scale == 1.0  # can't go above 4 m/s
    scales = []
    for _ in range(5):
        d.step(Inputs(slower=True), 0)
        scales.append(d.scale)
    assert scales == [0.5, 0.25, 0.125, 0.125, 0.125]  # can't go below 0.5 m/s
    assert [r[0] for r in SPEED_RANGES] == [1.0, 0.5, 0.25, 0.125]
    _hold(d, Inputs(drive_x=1.0, turn=1.0), 1.0)
    assert d.x == pytest.approx(5 + 0.5)
    assert d.heading == pytest.approx(math.radians(45))
    assert d.status()["drive_speed"] == 0.5 and d.status()["turn_speed_deg"] == pytest.approx(45)
    for expected in (0.25, 0.5, 1.0, 1.0):
        d.step(Inputs(faster=True), 0)
        assert d.scale == expected


def test_robot_stays_on_the_field(folders):
    d = Driver(_manifest(folders, "coupled"))
    _hold(d, Inputs(drive_x=1.0, drive_y=-1.0), 10)
    assert (d.x, d.y) == (LENGTH, 0.0)
    _hold(d, Inputs(drive_x=-1.0, drive_y=1.0), 10)
    assert (d.x, d.y) == (0.0, WIDTH)


def test_start_off_the_field_is_moved_onto_it_with_a_warning(folders):
    d = Driver(_manifest(folders, "coupled"), Position(-3, 20, 0))
    assert (d.x, d.y) == (0.0, WIDTH)
    assert "off the 2026 field" in d.warnings[0]
    with pytest.raises(CadError, match="three numbers"):
        Driver(_manifest(folders, "coupled"), Position(math.nan, 0, 0))


def test_each_signal_stops_at_its_limits_and_crosses_its_range_in_two_seconds(folders):
    d = Driver(_manifest(folders, "coupled"))
    lo, hi = d.signals[0].low, d.signals[0].high
    assert (d.signals[0].name, lo, hi) == ("elevator", 0.0, 1.4)
    _hold(d, Inputs(mechanism=1.0), 1.0)
    assert d.values[0] == pytest.approx((hi - lo) / 2)
    _hold(d, Inputs(mechanism=1.0), 5.0)
    assert d.values[0] == hi
    _hold(d, Inputs(mechanism=-1.0), 5.0)
    assert d.values[0] == lo
    assert d.values[1] == pytest.approx(math.radians(10))  # only the picked mechanism moves


def test_bumpers_and_number_keys_pick_the_mechanism(folders):
    d = Driver(_manifest(folders, "coupled"))
    assert d.status()["mechanism"]["name"] == "elevator"
    d.step(Inputs(next_mechanism=True), 0)
    assert d.status()["mechanism"] == {"number": 2, "count": 2, "name": "wrist", "value": d.values[1], "unit": "rad"}
    d.step(Inputs(next_mechanism=True), 0)
    assert d.selected == 0  # wraps around
    d.step(Inputs(previous_mechanism=True), 0)
    assert d.selected == 1
    d.step(Inputs(select=0), 0)
    assert d.selected == 0
    d.step(Inputs(select=8), 0)  # key 9 on a robot with two mechanisms
    assert d.selected == 0


def test_a_and_b_reset_the_mechanisms_and_the_robot(folders):
    d = Driver(_manifest(folders, "coupled"), Position(3, 2, 30))
    _hold(d, Inputs(drive_x=1.0, turn=1.0, mechanism=1.0), 0.5)
    d.step(Inputs(reset_mechanisms=True), 0)
    assert d.values == [0.0, math.radians(10)]
    assert d.x != 3
    d.step(Inputs(reset_robot=True), 0)
    assert (d.x, d.y, d.heading) == (3, 2, pytest.approx(math.radians(30)))


def test_a_rotating_joint_with_no_limits_turns_freely(folders):
    m = copy.deepcopy(_manifest(folders, "nested_chain"))
    m["components"][0]["limits"] = None  # the turret
    d = Driver(m)
    assert d.signals[0].low is None
    _hold(d, Inputs(mechanism=1.0), 3.0)
    assert d.values[0] == pytest.approx(3 * math.pi)  # one full turn per two seconds, never stopped


def test_a_sliding_joint_with_no_limits_stays_put_with_a_note(folders):
    m = copy.deepcopy(_manifest(folders, "prismatic"))
    m["components"][0]["limits"] = None
    d = Driver(m)
    _hold(d, Inputs(mechanism=1.0), 1.0)
    assert d.values == [0.0]
    assert any("has no limits" in n for n in d.notes)


def test_frame_packs_poses_like_the_sweep_log(folders):
    m = _manifest(folders, "coupled")
    d = Driver(m, Position(2, 3, 90))
    _hold(d, Inputs(mechanism=1.0), 0.3)
    f = d.frame()
    assert f.robot == wpilog.yaw_pose_bytes(2, 3, math.pi / 2)
    assert f.components == b"".join(wpilog.pose3d_bytes(p) for p in component_poses(m, d.values))
    assert f.signals == d.values


# ------------------------------------------------------------------------------------------------- the loop and recording
class FakeFrontend:
    """Plays a list of inputs, one per 20 ms step, then closes like the window."""

    def __init__(self, inputs: list[Inputs]):
        self.inputs = list(inputs)
        self.statuses: list[dict] = []
        self.closed = False

    def frame(self, status):
        self.statuses.append(status)
        return (self.inputs.pop(0), STEP_S) if self.inputs else None

    def close(self):
        self.closed = True


class FakePublisher:
    def __init__(self):
        self.frames: list[Frame] = []
        self.closed = False

    def publish(self, frame):
        self.frames.append(frame)

    def connected(self):
        return False

    def close(self):
        self.closed = True


def test_record_reads_back_with_the_published_poses(folders, tmp_path):
    m = _manifest(folders, "coupled")
    script = (
        [Inputs(drive_x=1.0, turn=0.5, mechanism=1.0)] * 30
        + [Inputs(next_mechanism=True)]
        + [Inputs(mechanism=-1.0)] * 20
    )
    frontend, publisher = FakeFrontend(script), FakePublisher()
    out = tmp_path / "drive.wpilog"
    result = run(Driver(m), frontend, publisher, Recorder(out, m["signals"]))
    assert frontend.closed and publisher.closed
    assert result.steps == len(script) and result.seconds == pytest.approx(len(script) * STEP_S)
    assert frontend.statuses[0]["advantagescope"] is False

    extra, entries = wpilog.read(out.read_bytes())
    assert extra == "cad2ascope drive"
    assert entries["/.schema/struct:Pose3d"].records[0][1] == wpilog.SCHEMAS["Pose3d"].encode()
    robot, comps = entries["NT:/RobotPose"].records, entries["NT:/ComponentPoses"].records
    assert len(robot) == len(publisher.frames) == len(script) + 1  # the start, then one per step
    assert [t for t, _ in robot] == [round(i * STEP_S * 1e6) for i in range(len(script) + 1)]  # from zero
    for frame, (_, r), (_, c) in zip(publisher.frames, robot, comps, strict=True):
        assert r == frame.robot and c == frame.components
    last = publisher.frames[-1]
    assert entries["NT:/Signals/wrist"].records[-1][1] == wpilog.double_bytes(last.signals[1])
    assert last.signals[0] == pytest.approx(30 * STEP_S * 1.4 / 2)  # the elevator rose, then the wrist moved


def test_recording_is_on_disk_while_the_drive_goes(folders, tmp_path):
    m = _manifest(folders, "coupled")
    out = tmp_path / "drive.wpilog"
    rec = Recorder(out, m["signals"])
    rec.write(0, Driver(m).frame())
    _, entries = wpilog.read(out.read_bytes())  # before close: a crash would keep this much
    assert len(entries["NT:/ComponentPoses"].records) == 1
    rec.close()


def test_the_window_closing_mid_error_still_closes_everything(folders, tmp_path):
    class Broken(FakeFrontend):
        def frame(self, status):
            raise RuntimeError("window broke")

    frontend, publisher = Broken([]), FakePublisher()
    rec = Recorder(tmp_path / "d.wpilog", _manifest(folders, "coupled")["signals"])
    with pytest.raises(RuntimeError):
        run(Driver(_manifest(folders, "coupled")), frontend, publisher, rec)
    assert frontend.closed and publisher.closed and rec._file.closed


# ------------------------------------------------------------------------------------------------- without the extra
def test_without_the_extra_drive_prints_the_install_command(folders, monkeypatch, capsys):
    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None if name == "ntcore" else real(name, *a))
    assert main(["drive", str(folders["coupled"])]) == 1
    err = capsys.readouterr().err
    assert "needs the drive extra" in err
    assert install_command() in err
    assert 'uvx --python 3.12 --from "cad2ascope[drive] @ ' in err
    assert "https://github.com/FRC1076/cad2ascope/archive/refs/tags/v" in err


def test_drive_on_a_folder_that_is_not_built(tmp_path, capsys):
    if not HAS_EXTRA:
        pytest.skip("the drive extra is not installed")
    assert main(["drive", str(tmp_path)]) == 1
    assert "manifest.json missing" in capsys.readouterr().err


# ------------------------------------------------------------------------------------------------- NetworkTables
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@needs_extra
def test_networktables_read_back_through_wpilibs_pose3d(folders):
    from cad2ascope.drive_nt import Server  # first: it loads the C++ runtime that the imports below need

    import ntcore  # isort: skip

    geometry = pytest.importorskip("wpimath.geometry", reason="robotpy-wpimath (dev group) decodes the poses")

    m = _manifest(folders, "coupled")
    d = Driver(m, Position(3, 2, 30))
    _hold(d, Inputs(drive_x=0.5, turn=-0.4, mechanism=1.0), 0.4)
    d.step(Inputs(next_mechanism=True), 0)
    _hold(d, Inputs(mechanism=-1.0), 0.3)
    port = _free_port()
    server = Server(m["signals"], port)
    client = ntcore.NetworkTableInstance.create()
    try:
        server.publish(d.frame())
        client.startClient4("cad2ascope-test")
        client.setServer("127.0.0.1", port)
        comps = client.getStructArrayTopic("/ComponentPoses", geometry.Pose3d).subscribe([])
        robot = client.getStructTopic("/RobotPose", geometry.Pose3d).subscribe(geometry.Pose3d())
        wrist = client.getDoubleTopic("/Signals/wrist").subscribe(math.nan)
        for _ in range(200):
            if comps.get() and not math.isnan(wrist.get()):
                break
            time.sleep(0.02)
        assert server.connected()
        assert client.getTopic("/ComponentPoses").getTypeString() == "struct:Pose3d[]"
        expected = component_poses(m, d.values)
        got = comps.get()
        assert len(got) == len(expected) == 3
        for pose, want in zip(got, expected, strict=True):
            np.testing.assert_allclose(_matrix(pose), want, atol=1e-9)
        want = np.eye(4)
        want[:3, :3] = [
            [math.cos(d.heading), -math.sin(d.heading), 0],
            [math.sin(d.heading), math.cos(d.heading), 0],
            [0, 0, 1],
        ]
        want[:3, 3] = [d.x, d.y, 0]
        np.testing.assert_allclose(_matrix(robot.get()), want, atol=1e-9)
        assert wrist.get() == pytest.approx(d.values[1], abs=1e-12)
        assert d.values[1] != math.radians(10)  # it really moved
    finally:
        ntcore.NetworkTableInstance.destroy(client)
        server.close()


@needs_extra
def test_port_in_use_stops_with_a_plain_message():
    from cad2ascope.drive_nt import Server

    with socket.socket() as other:  # a robot simulator, listening on every address
        other.bind(("0.0.0.0", 0))
        other.listen()
        port = other.getsockname()[1]
        with pytest.raises(CadError, match=f"already using port {port}. Close it and run cad2ascope drive again"):
            Server(["arm"], port)


@needs_extra
def test_server_listens_only_on_this_computer():
    from cad2ascope.drive_nt import HOST, Server

    assert HOST == "127.0.0.1"
    port = _free_port()
    server = Server([], port)
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.02)
        else:
            raise AssertionError("the server never started listening")
        assert server._dir.is_dir() and "cad2ascope-drive-" in server._dir.name  # persistence in a temp folder
    finally:
        server.close()
    assert not server._dir.exists()


# ------------------------------------------------------------------------------------------------- the window
@needs_extra
def test_window_reads_the_keyboard_without_a_real_window(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")  # no window appears
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    import pygame

    from cad2ascope.drive_window import Window

    logs: list[str] = []
    w = Window("test robot", None, logs.append)
    try:
        status = {
            "x": 1.0,
            "y": 2.0,
            "heading_deg": 0.0,
            "range": "Full",
            "drive_speed": 4.0,
            "turn_speed_deg": 360.0,
            "mechanism": {"number": 1, "count": 1, "name": "arm", "value": 0.0, "unit": "rad"},
            "advantagescope": False,
        }
        for key in (pygame.K_2, pygame.K_EQUALS, pygame.K_z):
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key))
        inp, dt = w.frame(status)
        assert inp.select == 1 and inp.faster and inp.reset_mechanisms
        assert 0 <= dt <= 0.1
        if w.pad is None and w.joystick is None:
            assert any("No gamepad found" in m for m in logs)
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        assert w.frame(status) is None
    finally:
        w.close()


class Pad:
    """An SDL game controller with its sticks at these values."""

    name = "test pad"

    def __init__(self, axes):
        self.axes = axes

    def attached(self):
        return True

    def get_button(self, button):
        return False

    def get_axis(self, axis):
        return self.axes.get(axis, 0)


class Joystick:
    """A gamepad SDL doesn't know, with its axes at these values."""

    def __init__(self, *axes):
        self.axes = axes

    def get_name(self):
        return "test joystick"

    def get_numaxes(self):
        return len(self.axes)

    def get_axis(self, i):
        return self.axes[i]

    def get_numbuttons(self):
        return 0

    def get_numhats(self):
        return 0


@needs_extra
def test_a_gamepad_that_has_sent_nothing_does_not_drive():
    """Over Bluetooth on Linux, an Xbox controller's sticks read as fully pushed until its first report."""
    import pygame as pg

    from cad2ascope.drive import Inputs
    from cad2ascope.drive_window import Window

    def read(pad=None, joystick=None):
        w, inp = object.__new__(Window), Inputs()
        w.pad, w.joystick, w.held = pad, joystick, set()
        w._gamepad(inp)
        return w.no_input, (inp.drive_x, inp.drive_y, inp.turn)

    lx, ly, rx, ry = (getattr(pg, f"CONTROLLER_AXIS_{a}") for a in ("LEFTX", "LEFTY", "RIGHTX", "RIGHTY"))
    low = -32768
    assert read(Pad({lx: low, ly: low, rx: low, ry: low})) == (True, (0, 0, 0))
    assert read(joystick=Joystick(-1.0, -1.0, -1.0, -1.0)) == (True, (0, 0, 0))

    # Real input still drives, also with one stick at an end, or both held far into the same corner.
    assert read(Pad({})) == (False, (0, 0, 0))
    assert read(Pad({ly: low})) == (False, (1, 0, 0))
    assert read(Pad({lx: low, rx: low})) == (False, (0, 1, 1))
    silent, moves = read(Pad(dict.fromkeys((lx, ly, rx, ry), -29000)))
    assert not silent and min(moves) > 0.8
    assert read(joystick=Joystick(-1.0, -1.0)) == (False, (1, 1, 0))  # a D-pad that reports as two axes


def test_a_crash_inside_a_package_says_where(tmp_path):
    """Such a crash ends Python with no error of its own, so the drive must turn on Python's crash report."""
    built = build(FIXTURES / "coupled.zip", FIXTURES / "coupled" / "advantagescope.yaml", tmp_path, tmp_path)
    fake = tmp_path / "fake"
    fake.mkdir()
    (fake / "pygame.py").write_text("", encoding="utf-8", newline="\n")
    crash = "import faulthandler\n\nfaulthandler._sigsegv()\n"
    (fake / "ntcore.py").write_text(crash, encoding="utf-8", newline="\n")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONFAULTHANDLER"}
    env["PYTHONPATH"] = os.pathsep.join([str(fake), str(Path(__file__).resolve().parents[1] / "src")])
    done = subprocess.run(
        [sys.executable, "-m", "cad2ascope.cli", "drive", str(built.folder)],
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )
    assert done.returncode != 0
    assert "most recent call first" in done.stderr and "ntcore.py" in done.stderr
