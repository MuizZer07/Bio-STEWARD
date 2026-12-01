"""STW-069: Muse Code (`muse`) as a third delegation worker.

Muse Code needs a subscription to call a model, so these tests check the contract with its CLI, not its work: the
argv steward builds, the endings it prints without credentials (real fixtures), re-delegation away from it, and, when
the real CLI is installed, that it accepts every flag steward passes (its `echo` provider runs with no account and no
network). Its usage-limit and refusal texts are added from real runs once the project subscribes.
"""

import json
import os
import shutil
import socket
import subprocess
import sys

import pytest

from steward import delegation as dg
from steward import dispatch as dp
from steward import sprint as sp

UTC_FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "agent_endings")
SPRINT_HEAD = ('schema = "steward.sprint/0.1"\n[sprint]\nid = "s"\n'
               "window = { start = 2026-11-27T00:00:00Z, end = 2026-11-28T00:00:00Z }\n")


def one_task(extra=""):
    sf = sp.SprintFile.model_validate(__import__("tomllib").loads(
        SPRINT_HEAD + f'[[task]]\nid = "T1"\ntitle = "t"\nagent = "muse"\nprompt = "Do it."\ndone = ["true"]\n{extra}'))
    return sf, sf.task[0]


# ---------------------------------------------------------------- the agent tables
def test_muse_is_a_delegation_agent_with_its_provider_and_no_status_command():
    from steward.models import DELEGATION_AGENTS

    assert "muse" in DELEGATION_AGENTS and "muse" in sp.ADAPTERS
    a = dg.AGENTS["muse"]
    assert (a.executable, a.folders, a.status, a.default_model) == ("muse", (".local/bin",), None, None)
    assert dg.PROVIDERS["muse"] == "meta" and sp.OFFERS["muse"] == {"network"}
    assert sp.COMMITS_STOPPED["muse"] == "Muse Code"


def test_a_limit_line_is_not_read_as_muse_signed_out():
    # until its real limit text is recorded, a limit is an ordinary task failure, never a sign-out
    assert dg.ending("muse", "You've hit your usage limit. Try again in 2 hours.", None) is None


# ---------------------------------------------------------------- task dispatch --to muse
def test_dispatch_review_is_read_only_offline_and_keeps_foreign_rules_out(monkeypatch, tmp_path):
    monkeypatch.setattr(dp, "muse_path", lambda: "/x/muse")
    argv = dp.command("muse", "-starts with a dash", tmp_path, tmp_path, False, None, False)
    assert argv[:2] == ["/x/muse", "exec"] and argv[-2:] == ["--", "-starts with a dash"]
    for flag in ("--no-foreign-personal-context", "--disable-request-user-input", "--disable-web-tools",
                 "--disable-write"):
        assert flag in argv
    assert argv[argv.index("--sandbox-network") + 1] == "restricted"
    assert not {"--yolo", "--disable-sandbox", "--disable-approval", "--json", "--model"} & set(argv)


def test_dispatch_implement_writes_and_passes_the_model(monkeypatch, tmp_path):
    monkeypatch.setattr(dp, "muse_path", lambda: "/x/muse")
    argv = dp.command("muse", "p", tmp_path, tmp_path, True, "spark-1", False)
    assert "--disable-write" not in argv and argv[argv.index("--model") + 1] == "spark-1"


def test_dispatch_without_muse_names_the_installer_and_reads_as_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(dp, "muse_path", lambda: None)
    with pytest.raises(FileNotFoundError) as e:
        dp.command("muse", "p", tmp_path, tmp_path, False, None, False)
    assert "dev.meta.ai/install.sh" in str(e.value)
    assert dg.ending("muse", f"steward: {e.value}", None).kind == "missing"


def test_task_brief_for_muse(cli, tmp_path):
    task = tmp_path / "T.md"
    task.write_text("# Task: x\n\n- **ID:** T-1\n\n## Goal\nReview it.\n")
    code, out, err = cli("task", "brief", str(task), "--for", "muse")
    assert code == 0, err
    assert out.startswith("# Brief for Muse Code (beta): x (T-1)") and "muse exec --disable-write" in out


# ---------------------------------------------------------------- the sprint adapter
def test_sprint_read_only_runs_muse_alone_with_its_event_stream(monkeypatch):
    monkeypatch.setattr(dp, "muse_path", lambda: "/x/muse")
    sf, t = one_task('permissions = "read-only"')
    argv = sp.command(t, sf)
    assert argv[:2] == ["/x/muse", "exec"] and "--json" in argv and "--disable-write" in argv
    assert argv[-1] == sp.agent_prompt(t, sf) and "Report what you found" in argv[-1]


