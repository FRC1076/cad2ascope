# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Mass, center of mass and inertia in manifest.json, checked against the point-mass oracle in expected.json."""

from __future__ import annotations

import json
import re
import shutil

import numpy as np
import pytest
import yaml

from cad2ascope import mass
from cad2ascope.build import build
from cad2ascope.config import kilograms, load_schema
from cad2ascope.errors import CadError
from cad2ascope.urdf import parse_urdf
from test_fixtures import FIXTURES, VALID

ROOT = FIXTURES.parent.parent


def _build(tmp_path, name, edit=None, config=""):
    """Build a fixture's folder, with ``edit`` applied to the URDF text and ``config`` added to its config."""
    export = tmp_path / "export"
    shutil.copytree(FIXTURES / name, export, ignore=shutil.ignore_patterns("advantagescope.yaml", "expected*"))
    if edit:
        urdf = export / "robot.urdf"
        before = urdf.read_text(encoding="utf-8")
        after = edit(before)
        assert after != before
        urdf.write_text(after, encoding="utf-8", newline="\n")
    cfg = tmp_path / "advantagescope.yaml"
    text = (FIXTURES / name / "advantagescope.yaml").read_text(encoding="utf-8")
    cfg.write_text(text + config, encoding="utf-8", newline="\n")
    folder = build(export, cfg, tmp_path / "out", repo_root=tmp_path).folder
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    return manifest, (folder / "report.md").read_text(encoding="utf-8")


def _groups(manifest):
    return [manifest["base"]["mass"], *(c["mass"] for c in manifest["components"])]


@pytest.mark.parametrize("name", VALID)
def test_mass_matches_oracle(name, tmp_path):
    manifest, _ = _build(tmp_path, name)
    exp = json.loads((FIXTURES / name / "expected.json").read_text(encoding="utf-8"))
    want = [exp["base_mass"], *(c["mass"] for c in exp["components"])]
    for got, w in zip(_groups(manifest), want, strict=True):
        assert got["mass_kg"] == pytest.approx(w["mass_kg"], abs=1e-7)
        np.testing.assert_allclose(got["center_of_mass"], w["center_of_mass"], atol=1e-7)
        np.testing.assert_allclose(got["inertia"], w["inertia"], atol=1e-7)
        assert got["parts"] == w["parts"]
        assert got["parts_without_material"] == w["parts_without_material"]
        assert got["parts_without_mass"] == 0
    assert manifest["mass"]["total_kg"] == pytest.approx(sum(w["mass_kg"] for w in want), abs=1e-7)


def test_some_fixture_combines_parts_in_one_group():
    """Without a group of several parts, the parallel axis theorem would not be tested."""
    counts = []
    for name in VALID:
        exp = json.loads((FIXTURES / name / "expected.json").read_text(encoding="utf-8"))
        counts += [exp["base_mass"]["parts"], *(c["mass"]["parts"] for c in exp["components"])]
    assert max(counts) > 1


def test_part_without_material_is_reported(tmp_path):
    manifest, report = _build(tmp_path, "coupled")
    assert manifest["mass"]["largest_without_material"] == [{"part": "wrist", "volume_m3": 0.0015}]
    assert manifest["components"][2]["mass"]["volume_without_material_m3"] == 0.0015
    assert "1 of 6 parts weigh almost nothing for their size" in report
    assert "The largest: `wrist`." in report
    assert '`"my_motor*": 1.2 lb`' in report  # what to add to the config
    assert not any("material" in w for w in manifest["warnings"])  # AdvantageScope users need not act on it


def test_parts_left_out_of_the_picture_still_have_mass(tmp_path):
    full, _ = _build(tmp_path / "a", "coupled")
    hidden, _ = _build(tmp_path / "b", "coupled", config='mesh:\n  exclude_names: ["wrist"]\n')
    assert hidden["components"][2]["triangles"] == 0
    assert hidden["mass"] == full["mass"]


# Every <inertial>, or only the ones on visible parts, which leaves the 1e-9 kg Onshape gives a mate connector.
@pytest.mark.parametrize("pattern", [r"<inertial>.*?</inertial>", r"(?<=</visual>\n)\s*<inertial>.*?</inertial>"])
def test_export_without_mass_still_builds(tmp_path, pattern):
    manifest, report = _build(tmp_path, "coupled", lambda t: re.sub(pattern, "", t, flags=re.S))
    assert manifest["base"]["mass"]["center_of_mass"] is None
    assert manifest["base"]["mass"]["inertia"] is None
    assert manifest["mass"]["total_kg"] == 0
    assert manifest["mass"]["parts_without_mass"] == 6
    assert "The export has no mass in it." in report


