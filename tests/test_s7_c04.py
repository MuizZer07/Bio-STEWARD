"""S7 (C04): the open points, process side.

1. `release readiness` item 2 is not applicable without a CHANGELOG; it fails only when the file lacks the entry.
2. `session history --show COMMIT` prints the handoff as committed; `steward.handoffs/0.1` gives `show_argv`.
3. `tokens trend` takes the log options of `tokens report` (`--claude`, `--codex`, `--gemini`).
4. `sprint close ID` (stop, report, closed; refused while a task runs); `closed` in `sprint list` and `sprint status`;
   readiness item 5 does not count a closed sprint; a stopped sprint whose tasks are done or skipped is closed.
5. `sprint serial -- CMD…` runs CMD under the sprint's serial lock (repository-wide outside a sprint).

Rewrite the goldens with STEWARD_UPDATE_GOLDENS=1 pytest tests/test_s7_c04.py
"""

import datetime as dt
import fcntl
import json
import os
import re
import sys
import threading
import time

import pytest

from steward import ledger, release_readiness as rr, sprint
from steward.models import load_config
from test_interface import GOLDEN, _golden_bytes, machine_example  # noqa: F401
from test_interface_w02 import _valid
from test_v0240_timeline_events import _check_golden, no_network  # noqa: F401
from test_v0270_a01 import _commit, _git, _handoff
from test_v0270_sprint_history import write_sprint
from test_v0270_tokens_trend_a03 import _seed

