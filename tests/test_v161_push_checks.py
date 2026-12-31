"""After the independent review of 1.6.0 (2026-12-23): the checks before a clearance see what the push sees, only the settings
that git applies to the public remote stop a push, and the destination is checked once more right before it."""

import os
import re
import shlex
import subprocess

import pytest

from steward import authorize, publish
from steward.models import load_config
from test_authorize import repo, sh  # noqa: F401
from test_v0120_features import gsh, xproj  # noqa: F401
from test_v0203 import fake_gh  # noqa: F401
from test_v130_review_h3 import _local_transport, _outcomes, _signed_release, owner_dir  # noqa: F401
from test_v160_release_exchange import clearance, heads, pub  # noqa: F401

STAGE = ".steward/publish"


@pytest.fixture
def user_config(tmp_path, monkeypatch):
    """A git configuration of the user's own; `None` takes it away again."""
    path = tmp_path / "user.gitconfig"

    def write(text):
        path.write_text(text or "")
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(path) if text else os.devnull)

    return write


def redirect(tmp_path, condition, remote):
    """A configuration that sends the remote elsewhere, but only where `condition` holds."""
    other = tmp_path / "elsewhere.git"
    if not other.exists():
        subprocess.run(["git", "init", "-q", "--bare", str(other)], check=True)
    included = tmp_path / "included.gitconfig"
    included.write_text(f'[url "{other}"]\n\tinsteadOf = "{remote}"\n')
    return other, f'[includeIf "{condition}"]\n\tpath = {included}\n'


def unused(cfg, root, nonce):
    return nonce not in authorize.owner_consumed_nonces(cfg.steward.repo_id) and nonce not in authorize.consumed_nonces(root, cfg)


@pytest.mark.parametrize("operation", ["publish", "go-public"])
@pytest.mark.parametrize("condition", ["gitdir", "onbranch"])
def test_a_setting_for_one_folder_or_branch_is_seen_before_the_clearance_is_used(
        cli, xproj, tmp_path, fake_gh, monkeypatch, user_config, operation, condition):
    cfg, bare, nonce, run = _signed_release(cli, xproj, tmp_path, monkeypatch, operation)
    remote = load_config(xproj).publish.remote
    before = gsh(xproj, "git", "remote", "-v")
    other, text = redirect(tmp_path, f"gitdir:{xproj.resolve()}/{STAGE}/" if condition == "gitdir" else "onbranch:main", remote)
    user_config(text)
    code, _, err = run()
    assert code == 65 and "effective push destination" in err, err
    assert unused(cfg, xproj, nonce) and _outcomes(xproj) == []
    assert heads(other) == [] and not gsh(bare, "git", "tag", "--list")
    if operation == "go-public":  # nothing was renamed, created or pointed elsewhere on the way
        assert not re.search(r"repo (rename|create|edit)", fake_gh.read_text() if fake_gh.exists() else "")
        assert gsh(xproj, "git", "remote", "-v") == before
    user_config(None)
    code, _, err = run()
    assert code == 0, err
    assert "v1.0.0" in gsh(bare, "git", "tag", "--list") and _outcomes(xproj) == ["completed"]


def test_a_setting_for_the_preview_branch_is_seen_before_the_clearance_is_used(cli, repo, pub, tmp_path, user_config):
    tag = clearance(cli, repo)
    other, text = redirect(tmp_path, "onbranch:ci-preview", load_config(repo).publish.remote)
    user_config(text)
    code, _, err = cli("release", "preview", "HEAD", "--push", "--authorization", tag)
    assert code != 0 and "effective push destination" in err
    assert heads(pub) == [] and heads(other) == []
    user_config(None)
    assert cli("release", "preview", "HEAD", "--push", "--authorization", tag)[0] == 0


@pytest.mark.parametrize("operation", ["publish", "go-public"])
@pytest.mark.parametrize("change, says", [(("remote.origin.url", "/old/place.git"), "origin is not"),
                                          (("user.name", "Someone"), "steward did not write"), (None, "not a staging clone")])
