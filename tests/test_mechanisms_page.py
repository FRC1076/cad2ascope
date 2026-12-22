# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The page's list of mechanisms (app_static/mechanisms.js), clicked in Node, and the config made from its choices."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
import yaml

from cad2ascope import web
from cad2ascope.export import load_export
from cad2ascope.inspect_cmd import init_text
from test_fixtures import FIXTURES

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "src" / "cad2ascope" / "app_static" / "mechanisms.js"
COUPLED = FIXTURES / "coupled.zip"
YES, NO = "join j_lift_stage1", "split j_lift_stage1"

if not shutil.which("node") and not os.environ.get("CI"):
    pytest.skip("needs Node", allow_module_level=True)


def use(*steps, **options) -> list[dict]:
    data = {"script": str(SCRIPT), "options": {"ratios": True, **options}, "steps": steps}
    r = subprocess.run(
        ["node", str(ROOT / "tests" / "mechanisms_runner.mjs")],
        input=json.dumps(data),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def found(zip_path: Path) -> dict:
    return json.loads(web.mechanisms(str(zip_path)))


def config(zip_path: Path, links: dict) -> dict:
    with load_export(zip_path) as export:
        return yaml.safe_load(init_text(export.robot, links=links))


@pytest.fixture
def lift(tmp_path) -> Path:
    """A lift with three stages, the last pointing down in Onshape, an arm on it, and two rollers with a relation."""

    def joint(name, kind, parent, child, axis="0 0 1", extra=""):
        limit = {"prismatic": (0, 0.5), "down": (-0.5, 0), "revolute": (0, 1)}.get(kind)
        kind = "prismatic" if kind == "down" else kind
        limits = f'<limit lower="{limit[0]}" upper="{limit[1]}" effort="1" velocity="1"/>' if limit else ""
        return (
            f'<link name="{child}"/><joint name="{name}" type="{kind}"><parent link="{parent}"/><child link="{child}"/>'
            f'<axis xyz="{axis}"/>{limits}{extra}</joint>'
        )

    urdf = '<robot name="lift"><link name="root"/>' + "".join(
        [
            joint("j_lift_stage1", "prismatic", "root", "s1"),
            joint("j_lift_stage2", "prismatic", "s1", "s2"),
            joint("j_lift_carriage", "down", "s2", "s3", "0 0 -1"),
            joint("j_reach", "prismatic", "s3", "reach", "1 0 0"),  # rides on the lift, but does not go up
            joint("j_roller", "continuous", "root", "r1"),
            joint("j_roller_top", "continuous", "root", "r2", extra='<mimic joint="j_roller" multiplier="-2"/>'),
            joint("j_roller_up", "continuous", "root", "r3", extra='<mimic joint="j_roller_top" multiplier="3"/>'),
        ]
    )
    path = tmp_path / "lift.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("lift/urdf/lift.urdf", urdf + "</robot>")
    return path


def test_stages_are_found_by_how_they_ride(lift):
    assert found(lift)["stages"] == [
        {
            "name": "j_lift",
            "joints": ["j_lift_stage1", "j_lift_stage2", "j_lift_carriage"],
            "opposite": ["j_lift_carriage"],
        }
    ]


def test_stages_split_the_whole_distance(lift):
    before, after = use({"show": found(lift)}, {"click": YES})
    assert "Does one motor move all 3 stages at the same time?" in before["text"]
    assert "Slides 0 to 1.5 m in all" in after["text"] and "j_lift_stage2 moves 0.333 m" in after["text"]
    made = config(lift, after["links"])
    assert made["signals"]["lift"] == {"units": "m"}  # the whole lift, not lift_stage1
    third = pytest.approx(1 / 3, abs=1e-11)
    assert made["joints"]["j_lift_stage1"] == made["joints"]["j_lift_stage2"] == {"signal": "lift", "ratio": third}
    # Its direction points down in Onshape, so it must be turned around to go up with the others.
    assert made["joints"]["j_lift_carriage"] == {"signal": "lift", "ratio": third, "direction": -1}
    assert made["joints"]["j_reach"] == {"signal": "reach"}


def test_stages_that_move_different_distances(lift):
    seen = use({"show": found(lift)}, {"click": YES}, {"type": ["times j_lift_stage2", "2"]})
    joints = config(lift, seen[-1]["links"])["joints"]
    assert [joints[j]["ratio"] for j in ("j_lift_stage1", "j_lift_stage2", "j_lift_carriage")] == [0.25, 0.5, 0.25]
    assert "j_lift_stage2 moves 0.5 m" in seen[-1]["text"]
    assert "Slides 0 to 1 m in all" in seen[-1]["text"]  # stage 2 reaches its limit first


def test_no_undoes_yes(lift):
    before, _, after = use({"show": found(lift)}, {"click": YES}, {"click": NO})
    assert after["links"] == before["links"]


def test_nothing_changes_without_an_answer(lift):
    """Stages with an Onshape relation keep the config they always had until the question is answered."""
    for zip_path in (COUPLED, FIXTURES / "nested_chain.zip"):
        (seen,) = use({"show": found(zip_path)})
        assert config(zip_path, seen["links"]) == config(zip_path, {})
    (seen,) = use({"show": found(lift)})
    # Here the page writes the relation of -2 as Reverse and 2, which moves the same.
    joints = config(lift, seen["links"])["joints"]
    assert joints["j_roller_top"] == {"signal": "roller", "ratio": 2, "direction": -1}
    assert config(lift, {})["joints"]["j_roller_top"] == {"signal": "roller", "ratio": -2}


def test_stages_with_a_relation(work_dir):
    seen = use({"show": found(COUPLED)}, {"click": "join j_elevator_stage1"})
    links = json.dumps(seen[-1]["links"])
    job = json.loads(web.check(str(COUPLED), "starter", links=links))
    assert "error" not in job, job
    joints = yaml.safe_load(web.read(job["config_file"]).decode("utf-8"))["joints"]
    assert joints["j_elevator_stage1"] == joints["j_elevator_carriage"] == {"signal": "elevator", "ratio": 0.5}
    assert "Check the ratios" not in job["report"]


@pytest.fixture
def work_dir(tmp_path):
    web.set_work(str(tmp_path / "work"))
    yield
    web.set_work("/work")
    web._last = None


def test_a_relation_that_follows_another_multiplies(lift):
    joints = config(lift, {})["joints"]
    assert (joints["j_roller_top"]["ratio"], joints["j_roller_up"]["ratio"]) == (-2, -6)
    assert {m["joint"]: m["ratio"] for m in found(lift)["mates"]}["j_roller_up"] == -6


def test_a_mate_can_move_further_than_the_one_it_follows(tmp_path):
    robot = found(FIXTURES / "nested_chain.zip")
    steps = [{"show": robot}, {"pick": ["with j_hood", "j_turret"]}, {"type": ["times j_hood", "2.5"]}]
    seen = use(*steps, {"type": ["times j_hood", "-3"]}, {"type": ["times j_hood", ""]}, {"show": robot})
    for after in seen[2:]:  # a number that can't be used changes nothing, and the same robot keeps the last good one
        assert after["links"]["j_hood"] == {"with": "j_turret", "reverse": False, "ratio": 2.5}
    made = config(FIXTURES / "nested_chain.zip", seen[-1]["links"])["joints"]
    assert made["j_hood"] == {"signal": "turret", "ratio": 2.5}


def test_a_ratio_follows_when_its_leader_joins_another(lift):
    """j_c moves twice as far as j_b. When j_b joins j_a, j_c joins too, and still moves twice as far as j_b."""
    mates = [{"joint": j, "units": "rad", "with": ""} for j in ("j_a", "j_b", "j_c")]
    robot = {"robot": "r", "mates": mates, "suggestions": [], "still": []}
    steps = [{"pick": ["with j_c", "j_b"]}, {"type": ["times j_c", "2"]}, {"pick": ["with j_b", "j_a"]}]
    links = use({"show": robot}, *steps)[-1]["links"]
    assert links["j_c"] == {"with": "j_a", "reverse": False, "ratio": 2}


def test_choices_start_over_for_another_robot():
    a = found(FIXTURES / "nested_chain.zip")
    steps = [{"show": a}, {"tick": ["reverse j_hood", True]}, {"show": a}, {"show": {**a, "robot": "other"}}]
    seen = use(*steps)
    assert [s["links"]["j_hood"]["reverse"] for s in seen] == [False, True, True, False]
    assert [s["another"] for s in seen] == [False, None, False, True]


def test_a_page_without_ratios_gets_none(lift):
    """cad2yaps shares this file, and the cad2ascope release it runs does not know ratios yet."""
    (seen,) = use({"show": found(lift)}, ratios=False, spins=True)
    assert all(set(link) == {"with", "reverse"} for link in seen["links"].values())
    assert "stages at the same time" not in seen["text"]
