# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""`cad2ascope app`: the local check page's server (docs/design-history/local-app-plan.md, step 1).

Each test starts the real server on a free port on 127.0.0.1 and talks to it over HTTP, the way the page does.
"""

from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from cad2ascope.app import make_server
from cad2ascope.build import build
from cad2ascope.render import render_folder
from cad2ascope.sweep import Position, read_manifest, sweep_log
from test_fixtures import FIXTURES, INDEX, VALID

INVALID = [f["name"] for f in INDEX if not f["valid"]]


class App:
    def __init__(self, tmp_path: Path, repo_root: Path | None = None, config: Path | None = None):
        self.opened: list[Path] = []
        self.work = tmp_path / "work"
        self.server, self.state, self.url = make_server(
            0, repo_root or tmp_path, config, self.work, opener=self.opened.append
        )
        self.base = f"http://127.0.0.1:{self.state.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def request(self, path, data=None, headers=None, token=True, method=None):
        h = dict(headers or {})
        if token:
            h["X-Token"] = self.state.token
        req = urllib.request.Request(self.base + path, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as res:
                return res.status, res.read(), res.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def json(self, path, body=None, **kw):
        data = None if body is None else json.dumps(body).encode()
        status, raw, _ = self.request(path, data, {"Content-Type": "application/json"} if data else None, **kw)
        return status, json.loads(raw)

    def check(self, zip_path: Path, config: str, config_text: str = "", robot_name: str = "") -> dict:
        status, raw, _ = self.request(
            f"/api/upload?name={zip_path.name}", zip_path.read_bytes(), {"Content-Type": "application/zip"}
        )
        assert status == 200, raw
        upload = json.loads(raw)["upload"]
        status, started = self.json(
            "/api/check", {"upload": upload, "config": config, "config_text": config_text, "robot_name": robot_name}
        )
        assert status == 200, started
        for _ in range(600):
            _, job = self.json(f"/api/jobs/{started['job']}")
            if job["state"] != "running":
                return job
            time.sleep(0.05)
        raise AssertionError("the check did not finish")

    def close(self):
        self.state.stop_drive()  # as serve() does when the app stops
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def app(tmp_path):
    a = App(tmp_path)
    yield a
    a.close()


# ------------------------------------------------------------------------------------------------- access
def test_page_needs_the_token(app):
    status, _, _ = app.request("/", token=False)
    assert status == 403
    status, body, headers = app.request(f"/?t={app.state.token}", token=False)
    assert status == 200 and b"<title>cad2ascope: " in body
    assert headers["Content-Type"].startswith("text/html")


def test_api_needs_the_token(app):
    status, data = app.json("/api/info", token=False)
    assert status == 403 and "only works from the link" in data["error"]
    status, raw, _ = app.request("/api/info", headers={"X-Token": "wrong"}, token=False)
    assert status == 403


def test_wrong_host_is_refused(app):
    # A page on another site that points a name at 127.0.0.1 (DNS rebinding) sends its own name as Host.
    status, _, _ = app.request(f"/?t={app.state.token}", headers={"Host": "evil.example:80"}, token=False)
    assert status == 403
    status, _, _ = app.request("/api/info", headers={"Host": f"localhost:{app.state.port}"})
    assert status == 200


def test_static_files_and_listen_address(app):
    assert app.server.server_address[0] == "127.0.0.1"
    static = Path(__file__).resolve().parent.parent / "src" / "cad2ascope" / "app_static"
    names = [p.relative_to(static).as_posix() for p in static.rglob("*") if p.is_file()]
    for name in names:
        if name == "index.html" or name.endswith(".txt"):  # the page itself, and the fonts' licenses
            continue
        status, body, _ = app.request(f"/static/{name}", token=False)
        assert status == 200 and body == (static / name).read_bytes(), name
    status, _, _ = app.request("/static/../app.py", token=False)
    assert status in (403, 404)


def test_output_files_stay_inside_the_job(app):
    job = app.check(FIXTURES / "single_revolute.zip", "starter")
    status, _, _ = app.request(f"/out/{job['id']}/../../etc/passwd")
    assert status == 404
    status, body, headers = app.request(f"/out/{job['id']}/previews/preview_zero.png")
    assert status == 200 and body[:4] == b"\x89PNG" and headers["Content-Type"] == "image/png"


# ------------------------------------------------------------------------------------------------- checks
@pytest.mark.parametrize("name", VALID)
def test_check_matches_build_and_render(name, app, tmp_path):
    """The page's result is the same files `cad2ascope build` plus `render` make, byte for byte."""
    config_text = (FIXTURES / name / "advantagescope.yaml").read_text(encoding="utf-8")
    job = app.check(FIXTURES / f"{name}.zip", "text", config_text)
    assert job["state"] == "done", job["error"]
    assert job["zero_check_pixels"] == 0
    assert job["previews"][0] == {"file": "previews/preview_zero.png", "caption": "All mechanisms at zero"}

    ref = tmp_path / "ref"
    result = build(
        FIXTURES / f"{name}.zip",
        FIXTURES / name / "advantagescope.yaml",
        ref / "advantagescope",
        ref,
        sweep_log=ref / "previews" / "sweep.wpilog",
    )
    render_folder(result.folder, ref / "previews")
    assert (ref / "previews" / "sweep.wpilog").is_file()  # so the loop below compares the sweep log too
    got = Path(job["assets"]).parent
    ref_files = sorted(p.relative_to(ref) for p in ref.rglob("*") if p.is_file())
    for rel in ref_files:
        assert (got / rel).read_bytes() == (ref / rel).read_bytes(), rel
    assert "## Previews" in job["report"] and "(previews/preview_zero.png)" in job["report"]
    assert (got / "report.md").read_text(encoding="utf-8") == job["report"]


