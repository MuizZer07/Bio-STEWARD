"""Sprint watchdog and recovery with synthetic readings and short local processes."""

import json
import signal
import subprocess
import sys
import time

import pytest

from steward import runner, sprint as sp
from steward.models import RunSection, load_config
from test_w08_sprint import events, repo, sh, task, write_sprint  # noqa: F401


@pytest.fixture(autouse=True)
def no_process_enumeration(monkeypatch):
    # The jobs in this file have no child processes to discover.
    monkeypatch.setattr(runner, "_tree", lambda proc: [proc])
    monkeypatch.setattr(runner, "_kill_group", lambda *args: True)


def readings(repo, monkeypatch, available):
    samples = iter(available)
    monkeypatch.setattr(sp, "_watchdog_readings",
                        lambda _: sp.WatchdogReading(next(samples, 4000), 8192, 10000, None),
                        raising=False)


def test_disabled_watchdog_skips_readings(repo, monkeypatch):
    def unexpected(_):
        pytest.fail("the disabled watchdog sampled resources")

    monkeypatch.setattr(sp, "_watchdog_readings", unexpected)
    write_sprint(repo, task("T1"), meta="[sprint.watchdog]\nenabled = false")
    assert sp.dispatch(repo, load_config(repo), sp.load(repo, "day1"), poll=0.02) == 0


def test_windows_watchdog_records_pressure_as_a_stop(repo, monkeypatch):
    from types import SimpleNamespace

    readings(repo, monkeypatch, [1200])
    monkeypatch.setattr(sp, "_watchdog_can_pause", lambda: False)
    write_sprint(repo, task("T1"))
    sf = sp.load(repo, "day1")
    watchdog = sp._Watchdog(repo, sp.led(repo, "day1", load_config(repo).steward.repo_id), lambda _: None)
    attempt = (SimpleNamespace(poll=lambda: None), repo, "branch", sf.task[0], "main", {})
    stop = watchdog.tick(sf, {"T1": attempt})
    assert stop["now"] and stop["tasks"] == ["T1"]
    assert stop["reason"] == "memory pressure (pause unavailable on Windows)"
    assert watchdog.paused is None


def test_watchdog_swap_growth_and_low_memory_trigger_pause(repo, monkeypatch):
    from types import SimpleNamespace

    samples = iter([sp.WatchdogReading(3000, 8192, 10000, None),
                    sp.WatchdogReading(1700, 8320, 10000, None)])
    monkeypatch.setattr(sp, "_watchdog_readings", lambda _: next(samples))
    write_sprint(repo, task("T1"))
    sf = sp.load(repo, "day1")
    watchdog = sp._Watchdog(repo, sp.led(repo, "day1", load_config(repo).steward.repo_id), lambda _: None)
    attempt = (SimpleNamespace(poll=lambda: None), repo, "branch", sf.task[0], "main", {"run_id": "test"})
    watchdog.tick(sf, {"T1": attempt})
    assert watchdog.paused is None
    watchdog.next_sample = 0.0
    watchdog.tick(sf, {"T1": attempt})
    assert watchdog.paused == "T1"
    assert runner.SprintControl(repo, "test").paused()


@pytest.mark.parametrize("mode", ["none", "full"])
def test_watchdog_hard_stop_leaves_window_resumable(repo, cli, monkeypatch, mode):
    def sample(_):
        wt = repo if mode == "none" else sp.worktree_dir(repo, sp.load(repo, "day1"), "T1")
        active = wt / "once"
        return sp.WatchdogReading(400 if active.exists() else 4000, 0, 10000, None)

    monkeypatch.setattr(sp, "_watchdog_readings", sample)
    command = 'if test -e once; then true; else touch once; exec sleep 30; fi'
    if mode == "full":
        command = command.replace("then true", "then rm once")
    write_sprint(repo, task("T1", command), meta=f'worktree = "{mode}"\n[sprint.watchdog]\ninterval_s = 0.02')
    assert sp.dispatch(repo, load_config(repo), sp.load(repo, "day1"), poll=0.02) == 0
    assert sp.stopped(events(repo))["by"] == "watchdog"

    readings(repo, monkeypatch, [4000])
    code, out, err = cli("sprint", "resume", "day1")
    assert code == 0, out + err
    evs = events(repo)
    assert sp.stopped(evs) is None
    assert sp.states(sp.load(repo, "day1"), evs)["T1"]["state"] == "done"


