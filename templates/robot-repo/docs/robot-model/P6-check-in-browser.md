# P6. Check an export in the browser

**Who:** any student, including on a district MacBook. **When:** before uploading an export (P2), or any time you want a quick look at the CAD. **Time:** about a minute; the first check also downloads Python, about 40 MB.

The check page builds the AdvantageScope model, the preview images and the report from an Onshape export, inside your browser. The export is never uploaded anywhere. It needs no GitHub account and installs nothing.

Open **https://cad2ascope.pages.dev** in Chrome, Edge, Safari or Firefox. (The same page is at https://frc1076.github.io/cad2ascope for computers that can reach it; the district network blocks that address.)

1. **Export from Onshape** as in P2 step 1: configuration `AdvantageScope`, Named Position `ascope_zero`, **URDF**, **GLTF**, **Coarse**. Keep the zip in your Downloads.
2. **Pick the robot's config:**
   - **A robot from the list**, if your robot is there. The page reads the config from the robot repo on GitHub, and the report says what changed since the model the robot code uses now.
   - **Upload a config file**: the robot repo's `cad/advantagescope.yaml`.
   - **New robot: make a config from the export**, for a robot with no repo or config yet. Type the robot's name (for example `2027 Robot`). Every mate named `j_…` moves.
3. **Choose the export zip**, or drag it onto the page, and click **Check the export**. Keep the tab open and in front while it works: a background tab runs slower. A big robot can take a few minutes.
4. **Read the result** the way P2 step 4 says: the preview images, the zero-pose check (it should say pass), the warnings, and the full report. If the check stops, the red box says what to fix; look the message up in [P5](P5-troubleshooting.md), fix it in Onshape, export again, and check again.
5. **To look at it in AdvantageScope** (on a computer that has it, not a district MacBook), click **Download the model (zip)** and unzip it. In AdvantageScope choose **App > Use Custom Assets Folder** and pick the `advantagescope` folder from the zip. Then follow P4 from step 3. The zip also holds the sweep log, so you can watch every mechanism move without robot code (P4, "the sweep log").
6. **For a new robot**, click **Download the config** and give it to the software lead. They edit its signals and ratios and commit it to the robot repo as `cad/advantagescope.yaml` (P1).

**What the page does not do.** It writes no robot code and changes nothing on GitHub. Its model is for viewing only: the robot code always uses the model the robot repo's workflow builds from a merged pull request (P2). To change that model, do P2.

**Tips.**

- The page has a **Try a small sample robot** link, to see what a check looks like before you have an export.
- If the page says the browser ran out of memory, export again at **Coarse**, close other tabs, and try again. On a team laptop, `cad2ascope app` does the same check without the browser's memory limit.
- The position boxes under the sweep log move the robot on the field for the sweep log only. Driving with a gamepad needs `cad2ascope app` on a laptop (P4).
