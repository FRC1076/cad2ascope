# P2. Update the model

**Who:** any student. **When:** whenever the robot changes in Onshape. **Time:** about 2 minutes of clicks, then about 5 minutes of waiting.

This procedure updates the robot's AdvantageScope model in the robot repo. You export the robot from Onshape and upload the zip to GitHub. A GitHub Actions workflow then builds the new model with cad2ascope. No API key is needed.

1. **Export from Onshape.** Select the `AdvantageScope` configuration and the `ascope_zero` Named Position. Right-click the assembly tab and choose **Export**. Pick **URDF**, geometry **GLTF** and resolution **Coarse**. Leave "Export rigid subassemblies as a single link" **off**. Download the zip.
   To see the preview images and report before you use GitHub, build the model in the browser first ([P6](P6-check-in-browser.md)).
2. **Upload the zip to a branch.** On GitHub, make a new branch and open `cad/drops/`. Choose **Add file > Upload files**. Upload the zip (exactly one) and commit it to your branch. GitHub's upload page takes files up to 25 MB. If your zip is bigger, make sure that you picked **Coarse**. If it is still too big, ask a programmer to commit it with git, which takes files up to 100 MB.
3. **Wait for the workflow.** It starts by itself. When it finishes, it has replaced your zip with the new model on your branch. The report is on the run's summary page, under **Actions**.
4. **Read the report** from the top:
   - If the first line says **Robot code changes needed**, a mechanism was added or removed. Do [P3](P3-add-mechanism.md).
   - Look at the preview images. Every mechanism must be attached and in the right place.
   - Make sure that the **zero-pose check** says Pass. This check makes sure that no part jumps when the robot code starts.
   - Read the camera table. If a camera moved, ask whoever owns the cameras to look at it.
   - Read the warnings.
   - If the report says that the Z axis of `ascope_origin` pointed down, that is fine, because cad2ascope turned it over. The X arrow must still point to the front.
5. **Open a pull request** from your branch. Ask whoever owns the robot code or a mentor to review it and merge it. Nothing merges by itself.

If the run fails, open it under **Actions** and find the step with a red X. Then look up its message in [P5](P5-troubleshooting.md).

cad2ascope can also export straight from Onshape with an API key, with no download. That route is set aside for now.
