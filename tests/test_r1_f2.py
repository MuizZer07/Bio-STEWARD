"""Regression coverage for the R1 CLI privacy and release authority findings."""

import re
import shlex
import zipfile
from types import SimpleNamespace

import pytest

from conftest import append
from steward import authorize, exchange
from test_v0120_features import gsh, xproj  # noqa: F401
from test_v0190_publish import _dev
from test_v0203 import fake_gh  # noqa: F401


@pytest.fixture(autouse=True)
def local_transport(monkeypatch):
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    monkeypatch.setenv("STEWARD_NO_REGISTRY", "1")


@pytest.fixture(params=["phs" + "000123", "EGAD" + "00001001234"])
def accession(request):
    return request.param


def _file(cli, root):
    code, out, err = cli("exchange", "new", "request", "--to", "WIDGET", "--title", "Generic title")
    assert code == 0, err
    item = out.split(":", 1)[0]
    return item, root / "exchange" / "outbox" / f"{item}.md"


@pytest.mark.parametrize("state", ["private", "marker", "missing", "unreadable", "malformed"])
def test_AH2_exchange_export_screens_all_lists_and_ignores_line_marker(cli, xproj, state):
    item, path = _file(cli, xproj)
    term = "SyntheticConfidentialLabel"
    append(xproj, path.relative_to(xproj), f"Contains {term}" +
           ("  steward: allow R-07" if state == "marker" else "") + "\n")
    append(xproj, "steward.toml", '\n[privacy]\ndenylist_file = "development/terms.txt"\n')
    terms = xproj / "development/terms.txt"
    terms.parent.mkdir(exist_ok=True)
    if state in ("private", "marker"):
        terms.write_text(term + "\n")
    elif state == "unreadable":
        terms.write_bytes(b"\xff")
    elif state == "malformed":
        terms.write_text(term + "\n")
        append(xproj, "steward.toml", '\n[[terms]]\nname = "patterns"\nfile = "development/patterns.txt"\npatterns = true\n')
        (terms.parent / "patterns.txt").write_text("[\n")
    code, out, err = cli("exchange", "export", item)
    assert code == 65 and out == "" and term not in err
    assert ("denylist:1" if state in ("private", "marker") else "cannot be used") in err


@pytest.mark.parametrize("screen", [
    "issue", "publish", "go-public", "release audit", "docs", "exchange export", "progress", "task brief",
])
def test_AH3_outbound_screens_detect_controlled_access(cli, xproj, tmp_path, accession, screen):
    if screen == "issue":
        args = ("issue", f"Synthetic reference {accession}")
    elif screen in ("publish", "go-public"):
        _dev(xproj, tmp_path)
        append(xproj, "README.md", f"Synthetic reference {accession}\n")
        gsh(xproj, "git", "commit", "-qam", "Add reference")
        gsh(xproj, "git", "tag", "v1.0.1")
        args = (("release", "publish", "v1.0.1", "--dry-run") if screen == "publish" else
                ("release", "go-public", "--owner", "example", "--name", "widget", "--apply"))
    elif screen == "release audit":
        dist = xproj / "dist"
        dist.mkdir()
        with zipfile.ZipFile(dist / "fixture-1.0-py3-none-any.whl", "w") as wheel:
            wheel.writestr("fixture/notes.txt", f"Synthetic reference {accession}\n")
        args = ("release", "audit", "--dist", dist)
    elif screen == "exchange export":
        item, path = _file(cli, xproj)
        append(xproj, path.relative_to(xproj), f"Synthetic reference {accession}\n")
        args = ("exchange", "export", item)
    elif screen == "task brief":
        path = xproj / "task.md"
        path.write_text(f"# Task\n\n## Goal\nSynthetic reference {accession}\n")
        args = ("task", "brief", path)
    elif screen == "progress":
        append(xproj, "pyproject.toml", f'[project]\nversion = "{accession}"\n')
        args = ("audit", "progress", "--format", "json")
    else:
        cfg = xproj / "steward.toml"
        cfg.write_text(re.sub(r'^project = .*$', f'project = "Synthetic reference {accession}"',
                              cfg.read_text(), flags=re.M))
        args = ("docs", "build")
    code, out, err = cli(*args)
    assert code == {"release audit": 1, "progress": 0}.get(screen, 65), out + err
    assert accession not in out + err
    if screen == "progress":
        assert "withheld" in out


def test_AH3_release_audit_withholds_artifact_and_member_names(cli, xproj, accession):
    dist = xproj / "dist"
    dist.mkdir()
    with zipfile.ZipFile(dist / f"{accession}-1.0-py3-none-any.whl", "w") as wheel:
        wheel.writestr("fixture/notes.txt", "Plain text")
    with zipfile.ZipFile(dist / "fixture-1.0-py3-none-any.whl", "w") as wheel:
        wheel.writestr(f"fixture/{accession}.txt", "Plain text")
    code, out, err = cli("release", "audit", "--dist", dist)
    assert code == 1 and out.count("controlled_access") == 2
    assert accession not in out + err


