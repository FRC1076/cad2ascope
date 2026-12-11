# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""A minimal WPILib data log (.wpilog) writer and reader, for the sweep log (docs/design-history/sweep-log-plan.md) and for
`cad2ascope drive --record` (docs/design-history/drive-plan.md).

The format, confirmed against allwpilib v2026.2.1 on 2026-12-01:
- wpiutil/doc/datalog.adoc: the header is "WPILOG", the version 0x0100 as 2 little-endian bytes, a 4-byte length and
  an extra header string. Each record is a 1-byte field-length bitfield, the entry ID, the payload size, the timestamp
  in microseconds, then the payload, all little-endian. Entry ID 0 holds control records; a Start record (type 0)
  names an entry and gives its type string and metadata, before any of that entry's data.
- wpiutil/doc/struct.adoc and wpimath's geometry/struct/*Struct.java: a struct is its members packed in order,
  little-endian, with no padding; `struct:<Name>[]` is the elements back to back. DataLog.addSchema publishes each
  struct type's schema as an entry named `/.schema/struct:<Name>` of type `structschema`.

Every record here uses the widest fields (4-byte entry ID, 4-byte payload size, 8-byte timestamp), which the spec
allows, so the bytes depend only on the data. Only the types the sweep log needs are supported.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field

import numpy as np

from cad2ascope.codegen import quaternion  # (w, x, y, z) with w >= 0, the rule the generated Java uses

HEADER = b"WPILOG"
VERSION = 0x0100
# Field lengths minus one: entry ID 4 bytes (bits 0-1), payload size 4 bytes (bits 2-3), timestamp 8 bytes (bits 4-6).
_BITFIELD = 3 | (3 << 2) | (7 << 4)
_RECORD = struct.Struct("<BIIQ")
DIGITS = 9  # the same rounding as config.json and manifest.json, so the bytes are the same on every platform

# The four geometry schemas, as wpimath's Pose3dStruct, Translation3dStruct, Rotation3dStruct and QuaternionStruct
# return them from getSchema() (2026.2.1). A Pose3d is therefore 7 doubles: x, y, z, then quaternion w, x, y, z.
SCHEMAS = {
    "Pose3d": "Translation3d translation;Rotation3d rotation",
    "Translation3d": "double x;double y;double z",
    "Rotation3d": "Quaternion q",
    "Quaternion": "double w;double x;double y;double z",
}
POSE3D = "struct:Pose3d"
POSE3D_ARRAY = "struct:Pose3d[]"
POSE3D_SIZE = 56

# Names shared by the sweep log, a drive's --record file and a live drive, so one AdvantageScope 3D Field setup works
# for all three. AdvantageScope keys a live NetworkTables topic as "NT:" + its name (NT4Source.getKeyFromTopic and
# getLogPrefix, WPILOG_PREFIX = "NT:", in its src/hub/dataSources/nt4/NT4Source.ts) and a log entry as its own name
# (src/hub/dataSources/wpilog/wpilogWorker.ts). So the live topics are /RobotPose, /ComponentPoses and
# /Signals/<name>, and the log entries carry the same names with "NT:" in front, as WPILib's DataLogManager does.
ROBOT_TOPIC = "/RobotPose"
COMPONENTS_TOPIC = "/ComponentPoses"
NT_PREFIX = "NT:"


def signal_topic(name: str) -> str:
    return f"/Signals/{name}"


def log_name(topic: str) -> str:
    """The log entry name that AdvantageScope shows under the same key as the live topic."""
    return NT_PREFIX + topic


def _num(x: float) -> float:
    v = round(float(x), DIGITS)
    return 0.0 if v == 0 else v  # no -0.0, so the bytes do not depend on which side of zero a tiny value fell


def pose3d_bytes(pose: np.ndarray) -> bytes:
    """A 4x4 pose packed as WPILib's Pose3d struct, every number rounded to 1e-9."""
    p = np.asarray(pose, dtype=float)
    values = [*p[:3, 3], *quaternion(p[:3, :3])]
    return struct.pack("<7d", *(_num(v) for v in values))


