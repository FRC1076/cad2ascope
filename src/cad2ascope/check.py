# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""One check of an Onshape export: build the model, draw the previews, write the report and the sweep log.

`cad2ascope app` (native Python, app.py) and the browser page (Pyodide, web/) both run this, so the two show the same
thing. It writes only into ``out_dir``, never into a robot repo, and never generates robot code:

    out_dir/
      advantagescope.yaml        the config used (uploaded, from a robot list, or made from the export)
      advantagescope/Robot_…/    the model: point AdvantageScope's custom assets folder at advantagescope/
      previews/*.png             the preview images, and previews/sweep.wpilog
      report.md                  the report, with the previews section
      page/turntable.png         the picture at the top of the page's result

The browser page offers the whole folder as one zip (``bundle``), because a web page cannot write a folder.
"""

from __future__ import annotations

import io
import math
import re
import shutil
import zipfile
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from cad2ascope.config import FULL_QUALITY_BUDGET, load_config
from cad2ascope.errors import CadError
from cad2ascope.mass import GroupMass
from cad2ascope.reach import Shape
from cad2ascope.touching import RobotParts

SWEEP_LOG = "previews/sweep.wpilog"  # next to the previews, as in a robot repo
CONFIG_FILE = "advantagescope.yaml"
ASSETS = "advantagescope"
PICTURE = "page/turntable.png"  # only for the page to show, so it is not in the zip
MODES = ("repo", "text", "starter")
# The newest time a zip entry can carry is 1980-01-01; fixed, so the same check zips to the same bytes.
ZIP_TIME = (1980, 1, 1, 0, 0, 0)

README = """\
AdvantageScope model of {robot}, made by cad2ascope {version}{where}.

This model is for viewing only. The robot code uses the model that the robot repo's workflow builds.

To see it in AdvantageScope:
1. Unzip this file.
2. In AdvantageScope: App > Use Custom Assets Folder, and pick the "advantagescope" folder from the zip.
3. File > Open Log(s)..., and pick previews/sweep.wpilog. It moves every mechanism, with no robot code.
4. Open a 3D Field tab, and pick the field for the robot's season (for 2027, Evergreen).
   Drag RobotPose to Poses, then drag ComponentPoses onto it.
5. Click the icon next to RobotPose and choose the robot "{robot}".

report.md is the report, and previews/ holds the preview images.
advantagescope.yaml is the config used to build this model. If cad2ascope made it from the export, edit its signals
and ratios to match the robot code, and commit it to the robot repo as cad/advantagescope.yaml.
"""


@dataclass
class CheckResult:
    robot_name: str
    robot_folder: Path  # out_dir/advantagescope/Robot_…
    report: str
    previews: list[dict]  # {"file": "previews/….png", "caption": …}, relative to out_dir
    zero_check_pixels: int
    warnings: int
    notes: list[str] = field(default_factory=list)  # things the page should mention, like a skipped baseline
    sweep_log: str = ""  # relative to out_dir, or "" if there is none
    position: dict = field(default_factory=dict)  # where the sweep log puts the robot: x, y (m), heading (degrees)
    position_help: str = ""  # which corner or center the position is measured from
    config_file: str = ""  # the config used, relative to out_dir, or "" when it is the repo's own file
    picture: str = ""  # the robot on a turntable, relative to out_dir
    camera_link: dict = field(default_factory=dict)  # the cameras for frc-camera-pose (camera_link.py)
    systemcore: dict = field(default_factory=dict)  # the cameras for Systemcore's vision (systemcore.py)
    elastic: dict = field(default_factory=dict)  # a first Elastic dashboard (elastic.py)
    masses: list[GroupMass] = field(default_factory=list)  # for the page's robot numbers (robot_numbers.py)
    shape: Shape | None = None  # for the page's reach check (reach.py)
    parts: RobotParts | None = None  # for the page's crash check (touching.py)


def run_check(
    zip_path: Path,
    out_dir: Path,
    mode: str,
    config_text: str = "",
    *,
    repo_config: Path | None = None,
    repo_root: Path | None = None,
    previous_manifest: bytes | None = None,
    robot_name: str = "",
    links: dict | None = None,
    wpilib: int | None = None,
    full_quality: bool = False,
    baseline_note: str = "",
    progress: Callable[[str], None] | None = None,
) -> CheckResult:
    """Check one export. Raises CadError, in the student's words, for anything they must fix.

    ``mode`` says where the config comes from:
    - "repo": the file ``repo_config`` in the checkout at ``repo_root`` (cad2ascope app started in a robot repo);
    - "text": ``config_text``, an uploaded config or one read from a robot repo on GitHub;
    - "starter": made from the export, as `cad2ascope init` does, named ``robot_name`` if given.
      ``links`` says which mates move together and which move in reverse, and ``wpilib`` is its season
      (inspect_cmd.init_text).

    ``previous_manifest`` is the robot's last committed manifest.json, so the report says what moved since then.
    In repo mode it is read from the checkout. ``baseline_note`` ends the note shown when an uploaded config's camera
    baseline is dropped (it lives in the robot repo, which the check cannot see).
    ``full_quality`` keeps more detail (build.build). A starter config gets the higher budget too.
    """
    from cad2ascope.build import build
    from cad2ascope.camera_link import camera_link
    from cad2ascope.elastic import elastic
    from cad2ascope.export import load_export
    from cad2ascope.inspect_cmd import init_text
    from cad2ascope.render import preview_markdown, render_folder
    from cad2ascope.sweep import read_manifest
    from cad2ascope.systemcore import systemcore_cameras

    stage = progress or (lambda _msg: None)
    notes: list[str] = []
    out_dir.mkdir(parents=True, exist_ok=True)
    config_file = CONFIG_FILE
    root = out_dir
    if mode == "repo":
        if repo_config is None:
            raise CadError(
                "No cad/advantagescope.yaml was found where the app was started. Pick another config option."
            )
        config_path, root, config_file = repo_config, repo_root or repo_config.parent.parent, ""
    elif mode == "text":
        if not config_text.strip():
            raise CadError("The config file is empty. Choose the robot repo's cad/advantagescope.yaml.")
        config_path = out_dir / CONFIG_FILE
        text, dropped = without_baseline(config_text)
        if dropped:
            notes.append("The camera baseline comparison was skipped, because it needs the robot repo." + baseline_note)
        config_path.write_text(text, encoding="utf-8", newline="\n")
    elif mode == "starter":
        stage("Making a starter config from the export")
        name = robot_name.strip()
        if len(name) > 60:
            raise CadError("The robot name is too long. Use 60 characters or fewer, for example 2026 Robot.")
        with load_export(zip_path) as export:
            text = init_text(export.robot, name=name or None, links=links, wpilib=wpilib, full_quality=full_quality)
        config_path = out_dir / CONFIG_FILE
        config_path.write_text(text, encoding="utf-8", newline="\n")
    else:
        raise CadError(f"Unknown config choice {mode!r}.")

    cfg = load_config(config_path)
    if full_quality and mode != "starter" and cfg.mesh.triangle_budget < FULL_QUALITY_BUDGET:
        notes.append(
            "Only this model is full quality. For the robot repo's model, set mesh.triangle_budget to "
            f"{FULL_QUALITY_BUDGET} in its config."
        )
    assets = out_dir / ASSETS
    if mode == "repo" and previous_manifest is None:
        committed = root / "assets" / "advantagescope" / cfg.robot.folder / "manifest.json"
        if committed.is_file():
            previous_manifest = committed.read_bytes()
    if previous_manifest:
        # build() compares with a manifest.json already in the robot folder, as it does in a robot repo.
        (assets / cfg.robot.folder).mkdir(parents=True, exist_ok=True)
        (assets / cfg.robot.folder / "manifest.json").write_bytes(previous_manifest)

    result = build(
        zip_path,
        config_path,
        assets,
        root,
        progress=stage,
        sweep_log=out_dir / SWEEP_LOG,
        full_quality=full_quality,
    )
    rendered = render_folder(result.folder, out_dir / "previews", progress=stage, turntable=out_dir / PICTURE)
    report = (
        (result.folder / "report.md").read_text(encoding="utf-8").rstrip()
        + "\n\n"
        + preview_markdown(rendered, "previews")
    )
    (out_dir / "report.md").write_text(report, encoding="utf-8", newline="\n")
    position: dict = {}
    position_help = ""
    if result.sweep is not None:
        position = asdict(result.sweep.position)
        position_help = result.sweep.position_help
        notes += result.sweep.notes
    manifest = read_manifest(result.folder)
    return CheckResult(
        robot_name=cfg.robot.name,
        robot_folder=result.folder,
        report=report,
        previews=[{"file": f"previews/{p.file}", "caption": p.caption} for p in rendered.previews],
        zero_check_pixels=rendered.zero_check_pixels,
        warnings=len(result.warnings),
        notes=notes,
        sweep_log=SWEEP_LOG if (out_dir / SWEEP_LOG).is_file() else "",
        position=position,
        position_help=position_help,
        config_file=config_file,
        picture=PICTURE,
        camera_link=camera_link(manifest),
        systemcore=systemcore_cameras(manifest),
        elastic=elastic(manifest, result.shape),
        masses=result.masses,
        shape=result.shape,
        parts=result.parts,
    )


def list_mechanisms(zip_path: Path) -> dict:
    """The export's moving mates, for the page's "Moving parts" step (inspect_cmd.mechanisms)."""
    from cad2ascope.export import load_export
    from cad2ascope.inspect_cmd import mechanisms

    with load_export(zip_path) as export:
        return mechanisms(export.robot)


def rewrite_sweep_log(robot_folder: Path, out_dir: Path, x, y, heading) -> dict:
    """Write the sweep log again with the robot at (x, y) meters, heading degrees, without rebuilding.

    Returns {"position", "warnings", "notes"}. Raises CadError for numbers it cannot use.
    """
    from cad2ascope.sweep import Position, read_manifest, write_sweep_log

    try:
        values = [float(v) for v in (x, y, heading)]
    except (TypeError, ValueError):
        values = []
    if len(values) != 3 or not all(math.isfinite(v) for v in values):
        raise CadError("X, Y and heading must be numbers: meters for X and Y, degrees for heading.")
    sweep = write_sweep_log(read_manifest(robot_folder), out_dir / SWEEP_LOG, Position(*values))
    return {"position": asdict(sweep.position), "warnings": sweep.warnings, "notes": sweep.notes}


def without_baseline(text: str) -> tuple[str, bool]:
    """Drop an uploaded config's camera baseline: its path points into the robot repo, which a check cannot see."""
    import yaml

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return text, False  # load_config reports the problem in its own words
    cams = data.get("cameras") if isinstance(data, dict) else None
    if isinstance(cams, dict) and cams.get("baseline"):
        cams.pop("baseline")
        return yaml.safe_dump(data, sort_keys=False), True
    return text, False


def bundle(out_dir: Path, result: CheckResult, where: str = "") -> tuple[str, bytes]:
    """The whole check as one zip, for the browser page's Download button: (file name, bytes).

    Same files in the same order with fixed times, so the same check always zips to the same bytes.
    """
    from cad2ascope import __version__

    slug = re.sub(r"[^A-Za-z0-9_\-]+", "_", result.robot_folder.name).strip("_") or "robot"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:

        def add(name: str, data: bytes) -> None:
            info = zipfile.ZipInfo(name, ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)

        readme = README.format(robot=result.robot_name, version=__version__, where=f" {where}" if where else "")
        add("README.txt", readme.encode("utf-8"))
        files = sorted(p for p in out_dir.rglob("*") if p.is_file())
        for path in files:
            rel = path.relative_to(out_dir).as_posix()
            if rel in ("README.txt", PICTURE):
                continue
            add(rel, path.read_bytes())
    return f"cad2ascope-{slug}.zip", buf.getvalue()


def clear(out_dir: Path) -> None:
    """Empty ``out_dir`` before the next check, so a download never mixes two robots."""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
