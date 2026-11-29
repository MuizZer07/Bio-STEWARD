"""Review rounds (0.25.0, C13): reviewer comments answered one file each, what changed since submission, the letter.

A round lives in ``development/reviews/<round>/``:

- ``round.toml`` (``steward.review_round_file/0.1``): the paper, the date the reviews came, the submitted manifest it is
  measured against, and the numbers as they were submitted;
- ``submitted.json``: the submission manifest (``steward paper manifest``) as it was sent, byte for byte;
- ``comments/<comment>.toml`` (``steward.review_comment/0.1``): one reviewer comment, its disposition (accepted, partly,
  declined with a reason), the linked tasks and changes, and the response.

A round's gate is eligible only when it has comments and every one has a disposition (and a reason when declined) and a
response. ``impact`` lists every number, figure, table and paper file that differs from the submitted manifest and
flags each one no comment links. ``letter`` assembles the response letter from the comment files.

The comparison is by file digest and by the values registry's formatted text. It shows that something changed and
which comment claims it; it cannot judge whether a response answers its comment.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, ValidationError, field_validator

from .fsutil import sha256_bytes
from .models import Hex64, Strict, Text
from .newest import id_key, newest_first
from .records import read_rel

DIR = "development/reviews"
ROUND_TAG = "steward.review_round_file/0.1"
COMMENT_TAG = "steward.review_comment/0.1"
MANIFEST_TAG = "steward.submission_manifest/0.1"
ROUND_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
COMMENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
REF = re.compile(r"^(value|display|file|commit|task):\S+$")
DISPOSITIONS = ("accepted", "partly", "declined")
NumbersFrom = Literal["manifest file", "git", "none", "unavailable"]


class RoundFile(Strict):
    """One review round: the paper, when the reviews came, and the submission it is measured against."""
    schema_: Literal["steward.review_round_file/0.1"] = Field(alias="schema")
    id: Text
    paper: Text
    received: date
    title: str = ""
    manifest: Text  # the submitted manifest, relative to the repository root
    manifest_sha256: Hex64
    numbers_from: NumbersFrom = "none"
    numbers: dict[str, str] = Field(default_factory=dict)  # value key -> its text as submitted


class CommentFile(Strict):
    """One reviewer comment and its answer."""
    schema_: Literal["steward.review_comment/0.1"] = Field(alias="schema")
    id: Text
    reviewer: Text
    comment: str = ""
    disposition: Literal["", "accepted", "partly", "declined"] = ""
    reason: str = ""  # required when declined
    tasks: list[str] = Field(default_factory=list)
    changes: list[str] = Field(default_factory=list)  # value:<key>, display:<id>, file:<path>, commit:<sha>
    response: str = ""

    @field_validator("changes")
    @classmethod
    def _refs(cls, v: list[str]) -> list[str]:
        bad = [r for r in v if not REF.match(r)]
        if bad:
            raise ValueError(f"a change is value:<key>, display:<id>, file:<path> or commit:<sha>, not {bad}")
        return v


class ReviewError(ValueError):
    """A round or comment that cannot be read, created or changed; the message says why."""


@dataclass
class Round:
    rel: str  # the round's folder
    rec: RoundFile
    comments: list[tuple[str, CommentFile]]  # (path, comment) in reviewer order
    invalid: list[dict[str, str]]


# ---------------------------------------------------------------- reading
def _read(root: Path, rel: str, observe=None) -> bytes:
    if not Path(rel).parts or "\0" in rel or ".git" in Path(rel).parts:
        raise OSError("invalid record path")
    data = read_rel(root, rel)
    if observe is not None:
        observe(rel, sha256_bytes(data))
    return data


def _load_toml(root: Path, rel: str, observe=None) -> dict:
    p = root / rel
    if p.is_symlink() or not p.is_file():
        raise ReviewError(f"{rel} is missing or is a link")
    try:
        return tomllib.loads(_read(root, rel, observe).decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise ReviewError(f"{rel}: {str(e).splitlines()[0]}") from e


def _first_error(e: ValidationError) -> str:
    err = e.errors()[0]
    where = ".".join(str(x) for x in err.get("loc", ())) or "record"
    return f"{where}: {err.get('msg', 'invalid')}"


def load_round(root: Path, rid: str, *, observe=None) -> Round:
    if not ROUND_ID.match(rid):
        raise ReviewError("a round ID is lowercase letters, digits, '.', '_' or '-' (at most 64)")
    rel = f"{DIR}/{rid}"
    data = _load_toml(root, f"{rel}/round.toml", observe)
    try:
        rec = RoundFile.model_validate(data)
    except ValidationError as e:
        raise ReviewError(f"{rel}/round.toml: {_first_error(e)}") from e
    if rec.id != rid:
        raise ReviewError(f"{rel}/round.toml: id is {rec.id!r}, not the folder's {rid!r}")
    comments, invalid = [], []
    cdir = root / rel / "comments"
    files = sorted((p for p in cdir.glob("*.toml") if p.is_file() and not p.is_symlink()), key=lambda p: id_key(p.stem)) \
        if cdir.is_dir() and not cdir.is_symlink() else []
    for p in files:
        crel = f"{rel}/comments/{p.name}"
        try:
            c = CommentFile.model_validate(_load_toml(root, crel, observe))
        except ReviewError as e:
            invalid.append({"path": crel, "error": str(e)})
            continue
        except ValidationError as e:
            invalid.append({"path": crel, "error": _first_error(e)})
            continue
        if c.id != p.stem:
            invalid.append({"path": crel, "error": f"id is {c.id!r}, not the file name's {p.stem!r}"})
            continue
        comments.append((crel, c))
    return Round(rel, rec, comments, invalid)


def round_ids(root: Path) -> list[str]:
    base = root / DIR
    if not base.is_dir() or base.is_symlink():
        return []
    return [p.name for p in base.iterdir() if p.is_dir() and not p.is_symlink() and ROUND_ID.match(p.name)
            and (p / "round.toml").is_file()]


# ---------------------------------------------------------------- the gate
def missing(c: CommentFile) -> list[str]:
    """What a comment still lacks before its round can be eligible."""
    out = []
    if not c.disposition:
        out.append("disposition")
    elif c.disposition == "declined" and not c.reason.strip():
        out.append("reason")
    if not c.response.strip():
        out.append("response")
    return out


def gate(r: Round) -> dict[str, Any]:
    blocking = [{"comment": c.id, "missing": m} for _, c in r.comments if (m := missing(c))]
    notes = []
    if not r.comments:
        notes.append("no comment is recorded")
    if r.invalid:
        notes.append(f"{len(r.invalid)} comment file(s) cannot be read")
    return {"eligible": not blocking and not notes, "blocking": blocking, "notes": notes}


def comment_doc(path: str, c: CommentFile) -> dict[str, Any]:
    return {"id": c.id, "path": path, "reviewer": c.reviewer, "comment": c.comment, "disposition": c.disposition or None,
            "reason": c.reason or None, "tasks": list(c.tasks), "changes": list(c.changes), "response": c.response,
            "missing": missing(c)}


def round_doc(r: Round) -> dict[str, Any]:
    dispositions = {d: sum(c.disposition == d for _, c in r.comments) for d in DISPOSITIONS}
    return {"id": r.rec.id, "path": f"{r.rel}/round.toml", "paper": r.rec.paper, "title": r.rec.title or None,
            "received": r.rec.received.isoformat(), "manifest": r.rec.manifest,
            "comments": [comment_doc(p, c) for p, c in r.comments], "invalid": r.invalid,
            "counts": {"comments": len(r.comments), **dispositions,
                       "answered": sum(not missing(c) for _, c in r.comments)},
            "gate": gate(r)}


def status(root: Path, rid: str | None = None) -> dict[str, Any]:
    """The rounds (newest first by the date the reviews came) with their comments and gates."""
    if rid is not None:
        rounds = [load_round(root, rid)]
    else:
        rounds = [load_round(root, i) for i in round_ids(root)]
    rounds = newest_first(rounds, lambda r: r.rec.received, lambda r: r.rec.id)
    return {"rounds": [round_doc(r) for r in rounds]}


def render_status(doc: dict[str, Any]) -> str:
    if not doc["rounds"]:
        return "no review round (steward review new ROUND --manifest FILE)"
    out = []
    for r in doc["rounds"]:
        g = r["gate"]
        n = r["counts"]
        out.append(f"{r['id']} ({r['paper']}, received {r['received']}): {n['answered']} of {n['comments']} comments "
                   f"answered · {'ELIGIBLE' if g['eligible'] else 'NOT ELIGIBLE'}  {r['path']}")
        for c in r["comments"]:
            state = c["disposition"] or "no disposition"
            lack = f"  missing: {', '.join(c['missing'])}" if c["missing"] else ""
            links = len(c["tasks"]) + len(c["changes"])
            out.append(f"  {c['id']:<8} {c['reviewer']}: {state}" + (f", {links} link(s)" if links else "") + lack)
        for bad in r["invalid"]:
            out.append(f"  INVALID  {bad['path']}: {bad['error']}")
        out += [f"  note: {x}" for x in g["notes"]]
    return "\n".join(out)


# ---------------------------------------------------------------- new and link
def _toml_text(s: str) -> str:
    if s and '"""' not in s and "\\" not in s and not any(ord(ch) < 32 and ch not in "\n\t" for ch in s):
        return '"""\n' + s.strip("\n") + '\n"""'
    return json.dumps(s, ensure_ascii=False)


