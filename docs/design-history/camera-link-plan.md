# Plan: check the cameras in frc-camera-pose

> **Historical record.** First written on 2026-12-28, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: approved by Bill on 2026-12-28, and built the same day.

## Why

[frc-camera-pose](https://github.com/mikegrundvig/frc-camera-pose) shows which AprilTags each camera sees from a spot on the field, and how much of the field the cameras cover. Its user types each camera's position and angles. cad2ascope already has them from the `cam_` connectors.

## What it does

When the robot has cameras, the page shows **Check your cameras** after a build. The student types the robot's length and width with bumpers, or leaves them blank for a common size. **Check my cameras** opens frc-camera-pose with every camera placed.

## Choices

- **A link, not our own camera checker.** frc-camera-pose keeps its whole setup in its link, so nothing of it is copied into cad2ascope.
- **The setup goes after the `#`.** Browsers don't send that part to the site, and nothing opens until the student clicks. The page says what the link holds: camera names, positions, lenses and the robot's size, but no CAD.
- **It is built from `cameras[].T` in `manifest.json`**, after every repair to the connectors, and `manifest.json` doesn't change.
- **The page says what frc-camera-pose can't show.** It has no roll, and it moves a camera outside its limits without a message. It also doesn't know that a camera rides on a mechanism.
- **No link for FTC robots**, because it only has FRC fields.

## Limits

- It has the 2024 to 2026 fields. The 2027 field depends on its author.
- If the author moves the page or changes the setup's format, the link stops working. The names and limits we rely on are listed in `camera_link.py`, with the version they were read from.
