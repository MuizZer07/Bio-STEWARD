"""1.3 (T5): ccusage's useful reports in `steward tokens trend` and `tokens report`, in our own code.

`--by week`, `month`, `model` and `session`; the cache share (cache reads / all input, null where a log does not record
cache reads); the tokens per accepted task (observed tokens / the sprint tasks the master accepted after review), with
the previous period of equal length for a day, week or month; and the headline above the text and the chart. Synthetic
agent logs and a sprint ledger; nothing reads the network.
"""

import hashlib
import json
from datetime import datetime, timezone

import pytest

from test_interface_w02 import _valid
from test_tokens import jsonl
from test_v0240_timeline_events import no_network  # noqa: F401

REPO_ID = "123e4567-e89b-42d3-a456-426614174000"
SPRINT = "2026-11-30-s1"


def _claude(msg_id, session, model, when, fresh, output, read=None, write=None):
    usage = {"input_tokens": fresh, "output_tokens": output}
    if read is not None:
        usage |= {"cache_read_input_tokens": read, "cache_creation_input_tokens": write or 0}
    return {"type": "assistant", "sessionId": session, "timestamp": when,
            "message": {"id": msg_id, "model": model, "usage": usage}}


def _codex(when):
    usage = {"input_tokens": 12, "cached_input_tokens": 2, "output_tokens": 5, "reasoning_output_tokens": 2,
             "total_tokens": 17}
    return [{"type": "session_meta", "payload": {"id": "session-codex"}},
            {"type": "turn_context", "payload": {"model": "codex-test"}},
            {"type": "event_msg", "timestamp": when, "payload": {"type": "token_count", "info": {
                "last_token_usage": usage, "total_token_usage": usage}}}]


def _sprint(root, accepted=True):
    """T1 (Claude) works on 2026-11-30 and is accepted the same day (ISO week 49, November); T2 (Codex) works on
    2026-12-01 and is accepted on 2026-12-08 (week 50, December); T3 (Claude) works on 2026-12-08 and is done by its
    checks alone, without review, so it is not an accepted task."""
    from steward import ledger

    lg = ledger.Ledger(root / f"development/sprints/{SPRINT}.jsonl", "sprint", REPO_ID, base=root)
    lg.append("opened", {"sprint": SPRINT, "tasks": ["T1", "T2", "T3"], "time": "2026-11-30T09:00:00Z"})
    for task, agent, start, review, done in (
            ("T1", "claude-code", "2026-11-30T10:00:00Z", "2026-11-30T11:00:00Z", "2026-11-30T12:00:00Z"),
            ("T2", "codex", "2026-12-01T10:00:00Z", "2026-12-01T11:00:00Z", "2026-12-08T09:00:00Z")):
        lg.append("state", {"task": task, "state": "running", "agent": agent, "time": start})
        lg.append("state", {"task": task, "state": "review", "agent": agent, "role": "worker", "time": review})
        lg.append("state", {"task": task, "state": "done", "by": "master", "accepted": accepted,
                            "note": "accepted by the master", "time": done})
    lg.append("state", {"task": "T3", "state": "running", "agent": "claude-code", "time": "2026-12-08T10:00:00Z"})
    lg.append("state", {"task": "T3", "state": "done", "agent": "claude-code", "time": "2026-12-08T11:00:00Z"})


@pytest.fixture
def project(tmp_path, monkeypatch, no_network):  # noqa: F811
    from steward import tokens

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tokens, "now", lambda: datetime(2026, 12, 20, tzinfo=timezone.utc))
    (tmp_path / "steward.toml").write_text(f"""[steward]
schema = "steward.toml/0.2"
repo_id = "{REPO_ID}"
project = "Token trend fixture"

[tokens]
claude = ["claude.jsonl"]
codex = ["codex.jsonl"]
""")
    (tmp_path / "development/sprints").mkdir(parents=True)
    return tmp_path


def _logs(root, cache=True):
    """Claude: 150 tokens on 2026-11-30 (session A, claude-a; 40 of 100 input read from cache) and 300 on 2026-12-08
    (session B, claude-b; 100 of 200). Codex: 17 tokens on 2026-12-01 (2 of 12 input cached). Without `cache`, the
    Claude records carry no cache counts."""
    a = _claude("m1", "sess-a", "claude-a", "2026-11-30T10:30:00Z", 60 if cache else 100, 50, *((40, 0) if cache else ()))
    b = _claude("m3", "sess-b", "claude-b", "2026-12-08T10:30:00Z", 60 if cache else 200, 100,
                *((100, 40) if cache else ()))
    jsonl(root / "claude.jsonl", [a, b])
    jsonl(root / "codex.jsonl", _codex("2026-12-01T10:30:00Z"))


