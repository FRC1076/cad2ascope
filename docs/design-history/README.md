# Design history

These files record how cad2ascope was designed and built, from November to December 2026. Each one describes the plan or the findings at the time it was written. Later work changed many details, so these files may not match how cad2ascope works now. They are kept because the code's comments point to them for the reasons behind a design choice.

For current documentation, see [docs/README.md](../README.md).

## The original plan and the build phases

| File | What it records |
| --- | --- |
| [HANDOFF.md](HANDOFF.md) | The starting package: what was prepared before the build began. |
| [KICKOFF.md](KICKOFF.md) | The first prompt given to Claude Code to start the build. |
| [PLAN.md](PLAN.md) | The full implementation plan, with notes on what changed in each phase. It is frozen: new design work gets its own note in this folder. |
| [PHASE0-CHECKLIST.md](PHASE0-CHECKLIST.md) | The questions the first phase had to answer before any code was written. |
| [phase0-findings.md](phase0-findings.md) | What Onshape's URDF export and AdvantageScope's source code actually do. Most design choices rest on it. |
| [phase2-results.md](phase2-results.md) | How the 3D meshes are simplified, with measurements on real robots. |
| [phase3-notes.md](phase3-notes.md) | How the generated Java code was designed and tested. |
| [phase4-notes.md](phase4-notes.md) | Exporting through the Onshape API. This route is set aside for now. |
| [phase5-notes.md](phase5-notes.md) | The GitHub Actions workflow in the robot repo. |

## Feature plans

| File | What it records |
| --- | --- |
| [local-app-plan.md](local-app-plan.md) | `cad2ascope app`, the page that builds a model on a laptop. |
| [drop-form-plan.md](drop-form-plan.md) and [drop-form-student-view.md](drop-form-student-view.md) | A Google Form for uploading exports. It was planned but not built. |
| [web-preview-plan.md](web-preview-plan.md) | The browser version at cad2ascope.pages.dev. |
| [origin-flip-plan.md](origin-flip-plan.md) | Turning an upside-down `ascope_origin` connector right side up. |
| [sweep-log-plan.md](sweep-log-plan.md) | The sweep log, which moves every mechanism in AdvantageScope with no robot code. |
| [drive-plan.md](drive-plan.md) | `cad2ascope drive`, which drives the model with a gamepad. |
| [link-mechanisms-plan.md](link-mechanisms-plan.md) | Linking mates that move together on the page, before it makes a config. |
| [new-look-plan.md](new-look-plan.md) | The look the cad2 tools share, and the page's list of mechanisms. |
| [page-ratios-plan.md](page-ratios-plan.md) | Setting ratios on the page, with a question for the stages of an elevator. |
| [mass-plan.md](mass-plan.md) | Mass and inertia in `manifest.json`, for simulators. |
| [wheels-plan.md](wheels-plan.md) | The wheels' height and positions in `manifest.json`, for simulators. |
| [reach-plan.md](reach-plan.md) | How far the robot reaches past its frame and how tall it gets, on the page. |
| [crash-check-plan.md](crash-check-plan.md) | Whether a mechanism runs into another part, on the page. |
| [detail-limit-plan.md](detail-limit-plan.md) | A higher triangle limit, so tubes stay flat, and the full quality option. |
| [robot-numbers-plan.md](robot-numbers-plan.md) | Mass and inertia on the page, to copy into PathPlanner, Choreo and WPILib simulation. |
| [elastic-plan.md](elastic-plan.md) | A first Elastic dashboard for the robot, and the code that fills it. |
| [camera-link-plan.md](camera-link-plan.md) | A link that opens frc-camera-pose with the robot's cameras placed. |
| [usage-totals-plan.md](usage-totals-plan.md) | Totals of how the web page gets used, and the switch that turns them off. |
| [misplaced-parts-plan.md](misplaced-parts-plan.md) | A warning for subassemblies that the export puts in the wrong place. |
| [part-weights-plan.md](part-weights-plan.md) | Weights for library parts, whose mass the export can lose. |
| [moved-twice-plan.md](moved-twice-plan.md) | Putting back subassemblies that Onshape's export moves twice. |
| [connectors-plan.md](connectors-plan.md) | Putting back mate connectors that Onshape's export leaves off their part. |
| [simulation-numbers-notes.md](simulation-numbers-notes.md) | Which of the page's numbers WPILib's arm and elevator simulations need, and how far off the wrong ones are. |
| [commands-v3-plan.md](commands-v3-plan.md) | Robot code for WPILib's Commands v3, and how cad2ascope picks the version. |
| [vision-template-notes.md](vision-template-notes.md) | AdvantageKit's 2027 vision template: what was tested, and why generated Java is marked for code formatters. |
| [windows-drive-crash.md](windows-drive-crash.md) | Why the drive crashed on some Windows computers, and the fix. |
| [colors-plan.md](colors-plan.md) | Why colors looked faded in AdvantageScope, and the fix. |
| [camera-rule-plan.md](camera-rule-plan.md) | Camera connectors that need no turning, and warnings for cameras that point the wrong way. |
| [ftc-plan.md](ftc-plan.md) | Support for FTC robots. |
| [wpilib-2027-plan.md](wpilib-2027-plan.md) | WPILib 2027 and Systemcore: the field position measured from the center, and what else changes. |
| [systemcore-cameras-plan.md](systemcore-cameras-plan.md) | Camera poses for Systemcore's built-in vision. |
