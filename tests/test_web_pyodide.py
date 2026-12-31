# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The browser page's Python side under Pyodide in Node, against a built site (docs/design-history/web-preview-plan.md, step 1).

Set CAD2ASCOPE_PYODIDE_SITE to a site folder built by scripts/build-web.py, with its Pyodide copy. Without it, or
without Node, these tests skip, the way the Java tests skip without a JDK. The Pages workflow builds the site, sets
CAD2ASCOPE_REQUIRE_PYODIDE=1 so a skip fails instead, and runs them before publishing.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from cad2ascope import web
from test_fixtures import FIXTURES, INDEX

ROOT = Path(__file__).resolve().parent.parent
VALID = [f["name"] for f in INDEX if f["valid"]]


def _site() -> Path:
    site = os.environ.get("CAD2ASCOPE_PYODIDE_SITE", "")
    why = ""
    if not site or not (Path(site) / "pyodide" / "pyodide.mjs").is_file():
        why = "CAD2ASCOPE_PYODIDE_SITE does not name a site built by scripts/build-web.py with its Pyodide copy"
    elif not shutil.which("node"):
        why = "Node.js is not installed"
    if why:
        if os.environ.get("CAD2ASCOPE_REQUIRE_PYODIDE") == "1":
            pytest.fail(why)
        pytest.skip(why)
    return Path(site)


def _jobs() -> list[dict]:
    jobs = [
        {
            "zip": str(FIXTURES / f"{n}.zip"),
            "mode": "text",
            "config_text": (FIXTURES / n / "advantagescope.yaml").read_text(encoding="utf-8"),
        }
        for n in VALID
    ]
    jobs.append(
        {"zip": str(FIXTURES / "nested_chain.zip"), "mode": "starter", "robot_name": "Browser Bot", "wpilib": 2027}
    )
    jobs[-1]["full_quality"] = True
    links = {"j_elevator_carriage": {"with": "", "reverse": True}}
    jobs.append({"zip": str(FIXTURES / "coupled.zip"), "mode": "starter", "links": json.dumps(links)})
    jobs.append({"zip": str(FIXTURES / "invalid_two_parents.zip"), "mode": "starter"})
    return jobs


def _native(job: dict, work: Path) -> dict:
    web.set_work(str(work))
    try:
        zip_in = work / "in" / Path(job["zip"]).name
        zip_in.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(job["zip"], zip_in)
        out = json.loads(
            web.check(
                str(zip_in),
                job["mode"],
                job.get("config_text", ""),
                job.get("robot_name", ""),
                links=job.get("links", ""),
                wpilib=job.get("wpilib", 0),
                full_quality=job.get("full_quality", False),
            )
        )
        if "error" in out:
            return {"error": out["error"]}
        files = {
            p.relative_to(work / "out").as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((work / "out").rglob("*"))
            if p.is_file()
        }
        numbers = [json.loads(web.numbers()), json.loads(web.numbers(50))]
        reach = json.loads(web.reach(json.dumps({"length": 0.5, "width": 0.4, "max_reach": 0.3048})))
        crashes = json.loads(web.crash_start())
        while not crashes["done"]:
            crashes = json.loads(web.crash_advance())
        got = {"job": out, "numbers": numbers, "reach": reach, "crashes": crashes, "files": files}
        return {**got, "download": web.download()}
    finally:
        web.set_work("/work")
        web._last = web._crash = None


@pytest.fixture(scope="module")
def browser(tmp_path_factory):
    site = _site()
    jobs = _jobs()
    work = tmp_path_factory.mktemp("pyodide")
    n = min(4, os.cpu_count() or 1, len(jobs))

    def run(k: int) -> dict:  # every nth job, in a Pyodide of its own
        jobs_file = work / f"jobs-{k}.json"
        jobs_file.write_text(json.dumps(jobs[k::n]), encoding="utf-8", newline="\n")
        raster = [str(ROOT / "tests" / "raster_reference.py")] if k == 0 else []  # once is enough
        res = subprocess.run(
            ["node", str(ROOT / "tests" / "pyodide_runner.mjs"), str(site), str(jobs_file), *raster],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=900,
        )
        assert res.returncode == 0, res.stderr[-4000:]
        return json.loads(res.stdout.strip().splitlines()[-1])

    with ThreadPoolExecutor(n) as pool:
        parts = list(pool.map(run, range(n)))
    results = [None] * len(jobs)
    for k, part in enumerate(parts):
        results[k::n] = part["results"]
    return {**parts[0], "results": results}


