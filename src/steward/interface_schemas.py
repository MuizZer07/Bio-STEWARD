"""Models for the JSON documents advertised by the CLI interface."""

from __future__ import annotations

import inspect
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, create_model
from typing_extensions import NotRequired, TypedDict

from .audit import WITHHELD
from .cockpit_actions import Action, DecisionAction, MilestoneAction, ProjectPath, RunAction, SprintAction
from .interface import ERROR_SCHEMA, INTERFACE_SCHEMA, OTHER_SCHEMAS, READ_COMMANDS, TAGGED_COMMANDS
from .issues import LastError
from .milestones import Outcome
from .models import Hex64, PaperSpec, PathStageId, PinDeprecation, Venue
from .records import Study as StudyRecord
from .report import ResultItem, Summary
from .research_map import Kind as ResearchMapKind
from .sprint import Limits, Window
from .status import Status
from .talk import TalkPlan

Object = dict[str, JsonValue]
Sha256Ref = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]


class ProgressAudit(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={
        "anyOf": [{"required": ["where", "usage", "pending", "reach"]}, {"required": [WITHHELD]}],
    })

    schema_: Literal["steward.progress_audit/0.1"] = Field(alias="schema")
    where: Object = Field(default_factory=dict)
    usage: Object = Field(default_factory=dict)
    pending: Object = Field(default_factory=dict)
    reach: Object = Field(default_factory=dict)
    redacted: JsonValue = Field(None, alias=WITHHELD)

class Command(TypedDict):
    argv: list[str]
    schema: str | None
    legacy_argv: NotRequired[list[str]]
    deprecated: NotRequired[str]


class Problem(TypedDict):
    status: str
    code: str
    field: NotRequired[str]
    path: NotRequired[str]
    message: NotRequired[str]
    value: NotRequired[JsonValue]


class Threshold(TypedDict):
    split: str
    metric: str
    against: str
    state: Literal["met", "not met", "not evaluable"]
    message: str


class IdOverlap(TypedDict):
    splits: list[str]
    count: int
    ids: list[str]


class GroupOverlap(TypedDict):
    splits: list[str]
    count: int
    groups: list[str]


class ImpactOutput(TypedDict):
    output: str
    run: str
    state: Literal["current", "stale", "changed since run"]
    inputs_changed: list[str]
    code_changed: list[str]


class ImpactValue(TypedDict):
    paper: str
    value: str
    source: str


class ImpactDisplay(TypedDict):
    paper: str
    display: str
    inputs: list[str]


class Difference(TypedDict):
    a: JsonValue
    b: JsonValue
    field: str


class Comparison(TypedDict):
    a: JsonValue
    b: JsonValue
    pointer: NotRequired[str]
    output: NotRequired[str]
    tolerance: NotRequired[str | None]
    leaf: NotRequired[bool]
    state: str
    within: bool


class Run(TypedDict):
    run: str | None
    label: str
    status: str
    duration_s: float | None
    peak_rss_mb: float | None
    exit_code: int | None
    time: str | None


class Delivery(TypedDict):
    peer: str
    state: str


class Observation(TypedDict):
    by: str
    state: str
    evidence: str


class ReplyOption(TypedDict):
    state: str
    label: str
    note_required: bool
    hint: str


class ExchangeItem(TypedDict):
    # The local status view also lists entries whose front matter has not passed validation.
    id: JsonValue
    place: Literal["inbox", "outbox", "responses", "oneway", "peer"]
    kind: JsonValue
    title: JsonValue
    state: str
    delivery: NotRequired[Delivery]
    observed: NotRequired[Observation]
    observed_latest: NotRequired[Observation]
    reply_options: NotRequired[list[ReplyOption]]


class Dependency(TypedDict):
    name: str
    version: str
    licence: str | None
    how: str | None
    status: str
    why: str
    use: NotRequired[Literal["linked", "bundled", "invoked"]]
    exception: NotRequired[bool]


class Caller(TypedDict):
    path: str
    via: Literal["module", "reference", "module+reference"]
    ignored: NotRequired[bool]


class Pin(TypedDict):
    name: str
    package: str
    version: str
    state: str
    reasons: list[str]
    protects: list[str]
    callers: NotRequired[list[str] | None]
    caller_rule: NotRequired[str]
    caller_detail: NotRequired[list[Caller] | None]
    deprecated: NotRequired[PinDeprecation]
    object: NotRequired[Sha256Ref]  # W12 F10: the retire authorization's object, "sha256:<hex>" (pins.plan)


class ResearchRecord(TypedDict):
    id: str
    kind: str
    title: str
    date: str
    check: str


class Study(TypedDict):
    id: str
    title: str
    kind: str
    status: str
    check: str | None
    inputs: int
    papers: list[str]


class DirectoryUsage(TypedDict):
    path: str
    state: Literal["outside", "absent", "present"]
    cap_mb: float
    size_mb: NotRequired[float]
    over: NotRequired[bool]


class FileSize(TypedDict):
    path: str
    size_mb: float


class CleanupCandidate(TypedDict):
    cls: str
    path: str
    kind: Literal["dir", "file"]
    size: int
    volume: str
    external: bool
    users: list[str]
    refusals: list[str]
    entries: int


class Artifact(TypedDict):
    path: str
    state: Literal["outside", "absent", "changing", "present"]
    sha256: NotRequired[str]
    size: NotRequired[int]
    annex_key: NotRequired[bool]


class MilestoneStatus(TypedDict):
    id: str
    title: str
    kind: str
    due: str
    internal: str
    days_left: float
    state: str
    open_work: int
    progress: dict[str, Object]
    outcome: NotRequired[Outcome]


class DecisionSource(TypedDict):
    path: str
    line: int
    heading: str


class DecisionQuote(TypedDict):
    who: str | None
    text: str


class RecordedDecision(DecisionSource):
    date: str
    title: str
    quotes: list[DecisionQuote]
    decision: str | None
    consequences: str | None
    body: str


class OpenDecision(TypedDict):
    question: str
    options: list[str]
    path: str
    line: int


class DateDrift(TypedDict):
    id: str
    first_due: str | None
    current_due: str
    days: float | None
    moves: int
    recorded_move: bool


class ScopeDrift(TypedDict):
    reason: Literal["unassigned_task", "missing_task", "dropped_task", "unstarted_task", "roadmap_without_task"]
    id: str
    milestone: str | None
    path: str
    line: int | None


class OrderDrift(TypedDict):
    earlier: str
    later: str
    started_tasks: list[str]


class DueChange(TypedDict):
    before: str
    after: str


class PlanChange(TypedDict):
    kind: Literal["milestone", "roadmap"]
    id: str
    path: str
    commit: str | None
    time: str | None
    fields: list[str]
    due: DueChange | None
    decision: DecisionSource | None
    milestone_title: NotRequired[str]


class TimelineDrift(TypedDict):
    history: Literal["available", "unavailable", "shallow", "partial"]
    notes: list[str]
    date: list[DateDrift]
    scope: list[ScopeDrift]
    order: list[OrderDrift]
    changes: list[PlanChange]


class AgentTotal(TypedDict):
    agent: str
    tokens: int


class ModelTotal(AgentTotal):
    model: str | None
    input: int
    output: int
    cache_read: int | None
    cache_write: int | None
    cost: float | None


class ToolOutput(TypedDict):
    agent: str
    session: str | None
    bytes: int
    log_path: str
    time_ms: int
    paths: list[str]


class FileReads(TypedDict):
    path: str
    reads: int


class TaskWindow(TypedDict):
    """X05: one window of a task and the record it came from: `task-tokens` (opened by hand), `agents` (the agents
    ledger), `sprint` (a sprint ledger), `run` (the run ledger) or `all activity` (no window recorded)."""
    source: Literal["task-tokens", "agents", "sprint", "run", "all activity"]
    ledger: str | None
    start: str
    end: str | None


class TaskAttempt(TypedDict):
    """0.23.0 (STW-061 D02): one attempt of a delegated sprint task, as the agents ledger records it."""

    attempt: int
    agent: str
    model: str | None
    outcome: str | None  # redelegated, review, done or failed
    reason: str | None  # the "cannot run" ending of a re-delegated attempt
    tokens: int | None


class TaskTokens(TypedDict):
    task: str
    tokens: int | None
    cost: float | None
    models: list[ModelTotal]
    agents: list[AgentTotal]
    status: str
    issues: list[str]
    files_read: list[FileReads]
    tool_outputs: list[ToolOutput]
    windows: NotRequired[list[TaskWindow]]  # X05: with --format json; oldest first
    attempts: NotRequired[list[TaskAttempt]]  # D02: a sprint task's attempts by the supervisor; newest first
    cache_share: NotRequired[float | None]  # T5 (1.3): cache reads / all input; null when a log does not record them


class SourceFile(TypedDict):
    path: str
    status: str
    issues: list[str]


class Source(TypedDict):
    status: str
    files: list[SourceFile]


def _document(name, tag, **fields):
    return create_model(
        name,
        __config__=ConfigDict(extra="forbid"),
        schema_=(Literal[tag], Field(alias="schema")),
        # A (annotation, default) pair is an optional field (S7: 1.0 adds optional fields only).
        **{key: annotation if isinstance(annotation, tuple) else (annotation, ...) for key, annotation in fields.items()},
    )


SCHEMAS = {"steward.progress_audit-0.1.schema.json": ProgressAudit,
           "steward.last_error-0.1.schema.json": LastError}


def _add(command, name, **fields):
    tag = INTERFACE_SCHEMA if command == "interface" else TAGGED_COMMANDS[command]
    stem, version = tag.split("/")
    SCHEMAS[f"{stem}-{version}.schema.json"] = _document(name, tag, **fields)


_add("interface", "Interface", interface_version=Literal[1], tool_version=str, schema_files=dict[str, str],
     error_schema=str, commands=dict[str, Command], exit_codes=dict[str, str])
_add("benchmark results", "BenchmarkResults", cells=dict[str, str], missing=list[str],
     thresholds=list[Threshold], problems=list[Problem])
