"""Review findings on the H3 signed release clearance (1.3.0 candidate): the owner pin and use records are
environment-independent and outside the checkout, preflight runs before reservation, refusals before any effect are
recorded as failed."""
import argparse
import shlex
import shutil
from types import SimpleNamespace

import pytest

from conftest import append
from steward import authorize
from steward.publish import PublishError
from test_authorize import keygen, repo, sh  # noqa: F401
from test_v0120_features import gsh, xproj  # noqa: F401
from test_v0190_publish import _dev
from test_v0203 import fake_gh  # noqa: F401

DIGEST = "sha256:" + "a" * 64


@pytest.fixture
def owner_dir(tmp_path, monkeypatch):
    """Test-only seam: the executor account's configuration directory. No environment variable selects it."""
    d = tmp_path / "owner-config"
    monkeypatch.setattr(authorize, "owner_config_dir", lambda: d)
    return d


def _prepared(repo, tmp_path):
    from steward.cli_research import _confirm_release
    from steward.models import load_config

    cfg = load_config(repo)
    args = argparse.Namespace(release_command="publish", authorization=None)
    pub = SimpleNamespace(remote="disposable.git", branch="main")
    sha = sh(repo, "git", "rev-parse", "HEAD").strip()
    with pytest.raises(PublishError, match="release authorization refused") as refusal:
        _confirm_release(repo, cfg, args, DIGEST, pub, "v1.3.0", source_commit=sha)
    command = shlex.split(str(refusal.value).splitlines()[-1])
    flags = dict(zip(command[4::2], command[5::2]))
    nonce, _ = authorize.prepare(repo, cfg, command[3], flags["--object"], flags["--scope"], "none", flags["--expires"], "")
    args.authorization = "steward/auth/" + nonce

    def confirm(**kw):
        return _confirm_release(repo, cfg, args, DIGEST, pub, "v1.3.0", source_commit=sha, **kw)

    return cfg, args, nonce, confirm


