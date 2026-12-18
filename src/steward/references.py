"""Shared reference snapshots (1.3, H1 and H2; DESIGN_reference_snapshots, slices A and B).

A snapshot record (`steward.reference_snapshot/1`) names the bytes of one external reference: its files by SHA-256,
its sources with their terms, and where the bytes are kept outside git. The registry project keeps the records in
`references/<id>.toml`; every project that pins one keeps a byte-identical copy in `development/references/<id>.toml`
(`[references] dir`), so the checks run offline.

- R-92 `references.snapshots`: each pinned role's folder holds exactly the record's files, with the recorded hashes.
- R-93 `references.current` (advisory): a pinned snapshot that was superseded (its record copy, or a received
  reference notice, says so) is behind until the project re-pins, or declines the notice with a reason.
- The release audit refuses, by hash, every file of a snapshot that may not be redistributed (`redistribute = "no"`
  or `"unknown"`, or no source recorded), also inside wheels and archives; R-42 calls the same function.
- `steward references snapshot | supersede | verify | status | pin`. `supersede` files one `reference` exchange
  notice per `[exchange] consumers`; `exchange respond ID adopted` is accepted only after the re-pin passes R-92.

Nothing here opens a network connection. A file derived from a snapshot (a filtered table) has other bytes, so the
audit cannot see it; the documentation says so.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import re
import stat
import sys
import tarfile
import time
import tomllib
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Annotated, Callable, Literal

from pydantic import Field, ValidationError, field_validator, model_validator

from .models import REFERENCE_NAME, SNAPSHOT_ID, Hex64, Strict, Text

SCHEMA = "steward.reference_snapshot/1"
REGISTRY_DIR = "references"          # the registry project's records
DEFAULT_DIR = "development/references"  # the pinned record copies (`[references] dir`)
OS_METADATA = {".ds_store", "thumbs.db", "desktop.ini"}
ARCHIVE_EXT = (".whl", ".zip", ".tar.gz", ".tgz", ".tar")
BLOCKING = ("no", "unknown")  # 2026-12-06: `unknown` blocks the release audit as `no` does (fail closed)
CODE = "reference_not_redistributable"


# ---------------------------------------------------------------- the record (§3.1)
def _file_name(v: str) -> str:
    p = PurePosixPath(v)
    if not v or v.startswith("/") or "\\" in v or ".." in p.parts or "." in p.parts or v != p.as_posix():
        raise ValueError(f"{v!r} must be a relative POSIX path inside the snapshot, without '..'")
    return v


class SnapFile(Strict):
    name: Annotated[str, Field(min_length=1)]
    sha256: Hex64
    bytes_: Annotated[int, Field(ge=0, alias="bytes")]
    records: Annotated[int, Field(ge=0)] | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return _file_name(v)


class SnapSource(Strict):
    name: Text
    url: Text | None = None
    retrieved: dt.datetime | dt.date | None = None
    version: Text | None = None
    basis: Literal["content-sha256"] | None = None
    licence: Text | None = None
    terms_url: Text | None = None
    redistribute: Literal["yes", "no", "unknown"] = "unknown"


class SnapLocation(Strict):
    kind: Literal["path", "url", "dvc", "annex"]
    where: Annotated[str, Field(min_length=1)]


class Snapshot(Strict):
    schema_: Literal["steward.reference_snapshot/1"] = Field(alias="schema")
    id: Annotated[str, Field(pattern=SNAPSHOT_ID)]
    reference: Annotated[str, Field(pattern=REFERENCE_NAME)]
    content_id: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
    created: dt.date
    supersedes: str = ""
    superseded_by: str = ""
    file: list[SnapFile] = Field(min_length=1)
    source: list[SnapSource] = Field(default_factory=list)
    location: list[SnapLocation] = Field(min_length=1)

    @model_validator(mode="after")
    def _shape(self) -> "Snapshot":
        names = [f.name for f in self.file]
        dup = sorted({n for n in names if names.count(n) > 1})
        if dup:
            raise ValueError(f"file name(s) listed twice: {', '.join(dup)}")
        for k in ("supersedes", "superseded_by"):
            v = getattr(self, k)
            if v and (not re.fullmatch(SNAPSHOT_ID, v) or v == self.id):
                raise ValueError(f"{k} {v!r} must be another snapshot ID")
        return self

    def computed_id(self) -> str:
        return content_id([(f.name, f.sha256, f.bytes_) for f in self.file])

    def blocked_by(self) -> str | None:
        """Why the snapshot may not be redistributed, or None when every source says yes."""
        if not self.source:
            return "no source records its terms"
        bad = [s for s in self.source if s.redistribute in BLOCKING]
        return "; ".join(f"{s.name}: redistribute = {s.redistribute}" for s in bad) or None


def content_id(files: list[tuple[str, str, int]]) -> str:
    """§3.2: the SHA-256 of the canonical JSON of the sorted file list; sources, locations and dates left out."""
    from .integrity import _canon_hash

    return _canon_hash(sorted(({"name": n, "sha256": s, "bytes": b} for n, s, b in files), key=lambda d: d["name"]))


def parse(data: bytes) -> tuple[Snapshot | None, list[dict[str, Any]]]:
    from .models import format_errors

    try:
        raw = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        return None, [{"code": "parse", "message": f"not valid TOML: {e}"}]
    try:
        return Snapshot.model_validate(raw), []
    except ValidationError as e:
        return None, format_errors(e)


def _toml(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, dt.datetime):
        return v.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z") if v.tzinfo else v.isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def render(s: Snapshot) -> str:
    """The record as TOML, in one fixed order, so a rewrite (`supersede`) changes only the field it sets."""
    out = [f"schema = {_toml(SCHEMA)}", f"id = {_toml(s.id)}", f"reference = {_toml(s.reference)}",
           f"content_id = {_toml(s.content_id)}", f"created = {_toml(s.created)}"]
    out += [f"{k} = {_toml(getattr(s, k))}" for k in ("supersedes", "superseded_by") if getattr(s, k)]
    for f in s.file:
        out += ["", "[[file]]", f"name = {_toml(f.name)}", f"sha256 = {_toml(f.sha256)}", f"bytes = {f.bytes_}"]
        out += [f"records = {f.records}"] if f.records is not None else []
    for src in s.source:
        out += ["", "[[source]]"]
        for k in ("name", "url", "retrieved", "version", "basis", "licence", "terms_url", "redistribute"):
            if getattr(src, k) is not None:
                out.append(f"{k} = {_toml(getattr(src, k))}")
    for loc in s.location:
        out += ["", "[[location]]", f"kind = {_toml(loc.kind)}", f"where = {_toml(loc.where)}"]
    return "\n".join(out) + "\n"


def store_file(where: str, sha: str) -> Path:
    """A content-addressed store: `<where>/<sha256[:2]>/<sha256>`."""
    return Path(os.path.expanduser(where)) / sha[:2] / sha


# ---------------------------------------------------------------- hashing, with a cache (§4.2 cost)
_CACHE: dict[tuple[int, int, int, int, int], str] = {}
RACY_SECONDS = 2.0  # an entry written this recently is never trusted (a same-size edit in the same tick)


def file_sha(p: Path) -> str:
    """SHA-256 of a file (links followed), cached in this process by (device, inode, size, mtime, ctime)."""
    st = p.stat()
    key = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    digest = h.hexdigest()
    after = p.stat()
    if (after.st_size, after.st_mtime_ns) == (st.st_size, st.st_mtime_ns) and time.time() - st.st_mtime > RACY_SECONDS:
        _CACHE[key] = digest
    return digest


def files_under(folder: Path) -> dict[str, Path]:
    """Regular files under a folder by POSIX name, links to files followed; OS metadata files left out."""
    out: dict[str, Path] = {}
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames.sort()
        for n in sorted(filenames):
            if n.casefold() in OS_METADATA or n.startswith("._"):
                continue
            p = Path(dirpath) / n
            try:
                if not stat.S_ISREG(p.stat().st_mode):
                    continue
            except OSError:
                continue
            out[p.relative_to(folder).as_posix()] = p
    return out


# ---------------------------------------------------------------- pinned roles (§4)
def record_dir(cfg: Any) -> str:
    rc = getattr(cfg, "references", None)
    return rc.dir if rc is not None else DEFAULT_DIR


def _read(root: Path, rel: str, read: Callable[[str], bytes] | None) -> bytes:
    return read(rel) if read is not None else (root / rel).read_bytes()


def load_copy(root: Path, cfg: Any, sid: str, read=None) -> tuple[str, Snapshot | None, list[dict[str, Any]]]:
    """(record rel path, the record, problems): a missing, invalid or tampered copy is a problem."""
    rel = f"{record_dir(cfg).rstrip('/')}/{sid}.toml"
    if not (root / rel).is_file():
        return rel, None, [{"code": "R-92.record_missing", "path": rel,
                            "message": f"no record copy of {sid}; copy it from the registry "
                                       f"(steward references pin {sid} --from FILE)"}]
    try:
        snap, errors = parse(_read(root, rel, read))
    except OSError as e:
        return rel, None, [{"code": "R-92.record_invalid", "path": rel, "message": e.strerror or "unreadable"}]
    if snap is None:
        return rel, None, [{"code": "R-92.record_invalid", "path": rel, **e} for e in errors[:5]]
    if snap.id != sid:
        return rel, None, [{"code": "R-92.record_invalid", "path": rel,
                            "message": f"the record's id is {snap.id}, not {sid}"}]
    if snap.computed_id() != snap.content_id:
        return rel, snap, [{"code": "R-92.content_id", "path": rel, "recorded": snap.content_id,
                            "actual": snap.computed_id(),
                            "message": "the record copy's file list does not give its content ID"}]
    return rel, snap, []


def check_role(root: Path, cfg: Any, key: str, sid: str, read=None, inputs: dict[str, str] | None = None) -> dict[str, Any]:
    """R-92 for one role: {status, reason, details, record, snap}."""
    from .status import Status, combine

    path = cfg.references.paths[key]
    rel, snap, problems = load_copy(root, cfg, sid, read)
    out = {"role": key, "snapshot": sid, "path": path, "record": rel, "snap": snap}
    if problems:
        why = {"R-92.record_missing": "has no record copy", "R-92.record_invalid": "has an invalid record copy",
               "R-92.content_id": "has a record copy that does not match its content ID"}[problems[0]["code"]]
        return out | {"status": Status.FAIL, "reason": f"{key}: pinned snapshot {sid} {why}",
                      "details": [{**d, "role": key} for d in problems]}
    folder = root / path
    if not folder.is_dir():
        return out | {"status": Status.INCOMPLETE,
                      "reason": f"{key}: {path}/ does not exist; put the {len(snap.file)} file(s) of {sid} there",
                      "details": [{"code": "R-92.missing", "role": key, "path": path, "value": sid,
                                   "message": "copy or link the files from the snapshot's store "
                                              f"(steward references verify {sid} lists it)"}]}
    have = files_under(folder)
    causes, details = [], []
    for f in snap.file:
        p = have.pop(f.name, None)
        frel = f"{path.rstrip('/')}/{f.name}"
        if p is None:
            causes.append(Status.INCOMPLETE)
            details.append({"code": "R-92.missing", "role": key, "path": frel, "file": f.name, "value": sid,
                            "message": "missing; copy or link it from the snapshot's store "
                                       f"(steward references verify {sid} lists it)"})
            continue
        try:
            actual = file_sha(p)
        except OSError as e:
            causes.append(Status.UNKNOWN)
            details.append({"code": "R-92.unreadable", "role": key, "path": frel, "message": e.strerror or "unreadable"})
            continue
        if inputs is not None:
            inputs[frel] = actual  # `check --digest-only` sees a change of the reference bytes
        if actual != f.sha256:
            causes.append(Status.FAIL)
            details.append({"code": "R-92.mismatch", "role": key, "path": frel, "file": f.name, "value": sid,
                            "recorded": f.sha256, "actual": actual,
                            "message": f"recorded {f.sha256}, found {actual}"})
    for name in sorted(have):
        causes.append(Status.FAIL)
        details.append({"code": "R-92.extra", "role": key, "path": f"{path.rstrip('/')}/{name}", "file": name,
                        "value": sid, "message": f"not a file of {sid}; a stray copy mixes snapshots (remove it)"})
    status = combine(causes)
    if status is Status.PASS:
        reason = f"{key}: {len(snap.file)} file(s) match {sid} ({snap.content_id})"
    else:
        counts = {c: sum(1 for d in details if d["code"] == c) for c in ("R-92.mismatch", "R-92.missing", "R-92.extra")}
        parts = [f"{n} {w}" for c, w in (("R-92.mismatch", "changed"), ("R-92.missing", "missing"),
                                        ("R-92.extra", "extra")) if (n := counts[c])]
        reason = f"{key}: {', '.join(parts) or 'unreadable files'} against {sid}"
    return out | {"status": status, "reason": reason, "details": details}


def r92(ctx: Any) -> list:
    from .rules import result
    from .status import Status

    rc = getattr(ctx.config, "references", None)
    if rc is None or not rc.uses:
        return [result("R-92", ".", Status.NOT_APPLICABLE, "no [references] uses")]
    out = []
    for key, _, sid in rc.roles():
        c = check_role(ctx.root, ctx.config, key, sid, read=ctx.read, inputs=ctx.inputs)
        out.append(result("R-92", c["path"], c["status"], c["reason"], c["details"], ctx.evidence(c["record"])))
    return out


# ---------------------------------------------------------------- behind (§4.3) and notices (§5)
def notices(root: Path, cfg: Any) -> list[dict[str, Any]]:
    """Received reference notices: {id, rel, from, supersedes, snapshot, content_id, filed, state, declined}."""
    from . import exchange as xc

    if getattr(cfg, "exchange", None) is None or not xc.folder(root).is_dir():
        return []
    hist = xc.states(root)
    out = []
    for rel, text in xc.items(root).get("inbox", []):
        try:
            head, body = xc.parse(text)
            it = xc.Item.model_validate(head)
        except Exception:  # noqa: BLE001 - an invalid item is R-53's to report
            continue
        if it.kind != "reference" or it.id != Path(rel).stem:
            continue
        entries = hist.get(it.id, [])
        declined = next((e for e in reversed(entries) if e.get("state") == "declined"), None)
        out.append({"id": it.id, "rel": rel, "from": it.from_, "supersedes": it.supersedes, "snapshot": it.snapshot,
                    "content_id": it.content_id, "filed": it.filed, "state": xc.current(entries),
                    "declined": (declined.get("note") or "").strip() if declined else None, "body": body})
    return out


def behind(root: Path, cfg: Any, key: str, sid: str, snap: Snapshot | None,
           received: list[dict[str, Any]]) -> tuple[str, str, list[dict[str, Any]]]:
    """('pass' | 'behind' | 'unknown', reason, details) for one pinned role."""
    rc = cfg.references
    if key in rc.frozen:
        return "pass", f"{key}: frozen on {sid} on purpose; never reported behind", []
    newer: dict[str, dict[str, Any]] = {}
    if snap is not None and snap.superseded_by:
        newer[snap.superseded_by] = {"source": "record", "when": None}
    for n in received:
        if n["supersedes"] == sid and n["snapshot"]:
            prev = newer.get(n["snapshot"], {})
            newer[n["snapshot"]] = {"source": n["id"], "when": n["filed"],
                                    "declined": n["declined"] or prev.get("declined")}
    if snap is None and not newer:
        return "unknown", f"{key}: the record copy of {sid} is missing or invalid (R-92)", []
    if not newer:
        return "pass", f"{key}: current; {sid} is not superseded", []
    open_, cleared, details = [], [], []
    for new, why in sorted(newer.items()):
        when = why["when"]
        if when is None:
            _, nsnap, _ = load_copy(root, cfg, new)
            when = nsnap.created if nsnap is not None else None
        on = f" on {when.isoformat()}" if when else ""
        if why.get("declined"):
            cleared.append(f"{new} declined ({why['declined']})")
            details.append({"code": "R-93.declined", "role": key, "value": new, "message": why["declined"]})
        else:
            src = why["source"]
            fix = (f"re-pin to {new}, or decline: steward exchange respond {src} declined --note REASON"
                   if src != "record" else f"re-pin to {new}")
            open_.append(f"pinned to {sid}, superseded by {new}{on}")
            details.append({"code": "R-93.behind", "role": key, "value": new,
                            "message": f"pinned to {sid}, superseded by {new}{on}; {fix}"
                            + (f" (notice {src})" if src != "record" else "")})
    if open_:
        return "behind", f"{key}: " + "; ".join(open_), details
    return "pass", f"{key}: pinned to {sid}; " + "; ".join(cleared), details


def r93(ctx: Any) -> list:
    from .rules import result
    from .status import Status

    rc = getattr(ctx.config, "references", None)
    if rc is None or not rc.uses:
        return [result("R-93", ".", Status.NOT_APPLICABLE, "no [references] uses")]
    received = notices(ctx.root, ctx.config)
    out = []
    for key, _, sid in rc.roles():
        rel, snap, problems = load_copy(ctx.root, ctx.config, sid, ctx.read)
        state, reason, details = behind(ctx.root, ctx.config, key, sid, snap, received)
        st = {"pass": Status.PASS, "behind": Status.INCOMPLETE, "unknown": Status.UNKNOWN}[state]
        out.append(result("R-93", rel, st, reason, details, ctx.evidence(rel)))
    return out


def notice_command(it: Any) -> str:
    """`next` and `notifications`: the action on a received reference notice."""
    return (f"steward references pin {it.snapshot} --from {it.id}, re-pin [references] uses, then "
            f"steward exchange respond {it.id} adopted --note \"…\" (or declined --note REASON)")


def adopt_check(root: Path, cfg: Any, head: dict[str, Any]) -> tuple[str | None, str | None]:
    """§5 Adopt: (refusal, content ID). Accepted only when `[references] uses` names the new snapshot, its record copy
    carries the notice's content ID, and R-92 passes for every role that pins it."""
    from .status import Status

    new, cid = head.get("snapshot"), head.get("content_id")
    rc = getattr(cfg, "references", None)
    roles = [(k, s) for k, _, s in rc.roles() if s == new] if rc is not None else []
    if not roles:
        return (f"{head.get('id')}: [references] uses does not name {new}; re-pin first "
                f"(steward references pin {new} --from {head.get('id')}, then name it in uses)"), None
    for key, sid in roles:
        c = check_role(root, cfg, key, sid)
        if c["snap"] is not None and c["snap"].content_id != cid:
            return f"{head.get('id')}: the record copy of {new} has content ID {c['snap'].content_id}, not {cid}", None
        if c["status"] is not Status.PASS:
            return f"{head.get('id')}: R-92 does not pass for {key}: {c['reason']} (steward check references)", None
    return None, cid


