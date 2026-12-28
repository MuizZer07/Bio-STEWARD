"""Release publishing and install channels (0.19.0; STW-007, STW-019, STW-020; Muiz, 2026-11-25: model A, supervised
by steward in every project).

**Model A, the release mirror.** Development stays in the private repository (`origin`). Each release is published to
a separate public repository as one clean commit, built from the release tag:

1. the tag's files are exported (`git archive`), keeping only the public paths (`[publish] include` minus
   `exclude`; development records and the exchange are always left out);
2. private item IDs are removed from the published changelog;
3. the export is scanned: every configured term list (no line waiver), local paths with a user name, and the licence
   gate (R-79 – R-81) when `[licence]` is configured; any finding refuses the publish;
4. the export replaces the content of a **staging clone** of the public repository (never the working checkout, whose
   `origin` is never touched), is committed with the declared public author and tagged;
5. it is pushed to the public repository only with `--push`, after the summary has been shown.

**Model B, open development**, can be chosen later with `steward release setup`: the plan moves development records
to a private records repository and lists what in the history is not public-safe; nothing is rewritten or pushed by
the plan.

**Install channels** let a project switch a tool it uses between its stable (public) and development (private) source
in one command, and record which one it is on.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import tarfile
import tomllib
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

from pydantic import Field

from .models import Channel, PublishSection as PublicSection, Strict, Text  # noqa: F401

ALWAYS_PRIVATE = ["development/**", "exchange/**", ".steward/**", "**/.steward/**", ".claude/**", ".agents/**",
                  "**/__pycache__/**", "**/*.pyc", "**/.DS_Store", "steward.local.toml"]
DEFAULT_PUBLIC = ["**/*"]
ANY_ID = r"(?<![\w-])({codes})-(?:REQ|DEF|FB|RSP|Q|REL)-\d{{2,}}(?![\w-])"
PRIVATE_ID = re.compile(ANY_ID.format(codes="[A-Z]{2,6}"))


class PublishError(ValueError):
    pass


class RefusedBeforeEffect(PublishError):
    """Refused after a release clearance was consumed but before any external effect: the outcome is failed."""


def settings(cfg: Any) -> PublicSection:
    pub = getattr(cfg, "publish", None)
    if pub is None:
        raise PublishError("no [publish] table: run `steward release setup` first")
    return pub


def _author_env(author: str | None) -> dict[str, str]:
    m = re.match(r"^\s*(.+?)\s*<([^>]+)>\s*$", author or "")
    return {} if not m else {"GIT_AUTHOR_NAME": m.group(1), "GIT_AUTHOR_EMAIL": m.group(2),
                             "GIT_COMMITTER_NAME": m.group(1), "GIT_COMMITTER_EMAIL": m.group(2)}


# 1.6.0 review: what points git at another repository (`git rev-parse --local-env-vars`; a git hook exports some). A
# network call keeps the user's other settings, for credentials, but always works in the folder it is given.
REPOSITORY_ENV = frozenset({"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                            "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX", "GIT_CONFIG", "GIT_GRAFT_FILE",
                            "GIT_SHALLOW_FILE", "GIT_REPLACE_REF_BASE", "GIT_IMPLICIT_WORK_TREE", "GIT_INTERNAL_SUPER_PREFIX"})


def _git(cwd: Path, *args: str, check: bool = True, author: str | None = None, text: bool = True,
         network: bool = False) -> subprocess.CompletedProcess:
    """git for publishing. Local work (AF2) runs isolated: no inherited GIT_* variables, no system or user
    configuration, the safe settings (no hooks, filters' programs, fsmonitor or transports). Only `network` calls (the
    fetch and push of `--push`) use the user's own git environment, for its credentials, still without hooks."""
    from .fsutil import SAFE_GIT_CONFIG, git_env

    if network:
        env = {k: v for k, v in os.environ.items() if k not in REPOSITORY_ENV}
        # 1.7.0: a push sends what its command names, and nothing that the user's settings add: no other tags
        # (`push.followTags`), signed-push certificates or push options
        cmd = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "submodule.recurse=false",
               "-c", "push.followTags=false", "-c", "push.gpgSign=false", "-c", "push.recurseSubmodules=no", "-c", "push.pushOption="]
    else:
        env = git_env()
        cmd = ["git", "--no-optional-locks", *[a for c in SAFE_GIT_CONFIG for a in ("-c", c)],
               "-c", "commit.gpgSign=false", "-c", "tag.gpgSign=false", "-c", "core.attributesFile=/dev/null"]
    env.update(_author_env(author))
    r = subprocess.run([*cmd, *args], cwd=cwd, capture_output=True, text=text, env=env)
    if check and r.returncode != 0:
        err = r.stderr if text else r.stderr.decode("utf-8", "replace")
        raise PublishError(f"git {' '.join(args[:2])} failed: {err.strip()[:300]}")
    return r


def stage_dir(root: Path, pub: PublicSection) -> Path:
    """AF1: the staging clone lives under `.steward/`, reached without links, never the checkout or outside it."""
    from .fsutil import escapes_root

    if os.path.isabs(pub.staging) or pub.staging.startswith("/"):  # AF1: never an absolute spelling
        raise PublishError("[publish] staging must be a relative folder under .steward/ (for example .steward/publish)")
    rel = os.path.normpath(pub.staging)
    if escapes_root(rel) or not re.fullmatch(r"\.steward/[A-Za-z0-9_-][A-Za-z0-9._-]*(?:/[A-Za-z0-9._-]+)*", rel):
        raise PublishError("[publish] staging must be a folder under .steward/ (for example .steward/publish)")
    cur = root
    for part in Path(rel).parts:
        cur = cur / part
        if cur.is_symlink():
            raise PublishError(f"{rel} is reached through a link; refused")
    path = root / rel
    if path.resolve() in (root.resolve(), (root / ".steward").resolve()) or \
            not path.resolve().is_relative_to((root / ".steward").resolve()):
        raise PublishError(f"{rel} is not a folder of its own under .steward/")
    if (path / ".git").is_symlink() or ((path / ".git").exists() and not (path / ".git").is_dir()):
        raise PublishError(f"{rel}/.git is not a folder of its own; refused")  # AF1: metadata never elsewhere
    return path


ALLOWED_STAGE_CONFIG = re.compile(r"^(core\.(repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|"
                                  r"precomposeunicode)|remote\.origin\.(url|fetch)|branch\.[^.]+\.(remote|merge)|"
                                  r"init\.defaultbranch)=", re.I)


def _stage_config_ok(stage: Path) -> list[str]:
    """AF2: the staging repository's own configuration holds only what steward wrote (no filters, drivers, hooks,
    signing programs, URL rewrites or push URLs); anything else is named and refuses."""
    r = _git(stage, "config", "--local", "--list", check=False)
    if r.returncode != 0:  # AF2: an unreadable configuration is never an empty one
        return ["(the configuration cannot be read)"]
    return [ln.split("=", 1)[0] for ln in (r.stdout or "").splitlines() if ln and not ALLOWED_STAGE_CONFIG.match(ln)]


