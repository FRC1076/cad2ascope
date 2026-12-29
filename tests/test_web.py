# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The browser page's Python side (cad2ascope.web and cad2ascope.check), run natively.

tests/test_web_pyodide.py runs the same calls under Pyodide in Node, against the built site.
"""

from __future__ import annotations

import importlib.util
import io
import json
import re
import zipfile
from pathlib import Path

import pytest
import yaml

from cad2ascope import web
from cad2ascope.build import build
from cad2ascope.errors import CadError
from cad2ascope.export import load_export
from cad2ascope.inspect_cmd import init_text
from cad2ascope.render import render_folder
from cad2ascope.sweep import CENTERED_NOTE
from test_fixtures import FIXTURES, INDEX

ROOT = Path(__file__).resolve().parent.parent
INVALID = [f["name"] for f in INDEX if not f["valid"]]


@pytest.fixture
def work(tmp_path):
    web.set_work(str(tmp_path / "work"))
    yield tmp_path / "work"
    web.set_work("/work")
    web._last = None


def config_text(name: str) -> str:
    return (FIXTURES / name / "advantagescope.yaml").read_text(encoding="utf-8")


def test_check_matches_build_and_render(work, tmp_path):
    """The browser's files are what `cad2ascope build` plus `render` make, byte for byte (natively)."""
    job = json.loads(web.check(str(FIXTURES / "coupled.zip"), "text", config_text("coupled")))
    assert "error" not in job, job
    assert job["zero_check_pixels"] == 0 and job["robot_folder"] == "advantagescope/Robot_coupled"
    assert job["sweep_log"] == "previews/sweep.wpilog" and job["config_file"] == "advantagescope.yaml"
    assert not job["starter"] and job["notes"][0] == CENTERED_NOTE and job["notes"][-1] == web.VIEW_ONLY

    ref = tmp_path / "ref"
    result = build(
        FIXTURES / "coupled.zip",
        FIXTURES / "coupled" / "advantagescope.yaml",
        ref / "advantagescope",
        ref,
        sweep_log=ref / "previews" / "sweep.wpilog",
    )
    render_folder(result.folder, ref / "previews")
    for path in sorted(p for p in ref.rglob("*") if p.is_file()):
        rel = path.relative_to(ref).as_posix()
        assert web.read(rel) == path.read_bytes(), rel


def test_new_robot_from_the_export(work):
    """New robot: the config is made from the export, named as the student typed, and offered for download."""
    job = json.loads(web.check(str(FIXTURES / "nested_chain.zip"), "starter", robot_name="  Shop Bot 2027 "))
    assert "error" not in job, job
    assert job["starter"] and job["robot_name"] == "Shop Bot 2027"
    assert job["robot_folder"] == "advantagescope/Robot_Shop_Bot_2027"
    made = yaml.safe_load(web.read(job["config_file"]).decode("utf-8"))
    assert made["robot"] == {
        "name": "Shop Bot 2027",
        "folder": "Robot_Shop_Bot_2027",
        "configuration": "Export=AdvantageScope",
        "version": "latest",
        "origin_frame": "ascope_origin",
    }
    assert len(job["previews"]) == 5


def _wheels(tmp_path) -> Path:
    """An export with an arm that carries three copies of a wheel, a rail with two stages, and one more slide."""

    def joint(name, kind, parent, child, limits=""):
        return (
            f'<link name="{child}"/><joint name="{name}" type="{kind}"><parent link="{parent}"/><child link="{child}"/>'
            f'<axis xyz="0 0 1"/>{limits}</joint>'
        )

    slide = '<limit lower="0" upper="0.5" effort="1" velocity="1"/>'
    urdf = '<robot name="wheels"><link name="root"/>' + "".join(
        [
            joint("j_arm", "revolute", "root", "arm", '<limit lower="0" upper="1" effort="1" velocity="1"/>'),
            joint("j_wheel_1", "continuous", "arm", "a_wheel"),
            joint("j_wheel", "continuous", "arm", "b_wheel"),
            joint("j_wheel_2", "continuous", "arm", "c_wheel"),
            joint("j_rail_1", "prismatic", "root", "rail_1", slide),
            joint("j_rail_2", "prismatic", "rail_1", "rail_2", slide),
            joint("j_hook", "prismatic", "root", "hook", slide),
            joint("spin", "continuous", "root", "spinner"),
        ]
    )
    path = tmp_path / "wheels.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("wheels/urdf/wheels.urdf", urdf + "</robot>")
    return path