def _toml_list(v: list[str]) -> str:
    return "[" + ", ".join(json.dumps(x, ensure_ascii=False) for x in v) + "]"


def read_manifest(data: bytes, where: str) -> dict[str, Any]:
    try:
        doc = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        raise ReviewError(f"{where} is not JSON: {str(e).splitlines()[0]}") from e
    if not isinstance(doc, dict) or doc.get("schema") != MANIFEST_TAG or not isinstance(doc.get("files"), list):
        raise ReviewError(f"{where} is not a submission manifest ({MANIFEST_TAG}; write one with steward paper manifest)")
    for f in doc["files"]:
        if not (isinstance(f, dict) and isinstance(f.get("path"), str) and isinstance(f.get("sha256"), str)):
            raise ReviewError(f"{where}: a file entry lacks its path or sha256")
    return doc


def parse_values_file(text: str, path: str) -> dict[str, str]:
    """The numbers of a generated values file (`steward paper values --write`), key -> text."""
    from .values import emit_format_for

    fmt = emit_format_for(path)
    if fmt == "json":
        doc = json.loads(text)
        return {str(k): str(v) for k, v in doc.items()} if isinstance(doc, dict) else {}
    out = {}
    if fmt == "tex":
        for m in re.finditer(r"^\\@namedef\{stewardval@([a-z][a-z0-9_]*)\}\{(.*)\}$", text, re.M):
            out[m.group(1)] = re.sub(r"\\([%&#_$])", r"\1", m.group(2))
        return out
    for m in re.finditer(r"^([a-z][a-z0-9_]*): (\".*\")$", text, re.M):
        out[m.group(1)] = json.loads(m.group(2))
    return out


