# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Place each group's meshes in robot frame (PLAN §6.4 step 5) and write .glb files.

Placement here; filtering, merging by color and decimation are in reduce.py. What the written files guarantee,
because AdvantageScope needs it (Phase 0, B6):

- every mesh has normals (AdvantageScope discards meshes without them), and
- every mesh has one material with a base color (AdvantageScope ignores vertex colors and textures).

Source meshes with per-face or per-vertex colors are split into one piece per color. Each piece remembers its link
and its mesh file name, so reduce.py can match ``exclude_names`` and ``keep_detail`` patterns against whole parts.
"""

from __future__ import annotations

import io
import json
import math
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import trimesh
from trimesh.visual import ColorVisuals, TextureVisuals
from trimesh.visual.material import PBRMaterial

from cad2ascope.errors import CadError, Warnings
from cad2ascope.export import Export
from cad2ascope.grouping import Model
from cad2ascope.transforms import invert, make_transform

DEFAULT_COLOR = (180, 180, 180, 255)
# misplaced_links needs this many parts with one mesh to know where the robot is.
MIN_PARTS_FOR_MISPLACED = 10
ROBOT_MARGIN_M = 0.05
MESH_TYPES = {".glb", ".gltf", ".stl", ".obj", ".ply", ".off", ".dae"}


@dataclass
class Part:
    name: str  # link name, plus _<n> for a link's second and later pieces
    mesh: trimesh.Trimesh  # vertices in robot frame
    color: tuple[int, int, int, int]
    label: str = ""  # mesh file name without extension, usually the Onshape part name
    source: tuple[str, int] = ("", 0)  # (link, visual index): all pieces of one part share it
    local: trimesh.Trimesh | None = None  # the untransformed piece, shared by every instance of the same mesh file
    matrix: np.ndarray | None = None  # local -> robot frame, so mesh == local transformed by matrix


@dataclass
class GroupMesh:
    file: str
    links: list[str]
    parts: list[Part]

    @property
    def triangles(self) -> int:
        return int(sum(len(p.mesh.faces) for p in self.parts))


def _rgba(c) -> tuple[int, int, int, int]:
    """RGBA 0..255 from a 0..255 color with 3 or 4 channels (trimesh's ColorVisuals convention)."""
    a = np.asarray(c, dtype=float).ravel()
    if a.size == 3:
        a = np.append(a, 255.0)
    r, g, b, alpha = (int(round(max(0.0, min(255.0, float(x))))) for x in a[:4])
    return r, g, b, alpha


def _material_color(material) -> tuple[int, int, int, int]:
    base = getattr(material, "baseColorFactor", None)
    if base is not None:
        b = np.asarray(base, dtype=float)
        if b.max(initial=0) <= 1.0:
            b = b * 255.0
        return _rgba(b)
    main = getattr(material, "main_color", None)
    return _rgba(main) if main is not None else DEFAULT_COLOR


def _split_by_color(mesh: trimesh.Trimesh) -> list[tuple[trimesh.Trimesh, tuple[int, int, int, int]]]:
    visual = mesh.visual
    if isinstance(visual, TextureVisuals):
        color = _material_color(visual.material) if visual.material is not None else DEFAULT_COLOR
        return [(mesh, color)]
    if isinstance(visual, ColorVisuals) and visual.kind in ("face", "vertex"):
        face_colors = np.asarray(visual.face_colors, dtype=np.uint8)
        unique, inverse = np.unique(face_colors, axis=0, return_inverse=True)
        if len(unique) == 1:
            return [(mesh, _rgba(unique[0]))]
        out = []
        for i, c in enumerate(unique):
            sub = mesh.submesh([np.flatnonzero(inverse.ravel() == i)], append=True)
            out.append((sub, _rgba(c)))
        return out
    return [(mesh, DEFAULT_COLOR)]


def load_mesh_file(path: Path) -> list[tuple[trimesh.Trimesh, tuple[int, int, int, int]]]:
    """Meshes in one file, with node transforms applied, split by color."""
    if path.suffix.lower() not in MESH_TYPES:
        raise CadError(f"Mesh file {path.name} has a format cad2ascope cannot read. Export URDF with glTF meshes.")
    try:
        scene = trimesh.load(path, force="scene")
    except Exception as e:  # trimesh raises many types for bad files
        raise CadError(
            f"Mesh file {path.name} could not be read ({type(e).__name__}). Re-export from Onshape."
        ) from None
    by_color: dict[tuple[int, int, int, int], list[trimesh.Trimesh]] = {}
    for geom in scene.dump(concatenate=False):  # applies each node's transform
        if isinstance(geom, trimesh.Trimesh) and len(geom.faces):
            for piece, color in _split_by_color(geom):
                by_color.setdefault(color, []).append(piece)
    # One mesh per color per file: Onshape writes a part as thousands of small pieces (7,056 for the 2026 turntable
    # gear), and reducing or drawing them one by one is slow and wasteful.
    out = []
    for color, pieces in by_color.items():
        verts, faces, offset = [], [], 0
        for p in pieces:
            verts.append(np.asarray(p.vertices, dtype=np.float64))
            faces.append(np.asarray(p.faces, dtype=np.int64) + offset)
            offset += len(p.vertices)
        out.append((trimesh.Trimesh(np.vstack(verts), np.vstack(faces), process=False), color))
    return out


def load_cached(export: Export, path: Path) -> list[tuple[trimesh.Trimesh, tuple[int, int, int, int]]]:
    """load_mesh_file, remembered on the export so each file is read only once per build."""
    if path not in export.mesh_cache:
        export.mesh_cache[path] = load_mesh_file(path)
    return export.mesh_cache[path]


def heights_in_frame(export: Export, frame: str) -> tuple[float, float] | None:
    """Lowest and highest vertex z of every visible part at the export pose, in the frame of link ``frame``.

    grouping.build_model uses these to tell whether ``ascope_origin``'s +Z points down. None if the frame is not in
    the export (build_model reports that) or nothing is visible.
    """
    robot = export.robot
    if frame not in robot.links:
        return None
    world = robot.world_poses()
    frame_from_world = invert(world[frame])
    z_min, z_max = math.inf, -math.inf
    for link_name, pose in world.items():
        for visual in robot.links[link_name].visuals:
            path = export.resolve_mesh(visual.mesh)
            scale = make_transform()
            scale[:3, :3] = np.diag(visual.scale)
            row = (frame_from_world @ pose @ visual.origin @ scale)[2]
            for mesh, _color in load_cached(export, path):
                z = np.asarray(mesh.vertices) @ row[:3] + row[3]
                if len(z):
                    z_min, z_max = min(z_min, float(z.min())), max(z_max, float(z.max()))
    return None if z_min > z_max else (z_min, z_max)


def misplaced_links(model: Model, groups: list[GroupMesh]) -> list[str]:
    """Links whose meshes Onshape seems to have placed twice, in the export's order.

    Some subassemblies export as one link with many meshes that are already in whole-assembly coordinates, on a link
    that has its own placement (seen in FIRST's 2026 Kitbot; docs/design-history/misplaced-parts-plan.md). Such a link
    lands outside the robot, and would land inside it if its meshes hung on the URDF root. "The robot" is the middle
    96% of the parts with one mesh, plus 5 cm, so a few stray parts do not stretch it.
    """
    robot_from_root = model.link_pose(model.robot.root)
    single: list[np.ndarray] = []
    several: list[tuple[str, np.ndarray, np.ndarray]] = []  # link, its corners as placed, its corners at the root
    for group in groups:
        by_link: dict[str, list[Part]] = {}
        for part in group.parts:
            by_link.setdefault(part.source[0], []).append(part)
        for link, parts in by_link.items():
            placed = np.vstack([p.mesh.bounds for p in parts])
            if len({p.source for p in parts}) == 1:
                single.append(placed)
                continue
            at_root = robot_from_root @ invert(model.link_pose(link))
            corners = np.vstack([trimesh.bounds.corners(p.mesh.bounds) for p in parts])
            several.append((link, placed, corners @ at_root[:3, :3].T + at_root[:3, 3]))
    if len(single) < MIN_PARTS_FOR_MISPLACED:
        return []
    low, high = np.percentile(np.vstack(single), [2, 98], axis=0)
    low, high = low - ROBOT_MARGIN_M, high + ROBOT_MARGIN_M

    def in_robot(points: np.ndarray) -> bool:
        middle = (points.min(axis=0) + points.max(axis=0)) / 2
        return bool(np.all((middle >= low) & (middle <= high)))

    found = {link for link, placed, at_root in several if not in_robot(placed) and in_robot(at_root)}
    return [link for link in model.robot.links if link in found]


def _warn_misplaced(links: list[str], warnings: Warnings) -> None:
    if not links:
        return
    shown = ", ".join(repr(link) for link in links[:3]) + (" ..." if len(links) > 3 else "")
    warnings.add(
        f"{len(links)} subassembl{'y' if len(links) == 1 else 'ies'} ({shown}) probably landed in the wrong place, "
        "outside the robot. Look for them in the pictures. This can come from Onshape's export even when the assembly "
        "looks right in Onshape. If 'Export rigid subassemblies as a single link' was on, turn it off and export again. "
        "If they are still in the wrong place, show a mentor this message."
    )


def place_groups(model: Model, export: Export, warnings: Warnings | None = None) -> list[GroupMesh]:
    """One GroupMesh for the base model, then one per component, all in robot frame at the export pose."""
    warnings = warnings if warnings is not None else model.warnings
    groups = [GroupMesh("model.glb", model.base_links, [])] + [GroupMesh(c.file, c.links, []) for c in model.components]
    for gi, group in enumerate(groups):
        for link_name in group.links:
            link = model.robot.links[link_name]
            pose = model.link_pose(link_name)
            n = 0
            for vi, visual in enumerate(link.visuals):
                path = export.resolve_mesh(visual.mesh)
                scale = make_transform()
                scale[:3, :3] = np.diag(visual.scale)
                placement = pose @ visual.origin @ scale
                for mesh, color in load_cached(export, path):
                    m = mesh.copy()
                    m.apply_transform(placement)
                    name = link_name if n == 0 else f"{link_name}_{n}"
                    n += 1
                    group.parts.append(Part(name, m, color, path.stem, (link_name, vi), mesh, placement))
        if gi > 0 and not group.parts:
            comp = model.components[gi - 1]
            warnings.add(
                f"{comp.joint.name} moves part {comp.root_link!r}, but nothing visible is attached to it, so "
                f"{group.file} is empty. Check that its parts are not suppressed in the export configuration."
            )
    _warn_misplaced(misplaced_links(model, groups), warnings)
    return groups


_EMPTY_GLB_JSON = json.dumps(
    {"asset": {"version": "2.0", "generator": "cad2ascope"}, "scenes": [{"nodes": []}], "scene": 0}
)


def _empty_glb() -> bytes:
    body = _EMPTY_GLB_JSON.encode()
    body += b" " * (-len(body) % 4)
    header = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(body))
    return header + struct.pack("<I4s", len(body), b"JSON") + body


