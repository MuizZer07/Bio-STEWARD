"""1.8.0 (STW-100): a study from a question, the answer that the program decides, the samples, what-if and the draft."""

import json
import re
import textwrap
import tomllib
from pathlib import Path

import pytest

from conftest import codes
from steward import study_go, study_question as sq
from steward import study_paper as sp
from test_v0120_features import xproj  # noqa: F401
from test_v180_recipes import STAND_IN, fixed, setting, stand_in, study  # noqa: F401

QUESTION = '''schema = "steward.study_claims/0.1"
[question]
text = "Does the drug lower defence genes?"
yes = "The drug lowers defence genes in these cells."
no = "The drug does not lower defence genes in these cells."
cannot_say = "More samples would be needed."
[[question.datasets]]
id = "GSE1"
taken = true
why = "raw counts of the right cells"
[[question.datasets]]
id = "GSE2"
taken = false
why = "one sample a side"
[control]
text = "Half of each group on either side"
most = 5
'''


def check(name, measure, direction=None, yes=None, no=None, known=False, groups="skin"):
    return (f'[[claims]]\nid = "{name}"\ntext = "{name} text"\nmeasure = "{measure}"\ngroups = "{groups}"\nknown = {str(known).lower()}\n'
            + (f'kind = "direction"\ndirection = "{direction}"\n' if direction else f'kind = "count"\nunit = "genes"\nyes_from = {yes}\n' + (f"no_up_to = {no}\n" if no is not None else "")))


@pytest.fixture
def asked(cli, study):
    """The study of the recipes' tests, as a question: 20 genes up with one model, 41 with two; DEFENCE up only with weight 1."""
    assert cli("study", "from-question", "q", "Does the drug lower defence genes?")[0] == 0
    old = (study / "studies/s/claims.toml").read_text()
    steps = old[old.index("[[steps]]"):]
    middle = (setting("model", "one", ["one", "two"]) + setting("alpha", "0.1", ["0.1", "0.05"]) + setting("filter", "no", ["no", "yes"]) + setting("shrink", "no", ["no", "yes"])
              + setting("genes-fdr", "0.05") + setting("sets-fdr", "0.05") + setting("fold", "1.5") + setting("weight", "1", ["1", "0"]) + setting("min-size", "15") + setting("max-size", "500"))
    (study / "studies/q/claims.toml").write_text(QUESTION + middle + check("works", "genes:drug.up", yes=15, no=3, known=True) + check("many", "genes:drug.down", yes=8, no=2) + steps)
    return study


def r75(cli, root):
    return [c for r in cli.check(root, "studies")[1]["verdict"]["results"] if r["rule"] == "R-75" for c in codes(r)]


def test_what_yes_and_no_mean_is_said_before_the_plan(cli, asked):
    p = asked / "studies/q/claims.toml"
    p.write_text(p.read_text().replace('no = "The drug does not lower defence genes in these cells."', 'no = "?"'))
    code, out, err = cli("study", "plan", "q", "--fix")
    assert code != 0 and "say what no would mean" in err


def plan(cli):
    code, _, err = cli("study", "plan", "q", "--fix")
    assert code == 0, err


def run(cli):
    plan(cli)
    code, _, err = cli("study", "go", "q", "--yes", "Ada: yes")
    assert code == 0, err


# ---------------------------------------------------------------- the rule
def judged(checks, values, ok=True):
    """The answer for checks and one list of values for each run."""
    claims = sp.parse_claims((QUESTION + setting("a", "0", [str(k) for k in range(len(values))]) + checks).encode())
    res = sp.Results.model_validate({"schema": "steward.study_results/0.1", "program": "P", "source": "x", "control": [0 if ok else 99],
                                     "runs": [{"settings": r, "values": v} for r, v in zip(claims.runs(), values)]})
    return sq.answer(claims, sp.rows(claims, res), sp.control_ok(claims, res)), sp.first_sentence(claims, res)


