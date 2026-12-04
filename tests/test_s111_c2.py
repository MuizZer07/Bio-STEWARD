"""Regression coverage for split checks, privacy screens and sprint notifications."""

import json
import os
import zipfile

import pytest

from conftest import CONTRACT, append, edit, one
from steward import ledger, privacy, sprint
from steward.models import load_config

TERM_FILE = "development/private/terms.txt"


@pytest.mark.parametrize("splits", [("test",), ("train", "validation", "test")])
@pytest.mark.parametrize("command", ["benchmark splits", "check"])
def test_s111_c2_ai1_unfilled_splits_are_incomplete(cli, example, splits, command):
    for name in splits:
        edit(example, CONTRACT, f'ids_file = "benchmarks/splits/{name}.txt"', 'ids_file = "TBD"')
    if command == "check":
        _, report = cli.check(example, "--rule", "R-45")
        assert one(report, "R-45")["status"] == "INCOMPLETE"
    else:
        exit_code, stdout, _ = cli("benchmark", "splits", CONTRACT, "--repo", example, "--format", "json")
        assert exit_code == 1, stdout
        result = json.loads(stdout)
        assert {p["value"] for p in result["problems"] if p["status"] == "INCOMPLETE"} == set(splits)
        if len(splits) == 3:
            assert not result["checked"] and not result["counts"]


def _term_list(root, state):
    append(root, "steward.toml", f'\n[privacy]\ndenylist_file = "{TERM_FILE}"\n')
    path = root / TERM_FILE
    if state == "missing":
        return
    if state == "parent_link":
        target = root / "other-terms"
        target.mkdir()
        (target / path.name).write_text("# no terms\n")
        path.parent.symlink_to(target, target_is_directory=True)
    else:
        path.parent.mkdir()
        if state == "link":
            target = path.with_name("other.txt")
            target.write_text("# no terms\n")
            path.symlink_to(target)
        else:
            path.write_bytes(b"\xff")  # not readable as a UTF-8 list


@pytest.mark.parametrize("state", ["missing", "invalid_utf8", "link", "directory"])
def test_s111_c2_ai2_release_audit_names_unusable_private_list(cli, example, state):
    term_file = TERM_FILE
    if state == "directory":
        term_file = "."
        append(example, "steward.toml", '\n[privacy]\ndenylist_file = "."\n')
    else:
        _term_list(example, state)
    dist = example / "dist"
    dist.mkdir()
    with zipfile.ZipFile(dist / "fixture-1.0-py3-none-any.whl", "w") as wheel:
        wheel.writestr("fixture/notes.txt", "Plain text")
    code, out, err = cli("release", "audit", "--repo", example, "--dist", dist)
    assert code == 1, out + err
    assert f"(configuration): {term_file} (terms_unavailable" in out + err


@pytest.mark.parametrize("state", ["link", "parent_link"])
def test_s111_c2_ai3_privacy_load_refuses_links(example, state):
    _term_list(example, state)
    [source] = privacy.load(example, load_config(example))
    assert source.state == "unreadable" and source.terms == []


def test_s111_c2_ai3_privacy_load_keeps_nonfiles_out_of_snapshot_reads(example):
    append(example, "steward.toml", f'\n[privacy]\ndenylist_file = "{TERM_FILE}"\n')
    path = example / TERM_FILE
    path.parent.mkdir()
    os.mkfifo(path)

    def read(rel):
        pytest.fail(f"the snapshot reader must not open {rel}")

    [source] = privacy.load(example, load_config(example), read=read)
    assert source.unavailable and not source.terms


@pytest.mark.parametrize("state", ["missing", "link", "parent_link"])
@pytest.mark.parametrize("command", ["audit progress", "task brief", "issue"])
def test_s111_c2_ai3_outbound_commands_name_unusable_list(cli, example, state, command):
    _term_list(example, state)
    destination = example / "brief.md"
    if command == "task brief":
        append(example, "task.md", "# Task\n\n## Goal\nA plain example.\n")
        args = ("task", "brief", example / "task.md", "--output", destination)
    elif command == "audit progress":
        args = ("audit", "progress", "--format", "json")
    else:
        append(example, "steward.toml", '\n[exchange]\ncode = "DEMO"\n')
        assert cli("exchange", "init", "--repo", example)[0] == 0
        args = ("issue", "A plain example.")
    code, out, err = cli(*args, "--repo", example)
    assert code == 65 and not out and TERM_FILE in err, (code, out, err)
    assert not destination.exists() and not list((example / "exchange/outbox").glob("*.md"))


