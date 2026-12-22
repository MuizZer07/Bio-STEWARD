"""The run queue (1.4.0, B1) and calibrated estimates (B2): long runs kept for later, planned and approved.

An agent adds a run instead of starting it. A person approves named entries, at a terminal or with a signature. An
approval covers one start of exactly what was approved, for 24 hours. Nothing here starts by itself: an agent or a person
runs `steward run --queue ID`. The queue is an append-only, hash-chained ledger; its state is folded from the entries."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shlex
import statistics
import sys
from pathlib import Path
from typing import Any

from .interface import add_json_format, wants_json, write_json
from .ledger import Ledger, LedgerError, verify
from .status import EXIT_DATAERR, EXIT_OK, EXIT_USAGE

ACTION = "run.approve"
APPROVAL_HOURS = 24
MIN_RUNS = 5  # B2: fewer matching runs say nothing about the usual error of an estimate
COST = ("none", "local", "paid")
EXIT_NOT_APPROVED = 77
OPEN = ("waiting", "ready", "approved", "started")
MEM_SHARE = 0.75  # of the machine's memory, for runs planned side by side


class QueueError(Exception):
    pass


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _time(text: Any) -> dt.datetime:
    return dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))


def _section(cfg: Any) -> Any:
    from .models import RunSection

    return cfg.run or RunSection()


def ledger(root: Path, cfg: Any) -> Ledger:
    return Ledger(root / _section(cfg).queue, "run-queue", cfg.steward.repo_id, base=root)


def read(root: Path, cfg: Any) -> list[dict[str, Any]]:
    path = root / _section(cfg).queue
    if not path.is_file():
        return []
    v = verify(path)
    if v.errors or v.torn_tail:
        raise QueueError(f"{_section(cfg).queue} is not intact; nothing can be approved or started from it")
    return v.entries


FIXED = ("id", "title", "task", "command", "runbook", "count", "estimate_min", "mem_mb", "slot", "cost", "label", "cwd")


HASH_LIMIT = 200_000_000  # bytes; a larger file is known by its size and time of change


def scripts(root: Path, item: dict[str, Any]) -> dict[str, str | None]:
    """The files an entry runs or reads by name: every one its command names (also as --option=FILE), or its runbook,
    with their hashes now. Files that a program finds by itself (python -m, imports) are not seen here."""
    from .runner import sha_file, tilde

    top = root.resolve()
    base = (root / (item["cwd"] or ".")).resolve()
    names = [item["runbook"]] if item["runbook"] else [n for a in item["command"] for n in (a, a.partition("=")[2]) if n]
    out = {}
    for a in names:
        try:
            p = (top / a if item["runbook"] else base / Path(a).expanduser()).resolve()
            if not p.is_file():
                continue
            st = p.stat()
            key = p.relative_to(top).as_posix() if p.is_relative_to(top) else tilde(a)
            out[key] = sha_file(p) if st.st_size <= HASH_LIMIT else f"{st.st_size} bytes at {st.st_mtime_ns}"
        except (OSError, ValueError, RuntimeError):  # not a usable path: an ordinary argument
            continue
    return dict(sorted(out.items()))


def runbook_commands(root: Path, rel: str) -> list[list[str]]:
    """The commands a runbook holds: each of its lines as a shell would split it, with or without a leading $."""
    text = (root / rel).read_text(encoding="utf-8", errors="replace").replace("\\\n", " ")
    out = []
    for line in text.splitlines():
        try:
            words = shlex.split(line.strip().strip("`"))
        except ValueError:
            continue
        if words:
            out.append(words[1:] if words[0] == "$" else words)
    return out


def signature_stands(root: Path, cfg: Any, ident: str, approval: dict[str, Any]) -> None:
    """The signature an approval rests on may have been revoked since: QueueError then."""
    if not approval["authorization"]:
        return
    from . import authorize as az

    try:
        record = az.verify_record(root, cfg, approval["authorization"])
        trust, base, _ = az._verification_signers(root, cfg, require_pinned=True)
        if record["nonce"] in az.revoked_nonces(root, cfg, trust, base) or record["object"] != approval["digest"]:
            raise az.AuthError("revoked", "revoked, or for another run")
    except az.AuthError as e:
        raise QueueError(f"the signature that approved {ident} no longer counts: {e.message}") from None


def digest(item: dict[str, Any], code: dict[str, str | None] | None) -> str:
    """What an approval covers: everything about the run except what it waits for, and the scripts as they are."""
    body = {**{k: item.get(k) for k in FIXED}, "code": code or {}}
    return "sha256:" + hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def fold(entries: list[dict[str, Any]], now: dt.datetime | None = None) -> dict[str, dict[str, Any]]:
    """id -> the entry with its state: waiting, ready, approved, started, done or dropped."""
    now = now or _now()
    items: dict[str, dict[str, Any]] = {}
    for e in entries:
        kind, item = e.get("kind"), items.get(str(e.get("id")))
        if kind == "added" and item is None:
            items[e["id"]] = {**{k: e.get(k) for k in FIXED}, "needs": list(e.get("needs") or []),
                              "after": list(e.get("after") or []), "added": e["time"], "approval": None, "run": None,
                              "closed": None, "actual_min": None, "note": None}
        elif item is None or item["closed"]:
            continue
        elif kind == "ready":
            item["needs"] = []
        elif kind == "approved":
            item["approval"] = {k: e.get(k) for k in ("time", "by", "authorization", "digest", "seq", "code", "until")}
        elif kind == "started":
            item["run"], item["approval"] = e.get("run"), None  # one start uses the approval up
        elif kind in ("done", "dropped"):
            item.update(closed=kind, actual_min=e.get("actual_min"), note=e.get("note"), run=e.get("run") or item["run"])
    for item in items.values():
        a = item["approval"]
        if a and (a["digest"] != digest(item, a["code"]) or now >= _until(a)):
            item["approval"] = a = None
        blocked = [i for i in item["after"] if not (items.get(i) and items[i]["closed"] == "done")]
        item["waits_for"] = [*item["needs"], *blocked]
        item["state"] = (item["closed"] or ("approved" if a and not item["waits_for"] else "started" if item["run"] and not a
                                            else "waiting" if item["waits_for"] else "ready"))
    return items


def _until(a: dict[str, Any]) -> dt.datetime:
    """24 hours after the approval, or when the signature it rests on expires, whichever is first."""
    end = _time(a["time"]) + dt.timedelta(hours=APPROVAL_HOURS)
    return min(end, _time(a["until"])) if a.get("until") else end


# ---------------------------------------------------------------- B2
def calibration(runs: list[dict[str, Any]], label: str | None, command: list[str] | None,
                estimate_min: float | None) -> dict[str, Any]:
    """How long matching finished runs took against their own estimates. `runs`: the run ledger's entries."""
    from .runner import tilde

    started, ratios = {}, []
    command = [tilde(a) for a in command] if command else None
    for e in runs:
        if e.get("kind") == "started" and ((label and e.get("label") == label) or (command and e.get("command") == command)):
            started[e.get("run")] = e.get("estimate_min")
        elif e.get("kind") == "outcome" and (said := started.pop(e.get("run"), None)) and e.get("status") == "finished" \
                and isinstance(e.get("actual_min"), (int, float)):
            ratios.append(e["actual_min"] / said)
    out: dict[str, Any] = {"runs": len(ratios), "ratio": None, "adjusted_min": None}
    if len(ratios) >= MIN_RUNS:
        out["ratio"] = round(statistics.median(ratios), 3)
        if estimate_min is not None:
            out["adjusted_min"] = round(estimate_min * statistics.median(ratios), 1)
    return out


