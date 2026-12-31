"""1.8.0 (STW-096): a paper's numbers beside the numbers found again.

A study made from a paper keeps, in a folder beside its record: `claims.toml` (the numbers, each with its sentence, and
the settings), `plan.json` (the claims as fixed before any result), `results/NAME.json` (what one program gave for every
setting) and the page. The agent reads the paper; the checks here are the ones a program can do: the sentence is in the
paper, the number is in the sentence, every setting was run, and the plan came first. The verdict compares numbers. It
never says that a paper is wrong."""

from __future__ import annotations

import hashlib
import html
import itertools
import json
import math
import re
import tomllib
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, Field, model_validator

from . import identity as who
from .models import Strict, Text

MATCH, CLOSE = 0.10, 0.25          # decided 2026-12-30, before pilots 3 and 4; not a setting, so that nobody tunes them
FEW_MATCH, FEW_CLOSE = 2, 4        # for counts: a difference of so many never decides
MOST_RUNS = 64
LARGEST = 1e15
Quote = Annotated[str, Field(min_length=1, max_length=600)]   # a sentence, not the paper
Slug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")]
VERDICTS = ("matches", "close", "only with an unstated setting", "differs", "not comparable", "could not be run")


class StudyPaperError(ValueError):
    """Something the person can correct; the message says what."""


class Paper(Strict):
    title: Text
    doi: Text | None = None
    text_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None
    conclusion: Text | None = None     # what the paper concludes, in one sentence


class Dataset(Strict):
    """A public dataset that was proposed for a question; also the ones not taken, with the reason."""
    id: Text
    taken: bool
    why: Text


class Question(Strict):
    """STW-100: a study from a question. What each answer would mean is written before any result."""
    text: Text
    yes: Text
    no: Text
    cannot_say: Text
    datasets: list[Dataset] = Field(default_factory=list)


class Setting(Strict):
    """One choice of the method. Stated: the paper says it, with its sentence. Else every option is run."""
    id: Slug
    text: Text
    main: Text
    options: list[Text] = Field(min_length=1)
    stated: bool = False
    quote: Quote | None = None
    left_out: Text | None = None       # why some options of the recipe are not run; the page says so

    @model_validator(mode="after")
    def _consistent(self) -> "Setting":
        if self.main not in self.options or len(set(self.options)) != len(self.options):
            raise ValueError(f"setting {self.id}: main must be one of its options, each named once")
        if self.stated and (not self.quote or len(self.options) != 1):
            raise ValueError(f"setting {self.id}: a stated setting has its sentence (quote) and one option")
        if not self.stated and self.quote:
            raise ValueError(f"setting {self.id}: it has a sentence of the paper, so it is stated")
        return self


class Claim(Strict):
    id: Slug
    text: Text
    kind: Literal["count", "measure", "direction"]
    number: Text | None = None         # as the paper prints it, e.g. "1,353"
    direction: Literal["up", "down"] | None = None
    unit: Text | None = None           # genes, probe sets, fold, …
    quote: Quote | None = None         # for a paper: its sentence, and where it stands
    where: Text | None = None
    yes_from: float | None = None      # for a question: from here on the number says yes
    no_up_to: float | None = None      # and up to here it says that there is nothing
    known: bool = False                # a result that must come out if these data can show anything
    not_comparable: Text | None = None
    could_not_run: Text | None = None
    measure: Text | None = None        # which number of which step, e.g. genes:treated.up
    groups: Text | None = None         # without a recipe's step: which groups it compares, in the same words for the same groups

    @model_validator(mode="after")
    def _consistent(self) -> "Claim":
        if self.kind == "direction":
            if self.direction is None or self.number is not None:
                raise ValueError(f"claim {self.id}: a direction is up or down and has no number")
        elif self.yes_from is not None:
            if self.number is not None or self.direction is not None:
                raise ValueError(f"claim {self.id}: yes_from is for a question, and stands alone")
            if not 0 < self.yes_from <= LARGEST or self.no_up_to is not None and not 0 <= self.no_up_to <= LARGEST:
                raise ValueError(f"claim {self.id}: yes_from is a number above 0, no_up_to is 0 or more")
            if self.no_up_to is not None and self.no_up_to >= self.yes_from:
                raise ValueError(f"claim {self.id}: no_up_to must be below yes_from")
        elif self.number is None or self.direction is not None or not self.unit:
            raise ValueError(f"claim {self.id}: a number needs its unit, and has no direction")
        elif number(self.number) is None:
            raise ValueError(f"claim {self.id}: {self.number!r} is not a number")
        if self.not_comparable and self.could_not_run:
            raise ValueError(f"claim {self.id}: not_comparable or could_not_run, not both")
        return self


class Control(Strict):
    """An analysis that must find about nothing, e.g. with the groups shuffled."""
    text: Text
    most: int = Field(ge=0)            # the median of its counts may be this high


class Input(Strict):
    path: Text
    sha256: Annotated[str, Field(pattern=r"^([0-9a-f]{64}|\?)$")]     # ?: steward study claims says what it is
    study: Annotated[str, AfterValidator(who.number)] | None = None     # its public number, so that its identity can be looked up


class Comparison(Strict):
    id: Slug
    case: Text
    control: Text


class Step(Strict):
    """One recipe with its data and samples (STW-097). Without steps, the numbers come from a file."""
    id: Slug
    recipe: Slug
    inputs: dict[str, Input] = Field(default_factory=dict)
    groups: dict[str, list[Text]] = Field(default_factory=dict)
    donors: dict[Text, list[Text]] = Field(default_factory=dict)   # STW-103: donor -> their samples; each donor is compared with themselves
    donors_why: Text | None = None                             # a paper study: what the paper says about it, or that it does not say
    comparisons: list[Comparison] = Field(default_factory=list)
    lists: dict[Slug, Text] = Field(default_factory=dict)      # name -> EARLIER-STEP:COMPARISON.csv


class Differ(Strict):
    """STW-099: public numbers that no input can carry, and why different tumours stand in one study."""
    numbers: list[Annotated[str, AfterValidator(who.number)]] = Field(default_factory=list)
    why: Text | None = None


