"""Researcher availability (1.3, H5; DESIGN_unattended_sprints §2): whether the researcher answers now, is away until a
stated time, has approved one sprint to run overnight, or has paused this project's dispatcher.

- Stored per project in `.steward/availability.json` (git-ignored: personal, changes often). When a project has none,
  a machine-wide default applies, kept where the toolkit keeps its other machine-wide state (the blackouts and the RTC
  record: `$XDG_STATE_HOME/bio-steward`, else `~/.local/state/bio-steward`, owner-only). A project setting wins.
- Only a person sets it, at a terminal (`rtc.is_human`, the check `rtc ground-stop` uses); an agent may read it.
- Reaching `until` changes nothing by itself: the state reads `overdue` ("expected back at 08:00; not confirmed"),
  nothing the envelope allowed is widened, and only `steward researcher available` ends the absence.
- `pause` is a ground stop for this project's dispatcher: no new task starts (tasks hold); running tasks continue.
- Each change is appended to the ledger of every open sprint of the project (mode, since, until, set_by; never the
  free-text note, which stays in the local file).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path
from typing import Any

FILE = ".steward/availability.json"
MACHINE_FILE = "availability.json"
VERSION = "steward.availability/1"
SCHEMA = "steward.researcher_status/0.1"
MODES = ("available", "limited", "away", "overnight", "paused")
ABSENT = ("limited", "away", "overnight")  # the modes an `until` can make overdue
# words beside the plain ones on first use (PLAN_v1.3.0_sprints_r3 §2)
SAID = {
    "available": "available: you answer; today's behaviour",
    "limited": "limited: only critical decisions reach you; the others are queued",
    "away": "away: nothing waits on you while other eligible work exists; decisions are queued",
    "overnight": "overnight: away, and one sprint runs inside the execution envelope you approved",
    "paused": "paused: ground stop for this project (no new task starts; running tasks continue)",
}


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).isoformat(timespec="seconds")


def parse_until(text: str, now: dt.datetime | None = None) -> dt.datetime:
    """ISO 8601 with its time zone, or `HH:MM` / `tomorrow HH:MM` in local time (the next such time when only a
    clock time is given). Refused when it is not in the future."""
    now = now or _now()
    raw = text.strip()
    local = now.astimezone()
    m = re.fullmatch(r"(?:(tomorrow)\s+)?(\d{1,2}):(\d{2})", raw, re.I)
    if m:
        hour, minute = int(m[2]), int(m[3])
        if hour > 23 or minute > 59:
            raise ValueError(f"--until {text!r}: not a clock time")
        at = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if m[1]:
            at += dt.timedelta(days=1)
        elif at <= local:
            at += dt.timedelta(days=1)
    else:
        try:
            at = dt.datetime.fromisoformat(raw)
        except ValueError:
            raise ValueError(f"--until {text!r}: give HH:MM, 'tomorrow HH:MM' or an ISO time with its zone") from None
        if at.tzinfo is None:
            raise ValueError(f"--until {text!r}: an ISO time needs its time zone")
    if at <= now:
        raise ValueError(f"--until {text!r} is not in the future")
    return at.astimezone(dt.timezone.utc)


# ---------------------------------------------------------------- storage
def _machine_dir() -> Path:
    from . import blackouts as bo

    return bo._directory()


def _read_machine() -> dict | None:
    from . import blackouts as bo

    try:
        with bo._locked(_machine_dir(), create=False) as dfd:
            if dfd is None:
                return None
            try:
                fd = os.open(MACHINE_FILE, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dfd)
            except FileNotFoundError:
                return None
            try:
                with os.fdopen(fd, "rb", closefd=False) as f:
                    doc = json.loads(f.read().decode("utf-8"))
            finally:
                os.close(fd)
    except (OSError, ValueError, bo.LedgerError):
        return None
    return doc if isinstance(doc, dict) and doc.get("mode") in MODES else None


def _write_machine(doc: dict) -> None:
    from . import blackouts as bo

    with bo._locked(_machine_dir(), create=True) as dfd:
        tmp = f".{MACHINE_FILE}.{os.getpid()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600, dir_fd=dfd)
        try:
            os.write(fd, json.dumps(doc, sort_keys=True).encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, MACHINE_FILE, src_dir_fd=dfd, dst_dir_fd=dfd)


def _read_project(root: Path) -> dict | None:
    p = root / FILE
    if p.is_symlink() or not p.is_file():
        return None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) and doc.get("mode") in MODES else None


def _write_project(root: Path, doc: dict) -> None:
    from .fsutil import open_dir_beneath
    from .release import write_in_dir

    dfd = open_dir_beneath(root, (".steward",), create=True)  # never written through a link
    try:
        write_in_dir(dfd, "availability.json", json.dumps(doc, sort_keys=True, indent=1).encode("utf-8"))
    finally:
        os.close(dfd)


def stored(root: Path) -> tuple[dict | None, str]:
    """The stored record and where it came from: `project`, `machine` or `default` (no record: available)."""
    if (doc := _read_project(root)) is not None:
        return doc, "project"
    if (doc := _read_machine()) is not None:
        return doc, "machine"
    return None, "default"


def _when(value: Any) -> dt.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        t = dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    return t if t.tzinfo else None


def status(root: Path, now: dt.datetime | None = None) -> dict[str, Any]:
    """The effective availability. `state` is the mode, or `overdue` once `until` has passed while absent: expected,
    not confirmed. Overdue widens nothing; `steward researcher available` ends it."""
    now = now or _now()
    doc, scope = stored(root)
    doc = doc or {"mode": "available", "since": None, "until": None, "set_by": None, "note": None, "sprint": None}
    until = _when(doc.get("until"))
    overdue = doc["mode"] in ABSENT and until is not None and now >= until
    return {"schema": SCHEMA, "mode": doc["mode"], "state": "overdue" if overdue else doc["mode"],
            "scope": scope, "since": doc.get("since"), "until": doc.get("until"), "set_by": doc.get("set_by"),
            "note": doc.get("note"), "sprint": doc.get("sprint"), "confirmed": not overdue,
            "file": FILE if scope == "project" else (str(_machine_dir() / MACHINE_FILE) if scope == "machine" else None)}


def _hhmm(value: str | None) -> str:
    t = _when(value)
    return t.astimezone().strftime("%Y-%m-%d %H:%M") if t else "-"


def describe(doc: dict[str, Any]) -> str:
    """One line for `status`, `next` and the debrief."""
    if doc["state"] == "overdue":
        return (f"overdue: expected back at {_hhmm(doc['until'])}; not confirmed (still {doc['mode']}; nothing is "
                "widened; steward researcher available ends it)")
    line = SAID[doc["mode"]]
    if doc["mode"] == "overnight" and doc.get("sprint"):
        line += f" (sprint {doc['sprint']})"
    if doc.get("until"):
        line += f"; expected back at {_hhmm(doc['until'])}"
    return line


def render(doc: dict[str, Any]) -> str:
    lines = [f"Researcher: {describe(doc)}"]
    if doc["scope"] != "default":
        lines.append(f"  set {_hhmm(doc['since'])} by {doc.get('set_by') or '-'} ({doc['scope']} setting"
                     + (f"; {doc['file']}" if doc["scope"] == "project" else "") + ")")
    else:
        lines.append("  no availability set for this project or this machine")
    if doc.get("note"):
        lines.append(f"  note: {doc['note']}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- changes (a person's, never an agent's)
def agent_refusal(what: str) -> str | None:
    """The refusal when the caller is not a person at a terminal (the check `rtc ground-stop` uses)."""
    from . import rtc

    if rtc.is_human():
        return None
    return (f"steward: researcher {what} is the researcher's own decision; run it at a terminal (an agent may read "
            "`steward researcher status`, never set it)")


def open_sprints(root: Path) -> list[str]:
    """The project's sprints that opened and are not closed: availability changes are appended to their ledgers."""
    from . import sprint as sp

    out = []
    d = root / sp.DIR
    for f in sorted(d.glob("*.toml")) if d.is_dir() else []:
        sf, _ = sp.validate_file(f)
        if sf is None or sf.sprint.id != f.stem:
            continue
        try:
            evs = sp.events(root, sf.sprint.id)
        except (ValueError, OSError):
            continue
        if sp.plan(evs) is not None and sp.closed(evs, sp.states(sf, evs)) is None:
            out.append(sf.sprint.id)
    return out


