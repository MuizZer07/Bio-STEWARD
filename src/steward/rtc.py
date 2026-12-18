"""Resource Traffic Control (RTC, 1.3; DESIGN_rtc_1.3): who holds the machine's run slots, who is holding for one, the
notices that close a worker (NOTAMs, the blackouts), a ground stop on new jobs, and traffic advisories between the
parallel tasks of a sprint.

Slots stay what they were (`runner.Slot`: one `flock` per permit). This module adds what a person needs to see them:
- a **holder record** `NAME.I.holder.json` beside each held permit, written by the holder;
- a **ticket** `NAME.queue/*.ticket` per waiting job, `flock`-held by its waiter for the whole wait, so the queue is
  first come, first served and a dead waiter's ticket can be told apart (a free ticket lock means its waiter is gone).

Status never takes a permit's lock: a probe would hold it for an instant and make a concurrent run without `--wait`
fail. Liveness of a holder is read from its pid and start time, as `session end` does.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import re
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

HOLDER_VERSION = "steward.rtc_holder/1"
STATUS_SCHEMA = "steward.rtc_status/0.1"
LOG = "rtc.jsonl"
NAME = "resource-traffic-control"
SCOPE = "local-user-machine"
EXIT_GROUND_STOP = 75  # the slot and coworker refusal code: try again later
_PERMIT = re.compile(r"(?P<name>[A-Za-z0-9_.-]+)\.(?P<i>\d+)\.lock\Z")
_TICKET = re.compile(r"(?P<t>\d{19,})-(?P<pid>\d+)-[0-9a-f]{8}\.ticket\Z")


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _alive(pid: Any, created: Any) -> bool:
    """The process with this pid is the one that wrote the record (same start time)."""
    import psutil

    if not isinstance(pid, int) or not isinstance(created, (int, float)):
        return False
    try:
        return abs(psutil.Process(pid).create_time() - created) < 0.01
    except (psutil.Error, OSError):
        return False


def _write_json(path: Path, doc: dict) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, json.dumps(doc, sort_keys=True).encode())
    finally:
        os.close(fd)
    os.replace(tmp, path)


def _read_json(path: Path) -> dict | None:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


# --- holder records -----------------------------------------------------------------------------------------------

def holder_path(directory: Path, name: str, permit: int) -> Path:
    return directory / f"{name}.{permit}.holder.json"


def write_holder(directory: Path, name: str, permit: int, info: dict[str, Any]) -> None:
    """Called by the holder right after it took the permit's lock. Never fails the run: a holder record is display."""
    import psutil

    try:
        created = psutil.Process().create_time()
    except psutil.Error:
        created = None
    doc = {"version": HOLDER_VERSION, "slot": name, "permit": permit, "pid": os.getpid(), "pid_created": created,
           "since": _now().isoformat(timespec="seconds"), **{k: v for k, v in info.items() if v is not None}}
    try:
        _write_json(holder_path(directory, name, permit), doc)
    except OSError:
        pass


def note_holder(directory: Path, name: str, permit: int, **fields: Any) -> None:
    """Add fields (the run ID once it is known) to this process's own holder record."""
    p = holder_path(directory, name, permit)
    doc = _read_json(p)
    if doc is None or doc.get("pid") != os.getpid():
        return
    doc.update({k: v for k, v in fields.items() if v is not None})
    try:
        _write_json(p, doc)
    except OSError:
        pass


def drop_holder(directory: Path, name: str, permit: int) -> None:
    """Called by the holder before it unlocks: the record goes first, so a record never outlives a live lock's owner
    by more than the unlock."""
    p = holder_path(directory, name, permit)
    doc = _read_json(p)
    if doc is not None and doc.get("pid") == os.getpid():
        try:
            p.unlink()
        except OSError:
            pass


# --- the holding queue ----------------------------------------------------------------------------------------------

def queue_dir(directory: Path, name: str) -> Path:
    return directory / f"{name}.queue"