class Private(list):
    """The paths that are never published, with the video folders apart: `[publish] video_public` may open those."""

    video: list[str] = []


def private_paths(cfg: Any) -> list[str]:
    """AF4: every path that holds this project's private records: the fixed ones, the configured records root,
    the exchange folder and every configured term list."""
    from . import privacy as pv
    from .video import private_dirs

    out = Private(ALWAYS_PRIVATE)
    out.video = private_dirs(cfg)
    rec = getattr(getattr(cfg, "paths", None), "records", None)
    if rec:
        out.append(rec.rstrip("/") + "/**")
    out += [s.file for s in pv.sources(cfg)]
    return out


def _seen_codes(root: Path) -> set[str]:
    """1.4.0: codes of every project whose items are, or were, in exchange/: a sender that is neither a consumer nor
    a peer is as private as one that is (an item ID of one reached a public changelog in 1.3.0)."""
    text = "\n".join(p.name for p in (root / "exchange").glob("*/*.md"))
    try:
        text += "\n" + (root / "exchange" / "log.jsonl").read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    return {m.group(1) for m in re.finditer(ANY_ID.format(codes="[A-Z]{2,6}"), text)}


def private_id_re(cfg: Any, pub: PublicSection, root: Path | None = None) -> re.Pattern[str] | None:
    """Item IDs of the projects this one exchanges with (consumers, peers, and with `root` every sender its exchange
    records name) and any declared private codes. This project's own IDs are not private by this rule."""
    ex = getattr(cfg, "exchange", None)
    codes = set(pub.private_codes) | (set(ex.consumers) | set(ex.peers) if ex else set())
    if ex and root is not None:
        codes |= _seen_codes(root) - {ex.code}
    return re.compile(ANY_ID.format(codes="|".join(sorted(map(re.escape, codes))))) if codes else None


def _public(rel: str, pub: PublicSection, private: list[str]) -> bool:
    from .fsutil import glob_match
    from .video import in_dirs, is_public

    if any(glob_match(rel, p) for p in private + list(pub.exclude)):
        return False
    if in_dirs(rel, getattr(private, "video", [])) and not is_public(SimpleNamespace(publish=pub), rel):
        return False  # 1.5.0: a video's folder is private unless [publish] video_public names the file
    return any(glob_match(rel, p) for p in pub.include)


class Export(dict):
    """{path: bytes} of one export, with the paths git records as executable (AI3: each export keeps its own)."""

    def __init__(self, *a: Any, **kw: Any) -> None:
        super().__init__(*a, **kw)
        self.executable: set[str] = set()
        self.source_commit: str | None = None


# 1.7.0: the bytes that git holds, without the changes a .gitattributes asks for in a checkout (line endings, encoding, $Id$).
# `export-ignore` and `export-subst` still count. info/attributes goes before every .gitattributes.
EXACT_BYTES = "* -text !eol -ident !filter !working-tree-encoding\n"


def _exact(git_dir: Path) -> None:
    from .fsutil import safe_write

    safe_write(git_dir, "info/attributes", EXACT_BYTES.encode())


def _archive(root: Path, commit: str) -> subprocess.CompletedProcess:
    """`git archive` of a commit with exact bytes, from an empty repository that borrows the objects of `root`: the
    project's own repository is not changed."""
    import tempfile

    got = _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{commit}^{{}}", check=False)
    if got.returncode != 0:
        return got
    sha = got.stdout.strip()
    objects = _git(root, "rev-parse", "--path-format=absolute", "--git-path", "objects").stdout.rstrip("\n")
    with tempfile.TemporaryDirectory(prefix="steward-export-") as td:
        _git(Path(td), "init", "-q", "--bare", f"--object-format={'sha256' if len(sha) == 64 else 'sha1'}")
        _exact(Path(td))
        (Path(td) / "objects/info").mkdir(parents=True, exist_ok=True)
        (Path(td) / "objects/info/alternates").write_bytes(os.fsencode(objects) + b"\n")
        return _git(Path(td), "archive", "--format=tar", sha, check=False, text=False)


def export(root: Path, tag: str, pub: PublicSection, private: list[str]) -> Export:
    """{path: bytes} of the tag's public files (links and submodules are left out)."""
    r = _archive(root, tag)
    if r.returncode != 0:
        raise PublishError(f"tag {tag} cannot be exported: {(r.stderr if isinstance(r.stderr, str) else r.stderr.decode('utf-8', 'replace')).strip()[:200]}")
    out = Export()
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tf:
        for m in tf.getmembers():
            if m.isfile() and _public(m.name, pub, private):
                f = tf.extractfile(m)
                if f is not None:
                    out[m.name] = f.read()
                    if m.mode & 0o111:
                        out.executable.add(m.name)
    if not out:
        raise PublishError("nothing to publish: no file of the tag matches [publish] include")
    return out


