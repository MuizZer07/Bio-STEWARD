"""Local coworker policy exercised with stand-ins and an injectable clock."""

import datetime as dt
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from steward import blackouts, delegation, dispatch, sprint
from steward.ledger import entry_hash
from steward.models import load_config
from test_v0230_redelegation import (
    TASK, _hermetic, agent_task, calls, delegate, events, install, limited, repo, sh, status, write_sprint,
)

UTC = dt.timezone.utc


def _until():
    return (dt.datetime.now(UTC) + dt.timedelta(hours=1)).isoformat()


def _availability(cli, *args):
    code, out, err = cli("agents", "status", "--availability", "--format", "json", *args)
    assert code == 0, err
    doc = json.loads(out)
    assert doc["schema"] == "steward.agents_availability/0.1"
    return doc


def test_manual_blackout_expiry_requires_explicit_resume(cli, repo, tmp_path, monkeypatch):
    install(tmp_path, "codex")
    delegate(repo, workers=("codex",), on_limit="wait")
    now = dt.datetime.fromisoformat("2026-11-01T05:00:00+00:00")
    monkeypatch.setattr(blackouts, "utcnow", lambda: now)
    for until in ("2026-11-01T01:00:00-04:00", "2026-11-01T01:30:00", "2026-02-30T12:00:00Z"):
        assert cli("agents", "blackout", "codex", "--until", until, "--reason", "Temporary hold")[0] != 0
    assert cli("agents", "blackout", "unknown", "--until", _until(), "--reason", "Temporary hold")[0] == 64
    code, out, err = cli("agents", "blackout", "codex", "--until", "2026-11-01T01:30:00-05:00",
                         "--reason", "Temporary\n hold")
    assert code == 0 and "on this machine" in out, err
    row, = _availability(cli)["blackouts"]
    ident = row["id"]
    expiry = dt.datetime.fromisoformat(row["expires"])
    assert row["state"] == "BLACKOUT" and row["remaining_s"] == 5400
    assert row["reason"] == "Temporary hold"
    assert expiry == now + dt.timedelta(minutes=90)
    for now in (expiry, expiry + dt.timedelta(days=1)):
        row, = _availability(cli)["blackouts"]
        assert (row["state"], row["remaining_s"], row["label"]) == ("RECOVERY_PENDING", 0, "Resume required")
        choice = delegation.choose(repo, load_config(repo), [], now)
        assert choice.agent is None and choice.until is None and choice.refused
        assert ident in choice.why and "Resume required" in choice.why
    assert cli("agents", "resume", "codex", "--id", ident, "--reason", "Ready")[0] == 0
    assert _availability(cli)["blackouts"] == []
    assert delegation.choose(repo, load_config(repo), [], now).agent == "codex"
    assert json.loads(cli("agents", "status", "--format", "json")[1])["schema"] == "steward.agents_status/0.1"


