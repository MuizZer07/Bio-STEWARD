"""Private video work stays out of what this repository publishes (1.5.0; stricter than the rule for every project).

    python tools/video_privacy_check.py                  # the public export of HEAD
    python tools/video_privacy_check.py --dist DIR       # the wheels and source archives in DIR

Everything about a video is private: ideas, titles, scripts, prompts, pictures, audio, captions, manifests, reviews.
ALLOW names, file by file, the synthetic example and the templates that are public by decision. The private words are in
development/videos/private-terms.txt (one a line), which is itself never published; a hit never prints the word.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

TERMS = ROOT / "development" / "videos" / "private-terms.txt"
_B = "steward/_bundled/"
_EX = "examples/synthetic-video/"
EXAMPLE = [_EX + n for n in (".gitignore", "README.md", "steward.toml", "results/heights.json")] + [
    _EX + "seedling-light/" + n for n in ("video.toml", "values.toml", "final.srt", "description.txt", "end-screen.txt",
                                          "claim-sources.md", "video-package.json")]
_MAKER = ["steward-cuts/example/" + n for n in (".gitignore", "steward.toml", "results/heights.json", "seedling/video.toml", "seedling/values.toml",
                                              "seedling/look.toml", "seedling/plants.py", "seedling/description.txt")]
_TEXTS = ["templates/video/video.toml", "templates/video/values.toml"] + [f"skills/{s}/SKILL.md" for s in
    ("video-planning", "video-review", "steward-cuts", "video-ideas")]
_TRIAL = ["tools/token_trial/tasks/*/prompt.md"]  # the prompts of the published token trial
ALLOW = _TRIAL + _MAKER + EXAMPLE + _TEXTS + [_B + t for t in _TEXTS] + [f"plugin/{t}" for t in _TEXTS if t.startswith("skills/")]
# folders that only a video production has, and the kit's own folders, where every file is named above
FOLDERS = re.compile(r"^(videos?|story[-_ ]?boards?|thumbnails?|voice[-_ ]?overs?|captions|subtitles|footage|"
                     r"video-planning|video-review|video-ideas|synthetic-video)$", re.I)
MEDIA = (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".aiff",
         ".opus", ".wma", ".gif", ".srt", ".vtt", ".ass", ".ssa", ".sbv", ".ttml", ".psd", ".prproj", ".aep", ".drp",
         ".fcpxml", ".kdenlive", ".blend")
NAMES = re.compile(r"story[-_ ]?board|thumbnail|claim[-_ ]?sources|(^|[-_ .])(script|prompts?|titles?|teaser)\.(md|txt|docx?|rtf|yaml|yml|json)$|"
                   r"(^|[-_ .])video\.(toml|ya?ml|json)|narration|voice[-_ ]?over|director[-_ ]?prompt|render[-_ ]?manifest|"
                   r"end[-_ ]?screen|shot[-_ ]?list|resolved[-_ ]?values|^video[-_]?(review|prompt|script)|"
                   r"^(description|captions?)\.(md|txt|json)$|^media\.json$", re.I)


def private_terms(path: Path = TERMS) -> list[str]:
    if not path.is_file():  # a public clone has no list; here a missing list is not a clean scan
        if (ROOT / "steward.toml").is_file():
            raise SystemExit(f"{path.relative_to(ROOT)}: missing, so private words cannot be checked")
        print("private words: not checked (their list is not in a public clone)")
        return []
    return [s for line in path.read_text(encoding="utf-8").splitlines() if (s := line.strip()) and not s.startswith("#")]


def findings(files: dict[str, bytes | None], allow: list[str] = ALLOW, terms: list[str] | None = None) -> list[str]:
    from steward.fsutil import glob_match
    from steward.video import is_record

    words = [re.compile(rf"(?<!\w){re.escape(t)}(?!\w)", re.I) for t in (private_terms() if terms is None else terms)]
    out = []
    for rel, data in sorted(files.items()):
        text = (data or b"").decode("utf-8", errors="replace")
        if any(w.search(rel) for w in words):
            out.append("(a file whose path holds a private video term)")
            continue
        if any(w.search(text) for w in words):
            out.append(f"{rel}: holds a private video term")
        if any(glob_match(rel, g) for g in allow):
            continue
        name = rel.rsplit("/", 1)[-1]
        if any(FOLDERS.match(part) for part in rel.split("/")[:-1]):
            out.append(f"{rel}: a file of a video folder")
        elif name.lower().endswith(MEDIA):
            out.append(f"{rel}: video, audio, captions or an editing project")
        elif not name.endswith(".py") and NAMES.search(name):
            out.append(f"{rel}: named like a video production file")
        elif is_record(rel, data):
            out.append(f"{rel}: a video record")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dist", type=Path)
    a = ap.parse_args(argv)
    if a.dist:
        from steward import release

        found = [(p.name, dict(release.members(p))) for p in release.artifacts(a.dist)]
        if not found:
            print(f"{a.dist}: no wheel or source archive to read")
            return 1
    else:
        from steward import publish as pb
        from steward.models import load_config

        cfg = load_config(ROOT)
        found = [("public export of HEAD", pb.export(ROOT, "HEAD", pb.settings(cfg), pb.private_paths(cfg)))]
    bad = 0
    for what, files in found:
        maker = what.startswith("bio_steward_cuts-")  # the video maker's own archive starts at steward-cuts/
        if maker:
            files = {f"steward-cuts/{rel}": data for rel, data in files.items()}
        hits = findings(files)
        if not what.endswith(".whl"):  # an example is public: all of it, or a reader gets a broken one
            hits += [f"{rel}: a file of the public example is missing" for rel in (_MAKER if maker else EXAMPLE) if rel not in files]
        bad += len(hits)
        print(f"{what}: {len(files)} files, {len(hits)} finding(s)")
        for h in hits:
            print("  " + h)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
