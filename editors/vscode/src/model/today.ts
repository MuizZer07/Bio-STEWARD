import { sprintStateSentence, sprintTargetOf, type SprintTarget } from './sprintSummary';
// Today reads the CLI next-step document. Where am I? also shows the audit, timeline, report and handoff.
import Ajv from 'ajv';
import { parseJson } from '../cli/output';
import { fullProblem, type FullRead, type NextDocument, type NextEntry, type SinceEntry } from './full';
import { newestFirst } from './order';
import { daysText, nextMilestone, progressLines, type TimelineState } from './timeline';
import { gateBadge, type LoadedReport } from './views';

// ── steward audit progress --format json ──────────────────────────────────────────────────────────────────────────────

export const AUDIT_SCHEMA = 'steward.progress_audit/0.1';

export interface AuditMilestone {
  readonly id: string;
  readonly state: string;
  readonly days_left: number;
}

export interface AuditSprint {
  readonly sprint: string;
  readonly open?: readonly string[];
}

export interface AuditProgress {
  readonly schema: typeof AUDIT_SCHEMA;
  readonly pending: {
    readonly signatures_waiting: readonly string[];
    readonly milestones: readonly AuditMilestone[];
    readonly sprints: readonly AuditSprint[];
    readonly exchange_open?: readonly string[];
    readonly own_open?: readonly string[];
  };
  readonly where?: {
    readonly branch?: string | null;
    readonly latest_tag?: string | null;
    readonly project_version?: string | null;
    readonly toolkit_version?: string | null;
    readonly known_issues?: readonly unknown[];
  };
}

const strings = { type: 'array', maxItems: 1000, items: { type: 'string', maxLength: 1000 } } as const;
const nullableText = { type: ['string', 'null'], maxLength: 1000 } as const;

const ajv = new Ajv({ ownProperties: true });
const validateAudit = ajv.compile<AuditProgress>({
  type: 'object',
  required: ['schema', 'pending'],
  properties: {
    schema: { const: AUDIT_SCHEMA },
    pending: {
      type: 'object',
      required: ['signatures_waiting', 'milestones', 'sprints'],
      properties: {
        signatures_waiting: strings,
        exchange_open: strings,
        own_open: strings,
        milestones: {
          type: 'array',
          maxItems: 1000,
          items: {
            type: 'object',
            required: ['id', 'state', 'days_left'],
            properties: {
              id: { type: 'string', minLength: 1, maxLength: 64 },
              state: { type: 'string', minLength: 1, maxLength: 64 },
              days_left: { type: 'number' },
            },
          },
        },
        sprints: {
          type: 'array',
          maxItems: 1000,
          items: {
            type: 'object',
            required: ['sprint'],
            properties: { sprint: { type: 'string', minLength: 1, maxLength: 200 }, open: strings },
          },
        },
      },
    },
    where: {
      type: 'object',
      properties: {
        branch: nullableText,
        latest_tag: nullableText,
        project_version: nullableText,
        toolkit_version: nullableText,
        known_issues: { type: 'array', maxItems: 1000 },
      },
    },
  },
});

export function parseAuditProgress(stdout: string): AuditProgress | undefined {
  const parsed = parseJson(stdout, validateAudit);
  return parsed.kind === 'valid' ? parsed.value : undefined;
}

export type AuditState =
  | { readonly kind: 'none' }
  | { readonly kind: 'loading' }
  | { readonly kind: 'ready'; readonly audit: AuditProgress }
  | { readonly kind: 'not-configured' | 'unreadable' | 'failed' };

// ── The parts, each with its source ────────────────────────────────────────────────────────────────────────────

export const SOURCES = Object.freeze({
  notifications: 'steward notifications',
  audit: 'steward audit progress',
  timeline: 'steward timeline',
  handoff: 'the session handoff',
  report: 'the last steward check report',
  extension: 'kept by the extension, not the repository',
});

export const NEXT_ORDER_NOTE = 'Several projects are ordered by what steward next reports: the most waiting on you ' +
  'first, then the most waiting on agents (ties keep the workspace order).';


