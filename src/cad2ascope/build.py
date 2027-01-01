# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""`cad2ascope build`: URDF export + team config -> AdvantageScope robot folder (PLAN §6.4)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from cad2ascope.ascope import config_json, manifest_json, write_json
from cad2ascope.cameras import Camera, Frame, check_cameras, find_cameras, find_frames
from cad2ascope.config import FULL_QUALITY_BUDGET, Config, load_config
from cad2ascope.connectors import repair_connectors
from cad2ascope.errors import CadError
from cad2ascope.export import Export, load_export
from cad2ascope.grouping import Model, build_model, check_names
from cad2ascope.mass import GroupMass, group_masses, set_masses
from cad2ascope.meshes import glb_bytes, heights_in_frame, place_groups
from cad2ascope.moved_twice import repair_moved_twice
from cad2ascope.reach import Shape, robot_shape
from cad2ascope.reduce import MeshStats, reduce_groups
from cad2ascope.report import load_baseline
from cad2ascope.report import render as render_report
from cad2ascope.sweep import DEFAULT_SWEEP_LOG, SweepLog, write_sweep_log
from cad2ascope.touching import RobotParts, robot_parts
from cad2ascope.wheels import find_wheels

DEFAULT_OUT = "assets/advantagescope"


@dataclass
class BuildResult:
    folder: Path
    model: Model
    cameras: list[Camera]
    frames: list[Frame]
    files: dict[str, int]  # file name -> bytes
    mesh: MeshStats | None = None
    source_name: str = ""
    source_sha256: str = ""
    sweep_log: Path | None = None  # where the sweep log went (docs/design-history/sweep-log-plan.md)
    sweep: SweepLog | None = None
    masses: list[GroupMass] = field(default_factory=list)  # the base's, then each component's
    shape: Shape | None = None  # the corners of the robot's parts, for the page's reach check (reach.py)
    parts: RobotParts | None = None  # for the page's crash check (touching.py)

    @property
    def warnings(self) -> list[str]:
        return list(self.model.warnings)


def read_model(export: Export, config: Config) -> Model:
    """The robot in an open export, with misplaced subassemblies and connectors put back and every warning added.

    Tools built on cad2ascope should call this instead of ``build_model``, so they get the same repairs.
    """
    check_names(export.robot, config)  # so a mistake in the config is reported before any mesh is read
    notes = repair_moved_twice(export)  # before anything looks at where the parts are
    notes += repair_connectors(export, config)  # measured against the parts, so after they are in place
    model = build_model(export.robot, config, lambda: heights_in_frame(export, config.robot.origin_frame))
    for note in notes:
        model.warnings.add(note)
    return model


def analyze(export_path: str | Path, config: Config, repo_root: Path) -> tuple[Model, list[Camera], list[Frame]]:
    """Everything except writing files; also what `codegen` will reuse in Phase 3."""
    with load_export(export_path) as export:
        model = read_model(export, config)
        cameras = find_cameras(model, repo_root)
        check_cameras(export, model, cameras)
        return model, cameras, find_frames(model)


def build(
    export_path: str | Path,
    config_path: str | Path,
    out_root: str | Path = DEFAULT_OUT,
    repo_root: str | Path = ".",
    onshape_source: dict | None = None,
    progress: Callable[[str], None] | None = None,
    sweep_log: str | Path | None = DEFAULT_SWEEP_LOG,
    full_quality: bool = False,
) -> BuildResult:
    """Build the robot folder. Raises CadError for problems the student must fix; nothing is written in that case.

    ``progress``, if given, is called with a short description of each stage (used by `cad2ascope app`).
    ``sweep_log`` is where the sweep log goes, with the robot at the field center (None: no log).
    ``full_quality`` raises the config's triangle budget to FULL_QUALITY_BUDGET, and never lowers it.
    """
    step = progress or (lambda _msg: None)
    config = load_config(config_path)
    repo_root = Path(repo_root)
    export_path = Path(export_path)
    step("Reading the export")
    with load_export(export_path) as export:
        step("Finding the moving parts")
        model = read_model(export, config)
        cameras = find_cameras(model, repo_root)
        check_cameras(export, model, cameras)
        frames = find_frames(model)
        step("Placing the parts")
        groups = place_groups(model, export)
        weights = set_masses(config.mass)
        masses = group_masses(model, export, weights)
        shape = robot_shape(groups, config.robot.ftc)
        parts = robot_parts(groups, config.mesh.exclude_names)
        wheels = find_wheels(groups[0], config.mesh)  # before the meshes are simplified, which moves them
        step("Reducing the meshes")
        mesh = config.mesh
        if full_quality:
            mesh = replace(mesh, triangle_budget=max(mesh.triangle_budget, FULL_QUALITY_BUDGET))
        reduced, stats = reduce_groups(groups, mesh, model.warnings)
        step("Writing the model files")
        blobs = {g.file: glb_bytes(g.meshes) for g in reduced}
        sha = export.sha256

    folder = Path(out_root) / config.robot.folder
    if folder.exists() and not folder.is_dir():
        raise CadError(f"{folder} exists and is not a folder. Move it out of the way and run again.")
    baseline = None
    if config.cameras.baseline:
        path = repo_root / config.cameras.baseline
        if not path.is_file():
            raise CadError(f"cameras.baseline points at {path}, which does not exist. Fix the path or remove the line.")
        baseline = load_baseline(path)
    folder.mkdir(parents=True, exist_ok=True)
    previous = None
    if (folder / "manifest.json").is_file():
        try:
            previous = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        except ValueError:
            previous = None
    # Remove only files this tool writes, so a stale model_5.glb cannot linger after a joint is removed.
    for old in [*folder.glob("model*.glb"), folder / "config.json", folder / "manifest.json", folder / "report.md"]:
        if old.is_file():
            old.unlink()
    for name, data in blobs.items():
        (folder / name).write_bytes(data)
    sizes = {name: len(data) for name, data in blobs.items()}
    write_json(folder / "config.json", config_json(model, cameras))
    manifest = manifest_json(
        model,
        cameras,
        frames,
        reduced,
        sizes,
        masses,
        weights,
        export_path.name,
        sha,
        stats,
        onshape_source,
        wheels,
    )
    # "°" and not "\u00b0", because AdvantageKit's project templates rewrite it that way in every build.
    write_json(folder / "manifest.json", manifest, ascii_only=False)
    # Render from the JSON round trip, so the report reads exactly what the next run will read back.
    (folder / "report.md").write_text(
        render_report(json.loads(json.dumps(manifest)), previous, baseline), encoding="utf-8", newline="\n"
    )
    result = BuildResult(
        folder, model, cameras, frames, sizes, stats, export_path.name, sha, masses=masses, shape=shape, parts=parts
    )
    if sweep_log is not None:
        step("Writing the sweep log")
        result.sweep = write_sweep_log(json.loads(json.dumps(manifest)), sweep_log)
        result.sweep_log = Path(sweep_log)
    return result