def submitted_numbers(root: Path, pp, manifest: dict[str, Any]) -> tuple[NumbersFrom, dict[str, str]]:
    """The numbers as submitted: read from the values file whose bytes the manifest recorded, found either in the
    working tree (unchanged since) or in git at the manifest's commit."""
    from .fsutil import git_run

    rel = pp.rel(pp.resolved_values_out())
    want = next((f["sha256"] for f in manifest["files"] if f["path"] == rel), None)
    if want is None:
        return "none", {}
    candidates: list[tuple[NumbersFrom, bytes]] = []
    p = root / rel
    if p.is_file() and not p.is_symlink():
        candidates.append(("manifest file", p.read_bytes()))
    git = manifest.get("git")
    head = git.get("head") if isinstance(git, dict) else None
    if isinstance(head, str) and re.fullmatch(r"[0-9a-f]{7,64}", head):
        try:
            got = git_run(root, "show", f"{head}:{rel}", timeout=20)
            if got.returncode == 0:
                candidates.append(("git", got.stdout))
        except OSError:
            pass
    for source, data in candidates:
        if sha256_bytes(data) == want:
            try:
                return source, parse_values_file(data.decode("utf-8"), rel)
            except (UnicodeDecodeError, ValueError):
                break
    return "unavailable", {}


