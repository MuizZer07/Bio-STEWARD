"""1.3 sprint 7: unattended sprints (H5 – H8; DESIGN_unattended_sprints §2 – §5, §8, §9; the brief's §13 scenarios):
researcher availability, the execution envelope, the decision inbox and the debrief."""

from __future__ import annotations

import datetime as dt
import json
import threading
from pathlib import Path

import pytest

from steward import availability as av
from steward import rtc, sprint as sp
from steward import sprint_decisions as sd
from steward.models import load_config
from test_w08_sprint import events, repo, task, write_sprint  # noqa: F401

REPO = Path(__file__).resolve().parents[1]
DESIGN_FIELDS = {"id", "sprint", "task", "class", "reason", "options", "recommendation", "evidence", "blocks",
                 "continues", "authorization"}


@pytest.fixture
def human(monkeypatch):
    monkeypatch.setattr(rtc, "is_human", lambda: True)


@pytest.fixture
def agent(monkeypatch):
    monkeypatch.setattr(rtc, "is_human", lambda: False)


def _later(hours: float) -> str:
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=hours)).replace(microsecond=0).isoformat()


def _dispatch(repo, *, watch=False, timeout=60.0):
    """Run the dispatcher in a thread so a hang fails the test instead of stalling the suite."""
    result: dict = {}
    lines: list[str] = []

    def go():
        result["code"] = sp.dispatch(repo, load_config(repo), sp.load(repo, "day1"), watch=watch, poll=0.05,
                                     out=lines.append)
    th = threading.Thread(target=go, daemon=True)
    th.start()
    th.join(timeout)
    assert not th.is_alive(), f"the dispatcher did not end: {lines[-5:]}"
    return result["code"], lines


def _open(repo, tasks, **kw):
    write_sprint(repo, tasks, **kw)
    sp.led(repo, "day1", load_config(repo).steward.repo_id).append(
        "opened", {"sprint": "day1", "tasks": sp.order(sp.load(repo, "day1")), "dispatch": "order"})


ENVELOPE = '[sprint.unattended]\napproved_by = "the researcher"\nmax_hours = 10\nstop_when = ["no-eligible-work"]\n'


# ------------------------------------------------------------------------------------------------- H5 availability
def test_researcher_returns_early(cli, repo, human):
    _open(repo, task("T1"))
    code, out, err = cli("researcher", "away", "--until", _later(8), "--note", "dentist")
    assert code == 0, err
    assert "away" in out and "recorded in the ledger of sprint day1" in out
    assert json.loads(cli("researcher", "status", "--format", "json")[1])["state"] == "away"
    code, out, _ = cli("researcher", "available")  # back before the stated time: a person says so
    assert code == 0
    doc = av.status(repo)
    assert doc["state"] == "available" and doc["scope"] == "project"
    logged = [e for e in events(repo) if e["kind"] == "availability"]
    assert [e["mode"] for e in logged] == ["away", "available"]
    assert all(e["by"] == "human" and "note" not in e for e in logged)  # the free-text note stays local
    assert (repo / av.FILE).is_file() and ".steward/" in (repo / ".gitignore").read_text()


def test_researcher_limited_records_human_availability(cli, repo, human):
    _open(repo, task("T1"))
    code, _, err = cli("researcher", "limited", "--until", _later(2))
    assert code == 0, err
    assert av.status(repo)["state"] == "limited"
    assert [e["mode"] for e in events(repo) if e["kind"] == "availability"] == ["limited"]
    assert cli("researcher", "available")[0] == 0
    assert av.status(repo)["state"] == "available"


def test_researcher_returns_late_overdue_nothing_widened(cli, repo, human, monkeypatch):
    write_sprint(repo, task("T1"), meta=ENVELOPE)
    assert cli("researcher", "overnight", "--sprint", "day1", "--until", _later(1))[0] == 0
    stored = json.loads((repo / av.FILE).read_text())
    late = dt.datetime.fromisoformat(stored["until"]) + dt.timedelta(hours=3)
    doc = av.status(repo, now=late)
    assert doc["state"] == "overdue" and doc["mode"] == "overnight" and doc["confirmed"] is False
    assert "expected back at" in av.describe(doc) and "not confirmed" in av.describe(doc)
    # reaching `until` changed nothing: the record is as the person left it; no automatic return
    assert json.loads((repo / av.FILE).read_text()) == stored
    # the overdue state is shown in `next`, and nothing is widened: an agent still cannot add work
    stored["until"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)).isoformat()
    (repo / av.FILE).write_text(json.dumps(stored))
    notes = json.loads(cli("next", "--format", "json")[1])["notes"]
    assert any("overdue" in n and "not confirmed" in n for n in notes)
    monkeypatch.setattr(rtc, "is_human", lambda: False)
    code, _, err = cli("sprint", "add", "day1", "T1")
    assert code == 64 and "overdue" in err
    assert av.status(repo)["mode"] == "overnight"  # only `researcher available` ends it


