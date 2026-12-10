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
    unpinned = []
    for path in COPIED:
        # A quote can close the URL: the drive extra's command is `uvx --from "cad2ascope[drive] @ git+…@vX.Y.Z"`.
        for ref in re.findall(
            r"git\+https://github\.com/FRC1076/cad2ascope(@[^\s\"'`<]+)?", path.read_text(encoding="utf-8")
        ):
            if ref != f"@{TAG}":
                unpinned.append(f"{path.relative_to(ROOT)}: {ref or '(no tag)'}")
    assert not unpinned, f"install commands must pin @{TAG}: {unpinned}"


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