def test_an_unusable_staging_clone_is_seen_before_the_clearance_is_used(
        cli, xproj, tmp_path, fake_gh, monkeypatch, operation, change, says):
    cfg, bare, nonce, run = _signed_release(cli, xproj, tmp_path, monkeypatch, operation)
    stage = xproj / STAGE
    stage.mkdir(parents=True)
    if change:
        subprocess.run(["git", "init", "-q", "-b", "main", str(stage)], check=True)
        gsh(stage, "git", "remote", "add", "origin", load_config(xproj).publish.remote)
        gsh(stage, "git", "-c", "user.name=A", "-c", "user.email=a@example.org", "commit", "-q", "--allow-empty", "-m", "an earlier release")
        gsh(stage, "git", "config", *change)
    code, _, err = run()
    assert code == 65 and says in err, err
    assert unused(cfg, xproj, nonce) and stage.is_dir()  # what steward did not make in this check stays
    assert not re.search(r"repo (rename|create|edit)", fake_gh.read_text() if fake_gh.exists() else "")


def test_the_destination_is_checked_on_the_branch_that_is_pushed(xproj, tmp_path, fake_gh, monkeypatch, cli, user_config):
    """Staging can change the branch after the first look; a setting for that branch must not redirect the push."""
    _, bare, _, _ = _signed_release(cli, xproj, tmp_path, monkeypatch, "publish")
    cfg = load_config(xproj)
    publish.publish(xproj, cfg, "v1.0.0", push=True, confirm=lambda *a: None)
    gsh(xproj / STAGE, "git", "checkout", "-q", "-b", "side")
    for name, more in (("README.md", "\nmore\n"), ("CHANGELOG.md", "\n## 1.1.0\n- more\n")):
        (xproj / name).write_text((xproj / name).read_text() + more)
    gsh(xproj, "git", "add", "-A")
    gsh(xproj, "git", "commit", "-qm", "more")
    gsh(xproj, "git", "tag", "-a", "v1.1.0", "-m", "v1.1.0")
    other, text = redirect(tmp_path, "onbranch:main", cfg.publish.remote)
    user_config(text)
    with pytest.raises(publish.PublishError, match="effective push destination"):
        publish.publish(xproj, cfg, "v1.1.0", push=True, confirm=lambda *a: None)
    assert heads(other) == [] and "v1.1.0" not in gsh(bare, "git", "tag", "--list")


def stops(repo, remote):
    web = load_config(repo).publish.model_copy(update={"remote": remote})
    try:
        publish.check_destination(repo, web)
    except publish.PublishError as e:
        return str(e)
    return ""


def test_the_check_keeps_every_staging_clone_and_one_without_commits_follows_the_settings(repo, pub):
    cfg = load_config(repo).publish
    publish.check_destination(repo, cfg)
    assert (repo / STAGE / ".git").is_dir()  # never removed: another run may be using it
    with pytest.raises(publish.PublishError, match="with a space"):
        publish.check_destination(repo, cfg.model_copy(update={"remote": f"{pub} "}))
    publish.check_destination(repo, cfg.model_copy(update={"remote": "https://example.org/y.git", "branch": "rel"}))
    assert gsh(repo / STAGE, "git", "remote", "get-url", "origin").strip() == "https://example.org/y.git"
    assert gsh(repo / STAGE, "git", "symbolic-ref", "--short", "HEAD").strip() == "rel"
    sh(repo, "git", "tag", "-a", "v1.0.0", "-m", "v1.0.0")
    publish.publish(repo, load_config(repo), "v1.0.0", push=True, confirm=lambda *a: None)
    made = gsh(repo / STAGE, "git", "for-each-ref")
    publish.check_destination(repo, cfg)
    assert made and gsh(repo / STAGE, "git", "for-each-ref") == made
    with pytest.raises(publish.PublishError, match="checkout -B rel"):  # the wrong branch would be checked
        publish.check_destination(repo, cfg.model_copy(update={"branch": "rel"}))
    gsh(repo / STAGE, "git", "checkout", "-q", "-B", "rel")
    publish.check_destination(repo, cfg.model_copy(update={"branch": "rel"}))


