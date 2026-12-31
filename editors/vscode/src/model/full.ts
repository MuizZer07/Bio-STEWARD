// The full forms (RELEASE_vscode_0.3.0_SPEC E04; RELEASE_vscode_0.2.0_SPEC U06): the versioned documents CLI 0.21 and
// later publish through `steward interface`, read for Today (`next`), Tasks (`task board`), Approvals (`authorize
// pending`), Decisions (`decisions`), Milestones and Drift (the drift fields of `timeline`) and the live Sprint view
// (`sprint status`). Each document is checked against the fields the panels show (a validator per schema tag; other
// fields are allowed, so a later CLI that adds one still reads). Every word, number and date shown is the CLI's.
// Pure: no `vscode` import.
import Ajv, { type ValidateFunction } from 'ajv';
import { REVIEW_ROUND_ID } from '../cli/commands';
import { parseJson } from '../cli/output';

// One read of a full-form document: not read yet, reading, read, or why there is nothing to show.
export type FullRead<T> =
  | { readonly kind: 'none' }
  | { readonly kind: 'loading' }
  | { readonly kind: 'ready'; readonly doc: T }
  | { readonly kind: 'not-configured' | 'unreadable' | 'failed' };

const ajv = new Ajv({ ownProperties: true });
const text = { type: 'string', maxLength: 4000 } as const;
const nullableText = { type: ['string', 'null'], maxLength: 4000 } as const;
const texts = { type: 'array', maxItems: 2000, items: text } as const;
const nullableNumber = { type: ['number', 'null'] } as const;
const count = { type: 'integer', minimum: 0 } as const;
const tagged = (tag: string) => ({ schema: { const: tag } });
const list = (items: object, maxItems = 5000) => ({ type: 'array', maxItems, items });
const object = (required: readonly string[], properties: object) => ({ type: 'object', required, properties });

// ── steward next --format json (steward.next/0.1) ─────────────────────────────────────────────────────────────

export type NextKind = 'signature' | 'decision' | 'exchange' | 'task_waiting' | 'task_failed' | 'task_done'
  | 'task_running' | 'task_ordered' | 'task_review' | 'task_limited';

export interface TodayFields {
  readonly question?: unknown;
  readonly options?: unknown;
  readonly line?: unknown;
  readonly milestone_id?: unknown;
  readonly milestone_title?: unknown;
  readonly reply_options?: unknown;
  readonly item_key?: string;
  readonly excerpt?: string | null;
  readonly decision?: string | null;
  readonly action?: unknown;
}

export interface NextEntry extends TodayFields {
  readonly kind: NextKind | string;
  readonly id: string;
  readonly title: string;
  readonly source: string;
  readonly command: string;
  readonly time: string | null;
}

export type SinceKind = 'commit' | 'decision' | 'exchange' | 'sprint' | 'release';

export interface SinceEntry {
  readonly action?: unknown;
  readonly kind: SinceKind | string;
  readonly id: string;
  readonly title: string;
  readonly source: string;
  readonly line: number | null;
  readonly time: string | null;
}

export interface NextDocument {
  readonly schema: 'steward.next/0.1';
  readonly tool_version: string;
  readonly now: string;
  readonly project: string;
  readonly resume: {
    readonly path: string; readonly age_days: number | null; readonly committed: boolean;
    readonly summary?: string | null; readonly read_first?: readonly string[];
    readonly next: readonly string[]; readonly open_decisions: readonly string[]; readonly command: string;
  } | null;
  readonly milestone: {
    readonly id: string; readonly title: string; readonly kind: string; readonly due: string; readonly days_left: number;
    readonly state: string; readonly open_work: number; readonly command: string;
    readonly action?: unknown;
    readonly blockers: readonly { readonly kind: string; readonly id: string; readonly command: string }[];
  } | null;
  readonly waiting_on_human: readonly NextEntry[];
  readonly waiting_on_agents: readonly NextEntry[];
  // P03 (CLI 0.24.0): what changed since the last session handoff, newest first. Absent on older CLIs.
  readonly since?: readonly SinceEntry[];
  readonly tidy: { readonly counts: Readonly<Record<string, number>>; readonly total: number; readonly command: string };
  // STW-102 (CLI 1.8.0): at most one tool that this project could use. Absent on older CLIs.
  readonly hangar?: { readonly module: string; readonly title: string; readonly command: string } | null;
  readonly notes: readonly string[];
}