export function orderKey(audit: AuditState | undefined, next?: FullRead<NextDocument>): readonly number[] | undefined {
  // Full form (E04): what steward next reports waiting on you, then on agents.
  if (next?.kind === 'ready') return [next.doc.waiting_on_human.length, next.doc.waiting_on_agents.length, 0, 0];
  if (audit?.kind !== 'ready') return undefined;
  const { pending } = audit.audit;
  return [pending.signatures_waiting.length, (pending.exchange_open ?? []).length, (pending.own_open ?? []).length,
    pending.sprints.length];
}

export function orderProjects<T>(projects: readonly T[], audit: (project: T) => AuditState | undefined,
  next?: (project: T) => FullRead<NextDocument> | undefined): T[] {
  const keyed = projects.map((project, index) => ({ project, index, key: orderKey(audit(project), next?.(project)) }));
  keyed.sort((a, b) => {
    if (!a.key || !b.key) return a.key ? -1 : b.key ? 1 : a.index - b.index;
    for (let i = 0; i < a.key.length; i++) if (a.key[i] !== b.key[i]) return b.key[i] - a.key[i];
    return a.index - b.index;
  });
  return keyed.map(({ project }) => project);
}

// "1 signature waiting · 1 message open", in the order above; for a project's row and its quick pick.
export function pendingSummary(audit: AuditState | undefined): string {
  if (!audit || audit.kind === 'none' || audit.kind === 'loading') return 'Status not loaded yet';
  if (audit.kind !== 'ready') return auditProblem(audit.kind);
  const { pending } = audit.audit;
  const parts = [
    [pending.signatures_waiting.length, 'signature waiting', 'signatures waiting'],
    [(pending.exchange_open ?? []).length, 'message open', 'messages open'],
    [(pending.own_open ?? []).length, 'own request open', 'own requests open'],
    [pending.sprints.length, 'sprint with open tasks', 'sprints with open tasks'],
  ] as const;
  const shown = parts.filter(([n]) => n > 0).map(([n, one, many]) => `${n} ${n === 1 ? one : many}`);
  return shown.length ? shown.join(' · ') : 'nothing pending';
}

function auditProblem(kind: 'not-configured' | 'unreadable' | 'failed'): string {
  switch (kind) {
    case 'not-configured': return 'Project is not set up yet';
    case 'unreadable': return 'Could not read project status (open the log for details)';
    case 'failed': return 'Could not finish reading project status';
  }
}

// ── The handoff, as a project hands it to the views ────────────────────────────────────────────────────────────

export type HandoffInfo =
  | { readonly kind: 'found'; readonly path: string; readonly text: string }
  | { readonly kind: 'missing'; readonly path: string }
  | { readonly kind: 'machine' }
  | { readonly kind: 'unreadable'; readonly reason: string };

export interface TodayInput {
  readonly root: string;
  readonly name: string;
  readonly trusted: boolean;
  readonly audit?: AuditState;
  readonly timeline?: TimelineState;
  readonly handoff?: HandoffInfo;
  readonly next?: FullRead<NextDocument>;
}

// ── P1 Today, full form: steward next (E04) ────────────────────────────────────────────────────────────────

export const NEXT_SOURCE = 'steward next';
export const NEXT_NOTE = 'This session summary shows where you left off, what changed, and what still needs attention.';

const KIND_WORDS: Readonly<Record<string, string>> = Object.freeze({
  signature: 'signature', decision: 'decision', exchange: 'message', task_waiting: 'task is waiting for you to start it',
  task_failed: 'task failed', task_done: 'task done', task_running: 'task running', task_ordered: 'start requested',
  task_review: 'task in review', task_limited: 'task paused by usage limit',
  incident: 'incident to review',
});
const SINCE_KIND_WORDS: Readonly<Record<string, string>> = Object.freeze({
  commit: 'commit', decision: 'decision', exchange: 'message', sprint: 'sprint event', release: 'release',
});
const TIDY_WORDS: Readonly<Record<string, string>> = Object.freeze({
  stale_task: 'stale tasks', contradiction: 'contradicting statuses', stale_page: 'stale pages',
  exchange: 'messages to close', leftover: 'leftovers', memory: 'memory to review',
});
// Newest first: by the entry's time, then its ID, highest first; an entry without a time last.
export function entriesNewestFirst(entries: readonly NextEntry[]): NextEntry[] {
  return newestFirst(entries, (entry) => entry.time, (entry) => entry.id);
}

