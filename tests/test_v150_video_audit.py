"""1.5.0: regression tests for the findings of the independent review of 2026-12-22 (privacy, tools, public text)."""

import json
import os
import shutil
import subprocess
import sys
import tarfile
import tomllib
import unicodedata
import zipfile

import pytest

from conftest import REPO, append
from steward import publish as pb
from steward import release
from steward.models import load_config
from test_v150_video_example import NAME, finish
from test_v150_video_example import root as example_root  # noqa: F401  (a copy of the synthetic example)
from test_v150_video_privacy import CONFIG, PLAN, project  # noqa: F401

sys.path.insert(0, str(REPO / "tools"))
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def folder(root):
    return root / load_config(root).video[NAME].dir


# ---------------------------------------------------------------- H1: the public example is complete
def test_the_public_export_holds_every_file_of_the_example():
    if not (REPO / "steward.toml").is_file():
        pytest.skip("a public clone: what is here is what is published")
    cfg = load_config(REPO)
    files = pb.export(REPO, "HEAD", pb.settings(cfg), pb.private_paths(cfg))
    tracked = subprocess.run(["git", "ls-files", "examples/synthetic-video"], cwd=REPO, capture_output=True, text=True).stdout.split()
    assert len(tracked) >= 10 and set(tracked) <= set(files), set(tracked) - set(files)


def test_the_repository_check_reports_a_missing_example_file(monkeypatch, capsys):
    """CI runs it on the built source archive, whose exclusions once emptied the example."""
    import video_privacy_check as vp

    assert sorted(vp.EXAMPLE) == sorted(p.relative_to(REPO).as_posix() for p in (REPO / "examples/synthetic-video").rglob("*")
                                        if p.is_file() and ".steward" not in p.parts and p.suffix != ".mp4"
                                        and p.name not in ("media.json", "review.toml"))
    files = {f: b"" for f in vp.EXAMPLE[1:]}
    monkeypatch.setattr(release, "artifacts", lambda d: [d / "p-1.tar.gz"])
    monkeypatch.setattr(release, "members", lambda p: list(files.items()))
    monkeypatch.setattr(vp, "private_terms", lambda: [])
    assert vp.main(["--dist", "."]) == 1 and f"{vp.EXAMPLE[0]}: a file of the public example is missing" in capsys.readouterr().out


# ---------------------------------------------------------------- H2: archives that move or rename files
def _audit(root, commit, tmp_path, config, repo_files, members):
    cfg, _, _ = commit(config, repo_files)
    dist = tmp_path / "dist"
    dist.mkdir()
    with zipfile.ZipFile(dist / "p-1-py3-none-any.whl", "w") as z:
        for rel, data in members.items():
            z.writestr(rel, data)
    return {f["member"] for f in release.audit_for(root, cfg, dist)["findings"] if f["code"] == "video_private"}


def test_the_audit_finds_a_video_folder_that_the_build_moved_or_renamed(project, tmp_path):  # noqa: F811
    root, commit = project
    script = "The working script of an unreleased video.\n"
    hit = _audit(root, commit, tmp_path, CONFIG + '\n[video.demo]\ndir = "src/pkg/videos/demo"\n',
                 {"src/pkg/videos/demo/script.md": script, "src/pkg/videos/demo/other.md": "y", "README.md": "# p\n"},
                 {"pkg/videos/demo/other.md": "x", "pkg/data/renamed.md": script, "pkg/demo.py": "x = 1\n", "README.md": "# p\n"})
    assert hit == {"pkg/videos/demo/other.md", "pkg/data/renamed.md"}


def test_the_audit_tells_a_shared_logo_from_a_copied_script(project, tmp_path):  # noqa: F811
    root, commit = project
    text, logo, script = "MIT License, long enough to compare.\n", b"\x89PNG and some more bytes of a logo", "An unreleased working script.\n"
    hit = _audit(root, commit, tmp_path, CONFIG + '\n[video.demo]\ndir = "media/demo"\n',
                 {"media/demo/FONT-LICENSE.txt": text, "LICENSE": text, "media/demo/logo.png": logo, "assets/brand.png": logo,
                  "media/demo/script.md": script, "docs/script.md": script, "docs/teaser.md": script},
                 {"p-1.dist-info/LICENSE": text, "p/brand.png": logo, "p/script.md": script, "p/teaser.md": script})
    assert hit == {"p/script.md", "p/teaser.md"}


def test_the_audit_finds_a_large_render_and_reads_no_other_large_file(project, tmp_path, monkeypatch):  # noqa: F811
    root, commit = project
    film, other = b"f" * (3 << 20), b"o" * ((3 << 20) + 1)
    read = []
    each = release.each_member

    def spy(p):
        for name, size, opened in each(p):
            yield name, size, lambda name=name, opened=opened: (read.append(name), opened())[1]
    monkeypatch.setattr(release, "each_member", spy)
    hit = _audit(root, commit, tmp_path, CONFIG + '\n[video.demo]\ndir = "media/demo"\n', {"media/demo/final.mp4": film},
                 {"p/data/x.bin": film, "p/data/y.bin": other})
    assert hit == {"p/data/x.bin"} and read == ["p/data/x.bin"]


