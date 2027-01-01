# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The page's reach and height check (reach.py), against known answers and against trying many positions one by one."""

from __future__ import annotations

import base64
import itertools
import json
import math

import numpy as np
import pytest
import trimesh

from cad2ascope import web
from cad2ascope.build import build
from cad2ascope.errors import CadError
from cad2ascope.meshes import GroupMesh, Part
from cad2ascope.reach import INCH, _Chain, reach, robot_shape
from cad2ascope.render import component_poses, load_glb, signal_ranges
from cad2ascope.sweep import export_values
from cad2ascope.transforms import from_config
from test_app import app as app  # the running app, as a fixture
from test_fixtures import FIXTURES, VALID

GREY = (128, 128, 128, 255)


def _part(name: str, size, center) -> Part:
    box = trimesh.creation.box(size)
    box.apply_translation(center)
    return Part(name, box, GREY, source=(name, 0))


def _joint(name: str, kind: str, at, axis, limits, parent=None, signal=None, **more) -> dict:
    t0 = np.eye(4)
    t0[:3, 3] = at
    return {
        "joint": f"j_{name}",
        "type": kind,
        "signal": signal or name,
        "ratio": 1.0,
        "direction": 1,
        "zero_offset": 0.0,
        "parent_component": parent,
        "axis": axis,
        "limits": limits,
        "T0": t0.tolist(),
        **more,
    }


def _robot(joints: list[dict], moving: list[list[Part]], fixed: list[Part] | None = None, ftc: bool = False):
    """A made-up robot on a 0.7 x 0.6 m frame, 0.05 to 0.15 m off the floor: (manifest, shape)."""
    fixed = [_part("frame", (0.7, 0.6, 0.1), (0, 0, 0.1))] if fixed is None else fixed
    groups = [GroupMesh("model.glb", [], fixed), *(GroupMesh(f"model_{i}.glb", [], p) for i, p in enumerate(moving))]
    signals = list(dict.fromkeys(j["signal"] for j in joints))
    return {"signals": signals, "components": joints, "robot": {"ftc": ftc}}, robot_shape(groups, ftc)


def _arm(**more):
    """An arm 0.8 m long from a pivot above the frame's center. It points straight up in the export."""
    joint = _joint("arm", "revolute", (0, 0, 0.3), [0.0, 1.0, 0.0], [0.0, math.pi / 2], **more)
    return _robot([joint], [[_part("arm", (0.04, 0.04, 0.8), (0, 0, 0.7))]])


def test_an_arm_that_swings_forward():
    r = reach(*_arm())
    assert r["frame"] == {"length": 0.7, "width": 0.6, "around": pytest.approx(2.6), "typed": False, "ok": None}
    # The arm's end is 0.8 m from the pivot and 0.04 m thick, so its corner reaches farthest just short of level.
    corner = math.hypot(0.8, 0.02)
    assert r["reach"]["distance"] == pytest.approx(corner - 0.35, abs=1e-6)
    (moved,) = r["reach"]["moved"]
    assert moved["signal"] == "arm" and not moved["slides"]
    assert moved["value"] == pytest.approx(math.pi / 2 - math.atan2(0.02, 0.8), abs=1e-3)
    assert r["height"]["distance"] == pytest.approx(0.3 + corner, abs=1e-6)
    assert r["start"] == {
        "reach": 0.0,
        "reach_ok": True,
        "height": pytest.approx(1.1),
        "height_ok": None,
    }
    assert r["sides"] == {"front": pytest.approx(corner - 0.35, abs=1e-6), "back": 0, "left": 0, "right": 0}
    assert r["warnings"] == []