_add("benchmark splits", "BenchmarkSplits", counts=dict[str, int], id_overlap=list[IdOverlap],
     group_overlap=list[GroupOverlap], time_range=dict[str, list[str]], checked=list[str], problems=list[Problem])
_add("diff impact", "DiffImpact", outputs=list[ImpactOutput], downstream=list[ImpactValue | ImpactDisplay], coverage=str)
_add("diff run", "DiffRun", verdict=Literal["repeatable", "not repeatable", "incomplete"], repeatable=bool,
     compared=int, evidence=int, metrics_precision=dict[str, str], not_comparable=int, finished=bool,
     results=list[Comparison], environment_differences=list[Difference])
_add("diff runs", "DiffRuns", runs=list[Run])
_add("exchange status", "ExchangeStatus", items=list[ExchangeItem])
_add("licence inventory", "LicenceInventory", declared=str, distribution=str, policy=str, dependencies=list[Dependency])
_add("pins status", "PinsStatus", pins=list[Pin])
_add("research list", "ResearchList", records=list[ResearchRecord], invalid=list[str])
_add("storage audit", "StorageAudit", directories=list[DirectoryUsage], largest_untracked=list[FileSize])
_add("storage scan", "StorageScan", candidates=list[CleanupCandidate])
_add("storage verify", "StorageVerify", artifacts=list[Artifact], problems=list[Problem])
_add("study list", "StudyList", studies=list[Study], invalid=list[str])
_add("timeline", "Timeline", milestones=list[MilestoneStatus], drift=TimelineDrift)
_add("tokens report", "TokensReport", tasks=list[TaskTokens], sources=dict[str, Source], issues=list[str],
     currency=str | None, cache_share=(float | None, None))  # T5 (1.3): optional, over the tasks listed


class PlanTask(TypedDict):
    id: str
    state: str


class PlanTaskProgress(TypedDict):
    done: int
    total: int
    tasks: list[PlanTask]


class PlanRecord(TypedDict):
    id: str
    title: str
    state: str
    date: str | None
    path: str
    line: Annotated[int, Field(ge=1)]


class PlanDrift(TypedDict):
    date: DateDrift | None
    scope: list[ScopeDrift]
    order: list[OrderDrift]
    changes: list[PlanChange]


class RoadmapPlan(PlanRecord):
    kind: Literal["roadmap"]
    progress: PlanTaskProgress | None
    drift: PlanDrift


class ReleasePlanProgress(TypedDict):
    tag: str | None


class ReleasePlanDrift(TypedDict):
    changed_since_tag: bool


class ReleasePlan(PlanRecord):
    kind: Literal["release"]
    progress: ReleasePlanProgress
    drift: ReleasePlanDrift | None


class SprintPlanDrift(TypedDict):
    unplanned_tasks: list[str]
    missing_tasks: list[str]


class SprintPlan(PlanRecord):
    kind: Literal["sprint"]
    progress: PlanTaskProgress
    drift: SprintPlanDrift | None


class MilestonePlan(PlanRecord):
    kind: Literal["milestone"]
    progress: dict[str, Object]
    drift: PlanDrift


Plan = Annotated[RoadmapPlan | ReleasePlan | SprintPlan | MilestonePlan, Field(discriminator="kind")]


# 0.21.0 (W02, STW-047 C3 – C8): the documents of explain, check --digest-only, init --dry-run, skills list, and the
# error document of a command that needs a configured project.
def _add_tag(tag, name, **fields):
    stem, version = tag.split("/")
    SCHEMAS[f"{stem}-{version}.schema.json"] = _document(name, tag, **fields)


class ResearchMapOutput(TypedDict):
    path: ProjectPath
    state: Literal["recorded", "missing"]


class ResearchMapNode(TypedDict):
    id: str
    kind: ResearchMapKind
    title: str
    path: str
    state: str
    marks: list[Literal["dead-end", "contradicts", "superseded", "stale"]]
    run_id: NotRequired[str]
    action: NotRequired[RunAction]
    inputs: NotRequired[list[ProjectPath]]
    outputs: NotRequired[list[ResearchMapOutput]]


ResearchMapEdge = TypedDict("ResearchMapEdge", {"from": str, "to": str, "relation": str})
ResearchMapDangling = TypedDict("ResearchMapDangling", {
    "from": str, "reference": str, "relation": str, "path": str, "reason": Literal["missing", "ambiguous"],
})
_add_tag(OTHER_SCHEMAS["research map"], "ResearchMap", nodes=list[ResearchMapNode], edges=list[ResearchMapEdge],
         dangling=list[ResearchMapDangling])


class PaperSpecRef(TypedDict):
    path: str
    record: PaperSpec | None


class VenueRef(TypedDict):
    path: str
    record: Venue | None


class PaperBuild(TypedDict):
    state: Literal["built", "missing"]
    pdf: str | None


class ManifestState(TypedDict):
    state: Literal["complete", "incomplete"]
    not_present: list[str]


class PaperReadiness(TypedDict):
    summary: Summary
    results: list[ResultItem]
    submission_manifest: ManifestState


class SubmissionChange(TypedDict):
    path: str
    state: Literal["added", "changed", "removed"]


class SinceSubmission(TypedDict):
    manifest: str
    changes: list[SubmissionChange]
    error: NotRequired[str]


class PaperStatus(TypedDict):
    name: str
    spec: PaperSpecRef
    venue: VenueRef
    build: PaperBuild
    readiness: PaperReadiness
    since_submission: NotRequired[SinceSubmission]


class TalkPlanRef(TypedDict):
    path: str
    record: TalkPlan | None


class TalkExport(TypedDict):
    state: Literal["available", "missing"]
    path: str | None


class TalkStatus(TypedDict):
    name: str
    plan: TalkPlanRef
    engine: Literal["beamer", "quarto", "pptx", "keynote", "unknown"]
    export: TalkExport
    layout_checks: list[ResultItem]


_add_tag(OTHER_SCHEMAS["paper status"], "PapersStatus", papers=list[PaperStatus])
_add_tag(OTHER_SCHEMAS["talk status"], "TalksStatus", talks=list[TalkStatus])


_add_tag(OTHER_SCHEMAS["plans"], "Plans", plans=list[Plan],
         history=Literal["available", "unavailable", "shallow", "partial"], notes=list[str])


class ManifestFile(TypedDict):
    path: str
    size: int
    sha256: Hex64


class GitState(TypedDict):
    head: str
    dirty: str


# W12 F11: the two documents `steward interface` names that had no bundled schema. Both commands write JSON by default
# (no --format option), so these schemas describe their output as it has always been written.
_add_tag("steward.submission_manifest/0.1", "SubmissionManifest", paper=str, git=GitState | Literal["unknown"],
         files=list[ManifestFile], not_present=list[str])
_add_tag("steward.shards/0.1", "Shards", shards=list[list[str]], totals=list[float], merge=str)


# 0.25.0 (Q02, C13): review rounds. The record files have schemas too, so an editor or agent can validate them.
class ReviewMissing(TypedDict):
    comment: str
    missing: list[Literal["disposition", "reason", "response"]]


class ReviewGate(TypedDict):
    eligible: bool
    blocking: list[ReviewMissing]
    notes: list[str]


class ReviewComment(TypedDict):
    id: str
    path: str
    reviewer: str
    comment: str
    disposition: Literal["accepted", "partly", "declined"] | None
    reason: str | None
    tasks: list[str]
    changes: list[str]
    response: str
    missing: list[Literal["disposition", "reason", "response"]]


class ReviewInvalid(TypedDict):
    path: str
    error: str


class ReviewCounts(TypedDict):
    comments: int
    accepted: int
    partly: int
    declined: int
    answered: int


class ReviewRound(TypedDict):
    id: str
    path: str
    paper: str
    title: str | None
    received: str
    manifest: str
    comments: list[ReviewComment]
    invalid: list[ReviewInvalid]
    counts: ReviewCounts
    gate: ReviewGate


class ReviewChange(TypedDict):
    kind: Literal["number", "figure", "table", "text", "build"]
    ref: str
    path: str | None
    state: Literal["added", "removed", "changed"]
    before: str | None
    after: str | None
    explained_by: list[str]
    unexplained: bool


class ReviewLinked(TypedDict):
    comment: str
    change: str


from .review_rounds import CommentFile as ReviewCommentFile, RoundFile as ReviewRoundFile  # noqa: E402

SCHEMAS["steward.review_round_file-0.1.schema.json"] = ReviewRoundFile
SCHEMAS["steward.review_comment-0.1.schema.json"] = ReviewCommentFile
_add_tag(OTHER_SCHEMAS["review status"], "ReviewRounds", rounds=list[ReviewRound])
_add_tag(OTHER_SCHEMAS["review impact"], "ReviewImpact", round=str, paper=str, manifest=str,
         numbers_from=Literal["manifest file", "git", "none", "unavailable"], changes=list[ReviewChange],
         unexplained=int, linked_but_unchanged=list[ReviewLinked], notes=list[str])


# 0.25.0 (Q03, C16): validation records. The record file has a schema too.
class ValidationClaim(TypedDict):
    text: str
    where: str  # claim_map:<id>, value:<key> or paper:<name>#<section>


class ValidationEvidence(TypedDict):
    kind: Literal["file", "accession", "doi", "planned"]
    ref: str | None
    sha256: str | None
    state: Literal["match", "changed", "missing"] | None  # a file's bytes against the recorded SHA-256


class ValidationRecordDoc(TypedDict):
    id: str
    path: str
    dated: str
    by: str
    model: str | None
    kind: Literal["orthogonal_assay", "independent_cohort", "replication", "perturbation", "literature", "simulation",
                  "other"]
    note: str | None
    outcome: Literal["planned", "running", "supports", "contradicts", "inconclusive"]
    claim: ValidationClaim
    study: str
    evidence: ValidationEvidence
    supersedes: str | None
    superseded_by: list[str]
    current: bool


class ValidationOutcome(TypedDict):
    id: str
    outcome: Literal["planned", "running", "supports", "contradicts", "inconclusive"]