def new_round(root: Path, cfg, rid: str, paper: str, manifest_file: Path, received: date, title: str = "") -> str:
    from .fsutil import safe_write

    if not ROUND_ID.match(rid):
        raise ReviewError("a round ID is lowercase letters, digits, '.', '_' or '-' (at most 64)")
    rel = f"{DIR}/{rid}"
    if (root / rel).exists():
        raise ReviewError(f"{rel} exists; never overwritten")
    try:
        data = manifest_file.read_bytes()
    except OSError as e:
        raise ReviewError(f"{manifest_file} cannot be read: {e.strerror or e}") from e
    manifest = read_manifest(data, str(manifest_file))
    if manifest.get("paper") != paper:
        raise ReviewError(f"the manifest is of paper {manifest.get('paper')!r}, not {paper!r} (--paper)")
    source, numbers = submitted_numbers(root, cfg.paper[paper], manifest)
    lines = [f'schema = "{ROUND_TAG}"', f"id = {json.dumps(rid)}", f"paper = {json.dumps(paper)}",
             f"received = {received.isoformat()}", f"title = {json.dumps(title, ensure_ascii=False)}",
             f'manifest = "{rel}/submitted.json"', f'manifest_sha256 = "{sha256_bytes(data)}"',
             "# where the submitted numbers were read: the values file the manifest recorded (unchanged since), git",
             "# at the manifest's commit, none (no values file was submitted) or unavailable (neither matched)",
             f'numbers_from = "{source}"', "", "[numbers]"]
    lines += [f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(numbers.items())]
    safe_write(root, f"{rel}/submitted.json", data, exclusive=True)
    safe_write(root, f"{rel}/round.toml", ("\n".join(lines) + "\n").encode("utf-8"), exclusive=True)
    return rel


COMMENT_TEMPLATE = """schema = "{tag}"
id = {id}
reviewer = {reviewer}
comment = {comment}
# accepted, partly or declined; a declined comment needs its reason
disposition = ""
reason = ""
# linked work: task IDs, and changes as value:<key>, display:<id>, file:<path> or commit:<sha>
# (steward review link {round} {cid} --task ID --change REF)
tasks = []
changes = []
response = \"\"\"
\"\"\"
"""


def new_comment(root: Path, rid: str, cid: str, reviewer: str, text: str) -> str:
    from .fsutil import safe_write

    load_round(root, rid)
    if not COMMENT_ID.match(cid):
        raise ReviewError("a comment ID is letters, digits, '.', '_' or '-' (at most 32), e.g. R1.2")
    rel = f"{DIR}/{rid}/comments/{cid}.toml"
    if (root / rel).exists():
        raise ReviewError(f"{rel} exists; never overwritten")
    body = COMMENT_TEMPLATE.format(tag=COMMENT_TAG, id=json.dumps(cid), reviewer=json.dumps(reviewer, ensure_ascii=False),
                                   comment=_toml_text(text) if text else '""', round=rid, cid=cid)
    CommentFile.model_validate(tomllib.loads(body))
    safe_write(root, rel, body.encode("utf-8"), exclusive=True)
    return rel