def test_a_push_of_the_missing_tag_alone_checks_the_destination_again(repo, pub, tmp_path, monkeypatch, user_config):
    cfg = load_config(repo)
    sh(repo, "git", "tag", "-a", "v1.0.0", "-m", "v1.0.0")
    publish.publish(repo, cfg, "v1.0.0", push=True, confirm=lambda *a: None)
    gsh(pub, "git", "tag", "-d", "v1.0.0")
    other, text = redirect(tmp_path, "onbranch:main", cfg.publish.remote)
    real = publish._remote_state

    def then_redirect(*a):
        tip = real(*a)
        user_config(text)
        return tip

    monkeypatch.setattr(publish, "_remote_state", then_redirect)
    with pytest.raises(publish.PublishError, match="effective push destination"):
        publish.publish(repo, cfg, "v1.0.0", push=True, confirm=lambda *a: None)
    assert heads(other) == [] and not gsh(pub, "git", "tag", "--list")


@pytest.mark.parametrize("host", ["192.0.513", "3221225985", "0xc0000201", "[2001:db8:0:0:0:0:0:1]"])
def test_an_address_written_in_another_way_stops_the_push(repo, pub, user_config, host):
    user_config("[http]\ncurloptResolve = 192.0.2.1:80:127.0.0.1\n")
    assert "curloptresolve" in stops(repo, f"http://{host}/x.git")
    user_config(None)
    assert stops(repo, f"http://{host}/x.git") == ""


WEB = "https://example.org/x.git"
HERE, THERE = '[http "https://example.org/"]\n', '[http "https://git.corp.example/"]\n'


@pytest.mark.parametrize("text", [
    THERE + "sslVerify = false\n", "[http]\nsslVerify = false\n" + HERE + "sslVerify = true\n",
    "[http]\nsslVerify = false\nsslVerify = true\n", "[http]\nsslVerify = 2\n", "[http]\nsslVerify\n",
    "[http]\ncurloptResolve = other.example:443:127.0.0.1\n", THERE + "curloptResolve = git.corp.example:443:10.0.0.1\n",
    "[http]\ncurloptResolve =\n"])
def test_a_setting_that_git_does_not_apply_to_the_remote_stops_nothing(repo, pub, user_config, text):
    user_config(text)
    assert stops(repo, WEB) == ""


@pytest.mark.parametrize("text", [
    "[http]\nsslVerify = false\n", "[http]\nsslVerify =\n", HERE + "sslVerify = Off\n",
    "[http]\nsslVerify = true\n" + HERE + "sslVerify = 0\n",
    "[http]\ncurloptResolve = example.org:443:127.0.0.1\n", "[http]\ncurloptResolve = +EXAMPLE.org.:443:127.0.0.1\n",
    "[http]\ncurloptResolve = *:443:127.0.0.1\n", HERE + "curloptResolve = example.org:443:127.0.0.1\n",
    "[http]\ncurloptResolve = example.org:443:127.0.0.1\ncurloptResolve = other.example:443:127.0.0.1\n"])
def test_a_setting_that_changes_who_answers_stops_the_push(repo, pub, user_config, text):
    user_config(text)
    assert "not certain" in stops(repo, WEB)
    assert "not certain" in stops(repo, "https::" + WEB)


def test_plain_http_has_no_certificate_but_still_an_address(repo, pub, user_config, monkeypatch):
    user_config("[http]\nsslVerify = false\n")
    monkeypatch.setenv("GIT_SSL_NO_VERIFY", "1")
    assert stops(repo, "http://example.org/x.git") == ""
    assert "GIT_SSL_NO_VERIFY" in stops(repo, WEB)
    user_config("[http]\ncurloptResolve = example.org:80:127.0.0.1\n")
    assert "curloptresolve" in stops(repo, "http://example.org/x.git")


def test_what_cannot_be_read_stops_the_push_without_a_traceback(repo, pub, user_config, tmp_path):
    user_config("[http\n")
    assert "cannot be read" in stops(repo, WEB)
    user_config("[http]\nsslVerify = maybe\n")
    assert "cannot be read" in stops(repo, WEB)
    assert "web address" in stops(repo, "https://[bad")
    user_config("[user]\nname = x\n")
    (tmp_path / "user.gitconfig").write_bytes(b"[http]\ncurloptResolve = \xff\xfe:443:127.0.0.1\n")
    assert stops(repo, WEB) == ""  # another host, whatever its bytes are


