"""A recorded run on a rented Colab machine (1.7.0, part B; RELEASE_v1.7.0_SPEC §3).

`steward run --queue ID` comes here for an approved entry that names a Colab machine. The job runs on its own on the machine;
this side asks how it is, brings the results back, checks them, and stops the machine. Steward stops only the machine it recorded
for this run. When Colab does not confirm the stop, the run is marked and repeated everywhere until it is settled: never silence."""

from __future__ import annotations

import fnmatch
import gzip
import hashlib
import io
import json
import math
import os
import posixpath
import re
import shlex
import shutil
import signal
import sys
import tarfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator
from urllib.parse import urlsplit

import psutil

from . import compute, compute_log
from .run_queue import QueueError, duration
from .runner import Outcome

MACHINES = ("cpu", "T4", "L4")
FREE_OF_SIGNATURE = ("cpu", "T4")  # owner, 2026-12-26: the normal approval, with a unit limit
PART_S = 9600.0  # with --keep: the longest one machine works before the next one takes over
LEAST_S = 900.0  # less than this left of the approved time: no further machine
MOST_MACHINES = 12
LONG_MIN = 170.0  # two CPU machines on Colab, approved for 8 hours, were gone 181 and 182 minutes after they started (2026-12-27)
USUAL_UNITS = {"cpu": 2.0, "T4": 8.0, "L4": 8.0}  # owner, 2026-12-27: about six hours at the rates measured
# units an hour, the least that is assumed whatever Colab shows at first; measured for cpu and T4, a cautious guess for the others
EXPECTED_RATE = {("cpu", False): 0.08, ("cpu", True): 0.26, ("T4", False): 1.32, ("T4", True): 1.7, ("L4", False): 3.0}
MAX_BYTES = 100_000_000  # what was tested to arrive unchanged
MAX_UNPACKED = 250_000_000
MAX_FILES = 50
KEEP_S = 300.0  # how often the machine copies the kept files
KEEP_BYTES = 25_000_000  # small: both sides wait while they are copied
NEW_S, SETTLE_S, RATE_EVERY = 300, 360, 20  # a request can succeed until its own time is over
RESERVE_S = 600  # of the approved time, kept for collecting the results
LONGEST_S = 24 * 3600.0
POLL_S, START_S, GONE_S, LATE_S = 30.0, 300.0, 15.0, 120.0
STOP_WAITS = (0, 3, 10, 30)
ASK_WAITS = (0, 5, 15)
RETRY_WAITS = (300, 600, 1200, 1800, 3600)  # no machine was free: ask again, less and less often
FOLDER = ".steward/compute"
KEY_FILES = (".netrc", "_netrc", ".npmrc", ".pypirc", ".git-credentials", "credentials.json", "id_ecdsa*", "id_dsa*")
LEFT_OUT = {".git", ".steward", "__pycache__", ".DS_Store", ".venv", "node_modules"}  # a pattern never picks these up
_SECRET = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_\w{30,}|\bsk-[\w-]{20,}"
                     r"|\bxox[abeoprs]-[\w-]{10,}|\bglpat-[\w-]{20,}|\bnpm_[A-Za-z0-9]{36}|aws_secret_access_key\W{1,5}[A-Za-z0-9/+=]{40}"
                     r"|\bhf_[A-Za-z0-9]{30,}|\bAIza[\w-]{35}|\bya29\.")
# only these mean that nothing was rented; after a time-out or an HTTP 50x Colab may still grant the machine
_CLEAR_NO = re.compile(r"Allocation refused|Backend rejected accelerator|To authorize colab-cli", re.I)
START = '''import hashlib, os, subprocess, sys, tarfile
base = os.path.abspath("NAME")
if os.path.exists(base):
    print("STEWARD already started")
else:
    with open(base + ".tgz", "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != "SHA":
            raise SystemExit("STEWARD the upload changed on its way")
    with tarfile.open(base + ".tgz") as t:
        t.extractall(base)
    for role in ("release", "work"):  # the first only waits for the end of the approved time
        subprocess.Popen([sys.executable, os.path.join(base, "driver.py"), role, "LIFE", "JOB"], cwd=base, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=open(os.path.join(base, role + ".log"), "w"), stderr=subprocess.STDOUT)
    print("STEWARD started")
'''


class Ended(Exception):
    """The run is over without a receipt that counts."""

    def __init__(self, status: str, stage: str, why: str):
        super().__init__(why)
        self.status, self.stage, self.why = status, stage, why


class NoMachine(Ended):
    """Colab gave no machine, and it is certain that none was rented. `again`: asking later can help."""

    def __init__(self, why: str, again: bool, asked: bool = False):
        super().__init__("failed", "request", why)
        self.again, self.asked = again, asked


# ---------------------------------------------------------------- what may be sent
def needs_signature(item: dict[str, Any]) -> bool:
    r = item.get("remote")
    return bool(r) and (r["larger_model"] or any(m not in (*FREE_OF_SIGNATURE, "here") for m in machines_of(r)))


def machines_of(r: dict[str, Any]) -> list[str]:
    """The machine that was asked for, then the second choice when the person named one."""
    return [r["machine"], *([r["second"]["machine"]] if r.get("second") else [])]


def files(root: Path, item: dict[str, Any]) -> list[str]:
    """Every repository file the run takes along: those its upload patterns match, those its command names, and its requirements."""
    from .fsutil import escapes_root, glob_match

    r, top, found = item["remote"], root.resolve(), set()
    for pattern in r["upload"]:
        if escapes_root(pattern):
            raise QueueError(f"--upload {pattern}: only files inside the repository can be uploaded")
        base = top.joinpath(*[p for p in _fixed(pattern)])
        names = [base] if base.is_file() else [Path(d) / f for d, dirs, fs in os.walk(base) if not _prune(dirs) for f in fs if f not in LEFT_OUT]
        hit = {p.relative_to(top).as_posix() for p in names if glob_match(p.relative_to(top).as_posix(), pattern)}
        if not hit:
            raise QueueError(f"--upload {pattern} matches no file")
        found |= hit
    folder, folders = (top / (item["cwd"] or ".")).resolve(), []
    for n in [n for a in item["command"] for n in (a, a.partition("=")[2]) if n]:
        try:
            p = (folder / Path(n).expanduser()).resolve()
            away = n != item["command"][0] and (n.startswith("~") or os.path.isabs(n))
            if away and p.is_relative_to(top) and p.exists():
                raise QueueError(f"the command names {n}; the machine has another folder, so write it from {item['cwd'] or 'the repository folder'}: "
                                 f"{os.path.relpath(p, folder)}")
            if not p.is_file():
                if p.is_dir() and "/" in n.rstrip("/") and p.is_relative_to(top):
                    folders.append((n, p.relative_to(top).as_posix()))
                continue
        except (OSError, ValueError, RuntimeError):
            continue
        if not p.is_relative_to(top):
            if n != item["command"][0]:
                raise QueueError(f"the command names {n}, a file outside the repository; it would not be on the machine")
            continue
        found.add(p.relative_to(top).as_posix())
    if r["requirements"]:
        found.add(r["requirements"])
    coming = [*found, *r["outputs"], *r.get("keep", []), *(f[0] for f in r["fetch"])]
    if empty := [n for n, rel in folders if any((top / rel).iterdir()) and not any(q.startswith(rel + "/") for q in coming)]:
        raise QueueError(f"the command names the folder {empty[0]}, and nothing in it goes along: add --upload \"{empty[0].rstrip('/')}/**\"")
    # an output or kept file that is there already goes along only when --upload names exactly that file: to go on where an earlier run stopped
    return sorted(found - ({*r["outputs"], *r.get("keep", [])} - set(r["upload"])))


def replaced(root: Path, item: dict[str, Any]) -> list[str]:
    """Outputs that are here already and do not go along: a finished run writes new files in their place."""
    going = files(root, item)
    return [o for o in item["remote"]["outputs"] if (root / o).is_file() and o not in going]


def left_behind(root: Path, item: dict[str, Any]) -> list[str]:
    """Kept files that are here already and do not go along: the job starts anew."""
    going = files(root, item)
    return [k for k in item["remote"].get("keep", []) if (root / k).is_file() and k not in going]


def not_allowed(cfg: Any, item: dict[str, Any]) -> list[str]:
    """Kept files that a later run could not take along."""
    from .fsutil import glob_match

    colab = compute._colab(cfg)
    return [k for k in item["remote"].get("keep", []) if colab is None or not any(glob_match(k, a) for a in colab.upload)]


def _ups(rel: str) -> list[str]:
    """The path itself, then every folder above it inside the repository."""
    parts = rel.split("/")
    return ["/".join(parts[:n]) for n in range(len(parts), 0, -1)]


def _prune(dirs: list[str]) -> None:
    dirs[:] = sorted(d for d in dirs if d not in LEFT_OUT)


def _private_part(rel: str) -> bool:
    """Git's and Steward's own folders, at any depth and in any case: this Mac's file system does not tell .GIT from .git."""
    return any(p.casefold() in (".git", ".steward") for p in rel.split("/"))


def _fixed(pattern: str) -> list[str]:
    parts = []
    for p in pattern.split("/"):
        if any(c in p for c in "*?["):
            break
        parts.append(p)
    return parts


def hashes(root: Path, item: dict[str, Any]) -> dict[str, str | None]:
    from .runner import sha_file

    return {f: sha_file(root / f) for f in files(root, item)}


