# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Classify joints, group links into components, and place everything in robot frame (PLAN §6.4 steps 2 to 4, 6).

- A joint listed under ``joints`` in the config is articulated and starts a component.
- Any other movable joint is frozen at its export position and merged into its parent's group (with a warning).
- Fixed joints always merge.
- Components are numbered in depth-first order from the URDF root, children visited in joint-name order.
- T0 for a component is its root link frame (the articulated joint's child frame) in robot frame at q = 0.
- Robot frame is the origin connector's frame, turned 180 degrees about its +X axis when the connector's +Z points
  down in the export (most of the robot below it). See ``origin_is_flipped``.
"""

from __future__ import annotations

import difflib
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from cad2ascope.config import Config, JointConfig
from cad2ascope.errors import CadError, Warnings
from cad2ascope.export import onshape_notes
from cad2ascope.transforms import invert
from cad2ascope.urdf import Joint, Robot

UNITS_FOR = {"revolute": "rad", "continuous": "rad", "prismatic": "m"}
# Rx(pi), written out exactly so a flipped connector gives the same numbers as an upright one.
FLIP = np.diag([1.0, -1.0, -1.0, 1.0])
# Below this fraction of the robot's height, the gap between "above" and "below" the connector is too close to call.
FLIP_MARGIN = 0.1
Heights = tuple[float, float] | None  # (z_min, z_max) of the visible parts in the origin frame
DEFAULT_PART_NAME = re.compile(r"^(part|part studio|mate connector|revolute|slider|fastened)[ _]*\d+", re.IGNORECASE)


@dataclass
class Component:
    index: int
    joint: Joint
    config: JointConfig
    links: list[str]  # root link first, then the rest of the group in tree order
    parent: int | None  # component index of the parent link's group, None = base model
    T0: np.ndarray  # root link frame in robot frame at q = 0

    @property
    def root_link(self) -> str:
        return self.joint.child

    @property
    def file(self) -> str:
        return f"model_{self.index}.glb"


def _warn_no_shared_range(components: list[Component], warnings: Warnings) -> None:
    """Joints on one signal move only where all of their limits allow it. Warn when that leaves no range at all."""
    by_signal: dict[str, list[tuple[str, float, float]]] = {}
    for comp in components:
        j, c = comp.joint, comp.config
        if j.type == "continuous" or j.lower is None or j.upper is None or j.lower >= j.upper:
            continue
        offset = math.radians(c.zero_offset_deg or 0.0) + (c.zero_offset_m or 0.0)  # only one of the two is set
        a, b = sorted(limit / (c.direction * c.ratio) + offset for limit in (j.lower, j.upper))
        by_signal.setdefault(c.signal, []).append((j.name, a, b))
    for sig, ranges in by_signal.items():
        if len(ranges) > 1 and max(r[1] for r in ranges) >= min(r[2] for r in ranges) - 1e-9:
            warnings.add(
                f"{', '.join(r[0] for r in ranges)} share the signal {sig}, but their mate limits leave no range in which "
                "they can all move. If one of them moves the opposite way in Onshape, change its direction in the "
                "config (Reverse on the cad2ascope page). Otherwise fix the mate limits in Onshape."
            )


@dataclass
class Model:
    """Everything the writers and code generator need, in robot frame."""

    robot: Robot
    config: Config
    robot_from_world: np.ndarray
    base_links: list[str]
    components: list[Component]
    frozen: list[Joint]
    group_of: dict[str, int | None]  # link -> component index, None = base
    warnings: Warnings = field(default_factory=Warnings)
    origin_flipped: bool = False  # the connector's +Z pointed down, so robot frame is it turned over about +X
    _world: dict[str, np.ndarray] = field(default_factory=dict)

    def link_pose(self, link: str) -> np.ndarray:
        """Link frame in robot frame at the export pose (every joint at q = 0)."""
        return self.robot_from_world @ self._world[link]


def _suggest(name: str, options: list[str]) -> str:
    close = difflib.get_close_matches(name, options, n=1, cutoff=0.6)
    return f" Did you mean {close[0]!r}?" if close else ""


def _is_helper(link: str, robot: Robot) -> bool:
    """An invisible link Onshape inserts between the joints of a Planar, Cylindrical, Parallel or Ball mate."""
    if robot.links[link].visuals:
        return False
    up = robot.parent_joint.get(link)
    down = robot.child_joints.get(link, [])
    return up is not None and up.movable and any(j.movable for j in down)


def _in_multi_joint_mate(joint: Joint, robot: Robot) -> bool:
    return _is_helper(joint.child, robot) or _is_helper(joint.parent, robot)


def _check_listed_joint(name: str, jc: JointConfig, joint: Joint | None, robot: Robot, cfg: Config) -> list[str]:
    src = cfg.source
    if joint is None:
        movable = [j.name for j in robot.joints.values() if j.movable]
        return [
            f"{name} is listed in {src} but there is no mate with that name in the export.{_suggest(name, movable)} "
            "Check the mate name in Onshape, or remove it from the config."
        ]
    problems = []
    if joint.type in ("fixed", "floating", "planar"):
        problems.append(
            f"{name} is a {joint.onshape_kind} mate. Change it to Revolute or Slider in Onshape, or remove it from {src}."
        )
        return problems
    if _in_multi_joint_mate(joint, robot):
        problems.append(
            f"{name} comes from a mate that Onshape exports as several joints (Planar, Cylindrical, Parallel, or "
            "Ball), so it cannot be animated reliably. AdvantageScope can only turn a part about one axis (Revolute) or "
            "slide it along one axis (Slider). Change it to a Revolute or Slider mate in Onshape."
        )
        return problems
    units = cfg.signals[jc.signal]
    want = UNITS_FOR[joint.type]
    if units != want:
        kind = "turns, so its signal must be in rad" if want == "rad" else "slides, so its signal must be in m"
        problems.append(
            f"{name} {kind}, but signal {jc.signal!r} is in {units}. Use a different signal, or fix its units."
        )
    if jc.zero_offset_deg is not None and joint.type == "prismatic":
        problems.append(f"{name} is a Slider, so use zero_offset_m instead of zero_offset_deg.")
    if jc.zero_offset_m is not None and joint.type != "prismatic":
        problems.append(f"{name} is a Revolute, so use zero_offset_deg instead of zero_offset_m.")
    return problems


def origin_is_flipped(heights: Heights, origin: str, warnings: Warnings) -> bool:
    """Whether the origin connector's +Z points down, from the robot's lowest and highest points in its frame.

    A robot stands on the floor and rises from it, so with +Z up most of it is above the connector: z_max > -z_min.
    When the two are within FLIP_MARGIN of the robot's height, leave the frame alone and warn. Only the 180 degree
    case is handled: a sideways Z or a backward X cannot be told from the geometry (PLAN §4 C2).
    """
    if heights is None:
        return False
    z_min, z_max = heights
    if abs(z_max + z_min) < FLIP_MARGIN * (z_max - z_min):
        warnings.add(
            f"{origin} is near the middle of the robot's height, so cad2ascope cannot tell whether its Z axis points "
            f"up or down, and left it as it is. In Onshape, put the {origin} mate connector on the floor plane at the "
            "center of the frame, with the blue Z arrow pointing up. AdvantageScope uses this connector to place the robot "
            "on the field."
        )
        return False
    return -z_min > z_max


def check_names(robot: Robot, cfg: Config) -> None:
    """Raise CadError if the joints or the origin in the config don't fit the export. Reads no meshes."""
    problems: list[str] = []
    for name, jc in cfg.joints.items():
        problems += _check_listed_joint(name, jc, robot.joints.get(name), robot, cfg)
    if problems:
        raise CadError(
            f"{len(problems)} problem(s) with the joints in {cfg.source}:\n" + "\n".join(f"  - {p}" for p in problems)
        )

    origin = cfg.robot.origin_frame
    if origin not in robot.links:
        raise CadError(
            f"The robot origin frame {origin!r} is not in the export. Add a mate connector named {origin} on the "
            "drivetrain, at the center of the frame on the floor plane, +X toward the front and +Z up. AdvantageScope "
            "uses this connector to place the robot on the field. "
            "If it is there, check that it is not on a suppressed part in the export configuration. If it is inside a "
            "subassembly, export with 'Export rigid subassemblies as a single link' turned off."
        )


def build_model(robot: Robot, cfg: Config, heights: Heights | Callable[[], Heights] = None) -> Model:
    """Group the robot into a base model and components. Raises CadError for anything the student must fix.

    ``heights`` is (z_min, z_max) of every visible part in the origin frame (meshes.heights_in_frame), or a function
    returning it. A function is called only after the joint and origin checks, so a problem in the config is
    reported before any mesh is read. With heights, an origin connector whose +Z points down is turned over; without
    them (bare-URDF unit tests), no check is made.
    """
    check_names(robot, cfg)
    warnings = Warnings()
    origin = cfg.robot.origin_frame
    world = robot.world_poses()
    for note in onshape_notes(robot, origin):
        warnings.add(note)
    flipped = origin_is_flipped(heights() if callable(heights) else heights, origin, warnings)
    robot_from_world = invert(world[origin])
    if flipped:
        robot_from_world = FLIP @ robot_from_world

    articulated = set(cfg.joints)
    group_of: dict[str, int | None] = {robot.root: None}
    components: list[Component] = []
    frozen: list[Joint] = []
    for j in robot.walk():
        if j.name in articulated:
            idx = len(components)
            components.append(
                Component(idx, j, cfg.joints[j.name], [j.child], group_of[j.parent], robot_from_world @ world[j.child])
            )
            group_of[j.child] = idx
        else:
            group_of[j.child] = group_of[j.parent]
            g = group_of[j.child]
            if g is not None:
                components[g].links.append(j.child)
            if j.movable:
                frozen.append(j)
    base_links = [name for name, g in group_of.items() if g is None]
    # group_of was filled in walk order, and base_links preserves it.

    if group_of.get(origin) is not None:
        comp = components[group_of[origin]]
        raise CadError(
            f"The origin frame {origin!r} is on a moving mechanism ({comp.joint.name}). "
            "Move the mate connector to the drivetrain, which never moves relative to the robot."
        )

    unlisted_j = [j for j in frozen if j.name.startswith("j_")]
    others = [j for j in frozen if not j.name.startswith("j_")]
    for j in unlisted_j:  # probably forgotten, so name each one
        warnings.add(
            f"Mate {j.name} can move in Onshape but is not listed under joints in {cfg.source}, so it is frozen "
            "where it was exported. Add it under joints to make it move."
        )
    if 0 < len(others) <= 5:
        for j in others:
            warnings.add(
                f"Mate {j.name!r} ({j.onshape_kind}) can move in Onshape but is not a j_ mate, so it is frozen where it "
                "was exported. To make it move, rename it with a j_ prefix and add it under joints."
            )
    elif others:
        shown = ", ".join(j.name for j in others[:4])
        warnings.add(
            f"{len(others)} joints can move in Onshape but are frozen where they were exported, because they are not "
            f"j_ mates (for example {shown}). That is expected for mates you do not animate. "
            "The full list is in manifest.json under frozen_joints."
        )

    for comp in components:
        j = comp.joint
        if j.mimic is None:
            continue
        leader = cfg.joints.get(j.mimic.joint)
        if leader is None:
            warnings.add(
                f"{j.name} is linked by a relation to {j.mimic.joint}, which is not listed under joints. "
                f"Check that {j.name}'s signal and ratio still describe how it moves."
            )
            continue
        if leader.signal != comp.config.signal:
            warnings.add(
                f"{j.name} is linked by a relation to {j.mimic.joint} but uses a different signal "
                f"({comp.config.signal!r} vs {leader.signal!r}). Use the same signal if one motor drives both."
            )
            continue
        expected = j.mimic.multiplier * leader.ratio * leader.direction
        actual = comp.config.ratio * comp.config.direction
        if not math.isclose(expected, actual, rel_tol=1e-6, abs_tol=1e-9):
            warnings.add(
                f"{j.name}: the Onshape relation says it moves {j.mimic.multiplier:g} times {j.mimic.joint}, "
                f"but the config gives ratio {actual:g} against {j.mimic.joint}'s {leader.ratio * leader.direction:g}. "
                "Check the ratios. Each ratio is measured against the part the joint is mated to, not the drivetrain: in a "
                "two-stage elevator with the carriage mated to stage 1, both stages use 0.5."
            )
        if j.mimic.offset != 0:
            warnings.add(
                f"{j.name}: the Onshape relation has an offset of {j.mimic.offset:g}, which cad2ascope ignores."
            )

    for comp in components:
        j = comp.joint
        if j.type == "continuous" or j.lower is None or j.upper is None:
            if j.type != "continuous":
                warnings.add(
                    f"{j.name} has no mate limits. Set limits on the mate in Onshape; the previews and the sweep log use them "
                    "to show how far the mechanism moves."
                )
        elif j.lower > j.upper:
            warnings.add(f"{j.name} has its lower limit above its upper limit. Fix the mate limits in Onshape.")
        elif not (j.lower - 1e-9 <= 0.0 <= j.upper + 1e-9):
            warnings.add(
                f"{j.name} was exported outside its own mate limits. Put the robot in the ascope_zero position before "
                "creating the Version: the ascope_zero Named Position is where the robot code calls every mechanism zero."
            )

    _warn_no_shared_range(components, warnings)

    if not components:
        warnings.add(f"No joints are listed in {cfg.source}, so the whole robot is one solid model.")

    default_named = [n for n, link in robot.links.items() if link.visuals and DEFAULT_PART_NAME.match(n)]
    if default_named:
        shown = ", ".join(default_named[:5]) + (" ..." if len(default_named) > 5 else "")
        warnings.add(
            f"{len(default_named)} part(s) still have default names ({shown}). Give them clear names in Onshape so "
            "reports are readable."
        )

    return Model(robot, cfg, robot_from_world, base_links, components, frozen, group_of, warnings, flipped, world)
