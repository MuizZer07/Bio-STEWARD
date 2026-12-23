"""1.5.0: video ideas (a private list and one line for the agent), and a verdict written down from the chat. Synthetic only."""

import json
import tomllib

import pytest

from test_v150_video_review import QUESTIONS, video  # noqa: F401


def idea(cli, root, *extra, text="Can a model see what we cannot?", kind="quiz", source="results/r.json"):
    return cli("video", "idea", text, "--kind", kind, "--from", source, *extra, "--repo", root)


@pytest.fixture
def root(cli, tmp_path):
    assert cli("init", "--repo", tmp_path)[0] == 0
    (tmp_path / "results").mkdir()
    (tmp_path / "results/r.json").write_text("{}")
    return tmp_path


def test_v150_idea_is_kept_with_its_evidence(cli, root):
    code, out, _ = idea(cli, root, "--why", "The gap surprised us", "--status", "preliminary")
    assert code == 0 and "videos/ideas.toml" in out
    code, out, _ = idea(cli, root, text="What if every seedling had a label?", kind="what-if", source="doi:10.5555/12345678")
    assert code == 0
    doc = json.loads(cli("video", "ideas", "--format", "json", "--repo", root)[1])
    assert [i["id"] for i in doc["ideas"]] == ["idea-2", "idea-1"]  # newest first
    assert doc["ideas"][1] | {"date": ""} == {"id": "idea-1", "date": "", "idea": "Can a model see what we cannot?", "kind": "quiz", "length": "short",
                                              "sources": ["results/r.json"], "status": "preliminary", "why": "The gap surprised us", "state": "open", "note": ""}
    text = cli("video", "ideas", "--repo", root)[1]
    assert "what if" in text.lower() and "needs an on-screen label" in text and "preliminary" in text


@pytest.mark.parametrize("source, says", [("results/none.json", "no such file"), ("../r.json", "no such file"), ("a hunch", "no such file"), ("doi:", "no such file")])
def test_v150_idea_needs_evidence_that_exists(cli, root, source, says):
    code, _, err = idea(cli, root, source=source)
    assert code != 0 and says in err and not (root / "videos/ideas.toml").exists()


def test_v150_the_same_idea_is_not_offered_twice(cli, root):
    assert idea(cli, root)[0] == 0
    assert cli("video", "idea", "--drop", "idea-1", "--note", "too early", "--repo", root)[0] == 0
    before = (root / "videos/ideas.toml").read_text()
    code, _, err = idea(cli, root, text="Another wording")
    assert code == 1 and "idea-1" in err and "dropped" in err and (root / "videos/ideas.toml").read_text() == before
    assert idea(cli, root, text="Another wording", kind="story")[0] == 0  # another kind of video is another idea
    assert "idea-1" not in cli("video", "ideas", "--repo", root)[1].split("Dropped")[0]


def test_v150_idea_states(cli, root):
    idea(cli, root)
    assert cli("video", "idea", "--used-by", "lab-short", "idea-9", "--repo", root)[0] != 0
    assert cli("video", "idea", "--used", "idea-1", "--note", "lab-short", "--repo", root)[0] == 0
    row, = json.loads(cli("video", "ideas", "--format", "json", "--repo", root)[1])["ideas"]
    assert row["state"] == "used" and row["note"] == "lab-short"


def test_v150_a_broken_list_is_not_replaced(cli, root):
    (root / "videos").mkdir()
    (root / "videos/ideas.toml").write_text("not toml [")
    assert idea(cli, root)[0] == 1 and (root / "videos/ideas.toml").read_text() == "not toml ["
    assert cli("video", "ideas", "--repo", root)[0] == 1