def link(root: Path, rid: str, cid: str, tasks: list[str], changes: list[str]) -> tuple[str, list[str]]:
    """Add tasks and changes to a comment's lists (each once). Returns the path and what was added."""
    from .fsutil import safe_write

    r = load_round(root, rid)
    hit = next(((p, c) for p, c in r.comments if c.id == cid), None)
    if hit is None:
        bad = next((x for x in r.invalid if x["path"].endswith(f"/{cid}.toml")), None)
        raise ReviewError(f"{bad['path']}: {bad['error']}" if bad else f"round {rid} has no comment {cid}")
    path, c = hit
    bad = [x for x in changes if not REF.match(x)]
    if bad:
        raise ReviewError(f"a change is value:<key>, display:<id>, file:<path> or commit:<sha>, not {bad}")
    text = (root / path).read_text(encoding="utf-8")
    added = []
    for key, new in (("tasks", tasks), ("changes", changes)):
        have = list(getattr(c, key))
        more = [x for x in dict.fromkeys(new) if x not in have]
        if not more:
            continue
        rx = re.compile(rf"^{key}\s*=\s*\[[^\]\n]*\]\s*$", re.M)
        if len(rx.findall(text)) != 1:
            raise ReviewError(f"{path}: write {key} = [...] on one line to link from the command")
        text = rx.sub(lambda _m: f"{key} = {_toml_list(have + more)}", text, count=1)
        added += more
    if added:
        try:
            CommentFile.model_validate(tomllib.loads(text))
        except (ValidationError, tomllib.TOMLDecodeError) as e:
            raise ReviewError(f"{path}: the linked record would not be valid; nothing written") from e
        safe_write(root, path, text.encode("utf-8"))
    return path, added


# ---------------------------------------------------------------- impact
def _classify(pp, rel: str, displays: dict[str, tuple[str, str]]) -> tuple[str, str]:
    """(kind, ref) of a paper file."""
    if rel in displays:
        did, kind = displays[rel]
        return kind, f"display:{did}"
    if rel in (pp.rel(pp.resolved_pdf()), pp.rel(pp.resolved_values_out()), pp.rel("displays.lock")):
        return "build", f"file:{rel}"
    if rel.startswith(pp.rel("figures/")):
        return "figure", f"file:{rel}"
    if rel.startswith(pp.rel("tables/")):
        return "table", f"file:{rel}"
    return "text", f"file:{rel}"


def _displays(root: Path, pp, observe=None) -> tuple[dict[str, tuple[str, str]], list[str]]:
    from . import displays as dsp

    p = root / pp.rel(pp.displays)
    if not p.is_file() or p.is_symlink():
        return {}, []
    try:
        df = dsp.DisplaysFile.model_validate(tomllib.loads(_read(root, pp.rel(pp.displays), observe).decode("utf-8")))
    except (ValidationError, ValueError, OSError, RecursionError):
        return {}, [f"{pp.rel(pp.displays)} cannot be read; figures and tables are classed by folder"]
    return {d.output: (did, "table" if d.kind == "table" else "figure") for did, d in df.displays.items()}, []


def current_numbers(root: Path, pp, observe=None) -> tuple[dict[str, str], list[str]]:
    """The numbers now: the values registry computed from the result files, and the generated values file for any
    key that cannot be computed."""
    from . import values as v

    def load(rel: str) -> bytes | None:
        try:
            return _read(root, rel, observe)
        except OSError:
            return None

    notes: list[str] = []
    out: dict[str, str] = {}
    fp = root / pp.rel(pp.resolved_values_out())
    if fp.is_file() and not fp.is_symlink():
        try:
            out.update(parse_values_file(_read(root, pp.rel(pp.resolved_values_out()), observe).decode("utf-8"),
                                         pp.rel(pp.resolved_values_out())))
        except (OSError, ValueError):
            notes.append(f"{pp.rel(pp.resolved_values_out())} cannot be read")
    vp = root / pp.rel(pp.values)
    if vp.is_file() and not vp.is_symlink():
        try:
            vf = v.ValuesFile.model_validate(tomllib.loads(_read(root, pp.rel(pp.values), observe).decode("utf-8")))
            got = v.compute(root, vf, load=load)
            out.update(got.text)
            if got.errors:
                notes.append(f"{len(got.errors)} value(s) cannot be computed now; their generated text is compared")
        except (ValidationError, ValueError, OSError, RecursionError):
            notes.append(f"{pp.rel(pp.values)} cannot be read; the generated values file is compared")
    return out, notes


