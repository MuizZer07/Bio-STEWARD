"""1.8.0 part A (STW-094, STW-095): incident records, the reports that wait, and `steward research affected`."""

import json
import tomllib

import pytest

from conftest import codes
from test_v0120_features import gsh, xproj  # noqa: F401
from test_v0180_records import _by, _cfg

SUBJECT = "development/research/quiet-check.toml"
GOOD = '''schema = "steward.research/1"
id = "quiet-check"
title = "A quiet check in a tool"
kind = "incident"
status = "done"
date = 2026-12-29

[incident]
report = "incidents/report.md"
names = ["leftpad==1.2", "GSE7621", "10.1000/xyz.1"]

[[incident.facts]]
text = "The module was shipped encrypted"
source = "https://example.org/a"

[[incident.facts]]
text = "Nobody asked why"
inference = true

[[incident.covered]]
text = "Research records are checked"
by = "R-76"

[[incident.covered]]
text = "There is a test"
by = "tests/test_net.py::test_no_network"

[[incident.gaps]]
text = "Nothing notices a new way out"
checked = "src/ and docs/: no list"

[[incident.lessons]]
text = "Say what is new in the signed text"
choice = "adopt"
decision = "2026-12-29"
task = "T-1"
'''


@pytest.fixture
def project(xproj):
    _cfg(xproj, '\n[research]\nincidents = "incidents"\n')
    for rel, text in {"incidents/report.md": "# Report\n", SUBJECT: GOOD, "tests/test_net.py": "def test_no_network():\n    pass\n",
                      "development/DECISIONS.md": "# Decisions\n\n## 2026-12-29 — lessons\n"}.items():
        (xproj / rel).parent.mkdir(parents=True, exist_ok=True)
        (xproj / rel).write_text(text)
    return xproj


def change(project, old, new):
    text = (project / SUBJECT).read_text()
    assert old in text
    (project / SUBJECT).write_text(text.replace(old, new, 1))


def r76(cli, project):
    return _by(cli.check(project, "research")[1], "R-76")[SUBJECT]


def test_a_complete_record_passes(cli, project):
    r = r76(cli, project)
    assert r["status"] == "PASS", r


@pytest.mark.parametrize("old, new, code", [
    ('source = "https://example.org/a"\n', "", "fact_unsourced"),
    ("inference = true", "inference = false", "fact_unsourced"),
    ('by = "R-76"', 'by = "R-999"', "covered_missing"),
    ('by = "R-76"', 'by = "R-43"', "covered_off"),
    ("::test_no_network", "::test_gone", "covered_missing"),
    ('checked = "src/ and docs/: no list"\n', "", "gap_unchecked"),
    ('choice = "adopt"\n', "", "lesson_open"),
    ('decision = "2026-12-29"\n', "", "lesson_undecided"),
    ('decision = "2026-12-29"', 'decision = "2026-01-01"', "lesson_undecided"),
    ('task = "T-1"\n', "", "lesson_no_task"),
    ('report = "incidents/report.md"', 'report = "incidents/gone.md"', "report_missing"),
    ('status = "done"', 'status = "draft"', "draft"),
])
def test_what_is_missing_is_named(cli, project, old, new, code):
    change(project, old, new)
    r = r76(cli, project)
    assert r["status"] == "INCOMPLETE" and codes(r) == {f"R-76.{code}"}, r


def test_a_rule_that_is_configured_but_optional_counts_as_off(cli, project):
    change(project, 'by = "R-76"', 'by = "R-43"')
    _cfg(project, "\n[release]\nrequired = []\n")
    assert codes(r76(cli, project)) == {"R-76.covered_off"}
    (project / "steward.toml").write_text((project / "steward.toml").read_text().replace("required = []", "required = []\nreview_required = true"))
    assert r76(cli, project)["status"] == "PASS"  # on, whatever its own result is


def test_a_declined_lesson_needs_no_task_and_facts_are_needed(cli, project):
    change(project, 'choice = "adopt"\ndecision = "2026-12-29"\ntask = "T-1"', 'choice = "decline"\ndecision = "2026-12-29"')
    assert r76(cli, project)["status"] == "PASS"
    text = (project / SUBJECT).read_text()
    (project / SUBJECT).write_text(text[:text.index("[[incident.facts]]")] + text[text.index("[[incident.covered]]"):])
    assert codes(r76(cli, project)) == {"R-76.no_facts"}