class ValidatedClaim(TypedDict):
    where: str
    text: str
    records: list[str]
    current: list[ValidationOutcome]
    contradicted: bool


class ValidationInvalid(TypedDict):
    path: str
    error: str


from .validation import ValidationFile  # noqa: E402

SCHEMAS["steward.validation-0.1.schema.json"] = ValidationFile
_add_tag(OTHER_SCHEMAS["validation list"], "Validations", dir=str, records=list[ValidationRecordDoc],
         claims=list[ValidatedClaim], contradictions=list[str], invalid=list[ValidationInvalid])
_add_tag(OTHER_SCHEMAS["decisions"], "Decisions", entries=list[RecordedDecision], open_decisions=list[OpenDecision])


class HangarSuggestion(TypedDict):
    module: str
    kind: Literal["on", "import"]
    title: str
    why: str
    file: str
    command: str


class HangarModule(TypedDict):
    id: str
    name: str
    group: str
    line: str
    on: bool
    seen: str | None
    switch: Literal["on", "off"] | None
    words: int
    download: str | None
    guide: str


class HangarMuted(TypedDict):
    module: str
    at: str
    why: str | None


class HangarManual(TypedDict):
    id: str
    name: str
    group: str
    line: str
    when: str
    gives: str
    does: str
    gets: str
    say: str
    start: str
    commands: list[str]
    guide: str
    words: int
    download: str | None
    switch: Literal["on", "off"] | None
    seen: str | None
    picture: str


_add_tag(OTHER_SCHEMAS["hangar"], "Hangar", project=str, suggestions=list[HangarSuggestion], modules=list[HangarModule], not_for_me=list[HangarMuted])
_add_tag(OTHER_SCHEMAS["hangar manual"], "HangarManualPage", manual=HangarManual)
_add_tag(OTHER_SCHEMAS["upgrade --check"], "Upgrade", installed_version=str, latest_version=str | None,
         source=Literal["exchange", "pypi"] | None, install_method=Literal["uv-tool", "pipx", "pip", "channel", "unknown"],
         install_source=(Literal["index", "git", "direct"] | None, None),
         channel=Literal["dev", "stable"] | None, upgrade_available=bool, command=list[str] | None, note=str | None)


class CodeFix(TypedDict):
    code: str
    fix: str | None


class RuleExplained(TypedDict):
    rule: str
    name: str
    version: int
    area: str
    areas: list[str]
    governance: str
    checks: str
    why: str
    pass_does_not_mean: str
    fix: str
    codes: list[CodeFix]
    run: str


class ReportDigests(TypedDict):
    inputs_digest: str
    tree_digest: str
    tool_version: str


class InitAction(TypedDict):
    verb: Literal["create", "skip", "update", "unchanged", "print"]
    path: str
    note: str
    content: NotRequired[str]


class Bundle(TypedDict):
    name: str
    budget_words: int | None
    skills: list[str]


class Skill(TypedDict):
    name: str
    bundles: list[str]
    description: str


class SkillCopy(TypedDict):
    code: str
    path: str
    failed: bool
    message: NotRequired[str]
    value: NotRequired[JsonValue]


class SkillsProject(TypedDict):
    configured: bool
    canonical: str | None
    canonical_usable: bool | None
    installed: list[str]
    copies: list[SkillCopy]


_add_tag(OTHER_SCHEMAS["explain"], "Explain", tool_version=str, rules=list[RuleExplained])
_add_tag(OTHER_SCHEMAS["check --digest-only"], "Digest", tool_version=str, inputs_digest=str | None,
         tree_digest=str, report=ReportDigests, current=bool, changed=list[str], reason=str)
_add_tag(OTHER_SCHEMAS["init"], "InitPlan", tool_version=str, dry_run=Literal[True], profile=str, kits=list[str],
         goals=list[str], templates=list[str], actions=list[InitAction], tables=list[str], next=list[str])
_add_tag(OTHER_SCHEMAS["skills list"], "SkillsList", tool_version=str, bundles=list[Bundle], skills=list[Skill],
         project=SkillsProject | None)
_add_tag(ERROR_SCHEMA, "Error", tool_version=str, code=Literal["not_configured", "invalid_input", "incomplete"], message=str, exit=int,
         hint=str | None)


# 0.21.0 (W03; STW-048 C10, C12; C21): steward next, steward tidy, steward notifications.
TIDY_KINDS = Literal["stale_task", "contradiction", "stale_page", "exchange", "leftover", "memory"]


class TidyItem(TypedDict):
    id: str
    kind: TIDY_KINDS
    subject: str
    message: str
    age_days: float | None
    command: str | None
    action: NotRequired[Action]


class TidyThresholds(TypedDict):
    stale_days: int
    handoff_days: int
    memory_days: int
    archive: str
    memory_folders: int


class TidyCounts(TypedDict):
    stale_task: int
    contradiction: int
    stale_page: int
    exchange: int
    leftover: int
    memory: int


class Resume(TypedDict):
    path: str
    age_days: float | None
    committed: bool
    next: list[str]
    open_decisions: list[str]
    command: str
    summary: NotRequired[str]
    read_first: NotRequired[list[ProjectPath]]


class Blocker(TypedDict):
    kind: Literal["rule", "task", "exchange", "signature"]
    id: str
    command: str


class NextMilestone(TypedDict):
    id: str
    title: str
    kind: str
    due: str
    days_left: float
    state: str
    open_work: int
    blockers: list[Blocker]
    command: str
    item_key: NotRequired[str]
    action: NotRequired[Action | MilestoneAction]


class NextEntry(TypedDict):
    kind: Literal["signature", "decision", "exchange", "task_waiting", "task_failed", "task_done", "task_running",
                  "task_ordered", "task_review", "task_limited",  # D02: the master's review; a wait for a reset
                  "machine",  # 1.7.0: a rented machine that may still be running
                  "incident"]  # 1.8.0: an incident report without a record, or a lesson without a decision
    id: str
    title: str
    source: str
    command: str
    time: str | None
    item_key: NotRequired[str]
    action: NotRequired[Action | DecisionAction]
    excerpt: NotRequired[Annotated[str, Field(max_length=200)] | None]
    decision: NotRequired[str | None]
    reply_options: NotRequired[list[ReplyOption]]
    question: NotRequired[str]
    options: NotRequired[list[str]]
    line: NotRequired[int]


class SinceEntry(TypedDict):
    """P03: one change since the last session handoff, newest first, with its source."""
    kind: Literal["commit", "decision", "exchange", "sprint", "release"]
    id: str
    title: str
    source: str
    line: int | None
    time: str | None
    item_key: NotRequired[str]
    action: NotRequired[Action]
    excerpt: NotRequired[Annotated[str, Field(max_length=200)] | None]
    decision: NotRequired[str | None]
    reply_options: NotRequired[list[ReplyOption]]


class NextTidy(TypedDict):
    counts: TidyCounts
    total: int
    command: str


class Notification(TypedDict):
    id: str
    kind: Literal["upgrade", "exchange", "task_finished", "task_failed", "task_waiting", "approval", "gate",
                  "milestone", "watchdog_stop", "watchdog_pause"]
    time: str | None
    source: str
    title: str
    command: str
    urgent: bool
    item_key: NotRequired[str]
    action: NotRequired[Action | MilestoneAction]
    excerpt: NotRequired[Annotated[str, Field(max_length=200)] | None]
    decision: NotRequired[str | None]
    reply_options: NotRequired[list[ReplyOption]]
    milestone_id: NotRequired[str]
    milestone_title: NotRequired[str]


class NextTool(TypedDict):
    """1.8.0: at most one module of Steward that this project could use."""
    module: str
    title: str
    command: str


_add_tag(OTHER_SCHEMAS["next"], "Next", tool_version=str, now=str, project=str, resume=Resume | None,
         milestone=NextMilestone | None, waiting_on_human=list[NextEntry], waiting_on_agents=list[NextEntry],
         since=list[SinceEntry], tidy=NextTidy, hangar=(NextTool | None, None), notes=list[str])
_add_tag(OTHER_SCHEMAS["tidy"], "Tidy", tool_version=str, now=str, thresholds=TidyThresholds, items=list[TidyItem],
         counts=TidyCounts, total=int, notes=list[str])
_add_tag(OTHER_SCHEMAS["notifications"], "Notifications", tool_version=str, now=str, days=int,
         items=list[Notification], notes=list[str])


class BoardTaskWindow(TypedDict):
    """P03: the task's newest recorded window (`task-tokens`, `agents` or `sprint`)."""
    open: bool
    start: str
    end: str | None
    source: Literal["task-tokens", "agents", "sprint"]
    ledger: str | None


class BoardTask(TypedDict):
    id: str
    path: str
    status: str
    closed: bool
    archived: bool
    owner: str | None
    implementer: str | None
    window: BoardTaskWindow | None
    stale: bool
    stale_reason: str | None


class PendingAuthorization(TypedDict):
    nonce: str
    payload_sha256: Hex64
    repo_id: str
    project: str
    peer: str | None
    requester: str | None
    action: str
    object: str
    scope: str
    budget: str
    expires: str
    baseline: str
    state: Literal["waiting", "signed", "expired", "foreign", "unverified"]
    reason: NotRequired[Annotated[str, Field(description="Verification failure for an unverified tag.")]]
    summary: NotRequired[str]
    tag: str
    path: str
    sign_argv: list[str] | None
    sign_command: str | None


class SkippedPeer(TypedDict):
    peer: str
    reason: Literal["no_local_checkout", "not_steward_project"]


class VerifiedAuthorization(TypedDict):
    tag: str
    verified: Literal[True]
    action: str
    principal: str
    trust_source: str


class UnverifiedAuthorization(TypedDict):
    tag: str
    verified: Literal[False]
    step: str
    message: str


class SignerKey(TypedDict):
    principal: str
    type: str
    hardware: str
    fingerprint: NotRequired[str | None]  # 1.7.0; null for a line that cannot be read