def test_blackout_is_shared_across_projects_worktrees_and_restarts(cli, repo, tmp_path, monkeypatch):
    install(tmp_path, "agy")
    other, worktree = tmp_path / "other", tmp_path / "linked"
    other.mkdir()
    assert cli("init", "--repo", other)[0] == 0
    sh(repo, "git", "worktree", "add", "--detach", str(worktree))
    xdg = tmp_path / "user-state"
    monkeypatch.delenv("STEWARD_TEST_BLACKOUT_DIR", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(xdg))
    store = xdg / "bio-steward"
    assert not _availability(cli, "--repo", other)["blackouts"]
    assert not store.exists()
    assert cli("agents", "blackout", "agy", "--until", _until(), "--reason", "Local operator hold")[0] == 0
    record, = _availability(cli)["blackouts"]
    for checkout in (other, worktree):
        fresh = subprocess.run([sys.executable, "-m", "steward.cli", "agents", "status", "--availability",
                                "--format", "json"], cwd=checkout, text=True, capture_output=True, check=True)
        assert json.loads(fresh.stdout)["blackouts"][0]["id"] == record["id"]
        task = checkout / "task.md"
        task.write_text(TASK)
        code, _, err = cli("task", "dispatch", task, "--repo", checkout, "--to", "gemini", "--model", "test-model")
        assert code == 75 and "antigravity" in err and record["id"] in err
        assert not (checkout / ".steward/dispatch").exists()

    log, marker = store / blackouts.LOG, store / blackouts.MARKER
    original, anchor = log.read_bytes(), marker.read_bytes()
    task = other / "task.md"

    def refused():
        code, _, err = cli("task", "dispatch", task, "--repo", other, "--to", "agy")
        assert code == 75 and "restore the ledger and marker" in err
        assert not (other / ".steward/dispatch").exists()

    entries = [json.loads(line) for line in original.splitlines()]
    entries[-1]["version"] = "unsupported/2"
    entries[-1]["hash"] = entry_hash(entries[-1])
    log.write_text("".join(json.dumps(entry) + "\n" for entry in entries))
    marker.write_text(entries[-1]["hash"] + "\n")
    refused()
    marker.write_bytes(anchor)
    log.write_bytes(original[:-1])
    refused()
    log.write_bytes(original)
    log.chmod(0)
    refused()
    log.chmod(0o600)
    log.unlink()
    refused()
    target = tmp_path / "backup"
    target.write_bytes(original)
    target.chmod(0o600)
    log.symlink_to(target)
    refused()
    log.unlink()
    os.link(target, log)
    refused()
    log.unlink()
    log.write_bytes(original)
    log.chmod(0o600)
    saved_store = store.with_name("saved")
    store.rename(saved_store)
    store.symlink_to(saved_store, target_is_directory=True)
    refused()
    store.unlink()
    saved_store.rename(store)
    assert cli("agents", "resume", "gemini", "--id", record["id"], "--reason", "Ready", "--repo", other)[0] == 0
    assert not _availability(cli, "--repo", worktree)["blackouts"]
    assert calls(tmp_path) == []