def test_inertia_of_a_thin_tilted_shaft_stays_possible(tmp_path):
    """Rounded to 1e-9, this one got a negative principal inertia, which physics engines refuse."""
    m, length, side = 0.0216e-3, 0.6, 0.006
    thin, wide = m * side**2 / 6, m * (side**2 + length**2) / 12
    shaft = (
        f'<inertial><mass value="{m}"/><origin xyz="0 0 0" rpy="0 0.2 0"/>'
        f'<inertia ixx="{thin}" iyy="{wide}" izz="{wide}" ixy="0" ixz="0" iyz="0"/></inertial>'
    )

    def edit(text):
        head, wrist = text.split('<link name="wrist">')
        return head + '<link name="wrist">' + re.sub(r"<inertial>.*?</inertial>", shaft, wrist, count=1, flags=re.S)

    manifest, _ = _build(tmp_path, "coupled", edit)
    principal = np.linalg.eigvalsh(manifest["components"][2]["mass"]["inertia"])
    assert principal[0] == pytest.approx(thin, rel=0.02)


GOOD = '<mass value="2"/><inertia ixx="1" iyy="1" izz="1" ixy="0" ixz="0" iyz="0"/>'


@pytest.mark.parametrize(
    "inertial",
    [
        GOOD.replace('"2"', '"-2"'),
        GOOD.replace('"2"', '"nan"'),
        GOOD.replace('"2"', '"two"'),
        GOOD.replace(' value="2"', ""),
        GOOD.replace('ixx="1"', 'ixx="-1"'),
        GOOD.replace(' iyz="0"', ""),
        GOOD + '<origin xyz="1 2"/>',
        '<mass value="2"/>',
    ],
)
def test_unusable_mass_is_ignored_not_an_error(inertial):
    def link(body):
        return parse_urdf(f'<robot name="r"><link name="a"><inertial>{body}</inertial></link></robot>').links["a"]

    assert link(GOOD).inertial.mass == 2
    assert link(inertial).inertial is None


# --------------------------------------------------------------------------------------- weights that replace the export's


def test_a_weight_in_the_config_replaces_the_exports(tmp_path):
    before, _ = _build(tmp_path / "a", "coupled")
    after, report = _build(tmp_path / "b", "coupled", config='mass:\n  parts:\n    "WRIST*": 2.5 lb\n')
    old, new = (m["components"][2]["mass"] for m in (before, after))
    assert new["mass_kg"] == pytest.approx(2.5 * 0.45359237, abs=1e-8)
    assert new["center_of_mass"] == old["center_of_mass"]
    np.testing.assert_allclose(new["inertia"], np.array(old["inertia"]) * new["mass_kg"] / old["mass_kg"], rtol=1e-4)
    assert (new["parts_with_set_mass"], new["parts_without_material"]) == (1, 0)
    assert after["mass"]["set_masses"] == [{"part": "WRIST*", "source": "config", "mass_kg": 1.133980925, "parts": 1}]
    assert after["base"]["mass"] == before["base"]["mass"]
    assert "| `WRIST*` | 1.13 kg (2.5 lb) | 1 | the robot's config |" in report
    assert "weigh almost nothing" not in report


def test_a_weight_of_zero_takes_out_a_helper_part(tmp_path):
    manifest, report = _build(tmp_path, "coupled", config='mass:\n  parts: {"wrist": 0 g}\n')
    wrist = manifest["components"][2]["mass"]
    assert (wrist["mass_kg"], wrist["center_of_mass"], wrist["parts_without_material"]) == (0, None, 0)
    assert wrist["parts_without_mass"] == 0
    assert "weigh almost nothing" not in report


def test_a_part_with_no_mass_in_the_export_gets_a_box_of_its_size(tmp_path):
    def edit(text):
        return re.sub(r"<inertial>.*?</inertial>", "", text, flags=re.S)

    manifest, _ = _build(tmp_path, "coupled", edit, 'mass:\n  parts: {"wrist": 3 kg}\n')
    exact, _ = _build(tmp_path / "x", "coupled", config='mass:\n  parts: {"wrist": 3 kg}\n')
    got, want = (m["components"][2]["mass"] for m in (manifest, exact))
    assert (got["mass_kg"], got["parts_without_mass"]) == (3, 0)
    np.testing.assert_allclose(got["center_of_mass"], want["center_of_mass"], atol=1e-6)
    np.testing.assert_allclose(got["inertia"], want["inertia"], rtol=1e-3, atol=1e-6)  # the fixture's wrist is a box


def test_a_wildcard_covers_repeats(tmp_path):
    """The report tells students to end a name with * so that it covers every copy of a part."""
    manifest, _ = _build(tmp_path, "coupled", _named("my_motor_2"), 'mass:\n  parts: {"my_motor*": 1.2 lb}\n')
    assert manifest["mass"]["set_masses"][0]["parts"] == 1