# ---------------------------------------------------------------- the release audit (§7)
def blocked_hashes(root: Path, cfg: Any, read=None) -> dict[str, dict[str, str]]:
    """SHA-256 of every file of a snapshot that may not be redistributed: the pinned record copies and, in the
    registry, its own records."""
    rels: list[str] = []
    rc = getattr(cfg, "references", None)
    if rc is not None:
        rels += [f"{rc.dir.rstrip('/')}/{sid}.toml" for _, _, sid in rc.roles()]
    reg = root / REGISTRY_DIR
    if reg.is_dir() and not reg.is_symlink():
        rels += [f"{REGISTRY_DIR}/{p.name}" for p in sorted(reg.glob("*.toml")) if p.is_file()]
    out: dict[str, dict[str, str]] = {}
    for rel in dict.fromkeys(rels):
        if not (root / rel).is_file():
            continue
        try:
            snap, _ = parse(_read(root, rel, read))
        except OSError:
            continue
        why = snap.blocked_by() if snap is not None else None
        if why:
            for f in snap.file:
                out.setdefault(f.sha256, {"snapshot": snap.id, "file": f.name, "why": why})
    return out


def member_hashes(p: Path) -> list[tuple[str, str]]:
    """(member name, SHA-256) of every file in a wheel, zip or tar archive, streamed (no size limit)."""
    out = []
    try:
        if p.name.endswith((".whl", ".zip")):
            with zipfile.ZipFile(p) as z:
                for info in z.infolist():
                    if info.is_dir():
                        continue
                    h = hashlib.sha256()
                    with z.open(info) as f:
                        for chunk in iter(lambda: f.read(1 << 20), b""):
                            h.update(chunk)
                    out.append((info.filename, h.hexdigest()))
        else:
            with tarfile.open(p) as t:
                for m in t.getmembers():
                    if not m.isfile():
                        continue
                    f = t.extractfile(m)
                    if f is None:
                        continue
                    h = hashlib.sha256()
                    for chunk in iter(lambda: f.read(1 << 20), b""):
                        h.update(chunk)
                    out.append((m.name.split("/", 1)[1] if "/" in m.name else m.name, h.hexdigest()))
    except (OSError, zipfile.BadZipFile, tarfile.TarError, EOFError):
        return out
    return out