def allowed(cfg: Any, item: dict[str, Any]) -> None:
    """QueueError when the project's settings as they are now do not allow these machines or this many hours."""
    colab, r = compute._colab(cfg), item["remote"]
    if colab is None:
        raise QueueError(f"Colab is off in this project; to turn it on: {compute.SETUP}")
    for m in machines_of(r):
        if m not in (*colab.accelerators, *(["here"] if m != r["machine"] else [])):
            raise QueueError(f"{m} is not in [compute.colab] accelerators ({', '.join(colab.accelerators)})")
    if r["max_hours"] > colab.max_hours:
        raise QueueError(f"{r['max_hours']:g} hours is more than [compute.colab] max_hours ({colab.max_hours:g})")


def check(root: Path, cfg: Any, item: dict[str, Any]) -> list[str]:
    """QueueError when the run may not go to Colab as it is; else the files whose text could not be read, for the person to know."""
    from . import integrity, privacy
    from .containers import SECRET_NAMES
    from .models import IntegritySection, PolicySection, RunSection, SpendSection
    from .fsutil import glob_match

    colab, r = compute._colab(cfg), item["remote"]
    if colab is None:
        raise QueueError(f"Colab is off in this project; to turn it on: {compute.SETUP}")
    if "second" in r and not (isinstance(r["second"], dict) and set(r["second"]) == {"machine", "after_hours"} and r["second"]["machine"] != r["machine"]
                              and type(r["second"]["after_hours"]) in (int, float) and 0 <= r["second"]["after_hours"] <= 24):
        raise QueueError("the second choice is not an entry that Steward wrote")
    if "here" in machines_of(r) and (r["fetch"] or r["requirements"] or r["apt"]):
        raise QueueError("this computer cannot be the second choice of a run with --fetch, --requirements or --apt: Steward fetches, checks and installs only on "
                         "the rented machine")
    for name in ("max_hours", "max_units"):  # the queue can be written by hand, and JSON there allows NaN
        if type(r[name]) not in (int, float) or not 0 < r[name] < float("inf"):
            raise QueueError(f"{name} is not a limit: {r[name]!r}")
    if type(r["high_mem"]) is not bool or type(r["larger_model"]) is not bool:
        raise QueueError("not an entry that Steward wrote")
    if "machines" in r:
        if type(r["machines"]) is not int or not 2 <= r["machines"] <= MOST_MACHINES or not r.get("keep") or "second" in r:
            raise QueueError("the number of machines is not one that Steward wrote")
        if needs_signature(item):
            raise QueueError("a larger model, or a machine other than CPU and T4, needs a signature for each machine: --machines 1")
    allowed(cfg, item)
    lists = privacy.load(root, cfg)
    if broken := [s.name for s in lists if s.unavailable]:
        raise QueueError(f"nothing can be uploaded: the private term list(s) {', '.join(broken)} cannot be read")
    terms = [t for s in lists for t in s.terms]

    def screen(what: str, text: str) -> None:
        hits, _ = privacy.scan_text(text, terms, True, honour_marker=False)
        if hits:
            raise QueueError(f"{what} is not sent: line {hits[0]['line']} has a {privacy.hit_label(hits[0])}")
        if _SECRET.search(text):
            raise QueueError(f"{what} is not sent: it seems to hold a key or token")
    screen("the command", "\n".join(item["command"]))
    screen("the name of an input, output, package or folder", "\n".join([*(x for f in r["fetch"] for x in f), *r["outputs"], *r.get("keep", []), *r["apt"], item["cwd"] or "."]))
    if cfg.integrity is not None:  # strictly: with a file that cannot be read, nothing is known to be free
        try:
            data_sets = integrity.load_datasets(root, cfg)
            held = integrity.state(root, cfg)
        except Exception as e:  # noqa: BLE001
            raise QueueError(f"nothing can be uploaded: {cfg.integrity.datasets} cannot be read ({type(e).__name__})") from None
        named = data_sets.datasets if data_sets else {}
        if not held.intact or (lost := sorted(n for n, r in held.roles.items() if r[0] == "sealed" and n not in named)):
            raise QueueError("nothing can be uploaded: " + (f"{cfg.integrity.ledger} is not intact" if not held.intact else
                                                            f"{cfg.integrity.datasets} no longer says which files belong to {', '.join(lost)}"))
        roles = {n: held.roles[n][0] if n in held.roles else d.role for n, d in named.items()}
        reserved = [(n, p) for n, d in named.items() if roles[n] in ("sealed", "reserved", "unclear") for p in d.paths]
    else:
        reserved = []
    own = {"steward.toml"}
    for sec, kind in ((cfg.run, RunSection), (cfg.policy, PolicySection), (cfg.integrity, IntegritySection), (cfg.spend, SpendSection)):
        for k in {"ledger", "queue", "datasets", "allowed_signers", "revoked"} & set(kind.model_fields):  # the default place counts too
            own.add(posixpath.normpath(str(getattr(sec, k) if sec is not None else kind.model_fields[k].default)))
    for o in (*r["outputs"], *r.get("keep", []), *(f[0] for f in r["fetch"])):
        if any(q.startswith(".") for q in o.split("/")) or o.casefold() in {x.casefold() for x in own}:
            raise QueueError(f"{o} cannot come from a rented machine: it is a hidden file, or one of Steward's own")
        if any((root / q).is_symlink() for q in _ups(o)) or any((root / q).exists() and not (root / q).is_dir() for q in _ups(o)[1:]) or (root / o).is_dir():
            raise QueueError(f"{o} cannot be written here: it is a folder, or on its way there is a link or a file")
    unread, total, going = [], 0, files(root, item)
    withheld = [(n, f) for f in (integrity.iter_repo_files(root) if reserved else []) for n, p in reserved if glob_match(f.casefold(), p.casefold())]
    taken = {x.casefold() for x in (*going, *r["outputs"], *r.get("keep", []))}
    if clash := [f[0] for f in r["fetch"] if f[0].casefold() in taken]:
        raise QueueError(f"--fetch {clash[0]} would replace a file of the same name that is uploaded or brought back")
    for rel in going:
        p = root / rel
        if not any(glob_match(rel, a) for a in colab.upload):
            raise QueueError(f"{rel} may not leave this computer: it is not in [compute.colab] upload")
        if _private_part(rel) or any(fnmatch.fnmatchcase(p.name.casefold(), s.casefold()) for s in (*SECRET_NAMES, *KEY_FILES)):
            raise QueueError(f"{rel} is never uploaded")
        if any(q.is_symlink() for q in (p, *p.parents) if q != root and q.is_relative_to(root)) or not p.is_file():
            raise QueueError(f"{rel} is a link or not a regular file; it is not uploaded")
        if owner := integrity.sealed_owner(root, cfg, rel):
            raise QueueError(f"{rel} belongs to sealed dataset '{owner}'; it is not uploaded")
        size = p.stat().st_size
        if hit := next((n for n, f in withheld if f.casefold() == rel.casefold()
                        or ((root / f).is_file() and (root / f).stat().st_size == size and _sha(root / f) == _sha(p))), None):  # by name, or a copy
            raise QueueError(f"{rel} belongs to dataset '{hit}', which is {roles[hit]}; it is not uploaded")
        total += p.stat().st_size
        if total > MAX_BYTES:
            raise QueueError(f"the files to upload are over {MAX_BYTES // 10**6} MB; put large public inputs behind --fetch")
        data = p.read_bytes()
        screen(rel, rel)
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = None
        if text is None or "\0" in text:  # not plain text: search the bytes, also as if every second one were empty (UTF-16)
            unread.append(rel)
            screen(rel, data.decode("latin-1"))
            text = data.replace(b"\0", b"").decode("latin-1")
        screen(rel, text)
    return unread


def describe(item: dict[str, Any]) -> str:
    r = item["remote"]
    name = {"cpu": "a Colab CPU machine"}.get(r["machine"], f"a Colab {r['machine']}")
    return (f"{name}{' with high memory' if r['high_mem'] else ''}, "
            + (f"up to {r['machines']} of them one after another, in total " if r.get("machines") else "") + f"at most {r['max_hours']:g} h and {r['max_units']:g} units"
            + (", a larger model" if r["larger_model"] else "")
            + (f", or, if none is free after {r['second']['after_hours']:g} h, " + ("this computer" if r["second"]["machine"] == "here" else
               {"cpu": "a Colab CPU machine"}.get(r["second"]["machine"], f"a Colab {r['second']['machine']}")) if r.get("second") else ""))