def test_mechanisms_lists_the_moving_mates_and_suggests_copies(tmp_path):
    found = json.loads(web.mechanisms(str(_wheels(tmp_path))))
    assert {m["joint"]: m["units"] for m in found["mates"]} == {
        "j_arm": "rad",
        "j_wheel": "rad",
        "j_wheel_1": "rad",
        "j_wheel_2": "rad",
        "j_rail_1": "m",
        "j_rail_2": "m",
        "j_hook": "m",
    }
    assert all(m["with"] == "" for m in found["mates"])
    # The unnumbered copy leads. The rail's stages ride on each other, so they are not suggested.
    assert found["suggestions"] == [{"name": "j_wheel", "joints": ["j_wheel", "j_wheel_1", "j_wheel_2"]}]


def test_mechanisms_says_what_the_cad_says(tmp_path):
    """The page shows this next to each mechanism, so a student can compare it with Onshape before building."""
    found = json.loads(web.mechanisms(str(_wheels(tmp_path))))
    facts = {m["joint"]: (m["limits"], m["endless"], m["rides_on"]) for m in found["mates"]}
    assert facts["j_arm"] == ([0, 1], False, "")
    assert facts["j_wheel"] == facts["j_wheel_2"] == (None, True, "j_arm")
    assert facts["j_rail_2"] == ([0, 0.5], False, "j_rail_1")
    assert found["still"] == ["spin"]
    assert found["robot"]  # with the mates, it tells the page whether this is another robot

    found = json.loads(web.mechanisms(str(FIXTURES / "coupled.zip")))
    by_joint = {m["joint"]: m for m in found["mates"]}
    assert by_joint["j_elevator_carriage"]["ratio"] == 1 and by_joint["j_wrist"]["ratio"] is None
    assert [m["parts"] for m in found["mates"]] == [1, 1, 1]


def test_the_result_has_a_picture_that_stays_out_of_the_zip(work):
    job = json.loads(web.check(str(FIXTURES / "coupled.zip"), "starter"))
    assert web.read(job["picture"]).startswith(b"\x89PNG")
    _, data = web.download()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert not [n for n in z.namelist() if n.startswith("page/")]


def test_mechanisms_gives_cad2ascopes_message(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"PK nope")
    assert "not a readable zip" in json.loads(web.mechanisms(str(bad)))["error"]


def test_mechanisms_shows_onshape_relations():
    found = json.loads(web.mechanisms(str(FIXTURES / "coupled.zip")))
    assert {m["joint"]: m["with"] for m in found["mates"]}["j_elevator_carriage"] == "j_elevator_stage1"


def _init(zip_path, links=None) -> dict:
    with load_export(zip_path) as export:
        return yaml.safe_load(init_text(export.robot, links=links))


def test_linked_mates_share_one_signal(tmp_path):
    follow = {"with": "j_wheel", "reverse": False}
    made = _init(_wheels(tmp_path), {"j_wheel_1": follow, "j_wheel_2": {**follow, "reverse": True}})
    assert list(made["signals"]) == ["arm", "wheel", "hook", "rail_1", "rail_2"]
    assert made["joints"]["j_wheel"] == made["joints"]["j_wheel_1"] == {"signal": "wheel"}
    assert made["joints"]["j_wheel_2"] == {"signal": "wheel", "direction": -1}


@pytest.mark.parametrize("name", ["coupled", "nested_chain"])
def test_untouched_choices_give_the_same_config(name):
    """Sending the page's rows as they first appear changes nothing."""
    zip_path = FIXTURES / f"{name}.zip"
    mates = json.loads(web.mechanisms(str(zip_path)))["mates"]
    with load_export(zip_path) as export:
        rows = {m["joint"]: {"with": m["with"], "reverse": False} for m in mates}
        assert init_text(export.robot, links=rows) == init_text(export.robot)


def test_a_relation_can_be_unlinked():
    made = _init(FIXTURES / "coupled.zip", {"j_elevator_carriage": {"with": "", "reverse": False}})
    assert made["joints"]["j_elevator_carriage"] == {"signal": "elevator_carriage"}


@pytest.mark.parametrize(
    ("links", "words"),
    [
        ({"j_wheel": {"with": "j_gone"}}, ["no moving mate named j_gone"]),
        ({"j_hook": {"ratio": 0}}, ["j_hook has the ratio 0", "above 0", "Reverse"]),
        ({"j_hook": {"ratio": "2"}}, ["must be a number"]),
        ({"j_hook": {"with": "j_arm"}}, ["j_hook cannot move with j_arm", "slides", "turns"]),
        ({"j_wheel_1": {"with": "j_wheel"}, "j_wheel": {"with": "j_arm"}}, ["Set j_wheel_1 to move with j_arm"]),
    ],
)
def test_links_that_cannot_work_are_explained(links, words, tmp_path):
    with pytest.raises(CadError) as e:
        _init(_wheels(tmp_path), links)
    assert all(w in str(e.value) for w in words)


