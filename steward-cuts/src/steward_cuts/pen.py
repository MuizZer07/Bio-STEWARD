"""The pen: drawing helpers on a skia canvas. `text` draws only words that are in the plan, so a number on the picture is
one that the kit has checked. Custom cards get the same pen."""

from __future__ import annotations

import functools
import math
import re
import unicodedata
from pathlib import Path
from typing import Any

import skia

from . import MakerError

FONTS = Path(__file__).parent / "fonts"
SHRINK = 0.55


def clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def ease(x: float) -> float:
    """Fast, then slow."""
    return 1 - (1 - clamp(x)) ** 3


def smooth(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


def pop(x: float) -> float:
    """Grows a little past its size, then settles."""
    x = clamp(x)
    return 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2


def rgb(h: str, a: float = 1.0) -> int:
    return skia.Color(int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16), round(255 * clamp(a)))


def mix(a: str, b: str, x: float) -> str:
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - x) + int(b[i:i + 2], 16) * x):02X}" for i in (1, 3, 5))


_GOES_ON = re.compile(r"\s*(?:[%‰×^/±=]|[-\u2212\u2013]\s*\d|x\s*10)|\s+(?:\d|(?:hundred|thousand|million|billion|trillion|percent|per cent|fold|times)\b)", re.I)
_BEGAN = re.compile(r"(?:[\d<>≤≥±~≈=×^/]\s*|\d\s*[-\u2212\u2013]\s*|(?:^|\s)[-\u2212]\s*|\b(?:minus|negative|under|over|below|above|about)\s+)$", re.I)


def _light(h: str) -> float:
    """Relative luminance (WCAG)."""
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a: str, b: str) -> float:
    x, y = sorted((_light(a), _light(b)))
    return (y + .05) / (x + .05)


def on(fill: str) -> str:
    """The text colour that can be read on this fill: white, unless a dark text is clearly better."""
    return "#FFFFFF" if contrast(fill, "#FFFFFF") >= 3 else "#1A222F"


def dark(fill: str) -> bool:
    return _light(fill) < .18


def legible(color: str, fill: str) -> str:
    """The colour for a text on this fill. On a dark one a strong colour is faint, so it is made lighter until it reads well."""
    x = 0.0
    while dark(fill) and contrast(mix(color, "#FFFFFF", x), fill) < 6 and x < 1:
        x += .05
    return mix(color, "#FFFFFF", min(x, 1.0)) if x else color


def _norm(s: str) -> str:
    return " ".join(s.split())


class Fonts:
    def __init__(self, theme: Any, folder: Path) -> None:
        fm = skia.FontMgr()
        want = {"bold": folder / theme.heading_font if theme.heading_font else FONTS / "Poppins-Bold.ttf",
                "semi": folder / theme.heading_font if theme.heading_font else FONTS / "Poppins-SemiBold.ttf",
                "text": folder / theme.text_font if theme.text_font else FONTS / "Inter.ttf"}
        self.files = {k: p for k, p in want.items()}
        self.faces = {}
        for k, p in want.items():
            face = fm.makeFromFile(str(p)) if p.is_file() else None
            if face is None:
                raise MakerError(f"the font {p.name} cannot be read")
            self.faces[k] = face

    @functools.lru_cache(maxsize=4096)
    def runs(self, face: str, s: str) -> tuple[tuple[str, str], ...]:
        """(face, text) pieces: a character that a font does not have comes from the other font, and never as an empty box."""
        out: list[tuple[str, str]] = []
        for c in s:
            use = next((f for f in (face, "text", "semi") if self.faces[f].unicharToGlyph(ord(c))), None)
            if use is None:
                raise MakerError(f"no font here has the character {c!r} (U+{ord(c):04X}) of {s!r}; write it differently, or name a font in the theme")
            if out and out[-1][0] == use:
                out[-1] = (use, out[-1][1] + c)
            else:
                out.append((use, c))
        return tuple(out)

    @functools.lru_cache(maxsize=512)
    def get(self, face: str, size: float, bold: bool = False) -> Any:
        f = skia.Font(self.faces[face], size)
        f.setEmbolden(bold)
        f.setSubpixel(True)
        f.setEdging(skia.Font.Edging.kAntiAlias)
        return f


