# cad2ascope documentation

cad2ascope is a tool for creating AdvantageScope-compatible robot models from an Onshape robot assembly. Start with the [README](../README.md) at the top of the repo: it says what cad2ascope makes and gives three ways to use it.

## For teams that use cad2ascope

- **[Student procedures](../templates/robot-repo/docs/robot-model/README.md)** (P1 to P7): step-by-step pages for every task, from preparing the Onshape assembly to seeing the model move in AdvantageScope. Teams copy them into their robot repo's `docs/` folder. [Printable one-page versions](../templates/robot-repo/docs/robot-model/lab-sheets.html) are there too.
- **[The robot config](config.md)**: every setting in `cad/advantagescope.yaml`.
- **[Cameras in AdvantageKit's vision template](vision-template.md)**: how to use the camera positions from your CAD with PhotonVision or Limelight in 2027.
- **[Numbers for WPILib's simulation classes](simulation-numbers.md)**: how to use your CAD's weights and inertia to simulate an arm or an elevator in 2027.
- **[Troubleshooting](../templates/robot-repo/docs/robot-model/P5-troubleshooting.md)**: what each message means and how to fix it.
- **[The workflow template](../templates/robot-repo/.github/workflows/update-robot-model.yml)**: the GitHub Actions workflow that updates the model in a robot repo.

## For people who work on cad2ascope

- **[CLAUDE.md](../CLAUDE.md)**: how the code is laid out, the rules it follows, how to test it, and how to make a release.
- **[Maintainer documents](maintainers/README.md)**: open decisions, FRC Team 1076's pilot checklist, and how the web page is published.
- **[spec/](../spec/)**: the config schema, an example config, and a summary of AdvantageScope's model format.
- **[Design history](design-history/README.md)**: the plans and notes from when cad2ascope was built. They record why the design is the way it is, but they may not match how cad2ascope works now.
