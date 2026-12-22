# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Mass, center of mass and inertia in manifest.json, checked against the point-mass oracle in expected.json."""

from __future__ import annotations

import json
import re
import shutil

import numpy as np
import pytest

from cad2ascope.build import build
from cad2ascope.urdf import parse_urdf
from test_fixtures import FIXTURES, VALID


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
    assert "1 of 4 parts weigh almost nothing for their size" in report
    assert "The largest: `wrist`." in report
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
    assert manifest["mass"]["parts_without_mass"] == 4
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