const nextEntry = object(['kind', 'id', 'title', 'source', 'command', 'time'],
  { kind: text, id: text, title: text, source: text, command: text, time: nullableText });
const sinceEntry = object(['kind', 'id', 'title', 'source', 'line', 'time'],
  { kind: text, id: text, title: text, source: text, line: { type: ['integer', 'null'] }, time: nullableText });

const validateNext = ajv.compile<NextDocument>(object(
  ['schema', 'tool_version', 'now', 'project', 'resume', 'milestone', 'waiting_on_human', 'waiting_on_agents', 'tidy', 'notes'], {
    ...tagged('steward.next/0.1'), tool_version: text, now: text, project: text,
    resume: {
      type: ['object', 'null'], required: ['path', 'age_days', 'committed', 'next', 'open_decisions', 'command'],
      properties: { path: text, age_days: nullableNumber, committed: { type: 'boolean' }, next: texts, open_decisions: texts, command: text },
    },
    milestone: {
      type: ['object', 'null'], required: ['id', 'title', 'kind', 'due', 'days_left', 'state', 'open_work', 'blockers', 'command'],
      properties: {
        id: text, title: text, kind: text, due: text, days_left: { type: 'number' }, state: text, open_work: count, command: text,
        blockers: list(object(['kind', 'id', 'command'], { kind: text, id: text, command: text }), 1000),
      },
    },
    waiting_on_human: list(nextEntry), waiting_on_agents: list(nextEntry),
    since: list(sinceEntry),
    tidy: object(['counts', 'total', 'command'], {
      counts: { type: 'object', additionalProperties: count }, total: count, command: text,
    }),
    hangar: { type: ['object', 'null'], required: ['module', 'title', 'command'], properties: { module: text, title: text, command: text } },
    notes: texts,
  }));

export const parseNext = (stdout: string): NextDocument | undefined => valid(stdout, validateNext);

export interface TidyEntry extends TodayFields {
  readonly id: string;
  readonly kind: string;
  readonly subject: string;
  readonly message: string;
  readonly age_days: number | null;
}

export interface TidyDocument {
  readonly now: string;
  readonly total: number;
  readonly items: readonly TidyEntry[];
}

const validateTidy = ajv.compile<TidyDocument>(object(['schema', 'now', 'total', 'items'], {
  ...tagged('steward.tidy/0.1'), now: text, total: count,
  items: list(object(['id', 'kind', 'subject', 'message', 'age_days'], {
    id: text, kind: text, subject: text, message: text, age_days: nullableNumber,
  })),
}));
export const parseTidy = (stdout: string): TidyDocument | undefined => valid(stdout, validateTidy);

// ── steward task board --format json (steward.task_board/0.1) ─────────────────────────────────────────────────

export interface BoardTaskWindow {
  readonly open: boolean;
  readonly start: string;
  readonly end: string | null;
  readonly source: 'task-tokens' | 'agents' | 'sprint' | string;
  readonly ledger: string | null;
}

export interface BoardTask {
  readonly id: string;
  readonly path: string;
  readonly status: string;
  readonly closed: boolean;
  readonly archived: boolean;
  // P03 (CLI 0.24.0): owner, implementer, newest recorded window and stale mark. Absent on older CLIs.
  readonly owner?: string | null;
  readonly implementer?: string | null;
  readonly window?: BoardTaskWindow | null;
  readonly stale?: boolean;
  readonly stale_reason?: string | null;
}

export interface BoardDocument {
  readonly schema: 'steward.task_board/0.1';
  readonly board: string | null;
  readonly tasks: readonly BoardTask[];
}

const boardWindow = {
  type: ['object', 'null'],
  required: ['open', 'start', 'end', 'source', 'ledger'],
  properties: { open: { type: 'boolean' }, start: text, end: nullableText, source: text, ledger: nullableText },
} as const;

const validateBoard = ajv.compile<BoardDocument>(object(['schema', 'board', 'tasks'], {
  ...tagged('steward.task_board/0.1'), board: nullableText,
  tasks: list(object(['id', 'path', 'status', 'closed', 'archived'], {
    id: text, path: text, status: text, closed: { type: 'boolean' }, archived: { type: 'boolean' },
    owner: nullableText, implementer: nullableText, window: boardWindow,
    stale: { type: 'boolean' }, stale_reason: nullableText,
  }), 10000),
}));

