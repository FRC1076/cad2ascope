# Let GitHub Actions publish to pages.dev

*For a mentor with the Cloudflare account that owns the `cad2ascope` Pages project. About 5 minutes, once.*

`.github/workflows/pages.yml` publishes the browser page to two places: GitHub Pages (`frc1076.github.io/cad2ascope`, the mirror) and Cloudflare Pages (`cad2ascope.pages.dev`, the main site, which the district network allows). GitHub Pages needs nothing more. For Cloudflare, the workflow needs two repository secrets, `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`. Without them it skips Cloudflare and prints "No Cloudflare secrets in this repo; skipping pages.dev.", and pages.dev changes only when someone deploys by hand.

The steps follow Cloudflare's own directions, checked 2026-12-07: [Use Direct Upload with continuous integration](https://developers.cloudflare.com/pages/how-to/use-direct-upload-with-continuous-integration/), [Create API token](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/) and [Find account and zone IDs](https://developers.cloudflare.com/fundamentals/account/find-account-and-zone-ids/). Cloudflare moves its menus now and then; if a label below isn't there, those pages have the current path.

## 1. Make an API token that can only publish Pages

1. Sign in at [dash.cloudflare.com](https://dash.cloudflare.com) with the account that owns the `cad2ascope` Pages project.
2. Open **Account API tokens**: **Manage account** > **Account API tokens**. On the newer dashboard it is **Manage account** > **Settings** > **Account settings** > **Account API tokens**.
3. Select **Create Token**. Under **Custom Token**, select **Get started**. (The newer page calls this **Start from scratch**.) Don't use a template: templates give more access than this needs.
4. **Token name:** `cad2ascope GitHub Actions`.
5. **Permissions:** one row, **Account** | **Cloudflare Pages** | **Edit**. Nothing else. If it asks which accounts the token covers, pick only this one.
6. Optional: set a **TTL** (an end date). If you do, put a reminder on your calendar, because the workflow quietly stops updating pages.dev when the token runs out.
7. Select **Continue to summary**, then **Create Token**.
8. **Copy the token now.** Cloudflare shows it only once. Don't paste it into a chat, an issue, a file in the repo, or an email; it goes straight into GitHub in step 3 below. If you lose it, delete it and make a new one.

The token can publish and change Pages projects in this account, nothing more: no DNS, no Workers, no billing.

## 2. Copy the account ID

In the Cloudflare dashboard, open **Workers & Pages**. Under **Account Details**, select the copy button next to **Account ID**. (Or press Ctrl+K, or ⌘K on a Mac, and search for "Copy account ID".)

The account ID isn't a password, but keep it out of the repo anyway, with the token.

## 3. Add both as GitHub repository secrets

1. Open [github.com/FRC1076/cad2ascope](https://github.com/FRC1076/cad2ascope) > **Settings** > **Secrets and variables** > **Actions**. You need admin rights on the repo.
2. Select **New repository secret**. **Name:** `CLOUDFLARE_API_TOKEN`. **Secret:** paste the token. Select **Add secret**.
3. Select **New repository secret** again. **Name:** `CLOUDFLARE_ACCOUNT_ID`. **Secret:** paste the account ID. Select **Add secret**.

Spell the names exactly like this, in capitals: the workflow reads those two names. GitHub never shows a secret again once saved; to change one, select it and choose **Update**.

## 4. Check that it works

1. Open the repo's **Actions** tab and select the latest **Publish web pages** run.
2. Select **Re-run all jobs**. A re-run reads the secrets as they are now.
3. When it finishes, open the **build** job and expand **Publish to Cloudflare Pages**. It should end with "Deployment complete!" and a `pages.dev` address, not "No Cloudflare secrets in this repo".
4. Open https://cad2ascope.pages.dev/pyodide-test/ and press **Run the test**. Below the results, `commit` in the text box should be the commit the run built.

After that, every merge to `main` that changes the page, `src/`, the build scripts or `uv.lock` updates both sites.

## If something goes wrong

- **"Authentication error" or code 10000 in the Cloudflare step:** the token is wrong, expired, or lacks **Cloudflare Pages: Edit**. Make a new token (step 1) and update `CLOUDFLARE_API_TOKEN`.
- **"Project not found":** `CLOUDFLARE_ACCOUNT_ID` is for a different account than the one that owns `cad2ascope`, or the Pages project was deleted. Check the ID (step 2) and that **Workers & Pages** lists a Pages project named `cad2ascope`.
- **The step still says "No Cloudflare secrets":** a name is misspelled, or the secrets were added to an environment or to another repo instead of this repo's **Actions** secrets.
- **To stop publishing to pages.dev:** delete either secret. To revoke access completely, also delete the token on Cloudflare's **Account API tokens** page.
