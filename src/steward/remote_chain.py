"""One approved run on several Colab machines, one after another (1.7.0; RELEASE_v1.7.0_SPEC §22).

Colab ends a machine after some hours, whatever was approved. A run that names the files with its state (`--keep`) therefore goes on by
itself: the work on one machine ends in time, its state comes here, the machine is stopped, and the next one starts from that state.
The person approved the number of machines, and the hours and units of all of them together. Never two machines at once: the next one
is asked for only when Colab confirms that the one before is gone."""

from __future__ import annotations

import contextlib
import hashlib
import io
import signal
import subprocess
import sys
import tarfile
import time
import zlib
from pathlib import Path
from typing import Any, Callable, Iterator

from . import compute_log, remote
from .remote import Ended, Run
from .run_queue import QueueError, duration
from .runner import Outcome

STORE = "approved.tgz"  # the files as they were approved: later changes in the project do not reach a run that is under way
STALLED = 2  # so many machines in a row without anything new saved: more of them would not help


def store(root: Path, folder: Path, code: dict[str, str | None]) -> None:
    tmp = folder / "approved.tmp"
    with tarfile.open(tmp, "w:gz") as t:
        for rel, want in code.items():
            data, mode = remote.approved_file(root / rel, want)
            info = tarfile.TarInfo(rel)
            info.size, info.mode = len(data), mode
            t.addfile(info, io.BytesIO(data))
    tmp.replace(folder / STORE)


def stored(folder: Path, code: dict[str, str | None]) -> dict[str, tuple[bytes, int]]:
    """rel -> (bytes, mode), each compared with its approved hash again."""
    try:
        with tarfile.open(folder / STORE) as t:
            out = {rel: (t.extractfile(rel).read(), t.getmember(rel).mode & 0o755) for rel in code}
    except (OSError, KeyError, AttributeError, EOFError, zlib.error, tarfile.TarError):
        raise Ended("failed", "upload", "the stored copy of the approved files cannot be read") from None
    if any(hashlib.sha256(data).hexdigest() != code[rel] for rel, (data, _) in out.items()):
        raise Ended("failed", "upload", "the stored copy of the approved files changed")
    return out


def state_files(folder: Path, kept: dict[str, Any] | None, names: list[str]) -> dict[str, tuple[bytes, int]]:
    """What is in this copy of the kept files: only the names that were approved, and only what Steward wrote there."""
    if kept is None:
        return {}
    if odd := sorted(set(kept["files"]) - set(names)):
        raise Ended("failed", "upload", f"{remote.clean(odd[0])} is not one of the files to keep")
    out = {}
    for rel, want in kept["files"].items():
        if not remote._inside(folder / kept["folder"], rel):
            raise Ended("failed", "upload", "the saved state is not a file that Steward wrote")
        data = (folder / kept["folder"] / rel).read_bytes()
        if hashlib.sha256(data).hexdigest() != want:
            raise Ended("failed", "upload", "the saved state changed on this computer")
        out[rel] = (data, 0o644)
    return out


@contextlib.contextmanager
def awake() -> Iterator[None]:
    """A Mac does not fall asleep by itself while it follows the run; a closed lid still ends that."""
    p = None
    if sys.platform == "darwin":
        with contextlib.suppress(OSError):
            import os

            p = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        yield
    finally:
        if p:
            p.terminate()
            p.wait()


def finish(folder: Path) -> None:
    """The run is over: only its saved state stays."""
    for name in (STORE, "approved.tmp"):
        (folder / name).unlink(missing_ok=True)


