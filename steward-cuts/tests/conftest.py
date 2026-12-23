from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytest

EXAMPLE = Path(__file__).resolve().parents[1] / "example"


class Tone:
    """A stand-in for the voice: 0.32 s for each word. It keeps what it was asked to say."""

    id, language = "test tone", "en-us"

    def __init__(self) -> None:
        self.said: list[str] = []

    def say(self, text: str) -> np.ndarray:
        self.said.append(text)
        n = int(24000 * .32 * len(text.split()))
        return (0.3 * np.sin(np.arange(n) * 2 * np.pi * 220 / 24000)).astype(np.float32)


@pytest.fixture
def tone() -> Tone:
    return Tone()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "p"
    shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns(".maker", ".steward", "*.mp4", "*.srt", "values.json", "media.json",
                                                                 "script-approval.json", "render-log.json", "review.toml", "__pycache__"))
    return root


def edit(path: Path, *pairs: tuple[str, str]) -> None:
    s = path.read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) >= 1, a
        s = s.replace(a, b)
    path.write_text(s, encoding="utf-8")
