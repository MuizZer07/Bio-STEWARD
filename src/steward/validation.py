"""Validation records (0.25.0, C16): how a claim was tested by other means, and what came out of it.

One TOML file per validation, ``development/validation/<ID>.toml`` (``steward.validation/0.1``): the claim and where
it is made (a claim-map entry, a values-registry key or a paper section), the study it comes from, the kind of
validation, where the evidence is (a file in the repository with its SHA-256, an accession, a DOI, or planned), the
outcome, when and by whom it was recorded, and the earlier record it supersedes.

R-90 (advisory) checks that each record is well formed and that its claim, study and evidence exist, with the file's
hash unchanged. An outcome changes only through a new record that supersedes the old one: a committed record that is
edited or deleted is a finding, by the method R-38 applies to the decisions log. A current ``contradicts`` outcome
stays visible: in R-90, in R-40's claim-map result and in ``steward path``; a paper that still states the claim is
flagged until a later record supersedes the contradiction or the paper names the record's ID. With
``[gates.<name>] require_validated = true``, the gate includes R-90 and each claim in the claim map needs a
current validation past ``planned``.

Steward records these facts and checks them for completeness and for honesty over time. It never judges the
evidence or the biology.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, ValidationError, field_validator, model_validator

from .models import Hex64, Strict, Text
from .newest import id_key, newest_first

TAG = "steward.validation/0.1"
LIST_TAG = "steward.validations/0.1"
KINDS = ("orthogonal_assay", "independent_cohort", "replication", "perturbation", "literature", "simulation", "other")
OUTCOMES = ("planned", "running", "supports", "contradicts", "inconclusive")
DECIDED = ("supports", "contradicts", "inconclusive")
ID = re.compile(r"^[A-Z][A-Z0-9]{0,9}-\d{1,6}$")
DOI = re.compile(r"^10\.\d{4,9}/\S+$")
ACCESSION = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{1,63}$")
_HEADING_MD = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_HEADING_TEX = re.compile(r"\\(?:sub){0,2}section\*?\{([^}]*)\}")


class ClaimRef(Strict):
    """The claim in one sentence, and where it is made: exactly one of a claim-map entry, a values-registry key, or a
    paper section (`paper` with `section`)."""
    text: Text
    claim_map: str | None = None
    value: str | None = None
    paper: str | None = None
    section: str | None = None

    @model_validator(mode="after")
    def _one_place(self) -> "ClaimRef":
        given = [k for k in ("claim_map", "value", "paper") if getattr(self, k)]
        if len(given) != 1:
            raise ValueError("say where the claim is made with exactly one of claim_map, value, or paper (+ section)")
        if (self.paper is None) != (self.section is None):
            raise ValueError("a paper section needs both paper and section")
        return self

    def identity(self) -> tuple[str, ...]:
        if self.claim_map:
            return ("claim_map", self.claim_map)
        if self.value:
            return ("value", self.value)
        return ("paper", self.paper or "", _norm(self.section or ""))


class EvidenceRef(Strict):
    """Where the evidence is: exactly one of a repository file (with its SHA-256 when recorded), an accession, a DOI,
    or `planned = true`."""
    file: str | None = None
    sha256: Hex64 | None = None
    accession: str | None = None
    doi: str | None = None
    planned: bool = False

    @model_validator(mode="after")
    def _one_source(self) -> "EvidenceRef":
        given = [k for k in ("file", "accession", "doi") if getattr(self, k)] + (["planned"] if self.planned else [])
        if len(given) != 1:
            raise ValueError("give exactly one of file (+ sha256), accession, doi, or planned = true")
        if (self.file is None) != (self.sha256 is None):
            raise ValueError("a file needs its sha256, recorded when the evidence was recorded")
        if self.file is not None:
            from .fsutil import escapes_root

            if escapes_root(self.file) or self.file.startswith("./") or "//" in self.file:
                raise ValueError("the file is a path inside the repository")
        if self.doi is not None and not DOI.match(self.doi):
            raise ValueError("a DOI starts with 10.<registrant>/")
        if self.accession is not None and not ACCESSION.match(self.accession):
            raise ValueError("an accession is letters, digits, '_', '.', ':' or '-'")
        return self

    def describe(self) -> tuple[str, str | None]:
        if self.file:
            return "file", self.file
        if self.accession:
            return "accession", self.accession
        if self.doi:
            return "doi", self.doi
        return "planned", None


class ValidationFile(Strict):
    """One validation of one claim: its kind, its evidence and its outcome. Superseded, never edited."""
    schema_: Literal["steward.validation/0.1"] = Field(alias="schema")
    id: Text
    claim: ClaimRef
    study: Text
    kind: Literal["orthogonal_assay", "independent_cohort", "replication", "perturbation", "literature", "simulation",
                  "other"]
    note: str = ""  # required when kind = "other"
    evidence: EvidenceRef
    outcome: Literal["planned", "running", "supports", "contradicts", "inconclusive"]
    dated: date
    by: Text  # a person, or an agent
    model: str = ""  # the agent's exact model ID, as the signature rules ask
    supersedes: str = ""

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not ID.match(v):
            raise ValueError("an ID is a prefix and a number, as for tasks (for example VAL-003)")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> "ValidationFile":
        if self.kind == "other" and not self.note.strip():
            raise ValueError("kind = \"other\" needs a note that says what kind")
        if self.outcome in DECIDED and self.evidence.planned:
            raise ValueError(f"outcome {self.outcome!r} needs its evidence, not planned")
        if self.supersedes and self.supersedes == self.id:
            raise ValueError("a record cannot supersede itself")
        if self.supersedes and not ID.match(self.supersedes):
            raise ValueError("supersedes names a record ID (for example VAL-002)")
        return self

    def where(self) -> str:
        c = self.claim
        if c.claim_map:
            return f"claim_map:{c.claim_map}"
        if c.value:
            return f"value:{c.value}"
        return f"paper:{c.paper}#{c.section}"


class RecordError(ValueError):
    """A record that cannot be created or read; the message says why."""


@dataclass
class Record:
    rel: str
    rec: ValidationFile
    superseded_by: list[str] = field(default_factory=list)

    @property
    def current(self) -> bool:
        return not self.superseded_by


@dataclass
class Book:
    dir: str
    paths: list[str]  # every record file, read or not
    records: list[Record]  # the readable records, by natural ID
    invalid: list[dict[str, str]]  # {path, error}, by path

    def by_id(self) -> dict[str, Record]:
        return {r.rec.id: r for r in self.records}

    def current(self) -> list[Record]:
        return [r for r in self.records if r.current]

    def contradictions(self) -> list[Record]:
        return [r for r in self.current() if r.rec.outcome == "contradicts"]


def _same_claim_target(rec: ValidationFile, ids: dict[str, Record]) -> Record | None:
    target = ids.get(rec.supersedes)
    if target is not None and target.rec.claim.identity() == rec.claim.identity():
        return target
    return None


def validation_dir(cfg: Any) -> str:
    if cfg is not None and getattr(cfg, "validation", None) is not None:
        return cfg.validation.dir.rstrip("/")
    records = cfg.paths.records.rstrip("/") if cfg is not None else "development"
    return f"{records}/validation"


def _first_error(e: ValidationError) -> str:
    err = e.errors()[0]
    where = ".".join(str(x) for x in err.get("loc", ())) or "record"
    return f"{where}: {err.get('msg', 'invalid')}"


def _regular(root: Path, rel: str) -> bool:
    p = root / rel
    try:
        return not p.is_symlink() and p.is_file()
    except OSError:
        return False


def load(root: Path, cfg: Any, read: Any = None) -> Book:
    """Every record of the validation folder. `read(rel) -> bytes` reads through a check's snapshot when given."""
    from .records import _toml_files, read_rel

    base = validation_dir(cfg)
    paths = sorted((rel for rel in _toml_files(root, base) if _regular(root, rel)), key=lambda r: id_key(Path(r).stem))
    records: list[Record] = []
    invalid: list[dict[str, str]] = []
    for rel in paths:
        try:
            raw = read(rel) if read is not None else read_rel(root, rel)
            data = tomllib.loads(raw.decode("utf-8"))
        except (OSError, UnicodeDecodeError, ValueError, RecursionError) as e:
            invalid.append({"path": rel, "error": f"cannot be read: {str(e).splitlines()[0] if str(e) else 'invalid'}"})
            continue
        try:
            rec = ValidationFile.model_validate(data)
        except ValidationError as e:
            invalid.append({"path": rel, "error": _first_error(e)})
            continue
        if rec.id != Path(rel).stem:
            invalid.append({"path": rel, "error": f"id is {rec.id!r}, not the file name's {Path(rel).stem!r}"})
            continue
        records.append(Record(rel, rec))
    ids = {r.rec.id: r for r in records}
    for r in records:
        target = _same_claim_target(r.rec, ids)
        if target is not None:
            target.superseded_by.append(r.rec.id)
    for r in records:
        r.superseded_by.sort(key=id_key, reverse=True)
    return Book(base, paths, records, sorted(invalid, key=lambda x: x["path"]))


