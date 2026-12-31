"""What is new since the last published release (1.8.0, B3): the text that Steward, not the agent, puts first in a
request to publish or preview a release.

It compares two public exports: the one the request names, and the last one that this checkout recorded as sent. It
lists new and changed dependencies, files that cannot be read as text, and changes under `[release] watch` with the
added lines. A long list is shortened with a count, so that the request still fits a signing link. It reports what
changed; it does not judge whether a change is safe."""

from __future__ import annotations

import json
import os
import posixpath
import re
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BUDGET = 4_500   # bytes of the text; a link holds about 8,900 bytes with the plan and the requester's words
LINE = 160       # characters of one line
END = "End of what Steward found. It lists changes; it does not say that they are safe."
LABEL = "\nWritten by whoever prepared this request:\n"
HOSTS = {"files.pythonhosted.org", "registry.npmjs.org"}
USUAL = {"https://pypi.org/simple", "https://registry.npmjs.org"}  # where a package comes from when nobody says otherwise
# files that declare dependencies: the ones read here, and the ones only named when they change
READ = re.compile(r"(^|/)(pyproject\.toml|package\.json|package-lock\.json|npm-shrinkwrap\.json|uv\.lock|poetry\.lock|pdm\.lock|pylock(\.[^/]+)?\.toml"
                  r"|[^/]*(requirements|constraints)[^/]*\.(txt|in)|requirements/.+\.(txt|in))$", re.I)
NAMED = re.compile(r"(^|/)((environment|conda|env)[^/]*\.ya?ml|envs/.+\.ya?ml|pixi\.(toml|lock)|bun\.lockb?|yarn\.lock|pnpm-(lock|workspace)\.yaml"
                   r"|Cargo\.(toml|lock)|go\.(mod|sum|work)|Gemfile(\.lock)?|renv\.lock|DESCRIPTION|([^/]+\.)?(Dockerfile|Containerfile)(\.[^/]+)?"
                   r"|\.gitmodules|setup\.(py|cfg)|Pipfile(\.lock)?|composer\.(json|lock)|(docker-)?compose[^/]*\.ya?ml|deno\.(jsonc?|lock)"
                   r"|\.npmrc|\.yarnrc(\.yml)?|pip\.conf|uv\.toml|\.pre-commit-config\.yaml|action\.ya?ml|\.github/workflows/.+\.ya?ml"
                   r"|(Project|Manifest)\.toml|pom\.xml|build\.gradle(\.kts)?|apt\.txt)$", re.I)
TOOLS = ("uv", "pdm", "hatch", "setuptools", "poetry", "pixi", "rye", "flit", "conda-lock")  # their tables in pyproject.toml


@dataclass
class Part:
    title: str
    none: str
    lines: list[str] = field(default_factory=list)


def clean(text: str, limit: int | None = LINE) -> str:
    """One line that every reader sees the same: hidden characters as escapes, a cut with its count."""
    from .authorize import visible

    text = visible(text.replace("\n", "\\n"))[0] if "\n" in text else visible(text)[0]
    text = "".join(c if c.isprintable() else f"\\u{ord(c):04x}" for c in text).replace("-----BEGIN", "\\x2d----BEGIN")
    return text if limit is None or len(text) <= limit else f"{text[:limit]}… ({len(text) - limit} more characters)"


def _opaque(data: bytes) -> bool:
    try:
        return b"\0" in data or data.decode("utf-8") is None
    except UnicodeDecodeError:
        return True


# ---------------------------------------------------------------- dependencies
@dataclass(frozen=True)
class Dep:
    name: str
    spec: str                    # as written, or name and version
    group: str = ""              # where it is declared, when that is not the plain list
    source: str = ""             # where a lock file takes it from
    hashes: frozenset[str] = frozenset()


def _requirement(spec: str, group: str = "") -> Dep:
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", spec)
    return Dep(re.sub(r"[-_.]+", "-", m.group(1)).lower() if m else spec.strip(), " ".join(spec.split()), group)


def _flat(node: Any, path: str) -> list[Dep]:
    """Every value of a settings table, so that no way to declare a dependency there is left out."""
    if isinstance(node, dict):
        out = []
        for k, v in node.items():
            out += _flat(v, f"{path}.{k}") if isinstance(v, (dict, list)) else [Dep(k.lower(), f"{k} = {v}", path)]
        return out
    out = []
    for v in node:
        out += _flat(v, path) if isinstance(v, (dict, list)) else [_requirement(str(v), path)]
    return out


