"""Video ideas (1.5.0): a private list, `videos/ideas.toml`. The agent offers an idea; a person decides. An idea names the
finding or study it rests on, and starts no script. The list keeps the ideas that were dropped, so none is offered twice."""

from __future__ import annotations

import json
import posixpath
import re
import tomllib
from datetime import date as _date
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, ValidationError

from .models import Strict, Text
from .video import IDEAS, Id, printable, writing

KINDS = {
    "informative": "one finding, explained",
    "quiz": "a question, time to think, the answer",
    "interactive": "the viewer chooses, predicts or spots something, and answers in a comment",
    "what-if": "a hypothetical; it needs an on-screen label",
    "story": "how it was found, with the dead ends",
    "myth-check": "a common belief against the evidence",
    "comparison": "two methods, results or eras side by side",
}
LABELLED = ("what-if",)
STATUSES = ("proposed", "implemented", "preliminary", "validated", "published", "unknown")
_OUTSIDE = re.compile(r"^(?:(?:doi|pmid|arxiv|claim|run|task):\S+|https://[^\s/]+\S*)$")


class Idea(Strict):
    id: Id
    date: _date
    idea: Text
    kind: Literal["informative", "quiz", "interactive", "what-if", "story", "myth-check", "comparison"]
    length: Literal["short", "long"] = "short"
    sources: list[Text] = Field(min_length=1)
    status: Literal["proposed", "implemented", "preliminary", "validated", "published", "unknown"] = "unknown"
    why: str = ""


class Closed(Strict):
    id: Id
    date: _date
    state: Literal["dropped", "used"]
    note: str = ""


class Ideas(Strict):
    schema_: Literal["steward.video_ideas/0.1"] = Field(alias="schema")
    ideas: list[Idea] = Field(default_factory=list)
    closed: list[Closed] = Field(default_factory=list)


HEADER = '# Video ideas (schema steward.video_ideas/0.1). Private: publishing leaves this file out. New entries go at the end.\nschema = "steward.video_ideas/0.1"\n'


class IdeaError(ValueError):
    pass


def load(root: Path) -> tuple[str, Ideas]:
    path = root / IDEAS
    if path.is_symlink():
        raise IdeaError(f"{IDEAS} is a link; replace it with the file itself")
    if not path.exists():
        return HEADER, Ideas.model_validate({"schema": "steward.video_ideas/0.1"})
    try:
        text = path.read_text(encoding="utf-8")
        return text, Ideas.model_validate(tomllib.loads(text))
    except ValidationError as e:
        from .models import format_errors

        first = format_errors(e)[0]
        raise IdeaError(f"{IDEAS}: {first.get('field', '')}: {first.get('message', 'invalid')}") from e
    except (OSError, ValueError, RecursionError) as e:
        raise IdeaError(f"{IDEAS} cannot be read ({str(e).splitlines()[0]}); correct it first") from e


def rows(doc: Ideas) -> list[dict[str, Any]]:
    """Newest first, each with its latest state."""
    state = {c.id: c for c in doc.closed}
    out = []
    for i in reversed(doc.ideas):
        c = state.get(i.id)
        out.append(i.model_dump(mode="json") | {"state": c.state if c else "open", "note": c.note if c else ""})
    return out


def _entry(table: str, d: dict[str, Any]) -> str:
    def value(v: Any) -> str:
        return v.isoformat() if isinstance(v, _date) else json.dumps(v, ensure_ascii=False).replace("\x7f", "\\u007f")

    return f"\n[[{table}]]\n" + "".join(f"{k} = {value(v)}\n" for k, v in d.items())


def _save(root: Path, text: str) -> None:
    from .fsutil import safe_write

    try:
        Ideas.model_validate(tomllib.loads(text))
    except ValueError as e:
        raise IdeaError(f"{IDEAS}: an entry cannot be added ({str(e).splitlines()[0]}); remove a line such as `ideas = []`") from e
    try:
        safe_write(root, IDEAS, text.encode("utf-8"))
    except OSError as e:
        raise IdeaError(f"{IDEAS} cannot be written: {e.strerror or e}") from e