def test_mechanisms_are_moved_together():
    """An arm on an elevator is farthest up with both moved, which one at a time would miss."""
    lift = _joint("lift", "prismatic", (0, 0, 0.2), [0.0, 0.0, 1.0], [0.0, 0.5])
    arm = _joint("arm", "revolute", (0, 0, 0.3), [0.0, 1.0, 0.0], [0.0, math.pi / 2], parent=0)
    level = _part("arm", (0.8, 0.04, 0.04), (-0.4, 0, 0.3))  # points back in the export, and swings up
    r = reach(*_robot([lift, arm], [[_part("carriage", (0.1, 0.1, 0.1), (0, 0, 0.3))], [level]]))
    assert r["height"]["distance"] == pytest.approx(0.3 + 0.5 + math.hypot(0.8, 0.02), abs=1e-6)
    assert [(m["signal"], m["slides"]) for m in r["height"]["moved"]] == [("lift", True), ("arm", False)]
    assert r["sides"]["back"] == pytest.approx(math.hypot(0.8, 0.02) - 0.35, abs=1e-6)


def test_the_corner_of_the_frame():
    """Past a corner, reach is the straight distance to it."""
    out = _joint("out", "prismatic", (0, 0, 0.2), [math.sqrt(0.5), math.sqrt(0.5), 0.0], [0.0, 1.0])
    r = reach(*_robot([out], [[_part("block", (0.02, 0.02, 0.02), (0, 0, 0.2))]]))
    end = math.sqrt(0.5) + 0.01
    assert r["reach"]["distance"] == pytest.approx(math.hypot(end - 0.35, end - 0.3), abs=1e-9)


@pytest.mark.parametrize("name", VALID)
def test_no_tried_position_goes_farther(name, tmp_path):
    folder = FIXTURES / name
    result = build(folder, folder / "advantagescope.yaml", tmp_path / "out", repo_root=tmp_path)
    manifest = json.loads((result.folder / "manifest.json").read_text(encoding="utf-8"))
    config = json.loads((result.folder / "config.json").read_text(encoding="utf-8"))
    # The fixtures' frames don't all have the origin at their center, so give one that does.
    r = reach(manifest, result.shape, {"length": 0.5, "width": 0.4})
    parts = [np.vstack([m.vertices for m in load_glb(result.folder / c["file"])]) for c in manifest["components"]]
    zeroed = [from_config(c["zeroedRotations"], c["zeroedPosition"]) for c in config["components"]]
    base = np.vstack([m.vertices for m in load_glb(result.folder / "model.glb")])
    export, ranges = export_values(manifest), signal_ranges(manifest)
    # A part that slides goes farthest at one end of its travel, so only parts that turn need positions in between.
    turns = {c["signal"] for c in manifest["components"] if c["type"] != "prismatic"}
    tries = [
        np.linspace(*ranges[n], 31 if n in turns else 2) if n in ranges else [e]
        for n, e in zip(manifest["signals"], export, strict=True)
    ]
    assert math.prod(map(len, tries)) < 2000
    farthest = tallest = 0.0
    for values in itertools.product(*tries):
        poses = component_poses(manifest, list(values))
        moved = [p @ (t @ z)[:3, :3].T + (t @ z)[:3, 3] for p, t, z in zip(parts, poses, zeroed, strict=True)]
        points = np.vstack([base, *moved])
        out = np.maximum(np.abs(points[:, :2]) - [0.25, 0.2], 0)
        farthest = max(farthest, float(np.hypot(*out.T).max()))
        tallest = max(tallest, float(points[:, 2].max()))
    assert farthest - 1e-6 <= r["reach"]["distance"] <= farthest + 0.005  # the positions tried are not quite the best
    assert tallest - 1e-6 <= r["height"]["distance"] <= tallest + 0.005


# ------------------------------------------------------------------------------------------------------- the frame


def test_bumpers_are_not_part_of_the_frame():
    frame = _part("frame", (0.7, 0.6, 0.1), (0, 0, 0.1))
    bumper = _part("Front_Bumper", (0.1, 0.9, 0.13), (0.4, 0, 0.12))
    r = reach(*_robot([], [], [frame, bumper]))
    assert (r["frame"]["length"], r["frame"]["width"]) == (pytest.approx(0.7), pytest.approx(0.6))
    assert r["start"]["reach"] == r["reach"]["distance"] == 0
    assert r["height"]["distance"] == pytest.approx(0.185)  # but they count for the height


