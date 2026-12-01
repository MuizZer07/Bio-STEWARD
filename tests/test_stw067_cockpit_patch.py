"""CLI regressions for the cockpit patch."""

import datetime as dt
import json
import shutil

import pytest

from steward import authorize as az
from steward import cockpit, exchange, ledger, milestones, sprint
from steward.models import load_config

from test_authorize import expires, keygen, repo as auth_repo, sh  # noqa: F401
from test_v090_exchange import _repo

NOW = cockpit.parse_now("2026-11-30T12:00:00Z")
PEER = "FIX"
LOCAL = "LOC"
TERM = "FixtureRestrictedWord"


def cli_json(cli, *args):
    code, out, err = cli(*args, "--format", "json")
    assert code == 0, err
    return json.loads(out)


@pytest.mark.parametrize("internal", ["2026-12-01T00:00:00Z", None])
def test_stw067_a1_milestone_time_is_stable_and_late_changes_item(example, monkeypatch, internal):
    due = "2026-12-02T00:00:00Z"

    def timeline(root, cfg, now):
        return [{"id": "review", "title": "Review", "internal": internal, "due": due,
                 "state": "at risk" if now < cockpit.parse_now(due) else "late", "open_work": 8}]

    monkeypatch.setattr(milestones, "timeline", timeline)
    cfg = load_config(example)
    first = cockpit.notifications(example, cfg, NOW)["items"]
    again = cockpit.notifications(example, cfg, NOW + dt.timedelta(minutes=1))["items"]
    assert first == again
    assert first[0]["time"] == internal
    late = cockpit.notifications(example, cfg, NOW + dt.timedelta(days=2))["items"]
    assert late[0]["id"] != first[0]["id"]
    assert "is late" in late[0]["title"]
    assert late[0]["time"] == due


@pytest.mark.parametrize("outcome", ["accepted", "closed"])
def test_stw067_a4_recorded_sprint_outcome_clears_human_wait(cli, example, outcome):
    sh(example, "git", "init", "-q", "-b", "main")
    sh(example, "git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
       "commit", "--allow-empty", "-qm", "main")
    sh(example, "git", "switch", "-qc", "sprint/example/work")
    sh(example, "git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
       "commit", "--allow-empty", "-qm", "task output")
    sh(example, "git", "switch", "-q", "main")
    (example / sprint.DIR).mkdir(exist_ok=True)
    (example / sprint.DIR / "example.toml").write_text('''schema = "steward.sprint/0.1"
[sprint]
id = "example"
window = { start = 2026-11-29T00:00:00Z, end = 2026-12-01T00:00:00Z }

[[task]]
id = "work"
title = "Review output"
command = "true"
done = ["true"]
''', encoding="utf-8")
    lg = sprint.led(example, "example", load_config(example).steward.repo_id)
    state = {"task": "work", "state": "done", "branch": "sprint/example/work"}
    lg.append("state", state)
    before = cli_json(cli, "next", "--repo", example, "--now", cockpit.iso(NOW))
    assert any(row["id"] == "example/work" for row in before["waiting_on_human"])
    if outcome == "accepted":
        lg.append("state", {**state, "accepted": True})
    else:
        lg.append("closed", {"by": "human"})
    after = cli_json(cli, "next", "--repo", example, "--now", cockpit.iso(NOW))
    assert all(row["id"] != "example/work" for row in after["waiting_on_human"])


