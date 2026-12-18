"""`steward outline PATH...` (1.3, T2): a file's symbols or sections with line ranges, so an agent reads only the part
it needs.

Standard library only, read-only, deterministic: no index on disk, no language server, no network. Python ranges come
from `ast` and Markdown sections from ATX headings outside fenced code (both exact); TOML tables are found by a line
scan and checked with `tomllib`; JSON top-level keys by a small scanner over a document `json` accepts. YAML and the
script languages (TypeScript, JavaScript, R, shell) are matched by conservative patterns and labelled `approximate`.
Anything else gets its line count and a pointer to read it whole.

Paths are repository-relative. A path outside the repository, or a link that leads out of it, is refused; files are
opened beneath the repository root one component at a time without following links.
"""

from __future__ import annotations

import ast
import json
import os
import re
import stat
import subprocess
import tomllib
from pathlib import Path
from typing import Any

from .fsutil import LinkRefused, find_root, git_run, iter_repo_files, open_dir_beneath

SCHEMA = "steward.outline/0.1"
DIRECTORY_LIMIT = 200  # a directory with more files is counted, not listed: name a narrower path
SNIFF = 8192  # bytes read to tell binary from text

KINDS = {
    ".py": "python", ".pyi": "python",
    ".md": "markdown", ".markdown": "markdown", ".qmd": "markdown", ".rmd": "markdown",
    ".toml": "toml", ".json": "json", ".yml": "yaml", ".yaml": "yaml",
    ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript", ".cts": "typescript",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".r": "r", ".sh": "shell", ".bash": "shell", ".zsh": "shell",
}
CODE_KINDS = ("python", "typescript", "javascript", "r", "shell")  # where `--find` looks for definitions


class Refused(Exception):
    """A path the command will not read, with the reason shown to the person."""


# ---------------------------------------------------------------- reading, beneath the root and without links
def repository_root(repo: Path | None) -> Path:
    """`--repo`, else the nearest steward project, else the git work tree, else the working directory."""
    if repo is not None:
        return repo.resolve()
    cwd = Path.cwd().resolve()
    found = find_root(cwd)
    if found is not None:
        return found
    try:
        top = git_run(cwd, "rev-parse", "--show-toplevel", text=True, timeout=30)
    except (OSError, ValueError, subprocess.SubprocessError):
        top = None
    if top is not None and top.returncode == 0 and top.stdout.strip():
        return Path(top.stdout.strip()).resolve()
    return cwd


def resolve(root: Path, arg: str) -> tuple[str, Path]:
    """The repository-relative POSIX path of `arg` and its resolved location; Refused when it is missing, outside the
    repository, or a link that leads out of it."""
    given = Path(arg)
    lexical = Path(os.path.abspath(given if given.is_absolute() else Path.cwd() / given))
    if not lexical.exists() and not lexical.is_symlink():
        raise Refused("not found")
    real = lexical.resolve()
    try:
        rel = real.relative_to(root)
    except ValueError:
        try:
            lexical.relative_to(root)
            reason = "a link that leads outside the repository"
        except ValueError:
            reason = "outside the repository"
        raise Refused(reason) from None
    if not real.exists():
        raise Refused("not found")
    return rel.as_posix() or ".", real


def read_bytes(root: Path, rel: str) -> bytes:
    """The file at `rel`, opened beneath `root` one component at a time with O_NOFOLLOW (a link anywhere in the path
    is refused, so a path swapped for a link after `resolve` cannot lead out of the repository)."""
    parts = rel.split("/")
    dfd = open_dir_beneath(root, parts[:-1])
    try:
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0),
                     dir_fd=dfd)
    finally:
        os.close(dfd)
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise LinkRefused(0, "not a regular file")
        return f.read()


def is_binary(data: bytes) -> bool:
    return b"\0" in data[:SNIFF]


def line_count(data: bytes) -> int:
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def kind_of(rel: str) -> str:
    return KINDS.get(Path(rel).suffix.lower(), "text")


# ---------------------------------------------------------------- one file
def _item(kind: str, name: str, start: int, end: int, depth: int = 0, **extra: int) -> dict[str, Any]:
    return {"kind": kind, "name": name, "start": start, "end": max(start, end), "depth": depth, **extra}