D, K = check("d", "x", direction="down"), check("k", "y", yes=10, no=2, known=True)


@pytest.mark.parametrize("checks, values, want, why", [
    (D, [{"d": "down"}], "Yes", ""),
    (D, [{"d": "up"}], "No", ""),
    (D, [{"d": "none"}], "The data cannot say", "no known result was checked in the same groups"),
    (D + K, [{"d": "none", "k": 50}], "No", ""),
    (D + K, [{"d": "none", "k": 1}], "The data cannot say", "a known result did not come out"),
    (D + K, [{"d": "down", "k": 5}], "The data cannot say", "a known result did not come out"),
    (D + K, [{"d": None, "k": 50}], "The data cannot say", "a check gave no value"),
    (D + check("e", "z", yes=9, no=3), [{"d": "down", "e": 5}], "The data cannot say", "between yes and no"),
    (D + check("e", "z", yes=9, no=3), [{"d": "up", "e": 9}], "The data cannot say", "do not agree"),
    (D, [{"d": "down"}, {"d": "up"}, {"d": "down"}], "The data cannot say", "another one says the opposite"),
    (D, [{"d": "down"}, {"d": "none"}, {"d": "none"}], "The data cannot say", "only 1 of 3"),
    (D, [{"d": "down"}, {"d": "none"}], "Yes", ""),
    (check("e", "z", yes=9), [{"e": 0}], "The data cannot say", "between yes and no"),
])
def test_the_program_decides_by_the_rule_that_was_written_first(checks, values, want, why):
    (said, reason, _, _), sentence = judged(checks, values)
    assert said == want and why in reason and bool(why) == bool(reason) and sentence.startswith(want)
    means = {"Yes": "The drug lowers", "No": "The drug does not lower", "The data cannot say": "More samples"}[want]
    assert means in sentence


def test_a_missing_value_is_no_yes():
    """Values that are only not there, in a file of their own program, are not left out by design."""
    (said, why, same, total), sentence = judged(D + K, [{"d": "down", "k": 50}, {"d": None, "k": 50}, {"d": None, "k": 50}, {"d": None, "k": 50}])
    assert (said, same, total) == ("The data cannot say", 1, 4) and "only 1 of 4" in why and "no answer" not in sentence
    assert judged(D + K, [{"d": "down", "k": 50}, {"d": "up", "k": None}, {"d": "up", "k": None}])[0][0] == "The data cannot say"


def test_a_control_that_finds_something_takes_every_answer_away():
    (said, why, _, _), _ = judged(D, [{"d": "down"}], ok=False)
    assert said == "The data cannot say" and "control" in why


@pytest.mark.parametrize("old, new, want", [
    ("[question]", '[paper]\ntitle = "x"\n[question]', "one of them"),
    ('known = false\nkind = "direction"\ndirection = "down"', 'known = true\nkind = "direction"\ndirection = "down"', "at least one must ask"),
    ('direction = "down"', 'direction = "down"\nquote = "x"\nwhere = "y"', "nothing from a paper"),
    ('stated = false', 'stated = true\nquote = "a"', "no paper that could state"),
])
def test_a_question_and_a_paper_are_not_mixed(old, new, want):
    text = QUESTION + setting("a", "0") + D
    assert old in text
    with pytest.raises(sp.StudyPaperError, match=want):
        sp.parse_claims(text.replace(old, new).encode())