class Ticket:
    """A waiting job's place in line: a file locked by its waiter from before it is visible until it is removed."""

    def __init__(self, directory: Path, name: str):
        q = queue_dir(directory, name)
        q.mkdir(parents=True, exist_ok=True)
        final = q / f"{time.time_ns():020d}-{os.getpid()}-{uuid.uuid4().hex[:8]}.ticket"
        tmp = q / f".{final.name}.tmp"
        self.fd = os.open(tmp, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        fcntl.flock(self.fd, fcntl.LOCK_EX)  # locked before it has its visible name: never mistaken for a dead one
        os.replace(tmp, final)
        self.path = final

    def position(self) -> int:
        """1 for the head of the line."""
        live = live_tickets(self.path.parent.parent, self.path.parent.name.removesuffix(".queue"), mine=self.path)
        return next((i for i, p in enumerate(live, 1) if p == self.path), len(live) + 1)

    def remove(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass
        try:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
            os.close(self.fd)
        except OSError:
            pass


def live_tickets(directory: Path, name: str, mine: Path | None = None) -> list[Path]:
    """The waiting tickets in arrival order; a ticket whose lock is free belongs to a waiter that is gone and is
    removed (whoever finds it)."""
    q = queue_dir(directory, name)
    try:
        names = sorted(n for n in os.listdir(q) if _TICKET.fullmatch(n))
    except OSError:
        return []
    out = []
    for n in names:
        p = q / n
        if p == mine:
            out.append(p)
            continue
        try:
            fd = os.open(p, os.O_RDONLY)
        except OSError:
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            out.append(p)  # its waiter holds it
        else:
            try:
                p.unlink()
            except OSError:
                pass
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)
    return out


def _ticket_info(p: Path) -> dict[str, Any]:
    m = _TICKET.fullmatch(p.name)
    since = dt.datetime.fromtimestamp(int(m["t"]) / 1e9, dt.timezone.utc).isoformat(timespec="seconds") if m else None
    return {"pid": int(m["pid"]) if m else None, "since": since}


# --- the ground stop and release record (machine-wide, owner-only) -------------------------------------------------

MARKER = "rtc.initialized"


class _Marked:
    """The RTC ledger with an initialization marker holding the last entry's hash (as the blackouts record has): a
    removed, truncated or replaced ledger fails closed instead of silently lifting a ground stop."""

    def __init__(self, led, dfd: int):
        self.led, self.dfd = led, dfd

    def _marker(self) -> bytes | None:
        from . import blackouts as bo

        return bo._read(self.led, self.dfd, MARKER)

    def read_checked(self):
        from . import blackouts as bo
        from .ledger import LedgerError, verify_bytes

        data, marker = bo._read(self.led, self.dfd, LOG), self._marker()
        v = verify_bytes(data or b"")
        if data is not None or marker is not None:
            if (v.errors or v.torn_tail or len(v.entries) < 2 or v.entries[0].get("ledger") != NAME
                    or marker != (v.entries[-1]["hash"] + "\n").encode()):
                raise LedgerError(f"{LOG} or {MARKER} is missing, incomplete or damaged; restore both together "
                                  "from a known-good backup")
        return v

    def transaction(self, decide):
        from .fsutil import write_all

        entries = self.read_checked().entries
        kind, body = decide(entries)
        fd = self.led._open(self.dfd, LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
        try:
            event = self.led._add(fd, entries, kind, body)
        finally:
            os.close(fd)
        mfd = self.led._open(self.dfd, MARKER, os.O_RDWR | os.O_CREAT)
        try:
            os.ftruncate(mfd, 0)
            write_all(mfd, (event["hash"] + "\n").encode())
            os.fsync(mfd)
        finally:
            os.close(mfd)
        os.fsync(self.dfd)
        return event

    def append(self, kind: str, body: dict):
        return self.transaction(lambda entries: (kind, body))


@contextmanager
def _ledger(*, create: bool):
    """The RTC ledger in the blackouts' private state directory (same safety rules: owner-only, no links). Writers and
    readers serialize on the directory lock."""
    from . import blackouts as bo

    path = bo._directory()
    with bo._locked(path, create=create) as dfd:
        yield (_Marked(bo._PrivateLedger(path / LOG, NAME, SCOPE), dfd) if dfd is not None else None)


def _fold(entries: list[dict]) -> dict | None:
    stop = None
    for e in entries[1:]:
        if e.get("kind") == "ground_stop":
            stop = e
        elif e.get("kind") == "resume" and stop is not None and e.get("id") == stop.get("id"):
            stop = None
    return stop


def ground_stop() -> dict | None:
    """The active ground stop, or None. A store that cannot be read is reported by `rtc status`, not here."""
    from .ledger import LedgerError

    from . import blackouts as bo

    try:
        with _ledger(create=False) as led:
            if led is None:
                return None
            v = led.read_checked()  # a damaged record raises: new runs are refused (fail closed)
    except (OSError, bo.UnsafeDirectory):
        return None  # no usable state directory: no ground stop can have been recorded through it
    except LedgerError as e:
        if "local state directory" in str(e):  # the directory itself is unusable, not the record
            return None
        raise
    stop = _fold(v.entries)
    return None if stop is None else {"id": stop["id"], "since": stop["time"], "reason": stop["reason"]}


def describe_stop(stop: dict) -> str:
    return (f"ground stop since {stop['since'][:16].replace('T', ' ')} UTC (reason: {stop['reason']}): no new job "
            f"starts on this machine until a person runs `steward rtc resume --reason TEXT` (ID {stop['id']})")


def refuse_if_ground_stop() -> str | None:
    """The refusal text when a ground stop is active (new departures only; running jobs continue)."""
    from .ledger import LedgerError

    try:
        stop = ground_stop()
    except LedgerError as e:
        return f"refused: {e}"
    return describe_stop(stop) if stop else None


def _reason(text: str) -> str:
    from . import blackouts as bo

    return bo._reason(text)


def set_ground_stop(reason: str) -> dict:
    reason = _reason(reason)
    with _ledger(create=True) as led:
        def decide(entries):
            if (stop := _fold(entries)) is not None:
                raise ValueError(f"a ground stop is already active (ID {stop['id']})")
            return "ground_stop", {"id": uuid.uuid4().hex, "reason": reason, "actor": "local-operator"}
        e = led.transaction(decide)
    return {"id": e["id"], "since": e["time"], "reason": e["reason"]}


def lift_ground_stop(ident: str | None, reason: str) -> str:
    reason = _reason(reason)
    with _ledger(create=False) as led:
        if led is None:
            raise ValueError("no ground stop is active")

        def decide(entries):
            stop = _fold(entries)
            if stop is None:
                raise ValueError("no ground stop is active")
            if ident is not None and stop["id"] != ident:
                raise ValueError(f"the active ground stop has ID {stop['id']}, not {ident}")
            return "resume", {"id": stop["id"], "reason": reason, "actor": "local-operator"}
        return led.transaction(decide)["id"]


def record_release(body: dict) -> None:
    with _ledger(create=True) as led:
        led.append("release", body)


# --- status ---------------------------------------------------------------------------------------------------------

def _run_section(cfg: Any):
    from .models import RunSection

    return getattr(cfg, "run", None) or RunSection()


def airspace(root: Path, configured: str | None) -> tuple[Path, str, str]:
    """(directory, scope, spec) exactly as `runner.Slot` chooses them."""
    from .runner import Slot

    s = Slot(root, "_", 1, configured)
    return s.dir, s.scope, s.spec


def _slot_names(directory: Path, configured: dict[str, int]) -> dict[str, int]:
    names = dict(configured)
    try:
        listing = os.listdir(directory)
    except OSError:
        listing = []
    for n in listing:
        if (m := _PERMIT.fullmatch(n)) and m["name"] not in configured:
            names[m["name"]] = max(names.get(m["name"], 0), int(m["i"]) + 1)
        elif n.endswith(".queue") and n[:-6] not in names:
            names[n[:-6]] = 0
    return names


def expected_starts(cleared: list[dict], permits: int, waiting: int, now: dt.datetime,
                    unknown_busy: int = 0) -> list[str | None]:
    """N3: the k-th holding job's expected start is the k-th earliest expected free time of a permit (holders' since +
    their estimate); a holder without an estimate makes the later positions unknown. Never a promise."""
    free_at: list[dt.datetime | None] = []
    for h in cleared:
        est, since = h.get("estimate_min"), h.get("since")
        if isinstance(est, (int, float)) and since:
            free_at.append(max(now, dt.datetime.fromisoformat(since) + dt.timedelta(minutes=est)))
        else:
            free_at.append(None)
    free_at += [None] * unknown_busy + [now] * max(0, permits - len(cleared) - unknown_busy)
    known = sorted(t for t in free_at if t is not None)
    unknown = len(free_at) - len(known)
    out: list[str | None] = []
    queue = list(known)
    for _ in range(waiting):
        if not queue or (unknown and len(out) >= len(known)):
            out.append(None)
            continue
        t = queue.pop(0)
        out.append(t.isoformat(timespec="minutes"))
        # the job that starts at t frees its permit later by an unknown amount
    return out


def status(root: Path, cfg: Any, now: dt.datetime | None = None) -> dict[str, Any]:
    from . import blackouts as bo
    from .ledger import LedgerError

    now = now or _now()
    rc = _run_section(cfg)
    directory, scope, spec = airspace(root, rc.slots_dir)
    slots = []
    for name, permits in sorted(_slot_names(directory, dict(rc.slots)).items()):
        cleared, stale = [], []
        for i in range(max(permits, 1)):
            doc = _read_json(holder_path(directory, name, i))
            if doc is None:
                continue
            row = {k: doc.get(k) for k in ("permit", "project", "run", "label", "pid", "since", "estimate_min")}
            (cleared if _alive(doc.get("pid"), doc.get("pid_created")) else stale).append(row)
        waiting = [_ticket_info(p) for p in live_tickets(directory, name)]
        # a queued job waits only while every permit is held: permits held without a record are a run from before
        # 1.3 (or one that could not write its record); status never probes a lock to find out more
        unknown = max(0, permits - len(cleared)) if waiting else 0
        starts = expected_starts(cleared, permits, len(waiting), now, unknown)
        holding = [{"position": i, **w, "expected_start": starts[i - 1]} for i, w in enumerate(waiting, 1)]
        slots.append({"name": name, "permits": permits, "cleared": cleared, "unknown_busy": unknown, "stale": stale,
                      "holding": holding})
    notams, problems = [], []
    try:
        for agent, row in bo.snapshot(now).items():
            notams.append({"agent": agent, "until": row["expires"], "reason": row["reason"], "state": row["state"]})
    except bo.StoreError as e:
        problems.append(str(e).split(". ")[0])
    try:
        stop = ground_stop()
    except LedgerError as e:
        stop, problems = None, [*problems, str(e)]
    return {"airspace": {"scope": scope, "dir": spec}, "slots": slots, "notams": notams, "ground_stop": stop,
            "advisories": advisories(root), "problems": problems}


def _hhmm(instant: str | None) -> str:
    if not instant:
        return "unknown"
    return dt.datetime.fromisoformat(instant).astimezone().strftime("%H:%M")


def render(doc: dict[str, Any]) -> str:
    """UX round (Antigravity, 2026-12-07): the aviation words are always paired with plain ones, because bare "cleared"
    reads as "freed" and bare "holding" as "owns the lock"."""
    where = "shared machine" if doc["airspace"]["scope"] == "shared" else "this repository"
    lines = [f"RTC (Resource Traffic Control) · airspace: {where} ({doc['airspace']['dir']})"]
    if (stop := doc["ground_stop"]) is not None:
        lines.append("GROUND STOP (new runs paused, machine-wide; running jobs continue): " + describe_stop(stop))
    for s in doc["slots"]:
        head = f"{s['name']}  {len(s['cleared']) + s['unknown_busy']}/{s['permits']} busy"
        if s["holding"]:
            head += f" · {len(s['holding'])} queued"
        lines.append(head)
        for h in s["cleared"]:
            what = f"run {h['run']}" if h.get("run") else (h.get("label") or f"pid {h['pid']}")
            est = f" (~{h['estimate_min']:g} min)" if isinstance(h.get("estimate_min"), (int, float)) else ""
            lines.append(f"  {s['name']}.{h['permit']}  cleared (running)  {h.get('project') or '?'}  {what}  "
                         f"since {_hhmm(h.get('since'))}{est}")
        if s["unknown_busy"]:
            lines.append(f"  {s['unknown_busy']} busy (holder unknown: a run from before 1.3)")
        for h in s["holding"]:
            start = f"expected start ~{_hhmm(h['expected_start'])}" if h["expected_start"] else "expected start unknown"
            lines.append(f"  #{h['position']}  holding (queued)  pid {h['pid']}  {start}")
        for h in s["stale"]:
            lines.append(f"  {s['name']}.{h['permit']}  stale (holder gone; free)")
    for n in doc["notams"]:
        lines.append(f"NOTAM (blackout)  {n['agent']} closed until {n['until'][:16].replace('T', ' ')} ({n['reason']})")
    for a in doc["advisories"]:
        lines.append(f"traffic advisory (file overlap): {a['sprint']} {a['tasks'][0]} and {a['tasks'][1]} both change "
                     f"{len(a['files'])} file(s) ({', '.join(a['files'][:3])}{', …' if len(a['files']) > 3 else ''})")
    for p in doc["problems"]:
        lines.append(f"unavailable: {p}")
    if len(lines) == 1:
        lines.append("no slots configured ([run] slots)")
    return "\n".join(lines) + "\n"


# --- traffic advisories (N1) ----------------------------------------------------------------------------------------

def advisories(root: Path) -> list[dict[str, Any]]:
    """Pairs of tasks of one open sprint, each running or in review, whose changed files overlap. Advice, not a gate."""
    from . import sprint as sp
    from .fsutil import git_run

    out: list[dict[str, Any]] = []
    sdir = root / sp.DIR
    try:
        files = sorted(p for p in sdir.glob("*.toml") if p.is_file())
    except OSError:
        return out
    for f in files:
        try:
            sf = sp.load(root, f.stem)
            evs = sp.events(root, sf.sprint.id)
            st = sp.states(sf, evs)
        except Exception:  # an unreadable sprint is `sprint status`'s to report, not ours
            continue
        if sp.closed(evs, st) is not None:
            continue
        touched: dict[str, set[str]] = {}
        for tid in sp.order(sf):
            s = st[tid]
            if s["state"] not in (*sp.BUSY, "review"):
                continue
            changed = set(sp.changed_files(root, sp._start_of(root, sf, s), s.get("branch")))
            wt = sp.worktree_dir(root, sf, tid)
            if s["state"] in sp.BUSY and wt.is_dir():
                r = git_run(wt, "status", "--porcelain", "--untracked-files=all", text=True)
                if r.returncode == 0:
                    changed |= {ln[3:].split(" -> ")[-1] for ln in r.stdout.splitlines() if len(ln) > 3}
            touched[tid] = changed
        ids = list(touched)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                common = sorted(touched[a] & touched[b])
                if common:
                    out.append({"sprint": sf.sprint.id, "tasks": [a, b], "files": common})
    return out


# --- release --------------------------------------------------------------------------------------------------------

def release(root: Path, cfg: Any, target: str, reason: str, *, human: bool, confirm=None) -> tuple[int, list[str]]:
    """Clear stale records of slot NAME (or one permit NAME.I). A live holder is a person's to release, and releasing it
    means stopping its run: another process's lock cannot be dropped, and removing the lock file would make two
    holders."""
    reason = _reason(reason)
    name, _, permit_s = target.partition(".") if re.fullmatch(r".+\.\d+", target) else (target, "", "")
    rc = _run_section(cfg)
    directory, _, _ = airspace(root, rc.slots_dir)
    permits = _slot_names(directory, dict(rc.slots)).get(name)
    if permits is None:
        return 64, [f"steward: unknown slot {name!r}"]
    which = [int(permit_s)] if permit_s else list(range(max(permits, 1)))
    msgs, code = [], 0
    for i in which:
        p = holder_path(directory, name, i)
        doc = _read_json(p)
        if doc is None:
            continue
        if not _alive(doc.get("pid"), doc.get("pid_created")):
            p.unlink(missing_ok=True)
            msgs.append(f"{name}.{i}: cleared a stale record (its holder had ended; the permit was already free)")
            record_release({"slot": name, "permit": i, "run": doc.get("run"), "reason": reason, "outcome": "stale"})
            continue
        what = f"{name}.{i} (pid {doc['pid']}, {doc.get('project') or '?'}, run {doc.get('run') or '?'})"
        if not human:
            code = 77
            msgs.append(f"steward: refused: {what} is held by a running job; only a person at a terminal releases it")
            continue
        if not permit_s:
            code = 64
            msgs.append(f"steward: {what} is running; name the permit ({name}.{i}) to stop it")
            continue
        if confirm is None or not confirm(f"Stop the running job {what}? Releasing a live slot stops its run. [y/N] "):
            code = 1
            msgs.append(f"{what}: not stopped")
            continue
        outcome = _stop_holder(root, doc)
        record_release({"slot": name, "permit": i, "run": doc.get("run"), "reason": reason, "outcome": outcome})
        msgs.append(f"{what}: {outcome}")
        if outcome != "stopped":
            code = 1
    live_tickets(directory, name)  # removes a gone waiter's ticket
    return code, msgs or [f"{target}: nothing to release"]


def _stop_holder(root: Path, doc: dict) -> str:
    """Stop the holder's run with `session end`'s checks (K1, R3): the run's ownership lock in this repository is held,
    its recorded process is the holder record's (pid and start time), is steward's `run`, and holds that lock itself.
    The holder record alone (writable by any process of this account) is never enough to signal anything."""
    from . import session
    from .fsutil import held_owner_locks

    run = doc.get("run")
    if not run:
        return f"not stopped: no run ID recorded; stop pid {doc['pid']} yourself"
    rec = next((r for n, r in held_owner_locks(root) if n == f"run-{run}"), None)
    if rec is None:
        return f"not stopped: run {run} is not a running run of this repository; stop it there (pid {doc['pid']})"
    if rec.get("pid") != doc.get("pid") or not _same_time(rec.get("created"), doc.get("pid_created")):
        return f"not stopped: the slot record and run {run}'s ownership lock name different processes"
    p = session._ours(rec.get("pid"), rec.get("created"), ("steward", "run"))
    if p is None:
        return f"not stopped: pid {doc['pid']} is not the recorded run"
    held = session._holds(p, rec.get("_lock", (-1, -1)))
    if held is not True:
        return ("not stopped: " + ("it does not hold its ownership lock" if held is False else
                "the system does not show whether it holds its ownership lock") + f"; stop pid {doc['pid']} yourself")
    return "stopped" if session._stop(p, grace=15.0) else f"could not stop pid {doc['pid']}; stop it yourself"


def _same_time(a: Any, b: Any) -> bool:
    try:
        return abs(float(a) - float(b)) < 0.01
    except (TypeError, ValueError):
        return False


def is_human() -> bool:
    return sys.stdin.isatty()
