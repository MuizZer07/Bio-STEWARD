"""Q05 publication status on both worked examples."""

import json
import os
import shutil
import socket

import pytest

from conftest import REPO, append
from steward import talk
from steward.rules import AREAS
from test_interface import EXAMPLES, _golden_bytes
from test_interface_w02 import _check_golden, _valid


def _status(cli, root, area):
    code, out, err = cli(area, "status", "--repo", root, "--format", "json")
    assert code == 0 and not err, err
    doc = _valid(json.loads(out))
    assert doc["schema"] == f"steward.{area}_status/0.1"
    assert out == _golden_bytes(doc)
    return doc


@pytest.mark.parametrize("name", EXAMPLES)
def test_publication_status_goldens(cli, tmp_path, monkeypatch, name):
    root = tmp_path / name
    shutil.copytree(REPO / "examples" / name, root, ignore=shutil.ignore_patterns(
        ".steward", "__pycache__", ".DS_Store", "*.aux", "*.bbl", "*.blg", "*.fls", "*.fdb_latexmk",
    ))
    monkeypatch.setattr(talk, "config_home", lambda: tmp_path / "prefs")

    def no_network(*args, **kwargs):
        pytest.fail("status attempted a network call")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    paper = _status(cli, root, "paper")
    talks = _status(cli, root, "talk")
    _check_golden(f"{name}.talk-status.json", talks)

    row, = paper["papers"]
    assert row["spec"]["record"]["type"] == "preprint"
    _, report = cli.check(root, "paper")
    assert row["readiness"]["results"] == [
        {k: v for k, v in r.items() if k != "area"} for r in report["verdict"]["results"]
        if r["rule"] in AREAS["paper"]
    ]
    code, out, err = cli("paper", "manifest", "--repo", root)
    assert code == 0 and not err
    assert set(row["readiness"]["submission_manifest"]["not_present"]) == set(json.loads(out)["not_present"])

    if name == "toy-expression-benchmark":
        assert row["build"] == {"state": "built", "pdf": "paper/main.pdf"}
        deck, = talks["talks"]
        assert deck["export"] == {"state": "available", "path": "talks/progress-update/slides.pdf"}
        _, report = cli.check(root, "talk")
        assert deck["layout_checks"] == [
            {k: v for k, v in r.items() if k != "area"} for r in report["verdict"]["results"] if r["rule"] == "R-28"
        ]
        _, out, _ = cli("talk", "status", "--repo", root)
        assert deck["export"]["path"] in out and "R-28" in out
    else:
        assert row["build"] == {"state": "missing", "pdf": None}
        assert talks["talks"] == []

    _, out, _ = cli("paper", "status", "--repo", root)
    assert row["spec"]["path"] in out and "R-08" in out

    assert "since_submission" not in row
    from steward.models import load_config

    config = load_config(root).paper[row["name"]]
    manifest_rel = config.rel("manifest-submitted.json")
    manifest = root / manifest_rel
    files = [config.rel(f"figures/c03-{state}.txt") for state in ("added", "changed", "removed")]
    for rel in files[1:]:
        append(root, rel, "submitted\n")
    assert cli("paper", "manifest", "--repo", root, "--output", manifest)[0] == 0
    empty = _status(cli, root, "paper")["papers"][0]["since_submission"]
    assert empty == {"manifest": manifest_rel, "changes": []}
    added, changed, removed = files
    append(root, added, "new\n")
    append(root, changed, "revised\n")
    (root / removed).unlink()
    for rel, timestamp in ((added, 30), (changed, 20)):
        os.utime(root / rel, (timestamp, timestamp))

    updated = _status(cli, root, "paper")
    since = updated["papers"][0]["since_submission"]
    assert since == {"manifest": manifest_rel, "changes": [
        {"path": rel, "state": state} for rel, state in zip(files, ("added", "changed", "removed"))
    ]}
    assert {k: v for k, v in updated["papers"][0].items() if k != "since_submission"} == row
    _check_golden(f"{name}.paper-status.json", updated)

    _, out, _ = cli("paper", "status", "--repo", root)
    assert [line.strip() for line in out.splitlines() if "c03-" in line] == [
        f"{change['state']} {change['path']}" for change in since["changes"]
    ]
    manifest.write_text("{}")
    assert _status(cli, root, "paper")["papers"][0]["since_submission"] == {
        "manifest": manifest_rel, "changes": [], "error": "invalid submission manifest",
    }


def test_publication_status_orders_and_scopes_records(cli, example, monkeypatch):
    monkeypatch.setattr(talk, "config_home", lambda: example / "prefs")
    shutil.copytree(example / "paper", example / "other")
    shutil.copytree(example / "talks/progress-update", example / "other-talk")
    append(example, "steward.toml", """
[paper.other]
dir = "other"
main = "main.tex"
pdf = "custom.pdf"

[talk.other]
dir = "other-talk"
main = "slides.tex"
""")
    (example / "other/main.pdf").rename(example / "other/custom.pdf")
    (example / "other/venue.toml").write_text("[broken", encoding="utf-8")
    (example / "other-talk/talk.toml").write_text("[broken", encoding="utf-8")
    for path, stamp in (("other/spec.toml", 20), ("paper/spec.toml", 10),
                        ("other-talk/talk.toml", 20), ("talks/progress-update/talk.toml", 10)):
        os.utime(example / path, (stamp, stamp))

    other, main = _status(cli, example, "paper")["papers"]
    assert [row["name"] for row in (other, main)] == ["other", "main"]
    assert other["venue"]["record"] is None
    assert other["build"]["pdf"] == "other/custom.pdf"
    assert all(not r["subject"].startswith("other/") for r in main["readiness"]["results"])
    assert any(r["rule"] == "R-08" and r["status"] == "FAIL" for r in other["readiness"]["results"])

    other, progress = _status(cli, example, "talk")["talks"]
    assert [row["name"] for row in (other, progress)] == ["other", "progress-update"]
    assert other["plan"]["record"] is None
    assert other["layout_checks"][0]["status"] == "UNKNOWN"
    assert progress["plan"]["record"]["stage_source"] == "confirmed"
