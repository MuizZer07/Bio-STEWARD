"""Regressions for the 1.1.1 CLI consumer fixes."""

import errno
import json
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import append, codes, gate, one
from steward import authorize, exchange, fsutil, integrity, sprint, upgrade
from steward.issues import read_last_error
from steward.models import load_config
from test_v0130_sprint import _sprint, repo  # noqa: F401
from test_v090_exchange import _repo, sh


@pytest.fixture
def exchange_projects(cli, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    sender = _repo(cli, tmp_path / "sender", "AAA", 'peers = { BBB = "../receiver" }\n')
    receiver = _repo(cli, tmp_path / "receiver", "BBB", 'peers = { AAA = "../sender" }\n')
    monkeypatch.chdir(sender)
    return sender, receiver


def response(sender, receiver, target):
    item_id = f"{sender}-RSP-001"
    return item_id, exchange.render({
        "schema": "steward.exchange/1", "id": item_id, "kind": "response", "from": sender,
        "to": receiver, "title": "Reply", "filed": date.today(), "responds_to": target,
    }, "## Decision\nverified: checked\n")


def test_s111_c1_exchange_refuses_reply_to_response(cli, exchange_projects, tmp_path):
    sender, _ = exchange_projects
    target = "AAA-REQ-001"
    assert cli("exchange", "new", "request", "--to", "BBB", "--title", "Request")[0] == 0
    item_id, data = response("BBB", "AAA", target)
    file = tmp_path / f"{item_id}.md"
    file.write_text(data)
    assert cli("exchange", "receive", file)[0] == 0
    before = exchange.states(sender)
    rc, _, err = cli("exchange", "respond", item_id, "verified", "--note", "Confirmed")
    assert rc != 0 and "exchange state" in err and target in err
    assert exchange.states(sender) == before
    assert not list((sender / "exchange/responses").glob("*.md"))
    rc, out, _ = cli("exchange", "status", "--format", "json")
    assert rc == 0
    assert next(item for item in json.loads(out)["items"] if item["id"] == item_id)["reply_options"] == []


@pytest.mark.parametrize("already_pulled", [True, False])
def test_s111_c1_exchange_withdrawn_response_is_informational(cli, exchange_projects, monkeypatch, already_pulled):
    sender, receiver = exchange_projects
    target, _ = response("BBB", "AAA", "AAA-REQ-001")
    item_id, data = response("AAA", "BBB", target)
    (sender / f"exchange/responses/{item_id}.md").write_text(data)
    append(receiver, "steward.toml", '\n[gates.default]\nrequire = ["R-01", "R-53"]\n')
    if already_pulled:
        sh(sender, "git", "add", "exchange")
        sh(sender, "git", "commit", "-qm", "legacy response")
        monkeypatch.chdir(receiver)
        rc, _, err = cli("exchange", "pull", "AAA")
        assert rc == 0, err
        assert one(cli.check(receiver)[1], "R-53")["status"] == "FAIL"
        monkeypatch.chdir(sender)
    rc, _, err = cli("exchange", "state", item_id, "withdrawn", "--note", " ")
    assert rc != 0 and "needs --note" in err
    assert cli("exchange", "state", item_id, "withdrawn", "--note", "Reply filed in error")[0] == 0
    assert one(cli.check(sender)[1], "R-53")["status"] == "PASS"
    sh(sender, "git", "add", "exchange")
    sh(sender, "git", "commit", "-qm", "withdraw response")
    monkeypatch.chdir(receiver)
    for _ in range(2):
        rc, _, err = cli("exchange", "pull", "AAA")
        assert rc == 0, err
    assert (receiver / f"exchange/inbox/{item_id}.md").is_file()
    report = cli.check(receiver, gate="default")[1]
    assert one(report, "R-53")["status"] == "PASS"
    assert "R-53.response_withdrawn" in codes(one(report, "R-53"))
    assert gate(report)["eligible"] is True
    assert [e["state"] for e in exchange.states(receiver)[item_id]] == ["acknowledged", "withdrawn"]


@pytest.mark.parametrize(("existing_branch", "missing_link"), [(True, False), (False, True), (False, False)])
def test_s111_c1_worktree_timeout_cleans_up_and_dispatches(cli, repo, monkeypatch, existing_branch, missing_link):
    _sprint(repo, dispatch="auto")
    path = repo / "development/sprints/day1.toml"
    path.write_text(path.read_text().split("[[task]]\nid = \"T3\"")[0].replace('after = ["T1"]\n', "")
                    .replace('command = "exit 3"', 'command = "true"'))
    sf = sprint.load(repo, "day1")
    assert sf.sprint.worktree_timeout_s > 120
    sf.sprint.worktree_timeout_s = 7
    path.write_text(path.read_text().replace('[sprint]\n', '[sprint]\nworktree_timeout_s = 7\n'))
    branch = "sprint/day1/T1"
    if existing_branch:
        sh(repo, "git", "branch", branch)
    wt = sprint.worktree_dir(repo, sf, "T1")
    other = repo.parent / "other"
    sh(repo, "git", "worktree", "add", "--detach", str(other))
    sh(repo, "git", "worktree", "lock", str(other))
    git_run = fsutil.git_run

    def timeout(root, *args, **kwargs):
        if args[:2] == ("worktree", "add") and str(wt) in args:
            assert kwargs["timeout"] == 7 and kwargs["kill_group_on_timeout"]
            git_run(root, *args, **kwargs, check=True)
            git_run(root, "worktree", "lock", str(wt), check=True)
            if missing_link:
                (wt / ".git").unlink()
            raise subprocess.TimeoutExpired("git worktree add", kwargs["timeout"])
        return git_run(root, *args, **kwargs)

    monkeypatch.setattr(fsutil, "git_run", timeout)
    cfg = load_config(repo)
    assert sprint.dispatch(repo, cfg, sprint.load(repo, "day1"), poll=0.01) == 0
    states = sprint.states(sf, sprint.events(repo, "day1"))
    assert states["T1"]["state"] == "failed" and "timed out after 7" in states["T1"]["note"]
    assert states["T2"]["state"] == "done"
    listed = sh(repo, "git", "worktree", "list", "--porcelain")
    assert not wt.exists() and str(wt) not in listed
    assert f"worktree {other}" in listed and "locked" in listed
    assert bool(sh(repo, "git", "branch", "--list", branch)) is existing_branch


def test_s111_c1_worktree_timeout_stops_git_checkout_child(tmp_path, monkeypatch):
    git = tmp_path / "git"
    child = "from pathlib import Path; import time; Path('started').touch(); time.sleep(2); Path('continued').touch()"
    git.write_text(f"#!{sys.executable}\nimport subprocess, sys\nsubprocess.run([sys.executable, '-c', {child!r}])\n")
    git.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    with pytest.raises(subprocess.TimeoutExpired):
        fsutil.git_run(tmp_path, "worktree", "add", "target", timeout=1, kill_group_on_timeout=True)
    assert (tmp_path / "started").is_file()
    time.sleep(1.2)
    assert not (tmp_path / "continued").exists()


def test_s111_c1_amend_keeps_confirmatory_with_old_or_new_entries(cli, example, monkeypatch):
    monkeypatch.chdir(example)
    append(example, "steward.toml", "\n[integrity]\n[policy]\n")
    decision = "Approve design revision"
    append(example, "development/DECISIONS.md", f"\n## {decision}\n")
    protocol = example / "protocol.md"
    protocol.write_text("Initial design\n")
    opts = ("--files", "protocol.md", "--contract", "expr-clf")
    _, out, _ = cli("freeze", "design", *opts, "--dry-run")
    freeze_hash = out.split()[1]
    verified = {"freeze-token": ("freeze.confirmatory", freeze_hash)}

    def verify(root, cfg, tag, *, action, expected_object, require_pinned):
        assert require_pinned and (action, expected_object) == verified[tag]
        return SimpleNamespace(principal="fixture")

    monkeypatch.setattr(authorize, "verify", verify)
    monkeypatch.setattr(authorize, "consume", lambda *args: None)
    rc, _, err = cli("freeze", "design", *opts, "--authorization", "freeze-token", "--decision", decision)
    assert rc == 0, err
    protocol.write_text("Revised design\n")
    rc, out, err = cli("amend", "propose", "design", "--reason", "Revise the design")
    assert rc == 0, err
    amend_hash = out.split("--object ")[1].split()[0]
    verified["amend-token"] = ("amend", amend_hash)
    rc, _, err = cli("amend", "apply", "design", "--authorization", "amend-token", "--decision", decision)
    assert rc == 0, err
    cfg = load_config(example)
    entry = integrity.state(example, cfg).entries[-1]
    assert entry["kind"] == "amend" and entry["confirmatory"] is True
    for legacy in (False, True):
        if legacy:
            led = integrity.ledger(example, cfg)
            led.append("amend", {key: entry[key] for key in ("name", "snapshot", "object",
                                                           "authorization", "decision", "proposal")})
        assert "(confirmatory)" in cli("integrity", "status")[1]
        status = json.loads(cli("integrity", "status", "--format", "json")[1])
        assert status["frozen"][0]["confirmatory"] is True
        assert status["frozen"][0]["sha256"] == amend_hash


def test_s111_c1_freeze_reports_snapshot_path_and_errno(cli, example, monkeypatch):
    monkeypatch.chdir(example)
    append(example, "steward.toml", "\n[integrity]\n")
    files = [f"protocol-{i:03}.txt" for i in range(950)]
    for file in files:
        (example / file).touch()
    bad_path = files[-1]
    read_bytes = Path.read_bytes

    def fail(path):
        if path.name == bad_path:
            raise OSError(errno.EIO, "fixture read failure")
        return read_bytes(path)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", fail)
        rc, _, err = cli("freeze", "design", "--files", *files)
        assert rc == 70 and bad_path in err and f"errno {errno.EIO}" in err
        with pytest.raises(OSError, match=rf"{bad_path}.*errno {errno.EIO}"):
            integrity.snapshot(example, [bad_path], [], None, None)
    last = read_last_error(example)
    assert last.path == bad_path and last.errno == errno.EIO


@pytest.mark.parametrize("installer", ["uv", "pip", "uv-tool"])
def test_s111_c1_upgrade_names_index_install(cli, tmp_path, monkeypatch, installer):
    monkeypatch.chdir(tmp_path)
    if installer == "uv-tool":
        (tmp_path / "uv-receipt.toml").touch()
    dist = SimpleNamespace(version=upgrade.__version__,
                           read_text={"INSTALLER": "uv" if installer == "uv-tool" else installer}.get)
    monkeypatch.setattr(upgrade, "distribution", lambda name: dist)
    monkeypatch.setattr(upgrade, "sys", SimpleNamespace(prefix=str(tmp_path), executable="fixture-python"))

    def no_network():
        pytest.fail("offline upgrade check contacted the index")

    monkeypatch.setattr(upgrade, "pypi_version", no_network)
    rc, out, err = cli("upgrade", "--check", "--format", "json")
    assert rc == 0, err
    doc = json.loads(out)
    assert doc["install_source"] == "index"
    assert doc["install_method"] == ("unknown" if installer == "uv" else installer)
    assert doc["source"] is None
    monkeypatch.setattr(upgrade, "pypi_version", lambda: upgrade.parse_version(upgrade.__version__))
    rc, out, err = cli("upgrade", "--check", "--online")
    assert rc == 0, err
    assert "(unknown)" not in out and "package index" in out and "PyPI" in out
