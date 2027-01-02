# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""Run the real `cad2ascope drive` on Windows, the way a student does, and close its window.

The tests run with the package versions in uv.lock, and draw with a stand-in for the screen. Students get the newest
packages that pyproject.toml allows, and a real window. This runs what they run: uvx, the drive extra, a built robot.
Each try must print "Serving the robot", show a window, answer on NetworkTables' port, and end with exit code 0 after
the window is closed. Only the standard library is used, so any Python on Windows can run it:

    python scripts/check-drive-windows.py --from . --times 3
"""

from __future__ import annotations

import argparse
import ctypes
import os
import socket
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "coupled"
TITLE = "cad2ascope drive:"  # drive_window.Window sets it
PORT = 5810
WM_CLOSE = 0x0010


def windows() -> dict[int, str]:
    """The drive windows that are on the screen: handle to title."""
    user32 = ctypes.WinDLL("user32")
    found: dict[int, str] = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _param):
        text = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(wintypes.HWND(hwnd), text, 256)
        if text.value.startswith(TITLE) and user32.IsWindowVisible(wintypes.HWND(hwnd)):
            found[hwnd] = text.value
        return True

    user32.EnumWindows(each, 0)
    return found


def file_version(path: Path) -> str:
    command = f"(Get-Item '{path}').VersionInfo.FileVersion"
    got = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True)
    return got.stdout.strip() or "not there"


def answers(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def one_drive(command: list[str], log: Path, wait_s: float) -> str:
    """Run one drive and close it. Returns what went wrong, or an empty string."""
    env = {**os.environ, "PYTHONFAULTHANDLER": "1"}
    env.pop("SDL_VIDEODRIVER", None)  # the real screen
    with log.open("wb") as out:
        proc = subprocess.Popen(command, stdout=out, stderr=subprocess.STDOUT, env=env)
        try:
            end = time.monotonic() + wait_s
            while b"Serving the robot" not in log.read_bytes():
                if proc.poll() is not None:
                    return f"it ended before serving the robot, exit code {proc.returncode} (0x{proc.returncode & 0xFFFFFFFF:08X})"
                if time.monotonic() > end:
                    return f"it did not serve the robot within {wait_s:g} s"
                time.sleep(0.1)
            time.sleep(1)  # let it draw and publish for a moment
            found = windows()
            served = answers(PORT)
            for hwnd in found:
                ctypes.WinDLL("user32").PostMessageW(wintypes.HWND(hwnd), WM_CLOSE, 0, 0)
            if not found:
                return "it has no window"
            if not served:
                return f"nothing answers on port {PORT}"
            code = proc.wait(timeout=20)
            if code:
                return f"closing its window gave exit code {code} (0x{code & 0xFFFFFFFF:08X})"
            if b"Drove for" not in log.read_bytes():
                return "it did not say how long it drove"
            return ""
        except subprocess.TimeoutExpired:
            return "it kept running after its window was closed"
        finally:
            if proc.poll() is None:  # uvx starts cad2ascope as a child, so end both
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
                proc.wait()


def main() -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument(
        "--from",
        dest="source",
        default=str(ROOT),
        help="a checkout, an https zip or a git+ address (default: this checkout)",
    )
    p.add_argument("--with", dest="extra", action="append", default=[], help="a package version to use instead")
    p.add_argument("--times", type=int, default=3, help="how many drives (default 3)")
    p.add_argument("--wait", type=float, default=60, help="seconds to wait for each to start (default 60)")
    args = p.parse_args()
    source = args.source if args.source.startswith(("git+", "https://")) else Path(args.source).resolve().as_uri()
    uvx = ["uvx", "--python", "3.12", "--from", f"cad2ascope[drive] @ {source}"]
    for package in args.extra:
        uvx += ["--with", package]
    print("Package versions in this drive:", flush=True)
    show = "import importlib.metadata as m; print({n: m.version(n) for n in ('pygame-ce', 'pyntcore', 'msvc-runtime')})"
    subprocess.run([*uvx, "python", "-c", show], check=True)
    dll = Path(os.environ["SystemRoot"]) / "System32" / "msvcp140.dll"
    print(f"The computer's own {dll}: {file_version(dll)}", flush=True)
    bad = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        out = Path(tmp)
        build = ["build", f"{FIXTURE}.zip", "-c", str(FIXTURE / "advantagescope.yaml"), "-o", tmp]
        subprocess.run(
            [*uvx, "cad2ascope", *build, "--repo-root", tmp, "--sweep-log", str(out / "sweep.wpilog")], check=True
        )
        folder = next(out.glob("Robot_*"))
        for n in range(1, args.times + 1):
            log = out / f"drive{n}.log"
            started = time.monotonic()
            wrong = one_drive([*uvx, "cad2ascope", "drive", str(folder)], log, args.wait)
            print(f"Drive {n} of {args.times}: {wrong or 'OK'} ({time.monotonic() - started:.1f} s)", flush=True)
            if wrong or n == 1:
                print(log.read_text(encoding="utf-8", errors="replace"), flush=True)
            bad += bool(wrong)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
