"""1.5.0 slice 3: number markers, spoken forms, `video values` and R-18 (RELEASE_v1.5.0_SPEC section 3). Synthetic only."""

import json
from decimal import Decimal

import pytest

from conftest import append


# ---------------------------------------------------------------- spoken numbers
@pytest.mark.parametrize("words,value,step,percent", [
    ("ninety-one percent", "91", "1", True), ("ninety one per cent", "91", "1", True), ("zero point nine one", "0.91", "0.01", False),
    ("point nine one", "0.91", "0.01", False), ("nought point oh five", "0.05", "0.01", False), ("fourteen", "14", "1", False),
    ("one hundred and twenty-three", "123", "1", False), ("a hundred", "100", "1", False), ("a thousand and one", "1001", "1", False),
    ("two thousand three hundred", "2300", "1", False), ("twelve hundred", "1200", "1", False),
    ("one point two million", "1200000", "100000", False), ("two million", "2000000", "1", False),
    ("minus three", "-3", "1", False), ("ninety-one point two percent", "91.2", "0.1", True),
    ("91 percent", "91", "1", True), ("1,200", "1200", "1", False), ("0.910", "0.910", "0.001", False), ("91%", "91", "1", True),
    ("Fourteen", "14", "1", False), ("two hundred thousand", "200000", "1", False),
])
def test_v150_spoken_numbers(words, value, step, percent):
    from steward.video_text import spoken_number

    n = spoken_number(words)
    assert n is not None and (n.value, n.step, n.percent) == (Decimal(value), Decimal(step), percent)


@pytest.mark.parametrize("words", ["", "about ninety", "five six", "twenty eleven", "eleven twenty", "a third", "point", "percent",
                                   "one point twenty", "hundred thousand hundred", "ninety-one donors", "two thousand thousand",
                                   "twenty twenty-six", "one point two three hundred four", "nan", "1.2.3", "minus"])
def test_v150_spoken_numbers_that_are_not_read(words):
    from steward.video_text import spoken_number

    assert spoken_number(words) is None


@pytest.mark.parametrize("raw,fmt,words,ok", [
    (0.91, "{}", "ninety-one percent", True), (0.914, "{:.2f}", "ninety-one percent", True),
    (0.916, "{:.2f}", "ninety-one percent", False), (0.91, "{:.0%}", "ninety-one percent", True),
    (91.2, "{:.0f}%", "ninety-one percent", True), (91.2, "{:.0f}%", "ninety-one", False), (0.91, "{}", "ninety-one", False),
    (0.91, "{}", "nineteen percent", False), (24, "{}", "twenty-four", True), (24, "{}", "twenty-five", False),
    (298, "{}", "three hundred", False), (2013000, "{}", "two point zero million", True), (2013000, "{}", "two million", False),
    (-3, "{}", "three", False),
])
def test_v150_spoken_form_equals_the_value_at_the_precision_spoken(raw, fmt, words, ok):
    from steward.video_text import agrees, spoken_number

    assert agrees(raw, fmt, spoken_number(words)) is ok


# ---------------------------------------------------------------- unmarked numbers
@pytest.mark.parametrize("text,flagged,listed", [
    ("We used 24 donors.", ["24"], []), ("It rose by 3.5% overall", ["3.5%"], []), ("In 2024 we began", [], ["2024"]),
    ("Fourteen donors", ["Fourteen"], []), ("three mistakes", [], ["three"]), ("five percent of cells", ["five percent"], []),
    ("zero point nine", ["zero point nine"], []), ("the point is clear", [], []), ("what percent of cells", [], []),
    ("one hundred and five cells", ["one hundred and five"], []), ("COVID-19 and p53 and GPT-4", [], []),
    ("a 10x platform", ["10x"], []), ("hundreds of cells", [], []), ("1,200 cells", ["1,200"], []),
    ("two or three mistakes", [], ["two", "three"]), ("between 3-5 donors", ["3", "5"], []), ("n=12", ["12"], []),
    ("-0.4 units", ["-0.4"], []), ("No one knows", [], ["one"]), ("Set .05 as the level", [".05"], []),
])
def test_v150_unmarked_numbers(text, flagged, listed):
    from steward.video_text import unmarked

    assert unmarked(text, "en") == (flagged, listed)


# ---------------------------------------------------------------- R-18
HEAD = '''schema = "steward.video/0.1"
purpose = "public-communication"
audience = "public"
stage = "development"
stage_source = "confirmed"
duration_s = 60
'''


def scene(narration, representation="data", screen="", label=""):
    return (f'\n[[scenes]]\nid = "s1"\nstart_s = 0\nend_s = 9\nrepresentation = "{representation}"\n'
            f"narration = '''{narration}'''\non_screen = ['''{screen}''']\nlabel = '''{label}'''\nno_claims_reason = \"x\"\n")


@pytest.fixture
def check(cli, example):
    append(example, "steward.toml", '\n[video.demo]\ndir = "videos/demo"\n')
    (example / "videos/demo").mkdir(parents=True)
    (example / "videos/demo/r.json").write_text('{"auroc": 0.91, "none": "unknown"}')
    (example / "videos/demo/values.toml").write_text(
        'schema = "steward.values/0.1"\n[values.auroc]\nsource = "videos/demo/r.json"\npointer = "/auroc"\n'
        '[values.gone]\nsource = "videos/demo/r.json"\npointer = "/none"\n')

    def run(body, *args, head=HEAD):
        (example / "videos/demo/video.toml").write_text(head + body, encoding="utf-8")
        rep = json.loads(cli("check", *(args or ("--rule", "R-18")), "--format", "json", "--repo", example)[1])["verdict"]
        r, = [r for r in rep["results"] if r["rule"] == "R-18"]
        return r["status"], {d.get("code") for d in r["details"]}
    run.root = example
    return run


