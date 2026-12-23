"""1.5.0 slice 4: `video package`, the description's disclosures and R-20 (RELEASE_v1.5.0_SPEC sections 4 and 5)."""

import json

import pytest

from conftest import append

VOICE = "The voice is AI-generated."
PLAN = '''schema = "steward.video/0.1"
purpose = "public-communication"
audience = "public"
stage = "development"
stage_source = "confirmed"
duration_s = 60

[[scenes]]
id = "s1"
start_s = 0
end_s = 9
representation = "data"
claims = ["c1", "c2"]

[[claims]]
id = "c1"
text = "Our own | result"
status = "preliminary"
sources = ["value:n_donors"]

[[claims]]
id = "c2"
text = "Someone else's result"
origin = "cited"
status = "published"
sources = ["doi:10.1234/abc", "cite:exampleA2025"]

[[resources]]
id = "code"
kind = "repository"
title = "Analysis code"
url = "https://example.org/code"
show = ["description", "end-screen"]

[[resources]]
id = "data"
kind = "dataset"
title = "The dataset"
identifier = "doi:10.5555/data"

[disclosures]
altered_content_answer = "no"
ai_voice = { used = true, text = "The voice is AI-generated." }
ai_visuals = { used = false }
own_interest = { used = true, text = "I develop the tool shown here." }
'''


@pytest.fixture
def video(cli, example):
    append(example, "steward.toml", '\n[video.demo]\ndir = "videos/demo"\npaper = "main"\n')
    d = example / "videos/demo"
    d.mkdir(parents=True)
    (d / "video.toml").write_text(PLAN)

    class V:
        dir = d

        def package(self, *a):
            return cli("video", "package", "demo", *a, "--repo", example)

        def check(self, plan=None):
            if plan is not None:
                (d / "video.toml").write_text(plan)
            rep = json.loads(cli("check", "--rule", "R-20", "--format", "json", "--repo", example)[1])["verdict"]
            r, = [r for r in rep["results"] if r["rule"] == "R-20"]
            return r["status"], {x.get("code") for x in r["details"]}
    return V()


def test_v150_package_writes_the_description_the_end_screen_and_the_claim_list(video):
    code, out, _ = video.package()
    assert code == 0 and VOICE in out and not (video.dir / "description.txt").exists()
    assert video.package("--write")[0] == 0
    text = (video.dir / "description.txt").read_text()
    for part in ("TBD", VOICE, "I develop the tool shown here.", "Analysis code: https://example.org/code",
                 "The dataset: https://doi.org/10.5555/data", "https://doi.org/10.1234/abc",
                 "A fictional donor-aware expression classifier: https://example.org/fictional/donor-aware-classifier"):
        assert part in text, part
    assert "value:" not in text and "n_donors" not in text  # internal sources stay internal
    screen = (video.dir / "end-screen.txt").read_text()
    assert "Analysis code" in screen and "dataset" not in screen
    claims = (video.dir / "claim-sources.md").read_text()
    assert "value:n_donors" in claims and "Our own \\| result" in claims and "s1" in claims


def test_v150_package_keeps_an_edited_draft(video):
    video.package("--write")
    assert video.package("--write")[0] == 0  # nobody touched it: it may be renewed
    d = video.dir / "description.txt"
    d.write_text(d.read_text().replace("TBD", "What the video shows"))
    edited = d.read_text()
    (video.dir / "video.toml").write_text(PLAN.replace("Analysis code", "The code"))
    code, out, _ = video.package("--write")
    assert code == 0 and "kept" in out and "description.txt" in out and d.read_text() == edited
    assert "The code" in (video.dir / "end-screen.txt").read_text()  # the files nobody edited are renewed
    assert video.package("--write")[0] == 0 and d.read_text() == edited  # and the edited one stays edited


def test_v150_package_does_not_replace_a_file_it_did_not_write(video):
    (video.dir / "description.txt").write_text("mine")
    assert "kept" in video.package("--write")[1] and (video.dir / "description.txt").read_text() == "mine"


def test_v150_disclosure_disclosures_in_description(video):
    assert video.check() [0] == "INCOMPLETE"  # no description yet
    video.package("--write")
    status, codes = video.check()
    assert status == "INCOMPLETE" and "R-20.description_unfinished" in codes
    d = video.dir / "description.txt"
    d.write_text(d.read_text().replace("TBD", "What the video shows").replace(VOICE, "THE voice\n  is AI-generated."))
    assert video.check()[0] == "PASS"


def test_v150_disclosure_disclosure_absent(video):
    (video.dir / "description.txt").write_text("I develop the tool shown here.\n")
    status, codes = video.check()
    assert status == "FAIL" and {"R-20.disclosure_absent", "R-20.resource_absent"} <= codes


@pytest.mark.parametrize("old,new,status,code", [
    ('altered_content_answer = "no"', 'altered_content_answer = "TBD"', "INCOMPLETE", "R-20.unanswered"),
    ('altered_content_answer = "no"', 'altered_content_answer = "unknown"', "UNKNOWN", "R-20.answer_unknown"),
    ("ai_visuals = { used = false }", 'ai_visuals = { used = "TBD" }', "INCOMPLETE", "R-20.unanswered"),
    ("ai_visuals = { used = false }", 'ai_visuals = { used = "unknown" }', "UNKNOWN", "R-20.answer_unknown"),
    ("ai_visuals = { used = false }", 'ai_visuals = { used = true, text = "TBD" }', "INCOMPLETE", "R-20.unanswered"),
])
def test_v150_disclosure_platform_answer_tbd(video, old, new, status, code):
    (video.dir / "description.txt").write_text(
        f"{VOICE} I develop the tool shown here. https://example.org/code https://doi.org/10.5555/data")
    assert video.check()[0] == "PASS"
    got, codes = video.check(PLAN.replace(old, new))
    assert got == status and code in codes


def test_v150_disclosure_ai_visuals_with_answer_no_is_listed(video):
    """Whether a platform wants the answer "yes" is its policy, so a person decides; it is only pointed out."""
    (video.dir / "description.txt").write_text(
        f"{VOICE} I develop the tool shown here. Made by AI. https://example.org/code https://doi.org/10.5555/data")
    status, codes = video.check(PLAN.replace("ai_visuals = { used = false }", 'ai_visuals = { used = true, text = "Made by AI." }'))
    assert status == "PASS" and "R-20.answer_to_review" in codes
