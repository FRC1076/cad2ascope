# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The page's crash check (touching.py), on made-up robots whose crashes are known."""

from __future__ import annotations

import base64
import json
import math

import numpy as np
import pytest
import trimesh

from cad2ascope import touching, web
from cad2ascope.meshes import GroupMesh, Part
from cad2ascope.touching import POSITIONS, CrashCheck, _Solid, robot_parts
from test_app import app as app  # the running app, as a fixture
from test_fixtures import FIXTURES
from test_reach import GREY, _joint, _part


def _run(joints: list[dict], moving: list[list[Part]], fixed: list[Part]) -> dict:
    groups = [GroupMesh("model.glb", [], fixed), *(GroupMesh(f"model_{i}.glb", [], p) for i, p in enumerate(moving))]
    signals = list(dict.fromkeys(j["signal"] for j in joints))
    check = CrashCheck({"signals": signals, "components": joints}, robot_parts(groups))
    while not (r := check.advance(5))["done"]:
        pass
    return r


def _pairs(r: dict) -> dict[str, set]:
    return {c["signal"]: {frozenset(p["parts"]) for p in c["pairs"]} for c in r["crashes"]}


def _slide(limits, wall, cube=(0.1, 0.1, 0.1), **more) -> dict:
    """A 10 cm cube that slides forward from the origin, and one fixed part."""
    joint = _joint("lift", "prismatic", (0, 0, 0.5), [1.0, 0.0, 0.0], limits, **more)
    return _run([joint], [[_part("cube", cube, (0, 0, 0.5))]], [wall])


WALL = _part("wall", (0.05, 0.4, 0.4), (0.325, 0, 0.5))  # its near side is 0.25 m past the cube

WALL_2 = _part("wall_2", (0.1,) * 3, (0, 1, 0))


def test_a_clear_hit():
    r = _slide([0.0, 0.48], WALL)
    (crash,) = r["crashes"]
    assert crash["signal"] == "lift" and crash["slides"] and crash["limits"] == [0.0, 0.48]
    assert _pairs(r) == {"lift": {frozenset({"cube", "wall"})}}
    # The cube reaches the wall at 0.25 m, and positions are 1 cm apart, so 0.26 m is the first one inside it.
    assert crash["first"] == pytest.approx(0.26)
    assert r["checked"] == ["lift"] and r["done"] and r["frame_done"]


@pytest.mark.parametrize("name, label", [("origin_cube", ""), ("Origin_Cube_3", ""), ("part_12", "Origin_Cube")])
def test_helper_cubes_are_not_robot_parts(name, label):
    """The cube at the origin of a part in Onshape is no part of the robot, on either side of a hit."""
    joint = _joint("lift", "prismatic", (0, 0, 0.5), [1.0, 0.0, 0.0], [0.0, 0.48])
    helper = _part(name, (0.05, 0.4, 0.4), (0.325, 0, 0.5))
    helper.label = label
    moving = _part(name, (0.1, 0.1, 0.1), (0, 0, 0.5))
    moving.label = label
    cube = _part("cube", (0.1, 0.1, 0.1), (0, 0, 0.5))
    assert _run([joint], [[cube]], [helper])["crashes"] == []
    r = _run([joint], [[moving]], [WALL])  # nothing but the helper moves
    assert r["done"] and r["crashes"] == []
    r = _run([joint], [[cube, moving]], [WALL, helper])
    assert _pairs(r) == {"lift": {frozenset({"cube", "wall"})}}  # the real hit is still found


@pytest.mark.parametrize("gap", [0.0, 0.002])
def test_a_near_miss(gap):
    """The cube stops 2 mm short of the wall, or right against it."""
    assert _slide([0.0, 0.25 - gap], WALL)["crashes"] == []


def test_the_first_crash_is_the_one_nearest_the_export():
    """In the robot code's units, whichever way it moves."""
    joint = _joint("lift", "prismatic", (0, 0, 0.5), [1.0, 0.0, 0.0], [-0.48, 0.0], zero_offset=1.0)
    behind = _part("wall", (0.05, 0.4, 0.4), (-0.325, 0, 0.5))
    (crash,) = _run([joint], [[_part("cube", (0.1, 0.1, 0.1), (0, 0, 0.5))]], [behind])["crashes"]
    assert crash["exported"] == 1.0 and crash["first"] == pytest.approx(1.0 - 0.26)