def yaw_pose_bytes(x: float, y: float, yaw: float) -> bytes:
    """A pose on the floor at (x, y) turned by yaw radians about +Z, without going through a matrix."""
    w, z = math.cos(yaw / 2), math.sin(yaw / 2)
    if w < 0:
        w, z = -w, -z
    return struct.pack("<7d", *(_num(v) for v in (x, y, 0.0, w, 0.0, 0.0, z)))


def double_bytes(value: float) -> bytes:
    return struct.pack("<d", _num(value))


class Writer:
    """Builds a .wpilog in memory. Entries are numbered from 1 in the order they are started."""

    def __init__(self, extra_header: str = ""):
        extra = extra_header.encode()
        self._buf = bytearray(HEADER + struct.pack("<HI", VERSION, len(extra)) + extra)
        self._next = 1
        self.records = 0  # data records, not counting Start records

    def _record(self, entry: int, timestamp: int, payload: bytes) -> None:
        self._buf += _RECORD.pack(_BITFIELD, entry, len(payload), timestamp) + payload

    def start(self, name: str, type_: str, timestamp: int = 0, metadata: str = "") -> int:
        entry = self._next
        self._next += 1
        payload = bytearray(struct.pack("<BI", 0, entry))
        for s in (name, type_, metadata):
            b = s.encode()
            payload += struct.pack("<I", len(b)) + b
        self._record(0, timestamp, bytes(payload))
        return entry

    def append(self, entry: int, timestamp: int, payload: bytes) -> None:
        self._record(entry, timestamp, payload)
        self.records += 1

    def add_pose3d_schemas(self, timestamp: int = 0) -> None:
        """Publish the four schemas a Pose3d needs, the way DataLog.addSchema does for a struct and its children."""
        for name in ("Pose3d", "Translation3d", "Rotation3d", "Quaternion"):
            entry = self.start(f"/.schema/struct:{name}", "structschema", timestamp)
            self.append(entry, timestamp, SCHEMAS[name].encode())

    def to_bytes(self) -> bytes:
        return bytes(self._buf)

    def drain(self) -> bytes:
        """The bytes added since the last drain (the header, the first time), and forget them. For writing a log to a
        file as it grows, as `cad2ascope drive --record` does; to_bytes() then holds only what was not drained yet."""
        out = bytes(self._buf)
        self._buf.clear()
        return out


# ----------------------------------------------------------------------------------------------- reader


@dataclass
class Entry:
    name: str
    type: str
    metadata: str
    records: list[tuple[int, bytes]] = field(default_factory=list)  # (timestamp, payload)


def read(data: bytes) -> tuple[str, dict[str, Entry]]:
    """Read any .wpilog (all field widths). Returns the extra header and the entries by name, in file order."""
    if data[:6] != HEADER or struct.unpack_from("<H", data, 6)[0] != VERSION:
        raise ValueError("not a WPILOG version 1.0 file")
    (n,) = struct.unpack_from("<I", data, 8)
    extra = data[12 : 12 + n].decode()
    pos = 12 + n
    by_id: dict[int, Entry] = {}
    out: dict[str, Entry] = {}
    while pos < len(data):
        bits = data[pos]
        sizes = [(bits & 3) + 1, ((bits >> 2) & 3) + 1, ((bits >> 4) & 7) + 1]
        pos += 1
        fields = []
        for size in sizes:
            fields.append(int.from_bytes(data[pos : pos + size], "little"))
            pos += size
        entry, length, timestamp = fields
        payload = data[pos : pos + length]
        pos += length
        if entry != 0:
            by_id[entry].records.append((timestamp, payload))
        elif payload[0] == 0:  # Start
            (eid,) = struct.unpack_from("<I", payload, 1)
            strings, p = [], 5
            for _ in range(3):
                (k,) = struct.unpack_from("<I", payload, p)
                strings.append(payload[p + 4 : p + 4 + k].decode())
                p += 4 + k
            e = Entry(*strings)
            by_id[eid] = out[e.name] = e
    return extra, out


def unpack_poses(payload: bytes) -> list[tuple[float, ...]]:
    """A Pose3d or Pose3d[] payload as (x, y, z, qw, qx, qy, qz) tuples."""
    return [struct.unpack_from("<7d", payload, i) for i in range(0, len(payload), POSE3D_SIZE)]
