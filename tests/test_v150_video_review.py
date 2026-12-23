"""1.5.0 slice 7: the review record, R-98 and `video status` (RELEASE_v1.5.0_SPEC sections 3 and 6). Synthetic only."""

import json
import re
import tomllib

import pytest

from conftest import append
from steward.fsutil import sha256_bytes

PLAN = '''schema = "steward.video/0.1"
purpose = "public-communication"
audience = "public"
stage = "development"
stage_source = "confirmed"
duration_s = 10
duration_tolerance_s = 1

[[scenes]]
id = "s1"
start_s = 0
end_s = 9
representation = "data"
narration = "The score is {v:auroc}."
claims = ["c1"]

[[claims]]
id = "c1"
text = "The score holds"
status = "preliminary"
sources = ["value:auroc"]

[disclosures]
altered_content_answer = "no"
ai_voice = { used = true, text = "AI voice." }
ai_visuals = { used = false }
own_interest = { used = false }

[[outputs]]
file = "a.mp4"
format = "16:9"
size = [1920, 1080]
fps = 30
captions = "a.srt"
'''
QUESTIONS = ("scientific_accuracy", "claim_coverage", "narration", "visual_accuracy", "label_readability", "captions", "asset_rights")


@pytest.fixture
def video(cli, example):
    append(example, "steward.toml", '\n[video.demo]\ndir = "videos/demo"\n')
    d = example / "videos/demo"
    d.mkdir(parents=True)
    (d / "r.json").write_text('{"auroc": 0.91}')
    (d / "values.toml").write_text('schema = "steward.values/0.1"\n[values.auroc]\nsource = "videos/demo/r.json"\npointer = "/auroc"\n')
    (d / "video.toml").write_text(PLAN)
    (d / "a.srt").write_text("1\n00:00:00,000 --> 00:00:04,000\nThe score is 0.91.\n")
    (d / "a.mp4").write_bytes(b"one")
    (d / "description.txt").write_text("What it shows. AI voice.\n")

    class V:
        dir, root = d, example

        def record(self):
            """The media record `video measure` would write, without FFmpeg."""
            from steward import video_media as vm
            from steward.models import load_config
            from steward.rules import Ctx
            from steward.video import VideoPlan

            cfg = load_config(example)
            plan = VideoPlan.model_validate(tomllib.loads((d / "video.toml").read_text()))
            now, _ = vm.inputs(Ctx(root=example, config=cfg), "demo", cfg.video["demo"], plan, plan.outputs[0])
            row = {"sha256": sha256_bytes((d / "a.mp4").read_bytes()), "inputs": now, "tools": {}, "inputs_unaffected": [],
                   "measured": {"width": 1920, "height": 1080, "fps": 30, "duration_s": 10, "audio": True, "loudness_lufs": None}}
            (d / "media.json").write_text(json.dumps({"schema": "steward.video_media/0.1", "video": "demo", "outputs": {"a.mp4": row}}))

        def review(self):
            return cli("video", "review", "demo", "--repo", example)

        def answer(self, answer="approved", only=QUESTIONS, who="R. Viewer", note=""):
            p = d / "review.toml"
            head, sep, last = p.read_text().rpartition("[[reviews]]")
            last = last.replace('reviewer = ""', f'reviewer = "{who}"').replace('date = ""', 'date = "2026-01-02"')
            for q in only:
                last = re.sub(rf'^{q} = {{.*$', f'{q} = {{ answer = "{answer}", note = "{note}" }}', last, flags=re.M)
            p.write_text(head + sep + last)

        def check(self):
            rep = json.loads(cli("check", "--rule", "R-98", "--format", "json", "--repo", example)[1])["verdict"]
            r, = [r for r in rep["results"] if r["rule"] == "R-98"]
            return r["status"], {x.get("code") for x in r["details"]}, json.dumps(r["details"])

        def status(self):
            code, out, err = cli("video", "status", "--format", "json", "--repo", example)
            assert code == 0, err
            v, = json.loads(out)["videos"]
            return v

        def edit(self, old, new, name="video.toml"):
            t = (d / name).read_text()
            assert old in t
            (d / name).write_text(t.replace(old, new))
    v = V()
    v.record()
    return v


