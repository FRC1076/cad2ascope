# Plan: a camera connector that needs no turning

> **Historical record.** First written on 2026-12-25, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: implemented 2026-12-25 on the `camera-rule` branch, waiting for review. It builds on [connectors-plan.md](connectors-plan.md).

## Why

Onshape points a new mate connector's Z arrow (blue) out of the face you click. cad2ascope asked for X (red) out of the lens and Z up, so every camera connector had to be turned by hand after it was placed. Students found that confusing, and a wrong turn gave a wrong camera with no message.

## The new rule

**Click the center of the lens's front face, and name the connector `cam_NAME`.** Z points out of the lens, and nothing has to be turned.

- **Which way is up.** The connector's X and Y are ignored, because on a round lens they can point anywhere. The top of the camera is the direction nearest the robot's up. "Up" is measured after an upside-down `ascope_origin` is turned over.
- **Sideways and upside-down cameras** get an entry under `cameras.roll`: degrees clockwise, seen from behind the camera. This is WPILib's roll. Capital letters in the name don't matter, because Onshape's export writes names in lowercase.
- **Straight up or down** (within 5°) has no nearest side, so the top of the image goes toward the front of the robot. A warning asks for a `roll` entry, and `0` accepts it.
- **`frame_` connectors keep their rule.**

What cad2ascope writes doesn't change. AdvantageScope, PhotonVision and the generated Java still get X out of the lens and Z up.

## Older robots

`cameras.view_axis` picks the rule. `cad2ascope init`, the page and the app write `z` in a new config. A config that doesn't say means `x`, the old rule, so no existing robot changes. Its report suggests switching. `roll` with the old rule is an error, because there the connector itself says which way is up.

The risk is an old connector with a new config, which happens when someone makes a new config from an old export. Its Z points up, so the camera seems to look at the ceiling. A warning says so for any camera that looks more than 45° up, and names both fixes. A camera within 5° of straight up that has a `roll` entry is left out, because the entry says it is meant to.

## Seeing mistakes

- The report has a table with each camera's direction in words, such as "backward, 25° up", and its position.
- It warns if a camera is over 50 mm from the part its connector is on.
- It warns if a camera looks into the robot.

The last check follows nine directions, 10° apart, from the lens, and warns if at least seven meet the robot. The camera's own part and clear parts don't count. The first version followed only the middle of the view. On our demo robot it warned about a good camera, because a thin strip crosses the middle of its view 210 mm away. With nine directions, none of that robot's four cameras gets a warning, and all four do when they are turned to face backward.

## Limits

- A camera that is really turned a few degrees about its lens comes out level unless it has a `roll` entry. The connector can't say, because its X and Y mean nothing.
- An old connector on a camera that is tilted 45° or more is not caught by the warning.
- A robot part that swings in front of the camera at the exported position can cause the "looks into the robot" warning.
