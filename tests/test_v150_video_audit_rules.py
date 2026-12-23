"""1.5.0: regression tests for the independent review of the video rules (2026-12-22). Each input once passed or crashed."""

import json
import math
import tomllib
from decimal import Decimal

import pytest

from steward.video_captions import CaptionError, compare, parse, tokens
from steward.video_text import agrees, spoken_number, unmarked
from test_v150_video_example import NAME, RULES, finish, statuses
from test_v150_video_example import root as example_root  # noqa: F401


@pytest.fixture
def ex(cli, example_root):  # noqa: F811
    class X:
        dir, root = example_root / NAME, example_root

        def edit(self, file, old, new):
            t = (self.dir / file).read_text()
            assert t.count(old) >= 1, old
            (self.dir / file).write_text(t.replace(old, new, 1))

        def final(self):
            finish(self.root)
            return statuses(cli, self.root, "--final")

        def codes(self, rule):
            rep = json.loads(cli("check", "--rule", rule, "--final", "--format", "json", "--repo", self.root)[1])["verdict"]
            return {d.get("code") for r in rep["results"] if r["rule"] == rule for d in r["details"]}
    return X()


# ---------------------------------------------------------------- R-17
@pytest.mark.parametrize("source,want", [("results/none.json", "FAIL"), ("results/heights.json", "UNKNOWN")])
def test_a_claim_rests_on_a_value_that_can_be_computed(ex, source, want):
    with open(ex.dir / "values.toml", "a") as f:
        f.write(f'\n[values.gone]\nsource = "{source}"\npointer = "/none"\n')
    ex.edit("video.toml", '"value:blue_cm"]', '"value:gone"]')
    assert ex.final()["R-17"] == want


# ---------------------------------------------------------------- R-18
@pytest.mark.parametrize("new", ["Red light: {v:red_cm}%", "Red light: {v:red_cm} percent", "Red light: -{v:red_cm} cm", "Red light: minus {v:red_cm} cm"])
def test_text_beside_a_marker_may_not_change_the_number(ex, new):
    ex.edit("video.toml", "Red light: {v:red_cm} cm", new)
    assert ex.final()["R-18"] == "FAIL" and "R-18.changed_by_text" in ex.codes("R-18")


@pytest.mark.parametrize("text", ["AUROC-0.91", "Result...91% better", "peaks at point nine one", "five % better", "a drop-30%", "a point nine one score"])
def test_unmarked_decimals_and_percentages_are_flagged(text):
    assert unmarked(text, "en")[0], text


@pytest.mark.parametrize("text", ["COVID-19", "mRNA-1273", "IL-6", "p53", "at this point one could stop"])
def test_names_and_ordinary_words_are_not_flagged(text):
    assert unmarked(text, "en")[0] == [], text


@pytest.mark.parametrize("fmt", ["{} percent", "{} per cent", "{}%"])
def test_percent_in_the_format_is_read_like_the_sign(fmt):
    assert agrees(Decimal("0.91"), fmt, spoken_number("ninety-one percent")) is False
    assert agrees(91, fmt, spoken_number("ninety-one percent")) is True


@pytest.mark.parametrize("raw", ["1e999999", math.nan, math.inf])
def test_a_value_without_a_usable_size_is_not_compared(raw):
    assert agrees(raw, "{}", spoken_number("ninety-one percent")) is None


def test_the_shown_form_must_agree_too(ex):
    ex.edit("values.toml", 'pointer = "/red_cm"', 'pointer = "/red_cm"\nformat = "99"')
    ex.edit("final.srt", "11.2", "99")
    assert ex.final()["R-18"] == "FAIL"


def test_a_value_that_is_not_a_number_is_unknown(ex):
    (ex.root / "results/heights.json").write_text('{"red_cm": NaN, "blue_cm": 7.9}')
    ex.edit("video.toml", "{v:red_cm|eleven point two}", "{v:red_cm}")
    assert ex.final()["R-18"] == "UNKNOWN"


# ---------------------------------------------------------------- R-30
@pytest.mark.parametrize("extra", ["[ninety percent better]", "[isn't proven]", "[not, proven]", "[it cures every plant disease]", "<not proven, see 40 plants>"])
def test_text_in_brackets_that_a_viewer_reads_is_compared(ex, extra):
    ex.edit("final.srt", "This is not a new finding.", f"This is not a new finding. {extra}")
    assert ex.final()["R-30"] in ("FAIL", "INCOMPLETE")