def test_owner_pin_ignores_config_home_redirect(repo, tmp_path, owner_dir, monkeypatch):
    # the human's pin is in the owner directory; the agent writes its own key into a redirected config home
    owner_dir.mkdir()
    human_pin = (tmp_path / "config-home" / "trust.toml").read_text()
    (owner_dir / "trust.toml").write_text(human_pin)
    human_pub = (tmp_path / "human.pub").read_text().strip()
    agent_pub = keygen(tmp_path / "agent")
    agent_home = tmp_path / "agent-config"
    agent_home.mkdir()
    (agent_home / "trust.toml").write_text(human_pin.replace(human_pub, agent_pub))
    for var in ("STEWARD_CONFIG_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(var, str(agent_home))
    assert authorize.trust_file() == agent_home / "trust.toml"
    cfg, args, nonce, confirm = _prepared(repo, tmp_path)
    sh(repo, "git", "-c", f"user.signingkey={tmp_path / 'agent'}", "tag", "-s", args.authorization,
       "-F", f".steward/pending/{nonce}.txt")
    with pytest.raises(PublishError, match="signature"):
        confirm()
    assert nonce not in authorize.owner_consumed_nonces(cfg.steward.repo_id)
    sh(repo, "git", "tag", "-d", args.authorization)
    sh(repo, "git", "tag", "-s", args.authorization, "-F", f".steward/pending/{nonce}.txt")
    confirm()  # the human's clearance verifies against the owner pin, whatever the environment says
    assert args.release_clearance.payload["nonce"] == nonce


def test_owner_pin_absent_refuses_even_with_a_redirected_pin(repo, tmp_path, owner_dir):
    # the fixture pinned through STEWARD_CONFIG_HOME; the owner directory has no pin
    cfg, args, nonce, confirm = _prepared(repo, tmp_path)
    sh(repo, "git", "tag", "-s", args.authorization, "-F", f".steward/pending/{nonce}.txt")
    with pytest.raises(PublishError, match="owner pin"):
        confirm()


def test_owner_config_dir_does_not_follow_the_environment(monkeypatch, tmp_path):
    for var in ("STEWARD_CONFIG_HOME", "XDG_CONFIG_HOME", "HOME"):
        monkeypatch.setenv(var, str(tmp_path / var))
    assert not str(authorize.owner_config_dir()).startswith(str(tmp_path))


def _owner_pinned(tmp_path, owner_dir):
    owner_dir.mkdir()
    shutil.copy(tmp_path / "config-home" / "trust.toml", owner_dir / "trust.toml")


def test_ledger_rollback_does_not_unlock_a_consumed_clearance(repo, tmp_path, owner_dir):
    _owner_pinned(tmp_path, owner_dir)
    cfg, args, nonce, confirm = _prepared(repo, tmp_path)
    sh(repo, "git", "tag", "-s", args.authorization, "-F", f".steward/pending/{nonce}.txt")
    ledger = repo / cfg.policy.ledger
    before = ledger.read_bytes() if ledger.is_file() else None
    confirm()
    assert nonce in authorize.owner_consumed_nonces(cfg.steward.repo_id)
    assert authorize.owner_consumed_file(cfg.steward.repo_id).is_relative_to(owner_dir)
    # the agent restores the checkout ledger's earlier bytes
    if before is None:
        ledger.unlink()
    else:
        ledger.write_bytes(before)
    assert nonce not in authorize.consumed_nonces(repo, cfg)
    with pytest.raises(PublishError, match="already used"):
        confirm()
    # also refused under the lock, when the early check is bypassed
    verified = args.release_clearance
    with pytest.raises(authorize.AuthError, match="owner use record"):
        authorize.consume(repo, cfg, verified, "release.publish", pinned_ledger=True)


def test_refusal_before_reserve_leaves_the_clearance_unused(repo, tmp_path, owner_dir):
    _owner_pinned(tmp_path, owner_dir)
    cfg, args, nonce, confirm = _prepared(repo, tmp_path)
    sh(repo, "git", "tag", "-s", args.authorization, "-F", f".steward/pending/{nonce}.txt")

    def preflight_fails():
        raise PublishError("gh is not signed in (gh auth login)")

    with pytest.raises(PublishError, match="gh is not signed in"):
        confirm(before_reserve=preflight_fails)
    assert getattr(args, "release_clearance", None) is None
    assert nonce not in authorize.owner_consumed_nonces(cfg.steward.repo_id)
    assert nonce not in authorize.consumed_nonces(repo, cfg)
    confirm(before_reserve=lambda: None)
    assert nonce in authorize.owner_consumed_nonces(cfg.steward.repo_id)


def test_failed_is_a_release_outcome(repo, tmp_path, owner_dir):
    from steward.ledger import verify as verify_ledger

    _owner_pinned(tmp_path, owner_dir)
    cfg, args, nonce, confirm = _prepared(repo, tmp_path)
    sh(repo, "git", "tag", "-s", args.authorization, "-F", f".steward/pending/{nonce}.txt")
    confirm()
    assert authorize.RELEASE_OUTCOMES == ("completed", "failed", "unknown")
    authorize.record_release_outcome(repo, cfg, args.release_clearance, "failed")
    entries = verify_ledger(repo / cfg.policy.ledger).entries
    assert [e["outcome"] for e in entries if e.get("kind") == "release_outcome"] == ["failed"]
    with pytest.raises(authorize.AuthError, match="invalid"):
        authorize.record_release_outcome(repo, cfg, args.release_clearance, "pending")


def _signed_release(cli, xproj, tmp_path, monkeypatch, operation):
    """The real plan, pin, payload and ledgers; the signature boundary is inert (as in test_r1_f2)."""
    from steward.models import load_config
    from steward.records import _toml_str

    pub = _dev(xproj, tmp_path)
    append(xproj, "steward.toml", '\n[policy]\nbaseline = "HEAD"\n')
    gsh(xproj, "git", "commit", "-qam", "Add policy baseline")
    baseline = gsh(xproj, "git", "rev-parse", "HEAD").strip()
    monkeypatch.setattr(authorize, "owner_config_dir", lambda: tmp_path / "owner-config")
    pin = authorize.owner_trust_file()
    pin.parent.mkdir(parents=True)
    cfg = load_config(xproj)
    pin.write_text(f"[repos.{_toml_str(cfg.steward.repo_id)}]\nbaseline = {_toml_str(baseline)}\n"
                   f"checkout = {_toml_str(str(xproj.resolve()))}\nsigners = {_toml_str('human ssh-ed25519 fixture' + chr(10))}\n")

    def invoke(auth=None):
        args = ("v1.0.0", "--push") if operation == "publish" else (
            "--owner", "example", "--name", "widget", "--tag", "v1.0.0", "--apply")
        return cli("release", operation, *args, *(("--authorization", auth) if auth else ()))

    code, _, err = invoke()
    assert code == 65, err
    prep = shlex.split(err.splitlines()[-1])
    flags = dict(zip(prep[4::2], prep[5::2]))
    nonce, payload = authorize.prepare(xproj, cfg, prep[3], flags["--object"], flags["--scope"], "none",
                                       flags["--expires"], "")
    auth = f"steward/auth/{nonce}"

    def signed_tag(root, ref, signers):
        if ref != auth:
            raise authorize.AuthError("signature", "signature is invalid")
        return "human", "tag header\n\n" + payload.read_text()

    monkeypatch.setattr(authorize, "verify_ssh_tag", signed_tag)
    return cfg, pub, nonce, lambda: invoke(auth)


def _outcomes(xproj):
    from steward.ledger import verify as verify_ledger

    return [e["outcome"] for e in verify_ledger(xproj / "development/authorizations.jsonl").entries
            if e.get("kind") == "release_outcome"]


@pytest.fixture(autouse=True)
def _local_transport(monkeypatch):
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")


def test_go_public_preflight_refusal_does_not_burn_the_clearance(cli, xproj, tmp_path, fake_gh, monkeypatch):
    from steward import golive

    cfg, pub, nonce, run = _signed_release(cli, xproj, tmp_path, monkeypatch, "go-public")
    real = golive.preflight
    monkeypatch.setattr(golive, "preflight", lambda *a, **k: "gh is not signed in (gh auth login)")
    code, _, err = run()
    assert code == 65 and "gh is not signed in" in err
    assert nonce not in authorize.owner_consumed_nonces(cfg.steward.repo_id)
    assert nonce not in authorize.consumed_nonces(xproj, cfg)
    assert _outcomes(xproj) == []
    monkeypatch.setattr(golive, "preflight", real)
    code, _, err = run()
    assert code == 0, err
    assert "v1.0.0" in gsh(pub, "git", "tag", "--list")
    assert _outcomes(xproj) == ["completed"]


def test_go_public_refusal_after_reservation_is_failed(cli, xproj, tmp_path, fake_gh, monkeypatch):
    from steward import golive

    cfg, pub, nonce, run = _signed_release(cli, xproj, tmp_path, monkeypatch, "go-public")
    calls = []

    def preflight(*a, **k):  # passes before reservation, refuses on the final recheck
        calls.append(1)
        return None if len(calls) == 1 else "gh is not signed in (gh auth login)"

    monkeypatch.setattr(golive, "preflight", preflight)
    code, _, err = run()
    assert code == 65 and "gh is not signed in" in err
    assert nonce in authorize.owner_consumed_nonces(cfg.steward.repo_id)
    assert _outcomes(xproj) == ["failed"]
    assert not gsh(pub, "git", "tag", "--list")


def test_publish_tag_moved_after_reservation_is_failed(cli, xproj, tmp_path, fake_gh, monkeypatch):
    from steward import publish as pb

    cfg, pub, nonce, run = _signed_release(cli, xproj, tmp_path, monkeypatch, "publish")
    real, seen = pb.resolve_commit, []

    def resolve(root, ref):  # the tag holds until reservation, then moves
        out = real(root, ref)
        if ref == "refs/tags/v1.0.0":
            seen.append(1)
            if len(seen) > 1 and authorize.owner_consumed_nonces(cfg.steward.repo_id):
                return "f" * 40
        return out

    monkeypatch.setattr(pb, "resolve_commit", resolve)
    code, _, err = run()
    assert code == 65 and "moved after clearance" in err
    assert _outcomes(xproj) == ["failed"]
    assert not gsh(pub, "git", "tag", "--list")