def test_sprint_edit_is_committed_by_the_sprint_and_network_is_opt_in(monkeypatch):
    monkeypatch.setattr(dp, "muse_path", lambda: "/x/muse")
    sf, t = one_task('permissions = "edit"\nrequires = ["network"]\nmodel = "m1"')
    argv = sp.command(t, sf)
    assert argv[:3] == ["/bin/sh", "-c", sp.COMMIT_STEP] and "written by Muse Code" in argv[4]
    inner = argv[5:]
    assert inner[:2] == ["/x/muse", "exec"] and "--disable-write" not in inner
    assert inner[inner.index("--sandbox-network") + 1] == "enabled" and "--disable-web-tools" not in inner
    assert inner[inner.index("--model") + 1] == "m1"
    prompt = inner[-1]
    assert "Do not commit: when you exit, the sprint commits" in prompt and "cannot write .git" not in prompt
    summary = sp.permission_summary(t)
    assert "committed by the sprint after Muse Code exits" in summary and "network on" in summary
    assert "not enforced" in summary


def test_sprint_refuses_a_display_task_for_muse():
    with pytest.raises(Exception, match="display"):
        one_task('requires = ["display"]')


# ---------------------------------------------------------------- re-delegation away from a signed-out Muse
STANDIN = r'''
import json, os, sys
exe = os.path.basename(sys.argv[0])
with open(os.environ["STANDIN_LOG"], "a") as f:
    f.write(json.dumps({"exe": exe, "argv": sys.argv[1:]}) + "\n")
if exe == "muse":
    sys.stderr.write(open(os.environ["MUSE_SIGNED_OUT"]).read())
    sys.exit(1)
print("A review: nothing to change.")
'''


@pytest.fixture
def hermetic(monkeypatch, tmp_path):
    real = socket.socket.connect

    def guard(self, address, *a, **k):
        if isinstance(address, tuple):
            pytest.fail(f"network access to {address}")
        return real(self, address, *a, **k)

    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("STEWARD_CONFIG_HOME", str(tmp_path / "config"))
    for k in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(k, "T")
    for k in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(k, "t@example.org")
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for exe in ("muse", "codex"):
        (bin_ / exe).write_text(f"#!{sys.executable}\n{STANDIN}")
        (bin_ / exe).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}{os.pathsep}/usr/bin{os.pathsep}/bin")
    monkeypatch.setenv("STANDIN_LOG", str(tmp_path / "calls.jsonl"))
    monkeypatch.setenv("MUSE_SIGNED_OUT", os.path.join(UTC_FIXTURES, "muse-signed-out.txt"))
    return tmp_path


@pytest.mark.skipif(not shutil.which("git"), reason="needs git")
def test_auto_dispatch_moves_from_a_signed_out_muse_to_the_next_worker(cli, hermetic, monkeypatch):
    r = hermetic / "r"
    r.mkdir()
    cli("init", "--repo", r)
    p = r / "steward.toml"
    p.write_text(p.read_text() + '\n[delegation]\nmaster = "claude-code"\nworkers = ["muse", "codex"]\n'
                 'on_limit = "next"\n')
    (r / "T-1.md").write_text("# Task: review\n\n- **ID:** T-1\n\n## Goal\nReview `README.md`.\n")
    for a in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "init"]):
        subprocess.run(["git", *a], cwd=r, check=True, capture_output=True)
    monkeypatch.chdir(r)
    code, out, err = cli("task", "dispatch", "T-1.md", "--to", "auto")
    assert code == 0, err
    assert "delegation: muse takes it" in out and "redelegated: muse cannot run (signed_out)" in out
    assert "delegation: codex takes it" in out and "Muse Code support is in beta" in err
    made = [json.loads(ln) for ln in (hermetic / "calls.jsonl").read_text().splitlines()]
    assert [c["exe"] for c in made] == ["muse", "codex"] and "--disable-write" in made[0]["argv"]
    _, raw, _ = cli("agents", "status", "--format", "json")
    assert next(a for a in json.loads(raw)["agents"] if a["agent"] == "muse")["state"] == "signed_out"


# ---------------------------------------------------------------- the real CLI, echo provider (no account, no network)
REAL = dg.locate("muse")[0]


@pytest.mark.skipif(REAL is None or os.environ.get("STEWARD_NO_AGENT_CLIS") == "1", reason="Muse Code not installed")
@pytest.mark.parametrize("write,network,events", [(False, False, False), (True, True, True)])
def test_the_real_muse_accepts_every_flag_steward_passes(tmp_path, write, network, events):
    argv = dp.muse_argv(REAL, "-a prompt that starts with a dash", write=write, network=network, events=events)
    argv[2:2] = ["--provider", "echo", "--no-session-log"]  # echo: no model call; no log under the user's home
    r = subprocess.run(argv, cwd=tmp_path, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    if events:
        last = json.loads(r.stdout.strip().splitlines()[-1])
        assert last["payload_type"] == "run.terminal.completed"
        assert last["payload"]["text"].rstrip() == "echo: -a prompt that starts with a dash"
    else:
        assert r.stdout.strip() == "echo: -a prompt that starts with a dash"
    assert "personal rules" not in r.stderr  # --no-foreign-personal-context kept them out
