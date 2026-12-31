# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Where the robot's wheels touch the floor, for ``manifest.json`` (docs/design-history/wheels-plan.md).

A simulator needs the wheels' height and spacing to a few millimeters. Simplifying the model turns a round wheel into a
block whose lowest corner can be a centimeter off, so this measures the parts as Onshape exported them.

Nothing in an export says which parts are wheels. This looks at the bottom slice of the chassis, where a robot that
stands on wheels has a few separate pieces, half of them on each side.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.sparse import coo_array
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from cad2ascope.config import MeshConfig
from cad2ascope.meshes import GroupMesh
from cad2ascope.reduce import kept_parts, name_match
from cad2ascope.touching import HELPER_CUBES

SLICE = 0.02  # m, the height of the slice at the bottom of the chassis
CLEARANCE = 0.004  # m that a wheel may sit above the lowest one, like the outer wheels of a tank drive
GAP = 0.06  # m, more than the two edges of one wheel are apart, less than two wheels
MIN_LENGTH = 0.04  # m, how long a wheel is where the slice ends; a corner or a bolt is shorter
CELL = 0.005  # m, points this close together count as one while they are sorted into wheels


@dataclass
class Wheels:
    lowest: float  # m, the z of the lowest point of any wheel
    positions: list[tuple[float, float]]  # x and y of each wheel's middle, front to back and then left to right


def find_wheels(chassis: GroupMesh, mesh: MeshConfig) -> Wheels | None:
    """The chassis's wheels, in robot frame at the export pose. None unless it looks like it stands on wheels.

    ``chassis`` is the base group from ``meshes.place_groups``. The parts that the model leaves out are left out here
    too, and so are Onshape's helper cubes, which older configs don't name.
    """
    parts = [p.mesh for p in kept_parts(chassis, mesh) if not name_match(p, (HELPER_CUBES,))]
    if not parts:
        return None
    bottom = min(float(p.bounds[0][2]) for p in parts)
    low = np.vstack([_slice(p.vertices, p.faces, bottom + SLICE) for p in parts if p.bounds[0][2] < bottom + SLICE])
    low = np.round(low, 9) + 0.0  # so that the last bits, which differ between computers, change nothing
    wheels = []
    for points in _pieces(low):
        least, most = points.min(axis=0), points.max(axis=0)
        if least[1] < 0 < most[1]:
            continue  # an intake's roller across the middle, or a belly pan
        if least[2] < bottom + CLEARANCE and math.hypot(*(most - least)[:2]) > MIN_LENGTH:
            x, y = (float(v) for v in np.round((least + most)[:2] / 2, 9) + 0.0)
            wheels.append((x, y, float(least[2])))
    left = sum(y > 0 for _, y, _ in wheels)
    if len(wheels) < 4 or 2 * left != len(wheels):
        return None
    return Wheels(min(z for *_, z in wheels), sorted(((x, y) for x, y, _ in wheels), reverse=True))


def _slice(vertices: np.ndarray, faces: np.ndarray, top: float) -> np.ndarray:
    """The corners below ``top``, and the points where the edges cross it."""
    v = np.asarray(vertices)
    faces = faces[(v[faces, 2] < top).any(axis=1)]
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    a, b = v[edges[:, 0]], v[edges[:, 1]]
    crossing = (a[:, 2] < top) != (b[:, 2] < top)
    a, b = a[crossing], b[crossing]
    cut = a + (b - a) * ((top - a[:, 2]) / (b[:, 2] - a[:, 2]))[:, None]
    corners = v[np.unique(faces)]
    return np.vstack([corners[corners[:, 2] < top], cut])


def _pieces(points: np.ndarray) -> list[np.ndarray]:
    """The points in groups that are at least ``GAP`` apart, seen from above."""
    cells, cell = np.unique(np.floor(points[:, :2] / CELL).astype(np.int64), axis=0, return_inverse=True)
    near = cKDTree(cells * CELL).query_pairs(GAP, output_type="ndarray")
    joined = coo_array((np.ones(len(near)), (near[:, 0], near[:, 1])), shape=(len(cells), len(cells)))
    count, piece = connected_components(joined, directed=False)
    piece = piece[cell.ravel()]
    return [points[piece == i] for i in range(count)]
