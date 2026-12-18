"""Run and sprint logs under `.steward` (RA3): `steward storage prune-logs` lists the logs older than a retention
period, and deletes them only with `--apply`.

Only `*.log` files directly in the run-log folder (`[run] logs`, default `.steward/runs`) and in each sprint's folder
(`.steward/sprints/<id>/`) are candidates: never a worktree, a lock or any other file. A log newer than the retention
period, a log git tracks, a link, and a folder reached through a link are never deleted.
"""

from __future__ import annotations

import os
import stat
import time
from pathlib import Path
from typing import Any

from .fsutil import escapes_root, git_run

DEFAULT_DAYS = 30
SPRINT_LOGS = ".steward/sprints"


def _plain_dir(root: Path, rel: str) -> bool:
    """A folder inside the repository reached without any link (its real path is its own path)."""
    if escapes_root(rel):
        return False
    p = root / rel
    return p.is_dir() and os.path.realpath(p) == os.path.join(os.path.realpath(root), os.path.normpath(rel))


def _tracked(root: Path, rels: list[str]) -> set[str] | None:
    """The given paths that git tracks; None when git cannot say (then nothing is deleted)."""
    if not rels:
        return set()
    try:
        out = git_run(root, "ls-files", "-z", "--", *rels, timeout=60)
    except (OSError, ValueError):
        return None
    if out.returncode != 0:
        # not a git repository: nothing is tracked
        probe = git_run(root, "rev-parse", "--is-inside-work-tree", text=True, timeout=30)
        return set() if probe.returncode != 0 else None
    return {e.decode("utf-8", "surrogateescape") for e in out.stdout.split(b"\0") if e}


def plan(root: Path, cfg: Any, days: int, now: float | None = None) -> dict[str, Any]:
    """Every candidate log, with why it is kept, or that it may be deleted (`old`)."""
    now = time.time() if now is None else now
    cutoff = now - days * 86400
    run = getattr(cfg, "run", None)
    folders = [getattr(run, "logs", None) or ".steward/runs"]
    if _plain_dir(root, SPRINT_LOGS):
        folders += sorted(f"{SPRINT_LOGS}/{d.name}" for d in (root / SPRINT_LOGS).iterdir()
                          if not d.is_symlink() and d.is_dir())
    rows: list[dict[str, Any]] = []
    for folder in folders:
        if not _plain_dir(root, folder):
            continue
        for entry in sorted(os.scandir(root / folder), key=lambda e: e.name):
            if not entry.name.endswith(".log"):
                continue
            st = entry.stat(follow_symlinks=False)
            rel = f"{folder}/{entry.name}"
            if not stat.S_ISREG(st.st_mode):
                rows.append({"path": rel, "size": 0, "mtime": st.st_mtime, "keep": "not a regular file"})
            elif st.st_mtime > cutoff:
                rows.append({"path": rel, "size": st.st_size, "mtime": st.st_mtime, "keep": f"newer than {days} days"})
            else:
                rows.append({"path": rel, "size": st.st_size, "mtime": st.st_mtime, "keep": None})
    old = [r["path"] for r in rows if r["keep"] is None]
    tracked = _tracked(root, old)
    for r in rows:
        if r["keep"] is None and (tracked is None or r["path"] in tracked):
            r["keep"] = "tracked by git" if tracked is not None else "git could not say whether it is tracked"
    return {"days": days, "logs": rows}


def apply(root: Path, doc: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Delete the planned logs, each checked again just before: still a regular file, still old enough, still in a
    folder reached without a link. (deleted, refused)."""
    cutoff = time.time() - doc["days"] * 86400
    deleted, refused = [], []
    for r in doc["logs"]:
        if r["keep"] is not None:
            continue
        p = root / r["path"]
        try:
            st = os.lstat(p)
            if not _plain_dir(root, str(Path(r["path"]).parent)) or not stat.S_ISREG(st.st_mode) or st.st_mtime > cutoff:
                refused.append(r["path"])
                continue
            os.unlink(p)
            deleted.append(r["path"])
        except OSError:
            refused.append(r["path"])
    return deleted, refused


def render(doc: dict[str, Any], deleted: list[str] | None = None, refused: list[str] | None = None) -> str:
    old = [r for r in doc["logs"] if r["keep"] is None]
    kept = [r for r in doc["logs"] if r["keep"] is not None]
    mb = round(sum(r["size"] for r in old) / 1e6, 1)
    lines = []
    if deleted is None:
        lines += [f"would delete {r['path']}" for r in old]
        lines.append(f"{len(old)} log(s) older than {doc['days']} days ({mb} MB); {len(kept)} kept. "
                     "Nothing was deleted: run again with --apply to delete them.")
    else:
        lines += [f"deleted {p}" for p in deleted] + [f"kept {p} (changed since it was listed)" for p in refused or []]
        lines.append(f"{len(deleted)} log(s) older than {doc['days']} days deleted; {len(kept) + len(refused or [])} kept.")
    reasons: dict[str, int] = {}
    for r in kept:
        reasons[r["keep"]] = reasons.get(r["keep"], 0) + 1
    lines += [f"kept {n}: {why}" for why, n in sorted(reasons.items())]
    return "\n".join(lines)