def redact(text: str, rx: re.Pattern[str] | None = None) -> tuple[str, int]:
    """The changelog without private item IDs: `(ABC-REQ-012)` and lists of IDs become nothing; a sentence keeps its
    words. Returns (text, how many IDs were removed)."""
    rx = rx or PRIVATE_ID
    n = len(rx.findall(text))
    t = rx.sub("", text)
    t = re.sub(r"\(\s*(?:[,;:]\s*)*\)", "", t)                    # empty brackets left behind
    t = re.sub(r"(?:,\s*){2,}", ", ", t)
    t = re.sub(r"\(\s*,\s*", "(", t)
    t = re.sub(r",\s*\)", ")", t)
    t = re.sub(r"[ \t]+([,.;:])", r"\1", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    return t, n


def scan_export(root: Path, cfg: Any, files: dict[str, bytes], pub: PublicSection, lists: Any = None) -> list[str]:
    """Findings that refuse the publish (AF4, AF12): term lists read without links (an unusable list refuses), hits
    in file names and contents (no line waiver), local paths, private item IDs, and binary files that `[publish]
    binary` does not allow (they cannot be scanned). A finding names the file and line, never the private value."""
    from . import privacy as pv
    from .fsutil import glob_match
    from .records import read_rel
    from .video import PrivateFiles, is_public, is_record, linked_dirs

    lists = lists if lists is not None else pv.load(root, cfg, read=lambda rel: read_rel(root, rel))
    broken = [s.name for s in lists if s.state in ("missing", "unreadable") or s.errors]
    if broken:
        return [f"term list(s) {', '.join(broken)} cannot be used, so the export cannot be scanned"]
    terms = [t for s in lists for t in s.terms]
    ids = private_id_re(cfg, pub, root)
    out = [f"[video.{n}]: its folder is a link, so the files in it cannot be kept private; name the real folder"
           for n in linked_dirs(root, cfg)]
    private = PrivateFiles(root, cfg)
    for rel, data in sorted(files.items()):
        if private.copy_of(len(data), lambda: hashlib.sha256(data).hexdigest()):  # its name stays out of the message
            out.append(f"{rel}: a copy of a file from a private video folder; remove it, or name the original in [publish] video_public")
            continue
        hits, _ = pv.scan_text(rel, terms, False, honour_marker=False, controlled_access=True)
        if any(h["kind"] == "controlled_access" for h in hits):
            out.append("(a file whose path holds a controlled-access accession)")
            continue
        if hits or (ids and ids.search(rel)):  # AF4: no part of the private path is printed
            out.append("(a file whose path holds a private term or item ID)")
            continue
        if is_record(rel, data) and not is_public(cfg, rel):  # 1.5.0: outside every configured video folder
            out.append(f"{rel}: a video record; keep it in its video's folder, or name it in [publish] video_public")
            continue
        try:
            opaque = b"\x00" in data or (data.decode("utf-8") is None)
        except UnicodeDecodeError:
            opaque = True  # not text: it cannot be scanned either
        if opaque:
            if not any(glob_match(rel, g) for g in pub.binary):
                out.append(f"{rel}: a binary file cannot be scanned; allow its kind in [publish] binary or exclude it")
            continue
        text = data.decode("utf-8", errors="replace")
        hits, _ = pv.scan_text(text, terms, True, honour_marker=False, controlled_access=True)
        for h in hits[:3]:
            what = f"term list {h['term'].label}" if h["kind"] == "term" else pv.hit_label(h)
            out.append(f"{rel}:{h['line']}: {what}")
        if ids:
            for n, line in enumerate(text.splitlines(), start=1):
                if ids.search(line):
                    out.append(f"{rel}:{n}: a private item ID")
                    break
    return out


def _blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _tree_matches(stage: Path, ref: str, files: dict[str, bytes]) -> bool:
    """AF2, AF3: the staged commit holds exactly the scanned paths and bytes."""
    r = _git(stage, "ls-tree", "-r", "-z", ref, check=False, text=False)
    if r.returncode != 0:
        return False
    got = {}
    for rec in r.stdout.split(b"\0"):
        if rec:
            meta, _, name = rec.partition(b"\t")
            mode, _, sha = meta.split()
            got[name.decode("utf-8", "surrogateescape")] = (mode.decode(), sha.decode())
    exe = getattr(files, "executable", set())
    return got == {rel: ("100755" if rel in exe else "100644", _blob_sha(d)) for rel, d in files.items()}


def build(root: Path, cfg: Any, tag: str) -> tuple[Export, int, list[str]]:
    """(files, private IDs removed, findings): the tag's public export, redacted and scanned, with the licence gate
    run on that export at public strictness (AF5)."""
    if _git(root, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}", check=False).returncode != 0:
        raise PublishError(f"no tag {tag}")
    sha = resolve_commit(root, f"refs/tags/{tag}")
    files, removed, findings = _build(root, cfg, sha)
    files.source_commit = sha
    return files, removed, findings


def resolve_commit(root: Path, ref: str) -> str:
    """1.3 (PLAN_v1.3.0_sprints §4.1): the full commit ID a ref names; options and odd names are refused."""
    if not ref or ref.startswith("-") or any(c.isspace() for c in ref):
        raise PublishError(f"not a commit reference: {ref!r}")
    r = _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False)
    sha = (r.stdout or "").strip()
    if r.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}([0-9a-f]{24})?", sha):
        raise PublishError(f"no commit {ref}")
    return sha


def build_commit(root: Path, cfg: Any, ref: str) -> tuple[str, dict[str, bytes], int, list[str]]:
    """(commit, files, private IDs removed, findings): any commit's public export, through the same redaction, scans
    and licence gate as a release tag (for the CI preview; nothing is tagged)."""
    sha = resolve_commit(root, ref)
    return (sha, *_build(root, cfg, sha))


def _build(root: Path, cfg: Any, tag: str) -> tuple[Export, int, list[str]]:
    pub = settings(cfg)
    files = export(root, tag, pub, private_paths(cfg))
    removed = 0
    if pub.redact_ids and pub.changelog in files:
        t, removed = redact(files[pub.changelog].decode("utf-8", errors="replace"), private_id_re(cfg, pub, root) or PRIVATE_ID)
        files[pub.changelog] = t.encode("utf-8")
    from . import privacy as pv
    from .records import read_rel

    lists = pv.load(root, cfg, read=lambda rel: read_rel(root, rel))  # AK3: read once, used by both scans
    findings = scan_export(root, cfg, files, pub, lists)
    if findings:  # AF4: the licence gate names files; it runs once nothing private is left to name
        return files, removed, findings + ["licence: not checked until the privacy findings are fixed"]
    lcfg = cfg
    listed = _git(root, "ls-tree", "--name-only", tag, "--", "steward.toml", check=False)
    if listed.returncode != 0:  # AJ1: absence is established, never assumed from a failed read
        return files, removed, ["licence: the tag's steward.toml cannot be listed, so its [licence] cannot be checked"]
    if listed.stdout.strip():  # AF5: the tag's own [licence] decides, whether or not steward.toml is published
        shown = _git(root, "show", f"{tag}:steward.toml", check=False, text=False)
        try:
            from .models import LicenceSection

            if shown.returncode != 0:
                raise ValueError("unreadable")
            doc = tomllib.loads(shown.stdout.decode("utf-8"))
            sec = doc.get("licence")
            if sec is not None:
                if not isinstance(sec, dict):
                    raise ValueError("not a table")
                lcfg = cfg.model_copy(update={"licence": LicenceSection.model_validate(sec)})
        except Exception:  # noqa: BLE001
            return files, removed, ["licence: the tag's steward.toml or its [licence] table cannot be read"]
    if getattr(lcfg, "licence", None) is not None:
        from .licence import release_findings

        found = [f"licence: {f}" for f in release_findings(root, lcfg, files)]  # AF5: the export itself
        findings += _screen(root, lists, cfg, pub, found)  # AJ2: a path from the tag's configuration is screened too
    return files, removed, findings


def _screen(root: Path, lists: Any, cfg: Any, pub: PublicSection, lines: list[str]) -> list[str]:
    """Findings with every line that names a private term, a local path or a private item ID withheld (AJ2), by the
    term lists the export scan used (AK3)."""
    from . import privacy as pv

    if any(s.state in ("missing", "unreadable") or s.errors for s in lists):
        return ["licence: findings withheld: a term list cannot be used to screen them"] if lines else []
    terms = [t for s in lists for t in s.terms]
    ids = private_id_re(cfg, pub, root)
    out = []
    for ln in lines:
        hits, _ = pv.scan_text(ln, terms, True, honour_marker=False, controlled_access=True)
        if any(h["kind"] == "controlled_access" for h in hits):
            out.append("licence: a finding that names a controlled-access accession (withheld)")
            continue
        out.append("licence: a finding that names a private term, local path or item ID (withheld)"
                   if hits or (ids and ids.search(ln)) else ln)
    return out


