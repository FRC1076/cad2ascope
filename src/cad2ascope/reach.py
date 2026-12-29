# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""How far the robot reaches past its frame and how tall it gets, for the page (docs/design-history/reach-plan.md).

- The frame is the outline, seen from above, of the parts that never move, at the height of the bumpers. Bumpers are
  left out, because FRC measures from the frame (2026 rules R101 and R105).
- Reach is measured level with the floor, from that outline to the farthest point of any part.
- Every mechanism that carries a part is moved through its limits together with the others that carry it, so this is
  the farthest the CAD allows. Robot code may never go there.

Only convex hulls are kept: the farthest point of a part from a convex outline, and its highest point, are always
corners of the part's hull.
"""

from __future__ import annotations

import base64
import itertools
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull, QhullError

from cad2ascope.errors import CadError
from cad2ascope.mass import is_bumper
from cad2ascope.meshes import GroupMesh
from cad2ascope.render import draw_pose, signal_ranges
from cad2ascope.sweep import export_values, read_manifest

INCH = 0.0254
BUMPER_ZONE = (2.5 * INCH, 5.75 * INCH)  # above the floor (2026 rule R405)
SMALL = 0.25 * INCH  # rivets and bolt heads this far past the frame don't count (2026 rule R101)
SIDES = {"front": (1, 0), "back": (-1, 0), "left": (0, 1), "right": (0, -1)}
STEPS = {1: 73, 2: 37, 3: 13, 4: 7, 5: 5}  # tries per mechanism, by how many mechanisms carry the part
MOST = 7  # with more mechanisms than STEPS lists, the first look tries 3 places for this many of them
ROUNDS = 14  # each round of the closer look halves the step
ANGLES = np.linspace(0, 2 * math.pi, 72, endpoint=False)  # directions tried in the first look
SAME = 1e-9  # m
SHOWS = 0.1 * INCH  # the smallest change that the page shows


@dataclass
class Shape:
    """The corners of the robot's parts, in robot frame at the export pose."""

    fixed: np.ndarray  # (n, 3): the parts that never move, without the bumpers
    top: float  # the highest point of anything that never moves, bumpers too
    frame: np.ndarray  # (n, 2): the frame's outline, counterclockwise. Empty when nothing fixed is visible
    at_bumpers: bool  # False when no fixed part is at the height of the bumpers, so the outline is of all of them
    parts: list[np.ndarray] = field(default_factory=list)  # (n, 3) for each component
    answers: dict = field(default_factory=dict)  # the last search (_answers), so a new limit doesn't repeat it


def _corners(points: np.ndarray) -> np.ndarray:
    """The corners of the points' convex hull (all the points when they are too few or flat)."""
    points = np.asarray(points, dtype=float)
    if len(points) <= points.shape[1] + 1:
        return points
    try:
        return points[ConvexHull(points).vertices]
    except QhullError:
        return np.unique(points, axis=0)


def _between(mesh, low: float, high: float) -> np.ndarray:
    """The corners, seen from above, of the part of a mesh between two heights."""
    v = np.asarray(mesh.vertices, dtype=float)
    f = np.asarray(mesh.faces)
    if not len(f) or v[:, 2].max() < low or v[:, 2].min() > high:
        return np.zeros((0, 2))
    found = [v[(v[:, 2] >= low) & (v[:, 2] <= high), :2]]
    a, b = v[f].reshape(-1, 3), v[f[:, [1, 2, 0]]].reshape(-1, 3)  # every edge
    for z in (low, high):
        cut = (a[:, 2] < z) != (b[:, 2] < z)
        p, q = a[cut], b[cut]
        share = ((z - p[:, 2]) / (q[:, 2] - p[:, 2]))[:, None]
        found.append((p + share * (q - p))[:, :2])
    return _corners(np.vstack(found))


def robot_shape(groups: list[GroupMesh], ftc: bool = False) -> Shape:
    """The corners of the placed parts (meshes.place_groups), with the frame found among those that never move."""
    fixed = [p for p in groups[0].parts if len(p.mesh.faces)]
    frame_parts = [p for p in fixed if not is_bumper(p.source[0])]
    slices = [] if ftc else [_between(p.mesh, *BUMPER_ZONE) for p in frame_parts]
    outline = np.vstack([np.zeros((0, 2)), *slices])
    at_bumpers = _is_area(outline)
    if not at_bumpers:
        outline = np.vstack([np.zeros((0, 2)), *(np.asarray(p.mesh.vertices)[:, :2] for p in frame_parts)])
    frame = _corners(outline) if _is_area(outline) else np.zeros((0, 2))

    def hull(parts) -> np.ndarray:
        points = [_corners(np.asarray(p.mesh.vertices)) for p in parts if len(p.mesh.vertices)]
        return _corners(np.vstack(points)) if points else np.zeros((0, 3))

    return Shape(
        fixed=hull(frame_parts),
        top=max((float(np.asarray(p.mesh.vertices)[:, 2].max()) for p in fixed), default=0.0),
        frame=frame,
        at_bumpers=at_bumpers,
        parts=[hull(g.parts) for g in groups[1:]],
    )


