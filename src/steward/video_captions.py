"""Captions (1.5.0, R-30): SRT and WebVTT files, and their words against the script. Offline text comparison only."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Any

from . import video_text as vt

_TIME = r"(?:(\d{2,4}):)?([0-5]\d):([0-5]\d)[.,](\d{3})"
# what a player hides; any other text in angle brackets is shown or lost, so it is compared
_TAG = re.compile(r"</?(?:i|b|u|s|em|strong|ruby|rt)(?:\.[^<>\s]*)?\s*>|</?(?:font|c|v|lang)(?:[\s.][^<>]*)?>|<(?:\d{2,4}:)?\d\d:\d\d\.\d{3}>|\{\\[^{}]*\}", re.I)
_LINE = re.compile(rf"\s*{_TIME}\s+-->\s+{_TIME}(?:\s+.*)?")
_NOT = {"not", "no", "never", "none", "nothing", "nobody", "neither", "nor", "without"}
_IRREGULAR = {"can't": "can not", "cannot": "can not", "won't": "will not", "shan't": "shall not"}


class CaptionError(ValueError):
    pass


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


def parse(data: bytes, name: str) -> list[Cue]:
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise CaptionError("not UTF-8 text") from None
    vtt = name.lower().endswith(".vtt")
    blocks = [b.split("\n") for b in re.split(r"\n(?:[ \t]*\n)+", text.strip("\n")) if b.strip()]
    if vtt:
        if not blocks or not re.match(r"WEBVTT(?:[ \t]|$)", blocks[0][0]):
            raise CaptionError("a .vtt file starts with WEBVTT")
        if any("-->" in line for line in blocks[0]):
            raise CaptionError("an empty line must follow the WEBVTT header, or the first caption is lost")
        blocks = [b for b in blocks[1:] if not re.match(r"(?:NOTE|STYLE|REGION)(?:\s|$)", b[0])]
    cues = []
    for n, b in enumerate(blocks, start=1):
        at = 0 if "-->" in b[0] else 1
        m = _LINE.fullmatch(b[at]) if len(b) > at else None
        if m is None or (at and not vtt and not b[0].strip().isdigit()):
            raise CaptionError(f"caption {n} has no valid time line")
        if vtt and "," in b[at].split("-->")[0] + b[at].split("-->")[1].split()[0]:
            raise CaptionError(f"caption {n}: a .vtt time uses a point, not a comma")
        t = [int(x or 0) for x in m.groups()]
        words = re.sub(r"<rt>([^<>]*)(?:</rt>)?", r" [\1] ", re.sub(r"<br\s*/?>", " ", " ".join(b[at + 1:]), flags=re.I), flags=re.I)
        words = _TAG.sub("", words)
        if vtt:
            words = html.unescape(words)
        cues.append(Cue(t[0] * 3600 + t[1] * 60 + t[2] + t[3] / 1000, t[4] * 3600 + t[5] * 60 + t[6] + t[7] / 1000, words))
    if not cues:
        raise CaptionError("the file holds no caption")
    return cues


@dataclass(frozen=True)
class Token:
    text: str                                # as compared
    numbers: frozenset[Decimal] = frozenset()  # the values it may stand for; empty for a word


def _value(n: vt.Number) -> Decimal:
    return (n.value / 100 if n.percent else n.value).normalize()


def _number(*values: vt.Number | None) -> Token:
    found = [_value(v) for v in values if v is not None]
    return Token(f"#{found[0]}", frozenset(found))


_PIECE = re.compile(r"\x1e(\d+)\x1e|(?:(?<!\w)[-+\u2212])?(?:\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)(?:\s?%)?|[^\W\d_]+(?:['\u2019][^\W\d_]+)*|\d+")


def tokens(text: str, language: str, marked: list[Token] | None = None) -> list[Token]:
    """Words in lower case without punctuation, and numbers by value, so "91%" equals "ninety-one percent"."""
    english = vt.english(language)
    raw: list[Token | str] = []
    for m in _PIECE.finditer(text):
        if m.group(1) is not None and marked is not None:
            raw.append(marked[int(m.group(1))])
            continue
        w = m.group(0).lower().replace("\u2019", "'")
        if any(c.isdecimal() for c in w):
            n = vt.written_number(w)
            raw.append(_number(n) if n is not None else Token(w))
            continue
        w = _IRREGULAR.get(w, re.sub(r"n't$", " not", w)) if english else w
        raw += w.split()
    out: list[Token] = []
    i = 0
    while i < len(raw):
        r = raw[i]
        if isinstance(r, Token):
            if english and i + 1 < len(raw) and raw[i + 1] in vt._SCALES and len(r.numbers) == 1:  # "2 million"
                r = _number(vt.Number(next(iter(r.numbers)) * vt._SCALES[str(raw[i + 1])], Decimal(1)))
                i += 1
            if i + 1 < len(raw) and raw[i + 1] == "percent" and r.text.startswith("#") and len(r.numbers) == 1:
                out.append(_number(vt.Number(next(iter(r.numbers)), Decimal(1), True)))
                i += 1
            else:
                out.append(r)
            i += 1
            continue
        best = None
        if english:
            for j in range(min(len(raw), i + 14), i, -1):  # the longest run of words that is one number
                run = raw[i:j]
                if all(isinstance(x, str) for x in run) and (n := vt.spoken_number(" ".join(run))) is not None:  # type: ignore[arg-type]
                    best = (n, j)
                    break
        if best:
            out.append(_number(best[0]))
            i = best[1]
        else:
            out.append(Token(r))
            i += 1
    return out


def script(plan: Any, comp: Any) -> tuple[list[Token], list[str]]:
    """The narration as tokens; a marked number may be captioned as it is said or as it is shown. Also the keys that
    cannot be computed."""
    out: list[Token] = []
    missing: list[str] = []
    for s in plan.scenes:
        marked: list[Token] = []

        def put(m: re.Match[str]) -> str:
            ref, spoken = m.group(2).strip(), (m.group(3) or "").strip()
            shown = ref
            if m.group(1) == "v":
                if comp is None or ref not in comp.text:
                    missing.append(ref)
                    return " "
                shown = comp.text[ref]
            values = [v for v in (vt.spoken_number(spoken) if spoken else None, vt.written_number(shown)) if v is not None]
            if not values:
                return f" {spoken or shown} "
            marked.append(_number(*values))
            return f" \x1e{len(marked) - 1}\x1e "
        out += tokens(vt.MARKER.sub(put, s.narration.replace("\x1e", " ")), plan.language, marked)
    return out, missing


def without_cues(text: str, language: str) -> tuple[str, list[str]]:
    """(the text without sound cues such as [soft music], the cues left out). Text in brackets with a number, a negation
    or more than three words is something a viewer reads, so it stays."""
    left: list[str] = []

    def cue(m: re.Match[str]) -> str:
        toks = tokens(m.group(1), language)
        silent = re.fullmatch(r"no (?:audio|sound|music|speech|dialogue)", m.group(1).strip(), re.I)
        if not silent and (len(toks) > 3 or any(t.numbers or t.text in _NOT for t in toks)):
            return f" {m.group(1)} "
        left.append(m.group(0))
        return " "
    return re.sub(r"\[([^\[\]]*)\]", cue, text), left


def _symbols(text: str) -> list[str]:
    return sorted(re.findall(r"[<>=\u2264\u2265\u2260\u00b1\u00d7~]", text))


def _count(toks: list[Token]) -> int:
    return sum(t.text in _NOT for t in toks)


def _same_numbers(a: list[Token], b: list[Token]) -> bool:
    left = [t for t in a if t.numbers]
    right = [t for t in b if t.numbers]
    return len(left) == len(right) and all(x.numbers & y.numbers for x, y in zip(left, right))


def compare(want: list[Token], have: list[Token], language: str) -> dict[str, list[str]]:
    """{number | negation | words: the places where the captions differ from the script}."""
    out: dict[str, list[str]] = {"number": [], "negation": [], "words": []}
    for op, a0, a1, b0, b1 in SequenceMatcher(None, [t.text for t in want], [t.text for t in have], autojunk=False).get_opcodes():
        a, b = want[a0:a1], have[b0:b1]
        if op == "equal" or (len(a) == len(b) and all(x.numbers & y.numbers for x, y in zip(a, b))):
            continue
        place = f"script {' '.join(t.text for t in a[:12]) or '(nothing)'} / captions {' '.join(t.text for t in b[:12]) or '(nothing)'}"
        if not _same_numbers(a, b):
            out["number"].append(place)
        if vt.english(language) and _count(a) != _count(b):
            out["negation"].append(place)
        elif _same_numbers(a, b):
            out["words"].append(place)
    return out


def r30(ctx: Any) -> list[Any]:
    """R-30 video.captions."""
    from .models import SENTINELS
    from .rules import _reason, result
    from .status import Status, combine
    from .video import _each, registry

    def one(name: str, vv: Any, plan: Any, rel: str) -> Any:
        files = list(dict.fromkeys(o.captions for o in plan.outputs if o.captions))
        if not files:
            return result("R-30", rel, Status.NOT_APPLICABLE, f"video '{name}': no output declares captions")
        causes: list[Any] = []
        details: list[dict[str, Any]] = []

        def add(status: Any, code: str, value: str, message: str) -> None:
            if status is not None:
                causes.append(status)
            details.append({"code": code, "value": value, "message": message})

        comp = registry(ctx, name, vv)[1] if any("{v:" in s.narration for s in plan.scenes) else None
        want, missing = script(plan, comp)
        length = None if plan.duration_s in SENTINELS else plan.duration_s + plan.duration_tolerance_s
        for f in files:
            path = vv.rel(f)
            if not (ctx.root / path).is_file():
                add(Status.INCOMPLETE, "R-30.missing", path, "the caption file does not exist yet")
                continue
            try:
                cues = parse(ctx.read(path), f)
            except CaptionError as e:
                add(Status.FAIL, "R-30.parse", path, str(e))
                continue
            for i, c in enumerate(cues):
                if c.end <= c.start:
                    add(Status.FAIL, "R-30.times", path, f"caption {i + 1} ends at {c.end:g} s, not after its start")
                if i and c.start < cues[i - 1].end - 1e-6:
                    add(Status.FAIL, "R-30.overlap", path, f"caption {i + 1} starts at {c.start:g} s, before caption {i} has ended")
            if length is None:
                add(Status.UNKNOWN, "R-30.length_unknown", path, "the plan does not say how long the video is")
            elif max(c.end for c in cues) > length + 1e-6:
                add(Status.FAIL, "R-30.past_end", path, f"the last caption ends at {max(c.end for c in cues):g} s, after the video")
            if missing:
                add(Status.UNKNOWN, "R-30.script_unresolved", path, f"the script's value(s) {', '.join(sorted(set(missing)))} cannot be computed")
                continue
            said, left = without_cues(" ".join(c.text for c in cues), plan.language)
            for cue in dict.fromkeys(left):
                add(None, "R-30.cue_left_out", path, f"{cue} is read as a sound cue and not compared")
            if _symbols(said) != _symbols(" ".join(vt.MARKER.sub(" ", s.narration) for s in plan.scenes)):
                add(None, "R-30.symbols_differ", path, "signs such as < or = differ from the script; a person compares them")
            diff = compare(want, tokens(said, plan.language), plan.language)
            for kind, code, status in (("number", "R-30.number_differs", Status.FAIL), ("negation", "R-30.negation_differs", Status.FAIL),
                                       ("words", "R-30.words_differ", Status.INCOMPLETE)):
                for place in diff[kind][:20]:
                    add(status, code, path, place)
            if not vt.english(plan.language):
                add(None, "R-30.negations_not_read", path, "a missing 'not' is found in English only; a person compares the words")
        status = combine(causes)
        return result("R-30", rel, status, _reason(
            status, f"video '{name}': the captions are wrong", f"video '{name}': the captions are missing or their words differ from the script",
            f"video '{name}': the captions cannot be compared fully",
            f"video '{name}': {len(files)} caption file(s) are in order and have the script's words"), details, ctx.evidence(rel))
    return _each(ctx, "R-30", one)