export const parseBoard = (stdout: string): BoardDocument | undefined => valid(stdout, validateBoard);

// ── steward authorize pending --all-projects --format json (steward.authorize_pending/0.1) ────────────────────

export interface PendingItem {
  readonly nonce: string;
  readonly payload_sha256: string;
  readonly repo_id: string;
  readonly project: string;
  readonly peer: string | null;
  readonly requester: string | null;
  readonly action: string;
  readonly object: string;
  readonly scope: string;
  readonly budget: string;
  readonly expires: string;
  readonly baseline: string;
  readonly state: string;
  readonly summary?: string;
  readonly reason?: string | null;
  readonly tag: string;
  readonly path: string;
  // P03 (CLI 0.24.0): the exact `authorize sign` command bound to this item's SHA-256 (null when not waiting).
  readonly sign_argv?: readonly string[] | null;
  readonly sign_command?: string | null;
}

export interface PendingDocument {
  readonly schema: 'steward.authorize_pending/0.1';
  readonly items: readonly PendingItem[];
  readonly waiting: number;
  readonly skipped: readonly { readonly peer: string; readonly reason: string }[];
  // CLI 1.6.0: whether a passkey for the signing page is trusted here ('trusted'), only in another project, or nowhere.
  readonly passkey?: string | null;
}

const validatePending = ajv.compile<PendingDocument>(object(['schema', 'items', 'waiting', 'skipped'], {
  ...tagged('steward.authorize_pending/0.1'), waiting: count, passkey: nullableText,
  items: list(object(['nonce', 'payload_sha256', 'repo_id', 'project', 'peer', 'requester', 'action', 'object', 'scope',
    'budget', 'expires', 'baseline', 'state', 'tag', 'path'], {
    nonce: text, payload_sha256: { type: 'string', pattern: '^[0-9a-f]{64}$' },
    repo_id: text, project: text, peer: nullableText, requester: nullableText, action: text, object: text, scope: text,
    budget: text, expires: text, baseline: text, state: text, summary: text, reason: nullableText, tag: text, path: text,
    sign_argv: { type: ['array', 'null'], maxItems: 20, items: text },
    sign_command: nullableText,
  }), 1000),
  skipped: list(object(['peer', 'reason'], { peer: text, reason: text }), 1000),
}));

export const parsePending = (stdout: string): PendingDocument | undefined => valid(stdout, validatePending);

// ── steward decisions --format json (steward.decisions/0.1) ───────────────────────────────────────────────────

export interface RecordedDecision {
  readonly date: string;
  readonly title: string;
  readonly heading: string;
  readonly path: string;
  readonly line: number;
  readonly quotes: readonly { readonly who: string | null; readonly text: string }[];
  readonly decision: string | null;
  readonly consequences: string | null;
  readonly body: string;
}

export interface OpenDecision {
  readonly question: string;
  readonly options: readonly string[];
  readonly path: string;
  readonly line: number;
}

export interface DecisionsDocument {
  readonly schema: 'steward.decisions/0.1';
  readonly entries: readonly RecordedDecision[];
  readonly open_decisions: readonly OpenDecision[];
}

const line = { type: 'integer', minimum: 1 } as const;
const validateDecisions = ajv.compile<DecisionsDocument>(object(['schema', 'entries', 'open_decisions'], {
  ...tagged('steward.decisions/0.1'),
  entries: list(object(['date', 'title', 'heading', 'path', 'line', 'quotes', 'decision', 'consequences', 'body'], {
    date: text, title: text, heading: text, path: text, line, decision: nullableText, consequences: nullableText,
    body: { type: 'string', maxLength: 100_000 },
    quotes: list(object(['who', 'text'], { who: nullableText, text }), 1000),
  }), 20000),
  open_decisions: list(object(['question', 'options', 'path', 'line'], { question: text, options: texts, path: text, line }), 5000),
}));

export const parseDecisions = (stdout: string): DecisionsDocument | undefined => valid(stdout, validateDecisions);

// ── The drift fields of steward timeline --format json (steward.timeline/0.1) ─────────────────────────────────

