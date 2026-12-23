"""Finished video files (1.5.0): `steward video measure` and R-97.

`measure` is the only code here that starts a program: the FFmpeg that is installed on the computer, with network
protocols off. It writes `media.json`: what each file is (SHA-256, measurements) and which inputs were current when it
was recorded. That is a declaration. It does not show that the renderer used those inputs. R-97 only reads.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, ValidationError

from .fsutil import canonical_json, sha256_bytes, sha256_file
from .models import Hex64, Strict, Text
from .video import VideoPlan, _each, registry, scene_texts

RECORD = "media.json"
_REAL = Annotated[float, Field(allow_inf_nan=False)]


class Measured(Strict):
    width: int
    height: int
    fps: _REAL
    duration_s: _REAL
    audio: bool
    loudness_lufs: _REAL | None = None


class Inputs(Strict):
    script: Hex64
    values: Hex64
    captions: Hex64 | None = None


class OutputRecord(Strict):
    sha256: Hex64
    measured: Measured
    tools: dict[str, str] = Field(default_factory=dict)
    inputs: Inputs
    inputs_unaffected: list[Text] = Field(default_factory=list)  # why an input changed without a new render


class MediaRecord(Strict):
    schema_: Literal["steward.video_media/0.1"] = Field(alias="schema")
    video: Text
    outputs: dict[str, OutputRecord] = Field(default_factory=dict)


class MeasureError(RuntimeError):
    pass


class ToolMissing(MeasureError):
    pass


# ---------------------------------------------------------------- the declared inputs
SCENE_FIELDS = ("kind", "start_s", "end_s", "question_end_s", "answer_at_s", "narration", "on_screen", "representation", "label")


def _hash(doc: Any) -> str:
    return sha256_bytes(canonical_json(doc).encode())


def used_keys(plan: VideoPlan) -> list[str]:
    from .video_text import MARKER

    return sorted({m.group(2).strip() for s in plan.scenes for _, t in scene_texts(s) for m in MARKER.finditer(t) if m.group(1) == "v"})


def inputs(ctx: Any, name: str, vv: Any, plan: VideoPlan, o: Any) -> tuple[dict[str, str | None], list[str]]:
    """({script, values, captions: hash}, the value keys that cannot be computed). Claims, IDs, the purpose and the
    description are not inputs of a render."""
    script = {"language": plan.language, "size": o.size, "fps": o.fps, "format": o.format, "audio": o.audio,
              "scenes": [{f: getattr(s, f) for f in SCENE_FIELDS} for s in plan.scenes]}
    keys = used_keys(plan)
    comp = registry(ctx, name, vv)[1] if keys else None
    missing = [k for k in keys if comp is None or k not in comp.text]
    cap = vv.rel(o.captions) if o.captions else None
    return {"script": _hash(script), "values": _hash({k: comp.text[k] for k in keys if k not in missing} if comp else {}),
            "captions": sha256_bytes(ctx.read(cap)) if cap and (ctx.root / cap).is_file() else None}, missing


def file_sha(ctx: Any, rel: str) -> str:
    """A finished file's SHA-256, read once per check and never held in memory."""
    key = f"videosha:{rel}"
    if key not in ctx.values_cache:
        ctx.values_cache[key] = ctx.inputs[rel] = sha256_file(ctx.root / rel)
    return ctx.values_cache[key]


def load(ctx: Any, vv: Any) -> tuple[MediaRecord | None, str | None]:
    """(the record, why it cannot be read)."""
    rel = vv.rel(RECORD)
    if not (ctx.root / rel).is_file():
        return None, None
    try:
        return MediaRecord.model_validate_json(ctx.read(rel)), None
    except (ValidationError, ValueError, OSError) as e:
        return None, str(e).splitlines()[0]


