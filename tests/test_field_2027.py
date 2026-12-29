# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""WPILib 2027's field coordinates in the sweep log, the drive, the page and the workflow
(docs/design-history/wpilib-2027-plan.md): the origin is the center of the field and +X points to the blue alliance."""

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import pytest
import yaml

from cad2ascope import wpilog
from cad2ascope.build import build
from cad2ascope.check import rewrite_sweep_log, run_check
from cad2ascope.cli import main
from cad2ascope.drive import DRIVE_SPEED, STEP_S, Driver, Inputs
from cad2ascope.sweep import BLUE_CORNER_NOTE, CENTERED_NOTE, FIELDS, Position, field_for, read_manifest, sweep_log
from test_fixtures import FIXTURES

FIXTURE = "coupled"
LENGTH, WIDTH = FIELDS[2026][:2]


def _config(year: int | None, **robot) -> str:
    data = yaml.safe_load((FIXTURES / FIXTURE / "advantagescope.yaml").read_text(encoding="utf-8"))
    data["robot"].update(robot)
    if year is not None:
        data["codegen"] = {**(data.get("codegen") or {}), "wpilib": year}
    return yaml.safe_dump(data, sort_keys=False)


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> dict[int | None, dict]:
    out = {}
    for year in (None, 2026, 2027):
        tmp = tmp_path_factory.mktemp(f"wpilib-{year}")
        cfg = tmp / "advantagescope.yaml"
        cfg.write_text(_config(year), encoding="utf-8", newline="\n")
        out[year] = read_manifest(build(FIXTURES / f"{FIXTURE}.zip", cfg, tmp / "out", FIXTURES, sweep_log=None).folder)
    return out


def _to_2027(x: float, y: float, heading: float) -> tuple[float, float, float]:
    """WPILib's rule for moving a pose to the new system: fields/README.md at allwpilib tag v2027.1-1.0-beta."""
    return LENGTH / 2 - x, WIDTH / 2 - y, heading + math.pi


def _same_spot(got, want) -> None:
    assert got[:2] == pytest.approx(want[:2], abs=1e-8)
    assert math.remainder(got[2] - want[2], 2 * math.pi) == pytest.approx(0, abs=1e-8)


def _robot_poses(log) -> list[tuple[float, float, float]]:
    poses = [wpilog.unpack_poses(p)[0] for _, p in wpilog.read(log.data)[1]["NT:/RobotPose"].records]
    return [(x, y, 2 * math.atan2(qz, qw)) for x, y, _, qw, _, _, qz in poses]


def test_sweep_log_stands_at_midfield_facing_red(built):
    log = sweep_log(built[2027])
    assert log.position == Position(0.0, 0.0, 180.0)
    assert log.season == 2027 and not log.warnings and log.notes[0] == CENTERED_NOTE
    assert "center of the field" in log.position_help and "180 faces the red alliance" in log.position_help


def test_sweep_log_is_the_2026_one_moved_by_wpilibs_rule(built):
    old, new = sweep_log(built[2026]), sweep_log(built[2027])
    old_poses, new_poses = _robot_poses(old), _robot_poses(new)
    assert len(old_poses) == len(new_poses) > 500
    for a, b in zip(old_poses, new_poses, strict=True):
        _same_spot(b, _to_2027(*a))
    # Only the robot's place on the field changes: every mechanism moves exactly as before.
    before, after = wpilog.read(old.data)[1], wpilog.read(new.data)[1]
    assert before.keys() == after.keys()
    for name in before.keys() - {"NT:/RobotPose"}:
        assert before[name].records == after[name].records, name


def test_drive_is_the_same_for_the_driver(built):
    """The stick still means toward the red alliance and to the left as seen from the blue driver station."""
    old, new = Driver(built[2026]), Driver(built[2027])
    _same_spot((new.x, new.y, new.heading), _to_2027(old.x, old.y, old.heading))
    for inputs in (Inputs(drive_x=1.0), Inputs(drive_y=1.0, turn=0.5), Inputs(drive_x=-0.6, drive_y=-0.4, turn=-1.0)):
        for _ in range(round(0.4 / STEP_S)):
            old.step(inputs, STEP_S)
            new.step(inputs, STEP_S)
        _same_spot((new.x, new.y, new.heading), _to_2027(old.x, old.y, old.heading))


def test_stick_up_drives_toward_red_which_is_minus_x(built):
    d = Driver(built[2027])
    for _ in range(round(1.0 / STEP_S)):
        d.step(Inputs(drive_x=1.0), STEP_S)
    assert (d.x, d.y) == pytest.approx((-DRIVE_SPEED, 0.0))


def test_the_field_edges_are_centered(built):
    d = Driver(built[2027])
    for _ in range(round(10 / STEP_S)):
        d.step(Inputs(drive_x=1.0, drive_y=1.0), STEP_S)
    assert (d.x, d.y) == (-LENGTH / 2, -WIDTH / 2)  # the red wall, on the blue driver's left
    assert not sweep_log(built[2027], Position(-8.0, 4.0, 0.0)).warnings
    off = sweep_log(built[2027], Position(12.0, 4.0, 0.0))
    assert "off the 2027 field (X -8.2705 to 8.2705 m" in off.warnings[0]


def test_a_config_without_a_season_is_a_2027_robot(built):
    assert built[None]["wpilib"] == 2027
    assert sweep_log(built[None]).data == sweep_log(built[2027]).data


def test_2026_robots_and_older_builds_keep_the_blue_corner(built):
    old = {k: v for k, v in built[2026].items() if k != "wpilib"}  # a build from before the manifest had the year
    for manifest in (built[2026], old):
        fld, notes = field_for(manifest)
        assert (fld.name, fld.x_min, fld.y_min, notes) == ("2026 field", 0.0, 0.0, [BLUE_CORNER_NOTE])
        assert fld.center == Position(LENGTH / 2, WIDTH / 2, 0.0) and "blue corner" in fld.help()
        assert sweep_log(manifest).data == sweep_log(built[2026]).data