def test_agent_setting_overnight_is_refused(cli, repo, agent):
    write_sprint(repo, task("T1"), meta=ENVELOPE)
    for argv in (("overnight", "--sprint", "day1"), ("away", "--until", "23:59"), ("limited", "--until", "23:59"), ("pause",), ("available",)):
        code, _, err = cli("researcher", *argv)
        assert code == 64 and "researcher's own decision" in err, argv
    assert not (repo / av.FILE).exists()
    assert not (repo / sp.DIR / "day1.jsonl").exists()  # no approval was recorded
    assert cli("researcher", "status")[0] == 0  # reading is anyone's


def test_two_projects_at_once(cli, tmp_path, repo, human, monkeypatch):
    other = tmp_path / "other"
    other.mkdir()
    cli("init", "--repo", other)
    third = tmp_path / "third"
    third.mkdir()
    cli("init", "--repo", third)
    write_sprint(repo, task("T1"), meta=ENVELOPE)
    assert cli("researcher", "overnight", "--sprint", "day1", "--repo", repo)[0] == 0
    assert cli("researcher", "away", "--until", _later(2), "--repo", other)[0] == 0
    assert av.status(repo)["mode"] == "overnight" and av.status(repo)["sprint"] == "day1"
    assert av.status(other)["mode"] == "away" and av.status(other)["sprint"] is None
    assert av.status(third)["scope"] == "default"
    # a machine-wide default applies where a project has none; a project setting wins
    assert cli("researcher", "away", "--until", _later(9), "--machine", "--repo", third)[0] == 0
    assert av.status(third)["scope"] == "machine" and av.status(third)["mode"] == "away"
    assert av.status(repo)["scope"] == "project" and av.status(repo)["mode"] == "overnight"
    machine = av._machine_dir() / av.MACHINE_FILE
    assert machine.is_file() and oct(machine.stat().st_mode & 0o777) == "0o600"
    assert cli("researcher", "available", "--repo", other)[0] == 0
    assert av.status(repo)["mode"] == "overnight"  # one project's return leaves the other alone


def test_project_pause_is_a_ground_stop_for_this_dispatcher(cli, repo, human):
    write_sprint(repo, task("T1"))
    code, out, _ = cli("researcher", "pause")
    assert code == 0 and "ground stop for this project" in out
    code, lines = _dispatch(repo)
    assert code == 0 and any(ln.startswith("holding: ground stop for this project") for ln in lines)
    assert not any(e.get("state") == "running" for e in events(repo))
    assert rtc.ground_stop() is None  # the machine-wide ground stop is untouched
    assert cli("researcher", "available")[0] == 0
    assert _dispatch(repo)[0] == 0
    assert any(e.get("state") == "done" and e["task"] == "T1" for e in events(repo))


# ------------------------------------------------------------------------------------------------- H6 the envelope
@pytest.mark.parametrize("entry", ["sign the release notes", "waive R-12", "amend the policy", "widen the scope",
                                   "frozen protocol edit", "git push"])
def test_prohibited_envelope_is_refused(cli, repo, human, entry):
    write_sprint(repo, task("T1"), meta=ENVELOPE + f"allow = [{json.dumps(entry)}]\n")
    code, _, err = cli("sprint", "check", "day1")
    assert code == 65 and "execution envelope cannot allow" in err
    code, _, err = cli("researcher", "overnight", "--sprint", "day1")
    assert code == 65 and "cannot allow" in err and not (repo / av.FILE).exists()


def test_prohibited_profile_is_refused_and_profiles_resolve(cli, repo):
    from steward import unattended as un

    with open(repo / "steward.toml", "a") as f:
        f.write('\n[unattended.profiles.overnight]\nmax_hours = 9\nretry_limit = 1\nstop_when = ["no-eligible-work"]\n')
    write_sprint(repo, task("T1"), meta='[sprint.unattended]\nprofile = "overnight"\nmax_hours = 4\n')
    env = un.effective(load_config(repo), sp.load(repo, "day1"))
    assert env.max_hours == 4 and env.retry_limit == 1 and env.stop_when == ["no-eligible-work"]
    assert un.Envelope(allow=["run the benchmark", "python -m pytest"]).allow  # ordinary work is allowed
    with pytest.raises(ValueError, match="cannot allow"):
        un.Envelope(allow=["publish the release"])
    with open(repo / "steward.toml", "a") as f:
        f.write('allow = ["publish the release"]\n')
    with pytest.raises(Exception, match="schema"):
        load_config(repo)