class SprintCheck(TypedDict):
    command: str
    exit: int | None
    note: NotRequired[str]
    serial: NotRequired[bool]  # Q06: present (true) when the command ran under the sprint's serial lock


class SprintCommit(TypedDict):
    commit: str
    subject: str


class SprintStep(TypedDict):
    tool: str
    command: str


class SprintAttempt(TypedDict):
    agent: str | None
    model: str | None
    role: Literal["worker", "master"] | None
    started: str | None
    ended: str | None
    outcome: Literal["redelegated", "review", "done", "failed"] | None
    reason: str | None
    reset: str | None


class SprintDelegation(TypedDict):
    """0.23.0 (STW-061 D02): who ran a delegated task, a wait for a reset time, the review brief, and every attempt
    (newest first)."""

    role: Literal["worker", "master"] | None
    agent: str | None
    until: str | None
    review: str | None
    attempts: list[SprintAttempt]


class WatchdogReadings(TypedDict):
    available_mem_mb: float
    swap_used_mb: float
    swap_growth_mb: float
    free_disk_mb: float
    load_1m: float | None


class SprintTask(TypedDict):
    id: str
    title: str
    state: str
    ordered: bool
    held: bool
    after: list[str]
    branch: str | None
    run: str | None
    commit: str | None
    checks: list[SprintCheck]
    limits: Limits
    note: str | None
    agent: Literal["claude-code", "codex", "antigravity", "muse", "shell", "auto"]
    model: str | None
    permissions: Literal["read-only", "edit", "edit-and-run"] | None
    started: str | None
    ended: str | None
    log: str | None
    run_log: str | None
    commits: list[SprintCommit]
    changed_files: list[str]
    last_commit_subject: str | None
    last_step: SprintStep | None
    uncommitted: list[str]
    watchdog_readings: NotRequired[WatchdogReadings]
    delegation: NotRequired[SprintDelegation]  # D02: only for a delegated task


class Handoff(TypedDict):
    path: str
    text: str | None
    commit: str | None
    commit_date: str | None


class AddedRecords(TypedDict):
    count: int
    paths: Annotated[list[str], Field(description="Unique paths, newest change first within the interval.")]


class SinceHandoff(TypedDict):
    commits: int
    tasks: AddedRecords
    decisions: AddedRecords


class HandoffRevision(TypedDict):
    commit: str | None
    date: str | None
    path: str
    state: list[str]
    tests: str | None
    next_steps: list[str]
    open_decisions: list[str]
    open_items: list[str]
    working_agreements: list[str]
    read_first: list[str]
    signature: str | None
    since_previous: SinceHandoff | None
    show_argv: NotRequired[Annotated[list[str], Field(
        description="S7 (C04): the argv that prints this handoff as committed (read-only); with a commit only.")]]


_add_tag(OTHER_SCHEMAS["session history"], "HandoffHistory", path=str, note=str | None,
         handoffs=Annotated[list[HandoffRevision], Field(description="Newest first in Git date order.")])


class FrozenStatus(TypedDict):
    name: str
    sha256: str
    confirmatory: bool
    amendment_proposed: bool


class ClosedSet(TypedDict):
    name: str
    state: Literal["replaced", "retired"]
    by: str | None
    time: str


class DatasetStatus(TypedDict):
    name: str
    role: str


class ChannelStatus(TypedDict):
    name: str
    channel: Literal["dev", "stable"] | None
    tag: str | None
    time: str | None


class ReadProblem(TypedDict):
    code: str
    message: str


class DisplayStatus(TypedDict):
    id: str
    kind: Literal["figure", "table"]
    label: str
    output: str
    missing: list[str]


class CitationProblem(ReadProblem):
    path: NotRequired[str]


class UnverifiedCitation(TypedDict):
    key: str
    id: str


class MismatchedCitation(UnverifiedCitation):
    title: str


class Preference(TypedDict):
    value: JsonValue
    layer: str


class TalkSuggestion(TypedDict):
    claim_ceiling: str | None
    pattern: str
    roles: list[str]
    max_slides: int
    max_slides_source: Literal["set", "auto"]
    density: str
    preferences: dict[str, Preference]


class SprintClosed(TypedDict):
    time: str | None
    via: Annotated[Literal["close", "stop"], Field(
        description="close: recorded by `sprint close`; stop: stopped with every task done or skipped.")]


class SprintAgentCount(TypedDict):
    agent: str
    tasks: int


class SprintSummary(TypedDict):
    id: str
    path: str
    window: Window
    dispatch: Literal["order", "auto"]
    max_parallel: int
    task_count: int
    state_counts: dict[str, int]
    agents: list[SprintAgentCount]
    merged: int
    accepted: int
    reworked: int
    report: str | None
    started: str | None
    finished: str | None
    elapsed_seconds: float | None
    closed: NotRequired[SprintClosed]  # S7 (C04): only for a closed sprint


_add_tag(OTHER_SCHEMAS["sprint list"], "Sprints", sprints=list[SprintSummary])


_add_tag(READ_COMMANDS["task board"], "TaskBoard", board=str | None, tasks=list[BoardTask])
_add_tag(READ_COMMANDS["authorize pending"], "AuthorizePending", items=list[PendingAuthorization],
         waiting=int, skipped=list[SkippedPeer],
         passkey=(Literal["trusted", "elsewhere", "none"] | None,
                  Field(None, description="1.6.0: a passkey for the signing page is in the pinned trust root (`trusted`), "
                                          "only in another pinned project (`elsewhere`), or in neither (`none`).")))
_add_tag(READ_COMMANDS["authorize list"], "AuthorizeList", items=list[VerifiedAuthorization | UnverifiedAuthorization])
_add_tag(READ_COMMANDS["authorize keys"], "AuthorizeKeys", baseline=str, keys=list[SignerKey],
         trust_root=(Literal["user", "env", "working-tree"] | None, Field(None, description="1.7.0: where the baseline and the keys come from: "
                     "the user's pin, the STEWARD_TRUST_* variables, or [policy] in steward.toml (not pinned).")),
         signers_found=(bool | None, Field(None, description="1.7.0: false when the baseline has no signers file.")))
_add_tag(READ_COMMANDS["sprint status"], "SprintStatus", id=str, path=str, window=Window,
         window_state=Literal["not open", "open", "ended"], dispatch=Literal["order", "auto"], tasks=list[SprintTask],
         closed=(SprintClosed | None, Field(None, description="S7 (C04): present only for a closed sprint.")))
_add_tag(READ_COMMANDS["session start"], "SessionStart", constitution=str | None, handoff=Handoff)
_add_tag(READ_COMMANDS["study show"], "StudyShow", path=str, check=str | None, study=StudyRecord)
_add_tag(READ_COMMANDS["integrity status"], "IntegrityStatus", frozen=list[FrozenStatus],
         history=(list[ClosedSet], Field(default_factory=list)), datasets=list[DatasetStatus])
_add_tag(READ_COMMANDS["spend status"], "SpendStatus", calls=int, committed=float, actual=float, unknown_cost_calls=int,
         cap=float, currency=str)
_add_tag(READ_COMMANDS["release status"], "ReleaseStatus", mode=Literal["mirror", "open"], remote=str | None,
         last_public=str | None, last_public_pushed=bool | None, unpublished=list[str], staging=str | None)
_add_tag(READ_COMMANDS["channel status"], "ChannelsStatus", channels=list[ChannelStatus])
_add_tag(READ_COMMANDS["paper values"], "PaperValues", paper=str, path=str, values=dict[str, str], errors=dict[str, ReadProblem])
_add_tag(READ_COMMANDS["paper displays"], "PaperDisplays", paper=str, path=str, displays=list[DisplayStatus])
_add_tag(READ_COMMANDS["paper citations"], "PaperCitations", paper=str, path=str, verified=int,
         mismatched=list[MismatchedCitation], unverified=list[UnverifiedCitation], problems=list[CitationProblem])
class VideoScene(TypedDict):
    id: str
    kind: Literal["narrative", "quiz"]
    start_s: float
    end_s: float
    representation: Literal["footage", "data", "illustrative", "invented-data", "prediction", "hypothetical", "fiction"]
    claims: list[str]


class VideoFinding(TypedDict):
    code: str
    value: str
    message: str


class VideoBlock(TypedDict):
    rule: str
    status: Literal["FAIL", "INCOMPLETE", "UNKNOWN"]
    reason: str


class VideoNotApplicable(TypedDict):
    rule: str
    reason: str


class VideoChecks(TypedDict):
    state: Literal["clear", "blocked"]
    blocked_by: list[VideoBlock]
    not_applicable: list[VideoNotApplicable]
    for_review: list[VideoFinding]


class VideoOutputReview(TypedDict):
    file: str
    exists: bool
    review: Literal["approved", "not approved", "lapsed"]
    written_by_agent: bool
    answers: dict[str, str]


class VideoReviewState(TypedDict):
    state: Literal["approved", "not approved", "lapsed"]
    outputs: list[VideoOutputReview]
    error: str | None


class VideoStatus(TypedDict):
    name: str
    path: str
    mode: Literal["draft", "final"]
    checks: VideoChecks
    review: VideoReviewState
    publication: Literal["ready for your decision to publish", "not ready"]


_add_tag(OTHER_SCHEMAS["video status"], "VideosStatus", videos=list[VideoStatus], not_checked=str)


class VideoIdea(TypedDict):
    id: str
    date: str
    idea: str
    kind: Literal["informative", "quiz", "interactive", "what-if", "story", "myth-check", "comparison"]
    length: Literal["short", "long"]
    sources: list[str]
    status: Literal["proposed", "implemented", "preliminary", "validated", "published", "unknown"]
    why: str
    state: Literal["open", "used", "dropped"]
    note: str


_add_tag(OTHER_SCHEMAS["video ideas"], "VideoIdeas", ideas=list[VideoIdea])


class VideoNumber(TypedDict):
    scene: str
    field: Literal["narration", "on_screen", "label"]
    kind: Literal["value", "invented", "count"]
    ref: str
    shown: str
    spoken: str | None