def calibration_text(c: dict[str, Any]) -> str:
    if c["ratio"] is None:
        return f"not calibrated: {c['runs']} finished run(s) like this one, {MIN_RUNS} needed"
    return (f"{c['runs']} earlier runs like this took {c['ratio']:.2f} x their estimate"
            + (f": about {duration(c['adjusted_min'])}" if c["adjusted_min"] is not None else ""))


def run_entries(root: Path, cfg: Any) -> list[dict[str, Any]]:
    path = root / _section(cfg).ledger
    if not path.is_file():
        return []
    v = verify(path)
    return [] if v.errors else v.entries  # a ledger that was edited calibrates nothing


def duration(minutes: float | None) -> str:
    if minutes is None:
        return "unknown"
    whole = int(round(minutes))
    return f"{whole // 60} h {whole % 60:02d} min" if whole >= 60 else f"{max(whole, 1) if minutes else 0} min"


# ---------------------------------------------------------------- tonight
def order(items: dict[str, dict[str, Any]], now: dt.datetime) -> list[tuple[dict[str, Any], list[str]]]:
    """The ready entries in the suggested order, each with its reasons."""
    ready = [i for i in items.values() if i["state"] in ("ready", "approved")]
    blocks = {i["id"]: sum(1 for o in items.values() if o["state"] in OPEN and i["id"] in o["after"]) for i in ready}
    ready.sort(key=lambda i: (-blocks[i["id"]], i["added"], i["id"]))
    out = []
    for i in ready:
        days = (now - _time(i["added"])).days
        why = [f"{blocks[i['id']]} other run(s) wait for it"] if blocks[i["id"]] else []
        why.append(f"waiting {days} day(s)" if days else "added today")
        out.append((i, why))
    return out


