"""1.3 sprint 2: what the commit and push hooks see and decide (development/design/DESIGN_hooks_1.3.md).
C10 (§1), C2 (§2), C8 (§3)."""

import subprocess

import pytest

from test_v081_defects import git_needed, gitrepo, sh  # noqa: F401

PRIVACY = '\n[privacy]\ndenylist_file = ".steward/private/denylist.txt"\n[gates.push]\nrequire = ["R-01", "R-07"]\n'


def _push(repo, ref="main"):
    return subprocess.run(["git", "push", "-q", "origin", ref], cwd=repo, capture_output=True, text=True)


# ---------------------------------------------------------------- §1 C10: the staged check and private lists
@pytest.fixture
def private_push(cli, gitrepo, tmp_path):
    remote = tmp_path / "remote.git"
    sh(tmp_path, "git", "init", "-q", "--bare", str(remote))
    sh(gitrepo, "git", "remote", "add", "origin", str(remote))
    with open(gitrepo / "steward.toml", "a") as f:
        f.write(PRIVACY)
    ignore = gitrepo / ".gitignore"
    text = ignore.read_text() if ignore.is_file() else ""
    if ".steward/" not in text.split():
        ignore.write_text(text + "\n.steward/\n")
    (gitrepo / ".steward/private").mkdir(parents=True, exist_ok=True)
    (gitrepo / ".steward/private/denylist.txt").write_text("# private names\nProjectNightjar\n")
    sh(gitrepo, "git", "add", "-A")
    sh(gitrepo, "git", "commit", "-qm", "privacy")
    assert "denylist" not in sh(gitrepo, "git", "ls-files")  # the list is never committed
    cli("hooks", "install", "--gate", "push")
    return gitrepo


@git_needed
def test_c10_clean_push_passes_with_a_gitignored_private_list(private_push):
    p = _push(private_push)
    assert p.returncode == 0, p.stderr


@git_needed
def test_c10_a_listed_term_is_refused_at_push_with_list_line_only(private_push):
    (private_push / "notes.txt").write_text("Internal codename: projectnightjar.\n")
    sh(private_push, "git", "add", "notes.txt")
    sh(private_push, "git", "commit", "-qm", "leak", "--no-verify")
    p = _push(private_push)
    assert p.returncode != 0 and "push refused" in p.stderr
    assert "R-07" in p.stderr and "nightjar" not in (p.stdout + p.stderr).lower()
    assert "notes.txt:1 denylist:2" in p.stderr  # where, and which list line; never the term


@git_needed
def test_c10_no_list_in_the_checkout_stays_unknown(private_push):
    (private_push / ".steward/private/denylist.txt").unlink()
    p = _push(private_push)
    assert p.returncode != 0 and "UNKNOWN" in p.stderr and "R-07" in p.stderr


@git_needed
def test_c10_a_public_list_is_never_taken_from_the_checkout(cli, gitrepo, tmp_path):
    from pathlib import Path

    from steward import privacy as pv
    from steward.authorize import checkout_hint
    from steward.models import load_config

    with open(gitrepo / "steward.toml", "a") as f:
        f.write('\n[[terms]]\nname = "policy"\nfile = "policy-terms.txt"\npublic = true\n')
    (gitrepo / "policy-terms.txt").write_text("Forbidden\n")
    staged = tmp_path / "staged"
    staged.mkdir()
    (staged / "steward.toml").write_text((gitrepo / "steward.toml").read_text())
    cfg = load_config(staged)
    with checkout_hint(gitrepo):
        lists = {s.name: s for s in pv.load(staged, cfg)}
    assert lists["policy"].state == "missing"  # the commit's own public policy decides
    (staged / ".steward/private").mkdir(parents=True)
    with open(staged / "steward.toml", "a") as f:
        f.write(PRIVACY.split("[gates.push]")[0])
    (gitrepo / ".steward/private").mkdir(parents=True, exist_ok=True)
    (gitrepo / ".steward/private/denylist.txt").write_text("Secretname\n")
    (staged / ".steward/private/denylist.txt").write_text("Othername\n")  # present in the staged copy: it wins
    cfg = load_config(staged)
    with checkout_hint(gitrepo):
        lists = {s.name: s for s in pv.load(staged, cfg)}
    assert [t.text for t in lists["denylist"].terms] == ["Othername"]
    assert Path(staged).is_dir()


