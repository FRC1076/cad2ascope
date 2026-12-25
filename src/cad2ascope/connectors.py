# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Put back the mate connectors that Onshape's export leaves off their part (docs/design-history/connectors-plan.md).

The export places some connectors on the robot, as URDF says. For others it writes where the connector is in its
part's own drawing (the frame its mesh is written in) and leaves out where that part is on the robot, so the connector
lands near the robot's root instead of on the part. Nothing in the export says which kind a connector is, so both
readings are measured against the part: the right one is on or near its surface.

Only the connectors cad2ascope uses are looked at: cameras, frames and the robot origin. A connector moves only when
one reading is clearly right. When neither is, it stays as written and a warning says so.

A connector that is off its part on purpose, near the export's root, can look exactly like a misplaced one, and then it
is moved. Nothing in the export tells the two apart, so the warning gives each distance and says what to do.

The origin places everything else, and is often meant to be off its part (on the floor, under a bellypan). So it moves
only if the robot also says so: the new place is a sensible robot origin (near the middle and the bottom of the robot)
and the old one is not. An origin that is already sensible stays.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from cad2ascope.config import Config
from cad2ascope.export import Export, frame_links
from cad2ascope.meshes import bounds_in_frame, load_cached
from cad2ascope.transforms import invert

# Meters and degrees. In twelve real exports, connectors left off their part were 150 mm or more from it as written.
SAME_M, SAME_DEG = 0.001, 0.1  # two readings this close are the same place
CLEAR_M = 0.05  # a connector moves only if this much nearer to its part...
CLEAR_RATIO = 3.0  # ...and this many times nearer
TOUCHING_M = 0.001
# A robot origin is within this fraction of the robot's size from its middle, and of its height from its bottom.
OFF_CENTER = 0.2
NEARER_FLOOR_M = 0.02


def distance_to_surface(point: np.ndarray, triangles: np.ndarray) -> float:
    """Distance from a point to the nearest of (n, 3, 3) triangles."""
    a, b, c = (triangles[:, i] - point for i in range(3))
    best = math.inf
    for p, q in ((a, b), (b, c), (c, a)):  # the edges
        d = q - p
        length2 = np.einsum("ij,ij->i", d, d)
        t = np.clip(-np.einsum("ij,ij->i", p, d) / np.where(length2 > 0, length2, 1), 0, 1)
        best = min(best, float(np.linalg.norm(p + t[:, None] * d, axis=1).min()))
    normal = np.cross(b - a, c - a)  # and the inside, where the point is straight above it
    size = np.linalg.norm(normal, axis=1)
    inside = size > 0
    for p, q in ((a, b), (b, c), (c, a)):
        inside &= np.einsum("ij,ij->i", np.cross(p, q), normal) >= 0
    if inside.any():
        best = min(best, float((np.abs(np.einsum("ij,ij->i", a, normal))[inside] / size[inside]).min()))
    return best


def _turn(a: np.ndarray, b: np.ndarray) -> float:
    """Degrees between two frames' directions."""
    return math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(a[:3, :3].T @ b[:3, :3]) - 1) / 2))))


def _same(a: np.ndarray, b: np.ndarray) -> bool:
    return bool(np.linalg.norm(a[:3, 3] - b[:3, 3]) <= SAME_M) and _turn(a, b) <= SAME_DEG


def distance_to_box(point: np.ndarray, triangles: np.ndarray) -> float:
    """Distance from a point to the box around the triangles; 0 inside it."""
    low, high = triangles.min(axis=(0, 1)), triangles.max(axis=(0, 1))
    return float(np.linalg.norm(np.maximum(0, np.maximum(low - point, point - high))))


@dataclass
class _Reading:
    """One place the connector could be, and how far that is from its part."""

    place: np.ndarray  # connector frame in the export's root frame
    surface: float
    box: float

    def clearly_beats(self, other: _Reading) -> bool:
        """This one is near the part's surface, and the other is well outside the box around the part.

        Being inside the box counts as on the part, because a connector can sit at the center of a hole or of a cube.
        """
        return other.box - self.surface >= CLEAR_M and self.surface * CLEAR_RATIO <= other.box


