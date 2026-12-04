"""CLI row identities and display facts for 1.1.1 cockpit clients."""

import json
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import BaseModel
from typing_extensions import TypedDict

from steward import authorize, ledger, milestones, sprint, timeline_events
from steward.models import RunSection, load_config
from test_interface_w02 import _valid
from test_v0240_timeline_events import NOW, dated_project, no_network  # noqa: F401
from test_v0270_release_readiness_a04 import by_id, readiness, sprint_file


def _json(cli, root, *args):
    code, out, err = cli(*args, "--repo", root, "--format", "json")
    assert (code, err) == (0, "")
    return _valid(json.loads(out))


@pytest.mark.parametrize("state", ["waiting", "unverified"])
def test_s111_c3_f9_approval_origins_share_nonce(cli, example, monkeypatch, state):
    nonce = "a" * 32
    monkeypatch.setattr(authorize, "pending", lambda *a, **kw: [{
        "state": state, "nonce": nonce, "action": "test action", "scope": "test",
        "expires": "2026-12-30", "path": f".steward/pending/{nonce}.json", "reason": "test reason",
    }])
    notice = next(i for i in _json(cli, example, "notifications", "--now", NOW)["items"] if i["kind"] == "approval")
    row = next(i for i in _json(cli, example, "next", "--now", NOW)["waiting_on_human"] if i["kind"] == "signature")
    assert notice["action"] == row["action"] == {"kind": "review_approval", "target": nonce}
    assert notice["item_key"] == row["item_key"] == f"approval:{nonce}"


def test_s111_c3_f10_milestone_targets_are_distinct(cli, example):
    (example / milestones.FILE).write_text(
        'schema = "steward.milestones/0.1"\n'
        '[[milestone]]\nid = "first"\ntitle = "First review"\ndue = 2026-11-28T00:00:00Z\n'
        'buffer_days = 2\ntasks = ["first-task"]\n'
        '[[milestone]]\nid = "second"\ntitle = "Second review"\ndue = 2026-11-26T00:00:00Z\n'
        'tasks = ["second-task"]\n',
        encoding="utf-8",
    )
    current = _json(cli, example, "next", "--now", NOW)["milestone"]
    notices = [i for i in _json(cli, example, "notifications", "--now", NOW)["items"] if i["kind"] == "milestone"]
    assert current["action"] == {"kind": "open_milestone", "target": "second"}
    assert current["title"] == "Second review"
    assert {i["id"]: (i["milestone_id"], i["milestone_title"], i["action"]) for i in notices} == {
        "milestone:second:late": ("second", "Second review", {"kind": "open_milestone", "target": "second"}),
        "milestone:first:at-risk": ("first", "First review", {"kind": "open_milestone", "target": "first"}),
    }


class NextEntryV1(TypedDict):
    kind: str
    id: str
    title: str
    source: str
    command: str
    time: str | None


class NextV1(BaseModel):
    waiting_on_human: list[NextEntryV1]


def test_s111_c3_f11_questions_keep_their_own_options_and_anchor(cli, example):
    cfg = load_config(example)
    handoff = cfg.session.handoff if cfg.session else f"{cfg.paths.records}/HANDOFF.md"
    (example / handoff).write_text(
        "## Open decisions\n"
        "- Publish now?\n"
        "  - Wait for review\n"
        "  - Publish tomorrow\n"
        "- Change the schedule?\n"
        "  - Keep the date\n",
        encoding="utf-8",
    )
    doc = _json(cli, example, "next", "--now", NOW)
    rows = [row for row in doc["waiting_on_human"] if row["kind"] == "decision"]
    assert [(row["question"], row["options"], row["line"]) for row in rows] == [
        ("Publish now?", ["Wait for review", "Publish tomorrow"], 2),
        ("Change the schedule?", ["Keep the date"], 5),
    ]
    for row in rows:
        assert row["action"] == {"kind": "open_decision", "target": row["id"]}
        assert row["source"] == handoff
    old = NextV1.model_validate_json(json.dumps(doc))
    assert [row for row in old.waiting_on_human if row["kind"] == "decision"] == [
        {k: row[k] for k in NextEntryV1.__required_keys__} for row in rows
    ]


def test_s111_c3_f35_run_node_names_run_and_summarizes_artifacts(cli, example):
    cfg = load_config(example)
    rel = (cfg.run or RunSection()).ledger
    runs = ledger.Ledger(example / rel, "runs", cfg.steward.repo_id)
    runs.append("started", {"run": "trial", "label": "Trial run", "inputs": {"input.tsv": "a" * 64}})
    runs.append("outcome", {"run": "trial", "status": "finished", "outputs": {
        "result.tsv": "b" * 64, "missing.tsv": None,
    }})
    runs.append("started", {"run": "next-trial", "label": "Trial run"})
    doc = _json(cli, example, "research", "map")
    node, = (n for n in doc["nodes"] if n["id"] == "run:trial")
    assert node["run_id"] == "trial" and node["state"] == "finished"
    assert node["action"] == {"kind": "open_run", "target": "trial"}
    assert node["path"] == rel
    assert node["inputs"] == ["input.tsv"]
    assert {o["path"]: o["state"] for o in node["outputs"]} == {"result.tsv": "recorded", "missing.tsv": "missing"}
    running, = (n for n in doc["nodes"] if n["id"] == "run:next-trial")
    assert running["state"] == "running" and "outputs" not in running


