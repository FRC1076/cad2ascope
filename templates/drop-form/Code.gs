/**
 * cad2ascope drop form: a Google Form front door for the robot model (docs/drop-form-plan.md).
 *
 * A CAD student submits the form with the Onshape URDF zip and picks which robot it is. This script, bound to the form:
 *   1. checks the file (one file, a real zip, with a .urdf inside, not too big) and finds that robot's repo;
 *   2. uploads it to a draft release named "cad-drops" in the robot repo, as drop-<id>.zip (in parts if it is big);
 *   3. starts the robot repo's "Update robot model" workflow with a repository_dispatch event "cad-drop";
 *   4. emails the student "received" with a submission number;
 *   5. every 5 minutes, looks for the result the workflow left in the same draft release (result-<id>.json) and
 *      emails the student the outcome: ready for review, robot code changes needed, nothing changed, or failed.
 *
 * Nothing about the student (name or email) is ever sent to GitHub: the robot repo is public. GitHub only sees the
 * random submission number and the "What changed?" line, which becomes the pull request title.
 *
 * Setup is in SETUP.md next to this file. In short, Project Settings > Script Properties holds:
 *   GITHUB_TOKEN    a fine-grained token for the robot repos, with Contents: Read and write (nothing else)
 *   ROBOTS          each "Which robot?" choice and its repo, separated by semicolons, for example
 *                   2026 robot = FRC1076/2026-Competition; 2027 robot = FRC1076/2027-Competition
 *                   (or GITHUB_REPO = owner/name instead, for a form with no "Which robot?" question)
 *   ALLOWED_EMAILS  optional: comma-separated addresses allowed to submit (blank = anyone who can open the form)
 *   MENTOR_EMAIL    optional: gets a copy of every "failed" or "no result" email
 * then run setUp() once from the editor.
 *
 * The functions near the top that take plain values (checkZip, partRanges, makeTitle, ...) never call a Google or
 * GitHub service, so tests/test_drop_form.py runs them with Node. Keep it that way.
 */

// ------------------------------------------------------------------------------------------------ settings

// These names must match templates/robot-repo/.github/workflows/update-robot-model.yml; a test checks them.
const RELEASE_NAME = 'cad-drops'; // the draft release that holds uploads and results
const EVENT_TYPE = 'cad-drop'; // the repository_dispatch event type the workflow listens for

const MAX_ZIP_BYTES = 150 * 1024 * 1024; // a Coarse export is about 12 to 60 MB; refuse anything far bigger
// Apps Script sends at most 50 MB in one web request (developers.google.com/apps-script/guides/services/quotas),
// so bigger zips go up in parts of this size and the workflow joins them back together.
const PART_BYTES = 40 * 1024 * 1024;
const MAX_PARTS = 9; // the workflow accepts 1 to 9 parts
const TITLE_MAX = 72; // characters in the pull request title, after "Robot model: "
const RESULT_TIMEOUT_MINUTES = 60; // the workflow's job times out at 45 minutes; give up waiting after this
const KEEP_UPLOADS_DAYS = 30; // form uploads in Drive older than this go to the trash
const ZIP_TAIL_BYTES = 1024 * 1024; // read this much from the end of the zip to find its file list

// ------------------------------------------------------------------------------------------------ pure helpers

/** Bytes from Apps Script are signed (-128..127). Read them as 0..255. */
function u8_(bytes, i) {
  return bytes[i] & 0xff;
}

function u16_(bytes, i) {
  return u8_(bytes, i) | (u8_(bytes, i + 1) << 8);
}

function u32_(bytes, i) {
  return (u16_(bytes, i) + u16_(bytes, i + 2) * 65536) >>> 0;
}

/**
 * Find a zip's "end of central directory" record in the last bytes of the file.
 * Returns {entries, cdSize, cdOffset} or null if these bytes are not the end of a zip.
 */
function findEndOfCentralDirectory(tail) {
  // The record is 22 bytes plus a comment of up to 65535 bytes, so search backwards from the end.
  const stop = Math.max(0, tail.length - 22 - 65535);
  for (let i = tail.length - 22; i >= stop; i--) {
    if (u32_(tail, i) === 0x06054b50) {
      return { entries: u16_(tail, i + 10), cdSize: u32_(tail, i + 12), cdOffset: u32_(tail, i + 16) };
    }
  }
  return null;
}

