"""1.6.0 parts B, C and D: the signed preview, the release plan, exchange corrections, private delivered items, the
project list, and the short list of skipped files."""

import json
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from steward import authorize, cleanup
from steward.models import load_config
from steward.report import skipped_lines
from test_authorize import repo, sh  # noqa: F401
from test_v0120_features import _item, gsh, xproj  # noqa: F401
from test_v130_review_h3 import owner_dir  # noqa: F401


# ---- B1
@pytest.fixture
def pub(repo, tmp_path, owner_dir):
    bare = tmp_path / "public.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    (repo / "README.md").write_text("# Tool\n")
    with open(repo / "steward.toml", "a") as f:
        f.write(f'\n[publish]\nmode = "mirror"\nremote = "{bare}"\nauthor = "A <a@example.org>"\n')
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "commit", "-qm", "publish")
    from steward.cli import main

    assert main(["authorize", "pin"]) == 0
    owner_dir.mkdir()
    shutil.copy(tmp_path / "config-home" / "trust.toml", owner_dir / "trust.toml")
    return bare


def heads(bare):
    return subprocess.run(["git", "for-each-ref", "--format=%(refname)"], cwd=bare, capture_output=True, text=True).stdout.split()


def clearance(cli, repo, *preview_args, action=None):
    code, out, err = cli("release", "preview", "HEAD", "--push", *preview_args)
    assert code != 0 and "release authorization refused" in err
    command = shlex.split(err.strip().splitlines()[-1])
    assert command[3] == "release.preview"
    if action:
        command[3] = action
    code, out, err = cli(*command[1:])
    assert code == 0, err
    nonce = re.search(r"^nonce: (\w+)$", out, re.M).group(1)
    sh(repo, "git", "tag", "-s", f"steward/auth/{nonce}", "-F", f".steward/pending/{nonce}.txt")
    return f"steward/auth/{nonce}"


def test_a_signed_preview_is_pushed_once_without_a_terminal(cli, repo, pub):
    tag = clearance(cli, repo)
    code, out, err = cli("release", "preview", "HEAD", "--push", "--authorization", tag)
    assert code == 0 and "pushed preview" in out, err
    assert heads(pub) == ["refs/heads/ci-preview"]
    code, _, err = cli("release", "preview", "HEAD", "--push", "--authorization", tag)
    assert code != 0 and "already used" in err
    assert '"completed"' in (repo / "development/authorizations.jsonl").read_text()


def test_a_preview_clearance_fits_one_commit_tree_and_branch(cli, repo, pub):
    tag = clearance(cli, repo)
    for change in (("--branch", "other"),):
        code, _, err = cli("release", "preview", "HEAD", "--push", *change, "--authorization", tag)
        assert code != 0 and "object" in err
    (repo / "approve.txt").write_text("changed\n")
    sh(repo, "git", "commit", "-qam", "later")
    code, _, err = cli("release", "preview", "HEAD", "--push", "--authorization", tag)
    assert code != 0 and "object" in err and heads(pub) == []
    assert cli("release", "preview", "HEAD~1", "--push", "--authorization", tag)[0] == 0  # refused ones did not use it up


def test_preview_and_publish_clearances_are_not_interchangeable(cli, repo, pub):
    wrong = clearance(cli, repo, action="release.publish")
    code, _, err = cli("release", "preview", "HEAD", "--push", "--authorization", wrong)
    assert code != 0 and "authorizes release.publish, not release.preview" in err
    sh(repo, "git", "tag", "-a", "v1.0.0", "-m", "v1.0.0")
    code, _, err = cli("release", "publish", "v1.0.0", "--push", "--authorization", clearance(cli, repo))
    assert code != 0 and "authorizes release.preview, not release.publish" in err
    assert heads(pub) == []


def test_what_was_confirmed_is_what_is_sent(repo, pub):
    from steward import publish

    with pytest.raises(publish.RefusedBeforeEffect, match="changed after"):
        publish.preview(repo, load_config(repo), "HEAD", push=True, confirm_branch="ci-preview", expect_digest="sha256:0")
    assert heads(pub) == []


def private_history(repo):
    return sh(repo, "git", "rev-parse", "HEAD").strip()


