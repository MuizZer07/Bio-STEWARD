"""look.toml: how each scene is drawn. It holds no words for the picture: those are in the plan's `on_screen`."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, ValidationError, field_validator, model_validator
from steward.fsutil import escapes_root
from steward.models import Strict, format_errors

from . import MakerError
from .words import NUMBER_WORDS

CARDS = ("title", "numbers", "bars", "grid", "document", "reference", "checklist", "end", "drawing", "custom")
Hex = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]


def _local(v: str | None) -> str | None:
    if v is not None and escapes_root(v):
        raise ValueError(f"{v!r} must be a relative path inside the video's folder")
    return v


class SceneLook(Strict):
    id: str
    card: Literal["title", "numbers", "bars", "grid", "document", "reference", "checklist", "end", "drawing", "custom"] = "title"
    tag: str | None = None               # one of the scene's on_screen texts, drawn in the pill
    mark: list[str] = Field(default_factory=list)  # what the reveal highlights
    limit: str | None = None             # bars: the name of the item drawn as a line
    sign: Literal["cross", "check", "dot"] = "check"         # checklist
    stamp: Literal["check", "cross", "logo", "none"] | None = None  # appears on the card at the reveal
    tone: Literal["good", "bad", "plain"] = "good"           # the colour of the reveal
    reveal_sentence: Annotated[int, Field(ge=1)] | None = None  # a quiz reveals at its answer
    second_heading: bool | None = None   # the second on_screen text replaces the first at the reveal; a quiz: yes
    file: str | None = None              # drawing: a .json file of shapes; custom: a .py file, which is code
    full: bool = False                   # drawing, custom: the drawing fills the picture, behind the heading and the captions
    min_s: Annotated[float, Field(gt=0, le=120)] | None = None

    _file = field_validator("file")(_local)

    @property
    def kind_reveals(self) -> bool:
        return self.reveal_sentence is not None

    @model_validator(mode="after")
    def _fits(self) -> "SceneLook":
        ending = {"custom": ".py", "drawing": ".json"}.get(self.card)
        if (ending is not None) != (self.file is not None):
            raise ValueError("file goes with card = \"drawing\" (.json) or \"custom\" (.py)")
        if self.file and not self.file.endswith(str(ending)):
            raise ValueError(f"file must be a {ending} file")
        if self.full and not ending:
            raise ValueError("full goes with card = \"drawing\" or \"custom\"")
        return self


class VoiceLook(Strict):
    name: str = "af_heart"               # "none": no voice, only captions
    speed: Annotated[float, Field(ge=0.7, le=1.4)] = 1.05


class Look(Strict):
    schema_: Literal["steward.video_look/0.1"] = Field(alias="schema")
    theme: str | None = None
    music: bool = True
    captions_on_picture: bool = True
    key: list[str] = Field(default_factory=list)
    say: dict[str, str] = Field(default_factory=dict)   # a word and how the voice should read it
    voice: VoiceLook = Field(default_factory=VoiceLook)
    scenes: list[SceneLook] = Field(default_factory=list)

    _theme = field_validator("theme")(_local)

    def scene(self, sid: str) -> SceneLook:
        return next((s for s in self.scenes if s.id == sid), SceneLook(id=sid))

    @field_validator("say")
    @classmethod
    def _say(cls, v: dict[str, str]) -> dict[str, str]:
        for w, s in v.items():
            if not w.strip() or not s.strip():
                raise ValueError("a word and its reading are both needed")
            for t in re.findall(r"\w+", f"{w} {s}".lower()):
                if t in NUMBER_WORDS or any(c.isdigit() for c in t):
                    raise ValueError(f"{w!r} to {s!r}: `say` corrects how a word sounds; it cannot hold a number or a negation ({t!r})")
        return v


class Theme(Strict):
    schema_: Literal["steward.video_theme/0.1"] = Field(alias="schema", default="steward.video_theme/0.1")
    background: Hex = "#F2F3F9"
    ink: Hex = "#1A222F"
    accent: Hex = "#0D898A"
    bad: Hex = "#C8322B"
    good: Hex = "#22C55E"
    grey: Hex = "#667085"
    line: Hex = "#DDE1EC"
    card: Hex = "#FFFFFF"
    series: Annotated[list[Hex], Field(min_length=2, max_length=8)] = Field(
        default_factory=lambda: ["#EE5A3C", "#4B5BE0", "#0D898A", "#C58A00", "#8A4FD0", "#2FA36B"])
    pattern: Literal["helix", "none"] = "helix"
    logo: str | None = None              # a PNG in the video's folder
    heading_font: str | None = None      # .ttf or .otf files in the video's folder
    text_font: str | None = None

    _paths = field_validator("logo", "heading_font", "text_font")(_local)

    def model_post_init(self, _: Any) -> None:
        """The grey of small texts is made for a light picture. Where it is faint on the card or the background, the grey that
        reads best on both takes its place, unless the theme names its own."""
        from .pen import contrast, dark

        def worst(g: str) -> float:
            return min(contrast(g, self.card), contrast(g, self.background))

        if "grey" not in self.model_fields_set and worst(self.grey) < (5 if dark(self.card) or dark(self.background) else 4):
            self.grey = max((self.grey, "#C3CAD8", "#475467"), key=worst)


def _read(path: Path, model: Any) -> Any:
    try:
        return parse(path.read_text(encoding="utf-8"), path.name, model)
    except (OSError, UnicodeDecodeError) as e:
        raise MakerError(f"{path.name}: {str(e).splitlines()[0]}") from e


def parse(text: str, name: str, model: Any) -> Any:
    try:
        return model.model_validate(tomllib.loads(text))
    except ValidationError as e:
        f = format_errors(e)[0]
        raise MakerError(f"{name}: {f.get('field', '')}: {f.get('message', 'invalid')}") from e
    except (ValueError, RecursionError) as e:
        raise MakerError(f"{name}: {(str(e) or 'nested too deeply').splitlines()[0]}") from e


def load(folder: Path, plan: Any) -> tuple[Look, Theme]:
    path = folder / "look.toml"
    if not path.is_file():
        raise MakerError("no look.toml yet; `steward-cuts look NAME` writes a draft")
    look = _read(path, Look)
    ids = [s.id for s in look.scenes]
    known = {s.id for s in plan.scenes}
    if bad := [i for i in ids if i not in known]:
        raise MakerError(f"look.toml: no such scene in the plan: {', '.join(bad)}")
    if len(set(ids)) != len(ids):
        raise MakerError("look.toml: a scene is listed twice")
    return look, _read(folder / look.theme, Theme) if look.theme else Theme()


def draft(plan: Any) -> str:
    out = ["# How each scene is drawn (schema steward.video_look/0.1). The words are in video.toml, under on_screen:",
           "# the first is the heading, the others fill the card, with | between the parts of one item.",
           'schema = "steward.video_look/0.1"', "key = []          # words that the captions show in colour", "",
           "[voice]", 'name = "af_heart"', "speed = 1.05"]
    for i, s in enumerate(plan.scenes):
        parts = [len(x.split("|")) for x in _items(s)]
        card = "end" if i and i == len(plan.scenes) - 1 and parts and min(parts) >= 2 else \
            "bars" if s.representation == "data" and len(parts) >= 2 and min(parts) >= 2 else "title"
        out += ["", "[[scenes]]", f'id = "{s.id}"', f'card = "{card}"    # {" | ".join(CARDS)}']
    return "\n".join(out) + "\n"


def _items(s: Any) -> list[str]:
    from steward.video_text import MARKER

    texts = [MARKER.sub("0", x) for x in s.on_screen]
    return texts[2 if s.kind == "quiz" else 1:]