def _canonical(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """The same triangles, with vertices and faces in an order that depends only on their values.

    Earlier steps can hand over the same triangles in a different order on different machines: trimesh groups faces
    with an unstable ``argsort``, and NumPy's x86 sort breaks ties differently from its Arm and WebAssembly sort, so
    Linux and Windows wrote different .glb bytes from macOS. Sorting here makes every platform write the same file.
    """
    # Round so last-bit noise from the transforms (a 0 coming out as 1e-17) cannot change the order or the bytes:
    # positions to 1e-9 m like the JSON files, normals to 6 decimals (found running the build under Pyodide,
    # docs/design-history/web-preview-plan.md). "+ 0.0" turns -0.0 into 0.0, which sorts as equal to it.
    normals = np.round(np.asarray(mesh.vertex_normals, dtype=np.float64), 6) + 0.0
    vertices = np.round(np.asarray(mesh.vertices, dtype=np.float64), 9) + 0.0
    faces = np.asarray(mesh.faces, dtype=np.int64)
    if not len(faces):
        out = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
        out.vertex_normals = normals
        return out
    # Vertices sorted by position, then normal; exact duplicates become one vertex.
    unique, inverse = np.unique(np.hstack([vertices, normals]), axis=0, return_inverse=True)
    faces = inverse.reshape(-1)[faces]
    # Start each triangle at its smallest index (a rotation, so the winding and the front face stay the same), then
    # sort the triangles.
    start = np.argmin(faces, axis=1)[:, None]
    faces = np.take_along_axis(faces, (start + np.arange(3)) % 3, axis=1)
    faces = faces[np.lexsort(faces.T[::-1])]
    out = trimesh.Trimesh(vertices=unique[:, :3], faces=faces, process=False)
    out.vertex_normals = unique[:, 3:]
    return out


def glb_bytes(meshes) -> bytes:
    """Binary glTF with normals and one base-color material per color.

    ``meshes`` is any sequence of objects with ``name``, ``mesh`` (a Trimesh) and ``color`` (RGBA 0..255), such as
    reduce.OutMesh or meshes.Part. Node and mesh both carry the name, so a ``NOSIMPLIFY`` tag reaches AdvantageScope.
    """
    meshes = list(meshes)
    if not meshes:
        return _empty_glb()
    scene = trimesh.Scene()
    materials: dict[tuple[int, int, int, int], PBRMaterial] = {}
    for part in meshes:
        mat = materials.get(part.color)
        if mat is None:
            r, g, b, a = part.color
            mat = PBRMaterial(
                name=f"color_{r:02x}{g:02x}{b:02x}{a:02x}",
                baseColorFactor=[r, g, b, a],
                metallicFactor=0.0,
                roughnessFactor=1.0,
                alphaMode="BLEND" if a < 255 else "OPAQUE",
            )
            materials[part.color] = mat
        mesh = _canonical(part.mesh)
        mesh.visual = TextureVisuals(material=mat)
        scene.add_geometry(mesh, geom_name=part.name, node_name=part.name)
    buf = io.BytesIO(scene.export(file_type="glb", include_normals=True))
    return buf.getvalue()
