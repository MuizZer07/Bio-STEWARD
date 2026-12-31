"""What leaves the computer (1.8.0, STW-092): the list, the page made from it, and the test that the list is complete.

    python tools/ways_out.py            # print each place in our source that is not in the list, or no longer there
    python tools/ways_out.py --write    # also build docs/guides/what-leaves-your-computer.md from the list
    python tools/ways_out.py --sites    # print every place found, as the list names it

`tools/ways_out.toml` is the list. The search reads our own Python source without running it. It reports a network module
that is imported or used, a git command that talks to another repository, a program that can connect, and every place that
starts another program. Each is named by its file, function and kind, with a count, so a second push in a function that
already has one is new too. It cannot see a connection made by a program we start, code built while running, or code of
the packages we depend on. It finds what we add by mistake; it does not find code that somebody hides.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
LIST = "tools/ways_out.toml"
PAGE = "docs/guides/what-leaves-your-computer.md"
SOURCES = ("src/steward", "steward-cuts/src")

MODULES = {"aiohttp", "asyncssh", "boto3", "botocore", "ftplib", "grpc", "http.client", "http.server", "httplib2", "httpx",
           "huggingface_hub", "imaplib", "paramiko", "poplib", "pycurl", "requests", "smtplib", "socket", "socketserver", "ssl",
           "telnetlib", "tornado", "urllib.request", "urllib3", "webbrowser", "websocket", "websockets", "xmlrpc.client",
           "xmlrpc.server"}
CALLS = {"urlopen", "urlretrieve", "build_opener", "create_connection", "open_connection", "HTTPConnection", "HTTPSConnection",
         "create_server", "start_server"}
GIT_VERBS = {"push", "fetch", "pull", "clone", "ls-remote", "submodule", "send-pack", "fetch-pack"}
PROGRAMS = {"agy", "aws", "brew", "claude", "codex", "colab", "conda", "curl", "docker", "ftp", "gcloud", "gemini", "gh",
            "gsutil", "hf", "huggingface-cli", "kaggle", "muse", "nc", "npm", "npx", "ollama", "osascript", "pip",
            "pip3", "pipx", "podman", "rclone", "rsync", "scp", "sftp", "ssh", "uv", "uvx", "wget"}
NAMES = PROGRAMS | {"antigravity", "claude-code", "git"}  # a tuple of these alone is a list of names, not a command
STARTS = {"subprocess": {"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"},
          "os": {"system", "popen", "posix_spawn", "posix_spawnp", "startfile"},
          "asyncio": {"create_subprocess_exec", "create_subprocess_shell"}, "pty": {"spawn"}}


class Site(NamedTuple):
    file: str
    line: int
    scope: str
    kind: str

    @property
    def key(self) -> str:
        return f"{self.file}::{self.scope}::{self.kind}"


def _name(node: ast.AST) -> str:
    """The dotted name of a plain name or attribute; "" for anything else."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        head = _name(node.value)
        return f"{head}.{node.attr}" if head else node.attr
    return ""


def _module(name: str) -> str | None:
    return next((m for m in MODULES if name == m or name.startswith(m + ".")), None)


def _words(items: list[ast.expr]) -> list[str]:
    return [i.value for i in items if isinstance(i, ast.Constant) and isinstance(i.value, str)]


