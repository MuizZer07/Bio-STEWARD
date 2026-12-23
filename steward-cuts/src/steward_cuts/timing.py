"""Times come from the measured voice. This writes them into video.toml, and nothing else in it, and makes the captions."""

from __future__ import annotations

import copy
import math
import re
import tomllib
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import MakerError, words
from .voice import RATE

LEAD, GAP, TAIL, LAST = 0.3, 0.25, 0.7, 2.2
MIN_PAUSE = 3.0
READ, SEEN = 0.8, 1.3  # seconds that a finished card, and a reveal, stay to be read


@dataclass
class Line:
    start: float
    end: float
    shown: str
    audio: Any


@dataclass
class SceneTime:
    id: str
    start: float
    end: float = 0.0
    lines: list[Line] = field(default_factory=list)
    question_end: float | None = None
    answer_at: float | None = None


@dataclass
class Timing:
    scenes: list[SceneTime]
    captions: list[tuple[float, float, str, bool]]
    total: float


def answer_index(scene: Any, sentences: list[str]) -> int:
    asked = [i for i, s in enumerate(sentences) if "?" in s]
    if not asked or asked[-1] == len(sentences) - 1:
        raise MakerError(f"scene {scene.id!r}: a quiz needs a question that ends with '?' and then the answer, in the narration")
    return asked[-1] + 1


def least(scene: Any, card: Any, starts: list[float]) -> float:
    """The seconds that a card needs until its last part stands still, and can be read."""
    second = card.second_heading if card.second_heading is not None else scene.kind == "quiz"
    n = max(1, len(scene.on_screen) - 1 - (card.tag is not None) - bool(second))
    last = {"title": .35 * n + .4, "numbers": .05 + .3 * n + .4, "bars": 1.4 + .35 * n, "grid": 1.4, "document": 1.2, "reference": .1 + .25 * n + .4,
            "checklist": (starts[-1] if len(starts) == n else .35 * n) + .35, "end": .4 + .35 * n + .4}.get(card.card, 0)
    return last + READ if last else 0


def build(plan: Any, values: dict[str, str], look: Any, speak: Any) -> Timing:
    """speak(text) gives the samples of one sentence."""
    t, scenes, caps = 0.0, [], []
    for n, s in enumerate(plan.scenes):
        st = SceneTime(s.id, round(t, 2))
        t += LEAD
        sents = words.sentences(s.narration)
        answer = answer_index(s, sents) if s.kind == "quiz" else -1
        for i, raw in enumerate(sents):
            if i == answer:
                st.question_end = round(math.ceil(t * 100) / 100, 2)
                t = st.question_end + max(s.min_pause_s or 0, MIN_PAUSE) + 0.1
                st.answer_at = round(math.floor(t * 100) / 100, 2)
            try:
                audio = speak(words.spoken(raw, values, look.say))
            except MakerError as e:
                raise MakerError(f"scene {s.id!r}: {e}") from e
            end = t + len(audio) / RATE
            st.lines.append(Line(round(t, 3), round(end, 3), words.shown(raw, values), audio))
            gs = words.groups(raw, values, look.key)
            weight = [len(g.spoken) + 2 for g in gs]
            at = t
            for g, w in zip(gs, weight):
                stop = at + (end - t) * w / sum(weight)
                caps.append((round(at, 3), round(stop, 3), g.shown, g.key))
                at = stop
            t = end + (GAP if i < len(sents) - 1 and i + 1 != answer else 0)
        t += LAST if n == len(plan.scenes) - 1 else TAIL
        card, seen = look.scene(s.id), least(s, look.scene(s.id), [ln.start - st.start for ln in st.lines])
        t = max(t, st.start + max(card.min_s or (0 if sents else 3), seen))
        if card.kind_reveals and card.reveal_sentence <= len(st.lines):
            t = max(t, st.lines[card.reveal_sentence - 1].start + SEEN)
        if st.answer_at is not None:
            t = max(t, st.answer_at + SEEN)
        t = math.ceil(t * 10 - 1e-9) / 10
        st.end = round(t, 2)
        scenes.append(st)
    return Timing(scenes, caps, round(t, 2))


def _set(line: str, key: str, value: str) -> str | None:
    m = re.match(rf"^(\s*{key}\s*=\s*)[^#\n]*?(\s*(?:#.*)?)$", line)
    return m.group(1) + value + m.group(2) if m else None


def write_plan(text: str, tm: Timing) -> str:
    """The plan's text with the measured times. Every other value and comment stays; it refuses when it cannot be sure."""
    before = tomllib.loads(text)
    want = copy.deepcopy(before)
    want["duration_s"] = tm.total
    updates = []
    for s, st in zip(want["scenes"], tm.scenes):
        u = {"start_s": st.start, "end_s": st.end}
        if st.question_end is not None:
            u |= {"question_end_s": st.question_end, "answer_at_s": st.answer_at}
        s.update(u)
        updates.append(u)
    if want == before:
        return text
    end = "\r" if "\r\n" in text else ""
    lines, out, where = text.split("\n"), [], -1  # where: -1 head, None another table, else the scene's number
    seen: set[str] = set()
    count = -1

    def close() -> None:
        todo = {"duration_s": tm.total} if where == -1 else updates[where] if where is not None and where < len(updates) else {}
        left = [f"{k} = {v:g}{end}" for k, v in todo.items() if k not in seen]
        at = len(out)
        while at and not out[at - 1].strip():
            at -= 1
        out[at:at] = left

    for line in lines:
        head = re.match(r"^\s*\[+\s*([A-Za-z0-9_.\"-]+)\s*\]+", line)
        if head:
            close()
            seen = set()
            if re.match(r"^\s*\[\[\s*scenes\s*\]\]", line):
                count += 1
                where = count
            else:
                where = None
        elif where is not None:
            for k, v in ({"duration_s": tm.total} if where == -1 else updates[where] if where < len(updates) else {}).items():
                new = _set(line, k, f"{v:g}")
                if new is not None:
                    line = new
                    seen.add(k)
        out.append(line)
    close()
    new = "\n".join(out)
    try:
        same = tomllib.loads(new) == want
    except tomllib.TOMLDecodeError:
        same = False
    if not same:
        raise MakerError("the times cannot be written into video.toml safely; write each scene as its own [[scenes]] table with one key a line")
    return new


def _clock(x: float, sep: str) -> str:
    ms = round(x * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}"


def captions(tm: Timing, vtt: bool) -> str:
    sep = "." if vtt else ","
    cues = [ln for s in tm.scenes for ln in s.lines]
    body = "\n".join(f"{n}\n{_clock(c.start, sep)} --> {_clock(c.end, sep)}\n{c.shown}\n" for n, c in enumerate(cues, 1))
    return ("WEBVTT\n\n" if vtt else "") + body


def track(tm: Timing) -> np.ndarray:
    out = np.zeros(round(tm.total * RATE), dtype=np.float32)
    for s in tm.scenes:
        for ln in s.lines:
            i = round(ln.start * RATE)
            out[i:i + len(ln.audio)] += ln.audio[:len(out) - i]
    return out
