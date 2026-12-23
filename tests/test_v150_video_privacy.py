"""1.5.0 slice 1: private video work never reaches a public export or a distribution (RELEASE_v1.5.0_SPEC section 7).
Written before the code. Every planted file is synthetic."""

import io
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from steward import publish as pb
from steward import release
from steward.models import load_config

from conftest import REPO

sys.path.insert(0, str(REPO / "tools"))

PLAN = 'schema = "steward.video/0.1"\n'
CONFIG = '\n[publish]\nremote = "https://example.org/public.git"\nauthor = "Me <me@example.org>"\n'
VIDEO = '\n[video.demo]\ndir = "media/demo"\n'


def git(root, *a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false",
                    "-c", "core.excludesFile=/dev/null", *a], cwd=root, check=True, capture_output=True)


def put(root, rel, data="x\n"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode())


@pytest.fixture
def project(cli, tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    cli("init", "--repo", root)
    git(root, "init", "-q")
    put(root, "README.md", "hello\n")

    def commit(config, files):
        toml = root / "steward.toml"
        toml.write_text(toml.read_text() + config)
        for rel, data in files.items():
            put(root, rel, data)
        git(root, "add", "-A", "-f")
        git(root, "commit", "-qm", "x")
        cfg = load_config(root)
        files_out = pb.export(root, "HEAD", pb.settings(cfg), pb.private_paths(cfg))
        return cfg, files_out, pb.scan_export(root, cfg, files_out, pb.settings(cfg))
    return root, commit


def test_a_configured_video_folder_is_private_by_default(project):
    _, commit = project
    _, files, findings = commit(CONFIG + VIDEO, {"media/demo/video.toml": PLAN, "media/demo/storyboard.md": "s\n",
                                                 "media/demo/audio/take1.txt": "s\n"})
    assert "README.md" in files and not [f for f in files if f.startswith("media/demo/")] and not findings


@pytest.mark.parametrize("dir_,path", [("./media/demo", "media/demo/a.txt"), ("media//demo/", "media/demo/a.txt"),
                                       ("media/a[1]", "media/a[1]/a.txt"), ("Media/Demo", "media/demo/a.txt")])
def test_the_folder_is_private_however_it_is_written(project, dir_, path):
    _, commit = project
    _, files, _ = commit(CONFIG + f'\n[video.demo]\ndir = "{dir_}"\n', {path: "s\n"})
    assert path not in files


@pytest.mark.parametrize("dir_", [".", "./", "../x", "/x"])
def test_the_folder_must_be_one_of_its_own(dir_):
    from pydantic import ValidationError

    from steward.models import VideoSection
    with pytest.raises(ValidationError):
        VideoSection.model_validate({"dir": dir_})


@pytest.mark.parametrize("rel,data", [("notes/plan.toml", PLAN), ("notes/media.json", '{"schema": "steward.video_media/0.1"}'),
                                      ("notes/review.toml", 'schema="steward.video_review/0.1"\n'),
                                      ("notes/late.json", '{"outputs": [], "schema": "steward.video_media/0.1"}'),
                                      ("notes/broken.toml", PLAN + "x = = 1\n")])
def test_a_stray_video_record_refuses_the_publish(project, rel, data):
    _, commit = project
    _, _, findings = commit(CONFIG, {rel: data})
    assert any(rel in f and "video record" in f for f in findings), findings


def test_a_named_public_example_may_be_published(project):
    _, commit = project
    _, files, findings = commit(CONFIG + 'video_public = ["media/demo/**"]\n' + VIDEO,
                                {"media/demo/video.toml": PLAN})
    assert "media/demo/video.toml" in files and not findings


def test_subtitles_of_a_project_without_a_video_are_published_as_before(project):
    _, commit = project
    _, files, findings = commit(CONFIG, {"videos/lecture.srt": "1\n00:00:00,000 --> 00:00:01,000\nHi\n"})
    assert "videos/lecture.srt" in files and not findings


@pytest.mark.parametrize("kind", ["sdist", "wheel"])
def test_the_release_audit_refuses_private_video_files(project, tmp_path, kind):
    root, commit = project
    cfg, _, _ = commit(CONFIG + VIDEO, {"media/demo/video.toml": PLAN})
    dist = tmp_path / "dist"
    dist.mkdir()
    planted = {"media/demo/notes.txt": b"x", "pkg/other.toml": PLAN.encode(), "pkg/fine.toml": b"a = 1\n"}
    if kind == "wheel":
        with zipfile.ZipFile(dist / "p-1-py3-none-any.whl", "w") as z:
            for rel, data in planted.items():
                z.writestr(rel, data)
    else:
        with tarfile.open(dist / "p-1.tar.gz", "w:gz") as t:
            for rel, data in planted.items():
                info = tarfile.TarInfo("p-1/" + rel)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
    hit = {f["member"] for f in release.audit_for(root, cfg, dist)["findings"] if f["code"] == "video_private"}
    assert hit == {"media/demo/notes.txt", "pkg/other.toml"}


# ---------------------------------------------------------------- this repository, stricter
PRODUCTION = ["videos/x/anything.txt", "docs/videos/x/notes.md", "examples/x/video.toml", "docs/final.mp4", "docs/voice.wav",
              "examples/x/final.srt", "docs/final.vtt", "docs/x-storyboard.md", "docs/thumbnail-1.png",
              "examples/x/render-manifest.json", "docs/director-prompt.md", "examples/x/narration.txt",
              "examples/x/media.json", "docs/voiceover-script.md", "examples/x/script.md", "examples/x/description.txt"]


@pytest.mark.parametrize("rel", PRODUCTION)
def test_the_repository_check_names_each_kind_of_production_output(rel):
    import video_privacy_check as vp

    assert vp.findings({rel: b"x"}, allow=[]) and not vp.findings({rel: b"x"}, allow=[rel])


def test_a_private_term_is_caught_anywhere():
    import video_privacy_check as vp

    assert vp.findings({"docs/a.md": b"the Zebra Working Title film"}, allow=[], terms=["zebra working title"])
    assert vp.findings({"docs/zebra working title.md": b""}, allow=[], terms=["zebra working title"])


def test_the_public_export_of_this_repository_is_clean_and_a_planted_file_is_caught(tmp_path):
    if not (REPO / "steward.toml").is_file():
        pytest.skip("a public clone: what is here is what is published")
    import video_privacy_check as vp

    cfg = load_config(REPO)
    files = pb.export(REPO, "HEAD", pb.settings(cfg), pb.private_paths(cfg))
    assert vp.findings(files) == []
    pub, private = pb.settings(cfg), pb.private_paths(cfg)
    for rel in ("development/videos/a/video.toml", "videos/a/script.md", "docs/videos/a/captions.srt",
                "examples/videos/a/final.txt"):
        assert not pb._public(rel, pub, private), rel
    assert vp.findings({**files, "examples/x/video.toml": PLAN.encode()})


def test_the_blank_plan_of_this_repository_may_be_published_and_shipped():
    if not (REPO / "steward.toml").is_file():
        pytest.skip("a public clone has no publishing configuration")
    from steward.video import is_private, is_record

    cfg, data = load_config(REPO), (REPO / "templates/video/video.toml").read_bytes()
    assert is_record("templates/video/video.toml", data)
    for rel in ("templates/video/video.toml", "steward/_bundled/templates/video/video.toml"):
        assert not is_private(cfg, rel, data), rel
    files = {"templates/video/video.toml": data}
    assert pb.scan_export(REPO, cfg, files, pb.settings(cfg)) == []


def test_an_audit_without_any_configuration_is_as_before(project, tmp_path):
    root, _ = project
    dist = tmp_path / "dist"
    dist.mkdir()
    with zipfile.ZipFile(dist / "p-1-py3-none-any.whl", "w") as z:
        z.writestr("pkg/plan.toml", PLAN)
    assert not [f for f in release.audit_for(root, load_config(root), dist)["findings"] if f["code"] == "video_private"]


def test_a_missing_word_list_is_not_a_clean_scan(monkeypatch, tmp_path):
    import video_privacy_check as vp

    monkeypatch.setattr(vp, "ROOT", tmp_path)
    assert vp.private_terms(tmp_path / "none.txt") == []
    (tmp_path / "steward.toml").write_text("")
    with pytest.raises(SystemExit, match="missing"):
        vp.private_terms(tmp_path / "none.txt")


def test_the_source_archive_and_wheel_leave_production_files_out():
    """The build configuration keeps them out; tools/video_privacy_check.py --dist reads the built archives."""
    import tomllib

    hatch = tomllib.loads((REPO / "pyproject.toml").read_text())["tool"]["hatch"]["build"]["targets"]
    for glob in ("**/videos/**", "**/*.mp4", "**/*.wav", "**/*.srt", "**/*.vtt"):
        assert glob in hatch["sdist"]["exclude"], glob


def test_a_copy_of_a_private_file_refuses_the_publish(project):
    _, commit = project
    srt = "1\n00:00:00,000 --> 00:00:02,000\nA line nobody has published.\n"
    _, files, findings = commit(CONFIG + VIDEO, {"media/demo/video.toml": PLAN, "media/demo/final.srt": srt, "docs/copy.srt": srt, "docs/other.srt": srt + "\n"})
    assert "docs/copy.srt" in files and [f for f in findings if f.startswith("docs/copy.srt: a copy")] and not any("other" in f or "media/demo" in f for f in findings)