def spec_from(args: Any, root: Path, cfg: Any) -> dict[str, Any] | None:
    """The `remote` field of a queue entry, from the options of `runs add`."""
    from .fsutil import escapes_root

    used = [n for n in ("machine", "high_mem", "max_hours", "max_units", "upload", "fetch", "requirements", "apt", "output", "keep", "machines", "larger_model",
                         "second", "second_after")
            if getattr(args, n) is not None and getattr(args, n) is not False and getattr(args, n) != []]
    if args.on is None:
        if used:
            raise QueueError(f"--{used[0].replace('_', '-')} is for a run on Colab: add --on colab")
        return None
    if args.runbook or args.slot or args.mem:
        raise QueueError("a run on Colab has one command, and uses no slot and no memory of this computer: leave out --runbook, --slot and --mem")
    if args.cost == "paid":
        raise QueueError("units you already have are not --cost paid; a run that also pays for something else stays on this computer")
    colab = compute._colab(cfg)
    if colab is None:
        raise QueueError(f"Colab is off in this project; to turn it on: {compute.SETUP}")
    if not args.machine:
        raise QueueError(f"name the machine with --machine ({', '.join(colab.accelerators)}); Steward does not choose for you")
    for p in (*args.output, *args.keep, *(f[0] for f in args.fetch), *([args.requirements] if args.requirements else [])):
        if escapes_root(p) or posixpath.normpath(p) in ("", ".") or _private_part(p) or not p.isprintable():
            raise QueueError(f"{p!r} must be a file inside the repository")
    outputs = list(dict.fromkeys(posixpath.normpath(o) for o in args.output))
    keep = list(dict.fromkeys(posixpath.normpath(k) for k in args.keep))
    fetch = [[posixpath.normpath(p), u, e] for p, u, e in args.fetch]
    requirements = posixpath.normpath(args.requirements) if args.requirements else None
    if not outputs:
        raise QueueError("name at least one --output FILE; everything else is lost when the machine stops")
    if max(len(outputs), len(fetch), len(keep)) > MAX_FILES:
        raise QueueError(f"at most {MAX_FILES} outputs, {MAX_FILES} kept files and {MAX_FILES} fetched inputs: pack them into one archive")
    if odd := [k for k in keep if k.startswith("-")]:
        raise QueueError(f"--keep {odd[0]}: a name that starts with - reads as an option")
    for path, url, want in fetch:
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or "@" in parts.netloc or not url.isprintable() or " " in url:
            raise QueueError(f"{path}: a fetched input needs a public https address, without a user name")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}|size:\d+", want):
            raise QueueError(f"{path}: say what to expect as sha256:<64 hex digits> or size:<bytes>")
    for p in args.apt:
        if not re.fullmatch(r"[a-z0-9][a-z0-9.+-]*(=[\w.+:~-]+)?", p):
            raise QueueError(f"--apt {p}: not a package name")
    if args.high_mem and args.machine == "L4":
        raise QueueError("--high-mem is for a CPU or T4 machine")
    hours = colab.max_hours if args.max_hours is None else args.max_hours
    units = USUAL_UNITS[args.machine] if args.max_units is None else args.max_units
    for name, v in (("hours", hours), ("units", units)):
        if not 0 < v < float("inf"):
            raise QueueError(f"--max-{name} must be a positive number")
    if (args.second is None) != (args.second_after is None):
        raise QueueError("a second choice needs both: --else MACHINE and --else-after HOURS")
    if args.second is not None and (args.second == args.machine or not 0 <= args.second_after <= 24):
        raise QueueError("--else names another machine than --machine, and --else-after is 0 to 24 hours")
    several = _machines(args, keep, hours)
    second = {"second": {"machine": args.second, "after_hours": args.second_after}} if args.second else {}  # only when named: earlier approvals stay
    return {**second, "provider": "colab", "machine": args.machine, "high_mem": args.high_mem, "larger_model": args.larger_model, "max_hours": hours,
            "max_units": units, "upload": args.upload, "fetch": fetch, "requirements": requirements,
            "apt": args.apt, "outputs": outputs, **({"keep": keep} if keep else {}), **({"machines": several} if several > 1 else {})}


def _machines(args: Any, keep: list[str], hours: float) -> int:
    """How many machines may work on this run, one after another. With files that hold its state, a run goes on by itself."""
    alone = args.larger_model or args.machine not in FREE_OF_SIGNATURE or args.second is not None
    if args.machines is None:
        return 1 if alone or not keep else min(MOST_MACHINES, math.ceil(hours * 3600 / PART_S) + 2)  # two more, for machines that Colab takes back
    if not 1 <= args.machines <= MOST_MACHINES:
        raise QueueError(f"--machines is 1 to {MOST_MACHINES}")
    if args.machines > 1 and not keep:
        raise QueueError("--machines needs --keep FILE: the next machine goes on from the file in which the job saves its state")
    if args.machines > 1 and alone:
        raise QueueError("--machines is for CPU and T4 runs, without --larger-model and without --else")
    return args.machines


# ---------------------------------------------------------------- the open-machine note
def note(folder: Path, **kw: Any) -> None:
    """What is needed to find and stop this run's machine, kept beside the run until the stop is confirmed. The run ledger says the
    same, but it can be damaged, or be an older one after a change of branch, while the machine goes on using units."""
    doc = {**(_note_of(folder) or {}), **kw}
    tmp = folder / "open.tmp"
    tmp.write_text(json.dumps(doc), encoding="utf-8")
    os.replace(tmp, folder / "open.json")


def _note_of(folder: Path) -> dict[str, Any] | None:
    try:
        doc = json.loads((folder / "open.json").read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError):
        return {}  # it is there and cannot be read: still an open machine


def settled(folder: Path, keep: str | None = None) -> None:
    for f in ("sessions.json", "sessions.json.lock", "sessions.kept.json", "job.tgz", "results.tgz", "start.py", "answer.json", "open.json", "kept.tgz"):
        if f != keep:
            (folder / f).unlink(missing_ok=True)