@pytest.mark.parametrize("name", ["GIT_DIR", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE"])
def test_a_repository_variable_never_changes_what_a_preview_sends(cli, repo, pub, monkeypatch, name):
    """1.6.0 review: with GIT_DIR set, as a git hook does, the push sent the private history."""
    from steward import publish

    private, digest = private_history(repo), publish.preview(repo, load_config(repo), "HEAD")["tree_digest"]
    monkeypatch.setenv(name, "x" if name == "GIT_NAMESPACE" else str(repo / ".git" / ("objects" if "OBJECT" in name else "")))
    publish.preview(repo, load_config(repo), "HEAD", push=True, confirm_branch="ci-preview", expect_digest=digest)
    monkeypatch.delenv(name)
    assert heads(pub) == ["refs/heads/ci-preview"]
    assert sh(pub, "git", "rev-list", "--count", "ci-preview").strip() == "1"
    assert subprocess.run(["git", "cat-file", "-e", private], cwd=pub, capture_output=True).returncode != 0


@pytest.mark.parametrize("rewrite", ["insteadOf", "pushurl"])
def test_a_preview_goes_only_to_the_signed_remote(cli, repo, pub, tmp_path, monkeypatch, rewrite):
    other = tmp_path / "other.git"
    subprocess.run(["git", "init", "-q", "--bare", str(other)], check=True)
    tag = clearance(cli, repo)
    key = f"url.{other}.insteadOf" if rewrite == "insteadOf" else "remote.origin.pushurl"
    for k, v in {"COUNT": "1", "KEY_0": key, "VALUE_0": load_config(repo).publish.remote if rewrite == "insteadOf" else str(other)}.items():
        monkeypatch.setenv(f"GIT_CONFIG_{k}", v)
    code, _, err = cli("release", "preview", "HEAD", "--push", "--authorization", tag)
    assert code != 0 and "effective push destination" in err
    assert heads(pub) == [] and heads(other) == []
    for k in ("COUNT", "KEY_0", "VALUE_0"):
        monkeypatch.delenv(f"GIT_CONFIG_{k}")
    assert cli("release", "preview", "HEAD", "--push", "--authorization", tag)[0] == 0  # the refusal did not use it up


@pytest.mark.parametrize("key", ["vcs", "receivepack", "mirror"])
def test_no_other_setting_of_origin_reaches_a_push(cli, repo, pub, monkeypatch, key):
    """Second reading: get-url does not show these, and they redirect the push. A publish refuses them before it uses its clearance."""
    tag = clearance(cli, repo)
    sh(repo, "git", "tag", "-a", "v1.0.0", "-m", "v1.0.0")
    _, _, err = cli("release", "publish", "v1.0.0", "--push")
    out = cli(*shlex.split(err.strip().splitlines()[-1])[1:])[1]
    nonce = re.search(r"^nonce: (\w+)$", out, re.M).group(1)
    sh(repo, "git", "tag", "-s", f"steward/auth/{nonce}", "-F", f".steward/pending/{nonce}.txt")
    runs = (("release", "preview", "HEAD", "--push", "--authorization", tag),
            ("release", "publish", "v1.0.0", "--push", "--authorization", f"steward/auth/{nonce}"))
    settings = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"remote.origin.{key}", "GIT_CONFIG_VALUE_0": "true"}
    for k, v in settings.items():
        monkeypatch.setenv(k, v)
    for run in runs:
        code, _, err = cli(*run)
        assert code != 0 and f"remote.origin.{key}" in err
    assert heads(pub) == []
    for k in settings:
        monkeypatch.delenv(k)
    assert [cli(*run)[0] for run in runs] == [0, 0]  # neither refusal used its clearance


@pytest.mark.parametrize("key, value, stops", [
    ("http.curloptResolve", "example.org:443:127.0.0.1", True), ("http.https://example.org/.curloptResolve", "example.org:443:127.0.0.1", True),
    ("http.sslVerify", "false", True), ("http.https://example.org.sslVerify", "0", True), ("http.sslVerify", "true", False)])
def test_an_https_push_needs_the_real_host(repo, pub, monkeypatch, key, value, stops):
    """Third reading: the address stays the same and another computer answers. Nothing is contacted here."""
    from contextlib import nullcontext

    from steward import publish

    for k, v in {"COUNT": "1", "KEY_0": key, "VALUE_0": value}.items():
        monkeypatch.setenv(f"GIT_CONFIG_{k}", v)
    web = load_config(repo).publish.model_copy(update={"remote": "https://example.org/x.git"})
    with pytest.raises(publish.PublishError, match="not certain") if stops else nullcontext():
        publish.check_destination(repo, web)
    publish.check_destination(repo, load_config(repo).publish)  # a local remote uses none of it
    monkeypatch.setenv("GIT_SSL_NO_VERIFY", "1")
    with pytest.raises(publish.PublishError, match="not certain"):
        publish.check_destination(repo, web)


def test_a_tracked_file_that_gitignore_names_is_sent_too(cli, repo, pub):
    (repo / ".gitignore").write_text((repo / ".gitignore").read_text() + "\nkept.log\n" if (repo / ".gitignore").is_file() else "kept.log\n")
    (repo / "kept.log").write_text("kept\n")
    sh(repo, "git", "add", "-f", ".gitignore", "kept.log")
    sh(repo, "git", "commit", "-qm", "kept")
    assert cli("release", "preview", "HEAD", "--push", "--authorization", clearance(cli, repo))[0] == 0
    assert "kept.log" in sh(pub, "git", "ls-tree", "-r", "--name-only", "ci-preview")


@pytest.mark.parametrize("branch", ["gh-pages", "main", "stable"])
def test_a_preview_never_replaces_a_website_or_release_branch(cli, repo, pub, branch):
    code, _, err = cli("release", "preview", "HEAD", "--push", "--branch", branch)
    assert code != 0 and "website branch" in err and heads(pub) == []


# ---- B3
def test_the_release_plan_follows_the_release_and_writes_nothing(cli, repo, pub):
    def rows():
        return cli("release", "plan", "v1.0.0")[1]
    assert "1. Tag the release: to do" in rows()
    sh(repo, "git", "tag", "-a", "v1.0.0", "-m", "v1.0.0")
    before = sh(repo, "git", "status", "--porcelain")
    assert "Tag the release: done" in rows() and "Push to the public repository: to do" in rows()
    assert sh(repo, "git", "status", "--porcelain") == before
    _, _, err = cli("release", "publish", "v1.0.0", "--push")
    out = cli(*shlex.split(err.strip().splitlines()[-1])[1:])[1]
    nonce = re.search(r"^nonce: (\w+)$", out, re.M).group(1)
    assert f"Release clearance: waits for a signature\n     steward authorize sign {nonce}" in rows()
    sh(repo, "git", "tag", "-s", f"steward/auth/{nonce}", "-F", f".steward/pending/{nonce}.txt")
    assert f"--authorization steward/auth/{nonce}" in rows()
    assert cli("release", "publish", "v1.0.0", "--push", "--authorization", f"steward/auth/{nonce}")[0] == 0
    assert "Push to the public repository: done" in rows() and "not visible from here" in rows()


def test_the_plan_never_calls_a_failed_push_done_and_survives_a_damaged_ledger(cli, repo, pub):
    sh(repo, "git", "tag", "-a", "v1.0.0", "-m", "v1.0.0")
    tag = clearance(cli, repo)
    pub.rename(pub.with_name("away.git"))
    assert cli("release", "preview", "HEAD", "--push", "--authorization", tag)[0] != 0
    out = cli("release", "plan", "v1.0.0")[1]
    assert "CI preview (optional): to do" in out and "did not complete (unknown)" in out
    ledger = repo / load_config(repo).policy.ledger
    ledger.write_text("damaged\n" + ledger.read_text())
    code, out, _ = cli("release", "plan", "v1.0.0")
    assert code == 0 and "ledger cannot be read" in out


# ---- C1
def received(cli, x, iid="BBB-REQ-001", states=()):
    assert cli("exchange", "receive", _item(x, iid))[0] == 0
    for s in states:
        assert cli("exchange", "respond", iid, s, "--note", "because")[0] == 0


def test_a_sent_response_of_a_finished_item_is_corrected_by_a_new_one(cli, xproj):
    received(cli, xproj, states=("merged",))
    sent = (xproj / "exchange/responses/AAA-RSP-001.md").read_bytes()
    assert cli("exchange", "respond", "BBB-REQ-001", "--note-only", "--note", "x")[0] != 0  # as before
    code, out, err = cli("exchange", "respond", "BBB-REQ-001", "--correct", "AAA-RSP-001", "--note", "The version was 2.")
    assert code == 0 and "AAA-RSP-002" in out, err
    new = (xproj / "exchange/responses/AAA-RSP-002.md").read_text()
    assert 'relates = ["AAA-RSP-001"]' in new and "correction of AAA-RSP-001: The version was 2." in new
    assert (xproj / "exchange/responses/AAA-RSP-001.md").read_bytes() == sent
    log = [json.loads(l) for l in (xproj / "exchange/log.jsonl").read_text().splitlines()]
    assert log[-1]["kind"] == "note" and log[-1]["corrects"] == "AAA-RSP-001"
    status = cli("exchange", "status")[1]
    assert "Correction of AAA-RSP-001" in status
    from steward.exchange import current, states

    assert current(states(xproj)["BBB-REQ-001"]) == "merged"
    assert cli("check", "--rule", "R-53")[0] == 0


def test_a_correction_must_name_an_own_response_to_that_item(cli, xproj):
    received(cli, xproj, states=("merged",))
    received(cli, xproj, "BBB-REQ-002", states=("merged",))
    for args in (("--correct", "AAA-RSP-002"), ("--correct", "AAA-RSP-009"), ("--correct", "../x"),
                 ("merged", "--correct", "AAA-RSP-001"), ("--correct", "AAA-RSP-001", "--note-only")):
        assert cli("exchange", "respond", "BBB-REQ-001", *args, "--note", "x")[0] == 64, args
    assert not (xproj / "exchange/responses/AAA-RSP-003.md").exists()


def test_verified_names_the_step_that_is_left(cli, xproj):
    cli("exchange", "receive", _item(xproj, "BBB-REQ-001"))
    out = cli("exchange", "respond", "BBB-REQ-001", "verified", "--note", "seen")[1]
    assert "Still open" in out and "accepted|declined|deferred|merged" in out
    assert "Still open" not in cli("exchange", "respond", "BBB-REQ-001", "accepted", "--note", "ok")[1]


# ---- C2
def release(x, delivered):
    s = (x / "steward.toml").read_text().replace('code = "AAA"\n', 'code = "AAA"\nconsumers = ["BBB"]\n')
    (x / "steward.toml").write_text(s)
    (x / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0\n- A fix a user asked for.\n\n### Upgrade notes\nnone\n")
    (x / "development").mkdir(exist_ok=True)
    (x / "development/exchange-delivered.toml").write_text(delivered)
    gsh(x, "git", "add", "-A")
    gsh(x, "git", "commit", "-qm", "r")
    gsh(x, "git", "tag", "-a", "v1.0.0", "-m", "v1.0.0")


def test_items_the_changelog_may_not_name_are_shipped_from_the_private_list(cli, xproj):
    received(cli, xproj, states=("verified", "accepted"))
    release(xproj, '[delivered]\n"1.0.0" = ["BBB-REQ-001"]\n')
    code, out, err = cli("exchange", "announce", "v1.0.0")
    assert code == 0 and "BBB-REQ-001: shipped" in out, err
    code, out, _ = cli("check", "--rule", "R-53")
    assert code == 0, out


@pytest.mark.parametrize("text,why", [
    ('[delivered]\n"1.0.0" = ["BBB-REQ-001"]\n', "not accepted"), ('[delivered]\n"1.0.0" = ["BBB-REQ-404"]\n', "not in inbox"),
    ('[delivered]\n"1.0" = ["BBB-REQ-001"]\n', "is not a version"), ('"1.0.0" = ["BBB-REQ-001"]\n', "one [delivered] table"),
    ("not toml [", "cannot be read"), ('[delivered]\n"1.0.0" = "BBB-REQ-001"\n', "must be a list")])
def test_a_wrong_private_list_stops_the_announcement(cli, xproj, text, why):
    received(cli, xproj, states=("verified",))
    release(xproj, text)
    code, _, err = cli("exchange", "announce", "v1.0.0")
    assert code != 0 and why in err and not list((xproj / "exchange/oneway").glob("*REL*"))


# ---- C3
def test_an_item_its_sender_closed_asks_for_nothing(cli, xproj):
    import datetime as dt

    from steward import exchange as xc

    for n in ("001", "002"):
        item = xc.render({"schema": "steward.exchange/1", "id": f"AAA-REQ-{n}", "kind": "request", "from": "AAA", "to": "BBB",
                          "title": "x", "filed": dt.date(2026, 1, 1)}, "## Need\nx\n").encode()
        xc.file_outbox(xproj, load_config(xproj).steward.repo_id, xc.Item.model_validate(xc.parse(item.decode())[0]), item)
    assert cli("exchange", "state", "AAA-REQ-001", "closed", "--note", "replaced")[0] == 0
    r53 = cli("check", "--rule", "R-53")[1]
    assert "AAA-REQ-002 to BBB has no delivery receipt" in r53 and "AAA-REQ-001 to BBB" not in r53
    assert "AAA-REQ-001 to BBB" not in cli("exchange", "status")[1]


# ---- D1, D4
def test_many_skipped_files_become_one_line_for_each_reason():
    few = [{"path": "a/b.bin", "reason": "binary"}]
    assert skipped_lines(few) == ["Not evaluated: a/b.bin (binary)"]
    many = [{"path": f"node_modules/x/{i}.bin", "reason": "binary"} for i in range(300)] + [{"path": "c.txt", "reason": "not UTF-8"}]
    got = skipped_lines(many)
    assert len(got) == 3 and got[0] == "Not evaluated: 300 file(s) (binary): node_modules/x 300"


def test_only_projects_that_are_certainly_gone_are_forgotten(cli, xproj, tmp_path, monkeypatch):
    monkeypatch.setenv("STEWARD_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.delenv("STEWARD_NO_REGISTRY", raising=False)
    here, gone = tmp_path / "here", tmp_path / "gone"
    here.mkdir()
    away = "/Volumes/no-such-disk-here/project"
    cleanup.registry_file().parent.mkdir(parents=True, exist_ok=True)
    cleanup.registry_file().write_text(f'projects = [\n  "{here}",\n  "{gone}",\n  "{away}",\n]\n')
    out = cli("storage", "projects")[1]
    assert "3 project(s) known, 1 no longer there, 1 not reachable now" in out and away in out
    assert cli("storage", "projects", "--forget-missing")[0] == 64  # no person at a terminal
    monkeypatch.setattr("sys.stdin", type("T", (), {"isatty": lambda s: True})())
    monkeypatch.setattr("builtins.input", lambda q: "n")
    assert "kept" in cli("storage", "projects", "--forget-missing")[1] and len(cleanup.registered()) == 3
    monkeypatch.setattr("builtins.input", lambda q: "y")
    assert "forgot 1" in cli("storage", "projects", "--forget-missing")[1]
    assert {str(p) for p in cleanup.registered()} == {str(here), away}


def test_the_project_list_is_never_replaced_when_it_cannot_be_read(cli, xproj, tmp_path, monkeypatch):
    monkeypatch.setenv("STEWARD_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.delenv("STEWARD_NO_REGISTRY", raising=False)
    f = cleanup.registry_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text('projects = [ "/a", broken')
    cleanup.register(xproj, load_config(xproj))
    assert f.read_text() == 'projects = [ "/a", broken' and cleanup.forget({"/a"}) is None
    f.unlink()
    odd = tmp_path / "caf\u00e9 \U0001f9ec \x7f"
    odd.mkdir()
    cleanup.register(odd, None)
    cleanup.register(xproj, load_config(xproj))
    assert {odd.resolve(), xproj.resolve()} == set(cleanup.registered())


def test_an_empty_place_for_a_disk_and_a_broken_link_are_not_gone(tmp_path):
    (tmp_path / "data").mkdir()
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "nowhere")
    gone, away = cleanup.missing_projects([tmp_path / "data/project", link, tmp_path / "old", Path("/no-such-top/project")])
    assert gone == [tmp_path / "old"] and len(away) == 3
