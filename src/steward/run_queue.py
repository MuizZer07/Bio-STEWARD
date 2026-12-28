"""The run queue (1.4.0, B1) and calibrated estimates (B2): long runs kept for later, planned and approved.

An agent adds a run instead of starting it. A person approves named entries, at a terminal or with a signature. An
approval covers one start of exactly what was approved, for 24 hours. Nothing here starts by itself: an agent or a person
runs `steward run --queue ID`. The queue is an append-only, hash-chained ledger; its state is folded from the entries."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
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
    with their hashes now. Files that a program finds by itself (python -m, imports) are not seen here. For a run on Colab:
    every file it takes along."""
    from .runner import sha_file, tilde

    if item.get("remote"):
        from . import remote

        return remote.hashes(root, item)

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


def signature_stands(root: Path, cfg: Any, items: dict[str, dict[str, Any]], ident: str, unread: list[str] | None = None) -> None:
    """Everything the signature behind an approval must say, read again from the signed tag at each start: the queue file can be
    written by hand, so nothing it says about a signature is believed. QueueError when the signature does not cover this run."""
    approval = items[ident]["approval"]
    if not approval["authorization"]:
        return
    from . import authorize as az
    from . import remote

    try:
        record = az.verify_record(root, cfg, approval["authorization"])
        trust, base, _ = az._verification_signers(root, cfg, require_pinned=True)
        left = _time(record["expires"]) - _now()
        if left <= dt.timedelta(0):
            raise az.AuthError("expires", "expired")
        if record["action"] != ACTION:
            raise az.AuthError("action", f"it is for {record['action']}")
        if record["nonce"] in az.revoked_nonces(root, cfg, trust, base):
            raise az.AuthError("revoked", "revoked")
        together = approval.get("signed")
        if together is None:  # the 1.6.0 form: one run on this computer, with a free text
            if record["scope"] != "-" or items[ident]["remote"] or record["object"] != approval["digest"]:
                raise az.AuthError("object", "it is for another run")
            return
        ids = signed_ids(record["scope"])
        if not isinstance(together, dict) or sorted(together) != sorted(ids) or ident not in ids or any(i not in items for i in ids):
            raise az.AuthError("object", "it is for other runs")
        digests = {i: digest(items[i], together[i]["code"]) for i in ids}
        text = {i: _entry_text(items[i], together[i]["code"], together[i]["unread"]) for i in ids}
        if digests[ident] != approval["digest"] or (unread is not None and unread != together[ident]["unread"]):
            raise az.AuthError("object", "the run is not as it was signed")
        _signed_as_written(record, digests, items, ids, text)
        if len(ids) > 1 and any(remote.needs_signature(items[i]) for i in ids):
            raise az.AuthError("object", "this run needs a signature of its own")
    except az.AuthError as e:
        raise QueueError(f"the signature that approved {ident} no longer counts: {e.message}") from None
    except (KeyError, TypeError, ValueError, AttributeError):
        raise QueueError(f"the signature that approved {ident} no longer counts: the queue does not say what was signed") from None


def _signed_as_written(record: dict[str, str], digests: dict[str, str], items, ids: list[str], text: dict[str, str]) -> None:
    """The person read exactly what Steward writes for these runs, and nothing longer or wider was signed."""
    from .authorize import AuthError

    if record["object"] != signed_object(digests):
        raise AuthError("object", "the object changed since it was approved")
    if (record["scope"], record["summary"]) != _request_text(items, ids, text) or record["budget"] != "none":
        raise AuthError("object", "the signed text is not the one Steward writes for this")
    if _time(record["expires"]) - _now() > dt.timedelta(hours=APPROVAL_HOURS, minutes=5):
        raise AuthError("expires", f"it is valid for longer than {APPROVAL_HOURS} hours")


def _can_record(cfg: Any) -> None:
    """Said before a signature is asked for or used, not after: a signed start needs a record in the person's own folder."""
    import os

    from . import authorize as az

    folder = az.owner_consumed_file(cfg.steward.repo_id).parent
    there = next((p for p in (folder, *folder.parents) if p.exists()), folder)
    if not (there.is_dir() and os.access(there, os.W_OK | os.X_OK)):
        raise QueueError(f"this run starts only when its use can be recorded in {folder}, and this program may not write there "
                         "(a sandbox?): ask from a terminal outside it")


