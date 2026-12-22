# Plan: link mechanisms on the page before the config is made

> **Historical record.** First written on 2026-12-21, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: asked for by Bill on 2026-12-21, and built the same day.

## Why

For a new robot, the page made a config in which every `j_` mate had its own signal. A robot with an intake of eight wheels got eight signals, eight `Signal` constants in the Java, and a sweep log that turned one wheel at a time for 32 seconds. Joints on one signal have always moved together, but the student had to download the config, edit the YAML, and upload it again.

## What it does

After the student chooses an export with **New robot** picked, the page reads its mates and shows a third step, **Moving parts**. The step has one row for each `j_` mate that can move:

- **Moves with**: on its own, or with another mate. Linked mates share the other mate's signal.
- **Reverse**: writes `direction: -1` for that mate.

The step is optional. The page does not wait for it: a build started before the list appears gives the same config as before.

## Choices

- **"Moves with another mate", not named groups.** The student picks from names they already know, and the signal takes the leading mate's name. Only mates of the same kind are offered, because one signal has one unit. A mate that follows another is not offered, so there are no chains. When a leading mate joins another one, its followers go with it.
- **Copies are suggested, never linked by default.** Onshape numbers copies `j_wheel`, `j_wheel_1`, `j_wheel_2`, so a button offers to link them. But numbered mates can also be independent, for example the four steering mates of a swerve drive, and a wrong link is harder to notice than a missing one.
- **Stages are not suggested.** If one mate in a numbered group rides on another, the group is probably an elevator's stages, which usually need ratios.
- **No ratios on the page.** The config is still the place for ratios, offsets and signal names.
- **Relations in Onshape come first.** If the export links two mates with a relation, the row starts linked, as `init` already did. A relation between a slide and a turn is now ignored, because one signal cannot be in both meters and radians. Before, it gave a config that could not build.
- **A new export keeps the choices** for mates that are still there, so a student who fixes the CAD does not start over.

## A new warning

Linked mates move only through the range that all of their limits allow. If those ranges do not overlap, which is easy to cause with **Reverse**, the mechanism has no usable range. The build now warns about it and names the mates.

## Where the code is

`inspect_cmd.mechanisms` lists the mates and suggestions, and `inspect_cmd.init_text(links=…)` checks the choices and writes the config. `web.mechanisms` and `POST /api/mechanisms` give the list to the page. The page (`app.js`) is the same in both engines. `cad2ascope init` has no option for it, because someone using the command line can edit the file.
