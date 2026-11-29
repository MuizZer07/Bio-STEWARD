"""0.27.0 (A03): `steward tokens trend`, the totals `tokens report` computes, grouped by sprint, agent or day.

Goldens on both worked examples with seeded agent logs (Claude, Codex, Gemini) and a seeded agents ledger; the trend's
totals equal the report's; unknown and unavailable counts are counted and named, never zero; the SVG has a title, a
text alternative, dark-mode colours and no script; the chart index lists `tokens-trend`. Rewrite the goldens with
STEWARD_UPDATE_GOLDENS=1 pytest tests/test_v0270_tokens_trend_a03.py
"""

import json
import shutil
import xml.etree.ElementTree as ET

import pytest

from conftest import REPO
from test_interface import GOLDEN, _golden_bytes, machine_example  # noqa: F401
from test_interface_w02 import _valid
from test_tokens import claude_messages, codex_messages, gemini_messages, jsonl
from test_v0240_timeline_events import _check_golden, no_network  # noqa: F401

SPRINT = "2026-11-25-s1"
DAY2 = "2026-11-26T09:00:00+00:00"


def _seed(root):
    """Agent logs named in steward.toml [tokens], and the attempts of a sprint in the agents ledger: A1 (Claude) and
    A2 (Codex) on 2026-11-25, A3 (Claude) on 2026-11-26, A4 (Codex, no usage) on 2026-11-26; B1 (Gemini) outside
    every sprint."""
    from steward import ledger
    from steward.models import AgentsSection, load_config

    later = {"type": "assistant", "sessionId": "session-later", "timestamp": DAY2, "message": {
        "id": "message-later", "model": "claude-test",
        "usage": {"input_tokens": 70, "output_tokens": 30, "cache_read_input_tokens": 0,
                  "cache_creation_input_tokens": 0}}}
    jsonl(root / "fixture-later.jsonl", [later])
    jsonl(root / "fixture-codex.jsonl", codex_messages())
    (root / "fixture-gemini.json").write_text(json.dumps({"sessionId": "session-gemini", "messages": gemini_messages()}))
    with (root / "steward.toml").open("a", encoding="utf-8") as f:
        f.write('\n[tokens]\nclaude = ["fixture-usage.jsonl", "fixture-later.jsonl"]\ncodex = ["fixture-codex.jsonl"]\n'
                'gemini = ["fixture-gemini.json"]\n')
    cfg = load_config(root)
    agents = ledger.Ledger(root / AgentsSection().ledger, "agents", cfg.steward.repo_id, base=root)
    for task, agent, start, end, sprint in (
            ("A1", "claude-code", "2026-11-25T12:00:00+00:00", "2026-11-25T12:03:00+00:00", SPRINT),
            ("A2", "codex", "2026-11-25T11:58:00+00:00", "2026-11-25T12:03:00+00:00", SPRINT),
            ("B1", "gemini", "2026-11-25T12:00:30+00:00", "2026-11-25T12:01:30+00:00", None),
            ("A3", "claude-code", "2026-11-26T08:00:00+00:00", "2026-11-26T10:00:00+00:00", SPRINT),
            ("A4", "codex", "2026-11-26T12:00:00+00:00", "2026-11-26T13:00:00+00:00", SPRINT)):
        row = {"task": task, "agent": agent, "model": "unknown", "started": start, "ended": end, "status": "done"}
        if sprint:
            row |= {"sprint": sprint, "attempt": 1}
        agents.append("attempt", row)
    return root


def _svg(text):
    tree = ET.fromstring(text)
    ns = "{http://www.w3.org/2000/svg}"
    assert tree.tag == f"{ns}svg" and tree.get("role") == "img"
    assert tree.get("aria-labelledby") == "trend-title trend-desc"
    assert tree.find(f"{ns}title").text and tree.find(f"{ns}desc").text
    assert "<script" not in text.lower() and "prefers-color-scheme: dark" in text
    return tree


