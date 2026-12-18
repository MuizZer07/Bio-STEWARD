"""Local coworker policy. Writers and provider creation serialize on the same directory descriptor."""

from __future__ import annotations

import datetime as dt
import fcntl
import os
import re
import stat
import unicodedata
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import delegation as dg
from .fsutil import write_all
from .ledger import Ledger, LedgerError, _read_all, verify_bytes

SCOPE = "local-user-machine"
VERSION = "steward.coworker_blackouts/1"
LOG = "blackouts.jsonl"
MARKER = "blackouts.initialized"
NAME = "coworker-blackouts"
EXIT_REFUSED = 75
SPRINT_AGENT = "STEWARD_SPRINT_PROVIDER"
TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)\Z")


class Refused(Exception):
    """Coworker policy prevented a launch."""


class StoreError(Refused):
    """The local policy could not be verified."""

    note = ("Local blackout state is unavailable. Run steward agents status --availability for recovery details.")


class Conflict(ValueError):
    """The requested mutation conflicts with the current record."""


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def canonical(name: str) -> str:
    if name == "gemini":
        return "antigravity"
    matches = {key for key, agent in dg.AGENTS.items() if name in (key, agent.executable)}
    if len(matches) != 1:
        raise ValueError(f"unknown or ambiguous coworker: {name!r}")
    return matches.pop()


def _directory() -> Path:
    override = os.environ.get("STEWARD_TEST_BLACKOUT_DIR")
    xdg = os.environ.get("XDG_STATE_HOME")
    return Path(override) if override else (Path(xdg) if xdg else Path.home() / ".local/state") / "bio-steward"


class UnsafeDirectory(LedgerError):
    """A folder on the way to the state directory that another account could change."""

    def __init__(self, where: Path):
        super().__init__(f"{where} can be changed by other accounts")
        self.where = where


