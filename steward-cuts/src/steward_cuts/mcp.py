"""Steward Cuts for desktop apps: seven tools over MCP (stdio). They run the same commands as the terminal, in one folder.

Long work runs as its own process, and the tools answer within seconds, because apps stop a call that takes too long. The app
gives data, never code: a drawing in Python is refused unless the person started the server with --allow-code."""

from __future__ import annotations

import atexit
import base64
import contextlib
import io
import os
import re
import signal
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from steward.fsutil import escapes_root, safe_write
from steward import video as vd, video_review as vr
from steward.mcp import PROTOCOL, Server, _error, _result
from steward.models import load_config
from steward.values import ValuesFile

from . import MakerError, __version__, drawing, look as lk, make as mk, studio, voice

GUIDE = Path(__file__).parent / "guide"
FILES = re.compile(r"^(theme\.toml|values\.toml|[a-z0-9][a-z0-9_-]{0,60}\.json)$")
KEEP = {mk.APPROVAL, mk.LOG, "values.json", "media.json", "review.toml", "video-package.json"}  # records: only the commands write or show them
POINTS = list(vr.QUESTIONS)
IMAGE_BYTES = 95_000
WAIT = 20.0
SETUP = "(setup)"  # no video can have this name

HELLO = ("Steward Cuts, part of Bio-STEWARD: finished short videos from an idea, a story, a case, a description or a result, on this computer. "
         "Call cuts_start first; it gives the instructions. Never invent the person's yes or their verdict. Nothing is uploaded.")


@dataclass
class Job:
    what: str
    proc: Any
    log: Path
    began: float
    had: dict[str, str]  # the videos of the plan before it began


def _obj(need: list[str], **props: Any) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "properties": props, "required": need}


_S = {"type": "string"}
_NAME = {"type": "string", "description": "the video's name, such as lost-letter"}
TOOLS: dict[str, tuple[str, dict[str, Any], bool]] = {  # name: (what it does, input, whether it only reads)
    "cuts_start": ("Start here. Gives the instructions, the folder and what is missing on this computer. download=true fetches the voice files "
                   "(about 120 MB, once); ask the person first.", _obj([], download={"type": "boolean"}), False),
    "cuts_write": ("Write or change a video: its plan (words, scenes, claims), its look and its drawings. Creates the video if it is new. "
                   "Gives the script to show to the person, or what is wrong.",
                   _obj(["name"], name=_NAME, kind={"type": "string", "enum": list(studio.KINDS)}, plan={**_S, "description": "the text of video.toml"},
                        look={**_S, "description": "the text of look.toml"},
                        about={**_S, "description": "one or two sentences for the text under the video; sources and disclosures are added"},
                        files={"type": "object", "additionalProperties": _S, "description": "drawings and theme: file name to text, such as {\"opening.json\": \"{…}\"}"}), False),
    "cuts_open": ("Without a name: the videos in the folder. With a name: its plan, look and drawings as they are now.", _obj([], name=_NAME), True),
    "cuts_preview": ("Speak the script, set the times and draw a contact sheet. No video file yet.", _obj(["name"], name=_NAME), False),
    "cuts_make": ("Make the video files. Only after the person has read the script and said yes: give their name, their exact words and the script code.",
                  _obj(["name", "approved_by", "their_words", "code"], name=_NAME, approved_by=_S, their_words=_S, code=_S), False),
    "cuts_status": ("How a preview or a video is getting on. Gives the contact sheet or the files and their checks when it is done.", _obj(["name"], name=_NAME, stop={"type": "boolean", "description": "true ends it; nothing is replaced"}), False),
    "cuts_verdict": ("Write down what the person said after watching the finished file, in their exact words. answers: point to approved, "
                     "changes-needed or not-applicable, only for points they spoke about. Points: " + ", ".join(POINTS) + ". The last two answers need a note.",
                     _obj(["name", "reviewer", "their_words", "answers"], name=_NAME, reviewer=_S, their_words=_S,
                          answers={"type": "object", "additionalProperties": _S},
                          notes={"type": "object", "additionalProperties": _S, "description": "point to what they said about it"}, file={**_S, "description": "which output, if there are several"}), False),
}