def waiting(cli, project):
    code, out, err = cli("next", "--repo", project, "--format", "json")
    assert code == 0, err
    return [r for r in json.loads(out)["waiting_on_human"] if r["kind"] == "incident"]


def test_next_lists_a_report_without_a_record_and_an_open_lesson(cli, project):
    assert waiting(cli, project) == []
    (project / "incidents/.DS_Store").write_text("x")
    (project / "incidents/new one.md").write_text("# New\n")
    rows = waiting(cli, project)
    assert [r["source"] for r in rows] == ["incidents/new one.md"] and "research new incident" in rows[0]["command"]
    change(project, 'choice = "adopt"\n', "")
    assert {r["source"] for r in waiting(cli, project)} == {"incidents/new one.md", SUBJECT}
    code, out, _ = cli("next", "--repo", project, "--brief")
    assert code == 0 and "quiet-check: 1 lesson" in out


def test_without_the_setting_next_says_nothing_about_a_folder(cli, project):
    (project / "incidents/new.md").write_text("# New\n")
    (project / "steward.toml").write_text((project / "steward.toml").read_text().replace('incidents = "incidents"', ""))
    assert waiting(cli, project) == []


def test_new_writes_a_draft_with_its_report(cli, project):
    (project / "incidents/two.md").write_text("# Two\n")
    code, out, err = cli("research", "new", "incident", "two", "--title", "Two", "--report", "incidents/two.md", "--repo", project)
    assert code == 0, err
    doc = tomllib.loads((project / "development/research/two.toml").read_text())
    assert doc["status"] == "draft" and doc["incident"]["report"] == "incidents/two.md"
    r = _by(cli.check(project, "research")[1], "R-76")["development/research/two.toml"]
    assert "R-76.draft" in codes(r) and "R-76.invalid" not in codes(r)
    assert cli("research", "new", "incident", "three", "--title", "T", "--report", "incidents/gone.md", "--repo", project)[0] != 0
    assert cli("research", "new", "gaps", "four", "--title", "T", "--report", "incidents/two.md", "--repo", project)[0] != 0
    assert not (project / "development/research/three.toml").exists()
    code, out, _ = cli("research", "list", "--repo", project)
    assert "quiet-check" in out and "two" in out
    assert cli("task", "template", "incident-review")[0] == 0


# ---------------------------------------------------------------- A5
def affected(cli, project):
    code, out, err = cli("research", "affected", "quiet-check", "--repo", project)
    assert code == 0, err
    return out


def test_affected_finds_a_package_an_accession_and_a_doi(cli, project):
    (project / "requirements.txt").write_text("leftpad==1.2\nleftpadding==1.2\n")
    (project / "uv.lock").write_text('version = 1\n[[package]]\nname = "leftpad"\nversion = "1.3"\n')
    _cfg(project, "\n[studies]\n")
    (project / "development/studies").mkdir()
    (project / "development/studies/s1.toml").write_text(
        'schema = "steward.study/1"\nid = "s1"\ntitle = "t"\n\n[[inputs]]\nid = "x"\naccession = "GSE7621"\n')
    (project / "refs.bib").write_text("@article{a,\n  doi = {10.1000/XYZ.1},\n}\n@article{b,\n  doi = {10.1000/xyz.12},\n}\n")
    out = affected(cli, project)
    assert "requirements.txt: leftpad==1.2 (this version)" in out
    assert "uv.lock: leftpad 1.3 (another version)" in out
    assert "leftpadding" not in out
    assert "development/studies/s1.toml:7" in out and "refs.bib:2" in out and "refs.bib:5" not in out
    assert "not found" not in out


def test_a_miss_says_what_was_searched_and_never_not_affected(cli, project):
    out = affected(cli, project)
    assert out.count("not found in the records searched") == 3 and "not affected" not in out.lower()
    for word in ("dependency files", "study records", "citations", "pins", "reference snapshots"):
        assert word in out
    assert "installed" in out  # what it did not look at


def test_affected_needs_an_incident_with_names(cli, project):
    assert cli("research", "affected", "nobody", "--repo", project)[0] != 0
    change(project, 'names = ["leftpad==1.2", "GSE7621", "10.1000/xyz.1"]', "names = []")
    code, _, err = cli("research", "affected", "quiet-check", "--repo", project)
    assert code != 0 and "names" in err
