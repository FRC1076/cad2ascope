# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Place each group's meshes in robot frame (PLAN §6.4 step 5) and write .glb files.

Placement here; filtering, merging by color and decimation are in reduce.py. What the written files guarantee,
because AdvantageScope needs it (Phase 0, B6):

- every mesh has normals (AdvantageScope discards meshes without them),
- every mesh has one material with a base color (AdvantageScope ignores vertex colors and textures), and
- that base color is linear light, as glTF defines it. Everywhere else in cad2ascope a color is sRGB, 0 to 255, the
  numbers people pick in CAD (docs/design-history/colors-plan.md).

Source meshes with per-face or per-vertex colors are split into one piece per color. Each piece remembers its link
and its mesh file name, so reduce.py can match ``exclude_names`` and ``keep_detail`` patterns against whole parts.
"""

from __future__ import annotations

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

DEFAULT_COLOR = (180, 180, 180, 255)  # for a mesh that says nothing about its color
WHITE = (255, 255, 255, 255)
COLOR_NAME = "color_"  # a written material is named this plus its sRGB color: color_rrggbbaa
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


def linear(value: int) -> float:
    """One sRGB color channel (0..255) as linear light (0..1), which is what glTF's ``baseColorFactor`` holds."""
    v = value / 255.0
    return round(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4, 9)


def _material_color(material) -> tuple[int, int, int, int]:
    """A source mesh's color. Onshape writes the sRGB color there unconverted (export.py, item 8), so it is kept.

    A glTF material with no base color is white: glTF says so, and Onshape leaves the color out for a white part
    (export.py, item 9). That holds with a texture too, because AdvantageScope drops textures.
    """
    if isinstance(material, PBRMaterial):  # what trimesh makes of a glTF material; its color is always 0..255
        return WHITE if material.baseColorFactor is None else _rgba(material.baseColorFactor)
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


def bounds_in_frame(export: Export, frame_from_world: np.ndarray, axes=(0, 1, 2)) -> np.ndarray | None:
    """The robot's lowest and highest vertex along each of ``axes`` at the export pose: a (2, n) array.

    ``frame_from_world`` turns the export's root frame into the frame to measure in. None if nothing is visible.
    """
    robot, axes = export.robot, list(axes)
    low, high = np.full(len(axes), math.inf), np.full(len(axes), -math.inf)
    for link_name, pose in robot.world_poses().items():
        for visual in robot.links[link_name].visuals:
            path = export.resolve_mesh(visual.mesh)
            scale = make_transform()
            scale[:3, :3] = np.diag(visual.scale)
            rows = (frame_from_world @ pose @ visual.origin @ scale)[axes]
            for mesh, _color in load_cached(export, path):
                points = np.asarray(mesh.vertices) @ rows[:, :3].T + rows[:, 3]
                if len(points):
                    low, high = np.minimum(low, points.min(axis=0)), np.maximum(high, points.max(axis=0))
    return None if low[0] > high[0] else np.array([low, high])


def heights_in_frame(export: Export, frame: str) -> tuple[float, float] | None:
    """Lowest and highest vertex z of every visible part at the export pose, in the frame of link ``frame``.

    grouping.build_model uses these to tell whether ``ascope_origin``'s +Z points down. None if the frame is not in
    the export (build_model reports that) or nothing is visible.
    """
    if frame not in export.robot.links:
        return None
    box = bounds_in_frame(export, invert(export.robot.world_poses()[frame]), axes=[2])
    return None if box is None else (float(box[0, 0]), float(box[1, 0]))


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


def _write_linear_colors(tree: dict) -> None:
    """Put each material's linear color in the glTF tree, at full precision, from the sRGB color in its name.

    PBRMaterial keeps colors in 8 bits. That is fine for sRGB, but too coarse for linear light: the 64 darkest sRGB
    steps would share 14 numbers.
    """
    for material in tree.get("materials", []):
        r, g, b, a = bytes.fromhex(material["name"].removeprefix(COLOR_NAME))
        material["pbrMetallicRoughness"]["baseColorFactor"] = [linear(r), linear(g), linear(b), a / 255.0]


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
                name=f"{COLOR_NAME}{r:02x}{g:02x}{b:02x}{a:02x}",
                baseColorFactor=[r, g, b, a],
                metallicFactor=0.0,
                roughnessFactor=1.0,
                alphaMode="BLEND" if a < 255 else "OPAQUE",
            )
            materials[part.color] = mat
        mesh = _canonical(part.mesh)
        mesh.visual = TextureVisuals(material=mat)
        scene.add_geometry(mesh, geom_name=part.name, node_name=part.name)
    return scene.export(file_type="glb", include_normals=True, tree_postprocessor=_write_linear_colors)
