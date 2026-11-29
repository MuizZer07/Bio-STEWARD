"""Q02 (0.25.0, C13): review rounds. Comment files with dispositions and responses, the round's gate, what changed
since the submitted manifest (one seeded change on each worked example), and the letter."""

import json
import shutil
import subprocess
import sys
import tomllib

import pytest

from test_interface import _golden_bytes, machine_example  # noqa: F401
from test_interface_w02 import _check_golden, _valid

needs_git = pytest.mark.skipif(not shutil.which("git"), reason="needs git")


def _numbers(root, name):
    """The values registry computed now, key -> text, read independently of the review module."""
    from steward import values as v
    from steward.models import load_config

    pp = load_config(root).paper[name]
    vf = v.ValuesFile.model_validate(tomllib.loads((root / pp.rel(pp.values)).read_text(encoding="utf-8")))
    return v.compute(root, vf).text


def _seed(root, example):
    """One change in a result file, with the paper's values (and displays) rebuilt from it, as an author would."""
    if example == "toy-expression-benchmark":
        test = root / "benchmarks/splits/test.txt"
        train = root / "benchmarks/splits/train.txt"
        ids = [x for x in test.read_text(encoding="utf-8").splitlines() if x.strip()]
        donor = ids[0].split("_")[0]
        moved = [x for x in ids if x.split("_")[0] == donor]
        test.write_text("".join(f"{x}\n" for x in ids if x not in moved), encoding="utf-8")
        train.write_text(train.read_text(encoding="utf-8") + "".join(f"{x}\n" for x in moved), encoding="utf-8")
        for mode in ("table", "figure"):
            subprocess.run([sys.executable, "analysis/make_displays.py", mode], cwd=root, check=True,
                           capture_output=True)
    else:
        summary = root / "results/summary.toml"
        summary.write_text(summary.read_text(encoding="utf-8").replace("= 106", "= 107"), encoding="utf-8")


def _answer(path, disposition=None, response=None, reason=None):
    """Fill a comment file the way an author edits it."""
    import re

    text = path.read_text(encoding="utf-8")
    for key, value in (("disposition", disposition), ("reason", reason)):
        if value is not None:
            text = re.sub(rf"^{key} = .*$", f"{key} = {json.dumps(value)}", text, count=1, flags=re.M)
    if response is not None:
        text = re.sub(r'^response = """\n.*?"""', f'response = """\n{response}\n"""', text, count=1,
                      flags=re.M | re.S)
    path.write_text(text, encoding="utf-8")


def _start(cli, root, manifest, *extra):
    code, out, err = cli("paper", "manifest", "--repo", root, "--output", manifest)
    assert code == 0, err
    code, out, err = cli("review", "new", "r1", "--repo", root, "--manifest", manifest, "--received", "2026-11-20",
                         *extra)
    assert code == 0, err
    return root / "development/reviews/r1"