def _nonce(approval: dict[str, Any]) -> str:
    """An approval given at a terminal has no tag; its own time and digest name it."""
    return (approval["authorization"].rsplit("/", 1)[-1] if approval["authorization"] else
            "terminal-" + hashlib.sha256(f"{approval['time']} {approval['digest']}".encode()).hexdigest()[:32])


def start_recorded(cfg: Any, ident: str, approval: dict[str, Any], run: str) -> bool:
    """Does the owner's own record, outside the project, say that this approval started this run?"""
    from . import authorize as az
    from .ledger import verify

    path = az.owner_consumed_file(cfg.steward.repo_id)
    try:
        mine = [e for e in verify(path.with_name("runs-" + path.name)).entries if (e.get("nonce"), e.get("id"), e.get("run")) == (_nonce(approval), ident, run)]
    except (OSError, ValueError, LedgerError):
        return False
    return bool(mine) and mine[-1].get("kind") == "started"


def _use_once(cfg: Any, ident: str, approval: dict[str, Any], run: str, returned: bool = False) -> None:
    """Record the start outside every checkout: an older copy of the queue, or a second checkout, does not start it again."""
    from . import authorize as az

    path, nonce = az.owner_consumed_file(cfg.steward.repo_id), _nonce(approval)

    def decide(entries):
        mine = [e for e in entries if e.get("nonce") == nonce and e.get("id") == ident]
        back = {e.get("run") for e in mine if e.get("kind") == "returned"}
        open_ = [e.get("run") for e in mine if e.get("kind") == "started" and e.get("run") not in back]
        if returned:
            if open_ != [run]:
                raise QueueError(f"no start of {ident} by {run} is recorded")
            return "returned", {"nonce": nonce, "id": ident, "run": run}
        if open_ or run in back:
            raise QueueError(f"this {'signature' if approval['authorization'] else 'approval'} already started {ident} once")
        return "started", {"nonce": nonce, "id": ident, "run": run}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        Ledger(path.with_name("runs-" + path.name), "run-starts", cfg.steward.repo_id).transaction(decide)
    except (OSError, LedgerError) as e:
        raise QueueError(f"this run starts only when its use can be recorded in {path.parent}: {e}") from None


def still_approved(root: Path, cfg: Any, item: dict[str, Any], later: bool = False) -> None:
    """Before each request for a machine, and before the second choice: QueueError when the approval no longer stands, a ground stop is on, or the project's
    settings as they are now would refuse the run. `later`: for a further machine of a run that is under way, whose files were stored when it began; the
    project may have changed since."""
    from . import remote, rtc
    from .models import load_config

    if refusal := rtc.refuse_if_ground_stop():
        raise QueueError(refusal)
    try:
        cfg = load_config(root)
    except Exception as e:  # noqa: BLE001 - settings that cannot be read allow nothing
        raise QueueError(f"steward.toml cannot be read ({type(e).__name__})") from None
    if later:
        remote.allowed(cfg, item)
    else:
        remote.check(root, cfg, item)
    items = fold(read(root, cfg))
    now = items.get(item["id"])
    if now is None or now["closed"]:
        raise QueueError(f"{item['id']} was dropped meanwhile")
    if _now() >= _until(item["approval"]):
        raise QueueError(f"the approval of {item['id']} has ended")
    signature_stands(root, cfg, {**items, item["id"]: {**now, "approval": item["approval"]}}, item["id"])


def hand_back(root: Path, cfg: Any, item: dict[str, Any], run: str) -> bool:
    """This start rented nothing and ran nothing: the approval counts again, until its own end."""
    a = item["approval"]
    if _now() >= _until(a):
        return False
    try:
        if a["authorization"] or item["remote"]:
            _use_once(cfg, item["id"], a, run, returned=True)

        def decide(entries):
            now = fold(entries).get(item["id"])
            if now is None or now["closed"] or now["run"] != run or now["approval"]:
                raise QueueError(f"{item['id']} is not waiting for {run}")
            return "returned", {"id": item["id"], "run": run}
        ledger(root, cfg).transaction(decide)
    except (QueueError, LedgerError) as e:
        print(f"steward: the approval of {item['id']} is used up: {e}", file=sys.stderr)
        return False
    return True


