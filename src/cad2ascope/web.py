# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""What the browser page's worker calls under Pyodide (web/static/worker.js, docs/design-history/web-preview-plan.md).

Each call takes and returns plain values (JSON text and bytes), so JavaScript never touches Python objects. The page
keeps one check at a time, in ``WORK``; a new check clears the last one. Everything runs in Pyodide's in-memory file
system, so nothing leaves the student's computer.

It runs natively too, which is how the tests check it without a browser.
"""

from __future__ import annotations

import json
import traceback
from pathlib import Path

from cad2ascope.check import CheckResult, bundle, clear, list_mechanisms, rewrite_sweep_log, run_check
from cad2ascope.errors import CadError
from cad2ascope.reach import picture_of
from cad2ascope.reach import reach as robot_reach
from cad2ascope.robot_numbers import robot_numbers
from cad2ascope.sweep import read_manifest
from cad2ascope.touching import CrashCheck

WORK = Path("/work")
VIEW_ONLY = (
    "This model is for viewing only: the browser's copy can differ very slightly from the workflow's. "
    "The model the robot code uses comes from the robot repo's workflow."
)
TOO_BIG = (
    "The browser ran out of memory building this export. Export again with Coarse chosen in Onshape's export "
    "dialog, close other tabs and "
    "try again, or build it on a laptop with cad2ascope app."
)

NO_ROOM = (
    "The browser doesn't have enough memory left to check for crashes. Your model is still here. Close other tabs and "
    "try again, or check on a laptop with cad2ascope app."
)

_last: CheckResult | None = None
_crash: CrashCheck | None = None


def set_work(path: str) -> None:
    """Use another work folder (tests; the page keeps /work)."""
    global WORK
    WORK = Path(path)


def _out() -> Path:
    return WORK / "out"


def _error(e: BaseException) -> str:
    if isinstance(e, CadError):
        return json.dumps({"error": str(e)})
    if isinstance(e, MemoryError):
        return json.dumps({"error": TOO_BIG, "fatal": True})
    detail = "".join(traceback.format_exception_only(type(e), e)).strip()
    return json.dumps(
        {
            "error": f"Something went wrong inside cad2ascope ({detail}). Please report it to a mentor, with the "
            "export if you can.",
            "fatal": True,
        }
    )


def check(
    zip_path: str,
    mode: str,
    config_text: str = "",
    robot_name: str = "",
    previous_manifest: str = "",
    progress=None,
    links: str = "",
    wpilib: int = 0,
    full_quality: bool = False,
) -> str:
    """Run one check on the export at ``zip_path``. Returns JSON: the page's job fields, or {"error": …}.

    ``previous_manifest`` is the path of the robot's committed manifest.json, if the page fetched one.
    ``links`` is JSON text: which mates of a new robot move together (inspect_cmd.init_text).
    ``wpilib`` is a new robot's season, 2026 or 2027. ``full_quality`` keeps more detail.
    """
    global _last, _crash
    _last = _crash = None
    try:
        clear(_out())
        result = run_check(
            Path(zip_path),
            _out(),
            mode,
            config_text,
            previous_manifest=Path(previous_manifest).read_bytes() if previous_manifest else None,
            robot_name=robot_name,
            links=json.loads(links) if links else None,
            wpilib=wpilib or None,
            full_quality=bool(full_quality),
            baseline_note=" The workflow's report includes it.",
            progress=progress,
        )
    except BaseException as e:  # noqa: BLE001 (every failure goes back to the page as a message)
        return _error(e)
    _last = result
    return json.dumps(
        {
            "robot_name": result.robot_name,
            "robot_folder": result.robot_folder.relative_to(_out()).as_posix(),
            "report": result.report,
            "previews": result.previews,
            "zero_check_pixels": result.zero_check_pixels,
            "warnings": result.warnings,
            "notes": [*result.notes, VIEW_ONLY],
            "sweep_log": result.sweep_log,
            "position": result.position,
            "position_help": result.position_help,
            "config_file": result.config_file,
            "picture": result.picture,
            "camera_link": result.camera_link,
            "systemcore": result.systemcore,
            "elastic": result.elastic,
            "starter": mode == "starter",
        }
    )


def mechanisms(zip_path: str) -> str:
    """The export's moving mates and the groups that look like one mechanism, as JSON, or {"error": …}."""
    try:
        return json.dumps(list_mechanisms(Path(zip_path)))
    except BaseException as e:  # noqa: BLE001
        return _error(e)