# ---------------------------------------------------------------- the document (list and show)
def _evidence_state(root: Path, ev: EvidenceRef) -> str | None:
    from .fsutil import sha256_bytes

    if not ev.file:
        return None
    if not _regular(root, ev.file):
        return "missing"
    try:
        return "match" if sha256_bytes((root / ev.file).read_bytes()) == ev.sha256 else "changed"
    except OSError:
        return "missing"


def record_doc(root: Path, r: Record) -> dict[str, Any]:
    rec = r.rec
    kind, ref = rec.evidence.describe()
    return {
        "id": rec.id, "path": r.rel, "dated": rec.dated.isoformat(), "by": rec.by, "model": rec.model or None,
        "kind": rec.kind, "note": rec.note or None, "outcome": rec.outcome,
        "claim": {"text": rec.claim.text, "where": rec.where()},
        "study": rec.study,
        "evidence": {"kind": kind, "ref": ref, "sha256": rec.evidence.sha256,
                     "state": _evidence_state(root, rec.evidence)},
        "supersedes": rec.supersedes or None, "superseded_by": list(r.superseded_by), "current": r.current,
    }


def _newest(records: list[Record]) -> list[Record]:
    return newest_first(records, lambda r: r.rec.dated, lambda r: r.rec.id)


def document(root: Path, cfg: Any, rid: str | None = None) -> dict[str, Any]:
    """The records newest first (by date, then natural ID, highest first), each claim with its outcomes, and the
    current contradictions. With `rid`, that one record."""
    book = load(root, cfg)
    records = _newest(book.records)
    if rid is not None:
        hit = [r for r in records if r.rec.id == rid]
        if not hit:
            bad = next((x for x in book.invalid if Path(x["path"]).stem == rid), None)
            raise RecordError(f"{bad['path']}: {bad['error']}" if bad else
                                   f"no validation record {rid!r} in {book.dir}/")
        records = hit
    claims: dict[tuple[str, ...], dict[str, Any]] = {}
    for r in records:  # newest first, so each claim's first record is its newest
        c = claims.setdefault(r.rec.claim.identity(), {"where": r.rec.where(), "text": r.rec.claim.text,
                                                        "records": [], "current": [], "contradicted": False})
        c["records"].append(r.rec.id)
        if r.current:
            c["current"].append({"id": r.rec.id, "outcome": r.rec.outcome})
            c["contradicted"] = c["contradicted"] or r.rec.outcome == "contradicts"
    return {
        "dir": book.dir,
        "records": [record_doc(root, r) for r in records],
        "claims": list(claims.values()),
        "contradictions": [r.rec.id for r in records if r.current and r.rec.outcome == "contradicts"],
        "invalid": [] if rid is not None else book.invalid,
    }