@pytest.fixture
def exchange_pair(cli, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    peer = _repo(cli, tmp_path / "peer", PEER)
    local = _repo(cli, tmp_path / "local", LOCAL, f'peers = {{ {PEER} = "../peer" }}\n')
    return local, peer


def receive_item(root, kind, number, title, filed):
    iid = f"{PEER}-{exchange.KINDS[kind]}-{number:03d}"
    fields = {"schema": "steward.exchange/1", "id": iid, "kind": kind, "from": PEER, "to": LOCAL,
              "title": title, "filed": filed}
    if kind == "response":
        fields["responds_to"] = f"{LOCAL}-REQ-001"
    data = exchange.render(fields, "Details.\n").encode()
    exchange.receive(root, load_config(root).steward.repo_id, LOCAL, data, {"from": PEER})
    return iid


def test_stw067_a5_tidy_names_peer_count_and_item_details(cli, exchange_pair):
    local, peer = exchange_pair
    message_data = [("request", "New request", "2026-11-30"), ("defect", "Older issue", "2026-11-29")]
    for kind, title, filed in message_data:
        code, _, err = cli("exchange", "new", kind, "--to", LOCAL, "--title", title, "--repo", peer)
        assert code == 0, err
        outbox_item = next((peer / "exchange/outbox").glob(f"*-{exchange.KINDS[kind]}-*.md"))
        text = outbox_item.read_text()
        today = dt.date.today().isoformat()
        outbox_item.write_text(text.replace(f"filed = {today}", f"filed = {filed}"))
    sh(peer, "git", "add", "exchange")
    sh(peer, "git", "commit", "-qm", "file messages")
    doc = cli_json(cli, "tidy", "--repo", local, "--now", cockpit.iso(NOW))
    rows = [row for row in doc["items"] if row["kind"] == "exchange"]
    assert len(rows) == 2
    for row, (kind, title, _) in zip(rows, message_data, strict=True):
        iid = f"{PEER}-{exchange.KINDS[kind]}-001"
        assert row["subject"] == f"2 messages from {PEER} not pulled yet"
        assert all(value in row["message"] for value in (iid, kind, title))


def test_stw067_a6_only_recent_routine_responses_notify(cli, exchange_pair, monkeypatch):
    local, _ = exchange_pair
    filed = NOW.date() - dt.timedelta(days=40)

    def received(days_ago, kind, number, title):
        stamp = cockpit.iso(NOW - dt.timedelta(days=days_ago))
        monkeypatch.setattr(ledger, "_now", lambda: stamp)
        return receive_item(local, kind, number, title, filed)

    defect = received(31, "defect", 1, "Old defect")
    request = received(30, "request", 1, "Old request")
    old = received(14, "response", 2, "Old reply")
    fresh = received(13, "response", 1, "Recent reply")
    doc = cli_json(cli, "notifications", "--repo", local, "--now", cockpit.iso(NOW), "--days", "90")
    ids = [row["id"] for row in doc["items"] if row["kind"] == "exchange"]
    assert ids == [f"exchange:{iid}" for iid in (fresh, request, defect)]
    assert (local / "exchange/inbox" / f"{old}.md").is_file()


@pytest.mark.skipif(not (shutil.which("git") and shutil.which("ssh-keygen")), reason="needs git and ssh-keygen")
@pytest.mark.parametrize(("tag_kind", "reason"), [
    ("unsigned", "signature: the tag is not signed"),
    ("allowed", None),
    ("wrong_key", "signature: missing, invalid, or not from a pinned signer"),
    ("different_payload", "payload: the tag payload differs from the pending file"),
])
def test_stw067_a7_queue_verifies_tag_and_routes_action(cli, auth_repo, monkeypatch, tag_kind, reason):
    code, out, err = cli("authorize", "prepare", "amend", "--object", "approve.txt", "--expires", expires())
    assert code == 0, err
    nonce = out.split("authorize sign ")[1].strip()
    tag = f"steward/auth/{nonce}"
    pending_file = auth_repo / ".steward/pending" / f"{nonce}.txt"
    tag_message = pending_file
    if tag_kind == "different_payload":
        tag_message = auth_repo.parent / "different.txt"
        tag_message.write_bytes(pending_file.read_bytes() + b"\n")
    if tag_kind == "wrong_key":
        key = auth_repo.parent / "other"
        keygen(key)
        sh(auth_repo, "git", "config", "user.signingkey", str(key))
    tag_options = ("-a",) if tag_kind == "unsigned" else ("-s", "--cleanup=verbatim")
    sh(auth_repo, "git", *az.signing_config(), "tag", *tag_options, tag, "-F", str(tag_message))
    doc = cli_json(cli, "authorize", "pending")
    item, = doc["items"]
    assert item["state"] == ("unverified" if reason else "signed")
    assert item.get("reason") == reason
    assert doc["waiting"] == int(reason is not None)
    assert item["sign_argv"] is None and item["sign_command"] is None
    due = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=2)).isoformat()
    (auth_repo / milestones.FILE).write_text(f'''schema = "steward.milestones/0.1"

[[milestone]]
id = "review"
title = "Review"
due = {due}
needs = ["amend"]
''', encoding="utf-8")

    def unexpected_sign(*args, **kwargs):
        pytest.fail("an existing authorization tag reached signing")

    monkeypatch.setattr(az, "sign", unexpected_sign)
    code, out, err = cli("authorize", "sign-pending", "--yes")
    assert code == 0, err
    text_code, text_out, text_err = cli("authorize", "pending")
    assert text_code == 0, text_err
    if reason:
        assert reason in out and "unverified" in out
        assert reason in text_out and "1 waiting (1 unverified)" in text_out
        assert "sign-pending" not in text_out
    audit = cli_json(cli, "audit", "progress")
    waiting = audit["pending"]["signatures_waiting"]
    assert len(waiting) == int(reason is not None)
    if reason:
        assert reason in waiting[0]
    timeline = cli_json(cli, "timeline")
    signatures = timeline["milestones"][0]["progress"]["signatures"]
    assert signatures["waiting"] == (["amend"] if reason else [])
    assert signatures.get("unverified", []) == signatures["waiting"]
    for command, field in (("next", "waiting_on_human"), ("notifications", "items")):
        rows = cli_json(cli, command)[field]
        matching = [row for row in rows if nonce in row["id"]]
        assert bool(matching) == bool(reason)
        if reason:
            row, = matching
            assert reason in row["title"]
            assert row["command"] == "steward authorize pending"