def test_a_fixed_plan_keeps_its_fingerprint_when_steward_gets_new_fields():
    """This plan was fixed with this version. If the number changes, every plan of every project says that it was changed."""
    paper = ('schema = "steward.study_claims/0.1"\n[paper]\ntitle = "T"\n[control]\ntext = "c"\nmost = 1\n' + setting("a", "1", ["1", "2"])
             + '[[claims]]\nid = "up"\ntext = "up"\nkind = "count"\nnumber = "3"\nunit = "genes"\nquote = "3 genes"\nwhere = "R"\n')
    assert sp.parse_claims(paper.encode()).digest() == "89d109775217a680db03e56a5841a7f235e57dcc94b989114fe97d3b42178fb9"
    assert sp.parse_claims((QUESTION + setting("a", "0") + D.replace('groups = "skin"\n', "")).encode()).digest() == "11e0c4d3453ce01e00368e22487ce12d594cefa42032dc71df0341bc192ca39f"
    assert sp.parse_claims((paper + "could_not_run = 'x'\n").encode()).digest() != "89d109775217a680db03e56a5841a7f235e57dcc94b989114fe97d3b42178fb9"


# ---------------------------------------------------------------- end to end
def test_the_template_is_not_a_plan_yet(cli, study):
    code, out, _ = cli("study", "from-question", "q", "Does it?")
    assert code == 0 and "studies/q.toml: created" in out and 'kind = "question"' in (study / "studies/q.toml").read_text()
    assert cli("study", "claims", "q")[0] != 0
    assert "never overwritten" in cli("study", "from-question", "q", "Again?")[2] and "empty" in cli("study", "from-question", "r", "  ")[2]
    assert "R-75.claims_unfinished" in r75(cli, study) and "R-75.claims_invalid" not in r75(cli, study)


def test_a_question_goes_to_its_page(cli, asked):
    run(cli)
    assert cli("study", "page", "q")[0] == 0
    md = (asked / "studies/q/page.md").read_text()
    assert md.startswith("# Does the drug lower defence genes?\n\n**Yes: The drug lowers defence genes in these cells. The same answer in 32 of 32 settings.**")
    assert "No person has confirmed yet" in md and "Not taken: GSE2" in md and "What each answer would mean, written before the result" in md
    assert "8 or more; nothing: 2 or fewer" in md and "known, must come out" in md and "Control:" in md and "paper" not in md.lower()
    page = (asked / "studies/q/page.html").read_text()
    assert page.count("<svg") == 1 and "Y</text>" in page or page.count("<rect") > 90
    assert "R-75.results_changed" not in r75(cli, asked)


def test_a_person_confirms_the_samples_and_other_samples_need_another_look(cli, asked):
    assert "genes, vehicle: 2 samples" in cli("study", "samples", "q")[1] and "fix the plan first" in cli("study", "samples", "q", "--confirm", "Ada")[2]
    plan(cli)
    code, out, _ = cli("study", "samples", "q")
    assert code == 0 and "genes, vehicle: 2 samples\n  a\n  b" in out and "right label can hide wrong samples" in out
    assert "No person has confirmed" in cli("study", "go", "q")[1]
    assert "needs the words" in cli("study", "samples", "q", "--confirm", " ")[2]
    assert cli("study", "samples", "q", "--confirm", "Ada: looked at all four")[0] == 0
    assert "No person has confirmed" not in cli("study", "go", "q")[1]
    assert cli("study", "go", "q", "--yes", "Ada")[0] == 0 and cli("study", "page", "q")[0] == 0
    assert "“Ada: looked at all four”" in (asked / "studies/q/page.md").read_text()
    claims = sp.load(asked, type("C", (), {"studies": type("S", (), {"dir": "studies"})})(), "q")
    before = study_go.samples_of(claims)
    claims.steps[0].groups["vehicle"], claims.steps[0].groups["treated"] = claims.steps[0].groups["treated"], claims.steps[0].groups["vehicle"]
    assert study_go.samples_of(claims) != before


def test_a_series_matrix_says_what_its_samples_are(tmp_path):
    (tmp_path / "m.txt").write_text('!Series_title\t"x"\n!Sample_title\t"donor 1, drug"\t"donor 1, none"\n!Sample_geo_accession\t"GSM1"\t"GSM2"\n'
                                    '!Sample_characteristics_ch1\t"tissue: skin"\t"tissue: skin"\n!series_matrix_table_begin\n"ID_REF"\t"GSM1"\t"GSM2"\n')
    assert study_go._titles(tmp_path / "m.txt") == {"GSM1": "donor 1, drug; tissue: skin", "GSM2": "donor 1, none; tissue: skin"}
    assert study_go._titles(tmp_path / "none") == {}


