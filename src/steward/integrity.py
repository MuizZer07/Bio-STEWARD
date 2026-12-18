"""Research integrity (v0.5.0, RELEASE_v0.5_SPEC): frozen snapshots, amendments, dataset roles and seals.

Everything is recorded in a hash-chained ledger. Freezing a confirmatory design, applying an amendment and unsealing
held-out data require a verified, single-use signed authorization naming the exact object; anyone may propose an
amendment. `steward run` refuses sealed inputs. Reads outside `steward run` are out of coverage and are detected later
only where inputs are declared (run records, values registries).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tomllib
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from subprocess import TimeoutExpired
from typing import Annotated, Any, Literal, Union

from pydantic import AfterValidator, Field

from .fsutil import git_run, glob_match, iter_repo_files
from .ledger import Ledger, verify as lverify, verify_bytes
from .models import SENTINELS, Sentinel, Strict, Text, identifier_ok

ROLES = ("development", "sealed", "spent", "census-only")


# X02: `unclear` is a role nobody has decided yet; it closes develop and confirm to consumers without a role of their own
Role = Literal["development", "sealed", "spent", "census-only", "reserved", "unclear"]

# X02: dataset identifiers also take a repository accession and a project-local ID
DATASET_IDENTIFIER_PATTERNS = {
    "accession": re.compile(r"^accession:[a-z][a-z0-9._-]*:[A-Za-z0-9][A-Za-z0-9._:/-]*$"),
    "local": re.compile(r"^local:[A-Za-z0-9][A-Za-z0-9._:/-]*$"),
}


def _dataset_identifier(v: str) -> str:
    if v in SENTINELS or identifier_ok(v) or any(p.match(v) for p in DATASET_IDENTIFIER_PATTERNS.values()):
        return v
    raise ValueError(f"malformed identifier '{v}' (expected doi:, pmid:, arxiv:, url:https://, "
                     "accession:<registry>:<id> or local:<id>)")


DatasetIdentifier = Annotated[str, AfterValidator(_dataset_identifier)]


class ConsumerUse(Strict):
    """One consumer's entry on one dataset, in the table form. `spent` and `excluded` close this consumer's
    own use (develop and confirm); `role` is its own role, as in the plain form `consumer = "<role>"`."""
    role: Role | None = None
    spent: bool = False
    excluded: bool = False


class ConsumerPolicy(Strict):
    """A consumer's policy over every dataset: develop is denied on a dataset spent for any listed consumer
    (`"*"`: for any consumer, or for everyone)."""
    deny_develop_if_spent_for: list[Annotated[str, Field(min_length=1)]] = Field(default_factory=list)


class DatasetDef(Strict):
    role: Role
    identifier: Union[DatasetIdentifier, Sentinel]
    paths: list[Text] = Field(default_factory=list)
    sha256: Union[Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")], Sentinel] = "TBD"
    # REQ-007: the role for each study or paper; X02: or a table with its own `spent` and `excluded`
    consumers: dict[str, Union[Role, ConsumerUse]] = Field(default_factory=dict)
    links: list[Annotated[str, Field(min_length=1)]] = Field(default_factory=list)  # X02: access needs each linked dataset

    def own_role(self, consumer: str) -> str | None:
        c = self.consumers.get(consumer)
        return c.role if isinstance(c, ConsumerUse) else c

    def consumer_roles(self) -> list[str]:
        return [r for r in (self.own_role(c) for c in self.consumers) if r is not None]

    def spent_for(self) -> list[str]:
        """The consumers this dataset is spent for: the plain `"spent"` role or the table's `spent = true`."""
        return [c for c, v in self.consumers.items()
                if (v.spent or v.role == "spent" if isinstance(v, ConsumerUse) else v == "spent")]


class DatasetsFile(Strict):
    schema_: Literal["steward.datasets/0.1"] = Field(alias="schema")
    datasets: dict[str, DatasetDef] = Field(default_factory=dict)
    consumers: dict[str, ConsumerPolicy] = Field(default_factory=dict)  # X02: per-consumer policies


