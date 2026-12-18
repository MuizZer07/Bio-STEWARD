"""1.3 sprint 4: Resource Traffic Control (DESIGN_rtc_1.3): holder records, the first-come queue, `rtc status`,
release, ground stop, expected start and traffic advisories. Old slot and watchdog forms keep working."""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

from steward import rtc, runner

REPO = Path(__file__).resolve().parents[1]


def _project(cli, path: Path, extra: str = "") -> Path:
    path.mkdir(parents=True)
    cli("init", "--repo", path)
    with open(path / "steward.toml", "a") as f:
        f.write("\n[run]\nslots = { heavy = 1 }\n" + extra)
    return path


def _sleeper(root: Path, *extra: str, seconds: float = 30) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-m", "steward.cli", "run", "--slot", "heavy", *extra, "--",
                             sys.executable, "-c", f"import time; time.sleep({seconds})"], cwd=root,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)


def _until(pred, timeout: float = 20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if (v := pred()):
            return v
        time.sleep(0.1)
    raise AssertionError("condition not reached")


def _status(cli, root: Path) -> dict:
    code, out, err = cli("rtc", "status", "--repo", root, "--format", "json")
    assert code == 0, err
    return json.loads(out)


def _stop(*procs):
    for p in procs:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=20)
            except subprocess.TimeoutExpired:
                p.kill()


# ---------------------------------------------------------------------------------------------------- status and queue
def test_rtc_status_shows_holders_queue_and_notams(cli, tmp_path, monkeypatch):
    shared = tmp_path / "airspace"
    a = _project(cli, tmp_path / "a", f'slots_dir = "{shared}"\n')
    b = _project(cli, tmp_path / "b", f'slots_dir = "{shared}"\n')
    from steward import blackouts

    blackouts.open_blackout("codex", (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)).isoformat(),
                            "usage limit")
    first = _sleeper(a, "--estimate-min", "40", "--label", "train")
    try:
        _until(lambda: _status(cli, b)["slots"][0]["cleared"])
        second = _sleeper(b, "--wait")
        try:
            doc = _until(lambda: (d := _status(cli, b))["slots"][0]["holding"] and d)
            slot = doc["slots"][0]
            assert doc["airspace"]["scope"] == "shared"
            assert slot["name"] == "heavy" and slot["permits"] == 1
            assert slot["cleared"][0]["project"] == "a" and slot["cleared"][0]["estimate_min"] == 40
            assert slot["cleared"][0]["run"]  # the run ID is noted once it is known
            assert slot["holding"][0]["position"] == 1 and slot["holding"][0]["expected_start"]
            assert doc["notams"][0]["agent"] == "codex"
            _, text, _ = cli("rtc", "status", "--repo", b)
            assert "1/1 busy · 1 queued" in text and "cleared (running)" in text and "holding (queued)" in text
            assert "NOTAM (blackout)  codex closed until" in text
        finally:
            _stop(second)
    finally:
        _stop(first)


def test_rtc_status_json_schema(cli, tmp_path):
    import jsonschema

    root = _project(cli, tmp_path / "p")
    doc = _status(cli, root)
    schema = json.loads((REPO / "schemas/steward.rtc_status-0.1.schema.json").read_text())
    jsonschema.validate(doc, schema)
    assert doc["schema"] == "steward.rtc_status/0.1" and doc["ground_stop"] is None


def test_rtc_status_never_takes_a_permit(cli, tmp_path, monkeypatch):
    """A probe would hold the permit for an instant and make a concurrent run without --wait fail."""
    import builtins

    root = _project(cli, tmp_path / "p")
    slots = root / ".steward/slots"
    slots.mkdir(parents=True, exist_ok=True)
    (slots / "heavy.0.lock").touch()
    opened: list[str] = []
    real_open, real_bopen = os.open, builtins.open
    monkeypatch.setattr(os, "open", lambda path, *a, **k: (opened.append(str(path)), real_open(path, *a, **k))[1])
    monkeypatch.setattr(builtins, "open", lambda path, *a, **k: (opened.append(str(path)), real_bopen(path, *a, **k))[1])
    _status(cli, root)
    monkeypatch.undo()
    assert not [o for o in opened if o.endswith(".lock") and "slots" in o], "rtc status opened a permit's lock"


