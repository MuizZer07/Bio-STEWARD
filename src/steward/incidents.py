"""Incidents that happened elsewhere (1.8.0, part A): which reports and lessons still wait, and whether this project's
records name the thing an incident is about. Offline; it reads files and opens no connection."""

from __future__ import annotations

import posixpath
import re
import unicodedata
from pathlib import Path
from typing import Any

ACCESSION = re.compile(r"^[A-Z]{1,8}(-[A-Z]{2,6})?[-_]?\d{3,}(\.\d+)?$", re.I)
DOI = re.compile(r"^(?:doi:|https?://(?:dx\.)?doi\.org/)?(10\.\d{4,9}/\S+)$", re.I)
PMID = re.compile(r"^(?:pmid:)(\d+)$", re.I)


# ---------------------------------------------------------------- what still waits (`steward next`)
def waiting(root: Path, cfg: Any) -> list[tuple[str, str, str, str]]:
    """(id, title, source, command): each report in `[research] incidents` without a record, each record with a lesson
    that has no decision yet."""
    import shlex

    from .fsutil import iter_repo_files
    from .records import load_research

    if cfg.research is None:
        return []
    recs = {i: (rel, r) for i, (rel, r) in load_research(root, cfg)[0].items() if r.incident is not None}
    out = []
    if cfg.research.incidents:
        folder = posixpath.normpath(cfg.research.incidents) + "/"
        held = {posixpath.normpath(r.incident.report) for _, r in recs.values() if r.incident.report}
        for rel in iter_repo_files(root):
            if rel.startswith(folder) and rel not in held and not any(p.startswith(".") for p in rel[len(folder):].split("/")):
                out.append((f"report:{rel}", f"incident report without a record: {rel}", rel,
                            f"steward research new incident ID --title TITLE --report {shlex.quote(rel)}"))
    for i, (rel, r) in sorted(recs.items()):
        n = sum(x.choice is None for x in r.incident.lessons)
        if n:
            out.append((i, f"incident {i}: {n} lesson{'s' if n > 1 else ''} without your decision", rel, "steward research list"))
    return out


# ---------------------------------------------------------------- do we use it? (`steward research affected`)
def _files(root: Path) -> list[str]:
    """The project's own files: without what git ignores (an environment, a cache)."""
    from .fsutil import git_run, iter_repo_files

    try:
        got = git_run(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        if got.returncode == 0:
            names = got.stdout if isinstance(got.stdout, str) else got.stdout.decode("utf-8", "surrogateescape")
            listed = {unicodedata.normalize("NFC", n) for n in names.split("\0")}  # macOS may store an accent apart
            return [f for f in iter_repo_files(root) if unicodedata.normalize("NFC", f) in listed]
    except (OSError, ValueError):
        pass
    return list(iter_repo_files(root))


def _places(root: Path, cfg: Any) -> dict[str, list[str]]:
    from .pins import settings
    from .release_news import NAMED, READ

    files = _files(root)

    def under(folder: str | None) -> list[str]:
        return [f for f in files if folder and f.startswith(posixpath.normpath(folder) + "/")]
    return {
        "dependency files": [f for f in files if READ.search(f) or NAMED.search(f)],
        "study records": under(cfg.studies.dir if cfg.studies else None),
        "research records": under(cfg.research.dir if cfg.research else None),
        "citations": [f for f in files if f.endswith(".bib") or re.fullmatch(r".*citations?[^/]*\.toml", f)],
        "pins": [f for f in files if f in ("steward.toml", settings(cfg).ledger)],
        "reference snapshots": under(cfg.references.dir if cfg.references else None),
    }


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _version_note(version: str | None, spec: str) -> str:
    if version is None:
        return ""
    if re.search(rf"(?<![\w.]){re.escape(version)}(?![\w.])", spec):
        return " (this version)" if not re.search(r"[<>~^*!]", spec) else " (a range that names this version)"
    return " (a range; the installed version is not in this file)" if re.search(r"[<>~^*]", spec) or not re.search(r"\d", spec) \
        else " (another version)"


def _pattern(name: str) -> re.Pattern[str]:
    """How a name is written in a text: a DOI and a PubMed ID in their usual forms, an accession also inside a file name, a
    package with `-`, `_` and `.` as the same sign."""
    if doi := DOI.match(name):
        return re.compile(rf"(?<![\w/]){re.escape(doi[1])}(?!\.?[\w/-])", re.I)
    if pmid := PMID.match(name):
        return re.compile(rf"(?:pmid\W{{0,6}}|pubmed/|pubmed\.ncbi\.nlm\.nih\.gov/){pmid[1]}(?!\d)", re.I)
    if ACCESSION.match(name):
        return re.compile(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", re.I)
    parts = [re.escape(p) for p in re.split(r"[-_.]+", name.partition("==")[0].strip()) if p]
    return re.compile(rf"(?<![\w.-]){'[-_.]+'.join(parts)}(?![\w-])", re.I) if parts else re.compile(r"(?!)")


def _declared(rel: str, data: bytes, name: str) -> list[str]:
    from . import release_news as rn

    bare, _, version = name.partition("==")
    try:
        rows = rn.dependencies(rel, data) or []
    except (ValueError, AttributeError, TypeError, KeyError, RecursionError):
        return []  # its text is searched instead
    return [f"{rel}: {rn.clean(d.spec)}{_version_note(version.strip() or None, d.spec)}" for d in dict.fromkeys(rows) if _norm(d.name) == _norm(bare.strip())]


def affected(root: Path, cfg: Any, names: list[str], own: str) -> str:
    """Where this project's records name each of `names`. A miss is a statement about the search, not about the project."""
    from .records import RecordRefused, read_rel
    from .release_news import clean

    places = _places(root, cfg)
    patterns = {name: _pattern(name) for name in names}
    hits: dict[str, list[str]] = {name: [] for name in patterns}
    read, refused = set(), []
    for rel in dict.fromkeys(f for files in places.values() for f in files if f != own):  # one file in memory at a time
        try:
            raw = read_rel(root, rel)
        except (OSError, RecordRefused):
            refused.append(rel)
            continue
        read.add(rel)
        lines = raw.decode("utf-8", "replace").splitlines()
        for name, pattern in patterns.items():
            hits[name] += (_declared(rel, raw, name) if rel in places["dependency files"] else []) or [
                f"{rel}:{n}: {clean(line.strip())}" for n, line in enumerate(lines, 1)
                if pattern.search(line) or pattern.search(line.replace("\\", ""))]
    out = []
    for name, found in hits.items():
        out.append(f"{name}: " + (f"named in {len(found)} place(s)" if found else "not found in the records searched"))
        out += [f"  {h}" for h in found]
    out.append("Searched: " + "; ".join(f"{k} ({sum(f in read for f in v)})" for k, v in places.items()))
    if refused:
        out.append(f"Not read: {', '.join(clean(r) for r in refused)}")
    out.append("Not searched: files that git ignores, installed packages, containers, code, data files and other computers.")
    return "\n".join(out)