# ---------------------------------------------------------------- goldens on both worked examples
def test_A03_trend_goldens(cli, machine_example, no_network):  # noqa: F811
    name, root = machine_example
    _seed(root)
    docs = {}
    for by in ("sprint", "agent", "day"):
        code, out, err = cli("tokens", "trend", "--repo", root, "--by", by, "--format", "json")
        assert code == 0 and not err, err
        doc = _valid(json.loads(out))
        assert doc["schema"] == "steward.tokens_trend/0.1" and doc["by"] == by and out == _golden_bytes(doc)
        docs[by] = doc
    _check_golden(GOLDEN / f"{name}.tokens-trend.json", _golden_bytes(docs))
    code, svg, err = cli("tokens", "trend", "--repo", root, "--by", "day", "--format", "svg")
    assert code == 0 and not err, err
    _svg(svg)
    _check_golden(GOLDEN / f"{name}.tokens-trend.svg", svg)
    # the default groups by sprint
    code, out, _ = cli("tokens", "trend", "--repo", root, "--format", "json")
    assert json.loads(out) == docs["sprint"]
    code, interface, _ = cli("interface", "--format", "json")
    entry = json.loads(interface)["commands"]["tokens trend"]
    assert entry == {"argv": ["--format", "json"], "schema": "steward.tokens_trend/0.1"}


def test_A03_groups_newest_first_and_named(cli, machine_example, no_network):  # noqa: F811
    name, root = machine_example
    _seed(root)
    sprint = json.loads(cli("tokens", "trend", "--repo", root, "--format", "json")[1])
    assert [g["key"] for g in sprint["groups"]] == [SPRINT, None]
    assert sprint["groups"][1]["label"] == "outside sprints"
    assert sprint["groups"][0]["tasks"] == 3  # A1, A2, A3; A4 has no usage
    assert [t["task"] for t in sprint["tasks_without_usage"]] == ["A4"]
    day = json.loads(cli("tokens", "trend", "--repo", root, "--by", "day", "--format", "json")[1])
    assert [g["key"] for g in day["groups"]] == ["2026-11-26", "2026-11-25"]
    agent = json.loads(cli("tokens", "trend", "--repo", root, "--by", "agent", "--format", "json")[1])
    by_agent = {g["key"]: g for g in agent["groups"]}
    assert set(by_agent) == {"claude", "codex", "gemini"}
    # reasoning: recorded by the Codex and Gemini logs, not by Claude's; never shown as zero
    assert by_agent["codex"]["reasoning"] == 6 and by_agent["gemini"]["reasoning"] == 3
    claude = by_agent["claude"]
    assert claude["reasoning"] is None
    assert claude["unavailable"] == [{"field": "reasoning", "records": claude["records"],
                                      "reason": f"{claude['records']} of {claude['records']} usage records do not "
                                                "record it (claude)"}]
    assert by_agent["codex"]["cache_write"] is None  # the Codex fixture does not record cache writes
    for doc in (sprint, day, agent):
        last = [g["last"] for g in doc["groups"]]
        assert last == sorted(last, reverse=True)
        assert sum(g["tokens"] for g in doc["groups"]) == doc["totals"]["tokens"]
    text = cli("tokens", "trend", "--repo", root, "--by", "agent")[1]
    assert "reasoning unavailable [" in text and "reasoning 0" not in text


def test_A03_totals_equal_the_report(cli, machine_example, no_network):  # noqa: F811
    name, root = machine_example
    _seed(root)
    code, out, err = cli("tokens", "report", "--repo", root, "--format", "json")
    assert code == 0, err
    report = json.loads(out)
    observed = sum(t["tokens"] for t in report["tasks"] if t["tokens"] is not None)
    for by in ("sprint", "agent", "day"):
        doc = json.loads(cli("tokens", "trend", "--repo", root, "--by", by, "--format", "json")[1])
        assert doc["totals"]["tokens"] == observed
        assert doc["totals"]["tasks"] == sum(1 for t in report["tasks"] if t["tokens"] is not None)
        assert {t["task"] for t in doc["tasks_without_usage"]} == {
            t["task"] for t in report["tasks"] if t["tokens"] is None}
        assert doc["sources"] == report["sources"]