def test_a_sound_cue_and_known_tags_are_left_out_and_the_cue_is_listed(ex):
    ex.edit("final.srt", "This is not a new finding.", '[soft music] <font color="red">This is <i>not</i> a new finding.</font>')
    assert ex.final()["R-30"] == "PASS" and "R-30.cue_left_out" in ex.codes("R-30")


@pytest.mark.parametrize("text", ["The fit has a high R².", "Plants take up CO₂.", "½ of them", "x³ and ①"])
def test_scientific_characters_do_not_stop_the_comparison(text):
    assert tokens(text, "en") == tokens(text, "en") and not any(compare(tokens(text, "en"), tokens(text, "en"), "en").values())


def test_captions_hyphens_are_not_minus_signs():
    for a, b in (("COVID-19", "COVID 19"), ("mRNA-1273", "mRNA 1273")):
        assert not any(compare(tokens(a, "en"), tokens(b, "en"), "en").values())
    assert not compare(tokens("10-20", "en"), tokens("10 to 20", "en"), "en")["number"]
    assert compare(tokens("at -5 degrees", "en"), tokens("at 5 degrees", "en"), "en")["number"]


def test_captions_symbols_that_differ_are_listed(ex):
    ex.edit("video.toml", "so the stem bends.", "so the stem bends, p < x.")
    ex.edit("final.srt", "so the stem bends.", "so the stem bends, p > x.")
    ex.final()
    assert "R-30.symbols_differ" in ex.codes("R-30")


@pytest.mark.parametrize("name,text", [("a.vtt", "WEBVTT\n00:00.000 --> 00:04.000\nCured 40 patients\n\n00:05.000 --> 00:06.000\nx\n"),
                                       ("a.vtt", "WEBVTT\n\n00:00,000 --> 00:04,000\nx\n"),
                                       ("a.srt", "1\n" + "9" * 400 + ":00:00,000 --> 00:00:04,000\nx\n")])
def test_captions_that_a_player_reads_differently_are_refused(name, text):
    with pytest.raises(CaptionError):
        parse(text.encode(), name)


# ---------------------------------------------------------------- R-16, R-20, R-98
@pytest.mark.parametrize("old,new", [('"Blue light: {v:blue_cm} cm"', '"TBD"'), ("This is not a new finding.", "TBD: the ending."),
                                     ('text = "A stem bends because cells on its dark side grow longer"', 'text = "TBD: a claim"')])
def test_unfinished_words_in_the_plan_are_not_final(ex, old, new):
    ex.edit("video.toml", old, new)
    assert ex.final()["R-16"] == "INCOMPLETE"


def test_the_same_output_twice_under_two_spellings(ex):
    t = (ex.dir / "video.toml").read_text()
    out = t[t.index("[[outputs]]"):].replace("final-16x9.mp4", "./final-16x9.mp4")
    from steward.video import VideoPlan, structure

    assert "R-16.duplicate" in {d["code"] for d in structure(VideoPlan.model_validate(tomllib.loads(t + "\n" + out)))[0]}


@pytest.mark.parametrize("text", ["", " \n\n"])
def test_an_empty_description_is_no_description(ex, text):
    ex.edit("video.toml", 'ai_voice = { used = true, text = "The voice is AI-generated." }', "ai_voice = { used = false }")
    (ex.dir / "description.txt").write_text(text)
    assert ex.final()["R-20"] == "INCOMPLETE"


@pytest.mark.parametrize("told,description,want", [
    ("AI", "We explain it.", "FAIL"), ("AI voice", "There is no AI voice in this video.", "FAIL"), ("AI voice", "What it shows.\nAI voice", "PASS"),
    ("The voice is AI-generated.", "A film. The voice\nis AI-generated. Enjoy.", "PASS"), ("AI voice", "- AI voice.\n- more", "PASS")])
def test_a_disclosure_stands_on_its_own(ex, told, description, want):
    ex.edit("video.toml", "The voice is AI-generated.", told)
    (ex.dir / "description.txt").write_text(description)
    assert ex.final()["R-20"] == want


