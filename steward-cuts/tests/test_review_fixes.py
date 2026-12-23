"""What the independent review of 2026-12-22 found, one test for each finding."""

from __future__ import annotations

import json
import shutil

import numpy as np
import pytest
from conftest import edit
from steward_cuts import MakerError, look as lk, make as mk, render, timing, voice, words
from steward_cuts.cli import main
from steward_cuts.stage import Stage
from test_picture_make import FF, draw_all, pen, small, stage, yes

HEAD = '''schema = "steward.video/0.1"
purpose = "public-communication"
audience = "public"
stage = "development"
stage_source = "confirmed"
duration_s = 9
duration_tolerance_s = 5
'''


def one(project, card, screen, said="Look at this.", label="Invented example", extra="", values=""):
    """A plan of one scene."""
    (project / "seedling/video.toml").write_text(f'''{HEAD}
[[scenes]]
id = "a"
start_s = 0
end_s = 9
narration = "{said}"
on_screen = {json.dumps(screen, ensure_ascii=False)}
representation = "invented-data"
label = "{label}"
no_claims_reason = "Invented for this test."

[[outputs]]
file = "a.mp4"
format = "9:16"
size = [270, 480]
fps = 5
''', encoding="utf-8")
    (project / "seedling/look.toml").write_text(f'schema = "steward.video_look/0.1"\n[[scenes]]\nid = "a"\ncard = "{card}"\n{extra}\n')


# ---- 1
@pytest.mark.parametrize("line", ['eleven = "twelve"', 'taller = "twelve"', '"grew 3" = "grew"', 'is = "is not"', 'stem = " "'])
def test_say_holds_no_number_and_no_negation(project, line):
    edit(project / "seedling/look.toml", ("[voice]", f"[say]\n{line}\n\n[voice]"))
    with pytest.raises(MakerError, match="say"):
        mk.load(project, None) and lk.load(project / "seedling", mk.load(project, None).plan)


def test_say_is_part_of_the_yes_and_of_the_script(project):
    yes(mk.load(project, None))
    edit(project / "seedling/look.toml", ("[voice]", '[say]\ntaller = "shorter"\n\n[voice]'))
    job = mk.load(project, None)
    assert "changed after the yes" in mk.approved(job) and "taller as: shorter" in mk.script_text(job)


def test_say_never_reaches_into_a_marker():
    assert words.spoken("The grew {v:a|grew two} grew.", {"a": "2"}, {"grew": "x"}) == "The x grew two x."


# ---- 2, 9
class Meddler:
    id, language = "meddler", "en-us"

    def __init__(self, act):
        self.act = act

    def say(self, text):
        if self.act:
            self.act()
            self.act = None
        return (0.3 * np.sin(np.arange(48000) / 9)).astype(np.float32)


def test_a_number_that_changes_while_the_voice_is_made_stops_it(project):
    edit(project / "seedling/video.toml", ("{v:red_cm|eleven point two}", "{v:red_cm}"))
    job = mk.load(project, None)
    with pytest.raises(MakerError, match="changed while"):
        mk.prepare(job, Meddler(lambda: (project / "results/heights.json").write_text('{"red_cm": 99.9, "blue_cm": 7.9}')))


def test_an_edit_made_while_the_voice_is_made_is_kept(project):
    plan = project / "seedling/video.toml"
    with pytest.raises(MakerError, match="was edited while"):
        mk.prepare(mk.load(project, None), Meddler(lambda: edit(plan, ("The dark side grows", "The dark side grows more"))))
    assert "The dark side grows more" in plan.read_text()


@FF
def test_a_script_that_changes_during_the_render_replaces_nothing(project, tone, monkeypatch):
    small(project)
    yes(mk.load(project, None))
    real = render.write

    def slow(*a, **k):
        edit(project / "seedling/video.toml", ("Red light wins", "Red light loses"))
        monkeypatch.setattr(render, "write", real)
        return real(*a, **k)

    monkeypatch.setattr(render, "write", slow)
    with pytest.raises(MakerError, match="no video was replaced"):
        mk.make(mk.load(project, None), speaker=tone)
    assert not list(project.rglob("*.mp4")) and not list(project.rglob(".maker-*"))


# ---- 3, 4, 5, 6
def test_a_bar_is_as_high_as_the_number_shown_on_it(project, tone):
    one(project, "bars", ["Heights", "Day {i:90} | {i:5} | cm", "Day {i:3} | {i:50} | cm"])
    st = stage(project, tone)
    assert [i.value for i in st.scenes[0].items] == [5, 50]
    draw_all(st)


