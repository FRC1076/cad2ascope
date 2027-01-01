# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""`cad2ascope render`: preview PNGs of a built robot (PLAN §6.2, §8.1 step 5, §10.3 item 2).

Reads only the built folder (config.json, manifest.json, model*.glb), so the previews show exactly what was
written. Components are placed the way AdvantageScope places them (Phase 0, B3):

    world = component pose · Translate(zeroedPosition) · Rotate(zeroedRotations)

with the component pose computed from the signals the same way the generated RobotModel.java does.

The renderer is a small z-buffer rasterizer in numpy (orthographic camera, flat Lambert shading, one layer of
transparency, 2× supersampling). It needs no GPU, display or extra packages, so it runs in GitHub Actions.
"""

from __future__ import annotations

import json
import math
import struct
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import trimesh

from cad2ascope.errors import CadError
from cad2ascope.meshes import COLOR_NAME, DEFAULT_COLOR
from cad2ascope.transforms import from_config, make_transform

BACKGROUND = np.array([233, 231, 238], dtype=float)
LIGHT = np.array([0.45, 0.35, 0.82])
VIEW_DIR = np.array([-1.0, -0.8, -0.65])  # camera looks from front-left-above toward the robot
OPAQUE_ALPHA = 0.75  # AdvantageScope's transparent cutoff (Phase 0, B6)


@dataclass
class Mesh:
    vertices: np.ndarray  # (n, 3) in the file's frame
    faces: np.ndarray
    color: np.ndarray  # sRGB and alpha, 0..1


def _color(material) -> np.ndarray:
    """The sRGB color of a material that meshes.glb_bytes wrote, from its name (``color_rrggbbaa``).

    The name is exact, and it is the same in files from before 2027, whose base color was not linear light.
    """
    name = getattr(material, "name", None) or ""
    try:
        rgba = bytes.fromhex(name.removeprefix(COLOR_NAME)) if name.startswith(COLOR_NAME) else b""
    except ValueError:
        rgba = b""
    return np.array(tuple(rgba) if len(rgba) == 4 else DEFAULT_COLOR, dtype=float) / 255.0


def load_glb(path: Path) -> list[Mesh]:
    try:
        scene = trimesh.load(path, force="scene")
    except Exception:
        if path.stat().st_size < 1024:  # an empty component file (no meshes) is fine
            return []
        raise CadError(f"{path.name} could not be read. Run 'cad2ascope build' again.") from None
    out = []
    for geom in scene.dump(concatenate=False):
        if not isinstance(geom, trimesh.Trimesh) or not len(geom.faces):
            continue
        color = _color(getattr(geom.visual, "material", None))
        out.append(Mesh(np.asarray(geom.vertices, dtype=float), np.asarray(geom.faces), color))
    return out


# ----------------------------------------------------------------------------------------------- kinematics


def component_poses(manifest: dict, signals: list[float], use_zero_offset: bool = True) -> list[np.ndarray]:
    """Same chain as RobotModel.componentPoses, from the manifest's T0, axis, ratio, direction and zero offset.

    With use_zero_offset=False, each joint's zero offset is ignored, so all-zero signals give the export pose.
    """
    poses: list[np.ndarray] = []
    names = manifest.get("signals") or []
    for c in manifest["components"]:
        t0 = np.array(c["T0"], dtype=float)
        parent_t0 = (
            np.eye(4)
            if c["parent_component"] is None
            else np.array(manifest["components"][c["parent_component"]]["T0"])
        )
        parent = np.eye(4) if c["parent_component"] is None else poses[c["parent_component"]]
        origin = np.linalg.inv(parent_t0) @ t0
        value = signals[names.index(c["signal"])] if c["signal"] in names else 0.0
        offset = float(c.get("zero_offset", 0.0)) if use_zero_offset else 0.0
        q = float(c["direction"]) * float(c["ratio"]) * (value - offset)
        a = np.array(c["axis"], dtype=float)
        a = a / (np.linalg.norm(a) or 1.0)
        if c["type"] == "prismatic":
            motion = make_transform(np.eye(3), a * q)
        else:
            k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
            motion = make_transform(np.eye(3) + math.sin(q) * k + (1 - math.cos(q)) * (k @ k))
        poses.append(parent @ origin @ motion)
    return poses


def signal_ranges(manifest: dict) -> dict[str, tuple[float, float]]:
    """Signal limits in robot-code units, intersected over the joints each signal drives."""
    out: dict[str, tuple[float, float]] = {}
    for name in manifest.get("signals") or []:
        lo, hi = -math.inf, math.inf
        for c in manifest["components"]:
            if c["signal"] != name or not c.get("limits") or None in c["limits"]:
                continue
            scale = float(c["direction"]) * float(c["ratio"])
            a = c["limits"][0] / scale + c.get("zero_offset", 0.0)
            b = c["limits"][1] / scale + c.get("zero_offset", 0.0)
            lo, hi = max(lo, min(a, b)), min(hi, max(a, b))
        if math.isfinite(lo) and math.isfinite(hi) and lo <= hi:
            out[name] = (lo, hi)
    return out


# ----------------------------------------------------------------------------------------------- rasterizer


def _camera(points: np.ndarray, width: int, height: int):
    d = VIEW_DIR / np.linalg.norm(VIEW_DIR)
    up = np.array([0.0, 0.0, 1.0])
    right = np.cross(d, up)
    right /= np.linalg.norm(right)
    true_up = np.cross(right, d)
    basis = np.stack([right, true_up, d])  # rows: screen x, screen y, depth
    p = points @ basis.T
    lo, hi = p[:, :2].min(axis=0), p[:, :2].max(axis=0)
    span = np.maximum(hi - lo, 1e-6)
    scale = 0.9 * min(width / span[0], height / span[1])
    center = (lo + hi) / 2
    return basis, scale, center


SIZE_GROUPS = np.array([2, 4, 8, 16, 32, 64, 128, 256])  # pixels
BLOCK = 250_000  # most pixels (or pixel rows) worked on at once, which is what limits the memory used


def _blocks(counts: np.ndarray, most: int) -> Iterator[slice]:
    """Slices that split ``counts`` in order, each adding up to at most ``most`` (or holding a single item)."""
    ends = np.cumsum(counts, dtype=np.int64)
    start = 0
    while start < len(ends):
        done = ends[start - 1] if start else 0
        stop = max(start + 1, int(np.searchsorted(ends, done + most, side="right")))
        yield slice(start, stop)
        start = stop


def _count_up(first: np.ndarray, counts: np.ndarray) -> np.ndarray:
    """first[0], first[0] + 1, ... (counts[0] numbers), then the same for first[1], and so on."""
    before = np.cumsum(counts) - counts
    return np.repeat(first - before, counts) + np.arange(counts.sum())


def _rasterize(tri: np.ndarray, depth: np.ndarray, shade: np.ndarray, width: int, height: int, zbuf, cbuf) -> None:
    """Draw triangles (n, 3, 2) in pixel coordinates, with per-corner depth (n, 3) interpolated across each
    triangle and one color per triangle, into the z-buffer and color buffer.

    A pixel belongs to a triangle when its center has three weights (one per corner, adding up to 1) that are all at
    least 0. Most CAD triangles are long and thin, so testing every pixel of the square around one is slow. Instead,
    work out which stretch of each pixel row the triangle can cover, and test only those pixels.
    """
    if not len(tri):
        return
    lo = np.floor(tri.min(axis=1)).astype(int)
    hi = np.ceil(tri.max(axis=1)).astype(int)
    on_picture = (hi[:, 0] >= 0) & (hi[:, 1] >= 0) & (lo[:, 0] < width) & (lo[:, 1] < height)
    x, y = tri[:, :, 0], tri[:, :, 1]
    den = (y[:, 1] - y[:, 2]) * (x[:, 0] - x[:, 2]) + (x[:, 2] - x[:, 1]) * (y[:, 0] - y[:, 2])  # twice the area
    keep = np.flatnonzero(on_picture & (np.abs(den) > 1e-12))
    # Where two surfaces are at exactly the same depth, the triangle drawn first keeps the pixel. Parts that touch do
    # this often, so the order is part of how a picture looks: smaller size groups first, then the order in the file.
    group = np.searchsorted(SIZE_GROUPS, (hi - lo)[keep].max(axis=1))
    order = np.argsort(group, kind="stable")
    keep, group = keep[order], group[order]
    x, y, den, lo, hi, depth, shade = (a[keep] for a in (x, y, den, lo, hi, depth, shade))
    # Look at the whole square of the size group, not only up to the farthest corner. A triangle with almost no area
    # can cover a pixel just past its end, through rounding, and earlier versions drew those pixels too.
    hi = np.maximum(hi, lo + np.append(SIZE_GROUPS, 0)[group][:, None])

    # The weights of corners 0 and 1 at a pixel center are (ex * (cx - x2) + ey * (cy - y2)) / den.
    ex = np.stack([y[:, 1] - y[:, 2], y[:, 2] - y[:, 0]])
    ey = np.stack([x[:, 2] - x[:, 1], x[:, 0] - x[:, 2]])
    top = np.maximum(lo[:, 1], 0)
    rows = np.maximum(np.minimum(hi[:, 1], height - 1) - top + 1, 0)
    for block in _blocks(rows, BLOCK):
        n = rows[block]
        t = np.repeat(np.arange(block.start, block.stop), n)  # the triangle each row belongs to
        py = _count_up(top[block], n)
        row_part = ey[:, t] * (py + 0.5 - y[t, 2])  # the part of each weight that is the same along the row
        left, right = _row_spans(ex[:, t], row_part, den[t], lo[t, 0], hi[t, 0], x[t, 2], width)
        n = np.maximum(right - left + 1, 0)
        some = n > 0
        t, py, left, n, row_part = t[some], py[some], left[some], n[some], row_part[:, some]
        for part in _blocks(n, BLOCK):
            m = n[part]
            px = _count_up(left[part], m)
            ti = np.repeat(t[part], m)
            cx = px + 0.5 - x[ti, 2]
            w0 = (ex[0, ti] * cx + np.repeat(row_part[0, part], m)) / den[ti]
            w1 = (ex[1, ti] * cx + np.repeat(row_part[1, part], m)) / den[ti]
            w2 = 1 - w0 - w1
            inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
            w0, w1, w2, ti = w0[inside], w1[inside], w2[inside], ti[inside]
            z = w0 * depth[ti, 0] + w1 * depth[ti, 1] + w2 * depth[ti, 2]
            pix = (np.repeat(py[part], m) * width + px)[inside]
            _keep_nearest(pix, z, shade, ti, zbuf, cbuf)


def _row_spans(ex, row_part, den, lo, hi, x2, width) -> tuple[np.ndarray, np.ndarray]:
    """First and last pixel that each triangle could cover in each row. An empty row has its last before its first.

    Along a row, each weight is ``slope * (cx - x2) + start``, so it is at least 0 on one side of a crossing point.
    The span may be a little too wide, because the caller tests every pixel in it, but it must never be too narrow.
    So it stops where a weight is below -slack, with slack far larger than the rounding error in that weight.
    """
    left, right = lo.astype(float), hi.astype(float)
    reach = hi - lo + 1.0
    slope, start = ex / den, row_part / den
    slack = 1e-9 * (1 + np.abs(slope).sum(axis=0) * reach + np.abs(start).sum(axis=0))
    slopes = (slope[0], slope[1], -slope[0] - slope[1])
    starts = (start[0], start[1], 1 - start[0] - start[1])
    for a, b in zip(slopes, starts, strict=True):
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            crossing = x2 - 0.5 - (b + slack) / a
        left = np.where(a > 0, np.maximum(left, crossing), left)
        right = np.where(a < 0, np.minimum(right, crossing), right)
    # Clip before turning into integers: a crossing can be too far away to fit in one.
    return (
        np.clip(np.ceil(left), 0, width).astype(int),
        np.clip(np.floor(right), -1, width - 1).astype(int),
    )


def _keep_nearest(pix, z, shade, ti, zbuf, cbuf) -> None:
    """Put candidate points (pixel number, depth, triangle) into the buffers where they are nearer than what is there."""
    closer = z < zbuf[pix]
    pix, z, ti = pix[closer], z[closer], ti[closer]
    order = np.lexsort((z, pix))  # by pixel, then nearest first; points at the same depth keep their order
    pix, z, ti = pix[order], z[order], ti[order]
    first = np.ones(len(pix), dtype=bool)
    first[1:] = pix[1:] != pix[:-1]
    pix, ti = pix[first], ti[first]
    zbuf[pix] = z[first]
    cbuf[pix] = shade[ti]


def render(meshes: list[Mesh], width: int = 960, height: int = 720, supersample: int = 2) -> np.ndarray:
    """RGB image (height, width, 3) uint8 of the meshes, all already in robot frame."""
    if not meshes:
        return np.tile(BACKGROUND.astype(np.uint8), (height, width, 1))
    W, H = width * supersample, height * supersample
    all_pts = np.vstack([m.vertices for m in meshes])
    basis, scale, center = _camera(all_pts, W, H)
    light = LIGHT / np.linalg.norm(LIGHT)
    layers = {}
    for transparent in (False, True):
        zbuf = np.full(W * H, np.inf)
        cbuf = np.zeros((W * H, 3))
        for m in meshes:
            if (m.color[3] < OPAQUE_ALPHA) != transparent:
                continue
            v = m.vertices[m.faces]  # (n, 3, 3)
            n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
            n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
            lambert = np.abs(n @ light)  # two-sided: CAD normals are not always consistent
            shade = m.color[:3][None, :] * (0.35 + 0.65 * lambert)[:, None] * 255.0
            p = v @ basis.T
            xy = (p[:, :, :2] - center) * scale
            tri = np.stack([xy[:, :, 0] + W / 2, H / 2 - xy[:, :, 1]], axis=-1)
            _rasterize(tri, p[:, :, 2], shade, W, H, zbuf, cbuf)
        layers[transparent] = (zbuf, cbuf)
    zo, co = layers[False]
    zt, ct = layers[True]
    img = np.where(np.isfinite(zo)[:, None], co, BACKGROUND[None, :])
    front = np.isfinite(zt) & (zt < zo)
    img[front] = 0.55 * img[front] + 0.45 * ct[front]
    img = img.reshape(H, W, 3)
    img = img.reshape(height, supersample, width, supersample, 3).mean(axis=(1, 3))
    return np.clip(np.round(img), 0, 255).astype(np.uint8)


def png_bytes(img: np.ndarray) -> bytes:
    """Encode an (h, w, 3) uint8 image as PNG with the standard library."""
    h, w, _ = img.shape
    raw = b"".join(b"\x00" + img[y].tobytes() for y in range(h))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


# ----------------------------------------------------------------------------------------------- previews


@dataclass
class Preview:
    file: str
    caption: str


ZERO_TOLERANCE_M = 1e-6  # a thousandth of a millimeter: far above rounding, far below anything you could see


@dataclass
class RenderResult:
    previews: list[Preview]
    zero_check_pixels: int  # pixels that differ between "zero poses published" and "no poses published"
    offset_joints: list[str] = field(default_factory=list)  # joints with a zero offset, checked at their export pose


def _placed(base: list[Mesh], comps: list[list[Mesh]], transforms: list[np.ndarray]) -> list[Mesh]:
    out = list(base)
    for meshes, t in zip(comps, transforms, strict=True):
        for m in meshes:
            v = m.vertices @ t[:3, :3].T + t[:3, 3]
            out.append(Mesh(v, m.faces, m.color))
    return out


def _moved(meshes: list[Mesh], a: np.ndarray, b: np.ndarray) -> float:
    """How far, in meters, transform ``a`` puts the farthest vertex from where ``b`` puts it."""
    d = a - b
    return max(
        (float(np.linalg.norm(m.vertices @ d[:3, :3].T + d[:3, 3], axis=1).max()) for m in meshes if len(m.vertices)),
        default=0.0,
    )


def _turntable(points: np.ndarray) -> list[Mesh]:
    """A turntable for the robot to stand on in the page's picture: white, with a purple edge and a mark every 15 degrees.

    It touches the robot's lowest point, so a part that hangs below the wheels shows up as a gap under them.
    """
    low, high = points.min(axis=0), points.max(axis=0)
    cx, cy = (low[:2] + high[:2]) / 2
    r = 0.72 * max(float(np.hypot(*(high[:2] - low[:2]))), 1e-3)
    white, purple, ink = ((1, 1, 1, 1), (0.38, 0.286, 0.58, 1), (0.2, 0.137, 0.353, 1))
    out = []

    def add(mesh: trimesh.Trimesh, z: float, color: tuple) -> None:
        mesh.apply_translation((cx, cy, low[2] + z * r))
        # Rounded, because a circle's points can differ in the last digit between desktop Python and Pyodide.
        v = np.round(np.asarray(mesh.vertices, dtype=float), 9)
        out.append(Mesh(v, np.asarray(mesh.faces), np.array(color, dtype=float)))

    add(trimesh.creation.cylinder(radius=r, height=0.03 * r, sections=96), -0.017, white)
    add(trimesh.creation.cylinder(radius=r, height=0.05 * r, sections=96), -0.057, purple)
    for deg in range(0, 360, 15):
        big = deg % 90 == 0
        length = 0.12 if big else 0.06
        mark = trimesh.creation.box(extents=(length * r, (0.02 if big else 0.008) * r, 0.002 * r))
        mark.apply_translation(((0.98 - length / 2) * r, 0, 0))
        mark.apply_transform(trimesh.transformations.rotation_matrix(math.radians(deg), (0, 0, 1)))
        add(mark, -0.001, ink)
    return out


def draw_pose(folder: Path, signals: list[float], width: int = 960, height: int = 720) -> bytes:
    """A PNG of a built robot folder with its signals at these values, in the robot code's units."""
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    zeroed = [from_config(c["zeroedRotations"], c["zeroedPosition"]) for c in config["components"]]
    comps = [load_glb(folder / c["file"]) for c in manifest["components"]]
    poses = [p @ z for p, z in zip(component_poses(manifest, signals), zeroed, strict=True)]
    return png_bytes(render(_placed(load_glb(folder / "model.glb"), comps, poses), width, height))


