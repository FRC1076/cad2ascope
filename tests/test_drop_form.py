"""The Google Form route (docs/drop-form-plan.md): the Apps Script in templates/drop-form/ and the workflow's form steps.

The script's pure helpers run under Node when it is installed (skipped otherwise, like the Java tests without a JDK).
The rest checks that the script and the workflow agree on names, so a change to one cannot quietly break the other.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
FORM = ROOT / "templates" / "drop-form"
SCRIPT = FORM / "Code.gs"
WORKFLOW = ROOT / "templates" / "robot-repo" / ".github" / "workflows" / "update-robot-model.yml"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(
    NODE is None and not os.environ.get("CAD2ASCOPE_REQUIRE_NODE"), reason="Node is not installed"
)

RUNNER = """
const fs = require('fs');
const vm = require('vm');
const ctx = {};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), ctx);
const calls = JSON.parse(fs.readFileSync(0, 'utf8'));
ctx.__args = calls;
const out = vm.runInContext('__args.map(([f, a]) => globalThis[f](...a))', ctx);
process.stdout.write(JSON.stringify(out));
"""


def js(*calls: tuple[str, list]) -> list:
    """Call functions defined in Code.gs with JSON arguments; returns their results."""
    if NODE is None:
        pytest.fail("CAD2ASCOPE_REQUIRE_NODE is set but node is not installed")
    done = subprocess.run(
        [NODE, "-e", RUNNER, str(SCRIPT)], input=json.dumps(calls), capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def signed(data: bytes) -> list[int]:
    """Apps Script hands out bytes as signed numbers (-128..127)."""
    return [b - 256 if b > 127 else b for b in data]


def make_zip(names: list[str], comment: bytes = b"") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n in names:
            z.writestr(n, b"\xff\xfe" * 50)
        z.comment = comment
    return buf.getvalue()


def names_in(data: bytes):
    (end,) = js(("findEndOfCentralDirectory", [signed(data)]))
    if end is None:
        return None
    cd = data[end["cdOffset"] : end["cdOffset"] + end["cdSize"]]
    return js(("zipEntryNames", [signed(cd), end["entries"]]))[0]


# ----------------------------------------------------------------------------------------------- pure helpers


@needs_node
def test_reads_the_file_list_of_a_zip():
    names = ["robot/robot.urdf", "robot/meshes/Bracké.gltf", "robot/meshes/plate.bin"]
    data = make_zip(names, comment=b"made by a test")
    assert names_in(data) == [n.encode().decode("latin-1") for n in names]  # names come back byte by byte


@needs_node
def test_not_a_zip_has_no_file_list():
    assert names_in(b"GIF89a" + bytes(range(256)) * 4) is None


@needs_node
def test_check_zip_messages():
    ok, not_zip, big, unreadable, no_urdf = js(
        ("checkZip", ["export.zip", 12_000_000, ["r/robot.urdf", "r/meshes/a.gltf"]]),
        ("checkZip", ["export.step", 1000, []]),
        ("checkZip", ["export.zip", 200 * 1024 * 1024, []]),
        ("checkZip", ["export.zip", 1000, None]),
        ("checkZip", ["Robot - Jo.zip", 1000, ["r/a.gltf"]]),
    )
    assert ok == ""
    assert "is not a .zip" in not_zip
    assert "too big" in big and "Coarse" in big
    assert "not a zip we can open" in unreadable
    assert "no .urdf file" in no_urdf and "Format to URDF" in no_urdf


@needs_node
def test_parts_cover_every_byte_once():
    part = 40 * 1024 * 1024
    for size in (1, part - 1, part, part + 1, 101_000_000):
        (ranges,) = js(("partRanges", [size, part]))
        assert ranges[0][0] == 0 and ranges[-1][1] == size - 1
        assert all(b[0] == a[1] + 1 for a, b in zip(ranges, ranges[1:], strict=False))
        assert all(r[1] - r[0] + 1 <= part for r in ranges)
    assert js(("partRanges", [12_000_000, part]))[0] == [[0, 11_999_999]]  # a Coarse export goes up in one piece


@needs_node
def test_names_titles_and_allowed_list():
    one, second, title, empty, long, ok, blocked, anyone = js(
        ("partName", ["a3f9c1", 0, 1]),
        ("partName", ["a3f9c1", 1, 3]),
        ("makeTitle", ["  New intake\nplates,   week 4 ", "a3f9c1"]),
        ("makeTitle", ["   ", "a3f9c1"]),
        ("makeTitle", ["x" * 200, "a3f9c1"]),
        ("isAllowed", ["Student@District.org", "a@b.org, student@district.org"]),
        ("isAllowed", ["other@district.org", "a@b.org, student@district.org"]),
        ("isAllowed", ["other@district.org", ""]),
    )
    assert (one, second) == ("drop-a3f9c1.zip", "drop-a3f9c1.zip.part2")
    assert title == "Robot model: New intake plates, week 4"
    assert empty == "Robot model: form submission #a3f9c1"
    assert len(long) == len("Robot model: ") + 72 and long.endswith("...")
    assert (ok, blocked, anyone) == (True, False, True)


@needs_node
def test_result_emails():
    base = {"id": "a3f9c1", "pr_url": "https://github.com/o/r/pull/7", "run_url": "https://github.com/o/r/run/1"}
    mails = js(
        *[
            ("resultEmail", [{**base, "result": r, "errors": "Error: Mate j_arm has no mate limits."}, "P5"])
            for r in ("ready", "code_changes", "tests_failed", "no_change", "failed")
        ]
    )
    subjects = [m["subject"] for m in mails]
    assert subjects == [
        "Robot model ready for review (#a3f9c1)",
        "Robot model: robot code changes needed (#a3f9c1)",
        "Robot model: robot code test failed (#a3f9c1)",
        "Robot model: nothing changed (#a3f9c1)",
        "Robot model: build failed (#a3f9c1)",
    ]
    assert base["pr_url"] in mails[0]["body"] and base["pr_url"] in mails[1]["body"]
    assert "has no mate limits" in mails[4]["body"] and "P5" in mails[4]["body"]


@needs_node
def test_which_robot_finds_the_repo():
    robots_text = " 2026 robot = FRC1076/2026-Competition;2027 robot=FRC1076/2027-Competition; "
    (robots,) = js(("parseRobots", [robots_text]))
    assert robots == [
        {"name": "2026 robot", "repo": "FRC1076/2026-Competition"},
        {"name": "2027 robot", "repo": "FRC1076/2027-Competition"},
    ]
    one = robots[:1]
    got = js(
        ("robotRepo", [robots, "2027 Robot ", ""]),  # case and spaces don't matter
        ("robotRepo", [robots, "2025 robot", "o/fallback"]),  # a choice missing from ROBOTS never falls back
        ("robotRepo", [robots, "", ""]),  # two robots and no answer: no way to tell
        ("robotRepo", [one, "", ""]),  # one robot needs no question
        ("robotRepo", [[], "", "o/only"]),  # GITHUB_REPO alone, for a form without the question
        ("robotRepo", [[], "", ""]),
    )
    assert got == ["FRC1076/2027-Competition", "", "", "FRC1076/2026-Competition", "o/only", ""]


@needs_node
def test_bad_robots_line_names_the_piece():
    done = subprocess.run(
        [NODE, "-e", RUNNER, str(SCRIPT)],
        input=json.dumps([("parseRobots", ["2026 robot FRC1076/2026-Competition"])]),
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode != 0 and 'ROBOTS: "2026 robot FRC1076/2026-Competition"' in done.stderr


# ----------------------------------------------------------------------------------------------- script and workflow agree


def _workflow():
    wf = yaml.safe_load(WORKFLOW.read_text())
    return wf, wf[True] if True in wf else wf["on"]


def _const(name: str) -> str:
    return re.search(rf"^const {name} = '([^']+)';", SCRIPT.read_text(), re.M).group(1)


def test_event_type_and_release_name_match():
    _, triggers = _workflow()
    assert triggers["repository_dispatch"]["types"] == [_const("EVENT_TYPE")]
    assert triggers["push"]["paths"] == ["cad/drops/*.zip"]  # the drop route still works
    text = WORKFLOW.read_text()
    assert f'.name == "{_const("RELEASE_NAME")}"' in text


def test_asset_names_match():
    text = WORKFLOW.read_text()
    script = SCRIPT.read_text()
    assert 'name="drop-$ID.zip"' in text and "'drop-' + id + '.zip'" in script
    assert 'name="drop-$ID.zip.part$i"' in text and "'.zip.part' + (index + 1)" in script
    assert "assets?name=result-$ID.json" in text and "'result-' + id + '.json'" in script
    # The script never makes more parts than the workflow accepts, and its ids pass the workflow's check.
    assert re.search(r"^const MAX_PARTS = 9;", script, re.M) and '"$PARTS" =~ ^[1-9]$' in text
    assert "replace(/-/g, '').slice(0, 6)" in script and '"$ID" =~ ^[0-9a-f]{6}$' in text


def test_payload_keys_match():
    script = SCRIPT.read_text()
    payload = re.search(r"client_payload: \{([^}]*)\}", script).group(1)
    keys = set(re.findall(r"(\w+):", payload))
    used = set(re.findall(r"github\.event\.client_payload\.(\w+)", WORKFLOW.read_text()))
    assert used == keys == {"id", "parts", "title"}
    assert len(keys) <= 10  # repository_dispatch allows at most 10 top-level properties


def test_every_workflow_result_has_an_email():
    results = set(re.findall(r"result=(\w+)", WORKFLOW.read_text()))
    cases = set(re.findall(r"case '(\w+)':", SCRIPT.read_text()))
    assert results == {"failed", "ready", "code_changes", "tests_failed", "no_change"}
    assert results - {"failed"} == cases  # "failed" is the default branch of the switch


def test_form_steps_only_run_for_the_form_and_always_report():
    wf, _ = _workflow()
    steps = {s.get("name"): s for s in wf["jobs"]["update"]["steps"]}
    assert steps["Get the zip from the form upload"]["if"] == "github.event_name == 'repository_dispatch'"
    for name in ("Tell the form what happened", "Delete the form upload"):
        assert steps[name]["if"].startswith("always() && steps.form.outputs.release")
    names = list(steps)
    assert names.index("Tell the form what happened") < names.index(
        "Fail if the generated code did not compile or pass its tests"
    )
    assert "set -o pipefail" in steps["Build the model, robot code, previews and sweep log"]["run"]


def test_manifest_scopes():
    manifest = json.loads((FORM / "appsscript.json").read_text())
    assert manifest["runtimeVersion"] == "V8"
    assert sorted(manifest["oauthScopes"]) == sorted(
        [
            "https://www.googleapis.com/auth/forms.currentonly",
            "https://www.googleapis.com/auth/drive",
            "https://www.googleapis.com/auth/script.external_request",
            "https://www.googleapis.com/auth/script.send_mail",
            "https://www.googleapis.com/auth/script.scriptapp",
        ]
    )


def test_script_sends_nothing_about_the_student_to_github():
    """The robot repos are public: the email address must never be part of a GitHub request."""
    script = SCRIPT.read_text()
    github_calls = re.findall(r"github_\([^;]*?\);", script, re.S) + re.findall(r"uploadAsset_\([^;]*?\);", script)
    assert github_calls and not any("email" in c for c in github_calls)


def test_p5_form_email_subjects_exist_in_the_script():
    p5 = (ROOT / "templates" / "robot-repo" / "docs" / "robot-model" / "P5-troubleshooting.md").read_text()
    section = p5.split("## Emails from the robot model form", 1)[1].split("\n## ", 1)[0]
    subjects = re.findall(r"^\| `([^`]+)` \|", section, re.M)
    assert len(subjects) == 6
    script = SCRIPT.read_text()
    assert all(s in script for s in subjects), [s for s in subjects if s not in script]
