# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""`cad2ascope inspect` and `cad2ascope init`: read an export and help students write the team config (PLAN §6.2)."""

from __future__ import annotations

import math
import re
from pathlib import Path

import yaml

from cad2ascope.config import CONFIG_NAME, FULL_QUALITY_BUDGET, TRIANGLE_BUDGET, CodegenConfig, parse_config
from cad2ascope.errors import CadError
from cad2ascope.export import load_export, onshape_notes
from cad2ascope.urdf import Joint, Robot


def _limits(j: Joint) -> str:
    if j.type == "continuous":
        return "no limits"
    if j.lower is None or j.upper is None:
        return "NO LIMITS SET"
    if j.type == "prismatic":
        return f"{j.lower:.3f} to {j.upper:.3f} m"
    return f"{math.degrees(j.lower):.1f} to {math.degrees(j.upper):.1f} deg"


def describe(
    robot: Robot, origin_frame: str = "ascope_origin", cam_prefix: str = "cam_", frame_prefix: str = "frame_"
) -> str:
    """The kinematic tree as text, with every movable joint, its type, limits, and parts per link."""
    lines = [f"Robot {robot.name!r}: {len(robot.links)} links, {len(robot.joints)} joints", ""]

    def tag(link: str) -> str:
        if link == origin_frame:
            return "  [robot origin]"
        if link.startswith(cam_prefix):
            return "  [camera]"
        if link.startswith(frame_prefix):
            return "  [frame]"
        n = len(robot.links[link].visuals)
        return f"  ({n} mesh{'es' if n != 1 else ''})" if n else ""

    lines.append(f"{robot.root}{tag(robot.root)}")
    depth = {robot.root: 0}
    for j in robot.walk():
        d = depth[j.parent] + 1
        depth[j.child] = d
        if j.movable:
            mark = "MOVES" if j.name.startswith("j_") else "moves, frozen (no j_)"
            how = f" <{j.onshape_kind} {j.name!r}: {mark}, {_limits(j)}"
            if j.mimic:
                how += f", relation: {j.mimic.multiplier:g} x {j.mimic.joint}"
            how += ">"
        else:
            how = ""
        lines.append(f"{'  ' * d}{j.child}{tag(j.child)}{how}")

    movable = [j for j in robot.walk() if j.movable]
    lines += ["", f"Movable joints: {len(movable)}"]
    for j in movable:
        lines.append(f"  {j.name:<32} {j.onshape_kind:<10} {_limits(j)}")
    parts = sum(len(link.visuals) for link in robot.links.values())
    lines.append(f"Mesh files referenced: {parts}")
    notes = onshape_notes(robot, origin_frame)
    if notes:
        lines += ["", "Notes:"] + [f"  - {n}" for n in notes]
    if origin_frame not in robot.links:
        lines.append(
            f"\nMissing: no {origin_frame!r} frame. Add that mate connector on the drivetrain, at the center of the frame on the floor plane, "
            "+X toward the front and +Z up."
        )
    return "\n".join(lines)


def inspect(path: str | Path) -> str:
    if str(path).startswith(("http://", "https://")):
        raise CadError(
            "Reading straight from an Onshape URL is not built yet (Phase 4). In Onshape, right-click the assembly, "
            "choose Export, pick URDF with glTF meshes, and pass the downloaded zip instead."
        )
    with load_export(path) as export:
        return describe(export.robot)


def _signal_name(joint_name: str) -> str:
    s = re.sub(r"[^a-z0-9_]", "_", joint_name.removeprefix("j_").lower()).strip("_")
    if not s or not s[0].isalpha():
        s = "s_" + s
    return s


def _listed(robot: Robot) -> list[Joint]:
    """The mates a new config lists: those that can move and are named j_..., in component order."""
    return [j for j in robot.walk() if j.movable and re.fullmatch(r"j_[A-Za-z0-9_]+", j.name)]


def _units(j: Joint) -> str:
    return "m" if j.type == "prismatic" else "rad"