def render_folder(
    folder: Path,
    out_dir: Path,
    width: int = 960,
    height: int = 720,
    progress: Callable[[str], None] | None = None,
    turntable: Path | None = None,
) -> RenderResult:
    """Write preview PNGs for a built robot folder and run the zero-pose check (PLAN §10.3 item 2).

    ``progress``, if given, is called before each image is drawn (used by `cad2ascope app`).
    ``turntable``, if given, is where to write one more picture, for the page: the robot at zero on a turntable.
    """
    step = progress or (lambda _msg: None)
    try:
        config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise CadError(
            f"{folder} does not look like a cad2ascope build (config.json or manifest.json missing). Run 'cad2ascope build' first."
        ) from None
    step("Loading the model for the previews")
    base = load_glb(folder / "model.glb")
    comps = [load_glb(folder / c["file"]) for c in manifest["components"]]
    zeroed = [from_config(c["zeroedRotations"], c["zeroedPosition"]) for c in config["components"]]
    signals = list(manifest.get("signals") or [])

    def at(values: list[float], use_zero_offset: bool = True) -> list[Mesh]:
        poses = component_poses(manifest, values, use_zero_offset)
        return _placed(base, comps, [p @ z for p, z in zip(poses, zeroed, strict=True)])

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("preview_*.png"):
        old.unlink()
    previews = []
    ranges = signal_ranges(manifest)
    total = 1 + 2 * len(ranges)
    zero = [0.0] * len(signals)
    step(f"Drawing preview 1 of {total}, and the zero-pose check")
    img_zero = render(at(zero), width, height)
    png_zero = png_bytes(img_zero)
    (out_dir / "preview_zero.png").write_bytes(png_zero)
    previews.append(Preview("preview_zero.png", "All mechanisms at zero"))
    if turntable:
        step("Drawing the robot on a turntable")
        robot_meshes = at(zero)
        floor = _turntable(np.vstack([m.vertices for m in robot_meshes])) if robot_meshes else []
        turntable.parent.mkdir(parents=True, exist_ok=True)
        turntable.write_bytes(png_bytes(render(robot_meshes + floor, width, height)))

    # §10.3 item 2: with zero poses published the model must look the same as with no poses at all. A joint with a
    # zero offset is meant to sit away from its export pose at code zero, so it is checked at its export pose instead.
    # A part within ZERO_TOLERANCE_M counts as not moved. config.json's numbers are rounded to 1e-9, and where two
    # surfaces lie in the same place, a shift that small can change which one is drawn.
    offset_joints = [c["joint"] for c in manifest["components"] if float(c.get("zero_offset", 0.0)) != 0.0]
    robot = from_config(config.get("rotations", []), config.get("position", [0, 0, 0]))
    placed = [p @ z for p, z in zip(component_poses(manifest, zero, use_zero_offset=False), zeroed, strict=True)]
    checked = [
        robot if _moved(meshes, t, robot) <= ZERO_TOLERANCE_M else t for meshes, t in zip(comps, placed, strict=True)
    ]
    differing = 0
    if any(t is not robot for t in checked):
        img_check = render(_placed(base, comps, checked), width, height)
        img_none = render(_placed(base, comps, [robot] * len(comps)), width, height)
        differing = int(np.count_nonzero(np.any(np.abs(img_check.astype(int) - img_none.astype(int)) > 2, axis=2)))

    for name, (lo, hi) in ranges.items():
        for label, value in (("min", lo), ("max", hi)):
            step(f"Drawing preview {len(previews) + 1} of {total}")
            values = list(zero)
            values[signals.index(name)] = value
            file = f"preview_{name}_{label}.png"
            # Many mechanisms start at 0. With every signal at 0, the picture is the first one again.
            png = png_zero if values == zero else png_bytes(render(at(values), width, height))
            (out_dir / file).write_bytes(png)
            previews.append(
                Preview(file, f"{name} at its {'lowest' if label == 'min' else 'highest'} limit ({value:.3g})")
            )
    return RenderResult(previews, differing, offset_joints)


def preview_markdown(result: RenderResult, link_base: str) -> str:
    lines = ["## Previews", ""]
    if result.zero_check_pixels == 0:
        lines.append(
            "Zero-pose check (every mechanism at zero must look exactly like the exported model, or a part will jump when "
            "the robot code starts): the two look identical. Pass."
        )
    else:
        lines.append(
            f"Zero-pose check (every mechanism at zero must look exactly like the exported model): "
            f"**{result.zero_check_pixels} pixels differ**. A part will jump when the robot code starts publishing poses. "
            "Export with the robot in the ascope_zero Named Position, where the robot code calls every mechanism zero."
        )
    if result.offset_joints:
        lines.append("")
        lines.append(
            "Joints with a `zero_offset` were checked at their export pose, because the offset moves them on purpose: "
            + ", ".join(f"`{j}`" for j in result.offset_joints)
            + "."
        )
    lines.append("")
    base = link_base.rstrip("/") + "/" if link_base else ""
    for p in result.previews:
        lines.append(f"**{p.caption}**")
        lines.append("")
        lines.append(f"![{p.caption}]({base}{p.file})")
        lines.append("")
    return "\n".join(lines)