/** The file names in a zip's central directory (the bytes starting at cdOffset). */
function zipEntryNames(cd, count) {
  const names = [];
  let p = 0;
  for (let n = 0; n < count; n++) {
    if (p + 46 > cd.length || u32_(cd, p) !== 0x02014b50) return null; // not a central directory entry
    const nameLen = u16_(cd, p + 28);
    const extraLen = u16_(cd, p + 30);
    const commentLen = u16_(cd, p + 32);
    let name = '';
    for (let k = 0; k < nameLen; k++) name += String.fromCharCode(u8_(cd, p + 46 + k));
    names.push(name);
    p += 46 + nameLen + extraLen + commentLen;
  }
  return names;
}

/**
 * Check an upload before anything goes to GitHub. Returns '' if it looks right, or a sentence for the student.
 * names is the list of files inside the zip, or null if the file is not a zip we can read.
 */
function checkZip(fileName, size, names) {
  if (!/\.zip$/i.test(fileName)) {
    return (
      'The file "' + fileName + '" is not a .zip. Upload the zip that Onshape downloaded when you exported ' +
      'the assembly as URDF. Don\'t unzip it or rename it.'
    );
  }
  if (size > MAX_ZIP_BYTES) {
    return (
      'The zip is ' + Math.round(size / 1048576) + ' MB, which is too big (the limit is ' +
      Math.round(MAX_ZIP_BYTES / 1048576) + ' MB). Export again with Resolution set to Coarse.'
    );
  }
  if (names === null) {
    return 'The file ends in .zip but is not a zip we can open. Export from Onshape again and upload the new zip.';
  }
  if (!names.some((n) => /\.urdf$/i.test(n))) {
    return (
      'The zip has no .urdf file in it, so it is not an Onshape URDF export. In Onshape, right-click the ' +
      'assembly tab, choose Export, and set Format to URDF.'
    );
  }
  return '';
}

/** Byte ranges [start, end] (end inclusive) for uploading size bytes in parts of at most partBytes. */
function partRanges(size, partBytes) {
  const ranges = [];
  for (let start = 0; start < size; start += partBytes) {
    ranges.push([start, Math.min(size, start + partBytes) - 1]);
  }
  return ranges;
}

/** Name of an uploaded asset. One part: drop-<id>.zip. Several: drop-<id>.zip.part1, .part2, ... */
function partName(id, index, count) {
  return count === 1 ? 'drop-' + id + '.zip' : 'drop-' + id + '.zip.part' + (index + 1);
}

function resultName(id) {
  return 'result-' + id + '.json';
}

