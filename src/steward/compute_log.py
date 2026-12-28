"""What this computer knows about rented machines, for all its projects (1.7.0 part C): every request with its answer, and the units that
running jobs have been promised. No project, command or account name is kept here."""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import statistics
import time
from pathlib import Path
from typing import Any, Iterator

ENOUGH, ENOUGH_DAYS, KEEP, LOCK_S = 20, 3, 500, 5.0  # fewer requests, or in fewer days, say nothing about a waiting time


def _path() -> Path:
    from .blackouts import _directory

    return _directory() / "colab.json"


def _read(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        doc = {}
    except RecursionError:
        raise ValueError("not a record of machines") from None
    rows, held = (doc.get("requests", []), doc.get("promised", {})) if isinstance(doc, dict) else (None, None)
    if not isinstance(rows, list) or not isinstance(held, dict) or not all(isinstance(r, dict) for r in rows) or not all(
            isinstance(v, dict) and isinstance(v.get("account"), str) and all(type(v.get(k)) in (int, float) and 0 < v[k] < float("inf") for k in ("units", "until"))
            for v in held.values()):
        raise ValueError("not a record of machines")  # a promise that cannot be read must not look like no promise
    return {"requests": rows, "promised": held}


@contextlib.contextmanager
def _change() -> Iterator[dict[str, Any]]:
    """The record under an exclusive lock, written back whole. OSError or ValueError when it cannot be used."""
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path.with_suffix(".lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        end = time.monotonic() + LOCK_S  # never longer: a machine may be waiting for its job
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > end:
                    raise
                time.sleep(0.05)
        doc = _read(path)
        yield doc
        tmp = path.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        out = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(out, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        os.replace(tmp, path)
    finally:
        os.close(fd)


def asked(machine: str, high_mem: bool, granted: bool, waited_s: float) -> None:
    """One request and its answer. `waited_s`: since the first request for the same run. A record that cannot be written changes nothing."""
    with contextlib.suppress(OSError, ValueError), _change() as doc:
        doc["requests"] = [*doc["requests"], {"at": round(time.time()), "machine": machine, "high_mem": high_mem, "granted": granted,
                                              "waited_s": round(waited_s, 1)}][-KEEP:]


def history(machine: str, high_mem: bool) -> dict[str, Any]:
    """How requests for this machine went on this computer. `wait_s` is a range, or None while there is too little to say."""
    try:
        rows = [r for r in _read(_path())["requests"] if r.get("machine") == machine and r.get("high_mem") is high_mem]
        given = sorted(float(r["waited_s"]) for r in rows if r["granted"])
        days = len({int(r["at"] // 86400) for r in rows})
    except (OSError, ValueError, KeyError, TypeError):
        rows, given, days = [], [], 0
    enough = len(rows) >= ENOUGH and days >= ENOUGH_DAYS
    known = enough and len(given) >= max(2, len(rows) / 2)  # when most requests are refused, the waits of the others say little
    cut = statistics.quantiles(given, n=10, method="inclusive") if known else []
    said = f"{len(given)} of {len(rows)} requests granted" if rows else "never asked for from this computer"
    return {"requests": len(rows), "granted": len(given), "days": days, "wait_s": [cut[0], cut[-1]] if known else None,
            "text": said + ("" if known or not rows else ", too few granted to estimate a wait" if enough else ", too few to estimate a wait")}


class NotEnough(Exception):
    pass


def promise(run: str, account: str, units: float, balance: float, until: float) -> None:
    """Set units aside for a run before its machine is asked for. NotEnough when what other runs were promised leaves too few."""
    with _change() as doc:
        now = time.time()
        held = doc["promised"] = {k: v for k, v in doc["promised"].items() if v.get("until", 0) > now and k != run}
        others = sum(float(v["units"]) for v in held.values() if v.get("account") == account)
        if units > balance - others:
            raise NotEnough(f"this run may use {units:g} units; {balance:g} are left" + (f", and {others:g} of them are promised to other runs" if others else ""))
        held[run] = {"account": account, "units": units, "until": until}


def extend(run: str, until: float, account: str | None = None, units: float | None = None) -> None:
    """The machine of this run may live longer than its approved time. A promise that ran out and was dropped is made again."""
    with contextlib.suppress(OSError, ValueError), _change() as doc:
        if run in doc["promised"]:
            doc["promised"][run]["until"] = max(until, doc["promised"][run]["until"])
        elif account and units:
            doc["promised"][run] = {"account": account, "units": units, "until": until}


def release(run: str) -> None:
    with contextlib.suppress(OSError, ValueError), _change() as doc:
        doc["promised"].pop(run, None)