# ---------------------------------------------------------------- unknown and unavailable counts
@pytest.fixture
def toy(tmp_path, monkeypatch):
    from steward import tokens
    from datetime import datetime, timezone

    root = tmp_path / "toy"
    shutil.copytree(REPO / "examples" / "toy-expression-benchmark", root,
                    ignore=shutil.ignore_patterns(".steward", "__pycache__"))
    monkeypatch.chdir(root)
    monkeypatch.setattr(tokens, "now", lambda: datetime(2026, 11, 27, tzinfo=timezone.utc))
    return root


def test_A03_unknown_records_are_counted_never_zero(cli, toy, no_network):  # noqa: F811
    broken = {"type": "assistant", "sessionId": "s", "timestamp": "2026-11-25T12:00:00+00:00",
              "message": {"id": "broken", "model": "claude-test", "usage": {"input_tokens": 5}}}
    jsonl(toy / "log.jsonl", [broken])
    with (toy / "steward.toml").open("a", encoding="utf-8") as f:
        f.write('\n[tokens]\nclaude = ["log.jsonl"]\n')
    doc = _valid(json.loads(cli("tokens", "trend", "--repo", toy, "--by", "day", "--format", "json")[1]))
    group, = doc["groups"]
    assert group["status"] == "unavailable" and group["unknown_records"] == 1 and group["records"] == 0
    assert all(group[f] is None for f in ("tokens", "input", "output", "cache_read", "cache_write", "reasoning"))
    assert [u["field"] for u in group["unavailable"]] == ["input", "output", "cache_read", "cache_write", "reasoning"]
    text = cli("tokens", "trend", "--repo", toy, "--by", "day")[1]
    assert "token usage unavailable" in text and "1 usage record(s) missing or incomplete" in text
    assert " 0 tokens" not in text
    svg = cli("tokens", "trend", "--repo", toy, "--by", "day", "--format", "svg")[1]
    _svg(svg)
    assert "n/a" in svg and "token usage unavailable" in svg


def test_A03_without_agent_logs_says_why(cli, toy, no_network):  # noqa: F811
    code, out, err = cli("tokens", "trend", "--repo", toy, "--format", "json")
    assert code == 0, err
    doc = _valid(json.loads(out))
    assert doc["groups"] == [] and doc["reason"] == "no agent logs named in steward.toml [tokens]"
    assert doc["totals"]["tokens"] is None
    text = cli("tokens", "trend", "--repo", toy)[1]
    assert "Token trend unavailable: no agent logs named in steward.toml [tokens]" in text
    svg = cli("tokens", "trend", "--repo", toy, "--format", "svg")[1]
    _svg(svg)
    assert "no agent logs named" in svg


# ---------------------------------------------------------------- the chart index
def test_A03_chart_index_entry(cli, toy, monkeypatch, no_network):  # noqa: F811
    from steward import chart_index

    monkeypatch.setattr(chart_index, "_has_research_map", lambda: True)
    charts = json.loads(cli("charts", "--repo", toy, "--format", "json")[1])["charts"]
    assert charts[0]["id"] == "tokens-trend"
    assert charts[0]["argv"] == ["steward", "tokens", "trend", "--format", "svg"]
    assert charts[0]["available"] is False and charts[0]["reason"] == "no agent logs named in steward.toml [tokens]"
    jsonl(toy / "log.jsonl", claude_messages())
    with (toy / "steward.toml").open("a", encoding="utf-8") as f:
        f.write('\n[tokens]\nclaude = ["log.jsonl"]\n')
    entry = json.loads(cli("charts", "--repo", toy, "--format", "json")[1])["charts"][0]
    assert entry["available"] is True and entry["reason"] is None
    code, svg, err = cli(*entry["argv"][1:], "--repo", toy)
    assert code == 0 and not err, err
    _svg(svg)