def _trend(cli, root, by):
    code, out, err = cli("tokens", "trend", "--repo", root, "--by", by, "--format", "json")
    assert code == 0 and not err, err
    doc = _valid(json.loads(out))
    assert doc["by"] == by
    return doc


def _hash(session):
    return "session-" + hashlib.sha256(session.encode()).hexdigest()[:8]


def test_T5_new_groupings_newest_first(cli, project):
    _logs(project)
    _sprint(project)
    week = _trend(cli, project, "week")
    assert [g["key"] for g in week["groups"]] == ["2026-W50", "2026-W49"]
    assert [g["tokens"] for g in week["groups"]] == [300, 167]
    month = _trend(cli, project, "month")
    assert [(g["key"], g["tokens"]) for g in month["groups"]] == [("2026-12", 317), ("2026-11", 150)]
    model = _trend(cli, project, "model")
    assert [(g["key"], g["tokens"]) for g in model["groups"]] == [("claude-b", 300), ("codex-test", 17),
                                                                   ("claude-a", 150)]
    session = _trend(cli, project, "session")
    assert [g["key"] for g in session["groups"]] == [f"claude:{_hash('sess-b')}", f"codex:{_hash('session-codex')}",
                                                     f"claude:{_hash('sess-a')}"]
    assert all(g["label"] == g["key"] for g in session["groups"])
    for doc in (week, month, model, session):
        last = [g["last"] for g in doc["groups"]]
        assert last == sorted(last, reverse=True)


def test_T5_missing_model_and_session_are_not_recorded(cli, project):
    jsonl(project / "claude.jsonl", [_claude("m1", None, None, "2026-11-30T10:30:00Z", 10, 5)])
    jsonl(project / "codex.jsonl", [])
    for by in ("model", "session"):
        doc = _trend(cli, project, by)
        assert [(g["key"], g["label"]) for g in doc["groups"]] == [(None, "not recorded")]
    assert "not recorded" in cli("tokens", "trend", "--repo", project, "--by", "model")[1]


def test_T5_totals_equal_the_report(cli, project):
    _logs(project)
    _sprint(project)
    code, out, err = cli("tokens", "report", "--repo", project, "--format", "json")
    assert code == 0, err
    report = _valid(json.loads(out))
    observed = sum(t["tokens"] for t in report["tasks"] if t["tokens"] is not None)
    assert observed == 467
    for by in ("sprint", "agent", "day", "week", "month", "model", "session"):
        doc = _trend(cli, project, by)
        assert doc["totals"]["tokens"] == observed == sum(g["tokens"] for g in doc["groups"])
        assert doc["totals"]["tasks"] == sum(1 for t in report["tasks"] if t["tokens"] is not None)


def test_T5_cache_share_where_recorded(cli, project):
    _logs(project)
    _sprint(project)
    doc = _trend(cli, project, "agent")
    by_agent = {g["key"]: g for g in doc["groups"]}
    assert by_agent["claude"]["cache_share"] == round(140 / 300, 4)
    assert by_agent["codex"]["cache_share"] == round(2 / 12, 4)
    assert doc["totals"]["cache_share"] == round(142 / 312, 4)
    report = json.loads(cli("tokens", "report", "--repo", project, "--format", "json")[1])
    assert report["cache_share"] == doc["totals"]["cache_share"]
    assert {t["task"]: t["cache_share"] for t in report["tasks"]}[f"sprint {SPRINT} T1"] == 0.4
    text = cli("tokens", "report", "--repo", project)[1]
    assert "cache share 40.0% of input tokens read from cache" in text
    assert "Cache share over these tasks: 45.5% of input tokens read from cache" in text


def test_T5_cache_share_not_recorded(cli, project):
    _logs(project, cache=False)
    _sprint(project)
    doc = _trend(cli, project, "agent")
    by_agent = {g["key"]: g for g in doc["groups"]}
    assert by_agent["claude"]["cache_read"] is None and by_agent["claude"]["cache_share"] is None
    assert by_agent["codex"]["cache_share"] == round(2 / 12, 4)  # Codex still records its cached input
    assert doc["totals"]["cache_share"] is None and doc["headline"]["cache_share"] is None
    text = cli("tokens", "trend", "--repo", project, "--by", "agent")[1]
    assert "Cache share (all usage): not recorded" in text and "cache share not recorded" in text
    assert "cache share 0.0%" not in text
    report = json.loads(cli("tokens", "report", "--repo", project, "--format", "json")[1])
    assert report["cache_share"] is None
    assert "cache share not recorded" in cli("tokens", "report", "--repo", project)[1]


