"""The decision inbox (1.3, H7; DESIGN_unattended_sprints §4, §5): a decision that waits for the researcher is written
as a record, not a line in a log, to `.steward/sprints/<id>/decisions.jsonl` (append-only, hash-chained like every
ledger of the toolkit).

Each record carries the fields of design §5: `id`, `sprint`, `task`, `class`, `reason`, `options` (each a command and
its consequence), `recommendation` (null, or an object naming who formed it:
`{"by": "steward default", "text": …}` for Steward's fixed next step on a failed, refused or review task; no agent forms
one today), `evidence` (project paths), `blocks` (task
IDs that wait for it), `continues` (task IDs that need not wait), `authorization` (none | signature | terminal); and
`basis`, the ledger event it was written from.

The class is decided from what the ledger records, never by a model:
- `critical blocking`: the sprint cannot continue correctly without the researcher (a watchdog stop; every unfinished
  task waits on this one or on another decision);
- `deferred human`: needs the researcher, other work continues;
- `delegable`: the existing review step covers it (a worker's task waits for the master's review).

A decision is answered only with existing commands (`sprint go`, `skip`, `accept`, `rework`, `recheck`, `resume`):
the inbox points at them and has no authority of its own. A decision is open while the task's latest ledger event is
the one it was written from; no "answered" record is ever written.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

CLASSES = ("critical blocking", "deferred human", "delegable", "pre-authorized", "prohibited")
NAME = "decisions"
FIELDS = ("id", "sprint", "task", "class", "reason", "options", "recommendation", "evidence", "blocks", "continues",
          "authorization", "basis", "time")


def rel(sid: str) -> str:
    from . import sprint as sp

    return f"{sp.WORK}/{sid}/decisions.jsonl"


def _ledger(root: Path, sid: str, repo_id: str, *, create: bool):
    from . import sprint as sp
    from .fsutil import open_dir_beneath
    from .ledger import Ledger

    if create:
        os.close(open_dir_beneath(root, (*Path(sp.WORK).parts, sid), create=True))
    return Ledger(root / rel(sid), NAME, repo_id, base=root)


def read(root: Path, sid: str) -> list[dict[str, Any]]:
    """Every decision record of a sprint, oldest first; none when the file does not exist or cannot be read."""
    from .ledger import verify

    p = root / rel(sid)
    if p.is_symlink() or not p.is_file():
        return []
    v = verify(p)
    if v.errors or v.torn_tail:
        raise ValueError(f"{rel(sid)} is not intact; run `steward ledger recover {rel(sid)}`")
    return [e for e in v.entries if e.get("kind") == "decision"]


def _last_seq(evs: list[dict[str, Any]], tid: str | None) -> int | None:
    seq = None
    for e in evs:
        if tid is not None and e.get("task") == tid and e.get("kind") in ("state", "order", "launch_refusal"):
            seq = e.get("seq")
    return seq


def _dependants(sf, tid: str) -> set[str]:
    out: set[str] = set()
    grow = {tid}
    while grow:
        nxt = {t.id for t in sf.task if set(t.after) & grow} - out
        out |= nxt
        grow = nxt
    return out


def _evidence(root: Path, sf, tid: str, s: dict[str, Any]) -> list[str]:
    from . import sprint as sp

    paths = [sp.ledger_path(root, sf.sprint.id).relative_to(root).as_posix()]
    for key in ("review", "log"):  # paths only: the inbox never reads a log
        if isinstance(s.get(key), str):
            paths.append(s[key])
    report = f"{sp.DIR}/{sf.sprint.id}-report.md"
    if (root / report).is_file():
        paths.append(report)
    return paths


def needed(root: Path, sf, evs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The decisions the ledger shows waiting for the researcher now (not yet deduplicated against the file)."""
    from . import sprint as sp

    sid = sf.sprint.id
    st = sp.states(sf, evs)
    planned = sp.plan(evs) or sp.order(sf)
    tasks = {t.id: t for t in sf.task}
    unfinished = [i for i in planned if i in st and st[i]["state"] not in ("done", "skipped")]
    rows: list[dict[str, Any]] = []
    stop = sp.stopped(evs)
    if stop is not None and stop.get("by") == "watchdog":
        rows.append({"task": None, "class": "critical blocking", "state": "stopped by watchdog",
                     "reason": f"the resource watchdog stopped the sprint at {stop.get('reason')}",
                     "options": [{"command": f"steward sprint resume {sid}",
                                  "consequence": "recovers the stopped tasks and starts dispatching again"},
                                 {"command": f"steward sprint close {sid}",
                                  "consequence": "closes the sprint as it stands; nothing more starts"}],
                     "blocks": unfinished, "continues": [], "authorization": "none",
                     "evidence": [sp.ledger_path(root, sid).relative_to(root).as_posix()],
                     "basis": {"seq": stop.get("seq"), "event": "stop"}})
    for tid in planned:
        s, t = st.get(tid), tasks.get(tid)
        if s is None or t is None or s.get("hold"):
            continue
        state = s["state"]
        note = f": {s['note']}" if s.get("note") else ""
        if state in ("failed", "refused") and not s.get("recovery_pending"):
            cls, reason = "deferred human", f"{tid} {state}{note}"
            options = [{"command": f"steward sprint go {sid} {tid} --retry",
                        "consequence": "orders it again on its branch, keeping its commits"},
                       {"command": f"steward sprint recheck {sid} {tid}",
                        "consequence": "runs its done commands again on its branch's head"},
                       {"command": f"steward sprint skip {sid} {tid} --reason TEXT",
                        "consequence": "skips it; the tasks that wait for it may start"}]
        elif state == "review":
            cls, reason = "delegable", f"{tid} passed its checks and waits for the master's review"
            options = [{"command": f"steward sprint accept {sid} {tid}",
                        "consequence": "marks it done after the review; merging stays a separate step"},
                       {"command": f"steward sprint rework {sid} {tid} --note TEXT",
                        "consequence": "sends it back to the same agent (or --to master) with the note"}]
        elif state == "ready" and sf.sprint.dispatch == "order" and not s.get("go"):
            cls, reason = "deferred human", f"{tid} waits for an order"
            options = [{"command": f"steward sprint go {sid} {tid}", "consequence": "orders it to start"},
                       {"command": f"steward sprint skip {sid} {tid} --reason TEXT",
                        "consequence": "skips it; the tasks that wait for it may start"}]
        else:
            continue
        blocks = [i for i in sorted(_dependants(sf, tid)) if i in unfinished]
        rows.append({"task": tid, "class": cls, "state": state, "reason": reason, "options": options,
                     "blocks": blocks, "authorization": "signature" if t.needs else "none",
                     "evidence": _evidence(root, sf, tid, s),
                     "basis": {"seq": _last_seq(evs, tid), "event": state}})
    waiting_on_human = {r["task"] for r in rows if r["task"]} | {b for r in rows for b in r["blocks"]}
    for r in rows:
        if r["task"] is None:
            continue
        mine = {r["task"], *r["blocks"]}
        r["continues"] = [i for i in unfinished if i not in mine and i not in waiting_on_human]
        if r["class"] == "deferred human" and set(unfinished) <= waiting_on_human:
            r["class"] = "critical blocking"  # nothing else can move the sprint on
    return rows