class Chain:
    def __init__(self, root: Path, item: dict[str, Any], run: str, stop: dict[str, int], emit: Callable[..., Any], log: Path, until: float,
                 still: Callable[[], None], later: Callable[[], None], wait: float | None = None):
        """`until`: the end of the approval. `wait`: the longest wait for each machine, in seconds. `still`: before the first machine, as for any run. `later`: before each further one; the project's files may have changed by then."""
        self.root, self.item, self.run, self.stop, self.emit, self.log = root, item, run, stop, emit, log
        self.until, self.still, self.later, self.wait = until, still, later, wait
        self.kept: dict[str, Any] | None = None  # the newest state, as this process saw it arrive
        self.spec, self.folder = item["remote"], root / remote.FOLDER / run
        self.most = self.spec["machines"]
        self.parts: list[dict[str, Any]] = []  # the machines that are over, as the run ledger has them
        self.began = time.time()
        self.peak = 0.0
        self.stalled = 0

    # -- what is left of the approval
    def left(self) -> tuple[float, float]:
        """Hours and units, for all further machines together."""
        return (self.spec["max_hours"] - sum(p["used_s"] for p in self.parts) / 3600, self.spec["max_units"] - sum(p["units_at_most"] for p in self.parts))

    def over(self) -> str | None:
        """Why no further machine is asked for."""
        hours, units = self.left()
        if len(self.parts) >= self.most:
            return f"all {self.most} approved machines were used"
        if min(hours, units / remote.expected_rate(self.spec)) * 3600 < remote.LEAST_S:
            return "the approved hours or units are used up"
        if self.stalled >= STALLED:
            return f"{self.stalled} machines in a row saved nothing new"
        return None

    def machine(self) -> Run:
        """The run on the next machine, with what is left of the hours and units."""
        hours, units = self.left()
        item = {**self.item, "remote": {**self.spec, "max_hours": hours, "max_units": units}}
        job = Run(self.root, item, self.run, self.stop, self.emit, self.log,
                  min(self.until, time.time() + self.wait) if self.wait is not None else self.until, self.later if self.parts else self.still)
        job.chained, job.further = True, bool(self.parts)
        if self.kept:
            job.facts["kept"] = job.first_kept = self.kept
        return job

    # -- all of it
    def go(self, code: dict[str, str | None], job: Run | None = None, c: Any = None) -> Outcome:
        """`job`: a machine that is there already, taken up again. `code`: the approved files."""
        fresh = job is None and not self.parts
        try:
            if fresh:
                self.folder.mkdir(parents=True, exist_ok=True)
                if remote.hashes(self.root, self.item) != code:
                    raise Ended("failed", "upload", "a file changed after it was approved")
                store(self.root, self.folder, code)
        except (Ended, OSError) as e:
            finish(self.folder)
            facts = {**Run(self.root, self.item, self.run, self.stop, self.emit, self.log).facts, "stage": "upload"}
            return Outcome("failed", None, time.time() - self.began, 0.0, e.why if isinstance(e, Ended) else f"the files could not be stored ({type(e).__name__})",
                           {"remote": facts})
        with awake():
            return self._go(code, job, c)

    def _go(self, code: dict[str, str | None], job: Run | None, c: Any) -> Outcome:
        last: Run | None = None
        result: Outcome | None = None
        why = None
        while True:
            if job is None:
                job = self.machine()
                try:
                    job.source = {**stored(self.folder, code), **state_files(self.folder, self.kept, self.spec["keep"])}
                except (Ended, OSError) as e:
                    why = e.why if isinstance(e, Ended) else f"the saved state cannot be read ({type(e).__name__})"
                    break
                if self.parts:
                    job.say(f"machine {len(self.parts) + 1} of at most {self.most}: " + (f"goes on from the state of {self.kept['time']}" if self.kept else "starts anew, nothing was saved"))
                try:
                    c = self.program(job) if self.parts else None
                except Ended as e:
                    why, result = e.why, Outcome("interrupted", None, 0.0, 0.0, e.why, {}) if e.status == "interrupted" else result
                    break
                o = job.go(code, c)
            else:
                o = job.go(None, c)
            if job.machine is None and self.parts:  # no further machine; what the ones before did still counts
                why = o.breached or "no further machine"
                if job.facts["stop_confirmed"] is False:  # it is not clear whether one was rented: then the run must say so
                    last = job
                if o.status == "interrupted":
                    result = o
                break
            last, result, why = job, o, None
            self.peak = max(self.peak, o.peak_rss_mb)
            if job.machine is None:
                break
            on = self.goes_on(job, o)
            if on and job.facts["stop_confirmed"] is False:
                on = self.confirm(job)
            self.add(job, o)
            if not on:
                break
            why = self.over()
            if why:
                break
            self.emit("remote_next", self.parts[-1])
            job, c = None, None
        return self.end(last, result, why)

    def program(self, job: Run) -> Any:
        """Google's program, for a further machine. It can be missing for a moment, while it is updated."""
        said = False
        while True:
            try:
                return job.connect()
            except Ended as e:
                if time.time() >= self.until:
                    raise
                if not said:
                    job.say(f"{e.why}. Trying again until the approval ends; nothing is rented meanwhile")
                said = True
            job.rest(remote.POLL_S)

    def goes_on(self, job: Run, o: Outcome) -> bool:
        """Only when the machine or its time was over, never when the job, its set-up or its inputs failed, or a person stopped it."""
        if o.status in ("finished", "interrupted") or "sig" in self.stop:
            return False
        told, stage = job.facts["receipt"], job.facts["stage"]
        if told:  # the job ended there. Its time was over; or it was done, and the results did not arrive
            return told.get("stage") == "deadline" or (told.get("stage") == "done" and told.get("exit") == 0 and o.status in ("lost", "killed"))
        return o.status in ("lost", "killed") or stage in ("upload", "start")

    def confirm(self, job: Run) -> bool:
        """Colab must say that the machine is gone before another one is asked for: this computer may be offline."""
        job.say("Colab does not confirm yet that this machine is gone. Asking until it does; no other machine is rented meanwhile")
        while time.time() < self.until:
            try:
                job.rest(remote.POLL_S)
            except Ended:
                return False
            if job.session and job.session.stop(job.machine or ""):
                job.facts["stop_confirmed"] = True
                remote.settled(job.folder, "results.tgz" if job.unwritten else None)
                job.say("the machine is stopped, and Colab confirms it")
                return True
        return False

    def add(self, job: Run, o: Outcome) -> None:
        """One machine is over: what it did, for the ledger and for what is left."""
        most = max(0.0, (job.ends or time.time()) - job.began)  # it releases itself then, also when this computer noticed later
        used = max(min(time.time() - job.began, most), min(time.monotonic() - job.clock, most), job.elapsed,
                   (job.session.alive if job.session else 0.0) - job.began)  # but as long as Colab showed it, it counts; and a clock can be set back
        kept, before = job.facts.get("kept"), job.first_kept
        self.kept = kept or self.kept
        new = bool(kept) and (not before or kept["files"] != before["files"])
        self.stalled = 0 if new else self.stalled + 1
        self.parts.append({"n": len(self.parts) + 1, "machine": (job.facts["machine"] or {}).get("id"), "status": o.status, "why": o.breached,
                           "used_s": round(used, 1), "units_at_most": round((job.facts["rate_per_hour"] or remote.expected_rate(self.spec)) * used / 3600, 4),
                           "units": job.facts["units"], "saved": kept["files"] if kept else {}, "new": new})

    def end(self, last: Run | None, result: Outcome | None, why: str | None) -> Outcome:
        """One outcome for all machines."""
        first = last or Run(self.root, self.item, self.run, self.stop, self.emit, self.log)
        facts, status = first.facts, result.status if result else "lost"
        if facts["machine"] is None and self.parts and facts["stop_confirmed"] is not False:
            facts["machine"] = {"id": self.parts[-1]["machine"], "name": first.name, "hardware": self.spec["machine"], "shape": "High-RAM" if self.spec["high_mem"] else "Standard"}
        breached = result.breached if result else None
        if why and self.parts:
            breached = (f"{breached}; " if breached and breached != why else "") + f"no further machine: {why}"
        if self.parts:
            known = [p["units"] for p in self.parts]
            facts.update(machines=self.parts, units_at_most=round(sum(p["units_at_most"] for p in self.parts), 2),
                         units=round(sum(known), 2) if None not in known else None)
        if facts["stop_confirmed"] is None and self.parts:
            facts["stop_confirmed"] = True  # each machine was confirmed gone before the next one was asked for
        if facts["stop_confirmed"] is False:
            first.tell_open()
        else:
            compute_log.release(self.run)
        if self.parts and status != "finished":
            facts.pop("kept", None)
            if self.kept:
                facts["kept"] = self.kept
            first.say(remote.go_on(self.run, facts["kept"]) if facts.get("kept") else "none of the files to keep arrived before the end")
        elif len(self.parts) > 1:
            first.say(f"finished on {len(self.parts)} machines, one after another, in {duration((time.time() - self.began) / 60)}")
        finish(self.folder)
        details: dict[str, Any] = {"remote": facts}
        if status == "interrupted" or "sig" in self.stop and status != "finished":
            status = "interrupted"
            details["signal"] = self.stop.get("sig", signal.SIGINT)
        return Outcome(status, result.exit_code if result else None, time.time() - self.began, self.peak, breached, details)


