"""1.5.0 slice 8: the synthetic example, the two skills and the quick start (RELEASE_v1.5.0_SPEC sections 8 and 9)."""

import json
import re
import shlex
import shutil
import subprocess
import tomllib
from datetime import date

import pytest

from conftest import REPO

EXAMPLE = REPO / "examples/synthetic-video"
NAME = "seedling-light"
CONTENT = ["R-16", "R-17", "R-18", "R-19", "R-20", "R-30"]
RULES = [*CONTENT, "R-97", "R-98"]


@pytest.fixture
def root(tmp_path):
    out = tmp_path / "synthetic-video"
    shutil.copytree(EXAMPLE, out, ignore=shutil.ignore_patterns(".steward", "*.mp4", "media.json", "review.toml"))
    return out


def statuses(cli, root, *extra):
    doc = json.loads(cli("check", *extra, "--format", "json", "--repo", root)[1])["verdict"]
    return {r["rule"]: r["status"] for r in doc["results"]}


def finish(root):
    """Stand-in for the rendered file, and the records that `video measure` and a person would write."""
    from steward import video_media as vm
    from steward import video_review as vr
    from steward.models import load_config
    from steward.rules import Ctx
    from steward.video import VideoPlan

    cfg = load_config(root)
    vv, d = cfg.video[NAME], root / NAME
    plan = VideoPlan.model_validate(tomllib.loads((d / "video.toml").read_text()))
    o, = plan.outputs
    (d / o.file).write_bytes(b"a stand-in for the finished file")
    ctx = Ctx(root=root, config=cfg)
    row = {"sha256": vm.file_sha(ctx, vv.rel(o.file)), "inputs": vm.inputs(ctx, NAME, vv, plan, o)[0], "tools": {}, "inputs_unaffected": [],
           "measured": {"width": 1920, "height": 1080, "fps": 30, "duration_s": plan.duration_s, "audio": True, "loudness_lufs": None}}
    (d / "media.json").write_text(json.dumps({"schema": "steward.video_media/0.1", "video": NAME, "outputs": {o.file: row}}))
    text, _, refused = vr.add(Ctx(root=root, config=cfg), NAME, vv, plan)
    assert not refused
    (d / "review.toml").write_text(text.replace('reviewer = ""', 'reviewer = "R. Viewer"').replace('date = ""', f'date = "{date(2026, 1, 2)}"')
                                   .replace('answer = ""', 'answer = "approved"'))


def test_v150_synthetic_example_before_and_after_the_render(cli, root):
    s = statuses(cli, root)
    assert {r: s[r] for r in CONTENT} == dict.fromkeys(CONTENT, "PASS")
    assert (s["R-97"], s["R-98"]) == ("INCOMPLETE", "INCOMPLETE")  # nothing is rendered in the repository
    assert not {r: v for r, v in s.items() if v not in ("PASS", "NOT_APPLICABLE") and r not in RULES}
    finish(root)
    s = statuses(cli, root, "--final")
    assert {r: s[r] for r in RULES} == dict.fromkeys(RULES, "PASS")
    v, = json.loads(cli("video", "status", "--format", "json", "--repo", root)[1])["videos"]
    assert v["publication"] == "ready for your decision to publish"


@pytest.mark.parametrize("rule,file,old,new", [
    ("R-16", "video.toml", "start_s = 6\n", "start_s = 5\n"),
    ("R-17", "video.toml", '"value:blue_cm"]', '"value:green_cm"]'),
    ("R-18", "video.toml", "Red light: {v:red_cm} cm", "Red light: 11.2 cm"),
    ("R-19", "video.toml", 'label = "Illustration"', 'label = ""'),
    ("R-20", "description.txt", "The voice is AI-generated.\n", "\n"),
    ("R-30", "final.srt", "11.2", "12.1"),
    ("R-97", "video.toml", "fps = 30", "fps = 60"),
])
def test_v150_synthetic_example_one_line_edits_fail_their_own_rule(cli, root, rule, file, old, new):
    p = root / NAME / file
    text = p.read_text()
    assert text.count(old) == 1, old
    if rule == "R-97":
        finish(root)
    p.write_text(text.replace(old, new))
    if rule != "R-97":
        finish(root)
    s = statuses(cli, root, "--final")
    assert {r for r in RULES if s[r] == "FAIL"} == {rule}, s


def test_v150_synthetic_example_holds_no_media_and_says_it_is_invented():
    tracked = subprocess.run(["git", "ls-files", "examples/synthetic-video"], cwd=REPO, capture_output=True, text=True).stdout.split()
    if tracked:
        assert not [f for f in tracked if f.endswith((".mp4", ".wav", ".png", "media.json", "review.toml"))]
    assert "invented" in (EXAMPLE / "README.md").read_text().lower()


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="FFmpeg is not installed")
def test_v150_synthetic_example_readme_commands_run(cli, root, monkeypatch):
    block = re.search(r"## Make a finished file.*?```bash\n(.*?)```", (EXAMPLE / "README.md").read_text(), re.S).group(1)
    monkeypatch.chdir(root)
    for line in block.replace("\\\n", " ").splitlines():
        args = shlex.split(line, comments=True)
        if args[:1] == ["ffmpeg"]:
            subprocess.run(args, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=100)
        elif args:
            assert args[0] == "steward" and cli(*args[1:])[0] in (0, 2), line
    s = statuses(cli, root)
    assert s["R-97"] == "PASS" and s["R-98"] == "INCOMPLETE"


def test_v150_video_skills_and_their_budget():
    row = tomllib.loads((REPO / "skills/BUNDLES.toml").read_text())["video"]
    assert row["skills"] == ["video-planning", "video-review", "steward-cuts", "video-ideas"] and row["budget_words"] == 120
    text = {n: (REPO / "skills" / n / "SKILL.md").read_text() for n in row["skills"]}
    assert "never confirm the stage" in text["video-planning"].lower() and "never answer for the person" in text["video-review"].lower()
    assert "never write a yes they did not give" in text["steward-cuts"].lower() and "one line" in text["video-ideas"]
    if (REPO / "development/DECISIONS.md").is_file():
        assert row["decision"] in (REPO / "development/DECISIONS.md").read_text()


def test_v150_init_video_copies_the_video_skills(cli, tmp_path):
    assert cli("init", "--video", "demo", "--skills", ".agents/skills", "--repo", tmp_path)[0] == 0
    assert {"video-planning", "video-review", "using-steward"} <= {p.name for p in (tmp_path / ".agents/skills").iterdir()}