def test_T5_tokens_per_accepted_task(cli, project):
    _logs(project)
    _sprint(project)
    sprint = _trend(cli, project, "sprint")
    g = sprint["groups"][0]
    assert (g["key"], g["accepted_tasks"], g["tokens_per_accepted_task"]) == (SPRINT, 2, round(467 / 2))
    assert sprint["totals"]["accepted_tasks"] == 2  # T3 was done by its checks, not accepted by review
    assert sprint["headline"] == {"period": "all", "tokens_per_accepted_task": round(467 / 2), "previous": None,
                                  "change": None, "cache_share": round(142 / 312, 4), "reason": None}
    agent = {g["key"]: g for g in _trend(cli, project, "agent")["groups"]}
    assert (agent["claude"]["accepted_tasks"], agent["claude"]["tokens_per_accepted_task"]) == (1, 450)
    assert (agent["codex"]["accepted_tasks"], agent["codex"]["tokens_per_accepted_task"]) == (1, 17)
    for by in ("model", "session"):
        doc = _trend(cli, project, by)
        for g in doc["groups"]:
            assert g["accepted_tasks"] is None and g["tokens_per_accepted_task"] is None
            assert g["tokens_per_accepted_task_reason"].startswith("not attributable")
        assert doc["totals"]["tokens_per_accepted_task"] == round(467 / 2)


def test_T5_previous_period_and_headline(cli, project):
    _logs(project)
    _sprint(project)
    week = _trend(cli, project, "week")
    w50, w49 = week["groups"]
    assert (w50["accepted_tasks"], w50["tokens_per_accepted_task"], w50["previous"]) == (1, 300, 167)
    assert (w49["accepted_tasks"], w49["tokens_per_accepted_task"], w49["previous"]) == (1, 167, None)
    assert week["headline"] == {"period": "2026-W50", "tokens_per_accepted_task": 300, "previous": 167,
                                "change": round((300 - 167) / 167, 4), "cache_share": round(100 / 200, 4),
                                "reason": None}
    month = _trend(cli, project, "month")
    assert month["headline"]["period"] == "2026-12" and month["headline"]["previous"] == 150
    assert month["headline"]["change"] == round((317 - 150) / 150, 4)
    day = _trend(cli, project, "day")
    assert day["groups"][0]["key"] == "2026-12-08" and day["groups"][0]["previous"] is None  # 12-07: no usage
    text = cli("tokens", "trend", "--repo", project, "--by", "week")[1].splitlines()
    assert text[0] == "Tokens per accepted task (2026-W50): 300; previous week (2026-W49) 167, change +79.6%"
    assert text[1] == "Cache share (2026-W50): 50.0% of input tokens read from cache"
    assert text[2].startswith("Token trend for Token trend fixture by week")


def test_T5_zero_accepted_tasks(cli, project):
    _logs(project)
    _sprint(project, accepted=False)
    doc = _trend(cli, project, "week")
    for g in doc["groups"]:
        assert g["accepted_tasks"] == 0 and g["tokens_per_accepted_task"] is None
        assert g["tokens_per_accepted_task_reason"] == "no task accepted by review in this group"
        assert g["previous"] is None
    assert doc["totals"]["tokens_per_accepted_task"] is None
    assert doc["totals"]["tokens_per_accepted_task_reason"] == "no task accepted by review in the sprint records"
    assert doc["headline"]["tokens_per_accepted_task"] is None and doc["headline"]["change"] is None
    assert doc["headline"]["reason"] == "no task accepted by review in this group"
    text = cli("tokens", "trend", "--repo", project, "--by", "week")[1]
    assert "Tokens per accepted task (2026-W50): unavailable [no task accepted by review in this group]" in text


def test_T5_svg_headline(cli, project):
    import xml.etree.ElementTree as ET

    _logs(project)
    _sprint(project)
    code, svg, err = cli("tokens", "trend", "--repo", project, "--by", "week", "--format", "svg")
    assert code == 0 and not err, err
    tree = ET.fromstring(svg)
    ns = "{http://www.w3.org/2000/svg}"
    texts = [t.text for t in tree.iter(f"{ns}text")]
    assert "Tokens per accepted task (2026-W50): 300; previous week (2026-W49) 167, change +79.6%" in texts
    assert "Cache share (2026-W50): 50.0% of input tokens read from cache" in texts
    desc = tree.find(f"{ns}desc").text
    assert "Tokens per accepted task (2026-W50): 300" in desc and "Cache share (2026-W50)" in desc
    assert "<script" not in svg.lower()


def test_T5_interface_offers_the_groupings(cli):
    code, out, _ = cli("interface", "--format", "json")
    assert code == 0
    from steward.resources import schemas_dir

    schema = json.loads((schemas_dir() / "steward.tokens_trend-0.1.schema.json").read_text(encoding="utf-8"))
    assert schema["properties"]["by"]["enum"] == ["sprint", "agent", "day", "week", "month", "model", "session"]
    assert "headline" not in schema["required"]