@pytest.mark.parametrize("title", [f"{TERM} in the title", "Clean peer title"])
def test_stw067_a8_respond_uses_item_id_as_title(cli, exchange_pair, title):
    local, _ = exchange_pair
    iid = receive_item(local, "request", 1, title, NOW.date())
    configure_term_list(local)
    code, _, err = cli("exchange", "respond", iid, "verified", "--note", "Reproduced", "--repo", local)
    assert code == 0, err
    response, = (local / "exchange/responses").glob("*.md")
    assert exchange.parse(response.read_text())[0]["title"] == f"Re: {iid}"
    assert exchange.current(exchange.states(local)[iid]) == "verified"


def configure_term_list(root, term=TERM):
    with (root / "steward.toml").open("a", encoding="utf-8") as f:
        f.write('\n[privacy]\ndenylist_file = "development/fixture-terms.txt"\n')
    (root / "development/fixture-terms.txt").write_text(term + "\n", encoding="utf-8")


@pytest.mark.parametrize(("term", "field"), [(TERM, "note"), ("Re:", "title")])
def test_stw067_a8_respond_names_blocked_field_without_the_term(cli, exchange_pair, term, field):
    local, _ = exchange_pair
    iid = receive_item(local, "request", 1, "Clean peer title", NOW.date())
    configure_term_list(local, term)
    # A heading in the note is still note text when the rendered response is scanned.
    note = f"Received\n\n## Answers\n{TERM}" if field == "note" else "Received"
    before = exchange.states(local)[iid]
    code, _, err = cli("exchange", "respond", iid, "verified", "--note", note, "--repo", local)
    assert code != 0
    assert "outgoing item refused" in err and f"{field} (" in err and term not in err
    assert not list((local / "exchange/responses").glob("*.md"))
    assert exchange.states(local)[iid] == before
