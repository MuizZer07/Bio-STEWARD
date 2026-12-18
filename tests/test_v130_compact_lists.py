"""1.3 (T3, DESIGN_token_optimization_v1.3 §3, §5 Q1, §6.1): compact forms of the lists that grow with a project.

`sprint list --summary`, `notifications --summary`, `timeline --summary` and `next --brief`, on a busy fixture (many
closed sprints, failed and refused tasks, many notifications and milestones). Each invariant of DESIGN_v0.5 §4 that
applies is tested: no item that needs action is dropped or cut (A2), the counts equal the full form's (A1), the exit
codes are equal (A3), `--format json` is exclusive with the compact form (as with `check --summary`), and the
compact text is at most 40 % of the full text.
"""

import datetime as dt
import json
import re
from collections import Counter

import pytest

from steward import ledger
from steward.cockpit import needs_action
from steward.milestones import IN_VIEW
from steward.models import load_config
from steward.sprint_history import ATTENTION

from test_cockpit_w03 import NOW, _no_network, commit, needs_git, project  # noqa: F401 (the `project` fixture)

SPRINT = '''schema = "steward.sprint/0.1"
[sprint]
id = "{sid}"
window = {{ start = {start}, end = {end} }}
{dispatch}
[[task]]
id = "T1"
title = "build the {sid} table"
command = "true"
done = ["true"]

[[task]]
id = "T2"
title = "check the {sid} table"
command = "true"
done = ["true"]

[[task]]
id = "T3"
title = "write the {sid} note"
command = "true"
after = ["T1"]
done = ["true"]
'''

CLOSED = 30  # closed sprints with nothing waiting


def _sprint(root, sid, start, end, events, dispatch="auto", at="2026-11-26T12:00:00Z"):
    from steward import sprint as sp

    path = sp.path(root, sid)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SPRINT.format(sid=sid, start=start, end=end, dispatch=f'dispatch = "{dispatch}"'), encoding="utf-8")
    saved = ledger._now
    ledger._now = lambda: at
    try:
        log = sp.led(root, sid, load_config(root).steward.repo_id)
        log.append("opened", {"tasks": ["T1", "T2", "T3"]})
        for kind, fields in events:
            log.append(kind, fields)
    finally:
        ledger._now = saved


def _done(*tasks):
    return [("state", {"task": t, "state": "done", "accepted": True, "by": "master"}) for t in tasks]


def _milestone(mid, due, *, buffer=0, tasks=("PRJ-001",), outcome=None, **extra):
    text = (f'\n[[milestone]]\nid = "{mid}"\ntitle = "{mid} goal"\ndue = {due}\nbuffer_days = {buffer}\n'
            f'tasks = {json.dumps(list(tasks))}\n')
    text += "".join(f"{k} = {json.dumps(v)}\n" for k, v in extra.items())
    if outcome:
        text += f'outcome = {{ state = "{outcome}", decision = "DECISIONS 2026-11-01" }}\n'
    return text


def _notice(root, code, version, day):
    from steward import exchange as xc

    notice = {"schema": "steward.exchange/1", "id": f"STW-REL-{version.replace('.', '')}", "kind": "release",
              "from": "STW", "to": code, "title": f"Release v{version}", "filed": dt.date(2026, 11, day),
              "version": version, "tag": f"v{version}"}
    saved = ledger._now
    ledger._now = lambda: f"2026-11-{day:02d}T00:00:00Z"
    try:
        xc.receive(root, "fixture", code, xc.render(notice, "Notes.\n").encode(), {"from": "file"})
    finally:
        ledger._now = saved


