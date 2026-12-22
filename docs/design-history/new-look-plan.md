# Plan: a new look for the page, and a list of mechanisms that scales

> **Historical record.** First written on 2026-12-22, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: asked for by Bill on 2026-12-22, and built the same day.

## Why

The cad2 tools (cad2ascope, cad2yaps and later cad2mosim) should look like one family. Bill chose the look from four mockups: a printed manual in Pioneer Purple and one more ink, where the ink says which tool it is. Each tool shows the robot on a floor that says what the tool is for. cad2ascope's is a turntable.

The page also has to work for robots with any number of mechanisms of any kind. The table from [link-mechanisms-plan.md](link-mechanisms-plan.md) had one row per mate and showed nothing from the CAD. A robot with an arm, an elevator, a grabber with six wheels, a climber and a swerve drive has 17 mates.

## The list of mechanisms

- **One row per mechanism, not per mate.** A row is a mate and the mates that move with it, or a set of numbered copies. The robot above has 6 rows.
- **A row opens to show what the CAD says**: how far the mechanism moves, what it rides on, and how many parts move with it. Before, a student found missing limits only in the report, after the build.
- **Copies are a question.** "Does one motor drive all 6?" replaces the **Link** button. Copies are still never linked unless the student says so.
- **Problems are marked** in the same cases where the build warns: no limits, limits the wrong way round, and a mate exported outside its limits. Nothing stops the build.
- **Mates that stay still are named**, so a student sees a missing `j_` before the build.
- **Still no ratios on the page.** The config is the place for them. Bill asked for them the same day: see [page-ratios-plan.md](page-ratios-plan.md).
- **Another robot starts over** (Bill, 2026-12-22). A new export of the same robot keeps the choices. It is the same robot if the assembly has the same name and at least half of the moving mates are the same. The name alone is not enough, because many assemblies are called "Main Assembly".
- **The last result stays within reach** (Bill, 2026-12-22). **Change the settings** shows the steps, and **Back to the result** returns to the downloads until the next build starts.

`inspect_cmd.mechanisms` gives the facts. They are simulator-neutral, so cad2yaps uses them too.

## Shared files

`theme.css`, `mechanisms.js` and `fonts/` in `app_static/` are the same files as in cad2yaps's `web/`. A change to one copy goes in both. What only cad2ascope needs is in `style.css`.

The fonts, Prompt and Lexend, are the ones in the team's Brand Standard. They are in the package, because the app works offline and school networks can block font hosts. Their license is the SIL Open Font License.

## Pictures

- The picture at the top of the result is a still image from `render.py`, like the previews. The turntable is part of the scene, so it is in the right perspective. It touches the robot's lowest point. It is only for the page, so it is not in the zip and not in a robot repo.
- A program drew `cover.svg`. The Brand Standard doesn't allow artificially generated graphics. Bill chose to publish with it (2026-12-22). A student's drawing can replace the file, and nothing else has to change.
- The team logo is left out (Bill, 2026-12-22).
- A 3D view that the student can turn was left out of this version. Still images came first (Bill, 2026-12-22).