# ---------------------------------------------------------------- Colab, through Google's program
class Session:
    """One machine, in a session file of its own. Every answer is a fact or None (could not be learned)."""

    def __init__(self, program: str, folder: Path, name: str, account: str | None = None):
        self.program, self.folder, self.name, self.expected = program, folder, name, account
        self.alive = 0.0  # when Colab last showed the machine
        self.file, self.kept = folder / "sessions.json", folder / "sessions.kept.json"
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o700)  # Google's program keeps the machine's own short-lived key in this file

    def ask(self, *args: str, timeout: float = compute.TIMEOUT_S) -> tuple[int | None, str]:
        return compute._ask(self.program, "--config", str(self.file), *args, timeout=timeout)

    def account(self) -> str | None:
        """Which account is signed in, as a hash: another account does not see this machine, and must not be taken for its absence."""
        code, text = self.ask("whoami")
        m = re.search(r"^Email:\s+(\S+@\S+)$", text, re.M)
        return hashlib.sha256(m[1].lower().encode()).hexdigest() if code == 0 and m else None

    def usage(self) -> dict[str, Any] | None:
        code, text = self.ask("usage")
        return compute.read_usage(text) if code == 0 else None

    def machines(self, agree: bool = False) -> dict[str, dict[str, Any]] | None:
        """id -> machine. With `agree`, only when the number of machines in Colab's other answer is the same, and from the account
        that asked for the machine: the program can say "no active sessions" when it could not ask."""
        code, text = self.ask("sessions")
        found = {m["id"]: m for m in compute.read_machines(text)}
        if code != 0 or not (found or "No active sessions" in text):
            return None
        if agree:
            usage = self.usage()
            if usage is None or usage["count"] != len(found) or (self.expected and self.account() != self.expected):
                return None
        return found

    def here(self, ident: str) -> bool | None:
        found = self.machines()
        if found is None:
            return None
        if ident in found and found[ident]["name"] != self.name and self.kept.is_file():
            shutil.copyfile(self.kept, self.file)  # Google's program forgot a machine that is there
            self.machines()  # and renews its key for it
        if ident in found:
            self.alive = time.time()
            return True
        agreed = self.machines(agree=True)
        if agreed and ident in agreed:
            self.alive = time.time()
        return None if agreed is None else ident in agreed

    def keep(self) -> None:
        if self.file.is_file():
            shutil.copyfile(self.file, self.kept)

    def upload(self, local: Path, remote: str, between: Callable[[], None] = lambda: None) -> bool:
        for _ in range(2):
            between()
            if self.ask("upload", "-s", self.name, str(local), remote, timeout=600)[0] == 0:
                return True
        return False

    def download(self, remote: str, local: Path, timeout: float = 600) -> bool:
        local.unlink(missing_ok=True)
        return self.ask("download", "-s", self.name, remote, str(local), timeout=timeout)[0] == 0 and local.is_file()

    def read(self, remote: str) -> dict[str, Any] | None:
        local = self.folder / "answer.json"
        try:
            if not self.download(remote, local, compute.TIMEOUT_S) or local.stat().st_size > 1_000_000:
                return None
            doc = json.loads(local.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            return None
        return clean(doc) if isinstance(doc, dict) else None

    def stop(self, ident: str) -> bool:
        """True only when Colab's own answers no longer show the machine."""
        for n, wait in enumerate(STOP_WAITS):
            time.sleep(wait)
            self.ask("stop", "-s", self.name if n % 2 == 0 else ident, timeout=120)
            found = self.machines(agree=True)
            if found is not None and ident not in found:
                return True
            if found is not None:
                self.alive = time.time()
        return False


def clean(v: Any, depth: int = 0) -> Any:
    """What a machine wrote, as plain short values: it goes to a terminal and into a ledger that git keeps."""
    if isinstance(v, str):
        return "".join(c for c in v.encode("utf-8", "replace").decode("utf-8") if c.isprintable())[:300]
    if isinstance(v, bool) or v is None or (isinstance(v, int) and abs(v) < 2**53) or (isinstance(v, float) and math.isfinite(v)):
        return v
    if depth < 4 and isinstance(v, list):
        return [clean(x, depth + 1) for x in v[:400]]
    if depth < 4 and isinstance(v, dict):
        return {clean(str(k)): clean(x, depth + 1) for k, x in list(v.items())[:100]}
    return None


def flags_of(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """What the rules on the machine flagged, from a document that `clean` has read."""
    flags = doc.get("flags") if isinstance(doc.get("flags"), list) else []
    return [f for f in flags[:8] if isinstance(f, dict) and isinstance(f.get("kind"), str) and isinstance(f.get("text"), str)]


@contextmanager
def _unpacked(pack: Path, most: int) -> Iterator[tuple[tarfile.TarFile, dict[str, tarfile.TarInfo]]]:
    """What is in an archive that a machine packed: name -> regular file, after its sizes were added up."""
    with gzip.open(pack) as plain, tarfile.open(fileobj=(headers := _Headers(plain)), mode="r:") as t:
        members, total = {}, 0
        for m in t:
            total += m.size
            if m.size < 0 or total > most + 10_000_000 or len(members) > 10_000:
                raise Ended("failed", "collect", "the results are larger than what was agreed")
            if m.isreg():
                members[m.name] = m
        headers.most = None  # only declared sizes from here on, and their sum was checked
        yield t, members


def kept_of(folder: Path) -> dict[str, Any] | None:
    """The newest whole copy that was brought back while the job worked: {"time", "folder", "files": {path: sha256}}, and the one before."""
    try:
        doc = json.loads((folder / "kept.json").read_text(encoding="utf-8"))
        good = [k for k in (doc, doc.get("before")) if k and re.fullmatch(r"kept/\d+", k["folder"]) and isinstance(k["time"], str) and k["files"]
                and all(_inside(folder / k["folder"], rel) for rel in k["files"]) and all((folder / k["folder"] / rel).is_file() and _sha(folder / k["folder"] / rel) == want for rel, want in k["files"].items())]
    except (OSError, ValueError, RecursionError, KeyError, TypeError, AttributeError):
        return None
    good = [{n: k[n] for n in ("time", "folder", "files")} for k in good]
    return {**good[0], **({"before": good[1]} if good[1:] else {})} if good else None


def _inside(place: Path, rel: str) -> bool:
    """A regular file in this folder, with no link on the way to it: the note that names it can be edited."""
    from .fsutil import escapes_root

    return not escapes_root(rel) and not place.is_symlink() and not any((place / q).is_symlink() for q in _ups(posixpath.normpath(rel)))


def go_on(run: str, kept: dict[str, Any]) -> str:
    """How a new run starts from what this one had saved."""
    place, names = f"{FOLDER}/{run}/{kept['folder']}", list(kept["files"])
    lines = [f"saved while it worked, as of {kept['time']}: {', '.join(names)} in {place}"]
    if before := kept.get("before"):
        lines.append(f"the copy before it, as of {before['time']}, is in {FOLDER}/{run}/{before['folder']}, in case the last one was cut off while the job wrote it")
    lines.append("to go on from there, copy it into the project, then add the run again and name it with --upload too; that run needs its own approval:")
    for k in names:
        up = posixpath.dirname(k)
        lines.append("  " + (f"mkdir -p {shlex.quote(up)} && " if up else "") + f"cp {shlex.quote(f'{place}/{k}')} {shlex.quote(k)}")
    lines.append("  steward runs add ... " + " ".join(f"--upload {shlex.quote(k)} --keep {shlex.quote(k)}" for k in names) + " ...")
    return "\n".join(lines)


# ---------------------------------------------------------------- one run
class Run:
    def __init__(self, root: Path, item: dict[str, Any], run: str, stop: dict[str, int], emit: Callable[..., Any], log: Path,
                 until: float = 0.0, still: Callable[[], None] = lambda: None):
        """`until`: when the approval ends, and with it the asking for a machine. `still`: QueueError when the approval no longer stands."""
        self.until, self.still = until, still
        self.root, self.item, self.spec, self.run, self.stop, self.emit, self.log = root, item, item["remote"], run, stop, emit, log
        self.folder = root / FOLDER / run
        self.name = "steward-" + run.lower()
        self.began = time.time()
        self.machine: str | None = None
        self.before: dict[str, Any] | None = None
        self.ends: float | None = None
        self.archive = ""
        self.missing: list[str] = []
        self.unwritten = self.shorter = False
        self.base = 0.0
        self.kept_n = self.kept_bad = self.kept_now = 0
        self.last: dict[str, Any] = {}  # the status when the job had ended
        self.kept_said: set[str] = set()
        self.offline = False
        self.chained = self.further = False  # one of several machines, and not the first (remote_chain.py)
        self.source: dict[str, tuple[bytes, int]] | None = None  # what to send, when it is not read from the project
        self.first_kept: dict[str, Any] | None = None  # the state this machine started from
        self.session: Session | None = None
        self.clock = time.monotonic()  # beside the wall clock, which can be set back
        self.elapsed = 0.0  # as the machine itself counts
        self.collected = False
        self.all: dict[str, Any] | None = None  # what the account used just after this machine came
        self.facts: dict[str, Any] = {"provider": "colab", "program": None, "asked": self.spec["machine"], "machine": None, "stage": "request",
                                      "receipt": None, "rate_per_hour": None, "units": None, "units_at_most": None, "stop_confirmed": None, "outputs": {}}

    def say(self, text: str) -> None:
        print(f"steward: {text}", file=sys.stderr)
        self.log.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self.log.open("a", encoding="utf-8") as f:
                f.write(f"[steward {time.strftime('%H:%M:%SZ', time.gmtime())}] {text}\n")
        except OSError:  # a full disk must not get in the way of stopping the machine; it was said above
            pass

    def interrupted(self) -> None:
        if "sig" in self.stop:
            raise Ended("interrupted", self.facts["stage"], f"interrupted by {signal.Signals(self.stop['sig']).name}")

    def rest(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            self.interrupted()
            time.sleep(min(0.5, max(0.0, end - time.time())))
        self.interrupted()

    def connect(self) -> Session:
        program = compute.find()
        if program is None:
            raise Ended("failed", "request", compute.NEXT["missing"])
        version = compute.read_version(compute._ask(program, "version")[1])
        if version is None or not version[1]:
            raise Ended("failed", "request", compute.NEXT["version"])
        self.facts["program"] = version[0]
        return Session(program, self.folder, self.name, (_note_of(self.folder) or {}).get("account"))

    # -- the steps
    def pack(self, code: dict[str, str | None]) -> None:
        """One archive with the driver, its orders and the files, exactly as they were approved."""
        if self.source is None:
            if hashes(self.root, self.item) != code:
                raise Ended("failed", "upload", "a file changed after it was approved")
            source = {rel: approved_file(self.root / rel, want) for rel, want in code.items()}
        else:
            source = self.source
            code = {rel: hashlib.sha256(data).hexdigest() for rel, (data, _) in source.items()}
        r, cwd = self.spec, self.item["cwd"] or "."
        orders = {"run": self.run, "command": self.item["command"], "cwd": cwd, "files": code, "requirements": r["requirements"],
                  "fetch": [{"path": p, "url": u, "expect": e} for p, u, e in r["fetch"]], "apt": r["apt"], "outputs": r["outputs"],
                  "max_bytes": MAX_BYTES, "max_unpacked": MAX_UNPACKED, "keep": r.get("keep", []), "keep_s": KEEP_S, "keep_bytes": KEEP_BYTES}
        with tarfile.open(self.folder / "job.tgz", "w:gz") as t:
            def add(name: str, data: bytes, mode: int = 0o644) -> None:
                info = tarfile.TarInfo(name)
                info.size, info.mode = len(data), mode
                t.addfile(info, io.BytesIO(data))
            for rel, (data, mode) in source.items():
                add(f"work/{rel}", data, mode)
            add(f"work/{cwd}/.steward-run", self.run.encode())
            add("driver.py", (Path(__file__).parent / "remote_driver.py").read_bytes())
            add("log_watch.py", (Path(__file__).parent / "log_watch.py").read_bytes())
            add("spec.json", json.dumps(orders).encode())
        self.archive = _sha(self.folder / "job.tgz")

    def request(self, c: Session) -> None:
        r = self.spec
        self.before, others, c.expected = c.usage(), c.machines(agree=True), c.account()
        if self.before is None or others is None:
            raise NoMachine("Colab did not answer, or nobody is signed in; nothing was rented. See: steward compute status",
                            again=self.further or self.facts.get("requests", 1) > 1)  # at the first try the person is there and can help; later the connection may come back
        if c.expected is None and self.further:
            raise NoMachine("Colab does not say which account is signed in", True)
        if c.expected is None:
            raise Ended("failed", "request", "Colab does not say which account is signed in, so a stop could not be confirmed later; nothing was rented. "
                                             "See: colab whoami")
        self.interrupted()
        me = psutil.Process()
        try:
            compute_log.promise(self.run, c.expected, r["max_units"], self.before["balance"], time.time() + LONGEST_S)
        except compute_log.NotEnough as e:
            raise NoMachine(f"{e}; nothing was rented", False) from None
        except (OSError, ValueError):
            raise NoMachine("the units could not be set aside in this computer's record (a sandbox?); nothing was rented", False) from None
        note(self.folder, run=self.run, name=self.name, requested=time.time(), others=sorted(others), account=c.expected, pid=me.pid,
             pid_created=me.create_time())
        self.clock = time.monotonic()
        asked = self.began = time.time()  # the approved hours count from the request that got the machine
        self.emit("remote_requested", {"name": self.name, **({"machine": r["machine"]} if r["machine"] != self.item["remote"]["machine"] else {})})
        self.facts["stop_confirmed"] = False  # from here on a machine may exist, until we know better
        code, text = c.ask("new", "-s", self.name, *([] if r["machine"] == "cpu" else ["--gpu", r["machine"]]), *(["--high-mem"] if r["high_mem"] else []),
                           timeout=NEW_S)
        clear, n = bool(code and _CLEAR_NO.search(text)), 0
        while True:  # Colab can grant a machine after it gave an error: without a clear no, look until that is over
            if n < len(ASK_WAITS):
                time.sleep(ASK_WAITS[n])
            else:
                self.rest(POLL_S)
            n += 1
            late = time.time() - asked >= SETTLE_S  # before the look, so that the last look is after the time
            found = c.machines(agree=True)
            new = None if found is None else sorted(set(found) - set(others))
            mine = next((m for m in (found or {}).values() if m["name"] == self.name), None)
            if mine or (n >= len(ASK_WAITS) and (new or clear or late)):
                break
            if n == len(ASK_WAITS):
                self.say("Colab gave no clear answer to the request; looking for some minutes whether a machine appears")
        if mine is None:
            if new == [] and (clear or late):
                self.facts["stop_confirmed"] = None
                self.emit("remote_refused", {"name": self.name})
                settled(self.folder, "job.tgz")  # the packed job is sent when a later request gets a machine
                trouble = compute.trouble(text)
                raise NoMachine("Colab gave no machine. " + compute.NEXT[trouble], trouble != "sign_in", asked=trouble != "sign_in")
            raise Ended("failed", "request", "it is not clear whether Colab rented a machine" + (f"; new on the account: {', '.join(new)}" if new else ""))
        self.machine = mine["id"]
        self.facts["machine"] = mine
        now = c.usage()
        # never less than what this kind of machine is known to use; the higher sum when other machines changed meanwhile
        seen = now["rate"] - self.before["rate"] if now and now["count"] == self.before["count"] + 1 else now["rate"] if now else 0.0
        self.limit(max(round(seen, 4), expected_rate(r)))
        self.all, self.base = now, self.facts["rate_per_hour"]
        c.keep()
        note(self.folder, machine=mine, ends=self.ends, rate_per_hour=self.facts["rate_per_hour"])
        self.emit("remote_machine", {**mine, "rate_per_hour": self.facts["rate_per_hour"], "ends": round(self.ends or 0)})
        if (mine["hardware"].lower(), mine["shape"] == "High-RAM") != (r["machine"].lower(), r["high_mem"]):
            raise Ended("failed", "request", f"Colab gave a {mine['hardware']} machine ({mine['shape']}), not the one that was approved")

    def stands(self) -> None:
        try:
            self.still()
        except QueueError as e:
            raise NoMachine(f"{e}; nothing was rented", False) from None

    def obtain(self, c: Session) -> bool:
        """Ask for a machine until one is there, the approval ends, or the second choice is due. False: run it on this computer now."""
        first, n, second = time.time(), 0, self.spec.get("second")
        since = first  # of the machine that is asked for now
        while True:
            self.stands()
            if n and time.time() >= self.until:  # this computer may have slept during the pause
                raise NoMachine("the wait you set is over", False)
            self.facts["requests"] = self.facts.get("requests", 0) + 1
            try:
                self.request(c)
            except NoMachine as e:
                self.facts["waited_s"] = round(time.time() - first, 1)
                compute_log.release(self.run)
                if not e.again:
                    raise
                if e.asked:
                    compute_log.asked(self.spec["machine"], self.spec["high_mem"], False, time.time() - since)
                why, now = e.why, time.time()
            else:
                self.facts["waited_s"] = round(self.began - first, 1)
                compute_log.asked(self.spec["machine"], self.spec["high_mem"], True, self.began - since)
                return True
            pause, n = RETRY_WAITS[min(n, len(RETRY_WAITS) - 1)], n + 1
            due = first + second["after_hours"] * 3600 if second else None
            if due is not None and now >= due:
                if second["machine"] == "here":
                    self.stands()  # a request takes minutes, and this computer starts the job at once
                    self.emit("remote_moved", {"to": "here"})
                    self.say(f"{why}. The second choice that was approved: this computer")
                    return False
                self.say(f"{why}. Now asking for the second choice that was approved: {second['machine']}")
                self.spec, second = {**self.spec, "machine": second["machine"], "high_mem": False}, None
                self.facts["asked"] = self.spec["machine"]
                since, n = time.time(), 0
                continue
            if due is not None:
                pause = min(pause, due - now)
            if now + pause >= self.until:
                raise NoMachine(f"{why}. The approval, or the wait you set, ends before another try", False)
            self.say((f"{why}. " if n == 1 else "no machine yet. ") + f"Asking again in {duration(pause / 60)}; nothing is rented meanwhile, and Ctrl-C " + ("ends the run; its state stays here" if self.further else "now keeps the approval"))
            self.rest(pause)

    def limit(self, rate: float) -> None:
        self.facts["rate_per_hour"] = rate
        self.ends = self.began + min(self.spec["max_hours"] * 3600, self.spec["max_units"] / rate * 3600, PART_S if self.chained else math.inf)

    def start(self, c: Session) -> None:
        self.facts["stage"] = "upload"
        assert self.ends is not None
        if _sha(self.folder / "job.tgz") != self.archive:
            raise Ended("failed", "upload", "the archive changed on this computer before it was sent")
        if not c.upload(self.folder / "job.tgz", f"/content/{self.name}.tgz", self.interrupted):
            raise Ended("failed", "upload", "Colab did not take the files")
        self.facts["stage"] = "start"
        for _ in range(2):  # a second call finds the first one's work and starts nothing twice
            self.interrupted()
            life = self.ends - time.time()  # counted from now: the upload has used some of the approved time
            if life < 1:
                raise Ended("killed", "start", "the approved time was over before the job could start")
            text = START.replace("NAME", self.name).replace("SHA", self.archive).replace("LIFE", f"{life:.0f}")
            (self.folder / "start.py").write_text(text.replace("JOB", f"{life - min(RESERVE_S, life * 0.2):.0f}"))
            code, said = c.ask("exec", "-s", self.name, "-f", str(self.folder / "start.py"), "--timeout", "120", timeout=300)
            if "STEWARD the upload changed" in said:
                raise Ended("failed", "upload", "the files changed on their way")
            if code == 0 and "STEWARD " in said:
                return
        # no clear answer: the job may be running all the same, and following it will tell

    def watch(self, c: Session, n: int) -> None:
        """Every so often: does the machine use more than we thought? Then its time is shorter."""
        now = c.usage() if n % RATE_EVERY == RATE_EVERY - 1 else None
        rate = 0.0
        if now and now["count"] == 1:
            rate = now["rate"]
        elif now and self.all and now["count"] == self.all["count"]:  # as many machines as at first: a rise counts as this one's
            rate = self.base + now["rate"] - self.all["rate"]
        if rate > self.facts["rate_per_hour"] * 1.01:
            ends = self.ends or 0
            self.limit(rate)
            self.ends = min(ends, self.ends or 0)
            self.shorter = True
            note(self.folder, ends=self.ends, rate_per_hour=self.facts["rate_per_hour"])
            if self.chained:
                self.emit("remote_rate", {"rate_per_hour": self.facts["rate_per_hour"], "ends": round(self.ends)})
            self.say(f"the machine uses {rate:g} units an hour, more than expected; it ends earlier to stay inside the approved units")
        if self.shorter:  # the machine must know it too, for the time when nobody is connected
            life = max(1.0, (self.ends or 0) - time.time())
            (self.folder / "ends.txt").write_text(f"{life:.0f} {life - min(RESERVE_S, life * 0.2):.0f}")
            self.shorter = not c.upload(self.folder / "ends.txt", f"/content/{self.name}/ends.txt")

    def follow(self, c: Session) -> dict[str, Any]:
        """The receipt. A connection that comes and goes changes nothing on the machine."""
        assert self.machine
        self.facts["stage"] = "job"
        n, empty, seen, gone, phase, bad, told = 0, 0, False, 0, None, 0, set()
        while True:
            self.interrupted()
            there = c.here(self.machine)
            gone = gone + 1 if there is False else 0 if there else gone
            if gone >= 2:
                raise Ended("lost", "job", "the machine was gone before the results were here: its approved time was over, or Colab took it back")
            if there:
                st = c.read(f"/content/{self.name}/status.json")
                if st:
                    seen = True
                    if type(st.get("elapsed_s")) in (int, float):
                        self.elapsed = max(self.elapsed, float(st["elapsed_s"]))
                    if st.get("phase") != phase:
                        phase = st.get("phase")
                        self.say(f"on the machine: {str(phase)[:20]}")
                    for f in flags_of(st):
                        if f["kind"] not in told:
                            told.add(f["kind"])
                            self.say(f"look: {f['text']}")
                    if phase != "done":
                        self.fetch_kept(c, st)
                    if phase == "done":
                        if receipt := c.read(f"/content/{self.name}/receipt.json"):
                            self.last = st
                            return receipt
                        bad += 1
                        if bad >= 10:
                            raise Ended("failed", "collect", "the job ended, and its receipt cannot be read")
                elif not seen:
                    empty += 1  # counted in looks, not in time: this computer may have slept
                    if empty * POLL_S > START_S:
                        raise Ended("failed", "start", "the job did not start on the machine")
            if time.time() > (self.ends or 0) + LATE_S:
                raise Ended("killed", "job", "the approved time was over, and no results could be collected")
            self.watch(c, n)
            n += 1
            self.rest(GONE_S if gone else POLL_S)

    def fetch_kept(self, c: Session, st: dict[str, Any]) -> None:
        """The newest copy of the kept files, checked and put beside the run. Whatever is wrong with it, the run goes on, and the copy
        that is here stays."""
        told = st.get("kept")
        if not self.spec.get("keep") or not isinstance(told, dict):
            return
        if isinstance(why := told.get("trouble"), str) and why not in self.kept_said and len(self.kept_said) < 5:
            self.kept_said.add(why)
            self.say(f"the files to keep are not coming: {why}")
        n, want = told.get("n"), told.get("sha256")
        if type(n) is not int or not isinstance(want, str) or n == self.kept_n:
            return
        if n != self.kept_now:
            self.kept_now, self.kept_bad = n, 0
        try:
            if self.take_kept(c, n, want, st):
                self.kept_n = n
                return
            why = "they changed on their way"
        except Exception as e:  # noqa: BLE001 - an archive can be made to break the reading in any way, and the job must not end for it
            why, self.offline = e.why if isinstance(e, Ended) else type(e).__name__, False
        self.kept_bad += 1
        if self.kept_bad == 3:
            self.say(f"a copy of the files to keep {'could not be fetched; trying again' if self.offline else 'was refused: ' + why}")
        if self.kept_bad >= 3 and not self.offline:  # not again and again: wait for the next copy
            self.kept_n = n

    def last_kept(self, c: Session, patient: bool = False) -> None:
        """The state at the end of the job. A slow connection must not use up the time that the results need, unless the next machine starts
        from it: then it is worth waiting for as long as the machine lives."""
        for _ in range(1000 if patient else 2):
            began = time.time()
            if "sig" in self.stop or began > (self.ends or 0):
                return
            self.fetch_kept(c, self.last)
            if self.kept_n == self.kept_now or (time.time() - began > 30 and not patient):
                return
            if patient:
                try:
                    self.rest(POLL_S)
                except Ended:
                    return

    def take_kept(self, c: Session, n: int, want: str, st: dict[str, Any]) -> bool:
        from .fsutil import safe_write

        pack = self.folder / "kept.tgz"
        self.offline = not c.download(f"/content/{self.name}/kept-{n % 2}.tgz", pack, 120)
        if self.offline or pack.stat().st_size > KEEP_BYTES + 1_000_000 or _sha(pack) != want:
            return False
        with _unpacked(pack, KEEP_BYTES) as (t, members):  # only what was declared, whatever the archive holds
            got = {rel: t.extractfile(m).read() for rel in self.spec["keep"] if (m := members.get("out/" + rel))}
            tail = t.extractfile(m).read() if (m := members.get("log.txt")) else b""
        if not got:
            raise Ended("failed", "job", "none of the files to keep is in it")
        before = kept_of(self.folder)
        if before and before["files"] == {rel: hashlib.sha256(data).hexdigest() for rel, data in got.items()}:
            self.facts["kept"] = before  # the same again, as after a new start: the copy before it stays too
            pack.unlink(missing_ok=True)
            return True
        if self.chained and st["kept"].get("trouble"):  # the next machine must not start from a part of the state
            raise Ended("failed", "job", "not all of them could be copied on the machine")
        if self.chained and before and (gone := sorted(set(before["files"]) - set(got))):
            raise Ended("failed", "job", f"{', '.join(gone)} came before and is missing now")
        there = {int(p.name) for p in (self.folder / "kept").glob("*") if p.name.isdecimal()}
        place, name = f"{FOLDER}/{self.run}/", f"kept/{max(there, default=0) + 1}"  # a folder of its own: a copy that is here is never touched
        for rel, data in got.items():
            safe_write(self.root, f"{place}{name}/{rel}", data)
        safe_write(self.root, f"{place}kept.log", tail)
        times = [st.get("elapsed_s"), st["kept"].get("at")]
        age = max(0.0, times[0] - times[1]) if all(type(x) in (int, float) for x in times) else 0.0
        kept: dict[str, Any] = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - min(age, LONGEST_S))), "folder": name,
                                "files": {rel: hashlib.sha256(data).hexdigest() for rel, data in got.items()}}
        if before:
            kept["before"] = {k: before[k] for k in ("time", "folder", "files")}
        safe_write(self.root, f"{place}kept.json", json.dumps(kept).encode())  # last: from now on this copy counts
        if "kept" not in self.facts:
            self.say(f"saved here while the job works: {', '.join(got)} in {place}{name}")
        self.facts["kept"] = kept
        pack.unlink(missing_ok=True)
        for old in there - {int(k["folder"][5:]) for k in (kept, before, self.first_kept) if k and "folder" in k}:
            shutil.rmtree(self.folder / "kept" / str(old), ignore_errors=True)
        return True

    def tell_kept(self, finished: bool) -> None:
        """At the end of a run without results: what is here all the same, and how to go on from it."""
        if not self.spec.get("keep") or finished:
            return
        kept = self.facts.get("kept")
        if not self.collected and kept and kept["files"] != (self.first_kept or {}).get("files"):
            try:
                data = (self.folder / "kept.log").read_bytes()
                with self.log.open("ab") as f:
                    f.write(b"[the end of the log at the last copy]\n" + data + b"\n")
            except OSError:
                pass
        if self.chained:
            return
        self.say(go_on(self.run, kept) if kept else "none of the files to keep arrived before the end")

    def bring(self, c: Session, want: Any) -> Path:
        """The archive of results, tried again as long as the machine may live."""
        pack, wrong, gone = self.folder / "results.tgz", 0, 0
        while True:
            if c.download(f"/content/{self.name}/results.tgz", pack):
                if pack.stat().st_size <= MAX_BYTES + 1_000_000 and _sha(pack) == want:
                    return pack
                wrong += 1
            there = c.here(self.machine or "")
            gone = gone + 1 if there is False else 0
            if wrong >= 3:
                raise Ended("failed", "collect", "the results that arrived are not the ones the machine wrote")
            if gone >= 2:
                raise Ended("lost", "collect", "the machine was gone before the results were here: its approved time was over, or Colab took it back")
            if time.time() > (self.ends or 0) + LATE_S:
                raise Ended("killed", "collect", "the approved time was over, and the results could not be collected")
            self.rest(GONE_S if wrong or gone else POLL_S)

    def collect(self, c: Session, receipt: dict[str, Any]) -> tuple[str, int | None, str | None]:
        """Bring the results here, checked. Outputs of a job that did not finish stay beside the run, not in the project."""
        from .fsutil import safe_write

        self.facts["stage"] = "collect"
        self.facts["receipt"] = {k: receipt.get(k) for k in ("stage", "why", "exit", "machine", "installed", "packages_sha256", "fetched", "setup_s", "job_s",
                                                             "peak_mb", "log", "outputs", "results_sha256", "too_large_mb") if receipt.get(k) is not None}
        if flags := flags_of(receipt):
            self.facts["receipt"]["flags"] = flags
        if receipt.get("run") != self.run:
            raise Ended("failed", "collect", "the receipt is not of this run")
        if self.chained:  # before the machine is stopped: whoever takes the run up again must know how the job ended
            self.emit("remote_ended", {"stage": receipt.get("stage"), "exit": receipt.get("exit")})
        if not isinstance(receipt.get("results_sha256"), str):  # the machine could not pack anything: its reason is all there is
            status, code, why = self.judge(receipt)
            return (status, code, why) if status != "finished" else ("failed", None, "the machine packed no results")
        pack, told = self.bring(c, receipt["results_sha256"]), receipt.get("outputs") if isinstance(receipt.get("outputs"), dict) else {}
        self.unwritten = True  # from here on the only copy may be this archive: it is kept until everything is written
        sound: dict[str, tarfile.TarInfo] = {}
        with _unpacked(pack, MAX_UNPACKED) as (t, members):
            if "log.txt" in members:
                with self.log.open("ab") as f:
                    shutil.copyfileobj(t.extractfile(members["log.txt"]), f)
                self.collected = True
            for rel in self.spec["outputs"]:  # only what was declared, whatever the archive holds
                m = members.get("out/" + rel)
                if m is None or not told.get(rel):
                    self.missing.append(rel)
                    continue
                h = hashlib.sha256()
                f = t.extractfile(m)
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
                if h.hexdigest() != told[rel]:
                    raise Ended("failed", "collect", f"{rel} is not what the machine wrote")
                sound[rel] = m
            result = self.judge(receipt)
            place = "" if result[0] == "finished" else f"{FOLDER}/{self.run}/partial/"
            for rel, m in sound.items():
                safe_write(self.root, place + rel, t.extractfile(m).read())
        self.unwritten = False
        if result[0] == "finished":
            self.facts["outputs"] = {rel: told[rel] for rel in sound}
        elif sound:
            self.say(f"what it had written is in {place.rstrip('/')}")
        return result

    def judge(self, receipt: dict[str, Any]) -> tuple[str, int | None, str | None]:
        stage, why, code = receipt.get("stage"), str(receipt.get("why") or ""), receipt.get("exit")
        if stage == "deadline":
            return "killed", None, why
        if stage != "done" or not isinstance(code, int) or isinstance(code, bool):
            self.facts["stage"] = stage if stage in ("setup", "input", "job") else "driver"
            return "failed", None, f"{self.facts['stage']}: {why}"
        self.facts["stage"] = "done"
        if code != 0:
            return "failed", code if 0 < code < 256 else 128 - code if -128 < code < 0 else 1, None
        if receipt.get("too_large_mb"):
            return "failed", None, (f"the outputs are {receipt['too_large_mb']} MB; at most {MAX_BYTES // 10**6} MB packed and {MAX_UNPACKED // 10**6} MB "
                                    "unpacked can be brought back")
        if self.missing:
            return "failed", None, f"the job ended without writing {', '.join(self.missing)}"
        return "finished", 0, None

    # -- all of it
    def go(self, code: dict[str, str | None] | None, c: Session | None = None) -> Outcome:
        """`code`: the approved files; None to take up a run whose machine is already there."""
        result: tuple[str, int | None, str | None] = ("failed", None, None)
        peak = 0.0
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            c = self.session = c or self.connect()
            self.interrupted()
            if code is not None:
                self.pack(code)
                if not self.obtain(c):
                    self.facts["here"] = True
                    return Outcome("refused", None, time.time() - self.began, 0.0, None, {"remote": self.facts})
                self.interrupted()
                self.say(f"machine {self.machine}, {self.facts['rate_per_hour']:g} units an hour; it ends by itself after "
                         f"{duration(((self.ends or 0) - time.time()) / 60)}")
                self.start(c)
            receipt = self.follow(c)
            good = receipt.get("stage") == "done" and receipt.get("exit") == 0
            if not good:  # then the state is worth more than what the job had written
                self.last_kept(c, self.chained)
            try:
                result = self.collect(c, receipt)
            finally:
                if good or self.chained:
                    self.last_kept(c, self.chained and not good)
            peak = float(receipt["peak_mb"]) if isinstance(receipt.get("peak_mb"), (int, float)) else 0.0
        except Ended as e:
            self.facts["stage"] = e.stage
            result = (e.status, None, e.why)
        except Exception as e:  # noqa: BLE001 - whatever goes wrong here, the machine is stopped or reported below
            result = ("failed", None, f"the results arrived but could not be written ({type(e).__name__}); they are in {FOLDER}/{self.run}/results.tgz"
                      if self.unwritten else f"supervision error: {type(e).__name__}")
        finally:
            self.close(c)
        if self.machine:
            self.tell_kept(result[0] == "finished")
        details: dict[str, Any] = {"remote": self.facts}
        if "sig" in self.stop and result[0] == "interrupted":
            details["signal"] = self.stop["sig"]
        return Outcome(result[0], result[1], time.time() - self.began, peak, result[2], details)

    def close(self, c: Session | None) -> None:
        self._close(c)
        if self.facts["stop_confirmed"] is not False:  # else the machine may still use them
            if not (self.chained and self.machine):  # the next machine takes the promise over
                compute_log.release(self.run)
        else:  # nobody knows when it ends: its units stay aside for as long as Colab lets a machine live, or until `compute stop`
            account = (c.expected if c else None) or (_note_of(self.folder) or {}).get("account")
            compute_log.extend(self.run, time.time() + LONGEST_S, account, self.spec["max_units"])
        if self.machine is None and self.facts["stop_confirmed"] is None:
            settled(self.folder)

    def _close(self, c: Session | None) -> None:
        if c is not None and self.machine is not None:
            self.facts["stop_confirmed"] = c.stop(self.machine)
            self.facts["units_at_most"] = round(self.facts["rate_per_hour"] * (time.time() - self.began) / 3600, 2) if self.facts["rate_per_hour"] else None
            if self.facts["stop_confirmed"]:
                after = c.usage()
                if self.before and after and self.before["count"] == after["count"] == 0:  # else others used the account too
                    used, most = max(0.0, self.before["balance"] - after["balance"]), self.facts["units_at_most"] or 0.0
                    if used <= most * 1.2 + 0.5:  # else another machine came and went meanwhile
                        self.facts["units"] = round(used, 2)
                settled(self.folder, "results.tgz" if self.unwritten else None)
                self.say("the machine is stopped, and Colab confirms it")
        if self.facts["stop_confirmed"] is False and not self.chained:
            self.tell_open()

    def tell_open(self) -> None:
        try:
            note(self.folder, ended=True, unwritten=self.unwritten)
        except OSError:  # the note from before is still there, and names the machine
            pass
        self.say(MAY_RUN.format(run=self.run))


