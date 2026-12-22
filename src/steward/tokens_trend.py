"""Token trends (0.27.0, A03): `steward tokens trend`, the totals `tokens report` computes, grouped over time.

The events are attributed to tasks exactly as `tokens report` attributes them (the same windows, the same tiers, the
same logs), then grouped by sprint, by agent or by day; 1.3 (T5) adds week, month, model and session. A count the logs
do not record is null and named, with how many usage records lack it; it is never shown as zero. Only local records are
read; nothing is sent anywhere.

T5 also adds the cache share (cache reads / all input, where every usage record counts cache reads) and the tokens per
accepted task: observed tokens / the sprint tasks the master accepted after review (`steward sprint accept`), each
attributed to the group holding its acceptance (its sprint, the agent that did it, or its day, week or month). A task is
accepted as a whole, so a model or session group has none."""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import charts, tokens
from .models import StewardConfig

SCHEMA = "steward.tokens_trend/0.1"
BY = ("sprint", "agent", "day", "week", "month", "model", "session")
PERIODS = ("day", "week", "month")  # T5: the groupings with a previous period of equal length
COUNTS = ("input", "output", "cache_read", "cache_write", "reasoning")
OUTSIDE = "outside sprints"
NO_LOGS = "no agent logs named in steward.toml [tokens]"
NO_USAGE = "no usage records in the agent logs matched a task window"
NO_MATCH = "no usable counts matched the task window"
NOT_RECORDED = "not recorded"  # T5: a model or session the log does not name, a cache count it does not record
NO_ACCEPTED = "no task accepted by review in this group"
NO_ACCEPTED_ALL = "no task accepted by review in the sprint records"
NO_TOKENS = "no usable token counts"
NOT_ATTRIBUTABLE = "not attributable: a task is accepted as a whole, not per {by}"


def _collect(root: Path, cfg: StewardConfig, current: datetime, given: dict[str, list[Path]] | None = None):
    """The windows, events per task, gaps per task, sources and issues, as `tokens report --format json` reads them
    (no `--task`, no `--since`). `given`: the logs named on the command line (`--claude`, `--codex`, `--gemini`),
    which replace those steward.toml [tokens] names, as they do for `tokens report`."""
    windows, issues = tokens._windows(root, cfg)
    found, more = tokens._record_windows(root, cfg, {w.task for w in windows})
    windows, issues = [*windows, *found], issues | more
    sources, logs = tokens._sources(root, tokens.log_paths(root, cfg, given), None, include_tools=True)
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


def _period(by: str, when: datetime) -> str:
    """T5: the UTC day (2026-12-04), ISO week (2026-W49) or month (2026-12) holding a time."""
    when = when.astimezone(timezone.utc)
    if by == "day":
        return when.date().isoformat()
    if by == "week":
        year, week, _ = when.isocalendar()
        return f"{year}-W{week:02d}"
    return f"{when.year:04d}-{when.month:02d}"


def _before(by: str, key: str) -> str:
    """T5: the key of the period of equal length just before a period."""
    if by == "day":
        return (date.fromisoformat(key) - timedelta(days=1)).isoformat()
    if by == "week":
        year, week = key.split("-W")
        y, w, _ = (date.fromisocalendar(int(year), int(week), 1) - timedelta(days=7)).isocalendar()
        return f"{y}-W{w:02d}"
    year, month = (int(part) for part in key.split("-"))
    return f"{year - 1:04d}-12" if month == 1 else f"{year:04d}-{month - 1:02d}"


def _accepted(root: Path, cfg: StewardConfig, current: datetime) -> tuple[list[dict[str, Any]], set[str]]:
    """T5: the sprint tasks the master accepted after review (the `done` state with `accepted` that
    `steward sprint accept` records), each once, at its latest acceptance: its sprint, task, time and the agent that
    did it (the last agent the sprint ledger names for the task, as `tokens` names agents; None when it names none)."""
    from . import sprint as sp

    folder = root / sp.DIR
    names = sorted(p.name for p in folder.glob("*.jsonl")) if folder.is_dir() and not folder.is_symlink() else []
    found: dict[tuple[str, str], dict[str, Any]] = {}
    issues: set[str] = set()
    for name in names:
        rel = f"{sp.DIR}/{name}"
        try:
            entries = tokens._entries(root, rel, "sprint", cfg.steward.repo_id)
        except tokens.TokenError:
            issues.add(f"sprint ledger {rel} is unavailable")
            continue
        opened = next((e for e in entries if e.get("kind") == "opened"), {})
        sid = tokens.identifier(opened.get("sprint")) or Path(rel).stem
        agent: dict[str, str | None] = {}
        for e in entries:
            task, when = tokens.identifier(e.get("task")), tokens.timestamp(e.get("time"))
            if not task:
                continue
            label = e.get("agent")
            if isinstance(label, str):
                agent[task] = tokens.AGENT_NAMES.get(label.strip().lower())
            if (e.get("kind") == "state" and e.get("state") == "done" and e.get("accepted") is True
                    and when is not None and when <= current):
                found[sid, task] = {"sprint": sid, "task": task, "time": when, "agent": agent.get(task)}
    return list(found.values()), issues