def test_review_round_goldens_and_seeded_change(cli, machine_example, tmp_path):  # noqa: F811
    name, root = machine_example
    paper = "main"
    before = _numbers(root, paper)
    rdir = _start(cli, root, tmp_path / "submitted.json", "--title", "The example paper")
    rec = tomllib.loads((rdir / "round.toml").read_text(encoding="utf-8"))
    assert rec["numbers_from"] == "manifest file" and rec["numbers"] == before
    assert (rdir / "submitted.json").read_bytes() == (tmp_path / "submitted.json").read_bytes()

    for cid, reviewer, text in (("R1.1", "Reviewer 1", "Please report the held-out numbers again."),
                                ("R1.2", "Reviewer 1", "Say why the test is two-sided."),
                                ("R2.1", "Reviewer 2", "Add a sensitivity analysis.")):
        code, out, err = cli("review", "new", "r1", cid, "--repo", root, "--reviewer", reviewer, "--text", text)
        assert code == 0, err

    _seed(root, name)
    code, _, err = cli("paper", "values", "--repo", root, "--write")
    assert code == 0, err
    after = _numbers(root, paper)
    changed_numbers = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    assert changed_numbers, "the seeded change must change a number"

    first = changed_numbers[0]
    code, out, err = cli("review", "link", "r1", "R1.1", "--repo", root, "--change", f"value:{first}",
                         "--task", "TASK-7")
    assert code == 0 and "linked" in out, err
    code, out, err = cli("review", "link", "r1", "R1.1", "--repo", root, "--change", f"value:{first}")
    assert code == 0 and "nothing changed" in out

    # impact: every changed number, figure and table, each unexplained one flagged
    code, out, err = cli("review", "impact", "r1", "--repo", root, "--format", "json")
    doc = _valid(json.loads(out))
    assert out == _golden_bytes(doc)
    numbers = [x for x in doc["changes"] if x["kind"] == "number"]
    assert [x["ref"] for x in numbers] == [f"value:{k}" for k in changed_numbers]
    assert all(x["before"] == before.get(x["ref"][6:]) and x["after"] == after.get(x["ref"][6:]) for x in numbers)
    sub = json.loads((tmp_path / "submitted.json").read_text(encoding="utf-8"))
    digest = {f["path"]: f["sha256"] for f in sub["files"]}
    from steward.fsutil import sha256_file

    files = {x["path"] for x in doc["changes"] if x["path"]}
    assert files == {p for p in digest if sha256_file(root / p) != digest[p]}
    kinds = {x["kind"] for x in doc["changes"]}
    if name == "toy-expression-benchmark":
        assert {x["ref"] for x in doc["changes"] if x["kind"] in ("figure", "table")} == {
            "display:donors_figure", "display:splits_table"}
    else:
        assert kinds == {"number", "build"}
    assert doc["unexplained"] == sum(x["unexplained"] for x in doc["changes"]) == \
        sum(x["kind"] != "build" for x in doc["changes"]) - 1
    linked = next(x for x in doc["changes"] if x["ref"] == f"value:{first}")
    assert linked["explained_by"] == ["R1.1"] and not linked["unexplained"]
    assert code == (1 if doc["unexplained"] else 0)  # 1: a change no comment explains
    assert doc["unexplained"] == (0 if name == "biology-geo" else len(changed_numbers) + 2 - 1)
    _check_golden(f"{name}.review_impact.json", doc)
    code, text, _ = cli("review", "impact", "r1", "--repo", root)
    assert ("UNEXPLAINED" in text) == bool(doc["unexplained"]) and "by R1.1" in text

    # the gate: not eligible while a comment lacks a disposition or a response
    code, out, err = cli("review", "status", "--repo", root, "--format", "json")
    doc = _valid(json.loads(out))
    assert code == 1 and not doc["rounds"][0]["gate"]["eligible"]
    assert [b["comment"] for b in doc["rounds"][0]["gate"]["blocking"]] == ["R1.1", "R1.2", "R2.1"]
    code, _, err = cli("review", "letter", "r1", "--repo", root)
    assert code != 0 and "not eligible" in err
    comments = rdir / "comments"
    _answer(comments / "R1.1.toml", "accepted", "The numbers are reported again from the corrected split.")
    _answer(comments / "R1.2.toml", "declined")
    code, out, _ = cli("review", "status", "r1", "--repo", root, "--format", "json")
    blocking = json.loads(out)["rounds"][0]["gate"]["blocking"]
    assert blocking == [{"comment": "R1.2", "missing": ["reason", "response"]},
                        {"comment": "R2.1", "missing": ["disposition", "response"]}]
    _answer(comments / "R1.2.toml", response="The plan fixed a two-sided test before any result.",
            reason="The test was fixed in the plan before the data were seen")
    _answer(comments / "R2.1.toml", "partly", "A sensitivity analysis on one split is added.")
    code, out, err = cli("review", "status", "--repo", root, "--format", "json")
    doc = _valid(json.loads(out))
    assert code == 0, doc["rounds"][0]["gate"]
    assert doc["rounds"][0]["gate"] == {"eligible": True, "blocking": [], "notes": []}
    assert out == _golden_bytes(doc)
    _check_golden(f"{name}.review_round.json", doc)

    code, letter, err = cli("review", "letter", "r1", "--repo", root)
    assert code == 0, err
    assert letter.index("## Reviewer 1") < letter.index("### Comment R1.1") < letter.index("### Comment R1.2") \
        < letter.index("## Reviewer 2") < letter.index("### Comment R2.1")
    assert "**Declined.** The test was fixed in the plan" in letter and "**Partly accepted.**" in letter
    assert "> Please report the held-out numbers again." in letter
    # a change no comment explains is reported, not hidden
    assert ("## Other changes since submission" in letter) == (name != "biology-geo")
    assert all(f"`{x['ref']}`" in letter for x in json.loads(cli("review", "impact", "r1", "--repo", root,
                                                               "--format", "json")[1])["changes"] if x["unexplained"])


