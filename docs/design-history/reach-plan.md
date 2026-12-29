# Plan: reach and height on the page

> **Historical record.** First written on 2026-12-29, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: approved by Bill on 2026-12-28 (Eastern time), and built the same night.

## Why

FRC limits how far a robot can reach past its frame and how tall it can get, and inspectors check it. Teams work it out by moving the CAD by hand. cad2ascope already knows every mechanism, its limits and what it carries.

## What it does

After a build, the page's **Reach and height** section shows:

- the farthest the robot reaches past its frame, how far on each side, and where the mechanisms are then;
- the tallest it gets, and where the mechanisms are then;
- both numbers for the position in the export;
- the frame's size, and the distance around it;
- a picture of the farthest and the tallest position.

The student types the limits. They start as the 2026 rules: R105 (12 in past the frame), R107 (30 in tall) and R104 (110 in around the frame). The numbers match [FIRST's 2026 inspection checklist](https://firstfrc.blob.core.windows.net/frc2026/Manual/2026FRCInspectionChecklist.pdf). An FTC robot starts with no limits, because its rules are different.

## Choices

- **The frame is the fixed parts at the height of the bumpers**, 2.5 to 5.75 in off the floor (2026 rule R405), seen from above, with a convex outline around them. R101 says that the frame is there, and that bumpers don't count. A fixed part higher up that hangs over is not frame. With nothing at that height, the outline is of every fixed part, and the page says so. The student can type the size instead.
- **Bumpers are found by name**, as in [robot-numbers-plan.md](robot-numbers-plan.md). FIRST's 2026 Kitbot measures 33 in across with its bumpers and 26.3 by 26.5 in without.
- **Mechanisms move together.** The sweep log and the turning inertia move one at a time (DECISIONS #23), because they show what the robot does. This is about what the robot could do, and an arm on an elevator is tallest with both up. The page says that robot code may never go there.
- **Only the corners of each part's convex hull are kept.** The farthest and highest points of a part are always among them. The search tries a grid of positions, then looks closer around the best four. `tests/test_reach.py` compares it with trying up to 1,000 positions one by one.
- **A joint that spins without limits makes one full turn. A sliding joint with no limits stays put.** The page names a sliding one, and a turning one whose full turn changes an answer by 0.1 in or more, so that rollers don't fill the list.
- **Nothing is searched twice.** To find which free mechanisms change an answer, only the parts they carry, and only those that are about as far as the answer, are searched again. The first version repeated the whole search for each one, and a robot with eight rollers took 16 s on the web page. The last search is kept, so changing a limit repeats nothing.
- **The exported position counts for every answer**, each side included, even when a mechanism was exported outside its limits.
- **`manifest.json` doesn't change.** The build keeps the corners in memory, so cad2yaps and cad2mosim-mod are not affected.

## Not done

- Whether parts hit each other. That needs its own trial, because close gaps between real parts look like contact.
- Rules about how long, or where on the field, a robot can reach out.
- It is only on the page. There is no command for it, and it is not in `report.md`.
