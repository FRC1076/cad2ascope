# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The preview pictures: drawn exactly as the simpler, slower method in raster_reference.py draws them."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import raster_reference
from cad2ascope import render
from cad2ascope.build import build
from test_fixtures import FIXTURES, INDEX

VALID = [f["name"] for f in INDEX if f["valid"]]


def _build(name: str, out: Path) -> Path:
    return build(FIXTURES / f"{name}.zip", FIXTURES / name / "advantagescope.yaml", out, FIXTURES / name).folder


def test_hard_triangles_match_the_old_method():
    assert raster_reference.differences() == []


def test_small_blocks_change_nothing(monkeypatch):
    """A big robot is drawn in many blocks. Tiny ones put block edges everywhere, even inside one triangle."""
    monkeypatch.setattr(render, "BLOCK", 5000)
    assert raster_reference.differences() == []


@pytest.mark.parametrize("name", VALID)
def test_robots_match_the_old_method(name, tmp_path, monkeypatch):
    folder = _build(name, tmp_path)

    def pictures(out: Path) -> dict[str, bytes]:
        render.render_folder(folder, out, 480, 360, turntable=out / "turntable.png")
        return {p.name: p.read_bytes() for p in sorted(out.glob("*.png"))}

    new = pictures(tmp_path / "new")
    monkeypatch.setattr(render, "_rasterize", raster_reference.rasterize)
    assert new == pictures(tmp_path / "old")


@pytest.mark.parametrize("name", ["prismatic", "coupled"])
def test_a_limit_of_zero_reuses_the_zero_picture(name, tmp_path, monkeypatch):
    """A lift that starts at 0 looks the same at its lowest limit as with everything at zero, also when it moves
    several joints and another joint has a zero offset. The picture still gets its own file for the report."""
    folder = _build(name, tmp_path)
    ranges = render.signal_ranges(json.loads((folder / "manifest.json").read_text(encoding="utf-8")))
    at_zero = {
        f"preview_{n}_{k}.png" for n, r in ranges.items() for k, v in zip(("min", "max"), r, strict=True) if v == 0
    }
    assert at_zero

    drawn = []
    real = render.render
    monkeypatch.setattr(render, "render", lambda *a: drawn.append(1) or real(*a))
    result = render.render_folder(folder, tmp_path / "png", 160, 120)
    files = {p.file: (tmp_path / "png" / p.file).read_bytes() for p in result.previews}
    assert len(files) == 1 + 2 * len(ranges)
    assert len(drawn) == len(files) - len(at_zero)
    assert {f for f, png in files.items() if png == files["preview_zero.png"]} == at_zero | {"preview_zero.png"}