def audit_findings(root: Path, cfg: Any, dist: Path, read=None) -> list[dict[str, Any]]:
    """Every file in `dist/`, and every member of its archives, compared by hash with the non-redistributable
    snapshot files: a renamed copy is caught; a derived file is not (its bytes differ)."""
    blocked = blocked_hashes(root, cfg, read)
    if not blocked or not dist.is_dir():
        return []
    found = []

    def hit(artifact: str, member: str, sha: str) -> None:
        b = blocked[sha]
        found.append({"artifact": artifact, "member": member, "code": CODE,
                      "value": f"{b['snapshot']}/{b['file']} ({b['why']})"})
    for p in sorted(dist.rglob("*")):
        try:
            if not p.is_file():
                continue
            rel = p.relative_to(dist).as_posix()
            sha = file_sha(p)
        except OSError:
            continue
        if sha in blocked:
            hit(rel, "(whole file)", sha)
        if p.name.endswith(ARCHIVE_EXT):
            for name, msha in member_hashes(p):
                if msha in blocked:
                    hit(rel, name, msha)
    return found


# ---------------------------------------------------------------- commands
def add_parser(sub: Any, common: Any, parser_class: Any) -> None:
    p = sub.add_parser("references", parents=[common],
                       help="shared reference snapshots: record, supersede, verify, status, pin (R-92, R-93)")
    rs = p.add_subparsers(dest="references_command", required=True, parser_class=parser_class)
    sn = rs.add_parser("snapshot", parents=[common],
                       help="hash a folder's files, write references/ID.toml and copy the files into the store")
    sn.add_argument("dir", type=Path, metavar="DIR")
    sn.add_argument("--id", required=True, dest="snap_id", help="the snapshot ID, e.g. pathways-2026-11")
    sn.add_argument("--reference", required=True, help="the reference it is a snapshot of, e.g. pathways")
    sn.add_argument("--store", help="the content-addressed store outside this project (asked once, then recorded)")
    sn.add_argument("--supersedes", default="", help="the snapshot this one replaces (steward references supersede)")
    sn.add_argument("--created", help="the snapshot date, YYYY-MM-DD (default: today)")
    sn.add_argument("--source", help="the source's name (with --url, --version or --basis, --licence, ...)")
    sn.add_argument("--url", help="where the source was fetched from")
    sn.add_argument("--retrieved", help="when it was fetched, ISO 8601")
    sn.add_argument("--version", dest="source_version", help="the source's release")
    sn.add_argument("--basis", choices=["content-sha256"], help="the source publishes no version")
    sn.add_argument("--licence", help="the source's licence, e.g. CC-BY-4.0")
    sn.add_argument("--terms-url", help="the source's terms of use")
    sn.add_argument("--redistribute", choices=["yes", "no", "unknown"], default="unknown",
                    help="may its files ship in a release (default: unknown, refused by the release audit)")
    sn.add_argument("--location-url", action="append", default=[], metavar="URL",
                    help="another durable copy (a lab server, an archive deposit); repeatable")
    su = rs.add_parser("supersede", parents=[common],
                       help="mark OLD superseded by NEW and file a reference notice to each [exchange] consumer")
    su.add_argument("old")
    su.add_argument("new")
    ve = rs.add_parser("verify", parents=[common], help="check every location reachable offline against the hashes")
    ve.add_argument("snap_id", metavar="ID")
    rs.add_parser("status", parents=[common],
                  help="the registry's records, this project's pinned roles (R-92, R-93) and the notices sent")
    pi = rs.add_parser("pin", parents=[common],
                       help="write the record copy development/references/ID.toml from a file or a received notice")
    pi.add_argument("snap_id", metavar="ID")
    pi.add_argument("--from", dest="source", required=True, metavar="FILE|ITEM",
                    help="the registry's record file, or the ID of a received reference notice")


