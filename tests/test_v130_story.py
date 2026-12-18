"""1.3 sprint 5, the storyteller (C9, PLAN_v1.3.0_sprints_r3 §3, S1-S5): `steward story` facts with sources, the
template, R-94 (advisory, stale is INCOMPLETE), `story check` and the page only on request."""

from __future__ import annotations

import json

from conftest import one
from steward import story

GOOD = """# The story of toy

| Version | Date | What changed | Signed |
|---|---|---|---|
| 1 | 2026-12-07 | first version | T |

## The problem
People cannot compare methods on the same data.
## What it does
It checks the declared benchmark, like a referee who reads the rules first.
## How it works
1. Decisions are recorded ([DECISIONS](DECISIONS.md)).
## Inputs and outputs
- In: the toy data, declared in the steward configuration ([config](../steward.toml)).
## A worked example
A person runs the check.
## What it does not do
It does not judge the science.
## How the claims are tested
- The rules are evaluated by steward check ([config](../steward.toml)).
## Where things stand
- Decisions so far ([DECISIONS](DECISIONS.md)).
## Glossary
- **Gate**: a named set of required rules.

---
Signed: 2026-12-07 · T · model-x
"""


def _write(example, text=GOOD):
    p = example / "development/STORY.md"
    p.write_text(text)
    return p


def test_template_has_every_section_and_the_skill_is_listed(cli, example):
    from steward.resources import skills_dir

    code, out, _ = cli("story", "template", "--repo", example)
    assert code == 0 and out.startswith("# The story of ")
    secs = story.sections(out)
    assert all(s in secs for s in story.SECTIONS), [s for s in story.SECTIONS if s not in secs]
    assert (skills_dir() / "storyteller/SKILL.md").is_file()
    code, _, _ = cli("story", "template", "--write", "--repo", example)
    assert code == 0 and (example / "development/STORY.md").is_file()
    code, _, err = cli("story", "template", "--write", "--repo", example)
    assert code != 0 and "exists" in err  # never overwrites a story


def test_story_facts_each_have_a_source_and_audiences_select_sections(cli, example):
    code, out, _ = cli("story", "--repo", example, "--format", "json")
    doc = json.loads(out)
    assert code == 0 and doc["schema"] == "steward.story/0.1" and doc["for"] == "newcomer"
    assert doc["facts"] and all(f["source"] and f["text"] for f in doc["facts"])
    assert all(f["section"] in story.SECTIONS for f in doc["facts"])
    assert any(f["source"].startswith("development/DECISIONS.md:") for f in doc["facts"])
    _, out, _ = cli("story", "--repo", example, "--for", "report", "--format", "json")
    rep = json.loads(out)
    assert rep["sections"] == ["Where things stand"]
    assert {f["section"] for f in rep["facts"]} <= {"Where things stand"}
    _, text, _ = cli("story", "--repo", example)
    assert "No story yet at development/STORY.md" in text


def test_r94_stale_when_a_linked_record_changes(cli, example):
    _, rep = cli.check(example)
    assert one(rep, "R-94")["status"] == "NOT_APPLICABLE"
    _write(example)
    _, rep = cli.check(example)
    assert one(rep, "R-94")["status"] == "INCOMPLETE" and "stamp" in one(rep, "R-94")["reason"]
    code, out, _ = cli("story", "stamp", "--repo", example)
    assert code == 0 and "stamped 2 source(s)" in out
    _, rep = cli.check(example)
    assert one(rep, "R-94")["status"] == "PASS", one(rep, "R-94")
    with open(example / "development/DECISIONS.md", "a") as f:
        f.write("\n- a later decision\n")
    code, rep = cli.check(example)
    r = one(rep, "R-94")
    assert r["status"] == "INCOMPLETE" and r["details"][0]["path"] == "development/DECISIONS.md"
    default = next(g for g in rep["verdict"]["gates"] if g["name"] == "default")
    assert "R-94" not in json.dumps(default.get("blocking", []))  # advisory: never blocks the default gate
    cli("story", "stamp", "--repo", example)
    _, rep = cli.check(example)
    assert one(rep, "R-94")["status"] == "PASS"


def test_story_check_flags_an_unlinked_line_and_a_wrong_number(cli, example):
    _write(example)
    code, out, _ = cli("story", "check", "--repo", example)
    assert code == 0, out
    bad = GOOD.replace("- Decisions so far ([DECISIONS](DECISIONS.md)).",
                       "- 4711 decisions so far ([DECISIONS](DECISIONS.md)).\n- Shipped to everyone.")
    _write(example, bad.replace("Signed: 2026-12-07 · T · model-x", "Signed: YYYY-MM-DD"))
    code, out, _ = cli("story", "check", "--repo", example)
    assert code == 1
    assert "number_not_in_source" in out and "4711" in out
    assert "unlinked" in out and "unsigned" in out
    found = story.check(example, example / "development/STORY.md")
    assert {f["code"] for f in found} == {"number_not_in_source", "unlinked", "unsigned"}


def test_page_only_on_request_and_rebuilt_identically(cli, example, tmp_path):
    p = _write(example)
    cli("story", "--repo", example)
    cli("story", "check", "--repo", example)
    assert not list(example.rglob("*.html"))  # no page unless asked
    a, b = tmp_path / "a.html", tmp_path / "b.html"
    assert cli("story", "page", "--repo", example, "--output", a)[0] == 0
    assert cli("story", "page", str(p), "--repo", example, "--output", b)[0] == 0
    html = a.read_text()
    assert html == b.read_text()  # the same file gives the same page
    assert html.startswith("<!DOCTYPE html>") and "<script" not in html and "http" not in html.split("<body>")[0]
    assert '<a href="DECISIONS.md">DECISIONS</a>' in html
