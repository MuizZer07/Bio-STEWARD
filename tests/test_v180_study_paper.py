"""1.8.0 (STW-096): a paper's numbers, the plan fixed first, the verdicts and the page. The two trials of 2026-12-30 are the
known answers: a heart paper (GSE3585) and a mouse tumour paper (GSE295063)."""

import csv
import json
import os
from pathlib import Path

import pytest

from conftest import codes, one
from steward import study_page
from steward import study_paper as sp
from steward.models import load_config
from test_v0120_features import gsh, xproj  # noqa: F401

PROBES = Path(__file__).resolve().parents[1] / "development/probes"
TEXT = ("Results. A total of 463 up-regulated and 61 down-regulated genes (p.adj<0.05, fold change>1.5) were found in obese mice. In lean mice there were\n"
        "only 14 up-regulated and 11 down-regu-\nlated genes. Interferon response was “higher” in treated mice – and 1,617 genes were tested.\n")
CLAIMS = '''schema = "steward.study_claims/0.1"
[paper]
title = "A drug | in <b>mice</b>"
doi = "10.3389/fonc.2026.1751681"
text_sha256 = "{sha}"
conclusion = "The drug changes more genes in obese mice"
[control]
text = "Shuffled groups"
most = 5
[[settings]]
id = "cutoff"
text = "Adjusted p-value"
stated = true
main = "0.05"
options = ["0.05"]
quote = "p.adj<0.05"
[[settings]]
id = "model"
text = "One model or two"
stated = false
main = "one"
options = ["one", "two"]
[[claims]]
id = "obese-up"
text = "Genes up in obese mice"
kind = "count"
number = "463"
unit = "genes"
quote = "A total of 463 up-regulated and 61 down-regulated genes"
where = "Results"
[[claims]]
id = "lean-down"
text = "Genes down in lean mice"
kind = "count"
number = "11"
unit = "genes"
quote = "only 14 up-regulated and 11 down-regulated genes"
where = "Results"
[[claims]]
id = "interferon"
text = "Interferon response"
kind = "direction"
direction = "up"
quote = "Interferon response was \\"higher\\" in treated mice - and"
where = "Results"
'''
VALUES = {"one": {"obese-up": 265, "lean-down": 6, "interferon": "up"}, "two": {"obese-up": 502, "lean-down": 11, "interferon": "up"}}


def results(values=VALUES, control=(0, 0, 1), **more):
    return {"schema": "steward.study_results/0.1", "program": "PyDESeq2 0.7.0", "source": "entered by hand from the trial", "control": list(control),
            "found": "the same", "runs": [{"settings": {"cutoff": "0.05", "model": k}, "values": v} for k, v in values.items()], **more}


@pytest.fixture
def study(cli, xproj):
    with open(xproj / "steward.toml", "a") as f:
        f.write('\n[studies]\ndir = "studies"\n')
    (xproj / "paper.txt").write_text(TEXT)
    code, out, err = cli("study", "from-paper", "mouse", "--title", "A drug", "--doi", "10.3389/fonc.2026.1751681", "--text", "paper.txt")
    assert code == 0, err
    p = xproj / "studies/mouse/claims.toml"
    sha = sp.tomllib.loads(p.read_text() + "[[claims]]\n")["paper"]["text_sha256"]
    p.write_text(CLAIMS.replace("{sha}", sha))
    return xproj


def put(root, doc):
    (root / "r.json").write_text(json.dumps(doc))
    return "r.json"


def row(cli, root):
    return one(cli.check(root, "studies")[1], "R-75")


def done(cli, root, doc=None):
    assert cli("study", "plan", "mouse", "--fix")[0] == 0
    code, _, err = cli("study", "results", "mouse", put(root, doc or results()))
    assert code == 0, err


# ---------------------------------------------------------------- the list of numbers
def test_the_papers_text_stays_on_this_computer(study):
    assert (study / ".steward/papers/mouse.txt").stat().st_mode & 0o077 == 0
    assert "papers/mouse.txt" not in gsh(study, "git", "status", "--short", "-uall")


def test_a_good_list_passes_over_line_breaks_quotes_and_dashes(cli, study):
    code, out, _ = cli("study", "claims", "mouse")
    assert code == 0 and "3 claim(s), 2 setting(s), 1 not stated" in out and "misunderstood" in out