def test_a_part_that_ends_up_inside_another():
    """No surfaces cross, which a check of crossing triangles would miss."""
    tank = _part("tank", (0.4, 0.4, 0.4), (0.6, 0, 0.5))
    bolt = _joint("lift", "prismatic", (0, 0, 0.5), [1.0, 0.0, 0.0], [0.0, 0.6])
    manifest = {"signals": ["lift"], "components": [bolt]}
    groups = [GroupMesh("model.glb", [], [tank]), GroupMesh("m.glb", [], [_part("bolt", (0.01,) * 3, (0, 0, 0.5))])]
    check = CrashCheck(manifest, robot_parts(groups))
    _, poses = check._at("lift", 0.6)  # only the last position: the bolt is in the middle of the tank
    for _ in check._pair("lift", 0.6, 1, 0, poses[1]):
        pass
    assert _pairs(check.report()) == {"lift": {frozenset({"bolt", "tank"})}}


def test_a_small_part_in_the_way_of_a_big_one():
    """The bolt's points find the plate, though the plate's own points may all miss the bolt."""
    bolt = _part("bolt", (0.05, 0.004, 0.004), (0.3, 0.0333, 0.5111))
    r = _slide([0.0, 0.48], bolt, cube=(0.01, 0.6, 0.6))
    assert _pairs(r) == {"lift": {frozenset({"cube", "bolt"})}}


def test_a_rail_that_slides_in_its_channel():
    """Two walls 0.5 mm from the slider, touching by design all the way."""
    walls = [_part(f"channel{k}", (1.0, 0.01, 0.1), (0.2, k * 0.0555, 0.5)) for k in (-1, 1)]
    joint = _joint("lift", "prismatic", (0, 0, 0.5), [1.0, 0.0, 0.0], [0.0, 0.4])
    assert _run([joint], [[_part("slider", (0.1, 0.1, 0.1), (0, 0, 0.5))]], walls)["crashes"] == []


def _gear(name: str, center, turn: float) -> Part:
    """40 teeth, 5 cm to the root and 5.25 cm to the tip, about the size of a 20 DP gear, 1 cm thick, around z."""
    a = np.repeat(np.arange(40) * 2 * math.pi / 40, 4) + np.tile([-0.036, -0.02, 0.02, 0.036], 40) + turn
    r = np.tile([0.05, 0.0525, 0.0525, 0.05], 40)
    corners = np.column_stack([r * np.cos(a), r * np.sin(a)])
    n = len(corners)
    v = np.vstack(
        [np.column_stack([corners, np.full(n, z)]) for z in (-0.005, 0.005)] + [[[0, 0, -0.005], [0, 0, 0.005]]]
    )
    k, m = np.arange(n), (np.arange(n) + 1) % n
    f = np.vstack(
        [
            np.column_stack([k, m, m + n]),
            np.column_stack([k, m + n, k + n]),
            np.column_stack([m, k, np.full(n, 2 * n)]),
            np.column_stack([k + n, m + n, np.full(n, 2 * n + 1)]),
        ]
    )
    mesh = trimesh.Trimesh(v, f, process=False)
    assert mesh.is_watertight and mesh.volume > 0
    mesh.apply_translation(center)
    return Part(name, mesh, GREY, source=(name, 0))


def test_gears_that_mesh():
    """The export turns only one of the two, so their teeth pass through each other. That isn't a crash."""
    joint = _joint("arm", "revolute", (0, 0, 0.5), [0.0, 0.0, 1.0], [0.0, 2.0])
    gears = [_gear("big", (0, 0, 0.5), 0.0)], [_gear("fixed", (0.1028, 0, 0.5), math.pi / 40)]
    assert _run([joint], [gears[0]], gears[1])["crashes"] == []
    # The same two are a crash when they don't touch in the export, so the rule above is what leaves them out.
    slide = _joint("lift", "prismatic", (0, 0, 0.5), [1.0, 0.0, 0.0], [0.0, 0.3])
    apart = _gear("fixed", (0.3, 0, 0.5), math.pi / 40)
    assert _pairs(_run([slide], [gears[0]], [apart])) == {"lift": {frozenset({"big", "fixed"})}}


def test_parts_that_already_overlap_in_the_export():
    """An insert modeled inside its plate, moving a little and staying inside."""
    plate = _part("plate", (0.6, 0.2, 0.2), (0.1, 0, 0.5))
    assert _slide([0.0, 0.1], plate, cube=(0.05, 0.05, 0.05))["crashes"] == []