def test_rtc_queue_is_first_come_first_served(tmp_path):
    d, log = tmp_path / "slots", tmp_path / "order.txt"
    script = ("import sys, time; from pathlib import Path; from steward.runner import Slot\n"
              "s = Slot(Path(sys.argv[1]), 'gpu', 1, sys.argv[2]); assert s.acquire(True)\n"
              "open(sys.argv[3], 'a').write(sys.argv[4]); time.sleep(0.3); s.release()\n")
    holder = runner.Slot(tmp_path, "gpu", 1, str(d))
    assert holder.acquire(False)
    procs = []
    for n in range(3):
        procs.append(subprocess.Popen([sys.executable, "-c", script, str(tmp_path), str(d), str(log), str(n)]))
        _until(lambda: len(rtc.live_tickets(d, "gpu")) == n + 1)
    holder.release()
    for p in procs:
        assert p.wait(timeout=30) == 0
    assert log.read_text() == "012"


def test_rtc_no_wait_does_not_cut_in(tmp_path):
    d = tmp_path / "slots"
    holder = runner.Slot(tmp_path, "gpu", 1, str(d))
    assert holder.acquire(False)
    ticket = rtc.Ticket(d, "gpu")  # someone is holding (queued)
    try:
        holder.release()  # the permit is free, but a job is queued
        assert not runner.Slot(tmp_path, "gpu", 1, str(d)).acquire(False)
    finally:
        ticket.remove()
    s = runner.Slot(tmp_path, "gpu", 1, str(d))
    assert s.acquire(False)
    s.release()


def test_rtc_dead_waiter_ticket_removed(tmp_path):
    d = tmp_path / "slots"
    q = rtc.queue_dir(d, "gpu")
    q.mkdir(parents=True)
    dead = q / f"{time.time_ns():020d}-999999-deadbeef.ticket"
    dead.touch()  # nobody holds its lock: its waiter is gone
    assert rtc.live_tickets(d, "gpu") == [] and not dead.exists()


def test_rtc_wait_timeout_removes_its_ticket(tmp_path):
    d = tmp_path / "slots"
    holder = runner.Slot(tmp_path, "gpu", 1, str(d))
    assert holder.acquire(False)
    told = []
    assert not runner.Slot(tmp_path, "gpu", 1, str(d)).acquire(False, 0.3, on_holding=told.append)
    assert told == [1] and rtc.live_tickets(d, "gpu") == []
    holder.release()


# ---------------------------------------------------------------------------------------------------- release
def test_rtc_dead_holder_released_automatically(cli, tmp_path):
    root = _project(cli, tmp_path / "p")
    d = root / ".steward/slots"
    d.mkdir(parents=True)
    rtc.holder_path(d, "heavy", 0).write_text(json.dumps(
        {"version": rtc.HOLDER_VERSION, "slot": "heavy", "permit": 0, "pid": 999999, "pid_created": 1.0,
         "since": "2026-12-07T09:00:00+00:00", "project": "gone", "run": "r1"}))
    doc = _status(cli, root)
    assert doc["slots"][0]["cleared"] == [] and doc["slots"][0]["stale"][0]["run"] == "r1"
    s = runner.Slot(root, "heavy", 1)  # the permit was free all along; the next holder overwrites the record
    assert s.acquire(False)
    assert json.loads(rtc.holder_path(d, "heavy", 0).read_text())["pid"] == os.getpid()
    s.release()
    assert not rtc.holder_path(d, "heavy", 0).exists()
    rtc.holder_path(d, "heavy", 0).write_text(json.dumps({"pid": 999999, "pid_created": 1.0, "permit": 0}))
    code, out, _ = cli("rtc", "release", "heavy", "--repo", root, "--reason", "cleanup")
    assert code == 0 and "stale" in out and not rtc.holder_path(d, "heavy", 0).exists()