@pytest.mark.parametrize("old, new, want", [
    ('number = "463"', 'number = "436"', "436 is not in its sentence"),
    ('number = "11"', 'number = "1"', "1 is not in its sentence"),
    ("A total of 463 up", "A sum of 463 up", "its sentence is not in the paper"),
    ('quote = "p.adj<0.05"', 'quote = "p.adj<0.01"', "setting cutoff: its sentence is not in the paper"),
])
def test_an_invented_number_or_sentence_is_refused(cli, study, old, new, want):
    p = study / "studies/mouse/claims.toml"
    assert old in p.read_text()
    p.write_text(p.read_text().replace(old, new))
    code, out, _ = cli("study", "claims", "mouse")
    assert code != 0 and want in out
    assert cli("study", "plan", "mouse", "--fix")[0] != 0 and not (study / "studies/mouse/plan.json").exists()


@pytest.mark.parametrize("quote, n, there", [("1,617 genes", "1,617", True), ("1,617 genes", "617", False), ("61.5 fold", "61", False), ("about 61.", "61", True),
                                             ("-2.5", "2.5", False), ("\u22122.5", "-2.5", True), ("463, 61", "463", True)])
def test_a_number_is_found_whole(quote, n, there):
    assert sp.has_number(quote, n) is there


@pytest.mark.parametrize("old, new, want", [
    ('stated = false\nmain = "one"', 'stated = true\nmain = "one"', "has its sentence"), ('main = "one"', 'main = "three"', "one of its options"),
    ('[control]\ntext = "Shuffled groups"\nmost = 5\n', "", "needs a [control]"), ('unit = "genes"\nquote = "A', 'quote = "A', "needs its unit"),
    ('direction = "up"', 'number = "3"', "up or down"), ('id = "lean-down"', 'id = "obese-up"', "same id"),
])
def test_a_list_that_leaves_something_out_says_so(cli, study, old, new, want):
    p = study / "studies/mouse/claims.toml"
    assert old in p.read_text()
    p.write_text(p.read_text().replace(old, new))
    code, _, err = cli("study", "claims", "mouse")
    assert code != 0 and want in err and "Traceback" not in err


def test_web_pages_and_article_xml_are_read(tmp_path):
    (tmp_path / "a.xml").write_text("<article><p>We found <bold>463</bold> genes &lt; all.</p><script>463 lies</script></article>")
    text = sp.paper_text(tmp_path / "a.xml")
    assert "We found 463 genes < all." in text and "lies" not in text


# ---------------------------------------------------------------- the plan comes first
def test_results_need_a_plan_and_every_setting(cli, study):
    code, _, err = cli("study", "results", "mouse", put(study, results()))
    assert code != 0 and "fix the plan first" in err
    assert cli("study", "plan", "mouse", "--fix")[0] == 0
    for doc, want in [(results({"one": VALUES["one"]}), "1 of 2 combinations of settings are missing"), (results(control=()), "the control was not run"),
                      (results({**VALUES, "three": VALUES["one"]}), "not in the plan"), (results({"one": {"obese-up": 1}, "two": VALUES["two"]}), "do not agree"),
                      (results({"one": {**VALUES["one"], "interferon": 3}, "two": VALUES["two"]}), "a direction is"), (results(plan="0" * 64), "another plan")]:
        code, _, err = cli("study", "results", "mouse", put(study, doc))
        assert code != 0 and want in err, (want, err)
    assert not (study / "studies/mouse/results").exists()
    assert cli("study", "results", "mouse", put(study, results()))[0] == 0
    assert "never replaced" in cli("study", "results", "mouse", put(study, results()))[2]