@pytest.fixture
def busy(project):  # noqa: F811
    """A project with a history: closed sprints, failed and refused tasks, many notifications and milestones."""
    root = project
    with (root / "steward.toml").open("a", encoding="utf-8") as f:
        f.write('\n[exchange]\ncode = "PRJ"\n')
    for i in range(CLOSED):  # closed sprints whose work is finished and accepted
        day = 1 + i % 25
        _sprint(root, f"c{i:02d}", f"2026-10-{day:02d}T09:00:00Z", f"2026-10-{day:02d}T17:00:00Z",
                [*_done("T1", "T2", "T3"), ("closed", {})], at=f"2026-11-{1 + i % 25:02d}T12:00:00Z")
    # closed, but a task failed, was refused or waits for review: never folded
    _sprint(root, "f-failed", "2026-11-02T09:00:00Z", "2026-11-02T17:00:00Z",
            [*_done("T1", "T3"), ("state", {"task": "T2", "state": "failed", "note": "exit 1"}), ("closed", {})])
    _sprint(root, "f-refused", "2026-11-03T09:00:00Z", "2026-11-03T17:00:00Z",
            [*_done("T1", "T3"), ("state", {"task": "T2", "state": "refused", "note": "policy"}), ("closed", {})])
    _sprint(root, "f-review", "2026-11-04T09:00:00Z", "2026-11-04T17:00:00Z",
            [*_done("T2", "T3"), ("state", {"task": "T1", "state": "review", "review": "b.md"}), ("closed", {})])
    # open: a failed task, a running one and one that waits for an order
    _sprint(root, "live", "2026-11-26T00:00:00Z", "2026-11-30T00:00:00Z",
            [("state", {"task": "T2", "state": "failed", "note": "exit 2"}),
             ("state", {"task": "T1", "state": "done", "accepted": True, "by": "master"})], dispatch="order")
    ms = ['schema = "steward.milestones/0.1"\n',
          _milestone("preprint", "2026-12-03T00:00:00Z", buffer=7, needs=["spend"]),
          _milestone("late-one", "2026-11-20T00:00:00Z"),
          _milestone("record-me", "2026-11-21T00:00:00Z", tasks=["PRJ-002"])]
    ms += [_milestone(f"risk{i}", f"2026-12-0{2 + i}T00:00:00Z", buffer=10) for i in range(4)]
    ms += [_milestone(f"met{i:02d}", f"2026-{1 + i % 10:02d}-15T00:00:00Z", outcome="met") for i in range(12)]
    ms += [_milestone(f"dropped{i}", f"2026-0{1 + i}-20T00:00:00Z", outcome="dropped") for i in range(3)]
    ms += [_milestone(f"moved{i}", f"2026-0{4 + i}-20T00:00:00Z", outcome="moved") for i in range(2)]
    ms += [_milestone(f"later{i}", f"2027-0{1 + i}-15T00:00:00Z") for i in range(6)]
    ms += [_milestone(f"ready{i}", f"2027-0{7 + i}-15T00:00:00Z", tasks=["PRJ-002"]) for i in range(2)]
    (root / "development/milestones.toml").write_text("".join(ms), encoding="utf-8")
    (root / "exchange/inbox").mkdir(parents=True, exist_ok=True)
    for n in range(8):  # newer CLI releases: one line in the compact feed, naming each
        _notice(root, "PRJ", f"99.0.{n}", 10 + n)
    commit(root, "busy history", 0)
    return root


def _run(cli, *argv):
    code, out, err = cli(*argv, "--now", NOW) if argv[0] in ("next", "notifications", "timeline") else cli(*argv)
    return code, out, err


def _json(cli, *argv):
    code, out, err = _run(cli, *argv, "--format", "json")
    assert code == 0, err
    return json.loads(out)


def _small(summary, full):
    assert len(summary.encode()) <= 0.4 * len(full.encode()), (len(summary.encode()), len(full.encode()))


# ---------------------------------------------------------------- sprint list --summary
@needs_git
def test_sprint_list_summary_keeps_every_sprint_that_needs_attention(cli, busy):
    doc = _json(cli, "sprint", "list")
    code_full, full, _ = _run(cli, "sprint", "list")
    code, text, err = _run(cli, "sprint", "list", "--summary")
    assert (code, err) == (code_full, "") and code == 0                                  # A3
    rows = doc["sprints"]
    attention = [r for r in rows if not r.get("closed") or any(r["state_counts"].get(s) for s in ATTENTION)]
    assert {r["id"] for r in attention} == {"live", "f-failed", "f-refused", "f-review"}
    shown = [l.split()[0] for l in text.splitlines() if re.match(r"^\S+  \d{4}-", l)]
    assert shown == [r["id"] for r in attention]                                         # A2, newest first
    for r in attention:  # each in full: the same lines as the full form
        block = full.split(f"{r['id']}  ", 1)[1].split("\n")[:4]
        assert "\n".join(block) in text
    closed = sum(1 for r in rows if r.get("closed"))
    assert f"Sprints ({len(rows)}): {len(rows) - closed} open, {closed} closed" in text  # A1
    folded = [r["id"] for r in rows if r not in attention]
    assert len(folded) == CLOSED
    assert f"Closed with nothing waiting ({CLOSED}): newest {', '.join(folded[:3])}" in text
    assert text.rstrip().endswith("all: steward sprint list")
    _small(text, full)


def test_sprint_list_summary_without_sprints(cli, example):
    assert cli("sprint", "list", "--repo", example, "--summary")[:2] == (0, "No sprints recorded.\n")


