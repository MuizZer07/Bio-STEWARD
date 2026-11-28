"""0.25.0 Q06 (delegation follow-ups found in sprint use):

- a headless Antigravity run that ends with a refused command ("... permission ... auto-denied") is a "cannot run"
  ending: its uncommitted work is committed and the task re-delegated;
- `agent = "auto"` and re-delegation read `requires` and never give a task to a worker that cannot offer it
  (Antigravity offers no network);
- a done command marked `serial = true`, or any done command of a task that requires a display, takes the sprint's
  serial lock, so parallel tasks run such checks one at a time.

The stand-in agents are those of the D02 tests, with one more mode: `refused` writes a file, leaves it uncommitted and
ends with Antigravity's headless permission message.
"""

import datetime as dt
import fcntl
import json
import os
import sys
import threading
import time

import pytest
from pydantic import ValidationError

from steward import delegation as dg
from steward import sprint as sp
from test_v0230_redelegation import (  # noqa: F401 - the fixtures are used by name
    STANDIN, UTC, _hermetic, _iso, agent_task, calls, delegate, events, kinds, ledger_ok, limited, repo, sh, status,
    write_sprint,
)

REFUSED_MSG = ('no output produced - a tool required the "command" permission that headless mode cannot prompt for, '
               "so it was auto-denied")
REFUSE = '''if mode == "refused":
    pathlib.Path(exe + "-partial.txt").write_text("partial\\n")
    print(''' + repr(REFUSED_MSG) + ''', flush=True)
    sys.exit(1)
if mode == "limit":'''
STANDIN_Q = STANDIN.replace('if mode == "limit":', REFUSE, 1)
assert STANDIN_Q != STANDIN


def install(tmp_path, *exes):
    for exe in exes:
        f = tmp_path / "bin" / exe
        f.write_text(f"#!{sys.executable}\n{STANDIN_Q}")
        f.chmod(0o755)


def subjects(repo, branch="sprint/day1/T1"):
    return sh(repo, "git", "log", "--format=%s", f"main..{branch}").splitlines()


# ---------------------------------------------------------------- a refused command is a "cannot run" ending
@pytest.mark.parametrize("text", [
    REFUSED_MSG,
    "Error: tool run_command needs a Permission that was AUTO-DENIED in headless mode",
])
def test_Q06_antigravitys_refused_command_is_a_cannot_run_ending(text):
    e = dg.ending("antigravity", "working on it\n" + text + "\n")
    assert e is not None and e.kind == "refused" and e.reset is None and "auto-denied" in e.message.lower()


def test_Q06_the_refused_ending_is_antigravitys_only_and_an_ordinary_failure_is_not_one():
    assert dg.ending("codex", REFUSED_MSG) is None and dg.ending("claude-code", REFUSED_MSG) is None
    assert dg.ending("antigravity", "permission granted; the tests failed") is None
    assert "refused" in dg.KINDS


def test_Q06_a_refused_run_is_committed_and_redelegated_and_antigravity_stays_available(cli, repo, tmp_path,
                                                                                       monkeypatch):
    install(tmp_path, "claude", "codex", "agy")
    delegate(repo)  # workers: antigravity, codex
    monkeypatch.setenv("STANDIN_AGY", "refused")
    write_sprint(repo, agent_task("T1", done='["test -f agy-partial.txt", "test -f codex.txt"]'))
    code, out, err = cli("sprint", "start", "day1")
    assert code == 0, err
    assert "T1: redelegated (antigravity cannot run: a command it needed was refused" in out
    assert kinds(repo, "T1") == ["running", "redelegated", "running", "checking", "review"]
    red = next(e for e in events(repo, "T1") if e.get("state") == "redelegated")
    assert red["agent"] == "antigravity" and red["reason"] == "refused" and red["reset"] is None
    assert "Antigravity's partial work is committed" in red["note"] and red["commit"]
    subs = subjects(repo)
    assert "written by Antigravity" in subs[-1] and "partial work" in subs[-1] and "stopped before it finished" in subs[-1]
    assert "agy-partial.txt" in sh(repo, "git", "show", "--name-only", "--format=", red["commit"]).splitlines()
    assert [c["exe"] for c in calls(tmp_path)] == ["agy", "codex"]
    ledger_ok(repo)
    # the ending is recorded, but it says nothing of Antigravity's availability for other tasks
    row = [json.loads(ln) for ln in (repo / dg.LEDGER).read_text().splitlines()][-1]
    assert (row["agent"], row["state"], row["redelegated"]) == ("antigravity", "refused", True)
    _, raw, _ = cli("agents", "status", "--format", "json")
    agy = next(a for a in json.loads(raw)["agents"] if a["agent"] == "antigravity")
    assert agy["state"] == "available" and agy["last"]["state"] == "refused"
    s = status(cli)["T1"]
    assert [(a["agent"], a["outcome"], a["reason"]) for a in s["delegation"]["attempts"]] == [
        ("codex", "review", None), ("antigravity", "redelegated", "refused")]


