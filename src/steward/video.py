"""The video kit (1.5.0, RELEASE_v1.5.0_SPEC): plans for short research videos, and what keeps them private.

It reads declarations and files. It never renders, never starts a media tool from a check, and uses no network or model.
Evidence status (a claim) and representation (a scene) are separate: an illustration may show a published result.
"""

from __future__ import annotations

import contextlib
import math
import re
import unicodedata
from pathlib import PurePosixPath
from typing import Annotated, Any, Literal, Union

from pydantic import Field, model_validator

from .models import Identifier, Sentinel, Strict, Text

REPRESENTATIONS = ("footage", "data", "illustrative", "invented-data", "prediction", "hypothetical", "fiction")
NEEDS_LABEL = ("illustrative", "invented-data", "prediction", "hypothetical", "fiction")
SEES_NOT = "These checks read the plan and files. They do not see the picture, hear the voice or judge the science."

Id = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")]
Seconds = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Source = Annotated[str, Field(pattern=r"^((value|claim|cite|contract|doi|pmid|arxiv):\S.*|https://[^\s/]+(/\S*)?)$")]


def _inside(rel: str) -> str:
    from .fsutil import escapes_root

    if escapes_root(rel):
        raise ValueError(f"{rel!r} must be a relative path inside the video's folder")
    return rel


# ---------------------------------------------------------------- plan
class Scene(Strict):
    id: Id
    kind: Literal["narrative", "quiz"] = "narrative"
    start_s: Seconds
    end_s: Seconds
    narration: str = ""
    on_screen: list[str] = Field(default_factory=list)
    representation: Literal["footage", "data", "illustrative", "invented-data", "prediction", "hypothetical", "fiction"]
    label: str = ""
    claims: list[Id] = Field(default_factory=list)
    no_claims_reason: Text | None = None
    question_end_s: Seconds | None = None   # quiz: when the question has been asked
    answer_at_s: Seconds | None = None      # quiz: when the answer appears
    min_pause_s: Seconds | None = None      # quiz: the least time to think between the two


class VideoClaim(Strict):
    id: Id
    text: Text
    origin: Literal["own", "cited"] = "own"
    status: Literal["proposed", "implemented", "preliminary", "validated", "published", "unknown"]
    sources: list[Source] = Field(default_factory=list)
    no_source_reason: Text | None = None


class Resource(Strict):
    id: Id
    kind: Literal["paper", "preprint", "repository", "dataset", "documentation"]
    title: Text
    url: Annotated[str, Field(pattern=r"^https://[^\s/]+(/\S*)?$")] | None = None
    identifier: Identifier | None = None
    show: list[Literal["description", "end-screen"]] = Field(default_factory=lambda: ["description"])

    @model_validator(mode="after")
    def _reachable(self) -> "Resource":
        if self.url is None and self.identifier is None:
            raise ValueError(f"resource {self.id!r} needs a url or an identifier")
        return self


class Disclosure(Strict):
    used: Union[bool, Sentinel]
    text: str = ""

    @model_validator(mode="after")
    def _worded(self) -> "Disclosure":
        if self.used is True and not self.text.strip():
            raise ValueError("a disclosure in use needs its text")
        return self


class Disclosures(Strict):
    altered_content_answer: Union[Literal["yes", "no"], Sentinel] = "TBD"
    ai_voice: Disclosure = Field(default_factory=lambda: Disclosure(used="TBD"))
    ai_visuals: Disclosure = Field(default_factory=lambda: Disclosure(used="TBD"))
    own_interest: Disclosure = Field(default_factory=lambda: Disclosure(used="TBD"))


MEDIA = (".mp4", ".mov", ".m4v", ".webm", ".mkv")
IDEAS = "videos/ideas.toml"


class Output(Strict):
    file: Text
    format: Literal["16:9", "9:16"]
    size: Annotated[list[Annotated[int, Field(gt=0)]], Field(min_length=2, max_length=2)]
    fps: Positive
    audio: bool = True
    loudness_lufs: Annotated[float, Field(le=0, allow_inf_nan=False)] | None = None
    loudness_tolerance: Positive = 1.0
    captions: Text | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "Output":
        if not _inside(self.file).lower().endswith(MEDIA):  # a playlist would name other files
            raise ValueError(f"file must be a video file: {', '.join(MEDIA)}")
        if self.captions is not None and not _inside(self.captions).lower().endswith((".srt", ".vtt")):
            raise ValueError("captions must be a .srt or .vtt file")
        a, b = (int(x) for x in self.format.split(":"))
        if abs(self.size[0] * b - self.size[1] * a) > max(a, b):  # one pixel of rounding
            raise ValueError(f"size {self.size[0]}x{self.size[1]} is not {self.format}")
        return self


