# Updating the robot model with the Google Form: the student's view

*Proposal, 2026-11-29, to go with [drop-form-plan.md](drop-form-plan.md). This is what a CAD student would do and see if the form route is built. Built 2026-12-06: the real procedure is P2 step 2A in the robot repo's procedures, and the real email subjects are in P5. The form is an option next to the GitHub upload (P2 step 2B), not the main route (decision #28). Differences from this draft: submission numbers have 6 characters, and there are two more result emails, "robot code test failed" and "nothing changed".*

**Who:** any CAD student. **When:** whenever the robot changes in Onshape and you want the change in AdvantageScope. **Time:** about 3 minutes of your time, then about 5 to 10 minutes of waiting for an email.

**What you need:**
- your district Google account;
- edit access to the robot's main assembly in Onshape;
- the form link, which the Design lead pins in the team's CAD channel and on the lab wall.

You do not need a GitHub account, an API key, or anything installed.

## Before you start: is the robot ready?

The main assembly was set up once at the start of the season (P1), so this is usually already true. Check it if you added or changed a moving mechanism:
- Every mechanism that should move has one **Revolute** or **Slider** mate named `j_…`, with limits.
- Parts you don't want in the model (game pieces, wiring, chain) are **suppressed** in the `AdvantageScope` configuration, not just hidden.

If you **added, removed or renamed** a `j_` mate, tell a programmer before you submit. The robot code has to catch up, and the email will say so (see "Robot code changes needed" below).

## Step 1: Export from Onshape (about 1 minute)

1. Open the robot's main assembly.
2. In the configuration panel, set **Export** to `AdvantageScope`.
3. In **Named Positions**, choose `ascope_zero`, so every mechanism is at the position the robot code calls zero.
4. Right-click the assembly's tab at the bottom of the screen and choose **Export**.
5. Set:
   - Format: **URDF**;
   - Mesh format: **GLTF**;
   - Resolution: **Coarse** (decided 2026-12-06; see `docs/phase0-findings.md` A2);
   - "Export rigid subassemblies as a single link": **off**.
6. Click **Export** and wait for the zip to download. It can take a minute or two for a big robot.

Don't unzip it, rename it, or open it. Submit it exactly as it downloaded.

## Step 2: Submit the form (about 1 minute)

Open the form link. If it asks you to sign in, use your district account; the form won't accept the file otherwise.

| Question | What to put |
| --- | --- |
| Which robot? | Pick from the list, for example "2026 robot" |
| What changed? | One line, for example "New intake plates, week 4". This becomes the pull request title. **Don't put names in it**: the robot code is public. |
| Upload the export | The zip from step 1. Only one file. |

Click **Submit**. Within a minute you get an email: **"Robot model: export received."** It has a submission number, like `#a3f9`. Keep it in case something goes wrong.

If the form says the file is too big or the wrong type, you probably picked the wrong file. Look in your Downloads folder for the newest `.zip`.

## Step 3: Wait for the result email (about 5 to 10 minutes)

You can close everything and get on with CAD. When the build finishes you get a second email. It is one of these three:

**"Robot model ready for review"**
- Click the link to open the pull request. You don't need to sign in to see it.
- Scroll down and look at the preview images: the robot at zero, and each mechanism at its lowest and highest limit. Everything should be attached and in the right place.
- Check that the **zero-pose check** says **Pass**.
- If a camera moved, the camera table shows it. Tell the vision lead.
- If something looks wrong, fix it in Onshape and submit again. The new submission replaces the old one.
- If it looks right, you're done. Tell the software lead it's ready. They review and merge it, because nothing merges by itself.

**"Robot model: robot code changes needed"**
- A `j_` mate was added, removed or renamed, so the robot code no longer matches.
- That's expected after a mechanism change. Forward the email to a programmer; they follow P3 on the same pull request.

**"Robot model: build failed"**
- The email quotes the message, names the mate or part involved, and says what to change in Onshape. For example:
  - "…has no mate limits…": set limits on that mate.
  - "…is grounded (Fixed) in Onshape…": unfix the part and mate it.
  - "…was exported outside its own mate limits…": pick `ascope_zero` again before exporting.
- Fix it in Onshape and submit again. The full list is on the P5 sheet on the lab wall.
- If you don't understand the message, forward the email to the Design lead or a mentor.

No email after 20 minutes? Tell a mentor and give them your submission number.

## After it's merged: seeing the robot move

Once the software lead merges the pull request, the new model is in the robot code. Anyone can view it in AdvantageScope on a team PC or their own computer (not a district MacBook), by following P4: point AdvantageScope at the repo's `assets/advantagescope` folder and open a log or the simulator.

## The whole loop on one card

1. Onshape: Export = `AdvantageScope`, position `ascope_zero`, then right-click the tab, Export, URDF, GLTF, Coarse.
2. Form: pick the robot, write what changed (no names), upload the zip, submit.
3. Email 1: received. Email 2: ready, code changes needed, or failed.
4. Ready: check the previews and tell the software lead. Code changes: forward to a programmer. Failed: fix in Onshape and submit again.

## Notes for Bill (not for students)

- *[Decided 2026-12-06, #32: one form with "Which robot?"; built with the `ROBOTS` Script Property.]* **"Which robot?" is not in the plan yet.** It means one form serves several robot repos, so the script needs a mapping from robot to repo, and the token needs access to each repo. The alternative is one form per robot, which is simpler but means more links to keep straight.
- **"What changed?" is free text that lands in a public pull request title.** The script should trim it to a length limit and fall back to the submission number if it's empty. Students might still type a name, so the form question says not to.
- **"The new submission replaces the old one"** matches the workflow today: dispatch runs all update `robot-model/update`.
- **The email texts above are a draft.** The real ones come from the workflow's report, so they'll quote cad2ascope's actual messages, which P5 already lists.