def _share(row: dict[str, Any]) -> float | None:
    """T5: cache reads / all input, where every usage record counts cache reads; else None (not recorded)."""
    if row.get("cache_read") is None or not row.get("input"):
        return None
    return round(row["cache_read"] / row["input"], 4)


def _per_task(observed: int | None, accepted: int | None, by: str, everything: bool = False) -> tuple[Any, str | None]:
    """T5: the tokens per accepted task (rounded to a whole token) and, when it is null, why."""
    if accepted is None:
        return None, NOT_ATTRIBUTABLE.format(by=by)
    if not accepted:
        return None, NO_ACCEPTED_ALL if everything else NO_ACCEPTED
    if observed is None:
        return None, NO_TOKENS
    return round(observed / accepted), None


def _change(value: Any, previous: Any) -> float | None:
    """T5: the relative change from the previous period (-0.25 is a quarter fewer tokens per accepted task)."""
    return round((value - previous) / previous, 4) if value is not None and previous else None


def document(root: Path, cfg: StewardConfig, by: str = "sprint", current: datetime | None = None,
             given: dict[str, list[Path]] | None = None) -> dict[str, Any]:
    """The trend document: one group per sprint, agent, day, week, month, model or session, newest first (by its last
    event, then by key, highest first). `given`: the agent logs named on the command line (C04), else those of
    steward.toml [tokens]."""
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

    safe = _names(root, {e.model for _, _, e in items if e.model}) if by == "model" else {}

    def key(task: str, agent: str, e: Any) -> str | None:
        if by in PERIODS:
            return _period(by, e.time)
        if by == "model":
            return safe.get(e.model) if e.model else None
        if by == "session":  # T5: agent-prefixed; the session by the short hash `tokens report` shows (AF14)
            return f"{agent}:{_session(e.session)}" if e.session else None
        return {"agent": agent, "sprint": sprint_of.get(task)}[by]

    grouped: dict[str | None, list] = {}
    for item in items:
        grouped.setdefault(key(*item), []).append(item)
    groups = []
    for k, members in grouped.items():
        counted = _counted(members)
        named = sorted(set().union(*(gaps[t] for t in {t for t, _, _ in members})))
        status = ("unavailable" if counted["tokens"] is None
                  else "partial" if counted["unknown_records"] or named else "available")
        groups.append({"key": k, "label": k if k is not None else OUTSIDE if by == "sprint" else NOT_RECORDED,
                       "first": min(e.time for _, _, e in members).isoformat(),
                       "last": max(e.time for _, _, e in members).isoformat(),
                       **counted, "status": status, "issues": named})
    groups.sort(key=lambda g: (g["last"], g["key"] or ""), reverse=True)
    totals = _counted(items)
    accepted, more = _accepted(root, cfg, current)
    issues = issues | more
    _accepted_fields(by, groups, totals, items, accepted)
    runs = {w.task for w in windows if w.source == "run"}
    used = {t for t, _, e in items if e.usage is not None}
    without = [t for t in {w.task for w in windows if w.source != "all activity"}
               if t not in used and (t not in runs or by_task[t])]
    without.sort(key=lambda t: (latest[t], t), reverse=True)
    logs = any(src["files"] for src in sources.values())
    reason = NO_LOGS if not logs else NO_USAGE if not groups else None
    return {"schema": SCHEMA, "project": cfg.steward.project, "by": by, "reason": reason, "groups": groups,
            "totals": totals,
            "tasks_without_usage": [{"task": t, "issues": sorted(gaps[t] | {NO_MATCH})} for t in without],
            "sources": sources, "issues": sorted(issues), "headline": _headline(by, groups, totals)}


def _names(root: Path, models: set[str]) -> dict[str, str]:
    """Each model ID as `tokens report` shows it: one that holds a private term is withheld (AF14)."""
    ordered = sorted(models)
    shown, _ = tokens._redact(root, [{"models": [{"model": m} for m in ordered]}], {})
    return {m: row["model"] for m, row in zip(ordered, shown[0]["models"])}


def _session(value: str) -> str:
    import hashlib

    return "session-" + hashlib.sha256(value.encode()).hexdigest()[:8]


