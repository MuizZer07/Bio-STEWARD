"""`steward video package` and R-20 (1.5.0): what goes with a video when it is published. Drafts for a person to edit."""

from __future__ import annotations

import json
import re
from typing import Any

from .video import VideoPlan, _each, _given

URL = {"doi": "https://doi.org/", "arxiv": "https://arxiv.org/abs/", "pmid": "https://pubmed.ncbi.nlm.nih.gov/"}
RECORD = "video-package.json"
SCHEMA = "steward.video_package/0.1"
DISCLOSURES = ("ai_voice", "ai_visuals", "own_interest")


def url_of(identifier: str) -> str:
    kind, _, ref = identifier.partition(":")
    return URL[kind] + ref if kind in URL else ref if kind == "url" else identifier


def address(r: Any) -> str:
    return r.url or url_of(r.identifier)


def _cited(ctx: Any, vv: Any, plan: VideoPlan) -> list[tuple[str, str]]:
    """(title, address) of every publication a claim names. Sources inside the project stay out of the description."""
    from . import bib
    from .video import bib_entries

    entries: dict[str, Any] | None = None
    out: list[tuple[str, str]] = []
    for c in plan.claims:
        for s in c.sources:
            kind, ref = s.split(":", 1)
            row = None
            if kind == "https":
                row = ("", s)
            elif kind in URL:
                row = ("", url_of(s))
            elif kind == "cite":
                entries = bib_entries(ctx, vv)[0] if entries is None else entries
                if ref in entries:
                    ids = bib.identifiers(entries[ref])
                    best = next((f"{k}:{ids[k]}" for k in ("doi", "pmid", "arxiv", "url") if k in ids), None)
                    row = (re.sub(r"[{}]", "", entries[ref].fields.get("title", ref)), url_of(best) if best else "")
            if row and row not in out:
                out.append(row)
    return out


def _line(title: str, link: str) -> str:
    return "- " + ": ".join(x for x in (title, link) if x)


def build(ctx: Any, vv: Any, plan: VideoPlan) -> dict[str, str]:
    """{file name in the video's folder: text}."""
    parts = ["TBD: one or two sentences on what the video shows."]
    cited = _cited(ctx, vv, plan)
    if cited:
        parts.append("\n".join(["Sources:", *(_line(t, u) for t, u in cited)]))
    shown = [r for r in plan.resources if "description" in r.show]
    if shown:
        parts.append("\n".join(["Resources:", *(_line(r.title, address(r)) for r in shown)]))
    told = [d.text.strip() for d in (getattr(plan.disclosures, k) for k in DISCLOSURES) if d.used is True]
    if told:
        parts.append("\n".join(["Disclosures:", *told]))
    screen = [f"{r.title}\n{address(r)}" for r in plan.resources if "end-screen" in r.show]

    def cell(s: str) -> str:
        return " ".join(s.split()).replace("|", "\\|")

    rows = ["# Claims and their sources", "", "For you and your reviewer. It names files inside the project: do not publish it.", "",
            "| Claim | Text | Origin | Status | Scenes | Sources |", "|---|---|---|---|---|---|"]
    for c in plan.claims:
        scenes = ", ".join(s.id for s in plan.scenes if c.id in s.claims) or "none"
        rows.append(f"| {c.id} | {cell(c.text)} | {c.origin} | {c.status} | {scenes} | "
                    f"{cell(', '.join(c.sources) or 'none: ' + (c.no_source_reason or 'no reason given'))} |")
    return {vv.description: "\n\n".join(parts) + "\n", "end-screen.txt": "\n\n".join(screen) + "\n" if screen else "",
            "claim-sources.md": "\n".join(rows) + "\n"}