// Newest first: changes since the last session handoff, by time, then ID, highest first.
export function sinceNewestFirst(entries: readonly SinceEntry[]): SinceEntry[] {
  return newestFirst(entries, (entry) => entry.time, (entry) => entry.id);
}

export function nextSummary(next: NextDocument): string {
  const parts = [[next.waiting_on_human.length, 'waiting on you'], [next.waiting_on_agents.length, 'on agents']] as const;
  const shown = parts.filter(([n]) => n > 0).map(([n, words]) => `${n} ${words}`);
  return shown.length ? shown.join(' · ') : 'nothing waiting';
}

// ── P2 Where am I?: the page ─────────────────────────────────────────────────────────────────────────────────

export interface WhereAmIInput extends TodayInput {
  // The gate whose line is shown (bioSteward.gate) and the last full report, if any.
  readonly gate: string;
  readonly report?: LoadedReport;
  // When the extension last saw this project open (ISO time), and now.
  readonly lastSeen?: string;
  readonly now: Date;
  readonly sprintHistory?: ReadonlyMap<string, { readonly closed: boolean; readonly titles: ReadonlyMap<string, string> }>;
}

export interface PageOptions {
  // At most this many handoff lines (the agent brief); the page shows them all.
  readonly handoffLines?: number;
  readonly brief?: boolean;
  readonly sprintLink?: (target: SprintTarget) => string;
  readonly handoffLink?: () => string;
}

const quote = (text: string) => text.split(/\r?\n/).map((line) => (line ? `> ${line}` : '>')).join('\n');
const or = (value: string | null | undefined, none: string) => (value === null || value === undefined || value === '' ? none : value);

export const BRIEF_HANDOFF_LINES = 40;

