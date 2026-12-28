"""Cloud compute, part A of 1.7.0 (RELEASE_v1.7.0_SPEC §2): is Google Colab ready to use, what is left, what is running.

`setup` and `status` only read: they install nothing, sign nobody in, and rent or stop no machine. `resume` and `stop` belong to a
recorded run (remote.py) and touch the machine of that run only. Google's own `colab` program holds the
sign-in. Its input is closed, so it cannot ask for anything, and its text is never shown or kept, because it can hold a
sign-in link: only the fields matched below leave this module. What could not be learned is `unknown`, never zero."""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
import socket
import subprocess
from pathlib import Path
from typing import Any

from .interface import add_json_format, wants_json, write_json
from .status import EXIT_DATAERR, EXIT_INCOMPLETE, EXIT_OK, EXIT_UNKNOWN, EXIT_USAGE

TESTED = "0.8"  # the release line of the program this was tested with
INSTALL = "uv tool install google-colab-cli==0.8.1"
SITE = "https://colab.research.google.com"
TIMEOUT_S = 45
SETUP = "steward compute setup colab"
_VERSION = re.compile(r"^Version: (\d+)\.(\d+)(\.\w+)*$", re.M)
_BALANCE = re.compile(r"^Current balance: (-?\d+(?:\.\d+)?) compute units$", re.M)
_RATE = re.compile(r"^Usage rate: (\d+(?:\.\d+)?)/hr$", re.M)
_COUNT = re.compile(r"^Active assignments: (\d+)$", re.M)
_MACHINE = re.compile(r"^\[(?P<name>[^\]\n]*)\] (?P<id>[\w.-]+) \| Hardware: (?P<hardware>[\w .-]+?) \| Shape: (?P<shape>[\w .-]+?) \|", re.M)
_SIGN_IN = re.compile(r"To authorize colab-cli|Enter the authorization code", re.I)
_KEYCHAIN = re.compile(r"Could not read the OAuth token", re.I)
_TERMS = re.compile(r"Terms of Service", re.I)
_REFUSED = re.compile(r"Allocation refused|temporarily unavailable|too many active sessions", re.I)


def find() -> str | None:
    """The program on PATH, or where uv and pipx put it (an editor's PATH often lacks that folder)."""
    beside = Path.home() / ".local" / "bin" / "colab"
    return shutil.which("colab") or (str(beside) if beside.is_file() and os.access(beside, os.X_OK) else None)