def signed_object(digests: dict[str, str]) -> str:
    """What one signature covers: the digest of its one run, or a digest over all its runs (1.7.0)."""
    if len(digests) == 1:
        return next(iter(digests.values()))
    return "sha256:" + hashlib.sha256(json.dumps({"runs": digests}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def digest(item: dict[str, Any], code: dict[str, str | None] | None) -> str:
    """What an approval covers: everything about the run except what it waits for, and the scripts as they are."""
    body = {**{k: item.get(k) for k in FIXED}, "code": code or {}}
    if item.get("remote"):  # 1.7.0: only when set, so that earlier approvals stay as they are
        body["remote"] = item["remote"]
    return "sha256:" + hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def fold(entries: list[dict[str, Any]], now: dt.datetime | None = None) -> dict[str, dict[str, Any]]:
    """id -> the entry with its state: waiting, ready, approved, started, done or dropped."""
    now = now or _now()
    items: dict[str, dict[str, Any]] = {}
    used: set[tuple[str, str]] = set()  # one signature, one start of each run it names, whatever the ledger says later
    for e in entries:
        kind, item = e.get("kind"), items.get(str(e.get("id")))
        if kind == "added" and item is None:
            items[e["id"]] = {**{k: e.get(k) for k in FIXED}, "needs": list(e.get("needs") or []),
                              "after": list(e.get("after") or []), "added": e["time"], "approval": None, "run": None, "last": None,
                              "closed": None, "actual_min": None, "note": None, "remote": e.get("remote")}
        elif item is None or item["closed"]:
            continue
        elif kind == "ready":
            item["needs"] = []
        elif kind == "approved" and e.get("authorization") and (e["authorization"], item["id"]) in used:
            continue
        elif kind == "approved":
            item["approval"] = {k: e.get(k) for k in ("time", "by", "authorization", "digest", "seq", "code", "until", "signed")}
        elif kind == "started":
            if item["approval"] and item["approval"]["authorization"]:
                used.add((item["approval"]["authorization"], item["id"]))
            item["last"], item["run"], item["approval"] = item["approval"], e.get("run"), None  # one start uses the approval up
        elif kind == "returned" and item["run"] and item["run"] == e.get("run") and item["last"]:
            # 1.7.0: that start rented nothing and ran nothing; for a signed run the owner's own record must say the same (_use_once)
            used.discard((item["last"]["authorization"], item["id"]))
            item["approval"], item["run"], item["last"] = item["last"], None, None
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
def place(remote: dict[str, Any] | None) -> str:
    """Where a run works. Times of one place say nothing about another: the same job took 13 times longer on a small rented machine."""
    return f"{remote['machine']}{' high-mem' if remote.get('high_mem') else ''}" if remote else "here"


def worked_at(outcome: dict[str, Any]) -> str:
    """Where a run that ended did its work: a second choice can be another place than the one asked for first."""
    r = outcome.get("remote")
    if not isinstance(r, dict):
        return "here"
    return place({"machine": r.get("asked"), "high_mem": ((r.get("machine") or {}).get("shape") == "High-RAM")})


def calibration(runs: list[dict[str, Any]], label: str | None, command: list[str] | None,
                estimate_min: float | None, where: str = "here") -> dict[str, Any]:
    """How long matching finished runs in the same place took against their own estimates. `runs`: the run ledger's entries."""
    from .runner import tilde

    started, ratios = {}, []
    command = [tilde(a) for a in command] if command else None
    for e in runs:
        if e.get("kind") == "started" and ((label and e.get("label") == label) or (command and e.get("command") == command)):
            started[e.get("run")] = e.get("estimate_min")
        elif e.get("kind") == "outcome" and worked_at(e) == where and (said := started.pop(e.get("run"), None)) and e.get("status") == "finished" \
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
    from . import compute_log
    from .remote import open_runs

    now = now or _now()
    items, runs = fold(read(root, cfg), now), run_entries(root, cfg)
    permits, cap = dict(_section(cfg).slots), memory_cap(cfg)
    rows = []
    for item, why in order(items, now):
        c = calibration(runs, item["label"], item["command"], item["estimate_min"], place(item["remote"]))
        if (item["mem_mb"] or 0) > cap:
            why.append(f"needs {item['mem_mb']:.0f} MB, more than the {cap:.0f} MB allowed: not planned")
        if item["remote"]:
            why.append("on Colab: uses no memory and no slot of this computer, which should stay awake")
            why.append(f"machine: {compute_log.history(item['remote']['machine'], item['remote']['high_mem'])['text']}")
        rows.append({**public(item), "reasons": why, "calibration": c, "fits": (item["mem_mb"] or 0) <= cap})
    lane = [{**r, "slot": " colab", "mem_mb": 0} if r.get("remote") else r for r in rows]  # one Colab run at a time, beside the local ones
    as_told = plan([{**r, "minutes": r["estimate_min"]} for r in lane], permits, cap)
    usual = plan([{**r, "minutes": r["calibration"]["adjusted_min"] or r["estimate_min"]} for r in lane], permits, cap)
    for r in rows:
        r["start_min"] = as_told["starts"].get(r["id"])
    return {"runs": rows, "together": as_told["together"], "total_min": as_told["total_min"],
            "adjusted_total_min": usual["total_min"] if any(r["calibration"]["ratio"] for r in rows) else None,
            "memory_cap_mb": round(cap), "open_runs": open_runs(root, runs), "queue": _section(cfg).queue, "waiting": sum(1 for i in items.values() if i["state"] == "waiting")}


def public(item: dict[str, Any]) -> dict[str, Any]:
    a = item["approval"]
    return {**{k: item[k] for k in (*FIXED, "state", "needs", "after", "waits_for", "added", "run", "actual_min", "note")},
            "approved_until": _until(a).isoformat(timespec="seconds") if a else None, **({"remote": item["remote"]} if item["remote"] else {})}


# ---------------------------------------------------------------- starting one entry
def check_start(root: Path, cfg: Any, ident: str, cmd: list[str], slot: str | None,
                authorization: str | None) -> tuple[dict[str, Any], list[str]]:
    """The entry and the command to run, or QueueError when it may not start."""
    from .runner import tilde

    items = fold(read(root, cfg))
    item = items.get(ident)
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
    unread = []
    if item["remote"]:
        from . import remote

        if remote.needs_signature(item) and not a["authorization"]:
            raise QueueError(f"{ident} needs a signature, not only an approval")
        unread = remote.check(root, cfg, item)
    signature_stands(root, cfg, items, ident, unread)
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
        items = fold(entries)
        item = items.get(ident)
        if item is None or item["state"] != "approved" or item["approval"] != checked["approval"]:
            raise QueueError(f"{ident} is no longer approved as it was when this start was checked")
        signature_stands(root, cfg, items, ident)
        if scripts(root, item) != (item["approval"]["code"] or {}):
            raise QueueError(f"a script of {ident} changed after it was approved: a person approves it again")
        if item["approval"]["authorization"] or item["remote"]:
            _use_once(cfg, ident, item["approval"], run)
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
    c = a.add_argument_group("a run on Google Colab (1.7.0)")
    c.add_argument("--on", choices=["colab"], help="run it on a rented machine instead of this computer")
    c.add_argument("--machine", choices=["cpu", "T4", "L4"], help="the machine; Steward does not choose for you")
    c.add_argument("--high-mem", action="store_true", help="the machine with more memory")
    c.add_argument("--max-hours", type=float, metavar="H", help="the longest the machine may live, or all machines together (default: [compute.colab] max_hours)")
    c.add_argument("--max-units", type=float, metavar="U", help="the most units it may use, or all machines together (default: 2 for cpu, 8 for a GPU)")
    c.add_argument("--upload", action="append", default=[], metavar="GLOB", help="files to take along; files the command names go by themselves")
    c.add_argument("--fetch", action="append", nargs=3, default=[], metavar=("PATH", "URL", "EXPECT"),
                   help="a public input the machine fetches itself; EXPECT is sha256:HASH or size:BYTES")
    c.add_argument("--requirements", metavar="FILE", help="Python packages to install there (pip)")
    c.add_argument("--apt", action="append", default=[], metavar="PACKAGE", help="a system package to install there")
    c.add_argument("--output", action="append", default=[], metavar="PATH", help="a file to bring back; everything else is lost")
    c.add_argument("--keep", action="append", default=[], metavar="PATH",
                   help="a file to copy here every 5 minutes while the job works, and from which the next machine goes on")
    c.add_argument("--machines", type=int, metavar="N", help="with --keep, how many machines may work on it, one after another, inside the same hours and units "
                   "(default: enough for the hours; 1: only one)")
    c.add_argument("--larger-model", action="store_true", help="it uses a larger model than the local one: needs a signature each time")
    c.add_argument("--else", dest="second", choices=["here", "cpu", "T4", "L4"], help="a second choice when no machine is free; it is part of the approval")
    c.add_argument("--else-after", dest="second_after", type=float, metavar="H", help="take the second choice after this many hours of asking")
    a.add_argument("cmd", nargs=argparse.REMAINDER, help="-- COMMAND ...")
    ls = q.add_parser("list", parents=[common], help="every entry and its state")
    ls.add_argument("--all", action="store_true", dest="all_runs", help="also the done and dropped ones")
    ls.add_argument("--table", metavar="FILE", help="also write them as a Markdown table, to commit and read")
    add_json_format(ls, "runs list")
    t = q.add_parser("tonight", parents=[common], help="what is ready: an order with reasons, what runs together, the time")
    add_json_format(t, "runs tonight")
    ap = q.add_parser("approve", parents=[common], help="a person approves entries: one start each, within 24 hours")
    ap.add_argument("ids", nargs="*", metavar="ID")
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--sign", action="store_true", help="write the request to sign with a passkey, one for all the runs named")
    how.add_argument("--authorization", metavar="TAG", help=f"the signed {ACTION}, instead of a terminal; it names its runs")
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
    w = q.add_parser("watch", parents=[common], help="wait quietly until a run ends or is worth a look; one call instead of many")
    w.add_argument("run", metavar="RUN_ID", help="the run, as `steward run` named it")
    w.add_argument("--quiet-min", type=float, default=30.0, metavar="M", help="no output for this long is worth a look (default 30; a run on Colab shows its output at the end)")
    w.add_argument("--timeout-min", type=float, metavar="M", help="stop waiting after this long; the run goes on")
    w.add_argument("--seen", action="append", default=[], metavar="KIND", help="a kind of flag that was looked at already")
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
    if c == "watch":
        from .log_watch import wait

        code, said = wait(root, cfg, args.run, args.quiet_min, args.timeout_min, args.seen)
        print(said)
        return code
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
    from . import remote

    there = remote.spec_from(args, root, cfg)
    if there:
        entry = {"command": [tilde(a) for a in cmd], "cwd": cwd, "remote": there}
        remote.check(root, cfg, entry)
        if old := remote.replaced(root, entry):
            print(f"note: {', '.join(old)} exists here. A finished run replaces it. To go on from it, name it with --upload too", file=sys.stderr)
        if old := [k for k in remote.left_behind(root, entry) if k not in old]:
            print(f"note: {', '.join(old)} exists here and does not go along: the job starts anew. To go on from it, name it with --upload too", file=sys.stderr)
        if shut := remote.not_allowed(cfg, entry):
            print(f"note: {', '.join(shut)} is not in [compute.colab] upload, so a later run could not go on from it. Allow it there first", file=sys.stderr)
        if args.estimate_min and args.estimate_min >= remote.LONG_MIN and not there.get("machines"):
            print("note: Colab may end a machine after about 3 hours, whatever hours are approved; in our tests it did so twice. Plan shorter runs"
                  + (", each going on from the kept file" if there.get("keep") else ", or let the job save its state and name that file with --keep"), file=sys.stderr)

    def decide(entries):
        items = fold(entries)
        for i in args.after:
            if i not in items or items[i]["closed"] == "dropped":
                raise QueueError(f"--after {i}: no such open or done entry")
        ident = f"RUN-{len(items) + 1:03d}"
        return "added", {"id": ident, "title": args.title, "task": args.task, "command": [tilde(a) for a in cmd] or None,
                         "runbook": args.runbook, "count": args.count, "estimate_min": args.estimate_min, "mem_mb": args.mem,
                         "slot": args.slot, "cost": args.cost, "label": args.label, "cwd": cwd, "needs": args.needs, "after": args.after,
                         **({"remote": there} if there else {})}
    e = ledger(root, cfg).transaction(decide)
    print(f"{e['id']} kept for later: {e['title']} ({duration(e['estimate_min'])}" + (f", on {remote.describe(e)}" if there else "") + "). Nothing was started.")
    return EXIT_OK


def _approve(args: argparse.Namespace, root: Path, cfg: Any, items: dict[str, dict[str, Any]]) -> int:
    from . import authorize as az
    from . import remote, rtc

    ids = list(dict.fromkeys(args.ids))
    if args.authorization:
        if cfg.policy is None:
            raise QueueError("a signed approval needs a [policy] table")
        scope = az.verify_record(root, cfg, args.authorization)["scope"]
        named = signed_ids(scope)
        if not named and scope != "-":
            raise QueueError("the signed text is not the one Steward writes for runs; ask again with: steward runs approve ID ...")
        if named and ids and set(ids) != set(named):
            raise QueueError(f"this signature is for {', '.join(named)}, all of them together")
        ids = named or ids
        if not named and len(ids) > 1:
            raise QueueError("this signature approves one entry: name one ID")
    if not ids:
        raise QueueError("name the runs to approve")
    for i in ids:
        if i not in items:
            raise QueueError(f"no queue entry {i}")
        if items[i]["closed"] or items[i]["waits_for"]:
            raise QueueError(f"{i} is {items[i]['state']}; only a ready entry can be approved")

    unread = {i: remote.check(root, cfg, items[i]) for i in ids if items[i]["remote"]}
    code = {i: scripts(root, items[i]) for i in ids}
    shown = {i: digest(items[i], code[i]) for i in ids}
    text = {i: _entry_text(items[i], code[i], unread.get(i, [])) for i in ids}
    by, tag, until = "a person at a terminal", None, None
    alone = [i for i in ids if remote.needs_signature(items[i])]
    if args.authorization:
        if alone and len(ids) > 1:
            raise QueueError(f"{alone[0]} needs a signature of its own")
        _can_record(cfg)
        v = az.verify(root, cfg, args.authorization, action=ACTION, expected_object=signed_object({i: shown[i] for i in ids}), require_pinned=True)
        if named:
            _signed_as_written(v.payload, shown, items, ids, text)
        elif unread:  # a free text (scope -, as 1.6.0 wrote it) is only for one run on this computer
            raise QueueError("the signed text is not the one Steward writes for this; ask again with: steward runs approve " + " ".join(ids))
        by, tag, until = v.principal, args.authorization, v.payload["expires"]
    elif alone or args.sign or not rtc.is_human():
        return _ask_to_sign(args, root, cfg, items, ids, alone, shown, text)
    for i in ids:
        print(text[i])
    if tag is None:
        from . import signing

        if signing.passkey(root, cfg) == signing.TRUSTED:
            print(f"With your passkey instead: steward runs approve {' '.join(ids)} --sign")
        try:
            answer = input(f"Approve {len(ids)} run(s), one start each within {APPROVAL_HOURS} hours? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("nothing approved")
            return EXIT_NOT_APPROVED
    else:
        now = fold(read(root, cfg))  # one of several may have been dropped meanwhile: then the signature stays unused
        if any(now[i]["closed"] or now[i]["waits_for"] for i in ids):
            raise QueueError("one of these runs changed while you were reading; look again")
        az.consume(root, cfg, v, f"{ACTION} {' '.join(ids)}")
    together = {"signed": {i: {"code": code[i], "unread": unread.get(i, [])} for i in ids}} if tag and named else {}
    for i in ids:
        def decide(entries, i=i):
            item = fold(entries)[i]
            if digest(item, code[i]) != shown[i] or item["closed"] or item["waits_for"]:
                raise QueueError(f"{i} changed while you were reading it; look again")
            return "approved", {"id": i, "digest": shown[i], "by": by, "authorization": tag, "code": code[i], "until": until, **together}
        ledger(root, cfg).transaction(decide)
        print(f"{i} approved: steward run --queue {i}")
    return EXIT_OK


# ---------------------------------------------------------------- the request to sign (1.7.0)
REQUEST_MAX = 8_000  # bytes of text; a signing link has to survive a chat


def line(x: Any) -> str:
    """A value as one line without hidden characters: a title, a path or an address never makes a line of its own."""
    from .authorize import visible

    return visible(str(x))[0].replace("\n", "\\n")


def _entry_text(r: dict[str, Any], code: dict[str, str | None], unread: list[str]) -> str:
    """What a person reads before approving one entry, at a terminal or on the signing page."""
    return (f"{r['id']}  {line(r['title'])}\n  "
            + (line(shlex.join(r["command"])) if r["command"] else f"runbook {line(r['runbook'])} (one of the commands written in it)")
            + f"\n  in {line(r['cwd'] or 'the repository folder')}\n  {duration(r['estimate_min'])}, memory {line(r['mem_mb'] or 'unknown')} MB, "
              f"slot {line(r['slot'] or 'none')}, cost: {line(r['cost'])}"
            + (" (a signed spend is still needed)" if r["cost"] == "paid" else "")
            + (_remote_text(r, unread, len(code)) if r["remote"] else "")
            + (f"\n  covers {', '.join(map(line, code))} as they are now" if code else ""))


def _request_text(items: dict[str, dict[str, Any]], ids: list[str], text: dict[str, str]) -> tuple[str, str]:
    """(scope, summary). The signing page shows the scope among the facts and the summary as the agent's note, so machine,
    hours and units stand in the scope."""
    from . import remote

    for i in ids:
        if not re.fullmatch(r"RUN-\d+", i) or items[i]["cost"] not in COST:
            raise QueueError(f"{line(i)}: not an entry that Steward wrote")

    def where(r):
        return remote.describe(r) if r["remote"] else f"this computer, about {duration(r['estimate_min'])}"
    scope = "; ".join(f"{i}: {where(items[i])}" for i in ids)
    first = f"{len(ids)} run{'s' if len(ids) > 1 else ''}. Each may start once, within {APPROVAL_HOURS} hours of the approval."
    return scope, "\n".join([first, *(text[i] for i in ids)])


def signed_ids(scope: str) -> list[str]:
    """The runs a signed scope names; none in a request made before 1.7.0."""
    return re.findall(r"(?:^|; )(RUN-\d+): ", scope)


def _request(root: Path, cfg: Any, obj: str, scope: str, summary: str) -> dict[str, str]:
    """The waiting request with exactly this content, or a new one."""
    from . import authorize as az

    baseline = az.resolve_baseline(root, az.resolve_trust(root, cfg).baseline_ref)
    for q in az.pending(root):
        if q["state"] != "waiting" or q["action"] != ACTION:
            continue
        try:
            f = az.canonical(az.read_pending(root, q["nonce"]))
        except az.AuthError:  # someone else's damaged request
            continue
        if ((f["object"], f["scope"], f["summary"], f["budget"], f["baseline"]) == (obj, scope, summary, "none", baseline)
                and dt.timedelta(hours=1) < _time(f["expires"]) - _now() <= dt.timedelta(hours=APPROVAL_HOURS)):
            return f
    if len((scope + summary).encode()) > REQUEST_MAX:
        raise QueueError("too much text for one signing link; name fewer runs")
    if "-----BEGIN" in summary:
        raise QueueError("a title or command with -----BEGIN in it cannot be signed; drop the run and add it with other words")
    expires = (_now() + dt.timedelta(hours=APPROVAL_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    nonce, _ = az.prepare(root, cfg, ACTION, obj, scope, "none", expires, summary)
    return az.canonical(az.read_pending(root, nonce))


def _first_steps(root, cfg) -> str:
    """What is missing before a signature can count, in the order that works: a key can be pinned only once a commit holds it."""
    from . import authorize as az
    from . import signing

    if cfg.policy is None:
        first = "add a [policy] table to steward.toml, then "
    else:
        first = ""
        try:
            if az.baseline_file(root, az.resolve_baseline(root, cfg.policy.baseline), cfg.policy.allowed_signers):
                return "pin the signers (steward authorize pin)."
        except az.AuthError:
            pass  # no such commit yet: the same steps
    add = (f"add the passkey you already have ({signing.ADD_EXISTING})" if signing.existing(cfg) else f"add a passkey ({signing.ADD_NEW})")
    return f"{first}{add}, commit it to the policy baseline, and pin it (steward authorize pin)."


def _ask_to_sign(args, root, cfg, items, ids, alone, shown, text) -> int:
    """Nothing is approved here. The passkey comes first where one is trusted; the terminal stays the other way."""
    from . import authorize as az
    from . import remote, signing

    say = [f"{i} needs a signature each time: {remote.describe(items[i])}" for i in alone]
    rest = [i for i in ids if i not in alone]
    terminal = f"{', '.join(rest)}: a person approves this in their own terminal: steward runs approve {' '.join(rest)}" if rest else None
    ready = cfg.policy is not None and az.resolve_trust(root, cfg).source in ("user", "env")
    if not ready:
        say += [terminal] if terminal else []
        say.append("To approve by signature, this project first needs this from its owner: " + _first_steps(root, cfg))
        print("\n".join(say), file=sys.stderr)
        return EXIT_NOT_APPROVED
    _can_record(cfg)
    state, asked = signing.passkey(root, cfg), []
    for group in [*([i] for i in alone), *([rest] if rest else [])]:
        scope, summary = _request_text(items, group, text)
        f = _request(root, cfg, signed_object({i: shown[i] for i in group}), scope, summary)
        asked.append(f"{', '.join(group)}: a person signs, until {f['expires']}: {signing.inline(root, cfg, f['nonce'])}\n"
                     f"  then: steward runs approve --authorization {az.tag_name(f)}")
    if terminal and not args.sign:
        asked = [*asked, terminal] if state == signing.TRUSTED else [terminal, *asked]
    print("\n".join([*say, *asked, *([signing.hint(state)] if signing.hint(state) else [])]), file=sys.stderr)
    return EXIT_OK if args.sign else EXIT_NOT_APPROVED


def _remote_text(r: dict[str, Any], unread: list[str], count: int) -> str:
    from . import remote

    s = r["remote"]
    lines = [f"on {remote.describe(r)}", f"{count} file(s) leave this computer" + (f"; Steward could not read the text of {', '.join(map(line, unread))}" if unread else "")]
    lines += [f"the machine fetches {line(p)} from {line(u)} ({line(e.split(':')[0])} checked)" for p, u, e in s["fetch"]]
    if s["requirements"] or s["apt"]:
        lines.append(f"installs {', '.join(map(line, [*([s['requirements']] if s['requirements'] else []), *s['apt']]))}")
    lines.append(f"brings back {', '.join(map(line, s['outputs']))}")
    if s.get("keep"):
        lines.append(f"while it works, copies {', '.join(map(line, s['keep']))} into {remote.FOLDER} here, about every {remote.KEEP_S / 60:.0f} minutes")
    if s.get("machines"):
        lines.append(f"when a machine is gone, or after about {duration(remote.PART_S / 60)}, the next one goes on by itself from {', '.join(map(line, s['keep']))}, which it gets back; "
                     f"never two at once, up to {s['machines']} in all, none after this approval ends")
    if s["max_units"] > remote.USUAL_UNITS[s["machine"]]:
        lines.append(f"MORE UNITS THAN USUAL: {s['max_units']:g}, usually {remote.USUAL_UNITS[s['machine']]:g}")
    return "".join(f"\n  {x}" for x in lines)


def render_tonight(doc: dict[str, Any]) -> str:
    from .remote import left_text

    warn = "".join(f"{x}\n" for x in left_text(doc["open_runs"]))
    if not doc["runs"]:
        return warn + "Nothing is ready to run tonight" + (f"; {doc['waiting']} entry(ies) wait for something" if doc["waiting"] else "") + ".\n"
    out = [*left_text(doc["open_runs"]), f"Ready to run ({len(doc['runs'])}), in the suggested order:"]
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