def render(doc: dict[str, Any]) -> str:
    if not doc["records"] and not doc["invalid"]:
        return f"no validation record in {doc['dir']}/ (steward validation new --claim \"…\" …)"
    out = []
    for r in doc["records"]:
        state = r["outcome"].upper() if r["outcome"] == "contradicts" else r["outcome"]
        later = f"  superseded by {', '.join(r['superseded_by'])}" if r["superseded_by"] else ""
        ev = r["evidence"]
        evidence = ev["kind"] if ev["ref"] is None else f"{ev['kind']} {ev['ref']}"
        if ev["state"] in ("missing", "changed"):
            evidence += f" ({ev['state']})"
        out.append(f"{r['id']}  {r['dated']}  {state}{later}  {r['path']}")
        out.append(f"  {r['claim']['text']} ({r['claim']['where']}; study {r['study']})")
        out.append(f"  {r['kind'].replace('_', ' ')} · evidence {evidence} · by {r['by']}"
                   + (f" ({r['model']})" if r["model"] else ""))
    for bad in doc["invalid"]:
        out.append(f"INVALID  {bad['path']}: {bad['error']}")
    if doc["contradictions"]:
        out.append(f"contradicted: {', '.join(doc['contradictions'])} (kept visible until a later record supersedes it)")
    return "\n".join(out)