# ---------------------------------------------------------------- what-if
def test_what_if_reads_a_planned_setting_without_a_run(cli, asked, monkeypatch):
    assert "fix the plan first" in cli("study", "what-if", "q", "model=two")[2]
    plan(cli)
    assert "first the plan itself" in cli("study", "what-if", "q", "model=two")[2]
    assert cli("study", "go", "q", "--yes", "Ada")[0] == 0
    monkeypatch.setattr(study_go, "run_all", lambda *a, **k: pytest.fail("a run"))
    code, out, err = cli("study", "what-if", "q", "model=two")
    assert code == 0 and "one of the planned runs" in out and "20 → 41" in out and "No verdicts change" in out, err
    for change, want in (("model=one", "planned setting"), ("speed=9", "is not SETTING=VALUE"), ("model", "is not SETTING=VALUE")):
        assert want in cli("study", "what-if", "q", change)[2]


def test_what_if_runs_a_new_value_after_a_yes_and_changes_no_verdict(cli, asked, stand_in):
    stand_in.write_text(STAND_IN.replace("CONTROL", "0").replace('"drug.down": 10', '"drug.down": 10 if run["fold"] == "1.5" else 1'))
    run(cli)
    results = sorted((asked / "studies/q/results").iterdir())
    code, out, _ = cli("study", "what-if", "q", "fold=log2 2")
    assert code == 0 and "1 setting and" in out and "add --yes" in out and not json.loads((asked / "studies/q/plan.json").read_text()).get("what_if")
    code, out, err = cli("study", "what-if", "q", "fold=log2 2", "--yes", "Ada: try it")
    assert code == 0 and "10 → 1   yes → nothing found" in out and "1 verdict changes" in out and "\nNo: The drug does not lower" in out, err
    assert sorted((asked / "studies/q/results").iterdir()) == results
    assert cli("study", "what-if", "q", "fold=log2 2", "--yes", "again")[0] == 0
    assert len(json.loads((asked / "studies/q/plan.json").read_text())["what_if"]) == 1         # the same change is there once
    assert cli("study", "page", "q")[0] == 0
    md = (asked / "studies/q/page.md").read_text()
    assert "**Yes: The drug lowers" in md and "Tried after the result" in md and "fold = log2 2: No:" in md
    assert "R-75.plan_changed" not in r75(cli, asked)
    assert "needs a fold change" in cli("study", "what-if", "q", "fold=x", "--yes", "a")[2] or "fold change" in cli("study", "what-if", "q", "fold=x", "--yes", "a")[2]


def test_what_if_works_for_a_paper_too(cli, study):
    fixed(cli)
    assert cli("study", "go", "s", "--yes", "me")[0] == 0
    code, out, err = cli("study", "what-if", "s", "model=two")
    assert code == 0 and "20 → 41   differs → matches" in out, err
    assert cli("study", "page", "s")[0] == 0 and "Tried after the result" in (study / "studies/s/page.md").read_text()