def test_rtc_release_live_holder_is_human_only(cli, tmp_path, monkeypatch):
    root = _project(cli, tmp_path / "p")
    job = _sleeper(root)
    try:
        _until(lambda: _status(cli, root)["slots"][0]["cleared"] and
               _status(cli, root)["slots"][0]["cleared"][0]["run"])
        monkeypatch.setattr(rtc, "is_human", lambda: False)
        code, _, err = cli("rtc", "release", "heavy.0", "--repo", root, "--reason", "agent tries")
        assert code == 77 and "only a person" in err and job.poll() is None
        monkeypatch.setattr(rtc, "is_human", lambda: True)
        code, _, err = cli("rtc", "release", "heavy", "--repo", root, "--reason", "no permit named")
        assert code == 64 and "heavy.0" in err and job.poll() is None
        monkeypatch.setattr("builtins.input", lambda q: "n")
        code, out, _ = cli("rtc", "release", "heavy.0", "--repo", root, "--reason", "changed my mind")
        assert code == 1 and "not stopped" in out and job.poll() is None
        monkeypatch.setattr("builtins.input", lambda q: "y")
        code, out, _ = cli("rtc", "release", "heavy.0", "--repo", root, "--reason", "stuck job")
        assert code == 0 and "stopped" in out
        assert job.wait(timeout=30) is not None
        log = [json.loads(l) for l in (root / "development/runs.jsonl").read_text().splitlines()]
        assert any(e.get("kind") == "outcome" and e["status"] == "interrupted" for e in log)
    finally:
        _stop(job)


# ---------------------------------------------------------------------------------------------------- ground stop
def test_ground_stop_human_only_and_lifted_explicitly(cli, tmp_path, monkeypatch):
    monkeypatch.setattr(rtc, "is_human", lambda: False)
    code, _, err = cli("rtc", "ground-stop", "--reason", "agent")
    assert code == 64 and "person" in err and rtc.ground_stop() is None
    monkeypatch.setattr(rtc, "is_human", lambda: True)
    code, out, _ = cli("rtc", "ground-stop", "--reason", "disk nearly full")
    assert code == 0 and "running jobs continue" in out
    stop = rtc.ground_stop()
    assert stop["reason"] == "disk nearly full"
    code, _, err = cli("rtc", "ground-stop", "--reason", "again")
    assert code != 0 and "already active" in err
    time.sleep(0.01)
    assert rtc.ground_stop()["id"] == stop["id"]  # never lifted by itself
    monkeypatch.setattr(rtc, "is_human", lambda: False)
    code, _, _ = cli("rtc", "resume", "--reason", "agent lifts")
    assert code == 64 and rtc.ground_stop() is not None
    monkeypatch.setattr(rtc, "is_human", lambda: True)
    code, _, err = cli("rtc", "resume", "--id", "0" * 32, "--reason", "wrong id")
    assert code != 0 and stop["id"] in err
    code, out, _ = cli("rtc", "resume", "--reason", "space freed")
    assert code == 0 and rtc.ground_stop() is None