def read(rel: str) -> bytes:
    """A file from the last check, by its path relative to the check folder (previews, the sweep log, the config)."""
    out = _out().resolve()
    path = (out / rel).resolve()
    if not path.is_relative_to(out) or not path.is_file():
        raise FileNotFoundError(rel)
    return path.read_bytes()


def sweep_log(x, y, heading) -> str:
    """Write the last check's sweep log again with the robot elsewhere. JSON: {position, warnings, notes} or error."""
    if _last is None:
        return json.dumps({"error": "Build a model first."})
    try:
        res = rewrite_sweep_log(_last.robot_folder, _out(), x, y, heading)
    except BaseException as e:  # noqa: BLE001
        return _error(e)
    _last.position = res["position"]
    return json.dumps(res)


def numbers(robot_mass=None) -> str:
    """The last check's mass and inertia for other tools (robot_numbers), as JSON, or {"error": …}.

    ``robot_mass`` is the robot's real mass in kg, or None to use the CAD's.
    """
    if _last is None:
        return json.dumps({"error": "Build a model first."})
    try:
        return json.dumps(robot_numbers(read_manifest(_last.robot_folder), _last.masses, robot_mass))
    except BaseException as e:  # noqa: BLE001
        return _error(e)


def reach(options: str = "") -> str:
    """How far the last check's robot reaches and how tall it gets (reach.reach), as JSON, or {"error": …}.

    ``options`` is reach.reach's options, as JSON.
    """
    if _last is None:
        return json.dumps({"error": "Build a model first."})
    try:
        return json.dumps(robot_reach(read_manifest(_last.robot_folder), _last.shape, json.loads(options or "{}")))
    except BaseException as e:  # noqa: BLE001
        return _error(e)


def reach_picture(signals: str) -> str:
    """The last check's robot with its signals at these values (a JSON list): {"picture": a data URL} or an error."""
    if _last is None:
        return json.dumps({"error": "Build a model first."})
    try:
        return json.dumps({"picture": picture_of(_last.robot_folder, json.loads(signals))})
    except BaseException as e:  # noqa: BLE001
        return _error(e)


def _crash_step(work) -> str:
    """Run part of a crash check. A failure ends the check, and never the model: the page keeps that."""
    global _crash
    if _last is None:
        return json.dumps({"error": "Build a model first."})
    try:
        return json.dumps(work())
    except CadError as e:
        return _error(e)
    except MemoryError:
        _crash = None
        return json.dumps({"error": NO_ROOM})
    except Exception as e:  # noqa: BLE001
        _crash = None
        return json.dumps({**json.loads(_error(e)), "fatal": False})


def crash_start() -> str:
    """Begin a new crash check of the last build (touching.CrashCheck). JSON: its report, or {"error": …}."""

    def work() -> dict:
        global _crash
        _crash = None  # let go of the old one first, for its memory
        _crash = CrashCheck(read_manifest(_last.robot_folder), _last.parts)
        return _crash.report()

    return _crash_step(work)


def crash_advance(seconds: float = 1.0) -> str:
    """Do about this many seconds of the crash check. JSON: everything found so far, or {"error": …}."""
    return _crash_step(lambda: _running().advance(seconds))


def crash_picture(signal: str) -> str:
    """Where this mechanism first crashes: {"picture": a data URL} or an error."""
    return _crash_step(lambda: {"picture": _running().picture(_last.robot_folder, signal)})


def _running() -> CrashCheck:
    if _crash is None:
        raise CadError("Start the crash check again.")
    return _crash


def download() -> tuple[str, bytes]:
    """The last check as one zip: (file name, bytes)."""
    if _last is None:
        raise CadError("Build a model first.")
    return bundle(_out(), _last, where="in the browser")


def robot_folder(config_text: str) -> str:
    """The robot folder a config names, so the page can fetch that robot's committed manifest.json. "" if none."""
    import yaml

    try:
        data = yaml.safe_load(config_text)
        folder = data["robot"]["folder"]
    except Exception:  # noqa: BLE001 (load_config reports a broken config properly, later)
        return ""
    return folder if isinstance(folder, str) and folder.replace("_", "").replace("-", "").isalnum() else ""
