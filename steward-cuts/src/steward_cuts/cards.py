"""The cards. Each draws in a box 940 wide and 860 high, from the scene's items: the on_screen texts after the heading,
with | between the parts of one item."""

from __future__ import annotations

import math
from typing import Any

from steward.video_text import written_number

from . import MakerError
from .pen import Pen, clamp, ease, legible, mix, on, pop, smooth

W, H = 940, 860


def _need(s: Any, ok: bool, what: str) -> None:
    if not ok:
        raise MakerError(f"scene {s.id!r}: card {s.look.card!r} needs {what}")


def _in(s: Any, i: int, step: float = 0.15, start: float = 0.35) -> float:
    return ease((s.u - start - step * i) / 0.4)


def title(p: Pen, s: Any) -> None:
    _need(s, len(s.items) <= 5, "at most 5 texts")
    size = 64.0
    while True:  # the largest size at which all texts have room
        blocks = [p.wrap(" ".join(it.parts), size, W - 140, 3) for it in s.items]
        tall = sum(len(ln) * z * 1.24 for ln, z in blocks)
        gap = min(110.0, (H - 90 - tall) / max(1, len(blocks) - 1))
        if gap >= size * .5 or len(blocks) < 2:
            break
        size *= .93
        _need(s, size > 30, "fewer or shorter texts; these do not fit")
    y = (H - tall - gap * (len(blocks) - 1)) / 2
    for i, (it, (lines, z)) in enumerate(zip(s.items, blocks)):
        a = _in(s, i, .35)
        for k, ln in enumerate(lines):
            p.text(ln, W / 2, y + z * .95 + k * z * 1.24 + 24 * (1 - a), z, legible(p.theme.accent, p.theme.card) if s.marked(it.text) and s.r > 0 else None, alpha=a)
        y += len(lines) * z * 1.24 + gap