/** The pull request title from the "What changed?" answer: one short line, or the submission number. */
function makeTitle(text, id) {
  let t = String(text || '')
    .replace(/[\u0000-\u001f\u007f]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  if (t.length > TITLE_MAX) t = t.slice(0, TITLE_MAX - 3).trimEnd() + '...';
  return 'Robot model: ' + (t || 'form submission #' + id);
}

/** True if email may submit. allowedText is the ALLOWED_EMAILS property; blank allows everyone. */
function isAllowed(email, allowedText) {
  const list = String(allowedText || '')
    .split(/[,\s]+/)
    .map((s) => s.trim().toLowerCase())
    .filter(Boolean);
  return list.length === 0 || list.indexOf(String(email || '').trim().toLowerCase()) >= 0;
}

/**
 * The ROBOTS property as a list of {name, repo}. Format: "2026 robot = FRC1076/2026-Competition; ...".
 * Throws with a sentence for the mentor if a piece is not "name = owner/repo".
 */
function parseRobots(text) {
  return String(text || '')
    .split(';')
    .map((piece) => piece.trim())
    .filter(Boolean)
    .map((piece) => {
      const m = piece.match(/^(.+?)\s*=\s*([\w.-]+\/[\w.-]+)$/);
      if (!m) throw new Error('ROBOTS: "' + piece + '" should look like "2026 robot = FRC1076/2026-Competition".');
      return { name: m[1].trim(), repo: m[2] };
    });
}

/**
 * The repo for a submission. robots is parseRobots' list, answer the "Which robot?" choice ('' if the form has no
 * such question), fallbackRepo the GITHUB_REPO property. Returns '' if no repo matches.
 */
function robotRepo(robots, answer, fallbackRepo) {
  const want = String(answer || '').trim().toLowerCase();
  const found = robots.filter((r) => r.name.toLowerCase() === want)[0];
  if (found) return found.repo;
  if (!want && robots.length === 1) return robots[0].repo;
  return want && robots.length ? '' : String(fallbackRepo || '');
}

/**
 * The email for a finished run. result is what the workflow wrote into result-<id>.json:
 * {id, result, pr_url, run_url, errors}. p5Url is the troubleshooting page.
 */
function resultEmail(result, p5Url) {
  const num = '#' + result.id;
  const pr = result.pr_url || '';
  const run = result.run_url || '';
  const tail =
    '\n\nYour submission number is ' + num + '. If you are stuck, forward this email to the Design lead or a mentor.';
  switch (result.result) {
    case 'ready':
      return {
        subject: 'Robot model ready for review (' + num + ')',
        body:
          'Your export built. Open the pull request:\n' + pr + '\n\n' +
          'Scroll down and look at the preview pictures: every mechanism should be attached and in the right place. ' +
          'Check that the zero-pose check says Pass. If a camera moved, tell the vision lead.\n\n' +
          'If something looks wrong, fix it in Onshape and submit the form again; the new submission replaces this ' +
          'one. If it looks right, tell the software lead it is ready. They review and merge it.' + tail,
      };
    case 'code_changes':
      return {
        subject: 'Robot model: robot code changes needed (' + num + ')',
        body:
          'Your export built, but a j_ mate was added, removed or renamed, so the robot code no longer matches. ' +
          'That is expected after a mechanism change.\n\nForward this email to a programmer. They follow P3 on ' +
          'this pull request:\n' + pr + tail,
      };
    case 'tests_failed':
      return {
        subject: 'Robot model: robot code test failed (' + num + ')',
        body:
          'Your export built, but the robot code\'s tests failed with the new model. Forward this email to a ' +
          'programmer.\n\nPull request: ' + pr + '\nBuild log: ' + run + tail,
      };
    case 'no_change':
      return {
        subject: 'Robot model: nothing changed (' + num + ')',
        body:
          'Your export built, and the model is exactly the same as the one already in the robot code, so there is ' +
          'nothing new to review. If you expected a change, check that you exported the right assembly with the ' +
          'AdvantageScope configuration.' + tail,
      };
    default: {
      const errors = (result.errors || '').trim();
      return {
        subject: 'Robot model: build failed (' + num + ')',
        body:
          'The robot model could not be built from your export.\n\n' +
          (errors
            ? 'The message says:\n\n' + errors + '\n\n'
            : 'There was no message from cad2ascope. A mentor can look at the build log.\n\n') +
          'It names the mate or part and says what to change in Onshape. Fix it and submit the form again. ' +
          'The P5 troubleshooting page explains each message:\n' + p5Url + '\n\nBuild log: ' + run + tail,
      };
    }
  }
}

// ------------------------------------------------------------------------------------------------ setup

/** Run once from the editor (select setUp, click Run). Installs the two triggers and checks the settings. */
function setUp() {
  for (const t of ScriptApp.getProjectTriggers()) ScriptApp.deleteTrigger(t);
  ScriptApp.newTrigger('onFormSubmitted').forForm(FormApp.getActiveForm()).onFormSubmit().create();
  ScriptApp.newTrigger('checkForResults').timeBased().everyMinutes(5).create();
  checkSetup();
}

/** Check the settings and the token without changing anything except creating the draft release if needed. */
function checkSetup() {
  const s = settings_();
  const repos = s.robots.length ? s.robots.map((r) => r.repo) : [s.repo];
  for (const name of repos) {
    const repo = github_('get', '/repos/' + name);
    if (!repo.permissions || !repo.permissions.push) {
      throw new Error('The token can read ' + name + ' but cannot write to it. Give it Contents: Read and write.');
    }
    const release = findOrCreateRelease_(name);
    Logger.log('OK: ' + name + ' is reachable, and draft release "' + RELEASE_NAME + '" has id ' + release.id + '.');
  }
  // Every "Which robot?" choice on the form needs a line in ROBOTS, or its submissions fail.
  for (const item of FormApp.getActiveForm().getItems()) {
    const type = item.getType();
    const choices =
      type === FormApp.ItemType.MULTIPLE_CHOICE
        ? item.asMultipleChoiceItem().getChoices()
        : type === FormApp.ItemType.LIST
          ? item.asListItem().getChoices()
          : [];
    for (const c of choices) {
      if (!robotRepo(s.robots, c.getValue(), '')) {
        Logger.log('Warning: the choice "' + c.getValue() + '" has no repo in ROBOTS. Its submissions will fail.');
      }
    }
  }
  if (!FormApp.getActiveForm().collectsEmail()) {
    Logger.log('Warning: the form does not collect email addresses, so students get no emails. See SETUP.md.');
  }
}

function settings_() {
  const p = PropertiesService.getScriptProperties();
  const token = p.getProperty('GITHUB_TOKEN');
  const repo = p.getProperty('GITHUB_REPO') || '';
  const robots = parseRobots(p.getProperty('ROBOTS'));
  if (!token || (!robots.length && !/^[\w.-]+\/[\w.-]+$/.test(repo))) {
    throw new Error('Set GITHUB_TOKEN and ROBOTS (or GITHUB_REPO) in Project Settings > Script Properties.');
  }
  return {
    token: token,
    repo: repo,
    robots: robots,
    allowed: p.getProperty('ALLOWED_EMAILS') || '',
    mentor: p.getProperty('MENTOR_EMAIL') || '',
  };
}

// ------------------------------------------------------------------------------------------------ on submit

/** The form-submit trigger. e.response is the FormResponse. */
function onFormSubmitted(e) {
  const response = e.response;
  const email = response.getRespondentEmail();
  const id = Utilities.getUuid().replace(/-/g, '').slice(0, 6);
  const s = settings_();
  try {
    if (!isAllowed(email, s.allowed)) {
      tell_(email, 'Robot model: not sent', 'This form only takes submissions from team members. If you are on ' +
        'the team, ask a mentor to add your address.', s.mentor);
      return;
    }

    let fileIds = [];
    let changed = '';
    let robot = '';
    for (const r of response.getItemResponses()) {
      const type = r.getItem().getType();
      if (type === FormApp.ItemType.FILE_UPLOAD) fileIds = fileIds.concat(r.getResponse() || []);
      else if ((type === FormApp.ItemType.MULTIPLE_CHOICE || type === FormApp.ItemType.LIST) && !robot) {
        robot = String(r.getResponse() || '');
      }
      else if ((type === FormApp.ItemType.TEXT || type === FormApp.ItemType.PARAGRAPH_TEXT) && !changed) {
        changed = String(r.getResponse() || '');
      }
    }
    if (fileIds.length !== 1) {
      tell_(email, 'Robot model: we could not use your file', 'Upload exactly one zip, the one Onshape downloaded. ' +
        'You uploaded ' + fileIds.length + '. Submit the form again.');
      return;
    }

    const file = DriveApp.getFileById(fileIds[0]);
    const size = file.getSize();
    const problem = checkZip(file.getName(), size, size > MAX_ZIP_BYTES ? [] : readZipNames_(fileIds[0], size));
    if (problem) {
      tell_(email, 'Robot model: we could not use your file', problem + '\n\nNothing was sent to GitHub. Fix it ' +
        'and submit the form again.');
      return;
    }

    // A "Which robot?" choice with no line in ROBOTS is the mentor's setup to fix, so it lands in the catch below.
    const repo = robotRepo(s.robots, robot, s.repo);
    if (!repo) throw new Error('"' + robot + '" is a "Which robot?" choice with no repo in ROBOTS.');
    const ranges = partRanges(size, PART_BYTES);
    if (ranges.length > MAX_PARTS) throw new Error('Too many parts: ' + ranges.length);
    const release = findOrCreateRelease_(repo);
    ranges.forEach((range, i) => {
      // One part: send the Drive file as it is. Several: read each part from Drive by byte range, so the whole zip
      // never has to sit in the script's memory at once.
      const blob = ranges.length === 1 ? file.getBlob() : driveRange_(fileIds[0], range[0], range[1]).getBlob();
      uploadAsset_(repo, release, partName(id, i, ranges.length), blob);
    });

    github_('post', '/repos/' + repo + '/dispatches', {
      event_type: EVENT_TYPE,
      client_payload: { id: id, parts: ranges.length, title: makeTitle(changed, id) },
    });

    PropertiesService.getScriptProperties().setProperty(
      'pending:' + id,
      JSON.stringify({ email: email, at: Date.now(), repo: repo })
    );
    tell_(email, 'Robot model: export received (#' + id + ')', 'We got your export for ' + (robot || repo) + ' (' + Math.round(size / 104857.6) /
      10 + ' MB) and started the build. In about 5 to 10 minutes you will get a second email with the result.\n\n' +
      'Your submission number is #' + id + '. Keep it in case something goes wrong. No email after 20 minutes? ' +
      'Tell a mentor and give them the number.');
  } catch (err) {
    console.error('Submission #' + id + ' failed: ' + err.stack);
    tell_(email, 'Robot model: something went wrong (#' + id + ')', 'Your file reached the form, but sending it to ' +
      'GitHub failed. This is not your fault. Tell a mentor and give them the number #' + id + '.', s.mentor);
  }
}

/** The names of the files inside the zip, read from its last bytes, or null if it is not a readable zip. */
function readZipNames_(fileId, size) {
  const tailStart = Math.max(0, size - ZIP_TAIL_BYTES);
  const tail = driveRange_(fileId, tailStart, size - 1).getContent();
  const end = findEndOfCentralDirectory(tail);
  if (!end || end.cdOffset + end.cdSize > size) return null;
  const cd =
    end.cdOffset >= tailStart
      ? tail.slice(end.cdOffset - tailStart, end.cdOffset - tailStart + end.cdSize)
      : driveRange_(fileId, end.cdOffset, end.cdOffset + end.cdSize - 1).getContent();
  return zipEntryNames(cd, end.entries);
}

/** Bytes start..end (inclusive) of a Drive file, through the Drive API's Range header. */
function driveRange_(fileId, start, end) {
  const res = UrlFetchApp.fetch('https://www.googleapis.com/drive/v3/files/' + fileId + '?alt=media', {
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken(), Range: 'bytes=' + start + '-' + end },
    muteHttpExceptions: true,
  });
  if (res.getResponseCode() !== 206 && res.getResponseCode() !== 200) {
    throw new Error('Drive read failed: HTTP ' + res.getResponseCode());
  }
  return res;
}

