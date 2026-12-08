# P2. Update the model

**Who:** any student. **When:** whenever the robot changes in Onshape. **Time:** about 2 minutes of clicks, then about 5 minutes of waiting.

You export the robot from Onshape yourself and upload the zip to GitHub. No API key is needed.

1. **Export from Onshape.** Select the `AdvantageScope` configuration and the `ascope_zero` Named Position. Right-click the assembly tab and choose **Export**. Pick **URDF**, geometry **GLTF**, resolution **Coarse**, leave "Export rigid subassemblies as a single link" **off**, and download the zip.
   To see the previews and report first, without GitHub, check the zip in the browser ([P6](P6-check-in-browser.md)).
2. **Upload it to a branch.** On GitHub, make a new branch, open `cad/drops/`, and choose **Add file > Upload files**. Upload the zip (exactly one) and commit it to your branch. GitHub's upload page takes files up to 25 MB. If your zip is bigger, check that you picked **Coarse**; if it still is, ask a programmer to commit it with git, which takes files up to 100 MB.
3. **Wait for the workflow.** It runs by itself. When it finishes, it has replaced your zip with the new model on your branch. The report is on the run's summary page in **Actions**.
4. **Read the report** from the top:
   - If the first line says **Robot code changes needed**, a mechanism was added or removed. Do [P3](P3-add-mechanism.md).
   - Look at the preview images. Every mechanism should be attached and in the right place.
   - Check that the **zero-pose check** says Pass.
   - Read the camera table. Any camera that moved needs a look from the vision lead.
   - Read the warnings.
   - If it says `ascope_origin`'s Z axis pointed down, that's fine; cad2ascope turned it over. The X arrow must still point to the front.
5. **Open a pull request** from your branch and ask the software lead or a mentor to review and merge. Nothing merges by itself.

If the run fails, open it in **Actions**, find the step marked with a red X, and look up the message in [P5](P5-troubleshooting.md).

A route that exports straight from Onshape with an API key, with no download, is built into the tool but set aside for now.