# ---------------------------------------------------------------- the record
def test_v150_review_is_never_prefilled(video):
    assert video.check()[0] == "INCOMPLETE"
    assert video.review()[0] == 0
    rec = tomllib.loads((video.dir / "review.toml").read_text())
    entry, = rec["reviews"]
    assert rec["schema"] == "steward.video_review/0.1" and entry["reviewer"] == "" and entry["date"] == ""
    assert set(entry["answers"]) == set(QUESTIONS) and {a["answer"] for a in entry["answers"].values()} == {""}
    assert entry["sha256"] == sha256_bytes(b"one")
    status, codes, _ = video.check()
    assert status == "INCOMPLETE" and "R-98.not_answered" in codes


def test_v150_review_approved_and_asking_again_changes_nothing(video):
    video.review()
    video.answer()
    status, codes, text = video.check()
    assert status == "PASS" and "R. Viewer" in text
    before = (video.dir / "review.toml").read_text()
    code, out, _ = video.review()
    assert code == 0 and "nothing written" in out and (video.dir / "review.toml").read_text() == before


def test_v150_review_answers_that_do_not_approve(video):
    video.review()
    video.answer()
    video.answer("changes-needed", ["narration"], note="Too fast")
    status, codes, text = video.check()
    assert status == "FAIL" and "R-98.changes_needed" in codes and "Too fast" in text
    video.answer("changes-needed", ["narration"])
    assert "R-98.note_missing" in video.check()[1]
    video.answer("not-applicable", ["narration"])
    assert video.check()[0] == "INCOMPLETE"
    video.answer("not-applicable", ["narration"], note="No voice")
    assert video.check()[0] == "PASS"


def test_v150_review_needs_a_reviewer_and_a_valid_record(video):
    video.review()
    video.answer(who="")
    status, codes, _ = video.check()
    assert status == "INCOMPLETE" and "R-98.reviewer_missing" in codes
    video.answer("maybe", ["narration"])
    status, codes, _ = video.check()
    assert status == "FAIL" and "R-98.invalid" in codes
    before = (video.dir / "review.toml").read_text()
    assert video.review()[0] == 1 and (video.dir / "review.toml").read_text() == before


ALL = set(QUESTIONS)
LAPSES = [
    (("one", "two", "a.mp4"), ALL), (("The score is", "Our score is", "video.toml"), ALL), (("0.91", "0.92", "r.json"), ALL),
    (("score", "Score", "a.srt"), {"captions"}), (("What it shows", "What it does", "description.txt"), {"scientific_accuracy", "claim_coverage"}),
    (("The score holds", "The score always holds", "video.toml"), {"scientific_accuracy", "claim_coverage"}),
]


@pytest.mark.parametrize("edit,lapsed", LAPSES)
def test_v150_review_lapses(video, edit, lapsed):
    video.review()
    video.answer()
    video.edit(*edit)
    status, codes, text = video.check()
    assert status == "INCOMPLETE" and "R-98.lapsed" in codes
    assert {q for q in QUESTIONS if f"{q}: " in text} == lapsed
    # a new entry asks again; only what lapsed needs a new answer, and the old entry stays
    assert video.review()[0] == 0
    video.answer(only=sorted(lapsed))
    assert video.check()[0] == "PASS", video.check()
    assert len(tomllib.loads((video.dir / "review.toml").read_text())["reviews"]) == 2


def test_v150_review_an_unrelated_change_keeps_the_approval(video):
    video.review()
    video.answer()
    video.edit('purpose = "public-communication"', 'purpose = "outreach"')
    assert video.check()[0] == "PASS"


