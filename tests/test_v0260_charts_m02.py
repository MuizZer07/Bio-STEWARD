"""0.26.0 (M02): the chart index (`steward charts`) and `steward diff runs --svg -`.

Goldens on both worked examples; every available chart's argv prints an SVG to standard output; the research map is
listed as available only when this CLI's `research` command has `map`; `diff runs --svg FILE` is unchanged. Rewrite
the goldens with STEWARD_UPDATE_GOLDENS=1 pytest tests/test_v0260_charts_m02.py
"""

import json
import shutil
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import pytest

from conftest import REPO
from test_interface import GOLDEN, _golden_bytes, machine_example  # noqa: F401
from test_interface_w02 import _valid
from test_v0240_timeline_events import _check_golden, no_network  # noqa: F401

INSTANT = datetime(2026, 11, 27, tzinfo=timezone.utc)


def _pin(monkeypatch, has_map=True):
    # 0.26.0 ships `research map` (M01), so the goldens list the map as available; the parser test covers both.
    from steward import chart_index, cockpit

    monkeypatch.setattr(cockpit, "parse_now", lambda text: INSTANT)
    monkeypatch.setattr(chart_index, "_has_research_map", lambda: has_map)


def _svg(text):
    tree = ET.fromstring(text)
    assert tree.tag == "{http://www.w3.org/2000/svg}svg"
    assert "<script" not in text.lower()
    return tree


# ---------------------------------------------------------------- goldens on both worked examples
def test_M02_charts_goldens(cli, machine_example, monkeypatch, no_network):  # noqa: F811
    name, root = machine_example
    _pin(monkeypatch)
    code, out, err = cli("charts", "--repo", root, "--format", "json")
    assert code == 0 and not err, err
    doc = _valid(json.loads(out))
    assert doc["schema"] == "steward.charts/0.1" and out == _golden_bytes(doc)
    _check_golden(GOLDEN / f"{name}.charts.json", out)
    ids = [c["id"] for c in doc["charts"]]
    assert ids == ["tokens-trend", "research-map", "research-schedule", "tokens-per-task", "runs-compared",
                   "run-duration"]  # A03 (0.27.0) adds the token trend, newest first
    for c in doc["charts"]:
        assert c["argv"][0] == "steward"
        assert (c["reason"] is None) == c["available"], c
        for rel in c["source"]:
            assert (root / rel).exists(), rel
    code, text, _ = cli("charts", "--repo", root)
    assert code == 0 and text.startswith(f"Charts for {doc['project']} (")
    assert [ln.split()[0] for ln in text.splitlines() if ln.startswith("  ") and not ln.startswith("    ")] == ids
    code, interface, _ = cli("interface", "--format", "json")
    entry = json.loads(interface)["commands"]["charts"]
    assert entry == {"argv": ["--format", "json"], "schema": "steward.charts/0.1"}


def test_M02_every_available_chart_prints_svg(cli, machine_example, monkeypatch, no_network):  # noqa: F811
    name, root = machine_example
    _pin(monkeypatch)
    code, out, _ = cli("charts", "--repo", root, "--format", "json")
    doc = json.loads(out)
    drawn = [c for c in doc["charts"] if c["available"]]
    assert {c["id"] for c in drawn} >= {"research-map", "research-schedule", "runs-compared", "run-duration"}
    for c in drawn:
        code, svg, err = cli(*c["argv"][1:], "--repo", root)
        assert code == 0 and not err, (c["id"], err)
        _svg(svg)
    # the schedule printed through the index is the one `timeline --events --format svg` prints
    code, svg, _ = cli("timeline", "--events", "--format", "svg", "--repo", root)
    assert code == 0 and svg.startswith("<svg")


def test_M02_research_map_follows_the_parser(cli, machine_example, monkeypatch, no_network):  # noqa: F811
    from steward import chart_index, cockpit
    from steward.cli import build_parser

    name, root = machine_example
    monkeypatch.setattr(cockpit, "parse_now", lambda text: INSTANT)
    research = next(a for a in build_parser()._actions if getattr(a, "choices", None) and "research" in a.choices)
    sub = next(a for a in research.choices["research"]._actions if getattr(a, "choices", None) and "new" in a.choices)
    assert chart_index._has_research_map() == ("map" in sub.choices)
    for has_map in (True, False):
        monkeypatch.setattr(chart_index, "_has_research_map", lambda has_map=has_map: has_map)
        code, out, _ = cli("charts", "--repo", root, "--format", "json")
        entry = next(c for c in json.loads(out)["charts"] if c["id"] == "research-map")
        assert entry["argv"] == ["steward", "research", "map", "--format", "svg"]
        assert entry["available"] is has_map
        assert entry["reason"] == (None if has_map else "this steward has no `research map` command")


def test_M02_unavailable_charts_say_why(cli, tmp_path, monkeypatch, no_network):  # noqa: F811
    root = tmp_path / "toy"
    shutil.copytree(REPO / "examples" / "toy-expression-benchmark", root,
                    ignore=shutil.ignore_patterns(".steward", "__pycache__"))
    monkeypatch.chdir(root)
    _pin(monkeypatch)
    code, out, err = cli("charts", "--repo", root, "--format", "json")
    assert code == 0, err
    charts = {c["id"]: c for c in json.loads(out)["charts"]}
    assert charts["run-duration"]["reason"] == "no runs yet" and charts["runs-compared"]["reason"] == "no runs yet"
    assert charts["tokens-per-task"]["reason"] == "no agent logs named in steward.toml [tokens]"
    with (root / "steward.toml").open("a", encoding="utf-8") as f:
        f.write('\n[tokens]\nclaude = ["fixture-usage.jsonl"]\n')
    code, out, _ = cli("charts", "--repo", root, "--format", "json")
    assert {c["id"]: c for c in json.loads(out)["charts"]}["tokens-per-task"]["available"] is True


# ---------------------------------------------------------------- diff runs: `--svg -`, and --svg FILE unchanged
def test_M02_diff_runs_svg_to_stdout(cli, machine_example, tmp_path, no_network):  # noqa: F811
    name, root = machine_example
    for metric in ("duration", "memory"):
        target = tmp_path / f"{metric}.svg"
        code, table, err = cli("diff", "runs", "--repo", root, "--metric", metric, "--svg", target)
        assert code == 0 and table.startswith("Label") and err == f"{target}: chart of 2 run(s)\n"
        code, svg, err = cli("diff", "runs", "--repo", root, "--metric", metric, "--svg", "-")
        assert code == 0 and not err
        assert svg == target.read_text(encoding="utf-8")  # the same bytes the file option writes
        _svg(svg)
        assert not (root / "-").exists()
    code, json_out, _ = cli("diff", "runs", "--repo", root, "--json")
    code2, json_svg, _ = cli("diff", "runs", "--repo", root, "--json", "--svg", tmp_path / "x.svg")
    assert json_out == json_svg  # the JSON is unchanged when a file is written beside it
    for flag in (("--json",), ("--format", "json")):
        code, out, err = cli("diff", "runs", "--repo", root, *flag, "--svg", "-")
        assert code == 64 and not out and "--svg -" in err
