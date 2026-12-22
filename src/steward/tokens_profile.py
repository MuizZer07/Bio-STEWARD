"""Where an agent's context went (1.3, T1): `steward tokens profile`.

Reads the same local harness logs as `tokens report` (steward.toml [tokens], or `--claude/--codex/--gemini FILE`) and
reports the provider-reported token totals beside the size of every recorded tool result, grouped by category, tool,
command family and file, with re-reads, wide searches and the largest results. Content is measured in bytes, lines
and words only; tokens come only from the providers' usage records, and nothing is estimated from characters
(DESIGN_v0.5 §6). No content and no command line is printed: a command appears as its family (`git diff`, `pytest`),
a file as its repository-relative path. Only local records are read; nothing is sent anywhere."""

from __future__ import annotations

import sys
from collections import Counter
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any

from . import charts, tokens
from .models import StewardConfig

SCHEMA = "steward.tokens_profile/0.1"
CATEGORIES = ("reading", "searching", "listing", "git", "tests_builds", "steward", "editing", "web", "other")
NOT_RECORDED = "not recorded"
NO_LOGS = "no agent logs named in steward.toml [tokens] or on the command line"
NO_EVENTS = "no usage or tool results in the selected logs matched the scope"
WIDE_LINES = 200
WIDE_BYTES = 16 * 1024
TOP_COMMANDS, TOP_FILES, TOP_ROWS = 15, 10, 10
TOTALS = ("input", "cached_input", "cache_write", "output", "reasoning")

_TOOLS = {
    # reading
    "Read": "reading", "NotebookRead": "reading", "read_file": "reading", "read_many_files": "reading",
    # searching
    "Grep": "searching", "Glob": "searching", "search_file_content": "searching", "glob": "searching",
    "grep_search": "searching", "file_search": "searching",
    # listing
    "LS": "listing", "list_directory": "listing", "list_dir": "listing",
    # editing
    "Edit": "editing", "MultiEdit": "editing", "Write": "editing", "NotebookEdit": "editing", "apply_patch": "editing",
    "replace": "editing", "write_file": "editing", "edit": "editing",
    # web
    "WebFetch": "web", "WebSearch": "web", "web_fetch": "web", "google_web_search": "web", "web_search": "web",
}
_PROGRAMS = {
    **dict.fromkeys(("cat", "sed", "head", "tail", "less", "more", "nl", "bat", "awk", "cut", "jq", "xxd", "od",
                     "strings"), "reading"),
    **dict.fromkeys(("grep", "egrep", "fgrep", "rg", "ag", "ack", "find", "fd", "locate"), "searching"),
    **dict.fromkeys(("ls", "tree", "du", "exa", "eza"), "listing"),
    "git": "git",
    **dict.fromkeys(("pytest", "py.test", "tox", "nox", "npm", "npx", "pnpm", "yarn", "tsc", "make", "cargo", "go",
                     "uv", "uvx", "pip", "pip3", "mypy", "ruff", "vitest", "jest", "mocha", "node", "gradle", "mvn",
                     "cmake", "ninja", "Rscript", "snakemake", "nextflow", "unittest"), "tests_builds"),
    "steward": "steward",
    **dict.fromkeys(("curl", "wget"), "web"),
}
_PARSED = {"read": "reading", "search": "searching", "list_files": "listing"}


def category(tool: str | None, command: str | None, parsed: str | None = None) -> str:
    """The category of one tool result (1.3, T1), from the harness tool name, the command family and (Codex) the
    harness's own reading of the command. Deterministic: a known tool name first, then the program of the command
    (the tool it runs, for `uv run X`, `uvx X`, `npx X` and `python -m X`), then the harness's reading, else other."""
    if tool in _TOOLS:
        return _TOOLS[tool]
    if tool == "browser":  # Codex's in-app browser
        return "web"
    found = None
    if command:
        words = command.split()
        program, inner = words[0], None
        if program in ("npx", "uvx") and len(words) > 1:
            inner = words[1]
        elif program == "uv" and len(words) > 2 and words[1] == "run":
            inner = words[2]
        elif program.startswith("python") and len(words) > 2 and words[1] == "-m":
            inner = words[2]
        if inner is None:
            found = _PROGRAMS.get(program)
        elif not inner.startswith("python"):  # `uv run python x.py` is an inline script, as `python x.py` is
            found = _PROGRAMS.get(inner) or (None if program.startswith("python") else "tests_builds")
    if found is None and parsed in _PARSED:
        found = _PARSED[parsed]
    return found or "other"


