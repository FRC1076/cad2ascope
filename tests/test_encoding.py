# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Every text file cad2ascope reads or writes says UTF-8, and every one it writes says "\\n" line endings.

Without them Windows uses its code page (cp1252) and CRLF, so a Windows build writes different config.json, report.md
and Java bytes from Linux and macOS, and a character outside cp1252 stops the build with UnicodeEncodeError.
"""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "cad2ascope"
READS = {"read_text"}
WRITES = {"write_text"}
OPENS = {"open"}


def _mode(call: ast.Call) -> str:
    for kw in call.keywords:
        if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
            return str(kw.value.value)
    # open(path, mode) for the builtin; path.open(mode) for pathlib
    args = call.args[1:] if isinstance(call.func, ast.Name) else call.args
    if args and isinstance(args[0], ast.Constant) and isinstance(args[0].value, str):
        return args[0].value
    return "r"


def problems() -> list[str]:
    found = []
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else None
            if name not in READS | WRITES | OPENS:
                continue
            if isinstance(func, ast.Attribute) and name == "open" and not _looks_like_file(func):
                continue
            kws = {kw.arg for kw in node.keywords}
            where = f"{path.relative_to(SRC.parent)}:{node.lineno}"
            if name in OPENS:
                mode = _mode(node)
                if "b" in mode:
                    continue
                writing = any(c in mode for c in "wax+")
            else:
                writing = name in WRITES
            if "encoding" not in kws:
                found.append(f"{where}: {name}() without encoding='utf-8'")
            if writing and "newline" not in kws:
                found.append(f"{where}: {name}() writes text without newline='\\n'")
    return found


def _looks_like_file(func: ast.Attribute) -> bool:
    """Skip opens that are not files (webbrowser.open, zipfile members and the like)."""
    base = func.value
    return not (isinstance(base, ast.Name) and base.id in {"webbrowser", "zf", "zip", "archive", "z"})


def test_text_files_say_utf8_and_lf():
    assert problems() == []