def test_a_plan_changed_after_the_results_is_reported(cli, study):
    done(cli, study)
    assert not [c for c in codes(row(cli, study)) if "plan" in c or "claims" in c]
    p = study / "studies/mouse/claims.toml"
    p.write_text(p.read_text().replace('main = "one"', 'main = "two"'))  # the setting that fits
    r = row(cli, study)
    assert r["status"] == "FAIL" and "R-75.plan_changed" in codes(r)
    assert "were fixed before the results" in cli("study", "page", "mouse")[2]
    assert "--reason" in cli("study", "plan", "mouse", "--fix")[2]
    assert cli("study", "plan", "mouse", "--fix", "--reason", "two models are usual here")[0] == 0
    r = row(cli, study)
    assert r["status"] == "INCOMPLETE" and "R-75.results_old_plan" in codes(r)
    assert len(json.loads((study / "studies/mouse/plan.json").read_text())["plans"]) == 2
    assert "no results for this plan" in cli("study", "page", "mouse")[2]
    assert cli("study", "results", "mouse", put(study, results()))[0] == 0  # the first results stay, and the page says so
    assert len(list((study / "studies/mouse/results").iterdir())) == 2 and not [c for c in codes(row(cli, study)) if "plan" in c]
    assert cli("study", "page", "mouse")[0] == 0
    md = (study / "studies/mouse/page.md").read_text()
    assert "two models are usual here" in md and "1 result file of earlier plans stays" in md


def test_a_plan_made_after_its_results_is_none(cli, study):
    done(cli, study)
    (study / "studies/mouse/plan.json").unlink()
    r = row(cli, study)
    assert r["status"] == "FAIL" and "R-75.plan_changed" in codes(r)
    assert "a plan made after its results is none" in cli("study", "plan", "mouse", "--fix")[2]


def test_a_study_without_claims_is_checked_as_before(cli, study):
    import shutil

    shutil.rmtree(study / "studies/mouse")
    assert codes(row(cli, study)) == {"R-75.no_inputs"}


# ---------------------------------------------------------------- the verdicts
@pytest.mark.parametrize("kind, printed, found, want", [
    ("count", 463, 417, "matches"), ("count", 463, 416, "close"), ("count", 100, 90, "matches"), ("count", 100, 75, "close"), ("count", 100, 74, "differs"),
    ("count", 3, 5, "matches"), ("count", 3, 7, "close"), ("count", 3, 8, "differs"), ("count", 0, 2, "matches"),
    ("measure", 1.0, 2.0, "differs"), ("measure", 0.7, 0.63, "matches"), ("measure", -2.0, 2.0, "differs"), ("measure", -2.0, -2.1, "matches")])
def test_the_marks(kind, printed, found, want):
    assert sp.mark(kind, printed, found) == want


def table(claims, runs):
    """Rows for {claim id: printed count} and a list of {claim id: found}, the planned run first."""
    made = [sp.Claim(id=k, text=k, kind="count", number=str(v), unit="genes", quote=str(v), where="x") for k, v in claims.items()]
    return {c.id: sp.Row(c, runs[0][c.id], [r[c.id] for r in runs[1:]]).verdict for c in made}


@pytest.mark.skipif(not (PROBES / "repro-mouse/settings.csv").exists(), reason="the trial records are private")
def test_the_mouse_trial_gives_the_agreed_verdicts():
    paper = {"ob_up": 463, "ob_down": 61, "le_up": 14, "le_down": 11, "sh_up": 10, "sh_down": 3}
    runs = [{k: int(r[k]) for k in paper} for r in csv.DictReader(open(PROBES / "repro-mouse/settings.csv"))]
    unstated = "only with an unstated setting"
    assert len(runs) == 16 and table(paper, runs) == {"ob_up": unstated, "ob_down": "matches", "le_up": "matches", "le_down": unstated, "sh_up": "matches", "sh_down": "matches"}


def test_all_numbers_together_are_counted_in_the_same_setting():
    made = [sp.Claim(id=k, text=k, kind="count", number="100", unit="genes", quote="100", where="x") for k in ("a", "b")]
    assert sp.together([sp.Row(made[0], 100, [10, 100]), sp.Row(made[1], 10, [100, 100])]) == "1 of the 3 settings matches all 2 numbers at once."


def test_the_heart_trial_gives_the_agreed_verdicts():
    runs = [{"up": u, "down": d} for u, d in [(209, 26), (321, 61), (122, 3), (232, 23), (192, 37), (376, 73)]]
    assert set(table({"up": 399, "down": 75}, runs).values()) == {"only with an unstated setting"}


