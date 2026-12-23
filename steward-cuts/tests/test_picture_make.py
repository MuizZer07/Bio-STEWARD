"""What is drawn, the yes to the script, and the finished file."""

from __future__ import annotations

import json
import shutil

import gallery
import numpy as np
import pytest
from conftest import edit
from steward.cli import main as steward
from steward_cuts import MakerError, make as mk, render
from steward_cuts.cli import main
from steward_cuts.look import Look, Theme
from steward_cuts.pen import Fonts, Pen
from steward_cuts.stage import Stage

FF = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="FFmpeg is not installed")


def stage(project, tone, wide=False):
    job, tm, look, theme, _ = mk.prepare(mk.load(project, None), tone)
    return Stage(job.plan, tm, look, theme, job.shown, job.raw, job.folder, wide)


def draw_all(st):
    surf = render.surface((st.w, st.h))
    for t, _ in render.moments(st):
        st.frame(surf.getCanvas(), t)


def pen(allowed):
    p = Pen(render.surface((200, 200)).getCanvas(), Fonts(Theme(), mk.Path(".")), Theme())
    p.allowed, p.where = allowed, "x"
    return p


@pytest.mark.parametrize("wide", [False, True])
def test_every_card_draws(project, tone, wide):
    (project / "seedling/video.toml").write_text(gallery.plan())
    (project / "seedling/look.toml").write_text(gallery.look())
    draw_all(stage(project, tone, wide))


@pytest.mark.parametrize("card", ["#000000", "#141B33", "#0B5D3B"])
def test_every_card_can_be_read_on_a_dark_picture(project, tone, card):
    (project / "seedling/video.toml").write_text(gallery.plan())
    (project / "seedling/look.toml").write_text('theme = "theme.toml"\n' + gallery.look())
    (project / "seedling/theme.toml").write_text(f'ink = "#FFFFFF"\nbackground = "{"#000000" if card == "#000000" else "#0B1020"}"\ncard = "{card}"\n')
    stage(project, tone)  # the rehearsal refuses a text that cannot be read


@pytest.mark.parametrize("text, ok", [("11.2", True), ("11.2 cm", True), ("11", False), ("1.2", False), ("2", False), ("Red", True), ("Re", False),
                                      ("11.3", False), ("?", True), ("5", False), ("-5", True), ("91%", True), ("91", False)])
def test_the_pen_writes_only_what_the_plan_says(text, ok):
    p = pen(["Red light 11.2 cm", "-5", "91%"])
    if ok:
        p.text(text, 100, 100, 20)
    else:
        with pytest.raises(MakerError, match="not in the plan"):
            p.text(text, 100, 100, 20)


def test_a_custom_card_cannot_type_its_own_number(project, tone):
    edit(project / "seedling/plants.py", ("pen.text(scene.items[i].parts[1],", 'pen.text("12.9",'))
    with pytest.raises(MakerError, match="'12.9' is not in the plan"):
        draw_all(stage(project, tone))


def test_a_changed_result_changes_the_picture_and_the_file(project, tone):
    st = stage(project, tone)
    t = st.scenes[1].time.end - .2
    a = render.pixels(st, render.surface((270, 480)), (270, 480), t)
    (project / "results/heights.json").write_text('{"red_cm": 11.2, "blue_cm": 3.9}')
    with pytest.raises(MakerError, match="seven point nine"):  # the voice would say the old number
        mk.load(project, None)
    edit(project / "seedling/video.toml", ("seven point nine", "three point nine"))
    b = render.pixels(stage(project, tone), render.surface((270, 480)), (270, 480), t)
    assert (a != b).any()


def test_two_renders_have_the_same_frames(project, tone):
    st, st2 = stage(project, tone), stage(project, tone)
    for t in (0.0, 5.0, 15.0, 25.0):
        assert np.array_equal(render.pixels(st, render.surface((270, 480)), (270, 480), t), render.pixels(st2, render.surface((270, 480)), (270, 480), t))


def test_the_label_is_always_drawn(project, tone, monkeypatch):
    st = stage(project, tone)
    drawn: set[str] = set()
    real = Pen.text
    monkeypatch.setattr(Pen, "text", lambda self, s, *a, **k: (drawn.add(s) if k.get("alpha", 1) > .9 else None, real(self, s, *a, **k))[1])
    surf = render.surface((st.w, st.h))
    for s in st.scenes:
        drawn.clear()
        st.frame(surf.getCanvas(), s.time.end - .1)
        assert not s.label or s.label in drawn, s.id


def test_text_that_cannot_be_read_is_refused(project, tone):
    edit(project / "seedling/video.toml", ('"The study is invented"', '"' + "A very long heading that goes on " * 6 + '"'))
    with pytest.raises(MakerError, match="too long to read"):
        draw_all(stage(project, tone))


@pytest.mark.parametrize("change, says", [
    (('tag = "Quick quiz"', 'tag = "Another tag"'), "not one of its on_screen"), (("reveal_sentence = 2", "reveal_sentence = 9"), "reveal_sentence"),
    (('id = "why"', 'id = "nope"'), "no such scene"), (('file = "plants.py"', 'file = "../plants.py"'), "inside the video's folder"),
    (('file = "plants.py"', 'file = "other.py"'), "does not exist"), (('card = "end"', 'card = "bars"'), "marked number"),
    (('stamp = "check"', 'stamp = "logo"'), "needs a logo")])
