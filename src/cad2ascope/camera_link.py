# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""The robot's cameras as frc-camera-pose takes them (docs/design-history/camera-link-plan.md).

frc-camera-pose (https://github.com/mikegrundvig/frc-camera-pose, MIT) shows which AprilTags each camera sees. It keeps
its whole setup in its link, after the #, so the cad2ascope page can open it with the cameras already placed. The names,
units and limits here are the ones in its src/state.js and src/camera.js at commit 85c2314, read 2026-12-28:

- a mount is forward, left and up in meters from the robot's center on the floor, which is cad2ascope's robot frame;
- yaw turns left from straight ahead and tilt goes up from level, in degrees. There is no roll;
- a value outside its limits is moved to the nearest one, without a message.
"""

from __future__ import annotations

import math

INCH = 0.0254
MOST_CAMERAS = 8
MOST_OUT = 40 * INCH  # forward, back, left or right
MOST_UP = 80 * INCH
MOST_TILT = 60.0  # degrees
NAME_LENGTH = 24
ROLL_SHOWN = 2.0  # degrees; less than this makes no difference a student could see


def _angles(t: list[list[float]]) -> tuple[float, float, float]:
    """(yaw, tilt up, roll) in degrees of a camera looking along its +X, with +Z up."""
    yaw = math.degrees(math.atan2(t[1][0], t[0][0]))
    tilt = math.degrees(math.asin(max(-1.0, min(1.0, t[2][0]))))
    return yaw, tilt, math.degrees(math.atan2(t[2][1], t[2][2]))


def _names(cameras: list[dict]) -> str:
    return ", ".join(c["name"] for c in cameras)


def camera_link(manifest: dict) -> dict:
    """{"cameras": the cameras part of frc-camera-pose's setup, "warnings": what it can't show}.

    No cameras for an FTC robot, because it has only FRC fields.
    """
    found = manifest.get("cameras") or []
    if (manifest.get("robot") or {}).get("ftc") or not found:
        return {"cameras": [], "warnings": []}
    cameras, warnings, rolled, outside = [], [], [], []
    if len(found) > MOST_CAMERAS:
        warnings.append(f"It takes {MOST_CAMERAS} cameras, so these are left out: {_names(found[MOST_CAMERAS:])}.")
        found = found[:MOST_CAMERAS]
    for c in found:
        yaw, tilt, roll = _angles(c["T"])
        forward, left, up = (row[3] for row in c["T"][:3])
        if abs(roll) > ROLL_SHOWN:
            rolled.append(c)
        if max(abs(forward), abs(left)) > MOST_OUT or not 0 <= up <= MOST_UP or abs(tilt) > MOST_TILT:
            outside.append(c)
        cameras.append(
            {
                "name": c["name"][:NAME_LENGTH],
                "preset": "custom",
                "widthPixels": c["resolution"][0],
                "heightPixels": c["resolution"][1],
                "fovDegrees": round(c["hfov_true"], 3),
                "fovAcross": "horizontal",
                "forwardMeters": round(forward, 5),
                "leftMeters": round(left, 5),
                "upMeters": round(up, 5),
                "yawDegrees": round(yaw, 3),
                "tiltUpDegrees": round(tilt, 3),
            }
        )
    # "fallback" is the lens in the config, which a new robot's config fills in for every camera (inspect_cmd.init_text).
    if guessed := [c for c in found if c["source"] in ("default", "fallback")]:
        warnings.append(
            f"No calibration file gives the lens of {_names(guessed)}, so the link has a stand-in. Pick the real lens "
            "there."
        )
    if moving := [c for c in found if c["component"] is not None]:
        warnings.append(f"On a moving mechanism, so shown where the export has it: {_names(moving)}.")
    if rolled:
        warnings.append(
            f"Rolled onto its side in the CAD, which frc-camera-pose can't show: {_names(rolled)}. What it says about "
            "that camera is wrong. If the camera isn't rolled on the robot, turn its cam_ connector in Onshape so that "
            "the picture is upright."
        )
    if outside:
        warnings.append(
            f"Too far from the robot's center, or tilted more than {MOST_TILT:g}°, for frc-camera-pose: "
            f"{_names(outside)}. It will move that camera. Check its connector and ascope_origin in Onshape."
        )
    return {"cameras": cameras, "warnings": warnings}