def test_a_fixed_part_above_the_bumpers_can_hang_over():
    """Only the slice behind the bumpers is the frame. The plate has no corner in it, so its sides must be cut."""
    plate = _part("plate", (0.7, 0.6, 0.4), (0, 0, 0.2))
    hood = _part("hood", (0.2, 0.2, 0.1), (0.4, 0, 0.6))
    r = reach(*_robot([], [], [plate, hood]))
    assert (r["frame"]["length"], r["frame"]["width"]) == (pytest.approx(0.7), pytest.approx(0.6))
    assert r["start"]["reach"] == pytest.approx(0.15) and not r["start"]["reach_ok"]


def test_nothing_at_the_height_of_the_bumpers():
    high = [_part("deck", (0.7, 0.6, 0.02), (0, 0, 0.5))]
    r = reach(*_robot([], [], high))
    assert r["frame"]["length"] == pytest.approx(0.7)
    assert "height of the bumpers" in r["warnings"][0]
    assert reach(*_robot([], [], high, ftc=True))["warnings"] == []  # FTC robots have none
    assert reach(*_robot([], [], high), {"length": 0.7, "width": 0.6})["warnings"] == []


def test_no_fixed_parts():
    joint = _joint("arm", "revolute", (0, 0, 0.3), [0.0, 1.0, 0.0], [0.0, 1.0])
    robot = _robot([joint], [[_part("arm", (0.04, 0.04, 0.8), (0, 0, 0.7))]], [])
    with pytest.raises(CadError, match="Type the frame's length and width"):
        reach(*robot)
    assert reach(*robot, {"length": 0.7, "width": 0.6})["reach"]["distance"] > 0


# ------------------------------------------------------------------------------------------------ limits and joints


def test_limits():
    over = {"max_reach": 12 * INCH, "max_height": 30 * INCH, "max_perimeter": 100 * INCH}
    r = reach(*_arm(), over)
    assert (r["reach"]["ok"], r["height"]["ok"], r["start"]["height_ok"], r["frame"]["ok"]) == (False,) * 4
    r = reach(*_arm(), {"max_reach": 0.5, "max_height": 1.2, "max_perimeter": 2.6})
    assert (r["reach"]["ok"], r["height"]["ok"], r["start"]["height_ok"], r["frame"]["ok"]) == (True,) * 4


@pytest.mark.parametrize(
    ("options", "words"),
    [
        ({"length": 0.7}, "both the frame's length and its width"),
        ({"length": -1, "width": 1}, "frame's length must be a number above 0"),
        ({"max_reach": "far"}, "limit for reach must be a number above 0"),
        ({"max_height": math.nan}, "limit for height must be a number above 0"),
    ],
)
def test_options_that_make_no_sense(options, words):
    with pytest.raises(CadError, match=words):
        reach(*_arm(), options)


def test_a_joint_with_no_limits():
    spin = _joint("spin", "continuous", (0.2, 0, 0.3), [0.0, 0.0, 1.0], None)
    slide = _joint("slide", "prismatic", (0, 0, 0.3), [1.0, 0.0, 0.0], None)
    bar = [_part("bar", (0.02, 0.5, 0.02), (0.2, 0.25, 0.3))]
    r = reach(*_robot([spin, slide], [bar, [_part("block", (0.1, 0.1, 0.1), (0, 0, 0.3))]]))
    assert r["sides"]["front"] == pytest.approx(0.2 + math.hypot(0.5, 0.01) - 0.35, abs=1e-5)  # a full turn
    assert r["warnings"][0].startswith("j_slide stayed where the export has it")