def _registry_records(root: Path) -> dict[str, tuple[str, Snapshot | None]]:
    reg = root / REGISTRY_DIR
    out: dict[str, tuple[str, Snapshot | None]] = {}
    if reg.is_dir():
        for p in sorted(reg.glob("*.toml")):
            try:
                out[p.stem] = (f"{REGISTRY_DIR}/{p.name}", parse(p.read_bytes())[0])
            except OSError:
                out[p.stem] = (f"{REGISTRY_DIR}/{p.name}", None)
    return out


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _store_answer(root: Path, args: argparse.Namespace) -> str | None:
    if args.store:
        return args.store
    for _, snap in _registry_records(root).values():
        loc = next((x for x in (snap.location if snap else []) if x.kind == "path"), None)
        if loc is not None:
            return loc.where
    if sys.stdin.isatty():
        ans = input("Store folder for snapshot files, outside this project (asked once; written into the record's "
                    "[[location]]): ").strip()
        return ans or None
    return None


def command(args: argparse.Namespace) -> int:
    from .cli import EXIT_DATAERR, EXIT_OK, EXIT_USAGE, _config

    root, cfg = _config(args)
    if cfg is None:
        return EXIT_USAGE
    try:
        return {"snapshot": _snapshot, "supersede": _supersede, "verify": _verify, "status": _status,
                "pin": _pin}[args.references_command](args, root, cfg)
    except OSError as e:
        print(f"steward: {e}", file=sys.stderr)
        return EXIT_DATAERR


