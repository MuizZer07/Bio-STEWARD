"""Plain rules over the output of a running job (1.7.0): repeated failures, the same step starting again, steps that get slower.

A flag asks a person or an agent to look. It never stops a job, and it is no judgement about the result. Nothing is sent anywhere."""

from __future__ import annotations

import re
import shlex
import statistics
import time
from collections import deque
from typing import Any

SAME, SHARE, WINDOW = 5, 0.2, 50  # the same failure 5 times, or a fifth of the last 50 lines
BACK = 2  # a counter that fell back before its end, this often
STARTS = 5  # the very same "starting" line, this often
STEPS, SLOWER, RISE = 21, 3.0, 1.3  # three groups of 7 steps or more: each clearly slower, the last 3 times the first
KEEP, LINE = 400, 400

_STAMP = re.compile(r"\[?\b\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:[.,]\d+)?)?(?:Z|[+-]\d\d:?\d\d)?\]?|\[?\b\d\d:\d\d:\d\d(?:[.,]\d+)?Z?\b\]?")
_COLOUR = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_BAD = re.compile(r"\b(?:error|failed|failure|failures|exception|traceback|fatal|refused|timed out|timeout|out of memory|retrying|\w+(?:Error|Exception))\b", re.I)
# counts of nothing, options and measures that carry the word but report no failure
_FINE = re.compile(r"\b(?:0|no|zero|without) (?:\w+ )?(?:errors?|failures?|failed|exceptions?|timeouts?)\b|\b(?:errors?|failures?|failed|exceptions?|timeouts?)(?:\s*[:=]\s*|\s+)0(?![.\d])"
                   r"|\b(?:standard|std|mean|squared|absolute|average|test|train(?:ing)?|validation|val|prediction|reconstruction|relative|max|median|rms)[ _-]error\b"
                   r"|\berror (?:rate|bars?|margin|term|model|correction)\b|\btimeout\s*[:=]?\s*\d", re.I)
# printed source code, data and the transcript of a coding agent talk about failures without being one
_QUOTED = re.compile(r"""^[{}\[\]"'+<>|*#`/-]|\b(?:raise|except|throw|catch|assert|if|elif|return|class|def|import|from .* import)\b.*[(:;{]\s*|[;{(\[,]$|[\w./-]+\.\w+:\d+:""")
_COUNT = re.compile(r"(?<![\w./-])(\d{1,9})\s*(?:/|of)\s*(\d{1,9})(?![\w./-])")
_START = re.compile(r"\b(?:start(?:ing|ed)?|begin(?:ning)?|restart(?:ing|ed)?|resuming|launching|initiali[sz]ing)\b", re.I)
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


class LogWatch:
    """Feed it the output as it comes; `flags` holds at most one flag of each kind."""

    def __init__(self) -> None:
        self.flags: list[dict[str, Any]] = []
        self.lines = self.failures = 0
        self._rest = b""
        self._same: dict[str, int] = {}
        self._last: deque[bool] = deque(maxlen=WINDOW)
        self._starts: dict[str, int] = {}
        self._counters: dict[str, dict[str, Any]] = {}

    def feed(self, chunk: bytes, now: float | None = None) -> list[dict[str, Any]]:
        """The flags that this piece of output raised."""
        now, before = time.monotonic() if now is None else now, len(self.flags)
        *whole, rest = re.split(rb"[\r\n]+", self._rest + chunk)
        self._rest = rest[-4 * LINE:]
        steps: dict[str, tuple[int, int]] = {}
        for raw in whole:
            line = " ".join(_STAMP.sub(" ", _COLOUR.sub("", raw[:4 * LINE].decode("utf-8", errors="replace"))).split())[:LINE]
            if line:
                self._line(line, steps)
        for key, (n, of) in steps.items():  # several steps in one piece came at one moment: one measurement
            self._pace(key, n, now)
        return self.flags[before:]

    def _flag(self, kind: str, text: str) -> None:
        if all(f["kind"] != kind for f in self.flags):
            self.flags.append({"kind": kind, "text": text, "line": self.lines})

    @staticmethod
    def _add(where: dict[str, int], key: str) -> int:
        if key not in where and len(where) >= KEEP:
            return 0
        where[key] = where.get(key, 0) + 1
        return where[key]

    def _line(self, line: str, steps: dict[str, tuple[int, int]]) -> None:
        self.lines += 1
        plain = len(line) < LINE and not _QUOTED.search(line)
        bad = plain and bool(_BAD.search(_FINE.sub(" ", line)))
        self._last.append(bad)
        if bad:
            self.failures += 1
            n = self._add(self._same, _NUMBER.sub("#", line))
            if n >= SAME:
                self._flag("failures", f"the same kind of failure line came {n} times")
            elif sum(self._last) >= max(SAME, SHARE * WINDOW):
                self._flag("failures", f"{sum(self._last)} of the last {len(self._last)} lines report a failure")
        elif plain and _START.search(line) and self._add(self._starts, line) >= STARTS:
            self._flag("restarts", f"the same start line came {STARTS} times")
        m = _COUNT.search(line)
        if not m or not int(m[2]) or int(m[1]) > int(m[2]):
            return
        n, of = int(m[1]), int(m[2])
        key = _NUMBER.sub("#", line[:m.start()])[-80:] + f"|{of}"
        c = self._counters.get(key)
        if c is None:
            if len(self._counters) >= KEEP:
                return
            c = self._counters[key] = {"n": n, "back": 0, "at": None, "seen": n, "pace": []}
        elif n < c["n"]:
            # one that reached its end and starts again is an ordinary loop; a small step back is work done side by side
            if 4 <= c["n"] < of - 1 and n < c["n"] / 2:
                c["back"] += 1
                if c["back"] >= BACK:
                    self._flag("restarts", f"a counter up to {of} fell back {c['back']} times before its end")
            c.update(n=n, at=None, seen=n, pace=[])
        c["n"] = n
        steps[key] = (n, of)

    def _pace(self, key: str, n: int, now: float) -> None:
        c = self._counters[key]
        if c["at"] is not None and n > c["seen"]:
            c["pace"].append((now - c["at"]) / (n - c["seen"]))
            if len(c["pace"]) > 3 * KEEP:
                c["pace"] = c["pace"][::2]
            p = c["pace"][1:]  # the first step also warms up
            if len(p) >= STEPS:
                third = len(p) // 3
                a, b, z = (statistics.median(x) for x in (p[:third], p[third:-third], p[-third:]))
                if a > 0 and b > a * RISE and z > b * RISE and z > a * SLOWER:
                    self._flag("slower", f"a step now takes about {z:.3g} s; it took {a:.3g} s at first")
        if c["at"] is None or n > c["seen"]:
            c.update(at=now, seen=n)

    def ended(self, exit_code: int | None) -> list[dict[str, Any]]:
        """Exit code 0 with many failure lines is worth a look."""
        before = len(self.flags)
        self.feed(b"\n")
        if exit_code == 0 and self.failures >= max(SAME, 0.1 * self.lines):
            self._flag("failures_at_exit_0", f"it ended without an error code, but {self.failures} of its {self.lines} lines report a failure")
        return self.flags[before:]