def test_Q06_without_delegation_a_refused_named_antigravity_task_fails_with_its_work_committed(cli, repo, tmp_path,
                                                                                              monkeypatch):
    install(tmp_path, "agy")
    monkeypatch.setenv("STANDIN_AGY", "refused")
    write_sprint(repo, agent_task("T1", "antigravity", done='["test -f agy-partial.txt"]'))
    code, out, err = cli("sprint", "start", "day1")
    assert code == 0, err
    assert kinds(repo, "T1") == ["running", "failed"]
    failed = next(e for e in events(repo, "T1") if e.get("state") == "failed")
    assert "antigravity cannot run (a command it needed was refused" in failed["note"]
    assert "Antigravity's partial work is committed" in failed["note"] and failed["commit"]
    assert "written by Antigravity" in subjects(repo)[0]


# ---------------------------------------------------------------- network: requires decides who may take a task
def test_Q06_a_named_codex_task_that_needs_network_is_never_redelegated_to_antigravity(cli, repo, tmp_path,
                                                                                       monkeypatch):
    install(tmp_path, "claude", "codex", "agy")
    delegate(repo, workers=("codex", "antigravity"))
    monkeypatch.setenv("STANDIN_CODEX", "limit")
    write_sprint(repo, agent_task("T1", "codex", done='["test -f claude.txt"]', extra='requires = ["network"]'))
    code, out, err = cli("sprint", "start", "day1")
    assert code == 0, err
    assert "T1: redelegated (codex cannot run: usage limit" in out
    assert [c["exe"] for c in calls(tmp_path)] == ["codex", "claude"]  # antigravity is skipped: no network
    run2 = [e for e in events(repo, "T1") if e.get("state") == "running"][1]
    assert (run2["agent"], run2["role"]) == ("claude-code", "master")
    assert kinds(repo, "T1")[-1] == "done"


def test_Q06_an_auto_task_that_needs_network_skips_antigravity_and_waits_rather_than_take_it(cli, repo, tmp_path):
    install(tmp_path, "claude", "codex", "agy")
    delegate(repo, on_limit="wait")
    reset = (dt.datetime.now(UTC) + dt.timedelta(hours=10)).replace(microsecond=0)  # after the window ends
    limited(repo, "codex", reset.isoformat().replace("+00:00", "Z"))
    write_sprint(repo, agent_task("T1", done='["test -f codex.txt"]', extra='requires = ["network"]'))
    code, out, err = cli("sprint", "start", "day1")
    assert code == 0, err
    assert calls(tmp_path) == []  # antigravity is available, but it cannot offer the network
    wait = next(e for e in events(repo, "T1") if e.get("state") == "waiting")
    assert "antigravity cannot offer network" in wait["note"] and wait["until"]


def test_Q06_sprint_check_names_the_agents_a_requirement_rules_out(cli, repo, tmp_path):
    install(tmp_path, "claude", "codex", "agy")
    delegate(repo)
    write_sprint(repo, agent_task("T1", extra='requires = ["network"]') + agent_task("T2")
                 + agent_task("T3", extra='requires = ["display"]'))
    code, out, err = cli("sprint", "check", "day1")
    assert code == 0, err
    assert "delegation: T1 requires network: never given to antigravity (cannot offer network)" in out
    assert "delegation: T3 requires display: never given to antigravity (cannot offer display), codex (cannot " \
           "offer display)" in out
    assert "delegation: T2 requires" not in out


def test_Q06_skipped_for_reads_the_workers_and_the_master():
    from steward.models import DelegationSection

    cfg = type("C", (), {"delegation": DelegationSection(master="codex", workers=["antigravity"])})()
    assert dg.skipped_for(cfg, []) == []
    assert dg.skipped_for(cfg, ["network"]) == ["antigravity (cannot offer network)"]
    assert dg.skipped_for(cfg, ["display"]) == ["antigravity (cannot offer display)", "codex (cannot offer display)"]


# ---------------------------------------------------------------- serial done commands
def _task(**kw):
    base = {"id": "T1", "title": "t", "command": "true", "done": ["true"]}
    return sp.Task.model_validate({**base, **kw})


def test_Q06_done_takes_a_table_marked_serial_and_a_display_task_is_serial_throughout():
    t = _task(done=["a", {"command": "b", "serial": True}, {"command": "c"}])
    assert t.done_commands() == ["a", "b", "c"] and t.serial() == [False, True, False]
    t = _task(agent="claude-code", prompt="p", requires=["display"], done=["a", {"command": "b"}])
    assert t.serial() == [True, True]
    for bad in ([{"command": ""}], [{"command": "a", "serial": True, "extra": 1}], [{"serial": True}], ["  "]):
        with pytest.raises(ValidationError):
            _task(done=bad)


def test_Q06_a_task_with_string_done_commands_keeps_its_hash():
    t = _task(done=["python -m pytest -q"])
    assert t.model_dump(mode="json")["done"] == ["python -m pytest -q"]  # as before 0.25.0, so task_sha is unchanged
    assert sp.task_sha(t) == sp.task_sha(_task(done=["python -m pytest -q"]))


