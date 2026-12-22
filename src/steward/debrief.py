"""The debrief (1.3, H8; DESIGN_unattended_sprints §8; the morning briefing, named in the aviation vocabulary): what a
returning researcher reads first, built from records only.

Sources: the sprint ledger (the flight recorder of the sprint), the sprint file, its report when written, the
decisions file, the run ledger (peak memory of each task's run), token figures where a record holds them, and the
resource watchdog's events. It never reads a task log, a review brief or an agent session into its output: those are
named by path for the researcher to open.

It states what the checks and merges recorded and never says the sprint succeeded. "The night's story" lists the
facts of the window in time order, in the shape of `steward story` facts, each with its source (record and line).
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

SCHEMA = "steward.researcher_debrief/0.1"
NEVER = ("succeeded", "success", "successful", "successfully")  # the debrief states records, never a verdict


def _when(value: Any) -> dt.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        t = dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    return t if t.tzinfo else None


def _duration(seconds: float) -> str:
    minutes = int(round(seconds / 60))
    h, m = divmod(minutes, 60)
    return f"{h} h {m} min" if h else f"{m} min"


def latest_sprint(root: Path) -> str | None:
    """The sprint whose ledger changed last."""
    from . import sprint as sp

    d = root / sp.DIR
    ledgers = [p for p in d.glob("*.jsonl") if (d / f"{p.stem}.toml").is_file()] if d.is_dir() else []
    return max(ledgers, key=lambda p: p.stat().st_mtime).stem if ledgers else None


def _runs(root: Path, cfg: Any) -> dict[str, dict[str, Any]]:
    """Run ID -> its outcome record (status, peak memory), from the run ledger; nothing when it cannot be read."""
    from .ledger import verify
    from .models import RunSection

    p = root / (getattr(cfg, "run", None) or RunSection()).ledger
    if not p.is_file():
        return {}
    v = verify(p)
    return {e["run"]: e for e in v.entries if e.get("kind") == "outcome" and isinstance(e.get("run"), str)}


def _log_tokens(root: Path, cfg: Any, sid: str, now: dt.datetime) -> dict[str, int]:
    """AK4: task -> input and output tokens in the local agent logs steward.toml names, for this sprint's task windows.
    A task with a usage record that lacks its counts is left out: a part is never shown as the whole."""
    from . import tokens, tokens_trend

    if not any(tokens.log_paths(root, cfg, None).values()):
        return {}
    windows, by_task, _, _, _ = tokens_trend._collect(root, cfg, now)
    mine = {w.task for w in windows if w.sprint == sid}
    return {t: sum(e.usage.input + e.usage.output for _, _, e in by_task[t] if e.usage is not None) for t in mine
            if any(e.usage is not None for _, _, e in by_task[t]) and not any(e.missing_usage for _, _, e in by_task[t])}


def _line_of(evs: list[dict[str, Any]], e: dict[str, Any]) -> int:
    return evs.index(e) + 1  # the ledger has one event per line, genesis first


def _story_text(e: dict[str, Any]) -> str | None:
    """One plain sentence for a ledger event of the night, or None for bookkeeping."""
    kind, tid = e.get("kind"), e.get("task")
    if kind == "opened":
        return f"the sprint opened with {len(e.get('tasks') or [])} task(s)"
    if kind == "envelope_approved":
        return f"the researcher approved the execution envelope (approved by {e.get('approved_by') or '-'})"
    if kind == "availability":
        return f"the researcher set availability to {e.get('mode')}" + (
            f", expected back at {e['until'][:16].replace('T', ' ')} UTC" if e.get("until") else "")
    if kind == "state":
        state = e.get("state")
        if e.get("watchdog_action"):
            return f"{tid}: {e['watchdog_action']} by the resource watchdog"
        if state == "running":
            return f"{tid} started" + (f" ({e['agent']})" if e.get("agent") else "")
        if state in ("done", "failed", "review", "refused", "redelegated"):
            checks = e.get("checks") or []
            passed = f"; {sum(c.get('exit') == 0 for c in checks)} of {len(checks)} checks passed" if checks else ""
            return f"{tid} recorded {state}{passed}"
        if state == "waiting":
            return f"{tid} is holding until {str(e.get('until'))[:16].replace('T', ' ')}"
        return None
    if kind == "order" and e.get("by") == "envelope":
        return f"{tid}: the envelope ordered a retry"
    if kind == "stop":
        return f"the sprint was stopped by {e.get('by') or 'a person'}" + (f" ({e['reason']})" if e.get("reason") else "")
    if kind == "watchdog_pause_alert":
        return f"{tid} stayed paused by the watchdog past its limit"
    if kind == "no_eligible_work":
        return "no eligible work remained; the dispatcher ended after writing its decisions"
    if kind == "closed":
        return "the sprint was closed"
    return None


def build(root: Path, cfg: Any, sid: str, now: dt.datetime | None = None) -> dict[str, Any]:
    from . import availability
    from . import sprint as sp
    from . import sprint_decisions as sd
    from .story import _fact

    now = now or dt.datetime.now(dt.timezone.utc)
    sf = sp.load(root, sid)
    evs = sp.events(root, sid)
    st = sp.states(sf, evs)
    ledger_rel = sp.ledger_path(root, sid).relative_to(root).as_posix()
    planned = sp.plan(evs) or sp.order(sf)
    tasks = {t.id: t for t in sf.task}
    report_rel = f"{sp.DIR}/{sid}-report.md"
    report = report_rel if (root / report_rel).is_file() else None
    try:
        runs = _runs(root, cfg)
    except Exception:  # noqa: BLE001 - peak memory is shown where the run ledger can be read
        runs = {}

    # per task: state, checks, merged (read from git), the report section; peak memory from its runs
    rows, merged_n = [], 0
    for tid in planned:
        if tid not in st:
            continue
        s = st[tid]
        checks = s.get("checks") or []
        merged = None
        if s["state"] == "done" and not s.get("guarded_checkout") and s.get("branch"):
            try:
                merged = sp.merge_state(root, sf, s)[0]
            except Exception:  # noqa: BLE001 - git unavailable: merged is not known
                merged = None
        merged_n += merged == "merged"
        task_runs = {e["run"] for e in evs if e.get("task") == tid and isinstance(e.get("run"), str)}
        peaks = [runs[r]["peak_rss_mb"] for r in task_runs if isinstance(runs.get(r, {}).get("peak_rss_mb"), (int, float))]
        tokens = [e["tokens"] for e in evs if e.get("task") == tid and isinstance(e.get("tokens"), int)]
        attempts = sum(1 for e in evs if e.get("task") == tid and e.get("kind") == "state"
                       and e.get("state") == "running" and e.get("watchdog_action") != "resumed")
        rows.append({"task": tid, "title": tasks[tid].title, "state": s["state"],
                     "checks_passed": sum(c.get("exit") == 0 for c in checks), "checks": len(checks),
                     "merged": merged, "attempts": attempts, "peak_mem_mb": max(peaks) if peaks else None,
                     "tokens": sum(tokens) if tokens else None,
                     "report": f"{report}#sprint-{sid}" if report else None})

    from_logs = {}
    if not any(r["tokens"] is not None for r in rows):
        try:
            from_logs = _log_tokens(root, cfg, sid, now)
        except Exception:  # noqa: BLE001 - logs that cannot be read leave the figure unknown, never the debrief
            from_logs = {}
        for r in rows:
            r["tokens"] = from_logs.get(r["task"])

    # the decisions that wait, critical first
    try:
        waiting = sd.open_decisions(root, sf, evs)
    except ValueError:
        waiting = []
    decisions = [{"id": d["id"], "task": d.get("task"), "class": d["class"], "reason": d["reason"],
                  "options": d.get("options", []), "authorization": d.get("authorization", "none")} for d in waiting]

    # resource events: pauses, resumes, stops with the readings at each action
    resources = []
    for e in evs:
        if e.get("kind") == "state" and e.get("watchdog_action"):
            resources.append({"time": e.get("time"), "task": e.get("task"), "action": e["watchdog_action"],
                              "readings": e.get("readings") or {}, "source": f"{ledger_rel}:{_line_of(evs, e)}"})
        elif (e.get("kind") == "stop" and e.get("by") == "watchdog") or e.get("kind") == "watchdog_pause_alert":
            resources.append({"time": e.get("time"), "task": e.get("task"),
                              "action": "stopped by watchdog" if e["kind"] == "stop" else "pause limit exceeded",
                              "readings": e.get("readings") or {}, "source": f"{ledger_rel}:{_line_of(evs, e)}"})

    # the one sentence
    times = [t for e in evs if (t := _when(e.get("time"))) is not None and e.get("kind") != "genesis"]
    opened = next((e for e in evs if e.get("kind") == "opened"), None)
    start = _when(opened.get("time")) if opened else None
    ran = _duration(((max(times) if times else now) - start).total_seconds()) if start else None
    count = {k: sum(1 for r in rows if r["state"] == k) for k in ("done", "failed", "review", "skipped")}
    busy = sum(1 for r in rows if r["state"] in sp.BUSY)
    wait_you = len({d["task"] for d in decisions if d["task"]}) or len(decisions)
    parts = [f"{count['done']} of {len(rows)} tasks are done ({merged_n} merged)"]
    if count["failed"]:
        parts.append(f"{count['failed']} failed")
    if busy:
        parts.append(f"{busy} still running")
    parts.append(f"{wait_you} wait{'s' if wait_you == 1 else ''} for you" if wait_you else "none waits for you")
    sentence = (f"Sprint {sid} ran {ran}; " if ran else f"Sprint {sid} has not opened; ") + ", ".join(parts) + "."

    # risks: retries, reviews pending, checks not run
    risks = [f"{r['task']} ran {r['attempts']} times" for r in rows if r["attempts"] > 1]
    risks += [f"{r['task']} waits for the master's review" for r in rows if r["state"] == "review"]
    risks += [f"{r['task']} recorded done with no check" for r in rows if r["state"] == "done" and not r["checks"]]

    # the night's story (S6, S-B): facts of the window, each with its source
    story = []
    for e in evs:
        if (text := _story_text(e)) is not None:
            f = _fact("The night", text, f"{ledger_rel}:{_line_of(evs, e)}")
            story.append({**f, "time": e.get("time")})
    for d in waiting:
        story.append({**_fact("The night", f"decision {d['id']} queued: {d['reason']}",
                              f"{sd.rel(sid)}:{d['seq'] + 1}"), "time": d.get("time")})
    story.sort(key=lambda f: f.get("time") or "")

    avail = availability.status(root, now)
    token_total = [r["tokens"] for r in rows if r["tokens"] is not None]
    doc = {"schema": SCHEMA, "sprint": sid, "sentence": sentence, "ran": ran,
           "availability": {"state": avail["state"], "line": availability.describe(avail)},
           "decisions": decisions, "tasks": rows, "resources": resources,
           "tokens": {"recorded": bool(token_total) and not from_logs, "total": sum(token_total) if token_total else None,
                      "note": f"from the local agent logs, for {len(token_total)} of {len(rows)} tasks" if from_logs else
                      None if token_total else
                      "not in the sprint's records; `steward tokens trend --by sprint` reads them from the local "
                      "agent logs on request"},
           "risks": risks, "story": story,
           "sources": [p for p in (ledger_rel, f"{sp.DIR}/{sid}.toml", report,
                                   sd.rel(sid) if (root / sd.rel(sid)).is_file() else None) if p]}
    return doc


def render(doc: dict[str, Any]) -> str:
    out = [f"Debrief (the morning briefing) · sprint {doc['sprint']}", "", doc["sentence"],
           f"Researcher: {doc['availability']['line']}", ""]
    out.append(f"Decisions waiting ({len(doc['decisions'])}, critical first)" + ("" if doc["decisions"] else ": none"))
    for d in doc["decisions"]:
        out.append(f"  [{d['class']}] {d['reason']}" + (" (needs your signature)" if d["authorization"] == "signature"
                                                          else ""))
        out += [f"      {o['command']}  ({o['consequence']})" for o in d["options"]]
    out += ["", "Tasks"]
    for r in doc["tasks"]:
        merged = {"merged": "merged", "checked merged": "checked commit merged", "waiting": "not merged"}.get(
            r["merged"] or "", "")
        extra = [f"{r['checks_passed']}/{r['checks']} checks passed" if r["checks"] else "no checks recorded"]
        if merged:
            extra.append(merged)
        if r["peak_mem_mb"] is not None:
            extra.append(f"peak {r['peak_mem_mb']:.0f} MB")
        if r["tokens"] is not None:
            extra.append(f"{r['tokens']:,} tokens")
        out.append(f"  {r['task']:<10} {r['state']:<10} {'; '.join(extra)}")
    out += ["", f"Resource events ({len(doc['resources'])})" + ("" if doc["resources"] else ": none recorded")]
    for e in doc["resources"]:
        readings = e["readings"]
        mem = f"{readings['available_mem_mb']:.0f} MB free" if isinstance(readings.get("available_mem_mb"), (int, float)) else ""
        out.append(f"  {(e['time'] or '')[:16].replace('T', ' ')} {e['task'] or 'sprint'}: {e['action']}"
                   + (f" ({mem})" if mem else "") + f"  [{e['source']}]")
    t = doc["tokens"]
    out += ["", f"Tokens: {t['total']:,} recorded" if t["recorded"] else
            f"Tokens: {t['total']:,} ({t['note']})" if t["total"] is not None else f"Tokens: {t['note']}"]
    out += ["", f"Risks ({len(doc['risks'])})" + ("" if doc["risks"] else ": none recorded")]
    out += [f"  {r}" for r in doc["risks"]]
    out += ["", "The night's story (each fact with its source)"]
    out += [f"  {(f.get('time') or '')[11:16]} {f['text']}  [{f['source']}]" for f in doc["story"]] or ["  nothing recorded"]
    out += ["", "Sources: " + ", ".join(doc["sources"]),
            "Done is decided by each task's commands and merges, never by the agent; logs are named, not read."]
    text = "\n".join(out) + "\n"
    return _scrub(text)


def _scrub(text: str) -> str:
    """The debrief never says the sprint succeeded: a word of that family coming from a record (a task title, a
    stop reason) is quoted as 'recorded' instead."""
    import re

    return re.sub(r"\b(succeeded|successfully|successful|success)\b", "recorded", text, flags=re.I)


def as_json(doc: dict[str, Any]) -> dict[str, Any]:
    return json.loads(_scrub(json.dumps(doc)))