// ------------------------------------------------------------------------------------------------ results

/** The 5-minute trigger: email the result of every finished submission, and tidy up. */
function checkForResults() {
  const props = PropertiesService.getScriptProperties();
  const all = props.getProperties();
  const pending = Object.keys(all).filter((k) => k.indexOf('pending:') === 0);
  if (pending.length) {
    const s = settings_();
    const assetsByRepo = {}; // one listing per repo per run
    for (const key of pending) {
      const id = key.slice('pending:'.length);
      const info = JSON.parse(all[key]);
      const repo = info.repo || s.repo;
      if (!assetsByRepo[repo]) assetsByRepo[repo] = listAssets_(repo, findOrCreateRelease_(repo));
      const p5 = 'https://github.com/' + repo + '/blob/HEAD/docs/robot-model/P5-troubleshooting.md';
      const asset = assetsByRepo[repo].filter((a) => a.name === resultName(id))[0];
      if (asset) {
        const result = JSON.parse(downloadAsset_(asset).getDataAsString());
        result.id = id; // the number we gave out, whatever the file says
        const mail = resultEmail(result, p5);
        const cc = result.result === 'ready' || result.result === 'no_change' ? '' : s.mentor;
        tell_(info.email, mail.subject, mail.body, cc);
        github_('delete', '/repos/' + repo + '/releases/assets/' + asset.id);
        props.deleteProperty(key);
      } else if (Date.now() - info.at > RESULT_TIMEOUT_MINUTES * 60000) {
        tell_(info.email, 'Robot model: no result (#' + id + ')', 'The build for your export did not report back ' +
          'within ' + RESULT_TIMEOUT_MINUTES + ' minutes. This is not your fault. Tell a mentor and give them the ' +
          'number #' + id + '. They can look in the robot repo under Actions.', s.mentor);
        props.deleteProperty(key);
      }
    }
  }
  cleanUpOldUploads_();
}

