"""The sound: the voice, a quiet computed chord under it, and ticks for the countdown. No recording of anyone's music."""

from __future__ import annotations

from typing import Any

import numpy as np

from .timing import track
from .voice import RATE

OUT = 48000
_CHORDS = ((110, 164.8, 220, 277.2), (92.5, 138.6, 220, 277.2), (73.4, 146.8, 220, 293.7), (82.4, 164.8, 207.7, 246.9))


def mix(tm: Any, music: bool) -> np.ndarray:
    n = round(tm.total * OUT)
    t = np.arange(n) / OUT
    voice = track(tm)
    v = np.interp(t, np.arange(len(voice)) / RATE, voice) if len(voice) else np.zeros(n)
    bed, fx = np.zeros(n), np.zeros(n)
    if music:
        for i in range(int(tm.total / 4) + 1):
            a, b = i * 4 * OUT, min(n, (i * 4 + 5) * OUT)
            tt = t[a:b]
            x = tt - i * 4
            env = np.clip(x / 1.2, 0, 1) * np.clip((5 - x) / 1.2, 0, 1)
            for f in _CHORDS[i % 4]:
                bed[a:b] += env * np.sin(2 * np.pi * f * tt + .6 * np.sin(2 * np.pi * .2 * tt)) * (1 / f) ** .4
        bed *= .05 / max(1e-9, float(np.abs(bed).max())) * np.clip((tm.total - t) / 1.2, 0, 1)

    def blip(at: float, freq: float, length: float, gain: float) -> None:
        i = max(0, round(at * OUT))
        k = min(round(length * OUT), n - i)
        if k > 0:
            x = np.arange(k) / OUT
            fx[i:i + k] += gain * np.sin(2 * np.pi * freq * x) * np.exp(-x * 6 / length) * np.clip(x / .004, 0, 1)

    for s in tm.scenes:
        if music and s.start:
            blip(s.start, 420, .12, .05)
        if s.answer_at is not None:
            left = int(s.answer_at - s.question_end + 1e-6)
            for k in range(left, 0, -1):
                blip(s.answer_at - k, 880, .14, .10)
            blip(s.answer_at, 1320, .4, .10)
            blip(s.answer_at + .09, 1760, .45, .08)
    return np.clip(v * .8 + bed + fx, -1, 1).astype(np.float32)
