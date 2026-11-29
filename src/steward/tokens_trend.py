"""Token trends (0.27.0, A03): `steward tokens trend`, the totals `tokens report` computes, grouped over time.

The events are attributed to tasks exactly as `tokens report` attributes them (the same windows, the same tiers, the
same logs), then grouped by sprint, by agent or by day. A count the logs do not record is null and named, with how many
usage records lack it; it is never shown as zero. Only local records are read; nothing is sent anywhere."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import charts, tokens
from .models import StewardConfig

SCHEMA = "steward.tokens_trend/0.1"
BY = ("sprint", "agent", "day")
COUNTS = ("input", "output", "cache_read", "cache_write", "reasoning")
OUTSIDE = "outside sprints"
NO_LOGS = "no agent logs named in steward.toml [tokens]"
NO_USAGE = "no usage records in the agent logs matched a task window"
NO_MATCH = "no usable counts matched the task window"


def _collect(root: Path, cfg: StewardConfig, current: datetime, given: dict[str, list[Path]] | None = None):
    """The windows, events per task, gaps per task, sources and issues, as `tokens report --format json` reads them
    (no `--task`, no `--since`). `given`: the logs named on the command line (`--claude`, `--codex`, `--gemini`),
    which replace those steward.toml [tokens] names, as they do for `tokens report`."""
    windows, issues = tokens._windows(root, cfg)
    found, more = tokens._record_windows(root, cfg, {w.task for w in windows})
    windows, issues = [*windows, *found], issues | more
    sources, logs = tokens._sources(tokens.log_paths(root, cfg, given), None, include_tools=True)
    everything = tokens.Window(task="all activity", start=datetime(1970, 1, 1, tzinfo=timezone.utc), end=None,
                               source="all activity")
    if not windows:
        windows = [everything]
    by_task, _, gaps = tokens._attribute(windows, logs, None, current)

    def shown(events) -> bool:
        return any(e.usage is not None or e.output_bytes is not None for _, _, e in events)

    runs = {w.task for w in windows if w.source == "run"}
    if runs and all(w.source == "run" for w in windows) and not any(shown(by_task[t]) for t in runs):
        windows = [everything]  # as the report does: runs in which no agent logged anything are not tasks
        by_task, _, gaps = tokens._attribute(windows, logs, None, current)
    _, sources = tokens._redact(root, [], sources)
    return windows, by_task, gaps, sources, issues


def _counted(items: list[tuple[str, str, Any]]) -> dict[str, Any]:
    """The totals of some events: each count is null, and named in `unavailable`, when a usage record lacks it."""
    usage = [(agent, e.usage) for _, agent, e in items if e.usage is not None]
    out: dict[str, Any] = {"records": len(usage), "unknown_records": sum(1 for _, _, e in items if e.missing_usage),
                           "tasks": len({task for task, _, e in items if e.usage is not None})}
    unavailable = []
    for field in COUNTS:
        lacking = sorted({agent for agent, u in usage if getattr(u, field) is None})
        missing = sum(1 for _, u in usage if getattr(u, field) is None)
        if not usage:
            out[field] = None
            unavailable.append({"field": field, "records": 0, "reason": "no usable usage records"})
        elif missing:
            out[field] = None
            unavailable.append({"field": field, "records": missing,
                                "reason": f"{missing} of {len(usage)} usage records do not record it "
                                          f"({', '.join(lacking)})"})
        else:
            out[field] = sum(getattr(u, field) for _, u in usage)
    out["tokens"] = out["input"] + out["output"] if usage else None
    out["unavailable"] = unavailable
    return out


def document(root: Path, cfg: StewardConfig, by: str = "sprint", current: datetime | None = None,
             given: dict[str, list[Path]] | None = None) -> dict[str, Any]:
    """The trend document: one group per sprint, agent or day, newest first (by its last event, then by key, highest
    first). `given`: the agent logs named on the command line (C04), else those of steward.toml [tokens]."""
    if by not in BY:
        raise tokens.TokenError(f"--by takes one of {', '.join(BY)}")
    current = current or tokens.now()
    windows, by_task, gaps, sources, issues = _collect(root, cfg, current, given)
    sprint_of: dict[str, str] = {}
    latest: dict[str, datetime] = {}
    for w in windows:
        if w.sprint:
            sprint_of.setdefault(w.task, w.sprint)
        latest[w.task] = max(latest.get(w.task, w.start), w.start)
    items = [(task, agent, e) for task, found in by_task.items() for agent, _, e in found
             if e.usage is not None or e.missing_usage]

    def key(task: str, agent: str, e: Any) -> str | None:
        return {"day": e.time.date().isoformat(), "agent": agent, "sprint": sprint_of.get(task)}[by]

    grouped: dict[str | None, list] = {}
    for item in items:
        grouped.setdefault(key(*item), []).append(item)
    groups = []
    for k, members in grouped.items():
        counted = _counted(members)
        named = sorted(set().union(*(gaps[t] for t in {t for t, _, _ in members})))
        status = ("unavailable" if counted["tokens"] is None
                  else "partial" if counted["unknown_records"] or named else "available")
        groups.append({"key": k, "label": OUTSIDE if k is None else k,
                       "first": min(e.time for _, _, e in members).isoformat(),
                       "last": max(e.time for _, _, e in members).isoformat(),
                       **counted, "status": status, "issues": named})
    groups.sort(key=lambda g: (g["last"], g["key"] or ""), reverse=True)
    runs = {w.task for w in windows if w.source == "run"}
    used = {t for t, _, e in items if e.usage is not None}
    without = [t for t in {w.task for w in windows if w.source != "all activity"}
               if t not in used and (t not in runs or by_task[t])]
    without.sort(key=lambda t: (latest[t], t), reverse=True)
    logs = any(src["files"] for src in sources.values())
    reason = NO_LOGS if not logs else NO_USAGE if not groups else None
    return {"schema": SCHEMA, "project": cfg.steward.project, "by": by, "reason": reason, "groups": groups,
            "totals": _counted(items),
            "tasks_without_usage": [{"task": t, "issues": sorted(gaps[t] | {NO_MATCH})} for t in without],
            "sources": sources, "issues": sorted(issues)}


def _n(value: int | None) -> str:
    return "unavailable" if value is None else f"{value:,}"


def _counts_line(row: dict[str, Any]) -> str:
    named = {u["field"]: u for u in row["unavailable"]}
    parts = []
    for field in COUNTS:
        label = field.replace("_", " ")
        parts.append(f"{label} {_n(row[field])}" if field not in named
                     else f"{label} unavailable [{named[field]['reason']}]")
    return "  ".join(parts)


def render(doc: dict[str, Any]) -> str:
    groups = doc["groups"]
    lines = [f"Token trend for {doc['project']} by {doc['by']} ({len(groups)} group(s), newest first)"]
    if doc["reason"]:
        lines.append(f"Token trend unavailable: {doc['reason']}")
    drawn = [(g["label"], g["tokens"]) for g in groups if g["tokens"] is not None]
    chart = charts.text_bars(drawn, "tokens") if drawn else ""
    bars = dict(zip([label for label, _ in drawn], chart.splitlines())) if chart else {}
    for g in groups:
        tasks = f"{g['tasks']} task" + ("" if g["tasks"] == 1 else "s")
        lines.append(f"  {bars.get(g['label'], g['label'] + '  token usage unavailable')}  ({tasks}, {g['status']})")
        lines.append(f"    {_counts_line(g)}")
        if g["unknown_records"]:
            lines.append(f"    {g['unknown_records']} usage record(s) missing or incomplete")
        for issue in g["issues"]:
            lines.append(f"    {issue}")
    t = doc["totals"]
    if groups:
        lines.append(f"Total {_n(t['tokens'])} tokens over {t['tasks']} task(s); {_counts_line(t)}")
        if t["unknown_records"]:
            lines.append(f"  {t['unknown_records']} usage record(s) missing or incomplete")
    if doc["tasks_without_usage"]:
        lines.append(f"Tasks without usage ({len(doc['tasks_without_usage'])}, newest first)")
        lines += [f"  {row['task']}  {'; '.join(row['issues'])}" for row in doc["tasks_without_usage"]]
    for agent, source in doc["sources"].items():
        lines.append(f"{agent} logs {source['status']}" + (" (no files selected)" if not source["files"] else ""))
    lines += doc["issues"]
    return "\n".join(lines)


def command(root: Path, cfg: StewardConfig, args) -> int:
    from .interface import write_document
    from .status import EXIT_OK

    given = {agent: list(getattr(args, agent, None) or []) for agent in tokens.AGENTS}
    doc = document(root, cfg, args.by, given=given if any(given.values()) else None)
    if args.format == "json":
        write_document(doc)
    elif args.format == "svg":
        sys.stdout.write(charts.trend(doc, title=f"Observed tokens by {doc['by']}: {doc['project']}"))
    else:
        print(render(doc))
    return EXIT_OK
