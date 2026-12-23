"""The words, the voice route, the times and the captions."""

from __future__ import annotations

import io
import shutil
import tomllib

import numpy as np
import pytest
from conftest import edit
from steward_cuts import MakerError, make as mk, timing, voice, words

VALUES = {"red_cm": "11.2", "auc": "0.91"}


def test_a_marked_number_reaches_the_voice_and_the_caption():
    # the first build split on a character that Python counts as white space, and the voice would have said "0"
    s = "Under red light, they grew {v:red_cm|eleven point two} centimetres."
    assert words.spoken(s, VALUES) == "Under red light, they grew eleven point two centimetres."
    assert words.shown(s, VALUES) == "Under red light, they grew 11.2 centimetres."
    gs = words.groups(s, VALUES, [])
    assert " ".join(g.shown for g in gs) == words.shown(s, VALUES)
    assert [g.shown for g in gs if g.key and "11.2" in g.shown]


def test_a_number_with_punctuation_and_without_a_spoken_form():
    assert words.shown("It was {v:auc}, not {i:12|twelve}.", VALUES) == "It was 0.91, not 12."
    assert words.spoken("It was {v:auc}, not {i:12|twelve}.", VALUES) == "It was 0.91, not twelve."


def test_sentences():
    assert words.sentences("One {v:a|zero. five}. Is it? Yes! It costs 3.5 e.g. here.") == ["One {v:a|zero. five}.", "Is it?", "Yes!", "It costs 3.5 e.g. here."]
    assert words.sentences("  ") == []


def test_groups_are_short_and_end_at_a_comma():
    gs = words.groups("Cells on the dark side grow longer, so the stem bends towards it.", {}, ["dark side"])
    assert all(len(g.shown) <= 26 and len(g.shown.split()) <= 5 for g in gs)
    assert any(g.shown.endswith("longer,") for g in gs)


def test_the_times_are_the_voice(project, tone):
    job, tm, *_ = mk.prepare(mk.load(project, None), tone)
    plan = job.plan
    assert plan.duration_s == tm.total == plan.scenes[-1].end_s
    for s, nxt in zip(plan.scenes, plan.scenes[1:]):
        assert s.end_s == nxt.start_s
    for st in tm.scenes:
        for ln in st.lines:
            assert st.start <= ln.start < ln.end <= st.end
            assert ln.end - ln.start == pytest.approx(len(ln.audio) / 24000, abs=.002)
    q = next(s for s in plan.scenes if s.kind == "quiz")
    assert q.answer_at_s - q.question_end_s >= q.min_pause_s == 5
    lines = next(s for s in tm.scenes if s.id == q.id).lines
    assert lines[1].end <= q.question_end_s and lines[2].start >= q.answer_at_s
    assert not mk.plan_problems(job)


def test_only_the_times_change_in_the_plan(project, tone):
    path = project / "seedling/video.toml"
    edit(path, ("start_s = 4\n", "start_s = 4   # the measuring\n"))
    before = path.read_text()
    mk.prepare(mk.load(project, None), tone)
    after = path.read_text()
    a, b = before.split("\n"), after.split("\n")
    assert len(a) == len(b)
    assert all(x == y or x.split("=")[0].strip() in ("start_s", "end_s", "question_end_s", "answer_at_s", "duration_s") for x, y in zip(a, b))
    assert "# the measuring" in after and after.startswith("# The plan of a synthetic video")
    mk.prepare(mk.load(project, None), tone)
    assert path.read_text() == after  # the same voice gives the same times
    assert len(tone.said) == 11       # and an unchanged sentence is not spoken again


def test_quiz_times_are_added_when_the_plan_has_none(project, tone):
    path = project / "seedling/video.toml"
    edit(path, ("question_end_s = 14\n", ""), ("answer_at_s = 19.2\n", ""))
    job, *_ = mk.prepare(mk.load(project, None), tone)
    assert job.plan.scenes[2].answer_at_s


def test_a_plan_it_cannot_edit_safely_is_left_alone(project, tone):
    path = project / "seedling/video.toml"
    edit(path, ("start_s = 4\n", "'start_s' = 4\n"))
    before = path.read_text()
    with pytest.raises(MakerError, match="safely"):
        mk.prepare(mk.load(project, None), tone)
    assert path.read_text() == before and not (project / "seedling/seedling.srt").exists()


def test_a_quiz_needs_its_question_and_its_answer(project, tone):
    edit(project / "seedling/video.toml", ("Which way do they bend? Towards the light.", "Which way do they bend?"))
    with pytest.raises(MakerError, match="then the answer"):
        mk.prepare(mk.load(project, None), tone)


def test_captions_and_an_edited_caption_file(project, tone):
    mk.prepare(mk.load(project, None), tone)
    srt = project / "seedling/seedling.srt"
    assert "our seedlings grew 11.2 centimetres." in srt.read_text() and "eleven" not in srt.read_text()
    mk.prepare(mk.load(project, None), tone)
    srt.write_text(srt.read_text().replace("Take a guess", "Guess"))
    with pytest.raises(MakerError, match="was edited"):
        mk.prepare(mk.load(project, None), tone)


def test_vtt():
    tm = timing.Timing([timing.SceneTime("a", 0, 2, [timing.Line(.3, 61.5, "Hi.", np.zeros(1))])], [], 62)
    assert timing.captions(tm, True).startswith("WEBVTT\n\n1\n00:00:00.300 --> 00:01:01.500\nHi.")


@pytest.mark.skipif(shutil.which("espeak-ng") is None, reason="espeak-ng is not installed")
def test_the_last_letter_is_spoken():
    # espeak-ng drops the last letter of its input when no newline follows
    import json
    from pathlib import Path

    vocab = json.loads((Path(voice.__file__).parent / "phonemes.json").read_text())
    p = voice.phonemes("Under red light, they bend.", "en-us", vocab)
    assert p.endswith("bˈɛnd.") and "lˈaɪt," in p


def test_a_wrong_download_is_not_kept(tmp_path, monkeypatch):
    monkeypatch.setenv("STEWARD_CUTS_HOME", str(tmp_path / "h"))
    with pytest.raises(MakerError, match="nothing was kept"):
        voice.fetch(lambda url: io.BytesIO(b"something else"))
    assert not list((tmp_path / "h").iterdir())


def test_only_english(project):
    with pytest.raises(MakerError, match="English only"):
        voice.lang("de")
    assert voice.lang("en-GB") == "en-gb"


def test_say_changes_the_voice_only(project, tone):
    p = project / "seedling/look.toml"
    edit(p, ("[voice]", '[say]\nstem = "stemm"\n\n[voice]'))
    mk.prepare(mk.load(project, None), tone)
    assert any("the stemm bends" in s for s in tone.said)
    assert "stemm" not in (project / "seedling/seedling.srt").read_text()


def test_toml_times_are_plain_numbers(project, tone):
    mk.prepare(mk.load(project, None), tone)
    doc = tomllib.loads((project / "seedling/video.toml").read_text())
    assert all(isinstance(s["end_s"], (int, float)) for s in doc["scenes"])