def test_a_full_turn_is_named_only_when_it_matters():
    """An arm with no limits changes the answer. A round roller spins inside its own outline, so it doesn't."""
    drum = trimesh.creation.cylinder(0.03, 0.3, sections=64)
    drum.apply_translation((-0.2, 0, 0.3))
    joints = [
        _joint("roller", "continuous", (-0.2, 0, 0.3), [0.0, 0.0, 1.0], None),
        _joint("wrist", "continuous", (0.2, 0, 0.3), [0.0, 0.0, 1.0], None),
    ]
    parts = [[Part("drum", drum, GREY, source=("drum", 0))], [_part("bar", (0.02, 0.5, 0.02), (0.2, 0.0, 0.3))]]
    (warning,) = reach(*_robot(joints, parts))["warnings"]
    assert warning.startswith("wrist has no limits in the CAD, so this tried a full turn.")
    assert reach(*_robot(joints[:1], parts[:1]))["warnings"] == []


def test_two_arms_without_limits_that_reach_as_far_as_each_other():
    """Neither changes the answer alone, so both are named."""
    joints = [_joint(n, "continuous", (0.2, 0, z), [0.0, 0.0, 1.0], None) for n, z in (("low", 0.3), ("high", 0.4))]
    parts = [[_part(j["signal"], (0.02, 0.5, 0.02), (0.2, 0.0, j["T0"][2][3]))] for j in joints]
    (warning,) = reach(*_robot(joints, parts))["warnings"]
    assert warning.startswith("low and high have no limits")


def test_many_free_rollers_add_few_searches(monkeypatch):
    """A robot with eight rollers took 16 s on the web page when each one repeated the whole search. A search is
    about the robot and its frame, so a new limit must not repeat it either."""
    joints = [_joint("wrist", "continuous", (0.2, 0, 0.3), [0.0, 0.0, 1.0], None)]
    parts = [[_part("bar", (0.02, 0.5, 0.02), (0.2, 0.0, 0.3))]]
    for i in range(8):
        drum = trimesh.creation.cylinder(0.03, 0.1, sections=64)
        drum.apply_translation((0.2, 0, 0.3))
        joints.append(_joint(f"roller{i}", "continuous", (0.2, 0, 0.3), [0.0, 0.0, 1.0], None, parent=0))
        parts.append([Part("drum", drum, GREY, source=("drum", 0))])
    manifest, shape = _robot(joints, parts)
    searches = []
    farthest = _Chain.farthest
    monkeypatch.setattr(_Chain, "farthest", lambda *a: searches.append(1) or farthest(*a))
    first = reach(manifest, shape)
    assert [w.split(" has")[0] for w in first["warnings"]] == ["wrist"]
    every = 9 * 6  # each part, for reach, height and four sides
    assert every <= len(searches) <= every + 12
    searches.clear()
    limited = reach(manifest, shape, {"max_height": 0.1})
    assert not searches and limited["height"]["ok"] is False
    assert limited["reach"]["signals"] == first["reach"]["signals"] and limited["warnings"] == first["warnings"]
    assert reach(manifest, shape, {"length": 1.0, "width": 1.0})["reach"] != first["reach"] and searches


def test_a_part_exported_outside_its_limits():
    """The export pose can be the farthest. It counts for every answer, and no free mechanism gets the blame."""
    drum = trimesh.creation.cylinder(0.03, 0.1, sections=64)
    drum.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (1, 0, 0)))
    drum.apply_translation((0.1, 0, 0.3))
    roller = _joint("roller", "continuous", (0.1, 0, 0.3), [0.0, 1.0, 0.0], None)
    rollers = [Part("drum", drum, GREY, source=("drum", 0))]

    lift = _joint("lift", "prismatic", (0, 0, 1.0), [0.0, 0.0, 1.0], [-0.5, -0.2])
    r = reach(*_robot([lift, roller], [[_part("cube", (0.1, 0.1, 0.1), (0, 0, 1.0))], rollers]))
    assert r["height"]["distance"] == pytest.approx(1.05) and r["warnings"] == []

    slide = _joint("slide", "prismatic", (0.6, 0, 0.3), [1.0, 0.0, 0.0], [-0.5, -0.4])
    r = reach(*_robot([slide, roller], [[_part("cube", (0.1, 0.1, 0.1), (0.6, 0, 0.3))], rollers]))
    assert r["reach"]["distance"] == r["sides"]["front"] == pytest.approx(0.3) and r["warnings"] == []


