"""Custom drawings for the seedling video. The box is 940 wide and 860 high. No number is typed here: heights and counts come
from scene.num(...), and pen.text refuses words that are not in the plan."""

import math

from steward_cuts.pen import clamp, ease, legible, pop, smooth, sway

LEAF, DARK, POT, SUN = "#2FA36B", "#1F7F52", "#C98B5E", "#FFD76A"


def leaf(pen, x, y, degrees, size):
    for flip in (False, True):
        with pen.moved(x, y, 1, degrees):
            with pen.moved(0, 0, size / 100, 0, flip):
                pts = []
                for i in range(21):  # the upper edge, then the lower edge back
                    k = i / 20
                    pts.append((100 * k, -45 * k - 34 * math.sin(math.pi * k)))
                for i in range(21):
                    k = 1 - i / 20
                    pts.append((100 * k, -45 * k + 16 * math.sin(math.pi * k)))
                pen.shape(pts, LEAF)
                pen.line(10, -6, 82, -38, DARK, 3, alpha=.6)


def seedling(pen, x, y, height, bend=0.0, width=16, leaves=86):
    """bend is the angle of the tip in radians; negative leans left."""
    pts, px, py, n = [(x, y)], x, y, 24
    for i in range(n):
        a = bend * ((i + .5) / n) ** 1.4
        px, py = px + math.sin(a) * height / n, py - math.cos(a) * height / n
        pts.append((px, py))
    pen.shape(pts, LEAF, stroke=width, closed=False)
    leaf(pen, px, py, math.degrees(bend), leaves)


def pot(pen, x, y, w):
    pen.shape([(x - w / 2, y), (x + w / 2, y), (x + w * .38, y + w * .5), (x - w * .38, y + w * .5)], POT)
    pen.rect(x - w * .56, y - w * .09, w * 1.12, w * .2, "#B87749", radius=8)


def lamps(pen, scene):
    base, red, blue = 672, pen.theme.series[0], pen.theme.series[1]
    known = scene.id == "result"
    start = scene.sentences
    for i, (x, col) in enumerate(((235, red), (690, blue))):
        words = legible(col, pen.theme.card)
        begun = not known or scene.u >= start[i] - .3
        glow = 1 if begun else .15
        pen.beam([(x - 70, 86), (x + 70, 86), (x + 180, base), (x - 180, base)], col, (x, 86), (x, base), .34 * glow, .03 * glow)
        pen.rect(x - 84, 52, 168, 38, pen.theme.ink, radius=19)
        pen.rect(x - 66, 82, 132, 14, col, radius=7, alpha=.25 + .75 * glow)
        height = 60
        if known:
            value = scene.num(("red_cm", "blue_cm")[i])
            top = max(scene.num("red_cm"), scene.num("blue_cm"))
            goal = 375 * value / top  # one scale for both plants, from zero
            height += (goal - 60) * smooth((scene.u - start[i] - .2) / 1.2)
            a = clamp((scene.u - start[i] - 1.4) / .35)
            if a > 0:
                for x1, y1, x2, y2 in ((110, base, 110, base - goal), (95, base, 125, base), (95, base - goal, 125, base - goal)):
                    pen.line(x + x1, y1, x + x2, y2, col, 5, alpha=a)
                with pen.moved(x + 136, base - goal / 2, pop(a)):
                    pen.text(scene.items[i].parts[1], 0, 8, 58, words, face="bold", align="left")
                    pen.text(scene.items[i].parts[2], 0, 54, 34, words, align="left")
        else:
            pen.text("?", x, base - 240 + 8 * math.sin(scene.t * 4 + x), 150, words, face="bold")
        seedling(pen, x, base, height, .05 * sway(scene.t, x))
        pot(pen, x, base, 150)
        pen.text(scene.items[i].parts[0], x, 812, 40, words)


def window(pen, x, y, w, h, glow):
    pen.beam([(x + w, y), (940, y + 170), (940, 740), (x + w, y + h)], SUN, (x + w, 0), (940, 0), .5 * glow, 0)
    pen.rect(x, y, w, h, "#FFE9A8", radius=14)
    pen.circle(x + w / 2, y + h * .3, 32, "#FFC531")
    pen.rect(x, y, w, h, "#8A94A8", radius=14, stroke=12)
    pen.line(x, y + h * .55, x + w, y + h * .55, "#8A94A8", 9)


def bench(pen, scene):
    count, turn = int(scene.num("12")), smooth(scene.r / .8)
    window(pen, 45, 95, 150, 330, .75 + .25 * turn)
    row = math.ceil(count / 2)
    for i in range(count):
        a = clamp((scene.u - .8 - i * .06) / .35)
        if a > 0:
            with pen.moved(382 + (i % row) * 588 / row, 470 + (i // row) * 230, pop(a)):
                seedling(pen, 0, 0, 135, -1.05 * turn + .05 * sway(scene.t, i), 11, 46)
                pot(pen, 0, 0, 66)


def stem(pen, scene):
    """The cells of the light side keep their length and those of the dark side grow. The bend follows from the difference."""
    window(pen, 45, 55, 150, 230, .9)
    turn = -.88 * smooth((scene.u - .8) / 2.4)
    wide, cells, bx, by = 170, 9, 580, 760
    length = 470 + abs(turn) * wide / 2

    def at(s, off):
        a = turn * s
        if abs(turn) < 1e-4:
            x, y = bx, by - length * s
        else:
            x, y = bx + length / turn * (1 - math.cos(a)), by - length / turn * math.sin(a)
        return x + off * math.cos(a), y + off * math.sin(a)

    for side, fill, edge in ((-1, "#BFE8CF", "#4BAE7C"), (1, "#5CBF8B", DARK)):
        for i in range(cells):
            a, b, inner, outer = (i + .04) / cells, (i + .96) / cells, side * 5, side * wide / 2
            steps = [a + (b - a) * k / 6 for k in range(7)]
            pts = [at(s, outer) for s in steps] + [at(s, inner) for s in reversed(steps)]
            pen.shape(pts, fill)
            pen.shape(pts, edge, stroke=5)
            pen.circle(*at((a + b) / 2, side * wide / 4), 9, edge, alpha=.8)
    tip = at(1, 0)
    leaf(pen, *tip, math.degrees(turn), 140)
    pen.rect(bx - 190, by - 6, 380, 34, "#B87749", radius=17)
    show = ease((scene.u - .2) / .5)
    x, y = at(.42, wide / 2)
    pen.text(scene.items[0].text, x + 34, y, 40, legible(DARK, pen.theme.card), face="bold", align="left", alpha=show, max_width=900 - x)
    pen.text(scene.items[1].text, x + 34, y + 46, 34, pen.theme.grey, face="text", align="left", alpha=show, max_width=900 - x)
    x, y = at(.2, -wide / 2)
    pen.text(scene.items[2].text, x - 34, y, 40, legible("#A87600", pen.theme.card), face="bold", align="right", alpha=show)


def draw(pen, scene):
    {"hook": lamps, "result": lamps, "question": bench, "why": stem}[scene.id](pen, scene)
