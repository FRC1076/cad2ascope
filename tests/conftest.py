# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Run every test from its own empty folder, so nothing a test runs (like `cad2ascope run`, whose default
--repo-root is the current folder, or `build`, which writes cad/previews/sweep.wpilog by default) can write into the
cad2ascope repo itself. Module-scoped fixtures run before the per-test folder exists, so the whole session also
starts in an empty folder of its own."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True, scope="session")
def _isolated_session_cwd(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.chdir(tmp_path_factory.mktemp("session-cwd"))
        yield


@pytest.fixture(autouse=True)
def _isolated_cwd(tmp_path, monkeypatch):
    work = tmp_path / "cwd"
    work.mkdir()
    monkeypatch.chdir(work)
