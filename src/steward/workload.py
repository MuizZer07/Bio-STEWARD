"""How long will these tasks take, and who can do them now? (1.7.0) From the project's own finished tasks; steward says it, the person decides.

Every range is the middle 8 of 10 earlier values and says how many it rests on. Too few, or not recorded, is "unknown", never a guess."""

from __future__ import annotations

import datetime as dt
import statistics
from pathlib import Path
from typing import Any

ENOUGH = 5  # finished tasks of one agent; fewer say nothing


def _range(values: list[float]) -> tuple[float, float] | None:
    if len(values) < ENOUGH:
        return None
    cut = statistics.quantiles(values, n=10, method="inclusive")
    return cut[0], cut[-1]


def history(root: Path, cfg: Any) -> dict[str, dict[str, Any]]:
    """agent -> minutes of each attempt that ended by itself, tasks, tasks that needed more than one attempt, tokens of each task."""
    from . import sprint, tokens
    from .tokens_trend import _collect

    out: dict[str, dict[str, Any]] = {}
    who: dict[str, str] = {}  # sprint/task -> its last agent
    folder = root / sprint.DIR
    for path in sorted(folder.glob("*.jsonl")) if folder.is_dir() and not folder.is_symlink() else []:
        try:
            events = sprint.events(root, path.stem)
        except (OSError, ValueError):
            continue  # a ledger that is not intact estimates nothing
        since: dict[str, tuple[str, dt.datetime | None]] = {}
        tries: dict[str, dict[str, int]] = {}
        for e in events:
            task, state = e.get("task"), e.get("state")
            if e.get("kind") != "state" or not isinstance(task, str):
                continue
            if state == "running":
                since[task] = str(e.get("agent")), sprint._when(e.get("time"))
            elif state in ("checking", "review", "done") and task in since:
                agent, start = since.pop(task)
                end = sprint._when(e.get("time"))
                if start and end and end >= start:
                    out.setdefault(agent, {"minutes": [], "tasks": 0, "again": 0, "tokens": []})["minutes"].append((end - start).total_seconds() / 60)
                    who[f"{path.stem}/{task}"] = agent
                    tries.setdefault(task, {}).setdefault(agent, 0)
                    tries[task][agent] += 1
            elif state in ("failed", "stopped by watchdog", "refused"):
                since.pop(task, None)  # cut short: its time says nothing about the work
        for by_agent in tries.values():
            for agent, n in by_agent.items():
                out[agent]["tasks"] += 1
                out[agent]["again"] += n > 1
    try:
        _, by_task, _, _, _ = _collect(root, cfg, tokens.now())
    except (OSError, ValueError):
        by_task = {}
    for task, agent in who.items():
        used = [e.usage for name, _, e in by_task.get(task, []) if e.usage is not None and name == tokens.AGENT_NAMES.get(agent)]
        if used and all(u.input is not None and u.output is not None for u in used):
            out[agent]["tokens"].append(sum(u.input + u.output for u in used))
    return out


def _minutes(r: tuple[float, float] | None) -> str:
    from .run_queue import duration

    if r is None:
        return "unknown"
    lo, hi = duration(r[0]), duration(r[1])
    return lo if lo == hi else f"{lo} to {hi}"


def basis(agent: str, h: dict[str, Any] | None) -> str:
    """One sentence about one agent: time, second attempts, tokens, and how many tasks it rests on."""
    n = len(h["minutes"]) if h else 0
    r = _range(h["minutes"]) if h else None
    if r is None:
        return f"{agent}: unknown, {n} finished attempt{'' if n == 1 else 's'} so far"
    t = _range(h["tokens"])
    again = f"; {h['again']} of {h['tasks']} tasks needed more than one" if h["again"] else ""
    return (f"{agent}: one attempt took {_minutes(r)} ({n} attempts{again}); tokens "
            + (f"{t[0]:,.0f} to {t[1]:,.0f} a task ({len(h['tokens'])} tasks)" if t else "unknown"))


def for_brief(root: Path, cfg: Any, agent: str) -> str | None:
    """What the agent itself should know before it starts, or None while there is too little."""
    name = {"claude": "claude-code", "gemini": "antigravity"}.get(agent, agent)
    h = history(root, cfg).get(name)
    r = _range(h["minutes"]) if h else None
    if r is None:
        return None
    return (f"- **Usual size:** your earlier tasks here took {_minutes(r)} each ({len(h['minutes'])} attempts). If this one is clearly larger, say so first and name "
            "the parts you would split it into.")


def estimate(root: Path, cfg: Any, sf: Any, now: dt.datetime) -> str:
    """The tasks of a sprint that are not finished, each with its time, its agent and what stands in the way."""
    from . import delegation, run_queue, sprint
    from .ledger import LedgerError

    past = history(root, cfg)
    states = sprint.states(sf, sprint.events(root, sf.sprint.id))
    left = [t for t in sf.task if states.get(t.id, {}).get("state") not in ("done", "skipped", "review")]
    out, total, agents = [], [0.0, 0.0], []
    unknown = 0
    for t in left:
        agent, why = t.agent, ""
        try:
            if t.agent == sprint.AUTO:
                pick = delegation.choose(root, cfg, t.requires, now)
                agent, why = pick.agent or "nobody now", "" if pick.agent == pick.why else pick.why
            elif t.agent != "shell":
                a = delegation.states_now(root, [t.agent], now)[t.agent]
                why = "" if a["state"] == "available" else delegation.said(t.agent, a)
        except (OSError, ValueError, KeyError) as e:
            why = f"its availability is unknown ({type(e).__name__})"
        r = _range(past.get(agent, {}).get("minutes", []))
        if agent not in agents:
            agents.append(agent)
        if r is None:
            unknown += 1
        else:
            total = [total[0] + r[0], total[1] + r[1]]
            if t.limits.wall_minutes < r[1]:
                why = "; ".join(x for x in (why, f"its limit of {t.limits.wall_minutes:g} min is shorter than some earlier tasks took") if x)
        out.append(f"  {t.id}  {agent}  {_minutes(r)}  {t.title}" + (f"\n      {why}" if why else ""))
    if not left:
        return f"{sf.sprint.id}: no task is left to do"
    head = [f"{sf.sprint.id}: {len(left)} task{'' if len(left) == 1 else 's'} left, one attempt each:", *out]
    head.append("All together, one after another: " + (_minutes((total[0], total[1])) if not unknown else f"unknown, because {unknown} of them "
                                                       f"{'is' if unknown == 1 else 'are'}") + f". At most {sf.sprint.max_parallel} run at once.")
    head += ["Based on:", *(f"  {basis(a, past.get(a))}" for a in agents)]
    try:
        queue = [i for i in run_queue.fold(run_queue.read(root, cfg)).values() if i["state"] in ("approved", "ready")]
    except (run_queue.QueueError, LedgerError, OSError, ValueError):
        queue = []
    if queue:
        far = sum(bool(i["remote"]) for i in queue)
        head.append(f"Meanwhile, from the run queue: {far} run{'' if far == 1 else 's'} on Colab and {len(queue) - far} on this computer can go (steward runs tonight).")
    head.append("How much of an agent's plan is left is not known; steward learns of a limit when the agent reports one. You choose.")
    return "\n".join(head)
