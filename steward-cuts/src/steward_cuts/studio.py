"""A folder for videos that belong to no project: a story, a case, a description. Inside a Steward project, the project itself."""

from __future__ import annotations

import re
import sys
import uuid
from pathlib import Path

from steward.fsutil import safe_write
from steward.models import load_config

from . import MakerError

KINDS = ("story", "case", "description", "research")
NOTE = {
    "story": "An invented story: representation = \"fiction\" and a label such as \"A story\" in every scene.",
    "case": "A case. If it is about real people, change names and details, say so in the label, and use it only with permission.",
    "description": "A description. A scene that states a fact names its claim, and the claim names its source.",
    "research": "Research results: numbers by key from the results files, and a stage that a person confirms.",
}
HEAD = """# Video plan (schema steward.video/0.1). {note}
schema = "steward.video/0.1"
purpose = "public-communication"
audience = "public"
{content}language = "en"
duration_s = 30                     # the voice decides the exact length
duration_tolerance_s = 10
"""
TAIL = """
[disclosures]
altered_content_answer = "no"       # "yes" when something realistic was changed or made up and looks real
ai_voice = { used = true, text = "The voice is AI-generated." }
ai_visuals = { used = false }
own_interest = { used = false }

[[outputs]]
file = "final-9x16.mp4"
format = "9:16"
size = [1080, 1920]
fps = 30
captions = "final.srt"
loudness_lufs = -16
"""


def default() -> Path:
    return Path.home() / ("Movies" if sys.platform == "darwin" else "Videos") / "Steward Cuts"


def open_folder(folder: Path) -> None:
    """A folder of videos needs one small steward.toml. An existing one stays as it is."""
    if (folder / "steward.toml").exists():
        return
    folder.mkdir(parents=True, exist_ok=True)
    safe_write(folder, "steward.toml", (f'# The folder of Steward Cuts, part of Bio-STEWARD. Everything in videos/ stays on this computer.\n[steward]\nschema = "steward.toml/0.2"\n'
                                        f'repo_id = "{uuid.uuid4()}"\nproject = "steward-cuts"\nprofile = "exploratory"\nconstitution = "2"\n').encode())


def new(folder: Path, name: str, kind: str, head: str | None = None) -> str:
    """Adds [video.NAME] and its plan. Gives the plan's path."""
    from steward.init import video_block

    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name):
        raise MakerError("a video's name has small letters, digits, - and _ only, such as lost-letter")
    if kind not in KINDS:
        raise MakerError(f"kind is one of {', '.join(KINDS)}")
    open_folder(folder)
    try:
        cfg = load_config(folder)
    except (ValueError, OSError) as e:
        raise MakerError(f"{folder / 'steward.toml'} is not valid; run `steward check config`") from e
    if name in cfg.video:
        raise MakerError(f"there is a video {name!r} already")
    if (folder / "videos" / name).exists():
        raise MakerError(f"videos/{name} exists already, but steward.toml does not name it")
    content = "" if kind == "research" else 'content = "general"                 # no results of your own, so no research stage\n'
    text = (folder / "steward.toml").read_text(encoding="utf-8")
    plan = f"videos/{name}/video.toml"
    safe_write(folder, plan, (head or HEAD.format(note=NOTE[kind], content=content) + TAIL).encode())
    safe_write(folder, f"videos/{name}/values.toml", b'schema = "steward.values/0.1"\n')
    safe_write(folder, "steward.toml", (text.rstrip("\n") + "\n" + video_block(name, None)).encode())
    return plan
