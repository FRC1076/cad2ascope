# Plan: a Google Form for updating the model

*Proposal, 2026-11-29. Steps 1 to 3 built 2026-12-06 (see "As built" at the end); step 0's Google checks and the step 4 pilot are still to do. Bill decided the open questions on 2026-12-06 (DECISIONS #28 to #32): the form is an option, not the main route; Bill's Google account owns it and Bill owns the token; anyone in the district may submit; one form serves every robot through "Which robot?".*

## Goal

A CAD student updates the robot model without a GitHub account. They export the zip from Onshape, submit it on a Google Form with their district account, and get an email with the result. The software lead still reviews and merges the pull request on GitHub as before.

[drop-form-student-view.md](drop-form-student-view.md) walks through it from the student's side.

## Why it matters more than convenience: the real zips are too big for the drop route

The test repo's drops passed with a small synthetic robot. The real exports are much larger (`docs/phase0-findings.md`, A10): **43 MB for 2026 and 101 MB for 2025.** GitHub's limits, from [About large files on GitHub](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github):
- a file added through the browser can be no larger than 25 MiB, so **the 2026 zip cannot be uploaded the way P2 says**;
- a pushed file over 50 MiB gets a warning;
- a pushed file over 100 MiB is blocked, so **the 2025 zip cannot be committed at all**, even with git.