def test_v150_ideas_are_private_also_without_a_video(cli, root):
    from steward import video as vd
    from steward.models import load_config

    idea(cli, root)
    cfg = load_config(root)
    assert not cfg.video and vd.is_private(cfg, "videos/ideas.toml", (root / "videos/ideas.toml").read_bytes(), root)
    from steward.publish import _public
    from types import SimpleNamespace

    private = type("P", (list,), {})()
    private.video = vd.private_dirs(cfg)
    assert not _public("videos/ideas.toml", SimpleNamespace(exclude=[], include=["**"], video_public=[]), private)


def test_v150_agents_block_asks_for_ideas_only_with_the_video_kit(cli, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    cli("init", "--skills", ".agents/skills", "--repo", a)
    cli("init", "--skills", ".agents/skills", "--kits", "core,video", "--repo", b)
    assert "video-ideas" not in (a / "AGENTS.md").read_text()
    text = (b / "AGENTS.md").read_text()
    assert "video-ideas" in text and "one line" in text
    from steward.init import sync_agents_block

    assert sync_agents_block(b) is False and "video-ideas" in (b / "AGENTS.md").read_text()


# ---------------------------------------------------------------- the verdict from the chat (M2)
def verdict(cli, root, *answers, words="Watched it twice, all good", who="R. Viewer", extra=(), handed=True):
    if handed:  # the file is handed over first
        assert cli("video", "review", "demo", "--repo", root)[0] == 0
    args = [x for a in answers for x in ("--answer", a)]
    return cli("video", "review", "demo", "--reviewer", who, "--words", words, *args, *extra, "--repo", root)


def judged(root):
    from steward.models import load_config
    from steward import video_review as vr
    from steward.rules import Ctx
    from steward.video import VideoPlan

    cfg = load_config(root)
    vv = cfg.video["demo"]
    ctx = Ctx(root=root, config=cfg)
    plan = VideoPlan.model_validate(tomllib.loads((root / vv.rel("video.toml")).read_text()))
    o = plan.outputs[0]
    return {q: s for q, (s, _, _) in vr.judge(vr.load(ctx, vv)[0], o, vr.current(ctx, "demo", vv, plan, o)).items()}


def test_v150_verdict_only_the_points_the_person_answered(cli, video):
    code, out, _ = verdict(cli, video.root, "narration=approved", "captions=approved")
    assert code == 0
    j = judged(video.root)
    assert j["narration"] == j["captions"] == "approved" and all(j[q] == "open" for q in QUESTIONS if q not in ("narration", "captions"))
    assert "still open" in out and "scientific accuracy" in out
    _, e = tomllib.loads((video.root / "videos/demo/review.toml").read_text())["reviews"]
    assert e["words"] == "Watched it twice, all good" and e["recorded_by"] == "agent" and e["reviewer"] == "R. Viewer" and str(e["date"])


def test_v150_verdict_complete_passes_and_says_who_wrote_it(cli, video):
    assert verdict(cli, video.root, *(f"{q}=approved" for q in QUESTIONS))[0] == 0
    _, out, _ = cli("check", "video", "--rule", "R-98", "--repo", video.root)
    assert "PASS" in out and "written down by an agent" in out and "R. Viewer" in out
    assert "Watched it twice" not in out  # the words are private; a report may be shared


@pytest.mark.parametrize("answers, kw, says", [
    ([], {}, "--answer"), (["all=approved"], {}, "all"), (["narration=fine"], {}, "narration"), (["narration=approved"], {"words": " "}, "words"),
    (["narration=approved"], {"who": ""}, "reviewer"), (["narration=changes-needed"], {}, "note"), (["narration=approved", "narration=approved"], {}, "twice")])
def test_v150_verdict_refusals(cli, video, answers, kw, says):
    code, _, err = verdict(cli, video.root, *answers, **kw)
    assert code != 0 and says in err and "words =" not in (video.root / "videos/demo/review.toml").read_text()


def test_v150_verdict_changes_needed_and_quotes(cli, video):
    said = 'The voice says "zero" \\ at the start'
    code, *_ = verdict(cli, video.root, "narration=changes-needed", words=said, extra=("--note", f"narration={said}"))
    assert code == 0 and judged(video.root)["narration"] == "changes-needed"
    _, e = tomllib.loads((video.root / "videos/demo/review.toml").read_text())["reviews"]
    assert e["words"] == said and e["answers"]["narration"]["note"] == said


def test_v150_verdict_names_the_file_when_there_are_two(cli, video):
    p = video.root / "videos/demo/video.toml"
    p.write_text(p.read_text() + '\n[[outputs]]\nfile = "b.mp4"\nformat = "9:16"\nsize = [1080, 1920]\nfps = 30\ncaptions = "a.srt"\n')
    (video.root / "videos/demo/b.mp4").write_bytes(b"two")
    code, _, err = verdict(cli, video.root, "narration=approved")
    assert code != 0 and "--file" in err
    assert verdict(cli, video.root, "narration=approved", extra=("--file", "b.mp4"))[0] == 0
    assert judged(video.root)["narration"] == "open"  # a.mp4 was not watched


def test_v150_a_blank_review_still_answers_nothing(cli, video):
    assert cli("video", "review", "demo", "--repo", video.root)[0] == 0
    assert set(judged(video.root).values()) == {"open"}


def test_v150_privacy_check_reads_the_makers_archive(tmp_path, monkeypatch, capsys):
    import io
    import sys
    import tarfile

    from conftest import REPO

    sys.path.insert(0, str(REPO / "tools"))
    import video_privacy_check as vp

    monkeypatch.setattr(vp, "private_terms", lambda: [])

    def archive(names):
        with tarfile.open(tmp_path / "bio_steward_cuts-0.1.0.tar.gz", "w:gz") as t:
            for n in names:
                info = tarfile.TarInfo(f"bio_steward_cuts-0.1.0/{n}")
                data = b'schema = "steward.video/0.1"' if n.endswith("video.toml") else b"x"
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
        return vp.main(["--dist", str(tmp_path)])

    good = [n.removeprefix("steward-cuts/") for n in vp._MAKER]
    assert archive(good) == 0
    assert archive(good[1:]) == 1 and "missing" in capsys.readouterr().out
    assert archive([*good, "example/other/video.toml"]) == 1 and "example/other/video.toml" in capsys.readouterr().out


# ---------------------------------------------------------------- the independent review of 2026-12-22
def test_v150_audit_refuses_ideas_without_a_video_or_publishing(cli, root):
    import io
    import tarfile

    idea(cli, root)
    (root / "dist").mkdir()
    for name in ("videos/ideas.toml", "docs/other-name.toml"):
        with tarfile.open(root / "dist/p-1.tar.gz", "w:gz") as t:
            data = (root / "videos/ideas.toml").read_bytes()
            info = tarfile.TarInfo(f"p-1/{name}")
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
        code, out, err = cli("release", "audit", "--repo", root)
        assert code != 0 and "video_private" in out + err, name


def test_v150_verdict_only_for_the_version_that_was_handed_over(cli, video):
    code, _, err = verdict(cli, video.root, "narration=approved", handed=False)
    assert code != 0 and "steward video review demo" in err and not (video.root / "videos/demo/review.toml").exists()
    assert cli("video", "review", "demo", "--repo", video.root)[0] == 0
    before = (video.root / "videos/demo/review.toml").read_text()
    (video.root / "videos/demo/a.mp4").write_bytes(b"rendered again while they watched")
    code, _, err = verdict(cli, video.root, "narration=approved", handed=False)
    assert code != 0 and "changed" in err and (video.root / "videos/demo/review.toml").read_text() == before


def test_v150_writers_at_the_same_time_lose_nothing(root):
    from concurrent.futures import ThreadPoolExecutor

    from steward import video_ideas as vi

    with ThreadPoolExecutor(8) as ex:
        ids = list(ex.map(lambda n: vi.add(root, f"question {n}", "quiz", [f"doi:10.5555/{n}"], "unknown", "", "short"), range(16)))
    assert len(set(ids)) == 16 == len(vi.load(root)[1].ideas)


def test_v150_no_word_of_the_person_reaches_a_report(cli, video):
    verdict(cli, video.root, "captions=changes-needed", words="WORDSECRET", extra=("--note", "captions=NOTESECRET late"))
    out = cli("check", "video", "--rule", "R-98", "--format", "json", "--repo", video.root)[1]
    assert "R-98.changes_needed" in out and "SECRET" not in out and "review.toml" in out


def test_v150_status_says_an_agent_wrote_it(cli, video):
    verdict(cli, video.root, *(f"{q}=approved" for q in QUESTIONS))
    assert "written down by an agent" in cli("video", "status", "--repo", video.root)[1]
    o, = json.loads(cli("video", "status", "--format", "json", "--repo", video.root)[1])["videos"][0]["review"]["outputs"]
    assert o["written_by_agent"] is True


@pytest.mark.parametrize("who, words", [("claude-code", "ok"), ("Claude", "ok"), ("Codex", "ok"), ("an agent", "ok"), ("?", "ok"), ("n/a", "ok"), ("\u200b", "ok"), ("R. Viewer", "\u200b"), ("R. Viewer", "?!")])
def test_v150_the_reviewer_is_a_person_with_words(cli, video, who, words):
    assert verdict(cli, video.root, "narration=approved", who=who, words=words)[0] == 64


def test_v150_ideas_files_that_cannot_be_written(cli, root, tmp_path):
    (root / "videos").mkdir()
    (root / "videos/ideas.toml").write_text('schema = "steward.video_ideas/0.1"\nideas = []\n')
    code, _, err = idea(cli, root)
    assert code == 1 and "internal error" not in err and "ideas = []" in err
    (root / "videos/ideas.toml").unlink()
    (root / "outside.toml").write_text('schema = "steward.video_ideas/0.1"\n')
    (root / "videos/ideas.toml").symlink_to(root / "outside.toml")
    code, _, err = idea(cli, root)
    assert code == 1 and "link" in err and (root / "videos/ideas.toml").is_symlink()
    (root / "videos/ideas.toml").unlink()
    (root / "videos").rmdir()
    (root / "videos").write_text("a file")
    code, _, err = idea(cli, root)
    assert code == 1 and "internal error" not in err
    code, _, err = idea(cli, root, text="bad \udcff byte")
    assert code == 1 and "internal error" not in err


def test_v150_what_counts_as_the_same_idea(cli, root):
    assert idea(cli, root)[0] == 0
    assert idea(cli, root, text="Other", source="./results/r.json")[0] == 1
    assert idea(cli, root, source="doi:10.5555/1")[0] == 1                 # the same question again
    assert idea(cli, root, "--another", text="A second question")[0] == 0  # a different question from the same source


def test_v150_idea_options_that_do_nothing_are_refused(cli, root):
    assert idea(cli, root, "--note", "lost")[0] == 64
    idea(cli, root)
    assert cli("video", "idea", "--drop", "idea-1", "--kind", "quiz", "--repo", root)[0] == 64


def test_v150_idea_text_is_safe_to_print(cli, root):
    assert idea(cli, root, text="red \x1b[31m and \u202e turned")[0] == 0
    out = cli("video", "ideas", "--repo", root)[1]
    assert "\x1b" not in out and "\u202e" not in out
    assert idea(cli, root, text="x" * 600, kind="story")[0] == 1


def test_v150_a_format_that_never_shows_the_value(cli, video):
    p = video.root / "videos/demo/values.toml"
    p.write_text(p.read_text() + 'format = "{{x}}"\n')
    out = cli("check", "video", "--rule", "R-18", "--format", "json", "--repo", video.root)[1]
    assert "R-18.format_fixed" in out