def _snapshot(args: argparse.Namespace, root: Path, cfg: Any) -> int:
    import shutil

    from .cleanup import tilde
    from .cli import EXIT_OK, EXIT_USAGE

    sid, ref = args.snap_id, args.reference
    if not re.fullmatch(SNAPSHOT_ID, sid) or not re.fullmatch(REFERENCE_NAME, ref):
        print("steward: --id is [a-z][a-z0-9._-]* and --reference is [a-z][a-z0-9_-]*", file=sys.stderr)
        return EXIT_USAGE
    src = args.dir if args.dir.is_absolute() else Path.cwd() / args.dir
    if not src.is_dir():
        print(f"steward: {args.dir} is not a folder", file=sys.stderr)
        return EXIT_USAGE
    found = files_under(src)
    if not found:
        print(f"steward: {args.dir} holds no files", file=sys.stderr)
        return EXIT_USAGE
    files = [(n, file_sha(p), p.stat().st_size) for n, p in found.items()]
    cid = content_id(files)
    records = _registry_records(root)
    if sid in records:
        old = records[sid][1]
        if old is None or old.content_id != cid:
            print(f"steward: {sid} is already recorded with another content ID; choose a new ID", file=sys.stderr)
            return 1
        print(f"{sid}: already recorded ({cid})")
        return EXIT_OK
    where = _store_answer(root, args)
    if not where:
        print("steward: no store recorded yet; pass --store DIR, a folder outside this project that keeps one copy "
              "of each file by hash (e.g. ~/references/sha256)", file=sys.stderr)
        return EXIT_USAGE
    store = Path(os.path.expanduser(where))
    store = store if store.is_absolute() else Path.cwd() / store
    store = Path(os.path.abspath(store))
    if store.resolve() == root.resolve() or store.resolve().is_relative_to(root.resolve()):
        print("steward: the store must be outside the project's working tree (a durable copy, §3.3)", file=sys.stderr)
        return EXIT_USAGE
    try:
        created = dt.date.fromisoformat(args.created) if args.created else dt.date.today()
        retrieved = dt.datetime.fromisoformat(args.retrieved.replace("Z", "+00:00")) if args.retrieved else None
    except ValueError as e:
        print(f"steward: {e}", file=sys.stderr)
        return EXIT_USAGE
    sources = []
    if args.source:
        sources.append({"name": args.source, "url": args.url, "retrieved": retrieved, "version": args.source_version,
                        "basis": args.basis, "licence": args.licence, "terms_url": args.terms_url,
                        "redistribute": args.redistribute})
    data = {"schema": SCHEMA, "id": sid, "reference": ref, "content_id": cid, "created": created,
            "supersedes": args.supersedes or "",
            "file": [{"name": n, "sha256": s, "bytes": b} for n, s, b in sorted(files)],
            "source": [{k: v for k, v in s.items() if v is not None} for s in sources],
            "location": [{"kind": "path", "where": tilde(str(store))}] + [{"kind": "url", "where": u}
                                                                         for u in args.location_url]}
    try:
        snap = Snapshot.model_validate(data)
    except ValidationError as e:
        print(f"steward: the record is not valid: {e.errors()[0]['msg']}", file=sys.stderr)
        return EXIT_USAGE
    copied = 0
    for n, s, _ in files:
        dest = store_file(str(store), s)
        if dest.is_file() and file_sha(dest) == s:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f".{s}.tmp")
        shutil.copyfile(found[n], tmp)
        if file_sha(tmp) != s:
            tmp.unlink()
            print(f"steward: {n} changed while it was copied; nothing recorded", file=sys.stderr)
            return 1
        os.replace(tmp, dest)
        copied += 1
    rel = f"{REGISTRY_DIR}/{sid}.toml"
    _write(root / rel, render(snap))
    same = [k for k, (_, s) in records.items() if s is not None and s.content_id == cid]
    print(f"wrote {rel}: {len(files)} file(s), content ID {cid}; {copied} copied into the store")
    if same:
        print(f"same content as: {', '.join(same)}")
    if snap.blocked_by():
        print(f"note: not redistributable ({snap.blocked_by()}); the release audit refuses its files")
    return EXIT_OK