class _Headers:
    """The unpacked archive while its list of files is read: a header can ask for any amount of memory, so each read is limited."""

    def __init__(self, plain: Any):
        self.plain, self.most, self.left = plain, 1 << 20, 1 << 26

    def read(self, n: int = -1) -> bytes:
        if self.most is not None:
            self.left -= n
            if n < 0 or n > self.most or self.left < 0:
                raise Ended("failed", "collect", "the results are not an archive that Steward packed")
        return self.plain.read(n)

    def seek(self, *a: int) -> int:
        return self.plain.seek(*a)

    def tell(self) -> int:
        return self.plain.tell()


def approved_file(p: Path, want: str | None) -> tuple[bytes, int]:
    data = p.read_bytes()
    if hashlib.sha256(data).hexdigest() != want:
        raise Ended("failed", "upload", "a file changed after it was approved")
    return data, p.stat().st_mode & 0o755


def expected_rate(r: dict[str, Any]) -> float:
    return EXPECTED_RATE[r["machine"], bool(r["high_mem"])]


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


MAY_RUN = ("!! THE MACHINE MAY STILL BE RUNNING and using units. Try: steward compute stop {run}. Or open " + compute.SITE + " (Runtime, Manage sessions)")


# ---------------------------------------------------------------- afterwards
def state(root: Path, entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """run -> what the run ledger and the note beside the run say about each run that asked Colab for a machine."""
    out: dict[str, dict[str, Any]] = {}
    for e in entries:
        kind, run = e.get("kind"), str(e.get("run"))
        if kind == "started" and e.get("remote"):
            out[run] = {"started": e, "keeper": e, "requested": None, "machine": None, "outcome": None, "stopped": False, "note": None, "parts": []}
        elif run not in out:
            continue
        elif kind == "remote_requested":
            out[run].update(requested=_epoch(e["time"]), asked=e.get("machine"), machine=None, stopped=False, ended=None)
        elif kind == "remote_rate" and out[run]["machine"]:
            out[run]["machine"] = {**out[run]["machine"], "rate_per_hour": e.get("rate_per_hour"), "ends": e.get("ends")}
        elif kind == "remote_ended":
            out[run]["ended"] = {"stage": e.get("stage"), "exit": e.get("exit")}
        elif kind == "remote_next":  # that machine is confirmed gone; another one goes on
            out[run].update(requested=None, machine=None, stopped=False, ended=None)
            out[run]["parts"].append({k: e.get(k) for k in ("n", "machine", "status", "why", "used_s", "units_at_most", "units", "saved", "new")})
        elif kind in ("remote_moved", "remote_refused"):  # the approved second choice, this computer; or a request that rented nothing
            out[run]["requested"] = None
        elif kind == "remote_machine":
            out[run]["machine"] = e
        elif kind == "remote_resumed":
            out[run]["keeper"] = e
        elif kind == "remote_stopped":
            out[run]["stopped"] = True
        elif kind in ("outcome", "interrupted"):
            out[run]["outcome"] = e
    for p in sorted((root / FOLDER).glob("*/open.json")):
        doc = _note_of(p.parent)
        if doc is None or not re.fullmatch(r"[A-Za-z0-9-]{1,80}", p.parent.name):  # not a folder that Steward made
            continue
        s = out.setdefault(p.parent.name, {"started": None, "keeper": doc, "requested": None, "machine": None, "outcome": None, "stopped": False, "note": None, "parts": []})
        s["note"], s["requested"] = doc, s["requested"] or doc.get("requested") or p.stat().st_mtime
        s["machine"] = s["machine"] or doc.get("machine")
    return out


def followed(s: dict[str, Any]) -> bool:
    """Is the steward process that looks after this run still there?"""
    pid = s["keeper"].get("pid")
    try:
        return isinstance(pid, int) and abs(psutil.Process(pid).create_time() - (s["keeper"].get("pid_created") or 0)) < 1
    except psutil.Error:
        return False


def between(s: dict[str, Any]) -> bool:
    """No machine now, and the run is not over: another machine would go on from what was saved."""
    return bool(s["parts"]) and s["outcome"] is None and not s["requested"]


def is_settled(s: dict[str, Any]) -> bool:
    """No machine was asked for, or it is confirmed gone. A note that is still there counts as open, unless the ledger settled it."""
    if s["stopped"]:
        return True
    if not s["requested"]:
        return True
    if s["outcome"] is None:
        return False
    told = s["outcome"].get("remote")
    return told.get("stop_confirmed") is not False if isinstance(told, dict) else s["note"] is None


def open_runs(root: Path, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The runs whose machine may still be running with nobody looking after it, each with the one command to give."""
    out = []
    for run, s in state(root, entries).items():
        if between(s):
            if not followed(s):
                out.append({"run": run, "command": f"steward compute resume {run}", "between": True})
            continue
        if is_settled(s) or (s["outcome"] is None and not (s["note"] or {}).get("ended") and followed(s)):
            continue
        again = s["outcome"] is None and s["started"] and s["machine"] and not (s["note"] or {}).get("ended")
        out.append({"run": run, "command": f"steward compute {'resume' if again else 'stop'} {run}"})
    return out


def left_text(rows: list[dict[str, Any]]) -> list[str]:
    return [f"Run {r['run']} stopped between two Colab machines; no machine is running, its state is saved here -> {r['command']}" if r.get("between")
            else f"!! The Colab machine of run {r['run']} may still be running and using units -> {r['command']}" for r in rows]


def _find(root: Path, cfg: Any, run: str) -> dict[str, Any]:
    from .run_queue import run_entries

    s = state(root, run_entries(root, cfg)).get(run)
    if s is None:
        raise QueueError(f"{run} is not a recorded run on Colab")
    if s["outcome"] is None and not (s["note"] or {}).get("ended") and followed(s):
        raise QueueError(f"{run} is being followed by another steward process; stop that one instead")
    return s


def _ledger(root: Path, cfg: Any) -> Any:
    from .ledger import Ledger
    from .run_queue import _section

    return Ledger(root / _section(cfg).ledger, "runs", cfg.steward.repo_id)


def stop_run(root: Path, cfg: Any, run: str, none_of_these: bool = False) -> str | None:
    """Stop the one machine recorded for this run. What to say when it is settled, None when Colab does not confirm it."""
    from . import remote_chain
    from .ledger import LedgerError

    s, folder = _find(root, cfg, run), root / FOLDER / run
    if between(s):
        _ledger(root, cfg).append("interrupted", {"run": run})
        remote_chain.finish(folder)
        settled(folder)
        compute_log.release(run)
        if kept := kept_of(folder):
            print("steward: " + go_on(run, kept), file=sys.stderr)
        return f"run {run}: ended; no machine of it was running"
    if is_settled(s):
        return f"run {run} was settled before; there is no machine of it to stop"
    program = compute.find()
    if program is None:
        raise QueueError(compute.NEXT["missing"])
    known = s["note"] or {}
    c = Session(program, folder, "steward-" + run.lower(), known.get("account"))
    ident, said_by_person = s["machine"]["id"] if s["machine"] else None, False
    if ident is None:  # the request was cut short: ours is the one under our name, or it never was
        found = c.machines(agree=True)
        if found is None:
            return None
        ident = next((i for i, m in found.items() if m["name"] == c.name), None)
        if ident is None:
            if none_of_these:
                from . import rtc

                if not rtc.is_human():
                    raise QueueError("only a person, at a terminal, can say that no machine on the account belongs to this run")
                said_by_person = bool(found)
            elif strange := sorted(i for i, m in found.items() if m["name"] is None and i not in known.get("others", [])):
                raise QueueError(f"Colab runs {', '.join(strange)}, which Steward cannot match to {run}, and it stops only what it knows: look at "
                                 f"{compute.SITE} (Runtime, Manage sessions). Stop it there if nobody needs it, then give this command again. If it belongs to "
                                 f"something else, a person says so: steward compute stop {run} --none-of-these")
            left = s["requested"] + SETTLE_S - time.time()
            if left > 0:
                raise QueueError(f"Colab shows no machine of {run} yet, but its request can still succeed: give this command again in {left / 60 + 1:.0f} min")
    if ident is not None and not c.stop(ident):
        return None
    if s["started"]:
        try:
            _ledger(root, cfg).append("remote_stopped", {"run": run, "machine": ident, "stop_confirmed": not said_by_person,
                                                          **({"settled_by": "a person at a terminal"} if said_by_person else {})})
            if s["outcome"] is None:
                _ledger(root, cfg).append("interrupted", {"run": run})
        except LedgerError as e:  # the machine is gone all the same
            print(f"steward: the stop could not be written to the run ledger: {e}", file=sys.stderr)
    settled(folder, "results.tgz" if known.get("unwritten") else None)
    remote_chain.finish(folder)
    compute_log.release(run)
    if said_by_person:
        return f"run {run}: settled, because a person said that no machine on the account belongs to it"
    if (s["outcome"] or {}).get("status") != "finished" and (kept := kept_of(folder)):
        print("steward: " + go_on(run, kept), file=sys.stderr)
    if ident and not known.get("account"):
        return f"run {run}: the account that is signed in now shows no such machine; Steward no longer knows whether it is the account that asked for it"
    return f"run {run}: its machine is gone, and Colab confirms it" if ident else f"run {run}: Colab confirms that no machine of it is running"


def resume(root: Path, cfg: Any, run: str) -> Outcome:
    """Take up a run whose steward process ended: ask Colab first, then follow, collect and stop as usual."""
    from . import remote_chain
    from .fsutil import owner_lock, release_owner_lock
    from .run_queue import _section
    from .runner import StopSignals

    s, led = _find(root, cfg, run), _ledger(root, cfg)
    if s["started"] is None:
        raise QueueError(f"the run ledger does not hold {run}, or is not intact; its machine can still be stopped: steward compute stop {run}")
    if s["outcome"] is not None:
        raise QueueError(f"{run} already has an outcome: {s['outcome'].get('status', 'interrupted')}")
    if s["machine"] is None and not between(s):
        raise QueueError(f"{run} ended before its machine was known: steward compute stop {run}")
    lock = owner_lock(root, f"run-{run}")
    if lock is None:
        raise QueueError(f"{run} is being taken up by another process")
    try:
        with StopSignals() as held:
            s = _find(root, cfg, run)  # again, now that nobody else can take it up
            e = s["started"]
            log = f"{_section(cfg).logs.rstrip('/')}/{run}.log"
            chain, code = None, {}
            if e["remote"].get("machines"):
                chain, code = remote_chain.taken_up(root, cfg, s, run, held.stop, lambda kind, body: led.append(kind, {"run": run, **body}), root / log)
            if chain and between(s):
                try:
                    chain.machine().connect()
                except Ended as x:
                    raise QueueError(f"{x.why}. The run is not touched; try again: steward compute resume {run}") from None
                return _record(root, led, run, log, _resumed(led, run, lambda: chain.go(code)))
            job = chain.machine() if chain else Run(root, {"remote": e["remote"], "command": e["command"], "cwd": None}, run, held.stop, lambda *a: None, root / log)
            if s.get("asked"):  # the second choice
                job.spec = {**job.spec, "machine": s["asked"], "high_mem": False}
                job.facts["asked"] = s["asked"]
            job.machine, job.began = s["machine"]["id"], s["requested"]
            if chain:  # what this machine started from, not what it has saved since
                job.first_kept = {"files": chain.parts[-1]["saved"]} if chain.parts and chain.parts[-1]["saved"] else None
            kept = s["note"] or {}  # the note is written first; steward may have ended before the ledger had the machine
            known = [float(v) for v in (s["machine"].get("ends"), kept.get("ends")) if v]
            if not known:
                raise QueueError(f"it is not known how long the machine of {run} may run: steward compute stop {run}")
            job.ends = min(known)
            job.facts.update(machine={k: s["machine"].get(k) for k in ("id", "name", "hardware", "shape")}, rate_per_hour=max((float(v) for v in (s["machine"].get("rate_per_hour"), kept.get("rate_per_hour")) if v), default=None),
                             stop_confirmed=False, resumed=True)
            if before := kept_of(job.folder):
                job.facts["kept"] = before
            if chain and s.get("ended"):
                job.facts["receipt"] = s["ended"]
            try:
                c = job.connect()
            except Ended as x:  # nothing was learned about the run, so nothing is recorded about it
                raise QueueError(f"{x.why}. The run is not touched; try again: steward compute resume {run}") from None
            return _record(root, led, run, log, _resumed(led, run, lambda: chain.go(code, job, c) if chain else job.go(None, c)))
    finally:
        release_owner_lock(root, f"run-{run}", lock)


def _resumed(led: Any, run: str, go: Callable[[], Outcome]) -> Outcome:
    me = psutil.Process()
    led.append("remote_resumed", {"run": run, "pid": me.pid, "pid_created": me.create_time()})
    o = go()
    o.details["remote"]["resumed"] = True
    return o


def _record(root: Path, led: Any, run: str, log: str, o: Outcome) -> Outcome:
    from .runner import sha_file

    got = o.details["remote"]["outputs"]
    flags = (o.details["remote"].get("receipt") or {}).get("flags")
    led.append("outcome", {"run": run, "status": o.status, "exit_code": o.exit_code, "duration_s": round(o.duration_s, 3), "peak_rss_mb": o.peak_rss_mb,
                           "breached": o.breached, "log": log, "log_sha256": sha_file(root / log), "metrics": None, "metrics_text": None, "metrics_file": None,
                           "outputs": got, "outputs_mtime_ns": {p: (root / p).stat().st_mtime_ns for p in sorted(got) if (root / p).is_file()},
                           "actual_min": round(o.duration_s / 60, 3), "remote": o.details["remote"], **({"flags": flags} if flags else {})})
    return o


def _epoch(text: str) -> float:
    from .run_queue import _time

    return _time(text).timestamp()
