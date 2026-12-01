"""`cad2ascope app`: the local check page's server (docs/local-app-plan.md, step 1).

Each test starts the real server on a free port on 127.0.0.1 and talks to it over HTTP, the way the page does.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from cad2ascope.app import make_server
from cad2ascope.build import build
from cad2ascope.render import render_folder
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

    def check(self, zip_path: Path, config: str, config_text: str = "") -> dict:
        status, raw, _ = self.request(
            f"/api/upload?name={zip_path.name}", zip_path.read_bytes(), {"Content-Type": "application/zip"}
        )
        assert status == 200, raw
        upload = json.loads(raw)["upload"]
        status, started = self.json("/api/check", {"upload": upload, "config": config, "config_text": config_text})
        assert status == 200, started
        for _ in range(600):
            _, job = self.json(f"/api/jobs/{started['job']}")
            if job["state"] != "running":
                return job
            time.sleep(0.05)
        raise AssertionError("the check did not finish")

    def close(self):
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
    assert status == 200 and b"Check an Onshape export" in body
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
    for name in ("app.js", "engine-local.js", "style.css"):
        status, body, _ = app.request(f"/static/{name}", token=False)
        assert status == 200 and body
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
    config_text = (FIXTURES / name / "advantagescope.yaml").read_text()
    job = app.check(FIXTURES / f"{name}.zip", "text", config_text)
    assert job["state"] == "done", job["error"]
    assert job["zero_check_pixels"] == 0
    assert job["previews"][0] == {"file": "previews/preview_zero.png", "caption": "All mechanisms at zero"}

    ref = tmp_path / "ref"
    result = build(FIXTURES / f"{name}.zip", FIXTURES / name / "advantagescope.yaml", ref / "advantagescope", ref)
    render_folder(result.folder, ref / "previews")
    got = Path(job["assets"]).parent
    ref_files = sorted(p.relative_to(ref) for p in ref.rglob("*") if p.is_file())
    for rel in ref_files:
        assert (got / rel).read_bytes() == (ref / rel).read_bytes(), rel
    assert "## Previews" in job["report"] and "(previews/preview_zero.png)" in job["report"]
    assert (got / "report.md").read_text() == job["report"]


@pytest.mark.parametrize("name", INVALID)
def test_bad_export_shows_cad2ascopes_message(name, app):
    config = FIXTURES / name / "advantagescope.yaml"
    job = app.check(FIXTURES / f"{name}.zip", "text", config.read_text())
    assert job["state"] == "error"
    expected = next(f["expect_error_mentions"] for f in INDEX if f["name"] == name)
    for word in expected or []:
        assert word in job["error"]


def test_starter_config_moves_every_j_mate(app):
    job = app.check(FIXTURES / "nested_chain.zip", "starter")
    assert job["state"] == "done", job["error"]
    assert len(job["previews"]) == 5  # zero, plus two signals at their lowest and highest


def test_repo_config_and_committed_manifest(tmp_path):
    """Started inside a robot repo, it offers that config and reports what moved since the committed model."""
    repo = tmp_path / "repo"
    (repo / "cad").mkdir(parents=True)
    (repo / "cad" / "advantagescope.yaml").write_text((FIXTURES / "coupled" / "advantagescope.yaml").read_text())
    built = build(
        FIXTURES / "coupled.zip", repo / "cad" / "advantagescope.yaml", repo / "assets" / "advantagescope", repo
    )
    # Pretend the committed model is older and had no wrist yet, so the check has something to report.
    manifest = json.loads((built.folder / "manifest.json").read_text())
    manifest["signals"] = [s for s in manifest["signals"] if s != "wrist"]
    (built.folder / "manifest.json").write_text(json.dumps(manifest))
    before = sorted(p.relative_to(repo) for p in repo.rglob("*"))
    a = App(tmp_path, repo_root=repo)
    try:
        status, info = a.json("/api/info")
        assert status == 200 and info["repo_config"].endswith("advantagescope.yaml") and info["repo_robot"]
        job = a.check(FIXTURES / "coupled.zip", "repo")
        assert job["state"] == "done", job["error"]
        assert job["report"].startswith("> **Robot code changes needed:** signals added `wrist`")
    finally:
        a.close()
    assert sorted(p.relative_to(repo) for p in repo.rglob("*")) == before  # nothing written into the checkout


def test_uploaded_config_baseline_is_skipped(app):
    text = (FIXTURES / "single_revolute" / "advantagescope.yaml").read_text()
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