# ---------------------------------------------------------------- new
def next_id(book: Book, prefix: str = "VAL") -> str:
    numbers = [int(Path(p).stem.split("-", 1)[1]) for p in book.paths
               if re.fullmatch(rf"{re.escape(prefix)}-\d{{1,6}}", Path(p).stem)]
    return f"{prefix}-{max(numbers, default=0) + 1:03d}"


def _s(v: str) -> str:
    return json.dumps(v, ensure_ascii=False)


def new(root: Path, cfg: Any, *, claim: str, where: dict[str, str], study: str, kind: str, outcome: str,
        by: str, dated: date, evidence: dict[str, Any], note: str = "", model: str = "", supersedes: str = "",
        rid: str | None = None) -> str:
    """Write one new record; nothing else is written, and an existing file is never overwritten."""
    from .fsutil import safe_write, sha256_bytes

    book = load(root, cfg)
    rid = rid or next_id(book)
    rel = f"{book.dir}/{rid}.toml"
    if (root / rel).exists() or (root / rel).is_symlink():
        raise RecordError(f"{rel} exists; a record is never overwritten (supersede it with a new one)")
    ids = book.by_id()
    if supersedes and supersedes not in ids:
        raise RecordError(f"--supersedes {supersedes}: no such record in {book.dir}/")
    ev = dict(evidence)
    if ev.get("file"):
        if not _regular(root, ev["file"]):
            raise RecordError(f"{ev['file']}: the evidence file is missing (or is a link)")
        ev["sha256"] = sha256_bytes((root / ev["file"]).read_bytes())
    lines = [f'schema = "{TAG}"', f"id = {_s(rid)}", f"dated = {dated.isoformat()}",
             f"by = {_s(by)}", f"model = {_s(model)}",
             f"# {', '.join(KINDS)} (other: say what in note)",
             f"kind = {_s(kind)}", f"note = {_s(note)}",
             f"# {', '.join(OUTCOMES)}; an outcome changes only by a new record that supersedes this one",
             f"outcome = {_s(outcome)}", f"supersedes = {_s(supersedes)}", f"study = {_s(study)}", "",
             "[claim]", f"text = {_s(claim)}"]
    lines += [f"{k} = {_s(v)}" for k, v in where.items()]
    lines += ["", "[evidence]"]
    lines += [f"{k} = {'true' if v is True else _s(v)}" for k, v in ev.items()]
    body = "\n".join(lines) + "\n"
    try:
        rec = ValidationFile.model_validate(tomllib.loads(body))
    except ValidationError as e:
        raise RecordError(_first_error(e)) from e
    if supersedes and _same_claim_target(rec, ids) is None:
        raise RecordError(f"--supersedes {supersedes}: that record refers to a different claim")
    safe_write(root, rel, body.encode("utf-8"), exclusive=True)
    return rel