def test_sprint_add_refused_while_away(cli, repo, human, monkeypatch):
    _open(repo, task("T1"))
    write_sprint(repo, task("T1") + task("T2"))
    assert cli("researcher", "away", "--until", _later(8))[0] == 0
    monkeypatch.setattr(rtc, "is_human", lambda: False)
    code, _, err = cli("sprint", "add", "day1", "T2")
    assert code == 64 and "cannot add tasks" in err
    assert not any(e["kind"] == "added" for e in events(repo))
    monkeypatch.setattr(rtc, "is_human", lambda: True)  # the researcher may
    assert cli("sprint", "add", "day1", "T2")[0] == 0


def test_no_eligible_work_ends_the_dispatcher_after_writing_decisions(repo):
    write_sprint(repo, task("T1") + task("T2", extra='after = ["T1"]') + task("T3"), dispatch="order",
                 meta=ENVELOPE)
    code, lines = _dispatch(repo, watch=True)  # --watch would otherwise wait for orders until the window ends
    assert code == 0
    recorded = sd.read(repo, "day1")
    assert {d["task"] for d in recorded} == {"T1", "T3"}
    assert all(d["reason"].endswith("waits for an order") for d in recorded)
    assert next(d for d in recorded if d["task"] == "T1")["blocks"] == ["T2"]
    kinds = [e["kind"] for e in events(repo)]
    assert kinds[-1] == "no_eligible_work"
    assert any("no eligible work remains" in ln for ln in lines)
    _dispatch(repo, watch=True)  # a second dispatcher writes no decision twice
    assert len(sd.read(repo, "day1")) == 2


def test_failed_task_blocking_all_work_is_critical_and_stop_policy_stops(repo):
    write_sprint(repo, task("T1", done='["false"]') + task("T2", extra='after = ["T1"]'),
                 meta=ENVELOPE + 'human_decisions = "stop"\n')
    _dispatch(repo, watch=True)
    (d,) = sd.read(repo, "day1")
    assert d["task"] == "T1" and d["class"] == "critical blocking" and d["blocks"] == ["T2"]
    assert d["options"][0]["command"] == "steward sprint go day1 T1 --retry"
    assert any(e["kind"] == "stop" and e["by"] == "envelope" for e in events(repo))


def test_retry_limit_applies_only_inside_an_approved_overnight(cli, repo, human, tmp_path):
    marker = tmp_path / "tried"
    flaky = f"test -e {marker} && exit 0; touch {marker}; exit 1"
    write_sprint(repo, task("T1", command=flaky), meta=ENVELOPE + "retry_limit = 1\n")
    _dispatch(repo)
    assert not any(e.get("by") == "envelope" and e["kind"] == "order" for e in events(repo))  # not approved
    marker.unlink()
    write_sprint(repo, task("T2", command=flaky), meta=ENVELOPE + "retry_limit = 1\n")
    (repo / sp.DIR / "day1.jsonl").unlink()
    assert cli("researcher", "overnight", "--sprint", "day1")[0] == 0
    _dispatch(repo)
    evs = events(repo)
    assert any(e.get("by") == "envelope" and e["kind"] == "order" for e in evs)
    assert sp.states(sp.load(repo, "day1"), evs)["T2"]["state"] == "done"


# ------------------------------------------------------------------------------------------------- H7 the inbox
def test_decision_record_has_every_design_field(repo):
    write_sprint(repo, task("T1", done='["false"]') + task("T2"), meta=ENVELOPE)
    _dispatch(repo, watch=True)
    (d,) = [d for d in sd.read(repo, "day1") if d["task"] == "T1"]
    assert DESIGN_FIELDS <= set(d) and {"basis", "time", "seq", "hash"} <= set(d)
    assert d["class"] in sd.CLASSES and d["authorization"] in ("none", "signature", "terminal")
    assert d["recommendation"] == {"by": "steward default",
                                   "text": "Suggested next step (Steward default): inspect the evidence and recheck "
                                           "before ordering a retry"}
    assert all(set(o) == {"command", "consequence"} and o["command"].startswith("steward ") for o in d["options"])
    assert d["evidence"][0] == "development/sprints/day1.jsonl" and d["sprint"] == "day1"
    lines = (repo / sd.rel("day1")).read_text().splitlines()
    assert json.loads(lines[0])["kind"] == "genesis"  # append-only and hash-chained


