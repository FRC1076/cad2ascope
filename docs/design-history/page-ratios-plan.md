# Plan: set ratios on the page

> **Historical record.** First written on 2026-12-22, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: asked for by Bill on 2026-12-22, and built the same day. It replaces "No ratios on the page" in [link-mechanisms-plan.md](link-mechanisms-plan.md).

## Why

A two-stage elevator needs a ratio of 0.5 on each stage if the robot code sends the height of the carriage. Without a ratio, a student had to download the config, edit the YAML and upload it again.

## What it does

The page never says "ratio" and asks for things a student can see on the robot.

- **Stages are a question.** "Does one motor move both stages at the same time?" **Yes** gives the stages one signal, which is the whole distance, and divides it between them. The signal gets the name the stages share, such as `elevator`.
- **A mate that follows another has a number box**: how many times as far it moves.

## Choices

- **Stages are found by how they ride, not by name.** They are slides in one line, each riding on the last. A slide that rides on an elevator but points another way is not a stage. Where two slides ride on the same stage, the line ends there. Copies that already have a question are left out, so no mate has two.
- **Nothing changes without an answer**, even when an Onshape relation already links the stages. The relation says that they move together. It does not say whether the robot code sends the height of one stage or of all of them.
- **A stage that points the other way in Onshape is reversed** by **Yes**. Otherwise it would go down while the others go up.
- **The number is always above 0.** **Reverse** sets the direction. A relation with a ratio below 0 shows as **Reverse**.
- **Stages that move one after another can't be described**, because a ratio is constant. The question says to choose **No** for them.
- **Gearing between a motor and its mechanism is not on the page.** It belongs in the robot code, which sends meters and radians.

## Also fixed

When one Onshape relation followed another, `init` wrote only the last ratio. It now multiplies them. The build already warned about the difference.

## Where the code is

`inspect_cmd._stages` finds the stages, and `init_text(links=…)` takes a `ratio` for each mate. `mechanisms.js` has the controls, behind its `ratios` option. cad2yaps has the same file with the option off, because the cad2ascope release that it runs does not know ratios. `tests/test_mechanisms_page.py` clicks the list in Node and builds from its choices.