def _supersede(args: argparse.Namespace, root: Path, cfg: Any) -> int:
    from .cli import EXIT_OK, EXIT_USAGE

    records = _registry_records(root)
    snaps = {}
    for sid in (args.old, args.new):
        rel, snap = records.get(sid, (f"{REGISTRY_DIR}/{sid}.toml", None))
        if snap is None or snap.computed_id() != snap.content_id:
            print(f"steward: {rel} is missing, invalid or does not match its content ID", file=sys.stderr)
            return EXIT_USAGE
        snaps[sid] = snap
    old, new = snaps[args.old], snaps[args.new]
    if old.id == new.id or old.reference != new.reference:
        print(f"steward: {new.id} must be another snapshot of {old.reference}", file=sys.stderr)
        return EXIT_USAGE
    if old.superseded_by and old.superseded_by != new.id:
        print(f"steward: {old.id} is already superseded by {old.superseded_by}", file=sys.stderr)
        return EXIT_USAGE
    if not old.superseded_by:
        _write(root / f"{REGISTRY_DIR}/{old.id}.toml", render(old.model_copy(update={"superseded_by": new.id})))
    if not new.supersedes:
        new = new.model_copy(update={"supersedes": old.id})
        _write(root / f"{REGISTRY_DIR}/{new.id}.toml", render(new))
    print(f"{old.id}: superseded by {new.id}")
    if cfg.exchange is None or not cfg.exchange.consumers:
        print("no [exchange] consumers declared: no notice filed")
        return EXIT_OK
    return file_notices(root, cfg, old, new)


