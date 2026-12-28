"""1.4.0 sprint 3: the run queue (B1), calibrated estimates (B2), input capture (B3), token figures in the debrief."""

import datetime as dt
import json
import sys

import pytest

from steward import rtc, run_queue
from steward.ledger import Ledger, verify
from steward.models import load_config

from conftest import one
from test_authorize import approve, repo  # noqa: F401
from test_authorize import pytestmark as signing_only
from test_v0240_sprint2 import signing

PY = sys.executable


@pytest.fixture
def proj(cli, tmp_path, monkeypatch):
    root = tmp_path / "proj"
    root.mkdir()
    assert cli("init", "--repo", root)[0] == 0
    with (root / "steward.toml").open("a") as f:
        f.write('\n[run]\nask_over_min = 30\nqueue_mem_mb = 1000\n[run.slots]\nlocal-model = 1\nheavy = 2\n')
    monkeypatch.chdir(root)
    monkeypatch.setattr(rtc, "is_human", lambda: False)
    return root


@pytest.fixture
def person(monkeypatch):
    monkeypatch.setattr(rtc, "is_human", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")


def add(cli, title, *args, cmd=(PY, "-c", "pass")):
    code, out, err = cli("runs", "add", "--title", title, *args, "--", *cmd)
    assert code == 0, err
    assert "Nothing was started" in out
    return out.split()[0]


def runs(root):
    p = root / "development/runs.jsonl"
    return verify(p).entries if p.is_file() else []


def cfg(root):
    return load_config(root)


def tonight(cli):
    code, out, err = cli("runs", "tonight", "--format", "json")
    assert code == 0, err
    return json.loads(out)


def finished(root, n, estimate, actual, label="embed", start=0):
    led = Ledger(root / "development/runs.jsonl", "runs", cfg(root).steward.repo_id)
    for i in range(start, start + n):
        led.append("started", {"run": f"r{i}", "label": label, "command": ["x"], "estimate_min": estimate})
        led.append("outcome", {"run": f"r{i}", "status": "finished", "actual_min": actual})


# ---------------------------------------------------------------- B1
def test_a_long_run_asks_and_later_starts_nothing(cli, proj):
    out = cli("runs", "estimate", "--estimate-min", "31", "--", "x")[1]
    assert "now, or later?" in out
    assert "now, or later?" not in cli("runs", "estimate", "--estimate-min", "30", "--", "x")[1]
    add(cli, "embed the corpus", "--estimate-min", "31", cmd=(PY, "-c", "open('ran','w')"))
    assert not (proj / "ran").exists() and runs(proj) == []


def test_tonight_lists_ready_entries_only_and_never_overlaps_one_permit(cli, proj):
    a = add(cli, "a", "--estimate-min", "60", "--mem", "100", "--slot", "local-model")
    b = add(cli, "b", "--estimate-min", "30", "--mem", "100", "--slot", "local-model")
    c = add(cli, "c", "--estimate-min", "45", "--mem", "100", "--slot", "heavy")
    d = add(cli, "d", "--estimate-min", "5", "--needs", "a contract")
    e = add(cli, "e", "--estimate-min", "5", "--mem", "100", "--after", b)
    doc = tonight(cli)
    assert [r["id"] for r in doc["runs"]] == [b, a, c]  # b first: e waits for it
    assert "1 other run(s) wait for it" in doc["runs"][0]["reasons"]
    assert doc["waiting"] == 2 and [a, b] not in doc["together"] and [b, a] not in doc["together"]
    assert sorted(map(sorted, doc["together"])) == sorted([sorted([b, c]), sorted([a, c])])
    assert doc["total_min"] == 90 and doc["adjusted_total_min"] is None
    assert cli("runs", "ready", d)[0] == 0
    assert d in [r["id"] for r in tonight(cli)["runs"]]
    assert e not in [r["id"] for r in tonight(cli)["runs"]]


def test_a_word_before_the_options_never_becomes_the_command(cli, proj):
    code, _, err = cli("runs", "add", "--title", "a", "word", "--needs", "x", "--", "ls")
    assert code != 0 and "after --" in err and run_queue.read(proj, cfg(proj)) == []


def item(ident, minutes, mem=100, slot="s"):
    return {"id": ident, "minutes": minutes, "mem_mb": mem, "slot": slot}


def test_the_plan_respects_memory_and_runs_the_unknown_alone():
    two = [item("a", 10, 700), item("b", 10, 700)]
    assert run_queue.plan(two, {"s": 2}, 1000)["starts"] == {"a": 0, "b": 10}
    assert run_queue.plan(two, {"s": 2}, 1400)["starts"] == {"a": 0, "b": 0}
    p = run_queue.plan([item("u", None), item("a", 10), item("m", 10, None)], {"s": 5}, 1000)
    assert p["starts"] == {"a": 0, "m": 10, "u": 20} and p["total_min"] is None and p["together"] == []
    # a long run beside two short ones in turn: the limits hold at every moment, not only at the start
    p = run_queue.plan([item("a", 10, 600), item("b", 30, 300), item("c", 30, 600)], {"s": 3}, 1000)
    assert p["starts"] == {"a": 0, "b": 0, "c": 10}


def test_only_a_person_approves_and_two_ids_are_recorded(cli, proj, person, monkeypatch):
    a, b = add(cli, "a"), add(cli, "b")
    monkeypatch.setattr(rtc, "is_human", lambda: False)
    code, _, err = cli("runs", "approve", a, b)
    assert code == 77 and "a person approves this" in err
    monkeypatch.setattr(rtc, "is_human", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    assert cli("runs", "approve", a)[0] == 77
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    assert cli("runs", "approve", a, b)[0] == 0
    entries = [e for e in verify(proj / "development/run-queue.jsonl").entries if e["kind"] == "approved"]
    assert [e["id"] for e in entries] == [a, b] and {e["by"] for e in entries} == {"a person at a terminal"}
    assert one(cli.check(proj)[1], "R-61")  # the check still runs with the new ledger
    assert any(r["rule"] == "R-31" and r["subject"].endswith("run-queue.jsonl") and r["status"] == "PASS"
               for r in cli.check(proj)[1]["verdict"]["results"])


def test_an_unapproved_entry_never_starts_and_an_approval_is_one_start(cli, proj, person):
    a = add(cli, "a", "--estimate-min", "10", cmd=(PY, "-c", "open('ran','a').write('x')"))
    code, _, err = cli("run", "--queue", a)
    assert code == 77 and "not approved" in err and not (proj / "ran").exists() and runs(proj) == []
    assert cli("runs", "approve", a)[0] == 0
    assert cli("run", "--queue", a, "--", PY, "-c", "pass")[0] == 77  # not the approved command
    assert cli("run", "--queue", a)[0] == 0
    assert (proj / "ran").read_text() == "x"
    started = [e for e in runs(proj) if e["kind"] == "started"]
    assert [e["queue"] for e in started] == [a] and started[0]["estimate_min"] == 10
    assert cli("run", "--queue", a)[0] == 77 and (proj / "ran").read_text() == "x"
    code, out, err = cli("runs", "done", a)
    assert code == 0, err
    assert "(estimate 10 min)" in out
    done = verify(proj / "development/run-queue.jsonl").entries[-1]
    assert done["kind"] == "done" and done["run"] == started[0]["run"] and done["estimate_min"] == 10
    assert isinstance(done["actual_min"], (int, float))


def test_an_approval_lapses_after_a_day_and_covers_only_what_was_shown(cli, proj, person):
    a = add(cli, "a")
    cli("runs", "approve", a)
    entries = run_queue.read(proj, cfg(proj))
    now = dt.datetime.now(dt.timezone.utc)
    assert run_queue.fold(entries, now)[a]["state"] == "approved"
    assert run_queue.fold(entries, now + dt.timedelta(hours=24, minutes=1))[a]["state"] == "ready"
    entries[-1]["digest"] = "sha256:other"
    assert run_queue.fold(entries, now)[a]["state"] == "ready"


def test_a_paid_entry_still_needs_a_signed_spend(cli, proj, person):
    a = add(cli, "a", "--cost", "paid", cmd=(PY, "-c", "open('ran','w')"))
    out = cli("runs", "approve", a)[1]
    assert "a signed spend is still needed" in out
    code, _, err = cli("run", "--queue", a)
    assert code == 77 and "signed spend" in err and not (proj / "ran").exists()


def test_a_failed_run_does_not_close_its_entry_and_a_blocked_one_is_not_approved(cli, proj, person):
    a = add(cli, "a", cmd=(PY, "-c", "raise SystemExit(3)"))
    b = add(cli, "b", "--after", a)
    assert cli("runs", "approve", b)[0] != 0
    cli("runs", "approve", a)
    assert cli("run", "--queue", a)[0] != 0
    code, _, err = cli("runs", "done", a)
    assert code != 0 and "approve" in err
    assert cli("runs", "drop", a, "--reason", "not needed")[0] == 0
    assert json.loads(cli("runs", "list", "--format", "json")[1])["runs"][0]["waits_for"] == [a]


def test_the_table_and_a_damaged_queue(cli, proj, person):
    a = add(cli, "a | b")
    assert cli("runs", "list", "--table", "development/RUN_QUEUE.md")[0] == 0
    assert f"| {a} | a \\| b | ready |" in (proj / "development/RUN_QUEUE.md").read_text()
    p = proj / "development/run-queue.jsonl"
    p.write_text(p.read_text().replace("a | b", "a | c"))
    code, _, err = cli("runs", "approve", a)
    assert code != 0 and "not intact" in err


@signing
def test_one_entry_is_approved_by_signature_once(cli, repo, monkeypatch):
    monkeypatch.chdir(repo)
    monkeypatch.setattr(rtc, "is_human", lambda: False)
    a, b = add(cli, "a"), add(cli, "b")
    item = run_queue.fold(run_queue.read(repo, load_config(repo)))[a]
    obj = run_queue.digest(item, run_queue.scripts(repo, item))
    tag = approve(cli, repo, "run.approve", obj)
    assert cli("runs", "approve", b, "--authorization", tag)[0] != 0  # signed for the other entry
    code, _, err = cli("runs", "approve", a, "--authorization", tag)
    assert code == 0, err
    e = verify(repo / "development/run-queue.jsonl").entries[-1]
    assert e["authorization"] == tag and e["by"] == "human@example.org"
    assert cli("run", "--queue", a)[0] == 0
    assert cli("runs", "approve", a, "--authorization", tag)[0] != 0  # used


# ---------------------------------------------------------------- B2
def test_estimates_are_calibrated_from_five_runs(cli, proj):
    finished(proj, 4, 10, 15)
    out = cli("runs", "estimate", "--estimate-min", "20", "--label", "embed")[1]
    assert "not calibrated: 4 finished run(s)" in out
    finished(proj, 1, 10, 15, start=4)
    out = cli("runs", "estimate", "--estimate-min", "20", "--label", "embed")[1]
    assert "1.50 x their estimate" in out and "about 30 min" in out
    add(cli, "a", "--estimate-min", "20", "--mem", "10", "--label", "embed")
    doc = tonight(cli)
    assert doc["total_min"] == 20 and doc["adjusted_total_min"] == 30
    text = cli("runs", "tonight")[1]
    assert "20 min by the estimates, about 30 min by earlier runs" in text


def test_failed_runs_and_runs_without_an_estimate_do_not_calibrate():
    es = [{"kind": "started", "run": "a", "label": "l", "estimate_min": None},
          {"kind": "outcome", "run": "a", "status": "finished", "actual_min": 5},
          {"kind": "started", "run": "b", "label": "l", "estimate_min": 5},
          {"kind": "outcome", "run": "b", "status": "failed", "actual_min": 1}]
    assert run_queue.calibration(es, "l", None, 5)["runs"] == 0


# ---------------------------------------------------------------- B3
def test_named_files_that_are_not_declared_are_listed_or_inferred(cli, proj):
    for n in ("a.csv", "b.csv", "c.csv", "s.py", "out.csv"):
        (proj / n).write_text("")
    argv = ("--input", "a.csv", "--output", "out.csv")
    cmd = ("--", PY, "s.py", "a.csv", "--data=b.csv", "c.csv", "out.csv", "missing.csv")
    code, _, err = cli("run", *argv, *cmd)
    assert code == 0 and "names 2 file(s) not declared as --input: b.csv, c.csv" in err
    assert "inputs_inferred" not in runs(proj)[-2]
    assert cli("run", *argv, "--infer-inputs", *cmd)[0] == 0
    s = [e for e in runs(proj) if e["kind"] == "started"][-1]
    assert set(s["inputs"]) == {"a.csv"} and set(s["inputs_inferred"]) == {"b.csv", "c.csv"}


# ---------------------------------------------------------------- AK4
def test_the_debrief_shows_tokens_from_the_agent_logs(cli, proj, monkeypatch):
    from steward import debrief

    doc = {"tokens": {"recorded": False, "total": 1200, "note": "from the local agent logs, for 1 of 2 tasks"},
           "sprint": "s", "sentence": "x", "availability": {"line": "y"}, "decisions": [], "tasks": [], "resources": [],
           "risks": [], "story": [], "sources": []}
    assert "Tokens: 1,200 (from the local agent logs, for 1 of 2 tasks)" in debrief.render(doc)
    from collections import defaultdict
    from types import SimpleNamespace as N

    from steward import tokens, tokens_trend
    monkeypatch.setattr(tokens, "log_paths", lambda *a: {"claude": [proj]})
    use = lambda i, o, miss=False: ("claude", None, N(usage=None if miss else N(input=i, output=o), missing_usage=miss))  # noqa: E731
    by = defaultdict(list, {"T1": [use(1000, 200)], "T2": [use(5, 5), use(0, 0, True)], "T9": [use(7, 7)]})
    windows = [N(task="T1", sprint="s"), N(task="T2", sprint="s"), N(task="T9", sprint="other")]
    monkeypatch.setattr(tokens_trend, "_collect", lambda *a: (windows, by, {}, {}, set()))
    assert debrief._log_tokens(proj, None, "s", None) == {"T1": 1200}