def test_blackout_refuses_named_dispatch_and_filters_all_automatic_paths(cli, repo, tmp_path, monkeypatch):
    install(tmp_path, "codex", "agy", "claude")
    task = repo / "task.md"
    task.write_text(TASK)
    record = blackouts.open_blackout("codex", _until(), "Manual hold")
    write_sprint(repo, agent_task("T1", "codex"))
    code, _, err = cli("task", "dispatch", task, "--to", "codex")
    assert code == 75 and record["id"] in err and not (repo / ".steward/dispatch").exists()
    for _ in range(2):
        assert sprint.dispatch(repo, load_config(repo), sprint.load(repo, "day1"), poll=0.02) == 0
        assert status(cli)["T1"]["state"] == "refused"
        assert not sprint.worktree_dir(repo, sprint.load(repo, "day1"), "T1").exists()
        assert cli("sprint", "go", "day1", "T1", "--retry")[0] == 0
    assert not calls(tmp_path)

    delegate(repo, workers=("codex", "antigravity"), on_limit="master")
    assert cli("task", "dispatch", task, "--to", "auto", "--inline")[0] == 0
    assert [call["exe"] for call in calls(tmp_path)] == ["agy"]

    write_sprint(repo, agent_task("T1"))
    assert sprint.dispatch(repo, load_config(repo), sprint.load(repo, "day1"), poll=0.02) == 0
    assert status(cli)["T1"]["state"] == "review"
    master = blackouts.open_blackout("claude", _until(), "Master away")
    assert status(cli)["T1"]["state"] == "review"
    assert cli("sprint", "rework", "day1", "T1", "--note", "Additional checks")[0] == 0
    monkeypatch.setenv("STANDIN_AGY", "limit")
    assert sprint.dispatch(repo, load_config(repo), sprint.load(repo, "day1"), poll=0.02) == 0
    row = status(cli)["T1"]
    assert row["state"] == "refused" and master["id"] in row["note"]
    assert [a["agent"] for a in row["delegation"]["attempts"]] == ["antigravity", "antigravity"]
    assert {e["branch"] for e in events(repo, "T1") if e.get("branch")} == {"sprint/day1/T1"}
    assert [call["exe"] for call in calls(tmp_path)] == ["agy"] * 3
    assert not sprint.ledger_findings(sprint.load(repo, "day1"), events(repo))
    code, _, err = cli("task", "dispatch", task, "--to", "auto")
    assert code == 75 and master["id"] in err and "does it itself" not in err

    # Reset-time waits still work for an observed hold. The manual expiry supplies no reset.
    config = repo / "steward.toml"
    config.write_text(config.read_text().replace('on_limit = "master"', 'on_limit = "wait"'))
    now = dt.datetime.now(UTC)
    cfg = load_config(repo)
    later = (now + dt.timedelta(hours=3)).isoformat()
    limited(repo, "antigravity", later)
    assert dt.datetime.fromisoformat(delegation.choose(repo, cfg, [], now).until) == \
        dt.datetime.fromisoformat(later).replace(microsecond=0)
    blackouts.open_blackout("agy", _until(), "Manual hold too")
    choice = delegation.choose(repo, cfg, [], now, prefer="codex")
    assert choice.refused and choice.until is None

    # Automatic dispatch can continue on the same branch after a final locked refusal.
    cfg = load_config(repo)
    active = blackouts.snapshot(now)
    for agent in ("codex", "antigravity"):
        blackouts.resume(agent, active[agent]["id"], "New task")
    delegation.record_observed(repo, cfg.steward.repo_id, [
        {"agent": "antigravity", "installed": True, "version": None, "signed_in": None, "found": "PATH"},
    ])
    monkeypatch.delenv("STANDIN_AGY")
    write_sprint(repo, agent_task("T1") + agent_task("T2"))
    assert cli("sprint", "add", "day1", "T2")[0] == 0
    real_setup = sprint._worktree

    def codex_blackout_after_setup(*args):
        checkout = real_setup(*args)
        if "codex" not in blackouts.snapshot(blackouts.utcnow()):
            blackouts.open_blackout("codex", _until(), "Stopped during setup")
        return checkout

    monkeypatch.setattr(sprint, "_worktree", codex_blackout_after_setup)
    assert sprint.dispatch(repo, cfg, sprint.load(repo, "day1"), poll=0.02) == 0
    row = status(cli)["T2"]
    assert row["state"] == "review" and row["branch"] == "sprint/day1/T2"
    assert [a["agent"] for a in row["delegation"]["attempts"]] == ["antigravity"]
    assert [call["exe"] for call in calls(tmp_path)] == ["agy"] * 4
    assert not sprint.ledger_findings(sprint.load(repo, "day1"), events(repo))