@pytest.mark.parametrize("old,new", [('"R. Viewer"', '"TBD"'), ('"R. Viewer"', '"unknown"'), ('date = "2026-01-02"', 'date = "2026-99-99"'), ('date = "2026-01-02"', 'date = "TBD"')])
def test_a_review_names_a_person_and_a_real_date(cli, ex, old, new):
    finish(ex.root)
    ex.edit("review.toml", old, new)
    assert statuses(cli, ex.root, "--final")["R-98"] in ("FAIL", "INCOMPLETE")


def test_review_never_writes_a_record_it_cannot_read(cli, ex):
    finish(ex.root)
    text = 'schema = "steward.video_review/0.1"\nreviews = []\n'
    (ex.dir / "review.toml").write_text(text)
    code, _, err = cli("video", "review", NAME, "--repo", ex.root)
    assert code == 1 and "review.toml" in err and (ex.dir / "review.toml").read_text() == text


# ---------------------------------------------------------------- the media record
@pytest.fixture
def tools(monkeypatch):
    from steward import video_media as vm

    monkeypatch.setattr(vm, "_version", lambda t: "7.1")
    monkeypatch.setattr(vm, "probe", lambda p: {"width": 1920, "height": 1080, "fps": 30, "duration_s": 24.0, "audio": True, "loudness_lufs": None})


@pytest.mark.parametrize("file,old,new,what", [("video.toml", "This is not", "That is not", "script"), ("final.srt", "This is not", "That is not", "captions"),
                                               ("../results/heights.json", "11.2", "11.21", "values")])
def test_measure_refuses_each_changed_input_also_after_a_rename(cli, ex, tools, file, old, new, what):
    finish(ex.root)
    ex.edit(file, old, new)
    code, _, err = cli("video", "measure", NAME, "--repo", ex.root)
    assert code == 1 and what in err
    (ex.dir / "final-16x9.mp4").rename(ex.dir / "renamed.mp4")
    ex.edit("video.toml", "final-16x9.mp4", "renamed.mp4")
    code, _, err = cli("video", "measure", NAME, "--repo", ex.root)
    assert code == 1 and what in err and "renamed.mp4" not in json.loads((ex.dir / "media.json").read_text())["outputs"]


@pytest.mark.parametrize("duration", ["inf", "nan", "-1", "0"])
def test_measure_refuses_a_length_that_is_none(cli, ex, monkeypatch, duration):
    from types import SimpleNamespace

    from steward import video_media as vm

    doc = {"streams": [{"codec_type": "video", "width": 1920, "height": 1080, "avg_frame_rate": "30/1"}], "format": {"duration": duration}}
    monkeypatch.setattr(vm, "_run", lambda *a, **k: SimpleNamespace(returncode=0, stdout=json.dumps(doc), stderr=""))
    with pytest.raises(vm.MeasureError):
        vm.probe(ex.dir / "x.mp4")


# ---------------------------------------------------------------- files that cannot be read
@pytest.mark.parametrize("file", ["final.srt", "description.txt", "final-16x9.mp4"])
def test_an_unreadable_file_is_named_and_does_not_hide_the_status(cli, ex, tools, file):
    import os

    finish(ex.root)
    (ex.dir / file).chmod(0)
    if os.access(ex.dir / file, os.R_OK):
        pytest.skip("this user reads every file")
    code, out, err = cli("video", "status", "--repo", ex.root)
    assert code == 0 and "not ready" in out
    for sub in ("review", "measure"):
        code, _, err = cli("video", sub, NAME, "--repo", ex.root)
        assert code != 70, (sub, err)


@pytest.mark.parametrize("name,sub", [("review.toml", ["review", NAME]), ("values.json", ["values", NAME, "--write"])])
def test_a_folder_in_the_place_of_a_record(cli, ex, name, sub):
    finish(ex.root)
    (ex.dir / name).unlink(missing_ok=True)
    (ex.dir / name).mkdir()
    code, _, err = cli("video", *sub, "--repo", ex.root)
    assert code not in (0, 70) and name in err


@pytest.mark.parametrize("line", ['description = "end-screen.txt"', 'description = "video-package.json"', 'values = "values.json"', 'plan = "review.toml"',
                                  'description = "video.toml"', 'description = "./media.json"'])
def test_the_video_table_does_not_reuse_a_generated_name(line):
    from pydantic import ValidationError

    from steward.models import VideoSection

    with pytest.raises(ValidationError):
        VideoSection.model_validate({"dir": "videos/x", **tomllib.loads(line)})