# ---------------------------------------------------------------- notifications --summary
@needs_git
def test_notifications_summary_keeps_every_row_that_needs_action(cli, busy, monkeypatch):
    _no_network(monkeypatch)
    items = _json(cli, "notifications")["items"]
    code_full, full, _ = _run(cli, "notifications")
    code, text, err = _run(cli, "notifications", "--summary")
    assert (code, err) == (code_full, "") and code == 0                                  # A3
    act = [i for i in items if needs_action(i)]
    kinds = Counter(i["kind"] for i in items)
    assert kinds["upgrade"] == 8 and kinds["milestone"] >= 6
    assert {"approval", "task_failed", "task_waiting"} <= {i["kind"] for i in act}
    assert any(i["id"].endswith(":late") for i in act)                                  # an overdue milestone stays
    rows = [l for l in text.splitlines() if l.startswith("  ")]
    upgrades = [i for i in act if i["kind"] == "upgrade"]
    others = [i for i in act if i["kind"] != "upgrade"]
    assert [r for r in rows if r[4:17].strip() != "upgrade"] == [
        f"  {'!' if i['urgent'] else ' '} {i['kind']:<13} {i['title']} -> {i['command']}" for i in others]  # A2
    shared = [r for r in rows if r[4:17].strip() == "upgrade"]  # one action, one line naming every notice
    assert len(shared) == 1 and shared[0].endswith("-> steward exchange status")
    assert f"{len(upgrades)} releases newer than this CLI: " in shared[0]
    assert all(i["id"].split(":", 1)[1] in shared[0] for i in upgrades) and len(upgrades) == 8
    assert f"Notifications ({len(items)}, {len(act)} need action, newest first)" in text  # A1
    folded = Counter(i["kind"] for i in items if not needs_action(i))
    assert folded == {"milestone": 5}  # the milestones at risk; `timeline --summary` lists each
    line = next(l for l in text.splitlines() if l.startswith("Not shown ("))
    assert line == "Not shown (5): 5 milestone (steward timeline --summary)"
    assert "all: steward notifications" in text
    _small(text, full)


def test_every_urgent_notification_needs_action():
    from steward.cockpit import URGENT

    for kind in URGENT:
        assert needs_action({"kind": kind, "id": f"{kind}:x", "urgent": True})
    assert needs_action({"kind": "upgrade", "id": "upgrade:x", "urgent": False})
    assert not needs_action({"kind": "milestone", "id": "milestone:m:at-risk", "urgent": False})
    assert needs_action({"kind": "milestone", "id": "milestone:m:late", "urgent": False})


# ---------------------------------------------------------------- timeline --summary
@needs_git
def test_timeline_summary_keeps_overdue_at_risk_and_the_next_due(cli, busy):
    rows = _json(cli, "timeline")["milestones"]
    code_full, full, _ = _run(cli, "timeline")
    code, text, err = _run(cli, "timeline", "--summary")
    assert (code, err) == (code_full, "") and code == 0                                  # A3
    states = Counter(r["state"] for r in rows)
    assert states["late"] == 1 and states["at risk"] == 5 and states["met"] == 12 and states["due (record its outcome)"] == 1
    upcoming = [r for r in rows if "outcome" not in r and r["state"] not in IN_VIEW]
    keep = {r["id"] for r in rows if r["state"] in IN_VIEW} | {upcoming[0]["id"]}
    assert upcoming[0]["id"] == "later0"
    shown = [m.group(1) for m in (re.search(r" (\S+): \1 goal ", l) for l in text.splitlines()) if m]
    assert set(shown) == keep and len(shown) == len(keep)                               # A2
    blocks = {}  # each milestone of the full form: its headline and its progress lines
    for line in full.splitlines():
        m = re.search(r" (\S+): \1 goal ", line)
        if m:
            blocks[m.group(1)] = [line]
        elif line.startswith("          ") and blocks:
            blocks[list(blocks)[-1]].append(line)
    for mid in keep:  # each in full, exactly as the full form prints it
        assert "\n".join(blocks[mid]) in text
    head = text.splitlines()[0]
    assert head.startswith(f"Milestones ({len(rows)}): ")                               # A1
    assert dict((k, int(n)) for n, k in re.findall(r"(\d+) ([a-z ()]+?)(?:,|$)", head.split(": ", 1)[1])) == states
    rest = Counter(r["state"] for r in rows if r["id"] not in keep)
    line = next(l for l in text.splitlines() if l.startswith("Not shown ("))
    assert dict((k, int(n)) for n, k in re.findall(r"(\d+) ([a-z ()]+?)(?:,|$)", line.split(": ", 1)[1])) == rest
    assert "all: steward timeline" in text
    _small(text, full)