_add_tag(OTHER_SCHEMAS["video values"], "VideoValues", video=str, values=dict[str, str], numbers=list[VideoNumber])
_add_tag(OTHER_SCHEMAS["video plan"], "VideoPlanStatus", video=str, path=str, content=Literal["research", "general"], stage=str,
         stage_source=Literal["confirmed", "proposed"], purpose=str, audience=str, duration_s=float | str,
         claim_ceiling=str | None, missing=list[str], scenes=list[VideoScene], problems=list[VideoFinding],
         unfinished=list[VideoFinding])
_add_tag(READ_COMMANDS["talk plan"], "TalkPlanStatus", talk=str, path=str, stage=str,
         stage_source=Literal["confirmed", "proposed"], purpose=str, feedback=str, audience=str, missing=list[str],
         suggestion=TalkSuggestion | None)
_add_tag(READ_COMMANDS["talk prefs"], "TalkPrefs", talk=str | None, preferences=dict[str, Preference])


class IssueGroup(TypedDict):
    fingerprint: Hex64
    count: int
    versions: list[str]
    projects: list[str]
    items: list[str]


_add_tag(OTHER_SCHEMAS["issues inbox"], "IssuesInbox", groups=list[IssueGroup])


# 0.22.0 (X03): `steward agents list --format json`, the attribution ledger per task.
class AgentScore(TypedDict):
    scorer: str | None
    score: float | None
    rubric: str | None
    override: str | None
    seq: int | None
    recorded: str | None


class AgentAttempt(TypedDict):
    attempt: int | None
    agent: str | None
    provider: str | None
    model: str | None
    suggested: str | None
    started: str | None
    ended: str | None
    reviewer: str | None
    estimate: Object | None
    harness: str | None
    harness_version: str | None
    parent: str | None
    status: str | None
    seq: int | None
    recorded: str | None
    scores: list[AgentScore]


class AgentEvent(TypedDict):
    kind: str | None
    time: str | None
    seq: int | None
    recorded: str | None


class AgentTask(TypedDict):
    task: str
    attempts: list[AgentAttempt]
    events: list[AgentEvent]


class AgentsList(BaseModel):
    """The attribution ledger per task. Order, newest first: tasks by their newest record (ledger seq, then task ID,
    highest first); attempts by attempt number; each attempt's scores by seq; events by their time, then seq. A field
    an attempt did not record is null."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.agents_list/0.1"] = Field(alias="schema")
    ledger: str
    tasks: list[AgentTask]


SCHEMAS[OTHER_SCHEMAS["agents list"].replace("/", "-") + ".schema.json"] = AgentsList


# 0.23.0 (STW-061 D01): `steward agents status --format json`, the delegation and each agent's availability.
class AgentLastRecord(TypedDict):
    kind: Literal["ending", "observed"] | None
    state: str | None
    reset: str | None
    message: str | None
    source: str | None
    time: str | None
    seq: int | None


class AgentAvailability(TypedDict):
    agent: Literal["claude-code", "codex", "antigravity", "muse"]
    executable: str
    role: Literal["master", "worker", "unassigned"]
    rank: int | None
    installed: bool
    found: Literal["PATH", "known folder"] | None
    model: str | None
    state: Literal["available", "limited", "signed_out", "missing"]
    until: str | None
    reset_known: bool | None
    version: str | None
    signed_in: bool | None
    last: AgentLastRecord | None


class AgentsStatus(BaseModel):
    """The delegation ([delegation] in steward.toml) and each agent's availability: missing when its CLI is not on
    PATH or in its install folder; limited until `until` when the availability ledger's newest record for it is a
    limit whose reset has not passed (`reset_known` false: no reset time was printed, so it counts for an hour from
    the record); signed out when that record says so; otherwise available. `last` is that newest record; `version`
    and `signed_in` come from the newest record `steward agents setup` made. Order: the master, then the workers in
    their order, then the other agents in a fixed order (claude-code, codex, antigravity, muse). Nothing is run."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.agents_status/0.1"] = Field(alias="schema")
    ledger: str
    now: str
    configured: bool
    master: str | None
    workers: list[str]
    on_limit: Literal["next", "master", "wait"] | None
    agents: list[AgentAvailability]


SCHEMAS[OTHER_SCHEMAS["agents status"].replace("/", "-") + ".schema.json"] = AgentsStatus


class CoworkerBlackout(TypedDict):
    id: str
    agent: str
    provider: str
    reason: str
    created: str
    expires: str
    resume_required: Literal[True]
    state: Literal["BLACKOUT", "RECOVERY_PENDING"]
    remaining_s: Annotated[float, Field(ge=0)]
    label: Literal["Blackout", "Resume required"]


class CoworkerAvailability(TypedDict):
    agent: str
    policy_state: Literal["AVAILABLE", "BLACKOUT", "RECOVERY_PENDING"]
    installed: bool
    observed_state: Literal["available", "limited", "signed_out", "missing"] | None
    observed_until: str | None


class ActiveCoworker(TypedDict):
    sprint: str
    task: str
    run: str
    agent: str
    model: str | None
    started: str
    state: Literal["running", "paused"]


_add_tag(OTHER_SCHEMAS["agents status --availability"], "AgentsAvailability",
         as_of=str, scope=Literal["local-user-machine"], blackouts=list[CoworkerBlackout],
         active=list[ActiveCoworker], agents=list[CoworkerAvailability], notes=list[str])


# 0.24.0 (P02): `steward timeline --events --format json`, every dated record on one time axis.
class TimelineEvent(TypedDict):
    id: str
    kind: Literal["milestone", "milestone_moved", "milestone_outcome", "decision", "release", "paper", "review",
                  "research", "sprint", "task"]
    project: str | None
    time: str
    day: bool
    end: str | None
    internal: str | None
    moved_from: str | None
    moved_to: str | None
    state: str | None
    title: str
    path: str | None
    line: int | None
    ref: str | None
    action: NotRequired[MilestoneAction | SprintAction]
    milestone_id: NotRequired[str]
    milestone_title: NotRequired[str]
    outcome: NotRequired[str]
    decision: NotRequired[str]
    decision_source: NotRequired[DecisionSource]
    sprint_id: NotRequired[str]
    task_id: NotRequired[str]


class TimelineProject(TypedDict):
    code: str | None
    path: str | None
    reachable: bool
    note: str | None


class TimelineEvents(BaseModel):
    """Every dated record on one time axis: milestones (`internal` is due minus the buffer; `moved_from` the first
    committed due date when it differs), their moves (`milestone_moved`, at the commit that moved the date, from
    `moved_from` to `moved_to`) and outcomes, decisions, releases (local `v*` tags; `ref` is the tag), papers (the
    date the venue requirements were retrieved), independent reviews (the time of the reviewed commit), research
    records, sprint windows (`time` to `end`) and their tasks (started to ended). Times are UTC; `day` marks a record
    that dates a day, not a moment. Each event names its source file (`path`, null for a tag) and `line`. `project` is
    null for this project and the exchange code of another project read with --all-projects; `projects` lists this
    project first, then the others by code. A record without a date is left out; `notes` says what was not dated or
    not read. Order: `events` newest first (by time, then ID, highest first)."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.timeline_events/0.1"] = Field(alias="schema")
    now: str
    projects: list[TimelineProject]
    events: list[TimelineEvent]
    notes: list[str]


SCHEMAS[OTHER_SCHEMAS["timeline --events"].replace("/", "-") + ".schema.json"] = TimelineEvents


class ChartEntry(TypedDict):
    id: str
    title: str
    argv: list[str]
    available: bool
    reason: str | None
    source: list[str]


class Charts(BaseModel):
    """The SVG charts this CLI draws for the project (`steward charts`). Each chart has an `id`, a `title`, `argv`
    (the exact `steward` command, run in the project, that prints the SVG to standard output), `available` (false
    with a `reason` when the project has no records to draw it from, or this CLI cannot draw it; `reason` is null
    when available) and `source` (the repository-relative records it is drawn from; for tokens per task and
    the token trend, steward.toml, whose [tokens] table names the agents' logs). Order: `charts` newest first by the release that
    first drew the chart (then by ID, highest first); `source` of the research schedule newest first (each path at
    its newest event), else in the order the chart reads them."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.charts/0.1"] = Field(alias="schema")
    project: str
    charts: list[ChartEntry]


SCHEMAS[OTHER_SCHEMAS["charts"].replace("/", "-") + ".schema.json"] = Charts


class TrendUnavailable(TypedDict):
    field: Literal["input", "output", "cache_read", "cache_write", "reasoning"]
    records: int
    reason: str


class TrendTotals(TypedDict):
    tokens: int | None
    input: int | None
    output: int | None
    cache_read: int | None
    cache_write: int | None
    reasoning: int | None
    records: int
    unknown_records: int
    tasks: int
    unavailable: list[TrendUnavailable]
    # T5 (1.3): optional; cache reads / all input (null: not recorded), the tasks accepted by review attributed here
    # (null: not attributable, by model or session), observed tokens per accepted task and, when null, why
    cache_share: NotRequired[float | None]
    accepted_tasks: NotRequired[int | None]
    tokens_per_accepted_task: NotRequired[int | None]
    tokens_per_accepted_task_reason: NotRequired[str | None]


class TrendGroup(TrendTotals):
    key: str | None
    label: str
    first: str
    last: str
    status: Literal["available", "partial", "unavailable"]
    issues: list[str]
    previous: NotRequired[int | None]  # T5: by day, week or month, the previous period's tokens per accepted task


class TrendHeadline(TypedDict):
    """T5: the two numbers above the chart."""
    period: str
    tokens_per_accepted_task: int | None
    previous: int | None
    change: float | None
    cache_share: float | None
    reason: str | None


class TrendTask(TypedDict):
    task: str
    issues: list[str]


