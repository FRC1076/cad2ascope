# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Write AdvantageScope's config.json and cad2ascope's manifest.json (PLAN §6.4 step 8).

Numbers are rounded to 1e-9 (meters and degrees) so files are stable across runs and platforms; that is far below
anything visible and well inside the 1e-6 m tolerance in PLAN §10.1.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from cad2ascope import __version__
from cad2ascope.cameras import Camera, Frame
from cad2ascope.grouping import Model
from cad2ascope.mass import GroupMass, SetMass
from cad2ascope.reduce import MeshStats, ReducedGroup
from cad2ascope.transforms import to_config, zeroed_config
from cad2ascope.wheels import Wheels

DIGITS = 9
# kg m^2. A thin shaft can have an inertia near 1e-9, and rounding there can make its matrix impossible.
INERTIA_DIGITS = 12


def _num(x: float) -> float:
    v = round(float(x), DIGITS)
    return 0.0 if v == 0 else v  # no "-0.0" in the files


def _rotations(seq) -> list[dict]:
    return [{"axis": s["axis"], "degrees": _num(s["degrees"])} for s in seq]


def _matrix(m) -> list[list[float]]:
    return [[_num(v) for v in row] for row in m]


def _inertia(m) -> list[list[float]] | None:
    return None if m is None else [[round(float(v), INERTIA_DIGITS) + 0.0 for v in row] for row in m]


def _mass(group: GroupMass) -> dict:
    """A group's mass for manifest.json. ``center_of_mass`` and ``inertia`` are null when nothing in it has mass."""
    light = group.no_material_body
    return {
        "mass_kg": _num(group.mass),
        "center_of_mass": None if group.center is None else [_num(v) for v in group.center],  # robot frame, m
        "inertia": _inertia(group.inertia),  # kg m^2, about center_of_mass
        "parts": group.parts,
        "parts_with_set_mass": group.set_mass,
        "parts_without_mass": len(group.no_mass),
        "parts_without_material": len(group.no_material),
        "volume_without_material_m3": _num(sum(v for _, v in group.no_material)),
        # Where the robot's missing weight probably is, and the most of it that plausibly fits there.
        "without_material": light
        and {
            "plausible_kg": _num(light[0]),
            "center_of_mass": [_num(v) for v in light[1]],
            "inertia": _inertia(light[2]),
        },
    }


def _mass_summary(masses: list[GroupMass], weights: list[SetMass]) -> dict:
    light = sorted((p for g in masses for p in g.no_material), key=lambda p: (-round(p[1], DIGITS), p[0]))
    return {
        "total_kg": _num(sum(g.mass for g in masses)),
        "parts": sum(g.parts for g in masses),
        "parts_without_mass": sum(len(g.no_mass) for g in masses),
        "parts_without_material": len(light),
        "largest_without_material": [{"part": name, "volume_m3": _num(v)} for name, v in light[:10]],
        "set_masses": [
            {"part": w.name, "source": w.source, "mass_kg": _num(w.mass), "parts": w.parts} for w in weights if w.parts
        ],
        "unused_masses": [w.name for w in weights if w.source == "config" and not w.parts],
    }


def config_json(model: Model, cameras: list[Camera]) -> dict:
    """AdvantageScope config.json. Geometry is already in robot frame, so robot-level rotations/position are identity."""
    cams = []
    for cam in cameras:
        rot, pos = to_config(cam.T)
        cams.append(
            {
                "name": cam.name,
                "rotations": _rotations(rot),
                "position": [_num(v) for v in pos],
                "resolution": [int(cam.resolution[0]), int(cam.resolution[1])],
                "fov": _num(cam.fov_deg),
            }
        )
    comps = []
    for comp in model.components:
        rot, pos = zeroed_config(comp.T0)
        comps.append({"zeroedRotations": _rotations(rot), "zeroedPosition": [_num(v) for v in pos]})
    return {
        "name": model.config.robot.name,
        "isFTC": model.config.robot.ftc,
        "disableSimplification": False,
        "rotations": [],
        "position": [0.0, 0.0, 0.0],
        "cameras": cams,
        "components": comps,
    }