def _relation_leaders(listed: list[Joint]) -> dict[str, str]:
    """Joint -> the joint whose signal it shares because of an Onshape relation. A joint on its own is not in it.

    A relation between a slide and a turn (a rack and pinion) is left out: one signal has one unit."""
    leader: dict[str, str] = {}
    units: dict[str, str] = {}
    for j in listed:
        if j.mimic and units.get(j.mimic.joint) == _units(j):
            leader[j.name] = leader.get(j.mimic.joint, j.mimic.joint)
        units[j.name] = _units(j)
    return leader


def _from_cad(robot: Robot, listed: list[Joint]) -> dict[str, dict]:
    """What the CAD says about each listed mate, for the page to show next to it."""
    moving = {j.child: j.name for j in listed}
    carrier = {robot.root: ""}  # link -> the listed mate that moves it, or "" for the drivetrain
    parts: dict[str, int] = {}
    out: dict[str, dict] = {}
    for j in robot.walk():
        above = carrier[j.parent]
        carrier[j.child] = here = moving.get(j.child, above)
        parts[here] = parts.get(here, 0) + len(robot.links[j.child].visuals)
        if j.child in moving:
            has_limits = j.type != "continuous" and j.lower is not None and j.upper is not None
            before = out.get(j.mimic.joint, {}).get("ratio") if j.mimic else None  # a relation can follow another
            out[j.name] = {
                "limits": [j.lower, j.upper] if has_limits else None,
                "endless": j.type == "continuous",
                "rides_on": above,
                "ratio": j.mimic.multiplier * (before or 1) if j.mimic else None,
            }
    return {name: {**facts, "parts": parts[name]} for name, facts in out.items()}


def _stages(robot: Robot, listed: list[Joint], copies: set[str]) -> list[dict]:
    """Slides that ride on each other in one line, like the stages of an elevator: {name, joints, opposite}.

    ``opposite`` are the joints whose positive direction is against the first one's. A joint in ``copies`` already has a
    question on the page, so its stages are left out. So are stages that a relation ties to a mate outside them.
    """
    world = robot.world_poses()
    axis = {}
    for j in listed:
        if j.type == "prismatic":
            v = world[j.child][:3, :3] @ j.axis
            axis[j.name] = v / math.hypot(*v)
    rides_on = {name: facts["rides_on"] for name, facts in _from_cad(robot, listed).items()}
    riders: dict[str, list[str]] = {}
    for name in axis:
        below = rides_on[name]
        if below in axis and abs(float(axis[name] @ axis[below])) > 0.999:
            riders.setdefault(below, []).append(name)
    related = _relation_leaders(listed)
    stacked = {name for names in riders.values() for name in names}
    found = []
    for first in axis:
        if first in stacked or first not in riders:
            continue
        joints = [first]
        while len(riders.get(joints[-1], [])) == 1:
            joints += riders[joints[-1]]
        if len(joints) < 2 or copies & set(joints) or any(related.get(n, first) != first for n in joints):
            continue
        words = [n.split("_") for n in joints]
        same = 0
        while same < min(map(len, words)) and len({w[same] for w in words}) == 1:
            same += 1
        name = "_".join(words[0][:same]) if same > 1 else first
        opposite = [n for n in joints if float(axis[n] @ axis[first]) < 0]
        found.append({"name": name, "joints": joints, "opposite": opposite})
    return found