def plan(ordered: list[dict[str, Any]], permits: dict[str, int], mem_cap_mb: float) -> dict[str, Any]:
    """When each run could start, in order, as soon as its slot and memory are free. Entries on one single-permit slot
    never overlap. Runs without a slot take turns, and a run of unknown time or memory runs alone, unknown times last."""
    def alone(i: dict[str, Any]) -> bool:
        return i["mem_mb"] is None or i["minutes"] is None

    rows: list[dict[str, Any]] = []
    ordered = [i for i in ordered if (i["mem_mb"] or 0) <= mem_cap_mb]  # one that never fits has no start
    for item in sorted(ordered, key=lambda i: i["minutes"] is None):  # stable: the order is kept otherwise
        if any(r["end"] is None for r in rows):  # after a run of unknown length nothing has a known start
            rows.append({"id": item["id"], "start": None, "end": None, "slot": item["slot"], "mem": None, "alone": True})
            continue
        for t in sorted({0.0, *(r["end"] for r in rows)}):
            end = t + (item["minutes"] or 0.0)
            clash = [r for r in rows if r["end"] > t and (r["start"] < end or (item["minutes"] is None))]
            if (alone(item) and clash) or any(r["alone"] for r in clash):
                continue
            points = [t, *(r["start"] for r in clash if r["start"] > t)]
            at = [[r for r in clash if r["start"] <= p < r["end"]] for p in points]
            if any(sum(r["slot"] == item["slot"] for r in now) >= (permits.get(item["slot"], 1) if item["slot"] else 1)
                   or sum(r["mem"] or 0 for r in now) + (item["mem_mb"] or 0) > mem_cap_mb for now in at if now):
                continue
            rows.append({"id": item["id"], "start": t, "end": None if item["minutes"] is None else end,
                         "slot": item["slot"], "mem": item["mem_mb"], "alone": alone(item)})
            break
    known = all(r["end"] is not None for r in rows)
    return {"starts": {r["id"]: r["start"] for r in rows}, "total_min": (max((r["end"] for r in rows), default=0.0) if known else None),
            "together": [[a["id"], b["id"]] for n, a in enumerate(rows) for b in rows[n + 1:]
                         if None not in (a["end"], b["end"]) and a["start"] < b["end"] and b["start"] < a["end"]]}


def memory_cap(cfg: Any) -> float:
    import psutil

    machine = psutil.virtual_memory().total / 2**20 * MEM_SHARE
    limit = _section(cfg).queue_mem_mb
    return min(machine, limit) if limit else machine


def tonight(root: Path, cfg: Any, now: dt.datetime | None = None) -> dict[str, Any]:
    now = now or _now()
    items, runs = fold(read(root, cfg), now), run_entries(root, cfg)
    permits, cap = dict(_section(cfg).slots), memory_cap(cfg)
    rows = []
    for item, why in order(items, now):
        c = calibration(runs, item["label"], item["command"], item["estimate_min"])
        if (item["mem_mb"] or 0) > cap:
            why.append(f"needs {item['mem_mb']:.0f} MB, more than the {cap:.0f} MB allowed: not planned")
        rows.append({**public(item), "reasons": why, "calibration": c, "fits": (item["mem_mb"] or 0) <= cap})
    as_told = plan([{**r, "minutes": r["estimate_min"]} for r in rows], permits, cap)
    usual = plan([{**r, "minutes": r["calibration"]["adjusted_min"] or r["estimate_min"]} for r in rows], permits, cap)
    for r in rows:
        r["start_min"] = as_told["starts"].get(r["id"])
    return {"runs": rows, "together": as_told["together"], "total_min": as_told["total_min"],
            "adjusted_total_min": usual["total_min"] if any(r["calibration"]["ratio"] for r in rows) else None,
            "memory_cap_mb": round(cap), "queue": _section(cfg).queue, "waiting": sum(1 for i in items.values() if i["state"] == "waiting")}


