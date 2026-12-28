"""Moving a study into its own repository, and closing one (1.7.0).

`study import-record` quotes a source commit: the SHA-256 of every file of the study, and its freezes and runs as
history. `study import-check` compares this repository with that record. `study deletion-list` writes what may be
deleted when a study closes; it deletes nothing. None of them writes a ledger: an old freeze never becomes one of this
repository. The module also finds files that git ignore rules hide, the user's own rules included.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import posixpath
import re
import stat
import subprocess
import sys
import tomllib
import unicodedata
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any, Iterable, Literal, NamedTuple
from urllib.parse import unquote

from pydantic import AfterValidator, Field

from . import integrity as ig
from . import records as rc
from .carry import _nul, _prefixes
from .fsutil import SAFE_GIT_CONFIG, canonical_json, escapes_root, git_env, git_run, glob_match, iter_repo_files, safe_write
from .ledger import verify_bytes
from .models import Hex64, Strict

IMPORTS, CLOSINGS = "development/imports", "development/closings"
IMPORT_SCHEMA, DELETION_SCHEMA = "steward.study_import/1", "steward.study_deletion_list/1"


class MoveRefused(Exception):
    """Nothing was written. `items` are the paths (or lines) the message is about, each shown on its own line."""

    def __init__(self, message: str, items: Iterable[str] = ()):
        super().__init__(message)
        self.items = list(items)


# ---------------------------------------------------------------- paths and text from records
def _clean_path(v: str) -> str:
    """A plain relative path that stays inside the repository and out of `.git`."""
    try:
        v.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError(f"{show(v)} is not UTF-8") from None
    if (not v or "\0" in v or escapes_root(v) or posixpath.normpath(v) != v or v == "."
            or any(p.casefold() == ".git" for p in v.split("/"))):
        raise ValueError(f"{show(v)} is not a plain path inside the repository")
    return v


def _plain(v: str) -> str:
    if not v or len(v) > 300 or not v.isprintable():
        raise ValueError("must be one line of printable text")
    return v


def show(path: str) -> str:
    """A path for one line of output: control characters and the like are escaped."""
    return path if path.isprintable() else json.dumps(path)


def _key(path: str) -> str:
    """For comparing names on disks that ignore case or the form of accents."""
    return unicodedata.normalize("NFC", path).casefold()


def _under(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder + "/")


CleanPath = Annotated[str, AfterValidator(_clean_path)]
Plain = Annotated[str, AfterValidator(_plain)]
When = Annotated[str, Field(pattern=r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")]
SourceName = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]


class Source(Strict):
    name: SourceName
    commit: Annotated[str, Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")]


class OldEvent(Strict):
    kind: Plain            # freeze, amend, supersede, replace, retire; `recorded` for a [[frozen]] record
    time: When
    entry: Plain           # the source's ledger entry hash; the commit, for a [[frozen]] record


class OldFreeze(Strict):
    """A freeze of the source repository, quoted. It is never a freeze of the repository that holds this record."""
    name: Plain
    kind: Literal["ledger", "file_set"]          # `steward freeze`, or a [[frozen]] set (dated by the commit of its record)
    state: Literal["active", "replaced", "retired"]
    frozen: When                                 # the original date
    contract: Plain | None = None
    confirmatory: bool = False
    files: dict[CleanPath, Hex64]
    also: list[CleanPath] = Field(default_factory=list)   # its ID lists and parameter file, by name only
    outside: Annotated[int, Field(ge=0)] = 0              # files it named outside the source repository; not quoted
    elsewhere: Annotated[int, Field(ge=0)] = 0            # files it named that are not part of the import; only counted
    events: list[OldEvent]


class OldRun(Strict):
    run: Plain
    started: When
    ended: When | None = None
    status: Plain
    label: Plain | None = None
    contract: Plain | None = None
    entry: Plain


class ImportRecord(Strict):
    schema_: Literal["steward.study_import/1"] = Field(alias="schema")
    id: rc.RecordId
    source: Source
    recorded: When
    paths: list[CleanPath]
    left_out: list[CleanPath] = Field(default_factory=list)
    files: Annotated[dict[CleanPath, Hex64], Field(min_length=1)]
    freezes: list[OldFreeze] = Field(default_factory=list)
    runs: list[OldRun] = Field(default_factory=list)


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def own_records(cfg: Any) -> set[str]:
    """The paths (as `_key`) of this repository's configuration and ledgers. A study may not bring its own: at the same
    path, an old ledger would become this repository's, and its freezes would count here."""
    from . import models as m

    out = {"steward.toml", "development/run-queue.jsonl", "exchange/log.jsonl",
           str(getattr(cfg, "stages_ledger", "development/stages.jsonl"))}
    for section in (m.RunSection, m.PolicySection, m.SpendSection, m.IntegritySection, m.PinsSection, m.ReproSection,
                    m.AgentsSection):
        out.add(section.model_fields["ledger"].default)
    for name in type(cfg).model_fields:
        section = getattr(cfg, name, None)
        out |= {v for v in (getattr(section, "ledger", None), getattr(section, "queue", None)) if isinstance(v, str)}
    return {_key(p) for p in out}


# ---------------------------------------------------------------- files hidden by ignore rules
class Hidden(NamedTuple):
    path: str
    where: str      # the ignore file
    line: str
    pattern: str
    personal: bool  # the user's own rule: nobody else can see it