class TokensTrend(BaseModel):
    """Observed tokens grouped by sprint, agent, day, week, month, model or session (`steward tokens trend`), from
    the events `tokens report`
    attributes to tasks. Each group and the totals carry input, output, cache read, cache write and reasoning
    tokens (reasoning is part of output), the usage `records` counted, the `unknown_records` that were missing or
    incomplete, and the `tasks` with usage. A count a usage record lacks is null and named in `unavailable` (with how
    many records lack it), never zero. `key` is the sprint ID, agent, UTC day, ISO week (2026-W49), month (2026-12),
    model ID or agent-prefixed session hash; null for usage outside every sprint, or without a recorded model or
    session. `reason` says why there is nothing to draw (no agent logs named, or no usage matched), else null. From 1.3
    (T5), optional: each group's and the totals' `cache_share`, `accepted_tasks`, `tokens_per_accepted_task` (with
    `tokens_per_accepted_task_reason` when null), a day's, week's or month's `previous`, and the `headline`."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.tokens_trend/0.1"] = Field(alias="schema")
    project: str
    by: Literal["sprint", "agent", "day", "week", "month", "model", "session"]
    reason: str | None
    groups: list[TrendGroup]
    totals: TrendTotals
    tasks_without_usage: list[TrendTask]
    sources: dict[str, Source]
    issues: list[str]
    headline: TrendHeadline | None = None  # T5 (1.3): optional


SCHEMAS[OTHER_SCHEMAS["tokens trend"].replace("/", "-") + ".schema.json"] = TokensTrend


ProfileCategory = Literal["reading", "searching", "listing", "git", "tests_builds", "steward", "editing", "web",
                          "other"]
ProfileCount = Literal["input", "cached_input", "cache_write", "output", "reasoning"]


class ProfileScope(TypedDict):
    task: str | None
    since: str | None


class ProfileTotals(TypedDict):
    tokens: int | None
    input: int | None
    cached_input: int | None
    cache_write: int | None
    output: int | None
    reasoning: int | None
    records: int
    unknown_records: int
    not_recorded: list[ProfileCount]


class ProfileAgent(ProfileTotals):
    agent: str


class ProfileToolResults(TypedDict):
    calls: int
    bytes: int
    words: int
    tool_not_recorded: int


class ProfileByCategory(TypedDict):
    category: ProfileCategory
    calls: int
    bytes: int
    words: int
    share: float


class ProfileByTool(TypedDict):
    tool: str | None
    calls: int
    bytes: int
    words: int
    share: float


class ProfileByCommand(TypedDict):
    command: str
    category: ProfileCategory
    calls: int
    bytes: int
    words: int
    share: float


class ProfileFile(TypedDict):
    path: str
    reads: int
    bytes: int


class ProfileReread(TypedDict):
    path: str
    count: int
    bytes: int
    sessions: int


class ProfileWideSearch(TypedDict):
    tool: str | None
    command: str | None
    bytes: int
    lines: int | None
    rule: Literal["lines > 200", "bytes > 16 KiB (lines not recorded)"]


class ProfileResult(TypedDict):
    tool: str | None
    command: str | None
    category: ProfileCategory
    bytes: int
    lines: int | None


class TokensProfile(BaseModel):
    """Where an agent's context went (`steward tokens profile`, 1.3), from the local harness logs `tokens report`
    reads, for all activity or one task's windows (`scope`). `totals` and `agents` are provider-reported tokens:
    `input` includes cached input, `reasoning` is part of `output`; a count a log lacks is null and named in
    `not_recorded`, never zero. Every other number is the size of recorded tool output in bytes, lines or words, never
    converted to tokens. `tool` is the harness tool name and `command` a shell command's family (`git diff`,
    `pytest`), never the command line; either is null where the log does not record it. `share` is the percentage of
    all tool-output bytes. `files` are repository-relative (`(outside)/NAME` outside the repository); a file's
    `bytes` count only results that read that file alone. A re-read is a file read again in one session with no edit
    to it between: `count` is the reads in such runs, `bytes` the output of the reads after the first. A wide search
    returned more than 200 lines, or, where lines are not recorded, more than 16 KiB (`rule` says which). No content
    is included. `reason` says why there is nothing to profile, else null."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.tokens_profile/0.1"] = Field(alias="schema")
    project: str
    scope: ProfileScope
    reason: str | None
    totals: ProfileTotals
    agents: list[ProfileAgent]
    tool_results: ProfileToolResults
    by_category: list[ProfileByCategory]
    by_tool: list[ProfileByTool]
    by_command: list[ProfileByCommand]
    files: list[ProfileFile]
    rereads: list[ProfileReread]
    wide_searches: list[ProfileWideSearch]
    wide_search_count: int
    largest: list[ProfileResult]
    sources: dict[str, Source]
    issues: list[str]


SCHEMAS[OTHER_SCHEMAS["tokens profile"].replace("/", "-") + ".schema.json"] = TokensProfile


class ReadinessVersion(TypedDict):
    path: str
    current: str
    expected: str


class ReadinessSchemaCheck(TypedDict):
    current: str
    expected: str
    exit_code: int | None
    outdated_files: list[ProjectPath]


class ReadinessItem(TypedDict):
    id: Literal["versions", "changelog", "gate", "schemas", "sprints", "findings", "worktree", "tag",
                "public-release", "notices"]
    title: str
    state: Literal["pass", "fail", "unknown", "not applicable"]
    detail: str
    fix: str | None
    action: NotRequired[Action]
    version_values: NotRequired[list[ReadinessVersion]]
    schema_check: NotRequired[ReadinessSchemaCheck]
    sprint_id: NotRequired[str]
    task_id: NotRequired[str]


class ReleaseReadiness(BaseModel):
    """The checklist for the next release (`steward release readiness [VERSION]`), read from the records the project
    already keeps. Advisory: the command signs nothing, tags nothing and writes nothing. `version` is the version
    checked and `tag` its tag (v + version); `previous` is the highest release tag below it (null when there is none,
    or the tags could not be read). `state` is `not ready` when any item fails, else `unknown` when any item could
    not be read, else `ready`. Each item has an `id`, a `title`, a `state` (pass, fail, unknown or not applicable), a
    `detail` and a `fix` (the command or repository file to act on; null for an item that passes). Order: `items` in
    checklist order (versions, changelog, gate, schemas, sprints, findings, worktree, tag, public-release, notices),
    a fixed list rather than a dated one; tags named in a detail are newest first."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.release_readiness/0.1"] = Field(alias="schema")
    project: str
    version: str
    tag: str
    previous: str | None
    state: Literal["ready", "not ready", "unknown"]
    items: list[ReadinessItem]


SCHEMAS[OTHER_SCHEMAS["release readiness"].replace("/", "-") + ".schema.json"] = ReleaseReadiness


class OutlineItem(TypedDict):
    kind: str
    name: str
    start: int
    end: int
    depth: int
    words: NotRequired[int]


OutlineKind = Literal["python", "markdown", "toml", "json", "yaml", "typescript", "javascript", "r", "shell", "text",
                      "binary"]
OutlineExactness = Literal["exact", "approximate", "none"]


class OutlineFile(TypedDict):
    path: str
    lines: int | None
    kind: OutlineKind
    exactness: OutlineExactness
    status: Literal["parsed", "unparsed", "plain", "binary", "unreadable"]
    items: list[OutlineItem]


class OutlineEntry(TypedDict):
    path: str
    lines: int | None
    kind: Literal["text", "binary", "link", "unreadable"]


class OutlineDirectory(TypedDict):
    path: str
    files: int
    listed: bool
    entries: list[OutlineEntry]


class OutlineMatch(OutlineItem):
    path: str
    exactness: OutlineExactness


class OutlineRefused(TypedDict):
    path: str
    reason: str


class Outline(BaseModel):
    """A file's symbols or sections with line ranges (`steward outline PATH... [--find NAME]`), so an agent reads only
    the part it needs. Read-only; paths are repository-relative (a refused path is shown as given). Each file has its
    `lines` (null for a binary file), `kind`, `exactness` (exact: Python by `ast`, Markdown ATX headings outside fenced
    code, TOML tables checked with `tomllib`, JSON top-level keys; approximate: YAML top-level keys and the TypeScript,
    JavaScript, R and shell patterns, or a file that did not parse; none: no outline, read it whole) and `status`.
    Each item has a `kind` (class, def, async def, h1 – h6, table, array table, key, function, const, export, …), a
    `name`, 1-based inclusive `start` and `end` lines, a nesting `depth` (a method is 1; a Markdown heading is its
    level minus one) and, for Markdown, the `words` in its section. A directory lists its tracked files with line
    counts when it has at most 200 (`listed`), else only their number. `matches` are the definitions named `find`.
    Order: `files`, `directories` and `refused` in the order the paths were given; items in file order (by line);
    directory entries and `matches` by path (A to Z), then by line."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.outline/0.1"] = Field(alias="schema")
    find: str | None
    files: list[OutlineFile]
    directories: list[OutlineDirectory]
    matches: list[OutlineMatch]
    refused: list[OutlineRefused]


SCHEMAS[OTHER_SCHEMAS["outline"].replace("/", "-") + ".schema.json"] = Outline


class RtcHolder(TypedDict):
    permit: int | None
    project: str | None
    run: str | None
    label: str | None
    pid: int | None
    since: str | None
    estimate_min: float | None


class RtcHolding(TypedDict):
    position: int
    pid: int | None
    since: str | None
    expected_start: str | None


class RtcSlot(TypedDict):
    name: str
    permits: int
    cleared: list[RtcHolder]
    unknown_busy: int
    stale: list[RtcHolder]
    holding: list[RtcHolding]


class RtcAirspace(TypedDict):
    scope: Literal["shared", "repository"]
    dir: str


class RtcNotam(TypedDict):
    agent: str
    until: str
    reason: str
    state: str


class RtcGroundStop(TypedDict):
    id: str
    since: str
    reason: str


class RtcAdvisory(TypedDict):
    sprint: str
    tasks: list[str]
    files: list[str]