def export_digest(files: dict[str, bytes]) -> str:
    """Hash the exported paths, executable modes and bytes in a stable order."""
    executable = getattr(files, "executable", set())
    entries = [(rel, rel in executable, hashlib.sha256(data).hexdigest()) for rel, data in sorted(files.items())]
    return "sha256:" + hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode("ascii")).hexdigest()


def publish(root: Path, cfg: Any, tag: str, push: bool = False, dry_run: bool = False, *,
            confirm: Callable[[str, PublicSection, Export], None] | None = None) -> dict[str, Any]:
    """Scan the export and build the public commit. Confirm a push against that same export before staging."""
    pub = settings(cfg)
    if pub.mode != "mirror":
        raise PublishError("[publish] mode is open: development itself is public; publish by pushing the tag")
    if not pub.remote:
        raise PublishError("[publish] remote is not set")
    if not pub.author:
        raise PublishError("[publish] author is not set (the public identity, e.g. a no-reply address)")
    stage_dir(root, pub)
    files, removed, findings = build(root, cfg, tag)  # always: also before a push of a commit built earlier (AF3)
    summary: dict[str, Any] = {"tag": tag, "files": len(files), "ids_removed": removed, "findings": findings,
                               "remote": pub.remote, "branch": pub.branch, "pushed": False}
    if findings or dry_run:
        return summary
    with one_at_a_time(root):
        if push:
            if confirm is None:
                raise PublishError("a push requires release authorization")
            confirm(export_digest(files), pub, files)
            if resolve_commit(root, f"refs/tags/{tag}") != files.source_commit:
                raise RefusedBeforeEffect("release tag moved after clearance; prepare a fresh plan")
        summary["commit"] = _publish_scanned(root, pub, tag, files, push)
    summary["pushed"] = push
    return summary


@contextlib.contextmanager
def one_at_a_time(root: Path) -> Iterator[None]:
    """1.7.0: one publication per project, from the checks before the signature is used to the end of the push. Two at once
    would change the branch, origin or files of the same staging clone under each other."""
    from .fsutil import owner_lock, release_owner_lock

    lock = owner_lock(root, "publish")
    if lock is None:
        raise PublishError("another publication of this project is running, or .steward/owners cannot be written; nothing "
                           "was done, run again when it is finished")
    try:
        yield
    finally:
        release_owner_lock(root, "publish", lock)


def _open_stage(root: Path, pub: PublicSection) -> Path:
    """The staging clone, made when it is missing, and checked. It is never removed here: another run may be using it. One
    that holds no commit yet follows a changed [publish] remote and branch, so a refused first push leaves nothing to clean up."""
    if (pub.remote or "") != (pub.remote or "").strip():
        raise PublishError("[publish] remote starts or ends with a space")
    # 1.7.0: before anything is made, so a wrong name leaves no half-made clone. HEAD and a leading dash are valid refs but
    # not usable branch names.
    if pub.branch == "HEAD" or pub.branch.startswith("-") or \
            _git(root, "check-ref-format", f"refs/heads/{pub.branch}", check=False).returncode != 0:
        raise PublishError(f"[publish] branch {pub.branch!r} is not a valid branch name")
    stage = stage_dir(root, pub)
    if not (stage / ".git").is_dir():  # AF6: created locally; the network is used only by --push
        if stage.exists():
            raise PublishError(f"{pub.staging} exists and is not a staging clone; remove it first")
        stage.mkdir(parents=True)
        _git(stage, "init", "-q", "-b", pub.branch)
        _git(stage, "remote", "add", "origin", pub.remote)
    _own_git_folder(stage, pub)
    bad_cfg = _stage_config_ok(stage)
    if bad_cfg:
        raise PublishError(f"the staging clone's configuration has settings steward did not write: {', '.join(bad_cfg)}")
    refs = _git(stage, "for-each-ref", "--format=%(refname)", check=False)
    born = _git(stage, "rev-parse", "--verify", "--quiet", "HEAD", check=False).returncode == 0
    empty = refs.returncode == 0 and not refs.stdout.strip() and not born
    if empty and _current(stage) != pub.branch:
        _git(stage, "symbolic-ref", "HEAD", f"refs/heads/{pub.branch}")
    if (_git(stage, "config", "--get", "remote.origin.url", check=False).stdout or "").strip() != pub.remote:
        if not empty:
            raise PublishError("the staging clone's origin is not [publish] remote; remove .steward staging and publish again")
        _git(stage, "remote", "remove", "origin", check=False)
        _git(stage, "remote", "add", "origin", pub.remote)
    _branch_is_built(stage, pub.branch)  # AF3: on every path, before anything is built or sent
    return stage


def _own_git_folder(stage: Path, pub: PublicSection) -> None:
    """1.7.0: with a damaged `.git` git goes up and works in the project's own repository. Refuse before that."""
    got = _git(stage, "rev-parse", "--absolute-git-dir", check=False)
    if got.returncode != 0 or os.path.realpath(got.stdout.rstrip("\n")) != os.path.realpath(stage / ".git"):
        raise PublishError(f"{pub.staging} is not a complete staging clone; remove it and run again")


def _publish_scanned(root: Path, pub: PublicSection, tag: str, files: dict[str, bytes], push: bool) -> str:
    """Stage the already scanned export. A caller sending it must first obtain release authority."""
    sent: dict[str, bool] = {}
    try:
        return _staged_and_sent(root, pub, tag, files, push, sent)
    except PublishError as e:
        if push and not sent:  # 1.7.0: no push was tried, so the outcome is known
            raise RefusedBeforeEffect(str(e)) from e
        raise


def _staged_and_sent(root: Path, pub: PublicSection, tag: str, files: dict[str, bytes], push: bool, sent: dict[str, bool]) -> str:
    stage = _open_stage(root, pub)
    snap = _refs(stage)  # AK1, AL1: before anything, remote-tracking refs and HEAD included
    try:
        remote_tip = _remote_state(stage, pub, tag) if push else None  # AI1: known before any local ref changes
        _stage_and_send(stage, pub, tag, files, push, remote_tip, sent)
    except BaseException as e:
        if not sent.get("sent"):  # AL1: once the release is public, its local commit and tag are kept
            bad = _restore_refs(stage, snap)  # AK1: a refusal or failure leaves the staging refs as they were
            if bad:
                raise PublishError(f"{e}; and the staging refs could not be restored ({', '.join(bad[:3])}): remove "
                                   f"{pub.staging} and publish again") from e
        raise
    return _git(stage, "rev-parse", "--short", f"{tag}^{{commit}}").stdout.strip()  # AJ3: what was sent


def _refs(stage: Path) -> tuple[dict[str, str], str, str]:
    """(every ref, HEAD's branch or "", HEAD's commit when detached or "")."""
    r = _git(stage, "for-each-ref", "--format=%(objectname) %(refname)", "refs/heads", "refs/tags", "refs/steward",
             "refs/remotes")
    head = (_git(stage, "symbolic-ref", "-q", "HEAD", check=False).stdout or "").strip()
    detached = "" if head else (_git(stage, "rev-parse", "--verify", "--quiet", "HEAD", check=False).stdout or "").strip()
    return dict(reversed(ln.split(" ", 1)) for ln in r.stdout.splitlines() if ln), head, detached