def _as_the_user(root: Path, *args: str, input: bytes) -> subprocess.CompletedProcess:
    """git with the ignore rules that `git add` obeys, the user's own and the machine's included. Only for this question:
    it runs no program and writes nothing."""
    env = git_env(user_config=True)
    env.pop("GIT_CONFIG_NOSYSTEM", None)
    env.update({k: os.environ[k] for k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM") if k in os.environ})
    safe = [a for c in SAFE_GIT_CONFIG for a in ("-c", c)]
    return subprocess.run(["git", "--no-optional-locks", *safe, *args], cwd=root, input=input,
                          capture_output=True, env=env, timeout=60)


def _where(source: str) -> tuple[str, bool]:
    if not os.path.isabs(source):
        return source, posixpath.basename(source) != ".gitignore"
    home = os.path.expanduser("~")
    return (f"~/{os.path.relpath(source, home)}" if source.startswith(home + os.sep) else os.path.basename(source)), True


def hidden(root: Path, paths: Iterable[str]) -> list[Hidden]:
    """The paths that `git add` would silently leave out, with the rule. A tracked file is not hidden. Empty outside git."""
    names = sorted({p for p in paths if "\0" not in p and not escapes_root(p)})
    # git refuses the whole question when one path lies beyond a link
    names = [p for p in names if not any((root / q).is_symlink() for q in _prefixes(p)[:-1])]
    out: list[Hidden] = []

    def ask(some: list[str]) -> None:  # `./` keeps a name such as `:!x` a name
        if not some:
            return
        done = _as_the_user(root, "check-ignore", "--verbose", "--stdin", "-z", input=_nul("./" + p for p in some))
        if done.returncode not in (0, 1):  # one path git will not judge (inside a submodule): ask about the others
            if len(some) > 1:
                ask(some[:len(some) // 2])
                ask(some[len(some) // 2:])
            return
        f = done.stdout.split(b"\0")
        for source, line, pattern, path in zip(*[iter(f[:len(f) // 4 * 4])] * 4):
            if not pattern.startswith(b"!"):
                where, personal = _where(os.fsdecode(source))
                out.append(Hidden(os.fsdecode(path)[2:], where, line.decode(), os.fsdecode(pattern), personal))

    try:
        if not names or git_run(root, "rev-parse", "--is-inside-work-tree").stdout.strip() != b"true":
            return []
        ask(names)
    except (OSError, subprocess.SubprocessError):
        return out
    return sorted(out)


def warn_hidden(found: list[Hidden]) -> None:
    """Every name, never a count: a silent loss is what this warning is for."""
    rules: dict[tuple[str, str, str, bool], list[str]] = {}
    for h in found:
        rules.setdefault((h.where, h.line, h.pattern, h.personal), []).append(h.path)
    for (where, line, pattern, personal), paths in rules.items():
        whose = "your own git ignore rule" if personal else "the ignore rule"
        print(f"steward: warning: git leaves out {len(paths)} file(s) because of {whose} {show(pattern)} "
              f"({show(where)}, line {line}); a push will not carry them:", file=sys.stderr)
        for p in paths:
            print(f"    {show(p)}", file=sys.stderr)
    if found:
        print("  to add them anyway: git add -f -- PATH", file=sys.stderr)


def named_files(root: Path, cfg: Any) -> set[str]:
    """The files that a frozen set or an import record names. An unreadable record is the check's business, not ours."""
    from .process import frozen_record_path

    out: set[str] = set()
    if cfg.frozen:
        out |= {f for f in iter_repo_files(root) if any(glob_match(f, g) for fs in cfg.frozen for g in fs.files)}
    for fs in cfg.frozen:
        rel = frozen_record_path(fs)
        try:
            out |= {rel, *json.loads(rc.read_rel(root, rel))["files"]}
        except (OSError, ValueError, KeyError, TypeError):
            continue
    if cfg.integrity is not None:
        for e in ig.state(root, cfg).frozen.values():  # files git did not carry when frozen were reported then
            out |= _snapshot_paths(root, e["snapshot"]) - {_in_repo(root, p) for p in e.get("outside") or ()}
    for rel in record_paths(root):
        out.add(rel)
        try:
            out |= set(load_record(root, rel).files)
        except MoveRefused:
            continue
    return out


def warn_before_push(root: Path) -> None:
    """For the push hook: it warns and never decides."""
    from .models import load_config

    try:
        if (root / "steward.toml").is_file():
            warn_hidden(hidden(root, named_files(root, load_config(root))))
    except Exception:  # noqa: BLE001 - a warning never stops a push
        pass


def warn_created(root: Path, paths: Iterable[str]) -> None:
    """For `steward init`: `paths` are what it created; a skill folder counts with all its files."""
    files: set[str | None] = set()
    try:
        for p in paths:
            at = root / p
            some = [f for f in at.rglob("*") if f.is_file()] if at.is_dir() and not at.is_symlink() else [at]
            files |= {_in_repo(root, str(f)) for f in some}  # a skill folder may be outside the repository
        warn_hidden(hidden(root, [p for p in files if p]))
    except (OSError, ValueError):  # the files are there; a warning never fails the setup
        pass


# ---------------------------------------------------------------- the import record: writing
class _SourceRepo:
    """One commit of the source checkout, read by object id: no path ever reaches git as an argument."""

    def __init__(self, at: Path, revision: str):
        if not at.is_dir():
            raise MoveRefused("--from is not a folder")
        top = self._try(at, "rev-parse", "--show-toplevel")
        if top is None:
            raise MoveRefused("--from is not a git checkout")
        self.root = Path(os.fsdecode(top.rstrip(b"\n")))
        found = None if revision.startswith("-") else self._try(
            self.root, "rev-parse", "--verify", "--quiet", "--end-of-options", revision + "^{commit}")
        if found is None:
            raise MoveRefused(f"the source has no commit {show(revision)}")
        self.commit = found.decode().strip()
        self.tree: dict[str, tuple[str, str, int]] = {}  # path -> (mode, object id, size)
        for rec in self.git("ls-tree", "-r", "-l", "-z", "--full-tree", self.commit).split(b"\0"):
            if rec:
                meta, name = rec.split(b"\t", 1)
                mode, _, oid, size = meta.decode().split()
                self.tree[os.fsdecode(name)] = (mode, oid, int(size) if size.isdigit() else 0)

    @staticmethod
    def _try(at: Path, *args: str) -> bytes | None:
        done = git_run(at, *args)
        return done.stdout if done.returncode == 0 else None

    def git(self, *args: str, input: bytes | None = None) -> bytes:
        done = git_run(self.root, *args, input=input, timeout=600)
        if done.returncode != 0:
            raise MoveRefused(f"git {args[0]} failed in the source")
        return done.stdout

    def read(self, rel: str) -> bytes | None:
        mode, oid, _ = self.tree.get(rel, ("", "", 0))
        return self.git("cat-file", "blob", oid) if mode.startswith("100") else None

    def hashes(self, paths: list[str]) -> dict[str, str]:
        """SHA-256 of each file, some 64 MB of content at a time."""
        out: dict[str, str] = {}
        batch: list[str] = []
        size = 0
        for i, p in enumerate(paths):
            batch.append(p)
            size += self.tree[p][2]
            if size < 1 << 26 and len(batch) < 2000 and i + 1 < len(paths):
                continue
            data = self.git("cat-file", "--batch", input=b"".join(self.tree[b][1].encode() + b"\n" for b in batch))
            at = 0
            for b in batch:
                end = data.index(b"\n", at)
                head = data[at:end].split()
                if len(head) != 3 or head[1] != b"blob":
                    raise MoveRefused("the source does not hold the content of", [show(b)])
                n = int(head[2])
                out[b] = hashlib.sha256(data[end + 1:end + 1 + n]).hexdigest()
                at = end + n + 2
            batch, size = [], 0
        return out

    def uncommitted(self, ours) -> list[str]:
        """What `git status` would show for the paths `ours` accepts, plus what only a personal rule or an index flag
        hides from it. Files that the source's own .gitignore names are not changes."""
        from .exchange import os_metadata

        none = ("-c", f"core.excludesFile={os.devnull}")
        out, ignored = set(), []
        for rec in self.git(*none, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignored=matching",
                            "--no-renames").split(b"\0"):
            name = os.fsdecode(rec[3:]).rstrip("/")
            if name and ours(name) and not (rec[:2] in (b"??", b"!!") and os_metadata(posixpath.basename(name))):
                (ignored.append if rec[:2] == b"!!" else out.add)(name)
        out |= {h.path for h in hidden(self.root, ignored) if h.personal}
        for rec in self.git("ls-files", "-v", "-z").split(b"\0"):
            tag, name = rec[:1], os.fsdecode(rec[2:])
            if name and ours(name) and (tag.islower() or (tag == b"S" and os.path.lexists(self.root / name))):
                out.add(name)
        return sorted(out)


def _in_repo(root: Path, path: str) -> str | None:
    """A path as a ledger keeps it (typed by a person: `./a`, or absolute) in the one form used here; None when it is
    outside the repository."""
    if os.path.isabs(path):
        for p, top in ((path, str(root)), (path, os.path.realpath(root)), (os.path.realpath(path), os.path.realpath(root))):
            if p.startswith(top + os.sep):
                path = os.path.relpath(p, top)
                break
    try:
        return _clean_path(posixpath.normpath(path))
    except ValueError:
        return None


def _snapshot_paths(root: Path, snap: dict[str, Any]) -> set[str]:
    p = snap["params"]["file"]
    return {q for q in (_in_repo(root, x) for x in (*snap["files"], *snap["cohorts"], *([p] if p else []))) if q}


def _ledger_bytes(src: _SourceRepo, rel: Any) -> bytes:
    data = (src.read(rel) if isinstance(rel, str) else None) or b""
    v = verify_bytes(data)
    if v.errors or v.torn_tail:
        raise MoveRefused(f"the source's ledger {show(str(rel))} is not intact at this commit, so it cannot be quoted")
    return data


def _old_freezes(src: _SourceRepo, settings: dict[str, Any], ours) -> list[OldFreeze]:
    rel = (settings.get("integrity") or {}).get("ledger", "development/integrity.jsonl")
    data = _ledger_bytes(src, rel)
    st = ig.state(src.root, SimpleNamespace(integrity=SimpleNamespace(ledger=rel)), read=lambda _: data)
    ignored = {e["hash"] for e in st.ignored}
    open_: dict[str, list[OldEvent]] = {}
    done: dict[str, list[OldEvent]] = {}  # the closing entry's hash -> the events of the set it closed
    for e in st.entries:
        if e["hash"] in ignored or e.get("kind") not in ("freeze", "amend", "supersede", *ig.CLOSING):
            continue
        events = open_.setdefault(e["name"], [])
        events.append(OldEvent(kind=e["kind"], time=e["time"], entry=e["hash"]))
        if e["kind"] in ig.CLOSING:
            done[e["hash"]] = open_.pop(e["name"])
    rows = [("active", e, open_[name]) for name, e in st.frozen.items()]
    rows += [(c["state"], c["set"], done[c["entry"]["hash"]]) for c in st.closed]
    out = []
    for state, e, events in rows:
        snap = e["snapshot"]
        named = _snapshot_paths(src.root, snap)
        if any(ours(p) for p in named):
            places = {_in_repo(src.root, p): h for p, h in snap["files"].items()}
            files = {p: h for p, h in places.items() if p and ours(p)}
            also = {p for p in named - set(places) if ours(p)}
            away = sum(_in_repo(src.root, p) is None for p in (*snap["files"], *snap["cohorts"], snap["params"]["file"] or "x"))
            out.append(OldFreeze(name=e["name"], kind="ledger", state=state, frozen=events[0].time, contract=snap.get("contract"),
                                 confirmatory=bool(e.get("confirmatory")), files=files, also=sorted(also),
                                 outside=away, elsewhere=len(named) - len(files) - len(also), events=events))
    for fs in settings.get("frozen") or []:
        rel = fs.get("record") or f"development/frozen/{fs['name']}.json"
        raw = src.read(rel)
        if raw is None:
            continue
        every = json.loads(raw)["files"]
        files = {p: h for p, h in every.items() if ours(p)}
        if not files:
            continue
        log = src.git("--literal-pathspecs", "log", "--reverse", "--format=%H %ct", src.commit, "--", rel).decode().split("\n")
        events = [OldEvent(kind="recorded", entry=h, time=_dt.datetime.fromtimestamp(int(t), _dt.timezone.utc)
                           .strftime("%Y-%m-%dT%H:%M:%SZ")) for h, t in (line.split() for line in log if line)]
        out.append(OldFreeze(name=fs["name"], kind="file_set", state="active", frozen=events[0].time, files=files,
                             elsewhere=len(every) - len(files), events=events))
    return sorted(out, key=lambda f: (f.frozen, f.name))


def _old_runs(src: _SourceRepo, settings: dict[str, Any], ours, contracts: set[str], private) -> list[OldRun]:
    """The runs that used a contract or a path of the study. Commands, folders and machines are not quoted."""
    data = _ledger_bytes(src, (settings.get("run") or {}).get("ledger", "development/runs.jsonl"))
    entries = verify_bytes(data).entries
    ends = {e.get("run"): e for e in entries if e.get("kind") in ("outcome", "interrupted")}
    out = []
    for e in entries:
        if e.get("kind") != "started":
            continue
        end = ends.get(e.get("run"), {})
        cwd = e.get("cwd") if isinstance(e.get("cwd"), str) else "."
        used = {posixpath.normpath(posixpath.join(cwd, a)) for a in e.get("command") or [] if isinstance(a, str)}
        for held in (e.get("code"), e.get("inputs"), e.get("outputs_before"), end.get("outputs")):
            used |= set(held or ())
        if e.get("contract") not in contracts and not any(ours(p) for p in used):
            continue
        label = e.get("label")
        if not isinstance(label, str) or not label or len(label) > 300 or not label.isprintable() or private(label):
            label = None
        out.append(OldRun(run=e["run"], started=e["time"], ended=end.get("time"), label=label, contract=e.get("contract"),
                          status=str(end.get("status") or end.get("kind") or "no outcome recorded"), entry=e["hash"]))
    return out


def _screened(root: Path, cfg: Any, rel: str, document: dict[str, Any]) -> bytes:
    from .privacy import screen_incoming

    data = canonical_json(document).encode("utf-8")
    found = screen_incoming(root, cfg, rel, data)
    if found:
        lines = data.decode("utf-8").splitlines()
        what = sorted({f"{h['what']}: {lines[h['line'] - 1].strip()}" if "(" in h["what"] else h["what"] for h in found})
        raise MoveRefused("the privacy lists of this repository do not allow the record", what)
    return data


def _source_lists(root: Path) -> list[Any]:
    """The private term lists of the source, as its folder has them now (a private list is often not in git). The new
    repository usually has none yet, so its own check would find nothing."""
    from .models import load_config
    from .privacy import load

    if not os.path.lexists(root / "steward.toml"):
        return []
    try:
        lists = load(root, load_config(root))
    except Exception as e:  # noqa: BLE001 - whatever stops it, the lists are then unknown
        raise MoveRefused(f"steward.toml of the source cannot be read ({type(e).__name__}), so its private terms are unknown") from None
    if broken := [s.name for s in lists if s.unavailable]:
        raise MoveRefused(f"the source's term list(s) {', '.join(broken)} cannot be read, so the record cannot be screened")
    return lists


def write_record(root: Path, cfg: Any, sid: str, source: Path, revision: str, name: str, paths: list[str],
                 left_out: list[str]) -> tuple[str, ImportRecord, list[str]]:
    """Write development/imports/<sid>.json from a commit of the source. Returns (path, record, notes)."""
    from .privacy import hit_label, load, scan_text

    rel = f"{IMPORTS}/{sid}.json"
    if os.path.lexists(root / rel):
        raise MoveRefused(f"{rel} exists; a record is never overwritten")
    try:
        paths = sorted({_clean_path(p[:-1] if p.endswith("/") else p) for p in paths})
        left_out = sorted({_clean_path(p[:-1] if p.endswith("/") else p) for p in left_out})
        Source(name=name, commit="0" * 40)
    except ValueError as e:
        raise MoveRefused(_reason(e)) from None
    src = _SourceRepo(source, revision)

    def ours(p: str) -> bool:
        return any(_under(p, q) for q in paths) and not any(_under(p, q) for q in left_out)

    files = sorted(p for p in src.tree if ours(p))
    empty = [p for p in [*paths, *left_out] if not any(_under(f, p) for f in src.tree)]
    if empty:
        raise MoveRefused(f"the source commit {src.commit[:12]} has nothing at", [show(p) for p in empty])
    if not files:
        raise MoveRefused("no file is left to import")
    odd = [show(p) + (" (a link)" if src.tree[p][0] == "120000" else " (a submodule)") for p in files
           if not src.tree[p][0].startswith("100")]
    if odd:
        raise MoveRefused("a link or a submodule has no content to compare; name it with --leave-out", odd)
    own = own_records(cfg)
    if clash := [show(p) for p in files if _key(p) in own]:
        raise MoveRefused("a study does not bring the configuration or the ledgers of its old repository; name them with "
                          "--leave-out", clash)
    bad = []
    for p in files:
        try:
            _clean_path(p)
        except ValueError as e:
            bad.append(str(e))
    if bad:
        raise MoveRefused("a file name cannot be recorded", bad)

    settings: dict[str, Any] = {}
    try:
        settings = tomllib.loads((src.read("steward.toml") or b"").decode("utf-8"))
        ledger = (settings.get("integrity") or {}).get("ledger", "development/integrity.jsonl")
        run_ledger = (settings.get("run") or {}).get("ledger", "development/runs.jsonl")
        sets = {fs.get("record") or f"development/frozen/{fs['name']}.json" for fs in settings.get("frozen") or []}
    except (ValueError, AttributeError, TypeError, KeyError):
        raise MoveRefused("steward.toml of the source cannot be read at this commit") from None
    if dirty := src.uncommitted(lambda p: ours(p) or p in (ledger, run_ledger) or p in sets or any(_under(q, p) for q in paths)):
        raise MoveRefused("the study has uncommitted changes in the source; commit them there first", [show(p) for p in dirty])

    lists = load(root, cfg)
    if broken := [s.name for s in lists if s.unavailable]:
        raise MoveRefused(f"term list(s) {', '.join(broken)} cannot be read, so the run labels cannot be screened")
    theirs = [t for s in _source_lists(src.root) for t in s.terms]
    terms = [t for s in lists for t in s.terms] + theirs
    try:
        freezes = _old_freezes(src, settings, ours)
        runs = _old_runs(src, settings, ours, {f.contract for f in freezes if f.contract},
                         lambda text: bool(scan_text(text, terms, True, honour_marker=False)[0]))
        record = ImportRecord(schema=IMPORT_SCHEMA, id=sid, source=Source(name=name, commit=src.commit), recorded=_now(),
                              paths=paths, left_out=left_out, files=src.hashes(files), freezes=freezes, runs=runs)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
        raise MoveRefused(f"the source's freezes or runs cannot be quoted: {_reason(e)}") from None

    notes = [f"the source's {show(p)} is in its folder but not in this commit, so its history is not in the record" for p in (ledger, run_ledger)
             if p not in src.tree and os.path.lexists(src.root / p)]
    if "steward.toml" not in src.tree:
        notes.append("the source has no steward.toml at the top of its git repository, so freezes and runs were looked for only "
                     "in development/integrity.jsonl and development/runs.jsonl")
    head = src._try(src.root, "rev-parse", "--verify", "--quiet", "HEAD")
    if head and head.decode().strip() != src.commit:
        later = [os.fsdecode(p) for p in src.git("diff", "--name-only", "-z", "--no-renames", "--no-ext-diff", "--no-textconv",
                                                 src.commit, "HEAD").split(b"\0") if p]
        if n := sum(ours(p) for p in later):
            notes.append(f"{n} file(s) of the study differ between this commit and the source's current one")
    document = record.model_dump(mode="json", by_alias=True)
    hits, _ = scan_text(canonical_json(document), theirs, False, honour_marker=False)
    if named := sorted({f"{hit_label(h)} (list and line)" for h in hits if h["kind"] == "term"}):
        raise MoveRefused("a name or path in the record has a private term of the source; rename it there, or leave out the "
                          "folder that holds it", named)
    try:
        safe_write(root, rel, _screened(root, cfg, rel, document), exclusive=True)
    except OSError as e:
        raise MoveRefused(f"{rel} cannot be written: {e.strerror or e}") from None
    return rel, record, notes


def _reason(e: Exception) -> str:
    """The first problem of a validation error, on one line and without the input."""
    from pydantic import ValidationError

    if isinstance(e, ValidationError):
        first = e.errors()[0]
        where = ".".join(show(str(p)) for p in first["loc"])
        return f"{where}: {first['msg'].removeprefix('Value error, ')}"
    return str(e).splitlines()[0][:200] if str(e) else type(e).__name__


# ---------------------------------------------------------------- the import record: checking
def record_paths(root: Path) -> list[str]:
    return rc._toml_files(root, IMPORTS, ".json")


def _once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("a name appears twice")
    return out


def load_record(root: Path, rel: str) -> ImportRecord:
    try:
        rec = ImportRecord.model_validate(json.loads(rc.read_rel(root, rel).decode("utf-8"), object_pairs_hook=_once))
        if posixpath.basename(rel) != f"{rec.id}.json":
            raise ValueError(f"the file name must be its id ({rec.id}.json)")
    except (OSError, ValueError, RecursionError) as e:
        raise MoveRefused(f"{show(rel)} is not a readable import record: {_reason(e)}") from None
    return rec


def _tracked(root: Path) -> dict[str, str] | None:
    """{path: object id} from git's index, or None where there is no repository."""
    done = git_run(root, "ls-files", "-s", "-z")
    if done.returncode != 0:
        return None
    rows = (rec.split(b"\t", 1) for rec in done.stdout.split(b"\0") if rec)
    return {os.fsdecode(name): meta.split()[1].decode() for meta, name in rows}


GIT_DIFFERS = "right here, but git holds other bytes: add it again, or see your line-ending settings"


def _file_state(root: Path, rel: str, want: str, held: str | None) -> str:
    """`held` is the object id git has for the path. git may hold other bytes than the folder: it can change line endings
    on `git add`, or the file was replaced after it was added. A clone gets what git holds."""
    try:
        with rc.open_rel(root, rel) as f:
            h = hashlib.sha256()
            blob = hashlib.sha256() if held and len(held) == 64 else hashlib.sha1(usedforsecurity=False)
            blob.update(b"blob %d\0" % os.fstat(f.fileno()).st_size)
            while chunk := f.read(1 << 20):
                h.update(chunk)
                blob.update(chunk)
    except rc.RecordRefused as e:
        return {"missing": "missing", "link": "link"}.get(e.reason, "unreadable")
    if h.hexdigest() != want:
        return "changed"
    return "ok" if held is None or blob.hexdigest() == held else GIT_DIFFERS


def check_record(root: Path, cfg: Any, rel: str) -> tuple[ImportRecord, dict[str, str]]:
    """(record, {path: what is wrong}). A file that git would not carry is wrong too: the folder has it, a clone would not."""
    rec = load_record(root, rel)
    own = own_records(cfg)
    if clash := [show(p) for p in rec.files if _key(p) in own]:
        raise MoveRefused(f"{show(rel)} names the configuration or a ledger of this repository as an imported file", clash)
    tracked = _tracked(root)
    wrong = {p: s for p, want in rec.files.items() if (s := _file_state(root, p, want, (tracked or {}).get(p))) != "ok"}
    if tracked is not None:
        there = [p for p in [*rec.files, rel] if p not in tracked and wrong.get(p) in (None, "changed")]
        rules = {h.path: h for h in hidden(root, there)}
        for p in there:
            h = rules.get(p)
            wrong[p] = ("changed; " if p in wrong else "") + (
                f"hidden by {'your own' if h.personal else 'the'} ignore rule {show(h.pattern)} ({show(h.where)}, "
                f"line {h.line}); add it with git add -f" if h else "not added to git, so a push leaves it behind")
    return rec, wrong


def render_check(rec: ImportRecord, wrong: dict[str, str]) -> str:
    who = f"{rec.source.name} at {rec.source.commit[:12]}"
    out = [f"{rec.id}: imported from {who}, recorded {rec.recorded[:10]}"]
    good = sum(p not in wrong for p in rec.files)
    out.append(f"  files: {good} of {len(rec.files)} match and are in git" if good < len(rec.files)
               else f"  files: all {good} match")
    out += [f"    {show(p)}: {what}" for p, what in sorted(wrong.items())]
    if rec.left_out:
        out.append("  left out on purpose: " + ", ".join(map(show, rec.left_out)))
    if rec.freezes:
        out.append(f"  history: {len(rec.freezes)} freeze(s) of {rec.source.name}; none is a freeze of this repository")
        for f in rec.freezes:
            named = [p for p in f.files if p in rec.files]
            differ = [p for p in named if rec.files[p] == f.files[p] and p in wrong]
            before = [p for p in named if rec.files[p] != f.files[p]]
            away = len(f.files) - len(named) + f.elsewhere
            says = [f"{len(named) - len(differ) - len(before)} file(s) as frozen"]
            says += [f"{len(differ)} missing, changed or not in git"] if differ else []
            says += [f"{len(before)} already different in the source"] if before else []
            says += [f"{away} not imported"] if away else []
            says += [f"{len(f.also)} ID list(s) or parameter file(s), not compared with the freeze"] if f.also else []
            says += [f"{f.outside} outside the old repository"] if f.outside else []
            out.append(f"    frozen {f.frozen[:10]} at {who}  {f.name} ({f.state}): {', '.join(says)}")
    if rec.runs:
        days = sorted(r.started[:10] for r in rec.runs)
        out.append(f"  history: {len(rec.runs)} run(s) of {rec.source.name}, {days[0]} to {days[-1]}")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- closing: the deletion list
PROGRAMS = frozenset({"node_modules", "site-packages", "__pycache__", "venv", "env"})  # not a person's results
_RESULT = re.compile("result", re.I)


def _listed(root: Path, arg: str) -> list[str]:
    """Every regular file at or under `arg`, reached without a link."""
    at = root
    for part in arg.split("/"):
        try:
            names = os.listdir(at)
        except OSError:
            names = []
        if part not in names:  # also another spelling, on a disk that ignores case
            raise MoveRefused("there is no file or folder with exactly this name", [show(arg)])
        at = at / part
        if at.is_symlink():
            raise MoveRefused("this path is, or goes through, a link; name what is inside the repository", [show(arg)])
    if stat.S_ISREG(at.lstat().st_mode):
        return [arg]
    out: list[str] = []
    odd: list[str] = []

    def failed(e: OSError) -> None:
        raise MoveRefused("a folder cannot be read", [show(os.path.relpath(e.filename, root))])

    for folder, folders, names in os.walk(at, onerror=failed):
        for n in [*folders, *names]:
            p = Path(folder, n)
            rel = p.relative_to(root).as_posix()
            if n == ".git" or p.is_symlink() or not (p.is_dir() or p.is_file()):
                odd.append(show(rel))
            elif n in names:
                out.append(rel)
    if odd:
        raise MoveRefused("a link, a git folder or a special file cannot be on the list; name the files one by one", odd)
    return out


def _mentions(text: str, arg: str, folder: str) -> bool:
    """Does a document in `folder` name `arg`? From the top of the repository, from a parent folder of both, or relative
    to the document."""
    forms = {arg, posixpath.relpath(arg, folder or ".")}
    parts = folder.split("/") if folder else []
    forms |= {posixpath.relpath(arg, "/".join(parts[:i])) for i in range(1, len(parts)) if _under(arg, "/".join(parts[:i]))}
    for form in forms - {"."}:
        if form not in text:
            continue
        word = re.escape(form)
        if "/" in form or "." in form:
            rx = rf"(?<![\w-]){word}(?![\w-]|\.\w)"
        else:  # a bare word such as `out` counts only where it is written as a path
            rx = rf"(?<![\w-]){word}/|(?<=[`\"'(/]){word}(?=[`\"')])"
        if re.search(rx, text):
            return True
    return False


def _is_ledger(root: Path, rel: str) -> bool:
    with rc.open_rel(root, rel) as f:
        return _ledger_start(f.read(1 << 16))


def _ledger_start(data: bytes) -> bool:
    first = data[:1 << 16].split(b"\n", 1)[0]
    return all(k in first for k in (b'"seq"', b'"prev"', b'"hash"', b'"kind"'))


def _held(root: Path, cfg: Any, sid: str) -> tuple[dict[str, str], list[tuple[str, str]], set[str], set[str], set[str]]:
    """What still names files: ({_key(path): by whom}, [(glob, by whom)], result files, this study's own inputs, and the
    files of its own import record, both as _key(path))."""
    from .process import frozen_record_path

    held: dict[str, str] = {}
    globs: list[tuple[str, str]] = []
    results: set[str] = set()
    own_inputs: set[str] = set()
    own_import: set[str] = set()

    def hold(paths: Iterable[str], who: str) -> None:
        for p in paths:
            held.setdefault(_key(posixpath.normpath(p)), who)

    if cfg.studies is not None:
        studies, invalid = rc.load_studies(root, cfg)
        if invalid:
            raise MoveRefused("a study record cannot be read, so what it names is unknown", [show(r) for r, _ in invalid])
        for other, (rel, st) in studies.items():
            who = f"the study {other}" if other != sid else "the record of this study"
            hold([rel], who)
            named = [(what, f.path) for what, f in rc.study_files(st)]
            named += [("references", p) for p in [st.references.chromosome_sizes] if p]
            named += [("samples", m.path) for m in (st.samples.matrix if st.samples else [])]
            results |= {f.path for f in st.results}
            for what, p in named:
                if other == sid and what.startswith("input"):
                    own_inputs.add(_key(posixpath.normpath(p)))
                else:
                    hold([p], who + (" (a result)" if what == "result" else ""))
    if cfg.integrity is not None:
        st_ = ig.state(root, cfg)
        if not st_.intact:
            raise MoveRefused(f"{cfg.integrity.ledger} is not intact, so what is frozen is unknown")
        for name, e in st_.frozen.items():
            hold(_snapshot_paths(root, e["snapshot"]), f"the frozen set {name}")
    for fs in cfg.frozen:
        rel = frozen_record_path(fs)
        globs += [(g, f"the frozen set {fs.name}") for g in fs.files]
        if os.path.lexists(root / rel):
            try:
                hold([rel, *json.loads(rc.read_rel(root, rel))["files"]], f"the frozen set {fs.name}")
            except (OSError, ValueError, KeyError, TypeError):
                raise MoveRefused(f"the record of the frozen set {fs.name} cannot be read") from None
    for rel in record_paths(root):
        rec = load_record(root, rel)
        hold([rel, *(rec.files if rec.id != sid else ())], f"the import record {rec.id}")
        own_import |= {_key(p) for p in rec.files} if rec.id == sid else set()
        for f in rec.freezes:
            if f.state == "active":
                hold([*f.files, *f.also], f"the frozen set {f.name} of {rec.source.name}")
    return held, globs, results, own_inputs, own_import


def _links(root: Path) -> list[tuple[str, str]]:
    """(link, what it points to) for every committed link that stays inside the repository."""
    done = git_run(root, "ls-files", "-s", "-z")
    out = []
    for rec in done.stdout.split(b"\0") if done.returncode == 0 else ():
        meta, _, name = rec.partition(b"\t")
        if meta.startswith(b"120000"):
            link = os.fsdecode(name)
            try:
                to = _in_repo(root, posixpath.join(posixpath.dirname(link), os.readlink(root / link)))
            except OSError:
                continue
            if to:
                out.append((link, to))
    return out


def _words(raw: bytes) -> tuple[str, bool]:
    """(the text to search, whether it is plain text). UTF-16 is read as such; other binary files are searched for paths
    written byte by byte, which finds nothing in a compressed file."""
    for mark, code in ((b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if raw.startswith(mark):
            return raw.decode(code, "replace"), True
    return raw.replace(b"\0", b"").decode("utf-8", "replace"), b"\0" not in raw


def _emptied(root: Path, files: list[str], args: list[str]) -> tuple[set[str], set[str]]:
    """The parent folders of the listed files that are not themselves on the list: (those that would be empty, the others)."""
    from .exchange import os_metadata

    going, empty, kept = set(files), set(), set()
    for d in sorted({"/".join(f.split("/")[:i]) for f in files for i in range(1, f.count("/") + 1)}, reverse=True):
        if any(_under(d, a) for a in args):
            continue
        left = any(posixpath.join(os.path.relpath(at, root).replace(os.sep, "/"), n) not in going
                   for at, _, names in os.walk(root / d) for n in names if not os_metadata(n))
        (kept if left else empty).add(d)
    return empty, kept


def _head_blobs(root: Path) -> dict[str, str]:
    """{path: object id} of the last commit; empty without one."""
    done = git_run(root, "ls-tree", "-r", "-z", "HEAD")
    rows = (rec.split(b"\t", 1) for rec in done.stdout.split(b"\0") if rec) if done.returncode == 0 else ()
    return {os.fsdecode(name): meta.split()[2].decode() for meta, name in rows}


def deletion_list(root: Path, cfg: Any, sid: str, args: list[str]) -> tuple[str, dict[str, Any], list[str]]:
    """Write development/closings/<sid>.json (then -2, -3, …): path, size and SHA-256 of every file. Deletes nothing."""
    from .fsutil import committed_files

    try:
        args = sorted({_clean_path(a[:-1] if a.endswith("/") else a) for a in args})
    except ValueError as e:
        raise MoveRefused(_reason(e)) from None
    held, globs, results, own_inputs, own_import = _held(root, cfg, sid)
    files = sorted({f for a in args for f in _listed(root, a)})
    if not files:
        raise MoveRefused("there is no file at", [show(a) for a in args])
    tracked = committed_files(root)
    known, blobs = set(tracked), _head_blobs(root)
    is_result = {f for f in {*iter_repo_files(root), *files} if f in results or _RESULT.search(f)
                 or posixpath.basename(f) == "values.toml" or f == getattr(cfg.evidence, "claims", None)}
    try:
        if cfg.integrity is not None:
            ig.load_datasets(root, cfg)
    except Exception:  # noqa: BLE001 - what is sealed is then unknown
        raise MoveRefused("the datasets file cannot be read, so what is sealed is unknown") from None
    seen: dict[str, str | None] = {}

    def digest(p: str) -> str | None:
        return seen[p] if p in seen else seen.setdefault(p, rc._sha_file(root, p))

    own, why = own_records(cfg), {}
    for f in files:
        k = _key(f)
        who = held.get(k) or next((w for g, w in globs if glob_match(f, g)), None)
        if who:
            why[f] = f"still named by {who}"
        elif f in is_result:
            why[f] = "a committed result: it stays readable" if f in blobs else \
                "a result that git does not hold, so this may be the only copy: commit it, or give it another name if it is no result"
        elif f.startswith(f"{CLOSINGS}/"):
            why[f] = "an earlier deletion list: it may be the only record of what was deleted"
        elif k in own or _is_ledger(root, f):
            why[f] = "the configuration or a ledger of this repository"
        elif owner := ig.sealed_owner(root, cfg, f, hash_file=digest):
            why[f] = f"sealed data of the dataset {owner}"

    also: set[str] = set()
    partly: set[str] = set()
    unsearched: set[str] = set()
    going = set(files)
    empty, kept = _emptied(root, files, args)
    for doc, target in _links(root):
        if not (target in going or any(_under(f, target) for f in files)):
            continue
        if _RESULT.search(doc):
            for f in [f for f in files if _under(f, target)]:
                why.setdefault(f, f"the committed result {show(doc)} is a link to it")
        else:
            also.add(doc)
    loose = sorted(f for f in is_result - known if not any(p.startswith(".") or p in PROGRAMS for p in f.split("/")))
    for doc in [*tracked, *loose]:
        if doc in going or doc.startswith(f"{CLOSINGS}/"):
            continue
        result = doc in is_result
        try:
            size = (root / doc).stat().st_size
            if size > (1 << 26 if result and doc in known else 1 << 21):
                if result:
                    unsearched.add(doc)
                continue
            raw = rc.read_rel(root, doc)
        except OSError:
            if result and doc in known:
                raise MoveRefused("a committed result cannot be read, so what it names is unknown", [show(doc)]) from None
            continue
        if _ledger_start(raw):
            continue
        text, plain = _words(raw)
        if not plain and not result:
            continue
        if not plain:
            unsearched.add(doc)
        text = _key(text)
        text += "\n" + unquote(text) if "%" in text else ""
        partly |= {f"{doc} ({d}/)" for d in kept if result and _mentions(text, _key(d), _key(posixpath.dirname(doc)))}
        for a in [*args, *sorted(empty)]:
            if not _mentions(text, _key(a), _key(posixpath.dirname(doc))):
                continue
            if not result:
                also.add(doc)
                continue
            inside = [f for f in files if _under(f, a)]
            named = [f for f in inside if _mentions(text, _key(f), _key(posixpath.dirname(doc)))] or inside
            for f in named:
                why.setdefault(f, f"still named by the {'committed ' if doc in known else ''}result {show(doc)}")
    if why:
        raise MoveRefused("no list was written; these are still in use", [f"{show(p)}: {w}" for p, w in sorted(why.items())])

    rows = []
    for f in files:
        h, size = hashlib.sha256(), 0
        blob = hashlib.sha256() if len(blobs.get(f, "")) == 64 else hashlib.sha1(usedforsecurity=False)
        try:
            with rc.open_rel(root, f) as stream:
                blob.update(b"blob %d\0" % os.fstat(stream.fileno()).st_size)
                while chunk := stream.read(1 << 20):
                    h.update(chunk)
                    blob.update(chunk)
                    size += len(chunk)
        except OSError:
            raise MoveRefused("a file cannot be read", [show(f)]) from None
        rows.append({"path": f, "size": size, "sha256": h.hexdigest(), "in_git": blobs.get(f) == blob.hexdigest()})
    n = 1
    while os.path.lexists(root / (rel := f"{CLOSINGS}/{sid}{'' if n == 1 else f'-{n}'}.json")):
        n += 1
    document = {"schema": DELETION_SCHEMA, "study": sid, "written": _now(), "paths": args, "files": rows,
                "total_bytes": sum(r["size"] for r in rows)}
    try:
        safe_write(root, rel, _screened(root, cfg, rel, document), exclusive=True)
    except OSError as e:
        raise MoveRefused(f"{rel} cannot be written: {e.strerror or e}") from None
    notes = []
    if only := [r["path"] for r in rows if not r["in_git"]]:
        notes.append(f"the last commit does not hold {len(only)} of these files as they are now, so this may be the only copy "
                     f"(`in_git` is false in the list): {', '.join(map(show, only[:20]))}{', …' if len(only) > 20 else ''}")
    if unsearched:
        notes.append("these results are too large or not plain text, so what they name was not fully searched: " + ", ".join(map(show, sorted(unsearched))))
    if partly:
        notes.append("these results name a folder that holds some of the files on the list: " + ", ".join(map(show, sorted(partly))))
    if mine := [f for f in files if _key(f) in own_inputs]:
        notes.append(f"the record of {sid} names {len(mine)} of these as inputs; after you delete them, take them out of its "
                     "`files` (the list keeps their names and SHA-256) and set status = \"retired\"")
    if gone := [f for f in files if _key(f) in own_import]:
        notes.append(f"the import record {sid} names {len(gone)} of these; after you delete them, import-check reports them as missing")
    if cfg.studies is None:
        notes.append("this project keeps no study records ([studies]), so whether another study uses these files was not checked")
    if also:
        notes.append("these files also name what is on the list; look at them first: " + ", ".join(map(show, sorted(also))))
    return rel, document, notes


# ---------------------------------------------------------------- the commands
def add_parsers(stsub: Any, common: Any) -> None:
    a = stsub.add_parser("import-record", parents=[common],
                         help="record a study copied from another repository: its commit, files, old freezes and runs")
    a.add_argument("id")
    a.add_argument("--from", dest="source_dir", type=Path, required=True, metavar="DIR", help="the source checkout (only read)")
    a.add_argument("--commit", required=True, help="the source commit the study was copied from")
    a.add_argument("--source", required=True, metavar="NAME", help="a neutral name for the source, e.g. its exchange code")
    a.add_argument("--path", action="append", required=True, metavar="PATH", help="a folder or file of the study (repeatable)")
    a.add_argument("--leave-out", action="append", default=[], metavar="PATH", help="what was not copied on purpose (repeatable)")
    b = stsub.add_parser("import-check", parents=[common], help="compare imported studies with their import records")
    b.add_argument("id", nargs="?", help="one record (default: all)")
    c = stsub.add_parser("deletion-list", parents=[common],
                         help="write name, size and SHA-256 of what a closed study may delete; deletes nothing")
    c.add_argument("id")
    c.add_argument("paths", nargs="+", metavar="PATH", help="a file or folder inside this repository")


COMMANDS = ("import-record", "import-check", "deletion-list")


def command(args: Any, root: Path, cfg: Any) -> int:
    from .cli_research import _check_id
    from .status import EXIT_DATAERR, EXIT_OK, EXIT_USAGE

    if args.id is not None and not _check_id(args.id):
        return EXIT_USAGE
    try:
        if args.study_command == "import-record":
            rel, rec, notes = write_record(root, cfg, args.id, args.source_dir, args.commit, args.source, args.path, args.leave_out)
            print(f"{rel}: {len(rec.files)} file(s) of {rec.source.name} at {rec.source.commit[:12]}; as history: "
                  f"{len(rec.freezes)} freeze(s), {len(rec.runs)} run(s)")
            if missing := [r for r in rec.runs if r.label is None]:
                print(f"note: {len(missing)} run(s) have no label, or one that is not quoted")
            print(f"next: git add the study and the record, then steward study import-check {args.id}")
        elif args.study_command == "import-check":
            notes = []
            rels = [f"{IMPORTS}/{args.id}.json"] if args.id else record_paths(root)
            if not rels:
                raise MoveRefused(f"there is no import record in {IMPORTS}")
            bad = False
            for rel in rels:
                rec, wrong = check_record(root, cfg, rel)
                sys.stdout.write(render_check(rec, wrong))
                bad |= bool(wrong)
                if _tracked(root) is None:
                    print("  note: this folder is not in a git repository, so what a push would carry was not checked")
            return EXIT_DATAERR if bad else EXIT_OK
        else:
            rel, doc, notes = deletion_list(root, cfg, args.id, args.paths)
            print(f"{rel}: {len(doc['files'])} file(s), {doc['total_bytes']} bytes. Nothing was deleted")
        for n in notes:
            print(f"note: {n}")
        return EXIT_OK
    except MoveRefused as e:
        print(f"steward: {e}" + (":" if e.items else ""), file=sys.stderr)
        for item in e.items:
            print(f"    {item}", file=sys.stderr)
        return EXIT_DATAERR
    except (OSError, subprocess.SubprocessError) as e:
        print(f"steward: git or the disk did not answer ({type(e).__name__})", file=sys.stderr)
        return EXIT_DATAERR
