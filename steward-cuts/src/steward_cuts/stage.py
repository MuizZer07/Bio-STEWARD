"""One frame: background, tag, heading, card, countdown, captions and progress, in 9:16 or 16:9."""

from __future__ import annotations

import importlib.util
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import skia
from steward.video_text import MARKER, written_number

from . import MakerError, words
from . import drawing
from .cards import DRAW, H as BOX_H, W as BOX_W
from .pen import Fonts, Pen, clamp, contrast, ease, legible, on, pop


@dataclass
class Item:
    text: str            # as shown
    parts: list[str]
    value: float | None  # the marked number that is alone in the second part (else in the only part)


def _parts(src: str) -> list[str]:
    """The parts of an on_screen text; the | inside a marker does not count."""
    held: list[str] = []

    def hold(m: Any) -> str:
        held.append(m.group(0))
        return f"\ue000{len(held) - 1}\ue000"

    return [re.sub(r"\ue000(\d+)\ue000", lambda m: held[int(m.group(1))], x).strip() for x in MARKER.sub(hold, src).split("|")]


class Scene:
    """What a card may use. `u` is the seconds since the scene began; `r` the seconds since the reveal (negative before)."""

    def __init__(self, scene: Any, time: Any, look: Any, theme: Any, values: dict[str, str], raw: dict[str, Any]) -> None:
        self.id, self.look, self.theme, self.time, self.plan = scene.id, look, theme, time, scene
        self.w, self.h = BOX_W, BOX_H  # the size of the drawing's box
        shown = [words.resolve(t, values) for t in scene.on_screen]
        pairs = list(zip(scene.on_screen, shown))
        self.label = " ".join(words.resolve(scene.label, values).split())
        # what the person said yes to
        self.must = list(dict.fromkeys(" ".join(t.replace("|", " ").split()) for t in (*shown, self.label) if t.strip(" |")))
        self.tag = ""
        if look.tag is not None:
            if look.tag not in shown:
                raise MakerError(f"scene {self.id!r}: the tag {look.tag!r} is not one of its on_screen texts")
            self.tag = look.tag
            del pairs[shown.index(look.tag)]
        self.heading = pairs.pop(0)[1] if pairs else ""
        second = look.second_heading if look.second_heading is not None else scene.kind == "quiz"
        self.after = pairs.pop(0)[1] if second and pairs else ""
        self._num: dict[str, float] = {}
        for text in (scene.narration, *scene.on_screen):
            for m in MARKER.finditer(text):
                v = self._value(m, raw)
                if v is not None:
                    self._num[m.group(2).strip()] = v
        self.items = []
        for src, text in pairs:
            parts = _parts(src)
            m = MARKER.fullmatch(parts[1] if len(parts) > 1 else parts[0])
            self.items.append(Item(text, [words.resolve(x, values) for x in parts], self._value(m, raw) if m else None))
        self.shown = dict(values)
        self.allowed = [" ".join(t.replace("|", " ").split()) for t in shown] + [x.strip() for t in shown for x in t.split("|")] + [self.label]
        if look.card == "grid":  # each cell is a text of its own
            self.allowed += [c for i in self.items for c in i.parts[-1].split()]
        self.sentences = [ln.start - time.start for ln in time.lines]
        if scene.kind == "quiz":
            self.reveal_at = (time.answer_at or 0) - time.start
        elif look.reveal_sentence is not None:
            if look.reveal_sentence > len(self.sentences):
                raise MakerError(f"scene {self.id!r}: reveal_sentence is {look.reveal_sentence}, but it has {len(self.sentences)} sentence(s)")
            self.reveal_at = self.sentences[look.reveal_sentence - 1]
        else:
            self.reveal_at = math.inf
            if look.mark or look.second_heading:
                raise MakerError(f"scene {self.id!r}: `mark` and `second_heading` need a moment; set reveal_sentence")
        self.tone_color = {"good": theme.accent, "bad": theme.bad, "plain": theme.ink}[look.tone]
        self.u, self.r, self.t = 0.0, -math.inf, 0.0

    @staticmethod
    def _value(m: Any, raw: dict[str, Any]) -> float | None:
        if m.group(1) == "v":
            v = raw.get(m.group(2).strip())
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        n = written_number(m.group(2))
        return float(n.value) if n else None

    def num(self, ref: str) -> float:
        """The value of a marked number of this scene: a key ("red_cm") or a number as written ("12")."""
        if ref not in self._num:
            raise MakerError(f"scene {self.id!r}: {ref!r} is not a marked number of this scene")
        return self._num[ref]

    def marked(self, text: str) -> bool:
        return any(re.search(rf"(?<!\w){re.escape(m)}(?!\w)", text) for m in self.look.mark)

    def when(self, i: int, n: int) -> float:
        """When item i appears: with its sentence if there is one for each item, else one after the other."""
        return self.sentences[i] if len(self.sentences) == n else 0.35 + 0.35 * i

    def set(self, t: float) -> None:
        self.t, self.u = t, t - self.time.start
        self.r = self.u - self.reveal_at