class RtcStatus(BaseModel):
    """Resource Traffic Control (`steward rtc status`, 1.3): the run slots of this machine's airspace (a shared
    `slots_dir`, else this repository's), read without taking any lock. Per slot: `cleared` holders (running, their
    process alive), `unknown_busy` permits held without a record while jobs are queued (a run from before 1.3), `stale` holder records (the holder ended; the permit is free) and `holding` jobs (queued, first
    come first served, with an `expected_start` from the holders' estimates, null when unknown). `notams` are the
    coworker blackouts; `ground_stop` is the active machine-wide stop on new runs, or null; `advisories` are pairs of
    running or in-review tasks of an open sprint that change the same files; `problems` name a record that could not be
    read. Order: slots by name (A to Z); holders by permit; holding by position; notams as the blackout record lists
    them; advisories by sprint file, then task order."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.rtc_status/0.1"] = Field(alias="schema")
    airspace: RtcAirspace
    slots: list[RtcSlot]
    notams: list[RtcNotam]
    ground_stop: RtcGroundStop | None
    advisories: list[RtcAdvisory]
    problems: list[str]


SCHEMAS[OTHER_SCHEMAS["rtc status"].replace("/", "-") + ".schema.json"] = RtcStatus


class PathRule(TypedDict):
    id: str
    state: Status
    summary: str
    path: str | None


class PathContradiction(TypedDict):
    path: str
    claim: str


class PathStage(TypedDict):
    id: PathStageId
    label: str
    state: Status
    summary: str
    next: str
    areas: list[str]
    rules: list[PathRule]
    records: list[str]
    contradictions: list[PathContradiction]


_add_tag(OTHER_SCHEMAS["path"], "PublicationPath", stages=list[PathStage])


class ConstitutionArticle(TypedDict):
    article: str
    heading: str


class HookStatus(TypedDict):
    name: Literal["pre-commit", "pre-push"]
    path: str
    state: Literal["managed", "modified", "unmanaged", "missing"]
    executable: bool | None


class StudyFingerprint(TypedDict):
    path: str
    recorded: Hex64 | None
    actual: Hex64 | None
    state: Literal["ok", "missing", "unrecorded", "changed"]


class AuthorizationVerification(VerifiedAuthorization):
    object: str
    expires: str


_add_tag(OTHER_SCHEMAS["authorize verify"], "AuthorizeVerify",
         result=AuthorizationVerification | UnverifiedAuthorization)
_add_tag(OTHER_SCHEMAS["constitution"], "Constitution", version=str, articles=list[ConstitutionArticle])
_add_tag(OTHER_SCHEMAS["hooks status"], "HooksStatus", hooks=list[HookStatus])
_add_tag(OTHER_SCHEMAS["integrity access"], "IntegrityAccess", dataset=str, consumer=str,
         use=Literal["develop", "confirm", "metadata"], allowed=bool, reason=str)
_add_tag(OTHER_SCHEMAS["study fingerprint"], "StudyFingerprints", study=str, files=list[StudyFingerprint])
_add_tag(OTHER_SCHEMAS["talk values"], "TalkValues", talk=str, paper=str, path=str,
         values=dict[str, str], errors=dict[str, ReadProblem])


# X05 (0.22.0): each document says the order of its lists, so a reader can sort. The text views print the newest
# entry first; these documents keep the order they had in 0.21 (a contract).
_TEXT = " The text view prints the newest entry first."
_UNDATED = "Order: its lists are not ordered by date; each keeps the order of its source (a file, a declaration, a name)."
ORDER = {
    "constitution": "Order: articles by number, highest first.",
    "video_idea_list": "Order: ideas newest first.",
    "hooks_status": "Order: hooks by file modification time, newest first, with missing hooks last and ties by name "
                    "descending. Executable reports whether a regular hook file has an execute bit.",
    "study_fingerprint": "Order: files by modification time, newest first, with unavailable files last and ties "
                         "by natural path, highest first.",
    "sprints": "Order: sprints by window start, newest first, then ID highest first. Agents by latest recorded run. "
               "Elapsed seconds span the first and last ledger entries.",
    "path": "Order: stages from review back to prior work. Areas follow the stage table. Records, contradictions "
            "and rule results are newest first by file modification time, with natural ID as a fallback.",
    "paper_status": "Order: papers by spec modification time, newest first, then by natural name, highest first. "
                    "Missing specs come last. Missing manifest paths use descending natural order. "
                    "Changes since submission are newest first by file modification time, with removed paths "
                    "last and ties by descending natural path. Check results and record contents retain their "
                    "source order.",
    "talk_status": "Order: talks by plan modification time, newest first, then by natural name, highest first. "
                   "Missing plans come last. Check results and record contents retain their source order.",
    "authorize_keys": "Order: keys as the allowed-signers file lists them.",
    "authorize_list": "Order: authorization tags, then anchor tags, each by tag name (A to Z)." + _TEXT,
    "authorize_pending": "`waiting` counts unsigned queued items and existing tags with state `unverified`. "
                         "An unverified item carries a `reason`. Order: this project's queue first, then each peer's "
                         "(by peer code); within one, by nonce (A to Z). `skipped` by peer code." + _TEXT,
    "channel_status": "Order: channels by name (A to Z).",
    "decisions": "Order: `entries` newest first by date (entries of one date in file order); `open_decisions` in "
                 "file order." + _TEXT,
    "hangar": "Order: `suggestions` the most certain first, three at most; `modules` as the package lists them, by group; "
              "`not_for_me` by module (A to Z). A suggestion comes from fixed signs in files; `file` is the one that caused it." + _TEXT,
    "hangar_manual": "Order: commands as the card names them. `picture` is an SVG: what goes in, what Steward does, what comes out." + _TEXT,
    "diff_runs": "Order: runs as the run ledger records them, oldest first." + _TEXT,
    "exchange_status": "Order: items by folder, then by file name (A to Z); then the items whose file was removed, "
                       "by ID; then the peers' items." + _TEXT,
    "explain": "Order: rules by rule ID.",
    "integrity_status": "Order: frozen sets and datasets by name (A to Z).",
    "issues_inbox": "Order: groups by fingerprint; within a group, versions, projects and items A to Z." + _TEXT,
    "next": "Order: `waiting_on_human` and `waiting_on_agents` grouped by the kind of record, in the order they are "
            "read; each entry's `time` sorts them. `since` newest first (by time, then ID, highest first)." + _TEXT,
    "notifications": "Order: items newest first (by time, then ID, highest first).",
    "plans": "Order: plans by recorded date, newest first, then by natural ID, highest first. Undated plans come last. "
             "Sprint tasks use their latest ledger event, with natural ID as a fallback. Milestone progress retains "
             "the order used by timeline.",
    "research_map": "Order: nodes by kind, then by recorded date newest first, then by natural ID highest first. "
                    "Edges by from, to and relation. Dangling references by from, reference, relation and path.",
    "research_list": "Order: records newest first (by date).",
    "review_round": "Order: rounds newest first (by the date the reviews came, then by natural ID, highest first); "
                    "within a round, comments in reviewer order (natural ID order, as the letter answers them).",
    "review_impact": "Order: changes by kind (numbers, figures, tables, text, build outputs), then by reference in "
                     "natural order; `explained_by` and `linked_but_unchanged` by comment in natural order.",
    "review_round_file": "A review round record (development/reviews/<round>/round.toml). Order: `numbers` by key "
                         "(A to Z).",
    "review_comment": "A reviewer comment and its answer (development/reviews/<round>/comments/<comment>.toml). "
                      "Order: `tasks` and `changes` in the order they were linked.",
    "sprint_status": "Order: tasks in dispatch order (each after the tasks it waits for, else as the sprint file "
                     "lists them)." + _TEXT,
    "study_list": "Order: studies by ID (A to Z); `invalid` by path." + _TEXT,
    "task_board": "Order: tasks by path, as the repository lists its files." + _TEXT,
    "tidy": "Order: items by kind, unpulled peer messages newest first within exchange, a worktree before its branch, "
            "then by ID.",
    "timeline": "Order: milestones by due date, earliest first." + _TEXT,
    "tokens_report": "Order: tasks by task label (A to Z); per task, models by agent then model, agents by name, "
                     "files most read first, tool outputs largest first, windows oldest first, attempts newest "
                     "first; `issues` A to Z."
                     + _TEXT,
    "tokens_trend": "Order: `groups` newest first (by the time of the group's last event, then by key, highest "
                    "first); `tasks_without_usage` newest first (by the start of the task's latest window, then by "
                    "task, highest first); `unavailable` in the order input, output, cache read, cache write, "
                    "reasoning; `issues` A to Z.",
    "tokens_profile": "Order: `agents` A to Z; `by_category`, `by_tool`, `by_command`, `files`, `rereads`, "
                      "`wide_searches` and `largest` largest first (by bytes, then by calls or reads, then by name); "
                      "`by_command` the 15 largest, `files`, `rereads`, `wide_searches` and `largest` the 10 "
                      "largest; `not_recorded` in the order input, cached input, cache write, output, reasoning; "
                      "`issues` A to Z.",
    "validations": "Order: records newest first (by date, then by natural ID, highest first); `claims` by their "
                   "newest record, each with its records and current outcomes newest first; `contradictions` newest "
                   "first; `invalid` by path; `superseded_by` by natural ID, highest first.",
    "validation": "A validation record (development/validation/<ID>.toml): one validation of one claim, superseded "
                  "by a new record, never edited. Order: its lists are not ordered by date.",
}


def _describe_order() -> None:
    for name, model in SCHEMAS.items():
        stem = name.removesuffix(".schema.json").rsplit("-", 1)[0].removeprefix("steward.")
        if stem in ("agents_list", "agents_status", "timeline_events", "charts", "release_readiness",
                    "outline", "rtc_status"):  # its docstring already says its order
            continue
        # cleandoc: Python 3.13 dedents docstrings when compiling and 3.11 does not; the schema must not depend on it
        own = inspect.cleandoc(model.__doc__ or "") if model in (ProgressAudit, LastError, TokensProfile) else ""
        text = ORDER.get(stem, _UNDATED)
        model.model_config["json_schema_extra"] = {"description": f"{own} {text}" if own else text}
        model.model_rebuild(force=True)


_describe_order()


class StoryFact(TypedDict):
    section: str
    text: str
    source: str


class StoryStale(TypedDict):
    path: str
    message: str


class StoryFile(TypedDict):
    path: str
    exists: bool
    stamped: bool
    stale: list[StoryStale]


class Story(BaseModel):
    """The storyteller (`steward story`, 1.3, C9): the facts the project's records hold, each with the record it comes
    from (`source`), grouped by the story's sections for one audience (`for`: newcomer, paper, talk or report). It
    never states a fact without a source. `story` is the living STORY.md: whether it exists, whether its sources were
    stamped (`steward story stamp`), and the linked records that changed since (`stale`). Order: facts by section, as `sections` lists them; stale by path."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.story/0.1"] = Field(alias="schema")
    project: str
    for_: Literal["newcomer", "paper", "talk", "report"] = Field(alias="for")
    sections: list[str]
    facts: list[StoryFact]
    story: StoryFile


