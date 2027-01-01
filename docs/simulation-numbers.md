# Use your CAD's numbers in a WPILib simulation

WPILib can simulate an arm (`SingleJointedArmSim`) or an elevator (`ElevatorSim`), so you can test robot code without a robot. Both need numbers about your mechanism. cad2ascope works some of them out from your CAD. This page shows which number goes where, and which ones you have to find yourself.

It is for WPILib 2027, and for code that you write yourself, such as the simulation version of an AdvantageKit IO class.

## 1. Get the numbers from cad2ascope

Build your robot on the [cad2ascope page](../templates/robot-repo/docs/robot-model/P6-check-in-browser.md). Under **Robot numbers**, type the robot's real weight. Then open **Numbers for each mechanism**.

Each row counts the mechanism and everything that rides on it.

**First check the weights.** Onshape exports a part with no material at almost no weight, so its numbers can be thousands of times too low. Typing the real weight helps, but then cad2ascope has to guess where that weight is. Give the heavy parts a material in Onshape, or [set their weight](config.md#mass).

## 2. An arm: `SingleJointedArmSim`

These are the inputs, in order:

| Input | What to give it |
| --- | --- |
| `gearbox` | The motors. You choose these. `DCMotor.getKrakenX60(2)` means two Kraken X60s. |
| `gearing` | How many times the motor turns for one turn of the arm. Get this from your gearbox design. |
| `j` | **Inertia about the pivot**, from the page, in kg·m². |
| `armLength` | 1.5 × **Inertia about the pivot** ÷ (**Moving mass** × **Pivot to balance point**), in meters. See the warning below. |
| `minAngleRads`, `maxAngleRads` | The arm's limits, in radians. 0 is level. |
| `simulateGravity` | `true`, unless the arm rides on another part that turns (part 4). |
| `startingAngleRads` | Where the arm starts, in radians. 0 is level. |

> **`armLength` is not the "Pivot to balance point" number, and it is usually not the arm's real length.** WPILib uses it only to work out gravity, and it treats the arm as an even bar. The formula gives the length of the even bar that gravity pulls the same way as your arm. With the "Pivot to balance point" number there instead, gravity comes out about twice as strong in the example below.

**Where zero is:** in the simulation, 0 is when the arm's balance point is level with the pivot, and up is positive. That is usually when the arm looks level. If your robot code has a different zero, add the difference when you go from one to the other. The page's **Travel** column counts from the pose in your CAD export, so it may need the same change.

**Example, with made-up numbers.** The page says 4.00 kg, 0.300 m and 0.500 kg·m². The arm has one Kraken X60 and a 50:1 reduction.

- `j` is 0.500.
- `armLength` is 1.5 × 0.500 ÷ (4.00 × 0.300) = **0.625**.

## 3. An elevator: `ElevatorSim`

| Input | What to give it |
| --- | --- |
| `gearbox` | The motors, as for an arm. |
| `gearing` | How many times the motor turns for one turn of the drum or sprocket. |
| `carriageMass` | **Moving mass**, from the page, in kg. For two stages, see below. |
| `drumRadius` | How far the top of the elevator moves in one turn of the drum, divided by 2π, in meters. With one stage, this is the drum's real radius. |
| `minHeight`, `maxHeight` | The lowest and highest position, in meters. |
| `simulateGravity` | `true` for an elevator that goes straight up. For a tilted one, see part 4. |
| `startingHeight` | Where it starts, in meters. |

**Two stages that move together** (the top part goes twice as far as the first stage):

- **Mass:** the page has a row for each stage. Use the number halfway between the two. The first stage moves only half as far, so only half of its weight counts.
- **Drum radius:** if the motor pulls the first stage, the top moves twice as far as the chain or rope. So use twice the drum's real radius.
- **Position:** the height is how far the top moves, not how far the first stage moves.

**Example, with made-up numbers.** The page says 6.00 kg for the first stage's row and 4.00 kg for the top's row. The motor is one Kraken X60 with a 10:1 reduction. It pulls the first stage with a drum that has a 0.020 m radius.

- `carriageMass` is halfway between 6.00 and 4.00: **5.00**.
- `drumRadius` is 2 × 0.020 = **0.040**.

This makes gravity right. The simulated elevator speeds up a little more slowly than a real one, because the first stage moves at half speed. WPILib's class has no input for that. The heavier the first stage is, the bigger the difference.

## 4. A mechanism that rides on one that turns

Examples are an elevator on a pivot, or a wrist on an arm. WPILib's classes don't know that the part below them has tilted. `ElevatorSim` always pulls the elevator straight back along its track, even when the track is level.

To fix this:

1. Set `simulateGravity` to `false`.
2. Work out the volts that hold the mechanism still when gravity pulls hardest: an elevator straight up, or a wrist level. Part 5 shows how.
3. In every loop, take away the part of those volts that gravity uses up now, and give the rest to the simulation:
   - **Elevator:** motor volts − holding volts × sin(angle of the track from level)
   - **Wrist:** motor volts − holding volts × cos(angle of the wrist **from the floor**)

With gravity off, `getMotorCurrent()` leaves out the current that holds the mechanism up.

**The pivot changes too.** When an elevator moves out, its pivot gets harder to turn and harder to hold. On our test robot, the inertia about the pivot went from 1.06 to 5.58 kg·m², and the volts to hold it level went up from 0.35 to 0.81 with the same motors. One `SingleJointedArmSim` has one fixed inertia, so it can't be right for both.

- **Get both sets of numbers.** The page shows the robot in the pose that you exported. Export a second zip with the elevator all the way out, and build that on the page too. Don't put the second zip in your robot repo.
- **Test your code with each set.** Check that the arm gets there with the elevator out, and that it doesn't shake with the elevator in.

## 5. Check it: does it hold still?

Work out by hand how much the motors need to hold the mechanism still. `gearbox` is the `DCMotor` that you gave the simulation, and it has the values `Kt` and `R`.

1. **Turning force** at the arm or drum, in N·m:
   - Arm, when level: moving mass × 9.8 × pivot to balance point
   - Elevator, straight up: `carriageMass` × 9.8 × `drumRadius`
2. **Amps** = turning force ÷ (`gearing` × `gearbox.Kt`). This is for all the motors together.
3. **Volts** = amps × `gearbox.R`

For the two examples:

| | Turning force | Amps | Volts |
| --- | --- | --- | --- |
| Arm | 4.00 × 9.8 × 0.300 = 11.76 N·m | 12.3 A | 0.39 V |
| Elevator | 5.00 × 9.8 × 0.040 = 1.96 N·m | 10.3 A | 0.33 V |

Now start the simulation with the arm level, or the elevator halfway up. Give it those volts for one second with `setInputVoltage`:

- **It stays almost still:** gravity is right.
- **It falls or climbs:** check `armLength` or `drumRadius` first, and then the mass and the gearing.

If the elevator rides on a pivot, do this check twice for the pivot, with the elevator in and out.

These are starting values. WPILib leaves out friction, and CAD leaves out wiring. When the real robot works, compare the volts that it needs to hold still, and change your numbers to match.