def public(item: dict[str, Any]) -> dict[str, Any]:
    a = item["approval"]
    return {**{k: item[k] for k in (*FIXED, "state", "needs", "after", "waits_for", "added", "run", "actual_min", "note")},
            "approved_until": _until(a).isoformat(timespec="seconds") if a else None}


# ---------------------------------------------------------------- starting one entry
def check_start(root: Path, cfg: Any, ident: str, cmd: list[str], slot: str | None,
                authorization: str | None) -> tuple[dict[str, Any], list[str]]:
    """The entry and the command to run, or QueueError when it may not start."""
    from .runner import tilde

    item = fold(read(root, cfg)).get(ident)
    if item is None:
        raise QueueError(f"no queue entry {ident}")
    if item["state"] != "approved":
        raise QueueError(f"{ident} is {item['state']}, not approved: a person runs `steward runs approve {ident}`"
                         + (f" (it waits for: {', '.join(item['waits_for'])})" if item["waits_for"] else ""))
    a = item["approval"]
    if scripts(root, item) != (a["code"] or {}):
        raise QueueError(f"a script of {ident} changed after it was approved: a person approves it again")
    here = Path.cwd().resolve()
    if here != (root / (item["cwd"] or ".")).resolve():
        raise QueueError(f"{ident} was approved to run in {item['cwd'] or 'the repository folder'}; start it there")
    signature_stands(root, cfg, ident, a)
    if item["command"]:
        if cmd and [tilde(a) for a in cmd] != item["command"]:
            raise QueueError(f"the command is not the one approved for {ident}; leave it out to run the approved one")
        cmd = cmd or [str(Path(a).expanduser()) if a.startswith("~/") else a for a in item["command"]]
    elif not cmd:
        raise QueueError(f"{ident} has a runbook, not a command: give one of its commands after --")
    elif cmd not in runbook_commands(root, item["runbook"]):
        raise QueueError(f"this command is not a line of {item['runbook']}, which is what was approved for {ident}")
    if slot is not None and slot != item["slot"]:
        raise QueueError(f"{ident} was approved for slot {item['slot'] or 'none'}, not {slot}")
    if item["cost"] == "paid":
        from . import authorize as az

        if not authorization or cfg.policy is None:
            raise QueueError(f"{ident} costs money: it also needs --authorization TAG, a signed spend")
        try:
            az.verify(root, cfg, authorization, action="spend", require_pinned=True)
        except az.AuthError as e:
            raise QueueError(f"{ident} costs money, and the signed spend does not verify: {e}") from None
    return item, cmd


def claim(root: Path, cfg: Any, checked: dict[str, Any], run: str) -> None:
    """Use the approval up for this one start, under the ledger's lock, just before the job begins. It must be the very
    approval that was checked: the wait for a slot can be long."""
    ident = checked["id"]

    def decide(entries):
        item = fold(entries).get(ident)
        if item is None or item["state"] != "approved" or item["approval"] != checked["approval"]:
            raise QueueError(f"{ident} is no longer approved as it was when this start was checked")
        signature_stands(root, cfg, ident, item["approval"])
        if scripts(root, item) != (item["approval"]["code"] or {}):
            raise QueueError(f"a script of {ident} changed after it was approved: a person approves it again")
        return "started", {"id": ident, "run": run, "approval": item["approval"]["seq"]}
    ledger(root, cfg).transaction(decide)