def test_a_wrong_look_says_what_is_wrong(project, tone, change, says):
    edit(project / "seedling/look.toml", change)
    with pytest.raises(MakerError, match=says):
        draw_all(stage(project, tone))


def test_a_draft_look_can_be_drawn(project, tone):
    (project / "seedling/look.toml").unlink()
    assert main(["look", "--repo", str(project)]) == 0
    assert Look.model_validate(__import__("tomllib").loads((project / "seedling/look.toml").read_text())).scenes[1].card == "title"
    draw_all(stage(project, tone))
    assert main(["look", "--repo", str(project)]) == 1  # it never replaces one


# ---------------------------------------------------------------- the yes
def yes(job, said="yes"):
    mk.approve(job, "Example Person", said, mk.script_code(job))


def test_nothing_is_made_without_a_yes(project, tone):
    with pytest.raises(MakerError, match="nobody has said yes"):
        mk.make(mk.load(project, None), speaker=tone)
    assert not list(project.rglob("*.mp4")) and not tone.said


@pytest.mark.parametrize("a, b", [("Take a guess.", "Guess."), ("Seedlings were taller", "Seedlings were much taller"), ("Red light wins", "Red wins"),
                                  ('stage = "development"', 'stage = "analysis"'), ("doi:10.5555/12345678", "doi:10.5555/99999999")])
def test_a_change_after_the_yes_asks_again(project, a, b):
    job = mk.load(project, None)
    yes(job, "yes")
    assert mk.approved(mk.load(project, None)) is None
    edit(project / "seedling/video.toml", (a, b))
    assert "changed after the yes" in mk.approved(mk.load(project, None))


def test_the_times_do_not_need_a_new_yes(project, tone):
    yes(mk.load(project, None), "yes")
    mk.prepare(mk.load(project, None), tone)
    assert mk.approved(mk.load(project, None)) is None


def test_an_approval_needs_the_name_and_the_words(project, capsys):
    assert main(["make", "--repo", str(project), "--script-approved", "yes"]) == 1
    assert "go together" in capsys.readouterr().err


def test_the_script_is_readable(project, capsys):
    assert main(["script", "--repo", str(project)]) == 0
    out = capsys.readouterr().out
    assert "our seedlings grew 11.2 centimetres" in out and "sources: doi:10.5555/12345678" in out and "(quiz)" in out


# ---------------------------------------------------------------- the file
def small(project):
    edit(project / "seedling/video.toml", ("[1080, 1920]", "[180, 320]"), ("[1920, 1080]", "[320, 180]"), ("fps = 30", "fps = 6"))


@FF
def test_from_a_yes_to_a_file_the_kit_accepts(project, tone, capsys, monkeypatch):
    small(project)
    job = mk.load(project, None)
    yes(job, "yes, go")
    assert mk.make(job, speaker=tone) == ["seedling-9x16.mp4", "seedling-16x9.mp4"]
    log = json.loads((project / "seedling/render-log.json").read_text())
    assert log["voice"]["id"] == "test tone" and set(log["inputs"]) == {"look.toml", "plants.py", "script"} and len(log["outputs"]) == 2
    capsys.readouterr()
    from steward_cuts.cli import _check

    assert _check(project, "seedling") == 0
    out = capsys.readouterr().out
    assert "Checks, as for a final video: clear" in out and "Human review: not approved" in out and "Publication: not ready" in out
    assert steward(["check", "video", "--final", "--repo", str(project)]) != 0  # R-98 stays open: no person has watched it
    assert not list(project.rglob(".maker-*")) and not list(project.rglob("__pycache__"))


@FF
def test_a_failed_render_keeps_the_old_file(project, tone):
    small(project)
    old = project / "seedling/seedling-9x16.mp4"
    old.write_bytes(b"the old one")
    (project / "seedling/render-log.json").write_text(json.dumps({"outputs": {old.name: {"sha256": mk.sha(b"the old one")}}}))
    edit(project / "seedling/plants.py", ("def draw(pen, scene):\n", "def draw(pen, scene):\n    if scene.u > 2:\n        raise ValueError('boom')\n"))
    yes(mk.load(project, None), "yes")
    with pytest.raises(MakerError, match="boom"):
        mk.make(mk.load(project, None), speaker=tone)
    assert old.read_bytes() == b"the old one" and not list(project.rglob(".maker-*"))


@FF
def test_what_the_maker_writes_is_private(project, tone):
    from steward import video as vd
    from steward.models import load_config

    small(project)
    yes(mk.load(project, None), "yes")
    mk.make(mk.load(project, None), speaker=tone)
    cfg = load_config(project)
    for p in (project / "seedling").rglob("*"):
        if p.is_file():
            assert vd.is_private(cfg, p.relative_to(project).as_posix(), p.read_bytes(), project), p
    for n in ("script-approval.json", "render-log.json", "look.toml"):  # also when one lies elsewhere
        assert vd.is_private(cfg, f"docs/{n}", (project / "seedling" / n).read_bytes(), project)


def test_the_kit_does_not_need_the_maker():
    import steward

    text = "".join(p.read_text(encoding="utf-8") for p in mk.Path(steward.__file__).parent.rglob("*.py"))
    assert "import steward_cuts" not in text and "from steward_cuts" not in text