# ---------------------------------------------------------------- §3 C8: R-48 awaits the first run
from conftest import codes, one  # noqa: E402
from test_integrity import DECISION, PY, approve, irepo, repo  # noqa: E402, F401


def _contract(irepo):
    import pathlib

    src = pathlib.Path(__file__).resolve().parents[1] / "examples/toy-expression-benchmark/benchmarks/expr-clf.contract.toml"
    (irepo / "benchmarks").mkdir()
    text = src.read_text().replace("[comparison]\n", '[comparison]\noutput = "results/comparison.json"\n', 1)
    (irepo / "benchmarks/expr-clf.contract.toml").write_text(text)
    sh(irepo, "git", "add", "-A")
    sh(irepo, "git", "commit", "-qm", "contract")
    return ("--files", "benchmarks/expr-clf.contract.toml", "--contract", "expr-clf")


def _freeze_signed(cli, irepo, args):
    _, out, _ = cli("freeze", "c", *args, "--dry-run")
    tag = approve(cli, irepo, action="freeze.confirmatory", obj=out.split()[1])
    assert cli("freeze", "c", *args, "--authorization", tag, "--decision", DECISION)[0] == 0


def _r48(rep):
    return [r for r in rep["verdict"]["results"] if r["rule"] == "R-48"]


def test_c8_frozen_confirmatory_contract_awaits_its_first_run(cli, irepo):
    args = _contract(irepo)
    _, rep = cli.check(irepo)
    assert [r["status"] for r in _r48(rep)] == ["INCOMPLETE"]  # not frozen yet: as before
    _freeze_signed(cli, irepo, args)
    _, rep = cli.check(irepo)
    assert one(rep, "R-39")["status"] == "PASS"
    r48 = _r48(rep)
    assert [r["status"] for r in r48] == ["NOT_APPLICABLE"] and "awaiting the first run" in r48[0]["reason"]
    assert "R-48.awaiting_first_run" in codes(r48[0])
    gate = next(g for g in rep["verdict"]["gates"] if g["name"] == "default")
    # the freeze-before-run order no longer blocks; what still blocks here is this fixture's incomplete data
    assert not {b["rule"] for b in gate["blocking"]} & {"R-39", "R-48"}


def test_c8_after_a_run_r48_behaves_as_before(cli, irepo):
    args = _contract(irepo)
    _freeze_signed(cli, irepo, args)
    cli("run", "--contract", "expr-clf", "--", PY, "-c", "pass")  # a run that wrote no output
    _, rep = cli.check(irepo)
    assert [r["status"] for r in _r48(rep)] == ["INCOMPLETE"]
    assert "R-48.no_output" in codes(_r48(rep)[0])


# ---------------------------------------------------------------- §2 C2: pre-commit, frozen sets and branches
from test_integrity import freeze  # noqa: E402


def _commit(repo, *args, env=None):
    import os

    e = dict(os.environ, **(env or {}))
    return subprocess.run(["git", "commit", "-q", *args], cwd=repo, capture_output=True, text=True, env=e)


@pytest.fixture
def frozen_repo(cli, irepo):
    assert freeze(cli)[0] == 0
    sh(irepo, "git", "add", "-A")
    sh(irepo, "git", "add", "-f", "development/DECISIONS.md", "proto/protocol.md")  # a global *.md ignore
    sh(irepo, "git", "commit", "-qm", "frozen", "--no-verify")
    cli("hooks", "install", "--gate", "default")
    sh(irepo, "git", "checkout", "-q", "-b", "task/x")
    return irepo