# ---------------------------------------------------------------- the draft
def test_every_number_of_the_draft_comes_from_a_file(cli, asked):
    assert "fix the plan first" in cli("study", "draft", "q")[2]
    run(cli)
    code, out, err = cli("study", "draft", "q")
    assert code == 0 and "studies/q/draft/draft.md" in out, err
    base = asked / "studies/q/draft"
    text = (base / "draft.md").read_text()
    keys = set(re.findall(r"\{\{< var (\w+) >\}\}", text))
    registry = tomllib.loads((base / "values.toml").read_text())["values"]
    assert keys == set(registry) and {"check_1", "check_2", "same", "settings", "answer", "control_1"} <= keys
    assert "**{{< var answer >}}.** The drug lowers" in text and 'answer: "Yes"' in (base / "_variables.yml").read_text() and "Not taken: GSE2 (one sample a side)" in text and "41" not in text and " 20" not in text
    assert 'check_1: "20"' in (base / "_variables.yml").read_text() and 'settings: "32"' in (base / "_variables.yml").read_text()
    assert "never overwritten" in cli("study", "draft", "q")[2]
    toml = asked / "steward.toml"
    toml.write_text(toml.read_text().split("[paper")[0] + '\n[paper.q]\ndir = "studies/q/draft"\nmain = "draft.md"\n')
    said = [r for r in cli.check(asked, "paper")[1]["verdict"]["results"] if r["rule"] == "R-10"]
    assert said and all(r["status"] == "PASS" for r in said), said


def test_a_paper_study_has_no_draft(cli, study):
    fixed(cli)
    assert "study with a question" in cli("study", "draft", "s")[2]



def test_the_list_says_what_its_recipes_cannot_use(cli, asked):
    code, out, _ = cli("study", "claims", "q")
    assert code == 0 and "rnaseq-counts cannot use" in out and "the same donors on both sides: yes, name them" in out


def test_a_new_plan_keeps_what_was_tried_and_confirmed_before(cli, asked):
    run(cli)
    assert cli("study", "samples", "q", "--confirm", "Ada: I looked")[0] == 0 and cli("study", "what-if", "q", "model=two")[0] == 0
    p = asked / "studies/q/claims.toml"
    p.write_text(p.read_text().replace("yes_from = 8", "yes_from = 9"))
    assert cli("study", "plan", "q", "--fix", "--reason", "a clearer limit")[0] == 0
    kept = json.loads((asked / "studies/q/plan.json").read_text())
    assert cli("study", "go", "q", "--yes", "Ada")[0] == 0 and cli("study", "page", "q")[0] == 0
    page = (asked / "studies/q/page.md").read_text()
    assert "## Tried before this plan was fixed" in page and "model = two" in page and "Tried after the result" not in page
    assert len(kept["plans"]) == 2 and len(kept["what_if"]) == 1 and len(kept["samples"]) == 1


def test_the_draft_counts_every_setting_that_was_run(cli, asked):
    p = asked / "studies/q/claims.toml"
    steps = p.read_text()
    p.write_text(steps.replace('[[steps]]', check("path", "sets:drug.DEFENCE", direction="up") + "[[steps]]", 1))
    run(cli)
    assert cli("study", "draft", "q")[0] == 0
    base = asked / "studies/q/draft"
    numbers = dict(re.findall(r'(\w+): "(\d+)"', (base / "_variables.yml").read_text()))
    assert numbers["runs"] == "32" and int(numbers["settings"]) < 32
    assert "All {{< var runs >}} combinations" in (base / "draft.md").read_text() and "planned list of genes only" in (base / "draft.md").read_text()


def with_steps(root, checks, swap=("", "")):
    text = (root / "studies/q/claims.toml").read_text()
    return sp.parse_claims((text[:text.index("[[claims]]")] + checks + text[text.index("[[steps]]"):]).replace(*swap).encode())


def taken(claims, value):
    return sp.Results.model_validate({"schema": "steward.study_results/0.1", "program": "P", "source": "x", "control": [0], "runs": [{"settings": r, "values": value(r)} for r in claims.runs()]})