# ---------------------------------------------------------------- the command
def add_parser(sub, common, parser_class) -> None:
    p = sub.add_parser("runs", parents=[common], help="the run queue: long runs kept for later, planned and approved")
    q = p.add_subparsers(dest="runs_command", required=True, parser_class=parser_class)
    a = q.add_parser("add", parents=[common], help="keep a run for later; starts nothing")
    a.add_argument("--title", required=True, help="what the run is, in a few words")
    a.add_argument("--task", help="the task it belongs to")
    a.add_argument("--runbook", metavar="FILE", help="how to run it, when it is not one command")
    a.add_argument("--count", type=int, help="how many items it works through")
    a.add_argument("--estimate-min", type=float, metavar="M")
    a.add_argument("--mem", type=float, metavar="MB", help="expected peak memory")
    a.add_argument("--slot", help="the slot it needs, from [run] slots")
    a.add_argument("--cost", choices=COST, default="none", help="none, local (a local model or GPU) or paid")
    a.add_argument("--label", help="the label its runs are recorded under")
    a.add_argument("--needs", action="append", default=[], metavar="TEXT", help="what must be ready first")
    a.add_argument("--after", action="append", default=[], metavar="ID", help="a queue entry that must be done first")
    a.add_argument("cmd", nargs=argparse.REMAINDER, help="-- COMMAND ...")
    ls = q.add_parser("list", parents=[common], help="every entry and its state")
    ls.add_argument("--all", action="store_true", dest="all_runs", help="also the done and dropped ones")
    ls.add_argument("--table", metavar="FILE", help="also write them as a Markdown table, to commit and read")
    add_json_format(ls, "runs list")
    t = q.add_parser("tonight", parents=[common], help="what is ready: an order with reasons, what runs together, the time")
    add_json_format(t, "runs tonight")
    ap = q.add_parser("approve", parents=[common], help="a person approves entries: one start each, within 24 hours")
    ap.add_argument("ids", nargs="+", metavar="ID")
    ap.add_argument("--authorization", metavar="TAG", help=f"a signed {ACTION} instead of a terminal (one entry)")
    rd = q.add_parser("ready", parents=[common], help="what the entry needed is there now")
    rd.add_argument("id")
    d = q.add_parser("done", parents=[common], help="close an entry with its actual time")
    d.add_argument("id")
    d.add_argument("--run", metavar="RUN_ID", help="the recorded run (default: the one started from the queue)")
    d.add_argument("--actual-min", type=float, metavar="M", help="for a run that `steward run` did not record")
    d.add_argument("--note")
    dr = q.add_parser("drop", parents=[common], help="close an entry that will not run")
    dr.add_argument("id")
    dr.add_argument("--reason", required=True)
    e = q.add_parser("estimate", parents=[common], help="your estimate beside what earlier runs like it took")
    e.add_argument("--estimate-min", type=float, metavar="M", required=True)
    e.add_argument("--label")
    e.add_argument("cmd", nargs=argparse.REMAINDER, help="-- COMMAND ...")


def _command(args: argparse.Namespace) -> list[str]:
    if args.cmd and args.cmd[0] != "--":  # else a word before the options would swallow them into the command
        raise QueueError(f"unexpected {args.cmd[0]!r}: put the command after --")
    return args.cmd[1:]


def command(args: argparse.Namespace, config) -> int:
    from .authorize import AuthError

    root, cfg = config(args)
    if cfg is None:
        return EXIT_USAGE
    try:
        return _run(args, root, cfg)
    except AuthError as e:
        print(f"steward: NOT AUTHORIZED: {e.step}: {e.message}", file=sys.stderr)
        return 1
    except QueueError as e:
        print(f"steward: {e}", file=sys.stderr)
        return EXIT_USAGE
    except LedgerError as e:
        print(f"steward: {e}", file=sys.stderr)
        return EXIT_DATAERR