def test_runs_in_pyodides_python(browser):
    assert browser["python"].startswith("3.")


def test_hard_triangles_match_the_old_method(browser):
    """Same-depth ties and slivers, where 32-bit integers or another numpy build could change a picture."""
    assert browser["int_bytes"] == 4  # the reason to run it here as well as in tests/test_render.py
    assert browser["raster_differences"] == []


@pytest.mark.parametrize("i", range(len(_jobs())), ids=[*VALID, "starter", "linked", "invalid"])
def test_browser_matches_native(i, browser, tmp_path):
    """Every file the browser writes matches native Python byte for byte, and errors read the same."""
    job = _jobs()[i]
    got = browser["results"][i]
    want = _native(job, tmp_path / "native")
    if "error" in want:
        assert got.get("error") == want["error"]
        return
    assert "error" not in got, got.get("error")
    assert got["job"] == want["job"]
    assert got["files"] == want["files"]
    for g, w in zip(got["numbers"], want["numbers"], strict=True):  # shown rounded, so the last digit may differ
        assert g.keys() == w.keys() and g["warnings"] == w["warnings"]
        for key in ("mass_kg", "inertia", "inertia_range", "center_of_mass"):
            assert g[key] == pytest.approx(w[key], abs=1e-9)
        for a, b in zip(g["mechanisms"], w["mechanisms"], strict=True):
            assert a.keys() == b.keys() and all(a[key] == pytest.approx(b[key], abs=1e-9) for key in b)
    assert got["picture"] > 1000
    g, w = got["reach"], want["reach"]
    assert g.keys() == w.keys() and g["warnings"] == w["warnings"] and g["sides"] == pytest.approx(w["sides"], abs=1e-6)
    for key in ("reach", "height"):  # two positions can be equally far, so only the distance has to match
        assert g[key]["distance"] == pytest.approx(w[key]["distance"], abs=1e-6) and g[key]["ok"] == w[key]["ok"]
    g, w = got["crashes"], want["crashes"]
    found = [
        [(c["signal"], p["parts"], pytest.approx(p["first"], abs=1e-9)) for c in r["crashes"] for p in c["pairs"]]
        for r in (g, w)
    ]
    assert found[0] == found[1] and (g["checked"], g["skipped"]) == (w["checked"], w["skipped"])
    name, data = want["download"]
    assert got["download"] == {"name": name, "sha256": hashlib.sha256(data).hexdigest()}


def test_a_failed_download_gets_a_clear_message(tmp_path):
    """Pyodide goes on without a package that did not download, so the worker has to notice."""
    site = tmp_path / "site"
    shutil.copytree(_site(), site)
    (package,) = (site / "pyodide").glob("referencing-*.whl")  # jsonschema needs it; nothing asks for it by name
    package.write_bytes(b"half a file")
    # In Node, Pyodide takes a folder, not the address that the worker gives it.
    (site / "pyodide" / "pyodide.mjs").rename(site / "pyodide" / "real.mjs")
    (site / "pyodide" / "pyodide.mjs").write_text(
        'import { fileURLToPath } from "node:url";\n'
        'import { loadPyodide as load } from "./real.mjs";\n'
        "export const loadPyodide = ({ indexURL }) => load({ indexURL: fileURLToPath(indexURL) });\n",
        encoding="utf-8",
        newline="\n",
    )
    done = subprocess.run(
        ["node", str(ROOT / "tests" / "worker_runner.mjs"), str(site)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    answer = json.loads(done.stdout.splitlines()[-1])
    assert answer["type"] == "error" and answer["fatal"] and answer["download"]
    assert answer["message"].startswith("Could not download everything this page needs. Check the network")
    assert "referencing" in done.stderr  # the details, for whoever looks into it