def test_nothing_matches_and_no_value():
    assert table({"a": 100}, [{"a": 10}, {"a": 80}]) == {"a": "differs"}
    assert table({"a": 100}, [{"a": None}, {"a": 100}]) == {"a": "could not be run"}


def test_a_setting_without_a_value_is_said_and_not_counted_as_a_miss():
    c = sp.Claim(id="p", text="p", kind="direction", direction="up", quote="up", where="x")
    assert sp.Row(c, "up", [None, None]).why == "run in the planned setting only"
    assert sp.Row(c, "up", ["down", None]).why == "1 of 2 settings match, 1 gave no value"


# ---------------------------------------------------------------- the page
def test_the_page_shows_each_number_and_never_blames(cli, study):
    done(cli, study)
    code, out, err = cli("study", "page", "mouse")
    assert code == 0, err
    md, page = ((study / "studies/mouse" / n).read_text() for n in ("page.md", "page.html"))
    for text in (md, page):
        assert "1 matches, 2 come back only with a setting that we did not find in the paper" in text
        assert "1 of the 2 settings matches all 2 numbers at once" in text
        assert "265" in text and "265 to 502" in text and "One model or two. Planned: one. Also run: two" in text
        assert "not a sign that the paper is wrong" in text and "Passed." in text and "<b>mice" not in text
    assert "A drug \\| in &lt;b&gt;mice" in md and "https://doi.org/10.3389/fonc.2026.1751681" in page
    assert "<script" not in page and "src=" not in page and "@import" not in page  # one file, nothing loaded
    svg = (study / "studies/mouse/page-1.svg").read_text()
    __import__("xml.dom.minidom").dom.minidom.parseString(svg)
    assert svg.count("<circle") == 4


def test_a_control_that_finds_something_takes_the_verdict_away(cli, study):
    done(cli, study, results(control=(40, 50, 60)))
    assert cli("study", "page", "mouse")[0] == 0
    md = (study / "studies/mouse/page.md").read_text()
    assert "The control found too much" in md and "NOT PASSED" in md and "match" not in md.split("\n")[2]


def test_a_paper_that_cannot_be_run_ends_with_a_page(cli, study):
    p = study / "studies/mouse/claims.toml"
    text = p.read_text().replace('where = "Results"\n', 'where = "Results"\ncould_not_run = "the data are on request only"\n')
    p.write_text(text.replace('[control]\ntext = "Shuffled groups"\nmost = 5\n', ""))
    assert cli("study", "page", "mouse")[0] == 0
    md = (study / "studies/mouse/page.md").read_text()
    assert "3 could not be run" in md and "the data are on request only" in md and "nothing was run" in md


def test_two_programs_stand_beside_each_other(cli, study):
    done(cli, study)
    r = results({"one": {**VALUES["one"], "obese-up": 460}, "two": VALUES["two"]}, program="DESeq2 1.40.2")
    assert cli("study", "results", "mouse", put(study, r))[0] == 0 and cli("study", "page", "mouse")[0] == 0
    md = (study / "studies/mouse/page.md").read_text()
    assert "With PyDESeq2 0.7.0" in md and "With DESeq2 1.40.2" in md and "page-2.svg" in md


def test_links_are_not_followed(cli, study, tmp_path):
    p = study / "studies/mouse/claims.toml"
    outside = tmp_path / "outside.toml"
    outside.write_text(p.read_text())
    p.unlink()
    os.symlink(outside, p)
    code, _, err = cli("study", "claims", "mouse")
    assert code != 0 and "Traceback" not in err
    assert row(cli, study)["status"] != "PASS"


def test_the_figure_needs_a_number(study):
    cfg = load_config(study)
    c = sp.load(study, cfg, "mouse")
    assert study_page.figure(sp.rows(c, None), "x") is None