def custom(folder: Path, look: Any) -> Any:
    """The draw(pen, scene) function of a custom card. It is code and runs with the rights of this process."""
    path = folder / look.file
    if not path.is_file():
        raise MakerError(f"scene {look.id!r}: the drawing file {look.file} does not exist")
    spec = importlib.util.spec_from_file_location("_steward_cuts_card_" + re.sub(r"\W", "_", look.id), path)
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    sys.modules[mod.__name__] = mod  # dataclasses look there
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # no __pycache__ in the person's folder
    try:
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
    except (Exception, SystemExit) as e:
        raise MakerError(f"{look.file}: {type(e).__name__}: {e}") from e
    finally:
        sys.dont_write_bytecode = keep
    if not callable(getattr(mod, "draw", None)):
        raise MakerError(f"{look.file}: it needs a function draw(pen, scene)")
    return mod.draw


class Stage:
    def __init__(self, plan: Any, tm: Any, look: Any, theme: Any, values: dict[str, str], raw: dict[str, Any], folder: Path, wide: bool) -> None:
        self.tm, self.look, self.theme, self.wide = tm, look, theme, wide
        self.watch: list[Any] | None = None
        self.mute: frozenset[int] = frozenset()
        self.w, self.h = (1920, 1080) if wide else (1080, 1920)
        self.fonts = Fonts(theme, folder)
        self.scenes = [Scene(s, t, look.scene(s.id), theme, values, raw) for s, t in zip(plan.scenes, tm.scenes)]
        self.draw = {s.id: custom(folder, s.look) if s.look.card == "custom" else drawing.card(folder / s.look.file) if s.look.card == "drawing"
                     else DRAW[s.look.card] for s in self.scenes}
        for s in self.scenes:
            if s.look.full:
                s.w, s.h = self.w, self.h
        self.logo = None
        if theme.logo:
            try:
                self.logo = skia.Image.open(str(folder / theme.logo)) if (folder / theme.logo).is_file() else None
            except RuntimeError:
                self.logo = None
            if self.logo is None:
                raise MakerError(f"the logo {theme.logo} cannot be read")
        for s in self.scenes:
            if s.look.stamp == "logo" and self.logo is None:
                raise MakerError(f"scene {s.id!r}: stamp = \"logo\" needs a logo in the theme")

    def at(self, t: float) -> Scene:
        s = next((s for s in self.scenes if t < s.time.end), self.scenes[-1])
        s.set(t)
        return s

    def frame(self, canvas: Any, t: float) -> None:
        p = Pen(canvas, self.fonts, self.theme)
        p.watch, p.mute = self.watch, self.mute
        canvas.clear(p.paint(self.theme.background).getColor())
        if self.theme.pattern == "helix":
            self._helix(p, t)
        s = self.at(t)
        p.where, p.allowed = s.id, s.allowed
        first = s is self.scenes[0]
        a = 1.0 if first else ease(s.u / .4)  # the first frame is already complete: it is also the cover
        self._card(p, s)  # first, so that no drawing can cover the heading and the label
        p.halo = on(self.theme.ink) if s.look.full else None
        self._top(p, s, a)
        if self.look.captions_on_picture:
            self._caption(p, t)
        p.rect(0, self.h - 10, self.w * clamp(t / self.tm.total), 10, self.theme.accent)

    def _helix(self, p: Pen, t: float) -> None:
        step, drift = 46, t * 14
        cx, wide = self.w / 2, self.w * .435
        for i in range(-1, self.h // step + 2):
            y = i * step + drift % step
            x = math.cos((i - math.floor(drift / step)) * .33) * wide
            p.line(cx - x, y, cx + x, y, self.theme.accent, 5, alpha=.09)
            p.circle(cx - x, y, 10, self.theme.accent, alpha=.17)
            p.circle(cx + x, y, 10, self.theme.series[1], alpha=.15)

    def _top(self, p: Pen, s: Scene, a: float) -> None:
        shown = s.r > 0 and bool(s.after)
        text, col = (s.after, s.tone_color if s.look.full else legible(s.tone_color, self.theme.background)) if shown else (s.heading, self.theme.ink)
        a2 = ease(s.r / .3) if shown else a
        tag = s.tag or s.label
        cx, width = (450, 740) if self.wide else (540, 930)
        lines: list[str] = []
        z = 84.0
        if text:
            lines, z = p.wrap(text, 92 if self.wide else 84, width, 4 if self.wide else 2, "bold")
            if not self.wide and len(lines) == 2:
                lines, z = p.wrap(text, 62, width, 2, "bold")
        y = 460 - (len(lines) - 1) * z * .55 if self.wide else 298 if len(lines) < 2 else 262
        for k, ln in enumerate(lines):
            p.text(ln, cx, y + k * z * 1.15 + 24 * (1 - a2), z, col, face="bold", alpha=a2)
        if tag:
            cy = y - z - 60 if self.wide else 148 if len(lines) < 2 else 128
            red = shown and s.look.tone == "bad" and bool(s.tag)  # the label itself keeps its colour
            w = min(p.width(tag, 38) + 76, width)
            quiet = s.look.full and not s.tag  # over a full drawing the label alone is small
            with p.moved(cx, cy + (8 if quiet else 0), (.8 + .2 * a) * (.74 if quiet else 1)):
                fill = self.theme.bad if red else self.theme.ink
                p.halo = None
                p.rect(-w / 2, -37, w, 74, fill, radius=37, alpha=a)
                p.text(tag, 0, 14, 38, on(fill), alpha=a, max_width=w - 60)

    def _card(self, p: Pen, s: Scene) -> None:
        x, y = (900, 80) if self.wide else (70, 368)
        first = s is self.scenes[0]
        dy = (1 - ease((s.u + .12) / .5)) * 300 if first else 0
        th = self.theme
        if s.look.full:
            self._drawing(p, s)
        with p.moved(x, y + dy):
            if not s.look.full:
                p.shadow(0, 12, BOX_W, BOX_H, 46)
                p.rect(0, 0, BOX_W, BOX_H, th.card, radius=46)
                p.rect(0, 0, BOX_W, BOX_H, th.line, radius=46, stroke=3)
                self._drawing(p, s)
            if s.tag and s.label:  # the label stays visible when the pill holds another text
                room = BOX_W / 2 - 80 - 45 - 20 if s.time.answer_at is not None else BOX_W - 90  # left of the countdown
                lines, z = p.wrap(s.label, 30, room - 44, 3, "text")
                w, h = max(p.width(ln, z, "text") for ln in lines) + 44, 50 + (len(lines) - 1) * z * 1.2
                p.rect(45, BOX_H + 25 - h, w, h, th.card, radius=25)
                p.rect(45, BOX_H + 25 - h, w, h, th.line, radius=25, stroke=3)
                ink = th.grey if contrast(th.grey, th.card) >= 3 else on(th.card)
                for k, ln in enumerate(lines):
                    p.text(ln, 45 + w / 2, BOX_H + 11 - (len(lines) - 1 - k) * z * 1.2, z, ink, face="text")
            st = s.time
            if st.answer_at is not None and st.question_end <= s.t < st.answer_at:
                self._ring(p, BOX_W / 2, BOX_H, st.answer_at - s.t, st.answer_at - st.question_end)
            stamp = s.look.stamp or ("check" if s.plan.kind == "quiz" and s.look.tone != "bad" else "cross" if s.plan.kind == "quiz" else "none")
            g = (s.r - .4) / .35
            if stamp != "none" and g > 0:
                if stamp == "logo":
                    with p.moved(BOX_W - 45, 15, pop(g)):
                        k = 150 / max(self.logo.width(), self.logo.height())
                        w, h = self.logo.width() * k, self.logo.height() * k
                        p.canvas.drawImageRect(self.logo, skia.Rect.MakeXYWH(-w / 2, -h / 2, w, h), skia.SamplingOptions(skia.CubicResampler.Mitchell()))
                else:
                    p.circle(BOX_W - 40, 14, 62 * pop(g), th.card)
                    p.sign(stamp, BOX_W - 40, 14, 54, g)

    def _drawing(self, p: Pen, s: Scene) -> None:
        depth = p.canvas.save()
        p.canvas.clipRRect(skia.RRect.MakeRectXY(skia.Rect.MakeWH(s.w, s.h), *((0, 0) if s.look.full else (46, 46))), True)
        try:
            self.draw[s.id](p, s)
        except MakerError:
            raise
        except (Exception, SystemExit) as e:
            raise MakerError(f"scene {s.id!r}: its drawing failed at {s.u:.2f} s: {type(e).__name__}: {e}") from e
        if p.canvas.getSaveCount() <= depth:
            raise MakerError(f"scene {s.id!r}: its drawing restores the canvas more often than it saves it")
        p.canvas.restoreToCount(depth)
        p.allowed = s.allowed

    def _ring(self, p: Pen, x: float, y: float, left: float, total: float) -> None:
        n = math.ceil(left - 1e-6)
        p.circle(x, y, 80, self.theme.ink)
        p.arc(x, y, 64, -90, 360 * left / total, self.theme.good, 12)
        with p.moved(x, y, 1 + .18 * (1 - clamp((n - left) * 5))):
            p._plain(str(n), 0, 27, 76, on(self.theme.ink), face="bold", extra=True)

    def _caption(self, p: Pen, t: float) -> None:
        p.halo = on(self.theme.ink) if self.at(t).look.full else None
        for i, (b, e, text, key) in enumerate(self.tm.captions):
            until = min(e + .45, self.tm.captions[i + 1][0] if i + 1 < len(self.tm.captions) else math.inf)
            if b <= t < until:
                k = .9 + .1 * ease((t - b) / .12)
                strong = self.theme.accent if p.halo else legible(self.theme.accent, self.theme.background)  # a full drawing has any colour behind it
                x, y, z, w = (450, 830, 56, 780) if self.wide else (540, 1420, 62, 940)
                with p.moved(x, y, k):
                    p._plain(text, 0, 0, z, strong if key else self.theme.ink, max_width=w, extra=True)
                return