def test_two_moving_parts():
    """An arm on a carriage hits another mechanism's bar. Parts that ride together never hit each other."""
    joints = [
        _joint("lift", "prismatic", (0, 0, 0.5), [1.0, 0.0, 0.0], [0.0, 0.3]),
        _joint("arm", "revolute", (0, 0, 0.5), [0.0, 0.0, 1.0], [-0.1, 0.1], parent=0),
        _joint("bar", "revolute", (0.3, 0.5, 0.5), [0.0, 0.0, 1.0], [-0.05, 0.05]),
    ]
    moving = [
        [_part("carriage", (0.1, 0.1, 0.02), (0, 0, 0.5))],
        [_part("arm", (0.02, 0.2, 0.02), (0, 0.1, 0.53))],
        [_part("bar", (0.02, 0.8, 0.02), (0.25, 0.4, 0.53))],
    ]
    r = _run(joints, moving, [_part("frame", (0.7, 0.6, 0.1), (0, 0, 0.1))])
    assert _pairs(r) == {"lift": {frozenset({"arm", "bar"})}}


def test_what_is_not_checked():
    """A roller, a turning part with no limits, and a sliding one with no limits. All are named."""
    joints = [
        _joint("roller", "continuous", (0, 0, 0.5), [0.0, 0.0, 1.0], None),
        _joint("slide", "prismatic", (0, 0, 0.5), [1.0, 0.0, 0.0], None),
        _joint("lift", "prismatic", (0, 0, 0.5), [1.0, 0.0, 0.0], [0.0, 0.1]),
    ]
    parts = [[_part(j["signal"], (0.3, 0.02, 0.02), (0, 0, z))] for j, z in zip(joints, (0.5, 0.6, 0.7), strict=True)]
    r = _run(joints, parts, [_part("post", (0.02, 0.02, 1.0), (0, 0.1, 0.5))])
    assert (r["checked"], r["skipped"], r["unlimited"]) == (["lift"], ["roller"], ["slide"])
    assert r["crashes"] == [] and r["positions"] == POSITIONS
    assert _run(joints[:1], parts[:1], [])["done"]


def test_copies_and_mirrored_parts_share_one_mesh():
    """Each copy is where its own place puts it, and a mirrored one still has an inside."""
    box = trimesh.creation.box((0.1, 0.1, 0.1))
    mirror = np.diag([-1.0, 1.0, 1.0, 1.0])
    mirror[:3, 3] = (0.325, 0, 0.5)
    far = np.eye(4)
    far[:3, 3] = (0.325, 1.0, 0.5)
    fixed = []
    for name, at in (("mirrored", mirror), ("far", far)):
        placed = box.copy()
        placed.apply_transform(at)
        fixed.append(Part(name, placed, GREY, source=(name, 0), local=box, matrix=at))
    parts = robot_parts([GroupMesh("model.glb", [], fixed)])
    assert len(parts.solids) == 1 and [p[0] for p in parts.groups[0]] == ["mirrored", "far"]
    joint = _joint("lift", "prismatic", (0, 0, 0.5), [1.0, 0.0, 0.0], [0.0, 0.3])
    r = _run([joint], [[_part("cube", (0.1, 0.1, 0.1), (0, 0, 0.5))]], fixed)
    assert _pairs(r) == {"lift": {frozenset({"cube", "mirrored"})}}


def test_inside_agrees_with_the_shape():
    ring = trimesh.creation.annulus(0.03, 0.06, 0.04)
    solid = _Solid(np.asarray(ring.triangles))
    points = np.random.default_rng(1).uniform(-0.07, 0.07, (400, 3))
    r = np.linalg.norm(points[:, :2], axis=1)
    sure = (np.abs(r - 0.03) > 1e-3) & (np.abs(r - 0.06) > 1e-3)  # the ring's circles are polygons
    want = (r > 0.03) & (r < 0.06) & (np.abs(points[:, 2]) < 0.02)
    assert want[sure].sum() > 20 and (solid.inside(points[sure]) == want[sure]).all()


def test_the_work_comes_in_pieces():
    joint = _joint("lift", "prismatic", (0, 0, 0.5), [1.0, 0.0, 0.0], [0.0, 0.48])
    groups = [GroupMesh("model.glb", [], [WALL]), GroupMesh("m.glb", [], [_part("cube", (0.1,) * 3, (0, 0, 0.5))])]
    check = CrashCheck({"signals": ["lift"], "components": [joint]}, robot_parts(groups))
    first = check.advance(0)
    assert not first["done"] and first["stage"] == "Moving lift (1 of 1) against the frame"
    steps = 1
    while not check.advance(0)["done"]:
        steps += 1
    assert steps > 5 and check.report()["crashes"] == _slide([0.0, 0.48], WALL)["crashes"]
    json.dumps(check.report())  # plain values only


# --------------------------------------------------------------------------------------------- the page's two engines

LIFT_INTO_ARM = (FIXTURES / "coupled.zip", "starter")


def _finish(step) -> dict:
    while not (r := step())["done"]:
        assert "error" not in r, r
    return r