def _accepted_fields(by: str, groups: list[dict[str, Any]], totals: dict[str, Any], items: list,
                     accepted: list[dict[str, Any]]) -> None:
    """T5: each group's and the totals' cache share, accepted tasks and tokens per accepted task; for a day, week or
    month, also the previous period's tokens per accepted task (`previous`)."""
    attributable = by in ("sprint", "agent", *PERIODS)
    count: dict[str | None, int] = {}
    for a in accepted if attributable else ():
        k = _period(by, a["time"]) if by in PERIODS else a[by]
        count[k] = count.get(k, 0) + 1
    used: dict[str, int] = {}
    if by in PERIODS:
        for _, _, e in items:
            if e.usage is not None:
                k = _period(by, e.time)
                used[k] = used.get(k, 0) + e.usage.input + e.usage.output
    for g in groups:
        n = count.get(g["key"], 0) if attributable else None
        value, reason = _per_task(g["tokens"], n, by)
        g.update(cache_share=_share(g), accepted_tasks=n, tokens_per_accepted_task=value,
                 tokens_per_accepted_task_reason=reason)
        if by in PERIODS:
            prior = _before(by, g["key"])
            g["previous"] = _per_task(used.get(prior), count.get(prior, 0), by)[0]
    value, reason = _per_task(totals["tokens"], len(accepted), by, everything=True)
    totals.update(cache_share=_share(totals), accepted_tasks=len(accepted), tokens_per_accepted_task=value,
                  tokens_per_accepted_task_reason=reason)


def _headline(by: str, groups: list[dict[str, Any]], totals: dict[str, Any]) -> dict[str, Any]:
    """T5: the two numbers above the chart. For a day, week or month: the newest period's tokens per accepted task,
    the previous period's, the relative change, and the newest period's cache share. Otherwise the figures over all
    usage (`period` "all"), with no previous period."""
    if by in PERIODS and groups:
        g = groups[0]
        return {"period": g["key"], "tokens_per_accepted_task": g["tokens_per_accepted_task"],
                "previous": g["previous"], "change": _change(g["tokens_per_accepted_task"], g["previous"]),
                "cache_share": g["cache_share"], "reason": g["tokens_per_accepted_task_reason"]}
    return {"period": "all", "tokens_per_accepted_task": totals["tokens_per_accepted_task"], "previous": None,
            "change": None, "cache_share": totals["cache_share"], "reason": totals["tokens_per_accepted_task_reason"]}


def _percent(share: float | None) -> str:
    return NOT_RECORDED if share is None else f"{share * 100:.1f}%"


def headline_lines(doc: dict[str, Any]) -> list[str]:
    """T5: the two-line headline (text view and SVG): tokens per accepted task with its change, and the cache share."""
    h = doc.get("headline")
    if not h:
        return []
    period = "all usage" if h["period"] == "all" else h["period"]
    value = h["tokens_per_accepted_task"]
    first = f"Tokens per accepted task ({period}): " + (f"{value:,}" if value is not None
                                                         else f"unavailable [{h['reason']}]")
    if doc["by"] in PERIODS and h["period"] != "all":
        prior = _before(doc["by"], h["period"])
        first += (f"; previous {doc['by']} ({prior}) " + ("unavailable" if h["previous"] is None
                                                         else f"{h['previous']:,}")
                  + ("" if h["change"] is None else f", change {h['change'] * 100:+.1f}%"))
    second = f"Cache share ({period}): " + (f"{_percent(h['cache_share'])} of input tokens read from cache"
                                            if h["cache_share"] is not None else NOT_RECORDED)
    return [first, second]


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


def _task_line(row: dict[str, Any]) -> str:
    """T5: a group's (or the totals') cache share and tokens per accepted task."""
    value = row.get("tokens_per_accepted_task")
    per = f"{value:,}" if value is not None else f"unavailable [{row.get('tokens_per_accepted_task_reason')}]"
    accepted = "" if row.get("accepted_tasks") is None else f"accepted tasks {row['accepted_tasks']}  "
    return f"cache share {_percent(row.get('cache_share'))}  {accepted}tokens per accepted task {per}"


def render(doc: dict[str, Any]) -> str:
    groups = doc["groups"]
    lines = [*headline_lines(doc),
             f"Token trend for {doc['project']} by {doc['by']} ({len(groups)} group(s), newest first)"]
    if doc["reason"]:
        lines.append(f"Token trend unavailable: {doc['reason']}")
    drawn = [(g["label"], g["tokens"]) for g in groups if g["tokens"] is not None]
    chart = charts.text_bars(drawn, "tokens") if drawn else ""
    bars = dict(zip([label for label, _ in drawn], chart.splitlines())) if chart else {}
    for g in groups:
        tasks = f"{g['tasks']} task" + ("" if g["tasks"] == 1 else "s")
        lines.append(f"  {bars.get(g['label'], g['label'] + '  token usage unavailable')}  ({tasks}, {g['status']})")
        lines.append(f"    {_counts_line(g)}")
        lines.append(f"    {_task_line(g)}")
        if g["unknown_records"]:
            lines.append(f"    {g['unknown_records']} usage record(s) missing or incomplete")
        for issue in g["issues"]:
            lines.append(f"    {issue}")
    t = doc["totals"]
    if groups:
        lines.append(f"Total {_n(t['tokens'])} tokens over {t['tasks']} task(s); {_counts_line(t)}")
        lines.append(f"  {_task_line(t)}")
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
