# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Whether a mechanism runs into another part on its way through its limits, for the page
(docs/design-history/crash-check-plan.md).

- Each mechanism moves alone, to ``POSITIONS`` places between its limits. The others stay as exported.
- Points spread over each part's surface are moved with the part. A point counts when it is more than ``DEPTH`` inside
  another part, unless the two parts touch by design: the point was within ``CLEAR`` of that part, or inside it, in the
  export, or it is within ``ZONE`` of where the two touch in the export, as gears, belts and hubs do.
- Mechanisms that turn without limits, such as rollers, are left out.

It can miss a crash, so nothing here says that a robot is safe. The work is cut into small steps (``CrashCheck.advance``),
so the page can show what it has found so far, and stop.
"""

from __future__ import annotations

import base64
import json
import math
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from cad2ascope.errors import CadError
from cad2ascope.meshes import GroupMesh
from cad2ascope.reduce import name_match
from cad2ascope.render import Mesh, component_poses, load_glb, png_bytes, render, signal_ranges
from cad2ascope.sweep import export_values
from cad2ascope.transforms import from_config

POSITIONS = 49  # places tried between a mechanism's limits, both limits included
SPACING = 0.004  # m between the points on a part's surface, until it has MOST_POINTS
FEWEST_POINTS, MOST_POINTS = 60, 8000
DEPTH = 0.001  # m inside another part that counts as a crash
CLEAR = 0.004  # m that a point must be from the other part in the export
TOUCH = 0.0015  # m apart that counts as touching in the export
ZONE = 0.012  # m around a place where two parts touch in the export
TESTED = 40  # the deepest points of a pair that get the exact test
RED, BLUE, GHOST = (0.85, 0.1, 0.1, 1.0), (0.1, 0.35, 0.85, 1.0), (0.62, 0.6, 0.68, 0.4)


def _spread(triangles: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Points spread evenly over triangles (n, 3, 3), and the triangle of each.

    No random numbers, so the browser and a laptop use the same points.
    """
    cross = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    upto = np.cumsum(np.linalg.norm(cross, axis=1) / 2)
    area = float(upto[-1])
    n = int(np.clip(2 * area / SPACING**2, FEWEST_POINTS, MOST_POINTS))
    which = np.minimum(np.searchsorted(upto, (np.arange(n) + 0.5) / n * area), len(triangles) - 1)
    # The R2 sequence: each new point falls in the largest gap that the earlier ones left.
    u, v = ((0.5 + (np.arange(n)[:, None] + 1) * np.array([0.7548776662466927, 0.5698402909980532])) % 1.0).T
    over = u + v > 1
    u[over], v[over] = 1 - u[over], 1 - v[over]
    t = triangles[which]
    return t[:, 0] + u[:, None] * (t[:, 1] - t[:, 0]) + v[:, None] * (t[:, 2] - t[:, 0]), which


class _Solid:
    """One mesh file's triangles, in the file's own frame. Every copy of the part shares it."""

    def __init__(self, triangles: np.ndarray):
        self.triangles = triangles.astype(np.float32)
        self.box: tuple[np.ndarray, np.ndarray] | None = None

    def inside(self, points: np.ndarray) -> np.ndarray:
        maybe = np.array([self._crossed(p) for p in points], dtype=bool)
        maybe[maybe] = [self._around(p) for p in points[maybe]]
        return maybe

    def _crossed(self, p: np.ndarray) -> bool:
        """A quick look: does a straight line from the point leave the part? Two lines, in case one slips between
        triangles. ``_around`` settles a yes."""
        if self.box is None:
            self.box = self.triangles.min(axis=1), self.triangles.max(axis=1)
        low, high = self.box
        for ahead, u, v in ((2, 0, 1), (0, 1, 2)):
            at = np.flatnonzero(
                (low[:, u] <= p[u])
                & (high[:, u] >= p[u])
                & (low[:, v] <= p[v])
                & (high[:, v] >= p[v])
                & (high[:, ahead] >= p[ahead])
            )
            if not len(at):
                continue
            t = self.triangles[at].astype(float) - p
            a, b, c = t[:, 0], t[:, 1], t[:, 2]
            wa = b[:, u] * c[:, v] - b[:, v] * c[:, u]
            wb = c[:, u] * a[:, v] - c[:, v] * a[:, u]
            wc = a[:, u] * b[:, v] - a[:, v] * b[:, u]
            total = wa + wb + wc
            hit = (((wa >= 0) & (wb >= 0) & (wc >= 0)) | ((wa <= 0) & (wb <= 0) & (wc <= 0))) & (total != 0)
            hit[hit] = ((wa * a[:, ahead] + wb * b[:, ahead] + wc * c[:, ahead])[hit] / total[hit]) > 0
            if np.sign(total[hit]).sum() != 0:
                return True
        return False

    def _around(self, p: np.ndarray) -> bool:
        """The winding number: how much of the view from the point the part's surface covers. Holes in the mesh hardly
        change it, so it works for parts that aren't watertight."""
        t = self.triangles - p
        a, b, c = t[:, 0], t[:, 1], t[:, 2]
        la, lb, lc = (np.linalg.norm(x, axis=1) for x in (a, b, c))
        top = (a * np.cross(b, c)).sum(axis=1)
        bottom = la * lb * lc + (a * b).sum(axis=1) * lc + (b * c).sum(axis=1) * la + (c * a).sum(axis=1) * lb
        return bool(abs(2 * np.arctan2(top, bottom).sum()) > 2 * math.pi)