def _since(value: str | None) -> datetime | None:
    if value is None:
        return None
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def _totals(events: list) -> dict[str, Any]:
    """Provider-reported counts: input includes cached input; reasoning is part of output. A count a usage record
    lacks is null and named in `not_recorded`, never zero."""
    usage = [e.usage for e in events if e.usage is not None]
    fields = {"input": "input", "cached_input": "cache_read", "cache_write": "cache_write", "output": "output",
              "reasoning": "reasoning"}
    out: dict[str, Any] = {}
    for name, attr in fields.items():
        values = [getattr(u, attr) for u in usage]
        out[name] = sum(values) if usage and None not in values else None
    out["tokens"] = out["input"] + out["output"] if usage else None
    out["records"] = len(usage)
    out["unknown_records"] = sum(1 for e in events if e.missing_usage)
    out["not_recorded"] = [name for name in TOTALS if out[name] is None]
    return {key: out[key] for key in ("tokens", *TOTALS, "records", "unknown_records", "not_recorded")}


def _place(root: Path, safe):
    base = root.resolve()
    keys: dict[str, str] = {}

    def key(p: str) -> str:
        """The file a recorded path names: its resolved location, so the same file read two ways counts once."""
        if p not in keys:
            q = Path(p)
            try:
                keys[p] = str((q if q.is_absolute() else base / q).resolve())
            except (OSError, RuntimeError, ValueError):
                keys[p] = p
        return keys[p]

    def shown(resolved: str) -> str:
        q = Path(resolved)
        try:
            return safe(q.relative_to(base).as_posix())
        except ValueError:
            return "(outside)/" + safe(q.name or "unnamed")

    return key, shown


def _share(part: int, whole: int) -> float:
    return round(100.0 * part / whole, 1) if whole else 0.0


def _grouped(results: list, by, total: int, label: str) -> list[dict[str, Any]]:
    groups: dict[Any, dict[str, Any]] = {}
    for e, cat in results:
        k = by(e, cat)
        row = groups.setdefault(k, {label: k, "calls": 0, "bytes": 0, "words": 0})
        row["calls"] += 1
        row["bytes"] += e.output_bytes
        row["words"] += e.output_words or 0
    rows = sorted(groups.values(), key=lambda r: (-r["bytes"], -r["calls"], str(r[label])))
    for row in rows:
        row["share"] = _share(row["bytes"], total)
    return rows


