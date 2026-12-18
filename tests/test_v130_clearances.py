"""1.3 sprint 5, Clearances (PLAN_v1.3.0_sprints §5.3, revision 3 §2): the exchange's display words and readback (N2).
The `steward.exchange/1` wire states never change: JSON and every peer keep them."""

from __future__ import annotations

import json
import os
import subprocess

import pytest

from conftest import codes, one
from steward import exchange as xc


def sh(cwd, *a):
    return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _repo(cli, path, code, extra=""):
    path.mkdir()
    sh(path, "git", "init", "-q", "-b", "main")
    sh(path, "git", "config", "user.name", "T")
    sh(path, "git", "config", "user.email", "t@example.org")
    sh(path, "git", "config", "core.excludesFile", os.devnull)  # a user's global ignores (e.g. *.md) do not apply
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


VERIFY = "\n## Verify\n- the report names the file\n- the run exits 0\n- the docs say how\n"


@pytest.fixture
def pair(cli, tmp_path, monkeypatch):
    lib = _repo(cli, tmp_path / "lib", "LIB", 'peers = { APP = "../app" }\n')
    app = _repo(cli, tmp_path / "app", "APP", 'peers = { LIB = "../lib" }\n')
    monkeypatch.chdir(app)
    cli("exchange", "new", "request", "--to", "LIB", "--title", "a generic request")
    item = app / "exchange/outbox/APP-REQ-001.md"
    item.write_text(item.read_text() + VERIFY)
    sh(app, "git", "add", "-A")
    sh(app, "git", "commit", "-qm", "file")
    monkeypatch.chdir(lib)
    code, _, err = cli("exchange", "pull", "APP")
    assert code == 0, err
    return lib, app


def test_display_words_map_every_wire_state():
    for machine in (xc.TWO_WAY, xc.ONE_WAY, xc.RELEASE, xc.RESPONSE):
        for state in {s for k, v in machine.items() for s in [k, *v] if s}:
            assert state in xc.DISPLAY, state
    assert xc.display_state("accepted") == "Go-ahead" and xc.display_state("deferred") == "Holding"
    assert xc.display_state("shipped") == "Delivered" and xc.display_state("acknowledged") == "Acknowledged"
    assert xc.display_state("acknowledged", assigned=True) == "Assigned"
    assert xc.display_state("verified", assigned=True) == "Verified"  # Assigned only refines Acknowledged


def test_exchange_display_terms_keep_wire_states_in_json(cli, pair):
    lib, _ = pair
    (lib / "development/tasks").mkdir(parents=True, exist_ok=True)
    (lib / "development/tasks/T-001.md").write_text("# Task\n- **From:** APP-REQ-001 (priority medium)\n")
    _, out, _ = cli("exchange", "status")
    line = next(l for l in out.splitlines() if l.startswith("APP-REQ-001"))
    assert " Assigned " in line and "acknowledged" not in line
    code, out, _ = cli("exchange", "status", "--format", "json")
    row = next(r for r in json.loads(out)["items"] if r["id"] == "APP-REQ-001")
    assert code == 0 and row["state"] == "acknowledged"  # the wire state
    cli("exchange", "respond", "APP-REQ-001", "verified", "--note", "reproduced")
    cli("exchange", "respond", "APP-REQ-001", "accepted", "--note", "1.3.0")
    _, out, _ = cli("exchange", "status")
    assert " Go-ahead " in next(l for l in out.splitlines() if l.startswith("APP-REQ-001"))
    _, out, _ = cli("exchange", "status", "--format", "json")
    assert next(r for r in json.loads(out)["items"] if r["id"] == "APP-REQ-001")["state"] == "accepted"