def test_ground_stop_refuses_new_runs_not_running_ones(cli, tmp_path, monkeypatch):
    root = _project(cli, tmp_path / "p")
    job = _sleeper(root, seconds=3)
    try:
        _until(lambda: _status(cli, root)["slots"][0]["cleared"])
        rtc.set_ground_stop("maintenance")
        code, _, err = cli("run", "--repo", root, "--", sys.executable, "-c", "pass")
        assert code == rtc.EXIT_GROUND_STOP and "ground stop" in err
        assert job.wait(timeout=30) == 0  # the running job landed
        from steward import blackouts

        with pytest.raises(blackouts.Refused, match="ground stop"):
            blackouts.spawn("codex", lambda: None)
        _, text, _ = cli("rtc", "status", "--repo", root)
        assert text.splitlines()[1].startswith("GROUND STOP (new runs paused, machine-wide; running jobs continue)")
    finally:
        _stop(job)
        rtc.lift_ground_stop(None, "done")
    assert cli("run", "--repo", root, "--", sys.executable, "-c", "pass")[0] == 0


def test_ground_stop_holds_sprint_tasks(tmp_path, monkeypatch):
    from steward import sprint as sp

    rtc.set_ground_stop("overnight check")
    now = dt.datetime.now(dt.timezone.utc)

    class T:
        agent, model, id, requires = "shell", None, "T1", []
    what, a = sp.assign(tmp_path, object(), T, {"state": "ready"}, [], now)
    assert what == "wait" and a["until"] == rtc.ground_stop()["since"] and "ground stop" in a["why"]
    again = sp.assign(tmp_path, object(), T, {"state": "ready"}, [], now + dt.timedelta(minutes=5))
    assert again[1]["until"] == a["until"]  # a fixed time: no new waiting event each round


# ---------------------------------------------------------------------------------------------------- expected start
def test_expected_start_from_recorded_run_times():
    now = dt.datetime(2026, 12, 7, 9, 0, tzinfo=dt.timezone.utc)
    cleared = [{"since": "2026-12-07T08:30:00+00:00", "estimate_min": 60},
               {"since": "2026-12-07T08:50:00+00:00", "estimate_min": 20}]
    assert rtc.expected_starts(cleared, 2, 3, now) == ["2026-12-07T09:10+00:00", "2026-12-07T09:30+00:00", None]
    assert rtc.expected_starts([{"since": "2026-12-07T08:30:00+00:00"}], 1, 1, now) == [None]
    assert rtc.expected_starts([], 1, 1, now) == ["2026-12-07T09:00+00:00"]  # a free permit: now


# ---------------------------------------------------------------------------------------------------- traffic advisory
def test_traffic_advisory_on_overlapping_task_files(tmp_path, monkeypatch):
    from steward import sprint as sp

    class SF:
        class sprint:
            id = "s1"
    monkeypatch.setattr(sp, "load", lambda root, sid: SF)
    monkeypatch.setattr(sp, "events", lambda root, sid: [])
    monkeypatch.setattr(sp, "closed", lambda evs, st: None)
    monkeypatch.setattr(sp, "order", lambda sf: ["T1", "T2", "T3"])
    monkeypatch.setattr(sp, "states", lambda sf, evs: {
        "T1": {"state": "running", "branch": "b1"}, "T2": {"state": "review", "branch": "b2"},
        "T3": {"state": "done", "branch": "b3"}})
    monkeypatch.setattr(sp, "_start_of", lambda root, sf, s: "base")
    monkeypatch.setattr(sp, "worktree_dir", lambda root, sf, tid: tmp_path / "none")
    files = {"b1": ["src/a.py", "src/b.py"], "b2": ["src/b.py", "README.md"], "b3": ["src/a.py"]}
    monkeypatch.setattr(sp, "changed_files", lambda root, base, branch: files[branch])
    (tmp_path / sp.DIR).mkdir(parents=True)
    (tmp_path / sp.DIR / "s1.toml").write_text("")
    assert rtc.advisories(tmp_path) == [{"sprint": "s1", "tasks": ["T1", "T2"], "files": ["src/b.py"]}]
    doc = {"airspace": {"scope": "repository", "dir": ".steward/slots"}, "slots": [], "notams": [],
           "ground_stop": None, "advisories": rtc.advisories(tmp_path), "problems": []}
    assert "traffic advisory (file overlap): s1 T1 and T2 both change 1 file(s) (src/b.py)" in rtc.render(doc)