class VideoPlan(Strict):
    schema_: Literal["steward.video/0.1"] = Field(alias="schema")
    purpose: Union[Text, Sentinel]
    audience: Union[Literal["specialist", "technical", "interdisciplinary", "public"], Sentinel]
    content: Literal["research", "general"] = "research"  # general: a story, a case or a description, without results of your own
    stage: Union[Text, Sentinel] = "TBD"
    stage_source: Literal["confirmed", "proposed"] = "proposed"
    language: Annotated[str, Field(pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$")] = "en"
    duration_s: Union[Positive, Sentinel]
    duration_tolerance_s: Seconds = 1.0
    scenes: list[Scene] = Field(default_factory=list)
    claims: list[VideoClaim] = Field(default_factory=list)
    resources: list[Resource] = Field(default_factory=list)
    disclosures: Disclosures = Field(default_factory=Disclosures)
    outputs: list[Output] = Field(default_factory=list)


HEAD_FIELDS = ("purpose", "audience", "stage", "duration_s")
_EPS = 1e-6


def missing(plan: VideoPlan) -> list[str]:
    from .models import SENTINELS

    return [f for f in HEAD_FIELDS if getattr(plan, f) in SENTINELS and not (f == "stage" and plan.content == "general")] + ([] if plan.scenes else ["scenes"])


def _repeated(values: list[Any]) -> list[Any]:
    seen: set[Any] = set()
    return [v for v in values if v in seen or seen.add(v)]


def structure(plan: VideoPlan) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(wrong, unfinished): what contradicts itself in the plan, and what it still leaves out."""
    from .talk import ceiling
    from .models import SENTINELS

    bad: list[dict[str, Any]] = []
    todo: list[dict[str, Any]] = []

    def add(to: list[dict[str, Any]], code: str, value: Any, message: str) -> None:
        to.append({"code": code, "value": value, "message": message})

    if plan.stage not in SENTINELS and ceiling(plan.stage) is None:
        add(bad, "R-16.unknown_stage", plan.stage, "not a research stage of the taxonomy")
    if plan.content == "general" and plan.stage not in SENTINELS:
        add(bad, "R-16.general_with_stage", plan.stage, "general content has no research stage; remove the stage, or set content = \"research\"")
    for what, rows in (("scene", plan.scenes), ("claim", plan.claims), ("resource", plan.resources)):
        for v in _repeated([r.id for r in rows]):
            add(bad, "R-16.duplicate", v, f"two entries use this {what} id")
    for v in _repeated([r.url for r in plan.resources if r.url] + [r.identifier for r in plan.resources if r.identifier]):
        add(bad, "R-16.duplicate", v, "two resources name the same address")
    for v in _repeated([PurePosixPath(o.file).as_posix().casefold() for o in plan.outputs]):  # one file on macOS
        add(bad, "R-16.duplicate", v, "two outputs use this file; upper and lower case are the same")
    known = {c.id for c in plan.claims}
    end = 0.0
    for s in plan.scenes:
        if s.end_s <= s.start_s:
            add(bad, "R-16.scene_times", s.id, f"ends at {s.end_s:g} s, not after its start at {s.start_s:g} s")
        if s.start_s < end - _EPS:
            add(bad, "R-16.scene_overlap", s.id, f"starts at {s.start_s:g} s, before the scenes above it end at {end:g} s")
        end = max(end, s.end_s)
        for c in s.claims:
            if c not in known:
                add(bad, "R-16.unknown_claim", s.id, f"names claim {c}, which the plan does not list")
        if s.kind == "quiz":
            q, a, p = s.question_end_s, s.answer_at_s, s.min_pause_s
            if q is None or a is None or p is None:
                add(todo, "R-16.quiz_times", s.id, "a quiz scene needs question_end_s, answer_at_s and min_pause_s")
            elif not s.start_s - _EPS <= q <= s.end_s + _EPS or not s.start_s - _EPS <= a <= s.end_s + _EPS:
                add(bad, "R-16.scene_times", s.id, "the question or the answer falls outside the scene")
            elif a - q < p - _EPS:
                add(bad, "R-16.quiz_pause", s.id, f"{a - q:g} s to think, less than the {p:g} s the plan asks for")
    if plan.duration_s not in SENTINELS and end > plan.duration_s + _EPS:
        add(bad, "R-16.past_end", f"{end:g}", f"the last scene ends after the planned {plan.duration_s:g} s")
    words = [(s.id, t) for s in plan.scenes for _, t in scene_texts(s)] + [(c.id, c.text) for c in plan.claims] + [(r.id, r.title) for r in plan.resources]
    for v in dict.fromkeys(i for i, t in words if re.search(r"\bTBD\b", t)):
        add(todo, "R-16.unfinished_text", v, "its text still holds TBD")
    if not plan.scenes:
        add(todo, "R-16.no_scenes", "scenes", "the plan has no scene yet")
    return bad, todo


def _given(text: str | None) -> bool:
    from .models import SENTINELS

    return bool(text and text.strip()) and text.strip() not in SENTINELS


def coverage(plan: VideoPlan) -> list[dict[str, Any]]:
    """Scenes that neither name their claims nor say why there are none, or do both."""
    out = []
    for s in plan.scenes:
        reason = _given(s.no_claims_reason)
        if s.claims and reason:
            out.append({"code": "R-17.scene_both", "value": s.id, "message": "names claims and also gives a reason for none"})
        elif not s.claims and not reason:
            out.append({"code": "R-17.scene_unlinked", "value": s.id, "message": "needs its claims, or a no_claims_reason"})
    return out


def unlabelled(plan: VideoPlan) -> list[dict[str, Any]]:
    return [{"code": "R-19.label_missing", "value": s.id, "message": f"{s.representation} needs an on-screen label"}
            for s in plan.scenes if s.representation in NEEDS_LABEL and not _given(s.label)]


def _each(ctx: Any, rule: str, fn: Any) -> list[Any]:
    from .rules import result
    from .status import Status

    if not ctx.config.video:
        return [result(rule, ".", Status.NOT_APPLICABLE, "no video configured")]
    out = []
    for name, vv in sorted(ctx.config.video.items()):
        rel = vv.rel(vv.plan)
        plan, _ = load_plan(ctx, name, vv)
        if plan is None:
            out.append(result(rule, rel, Status.UNKNOWN, f"video '{name}': plan missing or invalid (see R-16)"))
        elif not plan.scenes:
            out.append(result(rule, rel, Status.INCOMPLETE, f"video '{name}': the plan has no scene yet", [], ctx.evidence(rel)))
        else:
            out.append(fn(name, vv, plan, rel))
    return out


def _hidden(root: Any, rel: str) -> bool:
    """Whether a part of the path is hidden, as written or where a link leads."""
    parts = [*PurePosixPath(rel).parts]
    with contextlib.suppress(OSError, ValueError, RuntimeError):
        parts += (root / rel).resolve().relative_to(root.resolve()).parts
    return any(p.startswith(".") for p in parts)


def registry(ctx: Any, name: str, vv: Any) -> tuple[Any, Any, list[dict[str, Any]]]:
    """(values file, computed values, errors): the linked paper's registry, or the video's own."""
    import tomllib

    from .fsutil import escapes_root, inside
    from .rules import _load_values

    if vv.paper:
        return _load_values(ctx, vv.paper, ctx.config.paper[vv.paper])
    try:  # a video's own registry names files of this project only: what it reads is shown on a picture
        rows = tomllib.loads((ctx.root / vv.rel(vv.values)).read_text(encoding="utf-8")).get("values", {})
        out = [str(r["source"]) for r in rows.values() if isinstance(r, dict) and "source" in r and (
            escapes_root(str(r["source"])) or not inside(ctx.root, str(r["source"])) or _hidden(ctx.root, str(r["source"])))]
        if (ctx.root / vv.rel(vv.values)).is_symlink():
            out.insert(0, vv.rel(vv.values))
    except (OSError, ValueError, AttributeError, RecursionError):  # _load_values then says what is wrong
        out = []
    if out:
        return None, None, [{"code": "R-18.source_outside", "value": out[0], "message": "a value's source must be a file of this project, and not a hidden one"}]
    return _load_values(ctx, f"video:{name}", vv)


def bib_entries(ctx: Any, vv: Any) -> tuple[dict[str, Any], list[str]]:
    """({citation key: entry} of the linked paper or of the video's folder, files that cannot be read)."""
    from . import bib
    from .rules import matching_files

    pp = ctx.config.paper[vv.paper] if vv.paper else None
    entries: dict[str, Any] = {}
    broken = []
    for rel in matching_files(ctx.root, [pp.rel(g) for g in pp.resolved_sources()] if pp else [vv.rel("**/*.bib")]):
        if rel.endswith(".bib"):
            try:
                entries.update({e.key: e for e in bib.parse(ctx.read(rel).decode("utf-8", errors="replace"))})
            except bib.BibError:
                broken.append(rel)
    return entries, broken


def _bibliography(ctx: Any, vv: Any) -> tuple[dict[str, list[str]], list[str]]:
    """({citation key: its doi:/pmid:/arxiv: identifiers}, files that cannot be read)."""
    from . import bib

    entries, broken = bib_entries(ctx, vv)
    return {k: [f"{i}:{v}" for i, v in bib.identifiers(e).items() if i in ("doi", "pmid", "arxiv")] for k, e in entries.items()}, broken


class _Sources:
    """What a claim's sources may point at, read once per video and only when a claim names that kind."""

    def __init__(self, ctx: Any, name: str, vv: Any, plan: VideoPlan) -> None:
        from .rules import r02
        from .status import Status
        from .validation import _claim_map, load

        kinds = {s.split(":", 1)[0] for c in plan.claims for s in c.sources}
        self.unread: dict[str, str] = {}  # kind: the file that cannot be read, so "missing" cannot be said
        self.comp: Any = None
        known: dict[str, set[str]] = {"value": set(), "claim": set(), "cite": set(), "contract": set()}
        self.vf: Any = None
        self.root = ctx.root
        self.rows: dict[str, Any] = {}
        if kinds & {"value", "claim"}:
            self.vf, self.comp, errors = registry(ctx, name, vv)
            known["value"] = set(self.vf.values) if self.vf else set()
            if errors:
                self.unread["value"] = "the values registry"
        self.bib: dict[str, list[str]] = {}
        if "cite" in kinds:
            self.bib, broken = _bibliography(ctx, vv)
            known["cite"] = set(self.bib)
            if broken:
                self.unread["cite"] = ", ".join(broken)
        if "contract" in kinds:
            if not ctx.contracts:
                r02(ctx)  # `check video` does not run the contract rules
            known["contract"] = {c.id for c in ctx.contracts.values()}
            if Status.FAIL in ctx.contract_r02.values():
                self.unread["contract"] = "a benchmark contract"
        self.value_of: dict[str, str | None] = {}
        if kinds & {"value", "claim"}:
            rows, path = _claim_map(ctx)
            self.rows = {c.id: c for c in rows or []}
            self.value_of = {c.id: c.value_key for c in rows or []}
            known["claim"] = set(self.value_of)
            if rows is None and path and (ctx.root / path).is_file():
                self.unread["claim"] = "the claim map"
        self.known = known
        book = load(ctx.root, ctx.config, ctx.read) if kinds & {"value", "claim"} else None
        self.against: dict[tuple[str, str], list[str]] = {}
        for r in book.contradictions() if book else []:
            where = r.rec.claim.identity()
            if where[0] in ("claim_map", "value"):
                self.against.setdefault((where[0], where[1]), []).append(r.rec.id)
        self.unreadable = [x["path"] for x in book.invalid] if book else []
        if "claim" in self.unread and any(k == "claim_map" for k, _ in self.against):
            self.unreadable.append("the claim map")  # a contradicted entry may rest on any value

    def uncomputed(self, ctx: Any, source: str) -> tuple[bool, str] | None:
        """(whether its result is missing, why) for a source whose value cannot be computed. None when it can."""
        from .rules import _load_values

        kind, ref = source.split(":", 1)
        if kind == "value":
            return self._unusable(self.vf, self.comp, ref)
        if kind != "claim":
            return None
        row = self.rows[ref]
        if row.source is not None:
            from . import values as vals

            vf = vals.ValuesFile.model_validate({"schema": "steward.values/0.1", "values": {"x": {"source": row.source, "pointer": row.pointer}}})
            return self._unusable(vf, vals.compute(ctx.root, vf, read=ctx.snapshot), "x")
        broken = False  # as R-40: the first paper whose registry has the key; then the video's own
        for name, pp in sorted(ctx.config.paper.items()):
            vf, comp, errors = _load_values(ctx, name, pp)
            broken = broken or bool(errors)
            if vf and row.value_key in vf.values:
                return self._unusable(vf, comp, row.value_key)
        if self.vf and row.value_key in self.vf.values:
            return self._unusable(self.vf, self.comp, row.value_key)
        broken = broken or "value" in self.unread
        return not broken, f"value {row.value_key} is in no values registry" + (" that can be read" if broken else "")

    def _unusable(self, vf: Any, comp: Any, key: str) -> tuple[bool, str] | None:
        if comp is not None and key in comp.text:
            raw = comp.raw.get(key)
            return (False, f"the result is {raw}, not a number") if isinstance(raw, float) and not math.isfinite(raw) else None
        path = getattr(vf.values[key], "source", None)
        gone = bool(path) and not (self.root / path).is_file()
        why = comp.errors.get(key, ("", ""))[1] if comp is not None else ""
        return gone, "its result file does not exist" if gone else why or "its value cannot be computed"

    def contradictions(self, source: str) -> list[str]:
        kind, ref = source.split(":", 1)
        if kind == "value":  # also through the claim-map entries that rest on this value, as R-90 reads them
            return self.against.get(("value", ref), []) + [
                rec for cid, key in self.value_of.items() if key == ref for rec in self.against.get(("claim_map", cid), [])]
        if kind == "claim":
            return self.against.get(("claim_map", ref), []) + self.against.get(("value", self.value_of.get(ref) or ""), [])
        return []


def r17(ctx: Any) -> list[Any]:
    """R-17 video.claims."""
    from . import bib
    from .models import SENTINELS
    from .rules import _reason, evidence_needed, evidence_supports, result
    from .status import Status, combine
    from .talk import ceiling, rank

    well_formed = {"doi": bib.DOI, "pmid": bib.PMID, "arxiv": bib.ARXIV}

    def one(name: str, vv: Any, plan: VideoPlan, rel: str) -> Any:
        causes: list[Any] = []
        details: list[dict[str, Any]] = []

        def add(status: Any, code: str, value: str, message: str) -> None:
            causes.append(status)
            details.append({"code": code, "value": value, "message": message})

        ceil = ceiling(plan.stage) if plan.stage not in SENTINELS else None
        general = plan.content == "general"
        if not general and (plan.stage_source != "confirmed" or ceil is None):
            add(Status.UNKNOWN, "R-17.stage_not_confirmed", plan.stage, "a person confirms the research stage")
        for d in coverage(plan):
            causes.append(Status.INCOMPLETE)
            details.append(d)
        if general and (own := [s.id for s in plan.scenes if any("{v:" in t for _, t in scene_texts(s))]):
            add(Status.INCOMPLETE, "R-17.general_with_results", own[0], "shows a result of this project ({v:…}); set content = \"research\" and the research stage")
        src = _Sources(ctx, name, vv, plan)
        for c in plan.claims:
            good = []
            for s in c.sources:
                kind, ref = s.split(":", 1)
                if general and kind in ("value", "claim", "contract"):
                    add(Status.INCOMPLETE, "R-17.general_with_results", c.id, f"{s} is a result of this project; set content = \"research\" and the research stage")
                if kind == "https":
                    good.append(s)
                    continue
                if kind in well_formed:
                    if not well_formed[kind].match(ref):
                        add(Status.FAIL, "R-17.source_malformed", c.id, f"{s} is not a valid {kind} identifier")
                        continue
                elif ref not in src.known[kind]:
                    if kind in src.unread:
                        add(Status.UNKNOWN, "R-17.source_unreadable", c.id, f"{s}: {src.unread[kind]} cannot be read")
                    else:
                        add(Status.FAIL, "R-17.source_missing", c.id, f"{s} does not exist")
                    continue
                lost = src.uncomputed(ctx, s)
                if lost:
                    if lost[0]:
                        add(Status.FAIL, "R-17.source_missing", c.id, f"{s}: {lost[1]}")
                    else:
                        add(Status.UNKNOWN, "R-17.source_unreadable", c.id, f"{s}: {lost[1]}")
                    continue
                good.append(s)
                for rec in src.contradictions(s):
                    add(Status.FAIL, "R-17.contradicted", c.id, f"validation {rec} contradicts {s}")
            if src.unreadable and any(s.startswith(("value:", "claim:")) for s in good):
                add(Status.UNKNOWN, "R-17.validation_unreadable", c.id,
                    f"{', '.join(src.unreadable)} cannot be read, so a contradiction cannot be ruled out")
            if general and c.origin == "own" and c.status not in ("proposed", "unknown"):
                add(Status.INCOMPLETE, "R-17.general_with_results", c.id,
                    f"an own claim that is {c.status} is a research result; set content = \"research\", or cite its source with origin = \"cited\"")
            if c.status == "unknown":
                add(Status.UNKNOWN, "R-17.unknown_status", c.id, "the claim's status is unknown")
            if c.origin == "cited":
                if not c.sources or (good and not any(s.startswith(("cite:", "doi:", "pmid:", "arxiv:", *(["https:"] if general else []))) for s in good)):
                    add(Status.INCOMPLETE, "R-17.cited_without_citation", c.id,
                        "a cited claim needs a cite:, doi:, pmid: or arxiv: source" + (", or a web address" if general else ""))
                continue
            above = ceil is not None and rank(c.status) > rank(ceil)
            if above and not c.sources:
                add(Status.FAIL, "R-17.overstatement", c.id, f"{c.status} exceeds the {plan.stage} ceiling ({ceil}) with no evidence")
            elif not c.sources and not _given(c.no_source_reason):
                add(Status.INCOMPLETE, "R-17.no_source", c.id, "needs a source, or a no_source_reason")
            elif above and good:
                evidence = good + [i for s in good if s.startswith("cite:") for i in src.bib[s[5:]]]
                if not evidence_supports(ctx, src.comp, c.status, evidence):
                    add(Status.INCOMPLETE, "R-17.evidence_insufficient", c.id, evidence_needed(c.status))
        status = combine(causes)
        return result("R-17", rel, status, _reason(
            status, f"video '{name}': a claim is not supported as stated", f"video '{name}': scenes or claims are not linked to evidence yet",
            f"video '{name}': the stage, a claim's status or a source is not known",
            f"video '{name}': {len(plan.claims)} claim(s) with a source and an allowed status, or a reason"), details, ctx.evidence(rel))
    return _each(ctx, "R-17", one)


INVENTED_IN = ("illustrative", "invented-data", "prediction", "hypothetical", "fiction")


def scene_texts(s: Scene) -> list[tuple[str, str]]:
    return [("narration", s.narration), *(("on_screen", t) for t in s.on_screen), ("label", s.label)]


def _adds_digits(fmt: str) -> bool:
    """Whether a format changes the number itself: "0.9{}", "{}00", "-{}", "{}e3", "{:0<5}", "{:x}" or two places for the value. A
    unit may hold a number that stands apart, as in "{} per 100" or "{}/19 donors"."""
    import string

    rows = list(string.Formatter().parse(fmt))
    places = [(field, spec or "", conv) for _, field, spec, conv in rows if field is not None]
    if len(places) > 1 or places[0][0] not in ("", "0") or places[0][2]:
        return True
    before, after, spec = rows[0][0], "".join(lit for lit, field, _, _ in rows if field is None), places[0][1]
    return bool(re.search(r"(?:\d[.,]?|\d[eE][-+]?|(?:^|[\s(])[-\u2212\u2013]\s*|\d\s?[/\u00d7x*^]\s?|\b(?:minus|negative)\s+|(?:^|[^\w\s]\s*)\d{1,3}\s)$", before)
                or re.match(r"[.,'\u2019]?\d|[eE][-+]?\d|\s?[\u00d7x*^]\s?\d|\s\d{3}(?!\d)|\s?[\u00bc-\u00be\u2150-\u215e\u00b2\u00b3\u00b9\u2070-\u2079]", after)
                or re.match(r"(?!0)\d[<>=^]|0[<^]|.?[<^][-+ ]?z?#?0\d", spec) or spec[-1:] in ("b", "c", "o", "x", "X"))


def _shows(fmt: str) -> bool:
    """Whether a format has a place for the value: `{{x}}` has none."""
    import string

    try:
        return any(field is not None for _, field, _, _ in string.Formatter().parse(fmt))
    except ValueError:
        return False


@contextlib.contextmanager
def writing(root: Any) -> Any:
    """One writer at a time for the video records that are read, extended and written back."""
    import fcntl
    import os

    from .fsutil import open_at, open_dir_beneath

    d = open_dir_beneath(root, (".steward",), create=True)
    try:
        fd = open_at("video.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), 0o644, d)
    finally:
        os.close(d)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def printable(text: str) -> str:
    """For the terminal: no control or direction characters."""
    return "".join(c if c.isprintable() else "\N{REPLACEMENT CHARACTER}" for c in text)


def numbers(plan: VideoPlan, vf: Any, comp: Any) -> tuple[list[dict[str, Any]], list[tuple[str, dict[str, Any]]]]:
    """(every marked number with its shown and spoken form, findings as (severity, detail)). Severities: fail, open (an
    unmarked number: FAIL in a final video), unknown, listed."""
    from . import video_text as vt

    rows: list[dict[str, Any]] = []
    found: list[tuple[str, dict[str, Any]]] = []
    for s in plan.scenes:
        for where, text in scene_texts(s):
            def add(severity: str, code: str, message: str) -> None:
                found.append((severity, {"code": code, "value": s.id, "message": f"{where}: {message}"}))

            marks, rest, broken = vt.markers(text)
            for b in vt.changed_by_text(text):
                add("fail", "R-18.changed_by_text", f"{b!r}: what stands beside the marker changes the number; put a sign or percent in the value's format, and a space between two numbers")
            for b in broken:
                add("fail", "R-18.marker_malformed", f"{b.strip()!r} is not a marker such as {{v:KEY|spoken}}")
            for b in vt.dashes(text):
                add("listed", "R-18.dash_to_read", f"{b!r}: a dash before the number; a person checks that it is not a minus")
            for m in marks:
                shown, raw, fmt = m.ref, None, "{}"
                if m.kind == "value":
                    if vf is None or m.ref not in vf.values:
                        add("fail", "R-18.unknown_key", f"{m.ref} is not in the values registry")
                        continue
                    if comp is None or m.ref not in comp.text:
                        add("unknown", "R-18.value_unavailable", f"{m.ref}: {comp.errors.get(m.ref, ('', 'not computed'))[1] if comp else ''}")
                        continue
                    shown, raw, fmt = comp.text[m.ref], comp.raw[m.ref], vf.values[m.ref].format
                    if not _shows(fmt):
                        add("fail", "R-18.format_fixed", f"{m.ref}: its format {fmt!r} does not show the value")
                        continue
                    if _adds_digits(fmt):
                        add("fail", "R-18.changed_by_text", f"{m.ref}: its format {fmt!r} changes the number of the source")
                        continue
                    if isinstance(raw, float) and not math.isfinite(raw):
                        add("unknown", "R-18.value_unavailable", f"{m.ref}: the result is {raw}, not a number")
                        continue
                else:
                    n = vt.written_number(m.ref)
                    if n is None and (m.kind == "invented" or not any(c.isdigit() for c in m.ref)):
                        add("fail", "R-18.marker_malformed", f"{m.ref!r} is not a number in digits")
                        continue
                    if n is not None:
                        raw, fmt = n.value, "{}%" if n.percent else "{}"
                    if m.kind == "invented" and s.representation not in INVENTED_IN:
                        add("fail", "R-18.invented_not_labelled", f"{m.ref} is invented, but the scene is shown as {s.representation}")
                    if m.kind == "count":
                        add("listed", "R-18.plain_count", f"{m.ref}: a plain count, for a person to read")
                rows.append({"scene": s.id, "field": where, "kind": m.kind, "ref": m.ref, "shown": shown, "spoken": m.spoken})
                if m.spoken is None:
                    continue
                said = vt.spoken_number(m.spoken) if vt.english(plan.language) else vt.written_number(m.spoken)
                same = vt.agrees(raw, fmt, said) if said is not None and raw is not None else None
                if same and vt.shown_agrees(shown, said) is False:
                    same = False
                if same is None:
                    add("unknown", "R-18.spoken_not_read", f"{m.spoken!r} cannot be compared with {shown}")
                elif not same:
                    add("fail", "R-18.spoken_differs", f"{m.spoken!r} is not {shown}")
            flagged, listed = vt.unmarked(rest, plan.language)
            if flagged:
                add("open", "R-18.unmarked", ", ".join(flagged))
            if listed:
                add("listed", "R-18.listed", ", ".join(listed))
    if not vt.english(plan.language):
        found.append(("listed", {"code": "R-18.words_not_read", "value": plan.language,
                                 "message": "number words are read in English only; a person checks them"}))
    return rows, found


def r18(ctx: Any) -> list[Any]:
    """R-18 video.values."""
    from .rules import _reason, result
    from .status import Status, combine

    def one(name: str, vv: Any, plan: VideoPlan, rel: str) -> Any:
        final = ctx.final or vv.mode == "final"
        uses = any("{v:" in t for s in plan.scenes for _, t in scene_texts(s))
        vf, comp, errors = registry(ctx, name, vv) if uses else (None, None, [])
        if errors and errors[0].get("code") == "R-18.source_outside":
            return result("R-18", rel, Status.FAIL, f"video '{name}': a value is read from outside the project", errors, ctx.evidence(rel))
        if errors:
            return result("R-18", rel, Status.UNKNOWN, f"video '{name}': the values registry cannot be read",
                          [{"code": "R-18.registry_invalid", "value": name, "message": "see its schema errors", "errors": len(errors)}],
                          ctx.evidence(rel))
        rows, found = numbers(plan, vf, comp)
        as_status = {"fail": Status.FAIL, "open": Status.FAIL if final else Status.INCOMPLETE, "unknown": Status.UNKNOWN}
        status = combine([as_status[k] for k, _ in found if k in as_status])
        return result("R-18", rel, status, _reason(
            status, f"video '{name}': a number is wrong, invented without saying so, or has no source",
            f"video '{name}': some numbers have no marker yet", f"video '{name}': a number cannot be computed or compared",
            f"video '{name}': {len(rows)} marked number(s) agree with their source"), [d for _, d in found], ctx.evidence(rel))
    return _each(ctx, "R-18", one)


def values_document(name: str, plan: VideoPlan, comp: Any, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """`values.json`: what a later tool reads by key, so that a changed result is never retyped."""
    keys = sorted({r["ref"] for r in rows if r["kind"] == "value"})
    return {"schema": "steward.video_values/0.1", "video": name, "values": {k: comp.text[k] for k in keys}, "numbers": rows}


def r19(ctx: Any) -> list[Any]:
    """R-19 video.labels: missing labels stop a final video; a draft is only unfinished."""
    from .rules import result
    from .status import Status

    def one(name: str, vv: Any, plan: VideoPlan, rel: str) -> Any:
        rows = unlabelled(plan)
        n = sum(s.representation in NEEDS_LABEL for s in plan.scenes)
        if rows:
            status = Status.FAIL if ctx.final or vv.mode == "final" else Status.INCOMPLETE
            return result("R-19", rel, status, f"video '{name}': {len(rows)} of {n} scene(s) that need a label have none", rows, ctx.evidence(rel))
        return result("R-19", rel, Status.PASS, f"video '{name}': {n} scene(s) need a label and declare one", [], ctx.evidence(rel))
    return _each(ctx, "R-19", one)


def r16(ctx: Any) -> list[Any]:
    """R-16 video.plan_valid."""
    from . import models as m
    from .rules import _reason, _sentinel_status, result
    from .status import Status, combine

    if not ctx.config.video:
        return [result("R-16", ".", Status.NOT_APPLICABLE, "no video configured")]
    out = []
    for name, vv in sorted(ctx.config.video.items()):
        rel = vv.rel(vv.plan)
        plan, errors = load_plan(ctx, name, vv)
        if plan is None:
            gone = bool(errors) and errors[0].get("code") == "missing"
            out.append(result("R-16", rel, Status.INCOMPLETE if gone else Status.FAIL,
                              f"video '{name}': plan {'is missing' if gone else 'violates schema steward.video/0.1'}",
                              [] if gone else errors, ctx.evidence(rel)))
            continue
        bad, todo = structure(plan)
        if name in linked_dirs(ctx.root, ctx.config):
            bad.append({"code": "R-16.folder_linked", "value": vv.dir, "message": "the video's folder is a link; name the real folder"})
        head = {f: getattr(plan, f) for f in HEAD_FIELDS if not (f == "stage" and plan.content == "general")}
        causes, details = _sentinel_status([(f, v) for f, v in head.items() if v in m.SENTINELS])
        causes += [Status.FAIL] * len(bad) + [Status.INCOMPLETE] * len(todo)
        status = combine(causes)
        out.append(result("R-16", rel, status, _reason(
            status, f"video '{name}': the plan contradicts itself", f"video '{name}': the plan is not finished",
            f"video '{name}': the plan has unknown fields",
            f"video '{name}': {len(plan.scenes)} scene(s) in order, ending by {plan.scenes[-1].end_s if plan.scenes else 0:g} s"),
            [*bad, *details, *todo], ctx.evidence(rel)))
    return out


def load_plan(ctx: Any, name: str, vv: Any) -> tuple[VideoPlan | None, list[dict[str, Any]]]:
    """The parsed plan of one configured video, once per check."""
    from pydantic import ValidationError

    from . import models as m
    from .fsutil import inside
    from .rules import _load_toml

    key = f"videoplan:{name}"
    if key not in ctx.values_cache:
        rel = vv.rel(vv.plan)
        out: tuple[VideoPlan | None, list[dict[str, Any]]]
        if not (ctx.root / rel).is_file():
            out = (None, [{"code": "missing", "path": rel}])
        elif not inside(ctx.root, rel):
            out = (None, [{"code": "outside", "path": rel, "message": "the plan is a link to a file outside the project"}])
        else:
            data, errors = _load_toml(ctx, rel)
            try:
                out = (None, errors) if data is None else (VideoPlan.model_validate(data), [])
            except ValidationError as e:
                out = (None, m.format_errors(e))
        ctx.values_cache[key] = out
    return ctx.values_cache[key]


# ---------------------------------------------------------------- privacy (section 7)
_RECORD = re.compile(rb"""(?m)(?:^|[{,])\s*["']?schema["']?\s*[=:]\s*["']steward\.video[a-z_]*/""")
_RECORD_BARE = re.compile(rb"(?m)^\s*schema\s*:\s*steward\.video[a-z_]*/")  # YAML without quotes


PROSE = ("md", "rst", "qmd", "rmd", "adoc", "tex", "tsx", "jsx", "py", "ipynb", "html", "htm", "js", "ts", "map")


def private_dirs(cfg: Any) -> list[str]:
    """Every configured video folder, and the list of ideas: private unless `[publish] video_public` names a file."""
    return [*(PurePosixPath(v.dir).as_posix() for v in (getattr(cfg, "video", None) or {}).values()), IDEAS]


def in_dirs(rel: str, dirs: list[str]) -> bool:
    """By folder name, not by pattern, in any letter case and either Unicode form: `a[1]` or `Media` is private too."""
    path = _name(rel)
    return any(path == _name(d) or path.startswith(_name(d) + "/") for d in dirs)


def _name(rel: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", rel).casefold())


def moved_from(rel: str, dirs: list[str], root: Any = None) -> str | None:
    """The repository path of an archive member that lies in a private folder under a shorter or longer path: a build
    turns `src/pkg/videos/demo` into `pkg/videos/demo`. One folder name alone is too common to count, and under a
    shortened path the file must exist in the folder."""
    parts, names = rel.split("/"), _name(rel).split("/")
    for d in dirs:
        want = _name(d).split("/")
        for cut in range(max(1, len(want) - 1)):
            tail = want[cut:]
            if len(want) == 1:
                break
            for i in range(len(names) - len(tail)):
                if names[i:i + len(tail)] == tail:
                    origin = "/".join([d, *parts[i + len(tail):]])
                    if cut == 0 or root is None or (root / origin).exists():
                        return origin
    return None


def linked_dirs(root: Any, cfg: Any) -> list[str]:
    """Names of the videos whose folder is reached through a link: its files have another path, which is not private."""
    out = []
    for name, v in (getattr(cfg, "video", None) or {}).items():
        at = root
        for part in PurePosixPath(v.dir).parts:
            at = at / part
            if at.is_symlink():
                out.append(name)
                break
    return out


ALSO_ELSEWHERE = (".md", ".txt", ".rst", ".srt", ".vtt", ".mp4", ".mov", ".m4v", ".webm", ".mkv", ".wav", ".mp3", ".m4a", ".toml")


class PrivateFiles:
    """The files of the video folders, to recognise a copy under another path. Sizes are compared first, so a file is
    read only when a member of an archive has the same size, and large files are never held in memory."""

    def __init__(self, root: Any, cfg: Any) -> None:
        self.root, self.dirs = root, private_dirs(cfg)
        self.sizes: dict[int, list[Any]] = {}
        self._sha: dict[Any, str] = {}
        self._outside: dict[int, list[Any]] | None = None
        for d in self.dirs:
            for p in sorted((root / d).rglob("*")) if (root / d).is_dir() else []:
                if p.is_file() and not p.is_symlink() and p.stat().st_size >= 16 and not is_public(cfg, p.relative_to(root).as_posix()):
                    self.sizes.setdefault(p.stat().st_size, []).append(p)

    def _hash(self, p: Any) -> str:
        from .fsutil import sha256_file

        if p not in self._sha:
            self._sha[p] = sha256_file(p)
        return self._sha[p]

    def _shared(self, p: Any) -> bool:
        """A logo, a font, a licence text or data that the project also keeps outside its video folders. A script, a
        caption file or a recording stays private wherever a copy lies."""
        if p.suffix.lower() in ALSO_ELSEWHERE and not re.search(r"licen[cs]e|copying|notice", p.name, re.I):
            return False
        if self._outside is None:
            from .fsutil import git_run

            self._outside = {}
            listed = git_run(self.root, "ls-files", "-z", text=True, timeout=30)
            for rel in listed.stdout.split("\0") if listed.returncode == 0 else []:
                q = self.root / rel
                if rel and not in_dirs(rel, self.dirs) and q.is_file() and not q.is_symlink() and q.stat().st_size in self.sizes:
                    self._outside.setdefault(q.stat().st_size, []).append(q)
        return any(self._hash(q) == self._hash(p) for q in self._outside.get(p.stat().st_size, []))

    def copy_of(self, size: int, digest: Any) -> str | None:
        """The private file that a member with this size and digest() is a copy of."""
        for p in self.sizes.get(size, []):
            if self._hash(p) == digest() and not self._shared(p):
                return p.relative_to(self.root).as_posix()
        return None


def is_public(cfg: Any, rel: str) -> bool:
    from .fsutil import glob_match

    pub = getattr(cfg, "publish", None)
    globs = pub.video_public if pub else []
    if rel.rsplit("/", 1)[-1] in ("review.toml", "claim-sources.md"):  # a wide pattern never opens these
        return rel in globs
    return any(glob_match(rel, g) for g in globs)


def is_record(rel: str, data: bytes | None) -> bool:
    """A file that declares one of the video kit's schemas, wherever it lies and whatever its name. Documentation and
    code may quote one."""
    import json
    import tomllib

    kind = rel.lower().rsplit(".", 1)[-1]
    if data is None or b"steward.video" not in data or kind in PROSE:
        return False
    if kind in ("txt", "log"):  # prose may quote a plan; a plan starts with its schema
        first = next((x for x in data.splitlines() if x.strip() and not x.lstrip().startswith(b"#")), b"")
        return (_RECORD.match(first.strip()) or _RECORD_BARE.match(first)) is not None
    if kind not in ("toml", "json"):
        return (_RECORD.search(data) or _RECORD_BARE.search(data)) is not None
    try:
        text = data.decode("utf-8-sig")
        doc = json.loads(text) if kind == "json" else tomllib.loads(text)
        return isinstance(doc, dict) and str(doc.get("schema", "")).startswith("steward.video")
    except (ValueError, RecursionError):  # a broken file is still somebody's plan
        return _RECORD.search(data) is not None


def is_private(cfg: Any, rel: str, data: bytes | None = None, root: Any = None) -> bool:
    """For the release audit. A stray record counts once the project has a video or publishes; a project with neither
    keeps the audit it had."""
    if is_public(cfg, rel):
        return False
    known = bool(getattr(cfg, "video", None)) or getattr(cfg, "publish", None) is not None or (root is not None and (root / IDEAS).exists())
    dirs = private_dirs(cfg)
    origin = moved_from(rel, dirs, root)
    return in_dirs(rel, dirs) or (origin is not None and not is_public(cfg, origin)) or (known and is_record(rel, data))