def _is_area(points: np.ndarray) -> bool:
    if len(points) < 3:
        return False
    try:
        return ConvexHull(points).volume > 1e-6  # m^2: in two dimensions, "volume" is the area
    except QhullError:
        return False


def _past(points: np.ndarray, outline: np.ndarray) -> np.ndarray:
    """How far each point (seen from above) is outside a convex, counterclockwise outline. 0 inside it."""
    a = outline
    d = np.roll(outline, -1, axis=0) - a
    rel = points[:, None, :] - a[None]
    along = np.clip((rel * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-18), 0, 1)
    away = np.linalg.norm(rel - along[..., None] * d, axis=-1).min(axis=1)
    inside = (d[:, 0] * rel[..., 1] - d[:, 1] * rel[..., 0] >= 0).all(axis=1)
    return np.where(inside, 0.0, away)


# ------------------------------------------------------------------------------------------------- moving the parts


def _motions(comp: dict, values: np.ndarray) -> np.ndarray:
    """What a joint does to everything it carries, in robot frame, for each value of its signal: (n, 4, 4)."""
    q = float(comp["direction"]) * float(comp["ratio"]) * (values - float(comp.get("zero_offset", 0.0)))
    t0 = np.array(comp["T0"], dtype=float)
    axis = t0[:3, :3] @ np.array(comp["axis"], dtype=float)
    axis /= np.linalg.norm(axis) or 1.0
    out = np.tile(np.eye(4), (len(q), 1, 1))
    if comp["type"] == "prismatic":
        out[:, :3, 3] = q[:, None] * axis
        return out
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    turn = np.eye(3) + np.sin(q)[:, None, None] * k + (1 - np.cos(q))[:, None, None] * (k @ k)
    out[:, :3, :3] = turn
    out[:, :3, 3] = t0[:3, 3] - turn @ t0[:3, 3]
    return out