def _restore_refs(stage: Path, snap: tuple[dict[str, str], str, str]) -> list[str]:
    """Put every ref back; the refs that could not be restored (AL1: errors are reported, never ignored)."""
    before, head, detached = snap
    now = _refs(stage)[0]
    bad = []
    for ref in now:
        if ref not in before and _git(stage, "update-ref", "-d", ref, check=False).returncode != 0:
            bad.append(ref)
    for ref, sha in before.items():
        if now.get(ref) != sha and _git(stage, "update-ref", ref, sha, check=False).returncode != 0:
            bad.append(ref)
    if head and _git(stage, "symbolic-ref", "HEAD", head, check=False).returncode != 0:
        bad.append("HEAD")
    if detached and _git(stage, "update-ref", "--no-deref", "HEAD", detached, check=False).returncode != 0:
        bad.append("HEAD")
    return bad


def _stage_and_send(stage: Path, pub: PublicSection, tag: str, files: "Export", push: bool, remote_tip: str | None,
                    sent: dict[str, bool]) -> None:
    _exact(stage / ".git")
    have = _git(stage, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}", check=False).returncode == 0
    if have:
        if not _tree_matches(stage, tag, files):
            raise PublishError(f"{tag} in the staging clone differs from the tag's scanned export; remove that tag there")
    else:
        has_head = _git(stage, "rev-parse", "--verify", "--quiet", "HEAD", check=False).returncode == 0
        _git(stage, "checkout", "-q", *(["-B", pub.branch] if has_head else ["--orphan", pub.branch]))
        _git(stage, "rm", "-rq", "--cached", "--ignore-unmatch", ".")
        for p in sorted(stage.iterdir()):
            if p.name != ".git":
                shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
        for rel, data in files.items():
            dest = stage / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            dest.chmod(0o755 if rel in files.executable else 0o644)
        _git(stage, "add", "-A", "-f")
        msg = f"Release {tag}\n\nPublished by steward from the release tag; development history is kept privately."
        if has_head and _git(stage, "diff", "--cached", "--quiet", check=False).returncode == 0:
            raise PublishError("the export is identical to the last public commit; nothing to publish")
        _git(stage, "commit", "-q", "-m", msg, author=pub.author)
        if not _tree_matches(stage, "HEAD", files):  # AF2: what is committed is what was scanned
            raise PublishError("the staged commit differs from the scanned export; nothing published")
        _git(stage, "tag", "-a", tag, "-m", f"{tag} (public release)", author=pub.author)
    if push:
        _push(stage, pub, tag, remote_tip, sent)


def _built(stage: Path) -> set[str]:
    return set(_git(stage, "rev-list", "--no-walk", "--tags", check=False).stdout.split()) | \
        set(_git(stage, "for-each-ref", "--format=%(objectname)", "refs/steward/pushed/", check=False).stdout.split())