/** Once a day, move form uploads older than KEEP_UPLOADS_DAYS to the Drive trash. */
function cleanUpOldUploads_() {
  const props = PropertiesService.getScriptProperties();
  const last = Number(props.getProperty('lastCleanup') || 0);
  if (Date.now() - last < 24 * 3600000) return;
  const cutoff = Date.now() - KEEP_UPLOADS_DAYS * 24 * 3600000;
  for (const response of FormApp.getActiveForm().getResponses()) {
    if (response.getTimestamp().getTime() > cutoff) continue;
    for (const r of response.getItemResponses()) {
      if (r.getItem().getType() !== FormApp.ItemType.FILE_UPLOAD) continue;
      for (const fileId of r.getResponse() || []) {
        try {
          const f = DriveApp.getFileById(fileId);
          if (!f.isTrashed()) f.setTrashed(true);
        } catch (err) {
          // Already deleted for good: nothing to do.
        }
      }
    }
  }
  props.setProperty('lastCleanup', String(Date.now()));
}

// ------------------------------------------------------------------------------------------------ GitHub

/** Call the GitHub REST API with the token. Throws with the status and GitHub's message on an error. */
function github_(method, path, body) {
  const options = {
    method: method,
    headers: {
      Authorization: 'Bearer ' + settings_().token,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
    },
    muteHttpExceptions: true,
  };
  if (body !== undefined) {
    options.contentType = 'application/json';
    options.payload = JSON.stringify(body);
  }
  const res = UrlFetchApp.fetch('https://api.github.com' + path, options);
  const code = res.getResponseCode();
  if (code >= 300) throw new Error('GitHub ' + method.toUpperCase() + ' ' + path + ': HTTP ' + code + ' ' +
    res.getContentText().slice(0, 300));
  return code === 204 ? null : JSON.parse(res.getContentText());
}

