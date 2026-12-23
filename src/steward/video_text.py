"""Numbers in a video's words (1.5.0): the markers `{v:KEY|spoken}`, `{i:14|fourteen}`, `{n:3|three}`, English numbers as
they are said, and numbers that carry no marker. Pure text functions: no files, no configuration."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, DecimalException, InvalidOperation
from typing import Any

KINDS = {"v": "value", "i": "invented", "n": "count"}
MARKER = re.compile(r"\{([vin]):([^{}|]+)(?:\|([^{}|]*))?\}")
_UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                     "fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), start=2)}
_SCALES = {"thousand": 10**3, "million": 10**6, "billion": 10**9, "trillion": 10**12}
_DIGITS = {**{w: n for w, n in _UNITS.items() if n < 10}, "oh": 0, "o": 0, "nought": 0, "naught": 0}
_WORDS = {*_UNITS, *_TENS, *_SCALES, "hundred", "nought", "naught"}
_SMALL = {w for w, n in _UNITS.items() if n <= 10} | {"nought", "naught"}
_NUMERIC = re.compile(r"([-+\u2212]?)(\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)")
_LITERAL = re.compile(r"(?<!\w)(?<!\d\.)[-+\u2212]?(?:\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)(?:\s?%|[^\W\d_]+)?")
_YEAR = re.compile(r"(?:19|20)\d\ds?")
_NOT_DECIMAL = {"this", "that", "the", "a", "at", "same", "which", "what", "some", "every", "any", "one", "last", "first", "each"}


@dataclass(frozen=True)
class Number:
    value: Decimal
    step: Decimal  # the size of the last place said: 0.01 for "point nine one"
    percent: bool = False


@dataclass(frozen=True)
class Marker:
    kind: str  # value | invented | count
    ref: str   # the key, or the number as written
    spoken: str | None


def markers(text: str) -> tuple[list[Marker], str, list[str]]:
    """(the markers, the text without them, broken markers)."""
    found = [Marker(KINDS[k], ref.strip(), s.strip() if s is not None and s.strip() else None)
             for k, ref, s in MARKER.findall(text)]
    rest = MARKER.sub(" \x1f ", text)
    return found, rest, re.findall(r"[{}][^{}\x1f]{0,24}", rest)


def written_number(text: str) -> Number | None:
    """A number in digits: 14, 1,200, 0.91, 91%."""
    t = re.sub(r"\s*(%|per\s?cent)$", "%", text.strip().lower())
    percent = t.endswith("%")
    m = _NUMERIC.fullmatch(t.rstrip("%").strip())
    if m is None:
        return None
    try:
        v = Decimal(m.group(2).replace(",", ""))
    except InvalidOperation:
        return None
    return Number(-v if m.group(1) in ("-", "\u2212") else v, Decimal(1).scaleb(min(int(v.as_tuple().exponent), 0)), percent)


def spoken_number(text: str) -> Number | None:
    """An English number as it is said, or one in digits. None when it cannot be read with certainty.

    The step of a whole number is 1 ("three hundred" is exactly 300); decimals name their own precision, also before a
    scale ("one point two million" is 1.2 million to the nearest 100,000)."""
    digits = written_number(text)
    if digits is not None:
        return digits
    w = re.sub(r"[\s\-]+", " ", text.strip().lower()).split()
    percent = False
    if w[-1:] == ["percent"]:
        percent, w = True, w[:-1]
    elif w[-2:] == ["per", "cent"]:
        percent, w = True, w[:-2]
    negative = w[:1] in (["minus"], ["negative"])
    w = w[1:] if negative else w
    if not w:
        return None
    if "point" in w:
        i = w.index("point")
        whole = 0 if i == 0 else _whole(w[:i])
        tail, scale = w[i + 1:], 1
        if tail and tail[-1] in _SCALES:
            scale, tail = _SCALES[tail[-1]], tail[:-1]
        if whole is None or not tail or any(t not in _DIGITS for t in tail):
            return None
        step = Decimal(1).scaleb(-len(tail)) * scale
        value = whole * Decimal(scale) + int("".join(str(_DIGITS[t]) for t in tail)) * step
    else:
        n = _whole(w)
        if n is None:
            return None
        value, step = Decimal(n), Decimal(1)
    return Number(-value if negative else value, step, percent)


def _whole(w: list[str]) -> int | None:
    if w in (["nought"], ["naught"]):
        return 0
    total, limit, i = 0, None, 0
    while i < len(w):
        if i and w[i] == "and":
            i += 1
        got = _group(w, i)
        if got is None:
            return None
        n, j = got
        scale = _SCALES.get(w[j], 0) if j < len(w) else 0
        if scale:
            j += 1
        elif j < len(w):
            return None
        scale = scale or 1
        if (limit is not None and scale >= limit) or (n == 0 and len(w) > 1):
            return None
        total, limit, i = total + n * scale, scale, j
    return total if limit is not None else None


def _group(w: list[str], i: int) -> tuple[int, int] | None:
    """The number from word i up to a scale word: "one hundred and five", "twelve hundred"."""
    def below_100(k: int) -> tuple[int, int] | None:
        if k >= len(w):
            return None
        if w[k] in _TENS:
            n = _TENS[w[k]]
            return (n + _UNITS[w[k + 1]], k + 2) if k + 1 < len(w) and 0 < _UNITS.get(w[k + 1], 99) < 10 else (n, k + 1)
        return (_UNITS[w[k]], k + 1) if w[k] in _UNITS else None

    if w[i:i + 1] == ["a"] and i + 1 < len(w) and (w[i + 1] == "hundred" or w[i + 1] in _SCALES):
        got: tuple[int, int] | None = (1, i + 1)
    else:
        got = below_100(i)
    if got is None or got[1] >= len(w) or w[got[1]] != "hundred" or got[0] == 0:
        return got
    n, j = got[0] * 100, got[1] + 1
    k = j + 1 if j < len(w) and w[j] == "and" else j
    more = below_100(k)
    if more is None:
        return (n, j)
    return None if more[0] == 0 else (n + more[0], more[1])


_PERCENT = r"%|per\s?cent\b"
_BESIDE = re.compile(r"(?:(?<![\w}])[-\u2212]|\b(?:minus|negative)\s+)?\{v:[^{}]*\}(?:\s*(?:%|per\s?cent\b))?", re.I)


_ANY = r"\{[vin]:[^{}]*\}"
_TOUCHING = re.compile(rf"\d[.,]?{_ANY}|{_ANY}(?:[.,]?\d+|[.,]?{_ANY})")


def changed_by_text(text: str) -> list[str]:
    """Markers with a minus sign, a percent, a digit or another marker beside them: what a viewer sees is then another number."""
    return [m.group(0) for m in _BESIDE.finditer(text) if not re.fullmatch(r"\{v:[^{}]*\}", m.group(0))] + _TOUCHING.findall(text)


def dashes(text: str) -> list[str]:
    """A dash before a value that may be meant as a minus: "\u2013{v:x}", "- {v:x}"."""
    return [m.group(0) for m in re.finditer(r"(?<![\w}])(?<![\w}]\s)(?:[\u2013\u2014]\s?|-\s+)\{v:[^{}]*\}", text)]


def _scales(suffix: str) -> tuple[int, ...]:
    """What the text after a number multiplies it by. A letter may be a unit (2 M is also two molar), so both count."""
    m = re.match(r"\s*(thousand|million|billion|trillion)\b|\s*([kKMBT])(?!\w)", suffix, re.I)
    if m is None:
        return (1,)
    if m.group(1):
        return (_SCALES[m.group(1).lower()],)
    return (1, {"k": 10**3, "m": 10**6, "b": 10**9, "t": 10**12}[m.group(2).lower()])


def shown_agrees(shown: str, said: Number) -> bool | None:
    """Whether the number a viewer sees is the one that is said. None when the shown text has no single plain number."""
    found = list(_NUMERIC.finditer(shown))
    if len(found) != 1 or re.match(r"e[-+]?\d", shown[found[0].end():], re.I):  # 1.2e-05
        return None
    after = shown[found[0].end():]
    seen = written_number(found[0].group(0))
    if seen is None:
        return None
    percent = bool(re.match(rf"\s*(?:{_PERCENT})", after, re.I))
    a, b = (Decimal(100) if p else Decimal(1) for p in (percent, said.percent))
    return any(abs(seen.value * k / a - said.value / b) <= (seen.step * k / a + said.step / b) / 2 for k in _scales(after))


def agrees(raw: Any, fmt: str, said: Number) -> bool | None:
    """Whether the number said is the value, rounded to the precision said. None when the value is not a number.

    A value whose format adds its own "%" is already a percentage; otherwise "percent" means a hundredth."""
    if isinstance(raw, bool):
        return None
    try:
        v = Decimal(str(raw))
    except InvalidOperation:
        return None
    if not v.is_finite():
        return None
    in_percent = re.search(_PERCENT, re.sub(r"\{[^{}]*\}", "", fmt), re.I) is not None
    try:
        if in_percent and not said.percent:
            v = v / 100
        elif said.percent and not in_percent:
            v = v * 100
        return any(abs(v * k - said.value) <= said.step / 2 for k in _scales(fmt.rpartition("}")[2]))
    except DecimalException:  # too large to compare
        return None


def unmarked(text: str, language: str) -> tuple[list[str], list[str]]:
    """(numbers that need a marker, numbers only listed for a person): years, and "one" to "ten", are listed. A number in a
    name (p53, COVID-19) is neither. Number words are read in English only."""
    flagged: list[str] = []
    listed: list[str] = []
    for m in _LITERAL.finditer(text):
        t = m.group(0).strip()
        if re.search(r"[^\W\d_]-$", text[:m.start()]) and re.fullmatch(r"\d+[^\W\d_]*", t):
            continue  # part of a name, such as COVID-19 or IL-6
        (listed if _YEAR.fullmatch(t) else flagged).append(t)
    if not english(language):
        return flagged, listed
    toks = [(m.group(0), m.group(0).lower(), m.start(), m.end()) for m in re.finditer(r"[^\W\d_]+", text)]

    def joined(a: int) -> bool:
        return a + 1 < len(toks) and re.fullmatch(r"\s+|\s*-\s*", text[toks[a][3]:toks[a + 1][2]]) is not None

    i = 0
    while i < len(toks):
        word = toks[i][1]
        decimal = word == "point" and joined(i) and toks[i + 1][1] in _DIGITS and (
            i == 0 or toks[i - 1][1] not in _NOT_DECIMAL or (toks[i - 1][1] in ("a", "at", "the") and joined(i + 1) and toks[i + 2][1] in _DIGITS))
        if word not in _WORDS and not decimal:
            i += 1
            continue
        start, end = i, i
        while joined(end):
            nxt = toks[end + 1][1]
            if nxt in _WORDS or (toks[end][1] == "point" and nxt in _DIGITS) or (decimal and nxt in _DIGITS):
                end += 1
            elif nxt == "point" and joined(end + 1) and toks[end + 2][1] in _DIGITS:
                decimal, end = True, end + 1
            elif nxt == "and" and toks[end][1] in {"hundred", *_SCALES} and joined(end + 1) and toks[end + 2][1] in _WORDS:
                end += 2
            else:
                break
        last = end
        if joined(end) and toks[end + 1][1] == "percent":
            last = end + 1
        elif joined(end) and toks[end + 1][1] == "per" and joined(end + 1) and toks[end + 2][1] == "cent":
            last = end + 2
        sign = re.match(r"\s*%", text[toks[end][3]:])
        run = [t[1] for t in toks[start:end + 1]]
        if decimal or sign or last > end or any(t not in _SMALL for t in run):
            flagged.append(text[toks[start][2]:toks[last][3]])
        else:
            listed += [t[0].lower() for t in toks[start:end + 1]]
        i = last + 1
    return flagged, listed


def english(language: str) -> bool:
    return language.lower().split("-")[0] in ("en", "eng")