def _branch_is_built(stage: Path, default: str = "main") -> None:
    """AF3: the staging branch tip is a release commit steward built or sent, and so is every commit below it."""
    born = _git(stage, "rev-parse", "--verify", "--quiet", "HEAD", check=False).returncode == 0
    listed = _git(stage, "for-each-ref", "--format=%(refname)", "refs/heads/", check=False)
    if listed.returncode != 0:  # AF3: branches that cannot be listed cannot be audited
        raise PublishError("the staging clone's branches cannot be listed; remove .steward staging and publish again")
    heads = (["HEAD"] if born else []) + listed.stdout.split()
    if not heads:  # AF3: an unborn HEAD still has its other branches checked
        return
    built = _built(stage)
    branch = _current(stage) or default
    history = _git(stage, "rev-list", *heads).stdout.split()  # AF3: every local branch, not only the checked-out one
    remote = _git(stage, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/HEAD", check=False).stdout.strip()
    public = set(_git(stage, "rev-list", f"refs/remotes/origin/{branch}", check=False).stdout.split())
    if any(c not in built and c not in public for c in history) or (remote and remote not in public):
        raise PublishError("the staging branch holds commits steward did not build; remove .steward staging and publish again")


def _current(stage: Path) -> str:
    """The branch that is checked out; "" when none is (a detached HEAD)."""
    return (_git(stage, "symbolic-ref", "--short", "HEAD", check=False).stdout or "").strip()


def _setting(stage: Path, *args: str) -> str:
    """What `git config` answers for a network call in `stage`; "" when nothing is set (git's exit code 1)."""
    r = _git(stage, "config", *args, check=False, text=False, network=True)
    if r.returncode not in (0, 1):
        raise PublishError("the effective push destination is not certain: your git configuration cannot be read "
                           f"({r.stderr.decode('utf-8', 'replace').strip()[:200]})")
    return r.stdout.decode("utf-8", "replace")


def _resolve_host(entry: str) -> str:
    """The host of one `http.curloptResolve` entry: [+|-]HOST:PORT[:ADDRESS]."""
    text = entry.strip().lstrip("+-")
    host = text[1:].partition("]")[0] if text.startswith("[") else text.partition(":")[0]
    return host.rstrip(".").lower()


def _check_connection(stage: Path, remote: str) -> None:
    """The host of an http(s) remote is the host that answers: no address given for it by hand, and its certificate is
    checked. Only what git applies to this remote counts; settings for another host do not stop a push (1.6.1)."""
    url = re.sub(r"^https?::(?=https?://)", "", remote, flags=re.I)  # git's own spelling of a transport
    try:
        parts = urlsplit(url)
        host = unquote(parts.hostname or "").rstrip(".").lower()
    except ValueError:
        host = ""
    if not host:
        raise PublishError("[publish] remote is not a web address git can use")
    # one address can be written in several ways, so for these hosts any entry stops the push
    many_spellings = not host.isascii() or ":" in host or bool(re.fullmatch(r"(0x[0-9a-f]*|\d+)(\.(0x[0-9a-f]*|\d+))*", host))
    odd = set()
    if parts.scheme.lower() == "https":
        if "GIT_SSL_NO_VERIFY" in os.environ:  # git reads any value, also 0 and an empty one, as off
            odd.add("GIT_SSL_NO_VERIFY")
        if _setting(stage, "--bool", "--get-urlmatch", "http.sslVerify", url).strip() == "false":
            odd.add("http.sslVerify")
    # git may use several values, and shows only the last one for an address: read them all, for whichever address
    for row in _setting(stage, "--null", "--get-regexp", r"^http\.(.*\.)?curloptresolve$").split("\0"):
        key, _, value = row.partition("\n")
        if value.strip() and (_resolve_host(value) in ("*", "", host) or many_spellings):
            odd.add(key)
    if odd:
        raise PublishError(f"the effective push destination is not certain: {', '.join(sorted(odd))} is set")


def _check_destination(stage: Path, pub: PublicSection) -> None:
    """Every push URL of `origin`, after the user's rewrites (insteadOf, pushurl), must be the configured remote, and no
    other setting of `origin`, from any configuration, may reach git: `vcs`, `receivepack` and `mirror` also change where
    or what a push sends."""
    keys = _setting(stage, "--name-only", "--get-regexp", r"^remote\.origin\.")
    if odd := sorted({k for k in keys.split("\n") if k} - {"remote.origin.url", "remote.origin.fetch"}):
        raise PublishError(f"the effective push destination is not certain: your git configuration sets {', '.join(odd)}")
    if re.match(r"https?:", pub.remote or "", re.I):
        _check_connection(stage, pub.remote or "")
    urls = _git(stage, "remote", "get-url", "--push", "--all", "origin", check=False, text=False, network=True)
    eff = urls.stdout.decode("utf-8", "replace").split("\n")
    if [u for u in eff if u] != [pub.remote]:
        raise PublishError("the effective push destination is not [publish] remote (a URL rewrite or push URL?)")


def _remote_state(stage: Path, pub: PublicSection, tag: str) -> str | None:
    """The public branch tip (None when the branch does not exist yet), after checking the destination and that `tag`
    is neither public already nor older than a public release. No evidence is never read as none (AI1)."""
    bad_cfg = _stage_config_ok(stage)
    if bad_cfg:
        raise PublishError(f"the staging clone's configuration has settings steward did not write: {', '.join(bad_cfg)}")
    _check_destination(stage, pub)
    tip = _advertised(stage, pub)  # AL2: read before and after the tag listing, which then describes this tip
    listed = _git(stage, "ls-remote", "--tags", "--refs", "origin", check=False, network=True)
    if listed.returncode != 0:
        raise PublishError("the public repository's tags cannot be listed; nothing pushed")
    refs = [ln.split("\t", 1)[1] for ln in (listed.stdout or "").splitlines() if "\t" in ln]
    public_tags = [r[len("refs/tags/"):] for r in refs if r.startswith("refs/tags/")]  # AM3: the whole name
    if tag in public_tags:
        raise PublishError(f"{tag} is already public; nothing pushed")
    try:  # AG1, AK2: only semantic versions are ordered; any other public tag stops the push
        mine = semver_key(tag)
        newer = [t for t in public_tags if semver_key(t) >= mine]
    except ValueError as e:
        raise PublishError(f"{e}; release order cannot be checked, nothing pushed") from None
    if newer:  # never older contents over a newer public release
        raise PublishError(f"a newer release is already public ({max(newer, key=semver_key)}); {tag} is not pushed")
    if tip is None:
        if _advertised(stage, pub) is not None:
            raise PublishError(f"the public branch {pub.branch} appeared while it was checked; nothing pushed (run again)")
        return None
    fetched = _git(stage, "fetch", "-q", "origin", pub.branch, check=False, network=True)
    if fetched.returncode != 0:  # the public branch exists: its tip must be fetched, or nothing is sent
        raise PublishError(f"the public branch {pub.branch} cannot be fetched; nothing pushed")
    got = _git(stage, "rev-parse", "FETCH_HEAD").stdout.strip()
    # AL2: the tags were listed while the branch stood at `tip`, and it still does; a release published meanwhile
    # moves the branch, and a branch that moves after this makes the push a non-fast-forward, which is rejected
    if got != tip or _advertised(stage, pub) != tip:
        raise PublishError(f"the public branch {pub.branch} moved while it was checked; nothing pushed (run again)")
    return tip


def _advertised(stage: Path, pub: PublicSection) -> str | None:
    heads = _git(stage, "ls-remote", "--heads", "origin", f"refs/heads/{pub.branch}", check=False, network=True)
    if heads.returncode != 0:
        raise PublishError("the public repository's branches cannot be listed; nothing pushed")
    line = (heads.stdout or "").split()
    return line[0] if line else None


def _push(stage: Path, pub: PublicSection, tag: str, remote_tip: str | None, sent: dict[str, bool]) -> None:
    """AF3, AG1: send exactly one new commit, the tag's tree on top of the public tip, and the tag, atomically, to the
    configured remote only. A release older than the public tip, or already public, is refused. `remote_tip` is the
    one lookup made before staging (AK1); a remote that moved since rejects the non-forced push."""
    commit = _git(stage, "rev-parse", f"{tag}^{{commit}}").stdout.strip()
    if remote_tip and remote_tip == commit:  # AH1: the branch already holds it; send the missing tag alone
        # AM2: with the branch at the same commit in one atomic push: a branch that moved since the check makes the
        # branch update a non-fast-forward, which is rejected, and the tag with it
        _check_destination(stage, pub)
        sent["tried"] = True
        _git(stage, "push", "-q", "--atomic", f"--force-with-lease=refs/heads/{pub.branch}:{remote_tip}", "origin",
             f"{commit}:refs/heads/{pub.branch}", f"refs/tags/{tag}", network=True)
        sent["sent"] = True
        _record_sent(stage, pub, tag, commit, branch=False)
        return
    if remote_tip:
        if _git(stage, "merge-base", "--is-ancestor", commit, remote_tip, check=False).returncode == 0:
            raise PublishError(f"{tag} is older than the public branch; nothing pushed")
        parents = _git(stage, "rev-list", "--parents", "-n", "1", commit).stdout.split()[1:]
        if parents != [remote_tip]:  # exactly one new commit: the tag's tree on the public tip
            tree = _git(stage, "rev-parse", f"{commit}^{{tree}}").stdout.strip()
            msg = _git(stage, "log", "-1", "--format=%B", commit).stdout
            author = _git(stage, "log", "-1", "--format=%an <%ae>", commit).stdout.strip()
            commit = _git(stage, "commit-tree", tree, "-p", remote_tip, "-m", msg, author=author).stdout.strip()
            _git(stage, "tag", "-d", tag)
            _git(stage, "tag", "-a", tag, "-m", f"{tag} (public release)", commit, author=author)
    elif _git(stage, "rev-list", "--parents", "-n", "1", commit).stdout.split()[1:]:
        # AF3: the first publication sends one commit with no parent: the scanned tree alone, no earlier history
        tree = _git(stage, "rev-parse", f"{commit}^{{tree}}").stdout.strip()
        msg = _git(stage, "log", "-1", "--format=%B", commit).stdout
        author = _git(stage, "log", "-1", "--format=%an <%ae>", commit).stdout.strip()
        commit = _git(stage, "commit-tree", tree, "-m", msg, author=author).stdout.strip()
        _git(stage, "tag", "-d", tag)
        _git(stage, "tag", "-a", tag, "-m", f"{tag} (public release)", commit, author=author)
    _git(stage, "branch", "-f", pub.branch, commit) if _git(stage, "symbolic-ref", "--short", "HEAD",
                                                              check=False).stdout.strip() != pub.branch else \
        _git(stage, "reset", "-q", "--soft", commit)
    # AG1: both refs, or neither. AM2: only while the public branch is exactly the tip that was checked (the lease
    # never forces anything: the commit always descends from that tip, or the branch must not exist yet)
    _check_destination(stage, pub)  # 1.6.1: again, on the branch that is checked out now (`includeIf "onbranch:…"`)
    sent["tried"] = True
    _git(stage, "push", "-q", "--atomic", f"--force-with-lease=refs/heads/{pub.branch}:{remote_tip or ''}", "origin",
         f"{commit}:refs/heads/{pub.branch}", f"refs/tags/{tag}", network=True)
    sent["sent"] = True
    _record_sent(stage, pub, tag, commit, branch=True)


def _record_sent(stage: Path, pub: PublicSection, tag: str, commit: str, branch: bool) -> None:
    """AG2, AL1: the local record that `tag` was sent. A failure here never undoes the publication: it says so, and
    the next `release publish TAG --push` (the tag is then public) or `release status` shows the state."""
    try:
        if branch:
            _git(stage, "update-ref", f"refs/remotes/origin/{pub.branch}", commit)
        _git(stage, "update-ref", f"refs/steward/pushed/{tag}", commit)
    except (PublishError, OSError, subprocess.SubprocessError) as e:
        raise PublishError(f"{tag} is public, but its local record could not be written ({e}); run: git -C "
                           f"{shlex.quote(str(stage))} update-ref refs/steward/pushed/{tag} {commit}") from None  # AM4


def status(root: Path, cfg: Any) -> dict[str, Any]:
    """The last public release, the development tags not yet published; local refs only, no network (AF6)."""
    pub = settings(cfg)
    stage = stage_dir(root, pub)
    dev = sorted((t for t in _git(root, "tag", "--list", "v*").stdout.split()), key=_vkey)
    has = (stage / ".git").is_dir()
    published = sorted(_git(stage, "tag", "--list", "v*").stdout.split(), key=_vkey) if has else []
    last = published[-1] if published else None
    newer = [t for t in dev if last is None or _vkey(t) > _vkey(last)]
    sent = set(_git(stage, "for-each-ref", "--format=%(refname:lstrip=3)", "refs/steward/pushed/").stdout.split()) if has else set()
    pushed = (last in sent) if has and last else None  # AG2: only what steward recorded as sent
    newer = [t for t in dev if t not in sent]  # AG2: every development tag steward has not recorded as sent
    return {"mode": pub.mode, "remote": pub.remote, "last_public": last, "last_public_pushed": pushed,
            "unpublished": newer, "staging": pub.staging if has else None}


SEMVER = re.compile(r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
                    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$")


def semver_key(t: str) -> tuple:
    """AK2: the precedence of a semantic version tag (v1.2.3, v1.2.3-rc.1, v1.2.3+build); build metadata is ignored
    and a pre-release sorts before its release, identifiers compared as SemVer 2.0.0 says. ValueError otherwise."""
    m = SEMVER.match(t)
    if not m:
        raise ValueError(f"{t} is not a semantic version tag (vMAJOR.MINOR.PATCH[-pre][+build])")
    pre = m.group(4)
    if not t.isascii() or (pre and any(x.isdigit() and len(x) > 1 and x[0] == "0" for x in pre.split("."))):
        raise ValueError(f"{t} is not a semantic version tag (non-ASCII digits, or a pre-release number with a leading zero)")
    ids = tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in pre.split(".")) if pre else ()
    return (int(m[1]), int(m[2]), int(m[3]), 0 if pre else 1, ids)


def _vkey(t: str) -> tuple:
    """A sort key for listing tags that never raises: semantic versions in precedence order, after any other tag."""
    try:
        return (1, semver_key(t))
    except ValueError:
        return (0, (t,))


# ---------------------------------------------------------------- setup (A or B)
def setup_text(mode: str, remote: str | None, author: str | None) -> str:
    lines = ["", "[publish]                        # 0.19.0: how released versions are published (steward release setup)",
             f'mode = "{mode}"                    # mirror: one clean commit per release in a public repository; open: development in public']
    if remote:
        lines.append(f'remote = "{remote}"')
    if author:
        lines.append(f'author = "{author}"')
    lines += ['# include = ["**/*"]              # the public paths; development/ and exchange/ are never published',
              '# exclude = []', '# binary = ["**/*.png", "**/*.pdf"]   # binary kinds allowed (they cannot be scanned)', ""]
    return "\n".join(lines)


def open_plan(root: Path, cfg: Any) -> dict[str, Any]:
    """Model B, as a plan only: what moves to a private records repository, and what in the history is not
    public-safe. It reads author addresses and whole commit messages (subjects and bodies); file contents in the
    history are not read, and the plan says so (AF16)."""
    from . import privacy as pv
    from .records import read_rel

    lists = [s for s in pv.load(root, cfg, read=lambda rel: read_rel(root, rel)) if s.state == "ok"]
    terms = [t for s in lists for t in s.terms]
    log = _git(root, "log", "--all", "--name-only", "--diff-merges=first-parent",
               "--format=%x1e%H%x1f%ae%x1f%B%x1f", check=False).stdout.split("\x1e")  # AH3: merges' paths too
    authors, risky = set(), []
    for rec in log:
        parts = rec.strip("\n").split("\x1f")
        if len(parts) < 4:
            continue
        authors.add(parts[1])
        scanned = parts[2] + "\n" + parts[3]  # the whole message and the paths the commit changed
        hits, _ = pv.scan_text(scanned, terms, True, honour_marker=False, controlled_access=True)
        if hits or PRIVATE_ID.search(scanned):
            risky.append(parts[0][:12])
    moved = [p for p in ("development", "exchange") if (root / p).is_dir()]
    return {"move_to_records": moved, "authors": sorted(authors), "commits_with_private_content": len(risky),
            "examples": risky[:10],
            "coverage": "scanned: whole commit messages and the paths each commit changed (a merge against its first "
                        "parent); listed, not scanned: author "
                        "addresses; not read: file contents in the history (inspect them, e.g. git log -p, before a rewrite)",
            "options": ["start a fresh public history at the next release (simplest, nothing private carried over)",
                        "rewrite the history (only with a signed approval; every clone must be replaced)"]}


# ---------------------------------------------------------------- install channels (STW-019)
def channel_command(ch: Channel, which: str, tag: str | None) -> list[str]:
    src = ch.stable if which == "stable" else ch.dev
    spec = f"{ch.name} @ {src}" + (f"@{tag}" if tag else "")
    return installer_command(ch.installer, spec)


def installer_command(installer: str, spec: str, *, python: str = "python") -> list[str]:
    """The install command for `spec`. W12 F4: a repository's files never steer it. `uv --no-config` reads no
    uv.toml or pyproject.toml [tool.uv] (index, find-links, overrides); `python -P` does not put the working
    directory on sys.path, so a planted pip.py is not imported. `-P` rather than `-I`: `-I` also drops the user
    site-packages, which changes where pip installs for a `pip install --user` setup. Run it with `run_installer`."""
    return {"uv-tool": ["uv", "tool", "install", "--no-config", "--force", spec],
            "pipx": ["pipx", "install", "--force", spec],
            "pip": [python, "-P", "-m", "pip", "install", "--force-reinstall", spec]}[installer]


def run_installer(argv: list[str], run: Any = None) -> subprocess.CompletedProcess:
    """Run an installer in the foreground with its working directory in a fresh, empty temporary directory, outside
    every repository (W12 F4): no file of the project the command was started from is found as configuration or as a
    module. Raises OSError when the installer cannot start."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="steward-install-") as empty:
        return (run or subprocess.run)(argv, cwd=empty)


STATE = ".steward/channels.json"


def channel_state(root: Path) -> dict[str, Any]:
    p = root / STATE
    try:
        return json.loads(p.read_text()) if p.is_file() and not p.is_symlink() else {}
    except (OSError, ValueError):
        return {}


def record_channel(root: Path, name: str, which: str, tag: str | None) -> None:
    from .fsutil import safe_write

    st = channel_state(root)
    st[name] = {"channel": which, "tag": tag, "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    safe_write(root, STATE, (json.dumps(st, indent=2, sort_keys=True) + "\n").encode())


def load_toml(root: Path) -> dict[str, Any]:
    return tomllib.loads((root / "steward.toml").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- CI preview (1.3, PLAN_v1.3.0_sprints §4.1)
PREVIEW_BRANCH = "ci-preview"
# a forced push there would replace a website or a branch people build from (1.6.0 review)
NEVER_PREVIEW = frozenset({"main", "master", "trunk", "develop", "stable", "release", "production", "gh-pages", "pages", "site", "www"})


def check_preview_branch(branch: str, pub: PublicSection) -> None:
    """A preview goes to a plain non-release branch only: never the public release branch, main or master, never a
    tag-like or ref-like name."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,60}", branch or "") or ".." in branch or branch.endswith(".lock"):
        raise PublishError(f"preview branch {branch!r} refused: use a plain name such as {PREVIEW_BRANCH}")
    if branch == pub.branch or branch in NEVER_PREVIEW or re.match(r"v?\d", branch):
        raise PublishError(f"preview branch {branch!r} refused: it is a release or website branch, or looks like a version")