@pytest.mark.parametrize("screen, extra, says", [
    (["H", "A | {i:97%}", "L | {i:0.95}"], 'limit = "L"', "percent"), (["H", "A | {i:5} | cm", "B | {i:50} | mm"], "", "same unit"),
    (["H", "A | {i:5} | cm", "L | {i:50}"], 'limit = "L"', "same unit"), (["H", "A | {i:5} of {i:9}"], "", "one marked number"),
    (["H", "A {i:4} | five"], "", "one marked number")])
def test_bars_that_cannot_be_compared_are_refused(project, tone, screen, extra, says):
    one(project, "bars", screen, extra=extra)
    with pytest.raises(MakerError, match=says):
        stage(project, tone)


def test_a_short_sentence_leaves_time_for_the_card(project, tone, monkeypatch):
    one(project, "bars", ["Six", *(f"B{i} | {{i:{i}}} | cm" for i in range(1, 7))], said="Look.")
    st = stage(project, tone)
    from steward_cuts.pen import Pen

    seen, real = set(), Pen.text
    monkeypatch.setattr(Pen, "text", lambda self, s, *a, **k: (seen.add(s) if k.get("alpha", 1) > .99 else None, real(self, s, *a, **k))[1])
    st.frame(render.surface((1080, 1920)).getCanvas(), st.tm.total - .6)
    assert {str(i) for i in range(1, 7)} <= seen


# ---- 7
@pytest.mark.parametrize("bad", ["p < 0.05", "10⁻³", "10^5", "5–10", "5-10", "1 200", ".05", "2 × 3", "5 μM", "1/2", "1.2e-5", "~5", "H₂O"])
def test_the_voice_refuses_what_it_would_lose(bad):
    with pytest.raises(MakerError, match="in words"):
        words.spoken(f"It was {bad} here.", {})
    assert words.spoken("It was {v:x|said well} here.", {"x": bad}) == "It was said well here."


@pytest.mark.parametrize("good", ["-5 degrees, 91% and 1,200 plants: 0.91!", "“Naïve” cells — isn't it? (Yes…)", "R2-D2 & co"])
def test_the_voice_takes_plain_text(good):
    assert words.spoken(good, {}) == good


# ---- 8, 11
def test_a_character_without_a_font_is_never_an_empty_box():
    p = pen(["Dose 5 μM vs. Δ α", "H₂O 中"])
    p.text("Dose 5 μM vs. Δ α", 100, 100, 20, face="bold")
    assert [f for f, _ in p.fonts.runs("bold", "5 μM")] == ["bold", "text", "bold"]
    with pytest.raises(MakerError, match="U\\+4E2D"):
        p.text("H₂O 中", 100, 100, 20)


@pytest.mark.parametrize("text, plan", [("3", "3 million"), ("10", "5 × 10⁻³"), ("5", "5 × 10⁻³"), ("2", "1/2"), ("200", "1 200"), ("1", "1 200"), ("5", "10^5"),
                                        ("0.91", "0.91 %"), ("0.05", "< 0.05"), ("5", "minus 5"), ("5", "5 – 10"), ("10", "5–10")])
def test_a_part_of_a_number_is_another_number(text, plan):
    p = pen([plan])
    p.text(plan, 1, 1, 9)
    with pytest.raises(MakerError, match="not in the plan"):
        p.text(text, 100, 100, 20)


def test_the_lines_of_a_wrapped_text_can_be_drawn():
    p = pen(["We counted 3 million cells"])
    for ln in p.wrap("We counted 3 million cells", 30, 200, 3)[0]:
        p.text(ln, 1, 1, 20)


def test_a_drawing_cannot_leave_its_card(project, tone):
    edit(project / "seedling/plants.py", ("def draw(pen, scene):\n", "def draw(pen, scene):\n    pen.canvas.restore(); pen.canvas.restore()\n"))
    with pytest.raises(MakerError, match="more often than it saves"):
        stage(project, tone)


# ---- 12
def test_the_yes_is_for_the_script_that_was_shown(project, capsys):
    assert main(["script", "--repo", str(project)]) == 0
    code = capsys.readouterr().out.split("Script code: ")[1].split()[0]
    edit(project / "seedling/video.toml", ("Take a guess.", "It cures everything."))
    assert main(["make", "--repo", str(project), "--by", "Ada", "--script-approved", "yes", "--code", code]) == 1
    assert "changed after it was shown" in capsys.readouterr().err and not (project / "seedling/script-approval.json").exists()