class _Search(ast.NodeVisitor):
    def __init__(self, rel: str) -> None:
        self.rel, self.scope, self.found = rel, ["<module>"], []
        self.starters: dict[str, str] = {}  # a name bound by `from subprocess import run as r`
        self.modules: dict[str, str] = {}

    def add(self, node: ast.AST, kind: str) -> None:
        self.found.append(Site(self.rel, getattr(node, "lineno", 0), ".".join(self.scope[1:]) or self.scope[0], kind))

    def visit_arg(self, node: ast.arg) -> None:
        """An annotation names a type; it starts nothing."""

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self.visit(node.value)

    def _inside(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> None:
        self.scope.append(node.name)
        if not isinstance(node, ast.ClassDef):
            node.returns = None
        self.generic_visit(node)
        self.scope.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _inside

    def visit_Import(self, node: ast.Import) -> None:
        for a in node.names:
            if a.asname and a.name in STARTS:
                self.modules[a.asname] = a.name  # `import subprocess as sp`
            if m := _module(a.name):
                self.add(node, f"import {m}")

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.level:
            return
        for a in node.names:
            if m := _module(node.module or "") or _module(f"{node.module}.{a.name}"):
                self.add(node, f"import {m}")
            if a.name in STARTS.get(node.module or "", ()):
                self.starters[a.asname or a.name] = f"{node.module}.{a.name}"

    def _sequence(self, node: ast.List | ast.Tuple) -> None:
        words = _words(node.elts)
        first = node.elts[0].value if node.elts and isinstance(node.elts[0], ast.Constant) else None
        verbs = [w for w in words if w in GIT_VERBS]
        if verbs and len(node.elts) > 1 and ("git" in words or first in GIT_VERBS):
            self.add(node, f"git {verbs[0]}")
        elif isinstance(first, str) and first in PROGRAMS and len(node.elts) > 1 and not (len(words) == len(node.elts) and set(words) <= NAMES):
            self.add(node, f"program {first}")
        elif "-m" in words and (tool := next((w for w in words if w in PROGRAMS), None)):
            self.add(node, f"program {tool}")
        self.generic_visit(node)

    visit_List = visit_Tuple = _sequence

    def visit_Attribute(self, node: ast.Attribute) -> None:
        head, _, last = _name(node).rpartition(".")
        head = self.modules.get(head, head)
        if last in STARTS.get(head, ()) or (head == "os" and last.startswith(("exec", "spawn"))):
            self.add(node, "starts a program")  # also when it is passed on without being called
        elif last in CALLS:
            self.add(node, f"uses {last}")
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            if node.id in self.starters:
                self.add(node, "starts a program")
            elif node.id in CALLS:
                self.add(node, f"uses {node.id}")

    def visit_Call(self, node: ast.Call) -> None:
        func = _name(node.func)
        last = func.rpartition(".")[2]
        words = _words(node.args)
        if "git" in last.lower() and (verbs := [w for w in words if w in GIT_VERBS]):
            self.add(node, f"git {verbs[0]}")
        elif any(k.arg == "network" and isinstance(k.value, ast.Constant) and k.value.value is True for k in node.keywords):
            self.add(node, "git with network=True")
        if last in ("which", "Agent"):  # a program looked up by name, and started later by its path
            for w in words:
                if w in PROGRAMS:
                    self.add(node, f"program {w}")
        if last in ("import_module", "__import__"):
            if not words:
                self.add(node, "import by a computed name")
            elif m := _module(words[0]):
                self.add(node, f"import {m}")
        for text in words:  # a whole command in one string
            parts = text.split()
            if len(parts) > 1 and last in {n for names in STARTS.values() for n in names}:
                if parts[0] in PROGRAMS:
                    self.add(node, f"program {parts[0]}")
                elif parts[0] == "git" and (verbs := [w for w in parts if w in GIT_VERBS]):
                    self.add(node, f"git {verbs[0]}")
        self.generic_visit(node)


def search(text: str, rel: str) -> list[Site]:
    s = _Search(rel)
    s.visit(ast.parse(text, rel))
    return s.found


def sites(root: Path = ROOT) -> list[Site]:
    out: list[Site] = []
    for base in SOURCES:
        for p in sorted((root / base).rglob("*.py")):
            if "_bundled" not in p.parts:
                out += search(p.read_text(encoding="utf-8"), p.relative_to(root).as_posix())
    return out


def load(root: Path = ROOT) -> dict:
    return tomllib.loads((root / LIST).read_text(encoding="utf-8"))


def named(doc: dict) -> Counter[str]:
    """How often the list names each place: `file::function::kind`, with ` x2` for two."""
    out: Counter[str] = Counter()
    for row in [*doc.get("way", []), *doc.get("local", [])]:
        for s in row.get("sites", []):
            m = re.fullmatch(r"(.+?)(?: x(\d+))?", s)
            assert m is not None
            out[m[1]] += int(m[2] or 1)
    return out


def problems(root: Path = ROOT) -> list[str]:
    """What the source and the list do not agree on, with the file and line."""
    want, by_key = named(load(root)), {}
    for s in sites(root):
        by_key.setdefault(s.key, []).append(s)
    out = []
    for key, found in sorted(by_key.items()):
        if len(found) > want[key]:
            lines = ", ".join(str(s.line) for s in found)
            out.append(f"{found[0].file}:{lines}: {found[0].kind} in {found[0].scope}: {len(found)} found, {want[key]} in "
                       f"{LIST}. Say there what leaves the computer, or under [[local]] why nothing does")
    out += [f"{LIST}: {key} is listed {n} time(s) and found {len(by_key.get(key, []))}: take it out of the list"
            for key, n in sorted(want.items()) if n > len(by_key.get(key, []))]
    return out


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def page(doc: dict) -> str:
    out = [doc["intro"].strip(), ""]
    for group in doc["groups"]:
        rows = [w for w in doc["way"] if w["group"] == group["id"]]
        out += [f"## {group['title']}", "", *([group["text"].strip(), ""] if group.get("text") else []),
                "| What goes out | To | When | How to avoid it |", "|---|---|---|---|"]
        out += [f"| {_cell(w['what'])} | {_cell(w['to'])} | {_cell(w['when'])} | {_cell(w['off'])} |" for w in rows]
        out.append("")
    out += [doc["outro"].strip(), ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--write", action="store_true", help="build the page from the list")
    ap.add_argument("--sites", action="store_true", help="print every place found")
    args = ap.parse_args(argv)
    if args.sites:
        for key, n in sorted(Counter(s.key for s in sites()).items()):
            print(key + (f" x{n}" if n > 1 else ""))
        return 0
    text = page(load())
    if args.write:
        (ROOT / PAGE).write_text(text, encoding="utf-8")
    bad = problems()
    if not (ROOT / PAGE).is_file() or (ROOT / PAGE).read_text(encoding="utf-8") != text:
        bad.append(f"{PAGE} was not built from {LIST}: python tools/ways_out.py --write")
    for b in bad:
        print(b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
