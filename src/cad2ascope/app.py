# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""`cad2ascope app`: a page on this computer for checking an Onshape export in AdvantageScope (docs/design-history/local-app-plan.md).

The page picks an export zip and a config, then this server runs the same build() and render_folder() as the
workflow and shows the report and previews, with a link to the sweep log (docs/design-history/sweep-log-plan.md). The page's
position boxes rewrite that log for another spot on the field without rebuilding. Its Drive button starts
`cad2ascope drive` on the checked model, from the same spot (docs/design-history/drive-plan.md §6). The model lands in a folder
AdvantageScope can use as its custom assets folder. It writes no robot code and never touches a robot repo checkout: the workflow or `cad2ascope run` does that.

Security: the server listens only on 127.0.0.1, every API call must carry the random token from the opening URL,
and the Host header must name 127.0.0.1 or localhost, so another web page or computer cannot drive it.
The Drive button starts only `cad2ascope drive`, on a robot folder inside a job folder this app made; no path from the
page is ever passed on. One drive runs at a time, and it stops when the app stops.
Only the Python standard library is used, so the app adds no dependencies.
"""

from __future__ import annotations

import json
import math
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from cad2ascope import __version__
from cad2ascope.config import CONFIG_NAME, load_config
from cad2ascope.errors import CadError

KEEP_JOBS = 10  # older result folders are deleted when a new check starts
MAX_UPLOAD = 1024**3  # 1 GiB; the largest real export so far is 101 MB
STATIC = {
    "app.js": "text/javascript",
    "mechanisms.js": "text/javascript",
    "engine-local.js": "text/javascript",
    "tokens.css": "text/css",
    "theme.css": "text/css",
    "style.css": "text/css",
    "cover.svg": "image/svg+xml",
    "icon.svg": "image/svg+xml",
    **{
        f"fonts/{name}-normal.woff2": "font/woff2"
        for name in (
            "lexend-latin-300",
            "lexend-latin-400",
            "lexend-latin-600",
            "prompt-latin-500",
            "prompt-latin-600",
        )
    },
}
CONTENT_TYPES = {".png": "image/png", ".md": "text/markdown; charset=utf-8", ".json": "application/json"}
DRIVE_RECORD = "previews/drive.wpilog"  # "Record this drive" saves here, in the job folder
CRASH_LINES = ("Windows fatal exception", "Fatal Python error")  # how faulthandler's report starts
DRIVE_LOG = "drive.log"  # what the drive printed, so the page can show its error


def default_app_dir() -> Path:
    env = os.environ.get("CAD2ASCOPE_CACHE")
    if env:
        return Path(env) / "app"
    xdg = os.environ.get("XDG_CACHE_HOME")
    return (Path(xdg) if xdg else Path.home() / ".cache") / "cad2ascope" / "app"


def open_folder(path: Path) -> None:
    """Show a folder in Explorer, Finder or the Linux file manager."""
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606 (a local folder path we created)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])  # noqa: S603, S607
    else:
        subprocess.Popen(["xdg-open", str(path)])  # noqa: S603, S607


@dataclass
class Job:
    id: str
    folder: Path
    state: str = "running"  # running, done or error
    stage: str = "Starting"
    started: float = field(default_factory=time.time)
    seconds: float = 0.0
    error: str = ""
    robot_name: str = ""
    assets: str = ""  # the folder to give AdvantageScope as its custom assets folder
    report: str = ""
    previews: list[dict] = field(default_factory=list)
    zero_check_pixels: int = 0
    warnings: int = 0
    notes: list[str] = field(default_factory=list)  # things the page should mention, like a skipped baseline
    robot_folder: str = ""  # the built robot folder inside assets, which the sweep log is made from
    sweep_log: str = ""  # the sweep log, relative to the job folder
    picture: str = ""  # the robot on a turntable, relative to the job folder
    position: dict = field(default_factory=dict)  # where the sweep log puts the robot: x, y (m), heading (degrees)
    position_help: str = ""  # which corner or center the position is measured from
    config_file: str = ""  # the config used, relative to the job folder ("" when it is the repo's own file)

    camera_link: dict = field(default_factory=dict)  # the cameras for frc-camera-pose
    systemcore: dict = field(default_factory=dict)  # the cameras for Systemcore's vision
    elastic: dict = field(default_factory=dict)  # a first Elastic dashboard
    masses: list = field(default_factory=list)  # each group's mass, for the page's robot numbers
    shape: object = None  # the corners of the robot's parts, for the page's reach check
    parts: object = None  # the robot's parts, for the page's crash check

    def public(self) -> dict:
        kept = ("folder", "masses", "shape", "parts")  # not for the page
        d = {f.name: getattr(self, f.name) for f in fields(self) if f.name not in kept}
        d["seconds"] = round(self.seconds if self.state != "running" else time.time() - self.started, 1)
        return d


@dataclass
class DriveRun:
    job: Job
    proc: subprocess.Popen
    record: str  # DRIVE_RECORD when recording, else ""
    log: Path
    stopped: bool = False  # stopped from the page or by the app, rather than by closing the window

    def public(self) -> dict:
        code = self.proc.poll()
        running = code is None
        error = ""
        if not running and code != 0 and not self.stopped:
            lines = self.log.read_text(encoding="utf-8", errors="replace").splitlines() if self.log.is_file() else []
            said = [ln.removeprefix("Error: ") for ln in lines if ln.startswith("Error: ")]
            # A crash report starts with what happened and then lists the code that was running, newest first.
            crash = next((i for i, ln in enumerate(lines) if ln.startswith(CRASH_LINES)), None)
            shown = lines[-5:] if crash is None else lines[crash : crash + 8]
            error = " ".join(said) or f"The drive stopped unexpectedly (exit code {code}). Its window printed:\n" + (
                "\n".join(shown) or "nothing"
            )
        recorded = self.record and not running and (self.job.folder / self.record).is_file()
        return {"running": running, "job": self.job.id, "record": self.record if recorded else "", "error": error}


class AppState:
    def __init__(self, repo_root: Path, config: Path | None, work_dir: Path, opener: Callable[[Path], None]):
        self.token = secrets.token_urlsafe(24)
        self.repo_root = repo_root
        self.config = config
        self.work_dir = work_dir
        self.opener = opener
        self.uploads: dict[str, Path] = {}
        self.jobs: dict[str, Job] = {}
        self.busy = threading.Lock()  # one check at a time; a big export uses a lot of memory
        self.port = 0
        # Tests swap in a stand-in command, so no window opens. The page never supplies any part of it.
        self.drive_command = [sys.executable, "-m", "cad2ascope.cli", "drive"]
        self.drive: DriveRun | None = None
        self.crash: tuple[str, object] | None = None  # the last crash check, and the job it is for
        self.crash_lock = threading.Lock()
        self.drive_lock = threading.Lock()
        self._drive_available: bool | None = None

    def drive_available(self) -> bool:
        if self._drive_available is None:
            from cad2ascope.drive import drive_available

            self._drive_available = drive_available()
        return self._drive_available

    def start_drive(self, job: Job, position: list[float], record: bool) -> DriveRun:
        """Start `cad2ascope drive` on the job's robot folder. Raises CadError if one is already running."""
        with self.drive_lock:
            if self.drive is not None and self.drive.proc.poll() is None:
                raise CadError("A drive is already running. Click Stop driving, or close its window, first.")
            args = [*self.drive_command, job.robot_folder, "--position", *(repr(v) for v in position)]
            if record:
                (job.folder / DRIVE_RECORD).unlink(missing_ok=True)
                args += ["--record", str(job.folder / DRIVE_RECORD)]
            log = job.folder / DRIVE_LOG
            with log.open("wb") as out:
                proc = subprocess.Popen(  # noqa: S603 (our own command; the page gives only a job id and numbers)
                    args, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, cwd=job.folder
                )
            self.drive = DriveRun(job, proc, DRIVE_RECORD if record else "", log)
            return self.drive

    def stop_drive(self) -> None:
        """Stop the running drive, if any. It finishes its recording on the way out, as when its window closes."""
        with self.drive_lock:
            run = self.drive
            if run is None or run.proc.poll() is not None:
                return
            run.stopped = True
            run.proc.terminate()
            try:
                run.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                run.proc.kill()
                run.proc.wait()

    def info(self) -> dict:
        robot = None
        if self.config is not None:
            try:
                robot = load_config(self.config).robot.name
            except CadError:
                robot = None
        return {
            "version": __version__,
            "repo_config": str(self.config) if self.config else None,
            "repo_robot": robot,
            "capabilities": {"open_folder": True, "drive": self.drive_available()},
            "drive_install": _drive_install(),
        }

    def prune(self) -> None:
        jobs = sorted((p for p in self.work_dir.glob("job-*") if p.is_dir()), key=lambda p: p.name)
        for old in jobs[: max(0, len(jobs) - (KEEP_JOBS - 1))]:
            shutil.rmtree(old, ignore_errors=True)