# ---------------------------------------------------------------- the independent review of 2026-12-30
@pytest.mark.parametrize("paper, quote, n, good", [
    ("We found 1,617 genes.", "617 genes", "617", False), ("We found 1463 genes.", "463 genes", "463", False), ("We found 1 353 genes.", "353 genes", "353", False),
    ("We found 1,617 genes.", "We found 1,617 genes", "1,617", True), ("We found 1 353 genes.", "1 353 genes", "1 353", True),
    ("P = 1.2 \u00d7 10\u22125 here", "P = 1.2 \u00d7 10\u22125", "1.2", False), ("P = 1.2e-5 here", "P = 1.2e-5", "1.2", False),
    ("P = 1.2 \u00d7 10\u22125 here", "P = 1.2 \u00d7 10\u22125", "1.2 \u00d7 10\u22125", True), ("ratio 0\u00b771 here", "ratio 0\u00b771", "71", False),
    ("ratio 0\u00b771 here", "ratio 0\u00b771", "0\u00b771", True), ("CD8 cells", "CD8 cells", "8", False), ("463\u00b9\u00b2 genes", "463 genes", "463", True),
    ("10\u2076 cells", "10\u2076 cells", "106", False), ("14\u201361 genes", "14\u201361 genes", "61", True), ("p < .03 there", "p < .03", ".03", True),
    ("12% of genes", "12% of genes", "12%", True), ("three genes", "three genes", "three", True), ("IL-6 rose", "IL-6 rose", "6", False)])
def test_numbers_as_papers_print_them(paper, quote, n, good):
    whole = sp.plain(paper)
    assert (sp.number(n) is not None and sp.has_number(quote, n) and sp.in_paper(whole, quote, n)) is good


@pytest.mark.parametrize("n, value", [("1.2 x 10-5", 1.2e-5), ("1 353", 1353), (".03", 0.03), ("12%", 12), ("-2", -2), ("Three", 3), ("9" * 400, None), ("a", None), ("", None), ("1,2", None)])
def test_what_a_number_is(n, value):
    assert sp.number(n) == value


@pytest.mark.parametrize("paper, quote", [("463 genes were up-\nregulated", "463 genes were up-regulated"), ("463 genes were upregulated", "463 genes were up-regulated"), ("IFN-\n\u03b3 rose", "IFN-\u03b3 rose")])
def test_a_hyphen_at_the_end_of_a_line(paper, quote):
    assert sp.in_paper(sp.plain(paper), quote)


def test_a_citation_in_the_article_xml_is_not_a_part_of_the_number(tmp_path):
    (tmp_path / "a.xml").write_text("<a><!-- 5 > 4 --><p>We found 463<sup><xref>12</xref></sup> genes in 10<sup>6</sup> cells</p></a>")
    whole = sp.plain(sp.paper_text(tmp_path / "a.xml"))
    assert whole == "We found 463 genes in 10^6 cells"
    assert not sp.in_paper(whole, "46312 genes") and not sp.has_number("10^6 cells", "10")


def test_hostile_markup_is_read_in_one_pass(tmp_path):
    import time

    for part in ("<script ", "<p ", "<!-- ", "<sup"):
        (tmp_path / "a.html").write_text("<p>words</p>" + part * 40000)
        start = time.monotonic()
        sp.paper_text(tmp_path / "a.html")
        assert time.monotonic() - start < 2, part


def edit(root, *pairs):
    p = root / "studies/mouse/claims.toml"
    text = p.read_text()
    for old, new in pairs:
        assert old in text, old
        text = text.replace(old, new)
    p.write_text(text)


def test_a_stated_setting_says_what_its_sentence_says(cli, study):
    edit(study, ('main = "0.05"\noptions = ["0.05"]', 'main = "0.01"\noptions = ["0.01"]'))
    code, out, _ = cli("study", "claims", "mouse")
    assert code != 0 and "setting cutoff: 0.01 is not in its sentence" in out


@pytest.mark.parametrize("value, quote, odd", [("5%", "p<0.05", ["5"]), ("0.05", "a cut-off of 5%", []), ("2", "a twofold change", []), ("DESeq2 1.40.2", "DESeq2 version 1.40.2", []),
                                               ("0.05", "p < .05", []), ("fold change>1.5", "fold change>2", ["1.5"])])
def test_numbers_of_a_setting(value, quote, odd):
    assert sp.unquoted_numbers(value, quote) == odd


def test_the_page_lists_what_the_paper_states(cli, study):
    done(cli, study)
    assert cli("study", "page", "mouse")[0] == 0
    md = (study / "studies/mouse/page.md").read_text()
    assert "What the paper states" in md and "Adjusted p-value: 0.05: \u201cp.adj<0.05\u201d".replace("<", "&lt;") in md