def test_AH3_shared_public_screens_include_controlled_access(xproj, tmp_path, accession):
    from steward import docsite, publish, session, tokens
    from steward.models import load_config

    _dev(xproj, tmp_path)
    cfg = load_config(xproj)
    rel = f"records/{accession}.txt"
    assert publish.scan_export(xproj, cfg, {rel: b"plain"}, cfg.publish) == [
        "(a file whose path holds a controlled-access accession)"
    ]
    assert publish._screen(xproj, [], cfg, cfg.publish, [f"licence: {rel}"]) == [
        "licence: a finding that names a controlled-access accession (withheld)"
    ]
    gsh(xproj, "git", "commit", "--allow-empty", "-qm", f"Synthetic reference {accession}")
    assert publish.open_plan(xproj, cfg)["commits_with_private_content"] == 1
    assert docsite.scan(xproj, cfg, accession) == ["controlled-access accession"]
    assert session.privacy_hits(xproj, cfg, accession) == ["controlled-access accession"]
    rows, _ = tokens._redact(xproj, [{"models": [{"model": accession}]}], {})
    assert rows[0]["models"][0]["model"] == "(withheld: a controlled-access accession)"


def test_AH3_exchange_outbox_and_edited_items_are_screened(cli, xproj, accession):
    code, out, err = cli("exchange", "new", "request", "--to", "WIDGET", "--title", accession)
    assert code == 65 and "controlled-access accession" in err and accession not in out + err
    item, path = _file(cli, xproj)
    append(xproj, path.relative_to(xproj), f"{accession}  steward: allow R-07\n")
    code, out, err = cli("exchange", "export", item)
    assert code == 65 and "controlled-access accession" in err and accession not in out + err
    code, report = cli.check(xproj, "--rule", "R-53")
    assert code == 1 and "R-53.controlled_access" in str(report) and accession not in str(report)


@pytest.mark.parametrize("location", ["rendered", "path"])
def test_AH10_outbox_refusal_leaves_no_item_or_filed_event(cli, xproj, location):
    term = "SyntheticConfidentialLabel" if location == "rendered" else "outbox/"
    append(xproj, "steward.toml", '\n[privacy]\ndenylist_file = "development/terms.txt"\n')
    append(xproj, "development/terms.txt", f"substr:{term}\n")
    before = exchange.states(xproj)
    code, out, err = cli("exchange", "new", "request", "--to", "WIDGET",
                         "--title", term if location == "rendered" else "Generic title")
    assert code == 65 and "denylist:1" in err and term not in out + err
    assert exchange.states(xproj) == before
    assert not list((xproj / "exchange" / "outbox").glob("*.md"))


@pytest.mark.parametrize("operation", ["publish", "go-public"])
def test_AH4_noninteractive_release_refuses_before_transport(cli, xproj, tmp_path, fake_gh, operation):
    pub = _dev(xproj, tmp_path)
    args = (("v1.0.0", "--push") if operation == "publish"
            else ("--owner", "example", "--name", "widget", "--apply"))
    code, out, err = cli("release", operation, *args)
    assert code == 65 and "steward authorize prepare" in err
    assert "v1.0.0" in out and "sha256:" in out and str(pub) in out
    assert not fake_gh.exists()
    assert not gsh(pub, "git", "tag", "--list")


@pytest.mark.parametrize("operation", ["publish", "go-public"])
@pytest.mark.parametrize("answer", ["", "n", "y"])
def test_ai5_pty_answer_cannot_publish_or_go_public(cli, xproj, tmp_path, fake_gh, monkeypatch, operation, answer):
    from steward import upgrade

    pub = _dev(xproj, tmp_path)
    args = ("v1.0.0", "--push") if operation == "publish" else (
        "--owner", "example", "--name", "widget", "--tag", "v1.0.0", "--apply")

    def prompt(message):
        assert "[y/N]" in message
        shown = cli.capsys.readouterr().out
        assert "v1.0.0" in shown and "scanned tree sha256:" in shown and str(pub) in shown
        assert not fake_gh.exists() and not gsh(pub, "git", "tag", "--list")
        return answer

    monkeypatch.setattr(upgrade, "_interactive_terminal", lambda: True)
    monkeypatch.setattr("builtins.input", prompt)
    code, out, err = cli("release", operation, *args)
    assert code == 65 and "release authorization refused" in err
    assert "scanned tree sha256:" in out
    assert not gsh(pub, "git", "tag", "--list")
    assert not fake_gh.exists()