def document(root: Path, cfg: StewardConfig, *, task: str | None = None, since: datetime | None = None,
             given: dict[str, list[Path]] | None = None, current: datetime | None = None) -> dict[str, Any]:
    current = current or tokens.now()
    issues: set[str] = set()
    sources, logs = tokens._sources(root, tokens.log_paths(root, cfg, given), None, include_tools=True)
    if task is not None:  # the task's windows, attributed exactly as `tokens report --task` attributes them
        windows, issues = tokens._windows(root, cfg)
        found, more = tokens._record_windows(root, cfg, {w.task for w in windows})
        windows, issues = [*windows, *found], issues | more
        if task not in {w.task for w in windows}:
            raise tokens.TokenError("no window recorded for this task")
        by_task, _, gaps = tokens._attribute(windows, logs, since, current)
        items = [(agent, e) for agent, _, e in by_task[task]]
        issues |= gaps[task]
    else:
        items = [(agent, e) for agent, (events, _) in logs.items() for _, e in events
                 if e.time <= current and (since is None or e.time >= since)]
    _, sources = tokens._redact(root, [], sources)
    safe = tokens.withheld(root)
    key, shown = _place(root, safe)

    agents = sorted({agent for agent, e in items if e.usage is not None or e.missing_usage})
    usage_totals = _totals([e for _, e in items])
    per_agent = [{"agent": agent, **_totals([e for a, e in items if a == agent])} for agent in agents]

    ordered = sorted(((agent, e) for agent, e in items if e.output_bytes is not None),
                     key=lambda item: item[1].time)  # stable: the log order within one instant
    results = [(e, category(e.tool, e.command, e.parsed)) for _, e in ordered]
    total = sum(e.output_bytes for e, _ in results)

    by_category = _grouped(results, lambda e, cat: cat, total, "category")
    by_tool = _grouped(results, lambda e, cat: e.tool, total, "tool")
    commands = _grouped([(e, c) for e, c in results if e.command], lambda e, cat: e.command, total, "command")
    first_category = {}
    for e, cat in results:
        if e.command:
            first_category.setdefault(e.command, cat)
    by_command = [{"command": r["command"], "category": first_category[r["command"]], "calls": r["calls"],
                   "bytes": r["bytes"], "words": r["words"], "share": r["share"]} for r in commands[:TOP_COMMANDS]]

    reads: Counter = Counter()
    read_bytes: Counter = Counter()
    streak: dict[tuple, int] = {}
    again: dict[str, dict[str, Any]] = {}
    for (agent, e), (_, cat) in zip(ordered, results):
        for p in e.edits:
            streak[agent, e.session, key(p)] = 0
        files = [key(p) for p in e.paths]
        for f in files:
            reads[f] += 1
            if len(files) == 1:
                read_bytes[f] += e.output_bytes
            n = streak[agent, e.session, f] = streak.get((agent, e.session, f), 0) + 1
            if n >= 2:
                row = again.setdefault(f, {"count": 0, "bytes": 0, "sessions": set()})
                row["count"] += 2 if n == 2 else 1
                row["bytes"] += e.output_bytes if len(files) == 1 else 0
                row["sessions"].add((agent, e.session))
    merged: dict[str, dict[str, int]] = {}
    for f, n in reads.items():
        row = merged.setdefault(shown(f), {"reads": 0, "bytes": 0})
        row["reads"] += n
        row["bytes"] += read_bytes[f]
    files_rows = [{"path": p, **row} for p, row in sorted(merged.items(), key=lambda x: (-x[1]["bytes"],
                                                                                          -x[1]["reads"], x[0]))]
    rereads: dict[str, dict[str, int]] = {}
    for f, row in again.items():
        out = rereads.setdefault(shown(f), {"count": 0, "bytes": 0, "sessions": 0})
        out["count"] += row["count"]
        out["bytes"] += row["bytes"]
        out["sessions"] += len(row["sessions"])
    reread_rows = [{"path": p, **row} for p, row in sorted(rereads.items(), key=lambda x: (-x[1]["bytes"],
                                                                                            -x[1]["count"], x[0]))]

    def wide(e) -> str | None:
        if e.output_lines is not None:
            return f"lines > {WIDE_LINES}" if e.output_lines > WIDE_LINES else None
        return "bytes > 16 KiB (lines not recorded)" if e.output_bytes > WIDE_BYTES else None

    searches = [(e, rule) for e, cat in results if cat == "searching" and (rule := wide(e))]
    largest = sorted(results, key=lambda r: -r[0].output_bytes)[:TOP_ROWS]
    logs_named = any(src["files"] for src in sources.values())
    reason = NO_LOGS if not logs_named else NO_EVENTS if not results and not usage_totals["records"] else None
    return {
        "schema": SCHEMA, "project": cfg.steward.project,
        "scope": {"task": task, "since": since.date().isoformat() if since else None},
        "reason": reason,
        "totals": usage_totals,
        "agents": per_agent,
        "tool_results": {"calls": len(results), "bytes": total, "words": sum(e.output_words or 0 for e, _ in results),
                         "tool_not_recorded": sum(1 for e, _ in results if e.tool is None)},
        "by_category": by_category,
        "by_tool": by_tool,
        "by_command": by_command,
        "files": files_rows[:TOP_FILES],
        "rereads": reread_rows[:TOP_ROWS],
        "wide_searches": [{"tool": e.tool, "command": e.command, "bytes": e.output_bytes, "lines": e.output_lines,
                           "rule": rule} for e, rule in sorted(searches, key=lambda s: -s[0].output_bytes)[:TOP_ROWS]],
        "wide_search_count": len(searches),
        "largest": [{"tool": e.tool, "command": e.command, "category": cat, "bytes": e.output_bytes,
                     "lines": e.output_lines} for e, cat in largest],
        "sources": sources,
        "issues": sorted(issues),
    }


def _n(value: int | None) -> str:
    return NOT_RECORDED if value is None else f"{value:,}"


def _usage_line(t: dict[str, Any]) -> str:
    return (f"input {_n(t['input'])} (cached {_n(t['cached_input'])}, cache write {_n(t['cache_write'])})  "
            f"output {_n(t['output'])} (reasoning {_n(t['reasoning'])})")


def _what(tool: str | None, command: str | None) -> str:
    return (tool or f"tool {NOT_RECORDED}") + (f" / {command}" if command else "")


