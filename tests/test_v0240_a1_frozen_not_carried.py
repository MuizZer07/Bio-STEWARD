"""1.4.0 A1: a frozen file that git does not carry is compared where it is, and an absent file is never called changed."""

import os
import shutil
import subprocess

import pytest

from conftest import codes, one
from test_v081_defects import git_needed, gitrepo, sh  # noqa: F401

ZERO = "0" * 40
pytestmark = git_needed


@pytest.fixture
def frepo(gitrepo, tmp_path):
    with open(gitrepo / "steward.toml", "a") as f:
        f.write("\n[integrity]\n")
    (gitrepo / ".gitignore").write_text((gitrepo / ".gitignore").read_text() + "\nresults/\n/disk\n"
                                        if (gitrepo / ".gitignore").is_file() else "results/\n/disk\n")
    (gitrepo / "results").mkdir()
    (gitrepo / "results/index.json").write_text('{"a": 1}\n')
    (gitrepo / "results/ids.txt").write_text("S1\nS2\n")
    (gitrepo / "results/params.toml").write_text("alpha = 0.05\n")
    (tmp_path / "bigdisk").mkdir()
    (tmp_path / "bigdisk/prior.txt").write_text("prior\n")
    (gitrepo / "disk").symlink_to(tmp_path / "bigdisk")
    (gitrepo / "protocol.txt").write_text("v1\n")
    commit(gitrepo, "integrity")
    return gitrepo


def commit(repo, message):
    sh(repo, "git", "add", "-A")
    ledger = repo / "development/integrity.jsonl"
    if ledger.is_file():
        sh(repo, "git", "add", "-f", "development/integrity.jsonl")
    sh(repo, "git", "commit", "-qm", message, "--no-verify", "--allow-empty")


def push(repo, capsys):
    from steward import hooks as hk

    capsys.readouterr()
    sha = sh(repo, "git", "rev-parse", "HEAD")
    code = hk.run_pre_push(repo, "default", [], "skip", [f"refs/heads/main {sha} refs/heads/main {ZERO}"])
    return code, capsys.readouterr().err


def r35(cli, root):
    return one(cli.check(root)[1], "R-35")


def freeze(cli, repo, *args):
    code, out, err = cli("freeze", "s", *args)
    assert code == 0, err
    commit(repo, "freeze")
    return err


ALL = ("--files", "results/index.json", "disk/prior.txt", "protocol.txt",
       "--cohort", "results/ids.txt", "--params", "results/params.toml")


def test_a_push_with_ignored_and_linked_frozen_files_is_allowed(cli, frepo, capsys):
    freeze(cli, frepo, *ALL)
    assert r35(cli, frepo)["status"] == "PASS"
    code, err = push(frepo, capsys)
    assert code == 0, err


@pytest.mark.parametrize("path,text,what", [
    ("results/index.json", '{"a": 2}\n', "results/index.json"),
    ("disk/prior.txt", "other\n", "disk/prior.txt"),
    ("results/ids.txt", "S1\nS9\n", "results/ids.txt"),
    ("results/params.toml", "alpha = 0.1\n", "alpha"),
])
def test_a_changed_file_outside_the_commit_refuses_the_push_and_names_it(cli, frepo, capsys, path, text, what):
    freeze(cli, frepo, *ALL)
    (frepo / path).write_text(text)
    code, err = push(frepo, capsys)
    assert code == 1 and "changed since it was frozen" in err and what in err and "the pushing checkout" in err
    assert str(frepo) not in err


def test_a_linked_worktree_reads_the_main_worktree(cli, frepo, tmp_path):
    freeze(cli, frepo, *ALL)
    wt = tmp_path / "wt"
    sh(frepo, "git", "worktree", "add", "-q", str(wt), "-b", "task")
    r = r35(cli, wt)
    assert r["status"] == "PASS" and "the main worktree" in r["reason"], r
    assert {d["code"] for d in r["details"]} == {"R-35.read_elsewhere"} and str(frepo) not in str(r)
    (frepo / "results/index.json").write_text("{}\n")
    r = r35(cli, wt)
    assert r["status"] == "FAIL" and "protocol.drift" in codes(r)