def test_s111_c2_f5_merged_task_stays_out_of_notifications(cli, example, monkeypatch):
    from steward.cockpit import _Git

    append(example, "development/sprints/open-sprint.toml", """schema = "steward.sprint/0.1"
[sprint]
id = "open-sprint"
window = { start = 2026-12-02T00:00:00Z, end = 2026-12-04T00:00:00Z }

[[task]]
id = "A"
title = "Prepare inputs"
command = "true"
done = ["true"]
""")
    monkeypatch.setattr(_Git, "main_branch", lambda self, cfg: "main")
    monkeypatch.setattr(_Git, "merged", lambda self, branch, into: (branch, into) == ("sprint/inputs", "main"))
    monkeypatch.setattr(ledger, "_now", lambda: "2026-12-03T00:00:00Z")
    sprint.led(example, "open-sprint", "fixture").append(
        "state", {"task": "A", "state": "done", "branch": "sprint/inputs"})
    code, out, err = cli("notifications", "--repo", example, "--now", "2026-12-03T01:00:00Z", "--format", "json")
    assert code == 0, err
    assert not any(row["kind"] == "task_finished" for row in json.loads(out)["items"])


def test_s111_c2_f5_closed_and_stopped_sprints_stay_in_history(cli, example, monkeypatch):
    append(example, "development/HANDOFF.md", "# Handoff\n")
    stamp = 1796169600  # 2026-12-02 00:00 UTC
    os.utime(example / "development/HANDOFF.md", (stamp, stamp))
    monkeypatch.setattr(ledger, "_now", lambda: "2026-12-03T00:00:00Z")

    for sid in ("open-sprint", "stopped-sprint", "closed-sprint"):
        append(example, f"development/sprints/{sid}.toml", f"""schema = "steward.sprint/0.1"
[sprint]
id = "{sid}"
window = {{ start = 2026-12-02T00:00:00Z, end = 2026-12-04T00:00:00Z }}

[[task]]
id = "A"
title = "Prepare inputs"
command = "true"
done = ["true"]

[[task]]
id = "B"
title = "Review outputs"
command = "true"
done = ["true"]

[[task]]
id = "C"
title = "Write notes"
command = "true"
done = ["true"]
""")
        log = sprint.led(example, sid, "fixture")
        log.append("state", {"task": "A", "state": "done", "accepted": True})
        if sid == "open-sprint":
            log.append("state", {"task": "B", "state": "review"})
        else:
            log.append("state", {"task": "B", "state": "failed"})
            log.append("stop", {})

    report = "development/reports/saved-report.md"
    append(example, report, "# Closed sprint report\n")
    sprint.led(example, "closed-sprint", "fixture").append("closed", {"report": report})

    def payload(command):
        code, out, err = cli(command, "--repo", example, "--now", "2026-12-03T01:00:00Z", "--format", "json")
        assert code == 0, err
        return json.loads(out)

    items = payload("notifications")["items"]
    assert {row["id"] for row in items if row["kind"].startswith("task_")} == {"task_waiting:open-sprint/C"}
    next_doc = payload("next")
    assert {row["id"] for row in next_doc["waiting_on_human"] if row["kind"].startswith("task_")} == {
        "open-sprint/B", "open-sprint/C",
    }
    history = [row for row in next_doc["since"] if row["kind"] == "sprint"]
    assert [row["time"] for row in history] == sorted((row["time"] for row in history), reverse=True)
    assert any("Prepare inputs" in row["title"] and "completed" in row["title"] for row in history)
    assert any("Review outputs" in row["title"] and "failed" in row["title"] for row in history)
    [closure] = [row for row in history if row["title"] == "Sprint closed-sprint closed"]
    assert closure["source"] == report
    assert closure["action"] == {"kind": "open_file", "target": report}