class IntegrityError(Exception):
    pass


class SnapshotReadError(OSError):
    """An input could not be read while computing a snapshot."""

    def __str__(self) -> str:
        return f"cannot read snapshot input {self.filename!r} (errno {self.errno})"

    def __repr__(self) -> str:
        return f"{type(self).__name__}: {self}"


@contextmanager
def _snapshot_read(rel: str):
    try:
        yield
    except OSError as e:
        raise SnapshotReadError(e.errno, e.strerror, rel) from e


def _canon_hash(obj: Any) -> str:
    return "sha256:" + hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _is_snapshot_file(path: Path) -> bool:
    try:
        return stat.S_ISREG(path.stat().st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


def file_sha(root: Path, rel: str) -> str | None:
    p = root / rel
    with _snapshot_read(rel):
        return hashlib.sha256(p.read_bytes()).hexdigest() if _is_snapshot_file(p) else None


def cohort(root: Path, rel: str) -> dict[str, Any]:
    """An ID list as a set: sorted, unique, hashed. The IDs themselves are not stored in the ledger."""
    p = root / rel
    with _snapshot_read(rel):
        if not _is_snapshot_file(p):
            return {"sha256": None, "count": 0}
        ids = sorted({l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip()})
    return {"sha256": hashlib.sha256("\n".join(ids).encode()).hexdigest(), "count": len(ids), "ids_sha": [
        hashlib.sha256(i.encode()).hexdigest()[:16] for i in ids]}


def params(root: Path, rel: str, *, allow_missing: bool = False) -> dict[str, Any]:
    p = root / rel
    with _snapshot_read(rel):
        if not _is_snapshot_file(p):
            if allow_missing:
                return {}
            raise IntegrityError(f"parameter file {rel} not found")
        text = p.read_text(encoding="utf-8")
    data = tomllib.loads(text) if rel.endswith(".toml") else json.loads(text)
    flat: dict[str, Any] = {}

    def walk(prefix: str, v: Any) -> None:
        if isinstance(v, dict):
            for k in sorted(v):
                walk(f"{prefix}.{k}" if prefix else k, v[k])
        else:
            flat[prefix] = v
    walk("", data)
    return flat


def snapshot(root: Path, files: list[str], cohorts: list[str], params_file: str | None, contract: str | None) -> dict[str, Any]:
    snap = {
        "files": {f: file_sha(root, f) for f in sorted(files)},
        "cohorts": {c: cohort(root, c) for c in sorted(cohorts)},
        "params": {"file": params_file, "values": params(root, params_file) if params_file else {}},
        "contract": contract,
    }
    missing = [f for f, h in snap["files"].items() if h is None] + [c for c, v in snap["cohorts"].items() if v["sha256"] is None]
    if missing:
        raise IntegrityError(f"missing files: {missing}")
    snap["hash"] = _canon_hash({k: v for k, v in snap.items()})
    return snap


def recompute(root: Path, snap: dict[str, Any]) -> dict[str, Any]:
    params_file = snap["params"]["file"]
    return {
        "files": {f: file_sha(root, f) for f in snap["files"]},
        "cohorts": {c: cohort(root, c) for c in snap["cohorts"]},
        "params": {"file": params_file, "values": params(root, params_file, allow_missing=True) if params_file else {}},
        "contract": snap["contract"],
    }


def differences(frozen: dict[str, Any], now: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for f, h in frozen["files"].items():
        if now["files"].get(f) != h:
            out.append({"code": "protocol.drift", "path": f})
    for c, v in frozen["cohorts"].items():
        cur = now["cohorts"].get(c, {})
        if cur.get("sha256") != v["sha256"]:
            before, after = set(v.get("ids_sha", [])), set(cur.get("ids_sha", []))
            out.append({"code": "cohort.changed", "path": c,
                        "message": f"{len(after - before)} added, {len(before - after)} removed (IDs not shown)"})
    fv, nv = frozen["params"]["values"], now["params"]["values"]
    for k in sorted(set(fv) | set(nv)):
        if fv.get(k) != nv.get(k):
            out.append({"code": "params.changed", "field": k, "message": f"{fv.get(k)!r} -> {nv.get(k)!r}"})
    return out


# ---------------------------------------------------------------- ledger state
@dataclass
class State:
    frozen: dict[str, dict[str, Any]]  # name -> latest snapshot entry
    proposals: dict[str, dict[str, Any]]  # name -> latest unapplied proposal
    roles: dict[str, tuple[str, dict[str, Any]]]  # dataset -> (role, entry)
    entries: list[dict[str, Any]]
    intact: bool = True  # R21: the read these roles came from had no error and no torn tail


def state(root: Path, cfg: Any, *, read=None) -> State:
    v = (lverify(root / cfg.integrity.ledger) if read is None
         else verify_bytes(read(cfg.integrity.ledger) or b""))
    st = State({}, {}, {}, v.entries, not (v.errors or v.torn_tail))
    for e in v.entries:
        k = e.get("kind")
        if k in ("freeze", "amend", "supersede"):
            frozen = st.frozen.get(e["name"])
            st.frozen[e["name"]] = ({**e, "confirmatory": bool(frozen.get("confirmatory"))}
                                      if k == "amend" and frozen is not None and "confirmatory" not in e else e)
            st.proposals.pop(e["name"], None)
        elif k == "proposal":
            st.proposals[e["name"]] = e
        elif k == "seal":
            st.roles[e["dataset"]] = ("sealed", e)
        elif k == "unseal":
            st.roles[e["dataset"]] = ("spent", e)
    return st


def ledger(root: Path, cfg: Any) -> Ledger:
    return Ledger(root / cfg.integrity.ledger, "integrity", cfg.steward.repo_id)


def file_keys(root: Path, files: Iterable[str]) -> set[str]:
    return {os.path.abspath(root / f) for f in files}


def overlaps(root: Path, st: State, name: str, files: list[str]) -> Iterator[tuple[str, str]]:
    owners = sorted(st.frozen.items(), key=lambda item: item[1]["seq"], reverse=True)
    for owner, entry in owners:
        if owner != name:
            keys = file_keys(root, entry["snapshot"]["files"])
            for path in sorted(set(files)):
                if os.path.abspath(root / path) in keys:
                    yield path, owner


def supersede_object(previous: str, replacement: str) -> str:
    return _canon_hash({"supersedes": previous, "snapshot": replacement})


def _citation_sources(data: dict[str, Any], kind: str) -> Iterator[tuple[str | None, str | None]]:
    """Yield the paths and contract IDs declared in a paper or claim registry."""
    if kind == "values":
        for row in data.get("values", {}).values():
            yield row.get("source"), None
    elif kind == "displays":
        for row in data.get("displays", {}).values():
            for path in row.get("inputs", []):
                yield path, None
    elif kind == "claims":
        for row in data.get("claims", []):
            yield row.get("source"), row.get("contract")
    else:
        for row in data.get("contributions", []):
            refs = row.get("evidence", [])
            for ref in refs if isinstance(refs, list) else ():
                if ref.startswith("contract:"):
                    yield None, ref.removeprefix("contract:")


def _citation_git(root: Path, *args: str) -> bytes:
    try:
        cmd = git_run(root, *args)
    except (OSError, TimeoutExpired) as e:
        raise IntegrityError("cannot inspect Git history for frozen set citations") from e
    if cmd.returncode != 0:
        raise IntegrityError("cannot inspect Git history for frozen set citations")
    return cmd.stdout


def _citation_versions(root: Path, rel: str, head: str) -> Iterator[dict[str, Any]]:
    p = root / rel
    if p.is_file():
        yield tomllib.loads(p.read_text(encoding="utf-8"))
    if not head:
        return
    # The raw diff lists old and new blob IDs, including the last version of a deleted file.
    rel = os.path.relpath(p, root)
    changes = _citation_git(root, "log", "--format=", "--raw", "--no-abbrev", "--no-renames",
                            "--full-history", "-m", head, "--", f":(literal){rel}")
    seen = set()
    for line in changes.splitlines():
        if not line.startswith(b":"):
            continue
        old_mode, new_mode, old_blob, new_blob, _ = line[1:].split(maxsplit=4)
        for mode, blob in ((new_mode, new_blob), (old_mode, old_blob)):
            if mode.startswith(b"100") and blob not in seen:
                seen.add(blob)
                yield tomllib.loads(_citation_git(root, "cat-file", "blob", blob.decode()).decode("utf-8"))


def ever_cited(root: Path, cfg: Any, st: State, name: str) -> bool:
    from .models import PaperSection

    files, contracts = set(), set()
    for entry in reversed(st.entries):
        if entry.get("name") != name or entry.get("kind") not in ("freeze", "amend", "supersede"):
            continue
        if entry.get("cited"):
            return True
        snap = entry["snapshot"]
        files.update(file_keys(root, snap["files"]))
        files.update(file_keys(root, snap["cohorts"]))
        if snap["params"]["file"]:
            files.update(file_keys(root, [snap["params"]["file"]]))
        if snap["contract"]:
            contracts.add(snap["contract"])

    try:
        rev = git_run(root, "rev-parse", "--verify", "--quiet", "HEAD")
        if rev.returncode != 0:
            if (root / ".git").exists():
                _citation_git(root, "symbolic-ref", "HEAD")
                if _citation_git(root, "rev-list", "--all", "-1").strip():
                    raise IntegrityError("cannot inspect Git history for frozen set citations")
        head = rev.stdout.decode().strip() if rev.returncode == 0 else ""
        registries: dict[tuple[str, str], None] = {}

        def add_registries(papers, evidence):
            for pp in papers.values():
                for kind in ("spec", "values", "displays"):
                    registries[(pp.rel(getattr(pp, kind)), kind)] = None
            if evidence is not None:
                registries[(evidence, "claims")] = None

        add_registries(cfg.paper, cfg.evidence.claims if cfg.evidence else None)
        for config in _citation_versions(root, "steward.toml", head):
            papers = {key: PaperSection.model_validate(value) for key, value in config.get("paper", {}).items()}
            evidence = config.get("evidence")
            add_registries(papers, evidence.get("claims", "development/claims.toml") if evidence is not None else None)
        for rel, kind in registries:
            for data in _citation_versions(root, rel, head):
                for path, contract in _citation_sources(data, kind):
                    if contract in contracts or (path and os.path.abspath(root / path) in files):
                        return True
    except (OSError, ValueError, AttributeError, TypeError, TimeoutExpired, RecursionError) as e:
        raise IntegrityError("cannot read paper or claim records to determine frozen set citations") from e
    return False


def load_datasets(root: Path, cfg: Any) -> DatasetsFile | None:
    p = root / cfg.integrity.datasets
    if not p.is_file():
        return None
    return DatasetsFile.model_validate(tomllib.loads(p.read_text(encoding="utf-8")))


def dataset_files(root: Path, d: DatasetDef) -> list[str]:
    return [r for r in iter_repo_files(root) if any(glob_match(r, p) for p in d.paths)]


def dataset_hash(root: Path, d: DatasetDef, *, fingerprints: list[tuple[str, str | None]] | None = None) -> str | None:
    if fingerprints is None:
        fingerprints = [(f, file_sha(root, f)) for f in dataset_files(root, d)]
    return _canon_hash(fingerprints) if fingerprints else None


def sealed_owner(root: Path, cfg: Any, rel: str, *, read=None, hash_file=None) -> str | None:
    """The sealed dataset a path belongs to (by path pattern or by content hash), or None."""
    if getattr(cfg, "integrity", None) is None:
        return None
    if read is None:
        try:
            ds = load_datasets(root, cfg)
        except Exception:
            return None
    else:
        data = read(cfg.integrity.datasets)
        ds = DatasetsFile.model_validate(tomllib.loads(data.decode("utf-8"))) if data is not None else None
    if ds is None:
        return None
    st = state(root, cfg, read=read)
    # R21: the same resolution as `access`: the ledger's latest role wins; the declared role counts without one
    sealed = {n for n, (role, _) in st.roles.items() if role == "sealed"}
    sealed |= {n for n, d in ds.datasets.items() if d.role == "sealed" and n not in st.roles}
    if not st.intact:
        sealed |= set(ds.datasets)  # an unusable ledger: every dataset is treated as sealed
    def digest(path: str) -> str | None:
        if hash_file is not None:
            return hash_file(path)
        if read is None:
            return file_sha(root, path)
        data = read(path)
        return hashlib.sha256(data).hexdigest() if data is not None else None

    h = digest(rel)
    for n in sorted(sealed):
        d = ds.datasets.get(n)
        if d is None:
            continue
        if any(glob_match(rel, p) for p in d.paths):
            return n
        if h and any(h == digest(f) for f in dataset_files(root, d)):
            return n
    return None


def access(root: Path, cfg: Any, name: str, consumer: str, use: str) -> tuple[bool, str]:
    """May `consumer` use dataset `name` for `use` (develop | confirm | metadata)? (REQ-007, X02)
    Spent anywhere is never confirmatory again; sealed and reserved deny develop and confirm; census-only allows
    metadata only; development data never confirms. X02: an `unclear` role closes develop and confirm to consumers
    without a role of their own; a consumer's own `spent` or `excluded` closes its own use; a consumer's
    `deny_develop_if_spent_for` closes develop on data spent for the listed consumers; and every linked dataset must
    allow the same use."""
    ds = load_datasets(root, cfg)
    if ds is None or name not in ds.datasets:
        raise IntegrityError(f"no dataset {name!r} in {cfg.integrity.datasets}")
    st = state(root, cfg)  # R21: one read, verified, is the source of the roles
    if not st.intact:  # Q33: an unusable ledger gives no answer, never an "allow"
        raise IntegrityError(f"{cfg.integrity.ledger} is not intact: access cannot be decided")
    return _access(ds, st, name, consumer, use, (name,))


def _access(ds: DatasetsFile, st: State, name: str, consumer: str, use: str, seen: tuple[str, ...]) -> tuple[bool, str]:
    d = ds.datasets[name]
    ledger_role = st.roles.get(name, (None, None))[0]
    own = d.own_role(consumer)
    entry = d.consumers.get(consumer)
    role = own or ledger_role or d.role
    # Q33: an active seal (the ledger's, or the declared role) holds for every consumer, as the run input check does
    if ledger_role == "sealed" or (ledger_role is None and d.role == "sealed"):
        role = "sealed"
    spent_for = d.spent_for()
    spent_all = "spent" in (d.role, ledger_role)
    spent = spent_all or bool(spent_for)
    if use == "metadata":
        return True, f"{role}: metadata may be read"
    if isinstance(entry, ConsumerUse) and entry.excluded:
        return False, f"excluded for {consumer}: closed to its own use"
    if isinstance(entry, ConsumerUse) and entry.spent:
        return False, f"spent for {consumer}: closed to its own use"
    if role != "sealed" and own is None and (d.role == "unclear" or "unclear" in d.consumer_roles()):
        role = "unclear"
    if role == "unclear":
        return False, f"unclear for {consumer}: record its role first"
    if role == "census-only":
        return False, "census-only: metadata only, never the data"
    if role in ("sealed", "reserved"):
        return False, f"{role} for {consumer}" + (": unseal it with a signed authorization first" if role == "sealed"
                                                   else ": kept for a later design")
    if use == "develop":
        policy = ds.consumers.get(consumer)
        if policy is not None and policy.deny_develop_if_spent_for:
            listed = policy.deny_develop_if_spent_for
            hit = sorted(c for c in spent_for if "*" in listed or c in listed)
            if spent_all or hit:
                return False, ("spent" + (f" for {', '.join(hit)}" if hit and not spent_all else "")
                               + f": {consumer} denies develop on data spent for {', '.join(listed)}")
    if use == "confirm":
        if spent:
            return False, "spent" + (f" for {', '.join(spent_for)}" if spent_for else "") + ": never confirmatory again"
        if role == "development":
            return False, "development data cannot confirm"
    for link in d.links:
        if link in seen:
            continue  # a link back to a dataset already on this path adds nothing
        if link not in ds.datasets:
            return False, f"linked to {link}, which is not declared"
        ok, why = _access(ds, st, link, consumer, use, (*seen, link))
        if not ok:
            return False, f"linked to {link}: {why}"
    return True, f"{role}: {use} allowed"


def decision_logs(root: Path, cfg: Any) -> list[str]:
    return cfg.integrity.decision_logs(root) if getattr(cfg, "integrity", None) else \
        [f"{cfg.paths.records.rstrip('/')}/DECISIONS.md"]


def decision_heading(root: Path, cfg: Any, text: str | None) -> str | None:
    """The decisions log that holds an entry whose heading is exactly `## <text>`, or None. A mention in a body, a
    proposal or a quote does not count (review of 0.9.0, Q23, Q24, Q30)."""
    if not text or not text.strip():
        return None
    want = "## " + text.strip()
    for rel in decision_logs(root, cfg):
        p = root / rel
        if not p.is_file() or p.is_symlink():
            continue
        fenced = False
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lstrip().startswith(("```", "~~~")):  # R13: a heading in a code example is not an entry
                fenced = not fenced
            elif not fenced and line.rstrip() == want:
                return rel
    return None


def decision_present(root: Path, cfg: Any, ref: str | None) -> bool:
    if not ref:
        return False
    return any((root / p).is_file() and ref in (root / p).read_text(encoding="utf-8")
               for p in cfg.integrity.decision_logs(root))



# ---------------------------------------------------------------- decisions log format (0.8.1, AR-06)
_HEADING = __import__("re").compile(r"^## (\d{4}-\d{2}-\d{2}): \S")


def decision_entries(text: str) -> list[tuple[int, str, list[str]]]:
    """(line, heading, body lines) for each `## YYYY-MM-DD: title` entry. The template's own placeholder heading
    (`## YYYY-MM-DD: …`) is the example, not an entry."""
    out: list[tuple[int, str, list[str]]] = []
    for n, line in enumerate(text.splitlines(), start=1):
        if line.startswith("## "):
            if line.startswith("## YYYY-MM-DD"):
                out.append((n, "", []))  # the template's example: skipped below
                continue
            out.append((n, line, []))
        elif out:
            out[-1][2].append(line)
    return [e for e in out if e[1]]


def entry_fields(body: list[str]) -> dict[str, str]:
    """Each `- **Field:**` with its text: the rest of its line plus the indented continuation lines and nested list
    items below it, up to the next field (DEF-021). The first occurrence of a field counts."""
    import re

    fields: dict[str, str] = {}
    cur: str | None = None
    for line in body:
        m = re.match(r"^- \*\*([A-Za-z][\w ]*):\*\*\s?(.*)$", line)
        if m:
            cur = m.group(1)
            fields.setdefault(cur, m.group(2).strip())
            continue
        if cur is not None and (line.startswith((" ", "\t")) or not line.strip()):
            if line.strip() and fields.get(cur) is not None:
                fields[cur] = (fields[cur] + " " + line.strip()).strip()
            continue
        cur = None  # a line at the left margin that is not a field ends the block
    return fields


def entry_problems(heading: str, body: list[str]) -> list[str]:
    import re

    problems = []
    if not _HEADING.match(heading):
        problems.append("the heading is not `## YYYY-MM-DD: title`")
    fields = entry_fields(body)
    quote = fields.get("Quote", "")
    if not re.match(r'^("|“|not recorded verbatim \(source: .+\))', quote, re.S):
        problems.append('no quote (`- **Quote:** "…"`, or `not recorded verbatim (source: …)`)')
    for part in ("Decision", "Consequences"):
        if not fields.get(part, "").strip():
            problems.append(f"no `- **{part}:**` line")
    return problems
