"""Frames to a file: they are piped to the installed FFmpeg, which is called as a program and not shipped."""

from __future__ import annotations

import json
import math
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import skia

from . import MakerError
from .sound import OUT, mix
from .stage import Stage
from .voice import write_wav

LOUDNESS = -16.0


def _ffmpeg(*args: str) -> str:
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *args], capture_output=True, text=True, errors="replace")
    except OSError as e:
        raise MakerError(f"ffmpeg cannot be started ({e.strerror})") from e
    if r.returncode:
        raise MakerError("ffmpeg failed: " + " / ".join(r.stderr.strip().splitlines()[-3:]))
    return r.stdout + r.stderr


def encoder() -> str:
    have = _ffmpeg("-encoders").split()
    for e in ("libx264", "h264_videotoolbox", "libopenh264"):
        if e in have:
            return e
    raise MakerError("this ffmpeg cannot write H.264; install a build with libx264")


def pixels(stage: Stage, surface: Any, size: tuple[int, int], t: float) -> np.ndarray:
    c = surface.getCanvas()
    c.save()
    c.scale(size[0] / stage.w, size[1] / stage.h)
    try:
        stage.frame(c, t)
    finally:
        c.restoreToCount(1)
    buf = np.empty((size[1], size[0], 4), np.uint8)
    info = skia.ImageInfo.Make(size[0], size[1], skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
    if not surface.readPixels(info, buf, size[0] * 4, 0, 0):
        raise MakerError("a frame cannot be read back")
    return buf


def surface(size: tuple[int, int]) -> Any:
    return skia.Surface(size[0], size[1])


def _loudness(wav: Path, target: float) -> str:
    text = _ffmpeg("-i", str(wav), "-af", f"loudnorm=I={target}:TP=-1.5:print_format=json", "-f", "null", "-")
    j = json.loads(text[text.rindex("{"):text.rindex("}") + 1])
    if "inf" in str(j["input_i"]):
        return "anull"
    # a plain gain keeps the voice's own dynamics; a limiter holds the peak
    gain = target - float(j["input_i"])
    return f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false"


def possible(outputs: list[Any]) -> None:
    """What can be known before the first frame."""
    encoder()
    for o in outputs:
        if o.size[0] % 2 or o.size[1] % 2:
            raise MakerError(f"{o.file}: the size {o.size[0]}x{o.size[1]} must be even in both directions")
        if not 1 <= o.fps <= 120 or max(o.size) > 4096:
            raise MakerError(f"{o.file}: at most 120 frames a second and 4096 pixels")


def rehearse(stage: Stage) -> None:
    """Draws the moments worth looking at, small: a wrong drawing is found before anything is written."""
    if stage.tm.total > 900:
        raise MakerError(f"{stage.tm.total:g} s is too long; at most 15 minutes")
    size = (stage.w // 4, stage.h // 4)
    surf = surface(size)
    for t, _ in moments(stage):
        pixels(stage, surf, size, t)
    everything_shown(stage)


def _light(px: np.ndarray) -> np.ndarray:
    c = px[..., :3].astype(np.float32) / 255
    c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return c @ np.array([.2126, .7152, .0722], np.float32)


STAYS = 0.6  # seconds that a text must stand on the picture, at least
Left = dict[str, set[int]]  # a text of the plan: which of its words nobody could read yet


def _where(want: list[str], part: str) -> list[int]:
    """At which words of a text of the plan this part of it begins."""
    bare = [w.strip(".,;:!?()\"'\u201c\u201d\u2018\u2019") or w for w in part.split()]
    have = [w.strip(".,;:!?()\"'\u201c\u201d\u2018\u2019") or w for w in want]
    return [i for i in range(len(have) - len(bare) + 1) if have[i:i + len(bare)] == bare]


def _needed(words: list[str]) -> set[int]:
    """The words that must be read: those with a letter or digit, and a sign that stands before a number, as in "p < 0.05"."""
    return {i for i, w in enumerate(words) if any(c.isalnum() for c in w)
            or (set(w) <= set("<>=~+-\u2212\u2013\u00b1\u2264\u2265\u2248\u2260\u00d7") and any(c.isdigit() for c in "".join(words[i + 1:i + 2])))}


def _apart(boxes: dict[int, Any]) -> list[frozenset[int]]:
    """Texts in groups in which no two touch: a group can be left out of one frame together."""
    groups: list[list[int]] = []
    for n, r in boxes.items():
        g = next((g for g in groups if not any(skia.Rect.Intersects(r, boxes[k]) for k in g)), None)
        if g is None:
            groups.append(g := [])
        g.append(n)
    return [frozenset(g) for g in groups]


def _characters(glyphs: Any, full: np.ndarray, bare: np.ndarray, size: tuple[int, int]) -> set[int]:
    """The words of one text of which a character cannot be read: where its shape stands, most of the picture must change
    when the text is left out."""
    bad = set()
    for word, box, shape in glyphs:
        x0, y0, x1, y1 = (math.floor(box.left()), math.floor(box.top()), math.ceil(box.right()), math.ceil(box.bottom()))
        cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(size[0], x1), min(size[1], y1)
        if word in bad:
            continue
        if cx1 <= cx0 or cy1 <= cy0:
            bad.add(word)
            continue
        small = surface((x1 - x0, y1 - y0))  # the whole character, also what is off the picture
        c = small.getCanvas()
        c.translate(-x0, -y0)
        shape(c)
        ink = small.toarray()[..., 3].astype(np.float32)  # how much of each pixel the character fills
        letters = ink >= .7 * max(float(ink.max()), 1.0)
        a, b = _light(full[cy0:cy1, cx0:cx1]), _light(bare[cy0:cy1, cx0:cx1])
        changed = np.zeros(ink.shape, bool)
        changed[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0] = (np.maximum(a, b) + .05) / (np.minimum(a, b) + .05) >= 1.7
        if changed[letters].mean() < .8:
            bad.add(word)
    return bad


def _readable(stage: Stage, s: Any, surf: Any, size: tuple[int, int], t: float, left: Left) -> tuple[Left, set[str]]:
    """({text of the plan: the places of its words that can be read at t}, the texts that were drawn at all)."""
    stage.watch, stage.mute = [], frozenset()
    full = pixels(stage, surf, size, t)
    seen, stage.watch = stage.watch, None
    drawn: set[str] = set()
    use: dict[int, list[tuple[str, int]]] = {}  # a drawn text: the texts of the plan it shows, and from which word on
    count: dict[Any, int] = {}
    for n, (text, src, _, glyphs) in enumerate(seen):
        for x in left:
            for part, at in dict.fromkeys(src):
                if spots := _where(x.split(), part):  # a part that stands twice in x is drawn twice: the first is the first
                    k = count[x, part, at] = count.get((x, part, at), -1) + 1
                    drawn.add(x)
                    if left[x] and glyphs:
                        use.setdefault(n, []).append((x, spots[min(k, len(spots) - 1)] + at))
    boxes = {}
    for n in use:
        r = skia.Rect.MakeEmpty()
        for _, box, _ in seen[n][3]:
            r.join(box)
        boxes[n] = r
    good: Left = {x: set() for x in left}
    bad: Left = {x: set() for x in left}
    ruled: list[tuple[int, set[int]]] = []  # a drawn text and its words that cannot be read
    for group in _apart(boxes):
        stage.mute = group
        bare = pixels(stage, surf, size, t)
        stage.mute = frozenset()
        for n in group:
            text, _, z, glyphs = seen[n]
            lost = set(range(len(text.split()))) if z < 8 else _characters(glyphs, full, bare, size)  # 8 here is 16 on the picture
            ruled.append((n, lost))
    clear = [n for n, lost in ruled if not lost]
    for n, lost in ruled:
        text, _, z, _ = seen[n]
        if lost and any(seen[k][0] == text and math.hypot(boxes[k].centerX() - boxes[n].centerX(), boxes[k].centerY() - boxes[n].centerY()) < z * .4 for k in clear):
            continue  # the shadow of a text that can be read
        for x, at in use[n]:
            bad[x] |= {at + i for i in lost}
            good[x] |= {at + i for i in range(len(text.split()))}
    return {x: good[x] - bad[x] for x in left}, drawn


def everything_shown(stage: Stage) -> None:
    """The person said yes to the label and to every on_screen text, so each character of them must stand on the picture, readable,
    for a while. A sign without letters or digits, such as an arrow between spaces, may be drawn as a shape instead."""
    size = (stage.w // 2, stage.h // 2)
    surf = surface(size)
    try:
        for s in stage.scenes:
            a, b = s.time.start, s.time.end
            left = {x: _needed(x.split()) for x in s.must}
            n = min(60, max(4, round((b - a) / .3)))
            first = [b - .1, *([min(a + s.reveal_at + 1.2, b - .1), a + s.reveal_at - .05] if 0 < s.reveal_at < b - a else [])]
            drawn: set[str] = set()
            for t in [*first, *(a + (b - a) * (i + .5) / n for i in range(n))]:
                if not any(left.values()):
                    break
                now, some = _readable(stage, s, surf, size, t, left)
                drawn |= some
                if t - a >= STAYS and any(now[x] & left[x] for x in left):
                    before, _ = _readable(stage, s, surf, size, t - STAYS, left)
                    for x in left:
                        left[x] -= now[x] & before[x]
            if gone := [x for x, todo in left.items() if todo]:
                x = gone[0]
                why = (f"these words cannot be read on the picture for {STAYS:g} s: {' '.join(w for i, w in enumerate(x.split()) if i in left[x])}. They are covered, "
                       "off the picture, too small, gone too soon, or in a colour too close to what is behind them" if x in drawn else "it is never drawn. A drawing needs a text shape for it")
                raise MakerError(f"scene {s.id!r}: the script has {x!r}, but {why}. Correct the look, or take the text out of the plan")
    finally:
        stage.watch, stage.mute = None, frozenset()


def write(stage: Stage, o: Any, path: Path, music: bool, say: Any = lambda _: None) -> dict[str, Any]:
    size, enc = (o.size[0], o.size[1]), encoder()
    frames = round(stage.tm.total * o.fps)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".maker-") as tmp:
        part = Path(tmp) / ("out" + path.suffix.lower())
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{size[0]}x{size[1]}", "-r", f"{o.fps:g}", "-i", "-"]
        if o.audio:
            wav = Path(tmp) / "mix.wav"
            write_wav(wav, mix(stage.tm, music), OUT)
            cmd += ["-i", str(wav), "-af", _loudness(wav, o.loudness_lufs if o.loudness_lufs is not None else LOUDNESS)]
        webm = path.suffix.lower() == ".webm"
        if webm:
            cmd += ["-c:v", "libvpx-vp9", "-crf", "24", "-b:v", "0", "-row-mt", "1"]
        else:
            cmd += ["-c:v", enc, *(["-crf", "17", "-preset", "medium"] if enc == "libx264" else ["-b:v", "8M"])]
        cmd += ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
        if o.audio:
            cmd += ["-c:a", "libopus" if webm else "aac", "-b:a", "160k", "-ar", str(OUT)]
        cmd += ["-t", f"{stage.tm.total:g}", "-map_metadata", "-1"]
        if path.suffix.lower() in (".mp4", ".mov", ".m4v"):
            cmd += ["-movflags", "+faststart"]
        with tempfile.TemporaryFile(dir=tmp) as err:
            proc = subprocess.Popen([*cmd, str(part)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err)
            surf = surface(size)
            try:
                for i in range(frames):
                    proc.stdin.write(pixels(stage, surf, size, i / o.fps).tobytes())  # type: ignore[union-attr]
                    if i and i % max(1, frames // 4) == 0:
                        say(f"  {o.file}: {100 * i // frames}%")
                proc.stdin.close()  # type: ignore[union-attr]
                code = proc.wait()
            except BrokenPipeError:
                code = proc.wait() or 1
            except BaseException:
                proc.kill()
                proc.wait()
                raise
            if code:
                err.seek(0)
                raise MakerError("ffmpeg failed: " + err.read().decode(errors="replace").strip()[-300:])
        os.replace(part, path)
    return {"frames": frames, "encoder": "libvpx-vp9" if webm else enc}


def moments(stage: Stage) -> list[tuple[float, str]]:
    """The times worth looking at: each scene when it has built up, the countdown, after the reveal, and its end."""
    out = []
    for s in stage.scenes:
        a, b = s.time.start, s.time.end
        rows = [(min(a + 1.2, b - .1), "begins")]
        if s.time.answer_at is not None:
            rows.append(((s.time.question_end + s.time.answer_at) / 2, "countdown"))
        if s.reveal_at < b - a:
            rows.append((min(a + s.reveal_at + .15, b - .1), "reveal"))
        rows.append((b - .1, "end"))
        out += [(round(t, 2), f"{s.id} {n}") for t, n in rows]
    return out


def sheet(stage: Stage, path: Path) -> list[tuple[float, str]]:
    """A contact sheet for the agent and the person: one picture for each moment, with its time."""
    ms = moments(stage)
    tw = 480 if stage.wide else 300
    th, cols = tw * stage.h // stage.w, 4 if stage.wide else 6
    rows = -(-len(ms) // cols)
    out = skia.Surface(cols * (tw + 12) + 12, rows * (th + 48) + 12)
    c = out.getCanvas()
    c.clear(skia.ColorWHITE)
    big = surface((stage.w, stage.h))
    font = skia.Font(stage.fonts.faces["text"], 20)
    for i, (t, name) in enumerate(ms):
        canvas = big.getCanvas()
        stage.frame(canvas, t)
        x, y = 12 + (i % cols) * (tw + 12), 12 + (i // cols) * (th + 48)
        c.drawString(f"{t:g} s  {name}", x, y + 22, font, skia.Paint(AntiAlias=True, Color=skia.ColorBLACK))
        c.drawImageRect(big.makeImageSnapshot(), skia.Rect.MakeXYWH(x, y + 30, tw, th), skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear))
    path.parent.mkdir(parents=True, exist_ok=True)
    out.makeImageSnapshot().save(str(path), skia.kPNG)
    return ms
