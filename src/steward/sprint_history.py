"""Read-only summaries of sprint plans and their ledgers."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from . import sprint


def _summary(root: Path, path: Path, sf: sprint.SprintFile) -> dict:
    meta = sf.sprint
    ledger_path = sprint.ledger_path(root, meta.id)
    if ledger_path.is_symlink():
        raise ValueError(f"{ledger_path.relative_to(root).as_posix()} is reached through a link")
    events = sprint.events(root, meta.id)
    states = sprint.states(sf, events)
    tasks = {t.id: t for t in sf.task}

    agents: dict[str, set[str]] = {}
    accepted: set[str] = set()
    reworked: set[str] = set()
    for event in reversed(sprint._worker_starts(events)):
        task = event.get("task")
        if task in tasks:
            agent = event.get("agent") or tasks[task].agent
            if agent != sprint.AUTO:
                agents.setdefault(agent, set()).add(task)
    for event in reversed(events):
        task = event.get("task")
        if event.get("kind") != "state" or task not in tasks:
            continue
        if event.get("state") == "done" and event.get("accepted") is True:
            accepted.add(task)
        if event.get("state") == "rework":
            reworked.add(task)

    merged = sum(s["state"] == "done" and (s.get("branch") or s.get("commit")) is not None
                 and sprint.merge_state(root, sf, s)[0] == "merged" for s in states.values())
    report = path.with_name(f"{meta.id}-report.md")
    started = finished = elapsed = None
    if events:
        started, finished = events[0].get("time"), events[-1].get("time")
        start, end = sprint._when(started), sprint._when(finished)
        if start is None or end is None:
            raise ValueError(f"{ledger_path.relative_to(root).as_posix()} has an invalid first or last event time")
        elapsed = (end - start).total_seconds()
    row = {
        "id": meta.id,
        "path": path.relative_to(root).as_posix(),
        "window": meta.window.model_dump(mode="json"),
        "dispatch": meta.dispatch,
        "max_parallel": meta.max_parallel,
        "task_count": len(states),
        "state_counts": dict(Counter(s["state"] for s in states.values())),
        "agents": [{"agent": name, "tasks": len(used)} for name, used in agents.items()],
        "merged": merged,
        "accepted": len(accepted),
        "reworked": len(reworked),
        "report": report.relative_to(root).as_posix() if not report.is_symlink() and report.is_file() else None,
        "started": started,
        "finished": finished,
        "elapsed_seconds": elapsed,
    }
    if (closed := sprint.closed(events, states)) is not None:  # S7 (C04): optional, only for a closed sprint
        row["closed"] = closed
    return row


def history(root: Path) -> dict:
    folder = root / sprint.DIR
    for directory in (folder.parent, folder):
        if directory.is_symlink():
            raise ValueError(f"{directory.relative_to(root).as_posix()} is reached through a link")
    plans = []
    for path in sorted(folder.glob("*.toml")):
        if path.is_symlink():
            raise ValueError(f"{path.relative_to(root).as_posix()} is reached through a link")
        if not path.is_file():
            continue
        sf, error = sprint.validate_file(path)
        if sf is None:
            raise ValueError(f"{path.relative_to(root).as_posix()} is not valid: {error}")
        if sf.sprint.id != path.stem:
            raise ValueError(f"{path.name} declares sprint id {sf.sprint.id!r}; the file name and the id must agree")
        plans.append((path, sf))
    plans.sort(key=lambda entry: (entry[1].sprint.window.start, entry[1].sprint.id), reverse=True)
    return {"sprints": [_summary(root, path, sf) for path, sf in plans]}


# 1.3 (T3): task states that keep a closed sprint in `sprint list --summary` (a failure, a refusal, a watchdog stop or
# work that waits for the master's review). Existing states of `sprint.states`, no new ones.
ATTENTION = ("failed", "refused", "review", "stopped by watchdog")


def needs_attention(row: dict) -> bool:
    """A sprint that `--summary` lists in full: open (not closed), or closed with a task in an ATTENTION state."""
    return not row.get("closed") or any(row["state_counts"].get(state) for state in ATTENTION)


def _show_row(row: dict, out) -> None:
    window = row["window"]
    counts = ", ".join(f"{name} {count}" for name, count in sorted(row["state_counts"].items()))
    agents = ", ".join(f"{agent['agent']} ({agent['tasks']})" for agent in row["agents"])
    closed = row.get("closed")
    out(f"{row['id']}  {window['start']} – {window['end']}  ({row['path']})" + ("  closed" if closed else ""))
    out(f"  dispatch {row['dispatch']}, max parallel {row['max_parallel']}, tasks {row['task_count']}"
        + (f" ({counts})" if counts else ""))
    out(f"  agents {agents or '—'}")
    out(f"  merged {row['merged']}, accepted {row['accepted']}, reworked {row['reworked']}")
    if row["started"] is not None:
        out(f"  started {row['started']}, finished {row['finished']}, elapsed {row['elapsed_seconds']:g}s")
    if closed:
        out(f"  closed {closed['time'] or '—'} ("
            + ("sprint close" if closed["via"] == "close" else "stopped; every task done or skipped") + ")")
    if row["report"]:
        out(f"  report {row['report']}")


def show(document: dict, out=print) -> None:
    rows = document["sprints"]
    if not rows:
        out("No sprints recorded.")
        return
    for row in rows:
        _show_row(row, out)


def show_summary(document: dict, out=print) -> None:
    """`steward sprint list --summary` (1.3, T3): every open sprint and every sprint with a task that needs attention in
    full; the other closed sprints folded into one line (their count and the newest three), newest first."""
    rows = document["sprints"]
    if not rows:
        out("No sprints recorded.")
        return
    closed = sum(1 for row in rows if row.get("closed"))
    out(f"Sprints ({len(rows)}): {len(rows) - closed} open, {closed} closed")
    folded = []
    for row in rows:
        if needs_attention(row):
            _show_row(row, out)
        else:
            folded.append(row["id"])
    if folded:
        out(f"Closed with nothing waiting ({len(folded)}): newest {', '.join(folded[:3])}")
    out("all: steward sprint list")
