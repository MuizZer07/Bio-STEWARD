"""CLI contracts for the human-first cockpit."""

import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Literal

import jsonschema
import pytest
from pydantic import BaseModel

from steward import authorize as az
from steward import exchange as xc
from steward.cockpit_actions import action
from steward.fsutil import git_run
from steward.interface_schemas import SCHEMAS
from steward.models import load_config

ROOT = Path(__file__).resolve().parents[1]
NOW = "2026-11-30T12:00:00Z"
PEER, PROJECT = "QZX", "QZY"


def _id(number, kind="REQ"):
    return f"{PEER}-{kind}-{number:03d}"


def _git(root, *args):
    result = git_run(root, *args, text=True)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


@pytest.fixture
def cockpit_repo(cli, tmp_path, monkeypatch):
    root = tmp_path / "workspace"
    root.mkdir()
    monkeypatch.setenv("STEWARD_CONFIG_HOME", str(tmp_path / "config"))
    _git(root, "init", "-q", "-b", "main")
    assert cli("init", "--repo", root, "--no-prompt")[0] == 0
    config = root / "steward.toml"
    config.write_text(config.read_text() + f'\n[session]\n\n[exchange]\ncode = "{PROJECT}"\n')
    _git(root, "add", "-A")
    _git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.org", "-c", "commit.gpgSign=false",
         "commit", "-qm", "Set up the workspace")
    xc.init(root, PROJECT)
    return root


def _message(root, number, day, kind="request", body="## Need\n\nReview the **baseline**. Later details."):
    iid = _id(number, "RSP" if kind == "response" else "REQ")
    fields = {"schema": "steward.exchange/1", "id": iid, "kind": kind, "from": PEER, "to": PROJECT,
              "title": "Review the baseline", "filed": date.fromisoformat(day)}
    if kind == "response":
        fields["responds_to"] = f"{PROJECT}-REQ-001"
    (root / "exchange/inbox" / f"{iid}.md").write_text(xc.render(fields, body))
    return iid


def _payload(root, number, *, expires="2099-01-01T00:00:00Z", repo_id=None):
    queue = root / ".steward/pending"
    queue.mkdir(parents=True, exist_ok=True)
    nonce = f"{number:032x}"
    path = queue / f"{nonce}.txt"
    path.write_text(az.render({"repo_id": repo_id or load_config(root).steward.repo_id, "action": "spend",
                               "object": "sha256:" + "1" * 64, "scope": "-", "budget": "none", "expires": expires,
                               "baseline": _git(root, "rev-parse", "HEAD"), "nonce": nonce}, "Review the budget."))
    os.utime(path, (1_790_000_000 + number, 1_790_000_000 + number))
    return path


def _document(cli, root, *args, expected_code=0):
    code, out, err = cli(*args, "--repo", root, "--format", "json")
    assert code == expected_code, err
    doc = json.loads(out)
    name = doc["schema"].replace("/", "-") + ".schema.json"
    jsonschema.validate(doc, json.loads((ROOT / "schemas" / name).read_text()))
    SCHEMAS[name].model_validate(doc)
    return doc


def test_stw068_b1_resume_and_bounded_handoff(cli, cockpit_repo):
    root = cockpit_repo
    ids = [_message(root, n, f"2026-11-{n + 10}") for n in range(1, 8)]
    code, _, err = cli("session", "close", "--repo", root, "--decisions-logged", "--allow-dirty",
                       "--tests", "48 passed", "--next", "Review the baseline.", "--next", "Draft the methods.",
                       "--read-first", "development/DECISIONS.md", "--read-first", "../outside.md")
    assert code == 0, err
    written = (root / "development/HANDOFF.md").read_text()
    summary = "Some project records still have uncommitted changes. Next, review the baseline."
    assert written.startswith("# Session handoff\n\n## Where things stand\n\n" + summary)
    assert "\n## Signature\n" in written and "Draft the methods." in written and "48 passed" in written
    exchange_line = next(line for line in written.splitlines() if line.startswith("- Exchange:"))
    assert "7 open (7 received)" in exchange_line
    assert all(iid not in exchange_line for iid in ids[:2])
    positions = [exchange_line.index(iid) for iid in reversed(ids[2:])]
    assert positions == sorted(positions)
    doc = _document(cli, root, "next", "--now", NOW)
    resume = doc["resume"]
    assert resume["summary"] == summary
    assert resume["read_first"] == ["development/DECISIONS.md"]
    schema = json.loads((ROOT / "schemas/steward.next-0.1.schema.json").read_text())
    for key, value in (("read_first", ["../outside.md"]), ("summary", ["A sentence."])):
        original = resume[key]
        resume[key] = value
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(doc, schema)
        resume[key] = original


