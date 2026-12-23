"""1.5.0 slice 6: `video measure`, render provenance and R-97 (RELEASE_v1.5.0_SPEC sections 3 and 5). The media tools are
small stand-in programs, except in one test that runs when FFmpeg is installed."""

import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import append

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
no_claims_reason = "x"

[[outputs]]
file = "a.mp4"
format = "16:9"
size = [1920, 1080]
fps = 30
captions = "a.srt"
loudness_lufs = -14
'''


@pytest.fixture
def video(cli, example, tmp_path, monkeypatch):
    append(example, "steward.toml", '\n[video.demo]\ndir = "videos/demo"\n')
    d = example / "videos/demo"
    d.mkdir(parents=True)
    (d / "r.json").write_text('{"auroc": 0.91}')
    (d / "values.toml").write_text('schema = "steward.values/0.1"\n[values.auroc]\nsource = "videos/demo/r.json"\npointer = "/auroc"\n')
    (d / "video.toml").write_text(PLAN)
    (d / "a.srt").write_text("1\n00:00:00,000 --> 00:00:04,000\nThe score is 0.91.\n")
    (d / "a.mp4").write_bytes(b"one")
    tools = tmp_path / "tools"
    tools.mkdir()
    log = tmp_path / "calls"

    class V:
        dir, calls = d, log

        def tool(self, name, body):
            p = tools / name
            p.write_text(f"#!{sys.executable}\nimport sys\nopen({str(log)!r}, 'a').write({name!r} + ' ' + ' '.join(sys.argv[1:]) + '\\n')\n"
                         f"if '-version' in sys.argv:\n    print('{name} version 9.9-test Copyright'); sys.exit()\n{body}\n")
            p.chmod(0o755)

        def media(self, width=1920, height=1080, fps="30/1", duration="10.2", audio=True, loud="-14.3"):
            streams = [{"codec_type": "video", "width": width, "height": height, "avg_frame_rate": fps, "disposition": {"attached_pic": 0}}]
            streams += [{"codec_type": "audio"}] if audio else []
            self.tool("ffprobe", f"print({json.dumps(json.dumps({'streams': streams, 'format': {'duration': duration}}))})")
            self.tool("ffmpeg", f"print('Summary:\\n  Integrated loudness:\\n    I:         {loud} LUFS', file=sys.stderr)")

        def measure(self, *a):
            return cli("video", "measure", "demo", *a, "--repo", example)

        def check(self, *a):
            rep = json.loads(cli("check", "--rule", "R-97", *a, "--format", "json", "--repo", example)[1])["verdict"]
            r, = [r for r in rep["results"] if r["rule"] == "R-97"]
            return r["status"], {x.get("code") for x in r["details"]}, json.dumps(r["details"])

        def edit(self, old, new, name="video.toml"):
            t = (d / name).read_text()
            assert old in t
            (d / name).write_text(t.replace(old, new))
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}/usr/bin{os.pathsep}/bin")
    v = V()
    v.media()
    return v


def test_v150_media_media_matches_record(video):
    assert video.check()[0] == "INCOMPLETE"  # not measured
    code, out, err = video.measure()
    assert code == 0, err
    rec = json.loads((video.dir / "media.json").read_text())
    row = rec["outputs"]["a.mp4"]
    assert rec["schema"] == "steward.video_media/0.1" and row["measured"] == {
        "width": 1920, "height": 1080, "fps": 30.0, "duration_s": 10.2, "audio": True, "loudness_lufs": -14.3}
    assert row["tools"] == {"ffprobe": "9.9-test", "ffmpeg": "9.9-test"} and set(row["inputs"]) == {"script", "values", "captions"}
    status, _, _ = video.check()
    assert status == "PASS"


def test_v150_media_check_never_starts_a_tool(video):
    video.measure()
    video.calls.unlink()
    for _ in range(2):
        video.check()
    assert not video.calls.exists()


def test_v150_media_tools_may_not_use_the_network(video):
    video.measure()
    runs = [x for x in video.calls.read_text().splitlines() if "-version" not in x]
    assert len(runs) == 2 and all("-protocol_whitelist file,pipe" in x for x in runs)


@pytest.mark.parametrize("media,code", [(dict(width=1080, height=1920), "size_differs"), (dict(fps="24/1"), "fps_differs"),
                                        (dict(duration="12.0"), "duration_differs"), (dict(audio=False), "audio_differs"),
                                        (dict(loud="-20.0"), "loudness_differs")])
def test_v150_media_frame_size_differs(video, media, code):
    video.media(**media)
    assert video.measure()[0] == 0
    status, codes, _ = video.check()
    assert status == "FAIL" and f"R-97.{code}" in codes


def test_v150_media_ntsc_rates(video):
    video.edit("fps = 30", "fps = 29.97")
    video.media(fps="30000/1001")
    video.measure()
    assert video.check()[0] == "PASS"


def test_v150_media_record_for_old_file(video):
    video.measure()
    (video.dir / "a.mp4").write_bytes(b"two")
    status, codes, _ = video.check()
    assert status == "FAIL" and "R-97.other_file" in codes
    assert video.measure()[0] == 0 and video.check()[0] == "PASS"  # a new render is measured afresh


@pytest.mark.parametrize("name,old,new,what", [
    ("video.toml", "The score is", "Our score is", "script"), ("video.toml", "end_s = 9", "end_s = 8", "script"),
    ("video.toml", "fps = 30", "fps = 30.001", "script"), ("r.json", "0.91", "0.92", "values"), ("a.srt", "score", "Score", "captions")])
def test_v150_media_changed_after_render(video, name, old, new, what):
    video.measure()
    video.edit(old, new, name)
    status, codes, text = video.check()
    assert status == "FAIL" and "R-97.stale_render" in codes and what in text


def test_v150_media_changes_that_do_not_touch_the_render(video):
    video.measure()
    video.edit('purpose = "public-communication"', 'purpose = "outreach"')
    video.edit('no_claims_reason = "x"', 'no_claims_reason = "It states no result."')
    video.edit('id = "s1"', 'id = "opening"')
    assert video.check()[0] == "PASS"


def test_v150_media_measure_refuses_to_hide_a_stale_render(video):
    video.measure()
    before = (video.dir / "media.json").read_text()
    video.edit("The score is", "Our score is")
    code, _, err = video.measure()
    assert code == 1 and "a.mp4" in err and "script" in err and (video.dir / "media.json").read_text() == before
    assert video.measure("--inputs-unaffected", "  ")[0] == 64
    assert video.measure("--inputs-unaffected", "A comment only")[0] == 0
    status, codes, text = video.check()
    assert status == "PASS" and "R-97.inputs_unaffected" in codes and "A comment only" in text
    assert video.measure()[0] == 0 and "A comment only" in video.check()[2]  # measuring again keeps the reason


def test_v150_media_captions_made_after_the_render(video):
    data = (video.dir / "a.srt").read_text()
    (video.dir / "a.srt").unlink()
    video.measure()
    assert video.check()[0] == "PASS"  # the missing file is R-30's
    (video.dir / "a.srt").write_text(data)
    status, codes, _ = video.check()
    assert status == "INCOMPLETE" and "R-97.captions_not_recorded" in codes
    assert video.measure()[0] == 0 and video.check()[0] == "PASS"


def test_v150_media_file_absent(video):
    (video.dir / "a.mp4").unlink()
    status, codes, _ = video.check()
    assert status == "INCOMPLETE" and "R-97.not_rendered" in codes
    assert video.measure()[0] == 1
    (video.dir / "a.mp4").write_bytes(b"one")
    video.measure()
    (video.dir / "a.mp4").unlink()
    status, codes, _ = video.check()
    assert status == "UNKNOWN" and "R-97.file_absent" in codes


def test_v150_media_ffprobe_missing(video, monkeypatch, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    code, _, err = video.measure()
    assert code == 69 and "FFmpeg" in err and not (video.dir / "media.json").exists()
    status, codes, _ = video.check()
    assert status == "UNKNOWN" and "R-97.tool_missing" in codes


def test_v150_media_loudness_missing(video):
    video.tool("ffmpeg", "sys.exit(1)")
    assert video.measure()[0] == 0
    status, codes, _ = video.check()
    assert status == "UNKNOWN" and "R-97.loudness_missing" in codes
    video.edit("loudness_lufs = -14\n", "")
    (video.dir / "a.mp4").write_bytes(b"two")
    video.measure()
    assert video.check()[0] == "PASS"  # not requested, so not assessed


@pytest.mark.parametrize("body", ["sys.exit(1)", "print('no json')", "print('{\"streams\": [], \"format\": {}}')"])
def test_v150_media_a_file_that_is_not_a_video(video, body):
    video.tool("ffprobe", body)
    assert video.measure()[0] == 1 and not (video.dir / "media.json").exists()


def test_v150_media_broken_record_and_no_output(video):
    (video.dir / "media.json").write_text("{")
    status, codes, _ = video.check()
    assert status == "FAIL" and "R-97.record_invalid" in codes
    assert video.measure()[0] == 1 and (video.dir / "media.json").read_text() == "{"
    (video.dir / "media.json").unlink()
    (video.dir / "video.toml").write_text(PLAN.split("[[outputs]]")[0])
    status, codes, _ = video.check()
    assert status == "INCOMPLETE" and "R-97.no_output" in codes


def test_v150_media_value_that_cannot_be_computed(video):
    (video.dir / "r.json").unlink()
    code, _, err = video.measure()
    assert code == 1 and "auroc" in err


REAL = shutil.which("ffmpeg"), shutil.which("ffprobe")


@pytest.mark.skipif(not all(REAL), reason="FFmpeg is not installed")
def test_v150_media_with_the_real_tools(video, monkeypatch):
    monkeypatch.setenv("PATH", os.path.dirname(REAL[0]) + os.pathsep + "/usr/bin:/bin")
    subprocess.run([REAL[0], "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30", "-f", "lavfi", "-i",
                    "sine=frequency=440", "-t", "2", "-pix_fmt", "yuv420p", str(video.dir / "a.mp4")], check=True)
    video.edit("size = [1920, 1080]", "size = [320, 180]")
    video.edit("duration_s = 10\n", "duration_s = 2\n")
    video.edit("loudness_lufs = -14", "loudness_lufs = -21.8")
    code, _, err = video.measure()
    assert code == 0, err
    assert video.check()[0] == "PASS", video.check()
