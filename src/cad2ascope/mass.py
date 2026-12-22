# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Mass, center of mass and inertia of the base model and each component (docs/design-history/mass-plan.md).

AdvantageScope does not use these. They go in manifest.json for tools that simulate the robot.

- Every part of a group counts, including the ones ``mesh.exclude_names`` and ``mesh.min_part_size_mm`` leave out of
  the picture: a screw that is not drawn still weighs something.
- Everything is in robot frame at the export pose, like the rest of the manifest. The inertia is about the group's
  own center of mass, along the robot frame's axes.
- A part with no material in Onshape is exported at a density of about 1 kg/m^3, so a 2.3 liter battery weighs 2 grams
  (seen on real exports, see the plan). It cannot be told from the file alone, so each part's mass is compared
  with the volume of its mesh.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from cad2ascope.export import Export
from cad2ascope.grouping import Model
from cad2ascope.meshes import load_cached
from cad2ascope.urdf import Link

# kg/m^3. Parts with no material come out near 1. The lightest real material seen in an export was bumper foam at 9.6.
NO_MATERIAL_DENSITY = 5.0


@dataclass
class GroupMass:
    """One group (the base model or a component), in robot frame at the export pose."""

    mass: float = 0.0  # kg
    center: np.ndarray | None = None  # m; None when nothing in the group has mass
    inertia: np.ndarray | None = None  # 3x3, kg m^2, about ``center``, along robot axes
    parts: int = 0  # links with something visible
    no_mass: list[str] = field(default_factory=list)  # parts the export gives no usable mass for
    no_material: list[tuple[str, float]] = field(default_factory=list)  # (part, volume in m^3)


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


def _combine(bodies: list[tuple[float, np.ndarray, np.ndarray]]) -> tuple[float, np.ndarray | None, np.ndarray | None]:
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


def group_masses(model: Model, export: Export) -> list[GroupMass]:
    """The base model's mass first, then each component's, in the same order as ``meshes.place_groups``."""
    out = []
    for links in [model.base_links, *(c.links for c in model.components)]:
        group = GroupMass()
        bodies = []
        for name in links:
            link = model.robot.links[name]
            inertial = link.inertial
            if inertial is not None and inertial.mass > 0:
                pose = model.link_pose(name) @ inertial.origin
                r = pose[:3, :3]
                bodies.append((inertial.mass, pose[:3, 3], r @ inertial.inertia @ r.T))
            if not link.visuals:
                continue  # a mate connector; Onshape gives it a mass of 1e-9 kg, too little to matter
            group.parts += 1
            if inertial is None or inertial.mass <= 0:
                group.no_mass.append(name)
                continue
            volume = _volume(link, export)
            if inertial.mass < NO_MATERIAL_DENSITY * volume:
                group.no_material.append((name, volume))
        group.mass, group.center, group.inertia = _combine(bodies)
        out.append(group)
    return out