class _Chain:
    """One component, the joints that carry it, and the signals that move it."""

    def __init__(self, manifest: dict, index: int, ranges: dict[str, tuple[float, float]], export: list[float]):
        comps, names = manifest["components"], manifest.get("signals") or []
        self.joints = []
        k = index
        while k is not None:
            self.joints.insert(0, comps[k])
            k = comps[k]["parent_component"]
        self.export = export
        self.names = names
        self.moving = [i for i, n in enumerate(names) if n in ranges and any(c["signal"] == n for c in self.joints)]
        self.ranges = [ranges[names[i]] for i in self.moving]

    def poses(self, tries: np.ndarray) -> np.ndarray:
        """Where each row of ``tries`` (one value for each moving signal) puts the component: (n, 4, 4)."""
        out = np.tile(np.eye(4), (len(tries), 1, 1))
        for c in self.joints:
            i = self.names.index(c["signal"]) if c["signal"] in self.names else None
            if i in self.moving:
                values = tries[:, self.moving.index(i)]
            else:
                values = np.full(len(tries), 0.0 if i is None else self.export[i])
            out = out @ _motions(c, values)
        return out

    def first_tries(self) -> np.ndarray:
        n = len(self.moving)
        if n == 0:
            return np.zeros((1, 0))
        steps = STEPS.get(n)
        if steps:
            axes = [np.linspace(lo, hi, steps) for lo, hi in self.ranges]
        else:  # the rest wait at the export pose, and the closer look moves them
            axes = [
                np.linspace(lo, hi, 3) if k < MOST else np.array([self.export[i]])
                for k, (i, (lo, hi)) in enumerate(zip(self.moving, self.ranges, strict=True))
            ]
        start = np.clip([self.export[i] for i in self.moving], *np.array(self.ranges).T)
        return np.vstack([start, np.array(list(itertools.product(*axes)))])

    def farthest(self, points: np.ndarray, rough, exact) -> tuple[float, np.ndarray]:
        """The largest ``exact`` value over every pose, and the signals there.

        ``rough`` measures many poses at once to find where to look. ``exact`` measures one.
        """
        tries = self.first_tries()
        poses = self.poses(tries)
        block = max(1, 60_000 // max(len(points), 1))
        scores = np.concatenate([rough(points, poses[i : i + block]) for i in range(0, len(poses), block)])
        spans = np.array([hi - lo for lo, hi in self.ranges])
        best, at = -math.inf, tries[0]
        for k in np.argsort(-scores, kind="stable")[:4]:  # more than one, in case the first look misled
            value, here = exact(points, poses[k]), tries[k]
            step = spans / (STEPS.get(len(spans), 3) - 1)
            for _ in range(ROUNDS if len(spans) else 0):
                near = np.repeat(here[None], 2 * len(spans), axis=0)
                for i in range(len(spans)):
                    near[2 * i, i] = max(here[i] - step[i], self.ranges[i][0])
                    near[2 * i + 1, i] = min(here[i] + step[i], self.ranges[i][1])
                found = [exact(points, t) for t in self.poses(near)]
                j = int(np.argmax(found))
                if found[j] > value + SAME:
                    value, here = found[j], near[j]
                else:
                    step = step / 2
            if value > best + SAME:
                best, at = value, here
        return best, at

    def all_signals(self, moving: np.ndarray) -> list[float]:
        out = [float(v) for v in self.export]
        for i, v in zip(self.moving, moving, strict=True):
            out[i] = float(v)
        return out


def _moved(points: np.ndarray, pose: np.ndarray) -> np.ndarray:
    return points @ pose[:3, :3].T + pose[:3, 3]


def _farther(directions: np.ndarray, limits: np.ndarray):
    """(rough, exact) for the farthest any point goes past ``limits`` along any of ``directions`` (n, 3)."""

    def rough(points, poses):
        turned = np.einsum("di,nij->ndj", directions, poses[:, :3, :3])  # each direction, in the part's own frame
        far = (turned @ points.T).max(axis=2) + poses[:, :3, 3] @ directions.T
        return (far - limits).max(axis=1)

    def exact(points, pose):
        return float(rough(points, pose[None])[0])

    return rough, exact


# --------------------------------------------------------------------------------------------------------- the check


def _ranges(manifest: dict) -> tuple[dict[str, tuple[float, float]], list[str], list[str]]:
    """How far to move each signal, the joints that can't be moved because the CAD gives no usable limits, and the
    signals that turn without limits."""
    ranges, still, free = signal_ranges(manifest), [], []
    for name, e in zip(manifest.get("signals") or [], export_values(manifest), strict=True):
        comps = [c for c in manifest["components"] if c["signal"] == name]
        if name in ranges or not comps:
            continue
        if all(c["type"] == "continuous" for c in comps):  # it turns without limits, so try one full turn
            free.append(name)
            ranges[name] = (e, e + 2 * math.pi / min(abs(float(c["ratio"])) or 1.0 for c in comps))
        else:
            still += [c["joint"] for c in comps]
    return ranges, still, free


def _number(value, what: str) -> float | None:
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = math.nan
    if not (math.isfinite(v) and v > 0):
        raise CadError(f"The {what} must be a number above 0.")
    return v


def _frame(shape: Shape, length: float | None, width: float | None) -> np.ndarray:
    if (length is None) != (width is None):
        raise CadError("Type both the frame's length and its width, or leave both empty to use the CAD's.")
    if length is not None:
        x, y = length / 2, width / 2
        return np.array([[x, y], [-x, y], [-x, -y], [x, -y]])
    if not len(shape.frame):
        raise CadError("cad2ascope can't find the robot's frame in the CAD. Type the frame's length and width.")
    return shape.frame


class _Search:
    """The largest reach, height and distance past each side, part by part, so that nothing is searched twice."""

    def __init__(self, manifest: dict, shape: Shape, frame: np.ndarray, ranges: dict, export: list[float]):
        self.manifest, self.shape, self.ranges, self.export = manifest, shape, ranges, export
        ways = np.column_stack([np.cos(ANGLES), np.sin(ANGLES), np.zeros(len(ANGLES))])
        rough_past, _ = _farther(ways, (frame @ ways[:, :2].T).max(axis=0))

        def past(points, pose):
            return float(_past(_moved(points, pose)[:, :2], frame).max())

        self.measures = {
            "reach": (rough_past, past),
            "height": _farther(np.array([[0.0, 0.0, 1.0]]), np.zeros(1)),
        }
        for name, way in SIDES.items():
            limit = np.array([(frame @ np.array(way, dtype=float)).max()])
            self.measures[name] = _farther(np.array([[*way, 0.0]]), limit)
        self.parts = [i for i, points in enumerate(shape.parts) if len(points)]
        self.carriers = {i: {c["signal"] for c in _Chain(manifest, i, ranges, export).joints} for i in self.parts}
        self.known: dict[tuple, tuple[float, list[float]]] = {}
        self.exported: dict[tuple, float] = {}
        self.fixed = {what: self._fixed(what) for what in self.measures}

    def _fixed(self, what: str) -> float:
        """The value of the parts that never move, and at least 0."""
        if what == "height":
            return self.shape.top
        points = self.shape.fixed
        return max(0.0, self.measures[what][1](points, np.eye(4))) if len(points) else 0.0

    def _chain(self, i: int, held: frozenset) -> _Chain:
        return _Chain(self.manifest, i, {n: r for n, r in self.ranges.items() if n not in held}, self.export)

    def at_export(self, i: int, what: str) -> float:
        if (i, what) not in self.exported:
            chain = self._chain(i, frozenset())
            here = chain.poses(np.array([[self.export[k] for k in chain.moving]]))[0]
            self.exported[i, what] = self.measures[what][1](self.shape.parts[i], here)
        return self.exported[i, what]

    def farthest(self, i: int, what: str, held=()) -> tuple[float, list[float]]:
        """A component's largest value, and the signals there, with the signals in ``held`` left at the export pose."""
        key = (i, what, frozenset(held) & self.carriers[i])  # a signal that doesn't carry it can't change it
        if key not in self.known:
            chain = self._chain(i, key[2])
            value, at = chain.farthest(self.shape.parts[i], *self.measures[what])
            self.known[key] = value, chain.all_signals(at)
        return self.known[key]

    def most(self, what: str) -> tuple[float, list[float]]:
        best = self.fixed[what], self.export
        for i in self.parts:
            for found in ((self.at_export(i, what), self.export), self.farthest(i, what)):
                if found[0] > best[0] + SAME:
                    best = found
        return best

    def changes(self, names: list[str], answers: dict[str, float]) -> bool:
        """Whether an answer gets smaller by more than SHOWS when the signals in ``names`` stay at the export pose.

        Only a part that is about as far as the answer can keep it there, so the others are not searched again.
        """
        for what, answer in answers.items():
            enough = answer - SHOWS
            if any(self.at_export(i, what) >= enough for i in self.parts):  # it may be exported outside its limits
                continue
            near = [i for i in self.parts if self.farthest(i, what)[0] >= enough]
            near.sort(key=lambda i: len(self.carriers[i].intersection(names)))  # those it doesn't carry are known
            if self.fixed[what] < enough and not any(self.farthest(i, what, names)[0] >= enough for i in near):
                return True
        return False


def _answers(manifest: dict, shape: Shape, frame: np.ndarray) -> dict:
    """Everything that takes a search. It depends on the robot and the frame, and not on the limits, so the last one is
    kept: a student who changes a limit doesn't wait."""
    key = (frame.tobytes(), json.dumps([manifest.get("signals"), manifest["components"]]))
    if key in shape.answers:
        return shape.answers[key]
    ranges, still, free = _ranges(manifest)
    search = _Search(manifest, shape, frame, ranges, export_values(manifest))
    found = {what: search.most(what) for what in search.measures}
    answers = {what: value for what, (value, _) in found.items()}
    start = {w: max([search.fixed[w], *(search.at_export(i, w) for i in search.parts)]) for w in ("reach", "height")}
    turned = [] if not free or not search.changes(free, answers) else free
    if len(turned) > 1:  # either of two could give the same answer: then neither matters alone, so name both
        turned = [n for n in free if search.changes([n], answers)] or free
    shape.answers.clear()
    shape.answers[key] = {
        "start": start,
        "reach": found["reach"],
        "height": found["height"],
        "sides": {n: answers[n] for n in SIDES},
        "stuck_out": [n for n in SIDES if search.fixed[n] > SMALL],  # by parts that never move
        "still": still,
        "turned": turned,
    }
    return shape.answers[key]


def reach(manifest: dict, shape: Shape, options: dict | None = None) -> dict:
    """The page's Reach and height section, as plain values: meters, and signals in the robot code's units.

    ``options`` can have the frame's ``length`` and ``width``, for a frame centered on the robot's origin, and the
    limits ``max_reach``, ``max_height`` and ``max_perimeter``. All are meters, and all can be left out.

    Raises CadError when an option is not usable, or there is no frame to measure from.
    """
    options = options or {}
    length = _number(options.get("length"), "frame's length")
    width = _number(options.get("width"), "frame's width")
    limits = {
        key: _number(options.get(key), words)
        for key, words in (
            ("max_reach", "limit for reach"),
            ("max_height", "limit for height"),
            ("max_perimeter", "limit for the distance around the frame"),
        )
    }
    frame = _frame(shape, length, width)
    export = export_values(manifest)
    signals = manifest.get("signals") or []
    found = _answers(manifest, shape, frame)
    start, sides = found["start"], found["sides"]

    around = float(np.linalg.norm(np.roll(frame, -1, axis=0) - frame, axis=1).sum())
    size = np.ptp(frame, axis=0)
    slides = {c["signal"]: c["type"] == "prismatic" for c in manifest["components"]}

    def pose(values: list[float]) -> dict:
        moved = [
            {"signal": n, "value": float(v), "slides": slides.get(n, False)}
            for n, v, e in zip(signals, values, export, strict=True)
            if abs(v - e) > 1e-6
        ]
        return {"signals": [float(v) for v in values], "moved": moved}

    def within(value: float, key: str, spare: float = 0.0) -> bool | None:
        return None if limits[key] is None else value <= limits[key] + spare + SAME

    return {
        "frame": {
            "length": float(size[0]),
            "width": float(size[1]),
            "around": around,
            "typed": length is not None,
            "ok": within(around, "max_perimeter"),
        },
        "start": {
            "reach": start["reach"],
            "reach_ok": start["reach"] <= SMALL + SAME,
            "height": start["height"],
            "height_ok": within(start["height"], "max_height"),
        },
        "reach": {
            "distance": found["reach"][0],
            "ok": within(found["reach"][0], "max_reach"),
            **pose(found["reach"][1]),
        },
        "height": {
            "distance": found["height"][0],
            "ok": within(found["height"][0], "max_height"),
            **pose(found["height"][1]),
        },
        "sides": dict(sides),
        "ftc": bool((manifest.get("robot") or {}).get("ftc")),
        "warnings": _warnings(
            manifest,
            shape,
            length is not None,
            found["still"],
            [n for n, far in sides.items() if far > SMALL],
            found["stuck_out"],
            found["turned"],
        ),
    }


def _warnings(
    manifest: dict, shape: Shape, typed: bool, still: list[str], past: list[str], fixed: list[str], turned: list[str]
) -> list[str]:
    """``past`` is every side the robot can reach past, and ``fixed`` the ones where a part that never moves does.
    ``turned`` is every signal without limits whose full turn changes an answer."""
    out = []
    ftc = (manifest.get("robot") or {}).get("ftc")
    if not typed and not ftc and not shape.at_bumpers:
        out.append(
            "No fixed part is at the height of the bumpers, so the frame is the outline of every part that doesn't move. "
            "Check its size below, or type the real one."
        )
    if still:
        out.append(
            f"{', '.join(still)} stayed where the export has {'it' if len(still) == 1 else 'them'}, because the CAD gives "
            "no usable limits. Set limits on the mate in Onshape, then export again."
        )
    if turned:
        one = len(turned) == 1
        out.append(
            f"{_and(turned)} {'has' if one else 'have'} no limits in the CAD, so this tried a full turn. Set limits on the "
            f"mate in Onshape if {'it' if one else 'they'} can't do that."
        )
    if fixed and not ftc:
        check = "Check the frame size you typed, or move" if typed else "Move"
        out.append(
            f"Parts that never move stick out past the frame's {_and(fixed)}. Robot code can't pull them in. {check} those "
            "parts in the CAD."
        )
    if len(past) > 1 and set(past) - set(fixed) and not ftc:
        out.append(
            f"The robot can reach past its {_and(past)}. The 2026 rules allowed only one side at a time, so make sure the "
            "robot code moves mechanisms past only one side at a time."
        )
    return out


def _and(names: list[str]) -> str:
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def picture_of(folder: Path, signals) -> str:
    """A picture of the robot with every signal at the given value, as a data URL."""
    count = len(read_manifest(folder).get("signals") or [])
    try:
        values = [float(v) for v in signals]
    except (TypeError, ValueError):
        values = []
    if len(values) != count or not all(math.isfinite(v) for v in values):
        raise CadError("The robot's position isn't usable. Build the model again.")
    return "data:image/png;base64," + base64.b64encode(draw_pose(folder, values)).decode("ascii")