@contextmanager
def _locked(path: Path, *, create: bool):
    if not path.is_absolute() or ".." in path.parts or len(path.parts) < 2:
        raise LedgerError("the local state directory requires a safe absolute path")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    try:
        walked = Path(path.anchor)
        for part in path.parts[1:]:
            walked = walked / part
            try:
                child = os.open(part, flags, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    yield None
                    return
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                else:
                    os.fsync(fd)
                child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            info = os.fstat(fd)
            if info.st_uid not in (0, os.getuid()) or (info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX):
                raise UnsafeDirectory(walked)
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o777 != 0o700:
            raise LedgerError("the local state directory must have owner-only mode 0700")
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd
    finally:
        os.close(fd)


class _PrivateLedger(Ledger):
    file_mode = 0o600

    def _open(self, dfd: int, name: str, flags: int) -> int:
        fd = super()._open(dfd, name, flags)
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o777 != 0o600:
            os.close(fd)
            raise LedgerError(f"{name} must have owner-only mode 0600")
        return fd


def _read(ledger: Ledger, dfd: int, name: str) -> bytes | None:
    try:
        fd = ledger._open(dfd, name, os.O_RDONLY)
    except FileNotFoundError:
        return None
    try:
        return _read_all(fd)
    finally:
        os.close(fd)


def _instant(value: str) -> dt.datetime:
    if not isinstance(value, str) or not TIMESTAMP.fullmatch(value):
        raise ValueError("use an ISO 8601 date and time with an explicit UTC offset")
    return dt.datetime.fromisoformat(value).astimezone(dt.timezone.utc)


def _reason(value: str) -> str:
    clean = " ".join("".join(c for c in value if unicodedata.category(c)[0] != "C" or c.isspace()).split())
    if not clean or len(clean) > 240:
        raise ValueError("give a reason of 1 to 240 characters")
    sensitive = r"(?<![\w/])(?:[/~]/?|[A-Za-z]:[\\/])[^\s]+|\S+@\S+\.\S+|\b(?:token|password|api[_ -]?key)\s*[:=]"
    if re.search(sensitive, clean, re.IGNORECASE):
        raise ValueError("use a short local reason without paths, URLs, account identifiers or credentials")
    return clean


def _fold(entries: list[dict]) -> tuple[dict[str, dict], set[tuple[str, str]]]:
    active: dict[str, dict] = {}
    known: dict[str, str] = {}
    for event in entries[1:]:
        if event["version"] != VERSION:
            raise LedgerError("unsupported blackout ledger version")
        agent, ident = event["agent"], event["id"]
        if agent not in dg.AGENTS or not isinstance(ident, str) or not re.fullmatch(r"[0-9a-f]{32}", ident):
            raise LedgerError("invalid coworker or blackout ID")
        if _reason(event["reason"]) != event["reason"]:
            raise LedgerError("invalid blackout reason")
        if event["kind"] == "blackout":
            if (agent in active or ident in known or event["provider"] != dg.PROVIDERS[agent]
                    or event["scope"] != SCOPE or event["origin"] != "manual" or event["resume_required"] is not True
                    or _instant(event["created"]) >= _instant(event["expires"])
                    or not TIMESTAMP.fullmatch("2000-01-01T00:00:00" + event["input_offset"])):
                raise LedgerError("invalid or duplicate blackout")
            active[agent] = event
            known[ident] = agent
        elif event["kind"] == "resume" and active.get(agent, {}).get("id") == ident:
            if event["actor"] != "local-operator":
                raise LedgerError("invalid resume actor")
            _instant(event["resolved"])
            del active[agent]
        else:
            raise LedgerError("unknown or mismatched blackout event")
    return active, {(agent, ident) for ident, agent in known.items()}


@contextmanager
def _policy(*, create: bool):
    path = _directory()
    ledger = _PrivateLedger(path / LOG, NAME, SCOPE)
    try:
        with _locked(path, create=create) as dfd:
            data = _read(ledger, dfd, LOG) if dfd is not None else None
            marker = _read(ledger, dfd, MARKER) if dfd is not None else None
            verified = verify_bytes(data or b"")
            entries = verified.entries
            if data is not None or marker is not None:
                if (verified.errors or verified.torn_tail or len(entries) < 2 or entries[0]["kind"] != "genesis"
                        or entries[0].get("ledger") != NAME or entries[0].get("repo_id") != SCOPE
                        or marker != (entries[-1]["hash"] + "\n").encode()):
                    raise LedgerError("blackout ledger or initialization marker is missing, incomplete or damaged")
            active, known = _fold(entries)
            yield ledger, dfd, entries, active, known
    except (OSError, LedgerError, KeyError, TypeError, RecursionError, ValueError, OverflowError) as exc:
        if isinstance(exc, Conflict):
            raise
        if isinstance(exc, UnsafeDirectory):
            raise StoreError(f"coworker launch refused: {exc.where} is writable by other accounts or owned by another "
                             "account, so the blackout record beneath it could be replaced. Remove that write access "
                             f"(for example: chmod go-w {exc.where}) and try again.") from None
        raise StoreError(f"coworker launch refused: local blackout state is unavailable ({exc}). "
                         f"Inspect {path} and restore the ledger and marker together from a known-good backup. "
                         "If initialization was interrupted before the first blackout, set both files aside "
                         "only after confirming which restrictions must be re-entered.") from None


def _append(ledger: Ledger, dfd: int, entries: list[dict], kind: str, body: dict) -> dict:
    marker = ledger._open(dfd, MARKER, os.O_RDWR | os.O_CREAT)
    try:
        fd = ledger._open(dfd, LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
        try:
            event = ledger._add(fd, entries, kind, {"version": VERSION, **body})
        finally:
            os.close(fd)
        os.ftruncate(marker, 0)
        write_all(marker, (event["hash"] + "\n").encode())
        os.fsync(marker)
        os.fsync(dfd)
        return event
    finally:
        os.close(marker)


def _row(event: dict, now: dt.datetime) -> dict:
    seconds = (_instant(event["expires"]) - now).total_seconds()
    return {**{key: event[key] for key in ("id", "agent", "provider", "reason", "created", "expires", "resume_required")},
            "state": "BLACKOUT" if seconds > 0 else "RECOVERY_PENDING",
            "remaining_s": max(0.0, seconds), "label": "Blackout" if seconds > 0 else "Resume required"}


def snapshot(now: dt.datetime) -> dict[str, dict]:
    with _policy(create=False) as (_, _, _, active, _):
        return {agent: _row(event, now) for agent, event in reversed(active.items())}


def local_time(instant: str) -> str:
    """An instant as a person reads it: local date, time and offset."""
    return dt.datetime.fromisoformat(instant).astimezone().strftime("%Y-%m-%d %H:%M %z")


def remaining_text(seconds: float) -> str:
    minutes = round(seconds / 60)
    if seconds < 60:
        return "less than a minute left"
    if minutes < 120:
        return f"{minutes} min left"
    return f"{minutes // 60} h {minutes % 60} min left"


def describe(row: dict) -> str:
    resume = f"steward agents resume {row['agent']} --id {row['id']} --reason TEXT"
    if row.get("state") == "RECOVERY_PENDING":
        return (f"{row['agent']}: Resume required. The blackout ended at {local_time(row['expires'])} "
                f"(reason: {row['reason']}); the worker stays blocked until you run {resume}")
    left = f", {remaining_text(row['remaining_s'])}" if "remaining_s" in row else ""
    return (f"{row['agent']}: blacked out until {local_time(row['expires'])}{left} (reason: {row['reason']}). "
            f"It stays blocked after that until you run {resume}")


def check(agent: str, now: dt.datetime) -> None:
    if (row := snapshot(now).get(agent)) is not None:
        raise Refused(describe(row))


def spawn(agent: str, create, clock=None):
    from . import rtc

    if (grounded := rtc.refuse_if_ground_stop()) is not None:  # RTC N4: a ground stop holds every new launch
        raise Refused(grounded)
    # Only the actual process creation is inside the policy lock.
    with _policy(create=True) as (_, _, _, active, _):
        if agent in active:
            raise Refused(describe(_row(active[agent], (clock or utcnow)())))
        # Preserve the normal handling of missing executables and other spawn errors.
        try:
            result = create()
        except (OSError, ValueError) as exc:
            failure = exc
        else:
            return result
    raise failure


def open_blackout(agent: str, until: str, reason: str, clock=None) -> dict:
    agent, expiry, reason = canonical(agent), _instant(until), _reason(reason)
    with _policy(create=True) as (ledger, dfd, entries, active, _):
        now = (clock or utcnow)()
        if expiry <= now:
            raise Conflict("--until must be in the future")
        if agent in active:
            raise Conflict(describe(_row(active[agent], now)))
        event = _append(ledger, dfd, entries, "blackout", {
            "agent": agent, "id": uuid.uuid4().hex, "provider": dg.PROVIDERS[agent], "scope": SCOPE,
            "origin": "manual", "reason": reason, "created": now.isoformat(), "expires": expiry.isoformat(),
            "input_offset": TIMESTAMP.fullmatch(until)[1], "resume_required": True,
        })
        return _row(event, now)


def resume(agent: str, ident: str, reason: str, clock=None) -> dict | None:
    agent, reason = canonical(agent), _reason(reason)
    with _policy(create=False) as (ledger, dfd, entries, active, known):
        now = (clock or utcnow)()
        current = active.get(agent)
        if current is None or current["id"] != ident:
            if (agent, ident) in known:
                return _row(current, now) if current else None
            raise Conflict(f"{agent}: no blackout with ID {ident!r}" + (f". {describe(_row(current, now))}" if current else ""))
        _append(ledger, dfd, entries, "resume", {
            "agent": agent, "id": ident, "resolved": now.isoformat(), "actor": "local-operator", "reason": reason,
        })
        return None