def outline_bytes(rel: str, data: bytes) -> dict[str, Any]:
    """The outline document of one file (`files[]` in steward.outline/0.1)."""
    if is_binary(data):
        return {"path": rel, "lines": None, "kind": "binary", "exactness": "none", "status": "binary", "items": []}
    kind = kind_of(rel)
    lines = line_count(data)
    doc = {"path": rel, "lines": lines, "kind": kind, "exactness": "none", "status": "plain", "items": []}
    if kind == "text":
        return doc
    text = data.decode("utf-8", errors="replace")
    rows = text.split("\n")
    if rows and rows[-1] == "":
        rows.pop()
    rows = [r.removesuffix("\r") for r in rows]
    status, exactness, items = _OUTLINERS[kind](data, rows)
    doc.update(status=status, exactness=exactness, items=items)
    return doc


def _python(data: bytes, rows: list[str]) -> tuple[str, str, list[dict[str, Any]]]:
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError):
        return "unparsed", "approximate", _patterns(rows, PY_PATTERNS)
    items = []

    def add(node: ast.AST, depth: int) -> None:
        start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
        kind = {"ClassDef": "class", "FunctionDef": "def", "AsyncFunctionDef": "async def"}[type(node).__name__]
        items.append(_item(kind, node.name, start, node.end_lineno or node.lineno, depth))

    defs = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in tree.body:
        if isinstance(node, defs):
            add(node, 0)
            if isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, defs):
                        add(child, 1)
    return "parsed", "exact", items


HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def _markdown(data: bytes, rows: list[str]) -> tuple[str, str, list[dict[str, Any]]]:
    heads: list[tuple[int, int, str]] = []  # (line, level, title)
    fence: tuple[str, int] | None = None
    first = 0
    if rows and rows[0].strip() == "---":  # front matter: its `# comments` are not headings
        for i in range(1, len(rows)):
            if rows[i].strip() in ("---", "..."):
                first = i + 1
                break
    for i in range(first, len(rows)):
        row = rows[i]
        m = FENCE.match(row)
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= fence[1] and not m.group(2).strip():
                fence = None
            continue
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = (m.group(1)[0], len(m.group(1)))
            continue
        h = HEADING.match(row)
        if h:
            title = (h.group(2) or "").strip()
            if title and set(title) == {"#"}:
                title = ""
            heads.append((i + 1, len(h.group(1)), title))
    items = []
    for n, (line, level, title) in enumerate(heads):
        end = len(rows)
        for later, lev, _ in heads[n + 1:]:
            if lev <= level:
                end = later - 1
                break
        words = sum(len(r.split()) for r in rows[line:end])
        items.append(_item(f"h{level}", title, line, end, level - 1, words=words))
    return "parsed", "exact", items


def _toml_parts(key: str) -> list[str]:
    parts, cur, quote = [], "", None
    for c in key:
        if quote:
            if c == quote:
                quote = None
            else:
                cur += c
        elif c in "\"'":
            quote = c
        elif c == ".":
            parts.append(cur.strip())
            cur = ""
        else:
            cur += c
    parts.append(cur.strip())
    return parts


def _toml_has(obj: Any, parts: list[str]) -> bool:
    if not parts:
        return True
    if isinstance(obj, dict):
        return parts[0] in obj and _toml_has(obj[parts[0]], parts[1:])
    if isinstance(obj, list):
        return any(_toml_has(e, parts) for e in obj)
    return False