class Pen:
    def __init__(self, canvas: Any, fonts: Fonts, theme: Any) -> None:
        self.canvas, self.fonts, self.theme = canvas, fonts, theme
        self.allowed: list[str] = []
        self.where = ""
        self.halo: str | None = None  # a soft shadow behind the text, over a drawing that fills the picture
        # A rehearsal notes each text here: (its words, [(a text of the plan, at which of its words this begins)], size on the picture, its characters)
        self.watch: list[Any] | None = None
        self.mute: frozenset[int] = frozenset()  # a rehearsal leaves out the ink of these texts, counted from 0, to see what it changes
        self.drawn = 0
        self.source: dict[str, tuple[tuple[str, int], ...]] = {}  # a wrapped line: the texts it is a line of, and at which word it begins

    # ---- words
    def _known(self, s: str) -> bool:
        s = _norm(s)
        if not any(c.isalnum() for c in s):
            return True
        return any(self._whole(s, _norm(a)) for a in self.allowed)

    @staticmethod
    @functools.lru_cache(maxsize=8192)
    def _whole(s: str, a: str) -> bool:
        """Whether s is a whole part of a, and no number in it lost something: "3" is not a part of "0.35", "3 million" or "< 3"."""
        at = a.find(s)
        while at >= 0:
            before, after = a[:at], a[at + len(s):]
            ok = not re.search(r"[\w.,\-\u2212\u2013^/×<>≤≥±~≈]$", before) and not re.match(r"[\w%^/×±⁰-₎]|[.,]\d", after)
            if ok and s[-1].isdigit():
                ok = not _GOES_ON.match(after)
            if ok and (s[0].isdigit() or s[0] in "-\u2212+."):
                ok = not _BEGAN.search(before)
            if ok:
                return True
            at = a.find(s, at + 1)
        return False

    def check(self, s: str) -> None:
        """Refuses a text that is not in the plan."""
        if not self._known(s):
            raise MakerError(f"scene {self.where!r}: {s!r} is not in the plan. Add it to this scene's on_screen in video.toml")

    def width(self, s: str, size: float, face: str = "semi") -> float:
        return sum(self._font(face, f, size).measureText(x) for f, x in self.fonts.runs(face, s))

    def _font(self, face: str, used: str, size: float) -> Any:
        return self.fonts.get(used, size, used != face and face != "text")

    def text(self, s: str, x: float, y: float, size: float, color: str | None = None, *, face: str = "semi", align: str = "center",
             alpha: float = 1.0, max_width: float | None = None) -> float:
        """Draw one line with its baseline at y; shrinks to max_width. Gives the width."""
        self.check(s)
        return self._plain(s, x, y, size, color, face=face, align=align, alpha=alpha, max_width=max_width)

    def _plain(self, s: str, x: float, y: float, size: float, color: str | None = None, *, face: str = "semi", align: str = "center",
              alpha: float = 1.0, max_width: float | None = None, extra: bool = False, src: tuple[tuple[str, int], ...] | None = None) -> float:
        """`extra`: not a text of the plan's on_screen (captions, the countdown). `src`: the texts of the plan that s is a part of."""
        w = self.width(s, size, face)
        if max_width and w > max_width:
            small = size * max_width / w
            if small < size * SHRINK:
                raise MakerError(f"scene {self.where!r}: {s!r} is too long to read there; shorten it")
            size, w = small, max_width
        dx = {"left": 0.0, "center": w / 2, "right": w}[align]
        quiet = False
        if not extra and alpha > 0:
            quiet, self.drawn = self.drawn in self.mute, self.drawn + 1
            if self.watch is not None:
                m = self.canvas.getTotalMatrix()
                self.watch.append((s, src or self.source.get(_norm(s), ((s, 0),)), size * math.sqrt(abs(m.getScaleX() * m.getScaleY() - m.getSkewX() * m.getSkewY())),
                                   self._glyphs(s, x - dx, y, size, face, m)))
        if alpha > 0:
            at, ink = x - dx, self.paint(color or self.theme.ink, alpha)
            for used, piece in self.fonts.runs(face, s):
                f = self._font(face, used, round(size, 2))
                if self.halo:
                    dark = self.paint(self.halo, alpha * .75)
                    dark.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, size * .16))
                    self.canvas.drawString(piece, at, y, f, dark)
                if not quiet:
                    self.canvas.drawString(piece, at, y, f, ink)
                at += f.measureText(piece)
        return w

    def _glyphs(self, s: str, x: float, y: float, size: float, face: str, m: Any) -> list[tuple[int, Any, Any]]:
        """Each character with the number of its word, its box on the picture, and a function that draws only it, in white."""
        out, word, blank = [], -1, True
        for used, piece in self.fonts.runs(face, s):
            f = self._font(face, used, round(size, 2))
            for c, step in zip(piece, f.getWidths(f.textToGlyphs(piece))):
                if c.isspace():
                    blank = True
                elif unicodedata.combining(c):  # an accent of the character before it
                    continue
                else:
                    word, blank = word + blank, False
                    box = m.mapRect(skia.Rect.MakeLTRB(x - size * .06, y - size, x + step + size * .06, y + size * .32))

                    def shape(canvas: Any, c: str = c, x: float = x, f: Any = f) -> None:
                        canvas.concat(m)
                        canvas.drawString(c, x, y, f, skia.Paint(AntiAlias=True, Color=skia.ColorWHITE))
                    out.append((word, box, shape))
                x += step
        return out

    def wrap(self, s: str, size: float, width: float, lines: int, face: str = "semi") -> tuple[list[str], float]:
        """(lines, the size that fits). The lines of a text of the plan may be drawn one by one."""
        self.check(s)
        def fill(z: float, room: float) -> list[str]:
            out: list[str] = [""]
            for w in s.split():
                if out[-1] and self.width(f"{out[-1]} {w}", z, face) > room:
                    out.append("")
                out[-1] = f"{out[-1]} {w}".strip()
            return out

        z = size
        while z >= size * SHRINK:
            out = fill(z, width)
            if len(out) <= lines and all(self.width(x, z, face) <= width for x in out):
                for part in (.6, .7, .8, .9) if len(out) == 2 else ():  # two lines of a like length, and no lonely last word
                    even = fill(z, width * part)
                    if len(even) == 2 and all(self.width(x, z, face) <= width for x in even):
                        out = even
                        break
                self.allowed = [*self.allowed, *out]
                at = 0
                for x in out:
                    self.source[_norm(x)] = (*(r for r in self.source.get(_norm(x), ()) if r != (s, at)), (s, at))
                    at += len(x.split())
                return out, z
            z *= 0.94
        raise MakerError(f"scene {self.where!r}: {s!r} is too long to read there; shorten it")

    # ---- shapes
    def paint(self, color: str, alpha: float = 1.0, stroke: float | None = None) -> Any:
        p = skia.Paint(AntiAlias=True, Color=rgb(color, alpha))
        if stroke:
            p.setStyle(skia.Paint.kStroke_Style)
            p.setStrokeWidth(stroke)
            p.setStrokeCap(skia.Paint.kRound_Cap)
            p.setStrokeJoin(skia.Paint.kRound_Join)
        return p

    def rect(self, x: float, y: float, w: float, h: float, color: str, *, radius: float = 0, alpha: float = 1.0, stroke: float | None = None) -> None:
        self.canvas.drawRoundRect(skia.Rect.MakeXYWH(x, y, w, h), radius, radius, self.paint(color, alpha, stroke))

    def circle(self, x: float, y: float, r: float, color: str, *, alpha: float = 1.0, stroke: float | None = None) -> None:
        self.canvas.drawCircle(x, y, r, self.paint(color, alpha, stroke))

    def line(self, x1: float, y1: float, x2: float, y2: float, color: str, width: float = 6, *, alpha: float = 1.0) -> None:
        self.canvas.drawLine(x1, y1, x2, y2, self.paint(color, alpha, width))

    def shape(self, points: list[tuple[float, float]], color: str, *, alpha: float = 1.0, stroke: float | None = None, closed: bool = True) -> None:
        p = skia.Path()
        p.moveTo(*points[0])
        for q in points[1:]:
            p.lineTo(*q)
        if closed:
            p.close()
        self.canvas.drawPath(p, self.paint(color, alpha, stroke))

    def beam(self, points: list[tuple[float, float]], color: str, start: tuple[float, float], stop: tuple[float, float], a: float, b: float) -> None:
        """A shape whose colour fades from alpha a at start to alpha b at stop."""
        p = skia.Path()
        p.moveTo(*points[0])
        for q in points[1:]:
            p.lineTo(*q)
        p.close()
        ink = self.paint(color)
        ink.setShader(skia.GradientShader.MakeLinear([skia.Point(*start), skia.Point(*stop)], [rgb(color, a), rgb(color, b)]))
        self.canvas.drawPath(p, ink)

    def arc(self, x: float, y: float, r: float, start: float, sweep: float, color: str, width: float) -> None:
        self.canvas.drawArc(skia.Rect.MakeLTRB(x - r, y - r, x + r, y + r), start, sweep, False, self.paint(color, 1, width))

    def curve(self, a: tuple[float, float], mid: tuple[float, float], b: tuple[float, float], color: str, width: float, part: float = 1.0) -> None:
        """A bent line from a to b, drawn up to `part` of its way."""
        pts = []
        for i in range(25):
            t = i / 24 * clamp(part)
            pts.append(tuple((1 - t) ** 2 * a[k] + 2 * (1 - t) * t * mid[k] + t * t * b[k] for k in (0, 1)))
        self.shape(pts, color, stroke=width, closed=False)

    def shadow(self, x: float, y: float, w: float, h: float, radius: float, alpha: float = 0.1) -> None:
        p = self.paint(self.theme.ink, alpha)
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 22))
        self.canvas.drawRoundRect(skia.Rect.MakeXYWH(x, y, w, h), radius, radius, p)

    def sign(self, kind: str, x: float, y: float, r: float, grow: float = 1.0, alpha: float = 1.0) -> None:
        """A round check, cross or dot."""
        if grow <= 0:
            return
        with self.moved(x, y, pop(grow)):
            t = self.theme
            self.circle(0, 0, r, {"check": t.good, "cross": t.bad}.get(kind, t.accent), alpha=alpha)
            if kind == "check":
                self.shape([(-r * .46, r * .04), (-r * .13, r * .37), (r * .5, -r * .33)], "#FFFFFF", stroke=r * .25, closed=False, alpha=alpha)
            elif kind == "cross":
                self.line(-r * .34, -r * .34, r * .34, r * .34, "#FFFFFF", r * .25, alpha=alpha)
                self.line(r * .34, -r * .34, -r * .34, r * .34, "#FFFFFF", r * .25, alpha=alpha)

    def moved(self, x: float, y: float, scale: float = 1.0, degrees: float = 0.0, flip: bool = False) -> "_Moved":
        """`with pen.moved(x, y): ...` draws around a new origin."""
        return _Moved(self.canvas, x, y, scale, degrees, flip)


class _Moved:
    def __init__(self, c: Any, x: float, y: float, s: float, d: float, flip: bool) -> None:
        self.a = (c, x, y, s, d, flip)

    def __enter__(self) -> None:
        c, x, y, s, d, flip = self.a
        c.save()
        c.translate(x, y)
        c.rotate(d)
        c.scale(-s if flip else s, s)

    def __exit__(self, *_: Any) -> None:
        self.a[0].restore()


def sway(t: float, seed: float = 0.0) -> float:
    """-1 to 1, slowly: for things that should look alive."""
    return math.sin(t * 2 + seed)