/** The draft release "cad-drops". Only people with write access see a draft (docs.github.com/en/rest/releases). */
function findOrCreateRelease_(repo) {
  const releases = github_('get', '/repos/' + repo + '/releases?per_page=100');
  const found = releases.filter((r) => r.draft && r.name === RELEASE_NAME)[0];
  if (found) return found;
  return github_('post', '/repos/' + repo + '/releases', {
    tag_name: RELEASE_NAME,
    name: RELEASE_NAME,
    draft: true,
    body: 'Holds Google Form uploads for the robot model workflow (cad2ascope). Leave it as a draft.',
  });
}

function listAssets_(repo, release) {
  return github_('get', '/repos/' + repo + '/releases/' + release.id + '/assets?per_page=100');
}

/** Upload one release asset (each must be under 2 GiB: docs.github.com, About releases). */
function uploadAsset_(repo, release, name, blob) {
  const res = UrlFetchApp.fetch(
    'https://uploads.github.com/repos/' + repo + '/releases/' + release.id + '/assets?name=' +
      encodeURIComponent(name),
    {
      method: 'post',
      contentType: 'application/octet-stream',
      payload: blob,
      headers: {
        Authorization: 'Bearer ' + settings_().token,
        Accept: 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
      },
      muteHttpExceptions: true,
    }
  );
  if (res.getResponseCode() !== 201) {
    throw new Error('Uploading ' + name + ' failed: HTTP ' + res.getResponseCode() + ' ' +
      res.getContentText().slice(0, 300));
  }
}

/**
 * Download a release asset. GitHub answers 200 or redirects (302) to a storage address; the docs say to handle both.
 * The redirect is followed by hand so the token is not sent to the storage server.
 */
function downloadAsset_(asset) {
  const res = UrlFetchApp.fetch(asset.url, {
    headers: { Authorization: 'Bearer ' + settings_().token, Accept: 'application/octet-stream' },
    followRedirects: false,
    muteHttpExceptions: true,
  });
  if (res.getResponseCode() === 200) return res.getBlob();
  const location = res.getHeaders()['Location'] || res.getHeaders()['location'];
  if (res.getResponseCode() !== 302 || !location) {
    throw new Error('Downloading ' + asset.name + ' failed: HTTP ' + res.getResponseCode());
  }
  return UrlFetchApp.fetch(location).getBlob();
}

// ------------------------------------------------------------------------------------------------ email

/** Email the student (and a copy to cc, if given). Nobody to tell if the form did not collect an address. */
function tell_(to, subject, body, cc) {
  if (!to) {
    console.warn('No email address for "' + subject + '". Turn on "Collect email addresses" (SETUP.md).');
    return;
  }
  const message = { to: to, subject: subject, body: body + '\n\n(Sent by the robot model form.)' };
  if (cc && cc.toLowerCase() !== to.toLowerCase()) message.cc = cc;
  MailApp.sendEmail(message);
}