export interface TimelineDrift {
  readonly history: string;
  readonly notes: readonly string[];
  readonly date: readonly {
    readonly id: string; readonly first_due: string | null; readonly current_due: string; readonly days: number | null;
    readonly moves: number; readonly recorded_move: boolean;
  }[];
  readonly scope: readonly {
    readonly reason: string; readonly id: string; readonly milestone: string | null; readonly path: string; readonly line: number | null;
  }[];
  readonly order: readonly { readonly earlier: string; readonly later: string; readonly started_tasks: readonly string[] }[];
  readonly changes: readonly {
    readonly kind: string; readonly id: string; readonly path: string; readonly commit: string | null; readonly time: string | null;
    readonly milestone_title?: unknown;
    readonly fields: readonly string[]; readonly due: { readonly before: string; readonly after: string } | null;
    readonly decision: { readonly path: string; readonly line: number; readonly heading: string } | null;
  }[];
}

const validateDrift = ajv.compile<{ schema: 'steward.timeline/0.1'; drift: TimelineDrift }>(object(['schema', 'drift'], {
  ...tagged('steward.timeline/0.1'),
  drift: object(['history', 'notes', 'date', 'scope', 'order', 'changes'], {
    history: text, notes: texts,
    date: list(object(['id', 'first_due', 'current_due', 'days', 'moves', 'recorded_move'], {
      id: text, first_due: nullableText, current_due: text, days: nullableNumber, moves: count, recorded_move: { type: 'boolean' },
    })),
    scope: list(object(['reason', 'id', 'milestone', 'path', 'line'], {
      reason: text, id: text, milestone: nullableText, path: text, line: { type: ['integer', 'null'] },
    })),
    order: list(object(['earlier', 'later', 'started_tasks'], { earlier: text, later: text, started_tasks: texts })),
    changes: list(object(['kind', 'id', 'path', 'commit', 'time', 'fields', 'due', 'decision'], {
      kind: text, id: text, path: text, commit: nullableText, time: nullableText, fields: texts,
      due: { type: ['object', 'null'], required: ['before', 'after'], properties: { before: text, after: text } },
      decision: { type: ['object', 'null'], required: ['path', 'line', 'heading'], properties: { path: text, line, heading: text } },
    })),
  }),
}));

// The drift of the versioned timeline document.
export function parseDrift(stdout: string): TimelineDrift | undefined {
  return valid(stdout, validateDrift)?.drift;
}

// ── steward sprint status ID --format json (steward.sprint_status/0.1) ────────────────────────────────────────

export interface SprintStatusTask {
  readonly ordered?: boolean;
  readonly held?: boolean;
  readonly checks?: readonly { readonly exit: number | null }[];
  readonly commit?: string | null;
  readonly note?: string | null;
  readonly delegation?: { readonly agent?: string | null; readonly review?: string | null };
  readonly id: string;
  readonly title: string;
  readonly state: string;
  readonly agent: string;
  readonly model: string | null;
  readonly branch: string | null;
  readonly started: string | null;
  readonly ended: string | null;
  readonly log: string | null;
  readonly run_log: string | null;
  readonly commits: readonly { readonly commit: string; readonly subject: string }[];
  readonly changed_files: readonly string[];
  readonly last_commit_subject: string | null;
  readonly last_step: { readonly tool: string; readonly command: string } | null;
  readonly uncommitted: readonly string[];
}

export interface SprintStatusDocument {
  readonly closed?: { readonly time: string | null; readonly via: string };
  readonly schema: 'steward.sprint_status/0.1';
  readonly id: string;
  readonly path: string;
  readonly window_state: string;
  readonly dispatch: string;
  readonly tasks: readonly SprintStatusTask[];
}

const validateSprintStatus = ajv.compile<SprintStatusDocument>(object(['schema', 'id', 'path', 'window_state', 'dispatch', 'tasks'], {
  ...tagged('steward.sprint_status/0.1'), id: text, path: text, window_state: text, dispatch: text,
  closed: object(['time', 'via'], { time: nullableText, via: text }),
  tasks: list(object(['id', 'title', 'state', 'agent', 'model', 'branch', 'started', 'ended', 'log', 'run_log', 'commits',
    'changed_files', 'last_commit_subject', 'last_step', 'uncommitted'], {
    ordered: { type: 'boolean' }, held: { type: 'boolean' }, commit: nullableText, note: nullableText,
    checks: list(object(['exit'], { exit: { type: ['integer', 'null'] } }), 2000),
    delegation: object([], { agent: nullableText, review: nullableText }),
    id: text, title: text, state: text, agent: text, model: nullableText, branch: nullableText, started: nullableText,
    ended: nullableText, log: nullableText, run_log: nullableText, last_commit_subject: nullableText,
    commits: list(object(['commit', 'subject'], { commit: text, subject: text }), 2000),
    changed_files: texts, uncommitted: texts,
    last_step: { type: ['object', 'null'], required: ['tool', 'command'], properties: { tool: text, command: text } },
  }), 1000),
}));