def test_v150_review_needs_the_file(video):
    (video.dir / "a.mp4").unlink()
    code, _, err = video.review()
    assert code == 1 and "a.mp4" in err and not (video.dir / "review.toml").exists()


def test_v150_review_without_captions_does_not_ask_for_them(video):
    video.edit('captions = "a.srt"\n', "")
    video.record()
    video.review()
    video.answer(only=[q for q in QUESTIONS if q != "captions"])
    assert video.check()[0] == "PASS"


# ---------------------------------------------------------------- status: two answers, never merged
READY = "ready for your decision to publish"


def test_v150_status_ready_only_with_clear_and_approved(video, cli):
    v = video.status()
    assert v["checks"]["state"] == "clear", v["checks"]
    assert v["review"]["state"] == "not approved" and v["publication"] == "not ready"
    video.review()
    video.answer()
    v = video.status()
    assert (v["checks"]["state"], v["review"]["state"], v["publication"]) == ("clear", "approved", READY)
    code, text, _ = cli("video", "status", "--repo", video.root)
    assert code == 0 and READY in text and "do not see the picture" in text


@pytest.mark.parametrize("edit,rule,status", [
    (("0.91.", "0.19.", "a.srt"), "R-30", "FAIL"),
    (("AI voice.", "", "description.txt"), "R-20", "FAIL"),
    (('altered_content_answer = "no"', 'altered_content_answer = "TBD"', "video.toml"), "R-20", "INCOMPLETE"),
    (('stage_source = "confirmed"', 'stage_source = "proposed"', "video.toml"), "R-17", "UNKNOWN"),
    (("The score is {v:auroc}.", "The 12 scores {v:auroc}.", "video.toml"), "R-18", "FAIL"),  # open in a draft, a FAIL here
])
def test_v150_status_blocked(video, edit, rule, status):
    video.edit(*edit)
    video.record()
    v = video.status()
    assert v["checks"]["state"] == "blocked" and v["publication"] == "not ready"
    assert (rule, status) in {(b["rule"], b["status"]) for b in v["checks"]["blocked_by"]}


def test_v150_status_what_does_not_block(video):
    video.edit('captions = "a.srt"\n', "")
    video.edit("The score is", "In 2024 the {n:3|three} scores were")
    video.record()
    v = video.status()
    assert v["checks"]["state"] == "clear" and [n["rule"] for n in v["checks"]["not_applicable"]] == ["R-30"]
    assert {"R-18.plain_count", "R-18.listed", "R-97.loudness_not_requested"} <= {x["code"] for x in v["checks"]["for_review"]}


@pytest.mark.parametrize("change,state", [("lapse", "lapsed"), ("changes", "not approved"), ("none", "not approved")])
def test_v150_status_review_states(video, change, state):
    if change != "none":
        video.review()
        video.answer()
    if change == "lapse":
        video.edit("What it shows", "What it does", "description.txt")
    if change == "changes":
        video.answer("changes-needed", ["narration"], note="x")
    v = video.status()
    assert v["checks"]["state"] == "clear" and v["review"]["state"] == state and v["publication"] == "not ready"


def test_v150_status_never_calls_a_check_approved(video, cli):
    video.review()
    video.answer()
    for text in (cli("video", "status", "--repo", video.root)[1], json.dumps(video.status()["checks"])):
        for line in text.splitlines():
            if "eview" not in line:
                assert not re.search(r"\b(approved|verified)\b", line, re.I), line


def test_v150_status_lists_newest_first(video, cli):
    import os

    append(video.root, "steward.toml", '\n[video.older]\ndir = "videos/older"\n')
    (video.root / "videos/older").mkdir()
    (video.root / "videos/older/video.toml").write_text(PLAN)
    os.utime(video.root / "videos/older/video.toml", (1, 1))
    doc = json.loads(cli("video", "status", "--format", "json", "--repo", video.root)[1])
    assert [v["name"] for v in doc["videos"]] == ["demo", "older"]