def run_job(
    state: AppState,
    job: Job,
    zip_path: Path,
    config_mode: str,
    config_text: str,
    robot_name: str = "",
    links: dict | None = None,
    wpilib: int | None = None,
    full_quality: bool = False,
) -> None:
    """Build, render and write report.md in the job folder. Errors end up in job.error for the page to show."""
    from cad2ascope.check import run_check

    def stage(msg: str) -> None:
        job.stage = msg

    try:
        with state.busy:
            result = run_check(
                zip_path,
                job.folder,
                config_mode,
                config_text,
                repo_config=state.config,
                repo_root=state.repo_root,
                robot_name=robot_name,
                links=links,
                wpilib=wpilib,
                full_quality=full_quality,
                baseline_note=" Start the app inside the robot repo to include it.",
                progress=stage,
            )
            job.robot_name = result.robot_name
            job.assets = str(job.folder / "advantagescope")
            job.report = result.report
            job.previews = result.previews
            job.zero_check_pixels = result.zero_check_pixels
            job.robot_folder = str(result.robot_folder)
            job.sweep_log = result.sweep_log
            job.position = result.position
            job.position_help = result.position_help
            job.notes += result.notes
            job.warnings = result.warnings
            job.config_file = result.config_file
            job.picture = result.picture
            job.masses = result.masses
            job.shape = result.shape
            job.parts = result.parts
            job.camera_link = result.camera_link
            job.systemcore = result.systemcore
            job.elastic = result.elastic
            job.state = "done"
    except CadError as e:
        job.error, job.state = str(e), "error"
    except Exception as e:  # noqa: BLE001 (show it on the page instead of losing it in a thread)
        traceback.print_exc()
        job.error = f"Something went wrong inside cad2ascope ({type(e).__name__}: {e}). The details are in the app's window. Please report it to a mentor."
        job.state = "error"
    finally:
        job.seconds = time.time() - job.started
        job.stage = ""
        shutil.rmtree(zip_path.parent, ignore_errors=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "cad2ascope-app"
    state: AppState  # set on the subclass made in make_server

    def log_message(self, format, *args):  # noqa: A002 (the base class's name)
        pass  # keep the terminal quiet; errors are printed where they happen

    # ------------------------------------------------------------------------------------------------ checks
    def _host_ok(self) -> bool:
        host = self.headers.get("Host", "")
        return host in (f"127.0.0.1:{self.state.port}", f"localhost:{self.state.port}")

    def _token_ok(self, query: dict) -> bool:
        given = self.headers.get("X-Token") or (query.get("t") or [""])[0]
        return secrets.compare_digest(given, self.state.token)

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: dict, status: int = 200) -> None:
        self._send(status, json.dumps(data).encode(), "application/json")

    def _refuse(self, status: int = HTTPStatus.FORBIDDEN) -> None:
        self._json({"error": "This address only works from the link cad2ascope app printed."}, status)

    def _route(self) -> tuple[str, dict] | None:
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if not self._host_ok():
            self._refuse()
            return None
        return url.path, query

    # ------------------------------------------------------------------------------------------------ GET
    def do_GET(self):  # noqa: N802 (http.server's name)
        routed = self._route()
        if routed is None:
            return
        path, query = routed
        if path in ("/", "/index.html"):
            if not self._token_ok(query):
                return self._refuse()
            return self._send(200, _static("index.html"), "text/html; charset=utf-8")
        if path.startswith("/static/") and path[len("/static/") :] in STATIC:
            name = path[len("/static/") :]
            return self._send(
                200, _static(name), STATIC[name] + ("; charset=utf-8" if STATIC[name].startswith("text/") else "")
            )
        if not self._token_ok(query):
            return self._refuse()
        if path == "/api/info":
            return self._json(self.state.info())
        if path == "/api/drive":
            run = self.state.drive
            return self._json(run.public() if run else {"running": False, "job": "", "record": "", "error": ""})
        if path.startswith("/api/jobs/"):
            job = self.state.jobs.get(path[len("/api/jobs/") :])
            return self._json(job.public()) if job else self._json({"error": "No such model."}, 404)
        if path.startswith("/out/"):
            return self._serve_output(path[len("/out/") :])
        self._json({"error": "Not found."}, 404)

    def _serve_output(self, rest: str) -> None:
        job_id, _, rel = rest.partition("/")
        job = self.state.jobs.get(job_id)
        if job is None or not rel:
            return self._json({"error": "Not found."}, 404)
        target = (job.folder / rel).resolve()
        if not target.is_relative_to(job.folder.resolve()) or not target.is_file():
            return self._json({"error": "Not found."}, 404)
        self._send(200, target.read_bytes(), CONTENT_TYPES.get(target.suffix, "application/octet-stream"))

    # ------------------------------------------------------------------------------------------------ POST
    def do_POST(self):  # noqa: N802
        routed = self._route()
        if routed is None:
            return
        path, query = routed
        if not self._token_ok(query):
            return self._refuse()
        length = int(self.headers.get("Content-Length") or 0)
        if path == "/api/upload":
            return self._upload(length, (query.get("name") or ["export.zip"])[0])
        if length > 1_000_000:
            return self._json({"error": "Request too large."}, 413)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._json({"error": "Bad request."}, 400)
        if path == "/api/check":
            return self._check(body)
        if path == "/api/mechanisms":
            return self._mechanisms(body)
        if path == "/api/open-folder":
            job = self.state.jobs.get(str(body.get("job", "")))
            if job is None or not job.assets:
                return self._json({"error": "That model has no folder yet."}, 404)
            self.state.opener(Path(job.assets))
            return self._json({"ok": True})
        if path == "/api/sweep-log":
            return self._sweep_log(body)
        if path == "/api/numbers":
            return self._numbers(body)
        if path in ("/api/reach", "/api/reach-picture"):
            return self._reach(body, picture=path.endswith("picture"))
        if path in ("/api/crashes", "/api/crashes/start", "/api/crashes/picture"):
            return self._crashes(body, path.rsplit("/", 1)[1])
        if path == "/api/drive":
            return self._drive(body)
        if path == "/api/drive/stop":
            self.state.stop_drive()
            run = self.state.drive
            return self._json(run.public() if run else {"running": False, "job": "", "record": "", "error": ""})
        self._json({"error": "Not found."}, 404)

    def _drive(self, body: dict) -> None:
        """Start `cad2ascope drive` on a check's model, at the position boxes' spot (docs/design-history/drive-plan.md §6)."""
        if not self.state.drive_available():
            return self._json(
                {"error": f"Driving needs the drive extra. A mentor starts the app with it once: {_drive_install()}"},
                400,
            )
        job = self.state.jobs.get(str(body.get("job", "")))
        if job is None or not job.robot_folder:
            return self._json({"error": "That check has no model yet."}, 404)
        folder = Path(job.robot_folder).resolve()
        if not folder.is_relative_to(job.folder.resolve()) or not (folder / "manifest.json").is_file():
            return self._json({"error": "That check has no model yet."}, 404)
        try:
            values = [float(body[k]) for k in ("x", "y", "heading")]
        except (KeyError, TypeError, ValueError):
            values = []
        if len(values) != 3 or not all(math.isfinite(v) for v in values):
            return self._json(
                {"error": "X, Y and heading must be numbers: meters for X and Y, degrees for heading."}, 400
            )
        try:
            run = self.state.start_drive(job, values, bool(body.get("record")))
        except CadError as e:
            return self._json({"error": str(e)}, 409)
        return self._json(run.public())

    def _sweep_log(self, body: dict) -> None:
        """Write the job's sweep log again with the robot somewhere else, like `cad2ascope sweep-log --position`."""
        from cad2ascope.check import rewrite_sweep_log

        job = self.state.jobs.get(str(body.get("job", "")))
        if job is None or not job.robot_folder:
            return self._json({"error": "That check has no model yet."}, 404)
        try:
            res = rewrite_sweep_log(
                Path(job.robot_folder), job.folder, body.get("x"), body.get("y"), body.get("heading")
            )
        except CadError as e:
            return self._json({"error": str(e)}, 400)
        job.position = res["position"]
        return self._json({"ok": True, **res})

    def _numbers(self, body: dict) -> None:
        """The job's mass and inertia, to copy into other tools (docs/design-history/robot-numbers-plan.md)."""
        from cad2ascope.robot_numbers import robot_numbers
        from cad2ascope.sweep import read_manifest

        job = self.state.jobs.get(str(body.get("job", "")))
        if job is None or not job.robot_folder:
            return self._json({"error": "That check has no model yet."}, 404)
        try:
            return self._json(robot_numbers(read_manifest(Path(job.robot_folder)), job.masses, body.get("robot_mass")))
        except CadError as e:
            return self._json({"error": str(e)}, 400)

    def _reach(self, body: dict, picture: bool) -> None:
        """How far the job's robot reaches, or a picture of one position (docs/design-history/reach-plan.md)."""
        from cad2ascope.reach import picture_of, reach
        from cad2ascope.sweep import read_manifest

        job = self.state.jobs.get(str(body.get("job", "")))
        if job is None or not job.robot_folder:
            return self._json({"error": "That check has no model yet."}, 404)
        try:
            if picture:
                return self._json({"picture": picture_of(Path(job.robot_folder), body.get("signals"))})
            return self._json(reach(read_manifest(Path(job.robot_folder)), job.shape, body.get("options")))
        except CadError as e:
            return self._json({"error": str(e)}, 400)

    def _crashes(self, body: dict, what: str) -> None:
        """Start a crash check, do the next part of it, or draw a crash (docs/design-history/crash-check-plan.md)."""
        from cad2ascope.sweep import read_manifest
        from cad2ascope.touching import CrashCheck

        job = self.state.jobs.get(str(body.get("job", "")))
        if job is None or not job.robot_folder or job.parts is None:
            return self._json({"error": "That check has no model yet."}, 404)
        folder = Path(job.robot_folder)
        with self.state.crash_lock:
            if what == "start":
                self.state.crash = None
                self.state.crash = (job.id, CrashCheck(read_manifest(folder), job.parts))
            if self.state.crash is None or self.state.crash[0] != job.id:
                return self._json({"error": "Start the crash check again."}, 409)
            check = self.state.crash[1]
            try:
                if what == "picture":
                    return self._json({"picture": check.picture(folder, str(body.get("signal", "")))})
                return self._json(check.report() if what == "start" else check.advance())
            except CadError as e:
                return self._json({"error": str(e)}, 400)
            except Exception as e:  # noqa: BLE001 (as in run_job: show it on the page; the model stays)
                traceback.print_exc()
                self.state.crash = None
                words = f"Something went wrong in the crash check ({type(e).__name__}: {e}). Your model is still here."
                return self._json({"error": f"{words} Please report it to a mentor."}, 500)

    def _upload(self, length: int, name: str) -> None:
        if length <= 0 or length > MAX_UPLOAD:
            return self._json({"error": "Choose the .zip file that Onshape downloaded (Export > URDF)."}, 400)
        upload_id = secrets.token_hex(8)
        # Keep the file name Onshape gave it: the manifest and report record it, as `cad2ascope build` does.
        safe = re.sub(r"[^A-Za-z0-9 ._()\-]", "_", Path(name).name).strip() or "export.zip"
        if not safe.lower().endswith(".zip"):
            safe += ".zip"
        dest = self.state.work_dir / "uploads" / upload_id / safe
        dest.parent.mkdir(parents=True, exist_ok=True)
        remaining = length
        with dest.open("wb") as f:
            first = b""
            while remaining:
                chunk = self.rfile.read(min(remaining, 1 << 20))
                if not chunk:
                    break
                if not first:
                    first = chunk[:4]
                f.write(chunk)
                remaining -= len(chunk)
        if remaining or first[:2] != b"PK":
            shutil.rmtree(dest.parent, ignore_errors=True)
            return self._json(
                {"error": "That file is not a zip. Choose the .zip that Onshape downloaded (Export > URDF)."}, 400
            )
        self.state.uploads[upload_id] = dest
        self._json({"upload": upload_id})

    def _mechanisms(self, body: dict) -> None:
        """List an uploaded export's moving mates. The upload is used up; a build uploads the export again."""
        from cad2ascope.check import list_mechanisms

        zip_path = self.state.uploads.pop(str(body.get("upload", "")), None)
        if zip_path is None:
            return self._json({"error": "Upload the export zip first."}, 400)
        try:
            return self._json(list_mechanisms(zip_path))
        except CadError as e:
            return self._json({"error": str(e)}, 400)
        finally:
            shutil.rmtree(zip_path.parent, ignore_errors=True)

    def _check(self, body: dict) -> None:
        zip_path = self.state.uploads.pop(str(body.get("upload", "")), None)
        if zip_path is None:
            return self._json({"error": "Upload the export zip first."}, 400)
        if self.state.busy.locked():
            shutil.rmtree(zip_path.parent, ignore_errors=True)
            return self._json({"error": "A model is already being built. Wait for it to finish, then try again."}, 409)
        self.state.prune()
        self.state.crash = None  # the page keeps one robot at a time, so let go of the last one's parts
        for old in self.state.jobs.values():
            old.parts = None
        job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
        job = Job(job_id, self.state.work_dir / f"job-{job_id}")
        job.folder.mkdir(parents=True)
        self.state.jobs[job_id] = job
        mode, text = str(body.get("config", "starter")), str(body.get("config_text", ""))
        name = str(body.get("robot_name", ""))
        links = body.get("links")
        if not isinstance(links, dict) or not all(isinstance(v, dict) for v in links.values()):
            links = None
        wpilib = body.get("wpilib") if body.get("wpilib") in (2026, 2027) else None
        args = (self.state, job, zip_path, mode, text, name, links, wpilib, body.get("full_quality") is True)
        threading.Thread(target=run_job, args=args, daemon=True).start()
        self._json({"job": job_id})


