"""1.8.0 (STW-102): the Hangar: what Steward can do for a project, what is on, and what is still done by hand."""

import hashlib
import json
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

from steward import cli as steward_cli
from steward import hangar
from steward.models import StewardConfig, load_config
from steward.resources import skills_dir
from test_v0120_features import xproj  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]


def put(root, rel, text):
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text)


def says(cli, *args):
    code, out, err = cli("hangar", *args)
    assert code == 0, err
    return out


def doc(cli):
    return json.loads(says(cli, "--format", "json"))


def everything(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file() and ".git/" not in p.as_posix()}


# ---------------------------------------------------------------- the cards
def test_every_command_skill_and_table_has_exactly_one_card():
    import argparse

    cards = hangar.cards()
    sub = next(a for a in steward_cli.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    for key, want in (("commands", set(sub.choices)), ("tables", set(StewardConfig.model_fields)), ("skills", {p.parent.name for p in skills_dir().glob("*/SKILL.md")})):
        got = [x for c in cards for x in c[key]]
        assert sorted(got) == sorted(want), (key, set(got) ^ want, [x for x in got if got.count(x) > 1])
    assert len({c["id"] for c in cards}) == len({c["name"] for c in cards}) == len(cards)


def test_every_card_is_whole_short_and_its_command_exists():
    parser = steward_cli.build_parser()
    for c in hangar.cards():
        assert (ROOT / c["guide"]).is_file(), c["id"]
        assert all(len(c[k]) <= n for k, n in (("name", 32), ("line", 95), ("when", 80), ("gives", 45), ("does", 60), ("gets", 60), ("say", 70))), c["id"]
        assert c["start"].startswith("steward ")
        words = c["start"].replace("COMMAND", "true").split()[1:]
        try:
            parser.parse_args(words)
        except SystemExit as e:
            assert e.code == 0 or words[-1] == "--help", c["start"]
        if c.get("table"):
            StewardConfig.model_validate({"steward": {"schema": "steward.toml/0.2", "repo_id": "35efd4fd-c6ff-4f9e-ad04-9fe868a9b7fa", "project": "p"}, **tomllib.loads(c["table"])})
        svg = hangar.picture(c)
        assert svg.startswith("<svg") and max(map(int, re.findall(r' y="(\d+)" text-anchor', svg))) <= 122, c["id"]


def test_the_manual_is_one_screen(cli, xproj):  # noqa: F811
    for c in hangar.cards():
        text = says(cli, "manual", c["id"])
        assert len(text.splitlines()) <= 14 and c["say"] in text
    m = json.loads(says(cli, "manual", "studies", "--format", "json"))["manual"]
    assert m["words"] > 5 and "270 MB" in m["download"] and m["picture"].startswith("<svg")
    code, _, err = cli("hangar", "manual", "nothing")
    assert code != 0 and "there are: story" in err


# ---------------------------------------------------------------- what it suggests
def test_a_new_project_gets_no_suggestion_and_nothing_is_written(cli, xproj):  # noqa: F811
    before = everything(xproj)
    d = doc(cli)
    assert d["suggestions"] == [] and len(d["modules"]) == len(hangar.cards()) and {m["id"] for m in d["modules"] if m["on"]} >= {"checks", "toolkit"}
    assert "Available" in says(cli) and everything(xproj) == before


NOTES = "# What we decided\n\n## 2026-11-02: use donors as groups\nBecause cells of one donor are alike.\n\n- a list\n\n## 2026-11-20 - drop cohort C\n- **Quote:** \"too small\"\n"
TEX = "\\documentclass{article}\n\\usepackage[a4paper,margin=25mm]{geometry}\n\\begin{document}\nWe found 1,353 genes in 48 samples (AUROC 0.913, 95\\% CI 0.88 to 0.94). In 2024 % 77\n\\end{document}\n"


def test_what_is_done_by_hand_is_found_with_its_file(cli, xproj):  # noqa: F811
    put(xproj, "notes/decisions.md", NOTES)
    put(xproj, "draft/paper.tex", TEX)
    put(xproj, "tests/decisions.md", NOTES)                                        # not of the project's own work
    put(xproj, "inner/steward.toml", "x = 1")
    put(xproj, "inner/decisions.md", "## 2026-01-01: another project\nx\n")
    got = {s["module"]: s for s in doc(cli)["suggestions"]}
    assert got["decisions"]["kind"] == "import" and "2 decisions from notes/decisions.md" in got["decisions"]["title"] and got["decisions"]["file"] == "notes/decisions.md"
    assert "6 numbers in draft/paper.tex" in got["paper"]["title"]


@pytest.mark.parametrize("files, module", [
    ({"a.py": "x = 'GSE12345'", "b.R": 'read("data/GSE12345_counts.txt")'}, "studies"),
    ({"job.sh": "#!/bin/sh\n#SBATCH --time=10:00:00\npython x.py\n"}, "runs"),
    ({"LICENSE": "MIT", "uv.lock": "version = 1\n"}, "licence"),
    ({"README.md": "word " * 1300}, "story"),
])
def test_each_sign(cli, xproj, files, module):  # noqa: F811
    toml = xproj / "steward.toml"
    toml.write_text(re.sub(r"(?ms)^\[(run|licence|studies|story)\]\n.*?(?=^\[|\Z)", "", toml.read_text()))
    for rel, text in files.items():
        put(xproj, rel, text)
    s = next(s for s in doc(cli)["suggestions"] if s["module"] == module)
    assert s["kind"] == "on" and s["file"] in files and s["command"] == f"steward hangar on {module}"
    if module == "studies":
        (xproj / "b.R").unlink()
        assert module not in {s["module"] for s in doc(cli)["suggestions"]}         # one file that names a number is no habit


def test_a_program_gets_exactly_the_plan_that_was_shown(cli, xproj):  # noqa: F811
    put(xproj, "notes/decisions.md", NOTES)
    number = re.search(r"^Plan ([0-9a-f]{32})$", says(cli, "import", "decisions"), re.M)[1]
    put(xproj, "notes/decisions.md", NOTES + "\n## 2026-12-01: One more\nLater.\n")
    before = everything(xproj)
    code, _, err = cli("hangar", "import", "decisions", "--plan", number)
    assert code != 0 and "no longer the plan" in err and everything(xproj) == before
    number = re.search(r"^Plan (.*)$", says(cli, "import", "decisions"), re.M)[1]
    assert "done" in says(cli, "import", "decisions", "--plan", number) and "One more" in (xproj / "development/DECISIONS.md").read_text()
    assert cli("hangar", "import", "decisions", "--plan", number)[0] != 0      # once


def test_three_at_most_and_not_for_me_stays_with_the_person(cli, xproj):  # noqa: F811
    put(xproj, "notes/decisions.md", NOTES)
    put(xproj, "draft/paper.tex", TEX)
    put(xproj, "job.sh", "nohup python x.py &\n")
    put(xproj, "README.md", "word " * 1300)
    assert len(doc(cli)["suggestions"]) == 3
    assert "hangar undo decisions" in says(cli, "no", "decisions", "--why", "my own way")
    d = doc(cli)
    assert "decisions" not in {s["module"] for s in d["suggestions"]} and d["not_for_me"][0] | {"at": ""} == {"module": "decisions", "at": "", "why": "my own way"}
    assert subprocess.run(["git", "check-ignore", "-q", hangar.MUTED], cwd=xproj).returncode == 0 or ".steward/" in (xproj / ".gitignore").read_text()
    says(cli, "undo", "decisions")
    assert "decisions" in {s["module"] for s in doc(cli)["suggestions"]}
    assert "A tool for this: Copy" in cli("next")[1] and "A tool" not in cli("next", "--brief")[1]
    assert json.loads(cli("next", "--format", "json")[1])["hangar"]["module"] == "decisions"
    says(cli, "no", "all")
    assert json.loads(cli("next", "--format", "json")[1])["hangar"] is None and "A tool" not in cli("next")[1]
    assert doc(cli)["suggestions"] == [] and "Suggested" not in says(cli)
    assert "again" in says(cli, "undo", "all") and len(doc(cli)["suggestions"]) == 3
    (xproj / hangar.MUTED).write_text('{"no": [1]}')
    assert doc(cli)["not_for_me"] == []


# ---------------------------------------------------------------- import
def test_import_shows_first_and_never_touches_the_file_it_reads(cli, xproj):  # noqa: F811
    put(xproj, "notes/decisions.md", NOTES)
    put(xproj, "docs/adr/0001-storage.md", "# Keep files as Parquet\n\nDate: 2026-10-05\n\nCSV was too slow.\n")
    before = everything(xproj)
    out = says(cli, "import", "decisions")
    assert "this would happen" in out and "3 decisions" in out and "## 2026-10-05: Keep files as Parquet" in out and "--yes" in out and everything(xproj) == before
    says(cli, "import", "decisions", "--yes")
    after = everything(xproj)
    log = "development/DECISIONS.md"
    assert {k for k in after if after[k] != before.get(k)} == {log}
    text = (xproj / log).read_text()
    assert "- **Taken from:** notes/decisions.md, line 3" in text and "Because cells of one donor are alike.\n\n- a list" in text
    from steward import decisions

    got = decisions.recorded(xproj, load_config(xproj))
    assert [e["date"] for e in got] == ["2026-11-20", "2026-11-02", "2026-10-05"] and got[0]["quotes"][0]["text"] == '"too small"'
    assert "decisions" not in {s["module"] for s in doc(cli)["suggestions"]}
    code, _, err = cli("hangar", "import", "decisions", "--yes")
    assert code != 0 and "no decision" in err                                      # nothing comes in twice


def test_import_of_a_paper_leaves_the_text_and_the_checks_read_it(cli, xproj):  # noqa: F811
    put(xproj, "draft/paper.tex", TEX)
    before = everything(xproj)
    out = says(cli, "import", "paper")
    assert "draft/numbers-in-the-text.md" in out and "| 4 | 1,353 |" in out and "NO-GO" in out and everything(xproj) == before
    says(cli, "import", "paper", "--yes")
    after = everything(xproj)
    assert {k for k in after if after[k] != before.get(k)} == {"draft/spec.toml", "draft/venue.toml", "draft/values.toml", "draft/numbers-in-the-text.md", "steward.toml"}
    assert load_config(xproj).paper["main"].dir == "draft"
    assert "| 4 | 1,353 |" in (xproj / "draft/numbers-in-the-text.md").read_text() and tomllib.loads((xproj / "draft/values.toml").read_text())
    code, out, err = cli("check", "paper", "--summary")
    assert "FAIL" not in out.replace("FAIL 0", "") and "R-08" in out, out + err        # it says what is still open, and nothing breaks
    assert "paper" not in {s["module"] for s in doc(cli)["suggestions"]}


def test_only_some_modules_have_an_import(cli, xproj):  # noqa: F811
    code, _, err = cli("hangar", "import", "story")
    assert code != 0 and "decisions, paper" in err


def test_a_link_is_never_followed(cli, xproj, tmp_path):  # noqa: F811
    (tmp_path / "outside.md").write_text(NOTES)
    (xproj / "decisions.md").symlink_to(tmp_path / "outside.md")
    assert not doc(cli)["suggestions"]
    put(xproj, "notes/decisions.md", NOTES)
    log = xproj / "development/DECISIONS.md"
    log.unlink(missing_ok=True)
    log.symlink_to(tmp_path / "outside.md")
    assert cli("hangar", "import", "decisions", "--yes")[0] != 0 and (tmp_path / "outside.md").read_text() == NOTES


# ---------------------------------------------------------------- on and off
def test_on_then_off_leaves_no_trace(cli, xproj):  # noqa: F811
    (xproj / ".claude/skills").mkdir(parents=True)
    before = everything(xproj)
    out = says(cli, "on", "licence")
    assert "this would happen" in out and "words that your agent loads" in out and everything(xproj) == before
    says(cli, "on", "licence", "--yes")
    assert (xproj / ".claude/skills/licence-compliance/SKILL.md").is_file()
    assert next(m for m in doc(cli)["modules"] if m["id"] == "licence")["switch"] == "off"
    assert "remove" in says(cli, "off", "licence") and (xproj / ".claude/skills/licence-compliance").is_dir()
    says(cli, "off", "licence", "--yes")
    assert everything(xproj) == before and (xproj / ".claude/skills").is_dir() and not (xproj / ".claude/skills/licence-compliance").exists()


def test_off_keeps_what_somebody_changed_or_added(cli, xproj):  # noqa: F811
    (xproj / ".claude/skills").mkdir(parents=True)
    for change in ("SKILL.md", "my-notes.md"):
        says(cli, "on", "story", "--yes")
        p = xproj / ".claude/skills/storyteller" / change
        p.write_text((p.read_text() if p.exists() else "") + "mine\n")
        assert "Stays: .claude/skills/storyteller" in says(cli, "off", "story", "--yes") and p.is_file()
        import shutil

        shutil.rmtree(p.parent)


def test_on_adds_a_table_once_and_says_when_the_policy_is_signed(cli, xproj):  # noqa: F811
    toml = xproj / "steward.toml"
    toml.write_text(re.sub(r"(?ms)^\[studies\]\n.*?(?=^\[|\Z)", "", toml.read_text()))
    old = toml.read_text()
    assert "steward init --skills" in says(cli, "on", "studies", "--yes")            # no folder for skills yet
    assert load_config(xproj).studies and toml.read_text().startswith(old.rstrip("\n"))
    now = toml.read_text()
    says(cli, "on", "studies", "--yes")
    assert toml.read_text() == now


def test_what_everything_needs_cannot_go(cli, xproj):  # noqa: F811
    code, _, err = cli("hangar", "off", "checks", "--yes")
    assert code != 0 and "cannot be switched off" in err


# ---------------------------------------------------------------- what the independent review of 2026-12-30 found
LOG = "development/DECISIONS.md"


def test_the_bytes_that_are_there_stay(cli, xproj):  # noqa: F811
    put(xproj, "notes/decisions.md", NOTES)
    p = xproj / LOG
    p.parent.mkdir(exist_ok=True)
    old = "# Log\r\n\r\n## 2026-01-01: Caf\u00e9\r\nOld.\r\n\r\n\r\n".encode()
    p.write_bytes(old)
    p.chmod(0o600)
    says(cli, "import", "decisions", "--yes")
    new = p.read_bytes()
    assert new.startswith(old) and new.count(b"\n") == new.count(b"\r\n") and p.stat().st_mode & 0o777 == 0o600
    p.write_bytes(b"# Log\n\n## 2026-01-01: Caf\xe9\nOld.\n")                    # not UTF-8: never guessed at
    was = p.read_bytes()
    assert cli("hangar", "import", "decisions", "--yes")[0] != 0 and p.read_bytes() == was


HARD = """# Notes

Some words before.

## Decisions 2026

### 2026-03-01: One
Text one.

#### Why
Because.

#### 2026 numbers
More.

### 2026-03-02 Two
```
## 2026-03-09: only an example
```
- **Muiz (2026-03-02):** "yes"

### 2026-03-02 Two
Another one of the same day and name.

## Later ideas
nothing dated here
"""


def test_every_decision_comes_in_whole_and_can_be_read_back(cli, xproj):  # noqa: F811
    from steward import decisions

    put(xproj, "notes/decisions.md", HARD)
    says(cli, "import", "decisions", "--yes")
    got = [e for e in decisions.recorded(xproj, load_config(xproj)) if e["heading"].startswith("2026-")]
    assert sorted(e["title"] for e in got) == ["One", "Two", "Two"]
    one = next(e["body"] for e in got if e["title"] == "One")
    assert "**Why**" in one and "Because." in one and "**2026 numbers**" in one and "More." in one and "line 7" in one
    assert "nothing dated here" not in (xproj / LOG).read_text()
    assert cli("hangar", "import", "decisions", "--yes")[0] != 0                   # not twice


def test_adr_files_and_what_is_not_taken(cli, xproj):  # noqa: F811
    put(xproj, "docs/adr/0001-a.md", "---\nstatus: accepted\ndate: 2026-04-01\n---\n# Use Parquet #\n\n## Context\nCSV is slow.\n\n## Decision\nParquet.\n")
    put(xproj, "docs/adr/0002-b.md", "# Use Mongo\n\nDate: 2026-04-02\n\n## Status\n\nRejected\n\n## Decision\nMongo.\n")
    put(xproj, "docs/adr/0003-c.md", "# No day\n\n## Status\n\nAccepted\n")
    (xproj / "docs/adr/0004-d.md").write_bytes(b"# Caf\xe9\n\nDate: 2026-04-03\n")
    put(xproj, "docs/decision-trees.md", "## 2026-04-05: a tree\nx\n")
    out = says(cli, "import", "decisions")
    for words in ("0002-b.md, line 1: its status is", "0003-c.md: it has no date", "0004-d.md: it is not UTF-8"):
        assert "Not taken: docs/adr/" + words in out
    says(cli, "import", "decisions", "--yes")
    text = (xproj / LOG).read_text()
    assert "## 2026-04-01: Use Parquet" in text and "- status: accepted" in text and "**Decision**\nParquet." in text
    assert "Mongo" not in text and "a tree" not in text
    code, _, err = cli("hangar", "import", "decisions", "--yes")
    assert code != 0 and "Not taken" in err


def test_a_code_block_that_never_ends(cli, xproj):  # noqa: F811
    from steward import decisions

    put(xproj, "notes/decisions.md", "## 2026-05-01: Open\n```\ncode\n")
    says(cli, "import", "decisions", "--yes")
    put(xproj, "notes/decisions.md", "## 2026-05-01: Open\n```\ncode\n```\n\n## 2026-05-02: Next\nx\n")
    says(cli, "import", "decisions", "--yes")
    assert "Next" in {e["title"] for e in decisions.recorded(xproj, load_config(xproj))}
    was = "# Log\n\n## 2026-01-01: a\n```\nnever closed\n"
    put(xproj, LOG, was)
    code, _, err = cli("hangar", "import", "decisions", "--yes")
    assert code != 0 and "never ends" in err and (xproj / LOG).read_text() == was


def test_a_long_decision_is_shown_whole(cli, xproj):  # noqa: F811
    put(xproj, "notes/decisions.md", "## 2026-05-01: Long\n" + "word word\n" * 900 + "the last line\n")
    assert "the last line" in says(cli, "import", "decisions")


def test_a_paper_in_the_main_folder_and_a_values_file_that_is_there(cli, xproj):  # noqa: F811
    put(xproj, "paper.tex", TEX.replace("48 samples", "48 sam\x07ples"))
    put(xproj, "values.toml", "mine = 1\n")
    out = says(cli, "import", "paper", "--yes")
    assert "values.toml: is there already" in out and (xproj / "values.toml").read_text() == "mine = 1\n"
    assert "\x07" not in (xproj / "numbers-in-the-text.md").read_text() and load_config(xproj).paper["main"].main == "paper.tex"
    assert "paper" not in {s["module"] for s in doc(cli)["suggestions"]}
    assert cli("hangar", "import", "paper", "--yes")[0] != 0


def test_all_or_nothing(cli, xproj, monkeypatch):  # noqa: F811
    put(xproj, "draft/paper.tex", TEX)
    before = everything(xproj)
    monkeypatch.setattr(hangar, "_append", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    code, _, err = cli("hangar", "import", "paper", "--yes")
    assert code != 0 and "nothing was changed" in err and everything(xproj) == before


def test_on_never_touches_agents_md_and_completes_a_half_skill(cli, xproj):  # noqa: F811
    (xproj / ".claude/skills").mkdir(parents=True)
    put(xproj, "AGENTS.md", "mine\r\n<!-- steward:begin -->\nold\n<!-- steward:end -->\n")
    before = (xproj / "AGENTS.md").read_bytes()
    says(cli, "on", "licence", "--yes")
    assert (xproj / "AGENTS.md").read_bytes() == before
    skill = xproj / ".claude/skills/licence-compliance"
    names = sorted(p for p in skill.rglob("*") if p.is_file())
    names[0].unlink()
    says(cli, "on", "licence", "--yes")
    assert names[0].is_file()


def test_a_suggestion_goes_when_it_is_followed(cli, xproj):  # noqa: F811
    toml = xproj / "steward.toml"
    toml.write_text(re.sub(r"(?ms)^\[(run|licence|studies|story)\]\n.*?(?=^\[|\Z)", "", toml.read_text()))
    (xproj / ".claude/skills").mkdir(parents=True)
    put(xproj, "LICENSE", "MIT")
    put(xproj, "uv.lock", "version = 1\n")
    put(xproj, "README.md", "word " * 1300)
    seen = {s["module"] for s in doc(cli)["suggestions"]}
    assert {"licence", "story"} <= seen
    for m in ("licence", "story"):
        says(cli, "on", m, "--yes")
    assert not {"licence", "story"} & {s["module"] for s in doc(cli)["suggestions"]}


def test_a_damaged_answer_file_is_not_written_over(cli, xproj):  # noqa: F811
    put(xproj, hangar.MUTED, "{broken")
    assert cli("hangar", "no", "story")[0] != 0 and (xproj / hangar.MUTED).read_text() == "{broken"
    (xproj / hangar.MUTED).unlink()
    says(cli, "no", "all")
    assert "undo all" in says(cli, "undo", "story")


def taken(text, rel="notes/decisions.md"):
    got, left = hangar._read(text, rel)
    return [(e["date"], e["title"]) for e in got], left, got


def test_a_file_with_several_decisions_is_a_log_wherever_it_stands():
    adr = "docs/decisions/team.md"
    assert taken("# Team\n\n## 2026-01-17: A\nDate: 2026-01-17\na\n\n## 2026-01-18: B\nDate: 2026-01-18\nb\n", adr)[0] == [("2026-01-17", "A"), ("2026-01-18", "B")]
    assert taken("# Decisions\n\n## Use Postgres\nDate: 2026-01-05\nx\n\n## Use Redis\nDate: 2026-02-05\ny\n", adr)[0] == [("2026-01-05", "Use Postgres"), ("2026-02-05", "Use Redis")]
    names, left, _ = taken("# More\n\n## 2026-01-17: A\nStatus: Rejected\n\n## 2026-01-18: B\nStatus: Accepted\n", adr)
    assert names == [("2026-01-18", "B")] and left == [f"{adr}, line 3: its status is “Rejected”"]
    assert taken("---\ntitle: Use Parquet\ndate: 2026-04-01\n---\n\nBecause it is small.\n", adr)[0] == [("2026-04-01", "Use Parquet")]
    assert taken("# Use X\n\nBecause.\n", "docs/adr/2026-04-01-use-x.md")[0] == [("2026-04-01", "Use X")]
    names, _, got = taken("---\ndate: 2026-04-01\n---\n# Use X\nBecause.\n\n## 2026-05-01: Changed\nNow Y.\n", "docs/adr/0009-x.md")
    assert names == [("2026-04-01", "Use X"), ("2026-05-01", "Changed")] and got[0]["body"] == "- date: 2026-04-01\n\nBecause."


def test_nothing_is_left_out_without_a_word():
    names, left, _ = taken("## 2026-03-01: Use Postgres\n\n## 2026-03-02: Use Redis\nfast\n")
    assert names == [("2026-03-01", "Use Postgres"), ("2026-03-02", "Use Redis")] and not left
    names, _, got = taken("# 2026-01-05: Use Postgres\nBecause it is stable.\n\n## 2026-03-01: Amended\nVersion 17.\n\n## Why\nSpeed.\n")
    assert names == [("2026-01-05", "Use Postgres"), ("2026-03-01", "Amended")] and "Because it is stable." in got[0]["body"] and "Speed." in got[0]["body"]
    names, left, _ = taken("# Notes\nthree short words\n\n## 2026-03-01: A\na\n\n## Open until 2026-09-01: which cohort?\nx\n")
    assert names == [("2026-03-01", "A")] and any("line 7: the date in" in x for x in left) and any("4 words outside" in x for x in left)
    assert taken("## 2026-03-01\n### 2026-03-01: A\na\n")[0] == [("2026-03-01", "A")]


@pytest.mark.parametrize("status, yes", [("Accepted", 1), ("✅ approved by all", 1), ("", 1), ("Declined", 0), ("Withdrawn", 0), ("Pending", 0), ("Not accepted", 0),
                                         ("Under review", 0), ("❌ Rejected", 0), ("~~Accepted~~ Superseded by 7", 0), ("Accepted, later superseded by 7", 0), ("proposed | accepted", 0), ("Accepted, then revoked", 0), ("Approved, no longer valid", 0), ("Final draft", 0), ("Implemented, later reverted", 0),
                                         ("Accepted (obsolete)", 0), ("Done? Not yet", 0), ("Accepted on 2026-01-05", 1), ("**Accepted** (2026-01-05)", 1)])
def test_only_a_clear_yes_is_a_decision(status, yes):
    text = f"# Use X\n\nDate: 2026-01-05\n\n## Status\n\n{status}\n\n## Decision\nX.\n"
    for rel in ("docs/adr/0001-x.md", "notes/decisions.md"):
        names, left, _ = taken(text, rel)
        assert len(names) == yes and len(left) == 1 - yes, (rel, names, left)


def test_only_the_day_of_the_decision_is_its_date():
    assert taken("## Use the old cluster (until 2027-06-30)\nx\n")[0] == []
    assert taken("## Use the old cluster (2027-06-30)\nx\n")[0] == [("2027-06-30", "Use the old cluster")]
    assert taken("## 2026-13-45: no such day\nx\n")[0] == []


def test_an_adr_comes_in_once_and_word_for_word(cli, xproj):  # noqa: F811
    put(xproj, "docs/adr/0001-storage.md", "# Keep files as Parquet\n\nDate: 2026-10-05\n\nCSV was too slow.\n\n## Consequences\nOne more package.\n")
    says(cli, "import", "decisions", "--yes")
    text = (xproj / LOG).read_text()
    entry = text[text.index("## 2026-10-05"):].split("\n", 3)
    assert entry[0] == "## 2026-10-05: Keep files as Parquet" and entry[1].startswith("- **Taken from:** docs/adr/0001-storage.md, line 1, on ")
    assert entry[3] == "Date: 2026-10-05\n\nCSV was too slow.\n\n**Consequences**\nOne more package.\n"


def test_more_forms_of_a_decision():
    adr = "docs/adr/0001-x.md"
    text = "# Use Postgres\nDate: 2026-01-05\nBecause it is stable.\n\n## 2026-02-01: Version 16\na\n\n## 2026-03-01: Version 17\nb\n"
    for rel in (adr, "notes/decisions.md"):
        assert [n for _, n in taken(text, rel)[0]] == ["Use Postgres", "Version 16", "Version 17"]
    for later in ("**Superceded** by [9](9.md)", "Cancelled in May", "Declined later", "Retired", "On hold", "Dropped 2026-03-01", "Overruled by the board", "### 2026-03-01: rejected"):
        assert taken(f"# Use X\nDate: 2026-01-05\n\n## Status\nAccepted\n\n{later}\n\n## Context\nx\n", adr)[0] == [], later
    for form in ("## Status: Rejected", "**Status** Rejected", "Decision status: rejected", "State: rejected"):
        names, left, _ = taken(f"# Use X\nDate: 2026-01-05\n\n{form}\n", adr)
        assert names == [] and "status" in left[0], form
    for meta in ("status:\n  - rejected", "state: rejected", "status: rejected"):
        for rel in (adr, "notes/decisions.md"):
            assert taken(f"---\n{meta}\n---\n## 2026-01-05: Use X\nx\n", rel)[0] == [], (meta, rel)
    assert taken("# Use X\nDate: 2026-01-05\n\n## Status\n### 2026-01-05: accepted\n\n## Next review\nDate: 2027-01-01\n", adr)[0] == [("2026-01-05", "Use X")]
    assert taken("## 2026-01-02: A\naa <!--\n## 2026-01-01: an example\n--> bb\n")[0] == [("2026-01-02", "A")]
    for bad in ("Status: rejected\n\n# Use X\nDate: 2026-01-05\n", "# Use X\nDate: 2026-01-05\n\n## Status\nAccepted\n\nSuperseded by ADR 9\n", "# Use X\nDate: 2026-01-05\nStatus: accepted\n\nStatus: rejected on 2026-03-01\n",
                "# Use X\nDate: 2026-01-05\n\n## Metadata\nStatus: rejected\n", "# Use X\nDate: 2026-01-05\n" + "word\n" * 60 + "Status: rejected\n",
                "# Use X\nStatus: Rejected\n\n## 2026-03-01: plan\nbuy it\n", "# Use X\nDate: 2026-01-05\n\n### Status\nRejected\n", "# Use X\nDate: 2026-01-05\n\n| Status | Rejected |\n|---|---|\n", "# Use X\nDate: 2026-01-05\n\nStatus\n------\nRejected\n",
                "---\nstatus: rejected\n---\n# Use X\n\n## 2026-01-05: a\nx\n\n## 2026-01-06: b\ny\n", "# Use X\nDate: 2026-01-05\nStatus: Active discussion\n"):
        names, left, _ = taken(bad, adr)
        assert names == [] and "status" in " ".join(left), bad
    assert taken("# Use X\nDate: 2026-01-05\nStatus: Accepted, supersedes ADR 3\n", adr)[0]
    lab = "docs/decisions/2026-01-31-lab.md"
    assert taken("# Lab meeting\n\n## 2026-01-05: drop cohort C\nx\n", lab)[0] == [("2026-01-05", "drop cohort C")]
    assert taken("---\n## 2026-01-01: A\na\n---\n## 2026-01-02: B\nb\n")[0] == [("2026-01-01", "A"), ("2026-01-02", "B")]
    assert taken("## .gitignore stays\nDate: 2026-01-02\n\n## 2026-01-02: .env is never committed\nx\n")[0] == [("2026-01-02", ".gitignore stays"), ("2026-01-02", ".env is never committed")]
    assert taken("<!--\n## 2026-01-01: an example\n-->\n## 2026-01-02: B\nb\n")[0] == [("2026-01-02", "B")]
    assert "never ends" in taken("## 2026-01-01: A\n```\n## 2026-01-02: B\n")[1][0]
    names, _, got = taken("## 2026-01-01: A\nRemove every `<!--` here.\n\n<!-- one that never ends\n\n## 2026-01-02: B\nb\n")
    assert [n for _, n in names] == ["A", "B"]
    assert taken("<!--\nDate: 2020-01-01\nStatus: accepted\n-->\n# Use X\nDate: 2026-01-05\nStatus: rejected\n", adr)[0] == []
    assert taken("# Encrypt patient records\nDate: 2026-01-05\nx\n", adr)[0] and taken("# Decisions\n\n## Rotate the logs\nDate: 2026-01-05\nx\n")[0]
    names, left, _ = taken("## 2026-01-01: A\na\n\n## Never use Redis\n\n## 2026-01-02: B\nb\n")
    assert len(names) == 2 and left == ["notes/decisions.md, line 4: “Never use Redis” has no date"]
    names, left, _ = taken("# Decision log\nDate: 2026-01-01\n\n## Use X\nx\n")
    assert names == [] and left


def test_the_same_decision_in_two_files_comes_in_once(cli, xproj):  # noqa: F811
    put(xproj, "a/decisions.md", "\ufeff## 2026-01-02: Use C#\nx\n")
    put(xproj, "b/decisions.md", "## 2026-01-02: Use C#\nx\n\n## 2026-01-02: Use C\nx\n")
    out = says(cli, "import", "decisions")
    assert out.count("## 2026-01-02: Use C#\n") == 1 and "## 2026-01-02: Use C\n" in out and "the same decision stands in a/decisions.md too" in out


def test_every_line_is_in_one_decision_or_the_file_is_named():
    """The promise itself, on files put together by chance: nothing doubled, nothing gone without a word."""
    import random

    dice = random.Random(18)
    kinds = ["# {}", "## {}", "### {}", "## 2026-01-0{d}: {}", "# 2026-01-0{d} {}", "### 2026-01-0{d}: {}", "{}", "{}", "", "Date: 2026-02-0{d}", "Status: accepted {}", "Status: rejected {}",
             "## Status", "## Date", "```", "---", "date: 2026-03-0{d}", "title: {}", "| Status | {} |", "<!-- {}", "-->", "## {} (2026-01-0{d})", "- **Muiz (2026-01-0{d}):** \"{}\"", "2026-01-0{d}", "~~~"]
    for turn in range(6000):
        rows = [dice.choice(kinds).replace("{d}", str(dice.randint(1, 9))).replace("{}", f"w{n}w") for n in range(dice.randint(1, 14))]
        if dice.random() < 0.3:
            rows = ["---", "date: 2026-03-01", "title: wtw", "---", *rows]
        text = "\n".join(rows) + "\n"
        for rel in ("docs/adr/0001-x.md", "docs/decisions/2026-04-01-y.md", "notes/decisions.md"):
            got, left = hangar._read(text, rel)
            all_ = "\n".join(e["title"] + "\n" + e["body"] for e in got)
            assert not any(re.search(r"(?m)^Status: rejected", e["body"]) for e in got if "```" not in text and "~~~" not in text and "<!--" not in text), (rel, text)
            try:
                log = "# Log\n" + "".join(hangar._entry(e) for e in got)
            except hangar.HangarError:
                continue
            cut = r"\A- \*\*Taken from:\*\* [^\n]*\n*"                              # a second import finds nothing new
            assert {hangar._key(e, hangar._body(e)) for e in got} <= {hangar._key(e, re.sub(cut, "", e["body"])) for e in hangar._read(log, "l.md", log=True)[0]}, (rel, text)
            for w in set(re.findall(r"w\d+w", text)):
                assert all_.count(w) <= 1, (rel, w, text)
                if not all_.count(w) and not left:
                    line = next(x for x in rows if w in x)
                    assert line.startswith("#") and "2026" not in line and got, (rel, w, text, got)      # only a heading over decisions


def test_a_short_later_word_is_not_already_there(cli, xproj):  # noqa: F811
    put(xproj, "notes/decisions.md", "## 2026-03-01: Threshold\nyes\n\n## 2026-03-02: Use C#\n### Use C# ##\nx\n")
    says(cli, "import", "decisions", "--yes")
    assert "## 2026-03-02: Use C#\n" in (xproj / LOG).read_text() and "**Use C#**" in (xproj / LOG).read_text()
    assert cli("hangar", "import", "decisions")[0] != 0
    put(xproj, "notes/decisions.md", "## 2026-03-01: Threshold\nno\n")
    assert "\nno\n" in says(cli, "import", "decisions")


def test_a_failed_step_leaves_no_folder(cli, xproj, monkeypatch):  # noqa: F811
    (xproj / ".claude/skills").mkdir(parents=True)
    toml = xproj / "steward.toml"
    toml.write_text(re.sub(r"(?ms)^\[story\]\n.*?(?=^\[|\Z)", "", toml.read_text()))
    monkeypatch.setattr(hangar, "_append", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    before = everything(xproj)
    code, _, err = cli("hangar", "on", "story", "--yes")
    assert code != 0 and "nothing was changed" in err and everything(xproj) == before and not any((xproj / ".claude/skills").iterdir())


def test_two_papers_in_one_folder_and_a_letter(cli, xproj):  # noqa: F811
    put(xproj, "draft/a.tex", TEX)
    put(xproj, "draft/b.tex", TEX)
    put(xproj, "mail/letter.tex", TEX.replace("We found", "Dear editor,\nWe found"))
    out = says(cli, "import", "paper")
    assert "Also in this folder: draft/b.tex" in out and "takes the next" not in out and "letter" not in out
    toml = xproj / "steward.toml"
    toml.write_text(toml.read_text() + '\n[paper.x]\ndir = "./draft"\nmain = "a.tex"\n')
    assert "paper" not in {s["module"] for s in doc(cli)["suggestions"]}


def test_a_hostile_heading_is_read_in_no_time():
    import time

    t0 = time.monotonic()
    for text in ("## " + "-" * 200_000 + "\n" + "* " * 100_000 + "\n", "# x" + " " * 200_000 + "y\nStatus: " + "* " * 100_000 + "z\n",
                 "".join(f"## 2026-01-05: d{n}\nDate: 2026-01-05\n### Status\naccepted\n" for n in range(4000)), "# a\n" + "## b\n" * 20_000):
        hangar._read(text, "docs/adr/1-x.md")
        hangar._read(text, "x.md")
    assert time.monotonic() - t0 < 6