# ---------------------------------------------------------------- measuring
def _run(tool: str, *args: str, timeout: float = 900) -> subprocess.CompletedProcess[str]:
    path = shutil.which(tool)
    if path is None:
        raise ToolMissing(f"{tool} is not installed; install FFmpeg (https://ffmpeg.org), then run this again")
    try:
        return subprocess.run([path, *args], capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise MeasureError(f"{tool} did not finish: {type(e).__name__}") from e


def _version(tool: str) -> str:
    m = re.match(rf"{tool} version (\S+)", _run(tool, "-version", timeout=30).stdout)
    return m.group(1) if m else "unknown"


def _rate(text: str) -> float:
    a, _, b = text.partition("/")
    return float(a) / float(b or 1)


# no network, and only containers that hold their own streams: a playlist would open other files
ONLY = ("-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,webm")


def probe(path: Path) -> dict[str, Any]:
    out = _run("ffprobe", "-v", "error", *ONLY, "-show_entries",
               "stream=codec_type,width,height,avg_frame_rate:stream_disposition=attached_pic:stream_side_data=rotation:format=duration",
               "-of", "json", str(path))
    try:
        doc = json.loads(out.stdout) if out.returncode == 0 else {}
        streams = doc.get("streams", [])
        v = next(s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic"))
        w, h = int(v["width"]), int(v["height"])
        turn = next((float(x["rotation"]) for x in v.get("side_data_list", []) if "rotation" in x), 0.0)
        if round(turn) % 180:
            w, h = h, w  # as a player shows it
        seconds = float(doc["format"]["duration"])
        if not 0 < seconds < 1e7:
            raise ValueError("no usable length")
        return {"width": w, "height": h, "fps": round(_rate(v["avg_frame_rate"]), 3), "duration_s": round(seconds, 3),
                "audio": any(s.get("codec_type") == "audio" for s in streams), "loudness_lufs": None}
    except (StopIteration, KeyError, ValueError, TypeError, ZeroDivisionError, AttributeError):
        raise MeasureError(f"{path.name}: ffprobe finds no readable video in it") from None


def loudness(path: Path) -> float | None:
    """Integrated loudness (EBU R 128), or None when it cannot be read."""
    try:
        out = _run("ffmpeg", "-nostdin", "-hide_banner", "-nostats", *ONLY, "-i", str(path),
                   "-map", "0:a:0", "-af", "ebur128=framelog=verbose", "-f", "null", "-")  # `quiet` is not in FFmpeg 5
    except MeasureError:
        return None
    found = re.findall(r"^\s*I:\s+(-?\d+(?:\.\d+)?) LUFS", out.stderr, re.M) if out.returncode == 0 else []
    return float(found[-1]) if found else None


def measure(ctx: Any, name: str, vv: Any, plan: VideoPlan, reason: str | None) -> tuple[MediaRecord, list[str], list[str]]:
    """(the new record, lines to print, refusals). Nothing is written here."""
    old, broken = load(ctx, vv)
    if broken:
        raise MeasureError(f"{vv.rel(RECORD)} cannot be read ({broken}); correct it, or remove it to start again")
    rows = dict(old.outputs) if old else {}
    done, refused = [], []
    probe_version = _version("ffprobe")
    now_named = {o.file for o in plan.outputs}
    for o in plan.outputs:
        path = ctx.root / vv.rel(o.file)
        if not path.is_file():
            refused.append(f"{o.file}: the file does not exist")
            continue
        now, missing = inputs(ctx, name, vv, plan, o)
        if missing:
            refused.append(f"{o.file}: the value(s) {', '.join(missing)} cannot be computed")
            continue
        try:
            digest = sha256_file(path)
        except OSError as e:
            refused.append(f"{o.file}: cannot be read ({type(e).__name__})")
            continue
        was, reasons = rows.get(o.file), []
        if was is None or was.sha256 != digest:  # the same file under a new name is still the same render
            was = next((r for f, r in rows.items() if r.sha256 == digest and f not in now_named), was)
        if was is not None and was.sha256 == digest:
            reasons = list(was.inputs_unaffected)
            changed = [k for k, v in was.inputs.model_dump().items() if v is not None and v != now[k]]
            if changed and not reason:
                refused.append(f"{o.file}: {', '.join(changed)} changed, but the file did not. Render it again, or say why the "
                               "change does not affect it with --inputs-unaffected \"REASON\"")
                continue
            if changed and reason:
                reasons.append(f"{', '.join(changed)}: {reason}")
        try:
            m = probe(path)
        except ToolMissing:
            raise
        except MeasureError as e:  # the other outputs are still recorded
            refused.append(str(e))
            continue
        tools = {"ffprobe": probe_version}
        if m["audio"] and o.loudness_lufs is not None:
            m["loudness_lufs"] = loudness(path)
            if m["loudness_lufs"] is not None:
                tools["ffmpeg"] = _version("ffmpeg")
        rows[o.file] = OutputRecord(sha256=digest, measured=Measured(**m), tools=tools, inputs=Inputs(**now), inputs_unaffected=reasons)
        loud = "" if m["loudness_lufs"] is None else f", {m['loudness_lufs']:g} LUFS"
        done.append(f"{o.file}: {m['width']}x{m['height']}, {m['fps']:g} fps, {m['duration_s']:g} s, {'audio' if m['audio'] else 'no audio'}{loud}")
    return MediaRecord(schema="steward.video_media/0.1", video=name, outputs=rows), done, refused


# ---------------------------------------------------------------- R-97
def r97(ctx: Any) -> list[Any]:
    """R-97 video.media. It reads files and the record; it never starts a tool."""
    from .models import SENTINELS
    from .rules import _reason, result
    from .status import Status, combine

    def one(name: str, vv: Any, plan: VideoPlan, rel: str) -> Any:
        causes: list[Any] = []
        details: list[dict[str, Any]] = []

        def add(status: Any, code: str, value: str, message: str) -> None:
            if status is not None:
                causes.append(status)
            details.append({"code": code, "value": value, "message": message})

        rec, broken = load(ctx, vv)
        if broken:
            add(Status.FAIL, "R-97.record_invalid", vv.rel(RECORD), broken)
        if not plan.outputs:
            add(Status.INCOMPLETE, "R-97.no_output", "outputs", "the plan declares no output file yet")
        for o in plan.outputs if not broken else []:
            path = vv.rel(o.file)
            row = rec.outputs.get(o.file) if rec else None
            here = (ctx.root / path).is_file()
            if row is None:
                if not here:
                    add(Status.INCOMPLETE, "R-97.not_rendered", o.file, "the file does not exist yet")
                elif shutil.which("ffprobe") is None:
                    add(Status.UNKNOWN, "R-97.tool_missing", o.file, "FFmpeg is not installed, so the file cannot be measured")
                else:
                    add(Status.INCOMPLETE, "R-97.not_measured", o.file, f"run: steward video measure {name}")
                continue
            if not here:
                add(Status.UNKNOWN, "R-97.file_absent", o.file, "measured earlier, but the file is not here to compare")
            else:
                digest = file_sha(ctx, path)
                if digest != row.sha256:
                    add(Status.FAIL, "R-97.other_file", o.file, f"the record is for another version of the file; run: steward video measure {name}")
                    continue
            m = row.measured
            if [m.width, m.height] != o.size:
                add(Status.FAIL, "R-97.size_differs", o.file, f"{m.width}x{m.height}, planned {o.size[0]}x{o.size[1]}")
            if abs(m.fps - o.fps) > 0.01:
                add(Status.FAIL, "R-97.fps_differs", o.file, f"{m.fps:g} frames a second, planned {o.fps:g}")
            if plan.duration_s in SENTINELS:
                add(Status.UNKNOWN, "R-97.length_unknown", o.file, "the plan does not say how long the video is")
            elif abs(m.duration_s - plan.duration_s) > plan.duration_tolerance_s + 1e-6:
                add(Status.FAIL, "R-97.duration_differs", o.file, f"{m.duration_s:g} s, planned {plan.duration_s:g} s \u00b1 {plan.duration_tolerance_s:g} s")
            if m.audio != o.audio:
                add(Status.FAIL, "R-97.audio_differs", o.file, f"the file has {'' if m.audio else 'no '}audio; the plan says otherwise")
            elif o.audio and o.loudness_lufs is None:
                add(None, "R-97.loudness_not_requested", o.file, "the plan names no loudness, so it was not assessed")
            elif o.audio and m.loudness_lufs is None:
                add(Status.UNKNOWN, "R-97.loudness_missing", o.file, "the loudness was not measured")
            elif o.audio and abs(m.loudness_lufs - o.loudness_lufs) > o.loudness_tolerance + 1e-6:
                add(Status.FAIL, "R-97.loudness_differs", o.file, f"{m.loudness_lufs:g} LUFS, planned {o.loudness_lufs:g} \u00b1 {o.loudness_tolerance:g}")
            now, missing = inputs(ctx, name, vv, plan, o)
            was = row.inputs.model_dump()
            if missing:
                add(Status.UNKNOWN, "R-97.values_unavailable", o.file, f"{', '.join(missing)} cannot be computed, so a change cannot be ruled out")
            stale = [k for k, v in was.items() if v is not None and v != now[k] and not (k == "values" and missing)]
            if stale:
                add(Status.FAIL, "R-97.stale_render", o.file, f"changed since the file was recorded: {', '.join(stale)}. Render it again")
            if was["captions"] is None and now["captions"] is not None:
                add(Status.INCOMPLETE, "R-97.captions_not_recorded", o.file, f"captions were added later; run: steward video measure {name}")
            for why in row.inputs_unaffected:
                add(None, "R-97.inputs_unaffected", o.file, f"declared not to affect the render: {why}")
        status = combine(causes)
        return result("R-97", rel, status, _reason(
            status, f"video '{name}': a file, its record and the plan do not agree", f"video '{name}': a file is not rendered or not measured yet",
            f"video '{name}': a measurement or an input is not known",
            f"video '{name}': {len(plan.outputs)} file(s) match their record, the declared inputs and the plan"), details, ctx.evidence(rel))
    return _each(ctx, "R-97", one)
