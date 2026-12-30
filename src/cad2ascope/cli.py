# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Command-line entry point (PLAN §6.2). Errors exit 1, warnings exit 0, so CI can tell them apart (§6.6)."""

from __future__ import annotations

import argparse
import sys

from cad2ascope import __version__
from cad2ascope.config import CONFIG_NAME
from cad2ascope.errors import CadError

SWEEP_DEFAULT = "cad/previews/sweep.wpilog"  # sweep.DEFAULT_SWEEP_LOG; kept here so --help stays fast
FULL_QUALITY_HELP = "keep more detail, such as rows of small holes; the files are bigger and load more slowly"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cad2ascope",
        description="Create an AdvantageScope-compatible robot model from an Onshape robot assembly.",
    )
    parser.add_argument("--version", action="version", version=f"cad2ascope {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="command")

    p = sub.add_parser("inspect", help="print the joints and parts in an Onshape URDF export")
    p.add_argument("export", help="URDF zip downloaded from Onshape (or its unzipped folder)")

    p = sub.add_parser("init", help=f"write a starter {CONFIG_NAME} from an export")
    p.add_argument("export", help="URDF zip downloaded from Onshape")
    p.add_argument("-o", "--output", default=CONFIG_NAME, help=f"where to write it (default {CONFIG_NAME})")
    p.add_argument("--name", help="robot name shown in AdvantageScope (default: the export's name)")
    p.add_argument("--folder", help="output folder name, Robot_<something> (default: from the name)")
    p.add_argument("--force", action="store_true", help="replace an existing config")
    p.add_argument("--full-quality", action="store_true", help=FULL_QUALITY_HELP)

    p = sub.add_parser("build", help="build the AdvantageScope robot folder from an export")
    p.add_argument("export", help="URDF zip downloaded from Onshape")
    p.add_argument("-c", "--config", default=CONFIG_NAME, help=f"team config (default {CONFIG_NAME})")
    p.add_argument(
        "-o", "--out", default="assets/advantagescope", help="custom assets folder (default assets/advantagescope)"
    )
    p.add_argument("--repo-root", default=".", help="robot repo root, for relative paths in the config (default .)")
    p.add_argument(
        "--sweep-log",
        default=SWEEP_DEFAULT,
        help=f"where to write the sweep log for AdvantageScope (default {SWEEP_DEFAULT})",
    )
    p.add_argument("--full-quality", action="store_true", help=FULL_QUALITY_HELP)

    p = sub.add_parser("codegen", help="write RobotModel.java and its test from an export")
    p.add_argument("export", help="URDF zip downloaded from Onshape")
    p.add_argument("-c", "--config", default=CONFIG_NAME, help=f"team config (default {CONFIG_NAME})")
    p.add_argument("--repo-root", default=".", help="robot repo root; codegen paths are relative to it (default .)")

    p = sub.add_parser("render", help="write preview PNGs of a built robot folder")
    p.add_argument("folder", help="the built robot folder, e.g. assets/advantagescope/Robot_1234_2027")
    p.add_argument("-o", "--out", default="cad/previews", help="where to write the PNGs (default cad/previews)")

    p = sub.add_parser("sweep-log", help="write the sweep log again, for a different spot on the field")
    p.add_argument("folder", help="the built robot folder, e.g. assets/advantagescope/Robot_1234_2027")
    p.add_argument("-o", "--out", default=SWEEP_DEFAULT, help=f"where to write it (default {SWEEP_DEFAULT})")
    p.add_argument(
        "--position",
        nargs=3,
        type=float,
        metavar=("X", "Y", "HEADING"),
        help="where the robot sits: X and Y in meters from the blue corner (from the center of the field for WPILib 2027 and FTC robots), heading in degrees (default: field center, facing the red alliance)",
    )

    p = sub.add_parser("drive", help="drive the robot model around the field in AdvantageScope with a gamepad")
    p.add_argument("folder", help="the built robot folder, e.g. assets/advantagescope/Robot_1234_2027")
    p.add_argument(
        "--position",
        nargs=3,
        type=float,
        metavar=("X", "Y", "HEADING"),
        help="where the robot starts: X and Y in meters from the blue corner (from the center of the field for WPILib 2027 and FTC robots), heading in degrees (default: field center, facing the red alliance)",
    )
    p.add_argument("--record", metavar="FILE", help="also save the drive to this .wpilog, to share or replay later")

    p = sub.add_parser(
        "ci", help="what the robot repo's GitHub Actions workflow runs (drop or API, build, code, previews)"
    )
    p.add_argument("-c", "--config", default=CONFIG_NAME, help=f"team config (default {CONFIG_NAME})")
    p.add_argument("--version", dest="onshape_version", default="", help="Onshape Version name (blank = robot.version)")
    p.add_argument("--workspace", action="store_true", help="export the live workspace instead of a Version (preview)")
    p.add_argument("--drops", default="cad/drops", help="folder students drop export zips into (default cad/drops)")
    p.add_argument(
        "-o", "--out", default="assets/advantagescope", help="custom assets folder (default assets/advantagescope)"
    )
    p.add_argument("--previews", default="cad/previews", help="where preview PNGs go (default cad/previews)")
    p.add_argument("--report", default="build/cad2ascope/report.md", help="pull request body to write")
    p.add_argument("--link-base", default="", help="URL prefix for preview images in the report")
    p.add_argument("--no-render", action="store_true", help="skip preview PNGs")
    p.add_argument("--repo-root", default=".", help="robot repo root (default .)")
    p.add_argument("--cache-dir", help="where exports are cached (default ~/.cache/cad2ascope or $CAD2ASCOPE_CACHE)")

    p = sub.add_parser("fetch", help="export the assembly from Onshape through the API (cached by Version)")
    p.add_argument("-c", "--config", default=CONFIG_NAME, help=f"team config (default {CONFIG_NAME})")
    p.add_argument("--workspace", action="store_true", help="export the live workspace instead of a Version (preview)")
    p.add_argument("--version", dest="onshape_version", help="Onshape Version name to export (overrides robot.version)")
    p.add_argument("--cache-dir", help="where exports are cached (default ~/.cache/cad2ascope or $CAD2ASCOPE_CACHE)")

    p = sub.add_parser("run", help="fetch from Onshape (or use --zip), then build")
    p.add_argument("-c", "--config", default=CONFIG_NAME, help=f"team config (default {CONFIG_NAME})")
    p.add_argument("--zip", help="use this URDF zip (for example one dropped in cad/drops/) instead of the API")
    p.add_argument("--workspace", action="store_true", help="export the live workspace instead of a Version (preview)")
    p.add_argument("--version", dest="onshape_version", help="Onshape Version name to export (overrides robot.version)")
    p.add_argument("--cache-dir", help="where exports are cached (default ~/.cache/cad2ascope or $CAD2ASCOPE_CACHE)")
    p.add_argument(
        "-o", "--out", default="assets/advantagescope", help="custom assets folder (default assets/advantagescope)"
    )
    p.add_argument("--repo-root", default=".", help="robot repo root, for relative paths in the config (default .)")
    p.add_argument(
        "--sweep-log",
        default=SWEEP_DEFAULT,
        help=f"where to write the sweep log for AdvantageScope (default {SWEEP_DEFAULT})",
    )
    p.add_argument("--full-quality", action="store_true", help=FULL_QUALITY_HELP)

    p = sub.add_parser(
        "app", help="open the cad2ascope page on this computer, to build a model for AdvantageScope from an export"
    )
    p.add_argument("-c", "--config", help=f"team config to offer (default {CONFIG_NAME} if it exists here)")
    p.add_argument("--repo-root", default=".", help="robot repo root, for relative paths in the config (default .)")
    p.add_argument("--port", type=int, default=0, help="port on 127.0.0.1 (default: any free port)")
    p.add_argument("--no-browser", action="store_true", help="print the address instead of opening the browser")
    return parser


def _fetch(args):
    from pathlib import Path

    from cad2ascope.config import load_config
    from cad2ascope.onshape import fetch

    cfg = load_config(args.config)
    if not cfg.robot.onshape_url:
        raise CadError(
            f"{args.config} has no robot.onshape_url. Paste the main assembly's URL there, or pass a zip with --zip."
        )
    return fetch(
        cfg.robot.onshape_url,
        args.onshape_version or cfg.robot.version,
        cfg.robot.configuration,
        workspace=args.workspace,
        cache_dir=Path(args.cache_dir) if args.cache_dir else None,
        log=lambda m: print(m, file=sys.stderr),
    )


def _codegen(model, cameras, frames, source: str, repo_root: str) -> None:
    from pathlib import Path

    from cad2ascope.codegen import FTC_WARNING, generate, write

    java, test = generate(model, cameras, frames, source)
    if model.config.robot.ftc:
        print(f"Warning: {FTC_WARNING}", file=sys.stderr)
    written = write(java, test, model.config, Path(repo_root))
    for w in written.warnings:
        print(f"Warning: {w}", file=sys.stderr)
    for p in written.generated:
        print(f"Generated {p}")
    for p in written.created:
        print(f"Created {p} (yours to edit from now on)")


def _print_sweep(sweep) -> None:
    for w in sweep.warnings:
        print(f"Warning: {w}", file=sys.stderr)
    for n in sweep.notes:
        print(f"Note: {n}", file=sys.stderr)


def _print_build(result) -> None:
    for w in result.warnings:
        print(f"Warning: {w}", file=sys.stderr)
    if result.model.origin_flipped:
        origin = result.model.config.robot.origin_frame
        print(
            f"{origin}'s Z axis pointed down in the export, so cad2ascope turned the robot frame over. "
            "Nothing needs to change in Onshape."
        )
    if result.sweep is not None:
        _print_sweep(result.sweep)
    comps = len(result.model.components)
    log = f" Sweep log: {result.sweep_log}." if result.sweep_log is not None else ""
    print(
        f"Built {result.folder}: base model + {comps} moving component{'s' if comps != 1 else ''}, "
        f"{len(result.cameras)} camera(s), {len(result.frames)} frame(s), {len(result.warnings)} warning(s).{log}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    try:
        if args.command == "inspect":
            from cad2ascope.inspect_cmd import inspect

            print(inspect(args.export))
        elif args.command == "init":
            from cad2ascope.inspect_cmd import init

            out = init(
                args.export,
                args.output,
                force=args.force,
                name=args.name,
                folder=args.folder,
                full_quality=args.full_quality,
            )
            print(f"Wrote {out}. Fill in signals, ratios and directions, then run 'cad2ascope build'.")
        elif args.command == "build":
            from cad2ascope.build import build

            _print_build(
                build(
                    args.export,
                    args.config,
                    args.out,
                    args.repo_root,
                    sweep_log=args.sweep_log,
                    full_quality=args.full_quality,
                )
            )
        elif args.command == "fetch":
            got = _fetch(args)
            print(got.zip_path)
            print(f"{'Cached' if got.cached else 'Exported'}; {got.calls} API call(s).", file=sys.stderr)
        elif args.command == "run":
            from cad2ascope.build import build
            from cad2ascope.codegen import source_description

            if args.zip:
                result = build(
                    args.zip,
                    args.config,
                    args.out,
                    args.repo_root,
                    sweep_log=args.sweep_log,
                    full_quality=args.full_quality,
                )
                source = source_description(None, result.source_name, result.source_sha256)
            else:
                got = _fetch(args)
                result = build(
                    got.zip_path,
                    args.config,
                    args.out,
                    args.repo_root,
                    onshape_source=got.source,
                    sweep_log=args.sweep_log,
                    full_quality=args.full_quality,
                )
                source = source_description(got.source, result.source_name, result.source_sha256)
            _print_build(result)
            _codegen(result.model, result.cameras, result.frames, source, args.repo_root)
        elif args.command == "render":
            from pathlib import Path

            from cad2ascope.render import render_folder

            res = render_folder(Path(args.folder), Path(args.out))
            for p in res.previews:
                print(Path(args.out) / p.file)
            check = "pass" if res.zero_check_pixels == 0 else f"{res.zero_check_pixels} pixels differ"
            print(f"Zero-pose check (zero poses vs no poses): {check}", file=sys.stderr)
            if res.zero_check_pixels:
                return 1
        elif args.command == "sweep-log":
            from pathlib import Path

            from cad2ascope.sweep import Position, read_manifest, write_sweep_log

            position = Position(*args.position) if args.position else None
            sweep = write_sweep_log(read_manifest(Path(args.folder)), args.out, position)
            _print_sweep(sweep)
            p = sweep.position
            print(
                f"Wrote {args.out}: {sweep.duration_s:g} s, robot at X {p.x:g} m, Y {p.y:g} m, heading {p.heading:g}°."
            )
        elif args.command == "drive":
            from cad2ascope.drive import drive
            from cad2ascope.sweep import Position

            result = drive(args.folder, Position(*args.position) if args.position else None, args.record)
            saved = f" Saved {result.record}." if result.record else ""
            print(f"Drove for {result.seconds:.0f} s.{saved}")
        elif args.command == "ci":
            from pathlib import Path

            from cad2ascope.ci import run_ci, write_github_output

            res = run_ci(
                args.config,
                args.repo_root,
                drops=args.drops,
                out=args.out,
                previews=args.previews,
                report=args.report,
                version=args.onshape_version or None,
                workspace=args.workspace,
                link_base=args.link_base,
                render=not args.no_render,
                cache_dir=Path(args.cache_dir) if args.cache_dir else None,
                log=lambda m: print(m, file=sys.stderr),
            )
            for w in res.warnings:
                print(f"Warning: {w}", file=sys.stderr)
            write_github_output(res, Path(args.repo_root))
            print(f"{res.title}. Report: {res.report}")
            if res.breaking:
                print(
                    "Robot code needs changes before it compiles (see the first line of the report).", file=sys.stderr
                )
        elif args.command == "app":
            from cad2ascope.app import serve

            serve(args.port, args.repo_root, args.config, browser=not args.no_browser)
        elif args.command == "codegen":
            from pathlib import Path

            from cad2ascope.build import analyze
            from cad2ascope.codegen import source_description
            from cad2ascope.config import load_config
            from cad2ascope.export import load_export

            cfg = load_config(args.config)
            model, cameras, frames = analyze(args.export, cfg, Path(args.repo_root))
            with load_export(args.export) as export:
                sha = export.sha256
            _codegen(model, cameras, frames, source_description(None, Path(args.export).name, sha), args.repo_root)
    except CadError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