def test_Q06_the_agent_prompt_names_the_commands_not_the_tables():
    sf = sp.SprintFile.model_validate({
        "schema": "steward.sprint/0.1",
        "sprint": {"id": "s", "window": {"start": dt.datetime(2026, 1, 1, tzinfo=UTC),
                                         "end": dt.datetime(2026, 1, 2, tzinfo=UTC)}},
        "task": [{"id": "T1", "title": "t", "agent": "claude-code", "prompt": "p",
                  "done": ["make lint", {"command": "make editor-test", "serial": True}]}]})
    assert "exit 0 in this worktree: make lint; make editor-test." in sp.agent_prompt(sf.task[0], sf)


def _forever():
    return dt.datetime.now(UTC) + dt.timedelta(hours=1)


def test_Q06_serial_checks_of_parallel_tasks_run_one_at_a_time(tmp_path):
    root = tmp_path / "r"
    root.mkdir()
    log = tmp_path / "order.log"
    cmd = f'echo start >> "{log}"; sleep 0.3; echo end >> "{log}"'
    tasks = [_task(id=f"T{i}", done=[{"command": cmd, "serial": True}]) for i in (1, 2, 3)]
    results: dict[str, list] = {}

    def run(t):
        results[t.id] = sp._checks(root, t, lambda: False, _forever(), lock=(root, "s1"))

    threads = [threading.Thread(target=run, args=(t,)) for t in tasks]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert log.read_text().split() == ["start", "end"] * 3  # never two at once
    assert all(r == [{"command": cmd, "exit": 0, "serial": True}] for r in results.values())
    assert (root / sp.serial_lock_rel("s1")).is_file()


def test_Q06_a_serial_check_waits_for_the_lock_and_a_plain_one_does_not(tmp_path):
    root = tmp_path / "r"
    root.mkdir()
    lock = root / sp.serial_lock_rel("s1")
    lock.parent.mkdir(parents=True)
    fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)  # another process of the sprint holds it
    t = _task(done=["true", {"command": "true", "serial": True}])
    got: list = []
    th = threading.Thread(target=lambda: got.append(sp._checks(root, t, lambda: False, _forever(), lock=(root, "s1"))))
    th.start()
    time.sleep(0.5)
    assert th.is_alive()  # the plain command ran; the serial one waits
    os.close(fd)
    th.join(5)
    assert got == [[{"command": "true", "exit": 0}, {"command": "true", "exit": 0, "serial": True}]]


def test_Q06_a_stop_while_waiting_for_the_lock_leaves_the_check_not_run(tmp_path):
    root = tmp_path / "r"
    root.mkdir()
    lock = root / sp.serial_lock_rel("s1")
    lock.parent.mkdir(parents=True)
    fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    stop_at = time.monotonic() + 0.3
    try:
        res = sp._checks(root, _task(done=[{"command": "touch ran", "serial": True}]),
                         lambda: time.monotonic() > stop_at, _forever(), lock=(root, "s1"))
    finally:
        os.close(fd)
    assert res[0]["exit"] is None and res[0]["serial"] is True and "waited for the serial lock" in res[0]["note"]
    assert not (root / "ran").exists()


def test_Q06_a_serial_lock_reached_through_a_link_is_not_used(tmp_path):
    root = tmp_path / "r"
    (root / ".steward").mkdir(parents=True)
    (tmp_path / "elsewhere").mkdir()
    (root / ".steward" / "sprints").symlink_to(tmp_path / "elsewhere")
    res = sp._checks(root, _task(done=[{"command": "touch ran", "serial": True}]), lambda: False, _forever(),
                     lock=(root, "s1"))
    assert res[0]["exit"] is None and "serial lock" in res[0]["note"] and not (root / "ran").exists()


def test_Q06_a_sprint_records_its_serial_checks_and_sprint_check_names_them(cli, repo, tmp_path):
    install(tmp_path, "claude")
    write_sprint(repo, agent_task("T1", "claude-code",
                                  done='["test -f claude.txt", { command = "test -f claude.txt", serial = true }]')
                 + agent_task("T2", "claude-code", done='["true"]', extra='requires = ["display"]'))
    code, out, err = cli("sprint", "check", "day1")
    assert code == 0, err
    assert ("serial: T1: test -f claude.txt (marked serial; runs under the sprint's serial lock, "
            ".steward/sprints/day1/serial.lock)") in out
    assert "serial: T2: true (the task requires display;" in out
    code, out, err = cli("sprint", "start", "day1")
    assert code == 0, err
    s = status(cli)  # validated against steward.sprint_status/0.1
    assert s["T1"]["state"] == "done"
    assert s["T1"]["checks"] == [{"command": "test -f claude.txt", "exit": 0},
                                 {"command": "test -f claude.txt", "exit": 0, "serial": True}]
    assert s["T2"]["checks"] == [{"command": "true", "exit": 0, "serial": True}]
    ledger_ok(repo)
