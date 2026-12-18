"""1.3 C11: an outgoing exchange item is checked against the recipient's public term lists before it
is committed (development/design/PLAN_v1.3.0_sprints_r4.md §1)."""

import os
import shutil
import subprocess

import pytest

from conftest import codes, one

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="needs git")

TERM = "Shinytool"


def sh(cwd, *a):
    return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _repo(cli, path, code, extra=""):
    path.mkdir()
    sh(path, "git", "init", "-q", "-b", "main")
    sh(path, "git", "config", "user.name", "T")
    sh(path, "git", "config", "user.email", "t@example.org")
    cli("init", "--repo", path)
    with open(path / "steward.toml", "a") as f:
        f.write(f'\n[exchange]\ncode = "{code}"\n{extra}')
    cwd = os.getcwd()
    os.chdir(path)
    try:
        cli("exchange", "init")
    finally:
        os.chdir(cwd)
    sh(path, "git", "add", "-A")
    sh(path, "git", "commit", "-qm", "init")
    return path


def _public_list(path, term):
    with open(path / "steward.toml", "a") as f:
        f.write('\n[[terms]]\nname = "products"\nfile = "development/products.txt"\npublic = true\n')
    (path / "development/products.txt").write_text(f"# product names\n{term}\n")
    sh(path, "git", "add", "-A")
    sh(path, "git", "commit", "-qm", "public list")


@pytest.fixture
def world(cli, tmp_path, monkeypatch):
    """CCC refuses TERM through a public list; DDD has no such list; STW (the sender) declares both as peers."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    ccc = _repo(cli, tmp_path / "ccc", "CCC", 'peers = { STW = "../me" }\n')
    _public_list(ccc, TERM)
    ddd = _repo(cli, tmp_path / "ddd", "DDD")
    me = _repo(cli, tmp_path / "me", "STW", 'peers = { CCC = "../ccc", DDD = "../ddd" }\n')
    monkeypatch.chdir(me)
    return me, ccc, ddd


def _file(cli, me, to, line, title="A generic need"):
    code, out, err = cli("exchange", "new", "request", "--to", to, "--title", title)
    assert code == 0, err
    rel = out.split(":", 1)[0]
    p = next((me / "exchange/outbox").glob(f"{rel}.md"))
    p.write_text(p.read_text() + f"\n{line}\n")
    return p, err


def _staged(me):
    from steward.exchange_terms import staged

    sh(me, "git", "add", "-A")
    return staged(me)


def test_recipient_public_term_refused_at_commit_naming_line_and_list_not_term(cli, world):
    me, _, _ = world
    p, err = _file(cli, me, "CCC", f"Consumer record: the {TERM} repository.", title=f"Works with {TERM}")
    assert "products:2" in err and TERM not in err  # `exchange new` warns at once (here: the title)
    refusal, notices = _staged(me)
    assert refusal and "commit blocked" in refusal and notices == []
    lineno = p.read_text().splitlines().index(f"Consumer record: the {TERM} repository.") + 1
    assert f"exchange/outbox/{p.name}:{lineno}" in refusal and refusal.count("products:2") == 2 and "CCC's public term list products:2" in refusal
    assert TERM not in refusal
    _, rep = cli.check(me, "governance")
    res = one(rep, "R-53")
    assert res["status"] == "FAIL" and "R-53.recipient_term" in codes(res), res
    assert TERM not in str(res)


def test_recipient_pre_commit_hook_blocks(cli, world):
    from steward.hooks import run_pre_commit

    me, _, _ = world
    _file(cli, me, "CCC", f"Seen with {TERM}.")
    sh(me, "git", "add", "-A")
    assert run_pre_commit(me, "governance") == 1


def test_recipient_without_the_list_passes_and_an_undeclared_peer_is_unknown(cli, world):
    me, _, _ = world
    _file(cli, me, "DDD", f"Seen with {TERM}.")
    refusal, notices = _staged(me)
    assert refusal is None and notices == []
    _, rep = cli.check(me, "governance")
    assert "R-53.recipient_term" not in codes(one(rep, "R-53"))
    sh(me, "git", "commit", "-qm", "to DDD")
    _, err = _file(cli, me, "EEE", f"Seen with {TERM}.")
    assert "recipient terms not checked" in err and "declare EEE under [exchange] peers" in err
    refusal, notices = _staged(me)
    assert refusal is None and len(notices) == 1 and "EEE" in notices[0]
    _, rep = cli.check(me, "governance")
    res = one(rep, "R-53")
    assert "R-53.recipient_terms_unknown" in codes(res), res  # advisory: R-53's 1.x verdict is kept


def test_recipient_reworded_item_passes_and_the_recipient_receives_it_without_allow_terms(cli, world, monkeypatch):
    me, ccc, _ = world
    p, _ = _file(cli, me, "CCC", "Consumer record: project STW, file exchange/outbox.")
    refusal, _ = _staged(me)
    assert refusal is None
    _, rep = cli.check(me, "governance")
    assert "R-53.recipient_term" not in codes(one(rep, "R-53"))
    sh(me, "git", "commit", "-qm", "item")
    monkeypatch.chdir(ccc)
    code, out, err = cli("exchange", "pull", "STW")
    assert code == 0, err
    assert (ccc / "exchange/inbox" / p.name).is_file()


def test_recipient_check_ignores_committed_items(cli, world):
    """Only what a commit would still send is checked: an item already committed is the recipient's to judge."""
    me, _, _ = world
    _file(cli, me, "CCC", f"Seen with {TERM}.")
    sh(me, "git", "add", "-A")
    sh(me, "git", "commit", "-qm", "--no-verify item")
    _, rep = cli.check(me, "governance")
    assert "R-53.recipient_term" not in codes(one(rep, "R-53"))