# ---------------------------------------------------------------- 1.7.0: the four low points of the 1.6.1 reading
@pytest.mark.parametrize("operation", ["publish", "go-public"])
def test_a_second_publication_stops_before_its_clearance_is_used(cli, xproj, tmp_path, fake_gh, monkeypatch, operation):
    cfg, bare, nonce, run = _signed_release(cli, xproj, tmp_path, monkeypatch, operation)
    with publish.one_at_a_time(xproj):
        code, _, err = run()
    assert code == 65 and "another publication" in err and "Traceback" not in err, err
    assert unused(cfg, xproj, nonce) and not (xproj / STAGE).exists()
    assert not re.search(r"repo (rename|create|edit)", fake_gh.read_text() if fake_gh.exists() else "")
    code, _, err = run()  # the lock is gone with its holder
    assert code == 0, err


def test_the_lock_is_held_until_the_push_has_ended(repo, pub, monkeypatch):
    sh(repo, "git", "tag", "-a", "v1.0.0", "-m", "v1.0.0")
    seen = []

    def held(*a):
        with pytest.raises(publish.PublishError, match="another publication"), publish.one_at_a_time(repo):
            pass
        seen.append(1)

    real = publish._push
    monkeypatch.setattr(publish, "_push", lambda *a: (real(*a), held()))
    publish.publish(repo, load_config(repo), "v1.0.0", push=True, confirm=held)
    assert len(seen) == 2
    with publish.one_at_a_time(repo):
        pass


@pytest.mark.parametrize("branch", ["a..b", "with space", "-x", "HEAD", "x.lock", "a~1"])
def test_a_wrong_branch_name_leaves_no_staging_clone(repo, pub, branch):
    cfg = load_config(repo).publish.model_copy(update={"branch": branch})
    with pytest.raises(publish.PublishError, match="not a valid branch name"):
        publish.check_destination(repo, cfg)
    assert not (repo / STAGE).exists()


def test_a_damaged_staging_clone_never_leads_to_the_projects_own_repository(repo, pub):
    (repo / STAGE / ".git").mkdir(parents=True)  # what an interrupted `git init` can leave
    before = (repo / ".git/config").read_text(), gsh(repo, "git", "for-each-ref"), gsh(repo, "git", "symbolic-ref", "HEAD")
    with pytest.raises(publish.PublishError, match="not a complete staging clone"):
        publish.check_destination(repo, load_config(repo).publish)
    assert before == ((repo / ".git/config").read_text(), gsh(repo, "git", "for-each-ref"), gsh(repo, "git", "symbolic-ref", "HEAD"))


def test_a_detached_head_is_seen_and_the_suggested_command_works(repo, pub):
    cfg = load_config(repo).publish
    sh(repo, "git", "tag", "-a", "v1.0.0", "-m", "v1.0.0")
    publish.publish(repo, load_config(repo), "v1.0.0", push=True, confirm=lambda *a: None)
    gsh(repo / STAGE, "git", "checkout", "-q", "--detach")
    with pytest.raises(publish.PublishError, match="detached HEAD") as e:
        publish.check_destination(repo, cfg)
    cmd = shlex.split(str(e.value).split("`")[1])
    assert cmd == ["git", "-C", str(repo / STAGE), "checkout", "main"]
    subprocess.run(cmd, check=True, capture_output=True)
    publish.check_destination(repo, cfg)


# ---------------------------------------------------------------- 1.7.0: the independent reading of the release
def _commit(root, **files):
    for name, data in files.items():
        (root / name.replace("__", ".")).write_bytes(data)
    gsh(root, "git", "add", "-A")
    gsh(root, "git", "commit", "-q", "-m", "more")


@pytest.mark.parametrize("operation", ["publish", "go-public"])
def test_a_line_ending_attribute_does_not_stop_a_signed_release(cli, xproj, tmp_path, fake_gh, monkeypatch, operation):
    (xproj / ".gitattributes").write_text("*.bat text eol=crlf\nhidden.md export-ignore\n")
    _commit(xproj, run__bat=b"echo hi\n", hidden__md=b"kept back\n")
    cfg, bare, nonce, run = _signed_release(cli, xproj, tmp_path, monkeypatch, operation)
    code, _, err = run()
    assert code == 0, err
    names = gsh(xproj / STAGE, "git", "ls-tree", "-r", "--name-only", "v1.0.0").split()
    assert "run.bat" in names and "hidden.md" not in names  # export-ignore still keeps a file back
    assert gsh(xproj / STAGE, "git", "rev-parse", "v1.0.0:run.bat") == gsh(xproj, "git", "rev-parse", "v1.0.0:run.bat")