def set_mode(root: Path, cfg: Any, mode: str, *, until: dt.datetime | None = None, sprint: str | None = None,
             note: str | None = None, machine: bool = False, now: dt.datetime | None = None) -> dict[str, Any]:
    """Write the record (the caller checked the person); append the change to every open sprint's ledger."""
    from . import sprint as sp

    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    now = now or _now()
    doc = {"version": VERSION, "mode": mode, "since": _iso(now), "until": _iso(until) if until else None,
           "set_by": "human", "note": (note or "").strip()[:500] or None, "sprint": sprint}
    if machine:
        _write_machine(doc)
    else:
        _write_project(root, doc)
    logged = []
    if not machine:
        for sid in open_sprints(root):
            sp.led(root, sid, cfg.steward.repo_id).append("availability", {
                "mode": mode, "since": doc["since"], "until": doc["until"], "by": "human",
                **({"sprint": sprint} if sprint else {})})
            logged.append(sid)
    return {**status(root, now), "logged_in": logged}


# ---------------------------------------------------------------- what the dispatcher and `sprint add` ask
def project_ground_stop(root: Path) -> dict | None:
    """The project's own ground stop (`researcher pause`), or None. Only the project file counts: a pause is never a
    machine default (the machine-wide ground stop is `steward rtc ground-stop`)."""
    doc = _read_project(root)
    if doc is None or doc.get("mode") != "paused":
        return None
    return {"since": doc.get("since") or _iso(_now()), "by": doc.get("set_by")}


def describe_project_stop(stop: dict) -> str:
    return (f"ground stop for this project since {stop['since'][:16].replace('T', ' ')} UTC (researcher pause): no "
            "new task starts here until a person runs `steward researcher available`; running tasks continue")


def away(root: Path) -> dict | None:
    """The status when the researcher is away or overnight (overdue included), else None."""
    doc = status(root)
    return doc if doc["mode"] in ("away", "overnight") else None


def add_refusal(root: Path) -> str | None:
    """`sprint add` while the researcher is away or overnight: only the researcher adds work (design §3)."""
    from . import rtc

    doc = away(root)
    if doc is None or rtc.is_human():
        return None
    return (f"steward: the researcher is {doc['state']} ({describe(doc)}); while away an agent cannot add tasks to "
            "a sprint. Queue the idea as a decision or a note; the researcher runs `steward sprint add` on return")
