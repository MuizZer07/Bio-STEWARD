"""The voice: Kokoro-82M (Apache-2.0) on this computer. Speech sounds come from the installed program espeak-ng, which is
called and not imported, like FFmpeg. Nothing is sent anywhere; only `steward-cuts setup` downloads, once."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np

from . import MakerError

RATE = 24000
LIMIT = 510
_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {
    "kokoro-v1.0.int8.onnx": "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
MODEL = "Kokoro-82M v1.0 (int8)"
_PAUSE = re.compile(r"([,.;:!?]+(?=\s|$)|[—…\"“”()])")


def home() -> Path:
    return Path(os.environ.get("STEWARD_CUTS_HOME") or Path.home() / ".cache" / "steward-cuts")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def measured() -> dict[str, str]:
    """The SHA-256 of the voice files that are here now."""
    return {n: sha(home() / n) for n in FILES if (home() / n).is_file()}


def ready(speaks: bool = True) -> list[str]:
    """What is missing, as the command or step that supplies it."""
    out = []
    for tool, pkg in (("ffmpeg", "ffmpeg"), ("ffprobe", "ffmpeg"), *([("espeak-ng", "espeak-ng")] if speaks else [])):
        if shutil.which(tool) is None:
            step = f"install {tool} (macOS: brew install {pkg}; Debian or Ubuntu: apt install {pkg})"
            out.append(step)
    if not speaks:
        return out
    have = measured()
    if len(have) < len(FILES):
        out.append("download the voice files, about 120 MB: steward-cuts setup")
    elif bad := [n for n in FILES if have[n] != FILES[n]]:
        out.append(f"{', '.join(bad)} is not the file that the maker knows; download it again: steward-cuts setup")
    return out


def fetch(open_url: Any = None) -> list[str]:
    """Download the voice files, each checked against its recorded SHA-256 before it gets its name."""
    from http.client import HTTPException
    from urllib.request import urlopen

    done = []
    home().mkdir(parents=True, exist_ok=True)
    for name, want in FILES.items():
        path = home() / name
        if path.is_file() and sha(path) == want:
            done.append(f"{name}: already here")
            continue
        part = path.with_name(name + f".{os.getpid()}.part")
        try:
            with (open_url or urlopen)(_BASE + name) as r, part.open("wb") as f:
                shutil.copyfileobj(r, f)
            got = sha(part)
            if got != want:
                raise MakerError(f"{name}: the download has SHA-256 {got}, not {want}; nothing was kept")
            part.replace(path)
        except (OSError, HTTPException) as e:
            raise MakerError(f"{name}: cannot be downloaded ({e})") from e
        finally:
            part.unlink(missing_ok=True)
        done.append(f"{name}: downloaded, SHA-256 correct")
    return done


def lang(language: str) -> str:
    if language.split("-")[0].lower() != "en":
        raise MakerError(f"language {language!r}: the maker speaks English only")
    return "en-gb" if language.lower() == "en-gb" else "en-us"


def phonemes(text: str, language: str, vocab: dict[str, int]) -> str:
    out = ""
    for i, part in enumerate(_PAUSE.split(text)):
        if i % 2:
            out = out.rstrip(" ") + part + " "
        elif part.strip():
            # the final newline matters: without it espeak-ng drops the last letter
            r = subprocess.run(["espeak-ng", "-q", "--ipa", "-v", language, "--stdin"], input=part.strip() + "\n",
                               capture_output=True, text=True, timeout=60)
            if r.returncode:
                raise MakerError(f"espeak-ng failed: {r.stderr.strip()[:200]}")
            out += " ".join(re.sub(r"\([a-z-]+\)", "", r.stdout).split()) + " "
    return "".join(c for c in " ".join(out.split()) if c in vocab)


def trim(a: np.ndarray) -> np.ndarray:
    loud = np.where(np.abs(a) > 0.01)[0]
    if not len(loud):
        raise MakerError("the voice gave silence for a sentence")
    return a[max(0, loud[0] - 400):loud[-1] + 1500]


class Kokoro:
    def __init__(self, name: str, speed: float, language: str) -> None:
        missing = ready()
        if missing:
            raise MakerError("the voice is not set up: " + "; ".join(missing))
        self.name, self.speed, self.language = name, speed, lang(language)
        self.vocab = json.loads((Path(__file__).parent / "phonemes.json").read_text(encoding="utf-8"))
        with np.load(home() / "voices-v1.0.bin", allow_pickle=False) as v:
            if name not in v:
                raise MakerError(f"no voice {name!r}; English voices: {', '.join(sorted(k for k in v if k[0] in 'ab'))}")
            self.style = v[name]
        self.files = measured()
        self.session: Any = None

    @property
    def id(self) -> str:
        return f"{MODEL}, voice {self.name}, speed {self.speed:g}"

    def say(self, text: str) -> np.ndarray:
        import onnxruntime as rt

        p = phonemes(text, self.language, self.vocab)
        tokens = [self.vocab[c] for c in p]
        if not tokens:
            raise MakerError(f"nothing to say in {text!r}")
        if len(tokens) > LIMIT:
            raise MakerError(f"the sentence is too long for the voice; split it: {text[:60]!r}")
        if self.session is None:
            self.session = rt.InferenceSession(str(home() / "kokoro-v1.0.int8.onnx"), providers=["CPUExecutionProvider"])
        kinds = {i.name: i.type for i in self.session.get_inputs()}
        ids = "input_ids" if "input_ids" in kinds else "tokens"
        out = self.session.run(None, {
            ids: np.array([[0, *tokens, 0]], dtype=np.int64),
            "style": np.asarray(self.style[min(len(tokens), len(self.style)) - 1], dtype=np.float32),
            "speed": np.array([self.speed], dtype=np.float32)})
        return trim(np.asarray(out[0], dtype=np.float32).ravel())


class Silent:
    """No voice: each sentence gets the time to read it, and the captions carry the words. Needs no espeak-ng and no voice files."""

    id, files = "none", dict[str, str]()

    def __init__(self, language: str) -> None:
        self.language = language

    def say(self, text: str) -> np.ndarray:
        return np.zeros(round(RATE * (0.5 + 0.36 * len(text.split()))), dtype=np.float32)


def write_wav(path: Path, a: np.ndarray, rate: int) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32767


def cached(voice: Any, text: str, folder: Path) -> np.ndarray:
    """One sentence, spoken once: an unchanged sentence keeps its recording and so its length."""
    key = hashlib.sha256(json.dumps([voice.id, voice.language, sorted(FILES.values()), text]).encode()).hexdigest()[:32]
    path = folder / f"{key}.wav"
    try:
        return read_wav(path)
    except (OSError, EOFError, wave.Error):  # not there, or damaged
        folder.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        write_wav(part, voice.say(text), RATE)
        part.replace(path)
    return read_wav(path)
