"""1.4.0 sprint 2: A4 (speed without other results), A5 (--timings), AL25, AL26 and replies to one-way notices."""

import json
import subprocess
from datetime import datetime, timezone

import pytest

from steward import authorize as az
from steward import fsutil, pins
from steward.models import load_config

from conftest import codes, one
from test_authorize import approve, expires, repo, sh  # noqa: F401
from test_authorize import pytestmark as signing_only
from test_tokens import END, START, codex_messages, jsonl, mark, project  # noqa: F401
from test_v0170_pins import _pins, _status
from test_v081_defects import git_needed, gitrepo  # noqa: F401
from test_v081_exchange import ex, r53  # noqa: F401

CONFLICT = "a\n<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> branch\nb\n"


def signing(f):
    for m in signing_only if isinstance(signing_only, list) else [signing_only]:
        f = m(f)
    return f


# ---------------------------------------------------------------- A4: R-61
@git_needed
def test_conflict_markers_are_looked_for_in_tracked_and_staged_files_only(cli, gitrepo):
    (gitrepo / ".gitignore").write_text("cache/\n")
    (gitrepo / "cache").mkdir()
    (gitrepo / "cache/x.txt").write_text(CONFLICT)
    (gitrepo / "scratch.txt").write_text(CONFLICT)
    assert one(cli.check(gitrepo)[1], "R-61")["status"] == "PASS"
    sh(gitrepo, "git", "add", "scratch.txt")
    r = one(cli.check(gitrepo)[1], "R-61")
    assert r["status"] == "FAIL" and [d["path"] for d in r["details"]] == ["scratch.txt"]


@git_needed
def test_a_project_another_repository_does_not_track_is_read_whole(cli, gitrepo):
    inner = gitrepo / "inner"
    inner.mkdir()
    cli("init", "--repo", inner)
    (inner / "x.txt").write_text(CONFLICT)
    assert one(cli.check(inner)[1], "R-61")["status"] == "FAIL"


# ---------------------------------------------------------------- A4: pins
@signing
def test_every_tracked_file_is_opened_once_for_all_pins(cli, repo, monkeypatch):
    _pins(repo)
    (repo / "uses_old.py").write_text("from lib_1_0 import thing\n")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "commit", "-q", "-m", "a caller")
    opened, real = [], pins._entry
    monkeypatch.setattr(pins, "_entry", lambda root, rel: opened.append(rel) or real(root, rel))
    st = _status(cli)
    assert st["lib-1-0"]["callers"] == ["uses_old.py"] and "uses_old.py" in opened
    assert len(opened) == len(set(opened))


# ---------------------------------------------------------------- A4: signatures
@signing
def test_a_signature_is_checked_once_and_its_limits_every_time(cli, repo, monkeypatch):
    tag = approve(cli, repo, action="amend", obj="sha256:" + "1" * 64)
    cfg = load_config(repo)
    runs, real = [], subprocess.run

    def run(argv, *a, **k):
        if "verify" in argv:
            runs.append(argv)
        return real(argv, *a, **k)
    monkeypatch.setattr(subprocess, "run", run)
    with fsutil.one_walk():
        for _ in range(3):
            az.verify(repo, cfg, tag, action="amend")
        assert len(runs) == 1
        with pytest.raises(az.AuthError, match="expire"):
            az.verify(repo, cfg, tag, now=datetime(2099, 1, 1, tzinfo=timezone.utc))
        with pytest.raises(az.AuthError, match="object"):
            az.verify(repo, cfg, tag, expected_object="sha256:" + "2" * 64)
        with pytest.raises(az.AuthError, match="consumed"):
            az.verify(repo, cfg, tag, consumed={az.verify(repo, cfg, tag).payload["nonce"]})
        (repo / cfg.policy.revoked).write_text(az.verify(repo, cfg, tag).payload["nonce"] + "\n")
        with pytest.raises(az.AuthError, match="revoked"):
            az.verify(repo, cfg, tag)
        with pytest.raises(az.AuthError, match="signature"):  # other signers: asked again, and refused
            az.verify_ssh_tag(repo, tag, b"other@example.org ssh-ed25519 AAAA\n")
    (repo / cfg.policy.revoked).write_text("")
    before = len(runs)
    az.verify(repo, cfg, tag)  # nothing is kept after the check
    assert len(runs) == before + 1