def check_release(root: Path, pub: PublicSection, tag: str, files: Export) -> None:
    """1.7.0: everything that can be known without the network, before a clearance is consumed: the destination, the
    version, and the release itself. The commit and tag are built once in the staging clone and its refs put back."""
    try:
        semver_key(tag)
    except ValueError as e:
        raise PublishError(f"{e}; release order cannot be checked, nothing pushed") from None
    check_destination(root, pub)
    stage = stage_dir(root, pub)
    snap = _refs(stage)
    try:
        _stage_and_send(stage, pub, tag, files, False, None, {})
    except OSError as e:
        raise PublishError(f"the staging clone cannot be used ({e})") from None
    finally:
        bad = _restore_refs(stage, snap)
    if bad:
        raise PublishError(f"the staging refs could not be restored ({', '.join(bad[:3])}): remove {pub.staging} and publish again")


def check_destination(root: Path, pub: PublicSection) -> None:
    """The checks of a release push that need no network, made before a clearance is consumed. They run in the real
    staging clone and on the branch of the push, because git can apply a setting to one folder or branch only (`includeIf`)."""
    try:
        stage = _open_stage(root, pub)
        if (now := _current(stage)) != pub.branch:
            there = _git(stage, "rev-parse", "--verify", "--quiet", f"refs/heads/{pub.branch}", check=False).returncode == 0
            cmd = shlex.join(["git", "-C", str(stage), "checkout", *([] if there else ["-B"]), pub.branch])
            raise PublishError(f"the staging clone is on {f'branch {now}' if now else 'no branch (a detached HEAD)'}, not on "
                               f"{pub.branch}; switch it with `{cmd}` and run again")
        _check_destination(stage, pub)
    except OSError as e:
        raise PublishError(f"the staging clone cannot be used ({e})") from None


