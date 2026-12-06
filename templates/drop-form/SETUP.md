# Setting up the robot model form (for a mentor)

**Who:** a mentor with a Google account in the district and admin access to the robot repo on GitHub. **When:** once per robot repo, and again each August to renew the token. **Time:** about 30 minutes.

When this is done, a CAD student updates the robot model by submitting a Google Form with their Onshape export. They need no GitHub account. The script attached to the form sends the zip to the robot repo, the repo's "Update robot model" workflow builds it and opens or updates the pull request `robot-model/update`, and the student gets two emails: "received" and the result. How it works and why: [docs/drop-form-plan.md](../../docs/drop-form-plan.md) in cad2ascope.

The files you need are next to this page: `Code.gs` (the script) and `appsscript.json` (its settings).

## Before you start

- The robot repo has the current `.github/workflows/update-robot-model.yml` from `templates/robot-repo/` **on its default branch** (usually `main`). The form route starts the workflow with a `repository_dispatch` event, and GitHub runs that event only from the default branch. An older copy of the workflow ignores the form.
- In the robot repo, **Settings > Actions > General > Workflow permissions** has "Allow GitHub Actions to create and approve pull requests" ticked. The drop route needs this already.
- Decide whose Google account owns the form. Uploads are stored in that account's Drive, and Google sends script errors to it.

Nothing below ever goes into the robot repo or the form itself: the token lives only in the script's settings.

## 1. Make the GitHub token

1. On GitHub, click your picture, then **Settings > Developer settings > Personal access tokens > Fine-grained tokens > Generate new token**.
2. Name it `robot model form <repo name>`. Set **Expiration** to a custom date: August 31 of next season.
3. **Resource owner:** the organization that owns the robot repo (for example `FRC1076`).
4. **Repository access:** "Only select repositories", and pick the one robot repo.
5. **Permissions > Repository permissions > Contents: Read and write.** Leave everything else at "No access". (GitHub adds Metadata: Read by itself.)
6. Click **Generate token** and copy it. You can't see it again. Keep it on the clipboard for step 3; don't email it or paste it anywhere else.

If the organization requires approval for fine-grained tokens, an organization owner approves it under the organization's **Settings > Personal access tokens > Pending requests**. Until then the script gets "HTTP 403" or "HTTP 404".

Why Contents is enough: GitHub's table of [permissions required for fine-grained personal access tokens](https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens) lists Contents for listing and creating releases, for reading and deleting release assets, and for starting a `repository_dispatch` event (checked 2026-12-06). The upload of a release asset is not in that table; GitHub's release docs say anyone with push access can manage releases, and the first test in step 6 confirms it.

## 2. Make the form

1. In Google Forms, make a blank form named **Update the robot model (*robot name*)**.
2. **Settings > Responses:**
   - **Collect email addresses: Verified.** The script emails the address the form collects. Without it, students get no emails.
   - Leave "Restrict to users in *district*" on. A file-upload question requires sign-in anyway.
   - "Limit to 1 response": off.
3. Add the questions, in this order:

| Question | Type | Settings | Description to show students |
| --- | --- | --- | --- |
| What changed? | Short answer | Optional | One line, like "New intake plates, week 4". It becomes the pull request title. Don't put names in it: the robot code is public. |
| Upload the export | File upload | Required. Maximum number of files: 1. Maximum file size: 100 MB. Leave "Allow only specific file types" off (Forms has no zip type). | The zip Onshape downloaded (URDF, GLTF, Coarse). Don't unzip or rename it. |

The script uses the first short-answer question as "What changed?" and the file-upload question as the export, so keep "What changed?" the first text question if you add others.

Google Forms may say the file-upload question needs to store files in your Drive; that is expected. Forms offers 1 MB, 10 MB, 100 MB, 1 GB or 10 GB as the maximum file size. A Coarse export is about 12 MB for a small robot and can reach 60 MB for a big one, so pick 100 MB. The script refuses anything over 150 MB.

## 3. Add the script

1. In the form, click the three dots at the top right, then **Apps Script**. A new script project opens, bound to this form.
2. Name the project `Robot model form`.
3. Select all the text in `Code.gs` in the editor and replace it with the contents of `templates/drop-form/Code.gs`. Click **Save**.
4. Click **Project Settings** (the gear), tick **Show "appsscript.json" manifest file in editor**, go back to the **Editor**, open `appsscript.json`, and replace its contents with `templates/drop-form/appsscript.json`. Save.
5. In **Project Settings > Script Properties**, click **Add script property** for each:

| Property | Value |
| --- | --- |
| `GITHUB_TOKEN` | the token from step 1 (paste it, then clear your clipboard) |
| `GITHUB_REPO` | the robot repo as `owner/name`, for example `FRC1076/2027-Competition` |
| `ALLOWED_EMAILS` | optional: team members' addresses, separated by commas. Leave it out to accept anyone who can open the form. |
| `MENTOR_EMAIL` | optional: an address that gets a copy of every "build failed", "something went wrong" and "no result" email |

Script properties are visible to anyone you share the script project with as an editor, so don't share the script project. Sharing the form with students is fine; they can't see the script.

## 4. Run setUp once

1. In the editor, pick **setUp** in the function list at the top and click **Run**.
2. Google asks you to authorize the script. It lists what the script can do, from `appsscript.json`:
   - see and manage this form (to read submissions);
   - see, edit and delete your Google Drive files (to read the uploaded zip, and to move uploads older than 30 days to the trash);
   - connect to an external service (GitHub);
   - send email as you (the "received" and result emails);
   - manage its own triggers.
   Your district may show an "unverified app" screen first: click **Advanced**, then **Go to Robot model form**.
3. The execution log should end with `OK: <owner/name> is reachable, and draft release "cad-drops" has id …`.
   - "Set GITHUB_TOKEN and GITHUB_REPO": check step 3.5.
   - "HTTP 401": the token was pasted wrong or has expired.
   - "HTTP 403" or "HTTP 404": the token can't see the repo. Check the repository and Contents permission in step 1, and whether the organization still has to approve it.
   - "Warning: the form does not collect email addresses": step 2.2.

`setUp` installs two triggers (you can see them under **Triggers**, the clock icon): one runs on every form submission, and one runs every 5 minutes to look for finished builds and send result emails. Running `setUp` again replaces them, so it is safe to repeat.

It also creates a **draft release named `cad-drops`** in the robot repo. Uploads wait there until the workflow takes them. Only people with write access to the repo can see a draft release. Leave it as a draft and don't publish it.

## 5. Test it

1. Export a robot from Onshape (P2 step 1: URDF, GLTF, Coarse) and submit the form yourself.
2. Within a minute you get **"Robot model: export received (#xxxxxx)"**.
3. In the robot repo, **Actions** shows a run named **"Update robot model from form submission xxxxxx"**.
4. About 5 to 10 minutes later you get one of: "Robot model ready for review", "robot code changes needed", "robot code test failed", "nothing changed", or "build failed". Its link opens the pull request `robot-model/update`.
5. Check the draft release `cad-drops`: it should be empty again (the workflow deletes the upload, and the script deletes the result file after emailing).

If nothing arrives, look in the script editor under **Executions** for a red "Failed" row; its log says which step failed. The student-facing email for those cases says "This is not your fault. Tell a mentor."

## 6. Give students the link

In the form, click **Send**, then the link icon, and shorten the URL. Pin it in the team's CAD channel and put it on the lab wall next to the P2 sheet. Students follow [P2](../robot-repo/docs/robot-model/P2-update-model.md) (in the robot repo: `docs/robot-model/P2-update-model.md`).

## Every August

Make a new token (step 1), replace `GITHUB_TOKEN` in Script Properties, and delete the old token on GitHub. Nothing else changes.

## Turning it off

In the script editor, open **Triggers** and delete both triggers, or in the form's **Responses** tab turn off "Accepting responses". To remove access completely, delete the token on GitHub.

## Things to know

- **Two submissions close together.** The workflow runs one build at a time, and the second submission's pull request replaces the first one's. If three arrive while one is building, GitHub cancels the middle one before it starts, and its student gets "no result" after an hour. Ask students to wait for their result email before submitting again.
- **Where the files are.** Uploads stay in the form owner's Drive, in a folder Forms makes for the question, for 30 days, then go to the Drive trash. The id-to-student list is the form's own Responses tab plus the emails. Nothing about the student goes to GitHub: the robot repo sees only the 6-character submission number and the "What changed?" line.
- **Size limits.** Apps Script sends at most 50 MB in one web request ([Apps Script quotas](https://developers.google.com/apps-script/guides/services/quotas)), so zips over 40 MB go to GitHub in parts and the workflow joins them. Each part is a release asset, which can be up to 2 GiB ([About releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)). A run of the script may take at most 6 minutes.
- **Email limits.** A Google Workspace account can send to 1,500 recipients a day, a personal account 100 (same quotas page). A submission sends two emails.