def test_review_new_refusals(cli, machine_example, tmp_path):  # noqa: F811
    _, root = machine_example
    manifest = tmp_path / "m.json"
    code, out, err = cli("review", "new", "r1", "--repo", root)
    assert code != 0 and "--manifest" in err
    manifest.write_text('{"schema": "steward.report/0.1"}', encoding="utf-8")
    code, _, err = cli("review", "new", "r1", "--repo", root, "--manifest", manifest)
    assert code != 0 and "not a submission manifest" in err
    assert not (root / "development/reviews/r1").exists()
    _start(cli, root, manifest)
    code, _, err = cli("review", "new", "r1", "--repo", root, "--manifest", manifest)
    assert code != 0 and "never overwritten" in err
    code, _, err = cli("review", "new", "r2", "--repo", root, "--manifest", manifest, "--paper", "other")
    assert code != 0 and "unknown paper" in err
    code, _, err = cli("review", "new", "nope", "R1.1", "--repo", root)
    assert code != 0
    code, _, err = cli("review", "new", "r1", "R1.1", "--repo", root)
    assert code == 0, err
    code, _, err = cli("review", "new", "r1", "R1.1", "--repo", root)
    assert code != 0 and "never overwritten" in err
    code, _, err = cli("review", "link", "r1", "R1.1", "--repo", root, "--change", "somewhere")
    assert code != 0 and "value:<key>" in err
    code, _, err = cli("review", "link", "r1", "R9", "--repo", root, "--task", "T")
    assert code != 0 and "no comment R9" in err


def test_round_without_comments_and_unreadable_comment_are_not_eligible(cli, machine_example, tmp_path):  # noqa: F811
    _, root = machine_example
    rdir = _start(cli, root, tmp_path / "m.json")
    code, out, _ = cli("review", "status", "r1", "--repo", root, "--format", "json")
    assert code == 1 and json.loads(out)["rounds"][0]["gate"]["notes"] == ["no comment is recorded"]
    code, out, _ = cli("review", "impact", "r1", "--repo", root, "--format", "json")
    assert code == 0 and json.loads(out)["changes"] == []
    (rdir / "comments").mkdir()
    (rdir / "comments/R1.1.toml").write_text('schema = "steward.review_comment/0.1"\nid = "R1.1"\n', encoding="utf-8")
    code, out, _ = cli("review", "status", "r1", "--repo", root, "--format", "json")
    r = json.loads(out)["rounds"][0]
    assert code == 1 and r["invalid"][0]["path"].endswith("R1.1.toml") and not r["gate"]["eligible"]
    code, text, _ = cli("review", "letter", "r1", "--repo", root, "--draft")
    assert code == 0 and "**Draft:**" in text


def test_rounds_newest_first(cli, machine_example, tmp_path):  # noqa: F811
    _, root = machine_example
    manifest = tmp_path / "m.json"
    _start(cli, root, manifest)
    for rid, day in (("r2", "2026-11-25"), ("r0", "2026-10-01")):
        code, _, err = cli("review", "new", rid, "--repo", root, "--manifest", manifest, "--received", day)
        assert code == 0, err
    code, out, _ = cli("review", "status", "--repo", root, "--format", "json")
    assert [r["id"] for r in json.loads(out)["rounds"]] == ["r2", "r1", "r0"]
    code, text, _ = cli("review", "status", "--repo", root)
    assert text.index("r2 (") < text.index("r1 (") < text.index("r0 (")