HELPER_CUBES = "origin_cube*"


@dataclass
class RobotParts:
    """What the check needs from the build: small enough to keep, so that asking for a check doesn't read the export
    again. Each mesh file is kept once, however many parts use it."""

    solids: list[_Solid] = field(default_factory=list)
    groups: list[list[tuple[str, int, np.ndarray]]] = field(default_factory=list)  # (name, solid, place), base first


def robot_parts(groups: list[GroupMesh], exclude: tuple[str, ...] = ()) -> RobotParts:
    """The placed parts (meshes.place_groups), for a check later. Parts that ``mesh.exclude_names`` leaves
    out of the model are left out here too, and so are Onshape's helper cubes, which older configs don't name."""
    kept, seen = RobotParts(), {}
    for group in groups:
        kept.groups.append([])
        out: dict[tuple[str, int], bool] = {}  # a part's first piece decides for all of them, as in reduce.py
        for part in group.parts:
            if out.setdefault(part.source, name_match(part, (*exclude, HELPER_CUBES)) is not None):
                continue
            shared = part.local is not None and part.matrix is not None
            mesh, matrix = (part.local, part.matrix) if shared else (part.mesh, np.eye(4))
            if not len(mesh.faces):
                continue
            if id(mesh) not in seen:
                seen[id(mesh)] = len(kept.solids)
                kept.solids.append(_Solid(np.asarray(mesh.vertices)[np.asarray(mesh.faces)]))
            kept.groups[-1].append((part.source[0] or part.name, seen[id(mesh)], matrix))
    return kept


class _Piece:
    """One part, in robot frame as exported."""

    def __init__(self, name: str, solid: _Solid, matrix: np.ndarray):
        self.name, self.solid, self.matrix, self.back = name, solid, matrix, np.linalg.inv(matrix)
        placed = self.triangles()
        self.low, self.high = placed.min(axis=(0, 1)), placed.max(axis=(0, 1))
        self.points, which = _spread(placed)
        t = placed[which]
        normals = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        if np.linalg.det(matrix[:3, :3]) < 0:  # a mirrored part's triangles run the other way around
            normals = -normals
        self.normals = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-18)
        self._tree: cKDTree | None = None

    @property
    def tree(self) -> cKDTree:
        if self._tree is None:
            self._tree = cKDTree(self.points)
        return self._tree

    def inside(self, points: np.ndarray) -> np.ndarray:
        return self.solid.inside(_move(points, self.back))

    def triangles(self) -> np.ndarray:
        return _move(self.solid.triangles.reshape(-1, 3).astype(float), self.matrix).reshape(-1, 3, 3)


def _move(points: np.ndarray, pose: np.ndarray) -> np.ndarray:
    return points @ pose[:3, :3].T + pose[:3, 3]


class _Group:
    """Parts that move as one, and the box around each."""

    def __init__(self, pieces: list[_Piece]):
        self.pieces = pieces
        self.low = np.array([p.low for p in self.pieces]).reshape(-1, 3)
        self.high = np.array([p.high for p in self.pieces]).reshape(-1, 3)
        pick = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], dtype=bool)
        self.corners = np.where(pick[None], self.high[:, None], self.low[:, None])  # (n, 8, 3)

    def boxes_meet(self, other: _Group, pose: np.ndarray) -> np.ndarray:
        """(n, m): whether each part's box, moved by ``pose``, could meet each of the other group's boxes."""
        corners = self.corners @ pose[:3, :3].T + pose[:3, 3]
        low, high = corners.min(axis=1), corners.max(axis=1)
        return np.all((high[:, None] >= other.low[None]) & (low[:, None] <= other.high[None]), axis=2)


