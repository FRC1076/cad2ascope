# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Camera and measured-frame connectors (PLAN §4 C7, §6.4 step 7, §7.4).

A ``cam_<NAME>`` connector marks the camera's lens center. ``cameras.view_axis`` says which of its axes points out of
the lens (docs/design-history/camera-rule-plan.md):

- ``z``, in every new config: Onshape points a new connector's Z out of the face it is put on. cad2ascope works out
  which way is up from the robot, and ``cameras.roll`` turns a camera that is mounted sideways or upside down.
- ``x``, when the config doesn't say: the connector is already the WPILib camera frame.

Either way ``Camera.T`` is the WPILib camera frame (+X out of the lens, +Z up). AdvantageScope's ``cameras`` entries
use the same frame (Phase 0, B5), so it goes in unchanged.

Field of view: AdvantageScope uses ``fov / (width / height)`` as the vertical FOV (Phase 0, B5), so cad2ascope
writes ``fov = aspect × true vertical FOV``. Then the rendered view matches the real camera.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from cad2ascope.connectors import distance_to_surface
from cad2ascope.errors import CadError, Warnings
from cad2ascope.export import Export, frame_links
from cad2ascope.grouping import Model
from cad2ascope.meshes import load_cached
from cad2ascope.transforms import axis_rotation, invert, make_transform

DEFAULT_RESOLUTION = (1280, 800)
DEFAULT_HFOV_DEG = 70.0
STRAIGHT_UP_DEG = (
    5.0  # closer to straight up or down than this, the robot's up doesn't say which way a camera is turned
)
STEEP_DEG = 45.0  # few cameras look up more than this, but a connector placed with X out of the lens seems to
FAR_FROM_PART_M = 0.05
# A camera looks into the robot if most of these directions, spread around the middle of its view, meet the robot. One
# direction is not enough: on a real robot, a thin strip crosses the middle of a good camera's view.
SPREAD_DEG = 10.0
SPREAD = [(a, b) for a in (0, -SPREAD_DEG, SPREAD_DEG) for b in (0, -SPREAD_DEG, SPREAD_DEG)]
MOSTLY = 7


@dataclass
class Camera:
    name: str  # NAME from cam_<NAME>, matches the PhotonVision camera name
    link: str
    T: np.ndarray  # camera frame in robot frame at the export pose
    component: int | None  # moving mechanism it rides on, None = fixed to the robot
    resolution: tuple[int, int]
    fov_deg: float  # value written to config.json
    hfov_deg: float  # true horizontal field of view, for reports
    source: str  # "calibration: <file>", "fallback", or "default"


@dataclass
class Frame:
    name: str
    link: str
    T: np.ndarray
    component: int | None


def ascope_fov(width: float, height: float, fy: float) -> float:
    """The ``fov`` value that makes AdvantageScope render the camera's true view."""
    vfov = 2.0 * math.atan(height / (2.0 * fy))
    return math.degrees(vfov) * (width / height)


def fy_from_hfov(width: float, hfov_deg: float) -> float:
    """Focal length in pixels for a horizontal FOV, assuming square pixels."""
    return (width / 2.0) / math.tan(math.radians(hfov_deg) / 2.0)


