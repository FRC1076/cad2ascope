# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""FTC robots (docs/design-history/ftc-plan.md items 1 and 2): robot.ftc writes isFTC, and the sweep log and drive use the FTC field."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from cad2ascope import wpilog
from cad2ascope.build import build
from cad2ascope.cli import main
from cad2ascope.codegen import FTC_WARNING, generate
from cad2ascope.config import load_config
from cad2ascope.drive import DRIVE_SPEED, FTC_DRIVE_SPEED, STEP_S, Driver, Inputs
from cad2ascope.sweep import FTC_FIELD_M, Position, field_for, sweep_log
from test_fixtures import FIXTURES

HALF = FTC_FIELD_M / 2
FIXTURE = "prismatic"


def _config(out: Path, ftc: bool | None) -> Path:
    cfg = yaml.safe_load((FIXTURES / FIXTURE / "advantagescope.yaml").read_text(encoding="utf-8"))
    cfg["codegen"] = {**(cfg.get("codegen") or {}), "wpilib": 2026}  # so the FRC robot stands in 2026 coordinates
    if ftc is not None:
        cfg["robot"]["ftc"] = ftc
    path = out / f"config-{ftc}.yaml"
    path.write_text(yaml.safe_dump(cfg), encoding="utf-8", newline="\n")
    return path


def _build(out: Path, ftc: bool | None) -> Path:
    path = _config(out, ftc)
    return build(FIXTURES / f"{FIXTURE}.zip", path, out / f"assets-{ftc}", FIXTURES, sweep_log=None).folder


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("ftc")
    return {ftc: _build(out, ftc) for ftc in (None, True)}


def _read(folder: Path, name: str) -> dict:
    return json.loads((folder / name).read_text(encoding="utf-8"))


def test_ftc_field_size_is_advantagescopes():
    # AdvantageScopeAssets default-assets-v2: every FTC season field is 143.182 in square, centered on the origin
    assert FTC_FIELD_M == pytest.approx(3.6368228)


def test_robot_ftc_writes_isftc_and_the_manifest(built):
    assert _read(built[None], "config.json")["isFTC"] is False
    assert _read(built[None], "manifest.json")["robot"]["ftc"] is False
    assert _read(built[True], "config.json")["isFTC"] is True
    assert _read(built[True], "manifest.json")["robot"]["ftc"] is True


def test_ftc_changes_nothing_else_in_config_json(built):
    frc, ftc = _read(built[None], "config.json"), _read(built[True], "config.json")
    assert {k: v for k, v in ftc.items() if k != "isFTC"} == {k: v for k, v in frc.items() if k != "isFTC"}


def test_the_field_follows_the_manifest(built):
    frc, _ = field_for(_read(built[None], "manifest.json"))
    ftc, notes = field_for(_read(built[True], "manifest.json"))
    assert frc.name == "2026 field" and (frc.x_min, frc.y_min) == (0.0, 0.0)
    assert ftc.name == "FTC field" and ftc.season is None and not notes
    assert (ftc.x_min, ftc.x_max, ftc.y_min, ftc.y_max) == (-HALF, HALF, -HALF, HALF)
    # a season given on the command line does not turn an FTC robot into an FRC one
    assert field_for(_read(built[True], "manifest.json"), 2025)[0].name == "FTC field"


def test_sweep_log_centers_an_ftc_robot_and_warns_off_the_ftc_field(built):
    manifest = _read(built[True], "manifest.json")
    log = sweep_log(manifest)
    assert (log.position.x, log.position.y, log.position.heading) == (0.0, 0.0, 0.0)
    assert log.season is None and not log.warnings and not log.notes
    first = wpilog.unpack_poses(wpilog.read(log.data)[1]["NT:/RobotPose"].records[0][1])[0]
    assert first[:2] == (0.0, 0.0)

    # negative X and Y are on an FTC field, since its origin is the center
    assert not sweep_log(manifest, Position(-1.5, 1.5, 45.0)).warnings
    off = sweep_log(manifest, Position(3.0, 0.0, 0.0))
    assert off.warnings and "off the FTC field" in off.warnings[0] and "X -1.81841 to 1.81841 m" in off.warnings[0]


def test_drive_starts_at_the_ftc_center_and_stops_at_its_edges(built):
    d = Driver(_read(built[True], "manifest.json"))
    assert (d.x, d.y, d.heading) == (0.0, 0.0, 0.0) and not d.warnings
    for _ in range(round(10 / STEP_S)):
        d.step(Inputs(drive_x=1.0, drive_y=-1.0), STEP_S)
    assert (d.x, d.y) == (HALF, -HALF)

    moved = Driver(_read(built[True], "manifest.json"), Position(5.0, -5.0, 0.0))
    assert (moved.x, moved.y) == (HALF, -HALF)
    assert "off the FTC field" in moved.warnings[0]


def test_drive_is_slower_for_an_ftc_robot(built):
    assert (FTC_DRIVE_SPEED, DRIVE_SPEED) == (1.5, 4.0)
    for ftc, speed in ((None, DRIVE_SPEED), (True, FTC_DRIVE_SPEED)):
        d = Driver(_read(built[ftc], "manifest.json"))
        assert d.top_speed == speed and d.status()["drive_speed"] == speed
        x0 = d.x
        for _ in range(round(0.5 / STEP_S)):
            d.step(Inputs(drive_x=1.0), STEP_S)
        assert d.x - x0 == pytest.approx(speed / 2)


def test_codegen_warns_for_an_ftc_robot(tmp_path, capsys):
    zip_path = FIXTURES / f"{FIXTURE}.zip"
    for ftc in (None, True):
        cfg = load_config(_config(tmp_path, ftc))
        result = build(zip_path, _config(tmp_path, ftc), tmp_path / f"a-{ftc}", FIXTURES, sweep_log=None)
        assert cfg.robot.ftc is bool(ftc)
        java, _ = generate(result.model, result.cameras, result.frames, "test")
        assert "class RobotModel" in java  # still written (DECISIONS #21: warn, don't refuse)
        assert (FTC_WARNING in result.model.warnings) is bool(ftc)

    code = main(["codegen", str(zip_path), "--config", str(_config(tmp_path, True)), "--repo-root", str(tmp_path)])
    err = capsys.readouterr().err
    assert code == 0 and "Warning: This robot is marked as an FTC robot" in err
