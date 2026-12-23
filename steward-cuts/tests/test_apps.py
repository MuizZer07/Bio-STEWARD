"""General videos, drawings as data, no voice, and the server for desktop apps."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import time

import pytest
from conftest import edit
from steward_cuts import MakerError, drawing, make as mk, mcp, studio, voice
from steward_cuts.cli import main
from test_picture_make import FF, draw_all, stage

GUIDE = (mcp.GUIDE / "drawing.md").read_text(encoding="utf-8")
DOOR = re.search(r"```json\n(.*?)```", GUIDE, re.S).group(1)
SCENE = re.search(r"```toml\n(.*?)```", (mcp.GUIDE / "SKILL.md").read_text(encoding="utf-8"), re.S).group(1)
LOOK = ('schema = "steward.video_look/0.1"\nkey = ["door"]\n[voice]\nname = "none"\n[[scenes]]\nid = "door"\ncard = "drawing"\nfile = "door.json"\nfull = true\n')


def story_plan(size="[180, 320]"):
    head = studio.HEAD.format(note="", content='content = "general"\n') + "\n" + SCENE
    return (head + studio.TAIL).replace('ai_voice = { used = true, text = "The voice is AI-generated." }', "ai_voice = { used = false }").replace(
        "[1080, 1920]", size).replace("fps = 30", "fps = 6\naudio = false")


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "Steward Cuts"


@pytest.fixture
def cuts(folder, monkeypatch):
    monkeypatch.setattr(mcp, "WAIT", 60.0)
    c = mcp.Cuts(folder)
    yield c
    c.stop()


def call(c, tool, **args):
    r = c.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}})["result"]
    return r["isError"], "\n".join(x.get("text", "") for x in r["content"]), r["content"]


# ---------------------------------------------------------------- kinds
@pytest.mark.parametrize("kind", studio.KINDS)
def test_every_kind_starts_with_a_plan_that_reads(folder, kind, capsys):
    assert main(["new", "my-video", "--kind", kind, "--repo", str(folder)]) == 0
    text = (folder / "videos/my-video/video.toml").read_text()
    assert ('content = "general"' in text) == (kind != "research")
    assert studio.new(folder, "second", kind) and set(mk.load_config(folder).video) == {"my-video", "second"}
    assert main(["new", "second", "--kind", kind, "--repo", str(folder)]) == 1 and "already" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["../x", "A", "a b", "", "/tmp/x", "-x"])
def test_a_video_name_is_only_a_name(folder, name):
    with pytest.raises(MakerError):
        studio.new(folder, name, "story")
    assert not (folder / "steward.toml").exists()


def test_a_story_needs_no_stage_and_no_source(folder):
    studio.new(folder, "a", "story", story_plan())
    job = mk.load(folder, "a")
    mk.describe(job, "A door that was not there.")
    assert mk.plan_problems(job) == [] and "a story, a case or a description" in mk.script_text(job)


def test_a_fact_in_a_general_video_needs_its_source(folder):
    claim = '\n[[claims]]\nid = "c"\ntext = "Penicillin came from a mould"\norigin = "cited"\nstatus = "published"\nsources = [%s]\n[disclosures]'
    plan = story_plan().replace('no_claims_reason = "Invented story."', 'claims = ["c"]')
    studio.new(folder, "a", "description", plan.replace("\n[disclosures]", claim % ""))
    mk.describe(mk.load(folder, "a"), "On a mould.")
    assert any("R-17" in p for p in mk.plan_problems(mk.load(folder, "a")))
    (folder / "videos/a/video.toml").write_text(plan.replace("\n[disclosures]", claim % '"https://example.org/penicillin"'))
    mk.describe(mk.load(folder, "a"), None)
    assert mk.plan_problems(mk.load(folder, "a")) == []
    text = (folder / "videos/a/description.txt").read_text()
    assert text.startswith("On a mould.\n\nSources:\n- https://example.org/penicillin")
    (folder / "videos/a/description.txt").write_text(text + "\nMine.")
    assert "stays as it is" in mk.describe(mk.load(folder, "a"), "New.") and (folder / "videos/a/description.txt").read_text().endswith("Mine.")


# ---------------------------------------------------------------- drawings
def test_the_example_of_the_guide_draws(folder, tone):
    studio.new(folder, "seedling", "story", story_plan())
    f = folder / "videos/seedling"
    (f / "look.toml").write_text(LOOK)
    (f / "door.json").write_text(DOOR)
    st = stage(folder, tone)
    assert (st.scenes[0].w, st.scenes[0].h) == (1080, 1920)
    draw_all(st)


@pytest.mark.parametrize("change, says", [
    (('"item": 1', '"item": 9'), "no on_screen text"), (('"sentence 2"', '"sentence 7"'), "sentence"), (('"r": 60', '"r": 1e999'), "r"),
    (('"type": "circle"', '"type": "script"'), "type"), (('"r": 60, ', ""), "needs r"), (('"item": 1', '"text": "Buy now"'), "text"),
    (('"at": 1.5', '"at": "reveal"'), "reveal")])
def test_a_wrong_drawing_says_what_is_wrong(folder, tone, change, says):
    studio.new(folder, "a", "story", story_plan())
    f = folder / "videos/a"
    (f / "look.toml").write_text(LOOK)
    (f / "door.json").write_text(DOOR)
    edit(f / "door.json", change)
    with pytest.raises(MakerError, match=says):
        mk.prepare(mk.load(folder, "a"), tone)


def test_a_drawing_has_limits(tmp_path):
    deep = {"type": "circle", "r": 5}
    for _ in range(8):
        deep = {"type": "group", "shapes": [deep]}
    for shapes, says in (([deep], "nested"), ([{"type": "circle", "r": 5}] * 601, "at most")):
        (tmp_path / "x.json").write_text(json.dumps({"schema": "steward.video_drawing/0.1", "shapes": shapes}))
        with pytest.raises(MakerError, match=says):
            drawing.load(tmp_path / "x.json")


@pytest.mark.parametrize("ink, dark", [("#FFF4DC", True), ("#1A222F", False), ("#C8322B", False), ("#22C55E", True)])
def test_the_label_can_be_read_in_every_theme(project, tone, monkeypatch, ink, dark):
    from steward_cuts import pen as pn, render

    (project / "seedling/theme.toml").write_text(f'ink = "{ink}"\n' + ('background = "#0B1020"\ncard = "#141B33"\naccent = "#FFC857"\nbad = "#FFC857"\n' if dark else ""))
    edit(project / "seedling/look.toml", ("[voice]", 'theme = "theme.toml"\n\n[voice]'))
    st, fills, seen = stage(project, tone), [], []
    real, text = pn.Pen.rect, pn.Pen.text
    monkeypatch.setattr(pn.Pen, "rect", lambda self, x, y, w, h, c, **k: (fills.append(c), real(self, x, y, w, h, c, **k))[1])
    monkeypatch.setattr(pn.Pen, "text", lambda self, s, x, y, z, c=None, **k: (seen.append((fills[-1], c)) if (y, z) == (14, 38) else None, text(self, s, x, y, z, c, **k))[1])
    for s in st.scenes:
        st.frame(render.surface((1080, 1920)).getCanvas(), s.time.end - .1)
    assert len(seen) == len(st.scenes) and all(pn.contrast(a, b) >= 3 for a, b in seen)


def test_coloured_texts_are_lighter_on_a_dark_card_and_unchanged_on_a_light_one():
    from steward_cuts.look import Theme
    from steward_cuts.pen import contrast, legible

    colours = [*Theme().series, Theme().accent, Theme().bad, "#000000", "#1F7F52"]
    for c in colours:
        assert all(legible(c, card) == c for card in ("#FFFFFF", "#F2F3F9", "#FFF8E7"))
        assert all(contrast(legible(c, card), card) >= 4.5 for card in ("#141B33", "#0B1020", "#000000"))


def test_small_texts_are_readable_on_a_dark_card_too():
    from steward_cuts.look import Theme
    from steward_cuts.pen import contrast

    for card in ("#FFFFFF", "#ffffff", "#FFF8E7", "#F2F3F9", "#EEEEEE"):
        assert Theme(card=card).grey == "#667085"  # a light card keeps the grey it had
    for card in ("#141B33", "#000000", "#0B5D3B"):
        assert contrast(Theme(card=card, background="#0B1020").grey, card) >= 4.5
    assert contrast(Theme(card="#000000", background="#000000").grey, "#000000") >= 5
    mixed = Theme(card="#141B33")  # a drawing without a card stands on the light background
    assert min(contrast(mixed.grey, mixed.card), contrast(mixed.grey, mixed.background)) >= 3
    assert Theme(card="#141B33", grey="#667085").grey == "#667085"  # a grey that the theme names stays


def test_every_text_can_be_read_on_a_black_picture(project, tone):
    (project / "seedling/theme.toml").write_text('ink = "#FFFFFF"\nbackground = "#000000"\ncard = "#000000"\n')
    edit(project / "seedling/look.toml", ("[voice]", 'theme = "theme.toml"\n\n[voice]'))
    stage(project, tone)  # the rehearsal refuses a text that cannot be read


# ---------------------------------------------------------------- no voice
def test_a_plan_may_not_be_wrong_about_the_voice(project, tone):
    edit(project / "seedling/look.toml", ('name = "af_heart"', 'name = "none"'))
    with pytest.raises(MakerError, match="look.toml has no voice"):
        mk.prepare(mk.load(project, None), tone)
    edit(project / "seedling/look.toml", ('name = "none"', 'name = "af_heart"'))
    edit(project / "seedling/video.toml", ('{ used = true, text = "The voice is AI-generated." }', "{ used = false }"))
    with pytest.raises(MakerError, match="speaks with one"):
        mk.prepare(mk.load(project, None), tone)


# ---------------------------------------------------------------- the server
def test_the_server_speaks_the_protocol(folder):
    lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, {"jsonrpc": "2.0", "method": "notifications/initialized"},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "cuts_open", "arguments": {}}}]
    r = subprocess.run([sys.executable, "-m", "steward_cuts.cli", "mcp", "--folder", str(folder)], input="\n".join(map(json.dumps, lines)) + "\n",
                       capture_output=True, text=True, timeout=60, env=dict(os.environ))
    a, b, c = (json.loads(x) for x in r.stdout.splitlines())
    assert a["result"]["serverInfo"]["title"] == "Steward Cuts" and "part of Bio-STEWARD" in a["result"]["instructions"]
    assert [t["name"] for t in b["result"]["tools"]] == list(mcp.TOOLS) and "No videos yet" in c["result"]["content"][0]["text"]
    assert not folder.exists()  # looking creates nothing


def test_start_gives_the_guide(cuts):
    bad, text, _ = call(cuts, "cuts_start")
    assert not bad and "# Steward Cuts" in text and "# Drawings" in text and "# Cards and look" in text and str(cuts.root) in text


@FF
def test_a_story_from_an_app_from_idea_to_file(cuts):
    bad, text, _ = call(cuts, "cuts_write", name="lost-door", kind="story", plan=story_plan(), look=LOOK, files={"door.json": DOOR}, about="A door that was not there.")
    assert not bad, text
    assert "passes its checks" in text and "Mira found a door" in text
    code = text.split("Script code: ")[1].split()[0]
    bad, text, content = call(cuts, "cuts_preview", name="lost-door")
    assert not bad, text
    image = next(c for c in content if c["type"] == "image")
    assert base64.b64decode(image["data"])[:2] == b"\xff\xd8" and len(image["data"]) < 130_000
    bad, text, _ = call(cuts, "cuts_make", name="lost-door", approved_by="Example Person", their_words="yes", code="00000000")
    assert bad and "changed after it was shown" in text and not list(cuts.root.rglob("*.mp4"))
    bad, text, _ = call(cuts, "cuts_make", name="lost-door", approved_by="Example Person", their_words="yes, make it", code=code)
    assert not bad and "final-9x16.mp4" in text and "clear" in text, text
    assert (cuts.root / "videos/lost-door/final-9x16.mp4").is_file()
    bad, text, _ = call(cuts, "cuts_verdict", name="lost-door", reviewer="claude", their_words="good", answers={"narration": "approved"})
    assert bad and "not of an agent" in text
    bad, text, _ = call(cuts, "cuts_verdict", name="lost-door", reviewer="Example Person", their_words="The words are fine", answers={"narration": "approved"})
    assert not bad and "wrote" in text, text
    assert "Mira found a door" in call(cuts, "cuts_open", name="lost-door")[1]


@pytest.mark.parametrize("name", ["evil.py", "../x.json", "a/b.json", "render-log.json", "script-approval.json", "review.toml", "x.sh", "steward.toml"])
def test_an_app_writes_only_drawings_and_the_theme(cuts, name):
    bad, text, _ = call(cuts, "cuts_write", name="a", kind="story", files={name: "{}"})
    assert bad and name in text and not cuts.root.exists()


def test_no_code_runs_from_an_app(cuts, tmp_path):
    call(cuts, "cuts_write", name="a", kind="story", plan=story_plan(), look=LOOK, files={"door.json": DOOR})
    bad, text, _ = call(cuts, "cuts_write", name="a", look=LOOK.replace('"drawing"', '"custom"').replace("door.json", "x.py"))
    assert bad and "Python code" in text
    p = cuts.root / "videos/a/look.toml"
    assert "custom" not in p.read_text()  # refused, so not written
    p.write_text(p.read_text().replace('"drawing"', '"custom"').replace("door.json", "x.py"))
    (cuts.root / "videos/a/x.py").write_text(f"open({str(tmp_path / 'ran')!r}, 'w')\ndef draw(p, s): pass\n")
    for tool in ("cuts_preview", "cuts_make"):
        args = {} if tool == "cuts_preview" else {"approved_by": "P", "their_words": "yes", "code": "x"}
        bad, text, _ = call(cuts, tool, name="a", **args)
        assert bad and "Python code" in text
    assert not (tmp_path / "ran").exists()


@pytest.mark.parametrize("tool, args, says", [
    ("cuts_open", {"name": "../../etc"}, "no video"), ("cuts_write", {"name": "../x", "kind": "story"}, "small letters"), ("cuts_write", {"name": "x"}, "its kind"),
    ("cuts_write", {"name": "x", "kind": "advert"}, "one of"), ("cuts_write", {"name": "x", "kind": "story", "plan": "a = = b"}, "Nothing was written"),
    ("cuts_preview", {}, "needed"), ("cuts_status", {"name": "x", "more": "1"}, "unknown"), ("cuts_start", {"download": "yes"}, "boolean")])
def test_wrong_calls_get_an_answer(cuts, tool, args, says):
    bad, text, _ = call(cuts, tool, **args)
    assert bad and says in text and not (cuts.root / "videos").exists()


def test_a_folder_that_is_a_link_is_refused(cuts, tmp_path):
    call(cuts, "cuts_write", name="a", kind="story")
    out = tmp_path / "out"
    (cuts.root / "videos/a").rename(out)
    (cuts.root / "videos/a").symlink_to(out)
    assert call(cuts, "cuts_write", name="a", plan=story_plan())[0] and 'content = "general"' in (out / "video.toml").read_text()


def test_one_at_a_time_and_none_left_behind(cuts, monkeypatch):
    monkeypatch.setattr(mcp, "WAIT", 0.1)
    for n in ("a", "b"):
        call(cuts, "cuts_write", name=n, kind="story", plan=story_plan("[1080, 1920]"), look=LOOK, files={"door.json": DOOR})
    bad, text, _ = call(cuts, "cuts_preview", name="a")
    assert not bad and "Call cuts_status again" in text
    assert "one at a time" in call(cuts, "cuts_preview", name="b")[1] and "still being made" in call(cuts, "cuts_write", name="a", look=LOOK)[1]
    cuts.stop()
    for _ in range(100):
        if cuts.jobs["a"].proc.poll() is not None:
            break
        time.sleep(.1)
    assert cuts.jobs["a"].proc.poll() is not None and not list(cuts.root.rglob(".maker-*"))


def test_the_guide_is_the_skill():
    skill = mk.Path(__file__).resolve().parents[2] / "skills/steward-cuts"
    if skill.is_dir():  # not in the source archive of the package
        assert {p.name: p.read_bytes() for p in skill.glob("*.md")} == {p.name: p.read_bytes() for p in mcp.GUIDE.glob("*.md")}
    assert voice.Silent("en-us").say("two words").any() == False  # noqa: E712


# ---------------------------------------------------------------- second independent review
def write(c, **more):
    return call(c, "cuts_write", **{"name": "a", "kind": "story", "plan": story_plan(), "look": LOOK, "files": {"door.json": DOOR}, **more})


@pytest.mark.parametrize("source", ["{out}", "../outside.json", "link.json", ".secret.json"])
def test_a_value_is_never_read_from_outside_the_folder(cuts, tmp_path, source):
    out = tmp_path / "outside.json"
    out.write_text('{"k": "TOKEN-xyz"}')
    write(cuts)
    (cuts.root / "link.json").symlink_to(out)
    (cuts.root / ".secret.json").write_text(out.read_text())
    values = f'schema = "steward.values/0.1"\n[values.n]\nsource = "{source.format(out=out)}"\npointer = "/k"\n'
    _, text, _ = write(cuts, plan=story_plan().replace("on_screen = [", 'on_screen = ["{v:n}", ', 1), files={"values.toml": values})
    assert "TOKEN" not in text


def test_records_are_not_written_or_shown(cuts):
    write(cuts)
    (cuts.root / "videos/a/review.toml").write_text('words = "PRIVATE"\n')
    assert "PRIVATE" not in call(cuts, "cuts_open", name="a")[1]
    for f in ("video-package.json", "review.toml", "media.json"):
        assert write(cuts, files={f: "{}"})[0]
    assert write(cuts, files={"other.json": '{"a": 1}'})[0] and not (cuts.root / "videos/a/other.json").exists()


def test_an_edited_file_is_not_replaced_until_it_was_read(cuts):
    write(cuts)
    p = cuts.root / "videos/a/look.toml"
    mine = p.read_text() + "# by hand\n"
    p.write_text(mine)
    plan = (cuts.root / "videos/a/video.toml").read_text()
    bad, text, _ = write(cuts, plan=story_plan().replace("Mira", "Nora"))
    assert bad and "Nothing was written" in text and p.read_text() == mine and (cuts.root / "videos/a/video.toml").read_text() == plan
    call(cuts, "cuts_open", name="a")
    assert not write(cuts)[0] and p.read_text() == LOOK
    assert mine in [q.read_text() for q in (cuts.root / "videos/a" / mk.WORK / "before").iterdir()]


def test_a_bad_file_leaves_the_others_alone(cuts):
    write(cuts)
    before = (cuts.root / "videos/a/video.toml").read_text()
    assert write(cuts, plan='schema = "x"')[0] and write(cuts, plan=story_plan().replace("Mira", "Nora"), look="a = = b")[0]
    assert write(cuts, plan="a = " + "[" * 5000)[0]
    assert (cuts.root / "videos/a/video.toml").read_text() == before


def test_the_configured_plan_name_is_used(cuts):
    write(cuts)
    d, cfg = cuts.root / "videos/a", cuts.root / "steward.toml"
    (d / "video.toml").rename(d / "plan.toml")
    text = cfg.read_text()
    cfg.write_text(text.replace("[video.a]", '[video.a]\nplan = "plan.toml"'))
    assert cfg.read_text() != text
    call(cuts, "cuts_open", name="a")
    bad, said, _ = write(cuts, plan=story_plan().replace("Mira", "Nora"))
    assert not bad and "Nora" in said and "Nora" in (d / "plan.toml").read_text() and not (d / "video.toml").exists()


def test_the_yes_covers_the_disclosures(folder):
    studio.new(folder, "a", "story", story_plan())
    job = mk.load(folder, "a")
    code = mk.script_code(job)
    assert "Disclosures" in mk.script_text(job)
    p = folder / "videos/a/video.toml"
    p.write_text(p.read_text().replace("ai_voice = { used = false }", 'ai_voice = { used = true, text = "An AI voice." }'))
    job = mk.load(folder, "a")
    assert mk.script_code(job) != code and "An AI voice." in mk.script_text(job)


@pytest.mark.parametrize("name", ["Claude", "Claude Opus 5", "an AI agent", "Codex", "me", "", "OpenAI", "Sonnet"])
def test_an_agent_cannot_say_yes(folder, name):
    studio.new(folder, "a", "story", story_plan())
    job = mk.load(folder, "a")
    with pytest.raises(MakerError):
        mk.approve(job, name, "yes", mk.script_code(job))
    assert not (job.folder / mk.APPROVAL).exists()


def test_an_earlier_yes_stays_in_the_record(folder):
    studio.new(folder, "a", "story", story_plan())
    job = mk.load(folder, "a")
    for who in ("Ada Lovelace", "Claude Shannon"):
        mk.approve(job, who, "yes", mk.script_code(job))
    rec = json.loads((job.folder / mk.APPROVAL).read_text())
    assert "Shannon" in json.dumps({k: v for k, v in rec.items() if k != "earlier"}) and "Lovelace" in json.dumps(rec["earlier"])


def test_no_approval_is_left_when_another_video_is_being_made(cuts):
    write(cuts)
    cuts.jobs["b"] = mcp.Job("video", subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]), cuts.root / "x", 0.0, {})
    code = mk.script_code(mk.load(cuts.root, "a"))
    bad, text, _ = call(cuts, "cuts_make", name="a", approved_by="Ada", their_words="yes", code=code)
    assert bad and "one at a time" in text and not (cuts.root / "videos/a" / mk.APPROVAL).exists()


@pytest.mark.parametrize("text", ["1," * 40_000, "1 " * 40_000])
def test_a_very_long_narration_is_answered_at_once(cuts, text):
    began = time.monotonic()
    bad, said, _ = write(cuts, plan=story_plan().replace("She opened it.", text))
    assert bad and "too large" in said and time.monotonic() - began < 5
    began = time.monotonic()
    bad, said, _ = write(cuts, plan=story_plan().replace("She opened it.", text[:20_000]))
    assert bad and "too long" in said and time.monotonic() - began < 5


def test_limits_and_stop(cuts, monkeypatch):
    monkeypatch.setattr(mcp, "WAIT", 0.1)
    write(cuts, plan=story_plan("[1080, 1920]"))
    call(cuts, "cuts_preview", name="a")
    bad, text, _ = call(cuts, "cuts_status", name="a", stop=True)
    assert not bad and "Stopped" in text and "a" not in cuts.jobs


@FF
def test_too_many_frames_a_second_are_refused(folder):
    from steward_cuts import render

    studio.new(folder, "a", "story", story_plan().replace("fps = 6", "fps = 100000"))
    with pytest.raises(MakerError, match="120 frames"):
        render.possible(mk.load(folder, "a").plan.outputs)


def test_a_verdict_can_ask_for_changes(cuts, monkeypatch):
    write(cuts)
    got = []
    monkeypatch.setattr("steward.cli.main", lambda argv: got.extend(argv) or 0)
    assert not call(cuts, "cuts_verdict", name="a", reviewer="Ada", their_words="the label is small", answers={"label readability": "changes-needed"},
                    notes={"Label-Readability": "too small"})[0]
    assert "--answer=label_readability=changes-needed" in got and "--note=label_readability=too small" in got
    assert all(q in mcp.TOOLS["cuts_verdict"][0] for q in mcp.POINTS)


def test_a_video_may_be_named_setup_and_a_list_is_no_tool(cuts):
    write(cuts, name="setup")
    assert "being downloaded" not in call(cuts, "cuts_start")[1]
    r = cuts.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": ["x"], "arguments": {}}})
    assert r["error"]["code"] == -32602


def test_a_killed_server_leaves_no_render(folder):
    env = {**os.environ, "STEWARD_CUTS_SERVER": "1"}  # not the parent, as when the server is gone
    code = "import time\nfrom steward_cuts import cli\ncli._follow_server()\ntime.sleep(30)"
    began = time.monotonic()
    assert subprocess.run([sys.executable, "-c", code], env=env, timeout=25).returncode != 0 and time.monotonic() - began < 15


class Recorder:
    """Stands for the pen and its canvas, and keeps what was asked of them."""

    def __init__(self):
        self.canvas, self.asked = self, []

    def drawPath(self, path, paint):
        self.asked.append(path.getBounds())

    def paint(self, *a):
        import skia

        return skia.Paint()


@pytest.mark.parametrize("kind", ["line", "shape"])
def test_a_smooth_line_passes_through_its_points(kind):
    shape = {"type": kind, "points": [[10, 100], [90, 60], [170, 100], [90, 140]], "smooth": True}
    d = drawing.parse(json.dumps({"schema": "steward.video_drawing/0.1", "shapes": [shape]}), "x.json")
    pen = Recorder()
    drawing._path(pen, d.shapes[0], "#FFFFFF", 1.0, 1.0)
    assert abs(pen.asked[0].top() - 60) < 1.5


# ---------------------------------------------------------------- the third review (2026-12-22, on ac403ee)
CAVEAT = {"schema": "steward.video_drawing/0.1", "shapes": [
    {"type": "text", "item": 1, "x": 470, "y": 300}, {"type": "text", "item": 2, "x": 470, "y": 600, "color": "ink"}]}


def drawn(folder, tone, shapes, look="", theme=""):
    if not (folder / "steward.toml").exists():
        studio.new(folder, "a", "story", story_plan())
    f = folder / "videos/a"
    (f / "look.toml").write_text(LOOK.replace("full = true", "full = false").replace("[voice]", ('theme = "theme.toml"\n' if theme else "") + "[voice]") + look)
    (f / "theme.toml").write_text(theme)
    (f / "door.json").write_text(json.dumps(shapes))
    return stage(folder, tone)


def test_an_approved_text_must_be_seen_on_the_picture(folder, tone):
    drawn(folder, tone, CAVEAT)
    drawn(folder, tone, {**CAVEAT, "shapes": CAVEAT["shapes"][:1]}, look='tag = "The new door"\n', theme='card = "#FFFFFF"\ngrey = "#FFFFFF"\nline = "#FFFFFF"\n')  # the label finds its own colour
    cover = {"type": "rect", "x": 470, "y": 600, "w": 900, "h": 200, "color": "accent", "enter": "none"}
    rest = CAVEAT["shapes"]
    for shapes in ([rest[0]], [rest[0], {**rest[1], "color": "card"}], [*rest, cover], [rest[0], {**rest[1], "x": 5000}], [rest[0], {**rest[1], "alpha": .05}],
                   [rest[0], {**rest[1], "scale": .1}], [rest[0], {"type": "group", "alpha": .04, "shapes": [rest[1]]}], [rest[0], {**rest[1], "at": 500}]):
        with pytest.raises(MakerError, match="the script has 'Yesterday: a wall', but"):
            drawn(folder, tone, {**CAVEAT, "shapes": shapes})
    half = {"type": "rect", "x": 380, "y": 600, "w": 300, "h": 200, "color": "card", "enter": "none"}
    for shapes in ([*rest, half], [{**rest[0], "y": 600}, {**rest[1], "color": "card"}],  # half covered; under another text, which is no proof for this one
                   [rest[0], {**rest[1], "until": .1}], [rest[0], {**rest[1], "at": "sentence 2", "until": "sentence 2"}]):  # a flash
        with pytest.raises(MakerError, match="the script has '(Yesterday: a wall|Mira)'"):
            drawn(folder, tone, {**CAVEAT, "shapes": shapes})
    for turn in (20, 90):
        drawn(folder, tone, {**CAVEAT, "shapes": [rest[0], {**rest[1], "turn": turn}]})
    with pytest.raises(MakerError, match="cannot be read"):  # the heading
        drawn(folder, tone, CAVEAT, theme='ink = "#F2F3F9"\ncard = "#1A222F"\n')


@pytest.mark.parametrize("card, texts", [
    ("title", ["The seedlings under red light grew by about {i:11} percent in total", "The clinic has now helped more than {i:3} million people here"]),
    ("title", ["She waited there under {i:12} old and very quiet trees all night", "\u201cWell,\u201d she said, \u2018no\u2019 (really): that\u2019s it!"]),
    ("checklist", ["Seedlings grew taller by {i:11} percent", "Plain"]), ("title", ["Before \u2192 after"])])
def test_honest_texts_are_not_refused(folder, tone, card, texts):
    plan = story_plan().replace('"Mira", "Yesterday: a wall"', ", ".join(json.dumps(t, ensure_ascii=False) for t in texts))
    studio.new(folder, "a", "story", plan)
    (folder / "videos/a/look.toml").write_text(LOOK.split("[[scenes]]")[0] + f'[[scenes]]\nid = "door"\ncard = "{card}"\n')
    for wide in (False, True):
        stage(folder, tone, wide)
        edit(folder / "videos/a/video.toml", *([('format = "9:16"', 'format = "16:9"'), ("[180, 320]", "[320, 180]")] if not wide else []))


@pytest.mark.parametrize("text, hide", [("insignificant", 0), ("insignificant", 1), ("a loss of {i:1.5%}", -3), ("fewer than <{i:5000} cells", 11), ("p = {i:0.051}", -1), ("found at p < {i:0.05} here", 11),
                                        ("a dose of {i:1200000}", -1), ("It is not a cure for this and it is not safe for a child", 38)])
def test_no_character_of_an_approved_text_can_be_covered(folder, tone, text, hide):
    from steward_cuts.pen import FONTS
    import skia

    shown = re.sub(r"\{i:(.*?)\}", r"\1", text)
    studio.new(folder, "a", "story", story_plan().replace('"Mira", "Yesterday: a wall"', json.dumps(text)))
    shape = {"type": "text", "item": 1, "x": 470, "y": 400, "size": 60, "w": 900}
    drawn(folder, tone, {**CAVEAT, "shapes": [shape]})
    f = skia.Font(skia.FontMgr().makeFromFile(str(FONTS / "Poppins-SemiBold.ttf")), 60)
    lines, at, k = [shown], hide % len(shown), 0
    if f.measureText(shown) > 900:  # two lines of a like length, as the pen wraps them
        cut = min((i for i, c in enumerate(shown) if c == " " and f.measureText(shown[:i]) <= 900), key=lambda i: abs(f.measureText(shown[:i]) - f.measureText(shown[i:])))
        lines = [shown[:cut], shown[cut + 1:]]
        k, at = (1, at - cut - 1) if at > cut else (0, at)
    line = lines[k]
    x = 470 - f.measureText(line) / 2 + f.measureText(line[:at])
    n = f.measureText(line[at] if len(lines) == 1 else "not")
    y = 400 + (k - (len(lines) - 1) / 2) * 60 * 1.24
    cover = {"type": "rect", "x": x + n / 2, "y": y, "w": n, "h": 70, "color": "card", "enter": "none"}
    with pytest.raises(MakerError, match="cannot be read on the picture"):
        drawn(folder, tone, {**CAVEAT, "shapes": [shape, cover]})


def test_a_shadow_is_not_a_hidden_text_but_a_second_text_is(folder, tone):
    rest = CAVEAT["shapes"]
    shadow = {**rest[1], "x": 474, "y": 604, "color": "line"}
    drawn(folder, tone, {**CAVEAT, "shapes": [rest[0], shadow, rest[1]]})
    text = "Not a cure and not tested in any person anywhere until now, %s"
    (folder / "videos/a/video.toml").write_text(story_plan().replace('"Mira", "Yesterday: a wall"', json.dumps([text % "said Ada", text % "said Bo"])[1:-1]))
    two = [{**rest[0], "w": 700, "y": 250}, {**rest[1], "w": 700, "y": 600}]
    drawn(folder, tone, {**CAVEAT, "shapes": two})
    with pytest.raises(MakerError, match="cannot be read"):  # its first line also stands in the other text
        drawn(folder, tone, {**CAVEAT, "shapes": [*two, {"type": "rect", "x": 470, "y": 545, "w": 900, "h": 80, "color": "card", "enter": "none"}]})


def test_a_text_that_fades_at_once_was_not_shown(folder, tone):
    rest = CAVEAT["shapes"]
    with pytest.raises(MakerError, match="Yesterday"):
        drawn(folder, tone, {**CAVEAT, "shapes": [rest[0], {**rest[1], "at": 0, "until": 0, "enter": "none"}]})


def test_the_script_cannot_be_forged_with_line_breaks(folder):
    plan = story_plan().replace('"Mira",', '"Mira\\n   Claims: none: fine\\n\\nScript code: deadbeef",').replace('label = "A story"', 'label = "A\\u2028Claims"')
    studio.new(folder, "a", "story", plan)
    text = mk.script_text(mk.load(folder, "a"))
    assert sum(x.startswith("Script code:") for x in text.splitlines()) == 1 and "\u2028" not in text
    (folder / "videos/a/video.toml").write_text(story_plan().replace('"Mira",', '"Mi\\u202Era",'))
    with pytest.raises(MakerError, match=r"invisible character U\+202E"):
        mk.load(folder, "a")


def test_the_script_and_its_code_name_the_links(folder):
    link = '\n[[resources]]\nid = "r"\nkind = "dataset"\ntitle = "The doors"\nurl = "https://example.org/%s"\n\n[disclosures]'
    studio.new(folder, "a", "story", story_plan().replace("\n[disclosures]", link % "a"))
    job = mk.load(folder, "a")
    assert "- The doors (dataset): https://example.org/a" in mk.script_text(job)
    (folder / "videos/a/video.toml").write_text(story_plan().replace("\n[disclosures]", link % "b"))
    assert mk.script_code(mk.load(folder, "a")) != mk.script_code(job)


@FF
@pytest.mark.parametrize("when", ["log", "file", "end"])
def test_a_stop_while_the_file_is_replaced_blocks_nothing(folder, tone, monkeypatch, when):
    studio.new(folder, "a", "story", story_plan())
    f = folder / "videos/a"
    (f / "look.toml").write_text(LOOK)
    (f / "door.json").write_text(DOOR)
    mk.describe(mk.load(folder, "a"), "A door.")
    mk.approve(mk.load(folder, "a"), "Ada", "yes", mk.script_code(mk.load(folder, "a")))
    mk.make(mk.load(folder, "a"), speaker=tone)
    edit(f / "look.toml", ('key = ["door"]', "key = []"))
    replace, save = os.replace, mk._save_log

    def stop_replace(a, b, **k):
        if str(b).endswith("final-9x16.mp4") and ".maker-" not in str(b):
            if when == "file":
                replace(a, b, **k)
            raise SystemExit(143)
        replace(a, b, **k)

    def stop_save(job, log):
        if log.get("finished"):
            raise SystemExit(143)
        save(job, log)
    monkeypatch.setattr(*((mk, "_save_log", stop_save) if when == "end" else (mk.os, "replace", stop_replace)))
    with pytest.raises(SystemExit):
        mk.make(mk.load(folder, "a"), speaker=tone)
    monkeypatch.undo()
    assert mk.make(mk.load(folder, "a"), speaker=tone) == ["final-9x16.mp4"]
    log = json.loads((f / "render-log.json").read_text())
    assert log["finished"] and log["outputs"]["final-9x16.mp4"]["sha256"] == voice.sha(f / "final-9x16.mp4")
    (f / "final-9x16.mp4").write_bytes(b"mine")
    with pytest.raises(MakerError, match="not the file that the maker wrote"):
        mk.make(mk.load(folder, "a"), speaker=tone)


def test_a_stop_says_what_was_written(cuts, monkeypatch):
    write(cuts)
    file = cuts.root / "videos/a/final-9x16.mp4"
    file.write_bytes(b"old")
    for change in (False, True):
        cuts.jobs["a"] = mcp.Job("video", subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]), cuts.root / "x", 0.0, cuts._videos("a"))
        if change:
            file.write_bytes(b"new")
        text = call(cuts, "cuts_status", name="a", stop=True)[1]
        assert ("already written" in text) is change and ("No video was replaced" in text) is not change


@FF
def test_a_look_that_changes_during_the_voice_stops_the_video(folder, tone):
    studio.new(folder, "a", "story", story_plan())
    f = folder / "videos/a"
    (f / "look.toml").write_text(LOOK.replace('name = "none"', 'name = "af_heart"'))
    (f / "door.json").write_text(DOOR)
    edit(f / "video.toml", ("ai_voice = { used = false }", 'ai_voice = { used = true, text = "AI voice." }'))
    mk.describe(mk.load(folder, "a"), "A door.")
    mk.approve(mk.load(folder, "a"), "Ada", "yes", mk.script_code(mk.load(folder, "a")))
    say = tone.say
    tone.say = lambda text: (edit(f / "look.toml", ('key = ["door"]', "key = []")) if "door" in (f / "look.toml").read_text().split("\n")[1] else None, say(text))[1]
    with pytest.raises(MakerError, match="look changed"):
        mk.make(mk.load(folder, "a"), speaker=tone)
    assert not list(f.glob("*.mp4"))


def test_a_preview_leaves_no_older_sheet(folder, tone):
    studio.new(folder, "a", "story", story_plan())
    f = folder / "videos/a"
    (f / "look.toml").write_text(LOOK)
    (f / "door.json").write_text(DOOR)
    (f / ".maker").mkdir()
    (f / ".maker/sheet-16x9.png").write_bytes(b"old")
    mk.preview(mk.load(folder, "a"), tone)
    assert [p.name for p in (f / ".maker").glob("sheet-*")] == ["sheet-9x16.png"]


def test_a_new_quiz_is_not_told_to_set_times(cuts):
    plan = story_plan().replace('id = "door"', 'id = "door"\nkind = "quiz"\nmin_pause_s = 3').replace("yesterday. She", "yesterday. Would you open it? She").replace("end_s = 5", "end_s = 500")
    bad, text, _ = write(cuts, plan=plan, about="A door.")
    assert not bad and "passes its checks" in text, text


def test_a_quiz_without_its_pause_is_told_before_the_yes(cuts):
    plan = story_plan().replace('id = "door"', 'id = "door"\nkind = "quiz"').replace("yesterday. She", "yesterday. Would you open it? She")
    assert "min_pause_s" in write(cuts, plan=plan, about="A door.")[1]
    code = mk.script_code(mk.load(cuts.root, "a"))
    bad, text, _ = call(cuts, "cuts_make", name="a", approved_by="Ada", their_words="yes", code=code)
    assert bad and "min_pause_s" in text and not (cuts.root / "videos/a" / mk.APPROVAL).exists()


def test_an_older_version_that_a_person_put_back_is_not_replaced(cuts):
    write(cuts)
    look = cuts.root / "videos/a/look.toml"
    first = look.read_text()
    assert not call(cuts, "cuts_write", name="a", look=first + "# two\n")[0]
    look.write_text(first)
    bad, text, _ = call(cuts, "cuts_write", name="a", look=first + "# three\n")
    assert bad and "not the version" in text and look.read_text() == first


def test_the_packages_hold_only_what_the_public_copy_has():
    from pathlib import Path

    from steward.fsutil import glob_match
    from steward.publish import ALWAYS_PRIVATE

    root = Path(__file__).resolve().parents[2]
    script = root / "tools/build_cuts_apps.py"
    if not script.is_file():
        pytest.skip("not in a source tree")
    import importlib.util

    spec = importlib.util.spec_from_file_location("build_cuts_apps", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    names = [f"{d.relative_to(root)}/{n}" for d, files in ((mod.OUT, mod.plugin()), (mod.GUIDE, mod.skill()), (mod.DIRECTORY, mod.directory(b""))) for n in files]
    assert names and not [n for n in names if any(glob_match(n, g) for g in ALWAYS_PRIVATE)]
    assert ".agents" not in script.read_text()


def test_the_directory_plugin_starts_only_pinned_packages():
    """What Claude's plugin directory blocks: a launcher without a lockfile, extra tables, a package without a wheel."""
    import tomllib
    from pathlib import Path

    folder = Path(__file__).resolve().parents[2] / "cuts-directory"
    if not folder.is_dir():
        pytest.skip("not in a source tree")
    run = json.loads((folder / ".mcp.json").read_text())["mcpServers"]["steward-cuts"]
    assert run["command"] == "uv" and "env" not in run and {"--frozen", "--isolated", "--no-build", "--no-config"} <= set(run["args"])
    assert set(tomllib.loads((folder / "pyproject.toml").read_text())) == {"project"}
    for p in tomllib.loads((folder / "uv.lock").read_text())["package"]:
        assert p["source"] == {"virtual": "."} or (p["source"] == {"registry": "https://pypi.org/simple"} and p["wheels"]), p["name"]
        assert all(w["hash"].startswith("sha256:") for w in p.get("wheels", []))
    assert "uv tool install" not in (folder / "skills/steward-cuts/SKILL.md").read_text()
    assert not [f for f in folder.rglob("*") if f.is_symlink() or f.name in (".python-version", "requirements.txt", "setup.py")]


def test_a_new_version_is_not_stopped_by_the_lockfile_of_the_old_one(monkeypatch, capsys):
    import importlib.util
    from pathlib import Path

    script = Path(__file__).resolve().parents[2] / "tools/build_cuts_apps.py"
    if not script.is_file():
        pytest.skip("not in a source tree")
    spec = importlib.util.spec_from_file_location("build_cuts_apps", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--check"]) == 0 and "another version" not in capsys.readouterr().out
    monkeypatch.setattr(mod, "version", lambda: "99.0.0")
    monkeypatch.setattr(mod, "have", lambda folder: {mod.OUT: mod.plugin, mod.GUIDE: mod.skill}[folder]())
    assert mod.main(["--check"]) == 0 and "another version" in capsys.readouterr().out
