# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The NetworkTables server for `cad2ascope drive` (docs/design-history/drive-plan.md). Needs pyntcore, from the `drive` extra.

Checked on 2026-12-02 against pyntcore 2026.2.2, installed:
- NetworkTableInstance.startServer(persist_filename, listen_address, port3, port4). Listening on "127.0.0.1" keeps it
  off the network; port3=0 turns the old NT3 protocol off, so only the NT4 port opens (seen with lsof: one listening
  socket, on 127.0.0.1:<port4>, and ntcore logs "Listening on NT3 port 0, NT4 port <port4>").
- A raw topic published with the type string "struct:Pose3d[]", plus addSchema("struct:Pose3d", "structschema", ...)
  for Pose3d and its three children, decodes as Pose3d in a pyntcore client's getStructArrayTopic(..., Pose3d)
  subscriber (robotpy-wpimath 2026.2.2), and the client sees the /.schema/struct:* topics. So the plan's preferred
  route works and needs only pyntcore; tests/test_drive.py checks it on every run.
- ntcore binds with libuv, which sets SO_REUSEADDR, so on macOS it starts even when another program (a robot
  simulator) already listens on 0.0.0.0 at the same port. That is why the port is checked here first.
"""

from __future__ import annotations

import contextlib
import ctypes
import importlib.metadata
import shutil
import socket
import sys
import tempfile
from pathlib import Path


def _use_new_runtime() -> None:
    """On Windows, load the Microsoft C++ runtime (msvcp140.dll) that is installed along with ntcore.

    ntcore brings the msvc-runtime package, but in a virtual environment Windows doesn't look in that package's folder.
    It loads the computer's own copy from System32, which can be years old, and then ntcore crashes as it is imported
    (seen with 14.29 and 14.34; 14.40 works). Windows uses whichever msvcp140.dll was loaded first, so loading the new
    one here, before ntcore, settles it. See docs/design-history/windows-drive-crash.md.
    """
    if sys.platform != "win32":
        return
    with contextlib.suppress(importlib.metadata.PackageNotFoundError, OSError):
        for file in importlib.metadata.files("msvc-runtime") or []:
            if file.name.lower() == "msvcp140.dll":
                ctypes.WinDLL(str(Path(file.locate()).resolve()))
                return


_use_new_runtime()

import ntcore  # noqa: E402 (the runtime must be loaded first)

from cad2ascope.drive import PORT, Frame, port_message  # noqa: E402
from cad2ascope.errors import CadError  # noqa: E402
from cad2ascope.wpilog import (  # noqa: E402
    COMPONENTS_TOPIC,
    POSE3D,
    POSE3D_ARRAY,
    ROBOT_TOPIC,
    SCHEMAS,
    signal_topic,
)

HOST = "127.0.0.1"


def port_in_use(port: int, host: str = HOST) -> bool:
    """Whether something already serves on this port: anything that answers a connection, or holds the address."""
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        pass
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform != "win32":
            # As libuv does, so a connection from an earlier drive that is still closing (TIME_WAIT) doesn't count.
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
    except OSError:
        return True
    finally:
        s.close()
    return False


class Server:
    """An NT4 server on 127.0.0.1 publishing /RobotPose, /ComponentPoses and /Signals/<name>."""

    def __init__(self, signal_names: list[str], port: int = PORT):
        if port_in_use(port):
            raise CadError(port_message(port))
        # The persistence file goes in a temporary folder, never the student's working folder.
        self._dir = Path(tempfile.mkdtemp(prefix="cad2ascope-drive-"))
        self.port = port
        self.inst = ntcore.NetworkTableInstance.create()
        self.inst.startServer(str(self._dir / "networktables.json"), HOST, 0, port)
        for name in ("Pose3d", "Translation3d", "Rotation3d", "Quaternion"):
            self.inst.addSchema(f"struct:{name}", "structschema", SCHEMAS[name].encode())
        self._robot = self.inst.getRawTopic(ROBOT_TOPIC).publish(POSE3D)
        self._components = self.inst.getRawTopic(COMPONENTS_TOPIC).publish(POSE3D_ARRAY)
        self._signals = [self.inst.getDoubleTopic(signal_topic(n)).publish() for n in signal_names]
        self._closed = False

    def publish(self, frame: Frame) -> None:
        self._robot.set(frame.robot)
        self._components.set(frame.components)
        for pub, value in zip(self._signals, frame.signals, strict=True):
            pub.set(value)

    def connected(self) -> bool:
        """Whether a client, such as AdvantageScope, is connected."""
        return bool(self.inst.getConnections())

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for pub in (self._robot, self._components, *self._signals):
            pub.close()
        self.inst.stopServer()
        ntcore.NetworkTableInstance.destroy(self.inst)
        shutil.rmtree(self._dir, ignore_errors=True)