MAX = 500


def _text(what: str, value: str) -> str:
    out = " ".join(value.split())
    if len(out) > MAX:
        raise IdeaError(f"{what} has {len(out)} characters; use at most {MAX}")
    try:
        out.encode("utf-8")
    except UnicodeEncodeError as e:
        raise IdeaError(f"{what} holds a character that is not text") from e
    return out


def _source(s: str) -> str:
    s = s.strip()
    return s if _OUTSIDE.match(s) else posixpath.normpath(s) if s else s


def add(root: Path, idea: str, kind: str, sources: list[str], status: str, why: str, length: str, another: bool = False) -> str:
    from .fsutil import escapes_root

    idea, why = _text("the idea", idea), _text("--why", why)
    if not idea:
        raise IdeaError("an idea needs its question or sentence")
    clean = list(dict.fromkeys(_source(_text("--from", s)) for s in sources))
    if not clean:
        raise IdeaError("an idea needs --from: the results file, run, claim or study it rests on")
    for s in clean:
        if not _OUTSIDE.match(s) and (escapes_root(s) or not (root / s).is_file()):
            raise IdeaError(f"{s!r}: no such file in the project, and not a doi:, pmid:, arxiv:, claim:, run:, task: or https:// source")
    with _held(root):
        return _add(root, idea, kind, clean, status, why, length, another)


def _held(root: Path) -> Any:
    try:
        return writing(root)
    except OSError as e:
        raise IdeaError(f"the lock cannot be taken: {e}") from e


def _add(root: Path, idea: str, kind: str, clean: list[str], status: str, why: str, length: str, another: bool) -> str:
    text, doc = load(root)
    for r in rows(doc):
        if r["idea"].casefold() == idea.casefold():
            raise IdeaError(f"{r['id']} asks the same ({r['state']})")
        if not another and r["kind"] == kind and set(r["sources"]) == set(clean):
            raise IdeaError(f"{r['id']} already has this kind of video from the same source ({r['state']}): {printable(r['idea'])}. "
                            "For a different question, add --another")
    n = 1 + max((int(i.id[5:]) for i in doc.ideas if re.fullmatch(r"idea-\d{1,9}", i.id)), default=0)
    new = {"id": f"idea-{n}", "date": _date.today(), "idea": idea, "kind": kind, "length": length, "sources": clean,
           "status": status, "why": why}
    _save(root, text.rstrip("\n") + "\n" + _entry("ideas", new))
    return new["id"]


def close(root: Path, idea_id: str, state: str, note: str) -> None:
    note = _text("--note", note)
    with _held(root):
        text, doc = load(root)
        if idea_id not in {i.id for i in doc.ideas}:
            raise IdeaError(f"no idea {idea_id!r}; `steward video ideas` lists them")
        _save(root, text.rstrip("\n") + "\n" + _entry("closed", {"id": idea_id, "date": _date.today(), "state": state, "note": note}))


def render(items: list[dict[str, Any]]) -> str:
    if not items:
        return "no video idea yet; `steward video idea \"QUESTION\" --kind quiz --from SOURCE` adds one"
    lines = []
    for state, title in (("open", "Open"), ("used", "Used"), ("dropped", "Dropped")):
        mine = [r for r in items if r["state"] == state]
        if mine:
            lines.append(title)
        for r in mine:
            lines.append(f"  {r['id']}  {r['idea']}")
            lines.append(f"      {r['kind']}, {r['length']}; rests on {', '.join(r['sources'])} ({r['status']})"
                         + ("; a hypothetical: it needs an on-screen label" if r["kind"] in LABELLED else ""))
            lines += [f"      why: {r['why']}"] if r["why"] else []
            lines += [f"      note: {r['note']}"] if r["note"] else []
    return "\n".join(printable(x) for x in lines)
