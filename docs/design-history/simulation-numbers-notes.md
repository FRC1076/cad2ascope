# Notes: the CAD's numbers in WPILib's simulation classes

> **Historical record.** First written on 2027-01-01, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

[simulation-numbers.md](../simulation-numbers.md) tells students which of the page's numbers go into `SingleJointedArmSim` and `ElevatorSim`. This note records why, and how it was checked.

## What WPILib's classes do (2027.1-1.0-beta, read and run)

- **`SingleJointedArmSim`** uses `j` for the motor's push, and only `armLength` for gravity: the arm speeds up by 1.5 × 9.8 × cos(angle) ÷ `armLength`, for any `j`. A real arm speeds up by m × 9.8 × r × cos(angle) ÷ J. They are equal when `armLength` is 1.5 J ÷ (m r).
- **`ElevatorSim`** always pulls down at 9.8 m/s² along the track. It has no angle.
- **`getMotorCurrent()`** is the total for all the motors.

For two stages that move together, with a top of mass T (and everything on it) and a first stage of mass S, gravity needs T + S/2, which is halfway between the page's two rows. Speeding up needs T + S/4. One mass can't be both, and holding still is what students can check.

## How far off each one is

The full physics was worked out from the `pivot_elevator` test robot's URDF, with its own code for mass, inertia and gravity. WPILib's classes were run with the page's numbers. Differences are from the full physics.

| Input | Volts to hold still | Speeding up |
| --- | --- | --- |
| Arm, `armLength` from the formula, 0 at the balance point | under 0.1% | under 0.1% |
| Arm, 0 when the arm looks level (balance point 1 to 3 degrees lower) | under 0.1% level, 2% to 5% at 45 degrees, 11% to 23% at 80 degrees | 0.3% |
| Arm, `armLength` = pivot to balance point | 94% to 121% too high | 7% to 17% too low |
| Arm, `armLength` = the real length | 3% to 21% too low | up to 3% too high |
| Pivot with the numbers for the elevator in, when it is out | 57% too low | 5.7 times as fast |
| Pivot with the numbers for the elevator out, when it is in | 135% too high | 83% too low |
| Elevator, halfway mass and twice the drum radius | under 0.1% | 22% too low |
| Elevator, first stage's row | 45% too high | 48% too low |
| Elevator, top's row | 45% too low | 43% too high |
| Elevator, the real drum radius | 50% too low | 59% too high |
| Elevator tilted to 45 degrees, gravity left on | 41% too high | 23% too low |
| The same, with the guide's part 4 | under 0.1% | 22% too low |
| Wrist, its own angle when its pivot is at 60 degrees | 4.3 times as high | 4% too low |
| The same, with the angle from the floor | under 0.1% | under 0.1% |

The test robot is light and its motors are strong, so the "speeding up" numbers say little about a real robot. They compare the two calculations at the same volts.

**A second export gives the right numbers.** The test robot exported with the elevator out gave 5.576 kg·m² on the page, the same as the full physics.

**Not in the guide:** mechanisms also push on each other while they move. With the pivot at 1 radian per second and the elevator at 1 m/s, that adds about 14% to the pivot's gravity load. Friction and the motors' own inertia are left out too.

`tests/test_simulation_guide.py` checks the guide's formulas and its two examples against WPILib's classes and the test robot.