def _touching(a: _Piece, b: _Piece) -> cKDTree | None:
    """The points of ``a`` that touch ``b`` in the export."""
    far, k = b.tree.query(a.points, distance_upper_bound=SPACING)
    near = np.flatnonzero(np.isfinite(far))
    k = k[near]
    level = np.abs(((a.points[near] - b.points[k]) * b.normals[k]).sum(axis=1)) < TOUCH
    return cKDTree(a.points[near[level]]) if level.any() else None


class CrashCheck:
    """One check of a built robot. ``advance`` does some of the work and returns everything found so far."""

    def __init__(self, manifest: dict, parts: RobotParts):
        self.manifest = manifest
        self.groups = [_Group([_Piece(name, parts.solids[k], at) for name, k, at in g]) for g in parts.groups]
        self.names: list[str] = manifest.get("signals") or []
        self.export = export_values(manifest)
        self.ranges = signal_ranges(manifest)
        self.start = self._poses(self.export)
        self.touch: dict[tuple[int, int], cKDTree | None] = {}
        self.skipped, self.unlimited = [], []
        self.moving = []
        for name in self.names:
            kinds = {c["type"] for c in manifest["components"] if c["signal"] == name}
            low, high = self.ranges.get(name, (0.0, 0.0))
            if name in self.ranges:
                if high - low > 1e-9:
                    self.moving.append(name)
            elif kinds == {"continuous"}:
                self.skipped.append(name)
            elif kinds:
                self.unlimited.append(name)
        self.found: dict[str, dict[tuple, dict]] = {name: {} for name in self.moving}
        self.stage = ""
        self.frame_done = self.done = False
        self._work = self._run()

    # ------------------------------------------------------------------------------------------- the search

    def _poses(self, values: list[float]) -> list[np.ndarray]:
        return [np.eye(4), *component_poses(self.manifest, values)]

    def _at(self, name: str, value: float) -> tuple[list[float], list[np.ndarray]]:
        """The signals with one mechanism moved, and how far that moves each group from the export."""
        values = list(self.export)
        values[self.names.index(name)] = float(value)
        return values, [now @ np.linalg.inv(was) for now, was in zip(self._poses(values), self.start, strict=True)]

    def _run(self) -> Iterator[None]:
        for frame in (True, False):  # against the parts that never move first: it's quick, and most crashes are there
            for k, name in enumerate(self.moving):
                against = "the frame" if frame else "the other moving parts"
                self.stage = f"Moving {name} ({k + 1} of {len(self.moving)}) against {against}"
                for value in np.linspace(*self.ranges[name], POSITIONS):
                    _, poses = self._at(name, value)
                    for i in range(1, len(self.groups)):
                        for j in [0] if frame else range(1, i):
                            yield from self._pair(name, float(value), i, j, np.linalg.inv(poses[j]) @ poses[i])
            self.frame_done = True
        self.stage = ""
        self.done = True
        self.touch.clear()

    def _pair(self, name: str, value: float, i: int, j: int, pose: np.ndarray) -> Iterator[None]:
        """Two groups, with the first moved by ``pose`` as seen from the second."""
        if np.allclose(pose, np.eye(4), atol=1e-7):
            return
        one, two, back = self.groups[i], self.groups[j], np.linalg.inv(pose)
        for x, y in np.argwhere(one.boxes_meet(two, pose) & two.boxes_meet(one, back).T):
            a, b = one.pieces[x], two.pieces[y]
            deep = max(self._into(a, b, pose), 0.0) or self._into(b, a, back)
            if deep:
                parts = self.found[name].setdefault((i, a.name, j, b.name), {"deep": 0.0, "at": [], "pieces": []})
                parts["deep"] = max(parts["deep"], deep)
                if value not in parts["at"]:
                    parts["at"].append(value)
                if (i, x, j, y) not in parts["pieces"]:
                    parts["pieces"].append((i, int(x), j, int(y)))
            yield

    def _into(self, a: _Piece, b: _Piece, pose: np.ndarray) -> float:
        """About how far ``a``, moved by ``pose``, goes into ``b``. 0 when it doesn't, or only where they always touch."""
        moved = _move(a.points, pose)
        k = np.flatnonzero(np.all((moved > b.low + DEPTH) & (moved < b.high - DEPTH), axis=1))
        if not len(k):
            return 0.0
        _, near = b.tree.query(moved[k])
        depth = ((b.points[near] - moved[k]) * b.normals[near]).sum(axis=1)
        k, depth = k[depth > DEPTH], depth[depth > DEPTH]
        if len(k):
            clear = b.tree.query(a.points[k])[0] > CLEAR
            k, depth = k[clear], depth[clear]
        if not len(k):
            return 0.0
        key = (id(a), id(b))
        if key not in self.touch:
            self.touch[key] = _touching(a, b)
        if self.touch[key] is not None:
            zone = self.touch[key]
            away = (zone.query(moved[k])[0] > ZONE) & (zone.query(a.points[k])[0] > ZONE)
            k, depth = k[away], depth[away]
        for w in np.argsort(-depth, kind="stable")[:TESTED]:
            if b.inside(moved[k[w]][None])[0] and not b.inside(a.points[k[w]][None])[0]:
                return float(depth[w])
        return 0.0

    # ------------------------------------------------------------------------------------------- the answers

    def advance(self, seconds: float = 1.0) -> dict:
        """Work for about this long, then return what is known (``report``)."""
        end = time.monotonic() + seconds
        for _ in self._work:
            if time.monotonic() >= end:
                break
        return self.report()

    def _first(self, name: str, at: list[float]) -> float:
        """The position of a crash closest to where the mechanism was exported."""
        home = self.export[self.names.index(name)]
        return min(at, key=lambda v: (abs(v - home), v))

    def report(self) -> dict:
        """Everything found so far, as plain values: signals in the robot code's units, depths in meters."""
        slides = {c["signal"]: c["type"] == "prismatic" for c in self.manifest["components"]}
        crashes = []
        for name in self.moving:
            if not self.found[name]:
                continue
            home = self.export[self.names.index(name)]
            pairs = [
                {"parts": [one, two], "deep": f["deep"], "first": self._first(name, f["at"])}
                for (_, one, _, two), f in self.found[name].items()
            ]
            pairs.sort(key=lambda p: (abs(p["first"] - home), -p["deep"], p["parts"]))
            crashes.append(
                {
                    "signal": name,
                    "slides": slides[name],
                    "exported": home,
                    "limits": list(self.ranges[name]),
                    "first": pairs[0]["first"],
                    "pairs": pairs,
                }
            )
        return {
            "done": self.done,
            "frame_done": self.frame_done,
            "stage": self.stage,
            "positions": POSITIONS,
            "checked": self.moving,
            "skipped": self.skipped,
            "unlimited": self.unlimited,
            "crashes": crashes,
        }

    def picture(self, folder: Path, name: str) -> str:
        """The robot where this mechanism first crashes, see-through, with the parts that crash there in red and blue.
        A data URL."""
        if not self.found.get(name):
            raise CadError("There is no crash to draw for that mechanism.")
        first = self._first(name, [v for f in self.found[name].values() for v in f["at"]])
        values, moved = self._at(name, first)
        meshes = _ghost(folder, self.manifest, values)
        for color, group, piece in sorted(
            {
                (color, *found[n : n + 2])
                for f in self.found[name].values()
                if first in f["at"]
                for found in f["pieces"]
                for n, color in ((0, RED), (2, BLUE))
            }
        ):
            corners = _move(self.groups[group].pieces[piece].triangles().reshape(-1, 3), moved[group])
            meshes.append(Mesh(corners, np.arange(len(corners)).reshape(-1, 3), np.array(color)))
        return "data:image/png;base64," + base64.b64encode(png_bytes(render(meshes))).decode("ascii")


def _ghost(folder: Path, manifest: dict, values: list[float]) -> list[Mesh]:
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    meshes = [Mesh(m.vertices, m.faces, np.array(GHOST)) for m in load_glb(folder / "model.glb")]
    poses = component_poses(manifest, values)
    for made, comp, pose in zip(config["components"], manifest["components"], poses, strict=True):
        put = pose @ from_config(made["zeroedRotations"], made["zeroedPosition"])
        meshes += [Mesh(_move(m.vertices, put), m.faces, np.array(GHOST)) for m in load_glb(folder / comp["file"])]
    return meshes
