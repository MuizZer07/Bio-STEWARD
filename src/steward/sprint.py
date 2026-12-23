"""Supervised sprints (0.13.0; DESIGN_BRIEF_sprint §2 - §3; SP1 - SP6; 0.21.0: STW-051 - STW-053).

A sprint is an ordered list of tasks for a window of time (`development/sprints/<id>.toml`). Each task names the agent
that does it (an adapter: claude-code, codex, antigravity, muse or shell), the permissions it runs with, what it waits for,
its limits and the commands that decide it is done. `steward sprint start` dispatches each task when its order comes
(`dispatch = "order"`, the default: only after `steward sprint go TASK`) or when its dependencies are done
(`"auto"`), each in its own git worktree and branch, through `steward run`, so the watchdog, limits and run ledger
apply unchanged. Every change is a line in the sprint's hash-chained ledger (`development/sprints/<id>.jsonl`).

**Done is decided by the task's commands, never by the agent.** Steward starts agents; it never merges, approves or
signs for them: each done task's branch waits for the human.

0.21.0: each agent adapter maps the task's `permissions` (and its `allow` / `deny` lists) to that agent's own flags,
with a default deny list no task can remove (STW-051); Codex's work is committed after it exits, since its sandbox
cannot write `.git` (S4). Each task's output goes to `.steward/sprints/<id>/<task>.log`, linked from the ledger with
its run (STW-052, S7). The dispatcher reads the sprint file again before each dispatch (S1), but only while no
task runs or on the human's `steward sprint reload` order; a running task keeps the definition it started with
(W12b, F7).

0.23.0 (STW-061 D02): `agent = "auto"` gives a task to the first available worker of `[delegation]`. A run that ends
in "cannot run" (a usage limit, not signed in, not installed, a sandbox that did not start) is recorded as
`redelegated` and started again on the same branch with the next agent, as `on_limit` says, or waits until the
earliest reset time (`waiting`). A worker's task that passes its done commands ends in `review`, with a review brief
for the master, until `steward sprint accept` (done) or `steward sprint rework` (back to an agent). A task run by the
master, or without `[delegation]`, ends in done as before.

0.25.0 (Q06): Antigravity's headless ending with a refused command ("permission ... auto-denied") is a "cannot run"
ending: its uncommitted work is committed, as Codex's is, and the task re-delegated. A done command written as
`{ command = "...", serial = true }`, or any done command of a task that requires a display, takes the sprint's
serial lock (`.steward/sprints/<id>/serial.lock`), so parallel tasks run such checks one at a time.
"""

from __future__ import annotations

import datetime as dt
import errno
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import time
import tomllib
from collections import deque
from dataclasses import asdict, dataclass
from math import ceil, fsum
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Literal

from pydantic import Field, ValidationError, field_validator, model_validator

from .fsutil import SAFE_GIT_CONFIG
from .models import Strict, Text
from . import unattended as _unattended
from .unattended import SprintEnvelope

DIR = "development/sprints"
WORK = ".steward/sprints"  # worktrees (by default) and task logs; git-ignored
MB = 1024 * 1024
INDEX_MARKER = ".metadata_never_index"
ADAPTERS = ("claude-code", "codex", "antigravity", "muse", "shell")
AUTO = "auto"  # D02 (STW-061): the first available worker of [delegation] takes the task
TERMINAL = {"done", "failed", "blocked", "skipped", "refused"}
SIGNATURES = ("policy.change", "spend", "unseal", "amend", "waiver")
PERMISSIONS = ("read-only", "edit", "edit-and-run")
# STW-051: commands no agent task may run, whatever its `allow` says. A task's `deny` adds to them; nothing removes one.
DEFAULT_DENY = ("git push", "git merge", "git rebase", "git reset", "git tag", "git update-ref", "git filter-branch",
                "steward authorize", "steward release", "steward spend", "steward unseal", "steward sprint",
                "gh release", "gh pr merge", "npm publish", "twine upload", "uv publish", "cargo publish")
REQUIRES = ("display", "network")
# What each adapter's run can offer (STW-051). Codex's sandbox has no display (GUI processes abort in it); what
# Antigravity's sandbox offers is not known, so it is offered nothing. Muse Code's sandbox takes a network mode
# (STW-069: `--sandbox-network enabled`), and no display. The shell adapter runs the project's own command with what
# the machine has.
OFFERS = {"claude-code": {"display", "network"}, "codex": {"network"}, "antigravity": set(), "muse": {"network"},
          "shell": {"display", "network"}}
COMMAND_ENTRY = re.compile(r"^[A-Za-z0-9_./@:=+~-][^\n\r()]{0,199}$")
GIT_READ = ("git status", "git diff", "git log", "git show")
GIT_COMMIT = ("git add", "git commit")
READ_COMMANDS = GIT_READ + ("ls", "cat", "grep", "rg", "head", "tail", "wc", "find", "pwd")
PERMISSION_TEXT = {
    "read-only": "read files and run read-only git commands; you cannot change files",
    "edit": "read and edit files in this worktree and commit them with git add and git commit; other commands are refused",
    "edit-and-run": "read and edit files in this worktree, commit them, and run commands",
}
# S4: Codex's workspace-write sandbox refuses writes to .git, so the adapter commits after the agent exits.
# W12b (F9): with the same git configuration overrides as steward's own git calls (no hooks, no fsmonitor, no
# repository-selected programs), since this step runs outside Codex's sandbox. The user's name and e-mail still apply.
_SAFE_GIT = "git " + " ".join(f"-c {shlex.quote(c)}" for c in SAFE_GIT_CONFIG)
COMMIT_STEP = (f'msg=$1; shift; "$@" < /dev/null && {_SAFE_GIT} add -A && '
               f'{{ {_SAFE_GIT} diff --cached --quiet || {_SAFE_GIT} commit --no-verify -q -m "$msg"; }}')
# W12b (F8): commands of dispatch.READ_ONLY an Antigravity edit-and-run task does not get: they run any other command
RUN_EXCLUDED = ("git", "env", "python", "python3", "uv")
LOG_TAIL = 256 * 1024  # bytes of a task log read for its last tool step


class Window(Strict):
    start: dt.datetime
    end: dt.datetime

    @model_validator(mode="after")
    def _order(self) -> "Window":
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("window start and end need their time zone")
        if self.end <= self.start:
            raise ValueError("the window ends before it starts")
        return self


class Limits(Strict):
    wall_minutes: float = Field(default=60, gt=0)
    idle_minutes: float | None = Field(default=None, gt=0)  # no CPU progress for this long is a hang
    mem_mb: float | None = Field(default=None, gt=0, allow_inf_nan=False)


# W12b (F8): commands that only run another command. Each is removed from the front of an entry before it is compared
# with the deny list, so `env git push` or `sh -c "git push"` is compared as `git push`.
WRAPPERS = ("env", "nohup", "xargs", "command", "exec", "time", "nice", "sudo", "doas", "timeout", "stdbuf")
SHELLS = ("sh", "bash", "zsh", "dash", "ksh")
INTERPRETERS = ("python", "python3", "node", "perl", "ruby", "deno", "bun")  # alone they run any program
GIT_GLOBAL_VALUE = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env")
UV_RUN_VALUE = ("--extra", "--with", "--python", "-p", "--project", "--directory", "--group", "--package", "--env-file")
SHELL_META = re.compile(r"[;&|`$<>*?\\]")
# W12c (N1, Muiz: refuse broad forms): an allow entry may not start with a shell, a wrapper or a launcher, whatever
# its options; listing their option spellings one by one missed `env -u HOME git push` and `uvx twine upload`.
LAUNCHERS = WRAPPERS + SHELLS + (
    "fish", "csh", "tcsh", "strace", "script", "uvx", "npx", "pipx", "pnpx", "bunx",
    "eval", "source", ".", "builtin", "su", "pkexec", "runuser", "chroot", "unshare", "nsenter", "setsid", "flock",
    "ionice", "taskset", "watch", "parallel", "caffeinate", "arch", "sandbox-exec", "fakeroot", "busybox", "unbuffer",
    "expect", "rlwrap", "tmux", "screen", "ssh")
# An interpreter runs any program, versioned or not (python3.13, perl5.36, node22): matched by pattern.
INTERPRETER = re.compile(r"^(?:python|pythonw|pypy|ipython|node|nodejs|perl|ruby|irb|deno|bun|php|lua|luajit|"
                         r"rscript|r|julia|tclsh|wish|osascript|pwsh|powershell|awk|gawk|mawk|nawk|jshell|groovy)"
                         r"(?:-?\d+(?:\.\d+)*[a-z]?)?$")
# The one interpreter form an allow entry may name: `python -m MODULE` / `python3 -m MODULE`, with no other option
# before the module, and the module from this list.
PYTHON_MODULES = ("pytest",)
# Subcommands that run or define other commands, refused like a launcher.
LAUNCH_SUB = (("npm", "exec"), ("npm", "x"), ("pnpm", "exec"), ("pnpm", "dlx"), ("yarn", "exec"), ("yarn", "dlx"),
              ("uv", "tool"), ("gh", "api"), ("gh", "alias"), ("gh", "extension"), ("gh", "ext"), ("git", "config"),
              ("git", "submodule", "foreach"), ("git", "bisect", "run"), ("git", "difftool"), ("git", "mergetool"),
              ("steward", "run"), ("steward", "task", "dispatch"))
# `uv run` options an allow entry may carry before its program; the others choose the interpreter, add packages or
# point to another project.
UV_RUN_FLAGS = ("-q", "--quiet", "--frozen", "--locked", "--offline", "--no-sync", "--all-extras", "--dev", "--no-dev")
UV_RUN_KEEP_VALUE = ("--extra", "--group", "--package")


def _base(tok: str) -> str:
    return tok.rsplit("/", 1)[-1] if "/" in tok else tok


def _words(entry: str) -> list[str]:
    toks = entry.replace('"', " ").replace("'", " ").split()
    while toks and toks[-1].endswith("*"):
        last = toks.pop().rstrip("*")
        if last:
            toks.append(last)
    return toks


def normalise(entry: str) -> str:
    """A command entry in the form the deny list is compared in (W12b, F8): whitespace collapsed, quotes and a trailing
    `*` removed, a program path reduced to its name (`/usr/bin/git` is `git`), wrappers removed (`env A=1`, `nohup`,
    `xargs -0`, `sh -c`, `bash -lc`, `uv run --extra dev`), git's global options removed (`git -C dir push` is
    `git push`) and `python -m steward.cli` read as `steward`. An entry that is only a wrapper becomes "".
    W12c (N1): all in lower case, since a case-insensitive file system runs `GIT` as `git`."""
    toks = [t.lower() for t in _words(entry)]
    changed = True
    while toks and changed:
        changed = False
        toks[0] = _base(toks[0])
        head = toks[0]
        if head in WRAPPERS:
            toks.pop(0)
            while toks and (toks[0].startswith("-") or "=" in toks[0] or
                            (head == "timeout" and toks[0][:1].isdigit())):
                toks.pop(0)
            changed = True
        elif head in SHELLS:
            toks.pop(0)
            while toks and toks[0].startswith("-"):
                toks.pop(0)
            changed = True
        elif head == "uv" and toks[1:2] == ["run"]:
            toks = toks[2:]
            while toks and toks[0].startswith("-"):
                opt = toks.pop(0)
                if opt in UV_RUN_VALUE and toks:
                    toks.pop(0)
            changed = True
        elif head in INTERPRETERS and toks[1:3] in (["-m", "steward.cli"], ["-m", "steward"]):
            toks = ["steward", *toks[3:]]
            changed = True
    if toks and toks[0] == "git":
        rest = toks[1:]
        kept = ["git"]
        while rest and rest[0].startswith("-"):
            opt = rest.pop(0)
            if opt in GIT_GLOBAL_VALUE and rest:
                rest.pop(0)
        toks = kept + rest
    return " ".join(toks)


def _covers(denied: str, entry: str) -> bool:
    """True when `entry`, normalised, names the denied command, a form of it (`git push origin main`), or a broader
    command that includes it (`git`, `git*`, `env`, `/usr/bin/git push`, `git -C . push`)."""
    e, d = normalise(entry), normalise(denied)
    return not e or e == d or e.startswith(d + " ") or d.startswith(e + " ")


def _refused_words(toks: list[str]) -> str | None:
    """Why the command `toks` cannot be allowed (W12c, N1), or None. The program is compared in lower case, after a
    path is reduced to its name."""
    if not toks:
        return "an empty command"
    prog = _base(toks[0]).lower()
    words = [prog, *(t.lower() for t in toks[1:])]
    if prog in LAUNCHERS:
        return f"{prog} is a shell, a wrapper or a launcher: it runs any command"
    if INTERPRETER.match(prog):
        if prog in ("python", "python3") and len(words) >= 3 and words[1] == "-m" and words[2] in PYTHON_MODULES:
            return None
        return (f"{prog} is an interpreter: it runs any program (only `python -m MODULE` or `python3 -m MODULE`, "
                f"MODULE one of {', '.join(PYTHON_MODULES)}, may be named)")
    for sub in LAUNCH_SUB:
        if words[:len(sub)] == list(sub):
            return f"{' '.join(sub)} runs or defines other commands"
    for d in DEFAULT_DENY:  # a program with a denied subcommand: the subcommand is named, with no option before it
        dw = d.split()
        for k in range(1, len(dw)):
            if words[:k] != dw[:k]:
                break
            if len(words) == k:
                return f"{' '.join(words)} without its subcommand includes {d}"
            if words[k][:1] in ("-", "+"):
                return f"an option ({toks[k]}) before the subcommand of {' '.join(dw[:k])}, which has {d} denied"
    if any(_covers(d, " ".join(words)) for d in DEFAULT_DENY):
        return "it names a command the default deny list keeps denied"
    if words[:2] == ["uv", "run"]:  # checked again on the program it runs, by the same rules
        i = 2
        while i < len(words) and words[i].startswith("-"):
            if words[i] in UV_RUN_FLAGS:
                i += 1
            elif words[i] in UV_RUN_KEEP_VALUE and i + 1 < len(words):
                i += 2
            else:
                return (f"uv run {toks[i]}: only {', '.join(UV_RUN_FLAGS + UV_RUN_KEEP_VALUE)} may come before "
                        "the program")
        if i >= len(words):
            return "uv run without its program"
        return _refused_words(toks[i:])
    return None


def _refused_allow(entry: str) -> str | None:
    """Why an `allow` entry cannot be given (W12b, F8; W12c, N1), or None."""
    if SHELL_META.search(entry):
        return "shell characters or a glob"
    if not normalise(entry):
        return "a wrapper that runs any command"
    return _refused_words(_words(entry))


def allow_refusal(entry: str) -> str | None:
    """Why `entry` cannot be an allow entry, the default deny list included, or None (W12c: dispatch's lists too)."""
    if not COMMAND_ENTRY.match(entry):
        return "not a command prefix"
    if any(_covers(d, entry) for d in DEFAULT_DENY):
        return "the default deny list keeps it denied"
    return _refused_allow(entry)


class DoneCommand(Strict):
    """A done command written as a table (0.25.0), `{ command = "...", serial = true }`. A serial command takes the
    sprint's serial lock while it runs, so parallel tasks run such checks one at a time (for example, checks that
    start an editor host, which aborts when several start together)."""

    command: str = Field(min_length=1)
    serial: bool = False


class Task(Strict):
    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
    title: Text
    ref: str | None = None                       # a board task or an exchange item
    agent: Literal["claude-code", "codex", "antigravity", "muse", "shell", "auto"] = "shell"  # auto: D02
    model: str | None = None                     # suggested; the agent ledger records what ran
    prompt: str | None = None                    # for an agent adapter: what to do
    command: str | None = None                   # for the shell adapter
    permissions: Literal["read-only", "edit", "edit-and-run"] = "edit"  # STW-051: mapped by each agent adapter
    allow: list[str] = Field(default_factory=list)  # command prefixes the agent may also run
    deny: list[str] = Field(default_factory=list)   # command prefixes denied in addition to DEFAULT_DENY
    requires: list[Literal["display", "network"]] = Field(default_factory=list)  # what its run must offer
    after: list[str] = Field(default_factory=list)
    worktree: bool = True                        # SP2: each task in its own worktree and branch
    paths: list[str] = Field(default_factory=list)
    slot: str | None = Field(default=None, min_length=1)
    limits: Limits = Field(default_factory=Limits)
    # acceptance commands: every one must exit 0. Q06: an entry may be a table, { command = "...", serial = true }
    done: list[str | DoneCommand] = Field(default_factory=list)
    needs: list[str] = Field(default_factory=list)  # signatures this task will need (§3)

    @model_validator(mode="after")
    def _what(self) -> "Task":
        if self.agent == "shell" and not self.command:
            raise ValueError(f"task {self.id}: the shell adapter needs `command`")
        if self.agent != "shell" and not (self.prompt or self.title):
            raise ValueError(f"task {self.id}: an agent task needs `prompt`")
        if not self.done:
            raise ValueError(f"task {self.id}: `done` needs at least one command (an agent never decides it is done)")
        if any(not c.strip() for c in self.done_commands()):
            raise ValueError(f"task {self.id}: a `done` command is empty")
        bad = [e for e in self.allow + self.deny if not COMMAND_ENTRY.match(e)]
        if bad:
            raise ValueError(f"task {self.id}: {bad} are not command prefixes (one line each, no parentheses)")
        kept = [e for e in self.allow if any(_covers(d, e) for d in DEFAULT_DENY)]
        if kept:
            raise ValueError(f"task {self.id}: `allow` names {kept}, which the default deny list keeps denied")
        why = [(e, _refused_allow(e)) for e in self.allow if _refused_allow(e)]
        if why:
            raise ValueError(f"task {self.id}: `allow` cannot name {why[0][0]!r} ({why[0][1]}); name the exact "
                             "command prefix, such as `make test` or `python -m pytest`")
        missing = [] if self.agent == AUTO else [r for r in self.requires if r not in OFFERS[self.agent]]
        if missing:
            raise ValueError(f"task {self.id}: the {self.agent} adapter cannot offer {', '.join(missing)}; "
                             "choose an adapter that can")
        return self

    def done_commands(self) -> list[str]:
        """The done commands as they run, in their order (Q06: a table entry gives its `command`)."""
        return [c if isinstance(c, str) else c.command for c in self.done]

    def serial(self) -> list[bool]:
        """Q06: for each done command, whether it takes the sprint's serial lock: marked `serial = true`, or any
        command of a task that requires a display."""
        return [("display" in self.requires) or (not isinstance(c, str) and c.serial) for c in self.done]

    @field_validator("paths")
    @classmethod
    def _paths(cls, paths: list[str]) -> list[str]:
        normal = [PurePosixPath(p) for p in paths]
        if any(p.is_absolute() or not p.parts or ".." in p.parts or any(c in raw for c in "\x00\r\n\\")
               for raw, p in zip(paths, normal)):
            raise ValueError("paths must name relative paths inside the checkout")
        return [p.as_posix() for p in normal]

    @field_validator("needs")
    @classmethod
    def _needs(cls, v: list[str]) -> list[str]:
        bad = [n for n in v if n.split(":")[0] not in SIGNATURES]
        if bad:
            raise ValueError(f"unknown signature kind(s) {bad}; use {', '.join(SIGNATURES)}")
        return v