def test_each_program_has_its_own_first_sentence(cli, study):
    done(cli, study)
    bad = results({"one": {**VALUES["one"], "obese-up": 460}, "two": VALUES["two"]}, program="AA 1", control=[90, 90])
    assert cli("study", "results", "mouse", put(study, bad))[0] == 0 and cli("study", "page", "mouse")[0] == 0
    md = (study / "studies/mouse/page.md").read_text()
    assert "**With AA 1: the control found too much" in md and "**With PyDESeq2 0.7.0: of 3 results" in md


def test_results_changed_lost_or_put_there_by_hand_are_reported(cli, study):
    done(cli, study)
    folder = study / "studies/mouse/results"
    f = next(folder.iterdir())
    good = f.read_text()
    f.write_text(good.replace("265", "463"))
    r = row(cli, study)
    assert r["status"] == "FAIL" and "R-75.results_changed" in codes(r) and "taken in" in cli("study", "page", "mouse")[2]
    f.unlink()
    assert "R-75.results_changed" in codes(row(cli, study)) and "never replaced" in cli("study", "results", "mouse", put(study, results()))[2]
    f.write_text(good)
    assert "R-75.results_changed" not in codes(row(cli, study))
    (folder / "other.json").write_text(good)
    assert "R-75.results_changed" in codes(row(cli, study))
    (folder / "other.json").unlink()
    (study / "studies/mouse/claims.toml").rename(study / "studies/mouse/away.toml")
    assert "R-75.claims_invalid" in codes(row(cli, study))
    (study / "studies/mouse/away.toml").rename(study / "studies/mouse/claims.toml")
    folder.rename(study / "studies/mouse/elsewhere")
    folder.symlink_to("elsewhere")
    assert row(cli, study)["status"] == "FAIL" and "link" in cli("study", "page", "mouse")[2]


def test_the_page_says_whether_the_plan_was_in_a_commit(cli, study):
    assert cli("study", "plan", "mouse", "--fix")[0] == 0
    gsh(study, "git", "add", "-f", "studies")
    gsh(study, "git", "commit", "-q", "-m", "plan")
    assert cli("study", "results", "mouse", put(study, results()))[0] == 0 and cli("study", "page", "mouse")[0] == 0
    head = gsh(study, "git", "rev-parse", "HEAD").strip()[:12]
    assert f"already in commit {head}" in (study / "studies/mouse/page.md").read_text()
    assert cli("study", "plan", "mouse", "--fix")[0] == 0


def test_without_a_commit_the_page_says_so(cli, study):
    done(cli, study)
    assert cli("study", "page", "mouse")[0] == 0 and "not in a commit" in (study / "studies/mouse/page.md").read_text()


def test_every_earlier_plan_and_what_it_gave_stays_on_the_page(cli, study):
    done(cli, study)
    for n, most in enumerate((6, 7)):
        edit(study, (f"most = {most - 1}", f"most = {most}"))
        assert cli("study", "plan", "mouse", "--fix", "--reason", f"reason number {n}")[0] == 0
    assert cli("study", "results", "mouse", put(study, results()))[0] == 0 and cli("study", "page", "mouse")[0] == 0
    md = (study / "studies/mouse/page.md").read_text()
    assert "There were 3 plans" in md and "reason number 0" in md and "reason number 1" in md and "the first plan Its results" in md


def test_the_page_makes_the_same_checks(cli, study):
    edit(study, ('number = "463"', 'number = "999"'), ('where = "Results"\n', 'where = "Results"\ncould_not_run = "no data"\n'))
    code, _, err = cli("study", "page", "mouse")
    assert code != 0 and "999 is not in its sentence" in err


def test_numbers_beyond_reason_and_repeated_keys_are_refused(cli, study):
    assert cli("study", "plan", "mouse", "--fix")[0] == 0
    huge = results({"one": {**VALUES["one"], "obese-up": 10**400}, "two": VALUES["two"]})
    assert "ordinary size" in cli("study", "results", "mouse", put(study, huge))[2]
    assert cli("study", "results", "mouse", put(study, results(control=[-9, -9, 900])))[0] != 0
    (study / "r.json").write_text(json.dumps(results()).replace('"obese-up": 265', '"obese-up": 5, "obese-up": 470'))
    assert "twice" in cli("study", "results", "mouse", "r.json")[2]


