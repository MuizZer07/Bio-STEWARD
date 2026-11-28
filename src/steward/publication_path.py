"""Summarize the project's publication stages from local checks and records."""

from __future__ import annotations

import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from .engine import evaluate_rules
from .fsutil import escapes_root
from .milestones import FILE as MILESTONES, MilestonesFile
from .models import PathStageId, StewardConfig
from .newest import newest_first
from .records import read_rel
from .rules import AREAS, RULE_FUNCS, Ctx
from .status import Result, Status, worst


@dataclass
class StageRecords:
    paths: set[str] = field(default_factory=set)
    state: Status = Status.NOT_APPLICABLE
    summary: str = ""
    contradictions: list[dict[str, str]] = field(default_factory=list)


def _mtime(root: Path, rel: str) -> int | None:
    """A local regular file's modification time, without accepting linked paths."""
    if not rel or escapes_root(rel):
        return None
    path = root / rel
    try:
        if path.resolve() == path and path.is_file():
            return path.stat().st_mtime_ns
    except (OSError, RuntimeError):
        pass
    return None


def _milestone_record(root: Path, kinds: tuple[str, ...]) -> set[str]:
    try:
        data = tomllib.loads(read_rel(root, MILESTONES).decode("utf-8"))
        milestones = MilestonesFile.model_validate(data)
    except (OSError, ValueError, RecursionError):
        return set()
    return {MILESTONES} if any(m.kind in kinds for m in milestones.milestone) else set()


def _submission(root: Path, cfg: StewardConfig) -> StageRecords:
    from .interface_schemas import SCHEMAS

    seen = _milestone_record(root, ("submission", "preprint"))
    states = []
    model = SCHEMAS["steward.submission_manifest-0.1.schema.json"]
    submitted = {r["paper"]: r["manifest"] for r in _rounds(root) if r.get("manifest")}
    for name, paper in cfg.paper.items():
        rel = paper.rel("manifest-submitted.json")
        if _mtime(root, rel) is None:
            rel = submitted.get(name) or rel  # the manifest a review round kept as it was sent
        if _mtime(root, rel) is None:
            states.append(Status.INCOMPLETE)
            continue
        seen.add(rel)
        try:
            manifest = model.model_validate_json(read_rel(root, rel), strict=True)
        except ValidationError:
            states.append(Status.FAIL)
        except OSError:
            states.append(Status.UNKNOWN)
        else:
            states.append(Status.PASS if manifest.paper == name else Status.FAIL)
    state = worst(states) if states else Status.NOT_APPLICABLE
    summary = {
        Status.FAIL: "A submission manifest is invalid or names a different paper.",
        Status.INCOMPLETE: "A configured paper has no recorded submission manifest.",
        Status.UNKNOWN: "A submission manifest could not be read.",
        Status.PASS: "All configured papers have a submission manifest.",
    }
    return StageRecords(seen, state, summary.get(state, ""))


def _validation(root: Path, cfg: StewardConfig) -> StageRecords:
    """The records `steward validation list` reads, with its current contradictions; R-90 gives the stage its checks."""
    from .validation import stage

    paths, state, summary, contradictions = stage(root, cfg)
    return StageRecords({rel for rel in paths if _mtime(root, rel) is not None}, Status(state), summary, contradictions)


def _rounds(root: Path) -> list[dict]:
    """The review rounds `steward review status` reads (development/reviews/), each with its gate."""
    from .review_rounds import ReviewError, load_round, round_doc, round_ids

    out = []
    for rid in round_ids(root):
        try:
            out.append(round_doc(load_round(root, rid)))
        except ReviewError:
            out.append({"id": rid, "path": f"development/reviews/{rid}/round.toml", "paper": None, "manifest": None,
                        "gate": {"eligible": False}})
    return out


def _review(root: Path, cfg: StewardConfig) -> StageRecords:
    rounds = _rounds(root)
    paths = {r["path"] for r in rounds if _mtime(root, r["path"]) is not None} | _milestone_record(root, ("review",))
    if not rounds:
        return StageRecords(paths, Status.NOT_APPLICABLE)
    open_ = [r["id"] for r in rounds if not r["gate"]["eligible"]]
    if open_:
        return StageRecords(paths, Status.INCOMPLETE,
                            f"{len(open_)} review round(s) not eligible: a comment lacks a disposition or a response "
                            "(steward review status).")
    return StageRecords(paths, Status.PASS, "Every review round has a disposition and a response for each comment.")


def _manuscript(root: Path, cfg: StewardConfig) -> StageRecords:
    return StageRecords({paper.rel(paper.main) for paper in cfg.paper.values()})


@dataclass(frozen=True)
class Stage:
    id: PathStageId
    label: str
    areas: tuple[str, ...]
    next_step: str
    rules: tuple[str, ...] | None = None
    records: Callable[[Path, StewardConfig], StageRecords] | None = None