def test_needs_you_consolidates_decisions_per_sprint(cli, repo):
    write_sprint(repo, task("T1") + task("T2"), dispatch="order", meta=ENVELOPE)
    _dispatch(repo, watch=True)
    code, out, err = cli("next", "--format", "json")
    assert code == 0, err
    rows = [r for r in json.loads(out)["waiting_on_human"] if r["kind"] == "decision"]
    assert len(rows) == 1
    row = rows[0]
    assert row["title"] == "2 decisions wait in sprint day1" and len(row["options"]) == 2
    assert row["source"] == ".steward/sprints/day1/decisions.jsonl"
    assert row["action"] == {"kind": "open_file", "target": row["source"]}
    assert row["command"] == "steward researcher decisions day1"
    text = cli("next")[1]
    assert "2 decisions wait in sprint day1" in text and "steward sprint go day1 T1" in text  # expanded
    notes = json.loads(cli("notifications", "--format", "json")[1])["items"]
    assert not [n for n in notes if n["kind"] == "decision"]  # notifications keep their kinds
    # answered only with an existing command: the count drops when the task moves
    cli("sprint", "go", "day1", "T1")
    row = next(r for r in json.loads(cli("next", "--format", "json")[1])["waiting_on_human"] if r["kind"] == "decision")
    assert row["title"] == "1 decision waits in sprint day1"
    code, out, _ = cli("researcher", "decisions", "--format", "json")
    assert code == 0 and [d["task"] for d in json.loads(out)["sprints"][0]["decisions"]] == ["T2"]


# ------------------------------------------------------------------------------------------------- H8 the debrief
def test_debrief_from_a_fixture_sprint_never_says_succeeded(cli, repo, human):
    write_sprint(repo, task("T1", extra='title = "make the step that succeeded faster"').replace(
        'title = "task T1"\n', "") + task("T2", done='["false"]') + task("T3", extra='after = ["T2"]'),
        meta=ENVELOPE)
    log = repo / sp.log_rel("day1", "T1")
    _dispatch(repo, watch=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("LOG-LINE-NEVER-READ\n")
    lg = sp.led(repo, "day1", load_config(repo).steward.repo_id)
    readings = {"available_mem_mb": 1400.0, "swap_used_mb": 0, "free_disk_mb": 9000, "load_1m": None,
                "swap_growth_mb": 0}
    lg.append("watchdog_pause_alert", {"task": "T1", "readings": readings, "paused_s": 1900})
    lg.append("tokens_recorded", {"task": "T1", "tokens": 1234})
    code, out, err = cli("researcher", "debrief", "day1")
    assert code == 0, err
    first = out.splitlines()[2]
    assert first.startswith("Sprint day1 ran ") and "1 of 3 tasks are done" in first and "1 failed" in first
    assert "Decisions waiting (1, critical first)" in out and "[critical blocking] T2 failed" in out
    assert "pause limit exceeded (1400 MB free)" in out and "1,234 tokens" in out
    assert "The night's story" in out and "[development/sprints/day1.jsonl:" in out
    assert "LOG-LINE-NEVER-READ" not in out  # logs are named, not read
    assert "succeed" not in out.lower() and "success" not in out.lower()
    assert cli("researcher", "briefing", "day1")[1] == out  # the old name is kept
    code, js, err = cli("researcher", "debrief", "day1", "--format", "json")
    assert code == 0, err
    doc = json.loads(js)
    assert "succeed" not in js.lower()
    assert doc["decisions"][0]["class"] == "critical blocking"
    assert [t["task"] for t in doc["tasks"]] == ["T1", "T2", "T3"]
    assert all(f["source"] for f in doc["story"])
    assert doc["tokens"] == {"recorded": True, "total": 1234, "note": None}


def test_debrief_says_tokens_not_recorded_and_schemas_validate(cli, repo, human):
    import jsonschema

    write_sprint(repo, task("T1"), meta=ENVELOPE)
    _dispatch(repo)
    out = cli("researcher", "debrief")[1]  # the latest sprint by default
    assert "Tokens: not in the sprint's records; `steward tokens trend --by sprint`" in out
    for argv, name in ((("debrief",), "steward.researcher_debrief-0.1"),
                       (("decisions",), "steward.researcher_decisions-0.1"),
                       (("status",), "steward.researcher_status-0.1")):
        doc = json.loads(cli("researcher", *argv, "--format", "json")[1])
        jsonschema.validate(doc, json.loads((REPO / f"schemas/{name}.schema.json").read_text()))