def test_a_paper_in_the_project_is_pointed_out_and_the_kept_text_is_ignored(cli, study):
    (study / ".gitignore").write_text("")
    out = cli("study", "from-paper", "two", "--title", "The \\alpha \"study\"", "--text", "paper.txt")[1]
    assert "a commit could publish the paper" in out
    assert "papers" not in gsh(study, "git", "status", "--short", "-uall")
    rows = [r for r in cli.check(study, "studies")[1]["verdict"]["results"] if r["rule"] == "R-75" and "two" in r["subject"]]
    assert [r["status"] for r in rows] == ["INCOMPLETE"] and "R-75.claims_unfinished" in codes(rows[0]) and "R-75.invalid" not in codes(rows[0])


def test_a_file_of_the_same_name_that_is_not_ours_is_left_alone(cli, study):
    (study / "studies/mouse/claims.toml").write_text('patents = ["one"]\n')
    assert codes(row(cli, study)) == {"R-75.no_inputs"}


def test_a_whole_paper_is_not_a_quote(cli, study):
    edit(study, ('quote = "A total of', 'quote = "' + "word " * 200 + 'A total of'))
    assert "600 characters" in cli("study", "claims", "mouse")[2]


def test_the_figure_marks_what_is_off_the_scale():
    from xml.dom import minidom

    made = [sp.Claim(id=k, text=k + "\x01", kind="measure", number=n, unit="fold", quote=n, where="x") for k, n in (("a", "2"), ("b", "2"), ("c", "0"))]
    svg = study_page.figure([sp.Row(made[0], 1000.0, []), sp.Row(made[1], -2.0, [2.0]), sp.Row(made[2], 1.0, [])], "x\x02")
    minidom.parseString(svg)
    assert svg.count("<circle") == 1 and svg.count("z\" fill=") == 2


def test_numbers_left_out_of_the_joint_count_are_named():
    made = [sp.Claim(id=k, text=k, kind="count", number="100", unit="genes", quote="100", where="x") for k in ("a", "b", "c")]
    assert sp.together([sp.Row(made[0], 100, [10]), sp.Row(made[1], 100, [100]), sp.Row(made[2], None, [100])]).endswith("1 more could not be counted.")


# ---------------------------------------------------------------- the review of STW-097
@pytest.mark.parametrize("page, quote, number, want", [
    ("<p>We sorted CD8<sup>+</sup> T cells</p>", "CD8+ T cells", None, True),
    ("<p>in Rag1<sup>-/-</sup> mice</p>", "in Rag1-/- mice", None, True),
    ("<p>a tumour of 50 mm<sup>2</sup> was</p>", "50 mm2 was", None, True),
    ("<p>P was below 3 x 10<sup>-5</sup> here</p>", "below 3 x 10-5 here", None, True),
    ("<p>with 10<sup>6</sup> cells</p>", "with 106 cells", None, False),
    ("<p>We used p<0.05, fold change>1.5 here</p>", "p<0.05, fold change>1.5 here", None, True),
    ("in 3D culture", "in 3D culture", "3", False), ("the 61st gene", "the 61st gene", "61", False), ("one hundred genes", "one hundred genes", "one", False),
    ("3 million reads", "3 million reads", "3", False), ("1'617 genes", "1'617 genes", "617", False), ("61 genes", "61 genes", "61", True),
])
def test_signs_and_words_around_a_number(tmp_path, page, quote, number, want):
    (tmp_path / "p.html").write_text(page)
    whole = sp.plain(sp.paper_text(tmp_path / "p.html"))
    assert sp.in_paper(whole, quote, number) is want, whole


def test_a_raised_exponent_may_be_typed_plainly():
    text = "The list was enriched (P < 1.2 \u00d7 10\u207b\u2075) for defence."
    assert sp.has_number(text, "1.2 x 10-5") and sp.in_paper(sp.plain(text), "enriched (P < 1.2 \u00d7 10\u207b\u2075) for defence", "1.2 x 10-5")
    assert not sp.has_number(text, "1.2")
