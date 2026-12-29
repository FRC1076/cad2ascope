# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Assemble the browser pages into a static site folder (docs/design-history/web-preview-plan.md).

The site holds everything the pages need, so it works from any static host (Cloudflare Pages, GitHub Pages):

- at the root, the check page: the same page `cad2ascope app` serves (src/cad2ascope/app_static/), with the Pyodide
  engine (web/static/) in place of the local one, the robot list (web/robots.json) and a small sample robot;
- in pyodide-test/, the test page (web/pyodide-test/), with one synthetic test robot and what the native build
  makes from it, so it can say whether the browser built the same files byte for byte;
- shared by both: the cad2ascope wheel built from this checkout, trimesh's wheel as pinned in uv.lock,
  fast-simplification compiled for Pyodide (scripts/build-pyodide-wheel.sh; pass its path), and a copy of the
  Pyodide files the pages need, so they still run if a school filter blocks jsDelivr.

Usage: uv run python scripts/build-web.py --fs-wheel <fast_simplification…wasm32.whl> [--out _site]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "web" / "pyodide-test"
APP_STATIC = ROOT / "src" / "cad2ascope" / "app_static"
WEB_STATIC = ROOT / "web" / "static"
FIXTURE = "nested_chain"
SAMPLE = "coupled"  # the check page's "Try a small sample robot": several moving parts, still small
# The Pyodide release the page loads, and that scripts/build-pyodide-wheel.sh compiles fast-simplification for.
PYODIDE_VERSION = "314.0.8"
PYODIDE_CDN = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE_VERSION}/full/"
PYODIDE_CORE = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]
# Pyodide packages the worker loads; their dependencies are added from pyodide-lock.json.
PYODIDE_PACKAGES = ["numpy", "scipy", "pyyaml", "jsonschema", "jinja2", "micropip"]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch(url: str, expected_sha: str | None = None) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()
    if expected_sha and sha256(data) != expected_sha:
        sys.exit(f"{url}: sha256 does not match (expected {expected_sha}). Not using it.")
    return data


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def trimesh_wheel() -> tuple[str, str]:
    """URL and sha256 of the trimesh wheel uv.lock pins."""
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    for pkg in lock["package"]:
        if pkg["name"] == "trimesh":
            (wheel,) = [w for w in pkg["wheels"] if w["url"].endswith("-py3-none-any.whl")]
            return wheel["url"], wheel["hash"].removeprefix("sha256:")
    sys.exit("trimesh is not in uv.lock")


def copy_pyodide(out: Path) -> int:
    """Copy Pyodide's core files and the packages the worker loads, checked against pyodide-lock.json."""
    dest = out / "pyodide"
    dest.mkdir(parents=True)
    lock_bytes = fetch(PYODIDE_CDN + "pyodide-lock.json")
    lock = json.loads(lock_bytes)
    packages = {norm(k): v for k, v in lock["packages"].items()}
    wanted: set[str] = set()

    def walk(name: str) -> None:
        if norm(name) in wanted:
            return
        wanted.add(norm(name))
        for dep in packages[norm(name)]["depends"]:
            walk(dep)

    for name in PYODIDE_PACKAGES:
        walk(name)
    for name in PYODIDE_CORE:
        (dest / name).write_bytes(lock_bytes if name == "pyodide-lock.json" else fetch(PYODIDE_CDN + name))
    for name in sorted(wanted):
        info = packages[name]
        (dest / info["file_name"]).write_bytes(fetch(PYODIDE_CDN + info["file_name"], info["sha256"]))
    return sum(f.stat().st_size for f in dest.iterdir())


def native_expected(fixture_zip: Path, config: Path) -> dict:
    """Build and render the fixture natively, with the same paths the worker uses, and hash every file."""
    from cad2ascope.build import build
    from cad2ascope.render import render_folder

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copy(fixture_zip, work / fixture_zip.name)
        shutil.copy(config, work / "advantagescope.yaml")
        result = build(
            work / fixture_zip.name, work / "advantagescope.yaml", work / "out", repo_root=work, sweep_log=None
        )
        rendered = render_folder(result.folder, work / "previews")
        files = {}
        for path in sorted([*result.folder.iterdir(), *(work / "previews").iterdir()]):
            files[str(path.relative_to(work))] = sha256(path.read_bytes())
        return {"files": files, "zero_check_pixels": rendered.zero_check_pixels, "simplify": simplify_check()}