@pytest.mark.parametrize("path", ["sprint", "brief"])
def test_blackout_write_and_spawn_have_one_order(cli, repo, tmp_path, monkeypatch, path):
    install(tmp_path, "codex")
    write_sprint(repo, agent_task("T1", "codex") + "\n[sprint.resources]\nmin_free_disk_mb = 1\n")  # a real process reads the real disk
    (repo / "task.md").write_text(TASK)
    args = (["sprint", "start", "day1"] if path == "sprint"
            else ["task", "dispatch", "task.md", "--to", "codex"])
    writer_locked, approaching_spawn = Event(), Event()
    with monkeypatch.context() as patch, ThreadPoolExecutor(1) as thread:
        host, name = (sprint, "_worktree") if path == "sprint" else (dispatch, "review_clone")
        setup = getattr(host, name)
        append = blackouts._append
        launch_host, launch_name = (sprint, "_launch") if path == "sprint" else (blackouts, "spawn")
        launch = getattr(launch_host, launch_name)

        def append_under_lock(*args):
            writer_locked.set()
            assert approaching_spawn.wait(10)
            assert not calls(tmp_path)
            return append(*args)

        def setup_with_writer(*args):
            checkout = setup(*args)
            writer.append(thread.submit(blackouts.open_blackout, "codex", _until(), "Writer won"))
            assert writer_locked.wait(10)
            return checkout

        def start_after_writer_locked(*args, **kwargs):
            approaching_spawn.set()
            return launch(*args, **kwargs)

        writer = []
        patch.setattr(blackouts, "_append", append_under_lock)
        patch.setattr(host, name, setup_with_writer)
        patch.setattr(launch_host, launch_name, start_after_writer_locked)
        code, out, err = cli(*args)
        writer[0].result(timeout=10)
    assert code == (0 if path == "sprint" else 75) and "Writer won" in out + err
    assert not calls(tmp_path)
    if path == "sprint":
        assert status(cli)["T1"]["state"] == "refused"
        assert any(e["kind"] == "launch_refusal" for e in events(repo))
        assert not sprint.attempts(events(repo), "T1")
        assert not (repo / "development/agents.jsonl").exists()
        assert cli("sprint", "go", "day1", "T1", "--retry")[0] == 0
    else:
        assert not list((repo / ".steward/dispatch").glob("*.md"))

    first, = blackouts.snapshot(blackouts.utcnow()).values()
    blackouts.resume("codex", first["id"], "Retry")
    marker, release = tmp_path / "provider-started", tmp_path / "provider-release"
    fake = tmp_path / "bin/codex"
    lines = fake.read_text().splitlines(keepends=True)
    fake.write_text(lines[0] + f"""
import pathlib, time
pathlib.Path({str(marker)!r}).touch()
while not pathlib.Path({str(release)!r}).exists():
    time.sleep(0.01)
""" + "".join(lines[1:]))
    with subprocess.Popen([sys.executable, "-m", "steward.cli", *args], cwd=repo,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as parent:
        try:
            deadline = time.monotonic() + 20
            while not marker.exists() and parent.poll() is None and time.monotonic() < deadline:
                time.sleep(0.01)
            assert marker.exists(), "provider did not start"
            second = blackouts.open_blackout("codex", _until(), "Provider started first")
            assert blackouts.resume("codex", first["id"], "Stale retry")["id"] == second["id"]
            if path == "sprint":
                while time.monotonic() < deadline:
                    active = _availability(cli)["active"]
                    if active:
                        break
                    time.sleep(0.01)
                assert [(a["task"], a["agent"]) for a in active] == [("T1", "codex")]
                assert _availability(cli)["blackouts"][0]["id"] == second["id"]
        finally:
            release.touch()
            out, err = parent.communicate(timeout=20)
        assert parent.returncode == 0, out + err
    assert [call["exe"] for call in calls(tmp_path)] == ["codex"]
    assert _availability(cli)["active"] == []
    if path == "sprint":
        assert status(cli)["T1"]["state"] == "done"
        assert "written by Codex" in sh(repo, "git", "log", "-1", "--format=%s", "sprint/day1/T1")
        assert not sprint.ledger_findings(sprint.load(repo, "day1"), events(repo))


def test_blackout_store_names_a_folder_others_can_write(cli, tmp_path, monkeypatch):
    """Master review: a world-writable parent folder is named with the fix, not as a damaged ledger."""
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o777)
    monkeypatch.setenv("XDG_STATE_HOME", str(shared.resolve() / "state"))
    monkeypatch.delenv("STEWARD_TEST_BLACKOUT_DIR", raising=False)
    code, out, err = cli("agents", "blackout", "codex", "--until", _until(), "--reason", "Temporary hold")
    assert code != 0
    assert f"chmod go-w {shared.resolve()}" in out + err and "restore the ledger" not in out + err