class Claims(Strict):
    schema_: Literal["steward.study_claims/0.1"] = Field(alias="schema")
    paper: Paper | None = None
    question: Question | None = None
    control: Control | None = None
    settings: list[Setting] = Field(default_factory=list)
    claims: list[Claim] = Field(min_length=1)
    steps: list[Step] = Field(default_factory=list)
    identity: Differ | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "Claims":
        for what, ids in (("setting", [s.id for s in self.settings]), ("claim", [c.id for c in self.claims]), ("step", [s.id for s in self.steps])):
            if len(set(ids)) != len(ids):
                raise ValueError(f"two {what}s have the same id")
        if (self.paper is None) == (self.question is None):
            raise ValueError("a study has a [paper] or a [question], one of them")
        for c in self.claims:
            of_paper, of_question = c.quote or c.where or c.number or c.not_comparable, c.yes_from is not None or c.no_up_to is not None or c.known
            if self.paper and (not c.quote or not c.where or of_question):
                raise ValueError(f"claim {c.id}: a paper's result has its sentence (quote) and where it stands, and no yes_from, no_up_to or known")
            if self.question and (of_paper or c.kind != "direction" and c.yes_from is None):
                raise ValueError(f"claim {c.id}: a question's check has a direction or yes_from, and nothing from a paper")
        if self.question and all(c.known for c in self.claims):
            raise ValueError("every check is a known one; at least one must ask the question")
        if self.question and any(s.stated for s in self.settings):
            raise ValueError("a question has no paper that could state a setting")
        if math.prod(len(s.options) for s in self.settings) > MOST_RUNS:
            raise ValueError(f"the options make more than {MOST_RUNS} combinations; run fewer options of a setting and say why: left_out = \"…\"")
        if self.control is None and any(not c.could_not_run for c in self.claims):
            raise ValueError("a study that runs something needs a [control] that must find about nothing")
        return self

    def runs(self) -> list[dict[str, str]]:
        """Every combination of the settings, the main one first."""
        every = [dict(zip([s.id for s in self.settings], combo)) for combo in itertools.product(*(s.options for s in self.settings))]
        main = {s.id: s.main for s in self.settings}
        return [main, *(r for r in every if r != main)]

    def inputs(self) -> dict[str, str | None]:
        """Every input of every step, with its public number."""
        return {f"{s.id}/{name}": i.study for s in self.steps for name, i in s.inputs.items()}

    def given(self) -> set[str]:
        """The public numbers that somebody wrote down to be looked up."""
        return {n for n in self.inputs().values() if n} | set(self.identity.numbers if self.identity else [])

    def lookup(self) -> list[who.Identity]:
        """What the table says about these data now. A dataset that is only named under the question counts when the table knows it."""
        given = self.given()
        named = {d.id.strip().upper() for d in (self.question.datasets if self.question else []) if d.taken and re.fullmatch(r"(GSE|PRJ[A-Z]{2})[1-9][0-9]{0,9}", d.id.strip().upper(), re.A)}
        out = who.look(given)
        speaks = who.asks(self.model_dump_json(include={"paper", "question", "claims"}))
        return out + [r for r in who.look(named - given) if (r.study or speaks) and (r.study is None or r.study not in {x.study for x in out})]

    def digest(self, seen: list[who.Identity] | None = None, unknown: list[str] | None = None) -> str:
        """Only what was said counts, so that a field added to Steward later leaves every fixed plan as it is.
        `seen`: what the lookup said when the plan was fixed; a later table changes no plan."""
        doc = self.model_dump(mode="json", by_alias=True, exclude_defaults=True)
        if seen:
            doc["seen"] = [r.model_dump(mode="json", exclude_defaults=True) for r in seen]
        if unknown:
            doc["unknown"] = unknown
        doc["marks"] = [MATCH, CLOSE, FEW_MATCH, FEW_CLOSE]
        return hashlib.sha256(json.dumps(doc, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()


class Fixed(Strict):
    sha256: str
    at: str
    reason: Text | None = None         # why it replaces an earlier plan
    quotes_checked: bool
    identity: list[who.Identity] = Field(default_factory=list)    # what the lookup said on that day
    unknown: list[str] = Field(default_factory=list)              # and what nobody could look up

    def fits(self, claims: Claims) -> bool:
        """A plan without a record of numbers that the list gives was not made by Steward."""
        return self.sha256 == claims.digest(self.identity, self.unknown) and not (claims.given() and not self.identity)


class Kept(Strict):
    """A results file as it was taken in, so that a later change or loss of it shows."""
    file: str
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    plan: str
    at: str
    said: str                          # the first sentence of the page for it
    plan_commit: str | None = None     # the commit that already held this plan when the results came


class Yes(Strict):
    at: str
    plan: str
    words: Text                        # who agreed, and how they said it; written down, not signed


class Samples(Strict):
    """A person looked at the samples of each group (written down, not signed)."""
    at: str
    of: str                            # the fingerprint of the groups and data they looked at
    words: Text


class WhatIf(Strict):
    """Another setting, tried after the result. It never changes a verdict of the plan."""
    at: str
    plan: str
    words: Text | None = None          # who agreed to a new run; none when the plan had run it already
    settings: dict[str, str]
    source: Text
    said: Text
    changes: list[Text] = Field(default_factory=list)


class Plan(Strict):
    schema_: Literal["steward.study_plan/0.1"] = Field(alias="schema")
    plans: list[Fixed] = Field(min_length=1)   # newest first
    results: list[Kept] = Field(default_factory=list)   # newest first
    yes: list[Yes] = Field(default_factory=list)        # newest first
    samples: list[Samples] = Field(default_factory=list)     # newest first
    what_if: list[WhatIf] = Field(default_factory=list)      # newest first


class Run(Strict):
    settings: dict[str, str]
    values: dict[str, int | float | Literal["up", "down", "none"] | None]


Found = list[Annotated[int, Field(ge=0, le=10**9)]]


class ControlRun(Strict):
    text: Text
    found: Found


class Results(Strict):
    """What one program gave. `plan` and `recorded` are written by Steward."""
    schema_: Literal["steward.study_results/0.1"] = Field(alias="schema")
    program: Text                      # e.g. PyDESeq2 0.7.0
    source: Text                       # how it was made: a run id, or "entered by hand from …"
    runs: list[Run] = Field(min_length=1)
    control: Found = Field(default_factory=list)
    control_text: Text | None = None   # what the control was, where a recipe ran it
    more_controls: list[ControlRun] = Field(default_factory=list)
    by: Literal["steward", "file"] = "file"
    r: Literal["here", "install", "colab"] | None = None     # which R made it, where Steward ran the second check
    found: Text | None = None          # the paper's conclusion against these results, in one sentence
    plan: str | None = None
    recorded: str | None = None


# ---------------------------------------------------------------- reading
WORDS = dict(zip(("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
                  "nineteen twenty").split(), range(21)))
POWER = r"(?:[eE]|\s*x\s*10\s?\^?)([-+]?\d{1,3})"


def number(text: str) -> float | None:
    """`1,353`, `1 353`, `0.03`, `.03`, `12%`, `1.2 x 10-5`, `three`: a number as papers print it; None for anything else."""
    t = plain(text).removesuffix("%").strip()
    if t.lower() in WORDS:
        return float(WORDS[t.lower()])
    m = re.fullmatch(rf"([-+]?(?:\d{{1,3}}(?:[, ]\d{{3}})+|\d+)?(?:\.\d+)?)(?:{POWER})?", t)
    if not m or not re.search(r"\d", m[1]):
        return None
    value = float(re.sub(r"[, ]", "", m[1]) + (f"e{m[2]}" if m[2] else ""))
    return value if abs(value) <= LARGEST else None


def plain(text: str) -> str:
    """Text in one form for searching: words broken over lines, dashes, quotes, spaces, hyphens in words and raised figures are alike."""
    t = re.sub("[\u207a\u207b\u2070\u00b9\u00b2\u00b3\u2074-\u2079]+", lambda m: "^" + unicodedata.normalize("NFKC", m[0]), text)
    t = unicodedata.normalize("NFKC", t).replace("\u00ad", "")
    t = re.sub(r"[\u2010-\u2015\u2212]", "-", t)
    t = re.sub(r"\^(?![-\d])|\^(?=-(?!\d))", "", t)                        # CD8+ and -/- with raised signs
    t = re.sub(r"(?<![^\W\d_])([cmkn\u03bc]?m)\^([23])(?![\d,])", r"\1\2", t)    # mm2 is a unit; Smith^2 is a citation
    t = re.sub(r"(?<=\d)\u00b7(?=\d)", ".", t).replace("\u00d7", "x")
    t = re.sub(r"[\u2018\u2019\u00b4`]", "'", re.sub(r"[\u201c\u201d]", '"', t))
    t = re.sub(r"(?<=[^\W\d_])-[ \t]*(?:\r?\n\s*)?(?=[^\W\d_])", "", t)   # up-regulated, upregulated and up-/regulated
    t = " ".join(t.split())
    return re.sub(r"(?<!10)\^(?=\d)[\d,-]+", "", t)                     # a raised 12 after a number is a citation; 10^6 is not


def number_at(text: str, printed: str) -> list[tuple[int, int]]:
    """Where the whole number stands in `text` (both as `plain` gives them): never a part of 1,617, 1 617, 61.5, CD61 or 61 x 10-5."""
    if printed.lower() in WORDS:
        return [m.span() for m in re.finditer(rf"(?<!\w){re.escape(printed)}(?!\w| (?:hundred|thousand|million|billion)\b)", text, re.I)]
    out = []
    for m in re.finditer(rf"(?<![\w.,^])(?<!\d'){re.escape(printed)}(?!\d|[.,']\d|\^|{POWER}|(?:D|st|nd|rd|th)\b| (?:thousand|million|billion)\b)", text):
        before, after = text[:m.start()][-6:], text[m.end():][:5]
        if re.search(r"(?<!\d)-$", before) or printed[0] == "-" and re.search(r"\d$", before):
            continue                                                     # -61, IL-6; but 61 in 14-61 is a number of its own
        if re.match(r"\d{3}(?!\d)", printed) and re.search(r"(?<![\d.,])\d{1,3} $", before) or re.fullmatch(r"\d{1,3}", printed) and re.match(r" \d{3}(?!\d)", after):
            continue                                                     # a space can stand for the comma of 1,617
        out.append(m.span())
    return out


def _raised(text: str, printed: str) -> tuple[str, str]:
    """10-5 typed for a raised -5 is the same number."""
    return (text, printed) if "^-" in printed else (text.replace("^-", "-"), printed)


def has_number(quote: str, printed: str) -> bool:
    return bool(number_at(*_raised(plain(quote), plain(printed))))


def _inside(text: str, printed: str, a: int, b: int) -> bool:
    if "^-" in text and "^-" not in printed:
        a, b, text = a - text[:a].count("^-"), b - text[:b].count("^-"), text.replace("^-", "-")
    return any(i >= a and j <= b for i, j in number_at(text, printed))


def in_paper(whole: str, quote: str, printed: str | None = None) -> bool:
    """Is the sentence in the paper, from a whole word to a whole word, with the number whole there too?"""
    q = plain(quote)
    if q not in whole and "^-" in whole:
        whole, q = whole.replace("^-", "-"), q.replace("^-", "-")       # 10-5 typed for a raised -5
    for m in re.finditer(re.escape(q), whole) if q else ():
        a, b = m.span()
        if (whole[a - 1:a] + q[0]).isalnum() and a or (q[-1] + whole[b:b + 1]).isalnum() and b < len(whole):
            continue
        near = max(0, a - 30)
        if printed is None or _inside(whole[near:b + 30], plain(printed), a - near, b - near):
            return True
    return False


def unquoted_numbers(value: str, quote: str) -> list[str]:
    """Numbers of a stated setting that its sentence does not hold; 5 % and 0.05, and 2 and twofold, are the same."""
    figures = r"(?<![\w.,])\.?\d+(?:[.,]\d+)*"
    q = plain(quote)
    have = set(re.findall(figures, q))
    there = {v for t in have if (v := number(t)) is not None} | {n for w, n in WORDS.items() if re.search(rf"\b{w}(?:-?fold)?\b", q, re.I)}
    there |= {v / 100 for t in re.findall(figures + r"(?=\s?%)", q) if (v := number(t)) is not None}
    return [t for t in re.findall(figures, plain(value)) if t not in have and not any(math.isclose(number(t) or 0.0, v, rel_tol=1e-9) for v in there if number(t) is not None)]


def _without(text: str, start: str, end: str) -> str:
    """Leave out every part from `start` to `end`, reading the text once."""
    out, at, low = [], 0, text.lower()
    while (i := low.find(start, at)) >= 0 and (j := low.find(end, i)) >= 0:
        out.append(text[at:i])
        at = j + len(end)
    return "".join([*out, text[at:]])


def paper_text(path: Path) -> str:
    """The text of a PDF, a web page or article XML, or a text file."""
    if path.stat().st_size > 60_000_000:
        raise StudyPaperError(f"{path.name} is larger than 60 MB")
    data = path.read_bytes()
    if data[:5] == b"%PDF-":
        from .rules import pdf_text

        pages = pdf_text(path)
        if pages is None or not "".join(pages).strip():
            raise StudyPaperError("the PDF cannot be read here; install Poppler (pdftotext), or give the text as a file")
        return "\n".join(pages)
    text = data.decode("utf-8", errors="replace")
    if re.match(r"\s*<", text):
        for start, end in (("<!--", "-->"), ("<script", "</script>"), ("<style", "</style>")):
            text = _without(text, start, end)
        text = re.sub(r"<sup\b[^<>]*>", "^", text)
        text = re.sub(r"</?(?:p|title|sec|div|td|th|tr|li|br|h\d)\b[^<>]*>", "\n", text)
        text = re.sub(r"\^(?=\s|$)", "", html.unescape(re.sub(r"</?[A-Za-z!?][^<>]*>", "", text)))
    if not text.strip():
        raise StudyPaperError(f"{path.name} holds no text")
    return text


def folder(cfg: Any, study: str) -> str:
    return f"{cfg.studies.dir.rstrip('/')}/{study}"


def text_rel(study: str) -> str:
    return f".steward/papers/{study}.txt"      # the paper's text stays here and is never committed


def _message(e: Exception) -> str:
    from pydantic import ValidationError

    if isinstance(e, ValidationError):
        return "; ".join(f"{'.'.join(str(p) for p in x['loc'])}: {x['msg'].removeprefix('Value error, ')}".lstrip(": ") for x in e.errors()[:5])
    return str(e).splitlines()[0][:300]


def parse_claims(data: bytes) -> Claims:
    try:
        return Claims.model_validate(tomllib.loads(data.decode("utf-8")))
    except (ValueError, RecursionError) as e:
        raise StudyPaperError(_message(e)) from None


def _read(root: Path, rel: str) -> bytes | None:
    from .records import RecordRefused, read_rel

    try:
        return read_rel(root, rel)
    except RecordRefused as e:
        if (root / rel).exists() or (root / rel).is_symlink():
            raise StudyPaperError(f"{rel} is refused: {e}") from None
        return None
    except FileNotFoundError:
        return None
    except OSError as e:
        raise StudyPaperError(f"{rel} cannot be read: {e.strerror}") from None


def load(root: Path, cfg: Any, study: str) -> Claims:
    rel = f"{folder(cfg, study)}/claims.toml"
    data = _read(root, rel)
    if data is None:
        raise StudyPaperError(f"no {rel} (steward study from-paper {study} --title … --text FILE)")
    try:
        return parse_claims(data)
    except StudyPaperError as e:
        raise StudyPaperError(f"{rel}: {e}") from None


def load_plan(root: Path, cfg: Any, study: str, read: Any = None) -> Plan | None:
    rel = f"{folder(cfg, study)}/plan.json"
    data = (read or (lambda r: _read(root, r)))(rel)
    if data is None:
        return None
    try:
        return Plan.model_validate_json(data)
    except ValueError as e:
        raise StudyPaperError(f"{rel}: {_message(e)}") from None


def load_results(root: Path, cfg: Any, study: str, read: Any = None) -> list[tuple[str, Results]]:
    base = root / folder(cfg, study) / "results"
    if base.is_symlink():
        raise StudyPaperError(f"{folder(cfg, study)}/results is a link, which is not followed")
    out = []
    for name in sorted(p.name for p in base.glob("*.json")) if base.is_dir() else []:
        rel = f"{folder(cfg, study)}/results/{name}"
        try:
            out.append((rel, Results.model_validate_json((read or (lambda r: _read(root, r)))(rel) or b"")))
        except ValueError as e:
            raise StudyPaperError(f"{rel}: {_message(e)}") from None
    return out


# ---------------------------------------------------------------- checks
def _lost_sign(quote: str, printed: str) -> str:
    """Some PDFs give a sign as a letter: "fold changes of z2" was printed with a sign for "at least"."""
    m = re.search(rf"(?<!\w)[a-z\ufffd\ue000-\uf8ff]{re.escape(plain(printed))}(?![\w])", plain(quote))
    return f"; {m[0]!r} may be a sign that the PDF's text lost: look at the page, correct a copy of the text, and give that with --text" if m else ""


def own_problems(claims: Claims) -> list[str]:
    """What the list itself shows, without the paper."""
    out = [f"claim {c.id}: {c.number} is not in its sentence{_lost_sign(c.quote, c.number)}" for c in claims.claims if c.number and c.quote and not has_number(c.quote, c.number)]
    for s in claims.settings:
        if s.stated and s.quote and (odd := unquoted_numbers(s.main, s.quote)):
            out.append(f"setting {s.id}: {', '.join(odd)} is not in its sentence, so the paper does not state it there{_lost_sign(s.quote, odd[0])}")
    if q := claims.question:
        out += [f"question: say what {what} would mean" for what, said in (("yes", q.yes), ("no", q.no), ("\"the data cannot say\"", q.cannot_say)) if not re.search(r"\w", said)]
        out += [f"claim {c.id}: the number of rows kept is no finding, so it cannot be the known result" for c in claims.claims if c.known and re.search(r"[:.]rows$", c.measure or "")]
    out += [f"setting {s.id}: left_out needs a reason in words, and a setting that is still open" for s in claims.settings if s.left_out and (s.stated or not re.search(r"\w{3}", s.left_out))]
    return out


def identity_problems(claims: Claims, seen: list[who.Identity]) -> list[str]:
    """Different tumours under one name stop the plan until somebody says why (STW-099)."""
    kinds, why = who.different(seen), claims.identity.why if claims.identity else None
    if why and not kinds:
        return ["[identity] why: the data do not hold two different tumours that go by one name; take it away"]
    if why or not kinds:
        return []
    return [f"the data hold different tumours that go by one name ({', '.join(kinds)}); change the data, or say in one sentence why they stand together: [identity] why = \"…\""]


def identity_unknown(claims: Claims, seen: list[who.Identity], text: str = "") -> list[str]:
    """A study that speaks of the line, and data that nobody looked up."""
    if not who.asks(text + json.dumps(claims.model_dump(mode="json", include={"paper", "question", "claims"}), ensure_ascii=False)):
        return []
    if not seen:
        return [who.NOBODY_LOOKED]
    known, bare = any(r.study for r in seen), [k for k, n in claims.inputs().items() if not n]
    out = [] if known else [who.NOT_KNOWN]
    if bare and (not known or any(claims.inputs().values())):
        out.append(f"No public number at {', '.join(bare)}. If it holds MC38 data, nobody looked up which tumour.")
    return out


def identity_said(claims: Claims, seen: list[who.Identity]) -> list[str]:
    """What the lookup says, for the person; never a verdict."""
    out = []
    for r in seen:
        at = [k for k, n in claims.inputs().items() if n == r.asked]
        out.append(who.said(r) + (f" Input: {', '.join(at)}." if at else ""))
    return [*out, *who.warnings(seen)]


def identity_now(root: Path, claims: Claims, plan: Plan | None, study: str) -> tuple[list[who.Identity], list[str]]:
    """What was looked up when the plan was fixed. Only without a plan that fits, the table of today is asked."""
    if plan and plan.plans[0].fits(claims):
        return plan.plans[0].identity, plan.plans[0].unknown
    seen = claims.lookup()
    return seen, identity_unknown(claims, seen, (_read(root, text_rel(study)) or b"").decode("utf-8", "replace"))


def paired(claims: Claims) -> list[str]:
    """STW-103: that donors are in the model is a choice of the analysis, and is told like the settings."""
    return [f"{s.id}: {len(s.donors)} donors, each compared with themselves (the donor is in the model).{f' Why: {s.donors_why}' if s.donors_why else ''}" for s in claims.steps if s.donors]


def quote_problems(claims: Claims, text: str) -> list[str]:
    """What the paper's text does not bear out. A sentence that is there can still be misunderstood; a person looks at that."""
    whole, out = plain(text), own_problems(claims)
    item: Any
    for what, item in [*(("claim", c) for c in claims.claims), *(("setting", s) for s in claims.settings if s.quote)]:
        printed = item.number if what == "claim" else None
        if not in_paper(whole, item.quote):
            out.append(f"{what} {item.id}: its sentence is not in the paper's text")
        elif printed and has_number(item.quote, printed) and not in_paper(whole, item.quote, printed):
            out.append(f"claim {item.id}: {printed} is only a part of a number in the paper; quote the whole one")
    return out


def check(root: Path, cfg: Any, study: str, run: bool = True) -> tuple[Claims, list[str], bool]:
    """(the claims, what is wrong with them, was the paper's text here to check against). `run`: is something still to be run?
    A finished plan is not measured against the recipes and data of today."""
    claims = load(root, cfg, study)
    data = _read(root, text_rel(study))
    from . import study_go

    steps = [*(study_go.problems(root, claims) if claims.steps else []), *identity_problems(claims, identity_now(root, claims, load_plan(root, cfg, study), study)[0])] if run else []
    if claims.paper is None:
        return claims, [*own_problems(claims), *steps], True                                      # a question has no text to look into
    if data is None:
        return claims, [*own_problems(claims), *steps], False
    problems = [*quote_problems(claims, data.decode("utf-8", "replace")), *steps]
    if claims.paper.text_sha256 != hashlib.sha256(data).hexdigest():
        problems.insert(0, "the paper's text is not the one in [paper] text_sha256")
    return claims, problems, True


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _dump(model: Strict) -> bytes:
    return (json.dumps(model.model_dump(mode="json", by_alias=True, exclude_none=True), indent=1, ensure_ascii=False) + "\n").encode()


def fix(root: Path, cfg: Any, study: str, reason: str | None = None) -> tuple[Fixed, bool]:
    """Fix the plan as it stands: (the plan, is it new). Another plan after the first needs a reason; the first stays."""
    from .fsutil import safe_write

    claims, problems, checked = check(root, cfg, study)
    if problems:
        raise StudyPaperError("the claims are not ready: " + "; ".join(problems))
    old = load_plan(root, cfg, study)
    if old and old.plans[0].fits(claims):
        return old.plans[0], False
    seen, unknown = identity_now(root, claims, old, study)
    if old is None and load_results(root, cfg, study):
        raise StudyPaperError("there are results without a plan; a plan made after its results is none")
    if old and not reason:
        raise StudyPaperError("the plan is fixed and the claims have changed; say why with --reason, and run everything again")
    new = Fixed(sha256=claims.digest(seen, unknown), at=_now(), reason=reason if old else None, quotes_checked=checked, identity=seen, unknown=unknown)
    plan = Plan(schema="steward.study_plan/0.1", plans=[new, *(old.plans if old else [])], results=old.results if old else [], yes=old.yes if old else [],
                samples=old.samples if old else [], what_if=old.what_if if old else [])  # type: ignore[call-arg]
    safe_write(root, f"{folder(cfg, study)}/plan.json", _dump(plan))
    return new, True


def result_problems(claims: Claims, res: Results) -> list[str]:
    """Nothing may be left out: every combination once, and in each a value or an explicit null for every claim."""
    want = {tuple(sorted(r.items())) for r in claims.runs()}
    have = [tuple(sorted(r.settings.items())) for r in res.runs]
    out = []
    if missing := want - set(have):
        out.append(f"{len(missing)} of {len(want)} combinations of settings are missing, e.g. {dict(sorted(missing)[0])}")
    if extra := set(have) - want:
        out.append(f"{len(extra)} combination(s) are not in the plan, e.g. {dict(sorted(extra)[0])}")
    if len(set(have)) != len(have):
        out.append("a combination is there twice")
    runnable = {c.id: c for c in claims.claims if not c.could_not_run}
    for r in res.runs:
        if set(r.values) != set(runnable):
            odd = sorted(set(r.values) ^ set(runnable))
            out.append(f"values and claims do not agree in one run: {', '.join(odd[:5])}")
            break
        bad = [k for k, v in r.values.items() if v is not None and (isinstance(v, str) != (runnable[k].kind == "direction")
                                                                   or isinstance(v, (int, float)) and not abs(v) <= LARGEST)]
        if bad:
            out.append(f"{bad[0]}: a direction is up, down or none; the others are numbers of ordinary size")
            break
    if claims.control is not None and not res.control:
        out.append("the control was not run")
    return out


def _once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    if len({k for k, _ in pairs}) != len(pairs):
        raise ValueError("a key is there twice")
    return dict(pairs)


def _plan_commit(root: Path, rel: str, sha: str) -> str | None:
    """The commit that holds this plan already, if any: the only sign of the order that nobody can edit in passing."""
    from .fsutil import git_run

    try:
        done = git_run(root, "show", f"HEAD:./{rel}")
        if Plan.model_validate_json(done.stdout).plans[0].sha256 != sha:
            return None
        return git_run(root, "rev-parse", "HEAD").stdout.decode().strip()[:12] or None
    except (OSError, ValueError, AttributeError):
        return None


def record(root: Path, cfg: Any, study: str, source: Path) -> str:
    """Take the results of one program into the study. Refused without the plan that was fixed before them."""
    try:
        res = Results.model_validate_json(json.dumps(json.loads(source.read_bytes(), object_pairs_hook=_once)))
    except (OSError, ValueError, RecursionError) as e:
        raise StudyPaperError(f"{source}: {_message(e)}") from None
    return keep(root, cfg, study, res)


def ready(root: Path, cfg: Any, study: str, run: bool = True) -> tuple[Claims, Plan]:
    """The claims and the plan, when they still belong together."""
    claims, problems, _ = check(root, cfg, study, run)
    plan = load_plan(root, cfg, study)
    if plan is None:
        raise StudyPaperError(f"fix the plan first: steward study plan {study} --fix")
    if not plan.plans[0].fits(claims):
        raise StudyPaperError("the claims are not the ones in the fixed plan")
    if problems:
        raise StudyPaperError("the claims are not ready: " + "; ".join(problems))
    return claims, plan


def results_rel(cfg: Any, study: str, program: str, plan: str) -> str:
    name = re.sub(r"[^a-z0-9]+", "-", program.lower()).strip("-")[:60] or "program"
    return f"{folder(cfg, study)}/results/{name}-{plan[:8]}.json"        # the results of an earlier plan stay beside it


def keep(root: Path, cfg: Any, study: str, res: Results, by: Literal["steward", "file"] = "file") -> str:
    from .fsutil import safe_write

    claims, plan = ready(root, cfg, study)
    now = plan.plans[0].sha256
    if res.plan not in (None, now):
        raise StudyPaperError("these results were made for another plan")
    if wrong := result_problems(claims, res):
        raise StudyPaperError("the results are not complete: " + "; ".join(wrong))
    res.plan, res.recorded, res.by = now, _now(), by
    if by == "file":
        res.r = None
    rel = results_rel(cfg, study, res.program, now)
    if by == "steward" and any(k.file == rel and r.by == "file" for k in plan.results for path, r in load_results(root, cfg, study) if path == k.file):
        res.program += ", run by Steward"                               # the same program was taken in from a file before; neither replaces the other
        rel = results_rel(cfg, study, res.program, now)
    if any(k.file == rel for k in plan.results) or any(path == rel for path, _ in load_results(root, cfg, study)):
        raise StudyPaperError(f"{rel}: the results of this program for this plan were already taken in; they are never replaced")
    data, plan_rel = _dump(res), f"{folder(cfg, study)}/plan.json"
    plan.results.insert(0, Kept(file=rel, sha256=hashlib.sha256(data).hexdigest(), plan=now, at=res.recorded,
                                said=first_sentence(claims, res), plan_commit=_plan_commit(root, plan_rel, now)))
    safe_write(root, rel, data)
    safe_write(root, plan_rel, _dump(plan))
    return rel


# ---------------------------------------------------------------- the verdict
def mark(kind: str, printed: float, found: float) -> str:
    off = abs(found - printed)
    slack = (FEW_MATCH, FEW_CLOSE) if kind == "count" else (0, 0)
    near = off * (1 - 1e-12)  # 10 % is inside, whatever the last bit says
    return "matches" if near <= max(MATCH * abs(printed), slack[0]) else "close" if near <= max(CLOSE * abs(printed), slack[1]) else "differs"


class Row:
    """One claim of the paper with what one program gave for it."""

    def __init__(self, claim: Claim, main: Any, others: list[Any], every: list[tuple[Any, Any]] | None = None) -> None:
        """`others`: one value for each combination that can change this number. `every`: (that combination, value) for each run of the plan."""
        self.claim, self.main, self.others = claim, main, others
        self.every = every or list(enumerate([main, *others]))
        self.matching = sum(self._one(v) == "matches" for v in [main, *others])
        self.verdict, self.why = self._decide()

    def _one(self, v: Any) -> str | None:
        if v is None:
            return None
        if self.claim.kind == "direction":
            return "matches" if v == self.claim.direction else "differs"
        assert self.claim.number is not None
        return mark(self.claim.kind, number(self.claim.number) or 0.0, float(v))

    def _decide(self) -> tuple[str, str]:
        c = self.claim
        if c.could_not_run:
            return "could not be run", c.could_not_run
        if self.main is None:
            return "could not be run", "the planned setting gave no value" + (": the test left this gene set out, e.g. for its size" if c.kind == "direction" else "")
        if c.not_comparable:
            return "not comparable", c.not_comparable
        got = self._one(self.main)
        assert got is not None
        every, total = 1 + len(self.others), 1 + sum(v is not None for v in self.others)
        said = f"{self.matching} of {total} settings match" if total > 1 else "run in the planned setting only" if every > 1 else ""
        if 1 < total < every:
            said += f", {every - total} gave no value"
        return "only with an unstated setting" if got == "differs" and self.matching else got, said

    @property
    def printed(self) -> str:
        return self.claim.number or self.claim.direction or ""

    @property
    def spread(self) -> str:
        values = [v for v in [self.main, *self.others] if v is not None]
        if not values:
            return ""
        if self.claim.kind == "direction":
            return ", ".join(sorted(set(values)))
        low, high = min(values), max(values)
        return _show(low) if low == high else f"{_show(low)} to {_show(high)}"


def _show(v: Any) -> str:
    return "none" if v is None else v if isinstance(v, str) else f"{v:,}" if isinstance(v, int) else f"{v:,.4g}"


def rows(claims: Claims, res: Results | None) -> list[Row]:
    if res is None:
        return [_kind(claims)(c, None, []) for c in claims.claims]
    by = {tuple(sorted(r.settings.items())): r.values for r in res.runs}
    runs = [by[tuple(sorted(r.items()))] for r in claims.runs()]
    return [_row(claims, c, [r.get(c.id) for r in runs]) for c in claims.claims]


def _kind(claims: Claims) -> type[Row]:
    from .study_question import Check

    return Row if claims.paper else Check


def _row(claims: Claims, claim: Claim, values: list[Any]) -> Row:
    """32 runs in which only 16 can change this number are 16 settings, not 32."""
    from . import study_go

    every = claims.runs()
    keys = [study_go.read_by(claims, claim, r) for r in every]
    seen: dict[Any, Any] = {}
    for k, v in zip(keys, values):
        if seen.get(k) is None:
            seen[k] = v
        elif v is not None and v != seen[k]:                            # a program of their own may read more than the recipe does
            return _kind(claims)(claim, values[0], values[1:])
    return _kind(claims)(claim, values[0], [v for k, v in seen.items() if k != keys[0]], list(zip(keys, values)))


def together(table: list[Row]) -> str:
    """How many settings bring back every number at once: a setting for each number apart would be picking."""
    numbers = [r for r in table if r.claim.kind != "direction" and r.verdict not in ("not comparable", "could not be run")]
    runs = {tuple(r.every[k][0] for r in numbers): k for k in reversed(range(min((len(r.every) for r in numbers), default=0)))}
    total = len(runs)
    if len(numbers) < 2 or total < 2:
        return ""
    left = sum(r.claim.kind != "direction" for r in table) - len(numbers)
    n = sum(all(r._one(r.every[k][1]) == "matches" for r in numbers) for k in runs.values())
    return f"{n or 'None'} of the {total} settings {'matches' if n == 1 else 'match'} all {len(numbers)} numbers at once.{f' {left} more could not be counted.' if left else ''}"


def control_ok(claims: Claims, res: Results) -> bool:
    import statistics

    return claims.control is None or all(found and statistics.median(found) <= claims.control.most for found in (res.control, *(c.found for c in res.more_controls)))


def headline(table: list[Row], ok: bool) -> str:
    if not ok:
        return "The control found too much, so the numbers below decide nothing."
    n = {v: sum(r.verdict == v for r in table) for v in VERDICTS}
    said = [f"{n[v]} {words}" for v, words in (
        ("matches", "match" + ("es" if n["matches"] == 1 else "")), ("close", "close"),
        ("only with an unstated setting", "come" + ("s" if n["only with an unstated setting"] == 1 else "") + " back only with a setting that we did not find in the paper"),
        ("differs", "differ" + ("s" if n["differs"] == 1 else "")), ("not comparable", "not comparable"), ("could not be run", "could not be run")) if n[v]]
    return f"Of {len(table)} result{'s' if len(table) != 1 else ''} in the paper: {', '.join(said)}."


def first_sentence(claims: Claims, res: Results | None) -> str:
    """What the page says first."""
    table, ok = rows(claims, res), res is None or control_ok(claims, res)
    if claims.question:
        from .study_question import headline as answered

        return answered(claims, table, ok)
    return headline(table, ok)


# ---------------------------------------------------------------- R-75
def study_details(root: Path, cfg: Any, study: str, read: Any) -> list[tuple[str, dict[str, Any]]]:
    """(status, detail) for R-75; nothing for a study without claims. `read` gives None for a file that is not there."""
    base = folder(cfg, study)
    data, planned = read(f"{base}/claims.toml"), read(f"{base}/plan.json")
    ours = planned is not None and b"steward.study_plan" in planned
    if not ours and (data is None or b"steward.study_claims" not in data):
        return []                                                       # a file of the same name that is not Steward's
    if data is None:
        return [("FAIL", {"code": "R-75.claims_invalid", "path": f"{base}/claims.toml", "message": "there is a plan, and its list of numbers is gone"})]
    try:
        claims = parse_claims(data)
        plan, res = load_plan(root, cfg, study, read) if ours else None, load_results(root, cfg, study, read)
        if wrong := own_problems(claims):
            raise StudyPaperError("; ".join(wrong[:5]))
    except StudyPaperError as e:
        begun = ours or (root / base / "results").exists()
        return [("FAIL", {"code": "R-75.claims_invalid", "path": f"{base}/claims.toml", "message": str(e)}) if begun else
                ("INCOMPLETE", {"code": "R-75.claims_unfinished", "path": f"{base}/claims.toml", "message": f"the list is not finished: {e}"})]
    if plan is None:
        return [("FAIL", {"code": "R-75.plan_changed", "path": f"{base}/plan.json", "message": "there are results and no fixed plan"})] if res else []
    out: list[tuple[str, dict[str, Any]]] = []
    if not plan.plans[0].fits(claims):
        out.append(("FAIL" if res else "INCOMPLETE", {"code": "R-75.plan_changed", "path": f"{base}/claims.toml",
                    "message": "the claims are not the ones that were fixed" + (" before the results" if res else "")}))
    kept = {k.file: k for k in plan.results}
    for rel in sorted(set(kept) - {rel for rel, _ in res}):
        out.append(("FAIL", {"code": "R-75.results_changed", "path": rel, "message": "results that were taken in are gone"}))
    current = any(r.plan == plan.plans[0].sha256 for _, r in res)
    for rel, r in res:
        if not any(p.sha256 == r.plan and r.recorded and p.at <= r.recorded for p in plan.plans):
            out.append(("FAIL", {"code": "R-75.results_without_plan", "path": rel, "message": "no plan was fixed before these results"}))
        elif rel not in kept or hashlib.sha256(read(rel) or b"").hexdigest() != kept[rel].sha256:
            out.append(("FAIL", {"code": "R-75.results_changed", "path": rel, "message": "not the file that was taken in with steward study results"}))
        elif r.plan != plan.plans[0].sha256:
            if not current:
                out.append(("INCOMPLETE", {"code": "R-75.results_old_plan", "path": rel, "message": "made for an earlier plan; run them again"}))
        elif wrong := result_problems(claims, r):
            out.append(("FAIL", {"code": "R-75.results_without_plan", "path": rel, "message": "; ".join(wrong)}))
    old = read(f"{base}/answer.json")
    if old is not None and b"steward.study_answer" in old and plan.plans[0].sha256.encode() not in old:
        out.append(("INCOMPLETE", {"code": "R-75.results_old_plan", "path": f"{base}/answer.json", "message": "the draft was made for an earlier plan; move its folder away and run steward study draft again"}))
    return out


# ---------------------------------------------------------------- the commands
TEMPLATE = '''schema = "steward.study_claims/0.1"
# Fill this in from the paper, then: steward study claims {id}
# A claim without its sentence is not a claim. Copy sentences as they are printed.

[paper]
title = {title}
{doi}text_sha256 = "{sha}"
# conclusion = "What the paper concludes, in one sentence"

# An analysis that must find about nothing. `most`: how high the median of its counts may be.
# [control]
# text = "The same test with the groups shuffled, ten times"
# most = 5

# Every choice of the method. Stated in the paper: one option, and its sentence in quote. Not stated: every
# reasonable option; `main` is the one you plan to judge by, chosen before any result.
# [[settings]]
# id = "cutoff"
# text = "Adjusted p-value"
# stated = true
# main = "0.05"
# options = ["0.05"]
# quote = "genes with an adjusted p-value below 0.05"
#
# [[settings]]
# id = "model"
# text = "One model of all samples, or one for each comparison"
# stated = false
# main = "one"
# options = ["one", "two"]

# [[claims]]
# id = "genes-up"
# text = "Genes that go up"
# kind = "count"                 # count | measure (a fold change, a share) | direction (up or down)
# number = "1,353"
# unit = "genes"
# quote = "1,353 genes were up-regulated"
# where = "Results, first paragraph"
# measure = "genes:treated.up"   # with [[steps]]: which number it is
# not_comparable = "why, if our number counts something else"
# could_not_run = "why, if there is no data, code or tested recipe"

# To let Steward run it (steward recipes list, steward recipes show rnaseq-counts):
# [[steps]]
# id = "genes"
# recipe = "rnaseq-counts"
# inputs.table = {{ path = "data/counts.txt.gz", sha256 = "?", study = "GSE…" }}   # study: its public number, if it has one
# groups.treated = ["sample1", "sample2"]
# groups.vehicle = ["sample3", "sample4"]
# donors.D1 = ["sample1", "sample3"]   # only when the same donor gave a sample to both sides; then for every sample
# donors_why = "the paper says: paired design"
# comparisons = [{{ id = "treated", case = "treated", control = "vehicle" }}]
'''


def add_parsers(stsub: Any, common: Any) -> None:
    q = stsub.add_parser("from-question", parents=[common], help="start a study that answers a question with public data")
    q.add_argument("id")
    q.add_argument("question", help="the question, in one sentence")
    a = stsub.add_parser("from-paper", parents=[common], help="start a study that finds a paper's numbers again")
    a.add_argument("id")
    a.add_argument("--title", required=True, help="the paper's title")
    a.add_argument("--doi")
    a.add_argument("--text", type=Path, metavar="FILE", help="the paper: PDF, web page, article XML or text; it stays on this computer")
    a.add_argument("--fetch", action="store_true", help="ask PubMed Central for the open full text of --doi instead of --text")
    b = stsub.add_parser("claims", parents=[common], help="check a study's list of the paper's numbers against its text")
    b.add_argument("id")
    c = stsub.add_parser("plan", parents=[common], help="show a study's plan; --fix fixes it before any result")
    c.add_argument("id")
    c.add_argument("--fix", action="store_true")
    c.add_argument("--reason", help="why a fixed plan is replaced")
    m = stsub.add_parser("samples", parents=[common], help="show the samples of each group; --confirm writes down that a person looked at them")
    m.add_argument("id")
    m.add_argument("--confirm", metavar="WORDS", help="who looked, and their words; kept in the record")
    g = stsub.add_parser("go", parents=[common], help="say what running the plan costs; with --yes, run it with its recipes")
    g.add_argument("id")
    g.add_argument("--yes", metavar="WORDS", help="who agreed, and their words; kept in the record")
    g.add_argument("--r", nargs="?", const="ask", choices=["ask", "here", "install", "colab"], help="a second check with DESeq2 in R; alone it shows the three ways and what each needs")
    d = stsub.add_parser("results", parents=[common], help="take the numbers of one program into a study with a fixed plan")
    d.add_argument("id")
    d.add_argument("file", type=Path)
    w = stsub.add_parser("what-if", parents=[common], help="after the result: try another setting and see which verdicts change")
    w.add_argument("id")
    w.add_argument("change", nargs="+", metavar="SETTING=VALUE")
    w.add_argument("--yes", metavar="WORDS", help="who agreed, and their words; needed when something has to run")
    e = stsub.add_parser("page", parents=[common], help="write the result page: each number of the paper beside the one found, or the answer to the question")
    e.add_argument("id")
    h = stsub.add_parser("files", parents=[common], help="look at a folder of read files (FASTQ): pairs, copies, empty or mixed files; starts nothing")
    h.add_argument("folder", type=Path)
    f = stsub.add_parser("draft", parents=[common], help="write a draft text for an answered question; its numbers come from the result files")
    f.add_argument("id")


COMMANDS = ("from-paper", "from-question", "claims", "plan", "samples", "go", "results", "what-if", "page", "draft")


def fetch(doi: str) -> bytes:
    """The open full text of a paper as article XML, from PubMed Central. The DOI is all that is sent."""
    import urllib.parse

    from .biodata import FetchError, _get, _json

    bare = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi.strip(), flags=re.I)
    if not re.fullmatch(r"10\.\d{4,9}/[^\s\"\[\]]+", bare):
        raise StudyPaperError(f"{doi} is not a DOI")
    host = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
    try:
        found = _json(f"{host}/esearch.fcgi?" + urllib.parse.urlencode({"db": "pmc", "retmode": "json", "term": f'"{bare}"[DOI]'}))
        ids = found.get("esearchresult", {}).get("idlist", [])
        if len(ids) != 1 or not str(ids[0]).isdigit():
            raise StudyPaperError("PubMed Central does not have this paper; download it yourself and use --text")
        with _get(f"{host}/efetch.fcgi?" + urllib.parse.urlencode({"db": "pmc", "id": ids[0]})) as r:
            data = r.read(60_000_001)
    except (FetchError, OSError) as e:
        raise StudyPaperError(f"PubMed Central did not answer: {e}") from None
    if b"<body" not in data or bare.lower().encode() not in data.lower():
        raise StudyPaperError("PubMed Central may not give the full text of this paper; download it yourself and use --text")
    return data


def _record(root: Path, cfg: Any, study: str, title: str, kind: str) -> list[str]:
    from .cli_research import _new_file
    from .records import STUDY_TEMPLATE

    rel = f"{folder(cfg, study)}.toml"
    if (root / rel).exists():
        return []
    _new_file(root, rel, STUDY_TEMPLATE.format(id=study, title=json.dumps(title, ensure_ascii=False)[1:-1], kind=kind, today=_now()[:10]))
    return [rel]


def start(root: Path, cfg: Any, study: str, title: str, doi: str | None, source: Path) -> list[str]:
    from .fsutil import safe_write

    try:
        text = paper_text(source).encode("utf-8")
    except OSError as e:
        raise StudyPaperError(f"{source}: {e.strerror}") from None
    rel = f"{folder(cfg, study)}/claims.toml"
    if (root / rel).exists():
        raise StudyPaperError(f"{rel} exists; never overwritten")
    safe_write(root, ".steward/papers/.gitignore", b"*\n")               # also where the project has no steward block
    safe_write(root, text_rel(study), text, mode=0o600)
    made = _record(root, cfg, study, title, "reproduction")
    body = TEMPLATE.format(id=study, title=json.dumps(title, ensure_ascii=False), doi=f"doi = {json.dumps(doi)}\n" if doi else "", sha=hashlib.sha256(text).hexdigest())
    safe_write(root, rel, body.encode("utf-8"), exclusive=True)
    return [*made, rel]


def in_git(root: Path, path: Path) -> bool:
    """Would `git add` take this file?"""
    from .fsutil import git_run

    try:
        rel = path.resolve().relative_to(root.resolve())
        return bool(git_run(root, "ls-files", "--cached", "--others", "--exclude-standard", "--", str(rel)).stdout.strip())
    except (ValueError, OSError):
        return False


def _as_fold(main: str) -> str:
    from .study_go import value

    x = value("fold", main) if main.lower().startswith("log2") else None
    return f" = {x:.3g}-fold" if x else ""


def _plan_text(claims: Claims, plan: Plan | None, data: list[str]) -> str:
    state = "not fixed" if plan is None else f"fixed {plan.plans[0].at}" if plan.plans[0].fits(claims) else "CHANGED since it was fixed"
    runs = claims.runs()
    out = [f"Plan: {state}", f"  marks: matches within {MATCH:.0%} (or {FEW_MATCH} for counts), close within {CLOSE:.0%} (or {FEW_CLOSE})",
           f"  runs: {len(runs)}, judged by the first; all are shown"]
    if claims.question:
        out[1] = f"  yes: {claims.question.yes}\n  no: {claims.question.no}\n  the data cannot say: {claims.question.cannot_say}"
        out += [f"  check {c.id}: {'known, must come out: ' if c.known else ''}{c.text}" for c in claims.claims]
    out += [f"  {s.id}: {s.main}{_as_fold(s.main)}" + (" (stated in the paper)" if s.stated else f" ({'not stated; ' if claims.paper else ''}also {', '.join(o for o in s.options if o != s.main) or 'nothing else'}{'; not every option is run: ' + s.left_out if s.left_out else ''})")
            for s in claims.settings]
    out += [f"  {said}" for said in paired(claims)]
    if claims.control:
        out.append(f"  control: {claims.control.text}; the median may be {claims.control.most}")
    out += [f"  data: {said}" for said in data]
    return "\n".join(out)


def files(folder_: Path) -> int:
    """STW-099: are the read files usable? Needs no study and starts nothing."""
    import sys

    from .status import EXIT_DATAERR, EXIT_OK

    try:
        table, notes = who.read_files(folder_)
    except OSError as e:
        print(f"steward: {folder_}: {e.strerror}", file=sys.stderr)
        return EXIT_DATAERR
    if not table:
        print(f"steward: no read files (.fastq or .fq, also .gz) in {folder_}; folders inside it are not searched", file=sys.stderr)
        return EXIT_DATAERR
    head = {"file": "File", "pair": "Pair", "length": "Read length", "trouble": "What is wrong"}
    wide = {k: max(len(r[k]) for r in [head, *table]) for k in head}
    for r in [head, *table]:
        print("  ".join(r[k].ljust(wide[k]) for k in head).rstrip())
    print("\n".join(["", *notes, who.CANNOT]))
    return EXIT_DATAERR if any(r["trouble"] for r in table) else EXIT_OK


def command(args: Any, root: Path, cfg: Any) -> int:
    import sys

    from .cli_research import _check_id
    from .recipes_run import RecipeError
    from .status import EXIT_DATAERR, EXIT_OK, EXIT_USAGE

    if not _check_id(args.id):
        return EXIT_USAGE
    try:
        if args.study_command == "from-paper":
            if bool(args.text) == args.fetch or args.fetch and not args.doi:
                print("steward: give the paper with --text FILE, or --doi with --fetch", file=sys.stderr)
                return EXIT_USAGE
            import tempfile

            with tempfile.TemporaryDirectory(prefix="steward-paper-") as t:
                source = args.text
                if args.fetch:
                    source = Path(t) / "paper.xml"
                    source.write_bytes(fetch(args.doi))
                for rel in start(root, cfg, args.id, args.title, args.doi, source):
                    print(f"{rel}: created")
            if args.text and in_git(root, args.text):
                print(f"Take care: {args.text} lies in this project and git does not ignore it, so a commit could publish the paper.")
            print(f"The paper's text is in {text_rel(args.id)}, on this computer only.\nNext: list its numbers and settings, then steward study claims {args.id}")
        elif args.study_command == "from-question":
            from . import study_question

            for rel in study_question.start(root, cfg, args.id, args.question):
                print(f"{rel}: created")
            print(f"Next: say what yes, no and \"the data cannot say\" would mean, choose the data and the checks, then steward study claims {args.id}")
        elif args.study_command == "samples":
            from . import study_go

            print(study_go.samples(root, cfg, args.id, args.confirm))
        elif args.study_command == "what-if":
            from . import study_whatif

            print(study_whatif.command(root, cfg, args.id, args.change, args.yes))
        elif args.study_command == "draft":
            from . import study_question

            for rel in study_question.draft(root, cfg, args.id):
                print(f"{rel}: written")
            print("Read it as a draft: the numbers are filled in from the result files, the sentences are yours to write.")
        elif args.study_command == "claims":
            claims, problems, here = check(root, cfg, args.id)
            seen, unknown = identity_now(root, claims, load_plan(root, cfg, args.id), args.id)
            for p in [*problems, *identity_said(claims, seen), *unknown]:
                print(p)
            print(f"{len(claims.claims)} {'claim' if claims.paper else 'check'}(s), {len(claims.settings)} setting(s)" + (f", {sum(not s.stated for s in claims.settings)} not stated in the paper" if claims.paper else "")
                  + ("" if here else "\nThe paper's text is not on this computer, so the sentences were not looked up."))
            if problems:
                return EXIT_DATAERR
            from .recipes_run import load as recipe

            from .study_question import uncovered

            for p in uncovered(claims):
                print(p)
            for r in dict.fromkeys(s.recipe for s in claims.steps):
                print(f"{r} cannot use: {'; '.join(recipe(r).cannot)}. If your data are one of these, the answer would be weaker than it looks.")
            print(("Read the list yourself: a sentence that is there can still be misunderstood." if claims.paper else "Read it yourself: do the checks ask what the question asks?") + f" Then: steward study plan {args.id} --fix")
        elif args.study_command == "plan":
            if args.fix:
                plan, new = fix(root, cfg, args.id, args.reason)
                print(f"The plan is {'fixed' if new else 'already fixed'}: sha256 {plan.sha256[:16]}…, {plan.at}. Commit it before anything runs.")
            claims = load(root, cfg, args.id)
            now = load_plan(root, cfg, args.id)
            seen, unknown = identity_now(root, claims, now, args.id)
            print(_plan_text(claims, now, [*identity_said(claims, seen), *unknown]))
        elif args.study_command == "go":
            from . import study_go

            study_go.command(args, root, cfg)
        elif args.study_command == "results":
            print(f"{record(root, cfg, args.id, args.file)}: recorded. Next: steward study page {args.id}")
        else:
            from . import study_page

            for rel in study_page.write(root, cfg, args.id):
                print(f"{rel}: written")
    except (StudyPaperError, RecipeError, OSError) as e:
        print(f"steward: {e}", file=sys.stderr)
        return EXIT_DATAERR
    return EXIT_OK