def numbers(p: Pen, s: Any) -> None:
    """name | number | unit or note"""
    _need(s, 1 <= len(s.items) <= 4 and all(2 <= len(i.parts) <= 3 for i in s.items), "1 to 4 items such as \"Red light | {v:red} | cm\"")
    n = len(s.items)
    cols = 1 if n == 1 else 2
    rows = math.ceil(n / cols)
    w, h = (W - 90 - 30 * (cols - 1)) / cols, (H - 90 - 30 * (rows - 1)) / rows
    for i, it in enumerate(s.items):
        a = _in(s, i, .3)
        x, y = 45 + (i % cols) * (w + 30), 45 + (i // cols) * (h + 30)
        col = p.theme.series[i % len(p.theme.series)]
        with p.moved(x + w / 2, y + h / 2, .9 + .1 * a):
            p.rect(-w / 2, -h / 2, w, h, mix(p.theme.card, col, .1), radius=34, alpha=a)
            p.text(it.parts[1], 0, 40, 150 if rows > 1 or cols > 1 else 230, legible(col, mix(p.theme.card, col, .1)), face="bold", alpha=a, max_width=w - 60)
            p.text(it.parts[0], 0, -h / 2 + 90, 44, alpha=a, max_width=w - 50)
            if len(it.parts) > 2:
                p.text(it.parts[2], 0, 110, 40, p.theme.grey, face="text", alpha=a, max_width=w - 50)


def bars(p: Pen, s: Any) -> None:
    """name | number | unit. The height is the number as it is shown, from zero; `limit` names the item drawn as a line."""
    limit = next((i for i in s.items if s.look.limit and i.parts[0] == s.look.limit), None)
    _need(s, s.look.limit is None or limit is not None, f"an item named {s.look.limit!r}, because look.toml names it as the limit")
    its = [i for i in s.items if i is not limit]
    _need(s, 1 <= len(its) <= 6 and all(len(i.parts) >= 2 for i in s.items), "1 to 6 items such as \"Red light | {v:red} | cm\"")
    _need(s, all(i.value is not None for i in s.items), "one marked number, and nothing else, as the second part of every item")
    shown = [written_number(i.parts[1]) for i in s.items]
    _need(s, all(x is not None and x.value >= 0 for x in shown), "plain numbers that are not negative, such as 11.2 or 97%")
    _need(s, len({x.percent for x in shown if x}) == 1, "all numbers with a percent sign, or none")
    _need(s, len({i.parts[2] if len(i.parts) > 2 else "" for i in s.items}) == 1, "the same unit in every item, also in the limit")
    high = {id(i): float(x.value) for i, x in zip(s.items, shown) if x}
    vals = list(high.values())
    top = max(vals) or 1
    base, room, slot = H - 150, H - 330, (W - 120) / len(its)
    p.line(60, base, W - 60, base, p.theme.line, 5)
    if limit is not None:  # behind the bars
        y, a = base - room * high[id(limit)] / top, ease((s.u - .3) / .5)
        for k in range(int((W - 120) / 34 * a)):
            p.line(60 + k * 34, y, 60 + k * 34 + 18, y, p.theme.ink, 5)
    for i, it in enumerate(its):
        g = smooth((s.u - .4 - .35 * i) / 1.1)
        h, x = room * high[id(it)] / top * g, 60 + slot * (i + .5)
        w = min(210, slot * .62)
        over = limit is not None and high[id(it)] > high[id(limit)] and s.r > 0
        col = p.theme.bad if over else p.theme.series[i % len(p.theme.series)]
        r = min(18, h / 2)
        p.rect(x - w / 2, base - h, w, h, col, radius=r)
        p.rect(x - w / 2, base - min(h, r), w, min(h, r), col)
        a = ease((s.u - 1.45 - .35 * i) / .3)  # the number appears when the bar has its height
        z = 66 if len(its) < 5 else 50
        nw = min(p.width(it.parts[1], z, "bold"), slot - 14)
        p.rect(x - nw / 2 - 8, base - h - 28 - z * .78, nw + 16, z * .9, p.theme.card, alpha=a)  # clear of the limit line
        p.text(it.parts[1], x, base - h - 28, z, legible(col, p.theme.card), face="bold", alpha=a, max_width=slot - 14)
        lines, z = p.wrap(it.parts[0], 38, slot - 18, 2)
        for k, ln in enumerate(lines):
            p.text(ln, x, base + 52 + k * z * 1.2, z)
    unit = next((i.parts[2] for i in its if len(i.parts) > 2), "")
    if unit:
        p.text(unit, 60, 70, 34, p.theme.grey, face="text", align="left", max_width=W * .3)
    if limit is not None:
        name = limit.text.replace(" | ", " ")
        lw = min(p.width(name, 34), W * .5)
        p.text(name, W - 130, 70, 34, align="right", alpha=a, max_width=W * .5)
        for k in range(3):
            p.line(W - 230 - lw + k * 28, 58, W - 214 - lw + k * 28, 58, p.theme.ink, 5, alpha=a)


def grid(p: Pen, s: Any) -> None:
    """title | cells separated by spaces, one item for each group"""
    _need(s, 1 <= len(s.items) <= 3 and all(len(i.parts) == 2 for i in s.items), "1 to 3 items such as \"Train | D01 D02 D03\"")
    cells = [i.parts[1].split() for i in s.items]
    _need(s, all(1 <= len(c) <= 24 for c in cells), "1 to 24 cells in each group")
    _need(s, all(any(m in c for c in cells) for m in s.look.mark), "every word of `mark` among its cells")
    rows = max(4, math.ceil(sum(len(c) for c in cells) / 5))
    cols = [math.ceil(len(c) / rows) for c in cells]
    cw = (W - 70 - 30 * (len(cells) - 1) - 30 * len(cells)) / sum(cols)
    ch, x = (H - 230) / rows, 35.0
    hits: list[tuple[float, float, str]] = []
    dim = ease(s.r / .4)
    for g, (it, cc, n) in enumerate(zip(s.items, cells, cols)):
        col, w = p.theme.series[(g + 1) % len(p.theme.series)], n * cw + 30
        p.rect(x, 35, w, H - 70, mix(p.theme.card, col, .08), radius=28)
        p.text(it.parts[0], x + 30, 100, 44, legible(col, mix(p.theme.card, col, .08)), align="left", max_width=w - 40)
        for k, c in enumerate(cc):
            cx, cy = x + 15 + (k % n + .5) * cw, 135 + (k // n + .5) * ch
            a = ease((s.u - .3 - .03 * k) / .3)
            if c in s.look.mark and s.r > 0:
                hits.append((cx, cy, c))
                continue
            f = a * (1 - .62 * dim)
            p.rect(cx - cw / 2 + 7, cy - ch / 2 + 7, cw - 14, ch - 14, p.theme.card, radius=16, alpha=f)
            p.text(c, cx, cy + 13, 38, face="text", alpha=f, max_width=cw - 24)
        x += w + 30
    tone = s.tone_color
    for c in dict.fromkeys(h[2] for h in hits):
        same = [h for h in hits if h[2] == c]
        for a, b in zip(same, same[1:]):
            p.curve(a[:2], ((a[0] + b[0]) / 2, min(a[1], b[1]) - 150), b[:2], tone, 8, ease((s.r - .25) / .6))
    for cx, cy, c in hits:
        with p.moved(cx, cy, .9 + .22 * pop(s.r / .35)):
            p.rect(-cw / 2 + 7, -ch / 2 + 7, cw - 14, ch - 14, tone, radius=16)
            p.text(c, 0, 13, 38, on(tone), max_width=cw - 24)


def _hit(p: Pen, s: Any, line: str, x: float, y: float, z: float, face: str, base: str, a: float, width: float) -> None:
    """One line of text, with the marked words in a coloured box after the reveal."""
    p.check(line)
    src = p.source.get(" ".join(line.split()), ((line, 0),))
    words = line.split(" ")
    space = p.width(" ", z, face)
    for i, w in enumerate(words):
        n = p.width(w, z, face)
        here = tuple((t, at + i) for t, at in src)
        bare = w.strip(".,;:()\"'“”")
        if s.r > 0 and any(bare and bare in m.split() for m in s.look.mark):
            g = pop(s.r / .3)
            p.rect(x - 10, y - z * .95 * g, n + 20, z * 1.32 * g, s.tone_color, radius=12)
            p._plain(w, x, y, z, on(s.tone_color), face=face, align="left", alpha=a, src=here)
        else:
            p._plain(w, x, y, z, base, face=face, align="left", alpha=a, src=here)
        x += n + space


def document(p: Pen, s: Any) -> None:
    """Item 1: the written text, title | text. Item 2: the file it should agree with, name | line | line."""
    _need(s, len(s.items) == 2 and all(len(i.parts) >= 2 for i in s.items), "2 items: \"Abstract | the sentence\" and \"results.json | a line | a line\"")
    a, b = _in(s, 0), _in(s, 3)
    x = 45 + 60 * (1 - a)
    p.rect(x, 45, W - 90, 370, mix(p.theme.card, p.theme.series[1], .07), radius=28, alpha=a)
    p.text(s.items[0].parts[0], x + 40, 112, 40, legible(p.theme.series[1], mix(p.theme.card, p.theme.series[1], .07)), align="left", alpha=a, max_width=W - 180)
    lines, z = p.wrap(" ".join(s.items[0].parts[1:]), 44, W - 180, 4, "text")
    for k, ln in enumerate(lines):
        _hit(p, s, ln, x + 40, 188 + k * z * 1.45, z, "text", p.theme.ink, a, W - 180)
    y = 445 + 60 * (1 - b)
    p.rect(45, y, W - 90, 370, "#1A222F", radius=28, alpha=b)
    for k, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        p.circle(90 + k * 34, y + 46, 10, c, alpha=b)
    p.text(s.items[1].parts[0], W - 85, y + 58, 32, "#9AA7BD", face="text", align="right", alpha=b, max_width=W - 340)
    rows = s.items[1].parts[1:]
    _need(s, len(rows) <= 4, "at most 4 lines in the file")
    for k, ln in enumerate(rows):
        w = p.width(ln, 42, "text")
        z = 42 * min(1, (W - 180) / w) if w else 42
        _need(s, z >= 24, f"a shorter line than {ln!r}")
        _hit(p, s, ln, 85, y + 135 + k * 62, z, "text", "#E6EDF7", b, W - 180)


def reference(p: Pen, s: Any) -> None:
    """title | authors | journal and year | identifier, one item for each reference"""
    _need(s, 1 <= len(s.items) <= 3 and all(2 <= len(i.parts) <= 4 for i in s.items), "1 to 3 items such as \"Title | Authors | Journal, year | doi\"")
    n = len(s.items)
    h = (H - 90 - 30 * (n - 1)) / n
    for i, it in enumerate(s.items):
        a = _in(s, i, .25)
        y = 45 + i * (h + 30)
        hot = s.marked(it.text) and s.r > 0
        with p.moved(80 * (1 - a), 0):
            p.rect(45, y, W - 90, h, mix(p.theme.card, s.tone_color if hot else p.theme.series[1], .1), radius=28, alpha=a)
            if hot:
                p.rect(45, y, W - 90, h, s.tone_color, radius=28, stroke=6)
            lines, z = p.wrap(it.parts[0], 46, W - 200, 2 if n > 1 else 4)
            m = min(1.0, (h - 24) / (62 + len(lines) * z * 1.22 + 46 * (len(it.parts) - 1)))
            z *= m
            for k, ln in enumerate(lines):
                p.text(ln, 85, y + 70 * m + k * z * 1.22, z, align="left", alpha=a)
            yy = y + 70 * m + len(lines) * z * 1.22
            for k, part in enumerate(it.parts[1:]):
                p.text(part, 85, yy + k * 46 * m, 34 * m, p.theme.grey, face="text", align="left", alpha=a, max_width=W - 200)
        if hot:
            p.sign("cross" if s.look.tone == "bad" else "check", W - 95, y + h - 55, 34, s.r / .35)


def checklist(p: Pen, s: Any) -> None:
    """text | note"""
    _need(s, 1 <= len(s.items) <= 6 and all(len(i.parts) <= 2 for i in s.items), "1 to 6 items such as \"Leaked donor | R-45\"")
    n = len(s.items)
    h = min(170, (H - 90 - 22 * (n - 1)) / n)
    col = {"cross": p.theme.bad, "check": p.theme.accent, "dot": p.theme.series[1]}[s.look.sign]
    for i, it in enumerate(s.items):
        g = clamp((s.u - s.when(i, n)) / .35)
        if g <= 0:
            continue
        y = 45 + i * (h + 22)
        with p.moved(W / 2, y + h / 2, .75 + .25 * pop(g)):
            p.rect(-W / 2 + 45, -h / 2, W - 90, h, mix(p.theme.card, col, .1), radius=26, alpha=ease(g))
            p.sign(s.look.sign, -W / 2 + 115, 0, 36, g)
            note = it.parts[1] if len(it.parts) > 1 else ""
            nw = p.width(note, 38, "text") if note else 0
            nw = min(nw, W * .34)
            p.text(it.parts[0], -W / 2 + 180, 17, 50, align="left", alpha=ease(g), max_width=W - 290 - nw)
            if note:
                p.text(note, W / 2 - 85, 14, 38, legible(col, mix(p.theme.card, col, .1)), face="text", align="right", alpha=ease(g), max_width=W * .34)


def end(p: Pen, s: Any) -> None:
    """name | text | small text, one item for each row"""
    _need(s, 1 <= len(s.items) <= 4 and all(2 <= len(i.parts) <= 3 for i in s.items), "1 to 4 items such as \"Data | Seedling heights | https://…\"")
    n = len(s.items)
    h = min(245, (H - 90 - 25 * (n - 1)) / n)
    for i, it in enumerate(s.items):
        a, col = _in(s, i, .35, .4), p.theme.series[(i + 2) % len(p.theme.series)]
        y = (H - n * h - 25 * (n - 1)) / 2 + i * (h + 25)
        k = h / 245
        with p.moved(120 * (1 - a), 0):
            p.rect(45, y, W - 90, h, mix(p.theme.card, col, .1), radius=28, alpha=a)
            p.text(it.parts[0], 85, y + 66 * k, 36 * k, legible(col, mix(p.theme.card, col, .1)), face="bold", align="left", alpha=a, max_width=W - 180)
            p.text(it.parts[1], 85, y + 130 * k, 46 * k, align="left", alpha=a, max_width=W - 180)
            if len(it.parts) > 2:
                p.text(it.parts[2], 85, y + 190 * k, 35 * k, p.theme.grey, face="text", align="left", alpha=a, max_width=W - 180)


DRAW = {f.__name__: f for f in (title, numbers, bars, grid, document, reference, checklist, end)}
