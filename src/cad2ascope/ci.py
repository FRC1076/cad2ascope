# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""`cad2ascope ci`: everything the robot repo's "Update robot model" workflow does, in one tested command (PLAN §8.1).

1. Source: exactly one zip in cad/drops/ (manual export, no key needed), else the Onshape API (latest Version,
   a named Version, or the workspace as a preview).
2. Build the AdvantageScope folder and the sweep log, generate RobotModel.java and its test, render preview PNGs.
3. Write the pull request body (report.md plus previews and a link to the sweep log) and delete the processed zip, so drops do not pile up.
4. Tell the workflow what happened through $GITHUB_OUTPUT: mode, title, report path, whether robot code will need
   changes before it compiles, and which Java version the robot project needs.

The workflow then runs ./gradlew test and commits or opens a pull request. Nothing merges automatically.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from cad2ascope.build import build
from cad2ascope.codegen import generate, source_description, write
from cad2ascope.config import load_config
from cad2ascope.errors import CadError
from cad2ascope.onshape import fetch
from cad2ascope.render import preview_markdown, render_folder
from cad2ascope.sweep import SweepLog

JAVA_VERSIONS = {
    2026: "17",
    2027: "25",
}  # by WPILib year; WPILib 2027's jars need Java 25 (readiness-checks.md section 1)
BREAKING_MARK = "> **Robot code changes needed:**"


@dataclass
class CiResult:
    mode: str  # "drop", "version" or "workspace"
    title: str
    report: Path
    breaking: bool
    zip_removed: Path | None
    warnings: list[str]
    java: str = "17"  # the Java version the robot project builds with, for the workflow's setup-java step


def find_drop(drops: Path) -> Path | None:
    zips = sorted(p for p in drops.glob("*.zip") if p.is_file()) if drops.is_dir() else []
    if len(zips) > 1:
        names = ", ".join(p.name for p in zips)
        raise CadError(
            f"There are {len(zips)} zips in {drops} ({names}). Drop one Onshape export at a time: delete the extra ones "
            "on your branch and push again."
        )
    return zips[0] if zips else None


def run_ci(
    config_path: str | Path,
    repo_root: str | Path = ".",
    drops: str = "cad/drops",
    out: str = "assets/advantagescope",
    previews: str = "cad/previews",
    report: str = "build/cad2ascope/report.md",
    version: str | None = None,
    workspace: bool = False,
    link_base: str = "",
    render: bool = True,
    cache_dir: Path | None = None,
    log=lambda msg: None,
) -> CiResult:
    root = Path(repo_root).resolve()
    cfg = load_config(root / config_path)
    drop = find_drop(root / drops)
    onshape = None
    if drop is not None:
        mode, export = "drop", drop
        title = f"Update robot model from dropped export {drop.name}"
        log(f"Using the dropped export {drop.relative_to(root)} (no Onshape API calls).")
    else:
        if not cfg.robot.onshape_url:
            raise CadError(
                f"There is no zip in {drops}/. Export the robot from Onshape as a URDF zip and upload it into "
                f"{drops}/ on a branch, as procedure P2 (Update the robot model, in docs/robot-model/) says. (Exporting straight from Onshape needs robot.onshape_url in {config_path}, "
                "but that route is set aside for now.)"
            )
        wanted = version or cfg.robot.version
        got = fetch(
            cfg.robot.onshape_url, wanted, cfg.robot.configuration, workspace=workspace, cache_dir=cache_dir, log=log
        )
        export, onshape = got.zip_path, got.source
        if workspace:
            mode, title = "workspace", "Preview robot model from the Onshape workspace"
        else:
            mode, title = "version", f'Update robot model from Onshape version "{got.source.get("version_name")}"'

    sweep_path = root / previews / "sweep.wpilog"
    result = build(export, root / config_path, root / out, root, onshape_source=onshape, sweep_log=sweep_path)
    java, test = generate(
        result.model,
        result.cameras,
        result.frames,
        source_description(onshape, result.source_name, result.source_sha256),
    )
    for w in write(java, test, result.model.config, root).warnings:
        result.model.warnings.add(w)

    body = (result.folder / "report.md").read_text(encoding="utf-8")
    if render:
        rendered = render_folder(result.folder, root / previews)
        body = body.rstrip() + "\n\n" + preview_markdown(rendered, link_base)
        if rendered.zero_check_pixels:
            result.model.warnings.add(
                f"Zero-pose check: {rendered.zero_check_pixels} pixels differ between zero poses and no poses."
            )
    body = body.rstrip() + "\n\n" + sweep_markdown(result.sweep, link_base) + "\n"
    report_path = root / report
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(body, encoding="utf-8", newline="\n")

    removed = None
    if drop is not None:
        drop.unlink()
        removed = drop
    return CiResult(
        mode,
        title,
        report_path,
        body.startswith(BREAKING_MARK),
        removed,
        list(result.model.warnings),
        JAVA_VERSIONS[cfg.codegen.wpilib],
    )


def sweep_markdown(sweep: SweepLog | None, link_base: str) -> str:
    """The report's link to sweep.wpilog, which sits next to the previews (docs/design-history/sweep-log-plan.md)."""
    base = link_base.rstrip("/") + "/" if link_base else ""
    lines = [
        "## Sweep log",
        "",
        f"[sweep.wpilog]({base}sweep.wpilog): open it in AdvantageScope to watch every mechanism move through its "
        "range, with no robot code. The robot spins once in place at the center of the field, then each mechanism "
        "moves on its own, one at a time. Procedure P4 says how to open it.",
    ]
    if sweep is not None:
        lines += ["", f"It is {sweep.duration_s:g} seconds long."]
        lines += [f"- {n}" for n in sweep.notes]
    return "\n".join(lines)


def write_github_output(result: CiResult, repo_root: Path, path: str | None = None) -> None:
    repo_root = Path(repo_root).resolve()
    """Append step outputs for GitHub Actions ($GITHUB_OUTPUT). Values are single lines."""
    target = path or os.environ.get("GITHUB_OUTPUT")
    if not target:
        return
    values = {
        "mode": result.mode,
        "title": result.title.replace("\n", " "),
        # Paths with "/" on every platform: the workflow and Markdown links read them.
        "report": (
            result.report.relative_to(repo_root) if result.report.is_relative_to(repo_root) else result.report
        ).as_posix(),
        "breaking": "true" if result.breaking else "false",
        "java": result.java,
        "zip_removed": result.zip_removed.relative_to(repo_root).as_posix() if result.zip_removed else "",
    }
    with open(target, "a", encoding="utf-8", newline="\n") as f:
        for k, v in values.items():
            f.write(f"{k}={v}\n")
