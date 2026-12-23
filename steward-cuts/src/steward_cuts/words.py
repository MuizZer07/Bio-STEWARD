"""The script as sentences and caption groups. A marker keeps its two forms: shown (11.2) and spoken (eleven point two)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from steward.video_text import MARKER

from . import MakerError

# a sentence ends at . ? ! before a space and something that is not a small letter
_END = re.compile(r"(?<=[.?!])[\"”’)\]]*(\s+)(?![a-z])")
_NEVER_LAST = re.compile(r"(?<!\w)(?:Dr|Mr|Mrs|Ms|Prof|St|vs|approx|e\.g|i\.e|cf|ca|et al)\.$", re.I)
_BEFORE_NUMBER = re.compile(r"(?<!\w)(?:No|Nos|Fig|Figs|Eq|Eqs|Ref|Refs|Sec|p|pp)\.$", re.I)
_LONG = {"dr.": "doctor", "mr.": "mister", "mrs.": "missis", "ms.": "miz", "prof.": "professor", "st.": "saint", "vs.": "versus", "approx.": "approximately",
         "e.g.": "for example", "i.e.": "that is", "cf.": "compare", "ca.": "about", "et al.": "et al", "no.": "number", "nos.": "numbers", "fig.": "figure",
         "figs.": "figures", "eq.": "equation", "eqs.": "equations", "ref.": "reference", "refs.": "references", "sec.": "section", "p.": "page", "pp.": "pages"}
_SHORT = re.compile(r"(?<!\w)(?:(dr|mr|mrs|ms|prof|st|vs|approx|e\.g|i\.e|cf|ca|et al)\.(?=\s)|(nos?|figs?|eqs?|refs?|sec|pp?)\.(?=\s*[\d\ue000]))", re.I)
NUMBER_WORDS = frozenset("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen "
                         "twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion trillion oh nought naught point minus "
                         "negative plus percent half third quarter dozen first second twice double triple not no never".split())
GROUP_WORDS, GROUP_CHARS = 4, 20


@dataclass(frozen=True)
class Group:
    shown: str
    spoken: str
    key: bool


def resolve(text: str, values: dict[str, str]) -> str:
    """The text as shown on the picture."""
    def one(m: Any) -> str:
        return values[m.group(2).strip()] if m.group(1) == "v" else m.group(2).strip()

    return MARKER.sub(one, text)


def sentences(text: str) -> list[str]:
    held: list[str] = []

    def hold(m: Any) -> str:
        held.append(m.group(0))
        return f"\ue000{len(held) - 1}\ue000"

    whole, parts, at = MARKER.sub(hold, " ".join(text.split())), [], 0
    for m in _END.finditer(whole):
        head = whole[at:m.start(1)]
        if _NEVER_LAST.search(head) or (_BEFORE_NUMBER.search(head) and re.match(r"[\d\ue000]", whole[m.end():])):
            continue
        parts.append(head)
        at = m.end()
    parts.append(whole[at:])
    return [re.sub(r"\ue000(\d+)\ue000", lambda m: held[int(m.group(1))], p).strip() for p in parts if p.strip()]


def _words(sentence: str, values: dict[str, str]) -> list[Group]:
    held: list[tuple[str, str]] = []

    def hold(m: Any) -> str:
        shown = values[m.group(2).strip()] if m.group(1) == "v" else m.group(2).strip()
        said = (m.group(3) or "").strip() or shown
        held.append((shown, said))
        return f"\ue000{len(held) - 1}\ue000"

    out = []
    for w in MARKER.sub(hold, sentence).split():
        a = re.sub(r"\ue000(\d+)\ue000", lambda m: held[int(m.group(1))][0], w)
        b = re.sub(r"\ue000(\d+)\ue000", lambda m: held[int(m.group(1))][1], w)
        out.append(Group(a, b, "\ue000" in w))
    joined = "".join("".join(w.shown.split()) for w in out)
    if joined != "".join(resolve(sentence, values).split()):  # a number must never be lost on its way to the voice
        raise MakerError(f"the sentence cannot be read safely: {sentence[:80]!r}")
    return out


def spoken(sentence: str, values: dict[str, str], say: dict[str, str] | None = None) -> str:
    """What the voice reads. `say` and the long forms of abbreviations change the words around a marker, never a marker."""
    held: list[Any] = []

    def hold(m: Any) -> str:
        held.append(m)
        return f"\ue000{len(held) - 1}\ue000"

    text = MARKER.sub(hold, sentence)
    for w, s in (say or {}).items():
        text = re.sub(rf"(?<!\w){re.escape(w)}(?!\w)", lambda _: s, text)
    text = _SHORT.sub(lambda m: _LONG[m.group(0).lower()], text)
    text = re.sub(r"\ue000(\d+)\ue000", lambda m: held[int(m.group(1))].group(0), text)
    out = " ".join(w.spoken for w in _words(text, values))
    if bad := unspeakable(out):
        raise MakerError(f"the voice would drop or misread {bad!r} in \"{out[:90]}\". Write it in words, or give the marker its spoken form: "
                         "{v:key|less than nought point nought five}")
    return out


def unspeakable(text: str) -> str:
    """The first thing in the text that the voice reads wrongly or not at all; "" if there is none."""
    if m := re.search(r"\d\s*[-\u2010-\u2015\u2212]\s*\d|\d\s+\d|(?<!\d)\.\d|\d[eE][-+\u2212]?\d|\d[.,]\d+[.,]\d+[.]\d", text):
        return m.group(0)
    for c in text:
        if c.isspace() or c in ".,;:!?'\"\u2019\u2018\u201c\u201d()-\u2014\u2026%&\u2212" or c in "0123456789":
            continue
        if unicodedata.category(c) == "Mn" or (c.isalpha() and unicodedata.name(c, "").startswith("LATIN") and unicodedata.category(c) != "Lm"):
            continue
        return c
    return ""


def shown(sentence: str, values: dict[str, str]) -> str:
    return " ".join(w.shown for w in _words(sentence, values))


def _fold(s: str) -> str:
    return re.sub(r"[^\w\s]", "", s).casefold()


def groups(sentence: str, values: dict[str, str], keys: list[str]) -> list[Group]:
    """Short caption groups. A group is a key group when it holds a marked number or one of the look's key words."""
    out: list[list[Group]] = [[]]
    words = _words(sentence, values)
    for i, w in enumerate(words):
        now = out[-1]
        size = sum(len(x.shown) + 1 for x in now) + len(w.shown)
        last_alone = i == len(words) - 1 and len(now) == GROUP_WORDS and size <= GROUP_CHARS + 6  # no lonely last word
        if now and not last_alone and (len(now) >= GROUP_WORDS or size > GROUP_CHARS):
            out.append([])
        out[-1].append(w)
        if w.shown[-1] in ",;:" and i < len(words) - 1:
            out.append([])
    done = []
    for g in out:
        text = " ".join(w.shown for w in g)
        plain = f" {_fold(text)} "
        done.append(Group(text, " ".join(w.spoken for w in g), any(w.key for w in g) or any(f" {_fold(k)} " in plain for k in keys if _fold(k).strip())))
    return done