def _hashes(node: Any) -> frozenset[str]:
    out: set[str] = set()
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("hash", "integrity") and isinstance(v, str):
                out |= set(v.split())
            elif k == "hashes" and isinstance(v, dict):
                out |= {f"{a}:{h}" for a, h in v.items()}
            else:
                out |= _hashes(v)
    elif isinstance(node, list):
        for v in node:
            out |= _hashes(v)
    return frozenset(out)


def _file_places(node: Any) -> list[str]:
    """Where the files of a locked package come from, when that is not the usual host; a file without a hash with its
    whole address, since nothing else tells it from another one (BB1)."""
    out: set[str] = set()
    for f in node if isinstance(node, list) else [node]:
        url = f.get("url")
        if isinstance(url, str) and "://" in url:
            host = url.split("://", 1)[1].split("/", 1)[0]
            if not _hashes(f):
                out.add(url)
            elif host not in HOSTS:
                out.add(host)
    return [f"files at {u}" for u in sorted(out)]


def _locked(p: dict[str, Any]) -> Dep | None:
    """One package of uv.lock, poetry.lock, pdm.lock or pylock.toml; None for the project itself."""
    if not isinstance(p["name"], str):
        raise ValueError("a package without a name")
    tables = [p.get("source", {}), *(p.get(k, {}) for k in ("vcs", "archive", "directory"))]
    if "." in (tables[0].get("editable"), tables[0].get("virtual")):
        return None
    where = [str(t[k]) for t in tables for k in ("registry", "git", "url", "path", "directory", "editable", "virtual", "resolved_reference", "commit-id") if k in t]
    where += [str(p[k]) for k in ("index", "git", "url", "path", "ref", "revision") if isinstance(p.get(k), str)]
    where += [u for k in ("sdist", "wheels", "files") if k in p for u in _file_places(p[k])]
    return Dep(p["name"].lower(), f"{p['name']} {p.get('version', '')}".strip(), source=" ".join(where), hashes=_hashes(p))


def _npm(name: str, v: dict[str, Any]) -> Dep:
    url = str(v.get("resolved") or "")
    known = str(v.get("name", name))
    if url == f"https://registry.npmjs.org/{known}/-/{known.rsplit('/', 1)[-1]}-{v.get('version', '')}.tgz":
        url = "https://registry.npmjs.org"
    real = f" ({v['name']})" if v.get("name", name) != name else ""
    return Dep(name, f"{name}{real} {v.get('version', '')}".strip(), source=url, hashes=_hashes({"integrity": v.get("integrity")}))


def _npm_v1(table: dict[str, Any]) -> list[Dep]:
    out = []
    for name, v in table.items():
        out += [_npm(name, v), *_npm_v1(v.get("dependencies", {}))]
    return out


def _inline(data: bytes) -> str | None:
    """The `# /// script` table of a Python file, which names the packages that uv or pipx installs to run it."""
    block: list[str] | None = None
    for raw in data.splitlines() if b"# /// script" in data else []:  # once through, however often a block opens (BC3)
        line = raw.rstrip()
        if block is None:
            block = [] if line == b"# /// script" else None
        elif line == b"# ///":
            return "\n".join(block)
        elif line.startswith(b"#"):
            block.append(line[1:].decode("utf-8").removeprefix(" "))
        else:
            block = None
    return None


def _followed(files: dict[str, bytes]) -> set[str]:
    """Lists of dependencies with a name of their own, which another file points to: `-r`, `-c`, and setuptools' `file`."""
    out: set[str] = set()
    todo = [r for r in files if READ.search(r) and r.lower().endswith((".txt", ".in", "pyproject.toml"))]
    while todo:
        rel = todo.pop()
        text = files[rel].decode("utf-8", "replace")
        if rel.lower().endswith("pyproject.toml"):
            try:
                dynamic = tomllib.loads(text)["tool"]["setuptools"]["dynamic"]
                tables = [dynamic.get("dependencies", {}), *dynamic.get("optional-dependencies", {}).values()]
                named = [f for t in tables if "file" in t for f in ([t["file"]] if isinstance(t["file"], str) else t["file"])]
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                named = []
        else:
            named = re.findall(r"(?m)^\s*(?:-r|-c|--requirement|--constraint)[ \t=]*([^\s#]+)", text)
        for f in named:
            target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), str(f)))
            if target in files and target not in out and not READ.search(target):
                out.add(target)
                todo.append(target)
    return out