def test_a_known_result_counts_only_in_the_groups_it_was_seen_in(asked, cli):
    """The pilot's own numbers gave a wrong no when the known check of the second kind of cells was left out."""
    two = ('comparisons = [{ id = "drug", case = "treated", control = "vehicle" }]',
           'comparisons = [{ id = "drug", case = "treated", control = "vehicle" }, { id = "back", case = "vehicle", control = "treated" }]')
    text = (asked / "studies/q/claims.toml").read_text()
    assert two[0] in text
    known, down = check("works", "genes:drug.up", yes=15, no=3, known=True), check("here", "genes:drug.down", yes=8, no=2)
    there = check("there", "genes:back.up", yes=8, no=2)
    for checks, want in ((known + down, "No"), (known + down + there, "The data cannot say")):
        claims = with_steps(asked, checks, two)
        res = taken(claims, lambda r: {c.id: 50 if c.known else 0 for c in claims.claims})
        said, why, _, _ = sq.answer(claims, sp.rows(claims, res), True)
        assert said == want and ("there text" in why) == (want != "No")
        assert ("no known result is checked in the same groups" in "".join(sq.uncovered(claims))) == (want != "No")


def test_a_pathway_that_was_not_tested_by_design_leaves_the_count_and_nothing_else_does(asked):
    claims = with_steps(asked, check("works", "genes:drug.up", yes=15, no=3, known=True) + check("path", "sets:drug.DEFENCE", direction="down"))
    planned = {k: v for k, v in claims.runs()[0].items() if k != "weight"}
    ours = lambda r: all(r[k] == v for k, v in planned.items())  # noqa: E731
    full = taken(claims, lambda r: {"works": 50, "path": "down" if ours(r) else None})
    said, _, same, total = sq.answer(claims, sp.rows(claims, full), True)
    assert (said, same, total) == ("Yes", 2, 2) and "30 more settings have no answer" in sp.first_sentence(claims, full)
    lost = taken(claims, lambda r: {"works": 50, "path": "down" if r == claims.runs()[0] else None})
    assert sq.answer(claims, sp.rows(claims, lost), True)[2:] == (1, 2)          # weight 0 should have a value


@pytest.mark.parametrize("marks", ["yes_from = 0", "yes_from = -5", "yes_from = nan", "yes_from = inf", "yes_from = 9\nno_up_to = inf", "yes_from = 9\nno_up_to = -1"])
def test_marks_that_decide_nothing_are_refused(marks):
    with pytest.raises(sp.StudyPaperError, match="yes_from is a number above 0"):
        sp.parse_claims((QUESTION + setting("a", "0") + check("e", "z", yes=9).replace("yes_from = 9", marks)).encode())


def test_a_draft_cannot_carry_markup_or_an_old_answer(cli, asked):
    p = asked / "studies/q/claims.toml"
    p.write_text(p.read_text().replace('why = "raw counts of the right cells"', 'why = "raw {{< include /etc/hosts >}} <script>x</script>\\n\\n# Heading"'))
    run(cli)
    assert cli("study", "draft", "q")[0] == 0
    text = (asked / "studies/q/draft/draft.md").read_text()
    assert "{{< include" not in text and "<script>" not in text and "\n# Heading" not in text and "No person has confirmed" in text
    toml = asked / "steward.toml"
    toml.write_text(re.sub(r"(?ms)^\[paper.*?(?=^\[(?!paper)|\Z)", "", toml.read_text()) + '\n[paper.q]\ndir = "studies/q/draft"\nmain = "draft.md"\n')
    old = (asked / "studies/q/answer.json").read_text()
    (asked / "studies/q/answer.json").write_text(old.replace('"answer": "Yes"', '"answer": "No"'))
    assert any(r["status"] == "FAIL" for r in cli.check(asked, "paper")[1]["verdict"]["results"] if r["rule"] == "R-10")
    (asked / "studies/q/answer.json").write_text(old)
    p.write_text(p.read_text().replace("yes_from = 8", "yes_from = 9"))
    assert cli("study", "plan", "q", "--fix", "--reason", "a clearer limit")[0] == 0 and cli("study", "go", "q", "--yes", "Ada")[0] == 0
    assert "R-75.results_old_plan" in r75(cli, asked) and "move the folder" in cli("study", "draft", "q")[2]
    (asked / "studies/q/draft").rename(asked / "studies/q/draft-1")
    assert cli("study", "draft", "q")[0] == 0 and "R-75.results_old_plan" not in r75(cli, asked)
    text = (asked / "studies/q/draft/draft.md").read_text()
    assert "This is plan 2" in text and "a clearer limit" in text and "Before any result" not in text


