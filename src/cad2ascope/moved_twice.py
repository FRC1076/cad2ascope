# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Put back the subassemblies that Onshape's export moves twice (docs/design-history/moved-twice-plan.md).

Onshape can export a whole subassembly as one link with many meshes. Usually the meshes are placed in the link's own
frame, as URDF says. In some exports they are already placed in the robot's frame, and the link's frame then moves
them a second time, so the part lands far from where it belongs. The meshes are right, so the repair cancels the frame.

How a moved link is told from a good one:

- In a good link, the link's frame sits on or next to its own part. In a moved one, the meshes are far from that frame,
  but lie much nearer to the spot where the frame is on the robot, because they already hold robot positions.
- Being near could be chance. So the link, or another copy of the same subassembly, must also be right next to that
  spot, or land off the robot as exported and on it when moved once.
- A subassembly as big as the robot is never far from its own frame. It counts as moved only if it lands off the robot,
  would land on it when moved once, and the same export has moved another link.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import replace

import numpy as np
import trimesh

from cad2ascope.export import Export
from cad2ascope.meshes import load_cached
from cad2ascope.transforms import invert
from cad2ascope.urdf import Link

# Meters. In six real exports, good links were 0 from their own frame, and moved ones 0.20 or more.
FAR = 0.05
NEAR = 0.10
MIN_PARTS = 20  # parts with one mesh needed to say where the robot is


def _corners(link: Link, export: Export) -> np.ndarray | None:
    """Corners of the boxes around the link's meshes, in the frame its meshes are written in."""
    out = []
    for visual in link.visuals:
        for mesh, _color in load_cached(export, export.resolve_mesh(visual.mesh)):
            box = trimesh.bounds.corners(mesh.bounds) * np.asarray(visual.scale)
            out.append(box @ visual.origin[:3, :3].T + visual.origin[:3, 3])
    return np.vstack(out) if out else None


def _apply(t: np.ndarray, points: np.ndarray) -> np.ndarray:
    return points @ t[:3, :3].T + t[:3, 3]


def _gap(point: np.ndarray, corners: np.ndarray) -> float:
    """Distance from a point to the box around ``corners``; 0 inside it."""
    return float(np.linalg.norm(np.maximum(0, np.maximum(corners.min(axis=0) - point, point - corners.max(axis=0)))))


def _robot_box(export: Export, world: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray] | None:
    """The box that holds nearly all the parts with one mesh, which are placed right. None if there are too few."""
    middles = []
    for name, link in export.robot.links.items():
        if len(link.visuals) == 1 and (corners := _corners(link, export)) is not None:
            middles.append(_apply(world[name], corners).mean(axis=0))
    if len(middles) < MIN_PARTS:
        return None
    return np.percentile(middles, 2, axis=0) - FAR, np.percentile(middles, 98, axis=0) + FAR


def _moved_links(export: Export, world: dict[str, np.ndarray]) -> list[str]:
    """The links that are moved twice, in file order."""
    robot = export.robot
    several = {
        name: corners
        for name, link in robot.links.items()
        if name != robot.root and len(link.visuals) > 1 and (corners := _corners(link, export)) is not None
    }
    own = {name: _gap(np.zeros(3), c) for name, c in several.items()}
    on_robot = {name: _gap(world[name][:3, 3], c) for name, c in several.items()}
    # Far from its own frame, and at least twice as near to where that frame is on the robot.
    suspects = [n for n in several if own[n] > FAR and on_robot[n] < own[n] / 2]
    if not suspects:
        return []
    box = _robot_box(export, world)

    def off_the_robot(corners: np.ndarray) -> bool:
        middle = corners.mean(axis=0)
        return box is not None and bool(((middle < box[0]) | (middle > box[1])).any())

    def lands_off(name: str) -> bool:
        return off_the_robot(_apply(world[name], several[name])) and not off_the_robot(several[name])

    # Being near could be chance, so one of the copies must also be next to its frame, or land off the robot.
    copies = defaultdict(list)
    for n in suspects:
        copies[_meshes(robot.links[n])].append(n)
    moved = {n for same in copies.values() if any(on_robot[n] < NEAR or lands_off(n) for n in same) for n in same}
    if moved:
        moved |= {n for n in several if own[n] <= FAR and on_robot[n] < NEAR and lands_off(n)}
    return [n for n in several if n in moved]


def _meshes(link: Link) -> tuple[str, ...]:
    return tuple(sorted(v.mesh for v in link.visuals))


def _in_own_frame(link: Link, pose: np.ndarray) -> Link:
    """The link with its meshes and center of mass turned from robot coordinates into its own frame."""
    back = invert(pose)
    inertial = link.inertial and replace(link.inertial, origin=back @ link.inertial.origin)
    return Link(link.name, [replace(v, origin=back @ v.origin) for v in link.visuals], inertial)


def repair_moved_twice(export: Export) -> list[str]:
    """Fix ``export.robot`` in place, and return a warning that says what was moved (or nothing)."""
    robot = export.robot
    world = robot.world_poses()
    moved = _moved_links(export, world)
    for name in moved:
        robot.links[name] = _in_own_frame(robot.links[name], world[name])
    if not moved:
        return []
    many = len(moved) > 1
    return [
        f"Onshape's export put {len(moved)} subassembl{'ies' if many else 'y'} in the wrong place ({_shown(moved)}). "
        f"cad2ascope moved {'them' if many else 'it'} back, so nothing needs to change in Onshape. "
        f"Check {'them' if many else 'it'} in the preview images."
    ]


def _shown(names) -> str:
    """A few names, with copies of one subassembly (``block__1___1_``, ``block__2___1_``) counted instead of listed."""
    count: dict[str, int] = {}
    for n in names:
        base = re.sub(r"(_+\d+_*)+$", "", n) or n
        count[base] = count.get(base, 0) + 1
    shown = [repr(b) + (f" x{k}" if k > 1 else "") for b, k in count.items()]
    return ", ".join(shown[:5]) + (" ..." if len(shown) > 5 else "")
