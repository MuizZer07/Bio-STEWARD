"""A02 sprint history on both worked examples and the toolkit's sprint records."""

import json
import shutil
from collections import Counter
from datetime import datetime

import pytest

from conftest import REPO
from steward import ledger, sprint
from steward.models import load_config
from test_cockpit_w03 import needs_git, sh
from test_interface import GOLDEN, machine_example  # noqa: F401
from test_interface_w02 import _valid
from test_v0240_timeline_events import _check_golden, no_network  # noqa: F401

SPRINT = """schema = "steward.sprint/0.1"

[sprint]
id = "{sid}"
window = {{ start = {start}, end = {end} }}
dispatch = "auto"
max_parallel = 2

[[task]]
id = "T1"
title = "Summarize the records"
agent = "auto"
prompt = "Write a summary."
done = ["true"]

[[task]]
id = "T2"
title = "Check the summary"
agent = "shell"
command = "true"
done = ["true"]
after = ["T1"]
"""


def write_sprint(root, sid, start, end):
    path = sprint.path(root, sid)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SPRINT.format(sid=sid, start=start, end=end), encoding="utf-8")


def test_sprint_list_golden(cli, machine_example, monkeypatch, no_network):
    name, root = machine_example
    write_sprint(root, "a-new", "2026-11-28T09:00:00-05:00", "2026-11-28T17:00:00-05:00")
    write_sprint(root, "z-old", "2026-11-28T15:00:00+02:00", "2026-11-28T17:00:00+02:00")
    monkeypatch.setattr(ledger, "_now", lambda: "2026-11-28T14:00:00Z")
    log = sprint.led(root, "a-new", load_config(root).steward.repo_id)
    log.append("opened", {"tasks": ["T1", "T2"]})
    for second, agent in enumerate(("codex", "codex", "claude-code"), start=1):
        time = f"2026-11-28T14:00:0{second}Z"
        log.append("state", {"task": "T1", "state": "running", "agent": agent, "time": time})
        log.append("state", {"task": "T1", "state": "review", "time": time})
        if agent == "codex":
            log.append("state", {"task": "T1", "state": "rework", "by": "master", "time": time})
    log.append("state", {"task": "T1", "state": "done", "accepted": True, "by": "master",
                         "commit": "a" * 40, "time": "2026-11-28T14:00:04Z"})
    log.append("state", {"task": "T2", "state": "running", "agent": "shell", "time": "2026-11-28T14:00:05Z"})
    (root / sprint.DIR / "a-new-report.md").write_text("# Sprint a-new\n", encoding="utf-8")

    code, out, err = cli("sprint", "list", "--repo", root, "--format", "json")
    assert (code, err) == (0, "")
    doc = _valid(json.loads(out))
    newest, older = doc["sprints"]
    assert [newest["id"], older["id"]] == ["a-new", "z-old"]
    assert newest["state_counts"] == {"done": 1, "running": 1}
    assert newest["agents"] == [{"agent": agent, "tasks": 1} for agent in ("shell", "claude-code", "codex")]
    assert (newest["accepted"], newest["reworked"], newest["elapsed_seconds"]) == (1, 1, 5)
    assert older["agents"] == [] and older["started"] is None and older["elapsed_seconds"] is None
    _check_golden(GOLDEN / f"{name}.sprints.json", out)

    code, text, err = cli("sprint", "list", "--repo", root)
    assert (code, err) == (0, "")
    assert text.index("a-new") < text.index("z-old")
    assert "development/sprints/a-new-report.md" in text and "elapsed 5s" in text


@needs_git
def test_sprint_list_counts_merged_branches(cli, example, no_network):
    write_sprint(example, "day", "2026-11-28T09:00:00Z", "2026-11-28T17:00:00Z")
    sh(example, "git", "init", "-q", "-b", "main")
    sh(example, "git", "config", "user.name", "Test")
    sh(example, "git", "config", "user.email", "test@example.invalid")
    sh(example, "git", "commit", "--allow-empty", "-qm", "Checked commit")
    checked = sh(example, "git", "rev-parse", "HEAD")
    sh(example, "git", "branch", "included")
    sh(example, "git", "switch", "-qc", "ahead")
    sh(example, "git", "commit", "--allow-empty", "-qm", "Later work")
    sh(example, "git", "switch", "-q", "main")

    log = sprint.led(example, "day", load_config(example).steward.repo_id)
    log.append("opened", {"tasks": ["T1", "T2"]})
    for task, branch in (("T1", "included"), ("T2", "ahead")):
        log.append("state", {"task": task, "state": "done", "branch": branch, "commit": checked})

    code, out, err = cli("sprint", "list", "--repo", example, "--format", "json")
    assert (code, err) == (0, "")
    assert _valid(json.loads(out))["sprints"][0]["merged"] == 1


def test_sprint_list_agrees_with_status_on_repository_records(cli, example, no_network):
    source = REPO / sprint.DIR
    if not source.is_dir():
        pytest.skip("the toolkit's sprint records are private")
    plans = sorted(source.glob("*.toml"))
    assert plans
    target = example / sprint.DIR
    target.mkdir()
    for pattern in ("*.toml", "*.jsonl", "*-report.md"):
        for path in source.glob(pattern):
            shutil.copy2(path, target / path.name)

    code, out, err = cli("sprint", "list", "--repo", example, "--format", "json")
    assert (code, err) == (0, "")
    rows = _valid(json.loads(out))["sprints"]
    assert {row["path"] for row in rows} == {f"{sprint.DIR}/{path.name}" for path in plans}
    order = [(datetime.fromisoformat(row["window"]["start"]), row["id"]) for row in rows]
    assert order == sorted(order, reverse=True)
    for row in rows:
        code, out, err = cli("sprint", "status", row["id"], "--repo", example, "--format", "json")
        assert (code, err) == (0, ""), row["id"]
        status = json.loads(out)
        assert row["window"] == status["window"]
        assert row["dispatch"] == status["dispatch"]
        assert row["task_count"] == len(status["tasks"])
        assert row["state_counts"] == Counter(task["state"] for task in status["tasks"])


def test_sprint_list_without_records(cli, example):
    assert cli("sprint", "list", "--repo", example) == (0, "No sprints recorded.\n", "")
    code, out, err = cli("sprint", "list", "--repo", example, "--format", "json")
    assert (code, err) == (0, "")
    assert _valid(json.loads(out))["sprints"] == []


@pytest.mark.parametrize("bad_record", ["mismatched plan", "torn ledger", "linked plan"])
def test_sprint_list_reports_invalid_records(cli, example, bad_record):
    write_sprint(example, "day", "2026-11-28T09:00:00Z", "2026-11-28T17:00:00Z")
    plan = sprint.path(example, "day")
    if bad_record == "mismatched plan":
        plan.rename(sprint.path(example, "renamed"))
    elif bad_record == "torn ledger":
        sprint.ledger_path(example, "day").write_text("{", encoding="utf-8")
    else:
        dest = plan.rename(example / "outside.toml")
        plan.symlink_to(dest)
    code, out, err = cli("sprint", "list", "--repo", example, "--format", "json")
    assert code == 65 and not out
    assert {"mismatched plan": "file name", "torn ledger": "not intact", "linked plan": "through a link"}[bad_record] in err