def test_readback_matches_then_mismatch_flagged_wire_states_unchanged(cli, pair, monkeypatch):
    lib, app = pair
    before = xc.states(lib)["APP-REQ-001"]
    code, _, err = cli("exchange", "readback", "APP-REQ-001", "--verify", "report names it")
    assert code == 64 and "3 Verify line(s)" in err  # every line, or none
    code, out, err = cli("exchange", "readback", "APP-REQ-001", "--verify", "the report names the file",
                         "--verify", "exit code 0", "--verify", "docs explain it")
    assert code == 0, err
    assert xc.states(lib)["APP-REQ-001"] == before  # no state changed on the receiver's side
    rsp = next((lib / "exchange/responses").glob("LIB-RSP-*.md"))
    head, body = xc.parse(rsp.read_text())
    assert head["responds_to"] == "APP-REQ-001" and body.startswith("## Decision\nacknowledged: read back")
    assert xc.parse_readback(body) == ["the report names the file", "exit code 0", "docs explain it"]
    sh(lib, "git", "add", "-A")
    sh(lib, "git", "commit", "-qm", "readback")
    monkeypatch.chdir(app)
    code, _, err = cli("exchange", "pull", "LIB")
    assert code == 0, err
    _, out, _ = cli("exchange", "status")
    line = next(l for l in out.splitlines() if l.startswith("APP-REQ-001"))
    assert "[read back 3/3 (" in line
    own = [e["state"] for e in xc.states(app)["APP-REQ-001"]]
    assert own == ["filed"]  # the requester's own state: unchanged by a readback
    _, rep = cli.check(app, "governance")
    assert one(rep, "R-53")["status"] == "PASS", one(rep, "R-53")
    # the sender changes the request after it was read back: flagged
    item = app / "exchange/outbox/APP-REQ-001.md"
    item.write_text(item.read_text() + "- a fourth check\n")
    _, out, _ = cli("exchange", "status")
    line = next(l for l in out.splitlines() if l.startswith("APP-REQ-001"))
    assert "readback MISMATCH" in line and "changed after it was read back" in line and "3 of 4" in line
    _, out, _ = cli("exchange", "status", "--format", "json")
    assert next(r for r in json.loads(out)["items"] if r["id"] == "APP-REQ-001")["state"] == "filed"


def test_readback_refuses_an_item_without_verify_lines(cli, tmp_path, monkeypatch):
    lib = _repo(cli, tmp_path / "lib", "LIB", 'peers = { APP = "../app" }\n')
    app = _repo(cli, tmp_path / "app", "APP", 'peers = { LIB = "../lib" }\n')
    monkeypatch.chdir(app)
    cli("exchange", "new", "request", "--to", "LIB", "--title", "no verify")
    item = app / "exchange/outbox/APP-REQ-001.md"
    item.write_text(item.read_text().replace("## Verify", "## Notes"))
    sh(app, "git", "add", "-A")
    sh(app, "git", "commit", "-qm", "file")
    monkeypatch.chdir(lib)
    cli("exchange", "pull", "APP")
    code, _, err = cli("exchange", "readback", "APP-REQ-001", "--verify", "x")
    assert code != 0 and "no Verify lines" in err


def test_planning_note_has_receipt_without_verification_or_state_change(cli, pair, monkeypatch):
    lib, app = pair
    before = xc.states(lib)["APP-REQ-001"]
    code, out, err = cli("exchange", "respond", "APP-REQ-001", "--note-only", "--note", "Planned for 1.4")
    assert code == 0, (out, err)
    assert xc.states(lib)["APP-REQ-001"] == before
    from steward.ledger import verify
    note = next(e for e in verify(lib / "exchange/log.jsonl").entries if e.get("kind") == "note")
    assert note["note"] == "Planned for 1.4" and note["item"] == "APP-REQ-001"
    assert cli("exchange", "respond", "APP-REQ-001", "accepted", "--note", "planned")[0] != 0
    sh(lib, "git", "add", "-A")
    sh(lib, "git", "commit", "-qm", "planning note")
    monkeypatch.chdir(app)
    assert cli("exchange", "pull", "LIB")[0] == 0
    _, out, _ = cli("exchange", "status", "--format", "json")
    row = next(r for r in json.loads(out)["items"] if r["id"] == "APP-REQ-001")
    assert row["state"] == "filed" and row["observed"]["state"] == "noted" and row["observed"]["evidence"] == note["response"]
    monkeypatch.chdir(lib)
    assert cli("exchange", "respond", "APP-REQ-001", "verified", "--note", "Reproduced on tag")[0] == 0
    assert cli("exchange", "respond", "APP-REQ-001", "accepted", "--note", "Owner decision")[0] == 0