def test_s111_c3_f45_readiness_describes_versions_and_schema_files(cli, example, no_network):  # noqa: F811
    (example / "pyproject.toml").write_text('[project]\nname = "fixture"\nversion = "1.2.2"\n')
    tool = example / "tools/regenerate_schemas.py"
    tool.parent.mkdir(exist_ok=True)
    tool.write_text('print("schemas/a.json is out of date; run python tools/regenerate_schemas.py")\n'
                    'print("schemas/b.json is out of date; run python tools/regenerate_schemas.py")\n'
                    'print("schemas/../skills/sample.md (rule catalogue) is out of date; '
                    'run python tools/regenerate_schemas.py")\n'
                    'raise SystemExit(1)\n')
    items = by_id(readiness(cli, example, "1.2.3"))
    versions = items["versions"]
    assert {"path": "pyproject.toml", "current": "1.2.2", "expected": "1.2.3"} in versions["version_values"]
    check = items["schemas"]["schema_check"]
    assert check["current"] == "Schema check found differences"
    assert check["expected"] == "Generated schemas are current"
    assert check["exit_code"] == 1
    assert check["outdated_files"] == ["skills/sample.md", "schemas/b.json", "schemas/a.json"]
    tool.unlink()
    item = by_id(readiness(cli, example, "1.2.3"))["schemas"]
    assert item["state"] == "not applicable" and "action" not in item
    assert item["schema_check"]["exit_code"] is None


def test_s111_c3_f31_milestone_timeline_names_historical_event(cli, dated_project):  # noqa: F811
    plan = dated_project / milestones.FILE
    plan.write_text(plan.read_text().replace('title = "Preprint"', 'title = "Renamed preprint"'))
    doc = _json(cli, dated_project, "timeline", "--events", "--now", NOW)
    due = next(e for e in doc["events"] if e["id"] == "milestone:preprint")
    move = next(e for e in doc["events"] if e["kind"] == "milestone_moved")
    outcome = next(e for e in doc["events"] if e["kind"] == "milestone_outcome")
    for event, mid, title in [
        (due, "preprint", "Renamed preprint"),
        (outcome, "talk", "Lab talk"),
        (move, "preprint", "Preprint"),
    ]:
        assert event["action"] == {"kind": "open_milestone", "target": mid}
        assert (event["milestone_id"], event["milestone_title"]) == (mid, title)
    assert (move["moved_from"], move["moved_to"]) == ("2026-12-01T00:00:00Z", "2026-12-15T00:00:00Z")
    assert (outcome["outcome"], outcome["decision"]) == ("met", "2026-11-10: talk given")


@pytest.mark.parametrize("source_unreadable", [True, False])
def test_s111_c3_f32_sprint_and_task_targets_survive_source_fallback(  # noqa: F811
    cli, dated_project, monkeypatch, source_unreadable,
):
    if source_unreadable:
        read = timeline_events._read
        monkeypatch.setattr(timeline_events, "_read", lambda root, path: None if path == f"{sprint.DIR}/s1.toml"
                            else read(root, path))
    doc = _json(cli, dated_project, "timeline", "--events", "--now", NOW)
    window = next(e for e in doc["events"] if e["kind"] == "sprint")
    tasks = [e for e in doc["events"] if e["kind"] == "task"]
    assert window["sprint_id"] == "s1" and window["action"] == {"kind": "open_sprint", "target": "s1"}
    assert window["time"] == "2026-11-20T00:00:00Z"
    assert [task["task_id"] for task in tasks] == ["T2", "T1"]
    for task in tasks:
        assert task["sprint_id"] == "s1"
        assert task["action"] == {"kind": "open_sprint", "target": f"s1/{task['task_id']}"}
    assert tasks[0]["time"] == "2026-11-22T08:00:00Z"
    assert window["path"] == f"{sprint.DIR}/s1." + ("jsonl" if source_unreadable else "toml")


def test_s111_c3_f46_readiness_targets_actual_sprint_task(cli, example):
    plan = example / sprint.DIR / "s1.toml"
    plan.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    plan.write_text(sprint_file((now - timedelta(days=1)).isoformat(), (now + timedelta(days=1)).isoformat()))
    cfg = load_config(example)
    led = sprint.led(example, "s1", cfg.steward.repo_id)

    quiet = by_id(readiness(cli, example, "1.2.3"))["sprints"]
    assert quiet["action"] == {"kind": "open_sprint", "target": "s1"}
    assert quiet["sprint_id"] == "s1" and "task_id" not in quiet
    led.append("opened", {"tasks": ["T1"]})
    led.append("state", {"task": "T1", "state": "running"})
    busy = by_id(readiness(cli, example, "1.2.3"))["sprints"]
    assert busy["action"] == {"kind": "open_sprint", "target": "s1/T1"}
    assert (busy["sprint_id"], busy["task_id"]) == ("s1", "T1")