def test_the_pushing_checkout_decides_even_when_the_main_worktree_matches(cli, frepo, tmp_path, capsys):
    freeze(cli, frepo, *ALL)
    wt = tmp_path / "wt"
    sh(frepo, "git", "worktree", "add", "-q", str(wt), "-b", "task")
    (wt / "results").mkdir()
    (wt / "results/index.json").write_text("changed here\n")
    code, err = push(wt, capsys)
    assert code == 1 and "results/index.json" in err and "the pushing checkout" in err


def test_a_committed_file_that_was_deleted_fails(cli, frepo, capsys):
    freeze(cli, frepo, *ALL)
    sh(frepo, "git", "rm", "-q", "protocol.txt")
    commit(frepo, "delete")
    (frepo / "protocol.txt").write_text("v1\n")  # back on disk, but not in the commit
    code, err = push(frepo, capsys)
    assert code == 1 and "protocol.txt" in err and "now deleted" in err and "changed since" not in err


def test_deleting_a_file_and_ignoring_it_afterwards_does_not_hide_it(cli, frepo, capsys):
    freeze(cli, frepo, *ALL)
    sh(frepo, "git", "rm", "-q", "--cached", "protocol.txt")
    with open(frepo / ".gitignore", "a") as f:
        f.write("protocol.txt\n")
    commit(frepo, "delete and ignore")
    code, err = push(frepo, capsys)
    assert code == 1 and "now deleted" in err


def test_a_forgotten_file_is_named_as_not_in_the_commit(cli, frepo, capsys):
    (frepo / "new.txt").write_text("n\n")
    code, _, err = cli("freeze", "s", "--files", "new.txt")
    assert code == 0 and "'new.txt' will not travel with commits (not added to git yet)" in err
    sh(frepo, "git", "add", "-f", "development/integrity.jsonl")
    sh(frepo, "git", "commit", "-qm", "freeze", "--no-verify")
    code, err = push(frepo, capsys)
    assert code == 1 and "not in the commit; add it or ignore it" in err and "changed since" not in err


def test_a_personal_ignore_file_does_not_count_as_ignored(cli, frepo, capsys, tmp_path, monkeypatch):
    home = tmp_path / "xdg"
    (home / "git").mkdir(parents=True)
    (home / "git/ignore").write_text("*.note\n")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home))
    (frepo / "p.note").write_text("n\n")
    assert cli("freeze", "s", "--files", "p.note")[0] == 0
    sh(frepo, "git", "add", "-f", "development/integrity.jsonl")
    sh(frepo, "git", "commit", "-qm", "freeze", "--no-verify")
    code, err = push(frepo, capsys)
    assert code == 1 and "not in the commit" in err


def test_a_file_found_nowhere_is_unknown_and_still_refuses(cli, frepo, capsys, tmp_path):
    freeze(cli, frepo, *ALL)
    (frepo / "results/index.json").unlink()
    code, err = push(frepo, capsys)
    assert code == 1 and "not found in any checkout" in err and "changed since" not in err
    wt = tmp_path / "wt"
    sh(frepo, "git", "worktree", "add", "-q", str(wt), "-b", "task")
    assert r35(cli, wt)["status"] == "UNKNOWN"
    r = r35(cli, frepo)  # the only checkout that could have it: still a FAIL, so a commit is still refused
    assert r["status"] == "FAIL" and "R-35.file_missing" in codes(r)


def test_a_committed_link_is_followed_only_when_it_is_the_same_link(cli, frepo, capsys, tmp_path):
    os.unlink(frepo / "disk")
    (frepo / "store").symlink_to(tmp_path / "bigdisk")
    commit(frepo, "a committed link")
    freeze(cli, frepo, "--files", "store/prior.txt")
    code, err = push(frepo, capsys)
    assert code == 0, err
    shutil.copytree(tmp_path / "bigdisk", tmp_path / "copy")
    os.unlink(frepo / "store")
    (frepo / "store").symlink_to(tmp_path / "copy")
    code, err = push(frepo, capsys)
    assert code == 1 and "store is not the same link" in err