class SprintResources(Strict):
    min_free_disk_mb: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    min_free_mem_mb: float = Field(default=2048, ge=0, allow_inf_nan=False)
    mem_budget_mb: float | None = Field(default=None, gt=0, allow_inf_nan=False)


class SprintWatchdog(Strict):
    enabled: bool = True
    soft_mem_mb: float = Field(default=1536, gt=0, allow_inf_nan=False)
    hard_mem_mb: float = Field(default=512, ge=0, allow_inf_nan=False)
    interval_s: float = Field(default=15, gt=0, allow_inf_nan=False)
    max_pause_minutes: float = Field(default=30, gt=0, allow_inf_nan=False)
    recovery_margin_mb: float = Field(default=256, ge=0, allow_inf_nan=False)
    swap_growth_mb: float = Field(default=64, gt=0, allow_inf_nan=False)
    swap_intervals: int = Field(default=3, ge=1)

    @model_validator(mode="after")
    def _limits(self) -> "SprintWatchdog":
        if self.hard_mem_mb >= self.soft_mem_mb:
            raise ValueError("hard_mem_mb must be below soft_mem_mb")
        return self


class SprintMeta(Strict):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    window: Window
    max_parallel: int = Field(default=1, ge=1, le=16)
    dispatch: Literal["order", "auto"] = "order"  # SP1
    milestone: str | None = None
    base: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")  # S9; default: HEAD's branch
    worktree_root: str | None = None  # S8: where task worktrees go (default .steward/sprints); ~ is expanded
    worktree_timeout_s: int = Field(default=300, ge=1)
    worktree: Literal["full", "sparse", "none"] = "full"
    resources: SprintResources = Field(default_factory=SprintResources)
    watchdog: SprintWatchdog = Field(default_factory=SprintWatchdog)
    unattended: SprintEnvelope | None = None  # 1.3 H6: the execution envelope ([sprint.unattended])

    @model_validator(mode="after")
    def _none_is_serial(self) -> "SprintMeta":
        if self.worktree == "none" and self.max_parallel != 1:
            raise ValueError('worktree = "none" requires max_parallel = 1')
        return self

    @field_validator("worktree_root")
    @classmethod
    def _root(cls, v: str | None) -> str | None:
        if v is not None and (not v.strip() or ".." in Path(v).parts or "\n" in v):
            raise ValueError("worktree_root is a directory path without '..'")
        return v


class SprintFile(Strict):
    schema_: Literal["steward.sprint/0.1"] = Field(alias="schema")
    sprint: SprintMeta
    task: list[Task] = Field(default_factory=list)

    @model_validator(mode="after")
    def _graph(self) -> "SprintFile":
        ids = [t.id for t in self.task]
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            raise ValueError(f"duplicate task id(s) {dup}")
        for t in self.task:
            unknown = [a for a in t.after if a not in ids]
            if unknown:
                raise ValueError(f"task {t.id} waits for unknown task(s) {unknown}")
            budget = self.sprint.resources.mem_budget_mb
            if budget is not None and (t.limits.mem_mb or 0) > budget:
                raise ValueError(f"task {t.id}: mem_mb ({t.limits.mem_mb:g}) exceeds mem_budget_mb ({budget:g})")
        deps = {t.id: set(t.after) for t in self.task}
        seen: set[str] = set()
        while len(seen) < len(ids):  # Kahn: a cycle leaves tasks that never become free
            free = [i for i in ids if i not in seen and deps[i] <= seen]
            if not free:
                raise ValueError(f"the tasks wait for each other in a cycle: {sorted(set(ids) - seen)}")
            seen |= set(free)
        return self


def deny_list(t: Task) -> list[str]:
    return list(DEFAULT_DENY) + [d for d in t.deny if d not in DEFAULT_DENY]


def task_sha(t: Task) -> str:
    """S1: the hash of a task's definition as the dispatcher read it, recorded when it starts."""
    data = t.model_dump(mode="json")
    if not t.paths:
        del data["paths"]
    if t.slot is None:
        del data["slot"]
    if t.limits.mem_mb is None:
        del data["limits"]["mem_mb"]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def path(root: Path, sid: str) -> Path:
    return root / DIR / f"{sid}.toml"


def ledger_path(root: Path, sid: str) -> Path:
    return root / DIR / f"{sid}.jsonl"


def log_rel(sid: str, tid: str) -> str:
    """STW-052: where a task's output goes (git-ignored; never in a published export)."""
    return f"{WORK}/{sid}/{tid}.log"


def load(root: Path, sid_or_file: str) -> SprintFile:
    p = Path(sid_or_file)
    p = p if p.suffix == ".toml" else path(root, sid_or_file)
    p = p if p.is_absolute() else (root / p if not p.is_file() else p)
    return SprintFile.model_validate(tomllib.loads(p.read_text(encoding="utf-8")))


def order(sf: SprintFile) -> list[str]:
    ids = [t.id for t in sf.task]
    deps = {t.id: set(t.after) for t in sf.task}
    out: list[str] = []
    while len(out) < len(ids):
        out += [i for i in ids if i not in out and deps[i] <= set(out)]
    return out


def window_state(sf: SprintFile, now: dt.datetime | None = None) -> str:
    """S11: `not open`, `open` or `ended`."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if now < sf.sprint.window.start:
        return "not open"
    return "open" if now < sf.sprint.window.end else "ended"


# ---------------------------------------------------------------- the ledger and the state of each task
def led(root: Path, sid: str, repo_id: str):
    from .ledger import Ledger

    return Ledger(ledger_path(root, sid), "sprint", repo_id)


def main_checkout_ledger(root: Path, sid: str) -> Path | None:
    """X05: in a task's worktree (a linked worktree on the branch `sprint/<sid>/<task>`), the sprint ledger
    the dispatcher writes: the main checkout's, which is newer than the copy the worktree's commit carries. None
    elsewhere, or when the main checkout has no such ledger."""
    from .fsutil import git_run

    try:
        branch = git_run(root, "symbolic-ref", "--short", "-q", "HEAD", text=True, timeout=30)
        dirs = git_run(root, "rev-parse", "--absolute-git-dir", "--git-common-dir", text=True, timeout=30)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if branch.returncode != 0 or dirs.returncode != 0:
        return None
    parts = branch.stdout.strip().split("/")
    lines = dirs.stdout.strip().splitlines()
    if len(parts) != 3 or parts[0] != "sprint" or parts[1] != sid or len(lines) != 2:
        return None
    git_dir, common = Path(lines[0]).resolve(), (root / lines[1]).resolve()
    if git_dir == common or common.name != ".git":
        return None  # the main checkout itself, or a layout without a main checkout
    main = common.parent
    p = ledger_path(main, sid)
    if main.resolve() == root.resolve() or p.is_symlink() or not p.is_file():
        return None
    return p


def events(root: Path, sid: str, at: Path | None = None) -> list[dict[str, Any]]:
    from .ledger import verify

    p = at if at is not None else ledger_path(root, sid)
    if not p.is_file():
        return []
    v = verify(p)
    if v.errors or v.torn_tail:
        raise ValueError(f"the sprint ledger {p.name} is not intact; run `steward ledger recover {DIR}/{p.name}`")
    return v.entries


def plan(evs: list[dict[str, Any]]) -> list[str] | None:
    """The sprint's tasks: those it opened with plus those added by `steward sprint add` (S6); None before it opens."""
    opened = next((e for e in evs if e.get("kind") == "opened"), None)
    if opened is None:
        return None
    ids = list(opened.get("tasks") or [])
    ids += [e["task"] for e in evs if e.get("kind") == "added" and e.get("task") not in ids]
    return ids


STATE_KEYS = ("state", "run", "branch", "checks", "note", "worktree", "commit", "log", "run_log", "agent", "model",
              "task_sha256", "base", "base_commit", "head_commit", "uncommitted")
# D02: what re-delegation, a wait and the master's review add to a task's state
DELEGATION_KEYS = ("role", "until", "review", "reason", "reset", "to")
# D02: the states a dispatcher starts a task from (a wait only once its time has come)
STARTABLE = ("ready", "redelegated", "rework")


