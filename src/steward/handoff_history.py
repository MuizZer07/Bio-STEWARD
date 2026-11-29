"""A01: read session handoffs and the changes between them from local Git objects."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from itertools import islice
from pathlib import Path, PurePosixPath
from subprocess import TimeoutExpired
from sys import maxsize

from . import decisions
from .fsutil import escapes_root, git_run, glob_match
from .models import StewardConfig
from .records import RecordRefused, read_rel
from .session import decisions_log, sections

DATED_HEADING = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:\s*[:—–·]\s*|\s+-\s+)(\S.*)$")


class HistoryError(ValueError):
    pass


def _git(root: Path, *args: str, absent: int | None = None) -> bytes | None:
    try:
        result = git_run(root, *args)
    except (OSError, TimeoutExpired) as error:
        raise HistoryError(f"could not run git {args[0]} for handoff history") from error
    if result.returncode == 0:
        return result.stdout
    if result.returncode == absent:
        return None
    raise HistoryError(f"git {args[0]} failed while reading handoff history")


def _blob(root: Path, object_id: str) -> str:
    return (_git(root, "cat-file", "blob", object_id) or b"").decode("utf-8", errors="replace")


def _fields(text: str) -> dict:
    sec = sections(text)

    def lines(name: str) -> list[str]:
        values = []
        for line in sec.get(name, "").splitlines():
            bullet = decisions.BULLET.match(line)
            value = (bullet[2] if bullet else line).strip()
            if value.casefold() not in decisions.EMPTY | {"(none given)", "none recorded", "the links above"}:
                values.append(value)
        return values

    state = []
    tests = []
    for line in lines("State"):
        match = re.fullmatch(r"Tests(?: \(as reported\))?:\s*(.*)", line, re.I)
        if match:
            tests.append(match[1])
        else:
            state.append(line)
    tests.extend(lines("Tests"))
    read_first = []
    for line in lines("Read first"):
        link = re.fullmatch(r"\[[^\]]+\]\((.+)\)", line)
        read_first.append((link[1] if link else line).strip("`"))
    return {
        "state": state,
        "tests": "\n".join(tests) or None,
        "next_steps": lines("Next"),
        "open_decisions": lines("Open decisions"),
        "open_items": lines("Open items"),
        "working_agreements": lines("Working agreements"),
        "read_first": read_first,
        "signature": sec.get("Signature", "").strip() or None,
    }


def _decision_keys(text: str, path: str) -> Counter[tuple[str, str]]:
    return Counter((entry["date"], entry["heading"])
                   for entry in decisions.entries(text, path, dated_heading=DATED_HEADING))


def _since(root: Path, cfg: StewardConfig, previous: str, commit: str) -> dict:
    interval = f"{previous}..{commit}"
    commits = int(_git(root, "rev-list", "--count", interval) or b"0")
    task_specs = [*cfg.tasks.specs, *cfg.tasks.archive] if cfg.tasks else [
        f"{cfg.paths.records.rstrip('/')}/tasks/**/*.md",
    ]
    logs = cfg.integrity.decisions if cfg.integrity else decisions_log(cfg)
    decision_specs = [logs] if isinstance(logs, str) else logs
    task_paths = set()
    decision_counts = {}
    # The raw diff supplies the Git object IDs and modes without running text converters or external diff drivers.
    changes = _git(root, "diff", "--raw", "--no-abbrev", "-z", "--no-renames", "--relative",
                   "--no-ext-diff", "--no-textconv", previous, commit, "--")
    fields = iter((changes or b"").split(b"\0")[:-1])
    for header, raw_path in zip(fields, fields):
        old_mode, mode, old_id, object_id, _ = header.decode("ascii").removeprefix(":").split()
        if not mode.startswith("100"):
            continue
        path = raw_path.decode("utf-8", errors="surrogateescape")
        if (not old_mode.startswith("100") and (not cfg.tasks or path != cfg.tasks.board)
                and any(glob_match(path, pattern) for pattern in task_specs)):
            task_paths.add(path)
        if any(path == pattern or glob_match(path, pattern) for pattern in decision_specs):
            old_text = _blob(root, old_id) if old_mode.startswith("100") else ""
            new_text = _blob(root, object_id)
            before = _decision_keys(old_text, path)
            after = _decision_keys(new_text, path)
            added = sum((after - before).values())
            if added:
                decision_counts[path] = added

    paths = task_paths | decision_counts.keys()
    ordered = sorted(paths)
    if len(paths) > 1:
        names = _git(root, "log", "--full-history", "--date-order", "-m", "--format=", "--name-only",
                     "--no-renames", "--no-ext-diff", "--no-textconv", "--no-show-signature", "--no-notes",
                     "--relative", "-z", interval, "--", *(f":(literal){path}" for path in ordered))
        touched = (names or b"").decode("utf-8", errors="surrogateescape").split("\0")
        ordered = list(dict.fromkeys(path for path in [*touched, *ordered] if path in paths))

    def summary(count: int, selected) -> dict:
        return {"count": count, "paths": [p.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
                                          for p in ordered if p in selected]}

    return {"commits": commits, "tasks": summary(len(task_paths), task_paths),
            "decisions": summary(sum(decision_counts.values()), decision_counts)}


def _revisions(root: Path, path: str) -> Iterator[tuple[str, str, str]]:
    prefix = _git(root, "rev-parse", "--show-prefix", absent=128)
    if prefix is None:
        return
    head = _git(root, "rev-parse", "--verify", "--quiet", "HEAD", absent=1)
    if head is None:
        return
    tree_path = prefix.decode("utf-8", errors="surrogateescape").removesuffix("\n") + path
    pathspec = f":(top,literal){tree_path}"
    log = _git(root, "log", "--full-history", "--date-order", "--no-show-signature", "--no-notes",
               "--format=%H %cs %P", head.decode("ascii").strip(), "--", pathspec)
    for line in (log or b"").decode("ascii").splitlines():
        commit, date, *parents = line.split()
        if len(parents) > 1:
            # A combined diff lists paths changed from every parent. An inherited handoff already has its own entry.
            changed = _git(root, "diff-tree", "-c", "--no-commit-id", "--name-only", "-r", "-z",
                           "--no-renames", "--no-ext-diff", "--no-textconv", commit, "--", pathspec)
            if not changed:
                continue
        tree = _git(root, "ls-tree", "--full-tree", "-z", commit, "--", tree_path)
        # A deletion, a directory in place of the file, or a symlink has no handoff text.
        meta, _, name = (tree or b"").removesuffix(b"\0").partition(b"\t")
        if meta.startswith(b"100") and name == tree_path.encode("utf-8", "surrogateescape"):
            yield commit, date, meta.split()[-1].decode("ascii")


COMMIT = re.compile(r"^[0-9a-fA-F]{4,64}$")


def show_argv(commit: str) -> list[str]:
    """S7 (C04): the argv that prints the handoff as committed at `commit`."""
    return ["steward", "session", "history", "--show", commit]


def _checked(path: str) -> PurePosixPath:
    rel = PurePosixPath(path)
    if escapes_root(path) or rel == PurePosixPath(".") or ".git" in rel.parts:
        raise HistoryError("the configured handoff must be a file path inside the project")
    return rel


def show(root: Path, path: str, commit: str) -> str:
    """S7 (C04): the handoff file's text as committed at `commit`, read from the Git objects (read-only: nothing in
    the working tree or the index is touched). `commit` is a commit ID (4 to 64 hexadecimal digits), never an
    option or a range."""
    rel = _checked(path)
    if not COMMIT.match(commit):
        raise HistoryError("--show takes a commit ID (4 to 64 hexadecimal digits)")
    resolved = _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{commit}^{{commit}}", absent=1)
    if resolved is None:
        raise HistoryError(f"no commit {commit} in this repository")
    full = resolved.decode("ascii").strip()
    prefix = _git(root, "rev-parse", "--show-prefix", absent=128)
    if prefix is None:
        raise HistoryError("not a git repository")
    tree_path = prefix.decode("utf-8", errors="surrogateescape").removesuffix("\n") + rel.as_posix()
    tree = _git(root, "ls-tree", "--full-tree", "-z", full, "--", tree_path)
    meta, _, name = (tree or b"").removesuffix(b"\0").partition(b"\t")
    if not meta.startswith(b"100") or name != tree_path.encode("utf-8", "surrogateescape"):
        raise HistoryError(f"commit {full[:12]} has no handoff file {path}")
    return _blob(root, meta.split()[-1].decode("ascii"))


def document(root: Path, cfg: StewardConfig, path: str, limit: int | None) -> dict:
    rel = _checked(path)
    revisions = list(islice(_revisions(root, rel.as_posix()), None if limit is None else min(maxsize, limit + 1)))
    handoffs = []
    for index, (commit, date, object_id) in enumerate(revisions[:limit]):
        previous = revisions[index + 1][0] if index + 1 < len(revisions) else None
        handoffs.append({"commit": commit, "date": date, "path": path, **_fields(_blob(root, object_id)),
                         "since_previous": _since(root, cfg, previous, commit) if previous else None,
                         "show_argv": show_argv(commit)})
    if handoffs:
        return {"path": path, "note": None, "handoffs": handoffs}
    try:
        text = read_rel(root, rel.as_posix()).decode("utf-8")
    except RecordRefused as error:
        if error.reason != "missing":
            raise HistoryError(str(error)) from error
        return {"path": path, "note": "No committed handoffs and no current handoff file.", "handoffs": []}
    except UnicodeDecodeError as error:
        raise HistoryError(f"{path} is not UTF-8") from error
    handoffs.append({"commit": None, "date": None, "path": path, **_fields(text), "since_previous": None})
    return {"path": path, "note": "No committed handoffs. Showing the current file.", "handoffs": handoffs}


def render(document: dict) -> str:
    lines = [f"Handoff history for {document['path']}"]
    if document["note"]:
        lines.append(document["note"])
    for entry in document["handoffs"]:
        heading = f"{entry['date']} {entry['commit']}" if entry["commit"] else "Current handoff"
        lines.extend(("", heading))
        for label, field in (("State", "state"), ("Tests", "tests"), ("Next steps", "next_steps"),
                             ("Open decisions", "open_decisions"), ("Open items", "open_items"),
                             ("Working agreements", "working_agreements"), ("Read first", "read_first"),
                             ("Signature", "signature")):
            value = entry[field]
            lines.append(label)
            lines.extend(f"  {item}" for item in (value.splitlines() if isinstance(value, str) else value or ["None recorded"]))
        if since := entry["since_previous"]:
            lines.append(f"Since previous handoff ({since['commits']} commits)")
            for field in ("tasks", "decisions"):
                lines.append(f"  {since[field]['count']} {field} added")
                lines.extend(f"    {path}" for path in since[field]["paths"])
    return "\n".join(lines)