def test_a_shallow_clone_never_claims_a_file_was_not_committed(cli, frepo, tmp_path):
    freeze(cli, frepo, *ALL)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{frepo}", str(clone)], check=True)
    r = r35(cli, clone)
    assert r["status"] == "UNKNOWN" and "shallow" in str(r["details"])


def test_freeze_warns_about_files_that_do_not_travel(cli, frepo):
    _, _, err = cli("freeze", "s", *ALL)
    assert "'results/index.json' will not travel with commits (ignored by git)" in err
    assert "'disk/prior.txt' will not travel with commits (under a symbolic link)" in err
    assert "protocol.txt" not in err


def test_a_declared_frozen_set_behaves_the_same(cli, frepo, capsys):
    with open(frepo / "steward.toml", "a") as f:
        f.write('\n[[frozen]]\nname = "kit"\nfiles = ["results/**"]\n')
    code, _, err = cli("frozen", "record", "kit")
    assert code == 0 and "will not travel with commits" in err
    sh(frepo, "git", "add", "-A")
    sh(frepo, "git", "add", "-f", "development/frozen/kit.json")
    commit(frepo, "record")
    code, err = push(frepo, capsys)
    assert code == 0, err
    (frepo / "results/index.json").write_text("{}\n")
    code, err = push(frepo, capsys)
    assert code == 1 and "R-63" in err and "results/index.json" in err
    (frepo / "results/index.json").unlink()
    code, err = push(frepo, capsys)
    assert code == 1 and "cannot be checked here" in err


# ---------------------------------------------------------------- independent review of sprint 1 (2026-12-21)
def _forgotten(cli, repo, name="new.txt"):
    (repo / name).write_text("n\n")
    assert cli("freeze", "s", "--files", name)[0] == 0
    sh(repo, "git", "add", "-f", "development/integrity.jsonl")
    sh(repo, "git", "commit", "-qm", "freeze", "--no-verify")


def test_a_private_exclude_file_does_not_count_as_ignored(cli, frepo, capsys):
    _forgotten(cli, frepo)
    (frepo / ".git/info/exclude").write_text("new.txt\n")
    code, err = push(frepo, capsys)
    assert code == 1 and "not in the commit" in err


def test_a_link_in_another_checkout_does_not_hide_a_forgotten_file(cli, frepo, capsys, tmp_path):
    wt = tmp_path / "wt"
    sh(frepo, "git", "worktree", "add", "-q", str(wt), "-b", "task")
    cwd = os.getcwd()
    os.chdir(wt)
    try:
        _forgotten(cli, wt)
    finally:
        os.chdir(cwd)
    (frepo / "new.txt").symlink_to(tmp_path / "bigdisk/prior.txt")
    code, err = push(wt, capsys)
    assert code == 1 and "not in the commit" in err


def test_a_file_untracked_before_the_freeze_is_not_a_deletion(cli, frepo, capsys):
    sh(frepo, "git", "add", "-f", "results/index.json")
    commit(frepo, "once committed")
    sh(frepo, "git", "rm", "-q", "--cached", "results/index.json")
    commit(frepo, "no longer")
    freeze(cli, frepo, "--files", "results/index.json")
    code, err = push(frepo, capsys)
    assert code == 0, err


def test_a_file_in_a_submodule_is_read_at_its_pinned_commit(cli, frepo, capsys, tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    sh(lib, "git", "init", "-q", "-b", "main")
    for k, v in (("user.name", "T"), ("user.email", "t@example.org")):
        sh(lib, "git", "config", k, v)
    (lib / "a.txt").write_text("a\n")
    sh(lib, "git", "add", "-A")
    sh(lib, "git", "commit", "-qm", "a")
    sh(frepo, "git", "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(lib), "lib")
    commit(frepo, "submodule")
    freeze(cli, frepo, "--files", "lib/a.txt", "results/index.json")
    code, err = push(frepo, capsys)
    assert code == 0, err
    for k, v in (("user.name", "T"), ("user.email", "t@example.org")):
        sh(frepo / "lib", "git", "config", k, v)
    sh(frepo / "lib", "git", "commit", "-q", "--allow-empty", "-m", "moved on")
    code, err = push(frepo, capsys)
    assert code == 1 and "lib is not the same link or submodule" in err