def test_the_audit_does_not_refuse_another_folder_with_the_same_last_names(project, tmp_path):  # noqa: F811
    root, commit = project
    hit = _audit(root, commit, tmp_path, CONFIG + '\n[video.demo]\ndir = "src/site/assets/video"\n', {"src/site/assets/video/notes.md": "x"},
                 {"p/vendor/assets/video/player.js": "x"})
    assert hit == set()


@pytest.mark.parametrize("rel", ["docs/howto.txt", "docs/page.qmd", "docs/guide.adoc", "paper/main.tex", "src/app.tsx"])
def test_documentation_may_quote_a_plan(rel):
    from steward.video import is_record

    assert not is_record(rel, b"How to start:\n" + PLAN.encode())


def test_the_audit_reads_a_large_video_record(project, tmp_path):  # noqa: F811
    root, commit = project
    big = PLAN + "# " + "x" * (1 << 20) + "\n"
    assert _audit(root, commit, tmp_path, CONFIG + '\n[video.demo]\ndir = "media/demo"\n', {"a.txt": "a"}, {"pkg/plan.toml": big}) == {"pkg/plan.toml"}


# ---------------------------------------------------------------- H3, M3: nobody's file is replaced
def test_package_and_values_never_replace_a_file_that_steward_did_not_write(cli, example_root):  # noqa: F811
    d = folder(example_root)
    npm = '{"name": "my-video", "dependencies": {"remotion": "4"}}'
    (d / "package.json").write_text(npm)
    cli("video", "package", NAME, "--write", "--repo", example_root)
    assert (d / "package.json").read_text() == npm
    (d / "values.json").write_text('{"mine": 1}')
    code, _, err = cli("video", "values", NAME, "--write", "--repo", example_root)
    assert code == 1 and "values.json" in err and (d / "values.json").read_text() == '{"mine": 1}'
    (d / "values.json").unlink()
    for _ in range(2):  # its own file may be written again
        assert cli("video", "values", NAME, "--write", "--repo", example_root)[0] == 0
    (d / "video-package.json").write_text('{"mine": 1}')
    code, _, err = cli("video", "package", NAME, "--write", "--repo", example_root)
    assert code == 1 and "video-package.json" in err and (d / "video-package.json").read_text() == '{"mine": 1}'


def test_the_claim_list_is_refreshed_after_the_description_was_edited(cli, example_root):  # noqa: F811
    d = folder(example_root)
    mine = (d / "description.txt").read_text()
    plan = (d / "video.toml").read_text()
    assert plan.count("Seedlings were taller") == 1
    (d / "video.toml").write_text(plan.replace("Seedlings were taller", "Seedlings looked taller"))
    code, out, err = cli("video", "package", NAME, "--write", "--repo", example_root)
    assert code == 0 and "description.txt" in out + err and "kept" in out + err
    assert "Seedlings looked taller" in (d / "claim-sources.md").read_text() and (d / "description.txt").read_text() == mine


# ---------------------------------------------------------------- H4, M2: what is measured
@pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg is not installed")
def test_a_playlist_is_not_a_finished_video_and_does_not_stop_the_others(cli, example_root):  # noqa: F811
    d = folder(example_root)
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=1", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", str(d / "real.mp4")], check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
    (d / "final-16x9.mp4").write_text("ffconcat version 1.0\nfile real.mp4\nduration 24\n")
    append(example_root, (d / "video.toml").relative_to(example_root).as_posix(),
           '\n[[outputs]]\nfile = "real.mp4"\nformat = "16:9"\nsize = [320, 180]\nfps = 30\n')
    code, out, err = cli("video", "measure", NAME, "--repo", example_root)
    assert code == 1 and "final-16x9.mp4" in err and "real.mp4: 320x180" in out
    assert set(json.loads((d / "media.json").read_text())["outputs"]) == {"real.mp4"}


@pytest.mark.parametrize("name", ["final.m3u8", "final.txt", "final.ffconcat", "final"])
def test_an_output_is_a_video_file(name):
    from pydantic import ValidationError

    from steward.video import Output

    with pytest.raises(ValidationError, match="mp4"):
        Output(file=name, format="16:9", size=[1920, 1080], fps=30)


# ---------------------------------------------------------------- M6, L1, L3, L4: spelling, links, records, wide globs
def test_the_folder_is_private_in_either_unicode_form(project):  # noqa: F811
    _, commit = project
    nfc, nfd = (unicodedata.normalize(f, "media/caf\u00e9") for f in ("NFC", "NFD"))
    _, files, _ = commit(CONFIG + f'\n[video.demo]\ndir = "{nfd}"\n', {f"{nfc}/script.md": "s\n"})
    assert "README.md" in files and not [f for f in files if "script" in f]