def test_new_robot_builds_with_linked_mates(work):
    links = {"j_elevator_carriage": {"with": "j_elevator_stage1", "reverse": True}}
    job = json.loads(web.check(str(FIXTURES / "coupled.zip"), "starter", links=json.dumps(links)))
    assert "error" not in job, job
    made = yaml.safe_load(web.read(job["config_file"]).decode("utf-8"))
    assert made["joints"]["j_elevator_carriage"]["direction"] == -1
    # Both stages only go up from zero, so reversing one leaves them no shared range.
    assert "leave no range in which" in job["report"]


def test_new_robot_without_a_name_uses_the_assembly(work):
    job = json.loads(web.check(str(FIXTURES / "nested_chain.zip"), "starter"))
    assert "error" not in job, job
    assert job["robot_name"] == "nested_chain"


def test_new_robot_name_too_long(work):
    out = json.loads(web.check(str(FIXTURES / "nested_chain.zip"), "starter", robot_name="x" * 61))
    assert out["error"].startswith("The robot name is too long.")
    assert "fatal" not in out


@pytest.mark.parametrize("name", INVALID)
def test_bad_export_gives_cad2ascopes_message(name, work):
    out = json.loads(web.check(str(FIXTURES / f"{name}.zip"), "text", config_text(name)))
    expected = next(f["expect_error_mentions"] for f in INDEX if f["name"] == name)
    for word in expected or []:
        assert word in out["error"]
    assert "fatal" not in out  # a student's mistake doesn't restart Python


def test_unexpected_failure_is_fatal(work):
    out = json.loads(web.check(str(work / "no-such.zip"), "starter"))
    assert out.get("fatal") or "error" in out


def test_empty_config_and_unknown_mode(work):
    assert "empty" in json.loads(web.check(str(FIXTURES / "coupled.zip"), "text", "  "))["error"]
    assert "Unknown config choice" in json.loads(web.check(str(FIXTURES / "coupled.zip"), "zzz"))["error"]


def test_uploaded_baseline_is_skipped(work):
    text = config_text("single_revolute") + "\ncameras:\n  baseline: spec/camera-baseline.yaml\n"
    job = json.loads(web.check(str(FIXTURES / "single_revolute.zip"), "text", text))
    assert "error" not in job, job
    assert any(n.startswith("The camera baseline comparison was skipped") for n in job["notes"])
    assert "baseline" not in yaml.safe_load(web.read("advantagescope.yaml"))["cameras"]


def test_previous_manifest_is_compared(work, tmp_path):
    """A robot from the list: its committed manifest.json makes the report say what moved since then."""
    built = build(FIXTURES / "coupled.zip", FIXTURES / "coupled" / "advantagescope.yaml", tmp_path / "old", tmp_path)
    manifest = json.loads((built.folder / "manifest.json").read_text(encoding="utf-8"))
    manifest["signals"] = [s for s in manifest["signals"] if s != "wrist"]
    old = tmp_path / "previous-manifest.json"
    old.write_text(json.dumps(manifest), encoding="utf-8", newline="\n")
    job = json.loads(web.check(str(FIXTURES / "coupled.zip"), "text", config_text("coupled"), "", str(old)))
    assert job["report"].startswith("> **Robot code changes needed:** signals added `wrist`")


def test_read_stays_inside_the_check(work):
    json.loads(web.check(str(FIXTURES / "coupled.zip"), "text", config_text("coupled")))
    for bad in ("../in/x.zip", "/etc/passwd", "previews/../../x", "previews/none.png"):
        with pytest.raises(FileNotFoundError):
            web.read(bad)


def test_sweep_log_rewrite(work):
    assert "Build a model first" in json.loads(web.sweep_log(1, 2, 3))["error"]
    job = json.loads(web.check(str(FIXTURES / "coupled.zip"), "text", config_text("coupled")))
    first = web.read(job["sweep_log"])
    res = json.loads(web.sweep_log(3, 2.5, 90))
    assert res["position"] == {"x": 3.0, "y": 2.5, "heading": 90.0}
    assert web.read(job["sweep_log"]) != first
    assert "must be numbers" in json.loads(web.sweep_log("x", 1, float("nan")))["error"]