@pytest.mark.parametrize("name", INVALID)
def test_bad_export_shows_cad2ascopes_message(name, app):
    config = FIXTURES / name / "advantagescope.yaml"
    job = app.check(FIXTURES / f"{name}.zip", "text", config.read_text(encoding="utf-8"))
    assert job["state"] == "error"
    expected = next(f["expect_error_mentions"] for f in INDEX if f["name"] == name)
    for word in expected or []:
        assert word in job["error"]


def test_starter_config_moves_every_j_mate(app):
    job = app.check(FIXTURES / "nested_chain.zip", "starter")
    assert job["state"] == "done", job["error"]
    assert len(job["previews"]) == 5  # zero, plus two signals at their lowest and highest


def test_new_robot_name_and_config_download(app):
    """New robot: the name the student typed names the robot, and the config it made can be downloaded."""
    job = app.check(FIXTURES / "nested_chain.zip", "starter", robot_name="Shop Bot")
    assert job["state"] == "done", job["error"]
    assert job["robot_name"] == "Shop Bot" and job["config_file"] == "advantagescope.yaml"
    status, raw, _ = app.request(f"/out/{job['id']}/{job['config_file']}")
    assert status == 200 and b'name: "Shop Bot"' in raw and b"folder: Robot_Shop_Bot" in raw


def test_mechanisms_and_links(app):
    """The page lists the export's mates, then builds a new robot with the links the student chose."""
    zip_path = FIXTURES / "nested_chain.zip"

    def upload():
        _, raw, _ = app.request(f"/api/upload?name={zip_path.name}", zip_path.read_bytes())
        return json.loads(raw)["upload"]

    up = upload()
    status, found = app.json("/api/mechanisms", {"upload": up})
    assert status == 200 and len(found["mates"]) == 2
    assert app.json("/api/mechanisms", {"upload": up})[0] == 400  # used up
    joint = found["mates"][0]["joint"]
    body = {"upload": upload(), "config": "starter", "links": {joint: {"with": "", "reverse": True}}, "wpilib": 2027}
    body["full_quality"] = True
    _, started = app.json("/api/check", body)
    _wait(lambda: app.json(f"/api/jobs/{started['job']}")[1]["state"] != "running", "the build")
    _, job = app.json(f"/api/jobs/{started['job']}")
    assert job["state"] == "done", job["error"]
    _, raw, _ = app.request(f"/out/{job['id']}/{job['config_file']}")
    assert raw.count(b"direction: -1") == 1
    assert b"\n  wpilib: 2027 " in raw and job["position"]["x"] == 0  # the page's Season box
    assert b"\n  triangle_budget: 800000\n" in raw  # the page's full quality box
    assert app.request("/api/mechanisms", b"{}", token=False)[0] == 403