def _toml(data: bytes, rows: list[str]) -> tuple[str, str, list[dict[str, Any]]]:
    heads: list[tuple[int, str, str]] = []  # (line, kind, key)
    multiline: str | None = None  # the open delimiter of a multi-line string
    depth = 0  # open brackets and braces of a value spanning lines
    for n, row in enumerate(rows, 1):
        i = 0
        if multiline is None and depth == 0:
            stripped = row.lstrip()
            if stripped.startswith("["):
                array = stripped.startswith("[[")
                close = "]]" if array else "]"
                body = stripped[2 if array else 1:]
                key, quote = "", None
                for c in body:
                    if quote:
                        quote = None if c == quote else quote
                    elif c in "\"'":
                        quote = c
                    elif c == "]":
                        break
                    key += c
                rest = body[len(key):]
                if rest.startswith(close):
                    heads.append((n, "array table" if array else "table", key.strip()))
                    continue
        while i < len(row):
            c = row[i]
            if multiline is not None:
                if multiline == '"""' and c == "\\":
                    i += 2
                    continue
                if row.startswith(multiline, i):
                    multiline = None
                    i += 3
                    continue
                i += 1
                continue
            if c == "#":
                break
            if row.startswith('"""', i) or row.startswith("'''", i):
                multiline = row[i:i + 3]
                i += 3
                continue
            if c in "\"'":
                j = i + 1
                while j < len(row) and row[j] != c:
                    j += 2 if c == '"' and row[j] == "\\" else 1
                i = j + 1
                continue
            if c in "[{":
                depth += 1
            elif c in "]}":
                depth = max(0, depth - 1)
            i += 1
    items = []
    for n, (line, kind, key) in enumerate(heads):
        end = heads[n + 1][0] - 1 if n + 1 < len(heads) else len(rows)
        items.append(_item(kind, key, line, end))
    try:
        parsed = tomllib.loads(data.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return "unparsed", "approximate", items
    exact = all(_toml_has(parsed, _toml_parts(key)) for _, _, key in heads)
    return "parsed", "exact" if exact else "approximate", items


def _json(data: bytes, rows: list[str]) -> tuple[str, str, list[dict[str, Any]]]:
    try:
        text = data.decode("utf-8-sig")
        value = json.loads(text)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return "unparsed", "none", []
    if not isinstance(value, dict):
        return "parsed", "exact", []
    items: list[dict[str, Any]] = []
    line, depth, last = 1, 0, 1
    in_string = escape = expect_key = False
    key_start = key_line = -1
    current: tuple[str, int] | None = None
    for i, c in enumerate(text):
        if in_string:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                in_string = False
                last = line
                if key_start >= 0:
                    current = (json.loads(text[key_start:i + 1]), key_line)
                    key_start = -1
            continue
        if c == "\n":
            line += 1
            continue
        if c in " \t\r":
            continue
        if c == '"':
            in_string = True
            if depth == 1 and expect_key:
                key_start, key_line, expect_key = i, line, False
        elif c in "{[":
            depth += 1
            if depth == 1:
                expect_key = True
        elif c in "}]":
            if depth == 1 and current is not None:
                items.append(_item("key", current[0], current[1], last))
                current = None
            depth -= 1
        elif c == "," and depth == 1:
            if current is not None:
                items.append(_item("key", current[0], current[1], last))
                current = None
            expect_key = True
            continue
        last = line
    return "parsed", "exact", items


YAML_KEY = re.compile(r"""^(?:"((?:[^"\\]|\\.)*)"|'((?:[^']|'')*)'|([^\s#\-?:,\[\]{}&*!|>'"%@`][^#]*?))[ \t]*:(?:[ \t]|$)""")


def _yaml(data: bytes, rows: list[str]) -> tuple[str, str, list[dict[str, Any]]]:
    found = []
    for n, row in enumerate(rows, 1):
        m = YAML_KEY.match(row)
        if m:
            found.append((n, next(g for g in m.groups() if g is not None)))
    return "parsed", "approximate", _ranges(found, len(rows), "key")


TS_PATTERNS = [
    ("class", re.compile(r"^(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)")),
    ("function", re.compile(r"^(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:async\s+)?function\s*\*?\s*"
                            r"([A-Za-z_$][\w$]*)")),
    ("interface", re.compile(r"^(?:export\s+)?(?:declare\s+)?interface\s+([A-Za-z_$][\w$]*)")),
    ("type", re.compile(r"^(?:export\s+)?(?:declare\s+)?type\s+([A-Za-z_$][\w$]*)\s*(?:<[^=]*>)?\s*=")),
    ("enum", re.compile(r"^(?:export\s+)?(?:declare\s+)?(?:const\s+)?enum\s+([A-Za-z_$][\w$]*)")),
    ("const", re.compile(r"^(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?"
                         r"(?:function\b|\([^)]*\)\s*(?::[^=]+)?=>|[A-Za-z_$][\w$]*\s*=>|\(\s*$)")),
    ("export", re.compile(r"^export\s+(?:const|let|var)\s+([A-Za-z_$][\w$]*)")),
    ("export", re.compile(r"^export\s+(default)\b")),
]
R_PATTERNS = [
    ("function", re.compile(r"^([A-Za-z.][\w.]*|`[^`]+`)\s*(?:<-|<<-|=)\s*function\b")),
    ("class", re.compile(r"^([A-Za-z.][\w.]*)\s*(?:<-|=)\s*(?:R6::)?R6Class\s*\(")),
    ("class", re.compile(r"""^(?:methods::)?set(?:Ref)?Class\s*\(\s*(?:Class\s*=\s*)?["']([^"']+)["']""")),
    ("generic", re.compile(r"""^(?:methods::)?setGeneric\s*\(\s*(?:name\s*=\s*)?["']([^"']+)["']""")),
]
SH_PATTERNS = [
    ("function", re.compile(r"^function\s+([\w:.@+-]+)\s*(?:\(\s*\))?\s*(?:\{|$)")),
    ("function", re.compile(r"^([A-Za-z_][\w:.@+-]*)\s*\(\s*\)\s*(?:\{|\(|$)")),
]
PY_PATTERNS = [
    ("class", re.compile(r"^class\s+([A-Za-z_]\w*)")),
    ("def", re.compile(r"^def\s+([A-Za-z_]\w*)")),
    ("async def", re.compile(r"^async\s+def\s+([A-Za-z_]\w*)")),
]


def _ranges(found: list[tuple[int, str]] | list[tuple[int, str, str]], total: int, kind: str | None = None):
    items = []
    for n, entry in enumerate(found):
        line, name = entry[0], entry[-1]
        end = found[n + 1][0] - 1 if n + 1 < len(found) else total
        items.append(_item(kind or entry[1], name, line, end))
    return items


def _patterns(rows: list[str], patterns: list[tuple[str, re.Pattern[str]]]) -> list[dict[str, Any]]:
    found = []
    for n, row in enumerate(rows, 1):
        for kind, pattern in patterns:
            m = pattern.match(row)
            if m:
                found.append((n, kind, m.group(1)))
                break
    return _ranges(found, len(rows))


def _script(patterns):
    return lambda data, rows: ("parsed", "approximate", _patterns(rows, patterns))


_OUTLINERS = {
    "python": _python, "markdown": _markdown, "toml": _toml, "json": _json, "yaml": _yaml,
    "typescript": _script(TS_PATTERNS), "javascript": _script(TS_PATTERNS), "r": _script(R_PATTERNS),
    "shell": _script(SH_PATTERNS),
}


# ---------------------------------------------------------------- directories and the tracked files
def tracked(root: Path, rel: str = ".") -> list[str]:
    """Files git tracks under `rel` (sorted); every regular file when the root is not a git work tree."""
    try:
        out = git_run(root, "ls-files", "-z", "--", rel, timeout=60)
    except (OSError, ValueError, subprocess.SubprocessError):
        out = None
    if out is not None and out.returncode == 0:
        return sorted({p for p in out.stdout.decode("utf-8", errors="replace").split("\0") if p})
    prefix = "" if rel == "." else rel.rstrip("/") + "/"
    return [p for p in iter_repo_files(root) if p.startswith(prefix)]


def directory(root: Path, rel: str) -> dict[str, Any]:
    files = tracked(root, rel)
    doc = {"path": rel, "files": len(files), "listed": len(files) <= DIRECTORY_LIMIT, "entries": []}
    if not doc["listed"]:
        return doc
    for path in files:
        if (root / path).is_symlink():
            doc["entries"].append({"path": path, "lines": None, "kind": "link"})
            continue
        try:
            data = read_bytes(root, path)
        except OSError:
            doc["entries"].append({"path": path, "lines": None, "kind": "unreadable"})
            continue
        binary = is_binary(data)
        doc["entries"].append({"path": path, "lines": None if binary else line_count(data),
                               "kind": "binary" if binary else "text"})
    return doc


def find(root: Path, name: str, scope: list[str]) -> list[dict[str, Any]]:
    """Definitions named `name` (or `Class.name` for a method) in tracked code files under `scope`."""
    want = name.encode("utf-8").split(b".")[-1]
    matches = []
    files = sorted({p for rel in scope for p in tracked(root, rel)})
    for path in files:
        if kind_of(path) not in CODE_KINDS or (root / path).is_symlink():
            continue
        try:
            data = read_bytes(root, path)
        except OSError:
            continue
        if want not in data:
            continue
        doc = outline_bytes(path, data)
        owner = None
        for item in doc["items"]:
            if item["depth"] == 0:
                owner = item["name"]
            qualified = f"{owner}.{item['name']}" if item["depth"] and owner else item["name"]
            if name in (item["name"], qualified):
                matches.append({"path": path, "exactness": doc["exactness"], **item})
    return matches


# ---------------------------------------------------------------- the command
def document(root: Path, paths: list[str], name: str | None = None) -> dict[str, Any]:
    files, directories, refused, scope = [], [], [], []
    seen: set[str] = set()
    for arg in paths:
        try:
            rel, real = resolve(root, arg)
        except Refused as e:
            refused.append({"path": arg, "reason": str(e)})
            continue
        if rel in seen:
            continue
        seen.add(rel)
        if name is not None:
            scope.append(rel)
            continue
        if real.is_dir():
            directories.append(directory(root, rel))
            continue
        try:
            data = read_bytes(root, rel)
        except OSError:
            files.append({"path": rel, "lines": None, "kind": kind_of(rel), "exactness": "none",
                          "status": "unreadable", "items": []})
            continue
        files.append(outline_bytes(rel, data))
    matches = find(root, name, scope or ["."]) if name is not None and (scope or not paths) else []
    return {"find": name, "files": files, "directories": directories, "matches": matches, "refused": refused}


def _label(item: dict[str, Any], kind_of_file: str) -> str:
    kind, name = item["kind"], item["name"]
    if kind.startswith("h") and kind[1:].isdigit():
        return "#" * int(kind[1:]) + " " + name
    if kind == "table":
        return f"[{name}]"
    if kind == "array table":
        return f"[[{name}]]"
    if kind == "key" and kind_of_file == "yaml":
        return f"{name}:"
    if kind == "key":
        return json.dumps(name, ensure_ascii=False)
    return f"{kind} {name}"


def _rows(items: list[dict[str, Any]], kind_of_file: str, base: int = 2) -> list[str]:
    labels = [" " * (base + 2 * item["depth"]) + _label(item, kind_of_file) for item in items]
    width = min(max((len(label) for label in labels), default=0), 60) + 2
    out = []
    for label, item in zip(labels, items):
        span = f"{item['start']}-{item['end']}"
        words = f"   ({item['words']} words)" if "words" in item else ""
        out.append(f"{label.ljust(width)}{span}{words}")
    return out


def render(doc: dict[str, Any]) -> str:
    out: list[str] = []
    for f in doc["files"]:
        if f["status"] == "binary":
            out.append(f"{f['path']}  binary: no lines to outline")
            continue
        if f["status"] == "unreadable":
            out.append(f"{f['path']}  could not be read")
            continue
        head = f"{f['path']}  {f['lines']} lines"
        if f["status"] == "plain":
            out.append(f"{head}  (no outline for this type: read it whole)")
            continue
        if f["status"] == "unparsed":
            head += f"  (did not parse as {f['kind']}: " + ("approximate)" if f["items"] else "read it whole)")
        elif not f["items"]:
            head += "  (nothing to outline: read it whole)"
        elif f["exactness"] == "approximate":
            head += "  (approximate)"
        out.append(head)
        out.extend(_rows(f["items"], f["kind"]))
    for d in doc["directories"]:
        if not d["listed"]:
            out.append(f"{d['path']}/  {d['files']} files: more than {DIRECTORY_LIMIT}; name a narrower path")
            continue
        out.append(f"{d['path']}/  {d['files']} files")
        width = min(max((len(e["path"]) for e in d["entries"]), default=0), 70) + 2
        for e in d["entries"]:
            size = f"{e['lines']} lines" if e["lines"] is not None else e["kind"]
            out.append(f"  {e['path'].ljust(width)}{size}")
    if doc["find"] is not None:
        if not doc["matches"]:
            out.append(f"no definition named {doc['find']} in the tracked files")
        for m in doc["matches"]:
            note = "" if m["exactness"] == "exact" else "  (approximate)"
            out.append(f"{m['path']}:{m['start']}-{m['end']}  {m['kind']} {m['name']}{note}")
    for r in doc["refused"]:
        out.append(f"refused: {r['path']}: {r['reason']}")
    return "\n".join(out)
