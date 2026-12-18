"""Offline capability inventory and a scoped, voluntary run-recording assessment."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import Field

from . import __version__
from .fsutil import canonical_json, escapes_root, sha256_bytes
from .ledger import verify_bytes
from .models import Strict, load_config
from .status import EXIT_DATAERR

MAX_BYTES = 16 * 1024 * 1024
PILOT = "run-recording"


class Declaration(Strict):
    schema_: Literal["steward.adoption_declaration/0.1"] = Field(alias="schema")
    id: str = Field(min_length=1)
    toolkit_version: str
    capability: Literal["run-recording"]
    start: str = Field(alias="from")
    end: str = Field(alias="to")
    applicability: Literal["applicable", "not_applicable", "unknown"]
    reported_use: bool | None = None
    disposition: Literal["deferred"] | None = None
    reason: str | None = None
    review: str | None = None
    runs: list[str] = Field(default_factory=list)
    supersedes: str | None = None


def moment(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def safe_read(root: Path, rel: str) -> bytes | None:
    if not rel or escapes_root(rel):
        raise ValueError("evidence path outside project")
    from .records import RecordRefused, open_rel
    try:
        with open_rel(root, rel) as stream:
            raw = stream.read(MAX_BYTES + 1)
    except RecordRefused as exc:
        if exc.reason == "missing":
            return None
        raise ValueError("unsafe evidence record") from None
    if len(raw) > MAX_BYTES:
        raise ValueError("evidence exceeds read bound")
    return raw


def registry() -> dict:
    doc = json.loads(Path(__file__).with_name("adoption_registry.json").read_text(encoding="utf-8"))
    digest = doc.pop("digest")
    if doc.get("schema") != "steward.capability_registry/0.1" or doc.get("tool_version") != __version__ or digest != sha256_bytes(canonical_json(doc).encode()):
        raise ValueError("installed capability registry is invalid or version-mismatched")
    inventory = doc["inventory"]
    ids = [key for item in doc["capabilities"] for key in [item["id"], *item["aliases"]]]
    if len(ids) != len(set(ids)) or any(rule not in inventory["rules"] for item in doc["capabilities"] for rule in item["rules"]) or any(skill not in inventory["skills"] for item in doc["capabilities"] for skill in item["skills"]):
        raise ValueError("invalid capability registry references")
    doc["digest"] = digest
    return doc


def declarations(raw: bytes | None, start: datetime, end: datetime) -> list[Declaration]:
    entries: dict[str, Declaration] = {}
    retired = set()
    for line in (raw or b"").splitlines():
        if not line.strip():
            continue  # a blank line (an editor's trailing newline) is not a declaration
        d = Declaration.model_validate_json(line)
        if moment(d.start) >= moment(d.end):
            raise ValueError("invalid declaration window")
        if d.disposition and not (d.reason and d.review):
            raise ValueError("deferral needs reason and review condition")
        if d.id in entries:
            if entries[d.id] != d:
                raise ValueError("conflicting declaration ID")
            continue
        if d.supersedes:
            if d.supersedes not in entries or d.supersedes in retired:
                raise ValueError("invalid declaration correction")
            retired.add(d.supersedes)
        entries[d.id] = d
    return [d for key, d in entries.items() if key not in retired and moment(d.start) < end and moment(d.end) > start]


def assess(root: Path, start: datetime, end: datetime, declaration_path: str, cfg=None) -> dict:
    if start >= end:
        raise ValueError("assessment window must have positive duration")
    cfg = cfg or load_config(root)
    ds = declarations(safe_read(root, declaration_path), start, end)
    row = {"id": PILOT, "state": "UNKNOWN", "configured": cfg.run is not None, "applicability": "unknown",
           "reason": "no scoped project declaration", "evidence_kind": "none", "evidence": []}
    if not ds:
        return row
    if len(ds) > 1:
        row["reason"] = "overlapping unresolved declarations"
        return row
    d = ds[0]
    if moment(d.start) > start or moment(d.end) < end:
        row["reason"] = "declaration covers only part of the assessment window"
        return row
    row.update(applicability=d.applicability, evidence=[{"path": declaration_path, "id": d.id}], evidence_kind="declaration")
    if d.toolkit_version != __version__:
        row["reason"] = "declaration version differs from installed registry"
        return row
    if d.applicability == "not_applicable" and not (d.runs or d.reported_use):
        row.update(state="NOT_APPLICABLE", reason="explicit project declaration")
        return row
    if d.applicability != "applicable":
        row["reason"] = "applicability uncertain or in conflict with claimed use"
        return row
    row.update(state="CONFIGURED" if cfg.run else "UNKNOWN", reason="meaningful use not established")
    if d.disposition:
        row.update(state="DEFERRED", reason="explicit deferral with review condition", disposition=d.disposition)
    if d.reported_use is False and not d.runs:
        row.update(state="AVAILABLE_UNUSED" if not d.disposition else "DEFERRED", reason="explicit no-use declaration")
    if d.reported_use is False and d.runs:
        row.update(state="UNKNOWN", reason="no-use declaration conflicts with selected runs")
        return row
    if not (cfg.run and d.runs):
        if d.reported_use is True:
            row.update(evidence_kind="self-reported", reason="reported use without validated eligible run")
        return row
    raw = safe_read(root, cfg.run.ledger)
    checked = verify_bytes(raw or b"")
    if not raw or checked.errors or checked.torn_tail:
        row.update(state="UNKNOWN", reason="run ledger unavailable or invalid")
        return row
    if not checked.entries or checked.entries[0].get("repo_id") != cfg.steward.repo_id or checked.entries[0].get("ledger") != "runs":
        row.update(state="UNKNOWN", reason="run ledger identity differs from project")
        return row
    matching = []
    for run in sorted(set(d.runs)):
        entries = [e for e in checked.entries if e.get("run") == run]
        starts = [e for e in entries if e.get("kind") == "started"]
        outcomes = [e for e in entries if e.get("kind") == "outcome"]
        if len(starts) != 1 or len(outcomes) != 1:
            continue
        begin, outcome = starts[0], outcomes[0]
        if (begin.get("tool_version") == __version__ and begin["seq"] < outcome["seq"]
                and outcome.get("status") in ("finished", "failed", "killed")
                and outcome.get("exit_code") is not None and moment(begin["time"]) <= moment(outcome["time"])
                and start <= moment(outcome["time"]) < end):
            matching.append(run)
    if matching:
        row.update(state="ACTIVE", reason="validated eligible start and outcome in assessment window", evidence_kind="run-ledger")
        row["evidence"].extend({"path": cfg.run.ledger, "id": run} for run in matching)
    else:
        row.update(state="UNKNOWN", reason="selected runs lack eligible attributable versioned outcomes in window")
    return row


def command(args, root: Path | None) -> int:
    from .interface import write_document
    try:
        reg = registry()
        if args.adoption_command == "explain":
            item = next((x for x in reg["capabilities"] if args.capability in [x["id"], *x["aliases"]]), None)
            if item is None:
                raise ValueError("unknown capability ID")
            doc = {"schema": "steward.adoption_explain/0.1", "tool_version": __version__, "registry_digest": reg["digest"], "capability": item}
        else:
            start, end = moment(args.start), moment(args.end)
            if args.share and not args.capability:
                raise ValueError("share preview requires explicit --capability selection")
            if args.capability and set(args.capability) != {PILOT}:
                raise ValueError("unknown or unassessed capability")
            cfg = load_config(root)
            row = assess(root, start, end, args.declarations, cfg)
            if args.share:
                # Strict projection: no local paths, IDs, text or project details.
                row = {key: row[key] for key in ("id", "state", "evidence_kind")}
            doc = {"schema": "steward.adoption_status/0.1", "tool_version": __version__, "registry_digest": reg["digest"],
                   "from": start.isoformat(), "to": end.isoformat(), "share_preview": args.share, "items": [row],
                   "build": "development" if (Path(__file__).resolve().parents[2] / "pyproject.toml").is_file() else "packaged"}
            if not args.share:
                doc["coverage"] = {"assessed": 1, "unknown_applicability": int(row["applicability"] == "unknown"),
                                   "states": {row["state"]: 1}}
            if args.share:
                from .privacy import outbound_findings

                if outbound_findings(root, cfg, canonical_json(doc)):
                    raise ValueError("share preview refused by project privacy policy")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        from .cli import error_document
        message = "adoption assessment unavailable: invalid, missing or unsafe input (" + type(exc).__name__ + ")"
        if args.format == "json":
            write_document(error_document("invalid_input", message, EXIT_DATAERR))
        else:
            print(message, file=sys.stderr)
        return EXIT_DATAERR
    if args.format == "json" or getattr(args, "share", False):
        write_document(doc)
    elif args.adoption_command == "explain":
        print(f"{item['id']}: {item['purpose']}\nCommand: {', '.join(item['commands'])}\nEvidence: {item['evidence']}")
    else:
        print(f"{row['id']}: {row['state']} — {row['reason']}")
    return 0
