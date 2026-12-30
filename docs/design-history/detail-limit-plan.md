# Plan: a higher triangle limit, and full quality

> **Historical record.** First written on 2026-12-30, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: asked for by Bill on 2026-12-30, and built the same day.

## Why

Frame tubes came out dented. A tube with rows of holes needs many triangles: a 28 inch tube on the 1076 Demo Robot has 16,432 in a Coarse export. At the old limit of 300,000 for the robot, each part could have at most 1,510.

A Medium export makes this worse. The same tube then has 31,048 triangles, and more parts share the same limit, so each part gets only 1,213.

## What changed

- The default `mesh.triangle_budget` is 500,000, in the code and in the configs that cad2ascope makes.
- **Export at full quality** on the page, and `--full-quality` for `init`, `build` and `run`, raise the limit to 800,000. They never lower a config's own limit. A config made with the option says 800,000, so the robot repo's workflow builds the same model.
- A config that already names a limit keeps it. Configs made by 0.9.0 or older say 300,000.
- The instructions still say Coarse.

## Measured on the Demo Robot (Coarse export, Apple M5)

| Limit | Most triangles per part | Model files | Tubes |
| --- | --- | --- | --- |
| 300,000 | 1,510 | 11.8 MB | Dented |
| 500,000 | 3,283 | 19.1 MB | Flat |
| 800,000 | 12,107 | 29.2 MB | Flat, with every small hole |

In AdvantageScope 27.0.0-beta-1, all three moved at 60 frames a second. Nobody has tried them on a slower laptop.