def _on_its_part(export: Export, link: str, world: dict[str, np.ndarray]) -> tuple[str, np.ndarray | None]:
    """What the connector's part says: ("right" | "moved" | "unclear", the other place it could be)."""
    robot = export.robot
    part = robot.links[robot.parent_joint[link].parent]
    written, as_written, others = world[link], [], []
    for visual in part.visuals:
        tri = [m.triangles for m, _color in load_cached(export, export.resolve_mesh(visual.mesh))]
        if not tri:
            continue
        triangles = np.vstack(tri) * np.asarray(visual.scale)
        placed = world[part.name] @ visual.origin
        for readings, place in ((as_written, written), (others, placed @ written)):
            point = (invert(placed) @ place)[:3, 3]
            near = distance_to_surface(point, triangles), distance_to_box(point, triangles)
            readings.append(_Reading(place, *near))
    if not others:  # the part has no shape in the export, so there is nothing to measure
        return ("right" if _same(world[part.name], np.eye(4)) else "unclear"), None
    if all(_same(written, o.place) for o in others):
        return "right", None
    here = _Reading(written, min(r.surface for r in as_written), min(r.box for r in as_written))
    there, *rest = sorted(others, key=lambda r: r.surface)
    if here.surface <= TOUCHING_M < there.surface or here.clearly_beats(there):
        return "right", there.place
    # In a part with several meshes, the connector's numbers may fit more than one of them.
    rivals = [r for r in rest if not there.clearly_beats(r) and not _same(r.place, there.place)]
    return ("moved" if there.clearly_beats(here) and not rivals else "unclear"), there.place


def _off_the_floor(export: Export, pose: np.ndarray) -> float | None:
    """How far a robot origin here would be from the robot's bottom (or its top, if Z is down).

    None if it is not a sensible origin: far from the bottom, or from the middle of the robot.
    """
    box = bounds_in_frame(export, invert(pose))
    if box is None:
        return None
    low, high = box
    size, middle = high - low, np.abs(low + high) / 2
    height = float(min(abs(low[2]), abs(high[2])))
    centered = middle[:2].max() <= OFF_CENTER * size[:2].max()
    return height if centered and height <= OFF_CENTER * size[2] else None


def _check_origin(export: Export, verdict: str, here: np.ndarray, there: np.ndarray) -> str:
    """What the part said about the origin, checked against the whole robot."""
    now, then = _off_the_floor(export, here), _off_the_floor(export, there)
    if now is None:
        return verdict if then is not None else "unclear"
    if verdict != "moved" or then is None:
        return "right"
    # Both would do. An origin on the floor under its part is what P1 asks for, so being nearer the floor settles it.
    return "right" if then - now >= NEARER_FLOOR_M else "unclear"


def repair_connectors(export: Export, config: Config) -> list[str]:
    """Fix ``export.robot`` in place, after moved_twice's repair, and return the warnings."""
    robot, origin = export.robot, config.robot.origin_frame
    names = [n for prefix in (config.cameras.frame_prefix, config.frame_prefix) for n in frame_links(robot, prefix)]
    names = [n for n in dict.fromkeys([origin, *names]) if n in robot.links]
    world = robot.world_poses()
    moved, unclear = [], []
    for name in names:
        joint = robot.parent_joint.get(name)
        if robot.links[name].visuals or joint is None or joint.movable or robot.child_joints.get(name):
            continue  # a part whose name happens to match, not a connector
        verdict, place = _on_its_part(export, name, world)
        if name == origin and verdict != "right" and place is not None:
            verdict = _check_origin(export, verdict, world[name], place)
        if verdict == "moved":
            joint.origin = invert(world[joint.parent]) @ place
            moved.append((name, float(np.linalg.norm(place[:3, 3] - world[name][:3, 3]))))
        elif verdict == "unclear":
            unclear.append((name, joint.parent, world[name], place))
    return _notes(moved, unclear, origin)


def _notes(moved: list[tuple[str, float]], unclear: list[tuple], origin: str) -> list[str]:
    notes = []
    if moved:
        many = len(moved) > 1
        check = "Check the camera views and frames in AdvantageScope."
        if any(name == origin for name, _distance in moved):
            check = f"{origin} places the whole robot, so check in the preview images that the robot stands on the floor, facing forward."
        shown = ", ".join(f"{name} by {distance * 1000:.0f} mm" for name, distance in moved)
        notes.append(
            f"Onshape's export seems to have left {len(moved)} mate connector{'s' if many else ''} off the part "
            f"{'they are' if many else 'it is'} on, so cad2ascope moved {'them' if many else 'it'} back onto the part: "
            f"{shown}. {check} If you put a connector away from its part on purpose, it is now in the wrong place: in "
            "Onshape, add it again on a part that is right at that spot, and export again."
        )
    for name, part, written, place in unclear:
        if place is None:
            why = f"Part {part!r} has no shape in the export, so there is nothing to check it against"
        else:
            off = f"{np.linalg.norm(place[:3, 3] - written[:3, 3]) * 1000:.0f} mm and {_turn(written, place):.0f}°"
            why = f"It could be off by {off}, because Onshape's export sometimes leaves a connector off its part"
        notes.append(
            f"cad2ascope cannot tell whether the mate connector {name} is in the right place. {why}. cad2ascope left it "
            "where the export says. Check it in AdvantageScope. If it is wrong, delete it in Onshape, add it again on a "
            "small part right next to it, and export again."
        )
    return notes