@pytest.mark.parametrize("trouble, says", [("identical", "identical to the last public commit"), ("other-tag", "differs from the tag's"), ("lock", "index.lock")])
def test_what_can_be_known_without_the_network_never_uses_the_clearance(cli, xproj, tmp_path, fake_gh, monkeypatch, trouble, says):
    cfg, bare, nonce, run = _signed_release(cli, xproj, tmp_path, monkeypatch, "publish")
    stage, who = xproj / STAGE, ("-c", "user.name=A", "-c", "user.email=a@example.org")
    if trouble == "identical":
        gsh(xproj, "git", "tag", "-a", "v0.9.0", "-m", "x", "v1.0.0^{commit}")
        publish.publish(xproj, load_config(xproj), "v0.9.0", push=True, confirm=lambda *a: None)
        from steward import release_news  # 1.8.0: v0.9.0 is what the text compares with, so the request is made after it

        payload = xproj / f".steward/pending/{nonce}.txt"
        fields = authorize.parse(payload.read_text())
        payload.write_text(authorize.render(fields, release_news.for_request(xproj, load_config(xproj), fields["scope"])))
    else:
        publish.check_destination(xproj, load_config(xproj).publish)
    if trouble == "other-tag":
        (stage / "old.md").write_text("x")
        gsh(stage, "git", "add", "-A")
        gsh(stage, "git", *who, "commit", "-q", "-m", "an earlier build")
        gsh(stage, "git", *who, "tag", "-a", "v1.0.0", "-m", "x")
    if trouble == "lock":
        (stage / ".git/index.lock").write_text("")
    before = gsh(stage, "git", "for-each-ref")
    code, _, err = run()
    assert code == 65 and says in err and unused(cfg, xproj, nonce), err
    assert gsh(stage, "git", "for-each-ref") == before


def test_a_tag_without_a_version_is_refused_before_the_clearance(repo, pub):
    sh(repo, "git", "tag", "-a", "v1.0.0", "-m", "x")
    files, _, _ = publish.build(repo, load_config(repo), "v1.0.0")
    with pytest.raises(publish.PublishError, match="not a semantic version"):
        publish.check_release(repo, load_config(repo).publish, "release-1", files)
    assert not (repo / STAGE).exists()


def test_a_push_sends_no_tag_that_was_not_approved(repo, pub, user_config):
    sh(repo, "git", "tag", "-a", "v1.0.0", "-m", "x")
    publish.publish(repo, load_config(repo), "v1.0.0", push=True, confirm=lambda *a: None)
    (repo / "new.md").write_text("more\n")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "commit", "-q", "-m", "more")
    sh(repo, "git", "tag", "-a", "v1.1.0", "-m", "x")
    gsh(repo / STAGE, "git", "-c", "user.name=Real", "-c", "user.email=r@example.org", "tag", "-a", "note", "-m", "never scanned", "main")
    gsh(pub, "git", "tag", "-d", "v1.0.0")  # withdrawn by its owner
    user_config("[push]\n\tfollowTags = true\n\tgpgSign = true\n\tpushOption = x\n")
    publish.publish(repo, load_config(repo), "v1.1.0", push=True, confirm=lambda *a: None)
    assert gsh(pub, "git", "tag", "--list").split() == ["v1.1.0"]


def test_a_failure_before_any_push_is_known_not_to_have_sent_anything(repo, pub, monkeypatch):
    sh(repo, "git", "tag", "-a", "v1.0.0", "-m", "x")
    with monkeypatch.context() as m:
        m.setattr(publish, "_remote_state", lambda *a: (_ for _ in ()).throw(publish.PublishError("the tags cannot be listed")))
        with pytest.raises(publish.RefusedBeforeEffect):
            publish.publish(repo, load_config(repo), "v1.0.0", push=True, confirm=lambda *a: None)
    real = publish._git
    monkeypatch.setattr(publish, "_git", lambda cwd, *a, **k: real(cwd, "no-such-command") if a[0] == "push" else real(cwd, *a, **k))
    with pytest.raises(publish.PublishError) as e:
        publish.publish(repo, load_config(repo), "v1.0.0", push=True, confirm=lambda *a: None)
    assert not isinstance(e.value, publish.RefusedBeforeEffect)  # a push that failed may have arrived
