# Robot model procedures

These pages explain how students make and use the robot's 3D model for AdvantageScope. The model comes from the Onshape main assembly. [cad2ascope](https://github.com/FRC1076/cad2ascope), a tool for creating AdvantageScope-compatible robot models, builds it. Each page covers one task. For printable one-page versions, open [lab-sheets.html](lab-sheets.html) in a browser and print it.

| Procedure | Who | How often | Time |
| --- | --- | --- | --- |
| [P1. Season setup](P1-season-setup.md) | CAD leads with a programmer | once per robot | about 1 hour |
| [P2. Update the model](P2-update-model.md) | any student | whenever the CAD changes | about 2 minutes of clicks |
| [P3. Add or remove a mechanism](P3-add-mechanism.md) | a CAD student and a programmer together | when a moving part is added or removed | 15 minutes |
| [P4. View the robot in AdvantageScope](P4-view-model.md) | anyone with AdvantageScope | any time | 5 minutes the first time |
| [P5. Troubleshooting](P5-troubleshooting.md) | whoever has the problem | as needed | |
| [P6. Build a model in the browser](P6-check-in-browser.md) | any student, on any computer | before P2, or any time | about a minute |
| [P7. See the robot model in AdvantageScope](P7-see-model-in-advantagescope.md) | anyone with AdvantageScope | after P6, P2 or a build on a laptop | about 10 minutes the first time |

These files and folders in the robot repo belong to the model:

- `cad/advantagescope.yaml`: the settings. They say which mates move, what the signals are called, how detailed the model is, and where the cameras are.
- `cad/drops/`: upload an Onshape export zip here to update the model (P2).
- `assets/advantagescope/Robot_*/`: the model that AdvantageScope loads. cad2ascope writes it; do not edit it.
- `src/main/java/frc/robot/generated/RobotModel.java` and its test: cad2ascope writes these; do not edit them.
- `src/main/java/frc/robot/visualization/`: `RobotVisualizer` and `SweepRobotModel`. cad2ascope writes them once, for Commands v2 or Commands v3, and then your programmers own them.