# ---- 13
@pytest.mark.parametrize("text", ["{v:red_cm}{v:blue_cm}", "1{v:red_cm}", "{v:red_cm}5", "{n:3}{n:4}", "{v:red_cm}.{v:blue_cm}"])
def test_two_numbers_never_touch(project, text):
    edit(project / "seedling/video.toml", ("Take a guess.", f"We saw {text} things."))
    with pytest.raises(MakerError, match="beside the marker"):
        mk.load(project, None)


# ---- 14
@pytest.mark.parametrize("what", ["out", ".maker", "seedling.srt"])
def test_nothing_is_written_through_a_link(project, tone, tmp_path, what):
    outside = tmp_path / "outside"
    outside.mkdir()
    (project / "seedling" / what).symlink_to(outside / "f" if "." in what[1:] else outside)
    edit(project / "seedling/video.toml", ('"seedling-9x16.mp4"', '"out/a.mp4"'))
    with pytest.raises(MakerError, match="is a link"):
        mk.prepare(mk.load(project, None), tone)
    assert not list(outside.iterdir())


# ---- 10, 15
@FF
def test_an_edited_video_is_not_replaced(project, tone):
    small(project)
    yes(mk.load(project, None))
    mk.make(mk.load(project, None), speaker=tone)
    mk.make(mk.load(project, None), speaker=tone)  # its own files it replaces
    (project / "seedling/seedling-9x16.mp4").write_bytes(b"my own cut")
    with pytest.raises(MakerError, match="not the file that the maker wrote"):
        mk.make(mk.load(project, None), speaker=tone)
    assert (project / "seedling/seedling-9x16.mp4").read_bytes() == b"my own cut"


@FF
def test_all_files_or_none(project, tone, monkeypatch):
    small(project)
    yes(mk.load(project, None))
    mk.make(mk.load(project, None), speaker=tone)
    before = {p.name: p.read_bytes() for p in (project / "seedling").glob("*.mp4")} | {"log": (project / "seedling/render-log.json").read_bytes()}
    real, n = render.write, []

    def second_fails(*a, **k):
        n.append(1)
        if len(n) == 2:
            raise MakerError("no more")
        return real(*a, **k)

    monkeypatch.setattr(render, "write", second_fails)
    with pytest.raises(MakerError, match="no more"):
        mk.make(mk.load(project, None), speaker=tone)
    assert before == {p.name: p.read_bytes() for p in (project / "seedling").glob("*.mp4")} | {"log": (project / "seedling/render-log.json").read_bytes()}


@FF
def test_problems_are_found_before_anything_is_written(project, tone):
    before = (project / "seedling/video.toml").read_text()
    edit(project / "seedling/video.toml", ("[1920, 1080]", "[1921, 1080]"))
    yes(mk.load(project, None))
    with pytest.raises(MakerError, match="even"):
        mk.make(mk.load(project, None), speaker=tone)
    (project / "seedling/video.toml").write_text(before.replace("The study is invented", "A heading that is far too long " * 8))
    text = (project / "seedling/video.toml").read_text()
    with pytest.raises(MakerError, match="too long"):
        mk.prepare(mk.load(project, None), tone)
    assert (project / "seedling/video.toml").read_text() == text and not (project / "seedling/seedling.srt").exists()


