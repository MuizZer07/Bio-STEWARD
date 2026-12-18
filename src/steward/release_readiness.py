"""Release readiness (0.27.0, A04): `steward release readiness [VERSION]`, one checklist for the next release.

Each item is read from the records the project already keeps: the version strings, the CHANGELOG, the default gate,
the schema check, the sprint ledgers, the findings, the working tree, the tags, the release status and the exchange
folder. An item is `pass`, `fail`, `unknown` (it could not be read) or `not applicable` (the project does not keep
that record), with a `detail` and a `fix` (the command or file to act on; null when nothing is to be done).

Readiness is advisory. It signs nothing, tags nothing and writes nothing; git is called through the cleaned
environment the CLI uses for git, with no network transport. The one program it may run is the project's own
`tools/regenerate_schemas.py --check`, when the project has it (a check that writes nothing)."""

from __future__ import annotations

import datetime as dt
import json
import posixpath
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any, Callable

from . import models as m
from .cockpit_actions import action, project_path

SCHEMA = "steward.release_readiness/0.1"
PASS, FAIL, UNKNOWN, NA = "pass", "fail", "unknown", "not applicable"
SCHEMA_TOOL = "tools/regenerate_schemas.py"
PLUGIN_MANIFESTS = ("plugin/.claude-plugin/plugin.json", ".claude-plugin/plugin.json")
_INIT_VERSION = re.compile(r"""^__version__\s*(?::\s*str\s*)?=\s*["']([^"']+)["']""", re.M)
_CFF_VERSION = re.compile(r"""^version:\s*["']?([^"'\s#]+)["']?\s*(?:#.*)?$""", re.M)
_OUTDATED_SCHEMA = re.compile(r"(.+) is out of date; run python tools/regenerate_schemas\.py")


def _item(iid: str, title: str, state: str, detail: str, fix: str | None = None) -> dict[str, Any]:
    return {"id": iid, "title": title, "state": state, "detail": detail, "fix": fix if state != PASS else None}


def _git(root: Path, *args: str):
    from .fsutil import git_run

    return git_run(root, *args, text=True, timeout=60)


def in_git(root: Path) -> bool:
    """Whether `root` is the top of its own git working tree (a parent repository does not count)."""
    try:
        r = _git(root, "rev-parse", "--show-toplevel")
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and Path(r.stdout.strip()).resolve() == root.resolve()


def normalise(version: str) -> tuple[str, str]:
    """(version, tag): `v1.2.0` and `1.2.0` both name version 1.2.0 and tag v1.2.0."""
    v = version.strip()
    v = v[1:] if v[:1] in ("v", "V") and v[1:2].isdigit() else v
    return v, f"v{v}"


def _pyproject(root: Path) -> dict[str, Any]:
    p = root / "pyproject.toml"
    if not p.is_file() or p.is_symlink():
        return {}
    try:
        return tomllib.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {}


def default_version(root: Path) -> str | None:
    """The version the project writes: pyproject.toml's [project] version, else the first place that names one."""
    places = version_places(root)
    return places[0][1] if places else None


def _package_inits(root: Path, data: dict[str, Any]) -> list[str]:
    rels: list[str] = []
    name = str((data.get("project") or {}).get("name") or "")
    if name:
        stem = re.sub(r"[-.]+", "_", name).lower()
        rels += [f"src/{stem}/__init__.py", f"{stem}/__init__.py"]
    wheel = (((data.get("tool") or {}).get("hatch") or {}).get("build") or {}).get("targets", {}).get("wheel", {})
    rels += [f"{p.rstrip('/')}/__init__.py" for p in (wheel.get("packages") or []) if isinstance(p, str)]
    src = root / "src"
    if src.is_dir() and not src.is_symlink():
        rels += sorted(p.relative_to(root).as_posix() for p in src.glob("*/__init__.py"))
    return list(dict.fromkeys(rels))