export const parseSprintStatus = (stdout: string): SprintStatusDocument | undefined => valid(stdout, validateSprintStatus);

// ── steward plans --format json (steward.plans/0.1) ────────────────────────────────────────────────────────

interface PlanTask {
  readonly id: string;
  readonly state: string;
}

interface PlanTaskProgress {
  readonly done: number;
  readonly total: number;
  readonly tasks: readonly PlanTask[];
}

type MilestoneCount = { readonly error: string } | { readonly done: number; readonly total: number };
type MilestoneTasks = { readonly error: string } | {
  readonly done: number; readonly total: number; readonly open: readonly string[]; readonly unknown: readonly string[];
};

interface MilestoneProgress {
  readonly gate?: { readonly error: string } | { readonly passed: number; readonly required: number };
  readonly tasks?: MilestoneTasks;
  readonly items?: MilestoneCount;
  readonly signatures?: { readonly waiting: readonly string[] };
}

interface PlanDrift {
  readonly date: Pick<TimelineDrift['date'][number], 'moves' | 'days' | 'recorded_move'> | null;
  readonly scope: readonly unknown[];
  readonly order: readonly unknown[];
  readonly changes: readonly unknown[];
}

interface PlanSource {
  readonly id: string;
  readonly title: string;
  readonly state: string;
  readonly date: string | null;
  readonly path: string;
  readonly line: number;
}

export type Plan = PlanSource & (
  | { readonly kind: 'roadmap'; readonly progress: PlanTaskProgress | null; readonly drift: PlanDrift }
  | { readonly kind: 'sprint'; readonly progress: PlanTaskProgress; readonly drift: {
    readonly unplanned_tasks: readonly string[]; readonly missing_tasks: readonly string[];
  } | null }
  | { readonly kind: 'release'; readonly progress: { readonly tag: string | null };
    readonly drift: { readonly changed_since_tag: boolean } | null }
  | { readonly kind: 'milestone'; readonly progress: MilestoneProgress; readonly drift: PlanDrift }
);

export interface PlansDocument {
  readonly schema: 'steward.plans/0.1';
  readonly plans: readonly Plan[];
  readonly history: string;
  readonly notes: readonly string[];
}

const nil = { type: 'null' } as const;
const bool = { type: 'boolean' } as const;
const counts = { done: count, total: count };
const taskProgress = object(['done', 'total', 'tasks'], {
  ...counts, tasks: list(object(['id', 'state'], { id: text, state: text })),
});
const planDrift = object(['date', 'scope', 'order', 'changes'], {
  date: { type: ['object', 'null'], required: ['moves', 'days', 'recorded_move'],
    properties: { moves: count, days: nullableNumber, recorded_move: bool } },
  scope: list({ type: 'object' }), order: list({ type: 'object' }), changes: list({ type: 'object' }),
});
const progressOrError = (progress: object) => ({ anyOf: [object(['error'], { error: text }), progress] });
const milestoneProgress = object([], {
  gate: progressOrError(object(['passed', 'required'], { passed: count, required: count })),
  tasks: progressOrError(object(['done', 'total', 'open', 'unknown'], { ...counts, open: texts, unknown: texts })),
  items: progressOrError(object(['done', 'total'], counts)),
  signatures: object(['waiting'], { waiting: texts }),
});
const planKind = (kind: Plan['kind'], progress: object, drift: object) => object(
  ['kind', 'id', 'title', 'state', 'date', 'path', 'line', 'progress', 'drift'], {
    kind: { const: kind }, id: text, title: text, state: text, date: nullableText,
    line: { ...line, maximum: Number.MAX_SAFE_INTEGER },
    path: { type: 'string', maxLength: 4000, pattern: String.raw`^(?![A-Za-z]:)[^/\\\x00\r\n]+(?:/[^/\\\x00\r\n]+)*$` },
    progress, drift,
  });

