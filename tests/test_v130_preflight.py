"""1.3 sprint 5, Preflight (revision 3 §2, N5): `steward preflight` is `check --summary` plus one GO / NO-GO line with
the first blocking reason; gate lines and release readiness carry GO / NO-GO. Display only: JSON and exit codes keep
their meaning."""

from __future__ import annotations

import json
import os

from steward import release_readiness as rr
from steward.report import gate_line, go_line


def test_preflight_equals_check_summary_plus_go_line(cli, example):
    code_c, summary, _ = cli("check", "--repo", example, "--summary")
    code_p, pre, _ = cli("preflight", "--repo", example)
    lines = pre.splitlines()
    assert code_p == code_c
    assert lines[0] == "Preflight (check --summary, then GO or NO-GO)"
    assert "\n".join(lines[1:-1]) + "\n" == summary  # the summary, unchanged (not a terminal: no footers either)
    assert lines[-1].startswith(("GO: gate default", "NO-GO: "))
    _, out, _ = cli("check", "--repo", example, "--format", "json")
    doc = json.loads(out)
    eligible = next(g for g in doc["verdict"]["gates"] if g["name"] == "default")["eligible"]
    assert lines[-1].startswith("GO") == eligible
    assert "GO" not in json.dumps(doc["verdict"]["gates"])  # JSON keeps `eligible`


def _report(eligible: bool, blocking=()):
    results = [{"rule": "R-48", "subject": "contracts/a.toml", "status": "FAIL", "reason": "no run recorded",
                "details": []}]
    return {"verdict": {"gates": [{"name": "default", "evaluated": True, "eligible": eligible,
                                   "reason": "eligible" if eligible else "blocking results",
                                   "blocking": list(blocking), "waived": [], "required_count": 3, "pass_count": 2,
                                   "not_applicable_count": 1}], "results": results}}


def test_go_no_go_names_the_first_blocking_reason():
    assert go_line(_report(True)) == "GO: gate default is eligible; nothing blocks"
    two = [{"rule": "R-48", "subject": "contracts/a.toml", "status": "FAIL"},
           {"rule": "R-49", "subject": "contracts/b.toml", "status": "UNKNOWN"}]
    line = go_line(_report(False, two))
    assert line == ("NO-GO: FAIL R-48 contracts/a.toml — no run recorded (+1 more); steward explain R-48")
    assert go_line({"verdict": {"gates": [], "results": []}}).startswith("NO-GO: gate default was not evaluated")
    assert gate_line(_report(True)["verdict"]["gates"][0]).endswith(" · GO")
    assert gate_line(_report(False, two)["verdict"]["gates"][0]).endswith(" · NO-GO")


def test_release_readiness_has_a_go_no_go_line():
    item = lambda iid, state, detail: {"id": iid, "title": f"The {iid} item", "state": state, "detail": detail,
                                       "fix": None}
    doc = {"project": "p", "version": "1.0.0", "tag": "v1.0.0", "state": "ready",
           "items": [item("versions", rr.PASS, "1.0.0 everywhere")]}
    assert rr.render(doc).splitlines()[1] == "GO: every item passes"
    doc["state"] = "not ready"
    doc["items"] += [item("tag", rr.UNKNOWN, "no git"), item("changelog", rr.FAIL, "no 1.0.0 section")]
    assert rr.render(doc).splitlines()[1] == "NO-GO: The changelog item: FAIL, no 1.0.0 section"
