"""Where could this job run, and what would each place mean? (1.7.0 part C) Steward compares and recommends; the person chooses.

Every figure says where it comes from: measured, estimated or unknown. An unknown part is never left out of a sum: then there is no total."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from . import compute, compute_log, remote
from .run_queue import QueueError, _section, duration, place, run_entries, worked_at

GPU_MB = {"T4": 15_360, "L4": 22_500}
RAM_MB = {("cpu", False): 12_900, ("cpu", True): 52_000, ("T4", False): 12_900, ("T4", True): 52_000, ("L4", False): 52_000}  # as seen on the machines
CORES = {("cpu", False): 2, ("cpu", True): 8, ("T4", False): 2, ("T4", True): 8, ("L4", False): 12}
SHORT_MIN = 30.0  # without [run] ask_over_min: below this a job is not worth a machine of its own
BUSY = 0.6
Range = tuple[float, float] | None  # minutes


def unknown() -> dict[str, Any]:
    return {"range": None, "source": "unknown"}


def part(values: list[float], source: str) -> dict[str, Any]:
    return {"range": (min(values), max(values)), "source": source} if values else unknown()


def earlier(entries: list[dict[str, Any]], label: str | None, command: list[str] | None) -> dict[str, list[tuple[float, float]]]:
    """place -> (work, everything around it) in minutes, of each finished run like this one."""
    from .runner import tilde

    like, out = set(), {}
    command = [tilde(a) for a in command] if command else None
    for e in entries:
        if e.get("kind") == "started" and ((label and e.get("label") == label) or (command and e.get("command") == command)):
            like.add(e.get("run"))
        elif e.get("kind") == "outcome" and e.get("run") in like and e.get("status") == "finished" and isinstance(e.get("duration_s"), (int, float)):
            job = ((e.get("remote") or {}).get("receipt") or {}).get("job_s") if e.get("remote") else e["duration_s"]
            if isinstance(job, (int, float)) and not isinstance(job, bool) and 0 <= job <= e["duration_s"]:
                out.setdefault(worked_at(e), []).append((job / 60, (e["duration_s"] - job) / 60))
    return {k: v[-10:] for k, v in out.items()}


def options(root: Path, cfg: Any, need: dict[str, Any], here: dict[str, Any]) -> list[dict[str, Any]]:
    """Every place, with its figures or the reason why it cannot do the job. `here`: this computer now, from `computer()`."""
    entries = run_entries(root, cfg)
    past, colab = earlier(entries, need["label"], need["command"]), compute._colab(cfg)
    around = earlier_overhead(entries)
    out = []

    def add(name: str, title: str, why_not: str | None, wait: dict[str, Any], setup: dict[str, Any], rate: float, signature: bool) -> None:
        done = past.get(name, [])
        work = part([w for w, _ in done], f"measured, {len(done)} run{'s' if len(done) > 1 else ''}")
        if not done and name == "here" and need["estimate_min"]:
            work = {"range": (need["estimate_min"],) * 2, "source": "estimated"}
        parts = [wait, setup, work]
        total = None if any(p["range"] is None for p in parts) else tuple(sum(p["range"][n] for p in parts) for n in (0, 1))
        paid = None if setup["range"] is None or work["range"] is None else tuple((setup["range"][n] + work["range"][n]) / 60 * rate for n in (0, 1))
        out.append({"place": name, "title": title, "why_not": why_not, "wait": wait, "setup": setup, "work": work, "total": total,
                    "units": (0.0, 0.0) if name == "here" else paid, "rate": rate, "signature": signature,
                    "measured": not name.startswith("L4")})

    now = {"range": (0.0, 0.0), "source": "measured"}
    why = ("it has no graphics card that this job can use" if need["gpu"] and not here["gpu"] else
           f"the model needs {need['gpu_mem_mb'] / 1000:.0f} GB; this computer has {here['ram_mb'] / 1000:.0f} in all" if (need["gpu_mem_mb"] or 0) > here["ram_mb"] else
           f"it needs {need['mem_mb'] / 1000:.0f} GB of memory; this computer has {here['ram_mb'] / 1000:.0f}" if (need["mem_mb"] or 0) > here["ram_mb"] else None)
    add("here", "this computer", why, now if not here["busy"] else {"range": None, "source": "it is busy now"}, now, 0.0, False)
    for m, hm in (("cpu", False), ("cpu", True), ("T4", False), ("T4", True), ("L4", False)):
        spec = {"machine": m, "high_mem": hm, "larger_model": need["larger_model"]}
        name = place(spec)
        title = {"cpu": "Colab CPU"}.get(m, f"Colab {m}") + (", high memory" if hm else "") + f" ({CORES[(m, hm)]} cores)"
        why = (f"Colab is off in this project ({compute.SETUP})" if colab is None else
               f"{m} is not in [compute.colab] accelerators" if m not in colab.accelerators else
               need["stay"] or
               ("the job needs a graphics card" if need["gpu"] and m == "cpu" else
                "the job uses no graphics card" if not need["gpu"] and m != "cpu" else
                f"the model needs {need['gpu_mem_mb'] / 1000:.0f} GB on the card; it has {GPU_MB[m] / 1000:.0f}" if m in GPU_MB and (need["gpu_mem_mb"] or 0) > GPU_MB[m] else
                f"the job needs {need['mem_mb'] / 1000:.0f} GB of memory; it has {RAM_MB[(m, hm)] / 1000:.0f}" if (need["mem_mb"] or 0) > RAM_MB[(m, hm)] else None))
        asked = compute_log.history(m, hm)
        wait = ({"range": tuple(s / 60 for s in asked["wait_s"]), "source": f"our requests, {asked['text']}"} if asked["wait_s"] else
                {"range": None, "source": asked["text"]})
        same = past.get(name, [])
        setup = part([o for _, o in same], "measured") if same else part(around.get(name, []), "measured, other jobs")
        add(name, title, why, wait, setup, remote.expected_rate(spec), remote.needs_signature({"remote": spec}))
    return out


def earlier_overhead(entries: list[dict[str, Any]]) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for e in entries:
        job = ((e.get("remote") or {}).get("receipt") or {}).get("job_s") if e.get("kind") == "outcome" and e.get("remote") else None
        if e.get("status") == "finished" and isinstance(job, (int, float)) and 0 <= job <= e.get("duration_s", 0):
            out.setdefault(worked_at(e), []).append((e["duration_s"] - job) / 60)
    return {k: v[-10:] for k, v in out.items()}


def recommend(rows: list[dict[str, Any]], need: dict[str, Any], here: dict[str, Any], short_min: float) -> tuple[str | None, str]:
    """(place, the reason in one sentence). The usual roles: long analysis on a Colab CPU, model work on a T4, short work here."""
    can = {r["place"]: r for r in rows if not r["why_not"]}
    if not can:
        return None, "no place can do this job as it is described"
    if len(can) == 1:
        only = next(iter(can))
        return only, "it is the only place that can do this job"
    known = {k: r for k, r in can.items() if r["total"]}
    if need["prefer"] == "fastest":
        if len(known) < 2:
            return (next(iter(known)) if known else None), "too little is measured to say which is fastest; a short pilot in each place would tell"
        best = min(known, key=lambda k: known[k]["total"][1])
        left = len(can) - len(known)
        return best, "it is the fastest of the places whose time is known" + (f"; {left} more have an unknown part" if left else "")
    if need["prefer"] == "units" and "here" in can:
        return "here", "it uses no units"
    away = sorted((k for k in can if k != "here"), key=lambda k: (can[k]["signature"], can[k]["rate"]))
    if need["prefer"] == "units" or "here" not in can:
        return away[0], "it uses the fewest units" if "here" in can or need["prefer"] == "units" else "this computer cannot do it, and it uses the fewest units"
    if need["gpu"]:
        return away[0], "model work goes to a rented card and leaves this computer free"
    minutes = can["here"]["work"]["range"][1] if can["here"]["work"]["range"] else None
    if here["busy"]:
        return away[0], "this computer is busy now"
    if minutes is None:
        return None, "nobody knows yet how long it takes; run a short pilot here first, or give --estimate-min"
    if minutes < short_min:
        return "here", f"it is short (about {duration(minutes)})"
    slower = can[away[0]]["work"]["range"]
    note = f", though it takes longer there (about {duration(slower[1])} against {duration(minutes)})" if slower and slower[1] > minutes * 1.5 else ""
    return away[0], f"it is long, and there it takes no load of this computer{note}"


def computer() -> dict[str, Any]:
    """This computer now. An Apple chip shares its memory with its graphics part, so a model can use it."""
    import platform

    import psutil

    load = psutil.cpu_percent(interval=0.5) / 100
    memory = psutil.virtual_memory()
    return {"ram_mb": memory.total / 1e6, "busy": load > BUSY or memory.percent > 90, "load": load, "gpu": platform.system() == "Darwin" and platform.machine() == "arm64"}


def _span(p: Range) -> str:
    if p is None:
        return "unknown"
    lo, hi = (duration(x) for x in p)
    return lo if lo == hi else f"{lo} to {hi}"


def text(rows: list[dict[str, Any]], pick: str | None, reason: str) -> str:
    out = []
    for r in (r for r in rows if not r["why_not"]):
        units = "0 units" if r["place"] == "here" else f"{r['units'][0]:.2g} to {r['units'][1]:.2g} units" if r["units"] else f"{r['rate']:g} units an hour{'' if r['measured'] else ' (a guess)'}"
        out.append(f"{'->' if r['place'] == pick else '  '} {r['title']}: done in {_span(r['total'])}, {units}" + (", needs a signature" if r["signature"] else ""))
        out.append(f"     wait {_span(r['wait']['range'])} ({r['wait']['source']}); set-up and fetching {_span(r['setup']['range'])} ({r['setup']['source']}); "
                   f"work {_span(r['work']['range'])} ({r['work']['source']})")
    no = [r for r in rows if r["why_not"]]
    if no:
        out.append("Not possible:")
        for reason_ in dict.fromkeys(r["why_not"] for r in no):
            who = [r["title"].partition(" (")[0] for r in no if r["why_not"] == reason_]
            out.append(f"   {'Colab' if len(who) == 5 and 'this computer' not in who else ', '.join(who)}: {reason_}")
    out.append(f"Recommended: {next((r['title'] for r in rows if r['place'] == pick), 'nothing yet')}, because {reason}." if pick else f"No recommendation: {reason}.")
    out.append("You choose. Waiting times are this computer's own history; Google publishes none.")
    return "\n".join(out)


def add_parser(q, common) -> None:
    o = q.add_parser("options", parents=[common], help="compare this computer and Colab for one job: time, units, and a recommendation; starts nothing")
    o.add_argument("--label", help="earlier runs with this label count as the same job")
    o.add_argument("--estimate-min", type=float, metavar="M", help="your estimate for this computer")
    o.add_argument("--gpu", action="store_true", help="the job uses a graphics card")
    o.add_argument("--gpu-mem", type=float, metavar="MB", help="memory it needs on the card")
    o.add_argument("--mem", type=float, metavar="MB", help="memory it needs")
    o.add_argument("--larger-model", action="store_true", help="it uses a larger model than the local one")
    o.add_argument("--output", action="append", default=[], metavar="PATH", help="a file the job writes: it is not taken along")
    o.add_argument("--stay", metavar="REASON", help="its data may not leave this computer")
    o.add_argument("--prefer", choices=["offload", "fastest", "units"], default="offload", help="what matters most (default: take load off this computer)")
    o.add_argument("cmd", nargs=argparse.REMAINDER, help="-- COMMAND ...")
    c = q.add_parser("check", parents=[common], help="is a machine free now? A person asks: it rents one and releases it at once")
    c.add_argument("machine", choices=list(remote.FREE_OF_SIGNATURE))


def show(args: argparse.Namespace, root: Path, cfg: Any) -> str:
    command = args.cmd[1:] if args.cmd[:1] == ["--"] else args.cmd
    if not command and not args.label:
        raise QueueError("name the job: its command after --, or --label")
    for name in ("estimate_min", "mem", "gpu_mem"):
        v = getattr(args, name)
        if v is not None and not 0 < v < float("inf"):
            raise QueueError(f"--{name.replace('_', '-')} must be a positive number")
    stay = f"its data stays on this computer ({args.stay})" if args.stay else None
    if command and not stay and compute._colab(cfg) is not None:
        spec = {"machine": compute._colab(cfg).accelerators[0], "high_mem": False, "larger_model": False, "max_hours": compute._colab(cfg).max_hours, "max_units": 1.0,
                "upload": [], "fetch": [], "requirements": None, "apt": [], "outputs": args.output}
        try:
            here = Path.cwd().resolve()
            cwd = here.relative_to(root.resolve()).as_posix() if here.is_relative_to(root.resolve()) else "."
            remote.check(root, cfg, {"id": "this job", "command": command, "cwd": cwd, "remote": spec})
        except QueueError as e:
            stay = str(e)
    need = {"label": args.label, "command": command, "estimate_min": args.estimate_min, "gpu": args.gpu or args.gpu_mem is not None or args.larger_model,
            "gpu_mem_mb": args.gpu_mem, "mem_mb": args.mem, "larger_model": args.larger_model, "stay": stay, "prefer": args.prefer}
    now = computer()
    rows = options(root, cfg, need, now)
    return text(rows, *recommend(rows, need, now, _section(cfg).ask_over_min or SHORT_MIN))


def check_now(root: Path, cfg: Any, machine: str) -> tuple[bool, str]:
    """Rent one machine and release it at once. (free, what to say)"""
    from . import rtc, runner

    if refusal := rtc.refuse_if_ground_stop():
        raise QueueError(refusal)
    if machine not in remote.FREE_OF_SIGNATURE:
        raise QueueError(f"a {machine} needs a signature each time, also for a look")
    if not rtc.is_human():
        raise QueueError("a person asks for this at a terminal: it rents a machine for a moment and uses a little of a unit")
    colab = compute._colab(cfg)
    if colab is None or machine not in colab.accelerators:
        raise QueueError(f"{machine} is not turned on in this project; see {compute.SETUP}")
    run = "check-" + runner.new_run_id()
    spec = {"machine": machine, "high_mem": False, "larger_model": False, "max_hours": 0.25, "max_units": 1.0, "outputs": []}
    with runner.StopSignals() as held:
        job = remote.Run(root, {"remote": spec, "command": [], "cwd": None}, run, held.stop, lambda *a: None, root / remote.FOLDER / run / "check.log")
        c = None
        try:
            job.folder.mkdir(parents=True, exist_ok=True)
            c = job.connect()
            free, said = job.obtain(c), f"a {machine} machine was free a moment ago; that can change at any time"
        except remote.Ended as e:
            free, said = False, e.why
        finally:
            job.close(c)
    if job.facts["stop_confirmed"] is False:
        said += ". " + remote.MAY_RUN.format(run=run)
    return free, said