# ---------------------------------------------------------------- R-90
def _history(ctx: Any, base: str, causes: list, details: list) -> None:
    """Every record HEAD's history ever held keeps its first committed bytes: in each later commit and in the
    working tree. An edit or a deletion is a finding (the method R-38 applies to the decisions log)."""
    from .fsutil import git_run
    from .status import Status

    try:
        if git_run(ctx.root, "rev-parse", "--verify", "--quiet", "HEAD").returncode != 0:
            return  # nothing committed yet (or no git): every record is new
        log = git_run(ctx.root, "log", "--format=", "--name-only", "-z", "--no-renames", "--relative", "HEAD",
                      "--", base, timeout=120)
    except OSError:
        log = None
    if log is None or log.returncode != 0:
        causes.append(Status.UNKNOWN)
        details.append({"code": "R-90.history_unavailable", "path": base,
                        "message": "git could not list the validation records in history"})
        return
    names = sorted({n for n in log.stdout.decode("utf-8", errors="replace").replace("\n", "\0").split("\0")
                    if n.startswith(base + "/") and n.endswith(".toml") and "/" not in n[len(base) + 1:]})
    for rel in names:
        revs = git_run(ctx.root, "rev-list", "--reverse", "HEAD", "--", rel, text=True, timeout=60)
        if revs.returncode != 0:
            causes.append(Status.UNKNOWN)
            details.append({"code": "R-90.history_unavailable", "path": rel,
                            "message": "git could not list the record's history"})
            continue
        first = None
        for c in revs.stdout.split():
            got = git_run(ctx.root, "cat-file", "blob", f"{c}:./{rel}", timeout=20)
            blob = got.stdout if got.returncode == 0 else None
            if first is None:
                first = blob
                continue
            if blob is None:
                causes.append(Status.FAIL)
                details.append({"code": "R-90.record_removed", "path": rel, "value": c[:12],
                                "message": "a committed validation record was deleted; supersede it instead"})
                break
            if blob != first:
                causes.append(Status.FAIL)
                details.append({"code": "R-90.record_edited", "path": rel, "value": c[:12],
                                "message": "a committed validation record was edited; record a new one that supersedes it"})
                break
        else:
            if first is None:
                continue
            if not _regular(ctx.root, rel):
                causes.append(Status.FAIL)
                details.append({"code": "R-90.record_removed", "path": rel,
                                "message": "a committed validation record is missing from the working tree"})
            elif ctx.read(rel) != first:
                causes.append(Status.FAIL)
                details.append({"code": "R-90.record_edited", "path": rel,
                                "message": "a committed validation record was edited; record a new one that supersedes it"})


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


@dataclass
class _Paper:
    name: str
    sources: dict[str, str]  # path -> text
    keys: set[str]  # value keys the text uses
    headings: list[str]
    values: set[str] | None  # the registry's keys; None without a readable registry


def _papers(ctx: Any) -> dict[str, _Paper]:
    from . import rules as rl
    from .fsutil import matching_files

    out = {}
    for name, pp in sorted(ctx.config.paper.items()):
        gen = pp.rel(pp.resolved_values_out())
        sources = {}
        for rel in matching_files(ctx.root, [pp.rel(g) for g in pp.resolved_sources()]):
            if rel == gen or rel.endswith(".docx"):
                continue
            try:
                sources[rel] = ctx.read(rel).decode("utf-8")
            except (OSError, UnicodeDecodeError):
                continue
        headings = []
        for rel, text in sources.items():
            for line in text.splitlines():
                if rel.endswith(".tex"):
                    headings += _HEADING_TEX.findall(rl._TEX_COMMENT.sub("", line))
                elif (m := _HEADING_MD.match(line)):
                    headings.append(m.group(1))
        vf, _, _ = rl._load_values(ctx, name, pp)
        out[name] = _Paper(name, sources, {k for _, _, k in rl._value_refs(ctx, pp)}, headings,
                           set(vf.values) if vf is not None else None)
    return out


def _claim_map(ctx: Any) -> tuple[list[Any] | None, str | None]:
    """(the claim map's claims, its path); claims None when it is not configured, absent or unreadable."""
    from . import evidence as ev

    if ctx.config.evidence is None:
        return None, None
    rel = ctx.config.evidence.claims
    if not _regular(ctx.root, rel):
        return None, rel
    try:
        return ev.ClaimsFile.model_validate(tomllib.loads(ctx.read(rel).decode("utf-8"))).claims, rel
    except (OSError, UnicodeDecodeError, ValueError, RecursionError, ValidationError):
        return None, rel