def read_calibration(path: Path) -> tuple[int, int, float, float]:
    """(width, height, fx, fy) from a PhotonVision calibration export ("<NAME> Calibration.json")."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        width = float(data["resolution"]["width"])
        height = float(data["resolution"]["height"])
        k = data["cameraIntrinsics"]["data"]
        fx, fy = float(k[0]), float(k[4])
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise CadError(
            f"{path} is not a PhotonVision calibration file cad2ascope can read. "
            "Export the calibration again from the PhotonVision web page."
        ) from None
    if width <= 0 or height <= 0 or fx <= 0 or fy <= 0 or width != int(width) or height != int(height):
        raise CadError(
            f"{path} has an impossible resolution or focal length. Export the calibration again from PhotonVision."
        )
    return int(width), int(height), fx, fy


def _calibration_file(folder: Path, name: str) -> Path | None:
    exact = folder / f"{name} Calibration.json"
    if exact.is_file():
        return exact
    want = f"{name} calibration.json".lower()
    for p in sorted(folder.glob("*.json")):
        if p.name.lower() == want:
            return p
    return None


def level_camera(view: np.ndarray, roll_deg: float = 0.0) -> np.ndarray:
    """3x3 WPILib camera frame that looks along ``view`` (robot frame) with its top as near to the robot's up as it can be.

    A camera that looks straight up or down has no such side, so the top of its image is toward the robot's front.
    ``roll_deg`` then turns it about the lens, clockwise as seen from behind the camera, as WPILib's roll does.
    """
    x = view / np.linalg.norm(view)
    up = np.array([1.0, 0.0, 0.0]) if _is_vertical(x) else np.array([0.0, 0.0, 1.0])
    z = up - (up @ x) * x
    z /= np.linalg.norm(z)
    return np.column_stack([x, np.cross(z, x), z]) @ axis_rotation("x", math.radians(roll_deg))


def _is_vertical(x: np.ndarray) -> bool:
    return math.hypot(x[0], x[1]) < math.sin(math.radians(STRAIGHT_UP_DEG))


def looks(t: np.ndarray) -> str:
    """Which way a camera frame points, in words: "forward, 25° up"."""
    x = np.asarray(t, dtype=float)[:3, 0]
    if _is_vertical(x):
        words = ["straight up" if x[2] > 0 else "straight down"]
    else:
        yaw = round(math.degrees(math.atan2(x[1], x[0])))
        side = "left" if yaw > 0 else "right"
        names = {0: "forward", 90: "left", 180: "backward"}
        near = next((n for n in names if abs(abs(yaw) - n) <= 1), None)
        words = [f"{abs(yaw)}° {side} of forward" if near is None else side if near == 90 else names[near]]
        pitch = round(math.degrees(math.asin(max(-1.0, min(1.0, x[2])))))
        words.append("level" if pitch == 0 else f"{abs(pitch)}° {'up' if pitch > 0 else 'down'}")
    turned = level_camera(x).T @ np.asarray(t, dtype=float)[:3, :3]
    roll = round(math.degrees(math.atan2(turned[2, 1], turned[2, 2])))
    if abs(roll) >= 179:
        words.append("upside down")
    elif roll:
        words.append(f"turned {abs(roll)}° {'clockwise' if roll > 0 else 'counterclockwise'}")
    return ", ".join(words)


def _camera_pose(model: Model, link: str, name: str, warnings: Warnings) -> np.ndarray:
    """The WPILib camera frame of a connector, in robot frame."""
    cfg, pose = model.config.cameras, model.link_pose(link)
    if cfg.view_axis == "x":
        return pose
    view, roll = pose[:3, 2], cfg.roll_of(name)
    if _is_vertical(view) and roll is None:
        warnings.add(
            f"Camera {name} looks straight {'up' if view[2] > 0 else 'down'}, so cad2ascope cannot tell how it is turned. "
            "It put the top of the image toward the front of the robot. Add the camera under cameras.roll in the config: "
            "0 if that is right, or how many degrees clockwise it is turned, seen from behind the camera."
        )
    # A roll entry for a camera that looks straight up says that it really does.
    if view[2] > math.sin(math.radians(STEEP_DEG)) and not (_is_vertical(view) and roll is not None):
        warnings.add(
            f"Camera {name} looks steeply up. The blue Z arrow of {link} must point out of the lens, because the config "
            "says view_axis: z. If the red X arrow does, set the connector again in Onshape on the front of the lens. "
            "Or, if every camera on this robot was placed that way, use view_axis: x in the config."
        )
    return make_transform(level_camera(view, roll or 0.0), pose[:3, 3])


def check_cameras(export: Export, model: Model, cameras: list[Camera], warnings: Warnings | None = None) -> None:
    """Warn about a camera that is far from the part it is on, or whose view is blocked by the robot."""
    warnings = warnings if warnings is not None else model.warnings
    robot = model.robot
    for cam in cameras:
        part = robot.parent_joint[cam.link].parent if cam.link in robot.parent_joint else None
        if part is None:
            continue
        gaps = []
        views = [axis_rotation("z", math.radians(a)) @ axis_rotation("y", math.radians(b)) for a, b in SPREAD]
        views = [cam.T[:3, :3] @ v[:, 0] for v in views]
        hits, blocker, nearest = [math.inf] * len(views), None, math.inf
        for name, link in robot.links.items():
            for visual in link.visuals:
                to_mesh = invert(model.link_pose(name) @ visual.origin)
                eye = (to_mesh @ cam.T)[:3, 3]
                for mesh, color in load_cached(export, export.resolve_mesh(visual.mesh)):
                    scale = np.asarray(visual.scale)
                    if name == part:
                        gaps.append(distance_to_surface(eye, mesh.triangles * scale))
                        continue
                    if color[3] < 255:
                        continue  # clear parts, such as a polycarbonate cover
                    for i, v in enumerate(views):
                        view = to_mesh[:3, :3] @ v
                        if _crosses_box(eye, view, mesh.bounds * scale):
                            hit = _first_hit(eye, view, mesh.triangles * scale)
                            hits[i] = min(hits[i], hit)
                            if hit < nearest:
                                nearest, blocker = hit, name
        if gaps and min(gaps) > FAR_FROM_PART_M:
            warnings.add(
                f"Camera {cam.name} is {min(gaps) * 1000:.0f} mm away from {part!r}, the part its connector is on. Put "
                f"{cam.link} on the front of the lens in Onshape."
            )
        if sum(h < math.inf for h in hits) >= MOSTLY:
            warnings.add(
                f"Camera {cam.name} looks into the robot: {blocker!r} is {nearest * 1000:.0f} mm in front of the lens, and "
                f"most of its view is blocked. Check that {cam.link} is on the front of the lens and that its "
                f"{'blue Z' if model.config.cameras.view_axis == 'z' else 'red X'} arrow points out of the lens."
            )


def _crosses_box(eye: np.ndarray, view: np.ndarray, box: np.ndarray) -> bool:
    """Whether a ray meets a box. Quick, so only the few meshes in front of the camera are looked at closely."""
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (box - eye) / view
    near, far = np.fmin(t[0], t[1]), np.fmax(t[0], t[1])
    outside = (view == 0) & ((eye < box.min(axis=0)) | (eye > box.max(axis=0)))
    return not outside.any() and bool(np.nanmax(near) <= np.nanmin(far) and np.nanmin(far) >= 0)


def _first_hit(eye: np.ndarray, view: np.ndarray, triangles: np.ndarray) -> float:
    """Distance along a ray to the first of (n, 3, 3) triangles, or infinity (Moller and Trumbore's test)."""
    a, ab, ac = triangles[:, 0], triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
    p = np.cross(view, ac)
    det = np.einsum("ij,ij->i", ab, p)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = eye - a
        u = np.einsum("ij,ij->i", s, p) / det
        q = np.cross(s, ab)
        v = q @ view / det
        t = np.einsum("ij,ij->i", ac, q) / det
        hit = (det != 0) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0)
    return float(t[hit].min()) if hit.any() else math.inf