SCHEMAS[OTHER_SCHEMAS["story"].replace("/", "-") + ".schema.json"] = Story


class ResearcherStatus(BaseModel):
    """Researcher availability (`steward researcher status`, 1.3, H5). `mode` is what a person set (available, limited,
    away, overnight, paused); `state` is the mode, or `overdue` once `until` passed while away: expected, not confirmed
    (`confirmed` false); overdue widens nothing. `scope`: the project's own record, the machine-wide default, or
    `default` when neither exists. `set_by` is always `human` when set. Order: not applicable (one record)."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.researcher_status/0.1"] = Field(alias="schema")
    mode: Literal["available", "limited", "away", "overnight", "paused"]
    state: Literal["available", "limited", "away", "overnight", "paused", "overdue"]
    scope: Literal["project", "machine", "default"]
    since: str | None
    until: str | None
    set_by: str | None
    note: str | None
    sprint: str | None
    confirmed: bool
    file: str | None


class DecisionOption(TypedDict):
    command: str
    consequence: str


class DecisionBasis(TypedDict):
    seq: int | None
    event: str


class SprintDecision(TypedDict):
    id: str
    sprint: str
    task: str | None
    class_: Annotated[Literal["critical blocking", "deferred human", "delegable", "pre-authorized", "prohibited"],
                      Field(alias="class")]
    reason: str
    options: list[DecisionOption]
    recommendation: dict[str, str] | None
    evidence: list[str]
    blocks: list[str]
    continues: list[str]
    authorization: Literal["none", "signature", "terminal"]
    basis: DecisionBasis
    time: str | None


class SprintDecisions(TypedDict):
    sprint: str
    source: str
    decisions: list[SprintDecision]


class ResearcherDecisions(BaseModel):
    """The decision inbox (`steward researcher decisions`, 1.3, H7): per sprint, the recorded decisions that still wait
    (their task has not moved since), from `.steward/sprints/<id>/decisions.jsonl`. Each is answered only with the
    existing commands its `options` name. Order: sprints by ID (A to Z); decisions critical first, then deferred,
    then delegable, newest first within a class."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.researcher_decisions/0.1"] = Field(alias="schema")
    sprints: list[SprintDecisions]


class DebriefTask(TypedDict):
    task: str
    title: str
    state: str
    checks_passed: int
    checks: int
    merged: str | None
    attempts: int
    peak_mem_mb: float | None
    tokens: int | None
    report: str | None


class DebriefDecision(TypedDict):
    id: str
    task: str | None
    class_: Annotated[str, Field(alias="class")]
    reason: str
    options: list[DecisionOption]
    authorization: str


class DebriefResource(TypedDict):
    time: str | None
    task: str | None
    action: str
    readings: dict[str, JsonValue]
    source: str


class DebriefFact(TypedDict):
    section: str
    text: str
    source: str
    time: str | None


class DebriefTokens(TypedDict):
    recorded: bool
    total: int | None
    note: str | None


class DebriefAvailability(TypedDict):
    state: str
    line: str


class ResearcherDebrief(BaseModel):
    """The debrief (`steward researcher debrief`, alias `briefing`; 1.3, H8): what the records hold for a returning
    researcher: one sentence, the decisions that wait (critical first), each task's state, checks and merge, resource
    events with their readings, tokens where a record holds them, risks, and the night's story (facts with their
    sources). Built from records only; it never states that a sprint succeeded. Order: `tasks` in the sprint's order;
    `decisions` critical first; `resources` and `story` oldest first."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.researcher_debrief/0.1"] = Field(alias="schema")
    sprint: str
    sentence: str
    ran: str | None
    availability: DebriefAvailability
    decisions: list[DebriefDecision]
    tasks: list[DebriefTask]
    resources: list[DebriefResource]
    tokens: DebriefTokens
    risks: list[str]
    story: list[DebriefFact]
    sources: list[str]


class SecondChoice(TypedDict):
    """Where the run goes when no machine was free after so many hours; part of the approval (1.7.0)."""
    machine: Literal["here", "cpu", "T4", "L4"]
    after_hours: float


class RemoteSpec(TypedDict):
    """A run on a rented machine (1.7.0): what the approval covers besides the command and the files."""
    provider: Literal["colab"]
    machine: Literal["cpu", "T4", "L4"]
    high_mem: bool
    larger_model: bool
    max_hours: float
    max_units: float
    upload: list[str]
    fetch: list[list[str]]
    requirements: str | None
    apt: list[str]
    outputs: list[str]
    keep: NotRequired[list[str]]
    machines: NotRequired[int]
    second: NotRequired[SecondChoice]


class OpenRun(TypedDict):
    """A run whose rented machine may still be running with nobody looking after it, and the command that settles it. `between`: no
    machine is running; the run stopped between two of them and can go on."""
    run: str
    command: str
    between: NotRequired[bool]


class QueuedRun(TypedDict):
    id: str
    title: str
    task: str | None
    command: list[str] | None
    runbook: str | None
    count: int | None
    estimate_min: float | None
    mem_mb: float | None
    slot: str | None
    cost: Literal["none", "local", "paid"]
    label: str | None
    cwd: str | None
    state: Literal["waiting", "ready", "approved", "started", "done", "dropped"]
    needs: list[str]
    after: list[str]
    waits_for: list[str]
    added: str
    run: str | None
    actual_min: float | None
    note: str | None
    approved_until: str | None
    remote: NotRequired[RemoteSpec]


class RunCalibration(TypedDict):
    runs: int
    ratio: float | None
    adjusted_min: float | None


class TonightRun(QueuedRun):
    reasons: list[str]
    calibration: RunCalibration
    start_min: float | None
    fits: bool


class RunsList(BaseModel):
    """The run queue (`steward runs list`, 1.4.0, B1): long runs kept for later, each with its state. `waiting` entries
    wait for something (`waits_for`); `approved` ones may start once until `approved_until`. Done and dropped entries
    are listed with `--all`. Order: as added."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.runs_list/0.1"] = Field(alias="schema")
    runs: list[QueuedRun]
    ask_over_min: float | None


class RunsTonight(BaseModel):
    """What can run now (`steward runs tonight`, 1.4.0, B1, B2): ready and approved entries only, each with the reasons
    for its place, its possible start in minutes from now (null after a run of unknown length) and what earlier runs like
    it took against their estimates. A run that does not `fits` needs more than `memory_cap_mb` and is not in the plan
    or the totals. `queue`: the ledger's path. `together`: pairs that overlap in the plan. `total_min` is by the estimates and
    `adjusted_total_min` by earlier runs; null when not known. Order: the suggested order."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.runs_tonight/0.1"] = Field(alias="schema")
    runs: list[TonightRun]
    together: list[list[str]]
    total_min: float | None
    adjusted_total_min: float | None
    memory_cap_mb: int
    queue: str
    waiting: int
    open_runs: list[OpenRun] = Field(default_factory=list)


class ComputeMachine(TypedDict):
    id: str
    name: str | None
    hardware: str
    shape: str


class ComputeStatus(BaseModel):
    """Cloud compute (`steward compute status`, 1.7.0): the units left, the rate now and every machine still running.
    Null means unknown, never none: `machines` is an empty list only when the provider's two answers agree. `problem` is
    null when everything is known, and `off` when this project has not turned the provider on; then it is not asked.
    `name` is null for a machine that this project did not start. Order: as the provider lists them."""

    model_config = ConfigDict(extra="forbid")

    schema_: Literal["steward.compute_status/0.1"] = Field(alias="schema")
    provider: Literal["colab"]
    enabled: bool
    program: str | None
    supported: bool | None
    signed_in: bool | None
    balance: float | None
    rate_per_hour: float | None
    machines: list[ComputeMachine] | None
    problem: Literal["off", "missing", "unreadable", "version", "sign_in", "terms", "refused", "no_answer", "machines"] | None
    next: str | None
    open_runs: list[OpenRun]
    checked: str


for _name, _model in (("researcher status", ResearcherStatus), ("researcher decisions", ResearcherDecisions),
                      ("researcher debrief", ResearcherDebrief), ("runs list", RunsList), ("runs tonight", RunsTonight),
                      ("compute status", ComputeStatus)):
    SCHEMAS[OTHER_SCHEMAS[_name].replace("/", "-") + ".schema.json"] = _model

for name, fields in {
    "adoption explain": {"tool_version": str, "registry_digest": str, "capability": Object},
    "adoption status": {"tool_version": str, "registry_digest": str, "from": str, "to": str, "share_preview": bool, "items": list[Object], "build": Literal["development", "packaged"], "coverage": (Object | None, None)},
}.items():
    tag = OTHER_SCHEMAS[name]
    stem, version = tag.split("/")
    model = _document(name.title().replace(" ", ""), tag, **fields)
    model.model_config["json_schema_extra"] = {"description": "Order: capabilities by stable ID, local evidence by declaration then run ID."}
    model.model_rebuild(force=True)
    SCHEMAS[f"{stem}-{version}.schema.json"] = model
