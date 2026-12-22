# Plan: weights for library parts

> **Historical record.** First written on 2026-12-22, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: implemented 2026-12-22 on the `part-masses` branch. It adds to [mass-plan.md](mass-plan.md).

## Why

`report.md` told students to fix a part that weighs almost nothing with Assign material. For most of those parts they can't: motors, the battery and the electronics come from a shared library such as FRCDesignLib, and Onshape locks the properties of a linked part.

The library is not always missing the weight. Onshape shows the library's Kraken X60 with a mass override of 1.2 lb, but every one of the 27 Krakens in our three exports has a density of 1.0 kg/m³, the same as a part with no material. So a mass override does not always reach the URDF. This partly answers the open question in mass-plan.md.

It is not known why some do. In the 2025 robot, 8 NEO motors export at exactly 0.94 kg, which looks like a value someone typed. That is also the wrong value: REV lists 0.938 **lb** (0.425 kg). So filling in missing weights is not enough, and a known weight has to replace the export's.

## What it does

1. `mass.parts` in the config sets the weight of parts by name. This is for anything a team weighs itself.
2. `data/part-weights.yaml` has the published weights of common FRC parts. The config wins over it, and `mass.known_parts: false` turns it off.
3. Anything else keeps the export's mass, and `report.md` still lists the parts that weigh almost nothing.

A new weight keeps the part's center of mass and scales its inertia, because the export worked both out from the part's shape. A part with no usable `<inertial>` gets the inertia of a solid box of its size.

## Choices

- **A weight must have a unit.** The NEO shows why: a bare `0.94` can be read as pounds or kilograms.
- **The built-in list matches whole names, not wildcards.** `kraken_x60*` would also match the Kraken's back cap. Only names seen in a real export are listed, because a guessed name could match the wrong part and nobody would notice.
- **Every built-in weight has a link to the page it came from.** Parts with no published weight, or one we could not read at its source, are left out: the 120 A breaker, the signal lights, the CANcoder and the WCP encoder. So is the CANrange, whose published weight does not include its case.
- **A weight of 0 is allowed.** It takes out a helper part, such as an origin cube, that is not on the real robot.
- **These weights are not warnings.** Most users only want the AdvantageScope model.

## Not done

- Bumper foam, wiring and unnamed parts (`part_14`) are not in the list. `cad2yaps --robot-mass` spreads the rest of the robot's measured weight over them.