def start(root: Path, item: dict[str, Any], run: str, stop: dict[str, int], emit: Callable[..., Any], log: Path, until: float,
          still: Callable[[], None], later: Callable[[], None], wait: float | None = None) -> Outcome:
    """An approved entry, on one machine or on several."""
    code = item["approval"]["code"] or {}
    if item["remote"].get("machines"):
        return Chain(root, item, run, stop, emit, log, until, still, later, wait).go(code)
    return Run(root, item, run, stop, emit, log, until if wait is None else min(until, time.time() + wait), still).go(code)


def taken_up(root: Path, cfg: Any, s: dict[str, Any], run: str, stop: dict[str, int], emit: Callable[..., Any], log: Path) -> tuple[Chain, dict[str, str | None]]:
    """The chain of a run whose steward process ended, from the queue and the run ledger."""
    from . import run_queue
    from .runner import tilde

    item = run_queue.fold(run_queue.read(root, cfg)).get(str(s["started"].get("queue")))
    if item is None or item["run"] != run or not item["last"] or item["remote"] != s["started"]["remote"]:
        raise QueueError(f"the run queue does not hold the approval of {run} any more; its machine can still be stopped: steward compute stop {run}")
    last = item["last"]
    if (last["digest"] != run_queue.digest(item, last["code"]) or [tilde(a) for a in s["started"]["command"]] != item["command"]
            or not run_queue.start_recorded(cfg, item["id"], last, run)):
        raise QueueError(f"the run queue does not say what was approved for {run}; its machine can still be stopped: steward compute stop {run}")
    item = {**item, "approval": last}
    chain = Chain(root, item, run, stop, emit, log, run_queue._until(item["approval"]).timestamp(), lambda: None,
                  lambda: run_queue.still_approved(root, cfg, item, later=True))
    chain.parts = list(s["parts"])
    chain.kept = remote.kept_of(chain.folder)
    chain.began = remote._epoch(s["started"]["time"])
    for p in reversed(chain.parts):
        if p["new"]:
            break
        chain.stalled += 1
    return chain, item["approval"]["code"] or {}