def test_v150_review_changes_needed_can_be_answered_again_without_a_new_file(video):
    """For example, the licence of an image arrives: no file changes, and the old entry must stay as it is."""
    video.review()
    video.answer()
    video.answer("changes-needed", ["asset_rights"], note="No licence yet")
    first = (video.dir / "review.toml").read_text()
    assert video.review()[0] == 0
    text = (video.dir / "review.toml").read_text()
    assert text.startswith(first.rstrip("\n")) and len(tomllib.loads(text)["reviews"]) == 2
    assert video.check()[0] == "FAIL"  # a blank entry changes nothing
    assert "nothing written" in video.review()[1]
    video.answer(only=["asset_rights"])
    assert video.check()[0] == "PASS"
    assert (video.dir / "review.toml").read_text().startswith(first.rstrip("\n"))


@pytest.mark.parametrize("name, person", [("Ada Lovelace", True), ("Claude Shannon", True), ("Claude", False), ("Claude Opus 5", False), ("an AI agent", False),
                                          ("OpenAI", False), ("Sonnet", False), ("the reviewer", False), ("", False), ("123", False)])
def test_v150_review_a_name_is_a_persons(name, person):
    from steward.video_review import is_person

    assert is_person(name) is person


# ---------------------------------------------------------------- the final review of 1.5.0
@pytest.mark.parametrize("change", ["claim", "description"])
def test_v150_review_a_verdict_is_for_the_claims_and_the_description_they_saw(video, cli, change):
    assert video.review()[0] == 0
    if change == "claim":
        video.edit('text = "The score holds"', 'text = "It cures everything"')
    else:
        video.edit("What it shows.", "It cures everything.", "description.txt")

    def say(*questions):
        return cli("video", "review", "demo", "--repo", video.root, "--reviewer", "Ada Lovelace", "--words", "all good",
                   *(x for q in questions for x in ("--answer", f"{q}=approved")))
    before = (video.dir / "review.toml").read_text()
    for q in ("claim_coverage", "scientific_accuracy"):
        code, out, err = say("narration", q)
        assert code != 0 and "changed since it was handed over" in out + err and (video.dir / "review.toml").read_text() == before
    assert say("narration")[0] == 0  # this answer does not rest on them, and it opens no way for the others
    for q in ("claim_coverage", "scientific_accuracy"):
        assert say(q)[0] != 0
    assert video.check()[0] != "PASS"
    assert video.review()[0] == 0 and say(*QUESTIONS)[0] == 0 and video.check()[0] == "PASS"


@pytest.mark.parametrize("name, person", [
    ("Claude Opus Five", False), ("Claude Opus 5 High", False), ("GPT-5.6 Sol", False), ("o3", False), ("I", False), ("the video agent", False),
    ("Claude Opus xhigh", False), ("Claude Opus 5.6 (1M context)", False), ("Claude subagent", False), ("J. K.", True), ("A.I.", False), ("anonymous", False), ("ChatGPT (for the user)", False), ("Claude on behalf of the user", False), ("AI-agent v2", False), ("the person in the chat", False),
    ("approved by user", False), ("System", False), ("An Na", True), ("an na", False), ("Ai Weiwei", True), ("Jan Bot", True), ("Max", True), ("\u674e\u660e", True)])
def test_v150_review_a_name_is_a_persons_also_with_a_version(name, person):
    from steward.video_review import is_person

    assert is_person(name) is person


def test_v150_review_a_record_by_hand_needs_a_person_and_a_file(video):
    video.review()
    video.answer(who="Claude Opus 5")
    video.answer("not-applicable", ["asset_rights"], who="Claude Opus 5", note="none")
    status, codes, _ = video.check()
    assert status == "INCOMPLETE" and codes == {"R-98.reviewer_missing"}