def impact(root: Path, cfg, rid: str) -> dict[str, Any]:
    return _impact(root, cfg, load_round(root, rid))


def _impact(root: Path, cfg, r: Round, observe=None) -> dict[str, Any]:
    from .publication import manifest_changes

    rid = r.rec.id
    if r.rec.paper not in (cfg.paper or {}):
        raise ReviewError(f"round {rid} is of paper {r.rec.paper!r}, which steward.toml does not declare")
    pp = cfg.paper[r.rec.paper]
    try:
        raw = _read(root, r.rec.manifest, observe)
    except OSError as e:
        raise ReviewError(f"{r.rec.manifest} cannot be read") from e
    manifest = read_manifest(raw, r.rec.manifest)
    displays, notes = _displays(root, pp, observe)
    changed = manifest_changes(root, pp, manifest["files"], observe)
    explains: dict[str, list[str]] = {}
    for _, c in r.comments:
        for ref in c.changes:
            explains.setdefault(ref, []).append(c.id)
    changes = []

    def add(kind: str, ref: str, path: str | None, old: str | None, new: str | None) -> None:
        refs = [ref] + ([f"file:{path}"] if path and ref != f"file:{path}" else [])
        by = sorted({cid for x in refs for cid in explains.get(x, [])}, key=id_key)
        state = "added" if old is None else "removed" if new is None else "changed"
        changes.append({"kind": kind, "ref": ref, "path": path, "state": state, "before": old, "after": new,
                        "explained_by": by, "unexplained": kind != "build" and not by})

    for rel, (old, new) in changed.items():
        kind, ref = _classify(pp, rel, displays)
        add(kind, ref, rel, old, new)
    numbers_from = r.rec.numbers_from
    if numbers_from in ("manifest file", "git", "none"):
        cur, more = current_numbers(root, pp, observe)
        notes += more
        for key in sorted(set(r.rec.numbers) | set(cur)):
            old, new = r.rec.numbers.get(key), cur.get(key)
            if old != new:
                add("number", f"value:{key}", None, old, new)
    else:
        notes.append("the submitted numbers could not be read (the values file matched neither the working tree nor "
                     "git at the manifest's commit); numbers are not compared")
    order = {"number": 0, "figure": 1, "table": 2, "text": 3, "build": 4}
    changes.sort(key=lambda x: (order[x["kind"]], id_key(x["ref"])))
    known = {x["ref"] for x in changes} | {f"file:{x['path']}" for x in changes if x["path"]}
    dangling = sorted(({"comment": cid, "change": ref} for ref, cids in explains.items() for cid in cids
                       if ref.split(":", 1)[0] in ("value", "display", "file") and ref not in known),
                      key=lambda d: (id_key(d["comment"]), d["change"]))
    return {"round": rid, "paper": r.rec.paper, "manifest": r.rec.manifest, "numbers_from": numbers_from,
            "changes": changes, "unexplained": sum(x["unexplained"] for x in changes),
            "linked_but_unchanged": dangling, "notes": notes}


def check_rounds(ctx) -> list:
    from .rules import result
    from .status import Status

    ids = round_ids(ctx.root)
    if not ids:
        return [result("R-91", DIR, Status.NOT_APPLICABLE, "no review rounds")]
    results = []
    for rid in sorted(ids):
        path = f"{DIR}/{rid}/round.toml"
        details = []
        try:
            r = load_round(ctx.root, rid, observe=ctx.inputs.__setitem__)
        except ReviewError as e:
            details.append({"code": "R-91.unreadable", "path": path, "message": str(e)})
        else:
            eligibility = gate(r)
            details.extend({"code": "R-91.comment_incomplete", "path": f"{r.rel}/comments/{row['comment']}.toml",
                            "message": "missing " + ", ".join(row["missing"])}
                           for row in eligibility["blocking"])
            details.extend({"code": "R-91.comment_incomplete", "path": path, "message": note}
                           for note in eligibility["notes"])
            try:
                changes = _impact(ctx.root, ctx.config, r, observe=ctx.inputs.__setitem__)["changes"]
            except (ReviewError, OSError) as e:
                details.append({"code": "R-91.unreadable", "path": path, "message": str(e)})
            else:
                details.extend({"code": "R-91.unexplained_change", "path": change["path"] or path,
                                "value": change["ref"], "message": "no review comment links this change"}
                               for change in changes if change["unexplained"])
        reason = ("review round has unanswered comments, unexplained changes or unreadable records"
                  if details else "review comments are answered and changes are linked")
        results.append(result("R-91", path, Status.INCOMPLETE if details else Status.PASS,
                              reason, details, ctx.evidence(path)))
    return results