def test_stw068_b1_exchange_facts_and_record_keys(cli, cockpit_repo):
    root = cockpit_repo
    request = _message(root, 1, "2026-11-29")
    response = _message(root, 2, "2026-11-30", "response",
                        "## Decision\n\n**Verified**: The result is [recorded](record.md). More details.\n## Evidence\nLater.")
    assert cli("exchange", "state", response, "acknowledged", "--repo", root)[0] == 0
    pending = _payload(root, 1)
    next_doc = _document(cli, root, "next", "--now", NOW)
    notifications = _document(cli, root, "notifications", "--now", NOW)
    rows = {r["item_key"]: r for r in notifications["items"]}
    for row in next_doc["waiting_on_human"]:
        note = rows[row["item_key"]]
        assert note["action"] == row["action"]
        if row["kind"] == "exchange":
            assert note["excerpt"] == row["excerpt"] and note["decision"] == row["decision"]
    assert rows[f"exchange:{request}"]["excerpt"] == "Review the baseline."
    assert rows[f"exchange:{request}"]["decision"] is None
    assert rows[f"exchange:{request}"]["action"] == {"kind": "reply", "target": request}
    assert rows[f"exchange:{response}"]["excerpt"] == "Verified: The result is recorded."
    assert rows[f"exchange:{response}"]["decision"] == "verified"
    assert rows[f"exchange:{response}"]["action"] == {"kind": "record_noted", "target": response}
    assert rows[f"approval:{pending.stem}"]["action"] == {"kind": "review_approval", "target": pending.stem}
    assert xc.display_facts("## Need\n\n" + "a" * 201, "request") == {"excerpt": "a" * 200, "decision": None}


def test_stw068_b1_tidy_and_readiness_actions(cli, cockpit_repo):
    root = cockpit_repo
    iid = _message(root, 1, "2026-10-01")
    (root / "CHANGELOG.md").write_text("# Changes\n\n## 0.1.0\n")
    tidy = _document(cli, root, "tidy", "--now", NOW)
    assert tidy["items"][0]["action"] == {"kind": "open_message", "target": iid}
    read = _document(cli, root, "release", "readiness", "0.1.0", expected_code=1)
    actions = {row["id"]: row.get("action") for row in read["items"]}
    assert actions["changelog"] == {"kind": "open_file", "target": "CHANGELOG.md"}
    assert actions["gate"] == {"kind": "run_check", "target": "default"}