def mechanisms(robot: Robot) -> dict:
    """What a page's list of mechanisms shows (docs/design-history/new-look-plan.md, link-mechanisms-plan.md).

    ``robot``: the assembly's name, so the page can tell another robot from a new export of the same one.
    ``mates``: each j_ mate that can move, as {joint, units, with} and what the CAD says about it. ``with`` is the joint
    an Onshape relation links it to, or "". ``limits`` is [lowest, highest] in meters or radians, or None. ``endless`` is
    a mate that turns without limits on purpose. ``rides_on`` is the listed mate that carries it, or "". ``ratio`` is the
    Onshape relation's, or None. ``parts`` counts the meshes that move with it and with no listed mate further out.
    ``still``: the mates that can move in Onshape but stay still, because their names do not start with j_.
    ``suggestions``: groups that look like copies of one mechanism, as {name, joints}. Onshape
    numbers copies j_wheel, j_wheel_1, j_wheel_2. A group in which one part rides on another is left out.
    ``stages``: slides that ride on each other, as {name, joints, opposite} (docs/design-history/page-ratios-plan.md).
    """
    listed = _listed(robot)
    related = _relation_leaders(listed)
    groups: dict[tuple[str, str], list[Joint]] = {}
    for j in listed:
        groups.setdefault((re.sub(r"_\d+$", "", j.name), _units(j)), []).append(j)
    suggestions = []
    for (base, _), members in groups.items():
        stacked = any(b.child in robot.subtree_links(a.child) for a in members for b in members if a is not b)
        if len(members) > 1 and not stacked and not any(j.name in related for j in members):
            members = sorted(members, key=lambda j: j.name != base)  # the unnumbered one leads and names the signal
            suggestions.append({"name": base, "joints": [j.name for j in members]})
    facts = _from_cad(robot, listed)
    copies = {name for s in suggestions for name in s["joints"]}
    return {
        "robot": robot.name,
        "mates": [
            {"joint": j.name, "units": _units(j), "with": related.get(j.name, ""), **facts[j.name]} for j in listed
        ],
        "suggestions": suggestions,
        "stages": _stages(robot, listed, copies),
        "still": [j.name for j in robot.walk() if j.movable and j.name not in facts],
    }


def _check_links(listed: list[Joint], links: dict) -> tuple[dict[str, str], set[str]]:
    """(joint -> the joint it moves with, joints that move in reverse) from the page's choices, checked."""
    by_name = {j.name: j for j in listed}
    leader = _relation_leaders(listed)
    reverse: set[str] = set()
    for name, link in links.items():
        other = str(link.get("with") or "")
        for n in (name, other):
            if n and n not in by_name:
                raise CadError(
                    f"The export has no moving mate named {n}, so it cannot be linked. Choose the export again, "
                    "then link the moving parts again."
                )
        if link.get("reverse"):
            reverse.add(name)
        ratio = link.get("ratio")
        if ratio is not None and not (type(ratio) in (int, float) and 0 < ratio < math.inf):
            raise CadError(
                f"{name} has the ratio {ratio!r}, but a ratio must be a number above 0. "
                "Enter how many times as far it moves. To make it move the other way, use Reverse."
            )
        leader.pop(name, None)
        if other and other != name:
            leader[name] = other
    for name, other in leader.items():
        if other in leader:
            raise CadError(
                f"{name} is set to move with {other}, but {other} moves with {leader[other]}. "
                f"Set {name} to move with {leader[other]} instead."
            )
        if _units(by_name[name]) != _units(by_name[other]):
            raise CadError(
                f"{name} cannot move with {other}, because one slides and the other turns. "
                "Link only mates that move the same way."
            )
    return leader, reverse


def _yaml_number(value: float) -> str:
    text = f"{value:.12g}"
    return text.replace("e", ".0e") if "e" in text and "." not in text else text  # YAML reads 1e-05 as text