def dependencies(rel: str, data: bytes, listed: bool = False) -> list[Dep] | None:
    """Each dependency that a file declares or pins; None for a file that is not read for them. ValueError,
    AttributeError, TypeError or KeyError when it should be readable and is not."""
    if rel.endswith(".py") and not listed:
        table = _inline(data)
        doc = tomllib.loads(table) if table else {}
        return [_requirement(s) for s in doc.get("dependencies", [])] + _flat(doc.get("tool", {}), "tool") if table else None
    if not listed and not READ.search(rel):
        return None
    base = "requirements.txt" if listed else rel.rsplit("/", 1)[-1].lower()
    text = data.decode("utf-8")
    if base == "pyproject.toml":
        doc = tomllib.loads(text)
        project, build, tool = doc.get("project", {}), dict(doc.get("build-system", {})), doc.get("tool", {})
        out = [_requirement(s) for s in project.get("dependencies", [])]
        out += _flat(project.get("optional-dependencies", {}), "optional") + _flat(doc.get("dependency-groups", {}), "group")
        out += _flat(project.get("dynamic", []), "dynamic") + _flat(build, "build-system")
        return out + [d for t in TOOLS if t in tool for d in _flat(tool[t], f"tool.{t}")]
    if base.endswith((".txt", ".in")):
        out = []
        for row in re.sub(r"\\\r?\n", " ", text.lstrip("\ufeff")).splitlines():
            row = re.sub(r"(^|\s)#.*", "", row).strip()
            spec = re.sub(r"\s*--hash[= ]\S+", "", row).strip()
            if spec:
                d = _requirement(spec) if not spec.startswith("-") else Dep(spec.split()[0], spec)
                out.append(Dep(d.name, d.spec, hashes=frozenset(re.findall(r"--hash[= ](\S+)", row))))
        return out
    if base.endswith((".lock", ".toml")):
        doc = tomllib.loads(text)
        return [d for p in [*doc.get("package", []), *doc.get("packages", [])] if (d := _locked(p)) is not None]
    doc = json.loads(text)
    if base == "package.json":
        out = [Dep(k, f"{k} {v}", "" if t == "dependencies" else t)
               for t in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies") for k, v in (doc.get(t) or {}).items()]
        out += [Dep(k, f"{k}: {v}", "runs when it is installed") for k, v in (doc.get("scripts") or {}).items()
                if k in ("preinstall", "install", "postinstall", "prepare")]
        bundled = [doc[t] for t in ("bundleDependencies", "bundledDependencies") if doc.get(t)]
        out += [d for b in bundled for d in _flat(b if isinstance(b, list) else [f"all of them: {b}"], "bundled")]
        return out + [d for t in ("overrides", "resolutions", "pnpm") if doc.get(t) for d in _flat(doc[t], t)]
    return _npm_v1(doc.get("dependencies", {})) + [_npm(k.rsplit("node_modules/", 1)[-1], v) for k, v in doc.get("packages", {}).items() if "node_modules/" in k]


def _said(deps: set[Dep], source: bool) -> str:
    return ", ".join(sorted(d.spec + (f" [{d.group}]" if d.group else "") + (f" from {d.source}" if source and d.source else "") for d in deps))


def _change(x: str, y: str, limit: int | None) -> str:
    """`x -> y`, cut so that the first difference is always in it."""
    same = len(os.path.commonprefix([x, y]))
    start = same - 40 if limit is not None and max(len(x), len(y)) > limit and same > 60 else 0
    return " -> ".join(("…" if start else "") + clean(t[start:], limit) for t in (x, y))


def _compare(name: str, old: list[Dep], new: list[Dep], limit: int | None) -> list[str]:
    was: dict[tuple[str, str], set[Dep]] = {}
    now: dict[tuple[str, str], set[Dep]] = {}
    for table, rows in ((was, old), (now, new)):
        for d in rows:
            table.setdefault((d.name, d.group), set()).add(d)
    out = []
    for key in sorted(set(was) | set(now)):
        a, b = was.get(key, set()), now.get(key, set())
        plain = [{(d.spec, d.source) for d in t} for t in (a, b)]
        if not a:
            out.append(f"+ {clean(_said(b, any(d.source not in USUAL for d in b)), limit)} ({name})")
        elif not b:
            out.append(f"- {clean(_said(a, False), limit)} ({name})")
        elif plain[0] != plain[1]:
            moved = {d.source for d in a} != {d.source for d in b}
            out.append(f"{_change(_said(a, moved), _said(b, moved), limit)} ({name})")
        else:
            for spec, source in sorted(plain[0]):
                x, y = (frozenset().union(*(d.hashes for d in t if (d.spec, d.source) == (spec, source))) for t in (a, b))
                if x and y and not x & y:
                    out.append(f"{clean(spec, limit)}: another file for the same version, its recorded hash changed ({name})")
                elif x != y:
                    said = [f"{len(s)} recorded hash(es) {w}" for s, w in ((y - x, "added"), (x - y, "removed")) if s]
                    out.append(f"{clean(spec, limit)}: same version, {', '.join(said)}, so other files are accepted ({name})")
    return out


def _dependency_lines(old: dict[str, bytes], new: dict[str, bytes], limit: int | None = LINE) -> list[str]:
    out, lists = [], _followed(old) | _followed(new)
    for rel in sorted(set(old) | set(new)):
        a, b = old.get(rel), new.get(rel)
        if a == b:
            continue
        name, how = clean(rel, limit), "new" if a is None else "removed" if b is None else "changed"
        if not (READ.search(rel) or rel in lists or rel.endswith(".py")):
            if NAMED.search(rel):
                out.append(f"{name}: {how}; Steward does not read this kind, so look at it")
            continue
        try:
            out += _compare(name, *((dependencies(rel, x, rel in lists) or []) if x is not None else [] for x in (a, b)), limit)
            if NAMED.search(rel):
                out.append(f"{name}: {how}; Steward does not read this kind, so look at it")
        except (ValueError, AttributeError, TypeError, KeyError, RecursionError):
            out.append(f"{name}: {how}, and its dependencies cannot be read")
    return sorted(out, key=lambda ln: ln.startswith("- "))  # what came in before what went out


def _no_dependency_change(new: dict[str, bytes]) -> str:
    names = [clean(r) for r in sorted({*(r for r in new if READ.search(r)), *_followed(new)})]
    if not names:
        return "no file of a kind that Steward reads for them"
    return f"no change in the files Steward reads for them ({', '.join(names[:5])}{f', and {len(names) - 5} more' if len(names) > 5 else ''})"


# ---------------------------------------------------------------- the other two parts
def _unreadable_lines(old: dict[str, bytes], new: dict[str, bytes], limit: int | None) -> list[str]:
    rows = [(rel in old, rel, len(data)) for rel, data in new.items() if old.get(rel) != data and _opaque(data)]
    return [f"{'changed' if was else 'new'}: {clean(rel, limit)} ({size} bytes)" for was, rel, size in sorted(rows)]


def _watch_lines(old: dict[str, bytes], new: dict[str, bytes], watch: list[str], limit: int | None) -> list[str]:
    from .fsutil import glob_match

    out = [f"{clean(g, limit)} matches no public file" for g in watch if not any(glob_match(rel, g) for rel in new)]
    for rel in sorted(set(old) | set(new)):
        a, b = old.get(rel), new.get(rel)
        if a == b or not any(glob_match(rel, g) for g in watch):
            continue
        name = clean(rel, limit)
        if b is None:
            out.append(f"{name}: removed")
            continue
        if _opaque(b) or (a is not None and _opaque(a)):
            out.append(f"{name}: {'new' if a is None else 'changed'}, and it cannot be shown as text")
            continue
        before, after = Counter((a or b"").decode().split("\n")), b.decode().split("\n")
        added = []
        for ln in after:
            if before[ln] > 0:
                before[ln] -= 1
            elif ln.strip():
                added.append(ln)
        gone = sum(n for ln, n in before.items() if ln.strip())
        if a is None:
            out.append(f"{name}: new file, {len(b.decode().splitlines())} lines; there was none before")
        else:
            out.append(f"{name}: {len(added)} lines added, {gone} removed" + ("" if added or gone else "; only the order or empty lines changed"))
        out += [f"  + {clean(ln, limit)}" for ln in added]
    return out


# ---------------------------------------------------------------- what is compared
def watched(root: Path, cfg: Any) -> tuple[list[str], bool]:
    """(`[release] watch` as configured and as it stands in the signed baseline, could the baseline be read). An unsigned
    edit cannot shorten it: the baseline of the owner's own pin counts, wherever the environment points (BA3)."""
    from . import authorize as az

    out, readable = list(cfg.release.watch) if cfg.release else [], True
    for owner in (True, False) if cfg.policy is not None else ():
        try:
            base = az.resolve_baseline(root, az.resolve_trust(root, cfg, owner_pin=owner).baseline_ref)
            table = tomllib.loads((az.baseline_file(root, base, "steward.toml") or b"").decode("utf-8")).get("release", {})
            out += [g for g in table.get("watch", []) if isinstance(g, str)]
        except (az.AuthError, ValueError, AttributeError, TypeError, OSError):
            readable = False
    return list(dict.fromkeys(out)), readable


def _approved(root: Path, cfg: Any, tag: str, digest: str) -> bool:
    """Did the owner sign a release of this tag with exactly these files? The local record of what was sent can be
    changed by any program here; a signature cannot (BA2)."""
    from . import authorize as az

    try:
        _, _, signers = az._verification_signers(root, cfg, require_pinned=True, owner_pin=True)
        listed = az._git(root, "for-each-ref", "--format=%(refname:lstrip=2)%00%(contents)%00%00", "refs/tags/steward/auth/")
    except (az.AuthError, OSError, ValueError, AttributeError):
        return False
    for record in listed.stdout.decode("utf-8", "replace").split("\0\0"):
        name, _, words = record.strip("\n").partition("\0")
        if digest not in words:
            continue
        try:
            _, raw = az.verify_ssh_tag(root, name, signers)
            payload = az.parse(raw.split("\n\n", 1)[1] if "\n\n" in raw else "")
            plan = json.loads(payload["scope"])
            if payload["repo_id"] == cfg.steward.repo_id and payload["action"] in ("release.publish", "release.go-public") \
                    and plan["tag"] == tag and plan["tree_digest"] == digest:
                return True
        except (az.AuthError, OSError, ValueError, KeyError, TypeError):
            continue
    return False


def _as_public_then(root: Path, tag: str, files: dict[str, bytes], private: list[str]) -> tuple[dict[str, bytes], bool]:
    """An earlier tag's files, without those its own `[publish]` table kept back: what became public since is new (BA4).
    False when that table is there and cannot be read."""
    from . import publish as pb
    from .models import PublishSection

    shown = pb._git(root, "show", f"refs/tags/{tag}:steward.toml", check=False, text=False)
    if shown.returncode != 0:
        return files, True
    try:
        table = tomllib.loads(shown.stdout.decode("utf-8")).get("publish")
        if table is None:
            return files, True
        # only what decides which files were public: another setting of that time may be unknown today (BB4)
        then = PublishSection.model_validate({k: table[k] for k in ("include", "exclude", "video_public") if k in table})
    except (ValueError, TypeError, AttributeError):
        return files, False
    return {rel: data for rel, data in files.items() if pb._public(rel, then, private)}, True


def _earlier(root: Path, cfg: Any, commit: str, tag: str | None) -> tuple[str, dict[str, bytes] | None]:
    """(what the comparison is with, its public files): the last release recorded as sent, else an earlier tag."""
    from . import publish as pb
    from .models import PublishSection

    pub, private = pb.settings(cfg), pb.private_paths(cfg)
    try:
        limit = pb.semver_key(tag) if tag else None
    except ValueError:
        limit = None

    def before(names: list[str]) -> list[str]:
        keep = []
        for t in names:
            try:
                if limit is None or pb.semver_key(t) < limit:
                    keep.append((pb.semver_key(t), t))
            except ValueError:
                continue
        return [t for _, t in sorted(keep, reverse=True)]

    stage = pb.stage_dir(root, pub)
    if (stage / ".git").is_dir():
        sent = pb._git(stage, "for-each-ref", "--format=%(refname:lstrip=3)", "refs/steward/pushed/").stdout.split()
        for t in before(sent)[:1]:
            files = pb.export(stage, f"refs/steward/pushed/{t}", PublishSection(), [])  # everything that was sent
            return (f"New since {t}, the last release recorded here as published (its files match its signed approval; the public repository was not asked):"
                    if _approved(root, cfg, t, pb.export_digest(files)) else
                    f"New since {t}, the last release recorded here as published. NOT CONFIRMED: no signed approval matches this local record, "
                    "so compare with the public repository yourself:"), files
    none = "No earlier release is recorded here as published."
    for t in before(pb._git(root, "tag", "--list", "--no-contains", commit).stdout.split())[:1]:
        try:
            files = pb.export(root, f"refs/tags/{t}", pub, private)
        except pb.PublishError as e:
            if "nothing to publish" not in str(e):
                raise
            files = pb.Export()  # it had no public file (BA18)
        files, known = _as_public_then(root, t, files, private)
        unsure = "" if known else " Its [publish] settings cannot be read, so a file that was private then may be missing here."
        return f"{none} Compared with the earlier tag {t} instead, a local tag that no signature confirms.{unsure}", files
    return f"{none} There is no earlier tag either, so there is nothing to compare: everything in it is new.", None


def parts(root: Path, cfg: Any, commit: str, tag: str | None = None, limit: int | None = LINE) -> tuple[str, list[Part]]:
    from . import publish as pb

    pub = pb.settings(cfg)
    new = pb.export(root, pb.resolve_commit(root, commit), pub, pb.private_paths(cfg))
    head, old = _earlier(root, cfg, commit, tag)
    if old is None:
        return head, []
    if pub.redact_ids and pub.changelog in new:  # as it is published, so a removed item ID is no change
        text = new[pub.changelog].decode("utf-8", errors="replace")
        rx = pb.private_id_re(cfg, pub, root) or pb.PRIVATE_ID
        new[pub.changelog] = pb.redact(text, rx)[0].encode()
        if pub.changelog in old:
            old[pub.changelog] = pb.redact(old[pub.changelog].decode("utf-8", errors="replace"), rx)[0].encode()
    watch, readable = watched(root, cfg)
    seen = ([] if readable else ["the signed baseline could not be read, so a path it names may be missing here"]) + _watch_lines(old, new, watch, limit)
    return head, [
        Part("Dependencies", _no_dependency_change(new), _dependency_lines(old, new, limit)),
        Part("New or changed files that cannot be read", "none", _unreadable_lines(old, new, limit)),
        Part("Watched paths", "no change" if watch else "none are named in [release] watch", seen),
    ]


def _lay_out(head: str, found: list[Part], shown: list[int]) -> str:
    out = [head]
    for p, n in zip(found, shown):
        out.append(f"{p.title}:" + ("" if p.lines else f" {p.none}"))
        out += [f"  {ln}" for ln in p.lines[:n]]
        if n < len(p.lines):
            out.append(f"  … and {len(p.lines) - n} more")
    return "\n".join(out)


def text(root: Path, cfg: Any, commit: str, tag: str | None = None, *, whole: bool = False) -> str:
    """The text for a request, always the same for the same commit and records. `whole`: nothing shortened."""
    import subprocess

    from .publish import PublishError

    try:
        head, found = parts(root, cfg, commit, tag, None if whole else LINE)
    except (PublishError, OSError, ValueError, subprocess.SubprocessError) as e:
        return f"Steward cannot say what is new: {clean(str(e))}\n{END}"
    full = [len(p.lines) for p in found]
    if whole or len(_lay_out(head, found, full).encode()) <= BUDGET:
        return f"{_lay_out(head, found, full)}\n{END}"
    shown = [0] * len(found)
    grew = True
    while grew:  # one line each in turn, so that a long part never hides a short one
        grew = False
        for i, n in enumerate(full):
            if shown[i] < n:
                shown[i] += 1
                if len(_lay_out(head, found, shown).encode()) > BUDGET:
                    shown[i] -= 1
                    full[i] = shown[i]
                else:
                    grew = True
    return f"{_lay_out(head, found, shown)}\nThe whole list: steward release plan {clean(tag or commit)}\n{END}"


def for_request(root: Path, cfg: Any, scope: str) -> str:
    """The text for the release plan in a request's scope."""
    try:
        plan = json.loads(scope)
        commit, tag = plan["tag_commit"], plan["tag"]
        if not isinstance(commit, str) or not isinstance(tag, str):
            raise TypeError
    except (ValueError, KeyError, TypeError):
        return f"Steward cannot say what is new: the request names no release plan.\n{END}"
    return text(root, cfg, commit, None if tag.startswith("preview:") else tag)


def with_request(news: str, words: str) -> str:
    """Steward's text, then the requester's words, each line marked as theirs."""
    return news + LABEL + "\n".join(f"> {ln}" for ln in words.strip().splitlines()) if words.strip() else news


def holds(summary: str, news: str) -> bool:
    """Is the signed text this one, with nothing after it but marked words of the requester (BA9)?"""
    rest = summary.removeprefix(news)
    return summary.startswith(news) and (not rest or rest.startswith(LABEL) and all(ln.startswith(">") for ln in rest[len(LABEL):].split("\n")))