def test_a_pattern_that_matches_nothing_is_reported(tmp_path):
    manifest, report = _build(tmp_path, "coupled", config='mass:\n  parts: {"batery": 12.89 lb}\n')
    assert manifest["mass"]["unused_masses"] == ["batery"]
    assert "No part matches `batery`" in report


def _named(name):
    return lambda text: re.sub(r'"wrist"', f'"{name}"', text)


@pytest.mark.parametrize("name", ["simplified_pdh", "simplified_pdh_2", "simplified_pdh__1_", "simplified_pdh__1__3"])
def test_a_known_part_gets_its_published_weight(tmp_path, name):
    manifest, report = _build(tmp_path, "coupled", _named(name))
    assert manifest["components"][2]["mass"]["mass_kg"] == 0.517
    assert "| `REV Power Distribution Hub` | 0.517 kg (1.14 lb) | 1 | cad2ascope's list |" in report


@pytest.mark.parametrize(
    ("name", "kg"),
    [("cim_motor__1__1", 1.270058636), ("spark_max_brushless_motor_controller__2_", 0.1133), ("battery", 5.846805649)],
)
def test_the_names_in_the_2026_kitbot_are_known(tmp_path, name, kg):
    manifest, _ = _build(tmp_path, "coupled", _named(name))
    assert manifest["components"][2]["mass"]["mass_kg"] == pytest.approx(kg)


def test_a_small_battery_is_not_an_frc_battery(tmp_path, monkeypatch):
    """An FTC battery has the same name and weighs a tenth. The wrist is a 1.5 liter part, so ask for a bigger one."""
    known = mass.set_masses

    def bigger(cfg):
        weights = known(cfg)
        next(w for w in weights if w.name == "FRC battery").min_volume = 0.002
        return weights

    monkeypatch.setattr("cad2ascope.build.set_masses", bigger)
    manifest, _ = _build(tmp_path, "coupled", _named("battery"))
    assert manifest["mass"]["set_masses"] == []


def test_the_manifest_says_where_missing_weight_goes(tmp_path):
    manifest, _ = _build(tmp_path, "coupled")
    wrist = manifest["components"][2]["mass"]
    assert wrist["without_material"]["plausible_kg"] == pytest.approx(0.0015 * mass.FULL_DENSITY)
    assert wrist["without_material"]["center_of_mass"] == pytest.approx(wrist["center_of_mass"])
    scale = wrist["without_material"]["plausible_kg"] / wrist["mass_kg"]
    np.testing.assert_allclose(wrist["without_material"]["inertia"], np.array(wrist["inertia"]) * scale, rtol=1e-3)
    assert manifest["base"]["mass"]["without_material"] is None


@pytest.mark.parametrize("name", ["simplified_pdh_mount", "my_simplified_pdh", "kraken_x60_back_cap__wcp_"])
def test_a_part_named_after_a_known_one_is_left_alone(tmp_path, name):
    manifest, _ = _build(tmp_path, "coupled", _named(name))
    assert manifest["mass"]["set_masses"] == []


def test_the_config_wins_over_known_parts_and_can_turn_them_off(tmp_path):
    own, _ = _build(tmp_path / "a", "coupled", _named("simplified_pdh"), 'mass:\n  parts: {"*pdh": 600 g}\n')
    assert own["components"][2]["mass"]["mass_kg"] == 0.6
    off, _ = _build(tmp_path / "b", "coupled", _named("simplified_pdh"), "mass: {known_parts: false}\n")
    assert off["mass"]["set_masses"] == []


@pytest.mark.parametrize("weight", ["1.2", '"1.2 pounds"', '"-1 lb"', '"1.2.3 lb"', '"lb"'])
def test_a_weight_needs_a_unit(tmp_path, weight):
    with pytest.raises(CadError, match="mass.parts.wrist: .* needs a number and a unit: kg, g, lb or oz"):
        _build(tmp_path, "coupled", config=f"mass:\n  parts: {{wrist: {weight}}}\n")


def test_the_known_parts_list_is_well_formed():
    known = yaml.safe_load((ROOT / "src/cad2ascope/data/part-weights.yaml").read_text(encoding="utf-8"))
    pattern = load_schema()["properties"]["mass"]["properties"]["parts"]["additionalProperties"]["pattern"]
    names = [n for k in known for n in k["names"]]
    assert len(names) == len(set(names))
    for k in known:
        assert set(k) - {"min_liters"} == {"part", "names", "weight", "source"}
        assert re.search(pattern, k["weight"]) and 0 < kilograms(k["weight"]) < 10
        assert all(re.fullmatch(r"[a-z0-9_]+", n) for n in k["names"])
        assert k["source"].startswith("https://")