def test_stw068_b1_action_schema_checks_kind_target_and_shape(cli, cockpit_repo):
    root = cockpit_repo
    _message(root, 1, "2026-11-29")
    doc = _document(cli, root, "notifications", "--now", NOW)
    schema = json.loads((ROOT / "schemas/steward.notifications-0.1.schema.json").read_text())
    row = doc["items"][0]
    for kind, target in [("pull_peer", PEER), ("open_sprint", "sprint-1/T2"), ("open_file", "docs/read me.md"),
                         ("run_check", "default"), ("review_approval", "a" * 32),
                         *[(verb, _id(1)) for verb in ("open_message", "reply", "record_noted")]]:
        row["action"] = {"kind": kind, "target": target}
        jsonschema.validate(doc, schema)
    for key, value in (("item_key", {}), ("excerpt", "a" * 201), ("decision", [])):
        original = row[key]
        row[key] = value
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(doc, schema)
        row[key] = original
    for invalid in ({"kind": "open_file", "target": "../outside"}, {"kind": "open_file", "target": "/absolute"},
                    {"kind": "open_file", "target": "docs/../outside"}, {"kind": "reply", "target": "--fetch"},
                    {"kind": "run_check", "target": "steward check"}, {"kind": "open_sprint", "target": "foo/.."},
                    {"kind": "pull_peer", "target": "git fetch"}, {"kind": "review_approval", "target": "no"},
                    {"kind": "execute", "target": _id(1)}, {"kind": "reply", "target": _id(1), "command": "echo"}):
        row["action"] = invalid
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(doc, schema)
    outside = root.parent / "outside.md"
    outside.touch()
    (root / "link.md").symlink_to(outside)
    assert action(root, "open_file", "link.md") == {}


def test_stw068_b1_one_zero_client_reads_augmented_output(cli, cockpit_repo):
    class ResumeV10(BaseModel):
        path: str
        age_days: float | None
        committed: bool
        next: list[str]
        open_decisions: list[str]
        command: str

    class EntryV10(BaseModel):
        kind: Literal["signature", "decision", "exchange", "task_waiting", "task_failed", "task_done", "task_running",
                      "task_ordered", "task_review", "task_limited"]
        id: str
        title: str
        source: str
        command: str
        time: str | None

    class NextV10(BaseModel):
        resume: ResumeV10 | None
        waiting_on_human: list[EntryV10]
        waiting_on_agents: list[EntryV10]

    root = cockpit_repo
    iid = _message(root, 1, "2026-11-29")
    (root / "development/HANDOFF.md").write_text(
        "## State\n- Tests (as reported): 48 passed.\n\n## Next\n1. Review the baseline.\n"
        "\n## Read first\n- [Decisions](development/DECISIONS.md)\n")
    doc = _document(cli, root, "next", "--now", NOW)
    assert doc["resume"]["read_first"] == ["development/DECISIONS.md"]
    assert "48 passed" in doc["resume"]["summary"]
    legacy = NextV10.model_validate(doc)
    assert legacy.resume.next == ["Review the baseline."]
    assert legacy.waiting_on_human[0].id == iid
    assert legacy.waiting_on_human[0].command.startswith("steward exchange respond ")
    (root / "development/HANDOFF.md").write_text(
        "## State\n- The baseline run finished.\n\n## Next\n1. T12: Review the baseline.\n")
    assert _document(cli, root, "next", "--now", NOW)["resume"]["summary"] == (
        "The baseline run finished. Next, review the baseline.")


def test_stw068_b1_exchange_state_reports_each_result(cli, cockpit_repo):
    root = cockpit_repo
    newer = _message(root, 2, "2026-11-30", "response")
    older = _message(root, 1, "2026-11-29", "response")
    assert cli("exchange", "state", newer, older, "acknowledged", "--repo", root)[0] == 0
    missing = _id(3, "RSP")
    code, out, err = cli("exchange", "state", newer, missing, older, "noted", "--repo", root)
    assert code != 0 and missing in err
    assert out.splitlines() == [f"{newer}: noted", f"{older}: noted"]
    assert {iid: xc.current(history) for iid, history in xc.states(root).items()} == {newer: "noted", older: "noted"}