@needs_git
def test_submitted_numbers_from_git_when_the_values_file_changed_before_the_round(cli, tmp_path):
    from conftest import REPO

    root = tmp_path / "toy"
    shutil.copytree(REPO / "examples" / "toy-expression-benchmark", root,
                    ignore=shutil.ignore_patterns(".steward", "__pycache__", "*.aux", "*.log"))

    def git(*a):
        subprocess.run(["git", *a], cwd=root, check=True, capture_output=True)

    git("init", "-q")
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-qm", "submitted", "--no-gpg-sign")
    before = _numbers(root, "main")
    code, _, err = cli("paper", "manifest", "--repo", root, "--output", tmp_path / "m.json")
    assert code == 0, err
    _seed(root, "toy-expression-benchmark")
    code, _, err = cli("paper", "values", "--repo", root, "--write")
    assert code == 0, err
    code, _, err = cli("review", "new", "r1", "--repo", root, "--manifest", tmp_path / "m.json")
    assert code == 0, err
    rec = tomllib.loads((root / "development/reviews/r1/round.toml").read_text(encoding="utf-8"))
    assert rec["numbers_from"] == "git" and rec["numbers"] == before
    code, out, _ = cli("review", "impact", "r1", "--repo", root, "--format", "json")
    assert any(x["kind"] == "number" for x in json.loads(out)["changes"])


def test_values_file_parser_reads_what_the_emitter_writes():
    from steward.review_rounds import parse_values_file
    from steward.values import emit

    text = {"a_b": "50%", "n": "12", "s": 'say "x" & y_z'}
    for path in ("values.tex", "_variables.yml", "values.json"):
        fmt = "tex" if path.endswith(".tex") else "quarto" if path.endswith(".yml") else "json"
        assert parse_values_file(emit(text, fmt), path) == text



def test_review_round_advisory(cli, machine_example, tmp_path):  # noqa: F811
    from conftest import append, gate, one

    name, root = machine_example
    append(root, "steward.toml", '\n[gates.reviewed]\nrequire = ["R-01", "R-91"]\n')
    _start(cli, root, tmp_path / "submitted.json")
    assert cli("review", "new", "r1", "R1.1", "--repo", root, "--reviewer", "Reviewer")[0] == 0
    comment = root / "development/reviews/r1/comments/R1.1.toml"
    assert one(cli.check(root, "review")[1], "R-91")["details"][0]["message"] == "missing disposition, response"

    _answer(comment, "accepted", "We added the requested material.")
    from steward.models import load_config

    paper = load_config(root).paper["main"]
    changed = paper.rel("figures/c03-note.txt")
    append(root, changed, "added for the revision\n")
    code, report = cli.check(root, gate="reviewed")
    advisory = one(_valid(report), "R-91")
    assert code == 2 and gate(report, "reviewed")["blocking"] == [
        {"rule": "R-91", "subject": advisory["subject"], "status": "INCOMPLETE"}
    ]
    assert all(row["rule"] != "R-91" for row in gate(report)["blocking"])
    code, out, err = cli("path", "--repo", root, "--format", "json")
    assert code == 0 and not err
    stage = next(row for row in _valid(json.loads(out))["stages"] if row["id"] == "review")
    assert stage["state"] == "INCOMPLETE" and stage["rules"][0]["id"] == "R-91"
    _check_golden(f"{name}.c03-review.json", {"result": advisory, "stage": stage})

    assert cli("review", "link", "r1", "R1.1", "--repo", root, "--change", f"file:{changed}")[0] == 0
    code, report = cli.check(root, gate="reviewed")
    assert code == 0 and one(report, "R-91")["status"] == "PASS"