def test_the_example_still_passes(ex):
    s = ex.final()
    assert {r: s[r] for r in RULES} == dict.fromkeys(RULES, "PASS")


# ================================================================ the second reading of the fixes
CLAIMS = 'schema = "steward.claims/0.1"\n[[claims]]\nid = "k1"\ntext = "Taller"\nvalue = 11.2\n'
GOOD = '\n[values.k]\nsource = "results/heights.json"\npointer = "/red_cm"\n'
LOST = '\n[values.k]\nsource = "results/none.json"\npointer = "/x"\n'


def _claim_map(ex, entry, paper=None, own=""):
    from conftest import append

    (ex.root / "claims.toml").write_text(CLAIMS + entry)
    append(ex.root, "steward.toml", '\n[evidence]\nclaims = "claims.toml"\n')
    if paper is not None:
        (ex.root / "paper").mkdir()
        (ex.root / "paper/values.toml").write_text('schema = "steward.values/0.1"\n' + paper)
        append(ex.root, "steward.toml", '\n[paper.main]\ndir = "paper"\nmain = "main.tex"\n')
    if own:
        with open(ex.dir / "values.toml", "a") as f:
            f.write(own)
    ex.edit("video.toml", 'sources = ["value:red_cm", "value:blue_cm"]', 'sources = ["claim:k1"]')


@pytest.mark.parametrize("entry,paper,own,want", [
    ('source = "results/heights.json"\npointer = "/red_cm"\n', None, "", "PASS"), ('source = "results/none.json"\npointer = "/x"\n', None, "", "FAIL"),
    ('source = "results/heights.json"\npointer = "/x"\n', None, "", "UNKNOWN"), ('value_key = "k"\n', None, "", "FAIL"),
    ('value_key = "k"\n', GOOD, "", "PASS"), ('value_key = "k"\n', LOST, "", "FAIL"), ('value_key = "k"\n', GOOD, LOST, "PASS"),
    ('value_key = "k"\n', None, GOOD, "PASS"), ('value_key = "k"\n', None, "\n[broken", "UNKNOWN")])
def test_a_claim_map_entry_needs_its_result_too(ex, entry, paper, own, want):
    _claim_map(ex, entry, paper, own)
    assert _focused(ex, "R-17") == want


def _focused(ex, rule):
    from steward.engine import evaluate_rules
    from steward.models import load_config
    from steward.rules import Ctx

    r, = evaluate_rules(Ctx(ex.root, config=load_config(ex.root), final=True), [rule])
    return r.status.value


def test_a_claim_on_a_value_that_is_not_a_number_is_unknown(ex):
    (ex.root / "results/heights.json").write_text('{"red_cm": 11.2, "blue_cm": 7.9, "odd": NaN}')
    with open(ex.dir / "values.toml", "a") as f:
        f.write('\n[values.odd]\nsource = "results/heights.json"\npointer = "/odd"\n')
    ex.edit("video.toml", '"value:blue_cm"]', '"value:odd"]')
    assert _focused(ex, "R-17") == "UNKNOWN"


@pytest.mark.parametrize("text", ["{v:lo}-{v:hi} cm", "{v:lo|two}-{v:hi|three} cm", "IL-{v:lo}"])
def test_a_range_is_not_a_minus_sign(text):
    from steward.video_text import changed_by_text

    assert changed_by_text(text) == []


@pytest.mark.parametrize("new", ["change: \u2013{v:red_cm} cm", "- {v:red_cm} cm"])
def test_a_dash_that_may_be_a_minus_is_listed(ex, new):
    ex.edit("video.toml", "Red light: {v:red_cm} cm", new)
    assert ex.final()["R-18"] == "PASS" and "R-18.dash_to_read" in ex.codes("R-18")


def test_status_shows_what_the_captions_rule_leaves_to_a_person(cli, ex):
    ex.edit("video.toml", "so the stem bends.", "so the stem bends, p < x.")
    ex.edit("final.srt", "so the stem bends.", "[plants cured] so the stem bends, p > x.")
    ex.final()
    v, = json.loads(cli("video", "status", "--format", "json", "--repo", ex.root)[1])["videos"]
    assert {"R-30.cue_left_out", "R-30.symbols_differ"} <= {x["code"] for x in v["checks"]["for_review"]}