def test_every_control_is_in_the_draft(cli, asked):
    p = asked / "studies/q/claims.toml"
    p.write_text(p.read_text().replace("[[steps]]", check("path", "sets:drug.DEFENCE", direction="up") + "[[steps]]", 1))
    run(cli)
    assert cli("study", "draft", "q")[0] == 0
    assert (asked / "studies/q/draft/draft.md").read_text().count("Control: ") == 2


def test_a_finished_study_keeps_its_page_when_a_recipe_asks_for_more(cli, asked, monkeypatch):
    run(cli)
    monkeypatch.setattr(study_go, "problems", lambda *a: ["step genes: no setting new"])
    assert cli("study", "page", "q")[0] == 0 and cli("study", "draft", "q")[0] == 0
    assert "no setting new" in cli("study", "what-if", "q", "model=two")[2]


def test_a_sample_that_is_not_in_the_table_shows_before_the_plan(cli, asked):
    p = asked / "studies/q/claims.toml"
    p.write_text(p.read_text().replace('["a", "b"]', '["a", "GSM9"]'))
    assert "not a sample of its table: GSM9" in cli("study", "claims", "q")[1]


def test_options_can_be_left_out_with_a_reason(cli, asked):
    p = asked / "studies/q/claims.toml"
    text = p.read_text()
    less = text.replace('options = ["one", "two"]', 'options = ["one"]')
    assert less != text
    p.write_text(less)
    assert "or say why not" in cli("study", "claims", "q")[1]
    p.write_text(less.replace('options = ["one"]', 'options = ["one"]\nleft_out = "there is one kind of cells"'))
    run(cli)
    assert cli("study", "page", "q")[0] == 0 and "Not every option of the recipe was run: there is one kind of cells" in (asked / "studies/q/page.md").read_text()


ARRAY = '''[[steps]]
id = "a"
recipe = "array-two-groups"
inputs.table = { path = "t.tsv", sha256 = "%s" }
groups.case = ["1", "2"]
groups.control = ["3", "4"]
''' % ("0" * 64)


def test_settings_that_nothing_uses_are_not_counted_twice():
    own = [("test", "sam", ["sam", "mann-whitney", "z"]), ("per_sample", "no", None), ("least", "0", None), ("constant", "tusher", ["tusher", "zero", "median"]), ("false_calls", "mean", ["mean", "median"]),
           ("fold_change", "log", None), ("cutoff", "fdr", None), ("fdr", "0.05", None), ("fold", "1", None)]
    claims = sp.parse_claims((QUESTION + "".join(setting(*x) if x[2] else setting(x[0], x[1]) for x in own) + check("n", "a:up", yes=9, no=2) + ARRAY).encode())
    assert len(claims.runs()) == 18
    res = taken(claims, lambda r: {"n": 50})
    assert sq.answer(claims, sp.rows(claims, res), True)[2:] == (8, 8)              # six ways of SAM, one Mann-Whitney, one Z


def test_the_example_in_the_guide_is_a_plan_that_runs(tmp_path):
    guide = (Path(__file__).parents[1] / "docs/guides/answer-a-question.md").read_text()
    text = textwrap.dedent(re.search(r"(?ms)^    ```toml\n(.*?)^    ```$", guide).group(1))
    claims = sp.parse_claims(text.encode())
    wrong = [p for p in [*sp.own_problems(claims), *study_go.problems(tmp_path, claims)] if "data/" not in p]
    assert not wrong and not sq.uncovered(claims) and len(claims.runs()) == 32


