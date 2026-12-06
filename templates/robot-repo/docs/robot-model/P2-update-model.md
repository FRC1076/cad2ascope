# P2. Update the model

**Who:** any student. **When:** whenever the robot changes in Onshape. **Time:** about 2 minutes of clicks, then about 5 to 10 minutes of waiting.

You export the robot from Onshape yourself and send the zip in. No API key is needed. There are two ways to send it:
- **A. Upload to GitHub**, the usual way, for students with a GitHub account and write access to this repo.
- **B. The robot model form**, an option if your team has one (ask a mentor for the link). You need only your school Google account, no GitHub account.

## Step 1: Export from Onshape

Select the `AdvantageScope` configuration and the `ascope_zero` Named Position. Right-click the assembly tab and choose **Export**. Pick **URDF**, geometry **GLTF**, resolution **Coarse**, leave "Export rigid subassemblies as a single link" **off**, and download the zip. Don't unzip it or rename it.

## Step 2A: Upload it to GitHub

1. On GitHub, make a new branch, open `cad/drops/`, and choose **Add file > Upload files**. Upload the zip (exactly one) and commit it to your branch. GitHub's upload page takes files up to 25 MB. If your zip is bigger, check that you picked **Coarse**; if it still is, use the form, or ask a programmer to commit it with git, which takes files up to 100 MB.
2. **Wait for the workflow.** It runs by itself. When it finishes, it has replaced your zip with the new model on your branch. The report is on the run's summary page in **Actions**.
3. Do step 3 below with the report.
4. **Open a pull request** from your branch and ask the software lead or a mentor to review and merge. Nothing merges by itself.

If the run fails, open it in **Actions**, find the step marked with a red X, and look up the message in [P5](P5-troubleshooting.md).

## Step 2B: Or submit the form

1. Open the form link and sign in with your school account if it asks.
2. **Which robot?** Pick the robot you exported.
3. **What changed?** One line, like "New intake plates, week 4". It becomes the pull request title. **Don't put names in it:** the robot code is public.
4. **Upload the export:** the zip from step 1. Only one file.
5. Click **Submit**. Within a minute you get an email, **"Robot model: export received"**, with a submission number like `#a3f9c1`. Keep it.
   - If instead the email says **"we could not use your file"**, it says why (not a zip, no `.urdf` inside, too big). Fix that and submit again. Nothing was sent to GitHub.
6. About 5 to 10 minutes later you get the result:
   - **"Robot model ready for review"**: open the link to the pull request and do step 3 below. If it looks right, tell the software lead it's ready.
   - **"Robot model: robot code changes needed"**: a `j_` mate was added, removed or renamed. That's expected after a mechanism change. Forward the email to a programmer; they do [P3](P3-add-mechanism.md) on the same pull request.
   - **"Robot model: robot code test failed"**: forward the email to a programmer.
   - **"Robot model: nothing changed"**: the model is the same as the one already in the robot code.
   - **"Robot model: build failed"**: the email quotes the message, which names the mate or part and says what to change in Onshape. Fix it, export again, and submit again. [P5](P5-troubleshooting.md) explains each message.
   - **"something went wrong"** or **"no result"**: not your fault. Tell a mentor and give them the submission number.

A new submission replaces the pull request from the last one, so you can fix and resubmit as often as you need. Wait for each result email before submitting again.

## Step 3: Read the report

The report is the run's summary page (GitHub upload) or the pull request's description (form). Read it from the top:
- If the first line says **Robot code changes needed**, a mechanism was added or removed. Do [P3](P3-add-mechanism.md).
- Look at the preview images. Every mechanism should be attached and in the right place.
- Check that the **zero-pose check** says Pass.
- Read the camera table. Any camera that moved needs a look from the vision lead.
- Read the warnings.
- If it says `ascope_origin`'s Z axis pointed down, that's fine; cad2ascope turned it over. The X arrow must still point to the front.

Nothing merges by itself: the software lead or a mentor reviews and merges the pull request.

A route that exports straight from Onshape with an API key, with no download, is built into the tool but set aside for now.