def _without_refused_starts(evs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    refused = {e["run"] for e in evs if e.get("kind") == "launch_refusal"}
    return [e for e in evs if e.get("state") not in ("running", "paused") or e.get("run") not in refused]


def _attempt_events(evs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    confirmed = {e["run"] for e in evs if e.get("kind") == "provider_started"}
    return [e for e in _without_refused_starts(evs) if not e.get("provider_guarded") or e.get("run") in confirmed]


def _worker_starts(evs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in _attempt_events(evs) if e.get("state") == "running" and e.get("watchdog_action") != "resumed"]


def states(sf: SprintFile, evs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Task -> {state, orders, run, branch, checks, note, times, …}, folded from the ledger."""
    out = {t.id: {"state": "planned", "go": False, "hold": False} for t in sf.task}
    for e in _without_refused_starts(evs):
        t = e.get("task")
        if t not in out:
            continue
        if e.get("kind") == "order":
            o = e.get("order")
            if o == "go":
                out[t]["go"] = True
                if not e.get("recovery"):
                    out[t]["hold"] = False
                if e.get("retry") and (out[t]["state"] in ("failed", "blocked", "refused")
                                       or e.get("recovery") and out[t]["state"] in (*BUSY, "stopped by watchdog")):
                    out[t]["state"] = "planned"
                    for key in ("recovery_pending", "watchdog_readings", "note"):
                        out[t].pop(key, None)
            elif o == "hold":
                out[t]["hold"] = True
            elif o == "skip":
                out[t]["state"] = "skipped"
                out[t]["note"] = e.get("reason")
        elif e.get("kind") == "launch_refusal":
            if not out[t].get("branch"):
                out[t]["branch"] = e.get("branch")
        elif e.get("kind") == "state":
            if e.get("state") == "running" and e.get("watchdog_action") != "resumed":  # a new attempt: the last one's results no longer describe the task
                for k in ("checks", "note", "commit", "head_commit", "uncommitted", "ended", "guarded_checkout",
                          "watchdog_readings", "recovery_pending", *DELEGATION_KEYS):
                    out[t].pop(k, None)
                out[t]["started"] = e.get("time")
            elif e.get("state") in ("done", "failed", "review", "stopped by watchdog", "refused"):
                out[t]["ended"] = e.get("time")
            out[t].update({k: v for k, v in e.items() if k in STATE_KEYS or k in DELEGATION_KEYS})
            if "readings" in e:
                out[t]["watchdog_readings"] = e["readings"]
            if e.get("recovery_pending"):
                out[t]["recovery_pending"] = True
            if e.get("guarded_checkout"):
                out[t]["guarded_checkout"] = True
    planned = plan(evs)
    if planned is not None:  # S6: a task in the file that the sprint never opened with, nor added, waits for `add`
        for tid, s in out.items():
            if tid not in planned and s["state"] == "planned":
                s["state"], s["note"] = "proposed", f"not in the sprint's plan; steward sprint add {sf.sprint.id} {tid}"
    # dependants of a failed or skipped task are blocked, transitively
    changed = True
    while changed:
        changed = False
        for tk in sf.task:
            s = out[tk.id]
            if s["state"] in ("planned", "ready") and any(out[a]["state"] in ("failed", "blocked") for a in tk.after):
                s["state"], s["note"] = "blocked", "a task it waits for failed"
                changed = True
    for tk in sf.task:
        s = out[tk.id]
        if s["state"] == "planned" and all(out[a]["state"] in ("done", "skipped") for a in tk.after):
            s["state"] = "ready"
    return out


def stopped(evs: list[dict[str, Any]]) -> dict[str, Any] | None:
    latest = next((e for e in reversed(evs) if e.get("kind") in ("stop", "dispatch_resumed")), None)
    return latest if latest and latest["kind"] == "stop" else None


BUSY = ("running", "checking", "paused")  # S7 (C04): the states `sprint close` refuses


def closed(evs: list[dict[str, Any]], st: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """S7 (C04): whether the sprint is closed, as {time, via}; None while it is not.

    - `via = "close"`: `steward sprint close` recorded it (a `closed` event in the ledger).
    - `via = "stop"`: a stop is recorded and every task of the sprint's plan is done or skipped (a sprint stopped
      before `sprint close` existed counts as closed when its work is finished).
    """
    rec = next((e for e in reversed(evs) if e.get("kind") == "closed"), None)
    if rec is not None:
        return {"time": rec.get("time"), "via": "close"}
    stop = stopped(evs)
    planned = [s for s in st.values() if s["state"] != "proposed"]
    if stop is not None and stop.get("by") != "watchdog" and planned and all(
            s["state"] in ("done", "skipped") for s in planned):
        return {"time": stop.get("time"), "via": "stop"}
    return None


def close(root: Path, cfg: Any, sf: SprintFile, out=print) -> int:
    """S7 (C04): `steward sprint close ID`: record a stop (when none is recorded), write the report, record `closed`.
    Refused while a task runs or checks, so a running agent's work is never cut short by a close. Returns an exit
    code: 0 closed (or closed already), 65 refused."""
    from .fsutil import open_dir_beneath
    from .release import write_in_dir

    sid = sf.sprint.id
    evs = events(root, sid)
    st = states(sf, evs)
    if (was := closed(evs, st)) is not None:
        how = "by sprint close" if was["via"] == "close" else "stopped, every task done or skipped"
        out(f"{sid}: closed already ({how}" + (f", {was['time']}" if was.get("time") else "") + "); nothing recorded")
        return 0
    if busy := [tid for tid in order(sf) if st[tid]["state"] in BUSY]:
        running = ", ".join(f"{tid} {st[tid]['state']}" for tid in busy)
        out(f"steward: sprint {sid} has a task that runs ({running}); wait for it to end, or "
            f"`steward sprint stop {sid} --now`, then close")
        return 65
    lg = led(root, sid, cfg.steward.repo_id)
    if stopped(evs) is None:
        lg.append("stop", {"now": False, "by": "human", "close": True})
    evs = events(root, sid)
    st = states(sf, evs)
    if busy := [tid for tid in order(sf) if st[tid]["state"] in BUSY]:  # a task the dispatcher started meanwhile
        out(f"steward: {', '.join(busy)} started while the sprint was being closed; the stop is recorded, the sprint "
            f"is not closed; close it again when the task ends")
        return 65
    text = report(root, sf)
    dfd = open_dir_beneath(root, tuple(Path(DIR).parts))  # never written through a link
    try:
        write_in_dir(dfd, f"{sid}-report.md", text.encode("utf-8"))
    finally:
        os.close(dfd)
    rel = f"{DIR}/{sid}-report.md"
    counts: dict[str, int] = {}
    for tid in order(sf):
        counts[st[tid]["state"]] = counts.get(st[tid]["state"], 0) + 1
    lg.append("closed", {"by": "human", "report": rel, "states": counts})
    out(f"{sid}: closed; stop recorded, report written to {rel} ("
        + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + ")")
    return 0


# ---------------------------------------------------------------- adapters (SP3; STW-051)
def permission_summary(t: Task, *, guarded: bool = False) -> str:
    """One line for the sprint brief: what a task's agent may do."""
    if t.agent == "shell":
        return "shell: the task's own command, with the permissions of the user who runs the sprint"
    if t.agent == AUTO:  # D02: the agent that takes it maps the permissions as its adapter does
        return (f"auto, {t.permissions}: the agent that takes it maps them as its adapter does; network "
                + ("on" if "network" in t.requires else "off")
                + ("; also allowed: " + ", ".join(t.allow) if t.allow else "")
                + "; denied: the default list" + "".join(", " + d for d in t.deny if d not in DEFAULT_DENY))
    parts = [f"{t.agent}, {t.permissions}"]
    if t.agent == "muse":  # STW-069: like Codex, a sandbox and no list of commands; the sprint commits
        if t.permissions == "edit":
            parts.append("Muse Code's sandbox also runs commands, so edit and edit-and-run are the same there")
        if t.permissions != "read-only" and not guarded:
            parts.append("committed by the sprint after Muse Code exits")
        parts.append("network " + ("on" if "network" in t.requires else "off (sandbox network restricted, web tools off)"))
        extra = [d for d in t.deny if d not in DEFAULT_DENY]
        parts.append("the default deny list" + (" and " + ", ".join(extra) if extra else "")
                     + " is asked in its prompt, not enforced: Muse Code's sandbox and approval check are the limit")
        return "; ".join(parts)
    if t.agent == "codex" and t.permissions == "edit":
        parts.append("Codex's workspace-write sandbox also runs commands, so edit and edit-and-run are the same there")
    if t.agent == "codex" and t.permissions != "read-only" and not guarded:
        parts.append("committed by the sprint after Codex exits")
    parts.append("network " + ("on" if "network" in t.requires else "off"))
    if t.allow:
        parts.append("also allowed: " + ", ".join(t.allow))
    extra = [d for d in t.deny if d not in DEFAULT_DENY]
    if t.agent == "codex":  # W12b (F9): Codex takes no list of commands; its sandbox is the limit
        parts.append("the default deny list" + (" and " + ", ".join(extra) if extra else "")
                     + " is asked in its prompt, not enforced: Codex's sandbox enforces only "
                     + ("its read-only files" if t.permissions == "read-only" else "a read-only .git")
                     + (" and the network being off" if "network" not in t.requires else
                        "; with network on, publishing commands (npm publish, twine upload, gh release) are not blocked"))
        return "; ".join(parts)
    parts.append("denied: the default list" + (" and " + ", ".join(extra) if extra else ""))
    return "; ".join(parts)


def agent_prompt(t: Task, sf: SprintFile) -> str:
    lines = [f"Sprint {sf.sprint.id}, task {t.id}: {t.title}."]
    if t.ref:
        lines.append(f"It answers {t.ref}; read it first.")
    if t.prompt:
        lines.append(t.prompt)
    lines.append("The task is done only when these commands all exit 0 in this worktree: "
                 + "; ".join(t.done_commands()) + ".")
    lines.append(f"You run with the permissions `{t.permissions}`: {PERMISSION_TEXT[t.permissions]}."
                 + (" You may also run: " + ", ".join(t.allow) + "." if t.allow else ""))
    lines.append("These commands are refused: " + ", ".join(deny_list(t)) + ".")
    if t.permissions == "read-only":
        lines.append("Report what you found in your output.")
    elif sf.sprint.worktree == "none":
        lines.append("Leave changes for the human to review in the main checkout. Do not commit or stage them. "
                     f"Create new files or edit only these paths: {', '.join(t.paths) or '(none listed)'}.")
    elif t.agent == "codex":
        lines.append("Do not commit: your sandbox cannot write .git. When you exit, the sprint commits every change in "
                     "this worktree to its branch.")
    elif t.agent == "muse":  # STW-069
        lines.append("Do not commit: when you exit, the sprint commits every change in this worktree to its branch.")
    else:
        lines.append("Commit your work on this branch.")
    if "display" in t.requires:  # S7 (C04): one display host at a time across the sprint
        lines.append("Run anything that opens a display (an editor's test host, for example) through "
                     "`steward sprint serial -- CMD…`, so such commands run one at a time across the sprint.")
    if sf.sprint.worktree == "sparse" and t.worktree:
        lines.append("For files outside this sparse checkout, read the directory named by "
                     "the STEWARD_SPRINT_MAIN_CHECKOUT environment variable. "
                     "Treat that checkout as read-only.")
    lines.append("Never merge, push, sign an approval or edit the sprint file.")
    return "\n".join(lines)


def _bash(prefixes) -> list[str]:
    out: list[str] = []
    for p in prefixes:
        out += [f"Bash({p})", f"Bash({p} *)"]
    return out


def claude_argv(t: Task, prompt: str) -> list[str]:
    """Claude Code, headless: tools that need approval are denied unless listed, so the permissions become lists.
    Its event stream (stream-json) goes to the task log, where `sprint status` reads the last tool step."""
    allowed = ["Read", "Glob", "Grep", *_bash(GIT_READ)]
    disallowed: list[str] = []
    if t.permissions == "read-only":
        disallowed += ["Edit", "Write", "NotebookEdit"]
    else:
        allowed += ["Edit", "Write", "NotebookEdit", *_bash(GIT_COMMIT)]
    if t.permissions == "edit-and-run":
        allowed.append("Bash")
    if "network" in t.requires:
        allowed += ["WebFetch", "WebSearch"]
    else:
        disallowed += ["WebFetch", "WebSearch"]
    allowed += _bash(" ".join(a.split()) for a in t.allow)  # W12b (F8): one space between words, as denied
    disallowed += _bash(deny_list(t))  # a denied tool stays denied, also when a broader rule allows it
    argv = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
            "--permission-mode", "default" if t.permissions == "read-only" else "acceptEdits",
            "--allowedTools", *allowed, "--disallowedTools", *disallowed]
    return argv + (["--model", t.model] if t.model else [])


def codex_argv(t: Task, sf: SprintFile, prompt: str) -> list[str]:
    """Codex: its sandbox carries the permissions (it has no list of commands); its JSON events go to the task log.
    S4: the sandbox cannot write .git, so a writing task's work is committed after Codex exits."""
    argv = ["codex", "exec", "-s", "read-only" if t.permissions == "read-only" else "workspace-write",
            "--skip-git-repo-check", "--json"]
    if "network" in t.requires:
        argv += ["-c", "sandbox_workspace_write.network_access=true"]
    argv += (["-m", t.model] if t.model else []) + [prompt]
    if t.permissions == "read-only" or sf.sprint.worktree == "none":
        return argv
    msg = f"{t.title} (sprint {sf.sprint.id}, {t.id}; written by Codex, committed by the sprint task)"
    return ["/bin/sh", "-c", COMMIT_STEP, "steward-sprint-commit", msg, *argv]


def muse_sprint_argv(t: Task, sf: SprintFile, prompt: str) -> list[str]:
    """Muse Code (STW-069): its sandbox and approval check carry the permissions (it has no list of commands); its
    JSON-lines events go to the task log. As for Codex, a writing task's work is committed after Muse exits."""
    from .dispatch import muse_argv, muse_path

    argv = muse_argv(muse_path() or "muse", prompt, write=t.permissions != "read-only",
                     network="network" in t.requires, model=t.model, events=True)
    if t.permissions == "read-only" or sf.sprint.worktree == "none":
        return argv
    msg = f"{t.title} (sprint {sf.sprint.id}, {t.id}; written by Muse Code, committed by the sprint task)"
    return ["/bin/sh", "-c", COMMIT_STEP, "steward-sprint-commit", msg, *argv]


def agy_settings(t: Task) -> dict[str, Any]:
    """Antigravity, headless, denies every command not allowed beforehand: a session-only allow and deny list."""
    from .dispatch import READ_ONLY

    allow = list(READ_COMMANDS)
    if t.permissions != "read-only":
        allow += list(GIT_COMMIT)
    if t.permissions == "edit-and-run":  # W12b (F8), W12c (N1): only what an allow entry may name
        allow += [c for c in READ_ONLY if c not in RUN_EXCLUDED and allow_refusal(c) is None and c not in allow]
    allow += [c for c in (" ".join(a.split()) for a in t.allow) if c not in allow]
    return {"permissions": {"allow": [f"command({c})" for c in allow],
                            "deny": [f"command({c})" for c in deny_list(t)]}}


def agy_argv(t: Task, prompt: str, settings: Path | None) -> list[str]:
    from .dispatch import agy_path

    argv = [agy_path() or "agy", "-p", prompt, "--model", t.model or "gemini-4-neon-high", "--sandbox"]
    return argv + (["--settings", str(settings)] if settings else [])


def settings_rel(sid: str, tid: str) -> str:
    return f"{WORK}/{sid}/{tid}.agy-settings.json"


def command(t: Task, sf: SprintFile, settings: Path | None = None) -> list[str]:
    if t.agent == "shell":
        return ["/bin/sh", "-c", t.command or "true"]
    prompt = agent_prompt(t, sf)
    if t.agent == "claude-code":
        return claude_argv(t, prompt)
    if t.agent == "antigravity":
        return agy_argv(t, prompt, settings)
    if t.agent == "muse":
        return muse_sprint_argv(t, sf, prompt)
    return codex_argv(t, sf, prompt)


# ---------------------------------------------------------------- the last tool step in a task log (STW-052)
def _one_line(s: Any, limit: int = 200) -> str:
    text = str(s).splitlines()[0] if str(s).strip() else ""
    text = "".join(ch if ch.isprintable() else " " for ch in text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _claude_step(ev: dict[str, Any]) -> dict[str, str] | None:
    if ev.get("type") != "assistant":
        return None
    content = (ev.get("message") or {}).get("content")
    steps = [c for c in content if isinstance(c, dict) and c.get("type") == "tool_use"] if isinstance(content, list) else []
    if not steps:
        return None
    use = steps[-1]
    args = use.get("input") if isinstance(use.get("input"), dict) else {}
    what = next((args[k] for k in ("command", "file_path", "notebook_path", "path", "pattern", "url", "query")
                 if isinstance(args.get(k), str)), "")  # never `content`, `new_string` or other file text
    return {"tool": _one_line(use.get("name") or "tool", 80), "command": _one_line(what)}


def _codex_step(ev: dict[str, Any]) -> dict[str, str] | None:
    item = ev.get("item") if isinstance(ev.get("item"), dict) else None
    if item and ev.get("type") in ("item.started", "item.completed"):
        kind = item.get("type")
        if kind == "command_execution":
            return {"tool": "shell", "command": _one_line(item.get("command") or "")}
        if kind == "file_change":
            paths = [c.get("path") for c in item.get("changes") or [] if isinstance(c, dict) and c.get("path")]
            return {"tool": "file_change", "command": _one_line(", ".join(map(str, paths)))}
        if kind == "mcp_tool_call":
            return {"tool": _one_line(item.get("tool") or "mcp", 80), "command": _one_line(item.get("server") or "")}
        if kind == "web_search":
            return {"tool": "web_search", "command": _one_line(item.get("query") or "")}
        return None
    msg = ev.get("msg") if isinstance(ev.get("msg"), dict) else None  # the older event format
    if msg and msg.get("type") == "exec_command_begin":
        cmd = msg.get("command")
        return {"tool": "shell", "command": _one_line(" ".join(map(str, cmd)) if isinstance(cmd, list) else cmd or "")}
    if msg and msg.get("type") == "patch_apply_begin":
        changes = msg.get("changes")
        return {"tool": "apply_patch", "command": _one_line(", ".join(changes) if isinstance(changes, dict) else "")}
    return None


def last_step(log: Path) -> dict[str, str] | None:
    """The last tool step in a task log: the tool's name and its command or path on one line, never a file's text."""
    try:
        if log.is_symlink() or not log.is_file():
            return None
        with open(log, "rb") as fh:
            size = fh.seek(0, os.SEEK_END)
            fh.seek(max(0, size - LOG_TAIL))
            tail = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    for line in reversed(tail.splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict):
            step = _claude_step(ev) or _codex_step(ev)
            if step:
                return step
    return None


# ---------------------------------------------------------------- git: base, worktrees, branches
def base_ref(root: Path, sf: SprintFile) -> str:
    """S9: the branch the sprint's work starts from and merges into: `[sprint] base`, else the checkout's branch."""
    from .fsutil import git_run

    if sf.sprint.base:
        return sf.sprint.base
    r = git_run(root, "symbolic-ref", "--short", "HEAD", text=True)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "HEAD"


def _worktree_root(root: Path, sf: SprintFile) -> Path:
    wr = sf.sprint.worktree_root
    if not wr:
        return root / WORK
    base = Path(os.path.expanduser(wr))
    return base if base.is_absolute() else root / base


def worktree_dir(root: Path, sf: SprintFile, tid: str) -> Path:
    """S8: `[sprint] worktree_root` (relative to the repository, or absolute, ~ expanded); default .steward/sprints."""
    return _worktree_root(root, sf) / sf.sprint.id / tid


def _resource_readings(directory: Path) -> tuple[int, int, int]:
    """Total disk, free disk and available memory, all in bytes."""
    import psutil

    disk = psutil.disk_usage(directory)
    return disk.total, disk.free, psutil.virtual_memory().available


def _checkout_bytes(root: Path, sf: SprintFile) -> int:
    """Size from Git tree metadata, including the files Git's cone includes on the way to a directory."""
    from .fsutil import git_run

    trees: dict[str, list[tuple[PurePosixPath, int]]] = {}
    total = 0
    for t in sf.task:
        if sf.sprint.worktree == "none" or not t.worktree or worktree_dir(root, sf, t.id).exists():
            continue  # a checkout that already exists uses no more disk
        branch = f"sprint/{sf.sprint.id}/{t.id}"
        ref = _rev(root, f"refs/heads/{branch}") or sf.sprint.base or "HEAD"
        if ref not in trees:
            tree = git_run(root, "ls-tree", "-r", "-l", "-z", "--full-tree", ref)
            if tree.returncode:
                raise ValueError(f"cannot estimate the checkout at {ref}: {os.fsdecode(tree.stderr).strip()}")
            blobs = []
            for row in tree.stdout.split(b"\0"):
                if row:
                    meta, name = row.split(b"\t", 1)
                    size = meta.split()[-1]
                    if size != b"-":  # submodules are not checked out
                        blobs.append((PurePosixPath(os.fsdecode(name)), int(size)))
            trees[ref] = blobs
        if sf.sprint.worktree == "full":
            total += sum(size for _, size in trees[ref])
        else:
            cones = {PurePosixPath(p) for p in t.paths}
            if any(path in cones for path, _ in trees[ref]):
                raise ValueError(f"task {t.id}: sparse paths must name directories")
            total += sum(size for path, size in trees[ref] if path.parent == PurePosixPath(".") or
                         any(path.parent.is_relative_to(cone) or cone.is_relative_to(path.parent) for cone in cones))
    return total


def _resource_location(root: Path, sf: SprintFile) -> Path:
    location = root if sf.sprint.worktree == "none" else _worktree_root(root, sf)
    while not location.exists() and location != location.parent:
        location = location.parent
    return location


def preflight(root: Path, sf: SprintFile, *, force: bool = False, out=print) -> bool:
    location = _resource_location(root, sf)
    try:
        checkout = _checkout_bytes(root, sf)
        disk_total, disk_free, mem_available = _resource_readings(location)
    except (OSError, subprocess.SubprocessError) as e:
        raise ValueError(f"sprint pre-flight could not read checkout or resources: {e}") from e
    settings = sf.sprint.resources
    disk_floor = disk_total * 0.1 / MB if settings.min_free_disk_mb is None else settings.min_free_disk_mb
    mem_floor = settings.min_free_mem_mb
    # At most max_parallel tasks run together: the largest declared caps that can coincide.
    caps = sorted((t.limits.mem_mb or 0 for t in sf.task), reverse=True)
    mem = fsum(caps[:max(1, sf.sprint.max_parallel)])
    enough = disk_free - checkout >= disk_floor * MB and mem_available / MB - mem >= mem_floor
    result = "sprint pre-flight" if enough else "sprint pre-flight (forced)" if force else "sprint pre-flight refused"
    out(f"{result}: {len(sf.task)} task(s), {sf.sprint.worktree}, {ceil(checkout / MB)} MB checkout "
        f"({disk_free / MB:.2f} MB free, {disk_floor:g} MB floor), "
        f"{mem:g} MB declared ({mem_available / MB:.2f} MB available, {mem_floor:g} MB floor)")
    return enough or force


def shown(root: Path, sf: SprintFile, wt: Path) -> str:
    """A worktree as the ledger records it: relative to the repository, or under the configured root as written."""
    if wt == root:
        return "."
    if wt.is_relative_to(root):
        return wt.relative_to(root).as_posix()
    return f"{sf.sprint.worktree_root.rstrip('/')}/{wt.parent.name}/{wt.name}" if sf.sprint.worktree_root else wt.name


def _rev(root: Path, ref: str) -> str | None:
    from .fsutil import git_run

    r = git_run(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", text=True)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


class WorktreeSetupError(RuntimeError):
    """Git could not create the supervisor's task worktree."""


def _clean_worktree_timeout(root: Path, wt: Path, new_branch: str | None) -> list[str]:
    from .fsutil import git_run

    def run(*args: str):
        try:
            return git_run(root, *args)
        except (OSError, subprocess.TimeoutExpired):
            return None

    # Two force flags let Git remove a locked checkout, including its registration and lock.
    remove = ("worktree", "remove", "--force", "--force", str(wt))
    removed = run(*remove)
    if removed is None or removed.returncode:
        # A missing or incomplete .git link makes Git refuse to remove an existing directory.
        # The timeout occurred creating this path, which was absent before the attempt.
        try:
            shutil.rmtree(wt)
        except FileNotFoundError:
            pass
        except OSError:
            return ["the partial worktree directory could not be removed"]
        removed = run(*remove)
        if removed is None or removed.returncode:
            listed = run("worktree", "list", "--porcelain", "-z")
            record = b"worktree " + os.path.realpath(os.fsencode(wt))
            if listed is None or listed.returncode or record in listed.stdout.split(b"\0"):
                return ["the partial worktree registration could not be removed"]
    if new_branch is not None:
        ref = f"refs/heads/{new_branch}"
        exists = run("show-ref", "--verify", "--quiet", ref)
        if exists is not None and exists.returncode == 1:
            return []
        deleted = run("branch", "-D", "--", new_branch)
        if deleted is None or deleted.returncode:
            return ["the new task branch could not be removed"]
    return []


def _parents_beneath(root: Path, sf: SprintFile, wt: Path) -> None:
    """W12b (F9): make a worktree's parent folders one at a time without following a link, from the repository (the
    default) or from the configured `worktree_root` (trusted as given, as the human wrote it)."""
    from .fsutil import LinkRefused, open_dir_beneath

    if wt.parent.is_relative_to(root):
        base, parts = root, wt.parent.relative_to(root).parts
    else:
        base, parts = wt.parent.parent, (wt.parent.name,)  # <worktree_root>/<sprint id>
        if not base.is_dir():
            base.mkdir(parents=True, exist_ok=True)
    try:
        os.close(open_dir_beneath(base, parts, create=True))
    except LinkRefused as e:
        raise RuntimeError(f"the folder of {shown(root, sf, wt)} is reached through a link or is not a folder "
                           f"({e.strerror or e}); remove the link") from None


def _on_macos() -> bool:
    return sys.platform == "darwin"


def _index_marker(root: Path, rel: str) -> None:
    from .fsutil import safe_write

    try:
        safe_write(root, rel, b"", exclusive=True)
    except FileExistsError:
        pass


def _exclude_index_marker(root: Path) -> None:
    """Keep the generated marker out of Git status and a normal git add."""
    import fcntl

    from .fsutil import git_run, open_at, open_dir_beneath

    common = git_run(root, "rev-parse", "--path-format=absolute", "--git-common-dir", text=True, check=True)
    fd = open_dir_beneath(Path(common.stdout.rstrip("\n")), ("info",), create=True)
    try:
        flags = os.O_CREAT | os.O_RDWR | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(open_at("exclude", flags, 0o644, fd), "a+b") as exclude:
            info = os.fstat(exclude.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("Git info/exclude must be a regular file without other links")
            fcntl.flock(exclude, fcntl.LOCK_EX)
            exclude.seek(0)
            pattern = f"/{INDEX_MARKER}".encode()
            if pattern not in exclude.read().splitlines():
                exclude.write(b"\n" + pattern + b"\n")
    finally:
        os.close(fd)


def _configure_checkout(wt: Path, sf: SprintFile, t: Task, *, new: bool) -> None:
    from .fsutil import git_run

    def setup(*args: str) -> None:
        result = git_run(wt, *args, text=True, timeout=sf.sprint.worktree_timeout_s, kill_group_on_timeout=True)
        if result.returncode:
            raise WorktreeSetupError(f"cannot configure the checkout for {t.id}: {result.stderr.strip()[:200]}")

    if sf.sprint.worktree == "sparse":
        setup("sparse-checkout", "set", "--cone", "--", *t.paths)
        if new:
            setup("read-tree", "-mu", "HEAD")
    elif not new:
        sparse = git_run(wt, "config", "--bool", "--get", "core.sparseCheckout", text=True)
        if sparse.stdout.strip() == "true":
            setup("sparse-checkout", "disable")
    if _on_macos():
        _index_marker(wt, INDEX_MARKER)


def _worktree(root: Path, sf: SprintFile, t: Task) -> tuple[Path, str, str | None]:
    """(worktree, branch, the commit its work starts from)."""
    from .fsutil import git_run

    sid = sf.sprint.id
    branch = f"sprint/{sid}/{t.id}"
    wt = worktree_dir(root, sf, t.id)
    base = base_ref(root, sf)
    if wt.is_symlink():
        raise RuntimeError(f"{shown(root, sf, wt)} is a link; remove it")
    _parents_beneath(root, sf, wt)  # W12b (F9): no linked folder on the way to it, also for a reused worktree
    if wt.exists():  # V11 (0.13.0): reused only when it is that task's own worktree on its own branch
        top = git_run(wt, "rev-parse", "--show-toplevel", text=True)
        head = git_run(wt, "symbolic-ref", "--short", "HEAD", text=True)
        if top.returncode != 0 or os.path.realpath(top.stdout.strip()) != os.path.realpath(wt) or \
                head.returncode != 0 or head.stdout.strip() != branch:
            raise RuntimeError(f"{shown(root, sf, wt)} exists but is not the worktree of {branch}; remove it")
        _configure_checkout(wt, sf, t, new=False)
        mb = git_run(root, "merge-base", base, branch, text=True)
        return wt, branch, (mb.stdout.strip() if mb.returncode == 0 else None)
    exists = git_run(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").returncode == 0
    start = sf.sprint.base  # unset: the checkout's HEAD, as before 0.21.0
    if exists:
        args = ["worktree", "add", str(wt), branch]
    else:
        args = ["worktree", "add", "-b", branch, str(wt)] + ([start] if start else [])
    sparse = sf.sprint.worktree == "sparse"
    if sparse:
        args.insert(2, "--no-checkout")
    timeout = sf.sprint.worktree_timeout_s
    try:
        out = git_run(root, *args, text=True, timeout=timeout, kill_group_on_timeout=True)
        if out.returncode != 0:
            raise WorktreeSetupError(f"cannot create the worktree for {t.id}: {out.stderr.strip()[:200]}")
        _configure_checkout(wt, sf, t, new=True)
    except subprocess.TimeoutExpired:
        cleanup = _clean_worktree_timeout(root, wt, None if exists else branch)
        reason = f"worktree creation for {t.id} timed out after {timeout} s"
        raise WorktreeSetupError(". ".join([reason, *cleanup])) from None
    except (OSError, WorktreeSetupError) as e:
        cleanup = _clean_worktree_timeout(root, wt, None if exists else branch) if sparse else []
        raise WorktreeSetupError(". ".join([str(e), *cleanup])) from None
    if exists:
        mb = git_run(root, "merge-base", base, branch, text=True)
        return wt, branch, (mb.stdout.strip() if mb.returncode == 0 else None)
    return wt, branch, _rev(root, start or "HEAD")


def sprint_env(sf: SprintFile, t: Task, branch: str, base: str) -> dict[str, str]:
    """S9: what a done command (and the task's command) may use instead of naming the base branch."""
    return {"STEWARD_SPRINT_ID": sf.sprint.id, "STEWARD_SPRINT_TASK": t.id, "STEWARD_SPRINT_BRANCH": branch,
            "STEWARD_SPRINT_BASE": base}


def commits(root: Path, base: str | None, branch: str | None) -> list[dict[str, str]]:
    """The commits on a task's branch since the commit its work started from, oldest first."""
    from .fsutil import git_run

    if not branch or not base or _rev(root, f"refs/heads/{branch}") is None:
        return []
    r = git_run(root, "log", "--reverse", "--format=%H%x09%s", f"{base}..refs/heads/{branch}", text=True)
    if r.returncode != 0:
        return []
    return [{"commit": h, "subject": _one_line(s)} for h, _, s in (ln.partition("\t") for ln in r.stdout.splitlines()) if h]


def changed_files(root: Path, base: str | None, branch: str | None) -> list[str]:
    from .fsutil import git_run

    if not branch or not base or _rev(root, f"refs/heads/{branch}") is None:
        return []
    r = git_run(root, "diff", "--name-only", f"{base}..refs/heads/{branch}", text=True)
    return [ln for ln in r.stdout.splitlines() if ln] if r.returncode == 0 else []


def _start_of(root: Path, sf: SprintFile, s: dict[str, Any]) -> str | None:
    """The commit a task's work started from: recorded when it ran, else where its branch left the base."""
    from .fsutil import git_run

    if s.get("base_commit"):
        return s["base_commit"]
    branch = s.get("branch")
    if not branch or _rev(root, f"refs/heads/{branch}") is None:
        return None
    mb = git_run(root, "merge-base", base_ref(root, sf), f"refs/heads/{branch}", text=True)
    return mb.stdout.strip() if mb.returncode == 0 and mb.stdout.strip() else None


def merge_state(root: Path, sf: SprintFile, s: dict[str, Any]) -> tuple[str, str | None]:
    """S13: ("merged", the branch tip) when the whole branch is in the base; ("checked merged", commit) when the checked
    commit is but later commits are not; ("waiting", None) otherwise. Read from git, never from the ledger alone."""
    from .fsutil import git_run

    base = base_ref(root, sf)
    tip = _rev(root, f"refs/heads/{s['branch']}") if s.get("branch") else None

    def inside(c: str | None) -> bool:
        return bool(c) and git_run(root, "merge-base", "--is-ancestor", c, base).returncode == 0

    if tip and inside(tip):
        return "merged", tip
    if inside(s.get("commit")):
        return "checked merged", s["commit"]
    return "waiting", None


# ---------------------------------------------------------------- the dispatcher
CHECK_OUTPUT = 8 * 1024  # D02: bytes of each check's output kept for the review brief


SERIAL_LOCK = "serial.lock"  # Q06: in .steward/sprints/<sprint>/, held while a serial done command runs


def serial_lock_rel(sid: str) -> str:
    return f"{WORK}/{sid}/{SERIAL_LOCK}"


SERIAL_ENV = "STEWARD_SERIAL_LOCK"  # S7 (C04): set, to the lock's path, in a command that runs under a serial lock
REPO_SERIAL_LOCK = ".steward/serial.lock"  # S7 (C04): the repository-wide lock, outside a sprint
SPRINT_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def _lock(dfd: int, name: str) -> int:
    from .fsutil import open_at

    try:  # open_at: a concurrent O_CREAT of one name can fail spuriously on macOS, so it is retried there
        return open_at(name, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
                       0o600, dfd)
    finally:
        os.close(dfd)


def serial_scope(root: Path, env: dict[str, str] | None = None) -> tuple[Path, str | None]:
    """S7 (C04): where `steward sprint serial` takes its lock: (the main checkout, the sprint id or None).

    The sprint is the one the command runs in: `STEWARD_SPRINT_ID` (set for a sprint task's agent and its done
    commands), else a task branch `sprint/<id>/<task>`. The lock lives in the main checkout, where the dispatcher
    takes it, also when the command runs in a task's worktree. Outside a sprint the sprint id is None and the lock is
    repository-wide."""
    from .fsutil import git_run

    env = os.environ if env is None else env
    main = root
    sid: str | None = None
    try:
        dirs = git_run(root, "rev-parse", "--absolute-git-dir", "--git-common-dir", text=True, timeout=30)
        branch = git_run(root, "symbolic-ref", "--short", "-q", "HEAD", text=True, timeout=30)
    except (OSError, ValueError, subprocess.SubprocessError):
        dirs = branch = None
    if dirs is not None and dirs.returncode == 0:
        lines = dirs.stdout.strip().splitlines()
        if len(lines) == 2:
            git_dir, common = Path(lines[0]).resolve(), (root / lines[1]).resolve()
            if git_dir != common and common.name == ".git":
                main = common.parent  # a linked worktree: the main checkout holds the locks
    given = env.get("STEWARD_SPRINT_ID", "")
    if SPRINT_ID.match(given):
        sid = given
    elif branch is not None and branch.returncode == 0:
        parts = branch.stdout.strip().split("/")
        if len(parts) == 3 and parts[0] == "sprint" and SPRINT_ID.match(parts[1]):
            sid = parts[1]
    return main, sid


def serial_rel(sid: str | None) -> str:
    return serial_lock_rel(sid) if sid else REPO_SERIAL_LOCK


def take_lock(main: Path, sid: str | None) -> int:
    """S7 (C04): open the serial lock of `sid` (or the repository-wide one) beneath `main`, without following a
    link, and return its descriptor (not yet locked)."""
    from .fsutil import open_dir_beneath

    parts = (*Path(WORK).parts, sid) if sid else (Path(WORK).parts[0],)
    return _lock(open_dir_beneath(main, parts, create=True), SERIAL_LOCK)


def serial(root: Path, argv: list[str], out=print, poll: float = 0.1) -> int:
    """S7 (C04): `steward sprint serial -- CMD…`: run CMD under the serial lock the dispatcher takes for serial done
    commands (the sprint-wide one inside a sprint, a repository-wide one outside), so such commands run one at a time.
    Waits for the lock, runs CMD with the terminal's standard streams, and returns CMD's exit code. A command already
    under that lock (`STEWARD_SERIAL_LOCK` names it) runs at once, so a serial done command can call it."""
    import fcntl

    main, sid = serial_scope(root)
    rel = serial_rel(sid)
    env = {**os.environ, SERIAL_ENV: rel}
    if os.environ.get(SERIAL_ENV) == rel:
        return _run(argv, env, out)
    fd = take_lock(main, sid)
    try:
        said = False
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if not said:
                    out(f"steward: waiting for the serial lock ({rel}"
                        + (f", sprint {sid})" if sid else ", repository-wide)"))
                    said = True
                time.sleep(poll)
        return _run(argv, env, out)
    finally:
        os.close(fd)  # closing the descriptor releases the flock


def _run(argv: list[str], env: dict[str, str], out) -> int:
    try:
        return subprocess.run(argv, env=env).returncode  # noqa: PLW1510 - the command's own exit code is the answer
    except FileNotFoundError:
        out(f"steward: {argv[0]}: command not found")
        return 127
    except PermissionError:
        out(f"steward: {argv[0]}: not executable")
        return 126


def take_serial(root: Path, sid: str, cancelled, deadline: dt.datetime, poll: float = 0.1) -> int | None:
    """Q06: wait for the sprint's serial lock (an exclusive flock on `.steward/sprints/<sprint>/serial.lock`, opened
    beneath the repository without following a link) and return its descriptor; None when a stop or the end of the
    window came first. Every process of the sprint (the dispatcher, `sprint recheck`) takes the same lock, so such
    checks run one at a time. Raises OSError when the lock file cannot be opened safely."""
    import fcntl

    fd = take_lock(root, sid)
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except BlockingIOError:
            if cancelled() or dt.datetime.now(dt.timezone.utc) >= deadline:
                os.close(fd)
                return None
            time.sleep(poll)
        except OSError:
            os.close(fd)
            raise


def _checks(cwd: Path, t: Task, cancelled, deadline: dt.datetime, env: dict[str, str] | None = None,
            capture: bool = False, lock: tuple[Path, str] | None = None,
            inherited: tuple[int, ...] = ()) -> list[dict[str, Any]]:
    """Each done command, polled: a stop or the end of the window ends it (V13). An unfinished command has exit None.
    D02: with `capture`, each result also holds the end of the command's output (`output`, for the review brief;
    never written to the ledger). Q06: a serial command (Task.serial) first waits for the sprint's serial lock
    (`lock`: the repository and the sprint id) and holds it while it runs; its result says `serial: true`."""
    res = []
    for c, serial in zip(t.done_commands(), t.serial()):
        mark = {"serial": True} if serial else {}
        if cancelled() or dt.datetime.now(dt.timezone.utc) >= deadline:
            res.append({"command": c, "exit": None, "note": "not run: stopped or the window ended", **mark})
            continue
        held = None
        if serial and lock is not None:
            try:
                held = take_serial(lock[0], lock[1], cancelled, deadline)
            except OSError as e:
                res.append({"command": c, "exit": None, **mark,
                            "note": f"not run: the sprint's serial lock ({serial_lock_rel(lock[1])}) cannot be used: {e}"})
                continue
            if held is None:
                res.append({"command": c, "exit": None, **mark,
                            "note": "not run: stopped or the window ended while it waited for the serial lock"})
                continue
        try:  # S7 (C04): a `steward sprint serial` inside the command sees that the lock is held for it
            res.append(_one_check(cwd, c, cancelled, deadline,
                                  {**(env or {}), SERIAL_ENV: serial_lock_rel(lock[1])} if held is not None and lock
                                  else env, capture, inherited))
        finally:
            if held is not None:
                os.close(held)  # closing the descriptor releases the flock
        res[-1].update(mark)
    return res


def _one_check(cwd: Path, c: str, cancelled, deadline: dt.datetime, env: dict[str, str] | None,
               capture: bool, inherited: tuple[int, ...] = ()) -> dict[str, Any]:
    """One done command, polled until it exits, a stop comes or the window ends (its exit is then None)."""
    import tempfile

    sink = tempfile.TemporaryFile() if capture else None
    proc = subprocess.Popen(c, shell=True, cwd=cwd, stdout=sink or subprocess.DEVNULL,
                            stderr=subprocess.STDOUT if sink else subprocess.DEVNULL,
                            start_new_session=True, env={**os.environ, **(env or {})}, pass_fds=inherited)
    out: dict[str, Any] | None = None
    while out is None:
        code = proc.poll()
        if code is not None:
            out = {"command": c, "exit": code}
        elif cancelled() or dt.datetime.now(dt.timezone.utc) >= deadline:
            from .runner import _terminate

            _terminate(proc)
            proc.wait()
            out = {"command": c, "exit": None, "note": "ended: stopped or the window ended"}
        else:
            time.sleep(0.05)
    if sink is not None:
        size = sink.seek(0, os.SEEK_END)
        sink.seek(max(0, size - CHECK_OUTPUT))
        out["output"] = ("…" if size > CHECK_OUTPUT else "") + sink.read().decode("utf-8", errors="replace")
        sink.close()
    return out


def _ledger_checks(checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in c.items() if k != "output"} for c in checks]


def _clean_commit(wt: Path) -> tuple[bool, str | None, list[str]]:
    """(no uncommitted changes, HEAD commit, the `git status --porcelain` lines) of a task's worktree (V11; S14)."""
    from .fsutil import git_run

    st = git_run(wt, "status", "--porcelain", text=True)
    head = git_run(wt, "rev-parse", "HEAD", text=True)
    lines = [ln for ln in st.stdout.splitlines() if ln.strip()] if st.returncode == 0 else []
    return (st.returncode == 0 and not lines), (head.stdout.strip() if head.returncode == 0 else None), lines


def _checkout_snapshot(root: Path, excluded: set[bytes]) -> dict[bytes, list[object]]:
    """Porcelain status, index entries and the content of already dirty paths."""
    from .fsutil import git_run

    saved: dict[bytes, list[object]] = {}
    index = git_run(root, "ls-files", "--stage", "-z", check=True)
    for entry in index.stdout.split(b"\0"):
        if entry:
            meta, path = entry.split(b"\t", 1)
            if path not in excluded:
                saved.setdefault(path, []).append(meta)
    status = git_run(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames",
                     "--ignore-submodules=none", check=True)
    for entry in status.stdout.split(b"\0"):
        if not entry or (path := entry[3:].rstrip(b"/")) in excluded:
            continue
        saved.setdefault(path, []).extend((entry[:2], _dirty_content(root, os.fsdecode(path))))
    return saved


def _dirty_content(root: Path, path: str) -> tuple | None:
    from .fsutil import open_dir_beneath

    *dirs, name = path.split("/")
    try:
        fd = open_dir_beneath(root, dirs)
        try:
            mode = os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode
            if stat.S_ISLNK(mode):
                return mode, os.readlink(name, dir_fd=fd)
            if stat.S_ISREG(mode):
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                with os.fdopen(os.open(name, flags, dir_fd=fd), "rb") as file:
                    if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                        raise OSError(f"{path} changed while its baseline was read")
                    return mode, hashlib.file_digest(file, "sha256").hexdigest()
            return (mode,)
        finally:
            os.close(fd)
    except OSError as e:
        if e.errno in (errno.ENOENT, errno.ENOTDIR):
            return None  # also covers a tracked path whose parent was replaced by a link
        raise


def _checkout_changes(t: Task, before: dict[bytes, Any], after: dict[bytes, Any]) -> str | None:
    allowed = [os.fsencode(p) for p in t.paths]
    changed = [os.fsdecode(p) for p in sorted(before) if before[p] != after.get(p)
               and not any(p == name or p.startswith(name + b"/") for name in allowed)]
    if changed:
        paths = ", ".join(repr(p) for p in changed[:10])
        return f"changed files outside its allowed paths: {paths}" + (
            f" (and {len(changed) - 10} more)" if len(changed) > 10 else "")
    return None


def _checkout_guard(root: Path, t: Task, attempt: dict[str, Any]) -> str | None:
    try:
        after = _checkout_snapshot(root, attempt["checkout_excluded"])
    except (OSError, subprocess.SubprocessError) as e:
        return f"could not check changes in the main checkout: {e}"
    return _checkout_changes(t, attempt["checkout_baseline"], after)


def _checkout_fingerprints(snapshot: dict[bytes, list[object]]) -> dict[str, str]:
    # A persisted baseline contains paths and digests, with no file contents.
    return {os.fsdecode(path): hashlib.sha256(repr(value).encode(errors="backslashreplace")).hexdigest()
            for path, value in snapshot.items()}


def _verdict(checks: list[dict[str, Any]], clean: bool, lines: list[str]) -> tuple[bool, str | None]:
    ok = all(c["exit"] == 0 for c in checks) and clean
    if ok:
        return True, None
    if clean:
        return False, "an acceptance command did not pass"
    shown_ = ", ".join(_one_line(ln, 120) for ln in lines[:10]) + (f" (and {len(lines) - 10} more)" if len(lines) > 10 else "")
    return False, f"uncommitted changes in its worktree: {shown_}"  # S14: the paths, at the moment it was seen


def _open_log(root: Path, rel: str) -> int:
    """The task log, appended to, never through a link: its folders are opened one at a time beneath the repository
    (W12b, F9), and the file itself with O_NOFOLLOW."""
    from pathlib import PurePosixPath

    from .fsutil import open_dir_beneath

    parts = PurePosixPath(rel).parts
    dfd = open_dir_beneath(root, parts[:-1], create=True)
    try:
        return os.open(parts[-1], os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
                       | getattr(os, "O_CLOEXEC", 0), 0o600, dir_fd=dfd)
    finally:
        os.close(dfd)


@dataclass(frozen=True)
class WatchdogReading:
    available_mem_mb: float
    swap_used_mb: float
    free_disk_mb: float
    load_1m: float | None


def _watchdog_readings(location: Path) -> WatchdogReading:
    import psutil

    try:
        load = psutil.getloadavg()[0]
    except (AttributeError, OSError, NotImplementedError):
        load = None
    return WatchdogReading(psutil.virtual_memory().available / MB, psutil.swap_memory().used / MB,
                           psutil.disk_usage(location).free / MB, load)


def _readings_text(readings: dict[str, Any]) -> str:
    load = readings.get("load_1m")
    return (f"{readings['available_mem_mb']:.0f} MiB memory available, "
            f"{readings['swap_used_mb']:.0f} MiB swap used, {readings['free_disk_mb']:.0f} MiB disk free"
            + (f", 1-minute load {load:.2f}" if load is not None else ""))


Attempt = tuple[subprocess.Popen, Path, str, Task, str, dict[str, Any]]


def _watchdog_can_pause() -> bool:
    return sys.platform != "win32"


class _Watchdog:
    def __init__(self, root: Path, lg, out):
        self.root, self.lg, self.out = root, lg, out
        self.settings: SprintWatchdog | None = None
        self.swap: deque[float] = deque()
        self.next_sample = 0.0
        self.next_log = 0.0
        self.paused: str | None = None
        self.paused_at = 0.0
        self.alerted = False
        self.recovered = 0
        self.pressure = False
        self.readings: dict[str, Any] = {}

    def record(self, tid: str, action: str, state: str, readings: dict[str, Any] | None = None,
               *, run: str | None = None) -> None:
        readings = self.readings if readings is None else readings
        note = f"{action} ({_readings_text(readings)})"
        self.lg.append("state", {"task": tid, "state": state, "watchdog_action": action,
                                 "readings": readings, "note": note, **({"run": run} if run else {})})
        self.out(f"{tid}: {note}")

    def resume(self, running: dict[str, Attempt]) -> None:
        from .runner import SprintControl

        if self.paused is not None and self.paused in running:
            SprintControl.write(self.root, running[self.paused][5]["run_id"], "running")
            self.record(self.paused, "resumed", "running", run=running[self.paused][5]["run_id"])
        self.paused = None

    def tick(self, sf: SprintFile, running: dict[str, Attempt], checking: str | None = None) -> dict | None:
        config = sf.sprint.watchdog
        now = time.monotonic()
        if self.settings != config:
            self.settings = config
            self.swap = deque(maxlen=config.swap_intervals + 1)
            self.next_sample, self.recovered, self.pressure = 0.0, 0, False
        if self.paused not in running or (self.paused and running[self.paused][0].poll() is not None):
            self.paused = None
        if not config.enabled:
            self.resume(running)
            return None
        if self.paused is not None and not self.alerted and now - self.paused_at >= config.max_pause_minutes * 60:
            self.alerted = True
            self.lg.append("watchdog_pause_alert", {"task": self.paused, "readings": self.readings,
                                                    "paused_s": round(now - self.paused_at, 3)})
            self.out(f"{self.paused}: watchdog pause exceeds {config.max_pause_minutes:g} minutes")
        if now < self.next_sample:
            return None
        self.next_sample = now + config.interval_s
        try:
            sample = _watchdog_readings(_resource_location(self.root, sf))
        except OSError as e:
            self.recovered = 0
            if now >= self.next_log:
                self.lg.append("watchdog_reading_error", {"note": f"could not read system resources: {e.strerror or type(e).__name__}"})
                self.next_log = now + 60
            return None

        self.swap.append(sample.swap_used_mb)
        growth = sample.swap_used_mb - min(self.swap)
        self.readings = {**asdict(sample), "swap_growth_mb": growth}
        recovered_above = config.soft_mem_mb + config.recovery_margin_mb
        self.pressure = (sample.available_mem_mb <= config.soft_mem_mb or
                         (sample.available_mem_mb <= recovered_above and growth >= config.swap_growth_mb))
        hard = sample.available_mem_mb <= config.hard_mem_mb
        if hard or (self.pressure and not _watchdog_can_pause()):
            targets = [tid for tid in reversed(running) if running[tid][0].poll() is None]
            if checking is not None:
                targets.append(checking)
            reason = "hard memory limit" if hard else "memory pressure (pause unavailable on Windows)"
            self.out(f"sprint {sf.sprint.id}: stopped by watchdog at {reason} ({_readings_text(self.readings)})")
            return self.lg.append("stop", {"by": "watchdog", "now": True, "reason": reason,
                                           "tasks": targets, "readings": self.readings})
        if sample.available_mem_mb <= recovered_above and now >= self.next_log:
            self.lg.append("watchdog_reading", {"readings": self.readings})
            self.next_log = now + 60
        if self.paused is not None:
            self.recovered = self.recovered + 1 if sample.available_mem_mb > recovered_above else 0
            if self.recovered >= 2:
                self.resume(running)
        elif self.pressure:
            tid = next((tid for tid in reversed(running) if running[tid][0].poll() is None), None)
            if tid is not None:
                from .runner import SprintControl

                SprintControl.write(self.root, running[tid][5]["run_id"], "paused")
                self.paused, self.paused_at, self.alerted, self.recovered = tid, now, False, 0
                self.record(tid, "paused", "paused", run=running[tid][5]["run_id"])
        return None


def _recover_main_checkout(root: Path, t: Task, start: dict) -> str | None:
    from .fsutil import open_dir_beneath
    from .runner import SprintControl

    try:
        rel = Path(SprintControl.relative(start["run"]) + ".baseline")
        fd = open_dir_beneath(root, rel.parts[:-1])
        try:
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            with os.fdopen(os.open(rel.name, flags, dir_fd=fd), "rb") as file:
                if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                    raise OSError("baseline must be a regular file")
                baseline = file.read()
        finally:
            os.close(fd)
        if hashlib.sha256(baseline).hexdigest() != start["checkout_baseline_sha256"]:
            return "the interrupted main checkout baseline changed"
        prior = json.loads(baseline)
        after = _checkout_fingerprints(_checkout_snapshot(root, {os.fsencode(p) for p in prior["excluded"]}))
        return _checkout_changes(t, {os.fsencode(p): v for p, v in prior["files"].items()},
                                 {os.fsencode(p): v for p, v in after.items()})
    except (KeyError, OSError, ValueError, subprocess.SubprocessError):
        return "could not check the interrupted attempt's main checkout baseline"


def _recovery_problem(root: Path, sf: SprintFile, t: Task, state: dict, start: dict) -> str | None:
    """Check branch identity and the recorded tip before unlocking a task's registered checkout."""
    from .fsutil import git_run, open_dir_beneath, owner_lock, release_owner_lock

    run = start.get("run")
    if run and re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{8}", run):
        lock = owner_lock(root, f"run-{run}")
        if lock is None:
            return f"run {run} still holds its ownership lock or the lock could not be checked"
        release_owner_lock(root, f"run-{run}", lock)
    branch = state.get("branch")
    if (branch == "(no worktree)") != (sf.sprint.worktree == "none" or not t.worktree):
        return "the configured checkout mode differs from the interrupted attempt"
    if branch == "(no worktree)":
        head = _rev(root, "HEAD")
        if head is None or head != start.get("head_commit"):
            return f"the main checkout tip {head or '(unknown)'} differs from the interrupted attempt's recorded commit"
        if state.get("guarded_checkout"):
            if task_sha(t) != start.get("task_sha256"):
                return "the interrupted main checkout task definition changed"
            return _recover_main_checkout(root, t, start)
        return None
    expected = f"sprint/{sf.sprint.id}/{t.id}"
    ref = f"refs/heads/{expected}"
    head = _rev(root, ref)
    known = state.get("commit") or state.get("head_commit") or state.get("base_commit")
    if branch != expected or head is None:
        return f"cannot identify its branch {expected}"
    if head != known:
        return f"branch {expected} is at {head}; its tip differs from the recorded commit {known or '(none)'}"
    wt = worktree_dir(root, sf, t.id)
    if state.get("worktree") != shown(root, sf, wt):
        return f"the recorded checkout of {expected} differs from its configured path"
    listing = git_run(root, "worktree", "list", "--porcelain", "-z", check=True)
    for block in listing.stdout.split(b"\0\0"):
        entry = block.split(b"\0")
        ours = os.fsencode(f"branch {ref}") in entry
        if entry[0] != b"worktree " + os.fsencode(wt.resolve()):
            if ours:
                return f"branch {expected} is registered at a different checkout"
            continue
        if not ours or not wt.is_dir():
            return f"the checkout at {shown(root, sf, wt)} does not belong to {expected}"
        base = root if wt.is_relative_to(root) else wt.parent.parent
        try:
            os.close(open_dir_beneath(base, wt.relative_to(base).parts))
        except OSError:
            return f"cannot open the checkout of {expected} safely"
        if any(item == b"locked" or item.startswith(b"locked ") for item in entry):
            top = git_run(wt, "rev-parse", "--show-toplevel", text=True)
            actual = git_run(wt, "symbolic-ref", "HEAD", text=True)
            common = ["rev-parse", "--path-format=absolute", "--git-common-dir"]
            main_dir = git_run(root, *common, text=True, check=True).stdout.rstrip("\n")
            worktree_git_dir = git_run(wt, *common, text=True)
            if (top.returncode or Path(top.stdout.rstrip("\n")).resolve() != wt.resolve()
                    or actual.returncode or actual.stdout.strip() != ref
                    or worktree_git_dir.returncode or Path(worktree_git_dir.stdout.rstrip("\n")).resolve() != Path(main_dir).resolve()):
                return f"the locked checkout at {shown(root, sf, wt)} could not be verified for {expected}"
            result = git_run(root, "worktree", "unlock", str(wt), text=True)
            if result.returncode:
                return f"could not unlock the checkout of {expected}: {result.stderr.strip()}"
        return None
    if wt.exists() or wt.is_symlink():
        return f"the checkout at {shown(root, sf, wt)} is not registered for {expected}"
    return None  # Git may recreate a missing checkout on the same branch.


def _remove_control(root: Path, run_id: str, *, baseline: bool = False) -> None:
    from .fsutil import entry_identity, remove_if_same
    from .runner import SprintControl

    rel = SprintControl.relative(run_id) + (".baseline" if baseline else "")
    remove_if_same(root, rel, entry_identity(root, rel))


def _recover_sprint(root: Path, sf: SprintFile, lg, evs: list[dict], now, out) -> int:
    sid = sf.sprint.id
    st = states(sf, evs)
    stop = stopped(evs)
    if plan(evs) is None or closed(evs, st) or (stop and stop.get("by") != "watchdog"):
        out(f"steward: sprint {sid} must be open to resume")
        return 65
    if now() >= sf.sprint.window.end:
        out(f"steward: the window of sprint {sid} has ended")
        return 65

    tasks = {t.id: t for t in sf.task}
    candidates = {tid for tid, s in st.items()
                  if s["state"] in (*BUSY, "stopped by watchdog") or s.get("recovery_pending")}
    for e in reversed(evs):
        tid = e.get("task")
        if tid not in candidates or e.get("state") != "running" or e.get("watchdog_action"):
            continue
        candidates.remove(tid)
        a = st[tid]
        reason = _recovery_problem(root, sf, tasks[tid], a, e)
        if reason is None:
            lg.append("order", {"task": tid, "order": "go", "by": "human", "retry": True, "recovery": True})
            if (run := e.get("run")) and re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{8}", run):
                _remove_control(root, run)
                if a.get("guarded_checkout"):
                    _remove_control(root, run, baseline=True)
            out(f"{tid}: re-ordered after interruption" + (" (still held)" if a.get("hold") else ""))
        else:
            note = f"{reason}; review before retrying"
            lg.append("state", {"task": tid, "state": "failed", "note": note, "recovery_pending": True})
            out(f"{tid}: {note}")
    for tid in reversed(order(sf)):
        if tid in candidates:
            note = "no recorded start for its interrupted attempt; review before retrying"
            lg.append("state", {"task": tid, "state": "failed", "note": note, "recovery_pending": True})
            out(f"{tid}: {note}")
    def resume_dispatch(latest):
        last_stop = stopped(latest)
        if closed(latest, states(sf, latest)) or (last_stop and last_stop.get("by") != "watchdog"):
            raise ValueError(f"sprint {sid} was stopped while recovering its tasks")
        return "dispatch_resumed", {"by": "human"}

    lg.transaction(resume_dispatch)
    return 0


def dispatch(root: Path, cfg: Any, sf: SprintFile, *, watch: bool = False, poll: float = 5.0,
             now=lambda: dt.datetime.now(dt.timezone.utc), out=print,
             on_fault: Callable[[Exception], None] | None = None, resume: bool = False) -> int:
    """Run the sprint until no task can progress (or, with `watch`, until the window ends, every task is finished,
    or `sprint stop`). A ready task that waits only for its order is waited for, until the window ends or
    `sprint stop` (X05)."""
    from .fsutil import git_run, owner_lock, release_owner_lock

    sid = sf.sprint.id
    lock = owner_lock(root, f"sprint-{sid}")  # V12 (0.13.0): one dispatcher per sprint
    if lock is None:
        out(f"steward: another dispatcher is running sprint {sid} (or its lock cannot be made); nothing was started")
        return 75
    main_lock = None
    pipe = ()
    completed = False
    try:
        if sf.sprint.worktree == "none":
            listing = git_run(root, "worktree", "list", "--porcelain", "-z")
            if listing.returncode or listing.stdout.split(b"\0", 1)[0] != b"worktree " + os.fsencode(root.resolve()):
                raise ValueError('worktree = "none" must start in the main Git checkout')
            main_lock = owner_lock(root, "sprint_main_checkout")
            if main_lock is None:
                out("steward: another sprint is using the main checkout (or its lock cannot be made)")
                return 75
        if _on_macos():
            try:
                if sf.sprint.worktree != "none":
                    _exclude_index_marker(root)
                _index_marker(root, f".steward/{INDEX_MARKER}")
            except (OSError, subprocess.SubprocessError) as e:
                raise ValueError(f"could not set up the macOS index marker: {e}") from e
        if resume:
            code = _recover_sprint(root, sf, led(root, sid, cfg.steward.repo_id), events(root, sid), now, out)
            if code:
                return code
        if os.name == "posix":
            pipe = os.pipe()
        owned = (lock,) if main_lock is None else (lock, main_lock)
        code = _dispatch(root, cfg, sf, watch, poll, now, out, on_fault, pipe[0] if pipe else None, owned)
        completed = True
        return code
    finally:
        for fd in pipe:
            os.close(fd)
        for name, fd in ((f"sprint-{sid}", lock), ("sprint_main_checkout", main_lock)):
            if fd is None:
                continue
            if completed or not pipe:
                release_owner_lock(root, name, fd)
            else:
                # An exiting supervisor still holds this lock while it tears down its job.
                os.close(fd)


class _Source:
    """S1: the sprint file, read again before each dispatch. A change is said and recorded; an invalid file is kept
    out (the dispatcher goes on with the version it last read).

    W12b (F7): an agent can write files outside its worktree (Claude Code's Edit and Write are not limited to it), so
    the file is read again only while no task runs, or on the human's order (`steward sprint reload`, an order in the
    ledger). A change made while a task ran is not used until that order. A running task keeps the definition it
    started with; a change to it is recorded as refused and never run."""

    def __init__(self, root: Path, sf: SprintFile, lg, out):
        self.root, self.p, self.sf, self.lg, self.out = root, path(root, sf.sprint.id), sf, lg, out
        self.sha = self._sha()
        self.held: str | None = None  # the hash of a version that changed while a task ran, waiting for an order
        self.seen_order = max((e.get("seq", 0) for e in events(root, sf.sprint.id) if _is_reload(e)), default=-1)

    def _sha(self) -> str | None:
        try:
            return hashlib.sha256(self.p.read_bytes()).hexdigest()
        except OSError:
            return None

    def _ordered(self) -> bool:
        orders = [e for e in events(self.root, self.sf.sprint.id) if _is_reload(e) and e.get("seq", 0) > self.seen_order]
        if orders:
            self.seen_order = max(e.get("seq", 0) for e in orders)
        return bool(orders)

    def refresh(self, running: dict[str, Task] | None = None) -> SprintFile:
        running = running or {}
        ordered = self._ordered()
        sha = self._sha()
        if sha is None:  # W12c (N3a): a file that cannot be read is never recorded as valid
            if ordered:
                self.lg.append("reloaded", {"sha256": None, "valid": False, "by": "human",
                                            "note": "the file could not be read"})
                self.out("the sprint file could not be read; going on with the version read before")
            return self.sf
        if sha == self.sha:
            if ordered:  # W12c (N3a): an edit held and then reverted no longer waits; the order settles it
                self.held = None
                self.lg.append("reloaded", {"sha256": sha, "valid": True, "by": "human", "changed": [], "new": [],
                                            "removed": [], "note": "the file had not changed"})
            return self.sf
        if not ordered and (running or self.held):
            if sha != self.held:
                self.held = sha
                self.lg.append("reloaded", {"sha256": sha, "valid": False, "held": True,
                                            "running": sorted(running),
                                            "note": "changed while a task ran; not used until a human orders a reload"})
                self.out(f"the sprint file changed while {', '.join(sorted(running)) or 'a task'} ran; it is not used "
                         f"until you order it: steward sprint reload {self.sf.sprint.id}")
            return self.sf
        self.sha, self.held = sha, None
        new, err = validate_file(self.p)
        if new is not None and new.sprint.id != self.sf.sprint.id:
            new, err = None, f"it declares sprint {new.sprint.id!r}"
        if new is not None and (new.sprint.worktree == "none") != (self.sf.sprint.worktree == "none"):
            new, err = None, 'switching to or from worktree = "none" needs a new dispatcher'
        by = {"by": "human"} if ordered else {}
        if new is None:
            self.lg.append("reloaded", {"sha256": sha, "valid": False, "note": err, **by})
            self.out(f"the sprint file changed but is not valid ({err}); going on with the version read before")
            return self.sf
        old = {t.id: task_sha(t) for t in self.sf.task}
        cur = {t.id: task_sha(t) for t in new.task}
        changed = sorted(i for i in cur if i in old and cur[i] != old[i])
        added, removed = sorted(set(cur) - set(old)), sorted(set(old) - set(cur))
        refused = sorted(i for i, t in running.items() if cur.get(i) != task_sha(t))  # never run while it runs
        self.lg.append("reloaded", {"sha256": sha, "valid": True, "changed": changed, "new": added, "removed": removed,
                                    **by, **({"refused": refused} if refused else {})})
        what = "; ".join(x for x in (f"changed {', '.join(changed)}" if changed else "",
                                     f"new {', '.join(added)}" if added else "",
                                     f"removed {', '.join(removed)}" if removed else "") if x) or "no task changed"
        self.out(f"the sprint file changed ({what}); the dispatcher uses it from now on"
                 + (f"; {', '.join(refused)} keep{'s' if len(refused) == 1 else ''} the definition "
                    f"{'it' if len(refused) == 1 else 'they'} started with (the change is refused while it runs)"
                    if refused else ""))
        self.sf = new
        return new


def _is_reload(e: dict[str, Any]) -> bool:
    return e.get("kind") == "order" and e.get("order") == "reload" and e.get("by") == "human"


def _stop_attempt(attempt: Attempt) -> None:
    proc, *_rest, data = attempt
    if not data.get("terminated") and proc.poll() is None:
        proc.terminate()  # steward run stops its own job and records the interruption
        data["terminated"] = True


def _dispatch(root: Path, cfg: Any, sf: SprintFile, watch: bool, poll: float, now, out, on_fault,
              pipe: int | None, owned: tuple[int, ...]) -> int:
    from . import blackouts

    sid = sf.sprint.id
    lg = led(root, sid, cfg.steward.repo_id)
    source = _Source(root, sf, lg, out)
    run_cfg = getattr(cfg, "run", None)
    run_logs = (getattr(run_cfg, "logs", None) or ".steward/runs").rstrip("/")
    guarded = sf.sprint.worktree == "none"
    checkout_excluded = {os.fsencode(f"{DIR}/{sid}.jsonl"),
                         os.fsencode(getattr(run_cfg, "ledger", "development/runs.jsonl"))}
    running: dict[str, Attempt] = {}
    refused: dict[str, dict[str, str]] = {}
    watchdog = _Watchdog(root, lg, out)
    unattended = _unattended.Session(root, cfg, sf, lg, out)  # 1.3 H5/H6/H7: pause, envelope, decisions
    if not any(e.get("kind") == "opened" for e in events(root, sid)):
        lg.append("opened", {"sprint": sid, "tasks": order(sf), "dispatch": sf.sprint.dispatch})
    for tid, s in states(sf, events(root, sid)).items():  # V12: work an ended dispatcher left unfinished
        if s["state"] in BUSY:
            lg.append("state", {"task": tid, "state": "failed", "branch": s.get("branch"), "recovery_pending": True,
                                "note": f"its dispatcher ended before it finished; recover with steward sprint resume {sid}"})
            out(f"{tid}: failed (left unfinished by an earlier dispatcher)")
    told: set[str] = set()
    said: list[str] = []  # the tasks last named as waiting for an order
    launched = False  # X05: whether this dispatcher has started a task
    limit_said: dt.datetime | None = None  # D02: the reset time last named as waited for
    while True:
        sf = source.refresh({tid: r[3] for tid, r in running.items()})
        unattended.refresh(sf)
        idle_poll = min(poll, sf.sprint.watchdog.interval_s) if sf.sprint.watchdog.enabled else poll
        tasks = {t.id: t for t in sf.task}
        evs = events(root, sid)
        st = states(sf, evs)
        stop = stopped(evs)
        if not stop and (running or sf.sprint.window.start <= now() < sf.sprint.window.end):
            stop = watchdog.tick(sf, running)
        if stop and stop.get("now"):
            for attempt in reversed(running.values()):
                _stop_attempt(attempt)
        elif stop:
            watchdog.resume(running)  # a graceful stop drains running attempts
        elif watchdog.paused is not None and now() >= sf.sprint.window.end:
            _stop_attempt(running[watchdog.paused])
        # finished runs: the acceptance commands decide
        settled: list[tuple[str, str]] = []
        _confirm_provider_starts(root, cfg, running, lg)
        for tid in reversed(list(running)):
            proc, wt, branch, started_as, base, a = running[tid]
            if proc.poll() is None:
                continue
            if a.get("provider_pending") and proc.returncode != blackouts.EXIT_REFUSED:
                _confirm_provider_starts(root, cfg, {tid: running[tid]}, lg, locked=True)
            del running[tid]
            if watchdog.paused == tid:
                watchdog.paused = None
            _remove_control(root, a["run_id"])
            if guarded:
                settled.append((tid, a["run_id"]))
            if proc.returncode == blackouts.EXIT_REFUSED and a["agent"] != "shell":
                run = _launch_result(root, cfg, a["run_id"])
                if run is not None and run.get("status") == "refused":
                    why = run["launch_refusal"]
                    lg.append("launch_refusal", {"task": tid, "run": a["run_id"], "agent": a["agent"],
                                                 "note": why, "branch": branch})
                    can_retry = now() + dt.timedelta(minutes=started_as.limits.wall_minutes) <= sf.sprint.window.end
                    if a.get("automatic") and can_retry and not stopped(events(root, sid)):
                        refused.setdefault(tid, {})[a["agent"]] = why
                    else:
                        lg.append("state", {"task": tid, "state": "refused", "branch": branch, "note": why})
                    out(f"{tid}: refused ({why})")
                    continue
            refused.pop(tid, None)
            stop = stopped(events(root, sid))
            if stop and stop.get("by") == "watchdog" and tid in stop.get("tasks", ()):
                watchdog.record(tid, "stopped by watchdog", "stopped by watchdog", stop["readings"])
                _record_attempt(root, cfg, sid, tid, a, "failed", now())
                continue
            t = started_as  # W12b (F7): the definition it started with decides, whatever the file says now
            if guarded and (violation := _checkout_guard(root, t, a)):
                lg.append("state", {"task": tid, "state": "failed", "branch": branch, "note": violation})
                _record_attempt(root, cfg, sid, tid, a, "failed", now())
                out(f"{tid}: failed ({violation})")
                continue
            if proc.returncode != 0:
                moves = _moves(cfg, t)  # D02b: also a task that names a worker, with [delegation]
                end = _cannot_run(root, cfg, sid, tid, a, now(), redelegated=moves)
                partial = None
                who = COMMITS_STOPPED.get(a.get("agent"))  # Q06: Antigravity's uncommitted edits too
                if end is not None and who and t.permissions != "read-only" and not guarded:
                    partial = _commit_stopped(wt, sf, t, end, {**os.environ, **sprint_env(sf, t, branch, base)},
                                              who)
                kept = {"commit": partial} if partial else {}
                said_partial = f"; {who}'s partial work is committed" if partial else ""
                if end is not None and moves:  # D02: the next agent takes it on the same branch
                    named = {"moved_from": t.agent} if t.agent != AUTO else {}
                    lg.append("state", {"task": tid, "state": "redelegated", "branch": branch, "agent": a["agent"],
                                        "model": a["model"], "reason": end.kind, "reset": end.reset, **named, **kept,
                                        "note": f"{a['agent']} cannot run ({_ending_text(end)}); "
                                                + (f"the task names {t.agent} and moves from it: " if named else "")
                                                + "the next agent takes it on the same branch, keeping its commits"
                                                + said_partial})
                    _record_attempt(root, cfg, sid, tid, a, "redelegated", now(), end.kind)
                    out(f"{tid}: redelegated ({a['agent']} cannot run: {_ending_text(end)}"
                        + (f"; moved from the named agent {t.agent}" if named else "") + ")")
                    continue
                why = f"steward run exited {proc.returncode}" + (
                    f"; {a['agent']} cannot run ({_ending_text(end)})" if end is not None else "") + said_partial
                lg.append("state", {"task": tid, "state": "failed", "note": why, "branch": branch, **kept})
                _record_attempt(root, cfg, sid, tid, a, "failed", now(), end.kind if end else None)
                out(f"{tid}: failed ({why})")
                continue
            if stop:  # V13: no acceptance after a stop
                lg.append("state", {"task": tid, "state": "failed", "branch": branch, "note": "stopped before its checks"})
                _record_attempt(root, cfg, sid, tid, a, "failed", now())
                out(f"{tid}: failed (stopped before its checks)")
                continue
            head = _rev(wt, "HEAD") if wt != root else None
            lg.append("state", {"task": tid, "state": "checking", "branch": branch,
                                **({"head_commit": head} if head else {})})
            review = a.get("role") == "worker"  # D02: a worker's passing task waits for the master's review

            def cancelled():
                interruption = stopped(events(root, sid)) or watchdog.tick(sf, running, checking=tid)
                if interruption and interruption.get("now"):
                    for attempt in reversed(running.values()):
                        _stop_attempt(attempt)
                return bool(interruption)

            checks = _checks(wt, t, cancelled, sf.sprint.window.end,
                             sprint_env(sf, t, branch, base), capture=review, lock=(root, sid),
                             inherited=owned if pipe is not None else ())
            stop = stopped(events(root, sid))
            if stop and stop.get("by") == "watchdog" and tid in stop.get("tasks", ()):
                watchdog.record(tid, "stopped by watchdog", "stopped by watchdog", stop["readings"])
                _record_attempt(root, cfg, sid, tid, a, "failed", now())
                continue
            clean, commit, lines = _clean_commit(wt) if wt != root else (True, None, [])
            ok, note = _verdict(checks, clean, lines)
            if guarded and (violation := _checkout_guard(root, t, a)):
                ok, note = False, violation
            n = sum(c["exit"] == 0 for c in checks)
            if ok and review:
                brief = write_review(root, sf, t, a["agent"], a["model"], branch, a.get("base_commit"), commit,
                                     checks, events(root, sid))
                lg.append("state", {"task": tid, "state": "review", "checks": _ledger_checks(checks), "branch": branch,
                                    "commit": commit, "review": brief, "agent": a["agent"], "role": "worker",
                                    "note": f"passed its checks; the master reviews it ({brief}), then: steward "
                                            f"sprint accept {sid} {tid}"})
                _record_attempt(root, cfg, sid, tid, a, "review", now())
                out(f"{tid}: review ({n} of {len(checks)} checks passed; {a['agent']} did it); the master reads "
                    f"{brief}, then steward sprint accept {sid} {tid} (or rework {sid} {tid} --note …)")
                continue
            lg.append("state", {"task": tid, "state": "done" if ok else "failed", "checks": _ledger_checks(checks),
                                "branch": branch, "commit": commit, "note": note,
                                **({"uncommitted": lines[:50]} if lines else {})})
            _record_attempt(root, cfg, sid, tid, a, "done" if ok else "failed", now())
            if ok and guarded:
                out(f"{tid}: done ({n} of {len(checks)} checks passed); review its changes in the main checkout")
            elif ok:
                out(f"{tid}: done ({n} of {len(checks)} checks passed); branch {branch} waits for your merge")
            else:
                out(f"{tid}: failed ({n} of {len(checks)} checks passed"
                    + (")" if clean and note == "an acceptance command did not pass" else f"; {note})"))
        evs = events(root, sid)
        st = states(sf, evs)
        for tid, run_id in settled:
            if st[tid]["state"] not in (*BUSY, "stopped by watchdog"):
                _remove_control(root, run_id, baseline=True)
        unattended.sweep(sf, evs)
        evs = events(root, sid)
        st = states(sf, evs)
        stop = stopped(evs)
        planned = plan(evs) or order(sf)
        for tid in order(sf):
            if tid not in planned and tid not in told:
                told.add(tid)
                out(f"{tid} is in the sprint file but not in the sprint; record it with: steward sprint add {sid} {tid}")
        t_now = now()
        in_window = sf.sprint.window.start <= t_now < sf.sprint.window.end
        held = not unattended.may_start(evs, t_now)  # this project's ground stop, or the envelope's max_hours
        if not stop and in_window and not watchdog.pressure and watchdog.paused is None and not held:
            for tid in order(sf):
                if len(running) >= sf.sprint.max_parallel:
                    break
                s, t = st[tid], tasks[tid]
                if not _startable(s, t_now) or s.get("hold") or tid in running or tid not in planned:
                    continue
                if sf.sprint.dispatch == "order" and not s.get("go"):
                    continue
                if t_now + dt.timedelta(minutes=t.limits.wall_minutes) > sf.sprint.window.end:
                    continue  # it would not finish before the window ends
                active = [run[3] for run in running.values()]
                if t.slot is not None and any(t.slot == other.slot for other in active):
                    continue
                budget = sf.sprint.resources.mem_budget_mb
                if budget is not None and fsum(other.limits.mem_mb or 0 for other in [t, *active]) > budget:
                    continue
                what, a = assign(root, cfg, t, s, events(root, sid), t_now, refused.get(tid))
                if what == "refused":
                    refused.pop(tid, None)
                    lg.append("state", {"task": tid, "state": "refused", "branch": s.get("branch"), "note": a["why"]})
                    out(f"{tid}: refused ({a['why']})")
                    continue
                if what == "wait":
                    refused.pop(tid, None)
                    if s["state"] != "waiting" or s.get("until") != a["until"]:
                        lg.append("state", {"task": tid, "state": "waiting", "until": a["until"],
                                            "branch": s.get("branch"), "note": a["why"]})
                        out(f"{tid}: waiting until {a['until']} ({a['why']})")
                    continue
                if what == "fail":
                    refused.pop(tid, None)
                    lg.append("state", {"task": tid, "state": "failed", "branch": s.get("branch"), "note": a["why"]})
                    out(f"{tid}: failed ({a['why']})")
                    continue
                try:
                    wt, branch, base_commit = ((root, "(no worktree)", None) if guarded or not t.worktree
                                               else _worktree(root, sf, t))
                except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
                    refused.pop(tid, None)
                    reason = f"Git timed out during worktree setup for {tid} after {e.timeout} s" \
                        if isinstance(e, subprocess.TimeoutExpired) else str(e)
                    if on_fault is not None and isinstance(e, WorktreeSetupError):
                        on_fault(e)
                    lg.append("state", {"task": tid, "state": "failed", "note": reason})
                    out(f"{tid}: failed ({reason})")
                    continue
                try:
                    if guarded:
                        a["checkout_baseline"] = _checkout_snapshot(root, checkout_excluded)
                        a["checkout_excluded"] = checkout_excluded
                    if now() + dt.timedelta(minutes=t.limits.wall_minutes) > sf.sprint.window.end or \
                            stopped(events(root, sid)):  # V13: the clock and stop read again after setup
                        continue
                    stop = watchdog.tick(sf, running)
                    if stop or watchdog.pressure or watchdog.paused is not None:
                        break
                    launched = True
                    running[tid] = _launch(root, sf, t, wt, branch, base_commit, run_logs, lg, out, a,
                                           s.get("note") if s["state"] == "rework" else None, pipe=pipe, owned=owned)
                except (OSError, subprocess.SubprocessError) as e:
                    refused.pop(tid, None)
                    where = ("the baseline, log or settings" if guarded else "its log or settings")
                    lg.append("state", {"task": tid, "state": "failed", "branch": branch,
                                        "note": f"{where} could not be opened safely: {e}"})
                    out(f"{tid}: failed ({where} could not be opened safely: {e})")
        if running:
            time.sleep(min(idle_poll, 0.5))
            continue
        if unattended.no_eligible_work(sf, events(root, sid), t_now):
            break
        if held and not stopped(events(root, sid)):
            if watch and unattended.holding and now() < sf.sprint.window.end:
                time.sleep(idle_poll)  # holding for the researcher's `available`, never spinning
                continue
            break
        st = states(sf, events(root, sid))
        waiting = [i for i, s in st.items() if s["state"] in STARTABLE and i in planned]
        t_now = now()
        # D02: a task waiting for a worker's reset time is waited for, when it can still finish inside the window
        due = sorted(u for i in planned if i in st and st[i]["state"] == "waiting" and not st[i].get("hold")
                     and (u := _when(st[i].get("until"))) is not None
                     and u + dt.timedelta(minutes=tasks[i].limits.wall_minutes) <= sf.sprint.window.end)
        if not stop and due and t_now < sf.sprint.window.end:
            if due[0] != limit_said:
                limit_said = due[0]
                out(f"waiting until {due[0].isoformat()} for a worker's reset (on_limit = wait)")
            time.sleep(min(idle_poll, max(0.05, (due[0] - t_now).total_seconds())))
            continue
        if watch:  # S3: stay while the window is open and any task can still become ready (retry, recheck, order)
            if stop or t_now >= sf.sprint.window.end:
                break
            if not [i for i in planned if i in st and st[i]["state"] not in ("done", "skipped")]:
                break  # every task is finished
            if t_now < sf.sprint.window.start:
                time.sleep(min(idle_poll, max(0.05, (sf.sprint.window.start - t_now).total_seconds())))
            else:
                time.sleep(idle_poll)  # wait for an order, a release or the end, never spinning
            continue
        if not stop and in_window and waiting and watchdog.pressure:
            time.sleep(idle_poll)
            continue
        if stop or not waiting or t_now >= sf.sprint.window.end:
            break
        # V14 (0.14.0): what could start now: ordered (or auto), not held, and fitting before the window ends
        startable = [i for i in waiting if (st[i].get("go") or sf.sprint.dispatch == "auto") and not st[i].get("hold")
                     and t_now + dt.timedelta(minutes=tasks[i].limits.wall_minutes) <= sf.sprint.window.end]
        if t_now < sf.sprint.window.start:
            out(f"the window opens at {sf.sprint.window.start.isoformat()}; nothing was started "
                "(steward sprint start --watch waits for it)")
            break
        if not startable:
            ordered = [i for i in waiting if st[i].get("go") or sf.sprint.dispatch == "auto"]
            if not ordered and sf.sprint.dispatch == "order":
                # X05: started with no task ordered, it waits for an order, until the window ends or
                # `sprint stop`; once it has started a task, it returns when nothing more can start, as before
                if launched:
                    out("waiting for orders: " + ", ".join(f"steward sprint go {sid} {i}" for i in waiting))
                    break
                if waiting != said:
                    said = list(waiting)
                    out("waiting for orders: " + ", ".join(f"steward sprint go {sid} {i}" for i in waiting)
                        + f" (until the window ends, or steward sprint stop {sid})")
                time.sleep(idle_poll)
                continue
            if ordered:
                out("nothing more can start now: " + ", ".join(
                    f"{i} ({'held' if st[i].get('hold') else 'would not finish before the window ends'})" for i in ordered))
            break
    return 0


def _launch(root: Path, sf: SprintFile, t: Task, wt: Path, branch: str, base_commit: str | None, run_logs: str,
            lg, out, a: dict[str, Any] | None = None,
            rework: str | None = None, *, pipe: int | None = None, owned: tuple[int, ...] = ()) -> Attempt:
    """Start one attempt. `a` is who runs it (D02: the agent an `auto` task was given, its model and its role);
    `rework` is the master's note when the task was sent back. The returned Task is the definition as the file
    gave it (W12b, F7); the attempt runs as `a` says."""
    from . import blackouts
    from .fsutil import safe_write
    from .runner import SPRINT_FD, SprintControl, new_run_id

    a = dict(a or {"agent": t.agent, "model": t.model, "role": None})
    rt = t if a["agent"] == t.agent and a["model"] == t.model else t.model_copy(
        update={"agent": a["agent"], "model": a["model"]})
    if rework:
        rt = rt.model_copy(update={"prompt": ((rt.prompt or "") + "\n\nThe master sent this task back for rework: "
                                              + rework).strip()})
    sid, tid = sf.sprint.id, t.id
    settings = None
    if rt.agent == "antigravity":
        rel = settings_rel(sid, tid)
        safe_write(root, rel, (json.dumps(agy_settings(rt), indent=1) + "\n").encode())
        settings = root / rel
    run_id = new_run_id()
    argv = [sys.executable, "-m", "steward.cli", "run", "--repo", str(root), "--run-id", run_id,
            "--label", f"sprint:{sid}:{tid}", "--wall", str(int(t.limits.wall_minutes * 60))]
    if t.limits.idle_minutes:
        argv += ["--hang-cpu", str(int(t.limits.idle_minutes * 60))]
    if t.limits.mem_mb is not None:
        argv += ["--mem", str(t.limits.mem_mb)]
    argv += ["--", *command(rt, sf, settings)]
    base = base_ref(root, sf)
    env = {**os.environ, **sprint_env(sf, t, branch, base)}
    if sf.sprint.worktree == "sparse" and t.worktree:
        env["STEWARD_SPRINT_MAIN_CHECKOUT"] = str(root)
    env.pop(blackouts.SPRINT_AGENT, None)
    env.pop(SPRINT_FD, None)
    if pipe is not None:
        env[SPRINT_FD] = str(pipe)
    if rt.agent != "shell":
        env[blackouts.SPRINT_AGENT] = rt.agent
    a["provider_pending"] = blackouts.SPRINT_AGENT in env
    lrel = log_rel(sid, tid)
    head = _rev(wt, "HEAD")
    checkpoint = {}
    if "checkout_baseline" in a:
        baseline = json.dumps({"files": _checkout_fingerprints(a["checkout_baseline"]),
                               "excluded": sorted(map(os.fsdecode, a["checkout_excluded"]))}).encode()
        safe_write(root, SprintControl.relative(run_id) + ".baseline", baseline, mode=0o600, exclusive=True)
        checkpoint["checkout_baseline_sha256"] = hashlib.sha256(baseline).hexdigest()
    fd = _open_log(root, lrel)
    try:
        a["offset"] = os.fstat(fd).st_size  # D02: this attempt's output starts here (its ending is read from it)
        started = dt.datetime.now(dt.timezone.utc)
        stamp = started.strftime("%Y-%m-%dT%H:%M:%SZ")
        a["started"] = started.isoformat()  # to the microsecond: the agents ledger's window of this attempt
        os.write(fd, f"--- {stamp} {tid} run {run_id} ({rt.agent}) ---\n".encode())
        a["base_commit"], a["log"], a["run_id"] = base_commit, lrel, run_id
        lg.append("state", {"task": tid, "state": "running", "branch": branch, "agent": rt.agent, "model": rt.model,
                            "worktree": shown(root, sf, wt), "run": run_id, "run_log": f"{run_logs}/{run_id}.log",
                            "log": lrel, "task_sha256": task_sha(t), "base": base, "base_commit": base_commit,
                            **({"head_commit": head} if head else {}), **checkpoint,
                            "permissions": t.permissions, **({"role": a["role"]} if a.get("role") else {}),
                            **({"guarded_checkout": True} if sf.sprint.worktree == "none" else {}),
                            **({"rework": True} if rework else {}),
                            **({"provider_guarded": True} if a["provider_pending"] else {}),
                            **({"moved_from": t.agent} if t.agent not in (AUTO, rt.agent) else {})})
        inherited = {"pass_fds": (pipe, *owned)} if pipe is not None else {}
        proc = subprocess.Popen(argv, cwd=wt, stdin=subprocess.DEVNULL, stdout=fd, stderr=fd, env=env, **inherited)
    finally:
        os.close(fd)
    who = f"{rt.agent}{', ' + rt.model if rt.model else ''}" + (f", the {a['role']}" if a.get("role") else "")
    out(f"{tid}: running ({who}) on {branch}; log {lrel}")
    return proc, wt, branch, t, base, a


# ---------------------------------------------------------------- delegation (D02, STW-061)
def _when(value: Any) -> dt.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def _startable(s: dict[str, Any], now: dt.datetime) -> bool:
    """A task the dispatcher may start: ready, re-delegated, sent back for rework, or waiting and its time has come."""
    if s["state"] in STARTABLE:
        return True
    until = _when(s.get("until"))
    return s["state"] == "waiting" and (until is None or until <= now)


def role_of(cfg: Any, agent: str) -> str | None:
    """With [delegation]: "master" for the master, "worker" for any other agent adapter; None for the shell adapter
    or without [delegation] (a task then ends in done as before)."""
    d = getattr(cfg, "delegation", None)
    if d is None or agent in ("shell", AUTO):
        return None
    return "master" if agent == d.master else "worker"


def tried(evs: list[dict[str, Any]], tid: str) -> list[str]:
    """The agents that could not run this task in its current round: those re-delegated since its last order, rework,
    wait or result (a new round tries every agent again)."""
    out: list[str] = []
    for e in evs:
        if e.get("task") != tid:
            continue
        if e.get("kind") == "order" and e.get("order") == "go":
            out = []
        elif e.get("kind") == "state":
            st = e.get("state")
            if st == "redelegated" and isinstance(e.get("agent"), str):
                out.append(e["agent"])
            elif st in ("rework", "waiting", "done", "failed", "review"):
                out = []
    return out


def moved(evs: list[dict[str, Any]], tid: str) -> bool:
    """D02b: whether a task that names its agent was re-delegated since its last order or result (`go`, done or
    failed); it is then given out as an auto task until one of those comes."""
    out = False
    for e in evs:
        if e.get("task") != tid:
            continue
        if e.get("kind") == "order" and e.get("order") == "go":
            out = False
        elif e.get("kind") == "state":
            if e.get("state") == "redelegated":
                out = True
            elif e.get("state") in ("done", "failed"):
                out = False
    return out


def _moves(cfg: Any, t: Task) -> bool:
    """D02b: a task re-delegated when its agent cannot run: an auto task, or (with [delegation]) one that names a
    worker. Without [delegation], or naming the master or the shell adapter, it fails as before."""
    return t.agent == AUTO or role_of(cfg, t.agent) == "worker"


COMMIT_ONLY = (f'msg=$1; {_SAFE_GIT} add -A && '
               f'{{ {_SAFE_GIT} diff --cached --quiet || {_SAFE_GIT} commit --no-verify -q -m "$msg"; }}')


# The agents whose uncommitted work is committed when their run ends in "cannot run" (D02b: Codex, whose sandbox
# cannot commit; Q06: Antigravity, whose headless run can end with a refused command before it commits; STW-069:
# Muse Code, committed by the sprint like Codex).
COMMITS_STOPPED = {"codex": "Codex", "antigravity": "Antigravity", "muse": "Muse Code"}


def _commit_stopped(wt: Path, sf: SprintFile, t: Task, end: Any, env: dict[str, str],
                    who: str = "Codex") -> str | None:
    """D02b: the commit step for a run that ended in "cannot run": its changes are committed (as COMMIT_STEP
    does after a run that exits 0), with a message that says the run was stopped, so the next agent starts from
    committed work. `who` names the agent in the message (Q06). The new HEAD, or None when nothing was committed."""
    from .fsutil import git_run

    before = git_run(wt, "rev-parse", "HEAD", text=True)
    why = (f"stopped by a limit ({_ending_text(end)})" if end.kind == "limited"
           else f"stopped before it finished ({_ending_text(end)})")
    msg = (f"{t.title} (sprint {sf.sprint.id}, {t.id}; written by {who}, committed by the sprint task; the run was "
           f"{why}; partial work)")
    try:
        subprocess.run(["/bin/sh", "-c", COMMIT_ONLY, "steward-sprint-commit", msg], cwd=wt, env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    after = git_run(wt, "rev-parse", "HEAD", text=True)
    if after.returncode != 0 or (before.returncode == 0 and after.stdout == before.stdout):
        return None
    return after.stdout.strip()


def _last_agent(evs: list[dict[str, Any]], tid: str) -> str | None:
    return next((e.get("agent") for e in reversed(_worker_starts(evs)) if e.get("task") == tid), None)


def assign(root: Path, cfg: Any, t: Task, s: dict[str, Any], evs: list[dict[str, Any]],
           now: dt.datetime, refused: dict[str, str] | None = None) -> tuple[str, dict[str, Any]]:
    """Select an agent, or return the reason for a wait, failure or policy refusal."""
    from . import blackouts, rtc
    from . import delegation as dg

    try:  # RTC N4: the task holds until a person lifts the stop; `until` is the stop's own (fixed) time, so the
        stop = rtc.ground_stop()  # dispatcher asks again each round without writing a new waiting event
    except Exception as exc:  # a damaged RTC record holds the task too
        return "refused", {"why": str(exc)}
    if stop is not None:
        return "wait", {"until": stop["since"], "why": rtc.describe_stop(stop)}
    if t.agent != AUTO and not (role_of(cfg, t.agent) == "worker" and moved(evs, t.id)):
        try:
            if t.agent in dg.AGENTS:
                blackouts.check(t.agent, now)
        except blackouts.StoreError as exc:
            return "refused", {"why": exc.note}
        except blackouts.Refused as exc:
            return "refused", {"why": str(exc)}
        return "run", {"agent": t.agent, "model": t.model, "role": role_of(cfg, t.agent)}
    # D02b: a task that names a worker and could not run with it is given out as an auto task is; the named agent is
    # asked for first in a later round (after a wait), when it is available again
    prefer = None if t.agent == AUTO else t.agent
    d = getattr(cfg, "delegation", None)
    if s["state"] == "rework" and d is not None:
        prefer = d.master if s.get("to") == "master" else _last_agent(evs, t.id)
    try:
        c = dg.choose(root, cfg, list(t.requires), now, tried(evs, t.id), prefer, refused=refused)
    except blackouts.StoreError as exc:
        return "refused", {"why": exc.note}
    except ValueError as e:
        return "fail", {"why": str(e)}
    if c.agent is not None:
        model = t.model if c.agent == t.agent else c.model  # the named agent keeps the task's model
        return "run", {"agent": c.agent, "model": model, "role": c.role, "why": c.why, "automatic": True}
    if c.until is not None:
        return "wait", {"until": c.until, "why": c.why}
    return ("refused" if c.refused else "fail"), {"why": c.why}


def _run_ledger(root: Path, cfg: Any):
    from .ledger import Ledger
    from .models import RunSection

    return Ledger(root / (cfg.run or RunSection()).ledger, "runs", cfg.steward.repo_id, base=root)


def _confirm_provider_starts(root: Path, cfg: Any, running: dict[str, Attempt], lg, *, locked: bool = False) -> None:
    from .ledger import LedgerError

    pending = {}
    for tid, attempt in running.items():
        assignment = attempt[5]
        if assignment.get("provider_pending"):
            pending[assignment["run_id"]] = (tid, assignment)
    if not pending:
        return
    try:
        checked = _run_ledger(root, cfg).read_checked(locked=locked)
    except (OSError, LedgerError):
        return
    if checked.errors or checked.torn_tail:
        return  # the supervisor may still be appending; the next poll reads again
    for event in checked.entries:
        if event.get("kind") == "provider_started" and event.get("run") in pending:
            tid, assignment = pending.pop(event["run"])
            lg.append("provider_started", {"task": tid, "run": event["run"], "started": event["started"]})
            assignment["provider_pending"] = False


def _launch_result(root: Path, cfg: Any, run_id: str) -> dict | None:
    from .ledger import LedgerError

    checked = _run_ledger(root, cfg).read_checked(locked=True)
    if checked.errors or checked.torn_tail:
        raise LedgerError("the run ledger is damaged; coworker launch outcome could not be verified")
    return next((e for e in reversed(checked.entries) if e.get("run") == run_id and e.get("kind") == "outcome"), None)


ENDING_TEXT = {"limited": "usage limit", "signed_out": "not signed in", "missing": "not installed",
               "sandbox": "its sandbox did not start",
               "refused": "a command it needed was refused: headless, it cannot ask for the permission"}  # Q06


def _ending_text(e: Any) -> str:
    kind = ENDING_TEXT.get(e.kind, e.kind)
    return kind + (f", resets {e.reset}" if e.reset else "")


def _cannot_run(root: Path, cfg: Any, sid: str, tid: str, a: dict[str, Any], now: dt.datetime,
                redelegated: bool = False):
    """D02: the "cannot run" ending of this attempt's output (D01's recogniser), recorded in the availability ledger
    (with `redelegated` and the task when the task goes to the next agent); None for a task failure, the shell
    adapter, or a log that cannot be read."""
    from . import delegation as dg

    agent = a.get("agent")
    if agent not in dg.AGENTS or not a.get("log"):
        return None
    end = dg.read_ending_from(agent, root / a["log"], int(a.get("offset") or 0), now)
    if end is not None:
        try:
            dg.record_ending(root, cfg.steward.repo_id, end, a["log"], task=f"{sid}/{tid}",
                             **({"redelegated": True} if redelegated else {}))
        except Exception:  # noqa: BLE001 - the ledger is advisory here; the sprint ledger still records the ending
            pass
    return end


def _record_attempt(root: Path, cfg: Any, sid: str, tid: str, a: dict[str, Any], outcome: str, now: dt.datetime,
                    reason: str | None = None) -> None:
    """D02: one attempt in the agents ledger (X03), with its agent, model and outcome; only with [delegation], and
    never for the shell adapter. The task is named `<sprint>/<task>`."""
    from . import delegation as dg
    from .ledger import Ledger
    from .models import AgentsSection

    if getattr(cfg, "delegation", None) is None or a.get("agent") not in dg.AGENTS:
        return
    rel = (cfg.agents or AgentsSection()).ledger
    name = f"{sid}/{tid}"

    def decide(entries: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
        n = 1 + sum(1 for e in entries if e.get("kind") == "attempt" and e.get("task") == name)
        return "attempt", {"task": name, "attempt": n, "agent": a["agent"], "provider": dg.PROVIDERS[a["agent"]],
                           "model": a.get("model") or "unknown", "suggested": None, "started": a.get("started"),
                           "ended": now.astimezone(dt.timezone.utc).isoformat(),
                           "reviewer": None, "status": outcome, "sprint": sid, "sprint_task": tid,
                           "role": a.get("role"), **({"reason": reason} if reason else {})}
    try:
        Ledger(root / rel, "agents", cfg.steward.repo_id, base=root).transaction(decide)
    except Exception:  # noqa: BLE001 - attribution must not stop the sprint; the sprint ledger has the attempt
        pass


def attempts(evs: list[dict[str, Any]], tid: str) -> list[dict[str, Any]]:
    """Each attempt of a task from the sprint ledger, newest first: its agent, model, role, times and outcome."""
    out: list[dict[str, Any]] = []
    for e in _attempt_events(evs):
        if e.get("task") != tid or e.get("kind") != "state":
            continue
        st = e.get("state")
        if st == "running" and e.get("watchdog_action") != "resumed":
            out.append({"agent": e.get("agent"), "model": e.get("model"), "role": e.get("role"),
                        "started": e.get("time"), "ended": None, "outcome": None, "reason": None, "reset": None})
        elif out and out[-1]["outcome"] is None and st in ("redelegated", "review", "done", "failed"):
            out[-1].update(ended=e.get("time"), outcome=st, reason=e.get("reason"), reset=e.get("reset"))
    return list(reversed(out))


def review_rel(sid: str, tid: str) -> str:
    return f"{WORK}/{sid}/{tid}.review.md"


DEVIATION = re.compile(r"^(#{1,6})\s+.*\bdeviation", re.I | re.M)


def deviations(text: str, limit: int = 8000) -> str | None:
    """The sections of a task record whose heading names deviations, up to the next heading of the same level."""
    found = []
    for m in DEVIATION.finditer(text):
        level = len(m.group(1))
        rest = text[m.end():]
        nxt = re.search(rf"^#{{1,{level}}}\s", rest, re.M)
        found.append((text[m.start():m.end()] + (rest[: nxt.start()] if nxt else rest)).strip())
    out = "\n\n".join(found)
    return (out[:limit] + "\n…") if len(out) > limit else (out or None)


def write_review(root: Path, sf: SprintFile, t: Task, agent: str, model: str | None, branch: str,
                 base: str | None, commit: str | None, checks: list[dict[str, Any]],
                 evs: list[dict[str, Any]]) -> str:
    """D02: the review brief for the master, in the task's log folder: the diff summary, the checks with their
    output, and the deviations the changed task records state. Returns its repository-relative path."""
    from .fsutil import git_run, safe_write

    sid, tid = sf.sprint.id, t.id
    guarded = sf.sprint.worktree == "none"
    lines = [f"# Review brief: sprint {sid}, task {tid}", "",
             f"- **Task:** {t.title}", f"- **Done by:** {agent}" + (f" ({model})" if model else "") + ", a worker"]
    if guarded:
        lines.append("- **Checkout:** main checkout")
    else:
        lines += [f"- **Branch:** `{branch}`" + (f" at `{commit[:12]}`" if commit else ""),
                  f"- **Started from:** `{(base or 'unknown')[:12]}`"]
    redelegated = [x for x in attempts(evs, tid) if x["outcome"] == "redelegated"]
    for x in redelegated:
        lines.append(f"- **Re-delegated:** {x['agent']} could not run ({x['reason']}"
                     + (f", resets {x['reset']}" if x["reset"] else "") + ")")
    lines += ["", "## Diff summary", ""]
    stat = git_run(root, "diff", "--stat", f"{base}..{commit}", text=True) if base and commit else None
    if guarded:
        lines.append("Review the task's changes in the main checkout.")
    else:
        lines += ["```", (stat.stdout.rstrip() if stat is not None and stat.returncode == 0 and stat.stdout.strip()
                          else "(no change, or the range could not be read)"), "```"]
    cs = commits(root, base, branch)
    if cs:
        lines += ["", "Commits, newest first:", ""] + [f"- `{c['commit'][:12]}` {c['subject']}" for c in reversed(cs)]
    lines += ["", "## Checks", ""]
    for c in checks:
        lines += [f"### `{c['command']}`: exit {c['exit']}", "", "```",
                  (c.get("output") or "(no output)").rstrip().replace("```", "'''"), "```", ""]
    lines += ["## Deviations the task records state", ""]
    found = []
    for rel in changed_files(root, base, branch):
        if not rel.endswith(".md") or not commit:
            continue
        shown_ = git_run(root, "show", f"{commit}:{rel}", text=True)
        dev = deviations(shown_.stdout) if shown_.returncode == 0 else None
        if dev:
            found += [f"From `{rel}`:", "", dev, ""]
    lines += found or (["Read the task record in the main checkout.", ""] if guarded else
                       ["No changed task record names a deviation.", ""])
    lines += ["## What the master does", "",
              ("Verify the work in the main checkout, then choose an order." if guarded else
               "Verify the work, fix it on the branch if needed, then one of:"), "",
              f"- `steward sprint accept {sid} {tid}`: marks it done;",
              f"- `steward sprint rework {sid} {tid} --note \"…\"`: sends it back (to the same worker, or "
              "`--to master`).", "", "Review and commit the changes when ready." if guarded else
              "Merging stays the master's step."]
    rel = review_rel(sid, tid)
    safe_write(root, rel, ("\n".join(lines) + "\n").encode("utf-8"))
    return rel


def accept(root: Path, cfg: Any, sf: SprintFile, tid: str, out=print) -> int:
    """`steward sprint accept`: a task in review is done (the master's step, after verifying)."""
    sid = sf.sprint.id
    s = states(sf, events(root, sid))[tid]
    if s["state"] != "review":
        out(f"steward: {tid} is {s['state']}; accept is for a task in review")
        return 64
    led(root, sid, cfg.steward.repo_id).append("state", {
        "task": tid, "state": "done", "branch": s.get("branch"), "commit": s.get("commit"), "by": "master",
        "accepted": True, "note": "accepted by the master"})
    out(f"{tid}: done (accepted by the master); branch {s.get('branch')} waits for your merge")
    return 0


def rework(root: Path, cfg: Any, sf: SprintFile, tid: str, note: str, to: str = "same", out=print) -> int:
    """`steward sprint rework`: a task in review goes back, with the master's note, to the same agent or the master."""
    sid = sf.sprint.id
    s = states(sf, events(root, sid))[tid]
    if s["state"] != "review":
        out(f"steward: {tid} is {s['state']}; rework is for a task in review")
        return 64
    if not note.strip():
        out("steward: --note says what to change")
        return 64
    t = next(x for x in sf.task if x.id == tid)
    if to == "master" and getattr(cfg, "delegation", None) is None:
        out("steward: --to master needs [delegation] in steward.toml")
        return 64
    if to == "master" and t.agent != AUTO:
        out(f"steward: {tid} names its agent ({t.agent}); only an auto task can be sent to the master")
        return 64
    led(root, sid, cfg.steward.repo_id).append("state", {
        "task": tid, "state": "rework", "branch": s.get("branch"), "by": "master", "to": to, "note": note.strip()})
    out(f"{tid}: rework ({'the master' if to == 'master' else 'the same agent'}); the dispatcher starts it again on "
        f"{s.get('branch')} (steward sprint start {sid})")
    return 0


def recheck(root: Path, cfg: Any, sf: SprintFile, tid: str, out=print) -> int:
    """S2: run a failed task's done commands on its branch's current head and record the result, by the human."""
    from .fsutil import git_run

    sid = sf.sprint.id
    t = next(x for x in sf.task if x.id == tid)
    s = states(sf, events(root, sid))[tid]
    if s["state"] != "failed":
        out(f"steward: {tid} is {s['state']}; recheck is for a failed task (its work is on its branch)")
        return 64
    if sf.sprint.worktree == "none" or s.get("guarded_checkout"):
        out(f"steward: {tid} used a guarded main checkout; retry with go --retry to capture a new baseline")
        return 65
    if t.worktree:
        wt = worktree_dir(root, sf, tid)
        branch = f"sprint/{sid}/{tid}"
        top = git_run(wt, "rev-parse", "--show-toplevel", text=True) if wt.is_dir() and not wt.is_symlink() else None
        head = git_run(wt, "symbolic-ref", "--short", "HEAD", text=True) if top is not None else None
        if top is None or top.returncode != 0 or os.path.realpath(top.stdout.strip()) != os.path.realpath(wt) or \
                head is None or head.stdout.strip() != branch:
            out(f"steward: no worktree of {branch} at {shown(root, sf, wt)}; nothing to recheck")
            return 65
    else:
        wt, branch = root, "(no worktree)"
    lg = led(root, sid, cfg.steward.repo_id)
    lg.append("state", {"task": tid, "state": "checking", "branch": branch, "by": "human", "recheck": True})
    review = s.get("role") == "worker" and getattr(cfg, "delegation", None) is not None  # D02: still the master's
    checks = _checks(wt, t, lambda: False, dt.datetime.max.replace(tzinfo=dt.timezone.utc),
                     sprint_env(sf, t, branch, base_ref(root, sf)), capture=review, lock=(root, sid))
    clean, commit, lines = _clean_commit(wt) if wt != root else (True, None, [])
    ok, note = _verdict(checks, clean, lines)
    n = sum(c["exit"] == 0 for c in checks)
    if ok and review:
        agent = s.get("agent") or t.agent
        brief = write_review(root, sf, t, agent, s.get("model"), branch, _start_of(root, sf, s), commit, checks,
                             events(root, sid))
        lg.append("state", {"task": tid, "state": "review", "checks": _ledger_checks(checks), "branch": branch,
                            "commit": commit, "review": brief, "agent": agent, "role": "worker", "by": "human",
                            "recheck": True, "note": f"passed its checks; the master reviews it ({brief}), then: "
                                                     f"steward sprint accept {sid} {tid}"})
        out(f"{tid}: review ({n} of {len(checks)} checks passed at {(commit or '?')[:12]}); the master reads {brief}")
        return 0
    checks = _ledger_checks(checks)
    lg.append("state", {"task": tid, "state": "done" if ok else "failed", "checks": checks, "branch": branch,
                        "commit": commit, "note": note, "by": "human", "recheck": True,
                        **({"uncommitted": lines[:50]} if lines else {})})
    if ok:
        out(f"{tid}: done ({n} of {len(checks)} checks passed at {(commit or '?')[:12]}); "
            f"branch {branch} waits for your merge")
        return 0
    out(f"{tid}: failed ({n} of {len(checks)} checks passed" + (")" if clean else f"; {note})"))
    return 1


# ---------------------------------------------------------------- status and watch (STW-052)
def status_doc(root: Path, sf: SprintFile, now: dt.datetime | None = None) -> dict[str, Any]:
    evs = events(root, sf.sprint.id)
    st = states(sf, evs)
    tasks = {t.id: t for t in sf.task}
    rows = []
    for tid in order(sf):
        s, t = st[tid], tasks[tid]
        start = _start_of(root, sf, s)
        cs = commits(root, start, s.get("branch"))
        log = s.get("log")
        rows.append({
            "id": tid, "title": t.title, "state": s["state"], "ordered": s["go"], "held": s["hold"], "after": t.after,
            "branch": s.get("branch"), "run": s.get("run"), "commit": s.get("commit"), "checks": s.get("checks") or [],
            "note": s.get("note"), "limits": t.limits.model_dump(
                mode="json", exclude={"mem_mb"} if t.limits.mem_mb is None else set()),
            "agent": t.agent, "model": t.model, "permissions": None if t.agent == "shell" else t.permissions,
            "started": s.get("started"), "ended": s.get("ended"), "log": log, "run_log": s.get("run_log"),
            "commits": cs, "changed_files": changed_files(root, start, s.get("branch")),
            "last_commit_subject": cs[-1]["subject"] if cs else None,
            "last_step": last_step(root / log) if log else None,
            "uncommitted": s.get("uncommitted") or [],
        })
        if "watchdog_readings" in s:
            rows[-1]["watchdog_readings"] = s["watchdog_readings"]
        if t.agent == AUTO or s.get("role") or s.get("state") in ("review", "waiting", "redelegated", "rework"):
            rows[-1]["delegation"] = {  # D02: only for a delegated task, so other tasks' rows are as before
                "role": s.get("role"), "agent": s.get("agent"), "until": s.get("until"), "review": s.get("review"),
                "attempts": attempts(evs, tid)}
    doc = {"id": sf.sprint.id, "path": path(root, sf.sprint.id).relative_to(root).as_posix(),
           "window": sf.sprint.window.model_dump(mode="json"), "window_state": window_state(sf, now),
           "dispatch": sf.sprint.dispatch, "tasks": rows}
    if (c := closed(evs, st)) is not None:  # S7 (C04): optional, only for a closed sprint
        doc["closed"] = c
    return doc


def _event_line(e: dict[str, Any]) -> str | None:
    k, t, when = e.get("kind"), e.get("task"), (e.get("time") or "")[11:19]
    if k == "opened":
        return f"{when} sprint opened: {', '.join(e.get('tasks') or [])}"
    if k == "order" and e.get("order") == "reload":
        return f"{when} reload ordered by the human"
    if k == "order":
        return f"{when} {t} order {e.get('order')}" + (" (retry)" if e.get("retry") else "") + \
            (f": {_one_line(e.get('reason'))}" if e.get("reason") else "")
    if k == "added":
        return f"{when} {t} added to the sprint"
    if k == "launch_refusal":
        return f"{when} {t} provider launch refused: {_one_line(e.get('note'))}"
    if k == "dispatch_resumed":
        return f"{when} sprint dispatch resumed"
    if k == "stop" and e.get("by") == "watchdog":
        return f"{when} stopped by watchdog ({_readings_text(e['readings'])})"
    if k == "watchdog_pause_alert":
        return f"{when} {t} still paused by watchdog ({_readings_text(e['readings'])})"
    if k == "stop":
        return f"{when} stop" + (" now" if e.get("now") else "")
    if k == "closed":  # S7 (C04)
        return f"{when} sprint closed; report {e.get('report') or '-'}"
    if k == "reloaded":
        if e.get("held"):
            return f"{when} the sprint file changed while a task ran (not used until a reload order)"
        refused = e.get("refused") or []
        return (f"{when} the sprint file changed" + ("" if e.get("valid") else " (not valid; not used)")
                + (f"; refused for running {', '.join(map(str, refused))}" if refused else ""))
    if k != "state":
        return None
    s = e.get("state")
    if e.get("watchdog_action"):
        return f"{when} {t} {e['note']}"
    if s == "running":
        return f"{when} {t} running ({e.get('agent')}) on {e.get('branch')}; log {e.get('log') or '-'}"
    if s == "checking":
        return f"{when} {t} checking" + (" (recheck)" if e.get("recheck") else "")
    if s == "redelegated":  # D02
        return (f"{when} {t} redelegated: {e.get('agent')} cannot run ({e.get('reason')}"
                + (f", resets {e.get('reset')}" if e.get("reset") else "") + ")"
                + (f"; moved from the named agent {e.get('moved_from')}" if e.get("moved_from") else ""))
    if s == "waiting":
        return f"{when} {t} waiting until {e.get('until')}" + (f"; {_one_line(e.get('note'))}" if e.get("note") else "")
    if s == "rework":
        return f"{when} {t} rework ({e.get('to')}): {_one_line(e.get('note'))}"
    if s == "done" and e.get("accepted"):
        return f"{when} {t} done: accepted by the master"
    checks = e.get("checks") or []
    parts = "; ".join(f"{_one_line(c.get('command'), 60)} -> {c.get('exit')}" for c in checks)
    line = f"{when} {t} {s}: {sum(c.get('exit') == 0 for c in checks)} of {len(checks)} checks passed"
    return line + (f" ({parts})" if parts else "") + (f"; {_one_line(e.get('note'))}" if e.get("note") else "")


def watch(root: Path, sid: str, *, poll: float = 2.0, out=print, once: bool = False) -> int:
    """One line per new event: ledger entries, new commits on a task's branch, a running task's last tool step.
    Ends when nothing runs and nothing ordered waits, when the sprint stops, or when its window ends. No model is
    called; everything comes from the ledger, git and the task logs."""
    seen_seq = -1
    seen_commits: set[str] = set()
    steps: dict[str, dict[str, str] | None] = {}
    sf = load(root, sid)
    while True:
        fresh, _ = validate_file(path(root, sid))
        sf = fresh if fresh is not None and fresh.sprint.id == sid else sf
        evs = events(root, sid)
        for e in evs:
            if e.get("seq", 0) > seen_seq:
                seen_seq = e.get("seq", 0)
                line = _event_line(e)
                if line:
                    out(line)
        st = states(sf, evs)
        for tid in order(sf):
            s = st[tid]
            for c in commits(root, _start_of(root, sf, s), s.get("branch")):
                if c["commit"] not in seen_commits:
                    seen_commits.add(c["commit"])
                    out(f"{tid} commit {c['commit'][:12]} {c['subject']}")
            if s["state"] == "running" and s.get("log"):
                step = last_step(root / s["log"])
                if step and step != steps.get(tid):
                    steps[tid] = step
                    out(f"{tid} step {step['tool']}: {step['command']}")
        busy = [i for i, s in st.items() if s["state"] in BUSY]
        ordered = [i for i, s in st.items() if s["state"] in ("planned", "ready", "waiting", *STARTABLE)
                   and not s.get("hold") and (s.get("go") or sf.sprint.dispatch == "auto")]
        ended = stopped(evs) is not None or window_state(sf) == "ended"
        if once or (not busy and (not ordered or ended)):
            return 0
        time.sleep(poll)


# ---------------------------------------------------------------- signatures, report, plan
def signatures(sf: SprintFile) -> dict[str, list[str]]:
    """Signature kind -> the tasks that need it (§3: pre-sign or defer before the sprint starts)."""
    out: dict[str, list[str]] = {}
    for t in sf.task:
        for n in t.needs:
            out.setdefault(n.split(":")[0], []).append(t.id)
    return out


def signing_advice(sf: SprintFile, root: Path, cfg: Any) -> list[str]:
    from . import signing

    need = signatures(sf)
    if not need:
        return ["No task declares a signature it needs."]
    end = sf.sprint.window.end.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = []
    for kind, tids in sorted(need.items()):
        if kind == "policy.change":
            lines.append(f"{kind} ({', '.join(tids)}): sign later. The change is prepared when made; R-33 waits for you; "
                         f"sign with `{signing.command(root, cfg)}` (it cannot be signed before it exists).")
        else:
            lines.append(f"{kind} ({', '.join(tids)}): sign ahead now, ending with the window: "
                         f"`steward authorize prepare {kind} --object … --budget … --expires {end}`, then "
                         f"`{signing.command(root, cfg, '<nonce>') if signing.passkey(root, cfg) == signing.TRUSTED else signing.terminal('<nonce>')}`.")
    return lines


def warnings(sf: SprintFile) -> list[str]:
    """STW-051: plans that cannot work as written."""
    out = []
    for t in sf.task:
        if t.agent != "shell" and t.permissions == "read-only" and t.worktree:
            out.append(f"{t.id} is read-only: its agent cannot change the branch, so its done commands check the "
                       "branch as it starts")
        if t.agent == AUTO and t.model:  # D02
            out.append(f"{t.id} is auto: its model comes from [delegation.models] for the agent that takes it; "
                       f"model = {t.model!r} is not used")
    return out


def report(root: Path, sf: SprintFile) -> str:
    evs = events(root, sf.sprint.id)
    st = states(sf, evs)
    lines = [f"# Sprint {sf.sprint.id}", "",
             f"- Window: {sf.sprint.window.start.isoformat()} – {sf.sprint.window.end.isoformat()}",
             f"- Dispatch: {sf.sprint.dispatch}; at most {sf.sprint.max_parallel} at once", "",
             "| Task | Agent | State | Checks | Branch | Checked commit | Merged |", "|---|---|---|---|---|---|---|"]
    tasks = {t.id: t for t in sf.task}
    merged: dict[str, tuple[str, str | None]] = {}
    for tid in order(sf):
        s = st[tid]
        checks = s.get("checks") or []
        if s["state"] == "done" and not s.get("guarded_checkout"):
            merged[tid] = merge_state(root, sf, s)
        m = merged.get(tid, ("", None))
        mtext = {"merged": f"yes @ {(m[1] or '')[:12]}", "checked merged": f"checked commit only @ {(m[1] or '')[:12]}",
                 "waiting": "no"}.get(m[0], "—")
        agent = tasks[tid].agent + (f" ({s['agent']})" if s.get("agent") and (  # D02b: also a moved named task
            tasks[tid].agent == AUTO or (s.get("role") and s["agent"] != tasks[tid].agent)) else "")
        branch = "main checkout" if s.get("guarded_checkout") else s.get("branch") or "—"
        lines.append(f"| {tid} | {agent} | {s['state']} | "
                     f"{sum(c.get('exit') == 0 for c in checks)}/{len(checks)} | {branch} | "
                     f"{(s.get('commit') or '—')[:12]} | {mtext} |")
    waiting = [t for t in order(sf) if t in merged and merged[t][0] != "merged"]
    lines += ["", "Done is decided by each task's commands, never by the agent. "
              + (f"Branches waiting for your merge (merge the checked commit): "
                 f"{', '.join((st[t].get('branch') or '?') + ' @ ' + (st[t].get('commit') or '?')[:12] for t in waiting)}." if waiting
                 else "")]
    return "\n".join(lines) + "\n"


def draft(root: Path, cfg: Any, sid: str, source: str, milestone: str | None, start: dt.datetime, hours: float) -> str:
    """A sprint file drafted from the board's open tasks, the open exchange items, or a milestone's open tasks."""
    from . import exchange as xc

    refs: list[tuple[str, str]] = []
    if milestone:
        from . import milestones as ms

        mf = ms.load(root)
        m = next((x for x in (mf.milestone if mf else []) if x.id == milestone), None)
        if m is None:
            raise ValueError(f"no milestone {milestone!r} in {ms.FILE}")
        states_ = ms._task_states(root, cfg) or {}
        closed = set(getattr(getattr(cfg, "tasks", None), "closed", []) or [])
        refs = [(t, f"{m.title}: {t}") for t in m.tasks if states_.get(t) not in closed]
    elif source == "exchange":
        hist = xc.states(root) if xc.folder(root).is_dir() else {}
        for rel, text in xc.items(root).get("inbox", []):
            iid = Path(rel).stem
            if xc.current(hist.get(iid, [])) in ("acknowledged", "verified", "accepted", "deferred"):
                head = xc.parse(text)[0]
                if head.get("kind") != "response":
                    refs.append((iid, str(head.get("title", iid))))
    else:
        from . import milestones as ms

        states_ = ms._task_states(root, cfg) or {}
        closed = set(getattr(getattr(cfg, "tasks", None), "closed", []) or [])
        refs = [(tid, tid) for tid, s in sorted(states_.items()) if s not in closed]
    end = start + dt.timedelta(hours=hours)
    out = [f'schema = "steward.sprint/0.1"\n', "[sprint]", f'id = "{sid}"',
           f"window = {{ start = {start.isoformat()}, end = {end.isoformat()} }}",
           "max_parallel = 1", 'dispatch = "order"   # tasks start only on `steward sprint go`; "auto" once trusted']
    if milestone:
        out.append(f'milestone = "{milestone}"')
    for i, (ref, title) in enumerate(refs, start=1):
        tid = f"T{i}"
        out += ["", "[[task]]", f'id = "{tid}"', f"title = {_q(title)}", f"ref = {_q(ref)}", 'agent = "claude-code"',
                f"prompt = {_q('Resolve ' + ref + '. Write or extend its regression test first.')}",
                'permissions = "edit-and-run"   # read-only | edit | edit-and-run; push, merge, tag … stay denied',
                "limits = { wall_minutes = 90, idle_minutes = 15 }",
                'done = ["python -m pytest -q", "steward check --gate default"]', "needs = []"]
    return "\n".join(out) + "\n"


def _q(s: str) -> str:
    return json.dumps(s)


def validate_file(p: Path) -> tuple[SprintFile | None, str | None]:
    try:
        return SprintFile.model_validate(tomllib.loads(p.read_text(encoding="utf-8"))), None
    except ValidationError as e:
        err = e.errors()[0]
        return None, f"{'.'.join(map(str, err['loc']))}: {err['msg']}"
    except (OSError, ValueError) as e:
        return None, str(e).splitlines()[0][:200]


NEXT_STATE = {None: {"running", "failed", "waiting"}, "running": {"checking", "failed", "redelegated", "paused", "stopped by watchdog"},
              "paused": {"running", "checking", "failed", "redelegated", "stopped by watchdog"},
              "stopped by watchdog": {"running", "failed"},
              "checking": {"done", "failed", "review", "stopped by watchdog"}, "failed": {"running", "failed", "checking", "waiting"}, "done": set(),
              # D02: re-delegation, a wait for a reset time, and the master's review
              "redelegated": {"running", "waiting", "failed"}, "waiting": {"running", "waiting", "failed"},
              "review": {"done", "rework"}, "rework": {"running", "waiting", "failed"}}  # failed -> checking: S2 recheck


def ledger_findings(sf: SprintFile, evs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """V15 (0.14.0): the ledger belongs to this sprint's plan, and each task's states follow the dispatcher's order."""
    out: list[dict[str, Any]] = []
    opened = [e for e in evs if e.get("kind") == "opened"]
    first_open = next((i for i, e in enumerate(evs) if e.get("kind") == "opened"), None)
    early = [e for i, e in enumerate(evs) if e.get("kind") in ("state", "added") and (first_open is None or i < first_open)]
    if early:  # V15 (0.15.0, 0.17.0): every state follows the sprint's opened record
        out.append({"code": "R-71.not_opened", "message": f"{len(early)} task state(s) before the sprint's opened record"})
    if opened and opened[0].get("sprint") != sf.sprint.id:
        out.append({"code": "R-71.foreign_ledger", "message": f"opened for sprint {opened[0].get('sprint')!r}"})
    planned = plan(evs)  # S6: the tasks it opened with and those added since, by the human
    if opened and sorted(planned or []) != sorted(t.id for t in sf.task):
        out.append({"code": "R-71.plan_changed", "message": "the plan's tasks differ from those the sprint opened with"})
    bad_add = [e.get("task") for e in evs if e.get("kind") == "added" and e.get("by") != "human"]
    if bad_add:
        out.append({"code": "R-71.added_not_by_human", "value": ", ".join(map(str, bad_add))})
    ids = {t.id for t in sf.task}
    last: dict[str, str | None] = {}
    for e in _without_refused_starts(evs):
        if (e.get("kind") == "order" and e.get("order") == "go" and e.get("by") == "human"
                and e.get("recovery") and e.get("retry") and last.get(e.get("task")) in (*BUSY, "stopped by watchdog")):
            last[e["task"]] = "failed"  # a recovered attempt can start again or wait for a worker
        if e.get("kind") != "state":
            continue
        t, new = e.get("task"), e.get("state")
        if t not in ids:
            out.append({"code": "R-71.unknown_task", "value": t})
            continue
        prev = last.get(t)
        retried = prev in ("failed", "refused") and new == "running"
        allowed = NEXT_STATE.get(prev, set())
        if prev == "refused":
            allowed = NEXT_STATE["failed"] - {"checking"}
        if new == "refused" and prev in (None, "waiting", "redelegated", "rework", "failed", "refused"):
            allowed = allowed | {"refused"}
        if new not in allowed and not retried:
            out.append({"code": "R-71.bad_transition", "value": t, "message": f"{prev or '(new)'} → {new}"})
        if prev == "failed" and new == "checking" and not (e.get("recheck") and e.get("by") == "human"):
            out.append({"code": "R-71.bad_transition", "value": t, "message": f"{prev} → checking without a recheck"})
        if prev == "review" and e.get("by") != "master":  # D02: only the master's accept or rework leaves review
            out.append({"code": "R-71.bad_transition", "value": t, "message": f"review → {new} not by the master"})
        last[t] = new
    return out