def version_places(root: Path) -> list[tuple[str, str]]:
    """(path, version) for each place the project writes its version, in the order item 1 lists them."""
    out: list[tuple[str, str]] = []
    data = _pyproject(root)
    v = (data.get("project") or {}).get("version")
    if isinstance(v, str):
        out.append(("pyproject.toml", v))
    for rel in _package_inits(root, data):
        p = root / rel
        if p.is_file() and not p.is_symlink():
            m = _INIT_VERSION.search(p.read_text(encoding="utf-8", errors="replace"))
            if m:
                out.append((rel, m.group(1)))
    cff = root / "CITATION.cff"
    if cff.is_file() and not cff.is_symlink():
        m = _CFF_VERSION.search(cff.read_text(encoding="utf-8", errors="replace"))
        if m:
            out.append(("CITATION.cff", m.group(1)))
    for rel in PLUGIN_MANIFESTS:
        p = root / rel
        if p.is_file() and not p.is_symlink():
            try:
                pv = json.loads(p.read_text(encoding="utf-8")).get("version")
            except (ValueError, AttributeError, UnicodeDecodeError):
                pv = None
            if isinstance(pv, str):
                out.append((rel, pv))
    return out


# ---------------------------------------------------------------- the ten items
def versions(root: Path, version: str) -> dict[str, Any]:
    title = "The version is the same in every place the project writes it"
    places = version_places(root)
    if not places:
        return _item("versions", title, NA, "no pyproject.toml, package __init__, CITATION.cff or plugin manifest "
                     "names a version")
    wrong = [(rel, v) for rel, v in places if normalise(v)[0] != version]
    facts = {"version_values": [{"path": rel, "current": v, "expected": version}
                                for rel, v in sorted(places, reverse=True)]}
    if not wrong:
        return (_item("versions", title, PASS, f"{version} in " + ", ".join(rel for rel, _ in places))
                | action(root, "open_file", places[0][0]) | facts)
    return _item("versions", title, FAIL, "; ".join(f"{rel} says {v}" for rel, v in wrong) + f" (expected {version})",
                 wrong[0][0]) | action(root, "open_file", wrong[0][0]) | facts


def changelog(root: Path, version: str) -> dict[str, Any]:
    title = "The CHANGELOG has an entry for this version on top"
    names = ("CHANGELOG.md", "CHANGELOG", "CHANGES.md")
    rel = next((n for n in names if (root / n).is_file() or (root / n).is_symlink()), None)
    if rel is None:  # S7 (C04): a project that keeps no CHANGELOG at all; it fails only when the file lacks the entry
        return _item("changelog", title, NA, "no CHANGELOG.md")
    if (root / rel).is_symlink():
        return _item("changelog", title, FAIL, f"{rel} is a link; not read", rel)
    top = next((ln for ln in (root / rel).read_text(encoding="utf-8", errors="replace").splitlines()
                if ln.startswith("## ")), None)
    if top is None:
        return _item("changelog", title, FAIL, f"{rel} has no version entry (a `## ` heading)", rel) | action(root, "open_file", rel)
    head = top[3:].strip()
    m = re.match(r"^\[?v?([^\]\s(:]+)", head)
    if m and m.group(1) == version:
        return _item("changelog", title, PASS, f"{rel}: {head}") | action(root, "open_file", rel)
    return _item("changelog", title, FAIL, f"the top entry of {rel} is `{head}`, not {version}", rel) | action(root, "open_file", rel)