const validatePlans = ajv.compile<PlansDocument>(object(['schema', 'plans', 'history', 'notes'], {
  ...tagged('steward.plans/0.1'), history: text, notes: texts,
  plans: list({ oneOf: [
    planKind('roadmap', { anyOf: [taskProgress, nil] }, planDrift),
    planKind('sprint', taskProgress, { anyOf: [
      object(['unplanned_tasks', 'missing_tasks'], { unplanned_tasks: texts, missing_tasks: texts }), nil,
    ] }),
    planKind('release', object(['tag'], { tag: nullableText }), { anyOf: [
      object(['changed_since_tag'], { changed_since_tag: bool }), nil,
    ] }),
    planKind('milestone', milestoneProgress, planDrift),
  ] }),
}));

export const parsePlans = (stdout: string): PlansDocument | undefined => valid(stdout, validatePlans);

export interface ValidationRecord {
  readonly id: string;
  readonly path: string;
  readonly dated: string;
  readonly claim: { readonly text: string; readonly where: string };
  readonly outcome: 'planned' | 'running' | 'supports' | 'contradicts' | 'inconclusive';
  readonly current: boolean;
}

export interface ValidationsDocument {
  readonly schema: 'steward.validations/0.1';
  readonly records: readonly ValidationRecord[];
  readonly invalid: readonly { readonly path: string; readonly error: string }[];
}

const validateValidations = ajv.compile<ValidationsDocument>(object(['schema', 'records', 'invalid'], {
  ...tagged('steward.validations/0.1'),
  records: list(object(['id', 'path', 'dated', 'claim', 'outcome', 'current'], {
    id: text, path: text, dated: text, current: bool,
    claim: object(['text', 'where'], { text, where: text }),
    outcome: { enum: ['planned', 'running', 'supports', 'contradicts', 'inconclusive'] },
  })),
  invalid: list(object(['path', 'error'], { path: text, error: text })),
}));

export const parseValidations = (stdout: string): ValidationsDocument | undefined => valid(stdout, validateValidations);
// W02: the documented Path and review round JSON forms.
interface PathRule {
  readonly id: string; readonly state: string; readonly summary: string; readonly path: string | null;
}

export interface PathStage {
  readonly id: string; readonly label: string; readonly state: string; readonly summary: string; readonly next: string;
  readonly areas: readonly string[]; readonly rules: readonly PathRule[]; readonly records: readonly string[];
  readonly contradictions: readonly { readonly path: string; readonly claim: string }[];
}

export interface PathDocument {
  readonly stages: readonly PathStage[];
}

const validatePath = ajv.compile<PathDocument>(object(['schema', 'stages'], {
  ...tagged('steward.path/0.1'),
  stages: list(object(['id', 'label', 'state', 'summary', 'next', 'areas', 'rules', 'records', 'contradictions'], {
    id: text, label: text, state: text, summary: text, next: text, areas: texts, records: texts,
    rules: list(object(['id', 'state', 'summary', 'path'], { id: text, state: text, summary: text, path: nullableText })),
    contradictions: list(object(['path', 'claim'], { path: text, claim: text })),
  })),
}));
export const parsePublicationPath = (stdout: string) => valid(stdout, validatePath);

export interface ReviewComment {
  readonly id: string; readonly path: string; readonly reviewer: string; readonly comment: string;
  readonly disposition: string | null; readonly reason: string | null; readonly response: string;
  readonly missing: readonly string[];
}

export interface ReviewRound {
  readonly id: string; readonly path: string; readonly paper: string; readonly title: string | null;
  readonly received: string; readonly manifest: string;
  readonly comments: readonly ReviewComment[];
  readonly counts: { readonly answered: number; readonly comments: number };
  readonly gate: { readonly eligible: boolean; readonly notes: readonly string[] };
  readonly invalid: readonly { readonly path: string; readonly error: string }[];
}

export interface ReviewRoundsDocument {
  readonly rounds: readonly ReviewRound[];
}