def _run(args: argparse.Namespace, root: Path, cfg: Any) -> int:
    c, sec = args.runs_command, _section(cfg)
    if c == "add":
        return _add(args, root, cfg, sec)
    if c == "estimate":
        cal = calibration(run_entries(root, cfg), args.label, _command(args), args.estimate_min)
        print(f"estimate: {duration(args.estimate_min)}; {calibration_text(cal)}")
        if sec.ask_over_min is not None and max(args.estimate_min, cal["adjusted_min"] or 0) > sec.ask_over_min:
            print(f"over {duration(sec.ask_over_min)} ([run] ask_over_min): ask the person \"now, or later?\"; for later, "
                  "use `steward runs add`")
        return EXIT_OK
    if c == "tonight":
        doc = tonight(root, cfg)
        write_json(args, doc) if wants_json(args) else sys.stdout.write(render_tonight(doc))
        return EXIT_OK
    items = fold(read(root, cfg))
    if c == "list":
        rows = [public(i) for i in items.values() if args.all_runs or i["state"] in OPEN]
        if args.table:
            from .fsutil import safe_write

            safe_write(root, args.table, table([public(i) for i in items.values()]).encode("utf-8"))
        if wants_json(args):
            write_json(args, {"runs": rows, "ask_over_min": sec.ask_over_min})
        else:
            for r in rows:
                print(f"{r['id']}  {r['state']:<8}  {duration(r['estimate_min']):>12}  {r['title']}"
                      + (f"  (waits for: {', '.join(r['waits_for'])})" if r["waits_for"] else ""))
            if not rows:
                print("the run queue is empty")
        return EXIT_OK
    if c == "approve":
        return _approve(args, root, cfg, items)
    if args.id not in items:
        raise QueueError(f"no queue entry {args.id}")

    def close(entries):
        item = fold(entries)[args.id]
        if item["closed"]:
            raise QueueError(f"{args.id} is already {item['closed']}")
        if c == "ready":
            return "ready", {"id": args.id}
        if c == "drop":
            return "dropped", {"id": args.id, "note": args.reason}
        run, actual = args.run or item["run"], args.actual_min
        if run:
            out = next((e for e in run_entries(root, cfg) if e.get("kind") == "outcome" and e.get("run") == run), None)
            if out is None:
                raise QueueError(f"run {run} has no recorded outcome yet")
            if out.get("status") != "finished":
                raise QueueError(f"run {run} {out.get('status')}: approve {args.id} again to repeat it, or drop it")
            actual = out.get("actual_min")
        elif actual is None:
            raise QueueError("name the recorded run with --run, or give --actual-min")
        return "done", {"id": args.id, "run": run, "actual_min": actual, "estimate_min": item["estimate_min"], "note": args.note}
    e = ledger(root, cfg).transaction(close)
    if c == "done":
        print(f"{args.id} done: {duration(e['actual_min'])} (estimate {duration(e['estimate_min'])})")
    else:
        print(f"{args.id} {'dropped' if c == 'drop' else fold(read(root, cfg))[args.id]['state']}")
    return EXIT_OK


def _add(args: argparse.Namespace, root: Path, cfg: Any, sec: Any) -> int:
    from .fsutil import escapes_root
    from .runner import tilde

    cmd = _command(args)
    if bool(cmd) == bool(args.runbook):
        raise QueueError("give either the command after -- or --runbook FILE")
    if args.runbook and (escapes_root(args.runbook) or not (root / args.runbook).is_file()):
        raise QueueError(f"no runbook {args.runbook} in this repository")
    if args.slot and args.slot not in sec.slots:
        raise QueueError(f"unknown slot {args.slot!r}; configured: {', '.join(sorted(sec.slots)) or 'none'}")
    for name in ("estimate_min", "mem", "count"):
        v = getattr(args, name)
        if v is not None and not 0 < v < float("inf"):
            raise QueueError(f"--{name.replace('_', '-')} must be a positive number")

    here = Path.cwd().resolve()
    cwd = here.relative_to(root.resolve()).as_posix() if here.is_relative_to(root.resolve()) else "."
    cwd = None if cwd == "." else cwd

    def decide(entries):
        items = fold(entries)
        for i in args.after:
            if i not in items or items[i]["closed"] == "dropped":
                raise QueueError(f"--after {i}: no such open or done entry")
        ident = f"RUN-{len(items) + 1:03d}"
        return "added", {"id": ident, "title": args.title, "task": args.task, "command": [tilde(a) for a in cmd] or None,
                         "runbook": args.runbook, "count": args.count, "estimate_min": args.estimate_min, "mem_mb": args.mem,
                         "slot": args.slot, "cost": args.cost, "label": args.label, "cwd": cwd, "needs": args.needs, "after": args.after}
    e = ledger(root, cfg).transaction(decide)
    print(f"{e['id']} kept for later: {e['title']} ({duration(e['estimate_min'])}). Nothing was started.")
    return EXIT_OK