FINAL = ("--rule", "R-18", "--final")


def test_v150_values_spoken_ninety_one_percent_equals_0_91(check):
    assert check(scene("Held out: {v:auroc|ninety-one percent}.", screen="AUROC {v:auroc}"), *FINAL)[0] == "PASS"


@pytest.mark.parametrize("text,code", [
    ("{v:auroc|nineteen percent}", "spoken_differs"), ("{v:nope}", "unknown_key"), ("{i:14}", "invented_not_labelled"),
    ("{n:3|four}", "spoken_differs"), ("{v:}", "marker_malformed"), ("{x:3}", "marker_malformed"), ("{v:auroc", "marker_malformed"),
    ("{i:many}", "marker_malformed"),
])
def test_v150_values_fail(check, text, code):
    status, codes = check(scene(text))
    assert status == "FAIL" and f"R-18.{code}" in codes


@pytest.mark.parametrize("where", [dict(narration="24 donors"), dict(narration="x", screen="24 donors"),
                                   dict(narration="x", label="24 donors"), dict(narration="fourteen donors")])
def test_v150_values_unmarked_number_draft_and_final(check, where):
    status, codes = check(scene(**where))
    assert status == "INCOMPLETE" and "R-18.unmarked" in codes
    assert check(scene(**where), *FINAL)[0] == "FAIL"


def test_v150_values_invented_numbers(check):
    for rep in ("invented-data", "prediction", "hypothetical", "fiction", "illustrative"):
        assert check(scene("{i:14|fourteen} donors", rep), *FINAL)[0] == "PASS"
    assert check(scene("{i:14|fifteen} donors", "fiction"))[0] == "FAIL"


def test_v150_values_listed_for_review_never_block(check):
    status, codes = check(scene("Find {n:3|three} mistakes in 2024, one by one."), *FINAL)
    assert status == "PASS" and {"R-18.plain_count", "R-18.listed"} <= codes


def test_v150_values_unknown(check):
    status, codes = check(scene("{v:gone}"))
    assert status == "UNKNOWN" and "R-18.value_unavailable" in codes
    status, codes = check(scene("{v:auroc|most of them}"))
    assert status == "UNKNOWN" and "R-18.spoken_not_read" in codes


def test_v150_values_spoken_other_language(check):
    head = HEAD.replace('duration_s', 'language = "de"\nduration_s')
    status, codes = check(scene("{v:auroc|einundneunzig Prozent}"), head=head)
    assert status == "UNKNOWN" and "R-18.spoken_not_read" in codes
    status, codes = check(scene("Vierzehn Spender"), head=head)
    assert status == "PASS" and "R-18.words_not_read" in codes


def test_v150_values_without_a_registry(check):
    (check.root / "videos/demo/values.toml").unlink()
    assert check(scene("{v:auroc}"))[0] == "FAIL"
    assert check(scene("Nothing counted here."))[0] == "PASS"
    (check.root / "videos/demo/values.toml").write_text("broken = [")
    assert check(scene("{v:auroc}"))[0] == "UNKNOWN"


# ---------------------------------------------------------------- the command
def test_v150_video_values_command(cli, check):
    root = check.root
    check(scene("Held out: {v:auroc|ninety-one percent}. Find {n:3|three}.", screen="AUROC {v:auroc}"))
    code, out, _ = cli("video", "values", "demo", "--repo", root)
    assert code == 0 and "auroc" in out and "0.91" in out and "ninety-one percent" in out
    assert not (root / "videos/demo/values.json").exists()
    doc = json.loads(cli("video", "values", "demo", "--repo", root, "--format", "json")[1])
    assert doc["schema"] == "steward.video_values/0.1" and doc["values"] == {"auroc": "0.91"}
    assert [(n["scene"], n["field"], n["kind"], n["ref"], n["shown"], n["spoken"]) for n in doc["numbers"]] == [
        ("s1", "narration", "value", "auroc", "0.91", "ninety-one percent"), ("s1", "narration", "count", "3", "3", "three"),
        ("s1", "on_screen", "value", "auroc", "0.91", None)]
    assert cli("video", "values", "demo", "--write", "--repo", root)[0] == 0
    assert json.loads((root / "videos/demo/values.json").read_text()) == doc
    check(scene("{v:auroc|nineteen percent}"))
    code, _, err = cli("video", "values", "demo", "--write", "--repo", root)
    assert code == 1 and json.loads((root / "videos/demo/values.json").read_text()) == doc  # nothing wrong is written


@pytest.mark.parametrize("source", ["/{out}", "../outside.json", "link.json", ".hidden.json"])
def test_v150_values_of_a_video_stay_inside_the_project(check, source):
    out = check.root.parent / "outside.json"
    out.write_text('{"k": 5}')
    (check.root / ".hidden.json").write_text('{"k": 5}')
    (check.root / "link.json").symlink_to(out)
    (check.root / "videos/demo/values.toml").write_text(
        f'schema = "steward.values/0.1"\n[values.k]\nsource = "{source.format(out=str(out).lstrip("/"))}"\npointer = "/k"\n')
    status, codes = check(scene("It was {v:k|five}."))
    assert status != "PASS" and "R-18.source_outside" in codes