const reviewId = { type: 'string', pattern: REVIEW_ROUND_ID.source };
const longText = { type: 'string' };
const validateReviews = ajv.compile<ReviewRoundsDocument>(object(['schema', 'rounds'], {
  ...tagged('steward.review_round/0.1'),
  rounds: list(object(['id', 'path', 'paper', 'title', 'received', 'manifest', 'comments', 'counts', 'gate', 'invalid'], {
    id: reviewId, path: text, paper: text, title: nullableText, received: text, manifest: text,
    comments: list(object(['id', 'path', 'reviewer', 'comment', 'disposition', 'reason', 'response', 'missing'], {
      id: text, path: text, reviewer: text, comment: longText,
      disposition: { enum: [null, 'accepted', 'partly', 'declined'] },
      reason: { type: ['string', 'null'] }, response: longText, missing: texts,
    })),
    counts: object(['answered', 'comments'], { answered: count, comments: count }),
    gate: object(['eligible', 'notes'], { eligible: bool, notes: texts }),
    invalid: list(object(['path', 'error'], { path: text, error: text })),
  })),
}));
export const parseReviewRounds = (stdout: string) => valid(stdout, validateReviews);

export interface ReviewImpactDocument {
  readonly round: string; readonly paper: string; readonly manifest: string; readonly numbers_from: string;
  readonly unexplained: number; readonly notes: readonly string[];
  readonly linked_but_unchanged: readonly { readonly comment: string; readonly change: string }[];
  readonly changes: readonly {
    readonly kind: string; readonly ref: string; readonly path: string | null; readonly state: string;
    readonly before: string | null; readonly after: string | null;
    readonly explained_by: readonly string[]; readonly unexplained: boolean;
  }[];
}

const validateReviewImpact = ajv.compile<ReviewImpactDocument>(
  object(['schema', 'round', 'paper', 'manifest', 'numbers_from', 'unexplained', 'notes', 'linked_but_unchanged', 'changes'], {
    ...tagged('steward.review_impact/0.1'), round: reviewId, paper: text, manifest: text, numbers_from: text,
    unexplained: count, notes: texts,
    linked_but_unchanged: list(object(['comment', 'change'], { comment: text, change: text })),
    changes: list(object(['kind', 'ref', 'path', 'state', 'before', 'after', 'explained_by', 'unexplained'], {
      kind: text, ref: text, path: nullableText, state: text,
      before: { type: ['string', 'null'] }, after: { type: ['string', 'null'] },
      explained_by: texts, unexplained: bool,
    })),
  }));
export const parseReviewImpact = (stdout: string) => valid(stdout, validateReviewImpact);
interface SubmittedManifest {
  readonly paper: string;
  readonly files: readonly { readonly path: string }[];
  readonly not_present?: readonly string[];
}

const validateSubmittedManifest = ajv.compile<SubmittedManifest>(object(['schema', 'paper', 'files'], {
  ...tagged('steward.submission_manifest/0.1'),
  paper: text, files: list(object(['path', 'sha256'], { path: text, sha256: text })), not_present: texts,
}));

export const parseSubmittedManifest = (stdout: string) => valid(stdout, validateSubmittedManifest);

// ── steward paper status / talk status --format json (steward.paper_status/0.1, steward.talk_status/0.1) ────────
// W01 (RELEASE_v0.25.0_SPEC): the fields the Papers and Talks panels show. The records' other fields are allowed and
// not read. Both lists come newest first (by the spec's or the plan's modification time); a result list keeps the
// order the CLI evaluated it in.

export type PublicationStatus = 'PASS' | 'FAIL' | 'INCOMPLETE' | 'UNKNOWN' | 'NOT_APPLICABLE';

export interface PublicationResult {
  readonly rule: string;
  readonly name: string;
  readonly subject: string;
  readonly status: PublicationStatus;
  readonly reason: string;
  readonly details?: readonly { readonly message?: string; readonly path?: string; readonly line?: number | null }[];
  readonly evidence?: readonly { readonly path: string }[];
}

export interface PaperEntry {
  readonly name: string;
  readonly spec: { readonly path: string; readonly record: { readonly type?: string; readonly title_candidates?: unknown } | null };
  readonly venue: { readonly path: string; readonly record: { readonly name?: string } | null };
  readonly build: { readonly state: 'built' | 'missing' | string; readonly pdf: string | null };
  readonly readiness: {
    readonly summary: { readonly worst: PublicationStatus | null; readonly counts: Readonly<Record<string, number>> };
    readonly results: readonly PublicationResult[];
    readonly submission_manifest: { readonly state: 'complete' | 'incomplete' | string; readonly not_present: readonly string[] };
  };
}