def test_s3_watchdog_pause_resume_stop_from_injected_readings(repo, monkeypatch):
    # The sequence starts once both tasks run (the watchdog pauses the newest), however slowly the checkouts start.
    samples = iter([1200, 2000, 2000, 400])

    def sample(_):
        started = {e["task"] for e in events(repo) if e.get("kind") == "state" and e.get("state") == "running"}
        return sp.WatchdogReading(next(samples, 4000) if started >= {"T1", "T2"} else 4000, 8192, 10000, None)

    monkeypatch.setattr(sp, "_watchdog_readings", sample)
    write_sprint(repo, task("T1", "exec sleep 10") + task("T2", "exec sleep 10"),
                 meta="max_parallel = 2\n[sprint.watchdog]\ninterval_s = 0.35\nmax_pause_minutes = 0.001")
    assert sp.dispatch(repo, load_config(repo), sp.load(repo, "day1"), poll=0.02) == 0
    evs = events(repo)
    actions = [(e["task"], e["watchdog_action"]) for e in evs if e.get("watchdog_action")]
    assert actions[:2] == [("T2", "paused"), ("T2", "resumed")]
    assert set(actions[2:]) == {("T2", "stopped by watchdog"), ("T1", "stopped by watchdog")}
    assert not sp.ledger_findings(sp.load(repo, "day1"), evs)
    assert [e["readings"]["available_mem_mb"] for e in evs if e.get("watchdog_action")] == [1200, 2000, 400, 400]
    assert sp.stopped(evs)["by"] == "watchdog"
    from steward import cockpit
    from steward.ledger import verify

    outcomes = [e for e in verify(repo / (load_config(repo).run or RunSection()).ledger).entries if e["kind"] == "outcome"]
    assert len(outcomes) == 2 and all(e["status"] == "interrupted" for e in outcomes)
    assert sum("paused_s" in e for e in outcomes) == 1

    notifications = cockpit.notifications(repo, load_config(repo), sp.dt.datetime.now(sp.dt.timezone.utc))
    assert {i["kind"] for i in notifications["items"] if i["urgent"]} >= {"watchdog_stop", "watchdog_pause"}


def test_s3_watchdog_high_swap_level_alone_does_not_pause(repo, monkeypatch):
    readings(repo, monkeypatch, [2000, 2000, 2000])
    write_sprint(repo, task("T1", "exec sleep 0.5"), meta="[sprint.watchdog]\ninterval_s = 0.01")
    assert sp.dispatch(repo, load_config(repo), sp.load(repo, "day1"), poll=0.02) == 0
    assert not [e for e in events(repo) if e.get("watchdog_action")]
    assert sp.states(sp.load(repo, "day1"), events(repo))["T1"]["state"] == "done"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX process-group pause")
def test_s3_paused_time_is_not_wall_time(repo, tmp_path, monkeypatch):
    # Accelerate the supervisor's clock so the pause spans over one minute of its time.
    import threading

    real_clock = time.monotonic
    monkeypatch.setattr(runner.time, "monotonic", lambda: real_clock() * 1000)
    paused = threading.Event()
    signals = []
    real_killpg = runner.os.killpg

    def killpg(pid, sig):
        real_killpg(pid, sig)
        signals.append(sig)
        if sig == signal.SIGSTOP:
            paused.set()

    monkeypatch.setattr(runner.os, "killpg", killpg)
    control = runner.SprintControl(repo, "test")
    control.write(repo, "test", "paused")

    def recover():
        assert paused.wait(5)
        time.sleep(0.5)
        control.write(repo, "test", "running")

    thread = threading.Thread(target=recover)
    thread.start()
    try:
        # Wide margins for a slow machine: 0.1 s of work within 0.3 s of active time, a 0.5 s pause.
        result = runner.execute(["sleep", "0.1"], repo, runner.Limits(wall_s=300), tmp_path / "job.log",
                                poll=0.001, control=control)
    finally:
        thread.join()
    assert signals == [signal.SIGSTOP, signal.SIGCONT]
    assert result.status == "finished"
    assert result.details["paused_s"] >= 60
    assert result.details["active_wall_s"] < 300 < result.duration_s


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX dispatcher lifetime")
def test_s3_resume_after_killed_dispatcher(repo, cli):
    safe_task = 'if test -e once; then rm once; else touch once; exec sleep 30; fi'
    write_sprint(repo, task("T1", safe_task) + task("T2", "touch once; exec sleep 30"),
                 meta="max_parallel = 2\n[sprint.watchdog]\nenabled = false")
    helper = ("from pathlib import Path; from steward import sprint as sp; from steward.models import load_config; "
              "r=Path.cwd(); sp.dispatch(r, load_config(r), sp.load(r, 'day1'), poll=0.02)")
    proc = subprocess.Popen([sys.executable, "-c", helper], cwd=repo)
    sf = sp.load(repo, "day1")
    wt = sp.worktree_dir(repo, sf, "T1")
    other = sp.worktree_dir(repo, sf, "T2")
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and proc.poll() is None:
            if all((checkout / "once").exists() for checkout in (wt, other)):
                break
            time.sleep(0.02)
        assert (wt / "once").exists() and (other / "once").exists()
        sh(other, "git", "add", "once")
        sh(other, "git", "commit", "-qm", "unrecorded work")
        unknown = sh(other, "git", "rev-parse", "HEAD")
        sh(repo, "git", "worktree", "lock", str(wt))
        sh(repo, "git", "worktree", "lock", str(other))
        proc.kill()
        proc.wait(timeout=3)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            code, out, err = cli("sprint", "resume", "day1")
            if code != 75:
                break
            time.sleep(0.05)
        assert code == 0, out + err
        assert "T1: re-ordered" in out
        assert "branch sprint/day1/T2" in out and unknown in out
        worktrees = sh(repo, "git", "worktree", "list", "--porcelain").split("\n\n")
        assert {line for block in worktrees if "\nlocked" in block for line in block.splitlines()
                if line.startswith("branch ")} == {"branch refs/heads/sprint/day1/T2"}
        code, out, err = cli("sprint", "status", "day1", "--format", "json")
        assert code == 0, err
        assert {r["id"]: r["state"] for r in json.loads(out)["tasks"]} == {"T1": "done", "T2": "failed"}
        assert not sp.ledger_findings(sf, events(repo))
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=3)