So P2 as written (pull request #14) works only for exports under 25 MiB. The form route below never puts the zip in git, so it avoids all three limits. Whatever is decided here, P2 needs a fix or a size check (step 0).

## How it works

```
Student                Google (district)                    GitHub (robot repo)
-------                -----------------                    -------------------
Export zip  ──► Form: upload one .zip ──► Apps Script (on submit)
                                           1. check the file
                                           2. upload it as an asset of a
                                              draft release "cad-drops"   ──► asset drop-<id>.zip
                                           3. start the workflow with
                                              drop_asset=drop-<id>.zip    ──► Update robot model runs:
                                           4. email "received"                 download asset into cad/drops/
                                                                               runs cad2ascope ci  
                                                                               ./gradlew test
                                                                               open/update PR robot-model/update
                                                                               delete the asset
                                           5. (timer) find the finished run,
Email  ◄────────────────────────────────── email the PR link and result
```

Why these pieces:
- **Google Form:** students already have district Google accounts. A file-upload question requires sign-in, so every submission has a known sender, and the form can be limited to the district. Files land in the form owner's Drive.
- **Release asset, not a commit:** an asset can be up to 2 GiB ([About releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)) and never enters git history. A draft release is not shown publicly.
- **Workflow dispatch, not a push:** the workflow's dispatch route already opens or updates `robot-model/update` with the report as the pull request body. The only workflow change is a new input that says where to get the zip. `cad2ascope ci` already reads whatever zip is in `cad/drops/`, so it does not change.
- **Apps Script uploads in parts if needed:** one Apps Script web request can send at most 50 MB ([Apps Script quotas](https://developers.google.com/apps-script/guides/services/quotas)). The 2026 zip (43 MB) fits in one. The 2025 zip (101 MB) needs three parts, which the workflow joins back together. Step 0 checks whether a smaller export makes the split unnecessary.

## Privacy and security

- **No student names or emails in GitHub.** The robot repos are public. Asset names, the run name, the branch and the pull request use only a random submission id. The id-to-student mapping stays in a sheet in the owner's Drive. Workflow inputs show up in public run pages, so the email address is never passed as an input.
- **One GitHub token, narrowly scoped.** A fine-grained personal access token limited to the one robot repo, with Contents write (release assets) and Actions write (start the workflow), and an expiry date. A mentor pastes it into the script's properties once; it is never in the form, the sheet or the repo. If FRC1076 requires approval for fine-grained tokens, an org owner approves it once. Rotate it each August with the Onshape key.
- **Who can submit:** the form is restricted to the district. Optionally the script also checks the sender against a list of team members' addresses kept in the script properties. Nothing merges by itself, so a bad submission costs one rejected pull request.
- **Checks before anything reaches GitHub:** exactly one file, name ends in `.zip`, size under a set limit (150 MB). The workflow does the real checks, as it does now.
- **Cleanup:** the workflow deletes the release asset after the run. The script deletes Drive uploads older than 30 days.

## Actions minutes

Standard GitHub-hosted runners are free in public repositories ([About billing for GitHub Actions](https://docs.github.com/en/billing/managing-billing-for-your-products/managing-billing-for-github-actions/about-billing-for-github-actions)). The 2025 and 2026 robot repos are public, so this route costs no minutes there. The private test repo does use minutes, so testing there waits for minutes to come back, or uses a public test repo.

## Steps

Each step is a pull request, with a stop for Bill's review, as with the phases.

**0. Check the facts (a short spike, mostly people).**
- Export the 2026 and 2025 robots at **Coarse** resolution and compare zip sizes and the built model with Medium. If Coarse is under 25 MiB and the model looks the same after mesh reduction, P2's GitHub upload works again and the form needs no split. Either way, record the sizes. *[Partly done 2026-12-06, on the elevator test robot, not the 2026 or 2025 robot: Coarse cut the zip from 20.2 to 11.7 MB and the built model looks the same; P2 now says Coarse. Scaling by the same ratio puts the 2026 robot at about 25 MB, right at the limit, and the 2025 robot at about 59 MB, still over. `docs/phase0-findings.md` A2 has the numbers.]*
- Confirm the district allows a file-upload question in Google Forms (an admin can turn it off) and what size limit it allows.
- In a scratch Apps Script, read a 101 MB Drive file and upload it in parts to a draft release of the test repo. That proves the memory and runtime limits hold (6 minutes per run). This is the one part not covered by a published limit.
- Decide how P2 handles an export over 25 MiB until the form exists: a size check in `cad2ascope ci` cannot help, because GitHub refuses the file before the workflow runs. So P2 needs a sentence, at least.

**1. Workflow input.** In `templates/robot-repo/.github/workflows/update-robot-model.yml`:
- add a `workflow_dispatch` input `drop_asset` (and `drop_parts`, a count) and a `run-name` that shows only the submission id;
- add a step that downloads the asset (or parts) from the `cad-drops` draft release into `cad/drops/` with `gh`, joins the parts, and checks the size;
- delete the assets at the end, whether the run passed or failed;
- inputs reach the shell only through environment variables, as now, and the existing workflow tests in `tests/test_ci.py` extend to the new step.

**2. The Apps Script.** In `templates/drop-form/`:
- `Code.gs`: on submit, validate, upload in parts, start the workflow, record the submission in the sheet, and email the student. A time trigger every 5 minutes finds finished runs by run name and sends the result email (pull request link, pass or fail, and the P5 page for failures).
- `appsscript.json`: the manifest, with only the scopes it needs (Forms, Drive, Gmail send, external requests).
- Tests: the pure parts (validation, part sizes, run-name matching) are plain functions, tested with Node from pytest when Node is installed, the same way the Java tests skip without a JDK.

**3. Setup and procedures.**
- `templates/drop-form/SETUP.md` for a mentor: make the form, paste the script, create and store the token, set the triggers, test once.
- P2 becomes "submit the form" as the normal route. Uploading to `cad/drops/` stays as the way for programmers, for exports under 25 MiB.
- P1, P5 (new messages from the script and workflow) and the lab sheets match. `tests/test_docs.py` keeps the quoted messages honest.
- PLAN §8 and §9 and DECISIONS get notes.

**4. Pilot.** In a public test repo, or the test repo once minutes return: a student submits the real 2026 export from a district MacBook, gets both emails, and the pull request shows the previews. This replaces HUMAN-CHECKLIST item 5.

## What it will not do

- Students still export from Onshape by hand. That is the point of the drop route.
- Viewing in AdvantageScope (P4) still means getting the repo onto the viewing computer.
- Two submissions close together share `robot-model/update`; the second run waits for the first (the workflow's concurrency group) and then replaces it. That matches today's dispatch route.

## Decisions for Bill

1. Go ahead with this route, after step 0?
2. Whose Google account owns the form and script, so the Drive storage and the token sit with a mentor? (This also sets who gets error emails from the script.)
3. Limit submissions to a list of team members, or anyone in the district?
4. Who owns the GitHub token: you, or a separate bot account for the team?
5. Until the form exists, should P2 (pull request #14) say that exports over 25 MiB must go to a programmer?

## As built (2026-12-06)

Steps 1 to 3 are built. Nothing has run against Google or GitHub yet: no form or script exists in anyone's account, and the first real run is HUMAN-CHECKLIST item 21. Files:
- `templates/drop-form/Code.gs` and `appsscript.json`: the script and its manifest.
- `templates/drop-form/SETUP.md`: the mentor's procedure (form, script, token, triggers, test).
- `templates/robot-repo/.github/workflows/update-robot-model.yml`: the form steps.
- `templates/robot-repo/docs/robot-model/P2-update-model.md` (step 2A), P5 ("Emails from the robot model form"), the lab sheet and the procedures README.
- `tests/test_drop_form.py`: the script's checks run under Node (skipped without Node; this repo's CI requires it), plus checks that the script and the workflow agree on every name, and that no student detail goes into a GitHub request.

### Where it differs from the proposal above, and why

1. **`repository_dispatch`, not `workflow_dispatch` inputs.** With dispatch inputs the token needs Actions: write as well as Contents. A `repository_dispatch` event needs only Contents: write, the same permission as the release assets, so the token has one permission. GitHub's [table of permissions for fine-grained tokens](https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens) lists Contents for `POST /repos/{owner}/{repo}/dispatches`, for listing and creating releases, and for listing, reading and deleting release assets (checked 2026-12-06). Uploading an asset is not in the table; the release docs say anyone with push access can manage releases, and SETUP's test confirms it. The event runs the workflow file on the default branch only ([events that trigger workflows](https://docs.github.com/en/actions/writing-workflows/choosing-when-your-workflow-runs/events-that-trigger-workflows#repository_dispatch)), which is where dispatch runs already go. The payload is `{id, parts, title}`: 3 of the 10 top-level properties allowed, far under 64 KB.
2. **The workflow reports the result; the script does not look for runs.** Finding a run by its name needs Actions: read. Instead the workflow's last steps (`if: always()`) put `result-<id>.json` in the same draft release, and the script's 5-minute trigger reads it, emails the student, and deletes it. The `run-name` still shows the submission id, so a mentor can find the run.
3. **No sheet.** Pending submissions are Script Properties (`pending:<id>`, one key each, so two triggers never overwrite each other's list). Who sent which number is in the form's own Responses tab and the emails.
4. **The zip is checked without loading it.** The script reads the last 1 MB of the Drive file through the Drive API's Range header, finds the zip's file list, and requires a `.urdf` in it. Parts over 40 MB are also read by byte range, so a big zip never sits in the script's memory at once. A Coarse export under 40 MB goes up as one asset straight from Drive.
5. **The title is the student's "What changed?" line**, one line of at most 72 characters after "Robot model: ", or the submission number if blank. The workflow uses it for the pull request title and commit message; it never reaches a shell.
6. **One form for every robot** (decision #32). A required "Which robot?" multiple-choice question picks the repo through the Script Property `ROBOTS` (`2026 robot = FRC1076/2026-Competition; …`). One token covers all the robot repos, which must share an owner. Each repo has its own `cad-drops` release, and each pending submission remembers its repo. The robot's name is never sent to GitHub.
7. **Failure emails quote cad2ascope's `Error:` lines.** The workflow's build step copies its output to a file (with `pipefail`, so the step still fails), and the result file carries those lines. The success emails point to the pull request, whose body is the report.

### Limits, confirmed 2026-12-06
- GitHub: a release asset must be under 2 GiB, and a release holds up to 1000 ([About releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)). Only users with push access see draft releases in the list ([Releases API](https://docs.github.com/en/rest/releases/releases)). A downloaded asset may come back as 200 or a 302 redirect; the script follows the redirect without the token ([Release assets API](https://docs.github.com/en/rest/releases/assets)). The contents API names no upload limit, but reads over 100 MB are unsupported and the Git blob API reads up to 100 MB ([contents](https://docs.github.com/en/rest/repos/contents), [blobs](https://docs.github.com/en/rest/git/blobs)), which is one more reason the zip goes to a release and not to `cad/drops/`.
- Apps Script ([quotas](https://developers.google.com/apps-script/guides/services/quotas)): 50 MB per web request sent and received, 6 minutes per run, 20,000 (personal) or 100,000 (Workspace) web requests a day, 100 or 1,500 email recipients a day, 9 KB per property and 500 KB per property store.

### Still open
- Step 0's Google checks: whether the district allows a file-upload question and which size; whether a 100 MB file goes up in parts within 6 minutes (only matters for a zip over 40 MB).
- A third submission while one is building and one is waiting cancels the waiting one (the workflow's concurrency group); its student gets "no result" after an hour. SETUP and P2 tell students to wait for the result email before resubmitting.
- Decisions #28 to #32: decided 2026-12-06 (see the note at the top).
