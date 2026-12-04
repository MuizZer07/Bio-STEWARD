"""Reply choices match the exchange commands on synthetic records."""

import os
from datetime import date, datetime, timezone
from subprocess import CompletedProcess

from steward import exchange as xc
from steward.fsutil import git_run

from test_stw068_b1 import NOW, PEER, PROJECT, _document, _message, cockpit_repo  # noqa: F401


def _status(cli, root):
    return {row["id"]: row for row in _document(cli, root, "exchange", "status")["items"]}


def _advance(cli, root, iid, *states):
    for state in states:
        code, _, err = cli("exchange", "state", iid, state, "--note", "Recorded the result.", "--repo", root)
        assert code == 0, err


def test_stw068_c2_offered_states_are_accepted(cli, cockpit_repo, monkeypatch):
    root = cockpit_repo
    tag = "v1.2.3"
    real_git = git_run

    def git_with_release(root, *args, **kwargs):
        if args == ("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}"):
            return real_git(root, "rev-parse", "--verify", "--quiet", "HEAD", **kwargs)
        if args == ("for-each-ref", "--format=%(refname:strip=2)", "refs/tags"):
            return CompletedProcess(args, 0, f"{tag}\n", "")
        return real_git(root, *args, **kwargs)

    monkeypatch.setattr("steward.fsutil.git_run", git_with_release)
    cases = [
        ("request", ("acknowledged", "verified", "accepted", "declined"), {"closed"}),
        ("request", ("acknowledged", "verified", "accepted", "deferred"), {"accepted", "declined", "shipped", "deferred", "withdrawn"}),
        ("request", ("acknowledged", "verified"), {"accepted", "declined", "deferred", "merged", "withdrawn"}),
        ("request", ("acknowledged",), {"verified", "not-reproduced", "merged", "withdrawn"}),
        ("request", (), {"filed", "acknowledged"}),
        ("response", ("acknowledged",), set()),
        ("release", ("acknowledged",), {"adopted", "declined"}),
    ]
    number = 0
    for kind, history, expected in cases:
        fixtures = []
        for _ in range(max(1, len(expected))):
            number += 1
            if kind == "release":
                iid = f"{PEER}-REL-{number:03d}"
                fields = {"schema": "steward.exchange/1", "id": iid, "kind": kind, "from": PEER, "to": PROJECT,
                          "title": "Release notice", "filed": date.fromisoformat("2026-11-30"),
                          "version": "1.2.3", "tag": tag}
                (root / "exchange/inbox" / f"{iid}.md").write_text(xc.render(fields, "Release notes."))
            else:
                iid = _message(root, number, "2026-11-30", kind)
            _advance(cli, root, iid, *history)
            fixtures.append(iid)
        rows = _status(cli, root)
        options = rows[fixtures[-1]]["reply_options"]
        assert {opt["state"] for opt in options} == expected
        if not options:
            continue
        for iid, option in zip(fixtures, options, strict=True):
            state = option["state"]
            assert rows[iid]["reply_options"] == options
            assert option["note_required"] == (state in xc.NEEDS_NOTE)
            assert bool(option["hint"]) == option["note_required"]
            if state == "shipped":
                assert option["label"] == "Shipped in a release"
                assert "Start with" in option["hint"] and "tag" in option["hint"]
                note = f"{tag}: Updated the report."
            else:
                note = "Recorded the result." if option["note_required"] else ""
            code, _, err = cli("exchange", "respond", iid, state, "--note", note, "--repo", root)
            assert code == 0, err


def test_stw068_c2_options_on_exchange_rows(cli, cockpit_repo):
    root = cockpit_repo
    handoff = root / "development/HANDOFF.md"
    handoff.write_text("# Handoff\n")
    handoff_time = datetime(2026, 11, 28, tzinfo=timezone.utc).timestamp()
    os.utime(handoff, (handoff_time, handoff_time))
    active = _message(root, 2, "2026-11-30")
    settled = _message(root, 1, "2026-11-29")
    _advance(cli, root, active, "acknowledged")
    _advance(cli, root, settled, "filed", "closed")
    rows = _status(cli, root)
    expected = rows[active]["reply_options"]
    assert rows[settled]["reply_options"] == []
    assert {opt["state"]: opt["label"] for opt in expected}["not-reproduced"] == "Not reproduced"
    assert {opt["state"]: opt["label"] for opt in expected}["merged"] == "Merged"
    next_doc = _document(cli, root, "next", "--now", NOW)
    notifications = _document(cli, root, "notifications", "--now", NOW)["items"]
    for group in ("since", "waiting_on_human"):
        assert next(row for row in next_doc[group] if row["id"] == active)["reply_options"] == expected
    assert next(row for row in next_doc["since"] if row["id"] == settled)["reply_options"] == []
    assert next(row for row in notifications if row["id"] == f"exchange:{active}")["reply_options"] == expected
    code, _, err = cli("exchange", "respond", active, "merged", "--note", "Included in this change.", "--repo", root)
    assert code == 0, err
    sent = [row for row in _status(cli, root).values() if row["place"] == "responses"]
    assert len(sent) == 1 and sent[0]["reply_options"] == []


def test_stw068_c2_shipped_requires_an_existing_tag(cli, cockpit_repo):
    root = cockpit_repo
    iid = _message(root, 1, "2026-11-30")
    _advance(cli, root, iid, "acknowledged", "verified", "accepted")
    assert {opt["state"] for opt in _status(cli, root)[iid]["reply_options"]} == {"deferred", "declined", "withdrawn"}
    code, _, err = cli("exchange", "respond", iid, "shipped", "--note", "v1.2.3: Updated the report.", "--repo", root)
    assert code != 0 and "is not a tag here" in err