# ---- 16
def test_a_changed_voice_file_is_noticed(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("STEWARD_CUTS_HOME", str(tmp_path))
    for n in voice.FILES:
        (tmp_path / n).write_bytes(b"something else")
    assert main(["setup", "--check"]) == 1 and "not the file that the maker knows" in capsys.readouterr().out


# ---- 17
@pytest.mark.parametrize("wide", [False, True])
def test_a_long_label_fits_beside_the_countdown(project, tone, wide):
    p = project / "seedling/video.toml"
    edit(p, ('label = "Invented example"', 'label = "Invented  example, made only to\\nshow the bending"'), ('"Towards the light"]', '"Towards the light", "Round two"]'))
    edit(project / "seedling/look.toml", ('id = "question"\n', 'id = "question"\ntag = "Round two"\n'))
    draw_all(stage(project, tone, wide))


# ---- 18
def test_sentences_keep_their_brackets_and_abbreviations():
    s = 'It grew (by {i:5} cm.) Then "it stopped." Now rest.'
    assert words.sentences(s) == ["It grew (by {i:5} cm.)", 'Then "it stopped."', "Now rest."]
    assert words.sentences("Dr. Smith saw approx. {i:5} vs. {i:6} plants. No. {i:7} died. No. The rest lived.") == [
        "Dr. Smith saw approx. {i:5} vs. {i:6} plants.", "No. {i:7} died.", "No.", "The rest lived."]
    assert words.spoken("Dr. Smith saw No. {i:7|seven} vs. it.", {}) == "doctor Smith saw number seven versus it."


# ---- 19
def test_five_long_texts_do_not_overlap(project, tone, monkeypatch):
    long = "A text that needs quite a lot of room on the picture so it takes three lines or"
    one(project, "title", ["Head", *(f"{long} {w}" for w in ("aa", "bb", "cc", "dd", "ee"))])
    from steward_cuts.pen import Pen

    rows, real = [], Pen.text
    st = stage(project, tone)
    monkeypatch.setattr(Pen, "text", lambda self, s, x, y, size, *a, **k: (rows.append((y, size)) if x == 470 else None, real(self, s, x, y, size, *a, **k))[1])
    st.frame(render.surface((1080, 1920)).getCanvas(), st.tm.total - .1)
    assert len(rows) >= 10 and all(b[0] - a[0] >= a[1] for a, b in zip(rows, rows[1:])) and rows[0][0] > 40 and rows[-1][0] < 850


# ---- 20
def test_expected_errors_are_messages(project, tone, capsys):
    f = project / "seedling"
    mk.prepare(mk.load(project, None), tone)
    for w in (f / ".maker/voice").glob("*.wav"):
        w.write_bytes(b"RIFF")
    mk.prepare(mk.load(project, None), tone)  # a damaged recording is made again
    (f / "seedling.srt").unlink()
    (f / "seedling.srt").mkdir()
    with pytest.raises(MakerError, match="is a folder"):
        mk.prepare(mk.load(project, None), tone)
    (f / "seedling.srt").rmdir()
    (f / "logo.png").write_text("not an image")
    (f / "theme.toml").write_text('logo = "logo.png"\n')
    edit(f / "look.toml", ("[voice]", 'theme = "theme.toml"\n\n[voice]'))
    with pytest.raises(MakerError, match="logo"):
        stage(project, tone)


@pytest.mark.parametrize("code, says", [("    raise SystemExit(0)\n", "SystemExit"), ("    pass\nraise SystemExit(0)\n", "SystemExit")])
def test_a_card_cannot_end_the_program(project, tone, code, says):
    (project / "seedling/plants.py").write_text("def draw(pen, scene):\n" + code)
    with pytest.raises(MakerError, match=says):
        stage(project, tone)


def test_a_card_may_use_dataclasses(project, tone):
    (project / "seedling/plants.py").write_text("from __future__ import annotations\nfrom dataclasses import dataclass\n\n@dataclass\nclass A:\n    x: int\n\n"
                                                "def draw(pen, scene):\n    pen.circle(A(9).x, 9, 9, '#000000')\n"
                                                "    for i, it in enumerate(scene.items):\n        for k, x in enumerate(it.parts):\n            pen.text(x, 470, 120 + 200 * i + 60 * k, 48)\n")
    draw_all(stage(project, tone))


def test_line_ends_and_odd_strings(project, tone):
    p = project / "seedling/video.toml"
    p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n").replace(b"question_end_s = 14\r\n", b"").replace(b"answer_at_s = 19.2\r\n", b""))
    mk.prepare(mk.load(project, None), tone)
    raw = p.read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n")
    odd = raw.replace(b'no_claims_reason = "Asks a question; it states no result."', b'no_claims_reason = """x\r\n[[scenes]]\r\n[[scenes]]\r\ny"""').replace(b"duration_s = ", b"duration_s = 1")
    p.write_bytes(odd)
    with pytest.raises(MakerError, match="safely"):
        mk.prepare(mk.load(project, None), tone)
    assert p.read_bytes() == odd


def test_a_silent_video_has_no_caption_file(project, tone):
    one(project, "title", ["Head", "Text"], said="")
    edit(project / "seedling/video.toml", ('format = "9:16"', 'format = "9:16"\ncaptions = "a.srt"'))
    with pytest.raises(MakerError, match="no narration"):
        mk.prepare(mk.load(project, None), tone)
