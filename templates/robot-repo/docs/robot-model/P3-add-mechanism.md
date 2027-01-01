# P3. Add or remove a mechanism

**Who:** a CAD student and a programmer together. **When:** a moving part is added, removed or renamed. **Time:** about 15 minutes.

When you add or remove a moving mechanism, the robot code must send a different list of signals to the model. The build fails on purpose until the code is updated. This way, nobody forgets to connect the new mechanism in the code.

1. **CAD student:** add or rename the mate. It must be a Revolute or Slider mate named `j_…`, with limits (P1, step A4). Put the robot at `ascope_zero`.
2. **Programmer:** in `cad/advantagescope.yaml`, add the joint under `joints` and its signal under `signals`, or remove both. Commit the change to a new branch.
3. **CAD student:** do [P2](P2-update-model.md), and upload the zip to the same branch. The first line of the report says **Robot code changes needed** and names the signal. The workflow's `./gradlew test` step fails. This is expected.
4. **Programmer:** pull that branch. Add `visualizer.set(Signal.NEW_NAME, positionInMetersOrRadians)` next to the calls for the other mechanisms. With Commands v2, that is in `periodic()` of the subsystem that owns the mechanism. With Commands v3, it is in `robotPeriodic()` in `Robot` (P1, step B6). For a removed signal, delete the call. Push to the same branch.
5. When `./gradlew test` passes, open a pull request from the branch, ask for a review, and merge it.