STAGES = (
    Stage("review", "Review", ("review",), "Record the reviewer comments when they arrive.", records=_review),
    Stage("submission", "Submission", ("paper",), "Check the final paper and save its submission manifest.",
          ("R-13", "R-12"), _submission),
    Stage("manuscript", "Manuscript", ("paper",), "Configure the paper and run steward check paper.", records=_manuscript),
    Stage("validation", "Validation", ("validation",), "Record a validation outcome for the claim.", records=_validation),
    Stage("runs-and-results", "Runs and results", ("run", "evidence"),
          "Record the run and link its results to the claims.", ("R-40", "R-32", "R-31")),
    Stage("benchmark", "Benchmark", ("benchmark", "contract"), "Record the benchmark contract, splits and results."),
    Stage("data-and-studies", "Data and studies", ("studies", "data"), "Record the study, its inputs and their fingerprints."),
    Stage("prior-work", "Prior work", ("prior-work", "research"),
          "Record the closest prior work and your differences.", ("R-76", "R-41", "R-06", "R-05")),
)


def _row(root: Path, cfg: StewardConfig, stage: Stage, results: list[Result]) -> dict:
    records = {r.subject for r in results} | {e["path"] for r in results for e in r.evidence}
    extra = stage.records(root, cfg) if stage.records else StageRecords()
    records.update(extra.paths)
    states = [r.status for r in results if r.status is not Status.NOT_APPLICABLE]
    next_step = stage.next_step
    if extra.state is not Status.NOT_APPLICABLE and (
            not states or stage.id == "submission" or extra.state is Status.INCOMPLETE):
        states.append(extra.state)
    if extra.contradictions:
        next_step = "Review the contradicting outcomes and the claims they test."
    elif stage.id == "review" and extra.state is Status.UNKNOWN:
        next_step = "Read the round records and check the responses."

    times = {rel: stamp for rel in records if (stamp := _mtime(root, rel)) is not None}
    state = worst(states) if states else Status.NOT_APPLICABLE
    if state is Status.PASS and not times:
        state = Status.NOT_APPLICABLE
    checks = newest_first((r for r in results if r.status is not Status.NOT_APPLICABLE),
                          lambda r: times.get(r.subject), lambda r: (r.rule, r.subject))
    if extra.contradictions or (extra.state is state and extra.summary):
        summary = extra.summary
    elif state is Status.NOT_APPLICABLE:
        summary = ("Stage records are present. Readiness is unrecorded." if times
                   else "No applicable checks or stage records.")
    else:
        summary = next((r.reason for r in checks if r.status is state), "Stage records need review.")
    if state is Status.PASS and stage.id != "review":
        next_step = {"submission": "Review the venue checklist before sending the package."}.get(
            stage.id, "Continue to the next applicable stage.")
    return {
        "id": stage.id, "label": stage.label, "state": state.value, "summary": summary, "next": next_step,
        "areas": list(stage.areas),
        "rules": [{"id": r.rule, "state": r.status.value, "summary": r.reason,
                   "path": r.subject if r.subject in times else None} for r in checks],
        "records": newest_first(times, times.get, str),
        "contradictions": newest_first(extra.contradictions, lambda row: times.get(row["path"]),
                                       lambda row: row["path"]),
    }


def document(root: Path, cfg: StewardConfig) -> dict:
    root = root.resolve()
    hidden = set(cfg.path.hide) if cfg.path else set()
    visible = [stage for stage in STAGES if stage.id not in hidden]
    rules = {stage.id: stage.rules or tuple(rule for area in stage.areas for rule in AREAS.get(area, ()))
             for stage in visible}
    selected = {rule for stage in visible if stage.id != "submission" for rule in rules[stage.id]}
    if "R-41" in selected:
        selected.add("R-02")  # resolves contract references in prior-work records
    ctx = Ctx(root=root, config=cfg)
    results = evaluate_rules(ctx, sorted(selected & RULE_FUNCS.keys()))
    stages = []
    for stage in visible:
        if stage.id == "submission":
            rows = evaluate_rules(Ctx(root=root, config=cfg, final=True), sorted(rules[stage.id]))
        else:
            rows = [r for r in results if r.rule in rules[stage.id]]
        if stage.id == "runs-and-results":
            rows = [r for r in rows if r.rule != "R-31" or (cfg.run and r.subject == cfg.run.ledger)]
        stages.append(_row(root, cfg, stage, rows))
    return {"stages": stages}


def render(doc: dict) -> str:
    lines = []
    for stage in doc["stages"]:
        lines.append(f"{stage['state']}  {stage['label']} · {stage['summary']}")
        lines.append(f"  Next · {stage['next']}")
        lines.extend(f"  Contradicts · {row['claim']} ({row['path']})" for row in stage["contradictions"])
        lines.extend(f"  {row['id']} {row['state']} · {row['summary']}" for row in stage["rules"])
        lines.extend(f"  {path}" for path in stage["records"])
    return "\n".join(lines) or "All publication stages are hidden."
