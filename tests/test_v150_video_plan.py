"""1.5.0 slice 1: [video], the plan format, `init --video`, `video plan` and R-16 (RELEASE_v1.5.0_SPEC sections 3 to 5)."""

import json

from types import SimpleNamespace

import pytest

from steward.models import DORMANT, RULE_IDS

HEAD = '''schema = "steward.video/0.1"
purpose = "public-communication"
audience = "public"
stage = "development"
stage_source = "confirmed"
duration_s = 60
'''
SCENE = '''
[[scenes]]
id = "score"
start_s = 0
end_s = 8
representation = "data"
claims = ["c1"]
'''
QUIZ = '''
[[scenes]]
id = "quiz"
kind = "quiz"
start_s = 8
end_s = 20
question_end_s = 11
answer_at_s = 16
min_pause_s = 5
representation = "invented-data"
label = "Invented example"
no_claims_reason = "A made-up puzzle."
'''
REST = '''
[[claims]]
id = "c1"
text = "The model separates the groups"
status = "preliminary"
sources = ["value:auroc"]

[[resources]]
id = "code"
kind = "repository"
title = "Code"
url = "https://example.org/code"
'''
GOOD = HEAD + SCENE + QUIZ + REST


@pytest.fixture
def cli(cli):
    return lambda *a: SimpleNamespace(**dict(zip(("returncode", "stdout", "stderr"), cli(*a))))