def manifest_json(
    model: Model,
    cameras: list[Camera],
    frames: list[Frame],
    groups: list[ReducedGroup],
    sizes: dict[str, int],
    masses: list[GroupMass],
    weights: list[SetMass],
    source_name: str,
    source_sha256: str,
    mesh_stats: MeshStats | None = None,
    onshape_source: dict | None = None,
    wheels: Wheels | None = None,
) -> dict:
    """Record of what made this model. No timestamps, so an unchanged input gives an unchanged file."""
    cfg = model.config
    by_file = {g.file: g for g in groups}
    base = by_file["model.glb"]
    return {
        "tool": "cad2ascope",
        "tool_version": __version__,
        "source": {
            "input": source_name,
            "sha256": source_sha256,
            "onshape_url": cfg.robot.onshape_url,
            "configuration": cfg.robot.configuration,
            "version": cfg.robot.version,
            "onshape": onshape_source,
        },
        "robot": {
            "name": cfg.robot.name,
            "folder": cfg.robot.folder,
            "origin_frame": cfg.robot.origin_frame,
            "ftc": cfg.robot.ftc,  # the sweep log and drive use the FTC field
        },
        # True when the origin connector's +Z pointed down and cad2ascope turned robot frame over (not a warning).
        "origin_flipped": model.origin_flipped,
        "signals": list(cfg.signals),
        "wpilib": cfg.codegen.wpilib,  # the season, so `cad2ascope sweep-log` can find the field's center
        "base": {
            "file": base.file,
            "links": base.links,
            "source_triangles": base.source_triangles,
            "triangles": base.triangles,
            "bytes": sizes[base.file],
            "mass": _mass(masses[0]),
        },
        "components": [
            {
                "index": c.index,
                "file": c.file,
                "joint": c.joint.name,
                "type": c.joint.type,
                "signal": c.config.signal,
                "ratio": c.config.ratio,
                "direction": c.config.direction,
                # in signal units: meters for sliders, radians for revolutes (config gives degrees)
                "zero_offset": (
                    float(c.config.zero_offset_m or 0.0)
                    if c.joint.type == "prismatic"
                    else math.radians(c.config.zero_offset_deg or 0.0)
                ),
                "parent_component": c.parent,
                "axis": [_num(v) for v in c.joint.axis],
                "limits": [c.joint.lower, c.joint.upper] if c.joint.type != "continuous" else None,
                "T0": _matrix(c.T0),
                "links": c.links,
                "source_triangles": by_file[c.file].source_triangles,
                "triangles": by_file[c.file].triangles,
                "bytes": sizes[c.file],
                "mass": _mass(mass),
            }
            for c, mass in zip(model.components, masses[1:], strict=True)
        ],
        "frozen_joints": [j.name for j in model.frozen],
        "camera_view_axis": cfg.cameras.view_axis,
        "cameras": [
            {
                "name": cam.name,
                "link": cam.link,
                "component": cam.component,
                "resolution": list(cam.resolution),
                "fov_written": _num(cam.fov_deg),
                "hfov_true": _num(cam.hfov_deg),
                "source": cam.source,
                "T": _matrix(cam.T),
            }
            for cam in cameras
        ],
        "frames": [{"name": f.name, "link": f.link, "component": f.component, "T": _matrix(f.T)} for f in frames],
        "triangles_total": sum(g.triangles for g in groups),
        "mesh": mesh_stats.as_dict() if mesh_stats else None,
        # Measured before the meshes are simplified, for simulators (wheels.py). null: no wheels found.
        "wheels": {
            "lowest": _num(wheels.lowest),
            "positions": [[_num(v) for v in xy] for xy in wheels.positions],
        }
        if wheels
        else None,
        "mass": _mass_summary(masses, weights),  # for simulators; AdvantageScope does not use mass (mass.py)
        "warnings": list(model.warnings),
    }


def write_json(path: Path, data: dict, *, ascii_only: bool = True) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=ascii_only) + "\n", encoding="utf-8", newline="\n")