def test_a_run_that_what_can_be_seen_settles_counts(asked):
    """The re-check of the review: 30 of 32 settings showed that the drug did not work, and the answer was no, in "2 of 2"."""
    claims = with_steps(asked, check("works", "genes:drug.up", yes=15, no=3, known=True) + check("path", "sets:drug.DEFENCE", direction="down"))
    main = {k: v for k, v in claims.runs()[0].items() if k != "weight"}
    ours = lambda r: all(r[k] == v for k, v in main.items())  # noqa: E731
    for path in ("down", "none"):
        res = taken(claims, lambda r: {"works": 50 if ours(r) else 3, "path": path if ours(r) else None})
        said, why, same, total = sq.answer(claims, sp.rows(claims, res), True)
        assert (said, same, total) == ("The data cannot say", 2, 32) and "only 2 of 32" in why
    claims = with_steps(asked, check("many", "genes:drug.up", yes=15, no=3) + check("path", "sets:drug.DEFENCE", direction="down"))
    res = taken(claims, lambda r: {"many": 50 if ours(r) else 3, "path": "down" if ours(r) else None})
    assert sq.answer(claims, sp.rows(claims, res), True)[0] == "The data cannot say"


def test_without_a_step_the_groups_are_said_in_words():
    d = check("d", "x", direction="down", groups="Blood")
    for known, want in (("skin", "The data cannot say"), (" blood ", "No")):
        assert judged(d + check("k", "y", yes=10, no=2, known=True, groups=known), [{"d": "none", "k": 50}])[0][0] == want
    bare = sp.parse_claims((QUESTION + setting("a", "0") + (d + K).replace('groups = "Blood"\n', "").replace('groups = "skin"\n', "")).encode())
    assert "give both the same groups" in sq.uncovered(bare)[0]


def test_the_rows_kept_are_no_known_result(cli, asked):
    claims = with_steps(asked, D + check("k", "genes:rows", yes=10, known=True))
    assert "no finding" in "".join(sp.own_problems(claims))


def test_a_reason_for_leaving_out_is_a_reason(cli, asked):
    p = asked / "studies/q/claims.toml"
    text = p.read_text()
    for reason, want in ((".", "needs a reason in words"), ("all ran anyway", "take left_out away")):
        p.write_text(text.replace('options = ["one", "two"]', f'options = ["one", "two"]\nleft_out = "{reason}"'))
        assert want in cli("study", "claims", "q")[1]
    p.write_text(text.replace('options = ["one", "two"]', 'options = ["one"]\nleft_out = "one kind of cells"'))
    assert "not every option is run: one kind of cells" in cli("study", "plan", "q")[1]


def test_a_reason_cannot_carry_markup(cli, asked, stand_in):
    p = asked / "studies/q/claims.toml"
    p.write_text(p.read_text().replace("works text", "works {{< include /etc/hosts >}} <script>").replace("yes_from = 15", "yes_from = 900"))
    run(cli)
    assert cli("study", "draft", "q")[0] == 0
    for name in ("draft.md", "_variables.yml"):
        text = (asked / "studies/q/draft" / name).read_text()
        assert "{{< include" not in text and "<script>" not in text
    assert "known result did not come out" in (asked / "studies/q/draft/_variables.yml").read_text()


def test_what_if_says_that_a_pathway_was_not_tested(cli, asked):
    p = asked / "studies/q/claims.toml"
    p.write_text(p.read_text().replace("[[steps]]", check("path", "sets:drug.DEFENCE", direction="up") + "[[steps]]", 1))
    run(cli)
    code, out, err = cli("study", "what-if", "q", "model=two")
    assert code == 0 and "No answer: a pathway is tested on the planned list" in out and "path text: not tested with this list" in out and "No verdicts change" in out, err


def test_what_if_on_a_paper_keeps_its_summary(cli, study):
    fixed(cli)
    assert cli("study", "go", "s", "--yes", "Ada: yes")[0] == 0
    code, out, err = cli("study", "what-if", "s", "model=two")
    assert code == 0 and "No answer" not in out and "Not every number was tested: a pathway" in out and "results in the paper" in out and "not tested with this list" in out, err