def _ident(sid: str, row: dict[str, Any]) -> str:
    return hashlib.sha256(f"{sid}\n{row['task']}\n{row['state']}\n{row['basis']['seq']}".encode()).hexdigest()[:12]


DEFAULT_STEPS = {"failed": "inspect the evidence and recheck before ordering a retry",
                 "refused": "inspect the evidence and recheck before ordering a retry",
                 "review": "independently review the acceptance evidence"}


def _default_step(state: str) -> dict[str, str] | None:
    """AK4: Steward's fixed next step for the state, labelled as Steward's (no agent formed it); the shape is the
    `recommendation` object of steward.researcher_decisions/0.1."""
    step = DEFAULT_STEPS.get(state)
    return {"by": "steward default", "text": f"Suggested next step (Steward default): {step}"} if step else None


def write_pending(root: Path, cfg: Any, sf, evs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Append each waiting decision that the file does not hold yet; returns the records written."""
    rows = needed(root, sf, evs)
    if not rows:
        return []
    sid = sf.sprint.id
    lg = _ledger(root, sid, cfg.steward.repo_id, create=True)
    written: list[dict[str, Any]] = []

    class _Have(Exception):
        pass

    for row in rows:
        ident = _ident(sid, row)
        body = {"id": ident, "sprint": sid, "task": row["task"], "class": row["class"], "reason": row["reason"],
                "options": row["options"], "recommendation": _default_step(row["state"]), "evidence": row["evidence"],
                "blocks": row["blocks"], "continues": row["continues"], "authorization": row["authorization"],
                "basis": row["basis"]}

        def decide(entries, ident=ident, body=body):
            if any(e.get("kind") == "decision" and e.get("id") == ident for e in entries):
                raise _Have
            return "decision", body
        try:
            written.append(lg.transaction(decide))
        except _Have:
            continue
    return written


ORDER = {c: i for i, c in enumerate(CLASSES)}


def open_decisions(root: Path, sf, evs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The recorded decisions still waiting (their task has not moved since), critical first, newest first within a
    class."""
    from . import sprint as sp

    out = []
    stop = sp.stopped(evs)
    for d in read(root, sf.sprint.id):
        basis = d.get("basis") or {}
        if d.get("task") is None:
            still = stop is not None and stop.get("seq") == basis.get("seq")
        else:
            still = _last_seq(evs, d["task"]) == basis.get("seq")
        if still:
            out.append(d)
    out.sort(key=lambda d: d.get("seq", 0), reverse=True)
    out.sort(key=lambda d: ORDER.get(d.get("class"), len(ORDER)))
    return out


def line(d: dict[str, Any]) -> str:
    """One line for a decision: class, reason, then the first option."""
    first = (d.get("options") or [{}])[0].get("command", "")
    return f"[{d.get('class')}] {d.get('reason')}" + (f" -> {first}" if first else "")


def count_text(n: int, sid: str) -> str:
    return f"{n} decision{'s' if n != 1 else ''} wait{'' if n != 1 else 's'} in sprint {sid}"


def needs_you(root: Path, sps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One `decision` row per sprint for `next` (Needs you): "N decisions wait in sprint X", expanded into one line per
    decision (`options`), its source the decisions file. Answered only through the commands each line names."""
    from .cockpit import _entry, _parse_time
    from .cockpit_actions import action

    rows = []
    for s in sps:
        sf = s["sf"]
        try:
            waiting = open_decisions(root, sf, s["events"])
        except (ValueError, OSError):
            continue
        if not waiting:
            continue
        sid, source = sf.sprint.id, rel(sf.sprint.id)
        title = count_text(len(waiting), sid)
        when = max((t for d in waiting if (t := _parse_time(d.get("time"))) is not None), default=None)
        row = _entry("decision", f"sprint/{sid}", title, source, f"steward researcher decisions {sid}", when)
        row.update({"question": title, "options": [line(d) for d in waiting], "line": 1,
                    "item_key": f"decision:sprint/{sid}", **action(root, "open_file", source)})
        rows.append(row)
    return rows