def write(root: Any, vv: Any, files: dict[str, str]) -> tuple[list[str], list[str]]:
    """(written, kept). A file that somebody edited, or that this command did not write, is never replaced; the others
    are. When the record itself is not this command's, nothing is written."""
    from .fsutil import safe_write, sha256_bytes
    from .records import RecordRefused, read_rel

    def current(name: str) -> bytes | None:
        rel = vv.rel(name)
        return read_rel(root, rel) if (root / rel).exists() or (root / rel).is_symlink() else None

    try:
        raw = current(RECORD)
        old = json.loads(raw) if raw is not None else {"schema": SCHEMA}
        if not isinstance(old, dict) or old.get("schema") != SCHEMA:
            return [], [vv.rel(RECORD)]
        known = old.get("files")
    except (ValueError, OSError, RecordRefused):
        return [], [vv.rel(RECORD)]
    known = known if isinstance(known, dict) else {}
    refused = []
    for name, text in files.items():
        try:
            data = current(name)
        except (OSError, RecordRefused):
            refused.append(name)
            continue
        if data is not None and data != text.encode() and sha256_bytes(data) != known.get(name):
            refused.append(name)
    new = {n: t for n, t in files.items() if n not in refused}
    for name, text in new.items():
        safe_write(root, vv.rel(name), text.encode("utf-8"))
    hashes = {n: known[n] for n in refused if n in known} | {n: sha256_bytes(t.encode()) for n, t in new.items()}
    record = {"schema": SCHEMA, "files": hashes}
    safe_write(root, vv.rel(RECORD), (json.dumps(record, indent=2, sort_keys=True) + "\n").encode())
    return [vv.rel(n) for n in new], [vv.rel(n) for n in refused]


def _plain(text: str) -> str:
    return " ".join(text.split()).casefold()


def _stated(want: str, description: str) -> bool:
    """The disclosure as its own line or sentence: "AI voice" does not count inside "There is no AI voice here"."""
    words = r"\s+".join(re.escape(w) for w in want.split())
    close = "\"'\u201d\u2019)\\]"
    end = "" if want.rstrip()[-1:] in ".!?" else rf"(?=[\s{close}]*(?:$|\n|[.!?;(]))"
    start = rf"(?:^|\n|[.!?:;][{close}]*\s|\s[\u2013\u2014-]\s)[\W\d_]*"
    return re.search(rf"{start}{words}(?!\w){end}", description, re.I) is not None


def r20(ctx: Any) -> list[Any]:
    """R-20 video.disclosure."""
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

        def open_answer(field: str, value: str) -> None:
            add(Status.UNKNOWN if value == "unknown" else Status.INCOMPLETE,
                "R-20.answer_unknown" if value == "unknown" else "R-20.unanswered", field, f"the plan says {value!r}")

        d = plan.disclosures
        if d.altered_content_answer in SENTINELS:
            open_answer("altered_content_answer", d.altered_content_answer)
        used = []
        for field in DISCLOSURES:
            x = getattr(d, field)
            if x.used in SENTINELS:
                open_answer(field, str(x.used))
            elif x.used is True and not _given(x.text):
                open_answer(field, "TBD")
            elif x.used is True:
                used.append((field, x.text))
        if d.ai_visuals.used is True and d.altered_content_answer == "no":
            add(None, "R-20.answer_to_review", "altered_content_answer", "AI visuals are used and the answer is no; check the platform's policy")
        path = vv.rel(vv.description)
        if not (ctx.root / path).is_file():
            add(Status.INCOMPLETE, "R-20.no_description", path, f"run: steward video package {name} --write")
        elif not (whole := ctx.read(path).decode("utf-8", errors="replace")).strip():
            add(Status.INCOMPLETE, "R-20.no_description", path, "the description is empty")
        else:
            text = _plain(whole)
            if re.search(r"\btbd\b", text):
                add(Status.INCOMPLETE, "R-20.description_unfinished", path, "the description still holds TBD")
            for field, want in used:
                if not _stated(want, whole):
                    add(Status.FAIL, "R-20.disclosure_absent", field, "the description does not hold this disclosure's text as a line or sentence of its own")
            for r in plan.resources:
                if "description" in r.show and _plain(address(r)) not in text:
                    add(None, "R-20.resource_absent", r.id, "the description does not hold this resource's address")
        status = combine(causes)
        return result("R-20", rel, status, _reason(
            status, f"video '{name}': a disclosure is not in the description", f"video '{name}': the description or an answer is not finished",
            f"video '{name}': a disclosure's answer is unknown",
            f"video '{name}': {len(used)} disclosure(s) are in the description, and every question is answered"), details, ctx.evidence(rel))
    return _each(ctx, "R-20", one)