@pytest.mark.parametrize("operation", ["publish", "go-public"])
def test_AH4_signed_release_binds_the_plan_and_is_single_use(cli, xproj, tmp_path, fake_gh, monkeypatch, operation):
    from steward.models import load_config

    pub = _dev(xproj, tmp_path)
    append(xproj, "steward.toml", '\n[policy]\nbaseline = "HEAD"\n')
    gsh(xproj, "git", "commit", "-qam", "Add policy baseline")
    baseline = gsh(xproj, "git", "rev-parse", "HEAD").strip()
    monkeypatch.setenv("STEWARD_TRUST_BASELINE", baseline)
    monkeypatch.setenv("STEWARD_TRUST_SIGNERS", "human ssh-ed25519 fixture")
    # test-only seam: the executor's owner configuration directory (the environment never selects it)
    monkeypatch.setattr(authorize, "owner_config_dir", lambda: tmp_path / "owner-config")
    pin = authorize.owner_trust_file()
    pin.parent.mkdir(parents=True)
    from steward.records import _toml_str
    cfg = load_config(xproj)
    pin.write_text(f"[repos.{_toml_str(cfg.steward.repo_id)}]\nbaseline = {_toml_str(baseline)}\n"
                   f"checkout = {_toml_str(str(xproj.resolve()))}\nsigners = {_toml_str(chr(10).join(['human ssh-ed25519 fixture', '']))}\n")

    def invoke(tag="v1.0.0", auth=None, *options):
        args = (tag, "--push") if operation == "publish" else (
            "--owner", "example", "--name", "widget", "--tag", tag, "--apply")
        return cli("release", operation, *args, *(("--authorization", auth) if auth else ()), *options)

    code, _, err = invoke()
    assert code == 65, err
    prep = shlex.split(err.splitlines()[-1])
    assert prep[:4] == ["steward", "authorize", "prepare", f"release.{operation}"]
    flags = dict(zip(prep[4::2], prep[5::2]))
    cfg = load_config(xproj)
    nonce, payload = authorize.prepare(xproj, cfg, prep[3], flags["--object"], flags["--scope"], "none",
                                       flags["--expires"], "")
    auth = f"steward/auth/{nonce}"
    # Use the real payload parsing, pinned trust, object checks and ledger. The signature boundary is inert.
    def signed_tag(root, ref, signers):
        assert root == xproj and signers == b"human ssh-ed25519 fixture\n"
        if ref != auth:
            raise authorize.AuthError("signature", "signature is invalid")
        return "human", "tag header\n\n" + payload.read_text()

    monkeypatch.setattr(authorize, "verify_ssh_tag", signed_tag)
    gsh(xproj, "git", "tag", "v1.0.1", "v1.0.0^{commit}")
    for tag, signature in [("v1.0.1", auth), ("v1.0.0", "steward/auth/" + "0" * 32)]:
        code, _, err = invoke(tag, signature)
        assert code == 65 and "steward authorize prepare" in err
    config = xproj / "steward.toml"
    original = config.read_text()
    config.write_text(original.replace(str(pub), str(tmp_path / "different.git")))
    assert "object changed" in invoke("v1.0.0", auth)[2]
    config.write_text(original)

    append(xproj, "README.md", "A changed tree\n")
    gsh(xproj, "git", "commit", "-qam", "Change export")
    gsh(xproj, "git", "tag", "-f", "v1.0.0")
    assert "object changed" in invoke("v1.0.0", auth)[2]
    gsh(xproj, "git", "tag", "-f", "v1.0.0", "v1.0.1")
    if operation == "go-public":
        assert "object changed" in invoke("v1.0.0", auth, "--public")[2]
    assert not fake_gh.exists() and not gsh(pub, "git", "tag", "--list")
    code, _, err = invoke("v1.0.0", auth)
    assert code == 0, err
    assert "v1.0.0" in gsh(pub, "git", "tag", "--list")
    from steward.ledger import verify as verify_ledger
    entries = verify_ledger(xproj / "development/authorizations.jsonl").entries
    assert any(e.get("kind") == "release_outcome" and e.get("outcome") == "completed" for e in entries)
    config.write_text(original + 'ledger = "development/another-ledger.jsonl"\n')
    code, _, err = invoke("v1.0.0", auth)
    assert code == 65 and "already used" in err


def test_AH29_pin_round_trips_toml_strings(tmp_path, monkeypatch):
    import tomllib

    root = tmp_path / ('checkout"with' + chr(92) + 'slash')
    root.mkdir()
    signers = ('fixture ssh-ed25519 key """ ' + chr(92) + ' comment\n').encode()
    revoked = ('# """ with ' + chr(92) + ' slash\n\n').encode()
    cfg = SimpleNamespace(policy=SimpleNamespace(baseline="main", allowed_signers="signers", revoked="revoked"),
                          steward=SimpleNamespace(repo_id="fixture"))
    monkeypatch.setattr(authorize, "trust_file", lambda: tmp_path / "trust.toml")
    monkeypatch.setattr(authorize, "resolve_baseline", lambda *_: "a" * 40)
    monkeypatch.setattr(authorize, "baseline_file", lambda _r, _c, name: {"signers": signers, "revoked": revoked}[name])
    path, _, _ = authorize.pin(root, cfg, None)
    entry = tomllib.loads(path.read_text())["repos"]["fixture"]
    assert entry["checkout"] == str(root.resolve())
    assert entry["signers"].encode() == signers
    assert entry["revoked"].encode() == revoked