def test_an_ftc_robot_stays_on_the_ftc_field(built):
    manifest = dict(built[2027], robot={**built[2027]["robot"], "ftc": True})
    fld, notes = field_for(manifest)
    assert fld.name == "FTC field" and not notes and fld.center == Position(0.0, 0.0, 0.0)


@pytest.mark.parametrize(
    ("year", "x", "words"), [(2026, LENGTH / 2, "blue corner"), (2027, 0.0, "center of the field")]
)
def test_the_page_gets_the_position_and_how_to_read_it(year, x, words, tmp_path):
    result = run_check(FIXTURES / f"{FIXTURE}.zip", tmp_path / "out", "text", _config(year))
    assert result.position["x"] == pytest.approx(x) and words in result.position_help
    assert (CENTERED_NOTE in result.notes) is (year == 2027)
    assert (BLUE_CORNER_NOTE in result.notes) is (year == 2026)
    moved = rewrite_sweep_log(result.robot_folder, tmp_path / "out", -1, 2, 90)
    assert moved["position"] == {"x": -1.0, "y": 2.0, "heading": 90.0}
    assert bool(moved["warnings"]) is (year == 2026)  # X -1 is off the field only when X starts at the blue wall


@pytest.mark.parametrize(("season", "year", "x"), [(None, 2027, 0.0), (2026, 2026, LENGTH / 2), (2027, 2027, 0.0)])
def test_a_new_robot_stands_at_the_center_of_its_seasons_field(season, year, x, tmp_path):
    """The page asks for the season. The config it makes says it, so the robot repo gets the same one."""
    result = run_check(FIXTURES / f"{FIXTURE}.zip", tmp_path / "out", "starter", wpilib=season)
    assert read_manifest(result.robot_folder)["wpilib"] == year
    config = yaml.safe_load((tmp_path / "out" / result.config_file).read_text(encoding="utf-8"))
    assert config["codegen"]["wpilib"] == year
    assert result.position["x"] == pytest.approx(x)


@pytest.mark.parametrize(("year", "used"), [(None, 2027), (2026, 2026), (2027, 2027)])
def test_an_uploaded_config_keeps_its_own_season(year, used, tmp_path):
    """The page sends its Season box with every build, but only a new robot uses it. The page's sample robot is
    this fixture with its own config, which names no season, so it is a 2027 robot."""
    other = 2026 if used == 2027 else 2027
    result = run_check(FIXTURES / f"{FIXTURE}.zip", tmp_path / "out", "text", _config(year), wpilib=other)
    assert read_manifest(result.robot_folder)["wpilib"] == used
    # The note, the position boxes and the sweep log agree about where the robot stands.
    note = CENTERED_NOTE if used == 2027 else BLUE_CORNER_NOTE
    assert [n for n in result.notes if n in (CENTERED_NOTE, BLUE_CORNER_NOTE)] == [note]
    poses = wpilog.read((tmp_path / "out" / result.sweep_log).read_bytes())[1]["NT:/RobotPose"].records
    x, y = wpilog.unpack_poses(poses[0][1])[0][:2]
    assert (x, y) == pytest.approx((0, 0) if used == 2027 else (LENGTH / 2, WIDTH / 2))
    assert (x, y) == pytest.approx((result.position["x"], result.position["y"]))


@pytest.mark.parametrize(("year", "java"), [(None, "25"), (2026, "17"), (2027, "25")])
def test_the_workflow_learns_which_java_the_robot_needs(year, java, tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "cad" / "drops").mkdir(parents=True)
    (repo / "cad" / "advantagescope.yaml").write_text(_config(year), encoding="utf-8", newline="\n")
    shutil.copy(FIXTURES / f"{FIXTURE}.zip", repo / "cad" / "drops")
    out = tmp_path / "github-output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    assert main(["ci", "--repo-root", str(repo), "--no-render"]) == 0
    assert f"java={java}\n" in out.read_text(encoding="utf-8")


def test_the_workflow_sets_up_java_from_that_output():
    root = Path(__file__).resolve().parent.parent / "templates" / "robot-repo"
    wf = yaml.safe_load((root / ".github" / "workflows" / "update-robot-model.yml").read_text(encoding="utf-8"))
    steps = wf["jobs"]["update"]["steps"]
    names = [s.get("id") or s.get("uses", "").split("@")[0] for s in steps]
    assert names.index("ci") < names.index("actions/setup-java") < names.index("gradle")
    (java,) = [s for s in steps if s.get("uses", "").startswith("actions/setup-java@")]
    # "|| '25'": a release from before this output leaves it empty
    assert java["with"]["java-version"] == "${{ steps.ci.outputs.java || '25' }}"


def test_the_command_says_which_position_it_used(tmp_path, capsys):
    cfg = tmp_path / "advantagescope.yaml"
    cfg.write_text(_config(2027), encoding="utf-8", newline="\n")
    assert main(["build", str(FIXTURES / f"{FIXTURE}.zip"), "-c", str(cfg), "--repo-root", str(FIXTURES)]) == 0
    said = capsys.readouterr()
    assert "Center/Red" in said.out + said.err
    folder = next(Path("assets/advantagescope").iterdir())
    assert json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["wpilib"] == 2027
    assert main(["sweep-log", str(folder), "-o", str(tmp_path / "again.wpilog")]) == 0
    assert "X 0 m, Y 0 m, heading 180" in capsys.readouterr().out
    assert (tmp_path / "again.wpilog").read_bytes() == Path("cad/previews/sweep.wpilog").read_bytes()