@pytest.mark.parametrize("told,description,want", [
    ("The voice is AI-generated.", d, True) for d in ("(The voice is AI-generated.)", '"The voice is AI-generated."', "\U0001f399 The voice is AI-generated.",
                                                      "1) The voice is AI-generated.", "Notice \u2014 The voice is AI-generated.", "# The voice is AI-generated.",
                                                      "> The voice is AI-generated.", 'He said "yes." The voice is AI-generated.')] + [
    ("I develop the tool shown here", "I develop the tool shown here (Acme).", True), ("AI voice", "There is no AI voice in it.", False),
    ("AI voice", "Not an AI voice.", False), ("AI", "AI-free film.", False), ("AI voice", "AI voices are not used.", False)])
def test_a_disclosure_in_ordinary_punctuation(told, description, want):
    from steward.video_package import _stated

    assert _stated(told, description) is want


@pytest.mark.parametrize("a,b", [("two million cells", "2 million cells"), ("two point five billion", "2.5 billion"), ("three hundred thousand", "300 thousand")])
def test_captions_digits_with_a_scale_word(a, b):
    assert not any(compare(tokens(a, "en"), tokens(b, "en"), "en").values())


@pytest.mark.parametrize("line,want", [("R&amp;D at p &lt; 5", "R&D at p < 5"), ("the&nbsp;light", "the\xa0light"), ("<ruby>Towards<rt>to</rt></ruby> it", "Towards [to]  it"),
                                       ("one<br>two", "one two"), ("<b and it cures forty people>", "<b and it cures forty people>"), ("<v.loud Ann>Hi</v>", "Hi")])
def test_captions_tags_and_entities_as_a_player_shows_them(line, want):
    c, = parse(f"WEBVTT\n\n00:00.000 --> 00:04.000\n{line}\n".encode(), "a.vtt")
    assert c.text == want


def test_captions_control_characters_do_not_stop_the_check(ex):
    ex.edit("video.toml", "This is not a new finding.", "This is not \\u001e5\\u001e a new finding.")
    assert ex.final()["R-30"] in ("FAIL", "INCOMPLETE")


def test_captions_common_silent_cues():
    from steward.video_captions import without_cues

    assert without_cues("[no audio] [No sound] [not proven]", "en")[1] == ["[no audio]", "[No sound]"]


def test_a_format_shows_the_value(ex):
    ex.edit("values.toml", 'pointer = "/red_cm"', 'pointer = "/red_cm"\nformat = "99"')
    ex.edit("video.toml", "{v:red_cm|eleven point two}", "{v:red_cm}")
    assert ex.final()["R-18"] == "FAIL" and "R-18.format_fixed" in ex.codes("R-18")


@pytest.mark.parametrize("fmt,said,want", [("{} million", "two million", True), ("{} million", "two", False), ("{}M", "two million", True), ("{} M", "two", True),
                                           ("{}M", "three", False)])
def test_a_scale_in_the_format(fmt, said, want):
    from steward.video_text import shown_agrees

    n = spoken_number(said)
    assert (agrees(2, fmt, n) and shown_agrees(fmt.format(2), n) is not False) is want


def test_ordinary_sentences_with_point_are_not_decimals():
    assert unmarked("at this point three five-year studies began", "en")[0] == []


def test_a_linked_folder_is_refused_by_the_check_too(ex):
    ex.dir.rename(ex.root / "real")
    ex.dir.symlink_to("real")
    assert _focused(ex, "R-16") == "FAIL"


def test_the_same_film_with_two_caption_files(cli, ex, tools):
    import shutil

    ex.edit("video.toml", 'captions = "final.srt"', 'captions = "final.srt"\n\n[[outputs]]\nfile = "b.mp4"\nformat = "16:9"\nsize = [1920, 1080]\nfps = 30\ncaptions = "b.srt"')
    (ex.dir / "b.srt").write_text((ex.dir / "final.srt").read_text() + "\n")
    (ex.dir / "final-16x9.mp4").write_bytes(b"x")
    shutil.copy(ex.dir / "final-16x9.mp4", ex.dir / "b.mp4")
    code, _, err = cli("video", "measure", NAME, "--repo", ex.root)
    assert code == 0, err


def test_a_lower_case_placeholder_is_not_a_reviewer(cli, ex):
    finish(ex.root)
    ex.edit("review.toml", '"R. Viewer"', '"tbd"')
    assert statuses(cli, ex.root, "--final")["R-98"] == "INCOMPLETE"