def render(doc: dict[str, Any]) -> str:
    scope = doc["scope"]
    where = f"task {scope['task']}" if scope["task"] else "all activity"
    lines = [f"Where the tokens went: {doc['project']} ({where}" + (f", since {scope['since']}" if scope["since"]
                                                                     else "") + ")"]
    if doc["reason"]:
        lines.append(f"Profile unavailable: {doc['reason']}")
    t = doc["totals"]
    lines.append(f"Provider-reported tokens: {_n(t['tokens'])}; {_usage_line(t)}")
    if t["unknown_records"]:
        lines.append(f"  {t['unknown_records']} usage record(s) missing or incomplete")
    for a in doc["agents"]:
        lines.append(f"  {a['agent']}  {_n(a['tokens'])}; {_usage_line(a)}")
    r = doc["tool_results"]
    lines.append(f"Tool results: {r['calls']:,} calls, {r['bytes']:,} bytes, {r['words']:,} words "
                 "(sizes of the recorded output; never converted to tokens)")
    if doc["by_category"]:
        lines.append("By category")
        width = max(len(row["category"]) for row in doc["by_category"])
        top = max(row["bytes"] for row in doc["by_category"]) or 1
        for row in doc["by_category"]:
            bar = "#" * (max(1, row["bytes"] * 28 // top) if row["bytes"] else 0)
            lines.append(f"  {row['category']:<{width}}  {bar} {row['bytes']:,} bytes  {row['share']}%  "
                         f"{row['calls']} call(s)")
    if doc["by_tool"]:
        lines.append("By tool")
        lines += [f"  {row['tool'] or 'tool ' + NOT_RECORDED}  {row['bytes']:,} bytes  {row['share']}%  "
                  f"{row['calls']} call(s)" for row in doc["by_tool"]]
    if doc["by_command"]:
        lines.append(f"By command family (top {TOP_COMMANDS})")
        lines += [f"  {row['command']}  {row['bytes']:,} bytes  {row['calls']} call(s)  [{row['category']}]"
                  for row in doc["by_command"]]
    lines.append(f"Files read most (top {TOP_FILES}, by bytes)" if doc["files"] else f"Files read: {NOT_RECORDED}")
    lines += [f"  {row['bytes']:>10,} bytes  {row['reads']:>3} read(s)  {row['path']}" for row in doc["files"]]
    if doc["rereads"]:
        lines.append("Re-read in one session with no edit between")
        lines += [f"  {row['count']} reads, {row['bytes']:,} bytes again  {row['path']}" for row in doc["rereads"]]
    if doc["wide_searches"]:
        lines.append(f"Wide searches ({doc['wide_search_count']})")
        lines += [f"  {row['bytes']:,} bytes, {_n(row['lines'])} lines  {_what(row['tool'], row['command'])}  "
                  f"({row['rule']})" for row in doc["wide_searches"]]
    if doc["largest"]:
        lines.append(f"Largest single results (top {TOP_ROWS})")
        lines += [f"  {row['bytes']:>10,} bytes  {_what(row['tool'], row['command'])}  [{row['category']}]"
                  for row in doc["largest"]]
    for agent, source in doc["sources"].items():
        lines.append(f"{agent} logs {source['status']}" + (" (no files selected)" if not source["files"] else ""))
        for file in source["files"]:
            if file["issues"]:
                lines.append(f"  {file['path']}  {', '.join(file['issues'])}")
    lines += doc["issues"]
    return "\n".join(lines)


def command(root: Path, cfg: StewardConfig, args) -> int:
    from .interface import write_document
    from .status import EXIT_OK, EXIT_USAGE

    try:
        since = _since(args.since)
    except ValueError:
        print("steward: --since needs a date in YYYY-MM-DD format", file=sys.stderr)
        return EXIT_USAGE
    given = {agent: list(getattr(args, agent, None) or []) for agent in tokens.AGENTS}
    try:
        doc = document(root, cfg, task=args.task, since=since, given=given if any(given.values()) else None)
    except tokens.TokenError as error:
        if str(error) == "no window recorded for this task":
            print(f"steward: {error}", file=sys.stderr)
            return EXIT_USAGE
        raise
    if args.format == "json":
        write_document(doc)
    elif args.format == "svg":
        sys.stdout.write(charts.profile(doc, title=f"Tool output by category: {doc['project']}"))
    else:
        print(render(doc))
    return EXIT_OK