export interface PaperStatusDocument {
  readonly schema: 'steward.paper_status/0.1';
  readonly papers: readonly PaperEntry[];
}

export interface TalkPlanRecord {
  readonly stage?: string;
  readonly purpose?: string;
  readonly audience?: string;
  readonly duration_min?: number | string;
  readonly format?: string;
}

export interface TalkEntry {
  readonly name: string;
  readonly engine: string;
  readonly plan: { readonly path: string; readonly record: TalkPlanRecord | null };
  readonly export: { readonly state: 'available' | 'missing' | string; readonly path: string | null };
  readonly layout_checks: readonly PublicationResult[];
}

export interface TalkStatusDocument {
  readonly schema: 'steward.talk_status/0.1';
  readonly talks: readonly TalkEntry[];
}

// A path inside the project, as the CLI writes it: relative, with forward slashes, no drive letter.
const projectPath = { type: 'string', maxLength: 4000, pattern: String.raw`^(?![A-Za-z]:)[^/\\\x00\r\n]+(?:/[^/\\\x00\r\n]+)*$` };
const nullablePath = { anyOf: [projectPath, nil] };
const resultStatus = { enum: ['PASS', 'FAIL', 'INCOMPLETE', 'UNKNOWN', 'NOT_APPLICABLE'] };
const publicationResult = object(['rule', 'name', 'subject', 'status', 'reason'], {
  rule: text, name: text, subject: text, status: resultStatus, reason: text,
  details: list(object([], { message: nullableText, path: nullableText, line: nullableNumber })),
  evidence: list(object(['path'], { path: text })),
});
const recordRef = (record: object) => object(['path', 'record'], { path: projectPath, record: { anyOf: [record, nil] } });
const optionalText = (keys: readonly string[]) => Object.fromEntries(keys.map((key) => [key, text]));

const validatePaperStatus = ajv.compile<PaperStatusDocument>(object(['schema', 'papers'], {
  ...tagged('steward.paper_status/0.1'),
  papers: list(object(['name', 'spec', 'venue', 'build', 'readiness'], {
    name: text,
    spec: recordRef(object([], optionalText(['type']))),
    venue: recordRef(object([], optionalText(['name']))),
    build: object(['state', 'pdf'], { state: text, pdf: nullablePath }),
    readiness: object(['summary', 'results', 'submission_manifest'], {
      summary: object(['worst', 'counts'], {
        worst: { anyOf: [resultStatus, nil] }, counts: { type: 'object', additionalProperties: count },
      }),
      results: list(publicationResult),
      submission_manifest: object(['state', 'not_present'], { state: text, not_present: list(projectPath) }),
    }),
  }), 1000),
}));

const validateTalkStatus = ajv.compile<TalkStatusDocument>(object(['schema', 'talks'], {
  ...tagged('steward.talk_status/0.1'),
  talks: list(object(['name', 'engine', 'plan', 'export', 'layout_checks'], {
    name: text, engine: text,
    plan: recordRef(object([], {
      ...optionalText(['stage', 'purpose', 'audience', 'format']),
      duration_min: { anyOf: [{ type: 'number' }, text] },
    })),
    export: object(['state', 'path'], { state: text, path: nullablePath }),
    layout_checks: list(publicationResult),
  }), 1000),
}));

export const parsePaperStatus = (stdout: string): PaperStatusDocument | undefined => valid(stdout, validatePaperStatus);
export const parseTalkStatus = (stdout: string): TalkStatusDocument | undefined => valid(stdout, validateTalkStatus);

function valid<T>(stdout: string, validate: ValidateFunction<T>): T | undefined {
  const parsed = parseJson(stdout, validate);
  return parsed.kind === 'valid' ? parsed.value : undefined;
}

// The words for a read that gave nothing to show, naming the subject.
export function fullProblem(kind: Exclude<FullRead<unknown>['kind'], 'ready'>, subject: string): string {
  switch (kind) {
    case 'none':
    case 'loading': return 'Loading…';
    case 'not-configured': return 'This folder is not set up for Bio-STEWARD yet.';
    case 'unreadable': return `Could not read ${subject}. Open the log for details.`;
    case 'failed': return `Could not finish loading ${subject}. Open the log for details.`;
  }
}