def _states(rec: ValidationFile, claims: list[Any] | None, papers: dict[str, _Paper]) -> list[str]:
    """The papers that still state the claim: they use its value key (directly or through its claim-map entry),
    keep the section it is made in, or contain its sentence."""
    c = rec.claim
    keys = {c.value} if c.value else set()
    if c.claim_map and claims:
        keys |= {x.value_key for x in claims if x.id == c.claim_map and x.value_key}
    sentence = _norm(c.text)
    out = []
    for name, p in papers.items():
        section = c.paper == name and any(_norm(c.section or "") == _norm(h) for h in p.headings)
        if keys & p.keys or section or any(sentence in _norm(t) for t in p.sources.values()):
            out.append(name)
    return out


def _acknowledges(p: _Paper, rid: str) -> bool:
    pat = re.compile(rf"(?<![A-Za-z0-9-]){re.escape(rid)}(?![0-9])")
    return any(pat.search(t) for t in p.sources.values())


def contradicted_claims(ctx: Any) -> list[dict[str, str]]:
    """The claim-map entries with a current contradicting validation (for R-40's claim-map result): {claim, record}."""
    book = load(ctx.root, ctx.config, ctx.read)
    claims, _ = _claim_map(ctx)
    out = []
    for r in book.contradictions():
        c = r.rec.claim
        ids = [c.claim_map] if c.claim_map else [x.id for x in claims or [] if c.value and x.value_key == c.value]
        out += [{"claim": i, "record": r.rec.id, "path": r.rel} for i in ids]
    return sorted(out, key=lambda x: (id_key(x["claim"]), id_key(x["record"])))