def _approve(args: argparse.Namespace, root: Path, cfg: Any, items: dict[str, dict[str, Any]]) -> int:
    from . import rtc

    ids = list(dict.fromkeys(args.ids))
    for i in ids:
        if i not in items:
            raise QueueError(f"no queue entry {i}")
        if items[i]["closed"] or items[i]["waits_for"]:
            raise QueueError(f"{i} is {items[i]['state']}; only a ready entry can be approved")
    code = {i: scripts(root, items[i]) for i in ids}
    shown = {i: digest(items[i], code[i]) for i in ids}
    by, tag, until = "a person at a terminal", None, None
    if args.authorization:
        from . import authorize as az

        if len(ids) != 1:
            raise QueueError("a signature approves one entry: name one ID")
        if cfg.policy is None:
            raise QueueError("a signed approval needs a [policy] table")
        v = az.verify(root, cfg, args.authorization, action=ACTION, expected_object=shown[ids[0]], require_pinned=True)
        by, tag, until = v.principal, args.authorization, v.payload["expires"]
    elif not rtc.is_human():
        for i in ids:
            print(f"{i}: a person approves this, in their own terminal (steward runs approve {i}) or by signing: steward "
                  f"authorize prepare {ACTION} --object {shown[i]} --expires ... --summary ...", file=sys.stderr)
        return EXIT_NOT_APPROVED
    for i in ids:
        r = items[i]
        print(f"{i}  {r['title']}\n  {shlex.join(r['command']) if r['command'] else 'runbook ' + str(r['runbook']) + ' (one of the commands written in it)'}\n"
              f"  in {r['cwd'] or 'the repository folder'}\n  {duration(r['estimate_min'])}, memory {r['mem_mb'] or 'unknown'} MB, slot {r['slot'] or 'none'}, cost: {r['cost']}"
              + (" (a signed spend is still needed)" if r["cost"] == "paid" else "")
              + (f"\n  covers {', '.join(code[i])} as they are now" if code[i] else ""))
    if tag is None:
        try:
            answer = input(f"Approve {len(ids)} run(s), one start each within {APPROVAL_HOURS} hours? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("nothing approved")
            return EXIT_NOT_APPROVED
    else:
        az.consume(root, cfg, v, f"{ACTION} {ids[0]}")
    for i in ids:
        def decide(entries, i=i):
            item = fold(entries)[i]
            if digest(item, code[i]) != shown[i] or item["closed"] or item["waits_for"]:
                raise QueueError(f"{i} changed while you were reading it; look again")
            return "approved", {"id": i, "digest": shown[i], "by": by, "authorization": tag, "code": code[i], "until": until}
        ledger(root, cfg).transaction(decide)
        print(f"{i} approved: steward run --queue {i}")
    return EXIT_OK


def render_tonight(doc: dict[str, Any]) -> str:
    if not doc["runs"]:
        return "Nothing is ready to run tonight" + (f"; {doc['waiting']} entry(ies) wait for something" if doc["waiting"] else "") + ".\n"
    out = [f"Ready to run ({len(doc['runs'])}), in the suggested order:"]
    for n, r in enumerate(doc["runs"], 1):
        start = "not planned" if not r["fits"] else "no known start" if r["start_min"] is None else f"start +{duration(r['start_min'])}" if r["start_min"] else "start now"
        out.append(f"{n}. {r['id']}  {r['title']}  [{r['state']}]")
        out.append(f"   {duration(r['estimate_min'])}, {start}, slot {r['slot'] or 'none'}, cost {r['cost']}; {'; '.join(r['reasons'])}")
        out.append(f"   {calibration_text(r['calibration'])}")
    for a, b in doc["together"]:
        out.append(f"Can run together: {a} and {b}")
    out.append(f"Total time: {duration(doc['total_min'])}"
               + (f" by the estimates, about {duration(doc['adjusted_total_min'])} by earlier runs" if doc["adjusted_total_min"] is not None else ""))
    if doc["waiting"]:
        out.append(f"{doc['waiting']} more wait for something (steward runs list)")
    out.append("To approve: steward runs approve ID ...")
    return "\n".join(out) + "\n"


def table(rows: list[dict[str, Any]]) -> str:
    def cell(v: Any) -> str:
        return str(v if v not in (None, "") else "–").replace("|", "\\|").replace("\n", " ")
    lines = ["# Run queue", "", "Written by `steward runs list --table`. The ledger is the record.", "",
             "| ID | Run | State | Estimate | Actual | Slot | Cost | Waits for |", "|---|---|---|---|---|---|---|---|"]
    lines += ["| " + " | ".join(map(cell, (r["id"], r["title"], r["state"], duration(r["estimate_min"]),
                                            duration(r["actual_min"]) if r["actual_min"] is not None else None, r["slot"], r["cost"],
                                            ", ".join(r["waits_for"])))) + " |" for r in rows]
    return "\n".join(lines) + "\n"