def init_text(
    robot: Robot,
    name: str | None = None,
    folder: str | None = None,
    onshape_url: str | None = None,
    links: dict | None = None,
    wpilib: int | None = None,
    full_quality: bool = False,
) -> str:
    """A starter cad/advantagescope.yaml with one entry per movable j_ mate. Validates against the schema.

    ``links`` holds the page's choices, {joint: {"with": another joint or "", "reverse": bool, "ratio": number}}. Linked
    joints share the other joint's signal. A joint it leaves out keeps what the export says, and so does a ratio.
    ``wpilib`` is the season, 2026 or 2027. The config always names it, because the robot's place on the field depends on it.
    ``full_quality`` writes the higher triangle budget into the config.
    """
    name = name or robot.name
    folder = folder or "Robot_" + (re.sub(r"[^A-Za-z0-9_\-]", "_", name).strip("_") or "robot")
    listed = _listed(robot)
    others = [j for j in robot.walk() if j.movable and j not in listed]
    leader, reverse = _check_links(listed, links or {})

    ratios = {name: link["ratio"] for name, link in (links or {}).items() if link.get("ratio") is not None}
    # Stages that split one distance get the name of the whole: elevator, not elevator_stage1.
    whole = {
        s["joints"][0]: s["name"]
        for s in (_stages(robot, listed, set()) if ratios else [])
        if s["joints"][0] in ratios and all(leader.get(n) == s["joints"][0] for n in s["joints"][1:])
    }

    signal_of: dict[str, str] = {}
    signals: dict[str, str] = {}
    for j in listed:
        if j.name in leader:
            continue
        sig = _signal_name(whole.get(j.name, j.name))
        if sig in signals:
            sig = f"{sig}_{len(signals)}"
        signals[sig] = _units(j)
        signal_of[j.name] = sig
    joints_lines = []
    for j in listed:
        sig = signal_of[leader.get(j.name, j.name)]
        extra, note = "", ""
        if j.name in ratios:
            if ratios[j.name] != 1:
                extra = f", ratio: {_yaml_number(ratios[j.name])}"
        # A relation's ratio still holds when both of its joints ended up on one signal.
        elif j.mimic and j.name in leader and leader[j.name] == leader.get(j.mimic.joint, j.mimic.joint):
            # The other joint can have a ratio too, when it follows a third one.
            ratios[j.name] = j.mimic.multiplier * ratios.get(j.mimic.joint, 1)
            extra = f", ratio: {ratios[j.name]:g}"
            note = f"  # from the Onshape relation with {j.mimic.joint}; each ratio is against the part this joint is mated to"
        if j.name in reverse:
            extra += ", direction: -1"
        joints_lines.append(f"  {j.name}: {{signal: {sig}{extra}}}{note}")

    out = [
        "# cad/advantagescope.yaml: made by 'cad2ascope init'. Edit signals, ratios and directions to match the robot code.",
        "# Every setting is explained in docs/config.md in the cad2ascope repo.",
        "",
        "robot:",
        f"  name: {yaml.safe_dump(name, default_style=chr(34)).strip()}",
        f"  folder: {folder}",
    ]
    out.append(f"  onshape_url: {onshape_url}" if onshape_url else "  # onshape_url: paste the assembly URL here")
    out += [
        '  configuration: "Export=AdvantageScope"',
        "  version: latest",
        "  origin_frame: ascope_origin",
        "",
        "signals:                # values robot code provides, in SI units",
    ]
    out += [f"  {s}: {{units: {u}}}" for s, u in signals.items()] or ["  {}"]
    out += [
        "",
        "joints:                 # only these mates move in AdvantageScope; ratio is relative to the parent part",
    ]
    out += joints_lines or ["  {}"]
    if others:
        out += ["", "# These mates can move in Onshape but are frozen, because their names do not start with j_:"]
        out += [f"#   {j.name} ({j.onshape_kind})" for j in others]
    out += [
        "",
        "mesh:",
        f"  triangle_budget: {FULL_QUALITY_BUDGET if full_quality else TRIANGLE_BUDGET}",
        '  exclude_names: ["*screw*", "*bolt*", "*nut*", "*washer*", "rivet*", "*[!d]rivet*", "*bhcs*", "*shcs*", "*fhcs*", "origin_cube*"]',
        "  min_part_size_mm: 6",
        '  keep_detail: ["*bumper*"]           # never simplified, e.g. bumper numbers',
        "",
        "cameras:",
        "  frame_prefix: cam_",
        "  view_axis: z                        # the connector's blue Z arrow points out of the lens",
        "  photonvision_calibrations: assets/photonvision",
        "  fallback: {resolution: [1280, 800], fov_deg: 70}",
        "",
        "frames:",
        "  frame_prefix: frame_",
        "",
        "codegen:",
        "  java_package: frc.robot.generated",
        f"  wpilib: {wpilib or CodegenConfig.wpilib}            # season of the robot code: 2026 or 2027",
        "",
    ]
    text = "\n".join(out)
    parse_config(yaml.safe_load(text), source="the generated config")  # never hand students a file that fails
    return text


def init(path: str | Path, output: str | Path = CONFIG_NAME, force: bool = False, **kw) -> Path:
    output = Path(output)
    if output.exists() and not force:
        raise CadError(f"{output} already exists. Use --force to replace it, or edit it by hand.")
    with load_export(path) as export:
        text = init_text(export.robot, **kw)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8", newline="\n")
    return output
