# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Mass, center of mass and inertia of the base model and each component (docs/design-history/mass-plan.md).

AdvantageScope does not use these. They go in manifest.json for tools that simulate the robot.

- Every part of a group counts, including the ones ``mesh.exclude_names`` and ``mesh.min_part_size_mm`` leave out of
  the picture: a screw that is not drawn still weighs something.
- Everything is in robot frame at the export pose, like the rest of the manifest. The inertia is about the group's
  own center of mass, along the robot frame's axes.
- Weights from the config's ``mass.parts``, then from data/part-weights.yaml, replace the export's
  (docs/design-history/part-weights-plan.md).
- A part with no material in Onshape is exported at a density of about 1 kg/m^3, so a 2.3 liter battery weighs 2 grams
  (seen on real exports, see the plan). It cannot be told from the file alone, so each part's mass is compared
  with the volume of its mesh.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import PurePosixPath

import numpy as np
import trimesh
import yaml

from cad2ascope.config import MassConfig, kilograms
from cad2ascope.export import Export
from cad2ascope.grouping import Model
from cad2ascope.meshes import load_cached
from cad2ascope.urdf import Inertial, Link

# kg/m^3. Parts with no material come out near 1. The lightest real material seen in an export was bumper foam at 9.6.
NO_MATERIAL_DENSITY = 5.0
# kg/m^3. The most a part with no material plausibly weighs, for robot_numbers.py: about aluminum, and close to a
# battery (6 kg in 2.2 liters) and a CIM motor. A bumper is plywood and foam: FIRST's 2026 Kitbot draws 26 liters of
# them, which would be 70 kg of aluminum.
FULL_DENSITY = 2700.0
BUMPER_DENSITY = 300.0


@dataclass
class SetMass:
    """A weight that replaces the export's, from the config or from data/part-weights.yaml."""

    name: str  # the config's pattern, or the known part's name
    source: str  # "config" or "cad2ascope"
    mass: float  # kg, for each part
    pattern: re.Pattern
    parts: int = 0  # how many parts got it
    min_volume: float = 0.0  # m^3; a smaller part with this name is something else


@dataclass
class GroupMass:
    """One group (the base model or a component), in robot frame at the export pose."""

    mass: float = 0.0  # kg
    center: np.ndarray | None = None  # m; None when nothing in the group has mass
    inertia: np.ndarray | None = None  # 3x3, kg m^2, about ``center``, along robot axes
    parts: int = 0  # links with something visible
    no_mass: list[str] = field(default_factory=list)  # parts the export gives no usable mass for
    set_mass: int = 0  # parts whose weight came from a SetMass
    no_material: list[tuple[str, float]] = field(default_factory=list)  # (part, volume in m^3)
    # The same parts as one body, as heavy as they plausibly are: (mass, center, inertia), or None. For
    # robot_numbers.py and cad2yaps, which fill them when the robot's real weight is known.
    no_material_body: tuple[float, np.ndarray, np.ndarray] | None = None


def _volume(link: Link, export: Export) -> float:
    """Volume of a link's meshes in m^3. Never more than their bounding box, in case a mesh is not closed."""
    total = 0.0
    for visual in link.visuals:
        pieces = [mesh for mesh, _color in load_cached(export, export.resolve_mesh(visual.mesh)) if len(mesh.faces)]
        if not pieces:
            continue
        # A part is split into one piece per color, and only together do the pieces close, so add up signed volumes
        # measured from one shared point.
        lo = np.min([m.bounds[0] for m in pieces], axis=0)
        hi = np.max([m.bounds[1] for m in pieces], axis=0)
        signed = 0.0
        for m in pieces:
            a, b, c = np.moveaxis(np.asarray(m.vertices, dtype=float)[np.asarray(m.faces)] - (lo + hi) / 2, 1, 0)
            signed += float(np.einsum("ij,ij->", a, np.cross(b, c))) / 6.0
        total += min(abs(signed), float(np.prod(hi - lo))) * abs(float(np.prod(visual.scale)))
    return total


def combine(bodies: list[tuple[float, np.ndarray, np.ndarray]]) -> tuple[float, np.ndarray | None, np.ndarray | None]:
    """(mass, center, inertia about the center) of several (mass, center, inertia about its own center)."""
    mass = sum(m for m, _, _ in bodies)
    if mass <= 0:
        return 0.0, None, None
    center = sum(m * c for m, c, _ in bodies) / mass
    inertia = np.zeros((3, 3))
    for m, c, own in bodies:
        d = c - center
        inertia += own + m * (float(d @ d) * np.eye(3) - np.outer(d, d))  # parallel axis theorem
    return mass, center, (inertia + inertia.T) / 2