@git_needed
def test_c2_a_staged_edit_to_a_frozen_file_is_refused_naming_the_set(frozen_repo):
    with open(frozen_repo / "proto/protocol.md", "a") as f:
        f.write("x")
    sh(frozen_repo, "git", "add", "-f", "proto/protocol.md")
    p = _commit(frozen_repo, "-m", "edit frozen")
    assert p.returncode != 0 and "frozen set 'design'" in p.stderr and "proto/protocol.md changed" in p.stderr


@git_needed
def test_c2_commit_a_and_commit_path_are_judged_on_their_own_index(frozen_repo):
    with open(frozen_repo / "proto/protocol.md", "a") as f:
        f.write("x")
    p = _commit(frozen_repo, "-m", "edit frozen", "--", "proto/protocol.md")  # a temporary index (GIT_INDEX_FILE)
    assert p.returncode != 0 and "frozen set 'design'" in p.stderr


@git_needed
def test_c2_a_staged_deletion_is_refused(frozen_repo):
    sh(frozen_repo, "git", "rm", "-q", "--cached", "proto/protocol.md")
    p = _commit(frozen_repo, "-m", "untrack protocol")
    assert p.returncode != 0 and "proto/protocol.md deleted" in p.stderr


@git_needed
def test_c2_a_change_outside_every_set_is_allowed(frozen_repo):
    (frozen_repo / "notes.txt").write_text("free\n")
    sh(frozen_repo, "git", "add", "notes.txt")
    p = _commit(frozen_repo, "-m", "notes")
    assert "frozen set" not in p.stderr and "takes merges only" not in p.stderr


@pytest.fixture
def branch_repo(cli, gitrepo):
    with open(gitrepo / "steward.toml", "a") as f:
        f.write('\n[branches]\nintegration = "develop"\nprotected = ["develop"]\n')
    sh(gitrepo, "git", "commit", "-qam", "branches")
    sh(gitrepo, "git", "checkout", "-q", "-b", "develop")
    cli("hooks", "install", "--gate", "default")
    return gitrepo


@git_needed
def test_c2_a_plain_commit_on_the_integration_branch_is_refused(branch_repo):
    (branch_repo / "a.txt").write_text("a\n")
    sh(branch_repo, "git", "add", "a.txt")
    p = _commit(branch_repo, "-m", "direct")
    assert p.returncode != 0 and "'develop' takes merges only" in p.stderr and "STEWARD_ALLOW_DIRECT_COMMIT" in p.stderr
    p = _commit(branch_repo, "-m", "direct", env={"STEWARD_ALLOW_DIRECT_COMMIT": "1"})
    assert "takes merges only" not in p.stderr


@git_needed
def test_c2_a_merge_on_the_integration_branch_is_allowed(branch_repo):
    sh(branch_repo, "git", "checkout", "-q", "-b", "task/y")
    (branch_repo / "b.txt").write_text("b\n")
    sh(branch_repo, "git", "add", "b.txt")
    sh(branch_repo, "git", "commit", "-qm", "task", "--no-verify")
    sh(branch_repo, "git", "checkout", "-q", "develop")
    p = subprocess.run(["git", "merge", "--no-ff", "-q", "-m", "merge task", "task/y"], cwd=branch_repo,
                       capture_output=True, text=True)
    assert "takes merges only" not in p.stderr, p.stderr


# ---------------------------------------------------------------- 1.3 sprint 3, lever 1: hook output
@git_needed
def test_lever1_a_passing_pre_commit_prints_one_line(cli, gitrepo, capsys):
    from steward import hooks

    assert hooks.run_pre_commit(gitrepo, "default") == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and out[0].startswith("Gate default: ELIGIBLE")


@git_needed
def test_lever1_a_refused_push_names_the_next_command(private_push):
    (private_push / "notes.txt").write_text("Internal codename: projectnightjar.\n")
    sh(private_push, "git", "add", "notes.txt")
    sh(private_push, "git", "commit", "-qm", "leak", "--no-verify")
    p = _push(private_push)
    assert p.returncode != 0 and "  next: " in p.stderr
