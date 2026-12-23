"""1.5.0 slice 5: SRT and WebVTT captions against the script, R-30 (RELEASE_v1.5.0_SPEC section 5). Synthetic only."""

import json

import pytest

from conftest import append

HEAD = '''schema = "steward.video/0.1"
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
no_claims_reason = "x"
narration = """
The held-out score is {v:auroc|ninety-one percent}. It does not
prove a cause, and we don't claim one."""

[[outputs]]
file = "a.mp4"
format = "16:9"
size = [1920, 1080]
fps = 30
captions = "NAME"
'''
SRT = '''1
00:00:00,000 --> 00:00:04,000
The held-out score is <i>91%</i>.

2
00:00:04,000 --> 00:00:09,500
It does not prove a cause,
and we do not claim one.
'''
VTT = '''WEBVTT - demo

NOTE a comment
over two lines

STYLE
::cue { color: white }

first
00:00.000 --> 00:04.000 align:start
<v Narrator>The held-out score is ninety-one percent.

00:04.000 --> 00:00:09.500
[music] It does not prove a cause, and we don't claim one.
'''


@pytest.fixture
def check(cli, example):
    append(example, "steward.toml", '\n[video.demo]\ndir = "videos/demo"\n')
    d = example / "videos/demo"
    d.mkdir(parents=True)
    (d / "r.json").write_text('{"auroc": 0.914}')
    (d / "values.toml").write_text('schema = "steward.values/0.1"\n[values.auroc]\nsource = "videos/demo/r.json"\n'
                                   'pointer = "/auroc"\nformat = "{:.2f}"\n')

    def run(text, name="final.srt", head=HEAD):
        (d / "video.toml").write_text(head.replace("NAME", name), encoding="utf-8")
        if text is not None:
            (d / name).write_bytes(text if isinstance(text, bytes) else text.encode())
        rep = json.loads(cli("check", "--rule", "R-30", "--format", "json", "--repo", example)[1])["verdict"]
        r, = [r for r in rep["results"] if r["rule"] == "R-30"]
        return r["status"], {x.get("code") for x in r["details"]}
    return run


def test_v150_captions_captions_match_srt(check):
    assert check(SRT)[0] == "PASS"
    assert check(SRT.replace("91%", "0.91"))[0] == "PASS"  # the shown form
    assert check(b"\xef\xbb\xbf" + SRT.replace("\n", "\r\n").encode())[0] == "PASS"


def test_v150_captions_captions_match_vtt(check):
    assert check(VTT, "final.vtt")[0] == "PASS"


@pytest.mark.parametrize("old,new,code", [
    ("00:00:04,000 --> 00:00:09,500", "00:00:03,900 --> 00:00:09,500", "R-30.overlap"),
    ("00:00:04,000 --> 00:00:09,500", "00:00:04,000 --> 00:00:03,000", "R-30.times"),
    ("00:00:09,500", "00:00:11,500", "R-30.past_end"), ("00:00:09,500", "00:61:09,500", "R-30.parse"),
    ("91%", "19%", "R-30.number_differs"), ("91%", "high", "R-30.number_differs"), ("one.", "one of 12.", "R-30.number_differs"),
    ("does not prove", "does prove", "R-30.negation_differs"), ("we do not claim", "we claim", "R-30.negation_differs"),
    ("The held-out", "Not the held-out", "R-30.negation_differs"), (" --> ", " -> ", "R-30.parse"),
])
def test_v150_captions_fail(check, old, new, code):
    assert old in SRT
    status, codes = check(SRT.replace(old, new))
    assert status == "FAIL" and code in codes


@pytest.mark.parametrize("data", [b"", b"hello", b"\xff\xfe\x00bad", VTT.encode()])
def test_v150_captions_that_do_not_parse(check, data):
    status, codes = check(data)
    assert status == "FAIL" and "R-30.parse" in codes


def test_v150_captions_caption_words_differ(check):
    status, codes = check(SRT.replace("prove a cause", "show a cause"))
    assert status == "INCOMPLETE" and "R-30.words_differ" in codes
    status, codes = check(SRT.split("\n\n")[0] + "\n")  # half the script: its "not" is missing
    assert status == "FAIL" and "R-30.negation_differs" in codes


def test_v150_captions_missing_and_not_declared(check):
    status, codes = check(None)
    assert status == "INCOMPLETE" and "R-30.missing" in codes
    assert check(None, head=HEAD.replace('captions = "NAME"\n', ""))[0] == "NOT_APPLICABLE"


def test_v150_captions_length_unknown(check):
    status, codes = check(SRT, head=HEAD.replace("duration_s = 10\n", 'duration_s = "unknown"\n'))
    assert status == "UNKNOWN" and "R-30.length_unknown" in codes


def test_v150_captions_a_value_that_cannot_be_computed_is_not_compared(check):
    status, codes = check(SRT, head=HEAD.replace("{v:auroc|ninety-one percent}", "{v:gone}"))
    assert status == "UNKNOWN" and "R-30.script_unresolved" in codes


def test_v150_captions_other_language(check):
    head = HEAD.replace("duration_s = 10\n", 'duration_s = 10\nlanguage = "de"\n').replace(
        "It does not\nprove a cause, and we don't claim one.", "Das ist kein Beweis.").replace("ninety-one percent", "91 %")
    text = SRT.replace("It does not prove a cause,\nand we do not claim one.", "Das ist ein Beweis.")
    status, codes = check(text, head=head)
    assert status == "INCOMPLETE" and {"R-30.words_differ", "R-30.negations_not_read"} <= codes