def test_a_failed_answer_is_not_kept():
    calls = []

    def ask():
        calls.append(1)
        raise ValueError
    with fsutil.one_walk():
        for _ in range(2):
            with pytest.raises(ValueError):
                fsutil.memo("k", ask)
    assert len(calls) == 2 and fsutil.memo("k", lambda: 5) == 5


# ---------------------------------------------------------------- A5
def test_timings_are_in_the_envelope_only_when_asked_for(cli, gitrepo):
    code, out, _ = cli("check", "--repo", gitrepo, "--format", "json", "--timings")
    timed = json.loads(out)
    t = timed["envelope"]["timings"]
    assert len(t["rules"]) > 80 and [r["seconds"] for r in t["rules"]] == sorted((r["seconds"] for r in t["rules"]), reverse=True)
    assert {s["work"] for s in t["shared"]} >= {"listing the files", "report assembly"}
    assert abs(sum(r["seconds"] for r in t["rules"]) + sum(s["seconds"] for s in t["shared"]) - t["total"]) < 0.2
    plain = json.loads(cli("check", "--repo", gitrepo, "--format", "json")[1])
    assert "timings" not in plain["envelope"] and plain["verdict"] == timed["verdict"]
    _, out, _ = cli("check", "--repo", gitrepo, "--summary", "--timings")
    assert "Timings:" in out and "shared: listing the files" in out


# ---------------------------------------------------------------- AL25
@pytest.mark.parametrize("where,tokens", [("here", True), ("elsewhere", False), ("gone", True)])
def test_a_codex_session_of_another_project_is_left_out(project, tmp_path_factory, monkeypatch, capsys, where, tokens):
    other = tmp_path_factory.mktemp("other")
    folder = {"here": project, "elsewhere": other, "gone": other / "removed"}[where]
    mark(project, monkeypatch, "start", START)
    mark(project, monkeypatch, "done", END)
    rows = codex_messages()
    rows[0]["payload"]["cwd"] = str(folder)
    log = jsonl(project / "codex.jsonl", rows)
    capsys.readouterr()
    from steward.cli import main
    main(["tokens", "report", "--since", "2026-11-25", "--json", "--codex", str(log)])
    out = capsys.readouterr().out
    assert bool(sum(t["tokens"] or 0 for t in json.loads(out)["tasks"])) is tokens
    assert str(other) not in out


# ---------------------------------------------------------------- AL26
@signing
def test_a_pin_the_release_check_will_not_read_says_so(cli, repo, monkeypatch):
    code, out, err = cli("authorize", "pin")
    assert code == 0 and "Release clearance reads only that file" in err
    monkeypatch.setattr(az, "owner_config_dir", lambda: az.trust_file().parent)
    assert "Release clearance" not in cli("authorize", "pin")[2]


# ---------------------------------------------------------------- a reply to a one-way notice
def test_a_reply_to_a_one_way_notice_is_not_an_orphan(cli, ex):
    head = '+++\nschema = "steward.exchange/1"\nid = "{}"\nkind = "{}"\nfrom = "{}"\nto = "{}"\ntitle = "t"\nfiled = 2026-11-23\n{}+++\n\n## Need\nx\n'
    (ex / "exchange/oneway/ABC-REQ-001.md").write_text(head.format("ABC-REQ-001", "request", "ABC", "XYZ", 'channel = "email"\n'))
    (ex / "exchange/inbox/XYZ-RSP-001.md").write_text(
        head.format("XYZ-RSP-001", "response", "XYZ", "ABC", 'responds_to = "ABC-REQ-001"\n'))
    assert "R-53.orphan_response" not in codes(r53(cli, ex))
    (ex / "exchange/inbox/XYZ-RSP-001.md").unlink()
    (ex / "exchange/inbox/QQQ-RSP-001.md").write_text(
        head.format("QQQ-RSP-001", "response", "QQQ", "ABC", 'responds_to = "ABC-REQ-001"\n'))
    assert "R-53.wrong_counterparty" in codes(r53(cli, ex))