def _ask(program: str, *args: str, timeout: float = TIMEOUT_S) -> tuple[int | None, str]:
    """In a session of its own, so that Ctrl-C reaches Steward and not a request that is half done; one request, no retries."""
    try:
        r = subprocess.run([program, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=timeout,
                           start_new_session=True, env={**os.environ, "COLAB_CLI_ASSIGN_RETRIES": "0"})
        return r.returncode, r.stdout + "\n" + r.stderr
    except (OSError, subprocess.TimeoutExpired):
        return None, ""


def _online() -> bool:
    try:
        socket.create_connection(("oauth2.googleapis.com", 443), timeout=5).close()
        return True
    except OSError:
        return False


def trouble(text: str) -> str:
    """Why the program did not do it: `sign_in`, `terms` (or no machine: Google gives one message for both), `refused`, `no_answer`."""
    for name, pattern in (("no_answer", _KEYCHAIN), ("sign_in", _SIGN_IN), ("terms", _TERMS), ("refused", _REFUSED)):
        if pattern.search(text):
            return name
    return "no_answer"


def read_version(text: str) -> tuple[str, bool] | None:
    m = _VERSION.search(text)
    return (m[0].removeprefix("Version: "), f"{m[1]}.{m[2]}" == TESTED) if m else None


def read_usage(text: str) -> dict[str, Any] | None:
    balance, rate, count = (p.search(text) for p in (_BALANCE, _RATE, _COUNT))
    return {"balance": float(balance[1]), "rate": float(rate[1]), "count": int(count[1])} if balance and rate and count else None


def read_machines(text: str) -> list[dict[str, Any]]:
    return [{"id": m["id"], "name": None if m["name"] == "?" else "".join(c for c in m["name"] if c.isprintable()), "hardware": m["hardware"], "shape": m["shape"]} for m in _MACHINE.finditer(text)]


def look(state_dir: Path) -> dict[str, Any]:
    """What Colab says now. `problem` is None only when the balance, the rate and every machine are known."""
    found: dict[str, Any] = {"program": None, "supported": None, "signed_in": None, "balance": None, "rate_per_hour": None, "machines": None, "problem": None}
    program = find()
    if program is None:
        return {**found, "problem": "missing"}
    _, text = _ask(program, "version")
    version = read_version(text)
    if version is None:
        return {**found, "problem": "unreadable"}
    found["program"], found["supported"] = version
    if not found["supported"]:
        return {**found, "problem": "version"}
    # A session file of our own: `colab sessions` tidies the file it reads, and the person's own is not ours to change.
    state_dir.mkdir(parents=True, exist_ok=True)
    # One after the other: each may renew the sign-in, and on macOS that deletes it and adds it again.
    usage = _ask(program, "usage")
    known = read_usage(usage[1]) if usage[0] == 0 else None
    if known is None:
        problem = trouble(usage[1])
        if problem == "sign_in" and not _online():  # without a connection it cannot renew its token, and asks for a new sign-in
            problem = "no_answer"
        return {**found, "signed_in": False if problem == "sign_in" else None, "problem": problem}
    found.update(signed_in=True, balance=known["balance"], rate_per_hour=known["rate"])
    sessions = _ask(program, "--config", str(state_dir / "colab-sessions.json"), "sessions")
    machines = read_machines(sessions[1])
    # The program can say "no active sessions" when it could not ask, so the list counts only when both answers agree.
    if sessions[0] != 0 or len(machines) != known["count"]:
        return {**found, "problem": "machines"}
    return {**found, "machines": machines}


NEXT = {
    "missing": f"The colab program is not installed. In your terminal: {INSTALL}",
    "unreadable": f"The program named colab gives no version that Steward can read; it may be another program. Google's: {INSTALL}",
    "version": f"Steward is tested with colab {TESTED}.x only. In your terminal: {INSTALL}",
    "sign_in": f"Nobody is signed in to Colab on this computer. What Google asks for, and how to sign in: {SETUP}",
    "terms": f"Open {SITE} once in your browser and accept Colab's terms, then try again",
    "refused": "Colab refused the request. Wait a little, then try again",
    "no_answer": "Colab gave no usable answer. Check the connection, then try again; colab usage shows the reason",
    "machines": f"Colab's two answers about running machines do not agree. Try again, or look at {SITE} (Runtime, Manage sessions)",
}


def _state(root: Path) -> Path:
    return root / ".steward" / "compute"


def _colab(cfg: Any) -> Any:
    return cfg.compute.colab if cfg.compute else None


def status(root: Path, cfg: Any) -> dict[str, Any]:
    from .remote import open_runs, state
    from .run_queue import run_entries

    on = _colab(cfg) is not None
    seen = look(_state(root)) if on else {**dict.fromkeys(("program", "supported", "signed_in", "balance", "rate_per_hour", "machines")), "problem": "off"}
    entries = run_entries(root, cfg)
    # Google's program knows a name only in the session file that opened the machine, and each run has its own
    ours = {s["machine"]["id"]: s["machine"].get("name") for s in state(root, entries).values() if s["machine"] and s["machine"].get("id")}
    seen["machines"] = seen["machines"] and [{**m, "name": m["name"] or ours.get(m["id"])} for m in seen["machines"]]
    step = f"Colab is off in this project. To see how to turn it on: {SETUP}" if not on else NEXT.get(seen["problem"])
    return {"provider": "colab", "enabled": on, **seen, "next": step, "open_runs": open_runs(root, entries), "checked": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}


def _status_text(doc: dict[str, Any]) -> str:
    from .remote import left_text

    if not doc["enabled"]:
        return "\n".join([*left_text(doc["open_runs"]), doc["next"]])
    lines = [f"Google Colab (program {doc['program'] or 'not found'})"]
    if doc["signed_in"]:
        left, rate = doc["balance"], doc["rate_per_hour"]
        lines.append(f"  units left   {left:g}" + (f", about {left / rate:.0f} h at the rate now" if rate else ""))
        lines.append(f"  used now     {rate:g} an hour")
        if doc["machines"] is None:
            lines.append("  machines     unknown")
        else:
            lines.append(f"  machines     {len(doc['machines']) or 'none running'}" + (" running" if doc["machines"] else ""))
            lines += [f"    {m['hardware']}, {m['shape']}  {m['name'] or 'not started by this project'}  ({m['id']})" for m in doc["machines"]]
    return "\n".join(lines + left_text(doc["open_runs"]) + ([f"Next: {doc['next']}"] if doc["next"] else []))


CONFIG = """  [compute.colab]
  upload = ["scripts/**"]         # the only files that may leave this computer
  accelerators = ["cpu", "T4"]    # other machines are refused
  max_hours = 6"""


def setup(root: Path, cfg: Any) -> tuple[bool, str]:
    """The steps in order, and whether everything that can be checked from here is done."""
    seen, colab = look(_state(root)), _colab(cfg)
    program = seen["supported"] is True
    signed = seen["signed_in"] is True
    out = ["Connect Google Colab", ""]

    def step(done: bool | None, title: str, *more: str) -> None:
        out.append(f"  [{'x' if done else ' ' if done is False else '?'}] {title}")
        out.extend(f"      {m}" for m in more)

    step(program, f"the colab program{' ' + seen['program'] if seen['program'] else ''}", *([] if program else [NEXT[seen["problem"]]]))
    if signed:
        step(True, "signed in on this computer", "one sign-in serves every project here; to see which account: colab whoami")
    else:
        out_now = seen["problem"] == "sign_in"
        step(False if out_now else None, "signed in on this computer",
             "Google asks for wide access: your Google Cloud data and files the program makes in your Drive, besides Colab.",
             "The sign-in stays in Google's program. Steward never reads or keeps it.",
             "If that is fine, in your terminal: colab usage" if out_now else NEXT[seen["problem"]] if program else "This comes after the program.")
    step(None, "Colab's terms accepted", f"cannot be checked from here: open {SITE} once in your browser")
    step(colab is not None, "turned on in this project", *([] if colab else ["add to steward.toml:", *CONFIG.splitlines()]))
    if colab is not None and not colab.upload:
        out.append("      no file may leave this computer yet: [compute.colab] upload is empty")
    ready = program and signed and colab is not None
    out += ["", "Everything that can be checked from here is done. See what is left and running: steward compute status" if ready else f"When a step is done, run {SETUP} again."]
    return ready, "\n".join(out)


def add_parser(sub, common, parser_class) -> None:
    p = sub.add_parser("compute", parents=[common], help="cloud compute you already have (Google Colab): connect it, see what is left and running")
    q = p.add_subparsers(dest="compute_command", required=True, parser_class=parser_class)
    s = q.add_parser("setup", parents=[common], help="the steps to connect a provider, and which are done; changes nothing")
    s.add_argument("provider", choices=["colab"])
    st = q.add_parser("status", parents=[common], help="units left, the rate now, and every machine still running")
    add_json_format(st, "compute status")
    r = q.add_parser("resume", parents=[common], help="take up a Colab run whose steward process ended: follow it, collect, stop the machine")
    r.add_argument("run", metavar="RUN_ID")
    x = q.add_parser("stop", parents=[common], help="stop the one machine recorded for a run, and confirm that it is gone")
    x.add_argument("run", metavar="RUN_ID")
    from .compute_options import add_parser as options_parser

    options_parser(q, common)
    x.add_argument("--none-of-these", action="store_true", help="a person confirms: no machine now on the account belongs to this run")


def _run_command(args: argparse.Namespace, root: Path, cfg: Any) -> int:
    import sys

    from . import remote
    from .ledger import LedgerError
    from .run_queue import QueueError

    try:
        if args.compute_command == "stop":
            if said := remote.stop_run(root, cfg, args.run, args.none_of_these):
                print(said)
                return EXIT_OK
            print(f"steward: {remote.MAY_RUN.format(run=args.run)}", file=sys.stderr)
            return EXIT_UNKNOWN
        o = remote.resume(root, cfg, args.run)
    except QueueError as e:
        print(f"steward: {e}", file=sys.stderr)
        return EXIT_USAGE
    except LedgerError as e:
        print(f"steward: {e}", file=sys.stderr)
        return EXIT_DATAERR
    print(f"steward: run {args.run} {o.status}" + (f" ({o.breached})" if o.breached else ""), file=sys.stderr)
    return o.exit_code if o.exit_code is not None else 1


def command(args: argparse.Namespace, config) -> int:
    root, cfg = config(args)
    if cfg is None:
        return EXIT_USAGE
    if args.compute_command == "setup":
        ready, text = setup(root, cfg)
        print(text)
        return EXIT_OK if ready else EXIT_INCOMPLETE
    if args.compute_command in ("resume", "stop"):
        return _run_command(args, root, cfg)
    if args.compute_command in ("options", "check"):
        import sys

        from . import compute_options
        from .run_queue import QueueError

        try:
            free, said = (True, compute_options.show(args, root, cfg)) if args.compute_command == "options" else compute_options.check_now(root, cfg, args.machine)
        except QueueError as e:
            print(f"steward: {e}", file=sys.stderr)
            return EXIT_USAGE
        print(said)
        return EXIT_OK if free else EXIT_UNKNOWN
    doc = status(root, cfg)
    if wants_json(args):
        write_json(args, doc)
    else:
        print(_status_text(doc))
    return EXIT_OK if doc["problem"] in (None, "off") else EXIT_UNKNOWN