def test_repo_config_and_committed_manifest(tmp_path):
    """Started inside a robot repo, it offers that config and reports what moved since the committed model."""
    repo = tmp_path / "repo"
    (repo / "cad").mkdir(parents=True)
    (repo / "cad" / "advantagescope.yaml").write_text(
        (FIXTURES / "coupled" / "advantagescope.yaml").read_text(encoding="utf-8"), encoding="utf-8", newline="\n"
    )
    built = build(
        FIXTURES / "coupled.zip", repo / "cad" / "advantagescope.yaml", repo / "assets" / "advantagescope", repo
    )
    # Pretend the committed model is older and had no wrist yet, so the check has something to report.
    manifest = json.loads((built.folder / "manifest.json").read_text(encoding="utf-8"))
    manifest["signals"] = [s for s in manifest["signals"] if s != "wrist"]
    (built.folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8", newline="\n")
    before = sorted(p.relative_to(repo) for p in repo.rglob("*"))
    a = App(tmp_path, repo_root=repo)
    try:
        status, info = a.json("/api/info")
        assert status == 200 and info["repo_config"].endswith("advantagescope.yaml") and info["repo_robot"]
        job = a.check(FIXTURES / "coupled.zip", "repo")
        assert job["state"] == "done", job["error"]
        assert job["config_file"] == ""  # the repo's own config: nothing to download
        assert job["report"].startswith("> **Robot code changes needed:** signals added `wrist`")
    finally:
        a.close()
    assert sorted(p.relative_to(repo) for p in repo.rglob("*")) == before  # nothing written into the checkout


def test_uploaded_config_baseline_is_skipped(app):
    text = (FIXTURES / "single_revolute" / "advantagescope.yaml").read_text(encoding="utf-8")
    text += "\ncameras:\n  baseline: spec/camera-baseline.yaml\n"
    job = app.check(FIXTURES / "single_revolute.zip", "text", text)
    assert job["state"] == "done", job["error"]
    assert any("baseline comparison was skipped" in n for n in job["notes"])


def test_not_a_zip_is_refused(app):
    status, raw, _ = app.request("/api/upload", b"hello", {"Content-Type": "application/zip"})
    assert status == 400 and b"not a zip" in raw


def test_open_folder_opens_the_assets_folder(app):
    job = app.check(FIXTURES / "prismatic.zip", "starter")
    status, data = app.json("/api/open-folder", {"job": job["id"]})
    assert status == 200 and data["ok"]
    assert app.opened == [Path(job["assets"])]
    assert app.opened[0].name == "advantagescope"


def test_sweep_log_download_and_position(app):
    """Each check writes the sweep log next to the previews; the position boxes rewrite it without rebuilding."""
    job = app.check(
        FIXTURES / "coupled.zip", "text", (FIXTURES / "coupled" / "advantagescope.yaml").read_text(encoding="utf-8")
    )
    assert job["state"] == "done", job["error"]
    assert job["sweep_log"] == "previews/sweep.wpilog"
    assert job["position"] == pytest.approx({"x": 0.0, "y": 0.0, "heading": 180.0})
    status, first, headers = app.request(f"/out/{job['id']}/previews/sweep.wpilog")
    assert status == 200 and first[:6] == b"WPILOG" and headers["Content-Type"] == "application/octet-stream"

    manifest = read_manifest(Path(job["robot_folder"]))
    glbs = {p: p.stat().st_mtime_ns for p in Path(job["robot_folder"]).glob("*.glb")}
    status, data = app.json("/api/sweep-log", {"job": job["id"], "x": 2, "y": "3.5", "heading": 90})
    assert status == 200 and data["position"] == {"x": 2.0, "y": 3.5, "heading": 90.0} and not data["warnings"]
    _, moved, _ = app.request(f"/out/{job['id']}/previews/sweep.wpilog")
    assert moved == sweep_log(manifest, Position(2.0, 3.5, 90.0)).data != first
    assert {p: p.stat().st_mtime_ns for p in glbs} == glbs  # the model was not rebuilt
    _, again = app.json(f"/api/jobs/{job['id']}")
    assert again["position"] == {"x": 2.0, "y": 3.5, "heading": 90.0}

    status, data = app.json("/api/sweep-log", {"job": job["id"], "x": 30, "y": 1, "heading": 0})
    assert status == 200 and "off the 2027 field" in data["warnings"][0]
    for bad in ({"x": "left", "y": 1, "heading": 0}, {"x": 1, "y": 1}, {"x": "nan", "y": 1, "heading": 0}):
        status, data = app.json("/api/sweep-log", {"job": job["id"], **bad})
        assert status == 400 and "must be numbers" in data["error"]
    status, _ = app.json("/api/sweep-log", {"job": "nope", "x": 1, "y": 1, "heading": 0})
    assert status == 404


def test_sweep_log_endpoint_keeps_the_access_checks(app):
    job = app.check(FIXTURES / "prismatic.zip", "starter")
    body = json.dumps({"job": job["id"], "x": 1, "y": 1, "heading": 0}).encode()
    status, _, _ = app.request("/api/sweep-log", body, {"Content-Type": "application/json"}, token=False)
    assert status == 403
    status, _, _ = app.request(
        "/api/sweep-log", body, {"Content-Type": "application/json", "Host": "evil.example:80"}, token=True
    )
    assert status == 403
    status, _, _ = app.request(f"/out/{job['id']}/previews/sweep.wpilog", token=False)
    assert status == 403


def test_page_has_the_sweep_log_controls(app):
    _, page, _ = app.request(f"/?t={app.state.token}", token=False)
    for needle in (b'id="sweep-link"', b'id="pos-x"', b'id="pos-y"', b'id="pos-heading"', b"Download sweep log"):
        assert needle in page
    _, engine, _ = app.request("/static/engine-local.js", token=False)
    assert b"/api/sweep-log" in engine


def test_old_results_are_pruned(app, monkeypatch):
    monkeypatch.setattr("cad2ascope.app.KEEP_JOBS", 3)
    for _ in range(5):
        assert app.check(FIXTURES / "prismatic.zip", "starter")["state"] == "done"
    assert len(list(app.work.glob("job-*"))) == 3
    assert not list((app.work / "uploads").rglob("*.zip"))  # uploads are deleted after each check


def test_progress_reports_stages(tmp_path):
    stages: list[str] = []
    result = build(
        FIXTURES / "coupled.zip",
        FIXTURES / "coupled" / "advantagescope.yaml",
        tmp_path / "a",
        tmp_path,
        progress=stages.append,
    )
    render_folder(result.folder, tmp_path / "p", progress=stages.append)
    assert stages[0] == "Reading the export" and "Reducing the meshes" in stages
    assert stages[-1] == "Drawing preview 5 of 5"


# ------------------------------------------------------------------------------------------------- drive
# A stand-in for `cad2ascope drive`, so no window opens: it writes the recording if asked, saves its arguments, and
# waits to be stopped, like the real one. The tests stop it as soon as argv.json is there, so that file comes last, and
# it gets its name only once it is complete.
STAND_IN = (
    "import json, os, pathlib, sys, time\n"
    "if '--record' in sys.argv:\n"
    "    pathlib.Path(sys.argv[sys.argv.index('--record') + 1]).write_bytes(b'WPILOG')\n"
    "pathlib.Path('argv.tmp').write_text(json.dumps(sys.argv[1:]))\n"
    "os.replace('argv.tmp', 'argv.json')\n"
    "time.sleep(60)\n"
)
FAILING = (
    "import sys; print('Error: Another program, probably a robot simulator, is already using port 5810.'); sys.exit(1)"
)


def _wait(predicate, what: str):
    for _ in range(400):
        if predicate():
            return
        time.sleep(0.025)
    raise AssertionError(f"timed out waiting for {what}")


@pytest.fixture
def drive_app(tmp_path):
    a = App(tmp_path)
    a.state.drive_command = [sys.executable, "-c", STAND_IN]
    a.state._drive_available = True
    yield a
    a.close()


def test_drive_starts_and_stops_one_drive(drive_app):
    app = drive_app
    job = app.check(
        FIXTURES / "coupled.zip", "text", (FIXTURES / "coupled" / "advantagescope.yaml").read_text(encoding="utf-8")
    )
    folder = Path(job["robot_folder"])
    job_folder = folder.parents[1]
    status, data = app.json("/api/drive", {"job": job["id"], "x": 2, "y": "3.5", "heading": -90, "record": True})
    assert status == 200 and data == {"running": True, "job": job["id"], "record": "", "error": ""}
    _wait(lambda: (job_folder / "argv.json").is_file(), "the drive to start")
    argv = json.loads((job_folder / "argv.json").read_text(encoding="utf-8"))
    record = job_folder / "previews" / "drive.wpilog"
    assert argv == [str(folder), "--position", "2.0", "3.5", "-90.0", "--record", str(record)]

    status, data = app.json("/api/drive", {"job": job["id"], "x": 1, "y": 1, "heading": 0})
    assert status == 409 and "already running" in data["error"]
    assert app.json("/api/drive")[1]["running"] is True

    status, data = app.json("/api/drive/stop", {})
    assert status == 200
    assert data == {"running": False, "job": job["id"], "record": "previews/drive.wpilog", "error": ""}
    status, raw, _ = app.request(f"/out/{job['id']}/previews/drive.wpilog")
    assert status == 200 and raw == b"WPILOG"

    # Once stopped, another drive can start; without the box ticked, nothing is recorded.
    status, data = app.json("/api/drive", {"job": job["id"], "x": 1, "y": 1, "heading": 0, "record": False})
    assert status == 200 and data["running"]
    run = app.state.drive
    app.state.stop_drive()  # what serve() does when the app stops
    assert run.proc.poll() is not None
    assert app.json("/api/drive")[1] == {"running": False, "job": job["id"], "record": "", "error": ""}


def test_drive_refuses_what_the_app_did_not_make(drive_app):
    app = drive_app
    job = app.check(FIXTURES / "prismatic.zip", "starter")
    status, _ = app.json("/api/drive", {"job": "nope", "x": 1, "y": 1, "heading": 0})
    assert status == 404
    for bad in ({"x": "left", "y": 1, "heading": 0}, {"x": 1, "y": 1}, {"x": "inf", "y": 1, "heading": 0}):
        status, data = app.json("/api/drive", {"job": job["id"], **bad})
        assert status == 400 and "must be numbers" in data["error"]
    # A robot folder outside the job folder is never driven, even if the app's own record of it were changed.
    app.state.jobs[job["id"]].robot_folder = str(FIXTURES)
    status, _ = app.json("/api/drive", {"job": job["id"], "x": 1, "y": 1, "heading": 0})
    assert status == 404
    assert app.state.drive is None


def test_drive_endpoints_keep_the_access_checks(drive_app):
    app = drive_app
    job = app.check(FIXTURES / "prismatic.zip", "starter")
    body = json.dumps({"job": job["id"], "x": 1, "y": 1, "heading": 0}).encode()
    for path in ("/api/drive", "/api/drive/stop"):
        status, _, _ = app.request(path, body, {"Content-Type": "application/json"}, token=False)
        assert status == 403
        status, _, _ = app.request(path, body, {"Content-Type": "application/json", "Host": "evil.example:80"})
        assert status == 403
    status, _, _ = app.request("/api/drive", token=False)
    assert status == 403
    assert app.state.drive is None


def test_drive_error_is_shown_on_the_page(drive_app):
    app = drive_app
    app.state.drive_command = [sys.executable, "-c", FAILING]
    job = app.check(FIXTURES / "prismatic.zip", "starter")
    status, _ = app.json("/api/drive", {"job": job["id"], "x": 1, "y": 1, "heading": 0})
    assert status == 200
    _wait(lambda: not app.json("/api/drive")[1]["running"], "the drive to stop")
    assert "already using port 5810" in app.json("/api/drive")[1]["error"]


CRASHING = """
import os, sys
print("Note: an earlier line", file=sys.stderr)
print("Windows fatal exception: access violation", file=sys.stderr)
print("", file=sys.stderr)
print("Current thread 0x01 (most recent call first):", file=sys.stderr)
for n in range(20):
    print(f'  File "module{n}.py", line {n}', file=sys.stderr)
sys.stderr.flush()
os._exit(5)
"""


def test_a_crash_report_is_shown_from_its_start(drive_app):
    app = drive_app
    app.state.drive_command = [sys.executable, "-c", CRASHING]
    job = app.check(FIXTURES / "prismatic.zip", "starter")
    app.json("/api/drive", {"job": job["id"], "x": 1, "y": 1, "heading": 0})
    _wait(lambda: not app.json("/api/drive")[1]["running"], "the drive to stop")
    error = app.json("/api/drive")[1]["error"]
    assert "exit code 5" in error and "access violation" in error and "module0.py" in error
    assert "module19.py" not in error


def test_without_the_drive_extra_the_page_shows_the_install_command(app):
    app.state._drive_available = False
    _, info = app.json("/api/info")
    assert info["capabilities"]["drive"] is False
    assert info["drive_install"].startswith('uvx --python 3.12 --from "cad2ascope[drive] @ ')
    assert info["drive_install"].endswith(" cad2ascope app")
    job = app.check(FIXTURES / "prismatic.zip", "starter")
    status, data = app.json("/api/drive", {"job": job["id"], "x": 1, "y": 1, "heading": 0})
    assert status == 400 and info["drive_install"] in data["error"]
    assert app.state.drive is None
    _, page, _ = app.request(f"/?t={app.state.token}", token=False)
    for needle in (b'id="drive"', b'id="drive-record"', b"Record this drive", b'id="drive-install"'):
        assert needle in page
    _, script, _ = app.request("/static/app.js", token=False)
    assert b"Stop driving" in script and b"drive-install" in script
    _, engine, _ = app.request("/static/engine-local.js", token=False)
    assert b"/api/drive" in engine and b"/api/drive/stop" in engine
