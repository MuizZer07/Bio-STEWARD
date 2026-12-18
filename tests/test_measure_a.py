"""Measure A (deterministic output footprint, report-only): PLAN_v1.3.0_sprints §6.2."""

from __future__ import annotations

import json
import sys

import pytest

from conftest import REPO

sys.path.insert(0, str(REPO / "tools"))
import measure_footprint  # noqa: E402

BASELINE_FILE = REPO / "tools" / "token_lane_baseline_1.2.0.json"


@pytest.fixture(scope="module")
def measured_current() -> dict:
    """Build the fixture and run measure A once per module."""
    return measure_footprint.measure_outputs()


def test_normalisation_removes_temp_path_timestamps_durations_and_shas(tmp_path):
    raw = (
        f"path={tmp_path}/sub resolved={tmp_path.resolve()}/file "
        "ts=2026-12-06T20:40:41.123456+00:00 ts2=2026-12-06T00:00:00Z date=2026-12-06 "
        "dur=0.42s dur2=150ms dur3=2.5 seconds "
        "commit 368ff53 full=0123456789abcdef0123456789abcdef01234567 ref=(ab59bb8)"
    )
    norm = measure_footprint.normalise_output(raw, tmp_path)
    assert str(tmp_path) not in norm
    assert str(tmp_path.resolve()) not in norm
    assert "2026-12-06" not in norm
    assert "0.42s" not in norm and "150ms" not in norm and "2.5 seconds" not in norm
    assert "368ff53" not in norm and "0123456789abcdef0123456789abcdef01234567" not in norm and "ab59bb8" not in norm
    assert "<ROOT>/sub" in norm and "<ROOT>/file" in norm
    assert "<TIMESTAMP>" in norm and "<DATE>" in norm and "<DURATION>" in norm and "<SHA>" in norm


def test_measure_outputs_is_deterministic(measured_current):
    second = measure_footprint.measure_outputs()
    assert second == measured_current
    assert isinstance(measured_current["always_loaded_words"], int)
    assert measured_current["always_loaded_words"] > 0
    for surface in measure_footprint.OUTPUT_SURFACES:
        assert surface in measured_current["surfaces"]
        entry = measured_current["surfaces"][surface]
        if entry is None:
            assert surface in measured_current.get("skipped", {})
        else:
            assert set(entry) == {"bytes", "words", "lines"}
            assert all(isinstance(v, int) and v >= 0 for v in entry.values())


def test_baseline_exits_zero_when_surface_grew(measured_current, tmp_path, monkeypatch, capsys):
    shrunk = {
        "always_loaded_words": max(1, measured_current["always_loaded_words"] // 2),
        "surfaces": {
            name: (
                None
                if val is None
                else {"bytes": max(1, val["bytes"] // 2), "words": max(1, val["words"] // 2), "lines": val["lines"]}
            )
            for name, val in measured_current["surfaces"].items()
        },
    }
    baseline_path = tmp_path / "shrunk-baseline.json"
    baseline_path.write_text(json.dumps(shrunk), encoding="utf-8")

    monkeypatch.setattr(measure_footprint, "measure_outputs", lambda *a, **kw: measured_current)
    rc = measure_footprint.main(["--outputs", "--baseline", str(baseline_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "| surface | 1.2.0 | now | delta % |" in out
    assert "+" in out
    for surface in measure_footprint.OUTPUT_SURFACES:
        assert surface in out


def test_record_flag_writes_measurement_json(measured_current, tmp_path, monkeypatch):
    out_path = tmp_path / "recorded.json"
    monkeypatch.setattr(measure_footprint, "measure_outputs", lambda *a, **kw: measured_current)
    rc = measure_footprint.main(["--record", str(out_path)])
    assert rc == 0
    assert json.loads(out_path.read_text(encoding="utf-8")) == measured_current


def test_recorded_baseline_file_has_every_surface():
    assert BASELINE_FILE.is_file(), f"missing baseline file: {BASELINE_FILE}"
    data = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))
    assert isinstance(data.get("always_loaded_words"), int) and data["always_loaded_words"] > 0
    surfaces = data.get("surfaces")
    assert isinstance(surfaces, dict)
    for surface in measure_footprint.OUTPUT_SURFACES:
        assert surface in surfaces, f"baseline missing surface: {surface}"
        entry = surfaces[surface]
        if entry is None:
            assert surface in data.get("skipped", {}), f"null surface {surface} missing reason"
        else:
            assert set(entry) == {"bytes", "words", "lines"}
            assert all(isinstance(v, int) and v >= 0 for v in entry.values())


def test_growth_names_every_larger_or_missing_surface():
    base = {"always_loaded_words": 100, "surfaces": {"a": {"bytes": 10}, "b": {"bytes": 10}, "c": {"bytes": 0}}}
    same = {"always_loaded_words": 100, "surfaces": {"a": {"bytes": 10}, "b": {"bytes": 9}, "c": {"bytes": 0}}}
    assert measure_footprint.growth(base, same) == []
    worse = {"always_loaded_words": 101, "surfaces": {"a": {"bytes": 11}, "b": None, "c": {"bytes": 1}},
             "skipped": {"b": "exit 2"}}
    assert measure_footprint.growth(base, worse) == [
        "always_loaded: 101 words > 100", "a: 11 bytes > 10", "b: not measured now (exit 2)", "c: 1 bytes > 0"]


def test_main_passes_against_the_1_2_0_baseline_and_fails_on_growth(tmp_path, capsys):
    assert measure_footprint.main(["--outputs", "--baseline", str(BASELINE_FILE), "--fail-on-growth"]) == 0
    tight = json.loads(BASELINE_FILE.read_text())
    tight["surfaces"]["next --brief"]["bytes"] = 1
    path = tmp_path / "tight.json"
    path.write_text(json.dumps(tight))
    capsys.readouterr()
    assert measure_footprint.main(["--outputs", "--baseline", str(path), "--fail-on-growth"]) == 1
    assert "measure A: larger than the baseline: next --brief:" in capsys.readouterr().out
    assert measure_footprint.main(["--outputs", "--baseline", str(path)]) == 0  # report-only without the flag