export function historySprintTarget(entry: SinceEntry): SprintTarget | undefined {
  return entry.kind === 'sprint' ? sprintTargetOf(entry.action, entry.id.replace(/#\d+$/, '')) : undefined;
}

const sprintEventWords: Readonly<Record<string, string>> = {
  'order go': 'A start was requested.', 'order hold': 'The task was put on hold.',
  'order skip': 'The task was skipped.', added: 'The task was added to the sprint.',
  opened: 'The sprint opened.', reloaded: 'The sprint plan was reloaded.',
  stop: 'The sprint was stopped.', closed: 'The sprint closed.',
};

function sprintEventSentence(title: string): string {
  const value = title.replace(/^sprint \S+(?: task \S+)?:?\s*/i, '').split(':', 1)[0];
  if (Object.hasOwn(sprintEventWords, value)) return sprintEventWords[value];
  const state = sprintStateSentence(value);
  return state === sprintStateSentence() ? 'The sprint recorded an update.' : state;
}

function sprintLine(title: string, target: SprintTarget, options: PageOptions): string {
  const label = title.replace(/\s+/g, ' ').replace(/[\\`*_[\]<>#]/g, '\\$&');
  const href = options.sprintLink?.(target);
  return href ? `[${label}](${href})` : label;
}

function sinceLines(entries: readonly SinceEntry[], input: WhereAmIInput, options: PageOptions): string[] {
  const closed = new Map<string, string[]>();
  const output: (string | string[])[] = [];
  for (const entry of sinceNewestFirst(entries)) {
    if (entry.kind !== 'sprint') {
      const where = entry.line !== null ? `${entry.source}:${entry.line}` : entry.source;
      output.push(`- ${entry.title} (${SINCE_KIND_WORDS[entry.kind] ?? entry.kind}${entry.time ? `, ${entry.time}` : ''}; ${where})`);
      continue;
    }
    const target = historySprintTarget(entry);
    const history = target && input.sprintHistory?.get(target.sprint);
    const title = target?.task ? history?.titles.get(target.task) ?? 'Sprint task' : 'Sprint';
    const outcome = `${sprintEventSentence(entry.title)}${entry.time ? ` Recorded at ${entry.time}.` : ''}`;
    if (target && history?.closed) {
      let grouped = closed.get(target.sprint);
      if (!grouped) {
        grouped = [`- ${sprintLine('Open closed sprint report', { sprint: target.sprint }, options)}`];
        closed.set(target.sprint, grouped);
        output.push(grouped);
      }
      grouped.push(`  - ${sprintLine(title, target, {})}. ${outcome}`);
      continue;
    }
    output.push(`- ${target ? sprintLine(title, target, options) : title}. ${outcome}`);
  }
  return output.flat();
}

export function whereAmIText(input: WhereAmIInput, options: PageOptions = {}): string {
  const out: string[] = [];
  const section = (title: string, source: string, lines: readonly string[]) => {
    out.push('', options.brief ? `## ${title} · from ${source}` : `## ${title}`, '', ...lines);
    if (!options.brief) out.push('', `Source: ${source}`);
  };
  const next = input.next?.kind === 'ready' ? input.next.doc : undefined;
  out.push(options.brief ? `# Bio-STEWARD agent brief · ${input.name}` : `# Where am I? · ${input.name}`, '', NEXT_NOTE);
  if (input.lastSeen) {
    const days = (input.now.getTime() - Date.parse(input.lastSeen)) / 86_400_000;
    if (Number.isFinite(days)) {
      out.push('', `Last open in VS Code: ${input.lastSeen.slice(0, 10)} (${Math.max(0, days).toFixed(1)} days ago; ${SOURCES.extension}).`);
    }
  }

  const audit = input.audit;
  const ready = audit?.kind === 'ready' ? audit.audit : undefined;
  const auditMissing = [!audit || audit.kind === 'none' || audit.kind === 'loading'
    ? 'Project status has not loaded yet.' : audit.kind === 'ready' ? '' : `${auditProblem(audit.kind)}.`];

  const where = ready?.where;
  section('Where it stands', SOURCES.audit, ready ? [
    `- branch ${or(where?.branch, 'unknown')} · project version ${or(where?.project_version, 'none')} · ` +
      `latest tag ${or(where?.latest_tag, 'none')} · toolkit ${or(where?.toolkit_version, 'unknown')}`,
    `- known issues listed for this version: ${where?.known_issues?.length ?? 0}`,
  ] : auditMissing);

  section('Checks', SOURCES.report, gateLines(input));

  const handoff = input.handoff;
  if (!handoff) {
    section('You left off', SOURCES.handoff, ['The handoff was not read.']);
  } else if (handoff.kind === 'found') {
    const lines = handoff.text.replace(/\r?\n$/, '').split(/\r?\n/);
    const limit = options.handoffLines ?? lines.length;
    const shown = lines.slice(0, limit).join('\n');
    section('You left off', `${SOURCES.handoff} (${handoff.path})`, [quote(shown),
      ...(lines.length > limit ? ['', `(The first ${limit} of ${lines.length} lines; read ${handoff.path} for the rest.)`] : [])]);
  } else if (handoff.kind === 'missing') {
    section('You left off', SOURCES.handoff, ['No session handoff yet. Use Update handoff to create one.',
      `Expected file: ${handoff.path}`]);
  } else if (handoff.kind === 'machine') {
    const href = options.brief ? undefined : options.handoffLink?.();
    section('You left off', SOURCES.handoff, ['The handoff points to a file that stores data for the command-line tool.',
      ...(href ? ['', `[Open saved handoff](${href})`] : [])]);
  } else {
    section('You left off', SOURCES.handoff, [`The handoff could not be read: ${handoff.reason}.`]);
  }

  const noTarget = {
    none: 'no milestones', loading: 'not read yet', 'not-configured': 'not set up',
    invalid: 'milestones file invalid', unreadable: 'unreadable', failed: 'unreadable',
    ready: 'every milestone has an outcome',
  }[input.timeline?.kind ?? 'loading'];
  const target = input.timeline?.kind === 'ready' ? nextMilestone(input.timeline.rows) : undefined;
  section('Next target', SOURCES.timeline, target
    ? [`- ${target.title} · ${target.state}, due ${target.due} (${daysText(target.days_left)})`,
      `  - Milestone ID: ${target.id} (${target.kind})`,
      ...progressLines(target).map((line) => `  - ${line}`)]
    : [noTarget]);

  if (next) {
    if (next.since !== undefined) {
      section('Since then', NEXT_SOURCE, next.since.length ? sinceLines(next.since, input, options) : ['- nothing since the last handoff']);
    }
    const entryLines = (entries: readonly NextEntry[]) => entries.length
      ? entriesNewestFirst(entries).map((e) => {
        const target = e.kind.startsWith('task_') ? sprintTargetOf(e.action, e.id) : undefined;
        if (!target || options.brief) return `- ${e.title} (${KIND_WORDS[e.kind] ?? e.kind}${e.time ? `, ${e.time}` : ''})${options.brief ? `: \`${e.command}\`` : ''}`;
        const title = (target.task && input.sprintHistory?.get(target.sprint)?.titles.get(target.task)) ?? 'Sprint task';
        const state = { task_waiting: 'The task is waiting for you to start it.', task_review: 'The task is ready for review.',
          task_failed: 'The task failed.', task_done: 'The task is ready for review.', task_running: 'The task is running.',
          task_limited: 'The task is waiting for an agent.', task_ordered: 'A start was requested.' };
        const words = Object.hasOwn(state, e.kind) ? state[e.kind as keyof typeof state] : 'The sprint recorded an update.';
        return `- ${sprintLine(title, target, options)}. ${words}${e.time ? ` Recorded at ${e.time}.` : ''}`;
      })
      : ['- nothing'];
    section('Waiting on you', NEXT_SOURCE, entryLines(next.waiting_on_human));
    section('Waiting on agents', NEXT_SOURCE, entryLines(next.waiting_on_agents));
    const counts = Object.entries(next.tidy.counts).filter(([, n]) => n > 0);
    section('Needs tidying', NEXT_SOURCE, counts.length
      ? [...counts.map(([key, n]) => `- ${n} ${TIDY_WORDS[key] ?? key}`), ...(options.brief ? [`- next step: \`${next.tidy.command}\``] : [])]
      : ['- nothing']);
    if (next.notes.length) section('Notes', NEXT_SOURCE, next.notes.map((note) => `- ${note}`));
  } else {
    section('Next steps', NEXT_SOURCE, [fullProblem(input.next && input.next.kind !== 'ready' ? input.next.kind : 'none', 'next steps')]);
  }
  if (options.brief) {
    out.push('', 'Read-only orientation from Bio-STEWARD for VS Code. Run `steward check --summary` for the current verdict.');
  } else {
    out.push('', '**Open Last Session Handoff** opens the handoff. **Bio-STEWARD: Copy as Agent Brief** copies this page ' +
      `for a new agent session (the handoff cut to ${BRIEF_HANDOFF_LINES} lines).`);
  }
  return `${out.join('\n')}\n`;
}

function gateLines(input: WhereAmIInput): string[] {
  const loaded = input.report;
  if (!loaded) return ['No check report in this session. Run **Bio-STEWARD: Run Check**.'];
  const gate = loaded.report.verdict.gates.find((g) => g.name === input.gate);
  if (!gate) return [`No check summary for ${input.gate} yet.`];
  const badge = gateBadge(gate, loaded.partial);
  return [`- ${gate.name}: ${badge.text} · ${gate.blocking.length} blocking of ${gate.required_count} required`,
    ...(loaded.freshness === 'fresh' ? [] : ['Run a new check for the current status.'])];
}