def simplify_check() -> dict:
    """The fixture's meshes are too small to need simplifying, so check fast-simplification on its own.

    The same code runs in the worker (worker.js, SIMPLIFY_CHECK); keep the two equal.
    """
    import fast_simplification
    import numpy as np
    import trimesh

    sphere = trimesh.creation.icosphere(subdivisions=5)
    points, faces = fast_simplification.simplify(
        np.asarray(sphere.vertices, dtype=np.float64), np.asarray(sphere.faces, dtype=np.int64), target_count=2000
    )
    return {
        "input_triangles": len(sphere.faces),
        "triangles": int(len(faces)),
        "faces_sha256": sha256(np.ascontiguousarray(faces, dtype=np.int64).tobytes()),
        "points_sha256": sha256((np.round(points, 6) + 0.0).astype(np.float64).tobytes()),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fs-wheel", type=Path, required=True, help="fast-simplification wheel compiled for Pyodide")
    ap.add_argument("--out", type=Path, default=ROOT / "_site")
    ap.add_argument(
        "--no-pyodide-copy", action="store_true", help="skip the self-hosted Pyodide copy (quick local tests)"
    )
    args = ap.parse_args()
    if not args.fs_wheel.is_file() or "wasm32" not in args.fs_wheel.name:
        sys.exit(f"{args.fs_wheel} is not a fast-simplification wheel built for Pyodide (wasm32).")

    site: Path = args.out
    if site.exists():
        shutil.rmtree(site)
    site.mkdir(parents=True)
    # Cloudflare Pages reads _headers from the site root: let each copy of the test page read the other's
    # build-info.json, as GitHub Pages already allows.
    (site / "_headers").write_text("/*\n  Access-Control-Allow-Origin: *\n", encoding="utf-8", newline="\n")
    (site / "wheels").mkdir()

    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["uv", "build", "--wheel", "--out-dir", tmp, str(ROOT)], check=True, capture_output=True)
        (wheel,) = Path(tmp).glob("cad2ascope-*.whl")
        shutil.copy(wheel, site / "wheels" / wheel.name)
    url, sha = trimesh_wheel()
    trimesh_name = url.rsplit("/", 1)[1]
    (site / "wheels" / trimesh_name).write_bytes(fetch(url, sha))
    shutil.copy(args.fs_wheel, site / "wheels" / args.fs_wheel.name)
    wheels = {
        "cad2ascope": f"wheels/{wheel.name}",
        "trimesh": f"wheels/{trimesh_name}",
        "fast_simplification": f"wheels/{args.fs_wheel.name}",
    }

    import cad2ascope

    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout
    common = {
        "cad2ascope": cad2ascope.__version__,
        "commit": commit.strip(),
        "pyodide": PYODIDE_VERSION,
        "pyodide_cdn": PYODIDE_CDN,
        "pyodide_packages": PYODIDE_PACKAGES,
    }
    check_page(site, {**common, "wheels": wheels})
    test_page(site, {**common, "wheels": {k: "../" + v for k, v in wheels.items()}})

    size = 0 if args.no_pyodide_copy else copy_pyodide(site)
    total = sum(f.stat().st_size for f in site.rglob("*") if f.is_file())
    print(f"Wrote {site} ({total / 1e6:.1f} MB, of which the Pyodide copy is {size / 1e6:.1f} MB)")


def check_page(site: Path, info: dict) -> None:
    """The check page at the site root: the app's page with the Pyodide engine."""
    html = (APP_STATIC / "index.html").read_text(encoding="utf-8")
    local = '<script src="static/engine-local.js"></script>'
    if html.count(local) != 1:
        sys.exit(
            "src/cad2ascope/app_static/index.html no longer loads static/engine-local.js once; update build-web.py."
        )
    # count.js is only for the web page, so `cad2ascope app` has nothing in it that could count.
    html = html.replace(
        local, '<script src="static/count.js"></script>\n  <script src="static/engine-pyodide.js"></script>'
    )
    (site / "index.html").write_text(html, encoding="utf-8", newline="\n")
    static = site / "static"
    static.mkdir()
    for f in sorted(APP_STATIC.iterdir()):
        if f.is_dir():
            shutil.copytree(f, static / f.name)
        elif f.name not in ("index.html", "engine-local.js"):
            shutil.copy(f, static / f.name)
    for f in sorted(WEB_STATIC.iterdir()):
        shutil.copy(f, static / f.name)
    shutil.copy(ROOT / "web" / "robots.json", site / "robots.json")
    samples = site / "samples"
    samples.mkdir()
    shutil.copy(ROOT / "tests" / "fixtures" / f"{SAMPLE}.zip", samples / f"{SAMPLE}.zip")
    shutil.copy(ROOT / "tests" / "fixtures" / SAMPLE / "advantagescope.yaml", samples / f"{SAMPLE}.yaml")
    info = {**info, "sample": {"name": SAMPLE, "zip": f"samples/{SAMPLE}.zip", "config": f"samples/{SAMPLE}.yaml"}}
    (site / "site-info.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8", newline="\n")


def test_page(site: Path, info: dict) -> None:
    """The network and laptop test page in pyodide-test/, with the native hashes it compares against."""
    out = site / "pyodide-test"
    (out / "fixture").mkdir(parents=True)
    for f in PAGE.iterdir():
        if f.is_file():
            shutil.copy(f, out / f.name)
    fixture_zip = ROOT / "tests" / "fixtures" / f"{FIXTURE}.zip"
    config = ROOT / "tests" / "fixtures" / FIXTURE / "advantagescope.yaml"
    shutil.copy(fixture_zip, out / "fixture" / fixture_zip.name)
    shutil.copy(config, out / "fixture" / "advantagescope.yaml")
    expected = native_expected(fixture_zip, config)
    info = {
        **info,
        "fixture": FIXTURE,
        "native": {"python": sys.version.split()[0], "platform": sys.platform, **expected},
    }
    (out / "build-info.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
