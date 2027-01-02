# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Robot repos pin a cad2ascope release tag (DECISIONS #15). Keep every pin equal to the package version, so a
release cannot ship templates or instructions that install a different version than the one being tagged."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from cad2ascope import __version__

ROOT = Path(__file__).resolve().parents[1]
TAG = f"v{__version__}"
TEMPLATES = ROOT / "templates" / "robot-repo"
# Files whose install commands students and robot repos copy. Planning docs in docs/ are not included: they show
# commands as proposals and are not copied anywhere.
COPIED = [
    ROOT / "README.md",
    *sorted((TEMPLATES / "docs").rglob("*.md")),
    *sorted((TEMPLATES / "docs").rglob("*.html")),
    ROOT / "scripts" / "setup-windows.ps1",
]


def test_pyproject_matches_package_version():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == __version__


def test_workflow_pins_this_release():
    text = (TEMPLATES / ".github" / "workflows" / "update-robot-model.yml").read_text(encoding="utf-8")
    assert re.search(r"^\s*CAD2ASCOPE_REF:\s*(\S+)", text, re.M).group(1) == TAG


def test_gradle_task_pins_this_release():
    text = (TEMPLATES / "updateRobotModel.gradle").read_text(encoding="utf-8")
    assert re.search(r"def cad2ascopeRef = '([^']+)'", text).group(1) == TAG


def test_install_commands_pin_this_release():
    """The README, the student procedures and the setup script install the release's zip, which needs no Git."""
    wrong, without = [], []
    for path in COPIED:
        text = path.read_text(encoding="utf-8")
        refs = re.findall(r"github\.com/FRC1076/cad2ascope/archive/([^\s\"'`<]+)", text)
        wrong += [f"{path.relative_to(ROOT)}: {r}" for r in refs if r != f"refs/tags/{TAG}.zip"]
        if "uvx --" in text and "--from" in text and not refs:
            without.append(str(path.relative_to(ROOT)))
    assert not wrong, f"install commands must use refs/tags/{TAG}.zip: {wrong}"
    assert not without, f"these have uvx --from commands but no release zip: {without}"


def test_student_files_install_without_git():
    """uv needs Git installed, and the internet every time, for a git+https address. The workflow template may
    keep one: GitHub's runners have both."""
    files = [*COPIED, TEMPLATES / "updateRobotModel.gradle", ROOT / "src" / "cad2ascope" / "drive.py"]
    files += sorted((ROOT / "docs").glob("*.md"))
    using = [str(p.relative_to(ROOT)) for p in files if "git+https" in p.read_text(encoding="utf-8")]
    assert not using, f"use https://github.com/FRC1076/cad2ascope/archive/refs/tags/{TAG}.zip in {using}"


def test_install_commands_name_the_python_version():
    """For a zip address, uv doesn't read requires-python. It takes the newest Python on the computer, and the
    drive extra's pyntcore has no package for 3.15."""
    files = [*COPIED, TEMPLATES / "updateRobotModel.gradle", ROOT / "src" / "cad2ascope" / "drive.py"]
    bad = []
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            if re.search(r"(uvx|Uvx`\"|'run',).*--from", line) and not re.search(r"--python\W+3\.12\W", line):
                bad.append(f"{path.relative_to(ROOT)}: {line.strip()}")
    assert not bad, f"add --python 3.12: {bad}"


def test_setup_script_downloads_pin_this_release():
    """The setup script is fetched from GitHub by tag, so the link and the release it installs stay together."""
    refs = []
    for path in COPIED:
        refs += [
            (path, r)
            for r in re.findall(
                r"raw\.githubusercontent\.com/FRC1076/cad2ascope/([^/\s]+)/", path.read_text(encoding="utf-8")
            )
        ]
    assert refs, "expected the README to link the Windows setup script"
    bad = [f"{p.relative_to(ROOT)}: {r}" for p, r in refs if r != TAG]
    assert not bad, f"setup script links must use {TAG}: {bad}"