def file_notices(root: Path, cfg: Any, old: Snapshot, new: Snapshot) -> int:
    """§5 Announce: one `reference` notice per consumer; two-way to a reachable peer, else one-way (as `announce`)."""
    from . import exchange as xc
    from .cli import EXIT_DATAERR, EXIT_OK, EXIT_USAGE

    if not xc.folder(root).is_dir():
        print("steward: no exchange/ folder; run: steward exchange init", file=sys.stderr)
        return EXIT_USAGE
    code = cfg.exchange.code
    xc.ledger_ok(root)
    sent = set()
    for place in ("outbox", "oneway"):
        for _, text in xc.items(root).get(place, []):
            try:
                head = xc.parse(text)[0]
            except (ValueError, RecursionError):
                continue
            if head.get("kind") == "reference" and head.get("snapshot") == new.id and head.get("supersedes") == old.id:
                sent.add(head.get("to"))
    consumers = [c for c in dict.fromkeys(cfg.exchange.consumers) if c not in sent]
    for c in sorted(sent):
        print(f"{c}: a notice for {new.id} was already filed")
    if not consumers:
        return EXIT_OK
    peers, _ = xc.discover_peers(root, cfg.exchange)
    try:
        first = xc.next_id(root, code, "reference", peers)
    except ValueError as e:
        print(f"steward: {e}; nothing announced", file=sys.stderr)
        return EXIT_USAGE
    stem, num = first.rsplit("-", 1)
    record = render(new)
    notices_ = []
    for k, to in enumerate(consumers):
        two_way = False
        if to in peers:
            try:
                with xc.peer_revision(root, to, peers[to]):
                    two_way = True
            except xc.PeerError as e:
                print(f"steward: {e}; its notice is one-way", file=sys.stderr)
        iid = f"{stem}-{int(num) + k:03d}"
        fields = {"schema": "steward.exchange/1", "id": iid, "kind": "reference", "from": code, "to": to,
                  "title": f"Reference snapshot {new.id} supersedes {old.id}", "filed": dt.date.today(),
                  "channel": None if two_way else "reference notice (export and send)",
                  "sent": None if two_way else dt.date.today(),
                  "reference": new.reference, "snapshot": new.id, "supersedes": old.id, "content_id": new.content_id}
        body = (f"\n## Snapshot\n`{new.reference}`: {old.id} is superseded by {new.id} (content ID {new.content_id}).\n"
                f"\n## Adopt or decline\n- Adopt: steward references pin {new.id} --from {iid}; name {new.id} in "
                "[references] uses; R-92 passes; then steward exchange respond "
                f"{iid} adopted --note \"re-pinned\".\n- Decline: steward exchange respond {iid} declined --note "
                f"REASON (for example, an analysis frozen on {old.id}).\n\n## Record\n```toml\n{record}```\n")
        text = xc.render(fields, body)
        xc.Item.model_validate(xc.parse(text)[0])
        sub = "outbox" if two_way else "oneway"
        data = text.encode("utf-8")
        try:
            xc.screen_outbound(root, cfg, sub, f"{iid}.md", data)
        except xc.BoundaryError as e:
            print(f"steward: {e}", file=sys.stderr)
            return EXIT_DATAERR
        notices_.append((iid, two_way, sub, data, to))
    for iid, two_way, sub, data, to in notices_:
        dest = xc.write_new(root, sub, f"{iid}.md", data)
        before = xc.entries_of(root, iid)
        try:
            xc.set_state(root, cfg.steward.repo_id, iid, "filed" if two_way else "sent", None, code, not two_way,
                         "reference", place=sub)
        except Exception:
            if not xc.keep_if_appended(root, dest, iid, before, "filed" if two_way else "sent"):
                xc.rollback(root, dest)
            raise
        else:
            xc.forget(dest)
        print(f"{iid}: {dest.relative_to(root).as_posix()} to {to} "
              f"({'two-way: the consumer pulls it' if two_way else f'one-way: steward exchange export {iid}'})")
    return EXIT_OK


def _find_record(root: Path, cfg: Any, sid: str) -> tuple[str, Snapshot | None]:
    for rel in (f"{REGISTRY_DIR}/{sid}.toml", f"{record_dir(cfg).rstrip('/')}/{sid}.toml"):
        if (root / rel).is_file():
            return rel, parse((root / rel).read_bytes())[0]
    return f"{REGISTRY_DIR}/{sid}.toml", None


def _verify(args: argparse.Namespace, root: Path, cfg: Any) -> int:
    from .cli import EXIT_OK, EXIT_USAGE

    rel, snap = _find_record(root, cfg, args.snap_id)
    if snap is None:
        print(f"steward: no valid record for {args.snap_id} in {REGISTRY_DIR}/ or {record_dir(cfg)}/", file=sys.stderr)
        return EXIT_USAGE
    bad = 0
    if snap.computed_id() != snap.content_id:
        print(f"FAIL {rel}: the file list gives {snap.computed_id()}, not {snap.content_id}")
        bad += 1
    checked = 0
    for loc in snap.location:
        if loc.kind != "path":
            print(f"SKIP {loc.kind} {loc.where}: not checked offline")
            continue
        checked += 1
        for f in snap.file:
            p = store_file(loc.where, f.sha256)
            if not p.is_file():
                print(f"MISSING {loc.where}: {f.name} ({f.sha256[:12]})")
                bad += 1
            elif file_sha(p) != f.sha256:
                print(f"FAIL {loc.where}: {f.name} does not match {f.sha256[:12]}")
                bad += 1
        if not bad:
            print(f"OK {loc.where}: {len(snap.file)} file(s) match")
    if not checked:
        print(f"{snap.id}: no location can be checked offline")
    print(f"{snap.id}: {'FAIL' if bad else 'verified'} ({snap.content_id})")
    return 1 if bad else EXIT_OK