def test_more_than_one_side():
    joint = _joint("beam", "prismatic", (0, 0, 0.3), [1.0, 0.0, 0.0], [-0.5, 0.5])
    robot = _robot([joint], [[_part("beam", (0.5, 0.04, 0.04), (0, 0, 0.3))]])
    assert any("past its front and back" in w for w in reach(*robot)["warnings"])
    robot[0]["robot"]["ftc"] = True
    assert not any("one side" in w for w in reach(*robot)["warnings"])


def test_fixed_parts_past_the_frame():
    """Robot code can't move them, so the page must not tell the student to change the code."""
    still = _robot([], [])
    (warning,) = reach(*still, {"length": 0.6, "width": 0.5})["warnings"]
    assert "front, back, left and right" in warning and "frame size you typed" in warning and "one side" not in warning

    joint = _joint("beam", "prismatic", (0, 0, 0.3), [1.0, 0.0, 0.0], [-0.5, 0.5])
    robot = _robot([joint], [[_part("beam", (0.5, 0.04, 0.04), (0, 0, 0.3))]])
    fixed, moving = reach(*robot, {"length": 2.0, "width": 0.5})["warnings"][0], reach(*robot)["warnings"]
    assert "past the frame's left and right" in fixed
    assert len(moving) == 1 and "one side at a time" in moving[0]


def test_a_signal_that_starts_away_from_zero():
    """The position is in the robot code's units, like the config's zero_offset."""
    (moved,) = reach(*_arm(zero_offset=1.0))["reach"]["moved"]
    assert moved["value"] == pytest.approx(1.0 + math.pi / 2 - math.atan2(0.02, 0.8), abs=1e-3)


def test_many_mechanisms_in_a_row():
    """Nine slides, each on the last: more than the first look tries together."""
    joints = [
        _joint(f"s{i}", "prismatic", (0, 0, 0.3), [1.0, 0.0, 0.0], [0.0, 0.1], parent=i - 1 if i else None)
        for i in range(9)
    ]
    r = reach(*_robot(joints, [[_part(f"b{i}", (0.1, 0.1, 0.1), (0, 0, 0.3))] for i in range(9)]))
    assert r["reach"]["distance"] == pytest.approx(0.05 + 0.9 - 0.35, abs=1e-4)


# --------------------------------------------------------------------------------------------- the page's two engines


def test_the_app_and_the_browser_page_give_the_same_answer(app, tmp_path):
    job = app.check(FIXTURES / "nested_chain.zip", "starter")
    options = {"max_reach": 0.3, "length": 0.6, "width": 0.6}
    status, got = app.json("/api/reach", {"job": job["id"], "options": options})
    assert status == 200 and got["reach"]["distance"] > 0
    status, picture = app.json("/api/reach-picture", {"job": job["id"], "signals": got["reach"]["signals"]})
    assert status == 200
    assert base64.b64decode(picture["picture"].removeprefix("data:image/png;base64,")).startswith(b"\x89PNG")
    assert app.json("/api/reach", {"job": job["id"], "options": {"length": 1}})[0] == 400
    assert app.json("/api/reach-picture", {"job": job["id"], "signals": [1, 2, 3, "x"]})[0] == 400
    assert app.json("/api/reach", {"job": "nope"})[0] == 404

    web.set_work(str(tmp_path / "web"))
    try:
        assert "Build a model first" in web.reach() and "Build a model first" in web.reach_picture("[]")
        assert not json.loads(web.check(str(FIXTURES / "nested_chain.zip"), "starter")).get("error")
        assert json.loads(web.reach(json.dumps(options))) == got
        assert json.loads(web.reach_picture(json.dumps(got["reach"]["signals"]))) == picture
        assert "above 0" in json.loads(web.reach('{"max_reach": 0}'))["error"]
        assert "isn't usable" in json.loads(web.reach_picture("[1]"))["error"]
    finally:
        web.set_work("/work")
        web._last = None