def render_impact(doc: dict[str, Any]) -> str:
    out = [f"round {doc['round']} ({doc['paper']}): changed since {doc['manifest']}"]
    if not doc["changes"]:
        out.append("  nothing changed")
    for x in doc["changes"]:
        what = f"{x['before']} → {x['after']}" if x["kind"] == "number" else x["state"]
        who = f"by {', '.join(x['explained_by'])}" if x["explained_by"] else \
            "UNEXPLAINED: no comment links it" if x["unexplained"] else "built from the above"
        out.append(f"  {x['kind']:<7} {x['ref']}  {what}  ({who})")
    for d in doc["linked_but_unchanged"]:
        out.append(f"  note: {d['comment']} links {d['change']}, which has not changed")
    out += [f"  note: {n}" for n in doc["notes"]]
    out.append(f"{doc['unexplained']} change(s) no comment explains")
    return "\n".join(out)


# ---------------------------------------------------------------- the letter
def _quote(text: str) -> str:
    lines = text.strip().splitlines() or [""]
    return "\n".join(f"> {ln}".rstrip() for ln in lines)


def letter(root: Path, cfg, rid: str, draft: bool = False) -> tuple[str, dict[str, Any]]:
    """The response letter, assembled from the comment files in reviewer order. Not eligible: refused unless `draft`."""
    r = load_round(root, rid)
    g = gate(r)
    if not g["eligible"] and not draft:
        lack = "; ".join(f"{b['comment']} lacks {', '.join(b['missing'])}" for b in g["blocking"]) or \
            "; ".join(g["notes"])
        raise ReviewError(f"round {rid} is not eligible ({lack}); answer every comment, or build a --draft")
    title = r.rec.title or r.rec.paper
    out = [f"# Response to the reviewers: {title}", "",
           f"<!-- Built by `steward review letter {rid}` from {r.rel}/comments/. Edit those files, then build again. -->",
           ""]
    if draft and not g["eligible"]:
        out += ["**Draft:** not every comment is answered yet.", ""]
    reviewers: dict[str, list[CommentFile]] = {}
    for _, c in r.comments:
        reviewers.setdefault(c.reviewer, []).append(c)
    for name, cs in reviewers.items():
        out += [f"## {name}", ""]
        for c in cs:
            out += [f"### Comment {c.id}", "", _quote(c.comment) if c.comment.strip() else "> (comment text not recorded)",
                    ""]
            if c.disposition == "declined":
                out.append(f"**Declined.** {c.reason.strip()}")
            elif c.disposition:
                out.append(f"**{'Accepted' if c.disposition == 'accepted' else 'Partly accepted'}.**")
            else:
                out.append("**No disposition yet.**")
            if c.changes:
                out.append("Changes: " + ", ".join(f"`{x}`" for x in c.changes) + ".")
            out += ["", c.response.strip() or "(no response yet)", ""]
    try:
        imp = impact(root, cfg, rid)
    except ReviewError as e:
        imp = None
        out += ["## Other changes since submission", "", f"Not compared: {e}.", ""]
    if imp is not None and imp["unexplained"]:
        out += ["## Other changes since submission", "", "These changed since the submitted version and no comment "
                "above asked for them:", ""]
        for x in imp["changes"]:
            if x["unexplained"]:
                what = f": {x['before']} → {x['after']}" if x["kind"] == "number" else f" ({x['state']})"
                out.append(f"- {x['kind']} `{x['ref']}`{what}")
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n", g


def today() -> date:
    return date.today()