def _status(args: argparse.Namespace, root: Path, cfg: Any) -> int:
    from . import exchange as xc
    from .cli import EXIT_OK

    records = _registry_records(root)
    if records:
        print(f"Registry records ({REGISTRY_DIR}/)")
        by_cid: dict[str, list[str]] = {}
        for sid, (_, s) in records.items():
            if s is not None:
                by_cid.setdefault(s.content_id, []).append(sid)
        for sid, (rel, s) in records.items():
            if s is None:
                print(f"  {sid:<24} INVALID ({rel})")
                continue
            notes = [f"superseded by {s.superseded_by}"] if s.superseded_by else []
            notes += [f"same content as {', '.join(o for o in by_cid[s.content_id] if o != sid)}"] \
                if len(by_cid[s.content_id]) > 1 else []
            notes += ["not redistributable"] if s.blocked_by() else []
            print(f"  {sid:<24} {s.reference:<14} {s.content_id[:19]}…" + (f"  ({'; '.join(notes)})" if notes else ""))
    rc = cfg.references
    if rc is not None and rc.uses:
        print("Pinned roles ([references] uses)")
        received = notices(root, cfg)
        for key, _, sid in rc.roles():
            c = check_role(root, cfg, key, sid)
            state, reason, _ = behind(root, cfg, key, sid, c["snap"], received)
            print(f"  {key:<24} {sid:<24} R-92 {c['status'].value}: {c['reason']}")
            print(f"  {'':<24} {'':<24} R-93 {'INCOMPLETE' if state == 'behind' else state.upper()}: {reason}")
    if cfg.exchange is not None and xc.folder(root).is_dir():
        hist = xc.states(root)
        obs = xc.observations(root)
        rows = []
        for place in ("outbox", "oneway"):
            for rel, text in xc.items(root).get(place, []):
                try:
                    head = xc.parse(text)[0]
                except (ValueError, RecursionError):
                    continue
                if head.get("kind") == "reference":
                    seen = xc.furthest(obs.get(head.get("id"), []))
                    state = seen.get("state") if seen else xc.current(hist.get(head.get("id"), []))
                    rows.append(f"  {head.get('id')} to {head.get('to')}: {head.get('supersedes')} -> "
                                f"{head.get('snapshot')} ({state or 'no state'})")
        if rows:
            print("Notices sent (consumers that have not adopted or declined are behind)")
            print("\n".join(rows))
    if not records and (rc is None or not rc.uses):
        print("no snapshot records and no [references] uses (see docs/guides/reference-snapshots.md)")
    return EXIT_OK


RECORD_BLOCK = re.compile(r"^## Record\n```toml\n(.*?)^```", re.S | re.M)


def _pin(args: argparse.Namespace, root: Path, cfg: Any) -> int:
    from . import exchange as xc
    from .cli import EXIT_OK, EXIT_USAGE

    sid, cid_wanted = args.snap_id, None
    hit = xc.find_item(root, args.source) if xc.valid_id(args.source) else None
    if hit is not None:
        head, body = xc.parse(xc.guard(root, hit[0], hit[1].name).read_text(encoding="utf-8"))
        m = RECORD_BLOCK.search(body)
        if head.get("kind") != "reference" or m is None or head.get("snapshot") != sid:
            print(f"steward: {args.source} is not a reference notice for {sid} with its record", file=sys.stderr)
            return EXIT_USAGE
        data, cid_wanted = m.group(1).encode("utf-8"), head.get("content_id")
    else:
        src = Path(args.source)
        if not src.is_file():
            print(f"steward: {args.source} is neither a received notice nor a record file", file=sys.stderr)
            return EXIT_USAGE
        data = src.read_bytes()
    snap, errors = parse(data)
    if snap is None or snap.id != sid:
        print(f"steward: not a valid record of {sid}" + (f": {errors[0].get('message')}" if errors else ""),
              file=sys.stderr)
        return EXIT_USAGE
    if snap.computed_id() != snap.content_id or (cid_wanted and cid_wanted != snap.content_id):
        print(f"steward: the record of {sid} does not match its content ID; nothing written", file=sys.stderr)
        return 1
    rel = f"{record_dir(cfg).rstrip('/')}/{sid}.toml"
    dest = root / rel
    if dest.is_file():
        cur, _ = parse(dest.read_bytes())
        if dest.read_bytes() == data:
            print(f"{rel}: already this record")
            return EXIT_OK
        if cur is not None and cur.content_id != snap.content_id:
            print(f"steward: {rel} holds another content ID; a snapshot ID never changes its bytes", file=sys.stderr)
            return 1
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    print(f"wrote {rel} ({snap.content_id}); name it in [references] uses (e.g. uses = {{ {snap.reference} = "
          f"\"{sid}\" }}), give the role a folder in paths, and put its {len(snap.file)} file(s) there")
    return EXIT_OK