def test_a_linked_video_folder_is_refused(project, cli):  # noqa: F811
    root, commit = project
    (root / "real/link").mkdir(parents=True)
    (root / "media").mkdir(exist_ok=True)
    os.symlink("../real/link", root / "media/link")
    _, _, findings = commit(CONFIG + '\n[video.demo]\ndir = "media/link"\n', {"real/link/script.md": "s\n", "real/link/notes.txt": "s\n"})
    assert any("link" in f and "demo" in f for f in findings), findings
    (root / "real/link/video.toml").write_text(PLAN)
    for sub in ("measure", "review", "values", "package", "plan"):
        code, _, err = cli("video", sub, "demo", "--repo", root)
        assert code == 64 and "is a link" in err, (sub, code, err)


@pytest.mark.parametrize("rel,data", [("notes/plan.yaml", "schema: steward.video/0.1\n"), ("notes/plan.toml.bak", PLAN), ("notes/plan.txt", PLAN),
                                      ("notes/plan.jsonl", '{"schema": "steward.video/0.1"}\n')])
def test_a_video_record_under_another_name_refuses_the_publish(project, rel, data):  # noqa: F811
    _, commit = project
    assert any(rel in f and "video record" in f for f in commit(CONFIG, {rel: data})[2])


def test_wide_globs_do_not_open_the_review_and_the_claim_list(project):  # noqa: F811
    _, commit = project
    video = '\n[video.demo]\ndir = "media/demo"\n'
    planted = {"media/demo/final.srt": "s\n", "media/demo/review.toml": 'schema = "steward.video_review/0.1"\n', "media/demo/claim-sources.md": "s\n"}
    _, files, _ = commit(CONFIG + 'video_public = ["media/demo/**"]\n' + video, planted)
    assert {f for f in files if f.startswith("media/")} == {"media/demo/final.srt"}
    from types import SimpleNamespace

    from steward.video import is_public

    cfg = SimpleNamespace(publish=SimpleNamespace(video_public=["media/demo/review.toml"]))
    assert is_public(cfg, "media/demo/review.toml") and not is_public(cfg, "media/demo/claim-sources.md")


# ---------------------------------------------------------------- M1: this repository's own check
@pytest.mark.parametrize("rel", [
    "docs/assets/lab-short-script.md", "docs/assets/prompts.md", "docs/assets/titles.txt", "docs/assets/claim-sources.md", "docs/assets/captions.json",
    "docs/assets/story-board.md", "docs/assets/storyboards/scene1.md", "docs/assets/thumbnails/a.svg", "docs/assets/video/ideas.md",
    "docs/assets/subs.sbv", "docs/assets/voice.opus", "docs/assets/cover.psd", "docs/assets/video.toml.bak", "docs/assets/plan.video.yaml",
    "examples/biology-geo/teaser-script.md", "skills/video-planning/my-first-script.md", "examples/synthetic-video/pilot2/script.md",
    "examples/synthetic-video/pilot2/video.toml", "templates/video/pilot-plan.toml", "templates/video/final.mp4", "docs/preview.gif",
    "steward/_bundled/skills/video-planning/notes.md", "plugin/skills/video-review/notes.md"])
def test_the_repository_check_finds_production_files_by_folder_kind_and_name(rel):
    import video_privacy_check as vp

    assert vp.findings({rel: b"x"}, terms=[]), rel


def test_publishing_itself_reads_the_private_video_words():
    if not (REPO / "steward.toml").is_file():
        pytest.skip("a public clone has no publishing configuration")
    import video_privacy_check as vp

    cfg = load_config(REPO)
    word = vp.private_terms()[0]
    assert pb.scan_export(REPO, cfg, {"docs/a.md": f"about {word} here\n".encode()}, pb.settings(cfg))


# ---------------------------------------------------------------- M4, M5: a newcomer's first number
def test_init_video_scaffolds_a_values_registry_that_works(cli, tmp_path):
    assert cli("init", "--video", "demo", "--repo", tmp_path)[0] == 0
    p = tmp_path / "videos/demo/values.toml"
    from steward.values import ValuesFile

    assert ValuesFile.model_validate(tomllib.loads(p.read_text())).values == {}
    p.write_text(p.read_text().replace("# [values.auroc]", "[values.auroc]").replace("# source ", "source ").replace("# pointer", "pointer"))
    assert "auroc" in ValuesFile.model_validate(tomllib.loads(p.read_text())).values
    assert "values.toml" in (REPO / "docs/guides/video.md").read_text()
    first = (REPO / "docs/quickstart-video.md").read_text().split("```bash\n")[1].splitlines()[0]
    assert "--skills" in first
