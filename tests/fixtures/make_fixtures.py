# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Generate synthetic URDF fixtures for cad2ascope tests.

Each fixture is a folder with robot.urdf, meshes/*.glb (colored boxes), a team
config (advantagescope.yaml), and, for valid fixtures, expected.json. The same
folder is also zipped, because the converter's input is a zip.

expected.json is computed here by plain matrix products, independently of the
converter, so it works as a test oracle:
  - component order (depth-first from the root, children sorted by joint name)
  - T0 for each component: its root link frame in ROBOT frame at q = 0
  - zeroed transform = inverse(T0)
  - camera and frame transforms in robot frame
  - frozen joints (movable but not listed in the config)
  - mass, center of mass and inertia of the base and each component
  - whether the origin connector is upside down (origin_flipped): then robot
    frame is the connector frame turned 180 degrees about its +X axis

Confirmed on a real export (2026-12-01, Phase 0 A6): Onshape mate connectors
arrive as empty links named after the connector (a tiny <inertial>, no
<visual>), attached to their part by a fixed joint. Onshape names that joint
after the connector too; frame() adds a _frame suffix, which does not matter
because cad2ascope finds frames by link name.

Run:  uv run python tests/fixtures/make_fixtures.py   (needs numpy, trimesh)
"""

from __future__ import annotations

import json
import math
import shutil
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import trimesh

HERE = Path(__file__).parent
ZIP_DATE = (2026, 1, 1, 0, 0, 0)


# ---------------------------------------------------------------- math helpers


def rpy_matrix(r: float, p: float, y: float) -> np.ndarray:
    """URDF rpy: fixed-axis roll about X, then pitch about Y, then yaw about Z."""
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return rz @ ry @ rx


def transform(xyz=(0, 0, 0), rpy=(0, 0, 0)) -> np.ndarray:
    t = np.eye(4)
    t[:3, :3] = rpy_matrix(*rpy)
    t[:3, 3] = xyz
    return t


def num(x: float) -> str:
    """Shortest text that reads back as the same float, so the URDF matches expected.json exactly."""
    return repr(float(x))


def fmt(v) -> str:
    return " ".join(num(x) for x in v)


# ---------------------------------------------------------------- model


@dataclass
class Link:
    name: str
    box: tuple[float, float, float] | None = None  # size in meters, None = no visual
    box_xyz: tuple[float, float, float] = (0, 0, 0)  # visual origin in link frame
    color: tuple[int, int, int, int] = (128, 128, 128, 255)
    density: float = 300.0  # kg/m^3 of the box; about 1 is what Onshape writes for a part with no material
    inertial_rpy: tuple[float, float, float] = (0.3, -0.5, 0.8)  # Onshape sometimes turns the inertia's axes


@dataclass
class Joint:
    name: str
    kind: str  # fixed | revolute | prismatic | continuous
    parent: str
    child: str
    xyz: tuple = (0, 0, 0)
    rpy: tuple = (0, 0, 0)
    axis: tuple = (0, 0, 1)
    limits: tuple | None = None  # (lower, upper)
    mimic: tuple | None = None  # (joint, multiplier, offset)


@dataclass
class Fixture:
    name: str
    description: str
    links: list[Link] = field(default_factory=list)
    joints: list[Joint] = field(default_factory=list)
    config: str = ""
    expect_error: str | None = None  # substring the converter's error must mention
    expect_flip: bool = False  # ascope_origin's +Z points down, so the converter must turn robot frame over
    expect_warning: str | None = None  # substring one of the converter's warnings must contain

    def link(self, *a, **k):
        self.links.append(Link(*a, **k))

    def joint(self, *a, **k):
        self.joints.append(Joint(*a, **k))

    def frame(self, name: str, parent: str, xyz=(0, 0, 0), rpy=(0, 0, 0)):
        """A mate connector: an empty link on a fixed joint, as Onshape exports it (Phase 0 A6)."""
        self.link(name)
        self.joint(f"{name}_frame", "fixed", parent, name, xyz, rpy)


# ---------------------------------------------------------------- writers


def box_inertial(ln: Link) -> tuple[float, np.ndarray]:
    """Mass of a solid box, and its inertia about its center along the turned axes of ``inertial_rpy``."""
    x, y, z = ln.box
    m = ln.density * x * y * z
    own = np.diag([y * y + z * z, x * x + z * z, x * x + y * y]) * m / 12
    r = rpy_matrix(*ln.inertial_rpy)
    return m, r.T @ own @ r


def inertial_lines(m: float, xyz, rpy, i: np.ndarray) -> list[str]:
    names = {"ixx": i[0, 0], "ixy": i[0, 1], "ixz": i[0, 2], "iyy": i[1, 1], "iyz": i[1, 2], "izz": i[2, 2]}
    return [
        "    <inertial>",
        f'      <mass value="{num(m)}"/>',
        f'      <origin xyz="{fmt(xyz)}" rpy="{fmt(rpy)}"/>',
        "      <inertia " + " ".join(f'{k}="{num(v)}"' for k, v in names.items()) + "/>",
        "    </inertial>",
    ]


def write_urdf(fx: Fixture, out: Path) -> None:
    lines = ['<?xml version="1.0"?>', f'<robot name="{fx.name}">']
    for ln in fx.links:
        lines.append(f'  <link name="{ln.name}">')
        if ln.box:
            lines += [
                "    <visual>",
                f'      <origin xyz="{fmt(ln.box_xyz)}" rpy="0 0 0"/>',
                f'      <geometry><mesh filename="meshes/{ln.name}.glb"/></geometry>',
                "    </visual>",
            ]
            m, i = box_inertial(ln)
            lines += inertial_lines(m, ln.box_xyz, ln.inertial_rpy, i)
        else:  # what Onshape writes for a mate connector (Phase 0 A6)
            lines += inertial_lines(1e-9, (0, 0, 0), (0, 0, 0), np.eye(3) * 4e-14)
        lines.append("  </link>")
    for j in fx.joints:
        lines.append(f'  <joint name="{j.name}" type="{j.kind}">')
        lines.append(f'    <parent link="{j.parent}"/>')
        lines.append(f'    <child link="{j.child}"/>')
        lines.append(f'    <origin xyz="{fmt(j.xyz)}" rpy="{fmt(j.rpy)}"/>')
        if j.kind != "fixed":
            lines.append(f'    <axis xyz="{fmt(j.axis)}"/>')
        if j.limits:
            lines.append(f'    <limit lower="{num(j.limits[0])}" upper="{num(j.limits[1])}" effort="0" velocity="0"/>')
        if j.mimic:
            lines.append(f'    <mimic joint="{j.mimic[0]}" multiplier="{num(j.mimic[1])}" offset="{num(j.mimic[2])}"/>')
        lines.append("  </joint>")
    lines.append("</robot>")
    (out / "robot.urdf").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_meshes(fx: Fixture, out: Path) -> None:
    md = out / "meshes"
    md.mkdir(exist_ok=True)
    for ln in fx.links:
        if not ln.box:
            continue
        mesh = trimesh.creation.box(extents=ln.box)
        mesh.visual.face_colors = np.tile(np.array(ln.color, dtype=np.uint8), (len(mesh.faces), 1))
        mesh.metadata["name"] = ln.name
        mesh.export(md / f"{ln.name}.glb")


def expected(fx: Fixture) -> dict:
    """Independent oracle: FK at q = 0 by walking joint origins."""
    children: dict[str, list[Joint]] = {}
    parent_of: dict[str, Joint] = {}
    for j in fx.joints:
        children.setdefault(j.parent, []).append(j)
        parent_of[j.child] = j
    root = next(ln.name for ln in fx.links if ln.name not in parent_of)

    world: dict[str, np.ndarray] = {root: np.eye(4)}
    order: list[str] = []

    import yaml  # local import: only needed when generating

    cfg = yaml.safe_load(fx.config)
    articulated = set(cfg.get("joints", {}))

    def walk(link: str) -> None:
        for j in sorted(children.get(link, []), key=lambda jj: jj.name):
            world[j.child] = world[link] @ transform(j.xyz, j.rpy)
            if j.name in articulated:
                order.append(j.name)
            walk(j.child)

    walk(root)

    origin_name = cfg["robot"]["origin_frame"]
    robot_from_world = np.linalg.inv(world[origin_name])

    # Cross-check the fixture's expect_flip flag against the box corners: upside down if more of the robot is below
    # the connector than above it, and too close to call within 10% of the robot's height.
    heights = []
    for ln in fx.links:
        if ln.box:
            corners = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]) * ln.box / 2
            pts = (robot_from_world @ world[ln.name] @ transform(ln.box_xyz))[:3] @ np.vstack([corners.T, np.ones(8)])
            heights += list(pts[2])
    z_min, z_max = min(heights), max(heights)
    close = abs(z_max + z_min) < 0.1 * (z_max - z_min)
    assert fx.expect_flip == (not close and -z_min > z_max), f"{fx.name}: expect_flip disagrees with the geometry"
    if fx.expect_flip:
        robot_from_world = np.diag([1.0, -1.0, -1.0, 1.0]) @ robot_from_world

    def in_robot(name: str) -> list[list[float]]:
        return np.round(robot_from_world @ world[name], 9).tolist()

    # Mass oracle: replace each solid box by 8 equal point masses at +-size/(2 sqrt 3), which have exactly the box's
    # mass, center and inertia, and sum over points. No inertia tensor is rotated and no parallel axis theorem used,
    # so it shares no formula with the converter (nor with box_inertial, which writes the URDF).
    group_of = {root: -1}

    def assign(link: str) -> None:
        for j in sorted(children.get(link, []), key=lambda jj: jj.name):
            group_of[j.child] = order.index(j.name) if j.name in articulated else group_of[link]
            assign(j.child)

    assign(root)

    def group_mass(g: int) -> dict:
        pts, ms, light = [], [], 0
        for ln in fx.links:
            if group_of[ln.name] != g or not ln.box:
                continue
            light += ln.density < 5
            corners = np.array([[a, b, c] for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]) * ln.box
            local = corners / (2 * math.sqrt(3)) + np.array(ln.box_xyz)
            pts.append((np.hstack([local, np.ones((8, 1))]) @ (robot_from_world @ world[ln.name]).T)[:, :3])
            ms.append(np.full(8, ln.density * math.prod(ln.box) / 8))
        p, m = np.vstack(pts), np.concatenate(ms)
        com = m @ p / m.sum()
        x, y, z = (p - com).T
        i = [
            [m @ (y * y + z * z), -m @ (x * y), -m @ (x * z)],
            [-m @ (x * y), m @ (x * x + z * z), -m @ (y * z)],
            [-m @ (x * z), -m @ (y * z), m @ (x * x + y * y)],
        ]
        return {
            "mass_kg": round(float(m.sum()), 9),
            "center_of_mass": np.round(com, 9).tolist(),
            "inertia": np.round(i, 9).tolist(),
            "parts": len(ms),
            "parts_without_material": light,
        }

    movable = {j.name for j in fx.joints if j.kind != "fixed"}
    joint_by_name = {j.name: j for j in fx.joints}
    comps = []
    for i, jn in enumerate(order):
        j = joint_by_name[jn]
        t0 = robot_from_world @ world[j.child]
        comps.append(
            {
                "index": i,
                "joint": jn,
                "type": j.kind,
                "child_link": j.child,
                "T0": np.round(t0, 9).tolist(),
                "zeroed": np.round(np.linalg.inv(t0), 9).tolist(),
                "axis_in_child_frame": list(j.axis),
                "mass": group_mass(i),
            }
        )
    cam_prefix = cfg.get("cameras", {}).get("frame_prefix", "cam_")
    frm_prefix = cfg.get("frames", {}).get("frame_prefix", "frame_")
    return {
        "root_link": root,
        "origin_flipped": fx.expect_flip,
        "origin_too_close_to_call": bool(close),
        "base_mass": group_mass(-1),
        "components": comps,
        "frozen_joints": sorted(movable - articulated),
        "cameras": {ln.name[len(cam_prefix) :]: in_robot(ln.name) for ln in fx.links if ln.name.startswith(cam_prefix)},
        "frames": {ln.name[len(frm_prefix) :]: in_robot(ln.name) for ln in fx.links if ln.name.startswith(frm_prefix)},
        "note": "4x4 matrices, row-major, meters. ROBOT frame = origin_frame (+X front, +Y left, +Z up, floor plane).",
    }


# ---------------------------------------------------------------- fixtures

BASE_CFG = """\
robot:
  name: "{name}"
  folder: Robot_{name}
  origin_frame: ascope_origin
"""


def base(fx: Fixture, origin_xyz=(0.05, -0.02, -0.1), origin_rpy=(0, 0, math.pi / 2)) -> None:
    """Drivetrain box plus an origin frame that is deliberately not identity,
    so tests catch a converter that ignores origin_frame."""
    fx.link("drivetrain", box=(0.7, 0.7, 0.1), box_xyz=(0, 0, 0.05), color=(97, 73, 148, 255))
    fx.frame("ascope_origin", "drivetrain", origin_xyz, origin_rpy)


def single_revolute(
    name="single_revolute",
    description="One arm on a revolute joint about the robot's left-right axis.",
    origin_rpy=(0, 0, math.pi / 2),
) -> Fixture:
    fx = Fixture(name, description)
    base(fx, origin_rpy=origin_rpy)
    fx.link("arm", box=(0.5, 0.05, 0.05), box_xyz=(0.25, 0, 0), color=(220, 120, 0, 255))
    fx.joint("j_arm", "revolute", "drivetrain", "arm", (0.2, 0.1, 0.5), (0, 0, 0), (0, 1, 0), (-1.0, 2.0))
    fx.config = (
        BASE_CFG.format(name=fx.name)
        + """\
signals:
  arm: {units: rad}
joints:
  j_arm: {signal: arm}
"""
    )
    return fx


def prismatic() -> Fixture:
    fx = Fixture("prismatic", "One carriage on a vertical slider.")
    base(fx)
    fx.link("carriage", box=(0.2, 0.3, 0.1), color=(0, 140, 200, 255))
    fx.joint("j_lift", "prismatic", "drivetrain", "carriage", (-0.1, 0, 0.2), (0, 0, 0), (0, 0, 1), (0.0, 1.2))
    fx.config = (
        BASE_CFG.format(name=fx.name)
        + """\
signals:
  lift: {units: m}
joints:
  j_lift: {signal: lift}
"""
    )
    return fx


def nested_chain() -> Fixture:
    fx = Fixture(
        "nested_chain",
        "Turret on the drivetrain, hood on the turret, one camera on each, and a measured frame. Mirrors the 2026 robot.",
    )
    base(fx)
    fx.link("turret", box=(0.25, 0.25, 0.08), color=(60, 60, 60, 255))
    fx.joint("j_turret", "revolute", "drivetrain", "turret", (-0.076, 0.14, 0.286), (0, 0, 0.3), (0, 0, 1), (-3.0, 3.0))
    fx.link("hood", box=(0.15, 0.2, 0.04), box_xyz=(0.075, 0, 0), color=(200, 30, 30, 255))
    fx.joint("j_hood", "revolute", "turret", "hood", (0.1, 0, 0.1), (0, -0.2, 0), (0, 1, 0), (0.0, 0.8))
    fx.frame("cam_FRONT_LEFT", "drivetrain", (0.236, 0.328, 0.233), (0, 0.349066, 0.872665))
    fx.frame("cam_TURRET", "turret", (0.05, 0, 0.12), (0, -0.2, 0))
    fx.frame("frame_turret_pivot", "drivetrain", (-0.076, 0.14, 0.286))
    fx.config = (
        BASE_CFG.format(name=fx.name)
        + """\
signals:
  turret: {units: rad}
  hood: {units: rad}
joints:
  j_turret: {signal: turret}
  j_hood: {signal: hood, direction: -1}
cameras:
  frame_prefix: cam_
  fallback: {resolution: [1280, 800], fov_deg: 70}
frames:
  frame_prefix: frame_
"""
    )
    return fx


def coupled() -> Fixture:
    fx = Fixture(
        "coupled",
        "Two-stage cascade elevator (carriage mated to stage 1, mimic relation) with a wrist on the carriage. Mirrors the 2025 robot.",
    )
    base(fx)
    # The fixed frame that stage 1 slides in. It still overlaps stage 1 by 0.2 m at the top of its travel, so the
    # elevator never looks detached from the robot.
    for side, y in (("left", 0.337), ("right", -0.083)):
        fx.link(f"upright_{side}", box=(0.05, 0.02, 0.9), box_xyz=(0, 0, 0.45), color=(97, 73, 148, 255))
        fx.joint(f"upright_{side}_fixed", "fixed", "drivetrain", f"upright_{side}", (0.05, y, 0.1))
    fx.link("stage1", box=(0.05, 0.4, 0.9), box_xyz=(0, 0, 0.45), color=(150, 150, 150, 255))
    fx.joint(
        "j_elevator_stage1", "prismatic", "drivetrain", "stage1", (0.05, 0.127, 0.1), (0, 0, 0), (0, 0, 1), (0.0, 0.7)
    )
    fx.link("carriage", box=(0.1, 0.3, 0.15), color=(0, 140, 200, 255))
    fx.joint(
        "j_elevator_carriage",
        "prismatic",
        "stage1",
        "carriage",
        (0.06, 0, 0.1),
        (0, 0, 0),
        (0, 0, 1),
        (0.0, 0.7),
        mimic=("j_elevator_stage1", 1.0, 0.0),
    )
    fx.link("wrist", box=(0.3, 0.1, 0.05), box_xyz=(0.15, 0, 0), color=(220, 120, 0, 255), density=1.0)  # no material
    fx.joint("j_wrist", "revolute", "carriage", "wrist", (0.05, 0, 0.05), (0, 0, 0), (0, 1, 0), (-1.5, 1.5))
    fx.config = (
        BASE_CFG.format(name=fx.name)
        + """\
signals:
  elevator: {units: m}
  wrist: {units: rad}
joints:
  j_elevator_stage1:   {signal: elevator, ratio: 0.5}
  j_elevator_carriage: {signal: elevator, ratio: 0.5}
  j_wrist:             {signal: wrist, zero_offset_deg: 10}
"""
    )
    return fx


def pivot_elevator() -> Fixture:
    fx = Fixture(
        "pivot_elevator",
        "A pivot that carries a two-stage elevator, with a wrist on top: four joints on three signals.",
    )
    base(fx)
    level = math.pi / 2  # the pivot's zero is level, pointing forward, and a positive angle lifts it
    for side, y in (("left", 0.25), ("right", -0.25)):
        fx.link(f"tower_{side}", box=(0.1, 0.03, 0.3), box_xyz=(0, 0, 0.15), color=(97, 73, 148, 255))
        fx.joint(f"tower_{side}_fixed", "fixed", "drivetrain", f"tower_{side}", (-0.2, y, 0.1))
    fx.link("pivot", box=(0.05, 0.4, 0.7), box_xyz=(0, 0, 0.3), color=(60, 60, 60, 255))
    limits = (math.radians(-6), math.radians(92))
    fx.joint("j_pivot", "revolute", "drivetrain", "pivot", (-0.2, 0, 0.35), (0, level, 0), (0, -1, 0), limits)
    fx.link("stage", box=(0.04, 0.34, 0.7), box_xyz=(0, 0, 0.3), color=(150, 150, 150, 255))
    fx.joint("j_elevator_stage", "prismatic", "pivot", "stage", (0, 0, 0.02), (0, 0, 0), (0, 0, 1), (0.0, 0.5334))
    fx.link("carriage", box=(0.08, 0.28, 0.15), color=(0, 140, 200, 255))
    fx.joint("j_elevator", "prismatic", "stage", "carriage", (0.05, 0, 0.1), (0, 0, 0), (0, 0, 1), (0.0, 0.5334))
    fx.link("wrist", box=(0.05, 0.2, 0.25), box_xyz=(0, 0, 0.125), color=(220, 120, 0, 255))
    limits = (math.radians(-60), math.radians(95))
    fx.joint("j_wrist", "revolute", "carriage", "wrist", (0.06, 0, 0.05), (0, 0, 0), (0, -1, 0), limits)
    fx.config = (
        BASE_CFG.format(name=fx.name)
        + """\
signals:
  pivot: {units: rad}
  elevator: {units: m}
  wrist: {units: rad}
joints:
  j_pivot:          {signal: pivot}
  j_elevator_stage: {signal: elevator, ratio: 0.5}
  j_elevator:       {signal: elevator, ratio: 0.5}
  j_wrist:          {signal: wrist}
"""
    )
    return fx


def frozen() -> Fixture:
    fx = Fixture(
        "frozen", "Two movable joints; only one is listed, so the other must be frozen and merged into the base."
    )
    base(fx)
    fx.link("intake", box=(0.3, 0.6, 0.05), color=(0, 160, 80, 255))
    fx.joint("j_intake", "revolute", "drivetrain", "intake", (0.35, 0, 0.15), (0, 0, 0), (0, 1, 0), (0.0, 1.6))
    fx.link("flap", box=(0.1, 0.2, 0.02), color=(200, 200, 0, 255))
    fx.joint("Revolute 7", "revolute", "drivetrain", "flap", (-0.3, 0, 0.2), (0, 0, 0), (1, 0, 0), (0.0, 1.0))
    fx.config = (
        BASE_CFG.format(name=fx.name)
        + """\
signals:
  intake: {units: rad}
joints:
  j_intake: {signal: intake}
"""
    )
    return fx


def invalid_two_parents() -> Fixture:
    fx = Fixture(
        "invalid_two_parents",
        "A link with two parent joints, as from a closed linkage. Must fail and name the link.",
        expect_error="bar",
    )
    base(fx)
    fx.link("left_arm", box=(0.4, 0.05, 0.05))
    fx.link("right_arm", box=(0.4, 0.05, 0.05))
    fx.link("bar", box=(0.05, 0.5, 0.05))
    fx.joint("j_left", "revolute", "drivetrain", "left_arm", (0, 0.25, 0.3), axis=(0, 1, 0))
    fx.joint("j_right", "revolute", "drivetrain", "right_arm", (0, -0.25, 0.3), axis=(0, 1, 0))
    fx.joint("j_bar_left", "revolute", "left_arm", "bar", (0.4, -0.25, 0), axis=(0, 1, 0))
    fx.joint("j_bar_right", "revolute", "right_arm", "bar", (0.4, 0.25, 0), axis=(0, 1, 0))
    fx.config = (
        BASE_CFG.format(name=fx.name)
        + """\
signals:
  arm: {units: rad}
joints:
  j_left: {signal: arm}
"""
    )
    return fx


def missing_origin() -> Fixture:
    fx = Fixture(
        "missing_origin",
        "No ascope_origin frame. Must fail with a message telling the student to add it on the drivetrain.",
        expect_error="ascope_origin",
    )
    fx.link("drivetrain", box=(0.7, 0.7, 0.1), box_xyz=(0, 0, 0.05))
    fx.link("arm", box=(0.5, 0.05, 0.05))
    fx.joint("j_arm", "revolute", "drivetrain", "arm", (0.2, 0, 0.5), axis=(0, 1, 0))
    fx.config = (
        BASE_CFG.format(name=fx.name)
        + """\
signals:
  arm: {units: rad}
joints:
  j_arm: {signal: arm}
"""
    )
    return fx


def flipped_origin() -> Fixture:
    """single_revolute with ascope_origin turned 180 degrees about its +X axis, so its +Z points down.

    Rz(pi/2) Rx(pi) Rx(pi) = Rz(pi/2), so once the converter turns the frame over, the output must equal
    single_revolute's.
    """
    fx = single_revolute(
        "flipped_origin",
        "single_revolute with ascope_origin's Z axis pointing down. Must build the same robot, turned over.",
        origin_rpy=(math.pi, 0, math.pi / 2),
    )
    fx.expect_flip = True
    return fx


def mid_height_origin() -> Fixture:
    fx = Fixture(
        "mid_height_origin",
        "ascope_origin at the vertical middle of the robot. Too close to call: must not flip, and must warn.",
        expect_warning="blue Z arrow pointing up",
    )
    base(fx, origin_xyz=(0.05, -0.02, 0.05))
    fx.link("arm", box=(0.5, 0.05, 0.05), box_xyz=(0.25, 0, 0), color=(220, 120, 0, 255))
    fx.joint("j_arm", "revolute", "drivetrain", "arm", (0.2, 0.1, 0.05), (0, 0, 0), (0, 1, 0), (-1.0, 2.0))
    fx.config = (
        BASE_CFG.format(name=fx.name)
        + """\
signals:
  arm: {units: rad}
joints:
  j_arm: {signal: arm}
"""
    )
    return fx


ALL = [
    single_revolute,
    prismatic,
    nested_chain,
    coupled,
    pivot_elevator,
    frozen,
    invalid_two_parents,
    missing_origin,
    flipped_origin,
    mid_height_origin,
]


def main() -> None:
    index = []
    for make in ALL:
        fx = make()
        out = HERE / fx.name
        if out.exists():
            shutil.rmtree(out)
        out.mkdir()
        write_urdf(fx, out)
        write_meshes(fx, out)
        (out / "advantagescope.yaml").write_text(fx.config, encoding="utf-8", newline="\n")
        if fx.expect_error is None:
            (out / "expected.json").write_text(
                json.dumps(expected(fx), indent=2) + "\n", encoding="utf-8", newline="\n"
            )
        else:
            (out / "expected_error.txt").write_text(fx.expect_error + "\n", encoding="utf-8", newline="\n")
        with zipfile.ZipFile(HERE / f"{fx.name}.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(out.rglob("*")):
                if p.name in ("advantagescope.yaml", "expected.json", "expected_error.txt"):
                    continue  # the zip mimics an Onshape export: URDF and meshes only
                # Fixed timestamp so regenerating produces byte-identical zips.
                info = zipfile.ZipInfo(str(p.relative_to(out)) + ("/" if p.is_dir() else ""), date_time=ZIP_DATE)
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, b"" if p.is_dir() else p.read_bytes())
        index.append(
            {
                "name": fx.name,
                "description": fx.description,
                "valid": fx.expect_error is None,
                "expect_error_mentions": fx.expect_error,
                "expect_warning_mentions": fx.expect_warning,
            }
        )
    (HERE / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {len(index)} fixtures to {HERE}")


if __name__ == "__main__":
    main()