def test_timeline_summary_ties_on_the_next_due_and_without_milestones(cli, example):
    assert cli("timeline", "--repo", example, "--summary")[1] == cli("timeline", "--repo", example)[1]
    (example / "development").mkdir(exist_ok=True)
    (example / "development/milestones.toml").write_text(
        'schema = "steward.milestones/0.1"\n' + _milestone("a", "2027-03-01T00:00:00Z", tasks=[])
        + _milestone("b", "2027-03-01T01:00:00+01:00", tasks=[]) + _milestone("c", "2027-04-01T00:00:00Z", tasks=[]),
        encoding="utf-8")
    code, text, _ = cli("timeline", "--repo", example, "--summary", "--now", "2026-11-27T00:00:00Z")
    assert code == 0 and " a: " in text and " b: " in text and " c: " not in text  # the same instant: both next


# ---------------------------------------------------------------- next --brief
@needs_git
def test_next_brief_counts_each_section_and_keeps_what_waits_on_you(cli, busy, monkeypatch):
    _no_network(monkeypatch)
    doc = _json(cli, "next")
    code_full, full, _ = _run(cli, "next")
    code, text, err = _run(cli, "next", "--brief")
    assert (code, err) == (code_full, "") and code == 0                                  # A3
    first = text.splitlines()[0]
    counts = [(len(doc['since']), "since last handoff"), (len(doc['waiting_on_human']), "waiting on you"),
              (len(doc['waiting_on_agents']), "waiting on agents"),
              (len(doc['milestone']['blockers']), "blocking the milestone"), (doc['tidy']['total'], "to tidy")]
    assert first == "Open: " + ", ".join(f"{n} {name}" for n, name in counts if n)     # A1, zero counts left out
    for row in doc["waiting_on_human"]:                                                 # A2
        assert f"  {row['kind']:<12} {row['title']}" in text
    assert f"Waiting on you ({len(doc['waiting_on_human'])})" in text
    _small(text, full)


def test_next_brief_on_a_quiet_project_leaves_out_empty_sections():
    # 1.3 sprint 3 (lever 1): nothing open -> one Open line, no empty sections, no archiving notice
    from steward.cockpit import render_next

    doc = {"resume": None, "milestone": None, "waiting_on_human": [], "waiting_on_agents": [], "since": [],
           "tidy": {"counts": {}, "total": 0, "command": "steward tidy"}, "notes": []}
    assert render_next(doc, brief=True).splitlines() == [
        "Open: nothing waiting, nothing to tidy",
        "Where you left off: no session handoff (steward session close writes one)",
        "Next milestone: none open (development/milestones.toml)"]
    full = render_next(doc)
    assert "Waiting on you (0): nothing" in full and "Needs tidying (0): nothing" in full  # the full form is unchanged


@needs_git
def test_next_never_cuts_what_waits_on_you(cli, project):  # noqa: F811
    decisions = "".join(f"- D{i:02d}: decide question {i}?\n" for i in range(40))
    handoff = project / "development/HANDOFF.md"
    handoff.write_text(handoff.read_text().replace("- P4: drop cohort C?\n", decisions), encoding="utf-8")
    commit(project, "forty open decisions", 0)
    doc = _json(cli, "next")
    assert len(doc["waiting_on_human"]) == 41  # 40 decisions and the signature
    for argv in (("next", "--brief"), ("next",)):
        _, text, _ = _run(cli, *argv)
        for row in doc["waiting_on_human"]:
            assert row["title"] in text
        section = text.split("Waiting on you", 1)[1].split("Waiting on agents", 1)[0]
        assert "more" not in section


# ---------------------------------------------------------------- the usage rules (as `check --summary`)
@pytest.mark.parametrize("argv", [("sprint", "list", "--summary", "--format", "json"),
                                  ("notifications", "--summary", "--format", "json"),
                                  ("timeline", "--summary", "--format", "json"),
                                  ("timeline", "--summary", "--json"),
                                  ("timeline", "--summary", "--events")])
def test_summary_is_a_text_form(cli, example, argv):
    code, out, err = cli(*argv, "--repo", example)
    assert (code, out) == (64, "") and "--summary" in err


def test_exit_codes_equal_on_errors(cli, example):
    (example / "development").mkdir(exist_ok=True)
    (example / "development/milestones.toml").write_text('schema = "steward.milestones/0.1"\n[[milestone]]\nid = "x"\n')
    assert cli("timeline", "--repo", example)[0] == cli("timeline", "--repo", example, "--summary")[0] == 65
    (example / "development/sprints").mkdir(parents=True)
    (example / "development/sprints/bad.toml").write_text("schema = 1\n")
    assert cli("sprint", "list", "--repo", example)[0] == cli("sprint", "list", "--repo", example, "--summary")[0] == 65
    assert (cli("notifications", "--repo", example, "--days", "0")[0]
            == cli("notifications", "--repo", example, "--days", "0", "--summary")[0] == 64)
