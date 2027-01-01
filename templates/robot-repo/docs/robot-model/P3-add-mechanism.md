# P3. Add or remove a mechanism

**Who:** a CAD student and a programmer together. **When:** a moving part is added, removed or renamed. **Time:** about 15 minutes.

When you add or remove a moving mechanism, the robot code must send a different list of signals to the model. The build fails on purpose until the code is updated. This way, nobody forgets to connect the new mechanism in the code.

1. **CAD student:** add or rename the mate. It must be a Revolute or Slider mate named `j_…`, with limits (P1, step A4). Put the robot at `ascope_zero`.
2. **Programmer:** in `cad/advantagescope.yaml`, add the joint under `joints` and its signal under `signals`, or remove both. Set the code's zero and direction as shown below. Commit the change to a new branch.
3. **CAD student:** do [P2](P2-update-model.md), and upload the zip to the same branch. The first line of the report says **Robot code changes needed** and names the signal. The workflow's `./gradlew test` step fails. This is expected.
4. **Programmer:** pull that branch. Send the mechanism's position to the model, as shown in the next section. For a removed signal, delete its calls. Push to the same branch.
5. When `./gradlew test` passes, open a pull request from the branch, ask for a review, and merge it.

## Where the calls go in the robot code

There are two calls. Both take meters or radians:

- `visualizer.set(Signal.NAME, position)` is where the mechanism is now. The model needs this one.
- `visualizer.setSetpoint(Signal.NAME, goal)` is where you told it to go. It draws the "ghost" robot. You can leave it out. Then the ghost's mechanism stays at the code's zero.

Each call has to run in every robot loop, in the place where your code reads the mechanism's position:

- **With AdvantageKit IO classes:** put both calls right after that mechanism's `Logger.processInputs(...)` line, and send the position from the inputs. Then the model also moves in log replay.
- **Commands v2:** that place is `periodic()` in the mechanism's subsystem.
- **Commands v3:** a `Mechanism` has no `periodic()` that runs by itself. Write a method that reads the inputs, and give it to the scheduler in the mechanism's constructor. Call the method anything you like:

  ```java
  Scheduler.getDefault().addPeriodic(this::periodic);
  ```

  Make the mechanism in `Robot`, not in an opmode. Otherwise this method stops when the opmode ends. If your mechanism has no such method, put the calls in `robotPeriodic()` in `Robot`, above the line that runs the scheduler.

Don't put `visualizer.set` inside a command, because then the model stops when the command ends.

There is only one `RobotVisualizer`. Make it in `Robot` (or in `RobotContainer` with Commands v2), before the mechanisms, and pass it to each one's constructor.

## Match the code's zero and direction to the CAD's

The CAD's zero is the pose that the robot was exported in, `ascope_zero`. Your code can have a different zero, or count the other way. Work these out for each mechanism:

1. **Zero:** picture the real mechanism in the `ascope_zero` pose. What position would your code report there? That number is the joint's `zero_offset_deg` (in degrees) or `zero_offset_m`. If it's 0, leave the setting out. For example, the CAD was exported with the arm level, and your code calls straight up 0 and level -90 degrees. Then write `zero_offset_deg: -90`.
2. **Direction:** when your code's number goes up, which way does the real mechanism move? If the model moves the other way, add `direction: -1`. This doesn't change the number from step 1.
3. **Two joints on one signal**, such as a two-stage elevator: use the same `direction` and `zero_offset_m` on both, unless one of them moves the opposite way in the CAD.
4. **An arm on an arm:** the model needs the angle from the part that carries the mechanism, not from the floor. If your code measures a wrist from the floor, take away the angle of the arm that it sits on.

**To check it,** build the model and open `RobotModel.java`. Near the top, each signal has the lowest and highest position that the CAD allows, in radians or meters:

```java
PIVOT(-0.10471975512, 1.60570291183),
```

This pivot goes from -6 to 92 degrees. Compare the two numbers with the limits in your robot code. If they look like -92 to 6, the direction is backwards. If both are off by the same amount, the zero is wrong. Then run the robot code in simulation, move the mechanism a little, and check that the model moves the right way.

## When each mechanism is on its own branch

- **First, put the model on `main` with every joint and signal in it.** Start the other branches from there. Then no branch has to change `cad/advantagescope.yaml` or `RobotModel.java`.
- **A branch with only one mechanism still builds and runs.** A mechanism that has no code yet stays at its code's zero, and it still rides along on the part that carries it.
- **The calls for a mechanism go in its own file**, so they don't conflict when you merge. The lines that make the mechanisms are all in `Robot`, so Git may ask you to fix a conflict there. Keep the lines from both branches.