def test_download_zip(work):
    with pytest.raises(Exception, match="Build a model first"):
        web.download()
    json.loads(web.check(str(FIXTURES / "nested_chain.zip"), "starter", robot_name="Zip Bot"))
    name, data = web.download()
    assert name == "cad2ascope-Robot_Zip_Bot.zip"
    assert web.download() == (name, data)  # the same check zips to the same bytes
    z = zipfile.ZipFile(io.BytesIO(data))
    names = z.namelist()
    assert names[0] == "README.txt" and "Use Custom Assets Folder" in z.read("README.txt").decode()
    for want in (
        "advantagescope/Robot_Zip_Bot/model.glb",
        "advantagescope/Robot_Zip_Bot/config.json",
        "advantagescope/Robot_Zip_Bot/manifest.json",
        "advantagescope.yaml",
        "previews/preview_zero.png",
        "previews/sweep.wpilog",
        "report.md",
    ):
        assert want in names, want
    assert not any(n.endswith(".zip") or n.startswith("in/") for n in names)  # never the export itself
    assert {i.date_time for i in z.infolist()} == {(1980, 1, 1, 0, 0, 0)}


def test_next_check_replaces_the_last(work):
    json.loads(web.check(str(FIXTURES / "nested_chain.zip"), "starter", robot_name="First"))
    json.loads(web.check(str(FIXTURES / "coupled.zip"), "text", config_text("coupled")))
    names = zipfile.ZipFile(io.BytesIO(web.download()[1])).namelist()
    assert not any("Robot_First" in n for n in names)
    out = json.loads(web.check(str(FIXTURES / "invalid_two_parents.zip"), "starter"))
    assert "error" in out
    with pytest.raises(Exception, match="Build a model first"):
        web.download()


def test_robot_folder():
    assert web.robot_folder(config_text("coupled")) == "Robot_coupled"
    assert web.robot_folder("robot: {folder: ../../x}") == ""
    assert web.robot_folder("not: [valid") == ""


def _build_web():
    spec = importlib.util.spec_from_file_location("build_web", ROOT / "scripts" / "build-web.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tokens_style_nothing_by_themselves():
    """A page with its own look can load tokens.css alone (cad2render does), so it may hold only fonts and variables."""
    css = (ROOT / "src" / "cad2ascope" / "app_static" / "tokens.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    selectors = [s.strip() for s in re.findall(r"([^{}]+)\{", css)]
    allowed = r'@font-face|:root(\[data-tool="[a-z]+"\])?|@media \(prefers-color-scheme: dark\)'
    assert not [s for s in selectors if not re.fullmatch(allowed, s)]
    assert {"yaps", "mosim", "render"} == set(re.findall(r'data-tool="([a-z]+)"', css))


def test_site_check_page_uses_the_pyodide_engine(tmp_path):
    """The site's page is the app's page with the Pyodide engine, and every file it loads is there."""
    _build_web().check_page(tmp_path, {"commit": "abc1234"})
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "engine-local.js" not in html and '<script src="static/engine-pyodide.js"></script>' in html
    for name in (
        "app.js",
        "mechanisms.js",
        "theme.css",
        "style.css",
        "cover.svg",
        "icon.svg",
        "engine-pyodide.js",
        "worker.js",
    ):
        assert (tmp_path / "static" / name).is_file(), name
    for name in re.findall(r'(?:src|href)="(static/[^"]+)"', html):
        assert (tmp_path / name).is_file(), name
    used = []
    for css in ("theme.css", "tokens.css"):
        used += re.findall(r'url\("([^"]+)"\)', (tmp_path / "static" / css).read_text(encoding="utf-8"))
    assert "tokens.css" in used and len(used) == 6  # and the five fonts
    for name in used:
        assert (tmp_path / "static" / name).is_file(), name
    info = json.loads((tmp_path / "site-info.json").read_text(encoding="utf-8"))
    for key in ("zip", "config"):
        assert (tmp_path / info["sample"][key]).is_file()
    robots = json.loads((tmp_path / "robots.json").read_text(encoding="utf-8"))
    assert isinstance(robots, list)
    for r in robots:  # decision for Bill (web-preview-plan, decision 4): each entry needs these
        assert {"name", "repo"} <= set(r) and r["repo"].count("/") == 1


def test_page_ids_used_by_app_js_exist():
    """app.js looks elements up by id; every one it uses must be in index.html, or the page breaks."""
    static = ROOT / "src" / "cad2ascope" / "app_static"
    js = (static / "app.js").read_text(encoding="utf-8")
    html = (static / "index.html").read_text(encoding="utf-8")
    ids = set(re.findall(r'\$\("([a-z0-9-]+)"\)', js))
    missing = sorted(i for i in ids if f'id="{i}"' not in html)
    assert not missing, missing