# ---------------------------------------------------------------- `steward runs watch`
def wait(root: Any, cfg: Any, run: str, quiet_min: float, timeout_min: float | None, seen: list[str], poll: float = 2.0) -> tuple[int, str]:
    """(exit code, one sentence) when the run ended, is worth a look, or the time is over. It only reads."""
    from .remote import followed
    from .run_queue import QueueError, _section, run_entries

    if not re.fullmatch(r"[A-Za-z0-9-]{1,80}", run):
        raise QueueError("that is not a run id")
    if not 0 < quiet_min or (timeout_min is not None and not 0 < timeout_min):
        raise QueueError("--quiet-min and --timeout-min are positive numbers of minutes")
    log, watch, at, began = root / f"{_section(cfg).logs.rstrip('/')}/{run}.log", LogWatch(), 0, time.monotonic()
    quiet, ledger, stamp = began, root / _section(cfg).ledger, None
    started = end = None
    again = f"steward runs watch {run}"
    while True:
        now = time.monotonic()
        try:
            new = ledger.stat().st_mtime_ns
        except OSError:
            new = 0
        if new != stamp:
            stamp, mine = new, [e for e in run_entries(root, cfg) if e.get("run") == run]
            started = next((e for e in mine if e.get("kind") == "started"), None)
            end = next((e for e in mine if e.get("kind") in ("outcome", "interrupted")), None)
            keeper = next((e for e in reversed(mine) if e.get("kind") in ("started", "remote_resumed")), None)
        if started is None:
            raise QueueError(f"{run} is not in the run ledger")
        if end is not None:
            flags = [f for f in end.get("flags") or [] if f.get("kind") not in seen]
            text = f"{run} ended: {end.get('status', 'interrupted')}" + (f" ({end['breached']})" if end.get("breached") else "") \
                + "".join(f"; worth a look: {f['text']}" for f in flags)
            return (0 if end.get("status") == "finished" and not flags else 1), text
        size = log.stat().st_size if log.is_file() else 0
        if size > at:
            with log.open("rb") as f:
                f.seek(at)
                chunk = f.read(1 << 24)
            at, quiet = at + len(chunk), now
            if started.get("remote"):  # the rules work on the machine; the log here holds what they said
                watch.flags = [{"kind": "look", "text": m} for m in re.findall(r"(?m)^\[steward [^\]]*\] look: (.*)$", log.read_text(encoding="utf-8", errors="replace"))]
            else:
                watch.feed(chunk, now)
            new_ones = [f for f in watch.flags if (f["text"] if f["kind"] == "look" else f["kind"]) not in seen]
            if new_ones:
                f = new_ones[0]
                key = f["text"] if f["kind"] == "look" else f["kind"]
                return 1, f"{run} is still running, and is worth a look: {f['text']}. Its log: {log.relative_to(root)}. After the look: {again} " \
                    + " ".join(f"--seen {shlex.quote(k)}" for k in [*seen, key])
            if size > at:
                continue
        if not followed({"keeper": keeper}):
            if run_entries(root, cfg)[-1:] and any(e.get("run") == run and e.get("kind") in ("outcome", "interrupted") for e in run_entries(root, cfg)):
                stamp = None  # it ended between the two looks
                continue
            return 1, f"{run} has no outcome, and the steward process that looked after it is gone"
        if not started.get("remote") and "quiet" not in seen and now - quiet > quiet_min * 60:
            return 1, f"{run} is still running, and said nothing for {quiet_min:g} min. Its log: {log.relative_to(root)}. After the look: {again} " \
                + " ".join(f"--seen {shlex.quote(k)}" for k in [*seen, "quiet"])
        if timeout_min is not None and now - began > timeout_min * 60:
            return 1, f"{run} is still running after {timeout_min:g} min of waiting, with nothing to look at"
        time.sleep(poll)