def _drive_install() -> str:
    from cad2ascope.drive import install_command

    return install_command("app")


def _static(name: str) -> bytes:
    return resources.files("cad2ascope").joinpath("app_static", name).read_bytes()


def make_server(
    port: int = 0,
    repo_root: Path | None = None,
    config: Path | None = None,
    work_dir: Path | None = None,
    opener: Callable[[Path], None] = open_folder,
) -> tuple[ThreadingHTTPServer, AppState, str]:
    """Create the server (not yet serving). Returns it, its state, and the URL with the token."""
    repo_root = Path(repo_root or ".").resolve()
    if config is None and (repo_root / CONFIG_NAME).is_file():
        config = repo_root / CONFIG_NAME
    work_dir = Path(work_dir) if work_dir else default_app_dir()
    work_dir.mkdir(parents=True, exist_ok=True)
    state = AppState(repo_root, Path(config).resolve() if config else None, work_dir, opener)
    handler = type("BoundHandler", (Handler,), {"state": state})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    state.port = server.server_address[1]
    return server, state, f"http://127.0.0.1:{state.port}/?t={state.token}"


def serve(port: int = 0, repo_root: str = ".", config: str | None = None, browser: bool = True) -> None:
    server, state, url = make_server(port, Path(repo_root), Path(config) if config else None)
    print("cad2ascope app is running on this computer only.")
    if state.config:
        print(f"Using the config at {state.config}")
    print(f"Open this address if the browser did not open by itself:\n  {url}")
    print(f"Results go in {state.work_dir}")
    print("Press Ctrl+C (or close this window) to stop it.", flush=True)
    if browser:
        webbrowser.open(url)

    def stop(_signum, _frame):  # stopped by the system rather than Ctrl+C: still stop the drive on the way out
        raise KeyboardInterrupt

    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, stop)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        state.stop_drive()
        server.server_close()
