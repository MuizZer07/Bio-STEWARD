"""Files a commit does not carry (1.4.0, A1).

A frozen set may name a file that git never stores: an ignored file, or one under a symbolic link to another disk.
The push check and a linked worktree see the commit, so such a file is absent there although nothing changed. This
module says why a path is absent from a checkout and, when the commit could not carry it, which other checkout of the
same repository to read instead. Only the first checkout that has the file is used, never one chosen because it matches.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .fsutil import git_run

PUSHING, MAIN = "the pushing checkout", "the main worktree"
# Only .gitignore files are rules of the repository. A file hidden by the user's own ignore file or by .git/info/exclude
# was forgotten, not ignored: nobody else can see that rule.
_CHECK_IGNORE = ("-c", f"core.excludesFile={os.devnull}", "check-ignore", "--no-index", "--verbose", "--stdin", "-z")


def _nul(paths: Iterable[str]) -> bytes:
    return b"".join(os.fsencode(p) + b"\0" for p in paths)


def _by_gitignore(out: bytes) -> set[str]:
    """The paths a .gitignore rule ignores, from (source, line, pattern, path) records; `!pattern` un-ignores."""
    f = out.split(b"\0")
    return {os.fsdecode(path) for source, _, pattern, path in zip(*[iter(f[:len(f) // 4 * 4])] * 4)
            if source.rsplit(b"/", 1)[-1] == b".gitignore" and not pattern.startswith(b"!")}


@dataclass(frozen=True)
class Absent:
    """`elsewhere`: read `path` in `source`, called `where`. `deleted`: committed once and gone. `not_in_commit`:
    neither committed nor ignored. `link_differs`: the source's link or submodule is not the committed one. `missing`: this is the
    only checkout, and the file is not in it. `unavailable`: no checkout has it, or git could not say."""
    state: str
    source: Path | None = None
    where: str = ""
    note: str = ""


def is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _prefixes(rel: str) -> list[str]:
    parts = rel.split("/")
    return ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]


def _sources(root: Path) -> list[tuple[Path, str]]:
    """The other checkouts of this repository that may hold the file, in order: pushing, then main."""
    from .authorize import _CHECKOUT_HINT
    from .exchange import _common_git_dir

    here, common = root.resolve(), _common_git_dir(root)
    if common is None:
        return []
    out = [(Path(h), PUSHING) for h in reversed(_CHECKOUT_HINT)]
    listed, end = git_run(root, "worktree", "list", "--porcelain", "-z"), "\0"
    if listed.returncode != 0:  # git before 2.36
        listed, end = git_run(root, "worktree", "list", "--porcelain"), "\n"
    if listed.returncode == 0:
        first = os.fsdecode(listed.stdout).split(end + end, 1)[0].split(end)
        if first and first[0].startswith("worktree ") and "bare" not in first[1:]:
            out.append((Path(first[0][len("worktree "):]), MAIN))
    kept: list[tuple[Path, str]] = []
    for path, name in out:
        try:
            real = path.resolve()
            if real != here and real not in [k[0] for k in kept] and _common_git_dir(real) == common:
                kept.append((real, name))
        except (OSError, ValueError):
            continue
    return kept


class _Git:
    """The answers of git about a list of paths, each asked once. RuntimeError when git cannot say."""

    def __init__(self, root: Path, paths: list[str]):
        self.root = root
        self.head = git_run(root, "rev-parse", "--verify", "--quiet", "HEAD").returncode == 0
        self.links: dict[str, str] = {}   # path in HEAD -> target of the committed link
        self.committed: set[str] = set()  # paths in HEAD
        self.once: set[str] = set()       # paths in the history of HEAD
        self.modules: dict[str, str] = {}  # path in HEAD -> pinned commit of the submodule
        self.shallow = False
        self.fold = self._run("config", "--get", "--type=bool", "core.ignorecase", ok=(0, 1)).strip() == b"true"
        if not self.head:
            return
        self._tree(sorted({p for rel in paths for p in _prefixes(rel)}))
        ask = [p for p in paths if p not in self.committed and self.link(p) is None]
        if ask:
            literal = ":(top,literal,icase)" if self.fold else ":(top,literal)"
            self.shallow = self._run("rev-parse", "--is-shallow-repository").strip() == b"true"
            names = self._run("log", "--format=", "--name-only", "-z", "--no-renames", "--full-history", "-m", "HEAD",
                              "--", *(literal + p for p in ask))
            found = [os.fsdecode(n) for n in names.split(b"\0") if n]
            self.once = {self._key(f) for n in found for f in (n, n.lstrip("\n"))}

    def _run(self, *args: str, ok: tuple[int, ...] = (0,), input: bytes | None = None) -> bytes:
        try:
            done = git_run(self.root, *args, input=input)
        except (OSError, subprocess.SubprocessError) as e:
            raise RuntimeError("git did not answer") from e
        if done.returncode not in ok:
            raise RuntimeError("git did not answer")
        return done.stdout

    def _key(self, rel: str) -> str:
        return rel.casefold() if self.fold else rel

    def was_committed(self, rel: str) -> bool:
        return rel in self.committed or self._key(rel) in self.once

    def _tree(self, names: list[str]) -> None:
        for rec in self._run("ls-tree", "-z", "--full-tree", "HEAD", "--", *names).split(b"\0"):
            if not rec:
                continue
            meta, name = rec.split(b"\t", 1)
            mode, kind, obj = meta.split()
            rel = os.fsdecode(name)
            if mode == b"120000":
                self.links[rel] = os.fsdecode(self._run("cat-file", "blob", obj.decode()))
            elif kind == b"commit":
                self.modules[rel] = obj.decode()
            elif kind != b"tree":
                self.committed.add(rel)

    def link(self, rel: str) -> str | None:
        """The committed link this path is, or lies under; or the submodule that holds it."""
        return next((p for p in _prefixes(rel) if p in self.links or p in self.modules), None)

    def same_link(self, source: Path, link: str) -> bool:
        """The checkout has the committed link, or the submodule at its pinned commit."""
        at = source / link
        if link in self.links:
            return at.is_symlink() and os.readlink(at) == self.links[link]
        try:
            head = git_run(at, "rev-parse", "HEAD")
        except (OSError, subprocess.SubprocessError):
            return False
        return (at / ".git").exists() and head.stdout.decode().strip() == self.modules[link]

    def ignored(self, paths: list[str]) -> set[str]:
        if not paths:
            return set()
        return _by_gitignore(self._run(*_CHECK_IGNORE, ok=(0, 1), input=_nul(paths)))


def _local_link(base: Path, rel: str) -> str | None:
    """The first component of `rel` that is a symbolic link in this checkout."""
    return next((p for p in _prefixes(rel) if (base / p).is_symlink()), None)


def absent(root: Path, paths: Iterable[str], outside: Iterable[str] = ()) -> dict[str, Absent]:
    """Why each path that is not a file in `root` is absent. Paths that are present are not in the answer. `outside`:
    paths that git already did not carry when the set was frozen, so an older commit that had them is no deletion."""
    todo: dict[str, str] = {}  # as recorded -> in git's spelling
    out: dict[str, Absent] = {}
    for p in dict.fromkeys(paths):
        if is_file(root / p):
            continue
        rel = Path(os.path.normpath(p)).as_posix()
        if os.path.isabs(p) or rel == ".." or rel.startswith("../"):
            out[p] = Absent("unavailable", note="outside the repository")
        else:
            todo[p] = rel
    if not todo:
        return out
    if not (root / ".git").exists():
        return out | {p: Absent("missing") for p in todo}
    sources, before = _sources(root), set(outside)
    try:
        git = _Git(root, sorted(set(todo.values())))
        found = {rel: next(((s, w) for s, w in sources if is_file(s / rel)), None) for rel in todo.values()}
        # a link counts only here or in the checkout that supplies the file, never in some other one
        linked = {rel: any(_local_link(b, rel) for b in (root, *([found[rel][0]] if found[rel] else [])))
                  for rel in todo.values()}
        # git refuses to judge a path beyond a link, so those are not asked
        ignored = git.ignored(sorted({r for r in todo.values() if git.link(r) is None and not linked[r]}))
    except RuntimeError as e:
        return out | {p: Absent("unavailable", note=str(e)) for p in todo}
    for p, rel in todo.items():
        committed_link = git.link(rel)
        if committed_link is None:
            if rel in git.committed or (git.was_committed(rel) and p not in before):
                out[p] = Absent("deleted")
                continue
            if not linked[rel] and rel not in ignored:
                out[p] = Absent("not_in_commit")
                continue
            if git.shallow:
                out[p] = Absent("unavailable", note="the clone is shallow, so its history cannot be read")
                continue
        if found[rel] is None:
            out[p] = Absent("unavailable" if sources else "missing")
            continue
        source, where = found[rel]
        if committed_link is not None and not git.same_link(source, committed_link):
            out[p] = Absent("link_differs", source, where, committed_link)
            continue
        out[p] = Absent("elsewhere", source, where)
    return out


def travels(root: Path, paths: Iterable[str]) -> dict[str, str]:
    """The paths a commit will not carry, with the reason: `ignored`, `link` or `untracked`. Empty outside git."""
    rels = {p: Path(os.path.normpath(p)).as_posix() for p in dict.fromkeys(paths)}
    if not rels or not (root / ".git").exists():
        return {}
    out: dict[str, str] = {}
    try:
        for p, rel in rels.items():
            if _local_link(root, rel):
                out[p] = "link"
        ask = {p: r for p, r in rels.items() if p not in out}
        if ask:
            listed = git_run(root, "ls-files", "-z", "--cached")
            if listed.returncode != 0:
                return out
            tracked = {os.fsdecode(n) for n in listed.stdout.split(b"\0") if n}
            left = {p: r for p, r in ask.items() if r not in tracked}
            names = sorted(set(left.values()))
            ignored = set()
            if names:
                ignored = _by_gitignore(git_run(root, *_CHECK_IGNORE, input=_nul(names)).stdout)
            out.update({p: "ignored" if r in ignored else "untracked" for p, r in left.items()})
    except (OSError, subprocess.SubprocessError):
        return out
    return out