def test_v150_review_a_file_that_was_never_here_has_no_review(video):
    for f in ("a.mp4", "media.json"):
        (video.dir / f).unlink()
    from steward import video_review as vr
    from steward.models import load_config
    from steward.rules import Ctx
    from steward.video import VideoPlan

    cfg = load_config(video.root)
    plan = VideoPlan.model_validate(tomllib.loads((video.dir / "video.toml").read_text()))
    now = vr.current(Ctx(root=video.root, config=cfg), "demo", cfg.video["demo"], plan, plan.outputs[0])
    assert now["sha256"] == ""
    (video.dir / "review.toml").write_text(vr.HEADER + vr.blank("a.mp4", now))
    video.answer(who="Ada Lovelace")
    assert video.check()[0] == "INCOMPLETE" and "R-98.lapsed" in video.check()[1]


def test_v150_review_a_broken_registry_is_named(video, cli):
    (video.dir / "values.toml").write_text("x = " + "[" * 5000)
    for cmd in ("status", "values", "review"):
        code, out, err = cli("video", cmd, "--repo", video.root)
        assert code != 70 and "internal error" not in out + err


def test_v150_review_links_to_hidden_or_outside_files_are_refused(video, cli, tmp_path):
    (video.root / ".priv").mkdir()
    (video.root / ".priv/h.json").write_text('{"auroc": 0.91}')
    (video.dir / "r.json").unlink()
    (video.dir / "r.json").symlink_to(video.root / ".priv/h.json")

    def r18():
        rep = json.loads(cli("check", "--rule", "R-18", "--format", "json", "--repo", video.root)[1])["verdict"]
        r, = [r for r in rep["results"] if r["rule"] == "R-18"]
        return r["status"], json.dumps(r["details"])
    assert r18()[0] == "FAIL" and "source_outside" in r18()[1]
    out = tmp_path / "plan.toml"
    out.write_text((video.dir / "video.toml").read_text())
    (video.dir / "video.toml").unlink()
    (video.dir / "video.toml").symlink_to(out)
    rep = json.loads(cli("check", "--rule", "R-16", "--format", "json", "--repo", video.root)[1])["verdict"]
    assert [r["status"] for r in rep["results"] if r["rule"] == "R-16"] == ["FAIL"]


@pytest.mark.parametrize("fmt, ok", [("0.9{:.0f}", False), ("{}00", False), ("-{}", False), ("{}e3", False), ("{0}{0}", False), ("{:9>5}", False),
                                     ("{:0<5}", False), ("{!s:.1}", False), ("{}'000", False), ("minus {}", False), ("{:\u0660<5}", False), ("Phase 2 {}", True), ("{:<05}", False), ("{0.imag}", False), ("- {}", False), ("{} 000", False), ("{}\u00bd", False), ("1/{}", False),
                                     ("{}/19 donors", True), ("{}/10", True), ("{:+.2f}", True), ("{:06.2f}", True), ("{} \u00d7", True),
                                     ("{} per 100", True), ("{:.2f}", True), ("n = {}", True), ("IL-{}", True)])
def test_v150_review_a_format_adds_no_digits(video, cli, fmt, ok):
    p = video.dir / "values.toml"
    p.write_text(p.read_text() + f'format = "{fmt}"\n')
    rep = json.loads(cli("check", "--rule", "R-18", "--format", "json", "--repo", video.root)[1])["verdict"]
    text = json.dumps([r["details"] for r in rep["results"] if r["rule"] == "R-18"])
    assert ("changes the number of the source" in text) is not ok


def test_v150_review_a_format_has_a_sane_width():
    from steward.values import ValueDef

    with pytest.raises(ValueError, match="above 99"):
        ValueDef(count="rows", source="a.csv", format="{:>300000000}")


def test_v150_review_two_outputs_on_one_file_of_a_mac():
    from steward.video import VideoPlan, structure

    second = PLAN[PLAN.index("[[outputs]]"):].replace("a.mp4", "A.MP4").replace("a.srt", "b.srt")
    assert any(d["code"] == "R-16.duplicate" for d in structure(VideoPlan.model_validate(tomllib.loads(PLAN + "\n" + second)))[0])