def test_stw068_b1_waiting_only_and_prune_filters(cli, cockpit_repo, monkeypatch):
    root = cockpit_repo
    expired = _payload(root, 1, expires="2000-01-01T00:00:00Z")
    waiting, unverified, signed = (_payload(root, n) for n in (2, 3, 4))
    foreign = _payload(root, 5, repo_id="different")
    # Write local tag refs and substitute verification. The test never signs a tag.
    tags = [f"refs/tags/steward/auth/{path.stem}" for path in (unverified, signed)]
    head = _git(root, "rev-parse", "HEAD")
    refs = root / ".git" / "refs/tags/steward/auth"
    refs.mkdir(parents=True)
    for tag in tags:
        (refs / Path(tag).name).write_text(head + "\n")

    def verify(_root, _repo_id, tag, _data):
        if tag.endswith(unverified.stem):
            raise az.AuthError("signature", "could not verify")

    monkeypatch.setattr(az, "_verify_pending_tag", verify)
    args = ("authorize", "pending", "--waiting-only")
    doc = _document(cli, root, *args)
    assert doc["waiting"] == 2
    assert [row["state"] for row in doc["items"]] == ["unverified", "waiting"]
    assert doc["items"][0]["sign_argv"] is None and doc["items"][0]["reason"]
    text = cli(*args, "--repo", root)[1]
    assert "unverified" in text and "expired" not in text and "foreign" not in text
    args = ("authorize", "prune", "--repo", root, "--expired", "--signed")
    code, out, err = cli(*args)
    assert code != 0 and "terminal" in err and expired.exists() and signed.exists()
    assert out.index(signed.name) < out.index(expired.name)
    code, out, err = cli(*args, "--yes")
    assert code == 0, err
    assert not expired.exists() and not signed.exists()
    assert all(path.exists() for path in (waiting, unverified, foreign))
    assert all(_git(root, "rev-parse", tag) == head for tag in tags)


def test_stw068_b1_prune_confirms_and_skips_changed_or_linked_files(cli, cockpit_repo, monkeypatch):
    root = cockpit_repo
    ready, changed, linked = (_payload(root, n, expires="2020-01-01T00:00:00Z") for n in (1, 2, 3))
    waiting = _payload(root, 4)
    outside = root / "keep.txt"
    linked.rename(outside)
    linked.symlink_to(outside)
    args = ("authorize", "prune", "--repo", root)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "")
    code, out, err = cli(*args)
    assert code == 0 and "Kept all files" in out and ready.exists(), err

    def confirm(prompt):
        assert "[y/N]" in prompt
        printed = cli.capsys.readouterr().out
        assert ready.name in printed and changed.name in printed and linked.name not in printed
        assert waiting.name not in printed
        changed.write_text("A replacement")
        return "y"

    monkeypatch.setattr("builtins.input", confirm)
    code, out, err = cli(*args)
    assert code != 0 and "changed after it was listed" in err
    assert not ready.exists() and changed.read_text() == "A replacement" and linked.is_symlink() and outside.is_file()
    assert waiting.exists()
    queue = changed.parent
    elsewhere = root / "saved-queue"
    queue.rename(elsewhere)
    queue.symlink_to(elsewhere, target_is_directory=True)
    code, _, err = cli(*args, "--yes")
    assert code != 0 and "cannot read the pending folder" in err and (elsewhere / changed.name).is_file()


def test_stw068_b1_init_defaults_without_prompt(cli, tmp_path, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("init requested input"))
    preview = cli("init", "--repo", tmp_path, "--no-prompt", "--dry-run")
    assert preview[0] == 0 and "steward.toml" in preview[1] and not (tmp_path / "steward.toml").exists()
    code, out, err = cli("init", "--repo", tmp_path, "--no-prompt")
    assert code == 0 and "steward.toml" in out, err
    assert load_config(tmp_path).steward.profile == "exploratory"


def test_stw068_b1_prune_never_offers_a_waiting_request(cli, cockpit_repo):
    root = cockpit_repo
    waiting = _payload(root, 5)
    code, out, err = cli("authorize", "prune", "--repo", root, "--yes")
    assert code == 0 and "No matching pending authorization files." in out, err
    assert waiting.exists()


def test_stw068_b1_excerpt_keeps_placeholders_and_drops_html():
    facts = xc.display_facts("## Need\nThe title is `Re: <peer item's title>` and <b>bold</b> stays.\n", "defect")
    assert facts["excerpt"] == "The title is Re: <peer item's title> and bold stays."