@pytest.fixture
def project(cli, tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    r = cli("init", "--repo", root, "--video", "demo")
    assert r.returncode == 0, r.stderr

    def run(plan=None, *args):
        if plan is not None:
            (root / "videos/demo/video.toml").write_text(plan)
        out = cli("check", *(args or ("--rule", "R-16")), "--format", "json", "--repo", root).stdout
        return json.loads(out)["verdict"]
    return root, run


def only(rep, rule="R-16"):
    rs = [r for r in rep["results"] if r["rule"] == rule]
    assert len(rs) == 1
    return rs[0], {d.get("code") for d in rs[0]["details"]}


def test_v150_plan_complete(project):
    r, codes = only(project[1](GOOD))
    assert r["status"] == "PASS", r


@pytest.mark.parametrize("old,new,code", [
    ("start_s = 8\n", "start_s = 7\n", "R-16.scene_overlap"),
    ("answer_at_s = 16", "answer_at_s = 15", "R-16.quiz_pause"),
    ("answer_at_s = 16", "answer_at_s = 21", "R-16.scene_times"),
    ("end_s = 8\n", "end_s = 0\n", "R-16.scene_times"),
    ('claims = ["c1"]', 'claims = ["c2"]', "R-16.unknown_claim"),
    ("duration_s = 60", "duration_s = 19", "R-16.past_end"),
    ('stage = "development"', 'stage = "nearly-done"', "R-16.unknown_stage"),
    ('id = "quiz"', 'id = "score"', "R-16.duplicate"),
])
def test_v150_plan_that_contradicts_itself_fails(project, old, new, code):
    assert GOOD.count(old) == 1
    r, codes = only(project[1](GOOD.replace(old, new)))
    assert r["status"] == "FAIL" and code in codes, r


def test_v150_resource_duplicate(project):
    extra = '\n[[resources]]\nid = "code2"\nkind = "repository"\ntitle = "Again"\nurl = "https://example.org/code"\n'
    r, codes = only(project[1](GOOD + extra))
    assert r["status"] == "FAIL" and "R-16.duplicate" in codes


@pytest.mark.parametrize("extra", [
    "\nsurprise = 1\n", '\n[[resources]]\nid = "x"\nkind = "paper"\ntitle = "No address"\n',
    '\n[[outputs]]\nfile = "a.mp4"\nformat = "16:9"\nsize = [1080, 1920]\nfps = 30\n',
    '\n[[outputs]]\nfile = "../a.mp4"\nformat = "16:9"\nsize = [1920, 1080]\nfps = 30\n',
    '\n[disclosures]\nai_voice = { used = true }\n',
])
def test_v150_plan_schema_errors_fail(project, extra):
    assert only(project[1](GOOD + extra))[0]["status"] == "FAIL"


@pytest.mark.parametrize("bad", ["nan", "inf", "-1"])
def test_v150_times_must_be_real_numbers(project, bad):
    assert only(project[1](GOOD.replace("end_s = 20", f"end_s = {bad}")))[0]["status"] == "FAIL"


def test_v150_plan_tbd_is_incomplete_and_unknown_is_unknown(project):
    root, run = project
    assert only(run())[0]["status"] == "INCOMPLETE"  # the scaffold
    assert only(run(GOOD.replace("duration_s = 60", 'duration_s = "TBD"')))[0]["status"] == "INCOMPLETE"
    assert only(run(GOOD.replace("duration_s = 60", 'duration_s = "unknown"')))[0]["status"] == "UNKNOWN"
    assert only(run(GOOD.replace("min_pause_s = 5\n", "")))[0]["status"] == "INCOMPLETE"
    assert only(run(HEAD))[0]["status"] == "INCOMPLETE"


def test_v150_plan_missing(project):
    root, run = project
    (root / "videos/demo/video.toml").unlink()
    assert only(run())[0]["status"] == "INCOMPLETE"


def test_v150_no_video_no_change(cli, tmp_path):
    """D5: a full check of a project without a video does not mention it; asking by name says not applicable."""
    cli("init", "--repo", tmp_path)
    rep = json.loads(cli("check", "--format", "json", "--repo", tmp_path).stdout)["verdict"]
    assert not {r["rule"] for r in rep["results"]} & set(DORMANT)
    assert "video" not in json.dumps(rep["coverage"])
    n = len(RULE_IDS) - len(DORMANT)
    assert len({r["rule"] for r in rep["results"]}) <= n
    text = cli("check", "--repo", tmp_path).stdout
    assert "R-16" not in text and "video" not in text
    for args in (("video",), ("--rule", "R-16")):
        rep = json.loads(cli("check", *args, "--format", "json", "--repo", tmp_path).stdout)["verdict"]
        assert only(rep)[0]["status"] == "NOT_APPLICABLE"


def test_v150_a_gate_may_require_it_without_a_video(cli, tmp_path):
    cli("init", "--repo", tmp_path)
    toml = tmp_path / "steward.toml"
    toml.write_text(toml.read_text() + '\n[gates.film]\nrequire = ["R-01", "R-16"]\n')
    rep = json.loads(cli("check", "--format", "json", "--repo", tmp_path).stdout)["verdict"]
    assert only(rep)[0]["status"] == "NOT_APPLICABLE"


def test_v150_a_configured_video_joins_the_default_gate(project):
    from steward.models import load_config

    cfg = load_config(project[0])
    assert "R-16" in cfg.gate_require("default") and "video" in project[1](GOOD, "--quiet")["coverage"]["areas"]["configured"]


def test_v150_init_adds_to_an_existing_project_and_never_overwrites(cli, tmp_path):
    cli("init", "--repo", tmp_path)
    dry = cli("init", "--repo", tmp_path, "--video", "demo", "--dry-run")
    assert "[video.demo]" in dry.stdout and not (tmp_path / "videos").exists()
    assert cli("init", "--repo", tmp_path, "--video", "demo").returncode == 0
    plan = tmp_path / "videos/demo/video.toml"
    plan.write_text(GOOD)
    before = (tmp_path / "steward.toml").read_text()
    assert before.count("[video.demo]") == 1
    cli("init", "--repo", tmp_path, "--video", "demo")
    assert plan.read_text() == GOOD and (tmp_path / "steward.toml").read_text() == before
    assert cli("init", "--repo", tmp_path, "--video", "Bad Name").returncode == 64


def test_v150_init_refuses_an_old_schema_before_writing(cli, tmp_path):
    cli("init", "--repo", tmp_path)
    toml = tmp_path / "steward.toml"
    toml.write_text(toml.read_text().replace("steward.toml/0.2", "steward.toml/0.1"))
    assert cli("init", "--repo", tmp_path, "--video", "demo").returncode == 64
    assert not (tmp_path / "videos").exists()


def test_v150_video_plan_command(cli, project):
    root, run = project
    r = cli("video", "plan", "--repo", root)
    assert r.returncode == 2 and "missing: purpose, audience, stage, duration_s, scenes" in r.stdout
    assert "NOT CONFIRMED" in r.stdout
    run(GOOD)
    r = cli("video", "plan", "demo", "--repo", root, "--format", "json")
    doc = json.loads(r.stdout)
    assert r.returncode == 0 and doc["schema"] == "steward.video_plan/0.1" and doc["missing"] == []
    assert [s["id"] for s in doc["scenes"]] == ["score", "quiz"] and doc["claim_ceiling"]
    run(GOOD.replace("answer_at_s = 16", "answer_at_s = 15"))
    r = cli("video", "plan", "--repo", root)
    assert r.returncode == 1 and "problem: quiz: 4 s to think" in r.stdout
    assert cli("video", "plan", "other", "--repo", root).returncode == 64