# ---------------------------------------------------------------------------------------------------- compatibility
def test_old_slot_and_watchdog_forms_still_work(cli, tmp_path):
    root = _project(cli, tmp_path / "p")
    assert cli("run", "--repo", root, "--slot", "heavy", "--", sys.executable, "-c", "pass")[0] == 0
    code, _, err = cli("run", "--repo", root, "--slot", "nope", "--", sys.executable, "-c", "pass")
    assert code == 64 and "unknown slot" in err
    from steward.sprint import SprintWatchdog

    assert SprintWatchdog().enabled  # `[sprint] watchdog` keeps its key; the recorded state keeps its words
    assert "stopped by watchdog" in (REPO / "src/steward/sprint.py").read_text()


def test_rtc_skill_not_in_core_budget():
    bundles = tomllib.loads((REPO / "skills/BUNDLES.toml").read_text())
    assert "resource-traffic-control" in bundles["manage"]["skills"]
    assert all("resource-traffic-control" not in b["skills"] for k, b in bundles.items() if k != "manage")
    text = (REPO / "skills/resource-traffic-control/SKILL.md").read_text()
    assert "steward rtc status" in text and "--wait" in text


# ---------------------------------------------------------------------------------------------------- review fixes
def test_rtc_permit_held_without_a_record_shows_busy_unknown(cli, tmp_path):
    """A run from before 1.3 holds its permit without a record; a queued job shows it is busy."""
    root = _project(cli, tmp_path / "p")
    d = root / ".steward/slots"
    d.mkdir(parents=True)
    fh = open(d / "heavy.0.lock", "a+")
    fcntl.flock(fh, fcntl.LOCK_EX)  # the "1.2" holder: a lock, no record
    ticket = rtc.Ticket(d, "heavy")
    try:
        slot = _status(cli, root)["slots"][0]
        assert slot["unknown_busy"] == 1 and slot["holding"][0]["expected_start"] is None
        _, text, _ = cli("rtc", "status", "--repo", root)
        assert "1/1 busy · 1 queued" in text and "holder unknown" in text
    finally:
        ticket.remove()
        fh.close()
    assert _status(cli, root)["slots"][0]["unknown_busy"] == 0


def test_ground_stop_record_removed_fails_closed(cli, tmp_path):
    rtc.set_ground_stop("maintenance")
    state = Path(os.environ["XDG_STATE_HOME"]) / "bio-steward"
    (state / rtc.LOG).unlink()  # removing the record does not lift the stop silently
    root = _project(cli, tmp_path / "p")
    code, _, err = cli("run", "--repo", root, "--", sys.executable, "-c", "pass")
    assert code == rtc.EXIT_GROUND_STOP and "damaged" in err
    (state / rtc.MARKER).unlink()  # both removed together: a person's deliberate reset, as for blackouts
    assert rtc.ground_stop() is None


def test_rtc_release_needs_the_runs_own_lock_not_just_the_slot_record(cli, tmp_path, monkeypatch):
    """The holder record is writable by any process of the account: it alone never makes release signal a process."""
    root = _project(cli, tmp_path / "p")
    victim = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        import psutil

        d = root / ".steward/slots"
        d.mkdir(parents=True)
        rtc.holder_path(d, "heavy", 0).write_text(json.dumps(
            {"pid": victim.pid, "pid_created": psutil.Process(victim.pid).create_time(), "permit": 0,
             "run": "forged", "project": "p"}))
        monkeypatch.setattr(rtc, "is_human", lambda: True)
        monkeypatch.setattr("builtins.input", lambda q: "y")
        code, out, _ = cli("rtc", "release", "heavy.0", "--repo", root, "--reason", "forged record")
        assert code == 1 and "not stopped" in out and victim.poll() is None
    finally:
        victim.kill()
        victim.wait()