def gate(root: Path) -> dict[str, Any]:
    from .engine import run_check

    title = "The default gate is ELIGIBLE"
    try:
        report = run_check(root)
    except Exception as e:  # noqa: BLE001 - an advisory item says it could not be read
        return _item("gate", title, UNKNOWN, f"the check could not run ({type(e).__name__})", "steward check")
    g = next((g for g in report["verdict"]["gates"] if g.get("name") == "default"), None)
    if g is None:
        return _item("gate", title, UNKNOWN, "the report has no default gate", "steward check")
    summary = report["verdict"]["summary"].get("counts", {})
    counts = ", ".join(f"{k} {summary[k]}" for k in ("PASS", "FAIL", "INCOMPLETE", "UNKNOWN") if k in summary)
    if g.get("eligible"):
        return _item("gate", title, PASS, f"ELIGIBLE ({counts})")
    rules = list(dict.fromkeys(b["rule"] for b in g.get("blocking") or []))
    why = f"blocking {', '.join(rules[:5])}" + (f" and {len(rules) - 5} more" if len(rules) > 5 else "") if rules \
        else str(g.get("reason") or "not eligible")
    return _item("gate", title, FAIL, f"NOT ELIGIBLE ({counts}); {why}", "steward check --summary")


def schemas(root: Path, run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> dict[str, Any]:
    title = "The schemas are current"

    def item(state, detail, current, *, fix=None, exit_code=None, outdated=()):
        return _item("schemas", title, state, detail, fix) | {"schema_check": {
            "current": current, "expected": "Generated schemas are current",
            "exit_code": exit_code, "outdated_files": list(outdated),
        }}

    tool = root / SCHEMA_TOOL
    if not project_path(root, SCHEMA_TOOL) or not tool.is_file() or tool.is_symlink():
        return item(NA, f"the project has no {SCHEMA_TOOL}", "Schema check tool unavailable")
    destination = action(root, "open_file", SCHEMA_TOOL)
    try:
        r = run([sys.executable, "-I", SCHEMA_TOOL, "--check"], cwd=root, capture_output=True, text=True, timeout=600,
                stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return item(UNKNOWN, f"{SCHEMA_TOOL} --check could not run ({type(e).__name__})",
                    "Schema check could not run", fix=f"python {SCHEMA_TOOL} --check") | destination
    if r.returncode == 0:
        return item(PASS, f"{SCHEMA_TOOL} --check exits 0", "Generated schemas are current", exit_code=0) | destination
    if r.returncode == 1:
        lines = [ln.strip() for ln in (r.stdout + "\n" + r.stderr).splitlines() if ln.strip()]
        paths = set()
        for line in lines:
            match = _OUTDATED_SCHEMA.fullmatch(line)
            if match:
                rel = posixpath.normpath(match[1].removesuffix(" (rule catalogue)"))
                if project_path(root, rel):
                    paths.add(rel)
        detail = f"{SCHEMA_TOOL} --check exits 1" + (f": {lines[0][:200]}" if lines else "")
        return item(FAIL, detail, "Schema check found differences", fix=f"python {SCHEMA_TOOL}",
                    exit_code=1, outdated=sorted(paths, reverse=True)) | destination
    return item(UNKNOWN, f"{SCHEMA_TOOL} --check exits {r.returncode}", "Schema check could not finish",
                fix=f"python {SCHEMA_TOOL} --check", exit_code=r.returncode) | destination


def sprints(root: Path, now: dt.datetime) -> dict[str, Any]:
    from . import sprint as sp

    title = "No sprint task running or failed in a sprint whose window is open"
    d = root / sp.DIR
    files = sorted(d.glob("*.toml")) if d.is_dir() and not d.is_symlink() else []
    if not files:
        return _item("sprints", title, NA, f"no sprint files in {sp.DIR}")
    read = [sf for sf, _ in map(sp.validate_file, files) if sf is not None]  # an invalid file is not a sprint here
    read.sort(key=lambda sf: (sf.sprint.window.start, sf.sprint.id), reverse=True)  # newest window first
    open_ids, busy, unread = [], [], []
    closed_ids = []
    for sf in read:
        if sp.window_state(sf, now) != "open":
            continue
        try:
            evs = sp.events(root, sf.sprint.id)
            st = sp.states(sf, evs)
        except (ValueError, OSError):
            open_ids.append(sf.sprint.id)
            unread.append(sf.sprint.id)
            continue
        if sp.closed(evs, st) is not None:  # S7 (C04): a closed sprint is not open, whatever its window says
            closed_ids.append(sf.sprint.id)
            continue
        open_ids.append(sf.sprint.id)
        busy += [(sf.sprint.id, tid, s["state"]) for tid, s in st.items() if s["state"] in ("running", "checking", "failed")]
    if busy:
        sid, tid, _ = busy[0]
        return _item("sprints", title, FAIL, "; ".join(f"{s} {t} {state}" for s, t, state in busy),
                     f"steward sprint status {sid}") | {"sprint_id": sid, "task_id": tid} | action(root, "open_sprint", f"{sid}/{tid}")
    if unread:
        return _item("sprints", title, UNKNOWN, f"the ledger of {', '.join(unread)} is not intact",
                     f"steward sprint status {unread[0]}") | {"sprint_id": unread[0]} | action(root, "open_sprint", unread[0])
    also = f"; {len(closed_ids)} closed" if closed_ids else ""
    if not open_ids:
        return _item("sprints", title, PASS, "no sprint window is open" + also)
    shown = ", ".join(open_ids[:3]) + (f" and {len(open_ids) - 3} older" if len(open_ids) > 3 else "")
    return (_item("sprints", title, PASS, f"{len(open_ids)} open ({shown}){also}; no task running or failed")
            | {"sprint_id": open_ids[0]} | action(root, "open_sprint", open_ids[0]))


def findings(root: Path, cfg: Any) -> dict[str, Any]:
    from pydantic import ValidationError

    from .models import ReleaseSection
    from .review import BLOCKING, FindingsFile

    title = "No finding open at high severity"
    rel = (cfg.release or ReleaseSection()).findings
    p = root / rel
    if not p.is_file():
        return _item("findings", title, NA, f"no findings record ({rel})")
    if p.is_symlink():
        return _item("findings", title, UNKNOWN, f"{rel} is a link; not read", rel)
    try:
        ff = FindingsFile.model_validate(tomllib.loads(p.read_text(encoding="utf-8")))
    except (OSError, ValueError, ValidationError, UnicodeDecodeError):
        return _item("findings", title, UNKNOWN, f"{rel} could not be read", rel)
    open_ = [f for f in ff.findings if f.severity in BLOCKING and f.status in ("open", "confirmed")]
    if open_:
        return _item("findings", title, FAIL, "; ".join(f"{f.id} ({f.severity}, {f.status})" for f in open_), rel) | action(root, "open_file", rel)
    return _item("findings", title, PASS, f"{len(ff.findings)} finding(s); none open at critical or high severity") | action(root, "open_file", rel)


def ledger_paths(root: Path, cfg: Any) -> set[str]:
    """The process ledgers: append-only records the tools write while work goes on, left out of item 7."""
    from . import sprint as sp
    from .rules import configured_ledgers

    rels = {rel for _, rel in configured_ledgers(cfg)}
    rels.add("exchange/log.jsonl")
    # The run and agent ledgers are written at their default paths even without a [run] or [agents] table.
    for attr, model in (("run", m.RunSection), ("agents", m.AgentsSection)):
        sec = getattr(cfg, attr, None)
        rels.add(getattr(sec, "ledger", None) or model.model_fields["ledger"].default)
    d = root / sp.DIR
    if d.is_dir() and not d.is_symlink():
        rels |= {p.relative_to(root).as_posix() for p in d.glob("*.jsonl")}
    rels = {r.strip("/") for r in rels}
    return rels | {f"{r}.lock" for r in rels}  # each ledger's append lock


def worktree(root: Path, cfg: Any, git: bool) -> dict[str, Any]:
    title = "The working tree is clean, apart from the process ledgers"
    if not git:
        return _item("worktree", title, UNKNOWN, "not a git repository", "git init")
    try:
        r = _git(root, "status", "--porcelain", "-z", "--untracked-files=normal")
    except (OSError, subprocess.SubprocessError):
        r = None
    if r is None or r.returncode != 0:
        return _item("worktree", title, UNKNOWN, "git status could not be read", "git status")
    entries = [e for e in r.stdout.split("\0") if e]
    paths, skip = [], False
    for e in entries:
        if skip:  # the source of a rename or copy
            skip = False
            continue
        paths.append(e[3:])
        skip = e[:1] in ("R", "C")
    ledgers = ledger_paths(root, cfg)
    dirty = [p for p in paths if p.rstrip("/") not in ledgers]
    if dirty:
        shown = ", ".join(dirty[:5]) + (f" and {len(dirty) - 5} more" if len(dirty) > 5 else "")
        return _item("worktree", title, FAIL, f"{len(dirty)} uncommitted path(s): {shown}", "git status")
    kept = len(paths) - len(dirty)
    return _item("worktree", title, PASS, "clean" + (f" ({kept} process ledger(s) changed)" if kept else ""))


def tags(root: Path, git: bool) -> list[str] | None:
    if not git:
        return None
    try:
        r = _git(root, "tag", "--list", "v*")
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.split() if r.returncode == 0 else None


def previous_tag(existing: list[str], tag: str) -> str | None:
    """The highest semantic-version tag below `tag`."""
    from .publish import semver_key

    try:
        own = semver_key(tag)
    except ValueError:
        return None
    lower = []
    for t in existing:
        try:
            k = semver_key(t)
        except ValueError:
            continue
        if k < own:
            lower.append((k, t))
    return max(lower)[1] if lower else None


def tag_item(tag: str, existing: list[str] | None) -> dict[str, Any]:
    title = "No tag for this version exists yet"
    if existing is None:
        return _item("tag", title, UNKNOWN, "the tags could not be read (not a git repository)", "git tag --list")
    if tag in existing:
        return _item("tag", title, FAIL, f"{tag} exists already; choose the next version",
                     f"git show --no-patch {tag}")
    return _item("tag", title, PASS, f"{tag} is not tagged yet")


def _version_key(tag: str) -> tuple[int, ...] | None:
    """v1.2.3 as (1, 2, 3); None when the tag is not a plain version."""
    parts = tag.removeprefix("v").split(".")
    return tuple(int(x) for x in parts) if all(x.isdigit() for x in parts) else None


def public_release(root: Path, cfg: Any, tag: str) -> dict[str, Any]:
    from . import publish as pb

    title = "The last release is public (release status)"
    if getattr(cfg, "publish", None) is None:
        return _item("public-release", title, NA, "no [publish] table in steward.toml")
    try:
        st = pb.status(root, cfg)
    except (pb.PublishError, OSError, subprocess.SubprocessError, ValueError) as e:
        return _item("public-release", title, UNKNOWN, f"release status could not be read ({e})", "steward release status")
    # Only a tag newer than the last public release waits to be published; older ones that never went public (tagged
    # before the project published) are left as they are.
    last = _version_key(st["last_public"]) if st["last_public"] else None
    pending = [t for t in st["unpublished"] if t != tag and (last is None or (_version_key(t) or ()) > last)]
    if st["staging"] is None and pending:  # no staging clone here: what was published cannot be read
        return _item("public-release", title, UNKNOWN,
                     f"no publish staging clone in this checkout ({pb.settings(cfg).staging}); release status reads it",
                     "steward release status")
    if pending:
        newest = list(reversed(pending))
        shown = ", ".join(newest[:5]) + (f" and {len(newest) - 5} older" if len(newest) > 5 else "")
        return _item("public-release", title, FAIL,
                     f"not yet published: {shown} (last public: {st['last_public'] or 'none'})",
                     f"steward release publish {pending[-1]} --dry-run")
    if st["last_public"] and st["last_public_pushed"] is False:
        return _item("public-release", title, FAIL, f"{st['last_public']} is staged but not pushed",
                     f"steward release publish {st['last_public']} --push")
    if st["last_public"] is None:
        return _item("public-release", title, PASS, "no earlier release to publish")
    return _item("public-release", title, PASS, f"last public release {st['last_public']}"
                 + (" (pushed)" if st["last_public_pushed"] else ""))


def notices(root: Path, cfg: Any, previous: str | None, existing: list[str] | None) -> dict[str, Any]:
    from . import exchange as xc

    title = "The release notices for the previous tag are filed (exchange status)"
    ex = getattr(cfg, "exchange", None)
    if ex is None or not ex.consumers:
        return _item("notices", title, NA, "no consumers declared in steward.toml [exchange]")
    if existing is None:
        return _item("notices", title, UNKNOWN, "the tags could not be read (not a git repository)", "git tag --list")
    if previous is None:
        return _item("notices", title, NA, "no earlier release tag")
    sent: set[str] = set()
    for place in ("outbox", "oneway"):
        for _rel, text in xc.items(root).get(place, []):
            try:
                head, _ = xc.parse(text)
            except (ValueError, RecursionError):
                continue
            if head.get("kind") == "release" and head.get("tag") == previous:
                sent.add(str(head.get("to")))
    missing = [c for c in ex.consumers if c not in sent]
    if missing:
        return _item("notices", title, FAIL, f"no notice of {previous} for {', '.join(missing)}",
                     f"steward exchange announce {previous}")
    return _item("notices", title, PASS, f"{previous} announced to {', '.join(ex.consumers)}")


# ---------------------------------------------------------------- the document
def overall(items: list[dict[str, Any]]) -> str:
    states = {i["state"] for i in items}
    return "not ready" if FAIL in states else "unknown" if UNKNOWN in states else "ready"


def document(root: Path, cfg: Any, version: str, *, now: dt.datetime | None = None,
             run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> dict[str, Any]:
    version, tag = normalise(version)
    now = now or dt.datetime.now(dt.timezone.utc)
    git = in_git(root)
    existing = tags(root, git)
    previous = previous_tag(existing or [], tag) if existing is not None else None
    items = [
        versions(root, version),
        changelog(root, version),
        gate(root) | action(root, "run_check", "default"),
        schemas(root, run),
        sprints(root, now),
        findings(root, cfg),
        worktree(root, cfg, git),
        tag_item(tag, existing),
        public_release(root, cfg, tag) | action(root, "open_file", "steward.toml"),
        notices(root, cfg, previous, existing) | action(root, "open_file", "exchange/README.md"),
    ]
    return {"schema": SCHEMA, "project": cfg.steward.project, "version": version, "tag": tag, "previous": previous,
            "state": overall(items), "items": items}


MARK = {PASS: "PASS", FAIL: "FAIL", UNKNOWN: "UNKNOWN", NA: "N/A"}


def go_line(doc: dict[str, Any]) -> str:
    """Preflight (1.3, N5): the answer in one line, with the first item that stops it. Display only (JSON: `state`)."""
    if doc["state"] == "ready":
        return "GO: every item passes"
    first = next((i for i in doc["items"] if i["state"] == FAIL), None) or \
        next((i for i in doc["items"] if i["state"] == UNKNOWN), None)
    return f"NO-GO: {first['title']}: {MARK[first['state']]}, {first['detail']}" if first else "NO-GO"


def render(doc: dict[str, Any]) -> str:
    lines = [f"Release readiness for {doc['project']} {doc['version']} ({doc['tag']}): {doc['state'].upper()}"]
    lines.append(go_line(doc))
    width = max(len(i["id"]) for i in doc["items"])
    for n, i in enumerate(doc["items"], 1):
        lines.append(f"  {n:>2}. {MARK[i['state']]:<7} {i['id']:<{width}}  {i['detail']}")
        if i["fix"]:
            lines.append(f"      {'':<7} {'':<{width}}  fix: {i['fix']}")
    lines.append("Advisory: this signs nothing, tags nothing and writes nothing.")
    return "\n".join(lines)
