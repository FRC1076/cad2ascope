# Plan: a check for crashes on the page

> **Historical record.** First written on 2026-12-29, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: approved by Bill on 2026-12-29, to build as a draft pull request.

## Why

A limit that is a little too wide, or a bracket in the way, breaks parts on the real robot. To find it in the CAD, a student has to drag every mechanism by hand and look closely. cad2ascope already has the parts, the limits and the way everything moves.

## What it does

After a build, the page's **Check for crashes** section has one button. It moves each mechanism through its limits, and for each one it shows where it first hits something, which parts hit, and a see-through picture with those parts in red and blue.

With no hits it says "No crash found" and how many positions it tried. It never says that a robot is safe.

## Choices

- **It runs only when asked.** The build keeps each mesh file's triangles once (38 MB for 895 parts) and does nothing else for it.
- **Each mechanism moves alone,** to 49 positions from one limit to the other. The others stay as exported.
- **Points, not crossing triangles.** Up to 8,000 points are spread over each part, about 4 mm apart, and moved with it. Both parts' points are tried, so a bolt finds a plate, and a part that is completely inside another is found too. A point counts when it is more than 1 mm inside.
- **Parts that touch by design are left out.** The point must have been more than 4 mm outside the other part in the export, and it can't be within 12 mm of a place where the two touched. That leaves out gears, belts, chains, hubs and rails. It also leaves out a real crash in those places.
- **Mechanisms without limits are not checked,** and the page names them. Most are rollers. In the team's Demo Robot, the CAD turns a whole encoder with its roller, and a full turn gives a hit that can't happen on the robot.
- **The frame comes first.** Moving parts are checked against the parts that never move, then against each other.
- **It works for about a second at a time.** The page shows what it has found so far, and **Stop** works. The browser page and `cad2ascope app` use the same code.
- **Running out of memory ends the check, not the model.** The page says so, and everything else on it still works. If the browser stops Python completely, the page can still download the model, because it keeps a copy while the check runs.
- **`manifest.json` doesn't change,** and nothing new is counted (usage-totals-plan.md).

## What was measured

On a 2014 desktop computer, with the team's Demo Robot (895 parts, 3 million triangles) in Chrome 159:

- all of it took 35 s, and the parts against the frame about 25 s of that;
- Python's memory was 1.06 GB after the build, and 1.17 GB after a check that found many crashes;
- it found no crashes within the CAD's limits. With every limit 0.35 (m or rad) wider, it found crashes for all three mechanisms that have limits: 497 pairs of parts, the same ones in the browser and in native Python.

FIRST's 2026 Kitbot has only rollers, so the page has nothing to check. Turned a full turn anyway, they hit nothing.

## Not done

- Mechanisms moved together, and a closer look between two positions.
- A robot from another team. Only one real robot with limits has been tried, so the distances above may give false alarms on other CAD. The page says that the check is new.
