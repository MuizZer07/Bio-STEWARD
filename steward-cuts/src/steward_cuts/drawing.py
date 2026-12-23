"""A drawing as data: shapes that appear and move, in a .json file. It is checked before it is drawn and runs no code, so an
app may write one. Every word in it is still a text of the plan."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Annotated, Any, Literal, Union

import skia
from pydantic import Field, ValidationError, model_validator
from steward.models import Strict, format_errors

from . import MakerError
from .pen import Pen, clamp, ease, pop, smooth

Num = Annotated[float, Field(ge=-10000, le=10000, allow_inf_nan=False)]
Size = Annotated[float, Field(gt=0, le=10000, allow_inf_nan=False)]
Moment = Union[Annotated[float, Field(ge=0, le=600, allow_inf_nan=False)], Annotated[str, Field(pattern=r"^(reveal|sentence [1-9]\d?)$")]]
Color = Annotated[str, Field(pattern=r"^(#[0-9A-Fa-f]{6}|background|ink|accent|bad|good|grey|line|card|series [1-8])$")]
Points = Annotated[list[Annotated[list[Num], Field(min_length=2, max_length=2)]], Field(min_length=2, max_length=300)]


class Step(Strict):
    at: Moment
    takes: Size = 0.8                      # seconds to get there
    x: Num | None = None
    y: Num | None = None
    scale: Annotated[float, Field(ge=0, le=20)] | None = None
    turn: Num | None = None                # degrees
    alpha: Annotated[float, Field(ge=0, le=1)] | None = None


class Shape(Strict):
    type: Literal["circle", "rect", "line", "shape", "text", "sign", "group"]
    x: Num = 0                             # the middle of the shape; its points are counted from here
    y: Num = 0
    color: Color = "ink"
    alpha: Annotated[float, Field(ge=0, le=1)] = 1
    scale: Annotated[float, Field(ge=0, le=20)] = 1
    turn: Num = 0
    stroke: Size | None = None             # an outline of this width instead of a filled shape
    r: Size | None = None                  # circle, sign
    w: Size | None = None                  # rect; text: its greatest width
    h: Size | None = None
    radius: Annotated[float, Field(ge=0, le=5000)] = 0
    points: Points | None = None           # line, shape
    smooth: bool = False                   # line, shape: bent through its points
    item: Annotated[int, Field(ge=1, le=99)] | None = None  # text: which on_screen text of the card, from 1
    part: Annotated[int, Field(ge=1, le=9)] | None = None   # text: which part of it
    size: Annotated[float, Field(ge=20, le=400)] = 48
    face: Literal["bold", "semi", "text"] = "semi"
    sign: Literal["check", "cross", "dot"] = "check"
    at: Moment = 0
    until: Moment | None = None
    enter: Literal["none", "fade", "grow", "draw", "rise"] | None = None  # fade; inside a group: none
    sway: Annotated[float, Field(ge=0, le=200)] = 0   # a slow movement up and down, in pixels
    move: Annotated[list[Step], Field(max_length=40)] = Field(default_factory=list)
    shapes: list["Shape"] = Field(default_factory=list)      # group

    @model_validator(mode="after")
    def _fits(self) -> "Shape":
        need = {"circle": "r", "sign": "r", "rect": "w", "line": "points", "shape": "points", "text": "item", "group": "shapes"}[self.type]
        if not getattr(self, need) or (self.type == "rect" and not self.h):
            raise ValueError(f"a {self.type} needs {need}" + (" and h" if self.type == "rect" else ""))
        return self


class Drawing(Strict):
    schema_: Literal["steward.video_drawing/0.1"] = Field(alias="schema")
    shapes: Annotated[list[Shape], Field(min_length=1)]


def load(path: Path) -> Drawing:
    try:
        return parse(path.read_text(encoding="utf-8"), path.name)
    except OSError as e:
        raise MakerError(f"{path.name}: {e.strerror or e}") from e


def parse(text: str, name: str) -> Drawing:
    try:
        d = Drawing.model_validate(json.loads(text))
    except ValidationError as e:
        f = format_errors(e)[0]
        raise MakerError(f"{name}: {f.get('field', '')}: {f.get('message', 'invalid')}") from e
    except (ValueError, RecursionError) as e:
        raise MakerError(f"{name}: {str(e).splitlines()[0]}") from e

    def count(shapes: list[Shape], depth: int) -> int:
        if depth > 6:
            raise MakerError(f"{name}: groups are nested too deeply")
        return sum(1 + count(s.shapes, depth + 1) for s in shapes)

    if (n := count(d.shapes, 0)) > 600:
        raise MakerError(f"{name}: {n} shapes; use at most 600")
    return d


def card(path: Path) -> Any:
    doc = load(path)

    def draw(pen: Pen, scene: Any) -> None:
        for s in doc.shapes:
            _shape(pen, scene, s, path.name)

    return draw


def _when(scene: Any, m: Any, name: str) -> float:
    if isinstance(m, (int, float)):
        return float(m)
    if m == "reveal":
        if math.isinf(scene.reveal_at):
            raise MakerError(f"{name}: \"reveal\" needs a quiz or reveal_sentence in scene {scene.id!r}")
        return float(scene.reveal_at)
    n = int(m.split()[1])
    if n > len(scene.sentences):
        raise MakerError(f"{name}: {m!r}, but scene {scene.id!r} has {len(scene.sentences)} sentence(s)")
    return float(scene.sentences[n - 1])


def _color(pen: Pen, c: str) -> str:
    if c.startswith("series "):
        return pen.theme.series[(int(c[7:]) - 1) % len(pen.theme.series)]
    return c if c.startswith("#") else getattr(pen.theme, c)


def _shape(pen: Pen, scene: Any, s: Shape, name: str, inside: bool = False) -> None:
    enter = s.enter or ("none" if inside else "fade")
    start = _when(scene, s.at, name)
    now = {"x": s.x, "y": s.y, "scale": s.scale, "turn": s.turn, "alpha": s.alpha}
    for m in sorted(s.move, key=lambda m: _when(scene, m.at, name)):
        k = smooth((scene.u - _when(scene, m.at, name)) / m.takes)
        for f in now:
            if (to := getattr(m, f)) is not None:
                now[f] += (to - now[f]) * k
    end = _when(scene, s.until, name) if s.until is not None else math.inf
    parts = []
    if s.type == "text":  # also checked before it appears, so that a mistake shows at once
        it = scene.items[s.item - 1] if s.item <= len(scene.items) else None
        if it is None or (s.part or 1) > len(it.parts):
            raise MakerError(f"{name}: scene {scene.id!r} has no on_screen text for item {s.item}" + (f", part {s.part}" if s.part else ""))
        parts = pen.wrap(it.parts[s.part - 1] if s.part else " ".join(it.parts), s.size, s.w or 900, 4, s.face)
    grown = 1.0 if enter == "none" else (scene.u - start) / .5
    a = now["alpha"] * (1 - clamp((scene.u - end) / .4)) * (ease(grown) if enter in ("fade", "rise") else 1.0)
    if scene.u < start or a <= 0:
        return
    y = now["y"] + (s.sway * math.sin(scene.u * 1.6 + s.x * .01) if s.sway else 0) + (60 * (1 - ease(grown)) if enter == "rise" else 0)
    size = now["scale"] * (max(0.0, pop(grown)) if enter == "grow" else 1.0)
    if size <= 0:
        return
    col, part = _color(pen, s.color), smooth((scene.u - start) / 1.2) if enter == "draw" else 1.0
    with pen.moved(now["x"], y, size, now["turn"]):
        if s.type == "circle":
            pen.circle(0, 0, s.r, col, alpha=a, stroke=s.stroke)
        elif s.type == "rect":
            pen.rect(-s.w / 2, -s.h / 2, s.w, s.h, col, radius=s.radius, alpha=a, stroke=s.stroke)
        elif s.type in ("line", "shape"):
            _path(pen, s, col, a, part)
        elif s.type == "sign":
            pen.sign(s.sign, 0, 0, s.r, 1.0, a)
        elif s.type == "text":
            lines, z = parts
            for i, ln in enumerate(lines):
                pen.text(ln, 0, (i - (len(lines) - 1) / 2) * z * 1.24 + z * .35, z, col, face=s.face, alpha=a)
        else:
            if a < 1:  # the group fades as one thing
                pen.canvas.saveLayerAlpha(None, round(255 * a))
            for x in s.shapes:
                _shape(pen, scene, x, name, True)
            if a < 1:
                pen.canvas.restore()


def _path(pen: Pen, s: Shape, col: str, a: float, part: float) -> None:
    pts, closed = s.points, s.type == "shape"
    p = skia.Path()
    p.moveTo(*pts[0])
    if s.smooth and len(pts) > 2:  # bent, and through every point
        n = len(pts)
        at = (lambda i: pts[i % n]) if closed else (lambda i: pts[max(0, min(n - 1, i))])
        for i in range(n if closed else n - 1):
            o, u, v, w = at(i - 1), at(i), at(i + 1), at(i + 2)
            p.cubicTo(u[0] + (v[0] - o[0]) / 6, u[1] + (v[1] - o[1]) / 6, v[0] - (w[0] - u[0]) / 6, v[1] - (w[1] - u[1]) / 6, *v)
    else:
        for q in pts[1:]:
            p.lineTo(*q)
    if closed:
        p.close()
    if part >= 1:
        pen.canvas.drawPath(p, pen.paint(col, a, s.stroke if closed else s.stroke or 8))
        return
    if closed and not s.stroke:  # the outline draws itself, then the shape fills
        pen.canvas.drawPath(p, pen.paint(col, a * smooth((part - .6) / .4)))
    ink = pen.paint(col, a, s.stroke or 8)
    n = skia.PathMeasure(p, closed).getLength()
    ink.setPathEffect(skia.DashPathEffect.Make([max(.01, n * part), n + 10], 0))
    pen.canvas.drawPath(p, ink)