class Cuts(Server):
    def __init__(self, folder: Path, allow_code: bool = False) -> None:
        self.root, self.allow_code = folder, allow_code
        self.jobs: dict[str, Job] = {}
        self.seen: dict[Path, str] = {}  # the version of a file that the app last wrote or read
        atexit.register(self.stop)

    def stop(self) -> None:
        for j in self.jobs.values():
            if j.proc.poll() is None:
                j.proc.terminate()  # the maker then removes its unfinished files

    # ---- protocol
    def handle(self, msg: Any) -> dict[str, Any] | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            return _error(None, -32600, "invalid request")
        mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
        if "id" not in msg:
            return None
        if isinstance(mid, bool) or not isinstance(mid, (str, int)):
            return _error(None, -32600, "the request id must be a string or an integer")
        if method == "initialize":
            return _result(mid, {"protocolVersion": PROTOCOL, "capabilities": {"tools": {"listChanged": False}},
                                 "serverInfo": {"name": "steward-cuts", "title": "Steward Cuts", "version": __version__}, "instructions": HELLO})
        if method == "ping":
            return _result(mid, {})
        if method == "tools/list":
            return _result(mid, {"tools": [{"name": n, "description": d, "inputSchema": s, "annotations": {"readOnlyHint": r, "openWorldHint": False}}
                                           for n, (d, s, r) in TOOLS.items()]})
        if method != "tools/call":
            return _error(mid, -32601, f"method not found: {method}")
        if not isinstance(params, dict) or not isinstance(params.get("name"), str) or params["name"] not in TOOLS:
            return _error(mid, -32602, "tools/call needs the name of a tool")
        try:
            # stdout is the protocol: whatever a command prints becomes part of the answer
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
                content = self.run(params["name"], self._args(params["name"], params.get("arguments", {})))
        except (MakerError, OSError, ValueError, RecursionError) as e:
            return _result(mid, {"content": [{"type": "text", "text": str(e)}], "isError": True})
        return _result(mid, {"content": [c if isinstance(c, dict) else {"type": "text", "text": c} for c in content], "isError": False})

    @staticmethod
    def _args(name: str, args: Any) -> dict[str, Any]:
        schema = TOOLS[name][1]
        if not isinstance(args, dict):
            raise MakerError("arguments must be an object")
        if bad := sorted(set(args) - set(schema["properties"])):
            raise MakerError(f"unknown argument(s): {', '.join(bad)}")
        if gone := [k for k in schema["required"] if k not in args]:
            raise MakerError(f"needed: {', '.join(gone)}")
        for k, v in args.items():
            p = schema["properties"][k]
            ok = {"string": isinstance(v, str), "boolean": isinstance(v, bool),
                  "object": isinstance(v, dict) and all(isinstance(x, str) for x in v.values())}[p["type"]]
            if not ok or ("enum" in p and v not in p["enum"]):
                raise MakerError(f"{k} must be " + (f"one of {', '.join(p['enum'])}" if "enum" in p else f"of type {p['type']}, with texts" if p["type"] == "object" else f"of type {p['type']}"))
        return args

    def run(self, name: str, a: dict[str, Any]) -> list[Any]:
        return getattr(self, name.replace("cuts_", "do_"))(**a)

    # ---- tools
    def do_start(self, download: bool = False) -> list[Any]:
        missing = voice.ready()
        if download and any("voice files" in m or "download it again" in m for m in missing):
            self._begin(SETUP, "download", ["setup"])
        head = [f"Folder: {self.root}", "Ready." if not missing else "Missing on this computer (the person installs it, or say yes to a video without a voice):"]
        head += [f"- {m}" for m in missing]
        if self._busy(SETUP):
            head.append("The voice files are being downloaded. Call cuts_start again to see when they are here.")
        elif (j := self.jobs.get(SETUP)) and j.proc.returncode:
            head.append("The download failed: " + self._tail(j))
        head.append("Python drawings: " + ("allowed." if self.allow_code else "off. Draw with card = \"drawing\"."))
        return ["\n".join(head), *((GUIDE / f).read_text(encoding="utf-8") for f in ("SKILL.md", "cards.md", "drawing.md"))]

    def do_open(self, name: str | None = None) -> list[Any]:
        if name is None:
            if not (self.root / "steward.toml").is_file():
                return [f"No videos yet in {self.root}"]
            cfg = load_config(self.root)
            return ["\n".join(f"{n}  {self.root / v.dir}" for n, v in sorted(cfg.video.items())) or f"No videos yet in {self.root}"]
        folder = self._folder(name)
        out = []
        for p in sorted(folder.iterdir()):
            if p.is_file() and not p.is_symlink() and p.suffix in (".toml", ".json", ".py") and p.name not in KEEP and p.stat().st_size < 300_000:
                data = p.read_bytes()
                self.seen[p] = mk.sha(data)
                out.append(f"--- {p.name}\n{data.decode('utf-8', errors='replace')}")
        return out

    def do_write(self, name: str, kind: str | None = None, plan: str | None = None, look: str | None = None, files: dict[str, str] | None = None,
                 about: str | None = None) -> list[Any]:
        self._free(name)
        files = files or {}
        for f in files:
            if f in KEEP or not (FILES.fullmatch(f) or (self.allow_code and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,60}\.py", f))):
                raise MakerError(f"{f}: files are theme.toml, values.toml and drawings such as opening.json" + ("" if self.allow_code else "; Python drawings are off"))
        new = {"video.toml": plan, "look.toml": look, **files}
        new = {f: t for f, t in new.items() if t is not None}
        for f, text in new.items():
            self._valid(f, text)
        known = (self.root / "steward.toml").is_file() and name in load_config(self.root).video
        if known:
            vv = load_config(self.root).video[name]
            new = {vv.plan if f == "video.toml" else vv.values if f == "values.toml" else f: t for f, t in new.items()}
            folder = self._folder(name)
            for f in new:  # nothing is written unless everything may be
                mk.real(folder, f)
                old = folder / f
                if old.exists() and mk.sha(old.read_bytes()) != self.seen.get(old):
                    raise MakerError(f"{f} is not the version that you last wrote or read: a person may have edited it, or the times were set. "
                                     "Nothing was written. Call cuts_open, keep what they changed, and write again")
        else:
            if not kind:
                raise MakerError(f"{name} is new: also give its kind ({', '.join(studio.KINDS)})")
            studio.new(self.root, name, kind)
            folder = self._folder(name)
        for f, text in new.items():
            old, data = folder / f, text.encode("utf-8")
            if known and old.exists() and old.read_bytes() != data:  # the version before stays in the work folder
                was = old.read_bytes()
                safe_write(self.root, (folder / mk.WORK / "before" / f"{mk.sha(was)[:8]}-{f}").relative_to(self.root).as_posix(), was)
            safe_write(self.root, old.relative_to(self.root).as_posix(), data)
            self.seen[old] = mk.sha(data)
        if not known:
            for f in ("video.toml", "values.toml"):
                self.seen[folder / f] = mk.sha((folder / f).read_bytes())
        if plan is None and not known:
            return [f"Created {folder}", studio.NOTE[str(kind)], (folder / "video.toml").read_text(encoding="utf-8")]
        self._safe(name)
        job = mk.load(self.root, name)
        if not (folder / "look.toml").is_file():
            job.save("look.toml", lk.draft(job.plan))
            self.seen[folder / "look.toml"] = mk.sha((folder / "look.toml").read_bytes())
        kept = mk.describe(job, about)
        bad = mk.plan_problems(job, before_voice=True)
        text = mk.script_text(job)
        return ["Written. " + ("Still to correct before a video can be made:\n" + "\n".join(bad) if bad else "The plan passes its checks. Next: cuts_preview.") + kept,
                "The script, for the person to read:\n\n" + text]

    def do_preview(self, name: str) -> list[Any]:
        self._safe(name)
        self._begin(name, "preview", ["preview", name, "--repo", str(self.root)])
        return self.do_status(name)

    def do_make(self, name: str, approved_by: str, their_words: str, code: str) -> list[Any]:
        self._safe(name)
        self._free(name)
        self._one()
        job = mk.load(self.root, name)
        mk.ready_for_a_yes(job)
        mk.approve(job, approved_by, their_words, code)  # a wrong code is refused here, at once
        self._begin(name, "video", ["make", name, "--repo", str(self.root)])
        return self.do_status(name)

    def do_status(self, name: str, stop: bool = False) -> list[Any]:
        folder = self._folder(name)
        j = self.jobs.get(name)
        if stop and j is not None and j.proc.poll() is None:
            j.proc.terminate()
            j.proc.wait(20)
            del self.jobs[name]
            if new := sorted(f for f, h in self._videos(name).items() if j.had.get(f) != h):
                return [f"Stopped the {j.what} of {name}, but {', '.join(new)} was already written and is new. It was not measured or checked: call cuts_make again."]
            return [f"Stopped the {j.what} of {name}. No video was replaced."]
        if j is None:
            done = sorted(p.name for p in folder.iterdir() if p.suffix.lower() in (".mp4", ".mov", ".m4v", ".webm", ".mkv"))
            return [f"Nothing is running for {name}. Files in {folder}: {', '.join(done) or 'no video yet'}"]
        with contextlib.suppress(subprocess.TimeoutExpired):
            j.proc.wait(WAIT)
        text = self._tail(j)
        if j.proc.poll() is None:
            return [f"The {j.what} is still being made ({time.monotonic() - j.began:.0f} s). Call cuts_status again.\n{text}"]
        if j.proc.returncode:
            raise MakerError(f"The {j.what} was not finished:\n{text}")
        if j.what == "preview":
            sheets = sorted((folder / mk.WORK).glob("sheet-*.png"))
            return [text + "\nNothing may overlap, be cut off or be empty. The times in the plan are now set: before you change the plan, call cuts_open.", *(self._image(p) for p in sheets)]
        return [f"{text}\nFolder: {folder}\nTell the person where the file is, and ask them to watch it with sound. You cannot hear the voice."]

    def do_verdict(self, name: str, reviewer: str, their_words: str, answers: dict[str, str], notes: dict[str, str] | None = None,
                   file: str | None = None) -> list[Any]:
        from steward.cli import main as steward

        self._folder(name)
        argv = ["video", "review", name, "--repo", str(self.root), f"--reviewer={reviewer}", f"--words={their_words}"]
        point = lambda k: "_".join(k.strip().lower().replace("-", " ").split())  # noqa: E731
        argv += [f"--answer={point(k)}={v}" for k, v in answers.items()] + [f"--note={point(k)}={v}" for k, v in (notes or {}).items()]
        argv += ([f"--file={file}"] if file else [])
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
            try:
                code = steward(argv)
            except SystemExit as e:
                code = e.code
        if code:
            raise MakerError(out.getvalue().strip() or "the verdict was not written")
        return [out.getvalue()]

    # ---- helpers
    def _valid(self, f: str, text: str) -> None:
        """Checks a file before anything is written."""
        if len(text.encode("utf-8")) > (200_000 if f.endswith(".json") else 60_000):
            raise MakerError(f"{f} is too large. Nothing was written")
        try:
            if f == "video.toml":
                lk.parse(text, f, vd.VideoPlan)
            elif f == "look.toml":
                look = lk.parse(text, f, lk.Look)
                if not self.allow_code and any(s.card == "custom" for s in look.scenes):
                    raise MakerError("look.toml has a custom card, which is Python code. Use card = \"drawing\"")
            elif f == "theme.toml":
                lk.parse(text, f, lk.Theme)
            elif f == "values.toml":
                lk.parse(text, f, ValuesFile)
            elif f.endswith(".json"):
                drawing.parse(text, f)
        except MakerError as e:
            raise MakerError(f"{e}. Nothing was written") from e

    def _folder(self, name: str) -> Path:
        if not (self.root / "steward.toml").is_file() or name not in (cfg := load_config(self.root)).video:
            raise MakerError(f"there is no video {name!r} in {self.root}")
        vv = cfg.video[name]
        if escapes_root(vv.dir):
            raise MakerError("the video's folder is outside")
        mk.real(self.root, vv.dir)
        return self.root / vv.dir

    def _videos(self, name: str) -> dict[str, str]:
        """The video files in the video's folder, with their hashes."""
        return {p.relative_to(folder).as_posix(): voice.sha(p) for folder in (self._folder(name),) for p in folder.rglob("*")
                if p.suffix.lower() in (".mp4", ".mov", ".m4v", ".webm", ".mkv") and p.is_file() and not p.is_symlink()
                and not any(x.startswith(".maker") for x in p.relative_to(folder).parts)}

    def _safe(self, name: str) -> None:
        """No code runs from an app unless the person allowed it."""
        path = self._folder(name) / "look.toml"
        if self.allow_code or not path.is_file():
            return
        if any(isinstance(s, dict) and s.get("card") == "custom" for s in tomllib.loads(path.read_text(encoding="utf-8")).get("scenes", [])):
            raise MakerError("look.toml has a custom card, which is Python code. Use card = \"drawing\", or let the person start Steward Cuts with --allow-code")

    def _busy(self, name: str) -> bool:
        return (j := self.jobs.get(name)) is not None and j.proc.poll() is None

    def _free(self, name: str) -> None:
        if self._busy(name):
            raise MakerError(f"the {self.jobs[name].what} of {name} is still being made; call cuts_status")

    def _one(self) -> None:
        if other := [n for n in self.jobs if n != SETUP and self._busy(n)]:
            raise MakerError(f"one at a time: {other[0]} is still being made; cuts_status with stop = true ends it")

    def _begin(self, name: str, what: str, argv: list[str]) -> None:
        self._free(name)
        if name != SETUP:
            self._one()
        folder = self.root / mk.WORK if name == SETUP else self._folder(name) / mk.WORK
        mk.real(folder.parent, mk.WORK)
        folder.mkdir(parents=True, exist_ok=True)
        had = self._videos(name) if name != SETUP else {}
        log = folder / "job.log"
        log.unlink(missing_ok=True)
        with log.open("wb") as f:  # -P: nothing is imported from the current folder
            proc = subprocess.Popen([sys.executable, "-P", "-m", "steward_cuts.cli", *argv], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                                    env={**os.environ, "STEWARD_CUTS_SERVER": str(os.getpid())})
        self.jobs[name] = Job(what, proc, log, time.monotonic(), had)

    @staticmethod
    def _tail(j: Job) -> str:
        return j.log.read_text(encoding="utf-8", errors="replace")[-6000:].strip()

    @staticmethod
    def _image(path: Path) -> dict[str, Any]:
        """The contact sheet, small enough for an app; the full one stays in the folder."""
        import skia

        img = skia.Image.open(str(path))
        for width, quality in ((1500, 80), (1300, 72), (1100, 66), (900, 60), (700, 50)):
            k = min(1.0, width / img.width())
            surf = skia.Surface(round(img.width() * k), round(img.height() * k))
            with surf as c:
                c.drawImageRect(img, skia.Rect.MakeWH(surf.width(), surf.height()), skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear))
            data = bytes(surf.makeImageSnapshot().encodeToData(skia.kJPEG, quality))
            if len(data) <= IMAGE_BYTES:
                break
        return {"type": "image", "data": base64.b64encode(data).decode(), "mimeType": "image/jpeg"}


def find_programs() -> None:
    """An app that was started from the desktop does not know where Homebrew puts ffmpeg and espeak-ng."""
    have = os.environ.get("PATH", "").split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join([*have, *(p for p in ("/opt/homebrew/bin", "/usr/local/bin") if p not in have and os.path.isdir(p))])


def serve(folder: Path, allow_code: bool = False) -> int:
    find_programs()
    server = Cuts(folder, allow_code)
    for s in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, s):
            signal.signal(getattr(signal, s), lambda *_: sys.exit(0))
    out = sys.stdout
    try:
        server.serve(sys.stdin.buffer, out)
    finally:
        server.stop()
    return 0