NOW = dt.datetime(2026, 11, 28, 12, 0, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def _outside_any_sprint(monkeypatch):
    """The suite itself may run inside a sprint task (or under its serial lock); these tests set their own scope."""
    for name in ("STEWARD_SPRINT_ID", "STEWARD_SPRINT_TASK", "STEWARD_SPRINT_BRANCH", "STEWARD_SPRINT_BASE",
                 sprint.SERIAL_ENV):
        monkeypatch.delenv(name, raising=False)


# ---------------------------------------------------------------- 1. readiness item 2
def test_C04_changelog_not_applicable_without_a_changelog(tmp_path):
    item = rr.changelog(tmp_path, "1.0.0")
    assert (item["state"], item["fix"]) == (rr.NA, None)
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n## 0.9.0\n- before\n", encoding="utf-8")
    item = rr.changelog(tmp_path, "1.0.0")
    assert item["state"] == rr.FAIL and "0.9.0" in item["detail"] and item["fix"] == "CHANGELOG.md"
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0\n- now\n", encoding="utf-8")
    assert rr.changelog(tmp_path, "1.0.0")["state"] == rr.PASS


def test_C04_changelog_link_is_not_read(tmp_path):
    (tmp_path / "elsewhere.md").write_text("## 1.0.0\n", encoding="utf-8")
    (tmp_path / "CHANGELOG.md").symlink_to(tmp_path / "elsewhere.md")
    item = rr.changelog(tmp_path, "1.0.0")
    assert item["state"] == rr.FAIL and "link" in item["detail"]


# ---------------------------------------------------------------- 4. closing a sprint
OPEN_START, OPEN_END = "2026-11-28T09:00:00Z", "2026-11-28T17:00:00Z"
WINDOW = {"start": dt.datetime(2026, 11, 28, 9, tzinfo=dt.timezone.utc),
          "end": dt.datetime(2026, 11, 28, 17, tzinfo=dt.timezone.utc)}


def _sprint(root, sid="day", start=OPEN_START, end=OPEN_END):
    write_sprint(root, sid, start, end)
    return sprint.led(root, sid, load_config(root).steward.repo_id)


def _finish(log, t2="done"):
    log.append("opened", {"tasks": ["T1", "T2"]})
    log.append("state", {"task": "T1", "state": "running", "agent": "shell", "branch": "sprint/x/T1"})
    log.append("state", {"task": "T1", "state": "checking"})
    log.append("state", {"task": "T1", "state": "done", "checks": [{"command": "true", "exit": 0}]})
    if t2 == "done":
        log.append("state", {"task": "T2", "state": "running", "agent": "shell", "branch": "sprint/x/T2"})
        log.append("state", {"task": "T2", "state": "checking"})
        log.append("state", {"task": "T2", "state": "done", "checks": [{"command": "true", "exit": 0}]})
    elif t2 == "skipped":
        log.append("order", {"task": "T2", "order": "skip", "by": "human", "reason": "not needed"})
    elif t2 == "running":
        log.append("state", {"task": "T2", "state": "running", "agent": "shell", "branch": "sprint/x/T2"})
    elif t2 == "failed":
        log.append("state", {"task": "T2", "state": "running", "agent": "shell", "branch": "sprint/x/T2"})
        log.append("state", {"task": "T2", "state": "failed", "checks": [{"command": "true", "exit": 1}]})


def _closed(root, sid="day"):
    sf = sprint.load(root, sid)
    evs = sprint.events(root, sid)
    return sprint.closed(evs, sprint.states(sf, evs))


def test_C04_close_records_stop_report_and_closed(cli, example, monkeypatch, no_network):
    monkeypatch.setattr(ledger, "_now", lambda: "2026-11-28T12:00:00Z")
    _finish(_sprint(example), t2="failed")
    assert _closed(example) is None
    code, out, err = cli("sprint", "close", "day", "--repo", example)
    assert (code, err) == (0, "")
    assert "closed" in out and "development/sprints/day-report.md" in out
    kinds = [e["kind"] for e in sprint.events(example, "day")]
    assert kinds[-2:] == ["stop", "closed"]
    assert (example / sprint.DIR / "day-report.md").read_text(encoding="utf-8").startswith("# Sprint day")
    closed = sprint.events(example, "day")[-1]
    assert closed["report"] == "development/sprints/day-report.md" and closed["states"] == {"done": 1, "failed": 1}
    assert _closed(example) == {"time": "2026-11-28T12:00:00Z", "via": "close"}
    # closing again records nothing
    code, out, err = cli("sprint", "close", "day", "--repo", example)
    assert code == 0 and "closed already" in out
    assert len(sprint.events(example, "day")) == len(kinds)


def test_C04_close_keeps_an_earlier_stop(cli, example, no_network):
    log = _sprint(example)
    _finish(log, t2="failed")
    log.append("stop", {"now": False, "by": "human"})
    code, _, err = cli("sprint", "close", "day", "--repo", example)
    assert code == 0, err
    kinds = [e["kind"] for e in sprint.events(example, "day")]
    assert kinds.count("stop") == 1 and kinds[-1] == "closed"


def test_C04_close_writes_the_report_for_a_done_task_without_a_branch(cli, example, no_network):
    log = _sprint(example)
    log.append("opened", {"tasks": ["T1", "T2"]})
    for task in ("T1", "T2"):  # a hand-written ledger: done with no branch recorded
        log.append("state", {"task": task, "state": "done", "checks": []})
    code, _, err = cli("sprint", "close", "day", "--repo", example)
    assert code == 0, err
    assert "? @ ?" in (example / sprint.DIR / "day-report.md").read_text(encoding="utf-8")


def test_C04_close_refused_while_a_task_runs(cli, example, no_network):
    _finish(_sprint(example), t2="running")
    before = len(sprint.events(example, "day"))
    code, out, err = cli("sprint", "close", "day", "--repo", example)
    assert code == 65 and "T2 running" in err and not out
    assert len(sprint.events(example, "day")) == before  # nothing recorded
    assert not (example / sprint.DIR / "day-report.md").exists()


@pytest.mark.parametrize("t2, expected", [("done", "stop"), ("skipped", "stop"), ("failed", None), ("ready", None)])
def test_C04_a_stopped_sprint_with_its_work_finished_is_closed(example, t2, expected):
    log = _sprint(example)
    _finish(log, t2=t2)
    assert _closed(example) is None
    log.append("stop", {"now": False, "by": "human"})
    closed = _closed(example)
    assert (closed or {}).get("via") == expected


def test_C04_closed_in_list_and_status_goldens(cli, machine_example, monkeypatch, no_network):  # noqa: F811
    name, root = machine_example
    monkeypatch.setattr(ledger, "_now", lambda: "2026-11-28T14:00:00Z")
    _finish(_sprint(root, "a-closed", "2026-11-27T09:00:00Z", "2026-11-27T17:00:00Z"), t2="failed")
    assert cli("sprint", "close", "a-closed", "--repo", root)[0] == 0
    stopped = _sprint(root, "b-stopped", "2026-11-26T09:00:00Z", "2026-11-26T17:00:00Z")
    _finish(stopped, t2="skipped")
    stopped.append("stop", {"now": False, "by": "human"})
    _finish(_sprint(root, "c-open", "2026-11-25T09:00:00Z", "2026-11-25T17:00:00Z"), t2="ready")

    code, out, err = cli("sprint", "list", "--repo", root, "--format", "json")
    assert (code, err) == (0, "")
    doc = _valid(json.loads(out))
    assert out == _golden_bytes(doc)
    rows = {r["id"]: r for r in doc["sprints"]}
    assert [r["id"] for r in doc["sprints"]] == ["a-closed", "b-stopped", "c-open"]  # newest first
    assert rows["a-closed"]["closed"] == {"time": "2026-11-28T14:00:00Z", "via": "close"}
    assert rows["b-stopped"]["closed"] == {"time": "2026-11-28T14:00:00Z", "via": "stop"}
    assert "closed" not in rows["c-open"]  # optional: absent while a sprint is not closed
    _check_golden(GOLDEN / f"{name}.sprints-closed.json", out)
    code, text, _ = cli("sprint", "list", "--repo", root)
    assert "a-closed  " in text and re.search(r"a-closed .*  closed\n", text)
    assert "closed 2026-11-28T14:00:00Z (sprint close)" in text
    assert "stopped; every task done or skipped" in text

    code, out, err = cli("sprint", "status", "a-closed", "--repo", root, "--format", "json")
    assert (code, err) == (0, "")
    status = _valid(json.loads(out))
    assert status["closed"] == {"time": "2026-11-28T14:00:00Z", "via": "close"}
    _check_golden(GOLDEN / f"{name}.sprint-status-closed.json", out)
    code, out, _ = cli("sprint", "status", "c-open", "--repo", root, "--format", "json")
    assert "closed" not in _valid(json.loads(out))
    code, text, _ = cli("sprint", "status", "b-stopped", "--repo", root)
    assert "closed: 2026-11-28T14:00:00Z (stopped; every task done or skipped); nothing more starts" in text


def test_C04_readiness_does_not_count_a_closed_sprint(example):
    log = _sprint(example)
    _finish(log, t2="failed")
    item = rr.sprints(example, NOW)
    assert item["state"] == rr.FAIL and "day T2 failed" in item["detail"]
    log.append("stop", {"now": False, "by": "human"})
    log.append("closed", {"by": "human", "report": "development/sprints/day-report.md", "states": {}})
    item = rr.sprints(example, NOW)
    assert item["state"] == rr.PASS and item["detail"] == "no sprint window is open; 1 closed"


def test_C04_readiness_counts_a_stopped_finished_sprint_as_closed(example):
    log = _sprint(example)
    _finish(log, t2="done")
    assert rr.sprints(example, NOW)["detail"].startswith("1 open (day)")
    log.append("stop", {"now": False, "by": "human"})
    assert rr.sprints(example, NOW)["detail"] == "no sprint window is open; 1 closed"


# ---------------------------------------------------------------- 2. session history --show
def test_C04_history_show_prints_each_committed_handoff(cli, machine_example, no_network):  # noqa: F811
    name, root = machine_example
    _git(root, "init", "-q", "--template=", "--object-format=sha1", "-b", "main")
    path = "development/HANDOFF.md"
    first = _commit(root, "2026-11-24", "First handoff", {path: _handoff("First")})
    _commit(root, "2026-11-25", "Other work", {"development/tasks/other.md": "Other.\n"})
    second = _commit(root, "2026-11-26", "Second handoff", {path: _handoff("Second")})
    (root / path).write_text(_handoff("Uncommitted"), encoding="utf-8")
    working = _git(root, "status", "--porcelain")

    code, out, err = cli("session", "history", "--repo", root, "--format", "json")
    assert code == 0 and not err, err
    doc = _valid(json.loads(out))
    argvs = [h["show_argv"] for h in doc["handoffs"]]
    assert argvs == [["steward", "session", "history", "--show", c] for c in (second, first)]
    for commit, phase in ((first, "First"), (second, "Second"), (first[:12], "First")):
        code, text, err = cli("session", "history", "--repo", root, "--show", commit)
        assert (code, err) == (0, "")
        assert text == _handoff(phase)
    other = _git(root, "rev-parse", "HEAD~1")  # a commit that did not change the handoff shows it as it was there
    assert cli("session", "history", "--repo", root, "--show", other)[1] == _handoff("First")
    assert _git(root, "status", "--porcelain") == working  # read-only


def test_C04_history_show_refusals(cli, tmp_path):
    root = tmp_path
    (root / "steward.toml").write_text('[steward]\nschema = "steward.toml/0.2"\nproject = "Fixture"\n'
                                       'repo_id = "00000000-0000-4000-8000-000000000001"\n', encoding="utf-8")
    _git(root, "init", "-q", "--template=", "--object-format=sha1", "-b", "main")
    before = _commit(root, "2026-11-23", "Before the handoff", {"README.md": "Fixture.\n"})
    _commit(root, "2026-11-24", "Handoff", {"development/HANDOFF.md": _handoff("First")})
    for bad in ("--all", "HEAD", "main..HEAD", "abc", "zzzzzzzz"):
        code, out, err = cli("session", "history", "--repo", root, f"--show={bad}")
        assert code == 65 and not out and "commit ID" in err
    code, out, err = cli("session", "history", "--repo", root, "--show", "0" * 40)
    assert code == 65 and "no commit" in err
    code, out, err = cli("session", "history", "--repo", root, "--show", before)
    assert code == 65 and "has no handoff file" in err
    code, out, err = cli("session", "history", "--repo", root, "--show", before, "--format", "json")
    assert code == 64 and not out


# ---------------------------------------------------------------- 3. tokens trend log options
def test_C04_trend_takes_the_log_options(cli, machine_example, no_network):  # noqa: F811
    name, root = machine_example
    _seed(root)
    configured = json.loads(cli("tokens", "trend", "--repo", root, "--format", "json")[1])
    config = (root / "steward.toml").read_text(encoding="utf-8")
    (root / "steward.toml").write_text(config.split("\n[tokens]\n")[0] + "\n", encoding="utf-8")
    bare = json.loads(cli("tokens", "trend", "--repo", root, "--format", "json")[1])
    assert bare["reason"] == "no agent logs named in steward.toml [tokens]" and bare["groups"] == []
    logs = ["--claude", "fixture-usage.jsonl", "--claude", "fixture-later.jsonl", "--codex", "fixture-codex.jsonl",
            "--gemini", "fixture-gemini.json"]
    for by in ("sprint", "agent"):
        code, out, err = cli("tokens", "trend", "--repo", root, "--by", by, "--format", "json",
                             *[str(root / a) if a.startswith("fixture") else a for a in logs])
        assert code == 0 and not err, err
        doc = _valid(json.loads(out))
        if by == "sprint":  # the default grouping is unchanged
            assert doc == configured
        assert doc["by"] == by and doc["groups"]
    # one log alone: only that agent's usage
    code, out, _ = cli("tokens", "trend", "--repo", root, "--by", "agent", "--format", "json",
                       "--gemini", str(root / "fixture-gemini.json"))
    assert [g["key"] for g in json.loads(out)["groups"]] == ["gemini"]


# ---------------------------------------------------------------- 5. sprint serial
def _marker_cmd(path, code=0):
    return [sys.executable, "-c", f"import pathlib,os,sys; pathlib.Path({str(path)!r}).write_text("
                                  f"os.environ.get({sprint.SERIAL_ENV!r}, '')); sys.exit({code})"]


def test_C04_serial_returns_the_command_exit_code(cli, example):
    marker = example / "ran.txt"
    code, out, err = cli("sprint", "serial", "--repo", example, "--", *_marker_cmd(marker, 3))
    assert code == 3 and not out and not err
    assert marker.read_text(encoding="utf-8") == ".steward/serial.lock"  # outside a sprint: repository-wide
    assert (example / ".steward" / "serial.lock").is_file()
    code, _, err = cli("sprint", "serial", "--repo", example, "--", "no-such-command-c04")
    assert code == 127 and "command not found" in err
    code, _, err = cli("sprint", "serial", "--repo", example)
    assert code == 64 and "name the command" in err


def test_C04_serial_takes_the_sprint_lock_the_dispatcher_takes(example, monkeypatch):
    monkeypatch.setenv("STEWARD_SPRINT_ID", "day")
    assert sprint.serial_scope(example) == (example, "day")
    held = sprint.take_serial(example, "day", lambda: False, NOW + dt.timedelta(days=3650))
    marker = example / "ran.txt"
    said = []
    worker = threading.Thread(target=lambda: said.append(sprint.serial(example, _marker_cmd(marker), out=said.append,
                                                                       poll=0.02)))
    try:
        worker.start()
        time.sleep(0.4)
        assert not marker.exists()  # it waits while the dispatcher holds the sprint's lock
        assert said and "waiting for the serial lock (.steward/sprints/day/serial.lock, sprint day)" in said[0]
    finally:
        os.close(held)
    worker.join(10)
    assert said[-1] == 0 and marker.read_text(encoding="utf-8") == ".steward/sprints/day/serial.lock"


def test_C04_serial_under_the_held_lock_runs_at_once(example, monkeypatch):
    monkeypatch.setenv("STEWARD_SPRINT_ID", "day")
    monkeypatch.setenv(sprint.SERIAL_ENV, sprint.serial_lock_rel("day"))
    held = sprint.take_serial(example, "day", lambda: False, NOW + dt.timedelta(days=3650))
    try:  # a serial done command (the dispatcher holds the lock for it) may call `sprint serial` itself
        assert sprint.serial(example, _marker_cmd(example / "ran.txt")) == 0
    finally:
        os.close(held)


def test_C04_serial_lock_is_never_opened_through_a_link(example, tmp_path):
    (example / ".steward").mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.write_text("", encoding="utf-8")
    (example / ".steward" / "serial.lock").symlink_to(elsewhere)
    with pytest.raises(OSError):
        sprint.serial(example, ["true"])


def test_C04_dispatcher_marks_the_lock_held_for_a_serial_check(example):
    t = sprint.Task.model_validate({"id": "T", "title": "t", "agent": "shell", "command": "true",
                                    "done": [{"command": f"{sys.executable} -c \"import os,pathlib; pathlib.Path("
                                              f"'seen.txt').write_text(os.environ.get('{sprint.SERIAL_ENV}', ''))\"",
                                              "serial": True}]})
    res = sprint._checks(example, t, lambda: False, NOW + dt.timedelta(days=3650), lock=(example, "day"))
    assert res[0]["exit"] == 0 and res[0]["serial"] is True
    assert (example / "seen.txt").read_text(encoding="utf-8") == ".steward/sprints/day/serial.lock"
    fd = sprint.take_lock(example, "day")
    try:  # released after the check
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        os.close(fd)


def test_C04_display_task_prompt_names_sprint_serial(example):
    sf = sprint.SprintFile.model_validate({
        "schema": "steward.sprint/0.1",
        "sprint": {"id": "day", "window": WINDOW},
        "task": [{"id": "T", "title": "t", "agent": "claude-code", "prompt": "p", "done": ["true"],
                  "requires": ["display"]},
                 {"id": "U", "title": "u", "agent": "claude-code", "prompt": "p", "done": ["true"]}]})
    assert "steward sprint serial -- CMD" in sprint.agent_prompt(sf.task[0], sf)
    assert "sprint serial" not in sprint.agent_prompt(sf.task[1], sf)