def find_cameras(model: Model, repo_root: Path, warnings: Warnings | None = None) -> list[Camera]:
    cfg = model.config.cameras
    warnings = warnings if warnings is not None else model.warnings
    folder = (repo_root / cfg.photonvision_calibrations) if cfg.photonvision_calibrations else None
    if folder is not None and not folder.is_dir():
        # A new config names this folder even for a robot without cameras, which doesn't need it.
        if any(link != cfg.frame_prefix for link in frame_links(model.robot, cfg.frame_prefix)):
            warnings.add(
                f"The PhotonVision calibration folder {cfg.photonvision_calibrations!r} does not exist, so every "
                "camera uses the fallback resolution and field of view. Fix cameras.photonvision_calibrations in "
                "the config."
            )
        folder = None
    cams: list[Camera] = []
    for link in frame_links(model.robot, cfg.frame_prefix):
        name = link[len(cfg.frame_prefix) :]
        if not name:
            continue
        cal = _calibration_file(folder, name) if folder else None
        if cal is not None:
            w, h, _fx, fy = read_calibration(cal)
            source = f"calibration: {cal.name}"
        elif cfg.fallback_resolution is not None or cfg.fallback_fov_deg is not None:
            w, h = cfg.fallback_resolution or DEFAULT_RESOLUTION
            fy = fy_from_hfov(w, cfg.fallback_fov_deg or DEFAULT_HFOV_DEG)
            source = "fallback"
            if folder is not None:
                warnings.add(
                    f"No calibration file for camera {name} in {cfg.photonvision_calibrations}; using the fallback."
                )
        else:
            w, h = DEFAULT_RESOLUTION
            fy = fy_from_hfov(w, DEFAULT_HFOV_DEG)
            source = "default"
            warnings.add(
                f"Camera {name} has no calibration file and the config has no cameras.fallback, so it uses "
                f"{w}x{h} and {DEFAULT_HFOV_DEG:g}°. Add cameras.photonvision_calibrations or cameras.fallback."
            )
        component = model.group_of.get(link)
        if component is not None:
            joint = model.components[component].joint.name
            warnings.add(
                f"Camera {name} rides on {joint}. AdvantageScope's camera view is fixed to the robot, so it shows the "
                "view at the exported position only. The generated code still moves it with the mechanism."
            )
        hfov = math.degrees(2.0 * math.atan(w / (2.0 * fy)))
        pose = _camera_pose(model, link, name, warnings)
        cams.append(Camera(name, link, pose, component, (w, h), ascope_fov(w, h, fy), hfov, source))
    for name in cfg.roll:
        if name.lower() not in {c.name.lower() for c in cams}:
            warnings.add(
                f"cameras.roll in the config names {name}, but the export has no {cfg.frame_prefix}{name} connector. "
                "Check the spelling."
            )
    return cams


def find_frames(model: Model) -> list[Frame]:
    prefix = model.config.frame_prefix
    return [
        Frame(link[len(prefix) :], link, model.link_pose(link), model.group_of.get(link))
        for link in frame_links(model.robot, prefix)
        if link[len(prefix) :]
    ]