def test_the_app_and_the_browser_page_give_the_same_answer(app, tmp_path):
    job = app.check(*LIFT_INTO_ARM)
    assert "parts" not in job
    ask = {"job": job["id"]}
    assert app.json("/api/crashes", ask)[0] == 409  # not started
    status, started = app.json("/api/crashes/start", ask)
    assert status == 200 and not started["done"] and started["checked"]
    got = _finish(lambda: app.json("/api/crashes", ask)[1])
    assert app.json("/api/crashes/picture", {**ask, "signal": "nope"})[0] == 400
    assert app.json("/api/crashes/start", {"job": "nope"})[0] == 404

    web.set_work(str(tmp_path / "web"))
    try:
        assert "Build a model first" in web.crash_start() and "Build a model first" in web.crash_advance()
        assert not json.loads(web.check(*map(str, LIFT_INTO_ARM))).get("error")
        assert "Start the crash check again" in web.crash_advance()
        assert json.loads(web.crash_start()) == started
        assert _finish(lambda: json.loads(web.crash_advance())) == got
    finally:
        web.set_work("/work")
        web._last = web._crash = None


def test_a_failed_check_in_the_app(app, monkeypatch):
    job = {"job": app.check(*LIFT_INTO_ARM)["id"]}
    assert app.json("/api/crashes/start", job)[0] == 200
    monkeypatch.setattr(touching.CrashCheck, "advance", lambda *_: 1 / 0)
    status, out = app.json("/api/crashes", job)
    assert status == 500 and "Your model is still here" in out["error"]
    assert app.json("/api/crashes", job)[0] == 409 and app.json("/api/reach", job)[0] == 200


@pytest.fixture
def browser_model(tmp_path):
    web.set_work(str(tmp_path / "web"))
    assert not json.loads(web.check(*map(str, LIFT_INTO_ARM))).get("error")
    yield
    web.set_work("/work")
    web._last = web._crash = None


def test_every_piece_of_a_left_out_part_is_left_out():
    pieces = [_part("wall", (0.1,) * 3, (x, 0, 0)) for x in (0, 1)]
    pieces[1].name = "wall_1"  # as meshes.py names a part's second piece
    kept = robot_parts([GroupMesh("model.glb", [], [*pieces, WALL_2])], ("wall",))
    assert [[name for name, *_ in g] for g in kept.groups] == [["wall_2"]]


def test_parts_that_the_config_leaves_out_are_not_checked(browser_model):
    """The whole build: the sample's wrist hits two parts, until the config leaves one of them out of the model."""
    text = (FIXTURES / "coupled" / "advantagescope.yaml").read_text(encoding="utf-8")
    found = {}
    for exclude in ("", 'mesh:\n  exclude_names: ["CARRI*"]\n'):  # case doesn't matter
        out = json.loads(web.check(str(FIXTURES / "coupled.zip"), "text", text + exclude))
        assert not out.get("error"), out
        web.crash_start()
        found[exclude] = _pairs(_finish(lambda: json.loads(web.crash_advance(5))))
    before, after = found.values()
    assert before["wrist"] == {frozenset({"wrist", "drivetrain"}), frozenset({"wrist", "carriage"})}
    assert after == {"wrist": {frozenset({"wrist", "drivetrain"})}}


def test_a_crash_and_its_picture(browser_model):
    """Limits that let the wrist go through the robot, set in the built model."""
    path = web._last.robot_folder / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    for c in manifest["components"]:
        if c["type"] == "prismatic":
            c["limits"] = [-1.5, 0.0]
    path.write_text(json.dumps(manifest), encoding="utf-8")
    web.crash_start()
    r = _finish(lambda: json.loads(web.crash_advance(5)))
    assert r["crashes"]
    picture = json.loads(web.crash_picture(r["crashes"][0]["signal"]))["picture"]
    assert base64.b64decode(picture.removeprefix("data:image/png;base64,")).startswith(b"\x89PNG")


@pytest.mark.parametrize("problem, words", [(MemoryError(), "enough memory"), (ValueError("odd"), "went wrong")])
def test_a_failed_check_keeps_the_model(browser_model, monkeypatch, problem, words):
    """Running out of memory ends the check, but the student keeps the finished model."""
    web.crash_start()

    def fail(*_):
        raise problem

    with monkeypatch.context() as m:
        m.setattr(touching.CrashCheck, "advance", fail)
        out = json.loads(web.crash_advance())
    # worker.js throws the whole worker away for a message about being out of memory, and for "fatal".
    assert words in out["error"] and "out of memory" not in out["error"] and not out.get("fatal")
    assert web._crash is None
    assert web.download()[1].startswith(b"PK") and json.loads(web.reach())["reach"]
    assert not json.loads(web.crash_start()).get("error")  # and can try again