def set_masses(cfg: MassConfig) -> list[SetMass]:
    """The weights to use instead of the export's, in the order to try them: the team's own first."""
    out = [SetMass(p, "config", kg, re.compile(fnmatch.translate(p.lower()))) for p, kg in cfg.parts.items()]
    if cfg.known_parts:
        text = resources.files("cad2ascope").joinpath("data/part-weights.yaml").read_text(encoding="utf-8")
        for known in yaml.safe_load(text):
            # Whole names only: a Kraken pattern with a wildcard would also catch the Kraken's back cap and its mounts.
            # Onshape adds "__1_" for a name ending in (1), and "_1", "_2" to repeats.
            names = "|".join(re.escape(n) for n in known["names"])
            pattern = re.compile(rf"(?:{names})(?:__\d+_)?(?:_\d+)*")
            out.append(SetMass(known["part"], "cad2ascope", kilograms(known["weight"]), pattern))
            out[-1].min_volume = known.get("min_liters", 0) / 1000
    return out


def is_bumper(link_name: str) -> bool:
    return "bumper" in link_name.lower()


def _find(link: Link, export: Export, weights: list[SetMass]) -> SetMass | None:
    names = [link.name.lower()]
    if len(link.visuals) == 1:  # with several, one part's name must not set the weight of them all
        names.append(PurePosixPath(link.visuals[0].mesh).stem.lower())
    for w in weights:
        if any(w.pattern.fullmatch(n) for n in names) and (not w.min_volume or _volume(link, export) >= w.min_volume):
            return w
    return None


def _with_mass(link: Link, export: Export, mass: float) -> Inertial:
    """The link's mass data at a new mass: the same shape and center, so the inertia grows in proportion."""
    old = link.inertial
    if old is not None and old.mass > 0:
        return Inertial(mass, old.origin, old.inertia * (mass / old.mass))
    corners = []  # the export has nothing to scale, so use a solid box of the part's size
    for visual in link.visuals:
        for mesh, _color in load_cached(export, export.resolve_mesh(visual.mesh)):
            box = trimesh.bounds.corners(mesh.bounds) * np.asarray(visual.scale)
            corners.append(box @ visual.origin[:3, :3].T + visual.origin[:3, 3])
    lo, hi = np.min(np.vstack(corners), axis=0), np.max(np.vstack(corners), axis=0)
    origin = np.eye(4)
    origin[:3, 3] = (lo + hi) / 2
    square = (hi - lo) ** 2
    return Inertial(mass, origin, np.diag(mass / 12 * (square.sum() - square)))


def group_masses(model: Model, export: Export, weights: list[SetMass] | None = None) -> list[GroupMass]:
    """The base model's mass first, then each component's, in the same order as ``meshes.place_groups``.

    ``weights`` replace the export's masses, and count the parts they were used for.
    """
    out = []
    for links in [model.base_links, *(c.links for c in model.components)]:
        group = GroupMass()
        bodies, light = [], []
        for name in links:
            link = model.robot.links[name]
            if not link.visuals:
                continue  # a mate connector: Onshape gives it 1e-9 kg, which would hide that a group has no mass
            group.parts += 1
            inertial = link.inertial
            weight = _find(link, export, weights or [])
            if weight is not None:
                weight.parts += 1
                group.set_mass += 1
                if weight.mass == 0:
                    continue  # the team says it is not a real part
                inertial = _with_mass(link, export, weight.mass)
            if inertial is None or inertial.mass <= 0:
                group.no_mass.append(name)
                continue
            pose = model.link_pose(name) @ inertial.origin
            r = pose[:3, :3]
            bodies.append((inertial.mass, pose[:3, 3], r @ inertial.inertia @ r.T))
            if weight is None and inertial.mass < NO_MATERIAL_DENSITY * (volume := _volume(link, export)):
                group.no_material.append((name, volume))
                m, center, inertia = bodies[-1]
                full = volume * (BUMPER_DENSITY if is_bumper(name) else FULL_DENSITY)
                light.append((full, center, inertia * (full / m)))
        group.mass, group.center, group.inertia = combine(bodies)
        if light:
            group.no_material_body = combine(light)
        out.append(group)
    return out