def r90(ctx: Any) -> list:
    from .rules import result
    from .status import Status, combine

    cfg = ctx.config
    book = load(ctx.root, cfg, ctx.read)
    require = ctx.require_validated
    if require is None:
        require = bool(cfg.validation and cfg.validation.require_validated)
    if not book.paths and not require:
        causes: list = []
        details: list = []
        _history(ctx, book.dir, causes, details)  # every record deleted is still a finding
        if not details:
            return [result("R-90", book.dir, Status.NOT_APPLICABLE, "no validation records")]
        return [result("R-90", book.dir, combine(causes), "a committed validation record was edited or deleted",
                       details)]
    causes, details = [], []

    def bad(code: str, status: Status = Status.FAIL, **kw: Any) -> None:
        causes.append(status)
        details.append({"code": f"R-90.{code}", **kw})

    for x in book.invalid:
        bad("invalid", path=x["path"], message=x["error"])
    _history(ctx, book.dir, causes, details)
    from .models import StudiesSection

    studies = (cfg.studies.dir if cfg.studies else StudiesSection().dir).rstrip("/")
    claims, claims_rel = _claim_map(ctx)
    papers = _papers(ctx) if cfg.paper else {}
    ids = book.by_id()
    for r in book.records:
        rec, rel = r.rec, r.rel
        c = rec.claim
        if c.claim_map:
            if claims_rel is None:
                bad("claim_missing", path=rel, value=rec.id, message="the claim names a claim-map entry, but "
                    "[evidence] is not configured")
            elif claims is None:
                bad("claim_map_unreadable", Status.UNKNOWN, path=rel, value=rec.id,
                    message=f"{claims_rel} is missing or invalid (R-40)")
            elif not any(x.id == c.claim_map for x in claims):
                bad("claim_missing", path=rel, value=rec.id, message=f"no claim {c.claim_map!r} in {claims_rel}")
        elif c.value:
            if not any(p.values and c.value in p.values for p in papers.values()):
                bad("claim_missing", path=rel, value=rec.id, message=f"no value key {c.value!r} in a values registry")
        elif c.paper not in papers:
            bad("claim_missing", path=rel, value=rec.id, message=f"no paper {c.paper!r} in steward.toml")
        elif not any(_norm(c.section or "") == _norm(h) for h in papers[c.paper].headings):
            bad("claim_missing", path=rel, value=rec.id, message=f"paper {c.paper!r} has no section {c.section!r}")
        if not _regular(ctx.root, f"{studies}/{rec.study}.toml"):
            bad("study_missing", path=rel, value=rec.id, message=f"no study record {studies}/{rec.study}.toml (R-75)")
        state = _evidence_state(ctx.root, rec.evidence)
        if state == "missing":
            bad("evidence_missing", path=rel, value=rec.id, message=f"{rec.evidence.file} is missing")
        elif state == "changed":
            bad("evidence_changed", path=rel, value=rec.id,
                message=f"{rec.evidence.file} no longer has the SHA-256 recorded with the validation")
        if rec.supersedes and rec.supersedes not in ids:
            bad("supersedes_unknown", path=rel, value=rec.id, message=f"no record {rec.supersedes!r} to supersede")
        elif rec.supersedes and _same_claim_target(rec, ids) is None:
            bad("supersedes_claim_mismatch", path=rel, value=rec.id,
                message=f"record {rec.supersedes!r} refers to a different claim")
        if len(r.superseded_by) > 1:
            bad("superseded_twice", Status.INCOMPLETE, path=rel, value=rec.id,
                message=f"superseded by {', '.join(r.superseded_by)}: say which one stands with a new record")
    seen: set[str] = set()
    for r in book.records:  # a supersession loop leaves no current record for the claim
        chain, cur = [], r
        while cur is not None and cur.rec.id not in chain:
            chain.append(cur.rec.id)
            cur = _same_claim_target(cur.rec, ids)
        if cur is not None and cur.rec.id not in seen:
            seen.update(chain)
            bad("supersedes_loop", path=r.rel, value=r.rec.id, message="the supersedes chain returns to itself")
    for r in _newest(book.contradictions()):
        rec = r.rec
        details.append({"code": "R-90.contradicts", "path": r.rel, "value": rec.id,
                        "message": f"{rec.where()}: {rec.claim.text}"})
        for name in _states(rec, claims, papers):
            if not _acknowledges(papers[name], rec.id):
                bad("paper_states_contradicted", Status.INCOMPLETE, path=r.rel, value=rec.id,
                    message=f"paper '{name}' still states a claim {rec.id} contradicts; supersede the record, or "
                            f"say so in the paper and name {rec.id}")
    if claims:
        validated = set()
        for r in book.current():
            if r.rec.outcome == "planned":
                continue
            validated.add(r.rec.claim.claim_map)
            validated |= {x.id for x in claims if r.rec.claim.value and x.value_key == r.rec.claim.value}
        for x in claims:
            if x.id not in validated:
                details.append({"code": "R-90.claim_unvalidated", "path": claims_rel, "value": x.id,
                                "message": "no current validation of this claim is past planned"})
                if require:
                    causes.append(Status.INCOMPLETE)
    elif require and claims_rel is not None and claims is None and _regular(ctx.root, claims_rel):
        bad("claim_map_unreadable", Status.UNKNOWN, path=claims_rel, message="the claim map is invalid (R-40)")
    status = combine(causes)
    n, k = len(book.records), len(book.contradictions())
    reason = {
        Status.FAIL: "a validation record is malformed, edited or deleted, or its claim, study or evidence is missing",
        Status.INCOMPLETE: "a paper still states a contradicted claim, or a claim has no validation past planned",
        Status.UNKNOWN: "the claim map or the records' history could not be read",
    }.get(status, f"{n} validation record(s) well formed with their claims, studies and evidence; "
                  f"{k} current contradicting outcome(s) shown (the evidence is not judged)")
    return [result("R-90", book.dir, status, reason, details)]


# ---------------------------------------------------------------- steward path's validation stage
def stage(root: Path, cfg: Any) -> tuple[set[str], str, str, list[dict[str, str]]]:
    """(record paths, state, summary, current contradictions as {path, claim}) for `steward path`."""
    book = load(root, cfg)
    paths = set(book.paths)
    if not paths:
        return paths, "NOT_APPLICABLE", "", []
    contradictions = [{"path": r.rel, "claim": r.rec.claim.text} for r in book.contradictions()]
    if contradictions:
        return paths, "INCOMPLETE", f"{len(contradictions)} active contradicting validation outcome(s).", contradictions
    if book.invalid:
        return paths, "FAIL", f"{len(book.invalid)} validation record(s) cannot be read (steward validation list).", []
    if any(r.rec.outcome in ("planned", "running") for r in book.current()):
        return paths, "INCOMPLETE", "A validation is planned or still running.", []
    return paths, "PASS", "Each validated claim has a current, decided outcome.", []