def check_preview_destination(pub: PublicSection, branch: str) -> None:
    """The same for a preview, in a temporary folder and on a branch named as `preview` names them."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="steward-preview-") as td:
        _git(Path(td), "init", "-q", "-b", branch)
        _git(Path(td), "remote", "add", "origin", pub.remote or "")
        _check_destination(Path(td), pub)


def preview(root: Path, cfg: Any, ref: str, *, branch: str = PREVIEW_BRANCH, push: bool = False,
            confirm_branch: str | None = None, expect_digest: str | None = None) -> dict[str, Any]:
    """Export any commit through the release scans (redaction, term and path scans, licence gate) for a CI run on the
    public repository, without a release. The push sends one parentless commit of the scanned tree to
    `refs/heads/BRANCH` only (forced: a preview replaces the last one), never a tag, from a throwaway staging
    directory (the release staging clone is not touched). Delete the branch once its CI run is read."""
    pub = settings(cfg)
    if pub.mode != "mirror":
        raise PublishError("[publish] mode is open: development itself is public; push the commit instead")
    if not pub.remote:
        raise PublishError("[publish] remote is not set")
    if not pub.author:
        raise PublishError("[publish] author is not set (the public identity, e.g. a no-reply address)")
    check_preview_branch(branch, pub)
    sha, files, removed, findings = build_commit(root, cfg, ref)
    summary: dict[str, Any] = {"commit": sha, "files": len(files), "ids_removed": removed, "findings": findings,
                               "remote": pub.remote, "branch": branch, "pushed": False, "tree_digest": export_digest(files)}
    if findings or not push:
        return summary
    if confirm_branch != branch:
        raise PublishError(f"a preview push sends unreleased work to {pub.remote}: the branch name was not confirmed")
    if expect_digest is not None and summary["tree_digest"] != expect_digest:  # what was confirmed is what is sent
        raise RefusedBeforeEffect("the scanned export changed after it was confirmed; nothing pushed")
    import tempfile

    with tempfile.TemporaryDirectory(prefix="steward-preview-") as td:
        stage = Path(td)
        try:
            _git(stage, "init", "-q", "-b", branch)
            _exact(stage / ".git")
            for rel, data in files.items():
                dest = stage / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                dest.chmod(0o755 if rel in getattr(files, "executable", set()) else 0o644)
            _git(stage, "add", "-A", "-f")
            _git(stage, "commit", "-q", "-m", f"CI preview of {sha[:12]} (not a release)\n\nScanned export; deleted after "
                 "its CI run.", author=pub.author)
            made = _git(stage, "rev-parse", "HEAD").stdout.strip()
            if not _tree_matches(stage, made, files):  # what is sent is what was scanned
                raise PublishError("the preview commit differs from the scanned export")
            _git(stage, "remote", "add", "origin", pub.remote)
            _check_destination(stage, pub)
        except (PublishError, OSError) as e:
            raise RefusedBeforeEffect(f"{e}; nothing pushed") from None
        _git(stage, "push", "-q", "--force", "origin", f"{made}:refs/heads/{branch}", network=True)  # never HEAD: that checked commit
        summary["preview_commit"] = made[:12]
    summary["pushed"] = True
    return summary
