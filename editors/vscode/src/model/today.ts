// Today reads the CLI next-step document. Where am I? also shows the audit, timeline, report and handoff.
import Ajv from 'ajv';
import { parseJson } from '../cli/output';
import { fullProblem, type FullRead, type NextDocument, type NextEntry, type SinceEntry } from './full';
import { highestFirst, newestFirst } from './order';
import { notificationsSectionNode, type NotificationsState, type ReadState } from './notifications';
import { daysText, nextMilestone, progressLines, type TimelineState } from './timeline';
import { gateBadge, type LoadedReport, type ViewNode } from './views';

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

// "1 signature waiting · 1 exchange item open", in the order above; for a project's row and its quick pick.
export function pendingSummary(audit: AuditState | undefined): string {
  if (!audit || audit.kind === 'none' || audit.kind === 'loading') return 'audit progress not read yet';
  if (audit.kind !== 'ready') return auditProblem(audit.kind);
  const { pending } = audit.audit;
  const parts = [
    [pending.signatures_waiting.length, 'signature waiting', 'signatures waiting'],
    [(pending.exchange_open ?? []).length, 'exchange item open', 'exchange items open'],
    [(pending.own_open ?? []).length, 'own request open', 'own requests open'],
    [pending.sprints.length, 'sprint with open tasks', 'sprints with open tasks'],
  ] as const;
  const shown = parts.filter(([n]) => n > 0).map(([n, one, many]) => `${n} ${n === 1 ? one : many}`);
  return shown.length ? shown.join(' · ') : 'nothing pending';
}

function auditProblem(kind: 'not-configured' | 'unreadable' | 'failed'): string {
  switch (kind) {
    case 'not-configured': return 'steward audit progress: not set up (no steward.toml it accepts)';
    case 'unreadable': return 'steward audit progress gave no readable answer; see the log';
    case 'failed': return 'steward audit progress did not finish; see the log';
  }
}

// ── The handoff, as a project hands it to the views ────────────────────────────────────────────────────────────

export type HandoffInfo =
  | { readonly kind: 'found'; readonly path: string; readonly text: string }
  | { readonly kind: 'missing'; readonly path: string }
  | { readonly kind: 'unreadable'; readonly reason: string };

export interface TodayInput {
  readonly root: string;
  readonly name: string;
  readonly trusted: boolean;
  readonly audit?: AuditState;
  readonly timeline?: TimelineState;
  readonly handoff?: HandoffInfo;
  readonly exchangeRead?: (id: string) => boolean;
  readonly notifications?: NotificationsState;
  readonly readNotifications?: ReadState;
  // E04: `steward next --format json`, when the CLI offers it; Today's full form.
  readonly next?: FullRead<NextDocument>;
}

// ── P1 Today, full form: steward next (E04) ────────────────────────────────────────────────────────────────

export const NEXT_SOURCE = 'steward next';
export const NEXT_NOTE = 'From steward next: where you left off, what changed since the last handoff, the next milestone ' +
  'and what blocks it, what waits on you and on your agents, and what needs tidying. Each row names its next step (the ' +
  'CLI command), and every list is newest first.';

const KIND_WORDS: Readonly<Record<string, string>> = Object.freeze({
  signature: 'signature', decision: 'decision', exchange: 'exchange item', task_waiting: 'task waits for an order',
  task_failed: 'task failed', task_done: 'task done', task_running: 'task running', task_ordered: 'task ordered',
  task_review: 'task in review', task_limited: 'task paused by usage limit',
});
const SINCE_KIND_WORDS: Readonly<Record<string, string>> = Object.freeze({
  commit: 'commit', decision: 'decision', exchange: 'exchange item', sprint: 'sprint event', release: 'release',
});
const TIDY_WORDS: Readonly<Record<string, string>> = Object.freeze({
  stale_task: 'stale tasks', contradiction: 'contradicting statuses', stale_page: 'stale pages',
  exchange: 'exchange items to close', leftover: 'leftovers', memory: 'memory to review',
});
const KIND_ICONS: Readonly<Record<string, string>> = Object.freeze({
  signature: 'edit', decision: 'law', exchange: 'mail', task_waiting: 'debug-pause', task_failed: 'error',
  task_done: 'pass', task_running: 'sync', task_ordered: 'arrow-right', task_review: 'eye', task_limited: 'clock',
});
const SINCE_KIND_ICONS: Readonly<Record<string, string>> = Object.freeze({
  commit: 'git-commit', decision: 'law', exchange: 'mail', sprint: 'rocket', release: 'tag',
});

// Newest first: by the entry's time, then its ID, highest first; an entry without a time last.
export function entriesNewestFirst(entries: readonly NextEntry[]): NextEntry[] {
  return newestFirst(entries, (entry) => entry.time, (entry) => entry.id);
}

// Newest first: changes since the last session handoff, by time, then ID, highest first.
export function sinceNewestFirst(entries: readonly SinceEntry[]): SinceEntry[] {
  return newestFirst(entries, (entry) => entry.time, (entry) => entry.id);
}

function entryNode(entry: NextEntry, id: string, root: string): ViewNode {
  const kind = KIND_WORDS[entry.kind] ?? entry.kind;
  return {
    id, kind: 'today-item', label: entry.title, description: [kind, entry.time?.slice(0, 10)].filter(Boolean).join(' · '),
    tooltip: [`${entry.title} (${kind})`, `From ${entry.source}${entry.time ? `, ${entry.time}` : ''}.`, `Next step: ${entry.command}`].join('\n'),
    icon: { codicon: KIND_ICONS[entry.kind] ?? 'circle-small', tone: entry.kind === 'task_failed' ? 'failed' : entry.kind === 'signature' ? 'warning' : undefined },
    code: entry.id, root,
  };
}

function sinceNode(entry: SinceEntry, id: string, root: string): ViewNode {
  const kind = SINCE_KIND_WORDS[entry.kind] ?? entry.kind;
  const idPart = entry.id && entry.id !== entry.title && entry.kind !== 'decision' && !entry.title.includes(entry.id)
    ? entry.id : undefined;
  const where = entry.line !== null ? `${entry.source}:${entry.line}` : entry.source;
  // A commit names `git` and a release its tag (`refs/tags/…`); the other kinds name a file of the project.
  const isFile = Boolean(entry.source) && entry.source !== 'git' && !entry.source.startsWith('refs/');
  return {
    id, kind: 'today-item', label: entry.title,
    description: [kind, idPart, entry.time?.slice(0, 10)].filter(Boolean).join(' · '),
    tooltip: [
      `${entry.title} (${kind})`,
      `From ${where}${entry.time ? `, ${entry.time}` : ''} (${NEXT_SOURCE}).`,
      isFile ? 'Click to open the source file.' : `ID: ${entry.id}`,
    ].join('\n'),
    icon: { codicon: SINCE_KIND_ICONS[entry.kind] ?? 'history' },
    command: isFile ? 'openFile' : undefined,
    path: isFile ? `${root}/${entry.source}` : undefined,
    anchor: isFile && entry.line !== null && entry.line >= 1 ? { path: entry.source, line: entry.line } : undefined,
    source: NEXT_SOURCE,
    next: isFile ? `Open ${where} to review this change.` : `Review ${kind} ${entry.id} in the git history.`,
    code: entry.id, root,
  };
}

function nextNodes(input: TodayInput, next: NextDocument, prefix: string): ViewNode[] {
  const nodes: ViewNode[] = [];
  const resume = next.resume;
  nodes.push({
    id: `${prefix}/resume`, kind: 'today-resume', label: 'Resume',
    description: resume
      ? `${resume.path}${resume.age_days === null ? '' : ` · ${resume.age_days.toFixed(1)} days old`}${resume.committed ? '' : ' · not committed'}`
      : 'no handoff yet · steward session close writes it',
    tooltip: resume
      ? [`The last session handoff, ${resume.path} (from ${NEXT_SOURCE}).`, ...resume.next.map((line) => `Next: ${line}`),
        ...resume.open_decisions.map((line) => `Open: ${line}`), `Next step: ${resume.command}`].join('\n')
      : 'No session handoff yet. steward session close writes one.',
    icon: { codicon: 'history' }, command: 'resume', root: input.root, expanded: false,
    children: resume ? [
      ...resume.next.map((line, i): ViewNode => ({ id: `${prefix}/resume/next/${i}`, kind: 'today-item', label: line, description: 'next' })),
      ...resume.open_decisions.map((line, i): ViewNode => ({ id: `${prefix}/resume/open/${i}`, kind: 'today-item', label: line, description: 'open decision' })),
    ] : undefined,
  });
  if (next.since !== undefined) {
    const since = sinceNewestFirst(next.since);
    nodes.push({
      id: `${prefix}/since`, kind: 'today-section', label: `Since then (${since.length})`,
      description: since.length ? 'newest first' : resume ? 'nothing since the last handoff' : 'no handoff yet',
      tooltip: `Changes since the last session handoff (from ${NEXT_SOURCE}, newest first): commits, decisions, ` +
        'exchange items received, sprint events and releases.',
      icon: { codicon: 'history' },
      expanded: since.length > 0,
      children: since.map((entry, i) => sinceNode(entry, `${prefix}/since/${i}`, input.root)),
    });
  }
  const milestone = next.milestone;
  nodes.push({
    id: `${prefix}/milestone`, kind: 'today-milestone', label: 'Next milestone',
    description: milestone ? `${milestone.id} · ${daysText(milestone.days_left)} · ${milestone.state.toUpperCase()}` : 'none without an outcome',
    tooltip: milestone
      ? [`${milestone.id}: ${milestone.title} (${milestone.kind}), due ${milestone.due}`, `State: ${milestone.state} · open work: ${milestone.open_work}`,
        `Blockers: ${milestone.blockers.length}`, `From ${NEXT_SOURCE}. Next step: ${milestone.command}`].join('\n')
      : `Every milestone has an outcome, or there are none (from ${NEXT_SOURCE}).`,
    icon: { codicon: 'watch' }, command: 'showTimeline', root: input.root, expanded: Boolean(milestone?.blockers.length),
    children: milestone?.blockers.length ? highestFirst(milestone.blockers, (b) => b.id).map((blocker, i): ViewNode => ({
      id: `${prefix}/milestone/blocker/${i}`, kind: 'today-item', label: blocker.id, description: `${blocker.kind} · blocks it`,
      tooltip: `Next step: ${blocker.command}`, icon: { codicon: 'circle-slash', tone: 'warning' }, code: blocker.id, root: input.root,
    })) : undefined,
  });
  const section = (key: 'human' | 'agents', label: string, entries: readonly NextEntry[], icon: string): ViewNode => ({
    id: `${prefix}/${key}`, kind: 'today-section', label: `${label} (${entries.length})`,
    description: entries.length ? 'newest first' : 'nothing',
    tooltip: `From ${NEXT_SOURCE}, newest first.`, icon: { codicon: icon, tone: key === 'human' && entries.length ? 'warning' : undefined },
    expanded: entries.length > 0,
    children: entriesNewestFirst(entries).map((entry, i) => entryNode(entry, `${prefix}/${key}/${i}`, input.root)),
  });
  nodes.push(section('human', 'Waiting on you', next.waiting_on_human, 'person'));
  nodes.push(section('agents', 'Waiting on agents', next.waiting_on_agents, 'robot'));
  const counts = Object.entries(next.tidy.counts).filter(([, n]) => n > 0);
  nodes.push({
    id: `${prefix}/tidy`, kind: 'today-section', label: `Needs tidying (${next.tidy.total})`,
    description: next.tidy.total ? `see ${next.tidy.command}` : 'nothing',
    tooltip: `From ${NEXT_SOURCE}. Next step: ${next.tidy.command} lists each item; agents name stale items and ask before archiving.`,
    icon: { codicon: 'trash' }, expanded: false,
    children: counts.map(([key, n]): ViewNode => ({ id: `${prefix}/tidy/${key}`, kind: 'today-item', label: `${n} ${TIDY_WORDS[key] ?? key}` })),
  });
  nodes.push(...next.notes.map((note, i): ViewNode => ({ id: `${prefix}/note/${i}`, kind: 'today-note', label: note,
    description: NEXT_SOURCE, icon: { codicon: 'info' } })));
  return nodes;
}

// "2 waiting on you · 1 on agents": one project's row in the full form.
export function nextSummary(next: NextDocument): string {
  const parts = [[next.waiting_on_human.length, 'waiting on you'], [next.waiting_on_agents.length, 'on agents']] as const;
  const shown = parts.filter(([n]) => n > 0).map(([n, words]) => `${n} ${words}`);
  return shown.length ? shown.join(' · ') : 'nothing waiting';
}

// ── P1 Today: the tree ────────────────────────────────────────────────────────────────────────────────────────

function milestoneLine(timeline: TimelineState | undefined): { description: string; tooltip: string } {
  const source = SOURCES.timeline;
  if (!timeline || timeline.kind === 'loading') return { description: `not read yet · ${source}`, tooltip: source };
  switch (timeline.kind) {
    case 'none': return { description: `no milestones · ${source}`, tooltip: 'development/milestones.toml has no milestones, or there is no such file.' };
    case 'not-configured': return { description: `not set up · ${source}`, tooltip: source };
    case 'invalid': return { description: `milestones file invalid · ${source}`, tooltip: 'steward timeline exited 65; see the log.' };
    case 'unreadable':
    case 'failed': return { description: `unreadable · ${source}`, tooltip: 'steward timeline gave no readable answer; see the log.' };
    case 'ready': break;
  }
  const next = nextMilestone(timeline.rows);
  if (!next) return { description: `every milestone has an outcome · ${source}`, tooltip: source };
  return {
    description: `${next.id} · ${daysText(next.days_left)} · ${next.state.toUpperCase()} · ${source}`,
    tooltip: [`${next.id}: ${next.title} (${next.kind}), due ${next.due}`, `State: ${next.state} · open work: ${next.open_work}`,
      ...progressLines(next), `From ${source}.`].join('\n'),
  };
}

// E03: Notifications sit at the top of each project's part of Today, above the CLI next steps.
function notificationsTop(input: TodayInput, prefix: string): ViewNode[] {
  return input.notifications !== undefined
    ? [notificationsSectionNode({
      root: input.root, name: input.name, state: input.notifications, read: input.readNotifications ?? {},
    }, prefix)]
    : [];
}

function projectNodes(input: TodayInput, prefix: string): ViewNode[] {
  if (input.next?.kind === 'ready') return [...notificationsTop(input, prefix), ...nextNodes(input, input.next.doc, prefix)];
  const kind = input.next?.kind ?? 'none';
  return [...notificationsTop(input, prefix), {
    id: `${prefix}/next`, kind: 'today-note', label: fullProblem(kind, NEXT_SOURCE),
    command: 'showLog', root: input.root,
  }];
}

// One project: its parts at the top level. Several: one block per project, in `orderProjects` order, never mixed.
// The first row names the sources, and why projects are in this order.
export function todayNodes(inputs: readonly TodayInput[]): ViewNode[] {
  const trusted = inputs.filter((input) => input.trusted);
  if (!trusted.length) return [];
  const several = trusted.length > 1;
  const note: ViewNode = {
    id: 'today/source', kind: 'today-note', label: 'Sources', description: NEXT_SOURCE,
    tooltip: several ? `${NEXT_NOTE}\n\n${NEXT_ORDER_NOTE}` : NEXT_NOTE, icon: { codicon: 'info', tone: 'info' },
  };
  if (!several) return [note, ...projectNodes(trusted[0], `today/${trusted[0].root}`)];
  return [note, ...orderProjects(trusted, (input) => input.audit, (input) => input.next).map((input): ViewNode => ({
    id: `today/${input.root}`, kind: 'today-project', label: input.name,
    description: input.next?.kind === 'ready' ? nextSummary(input.next.doc) : pendingSummary(input.audit),
    tooltip: input.root, icon: { codicon: 'folder' }, expanded: true, root: input.root,
    children: projectNodes(input, `today/${input.root}`),
  }))];
}

// ── P2 Where am I?: the page ─────────────────────────────────────────────────────────────────────────────────

export interface WhereAmIInput extends TodayInput {
  // The gate whose line is shown (bioSteward.gate) and the last full report, if any.
  readonly gate: string;
  readonly report?: LoadedReport;
  // When the extension last saw this project open (ISO time), and now.
  readonly lastSeen?: string;
  readonly now: Date;
}

export interface PageOptions {
  // At most this many handoff lines (the agent brief); the page shows them all.
  readonly handoffLines?: number;
  readonly brief?: boolean;
}

const quote = (text: string) => text.split(/\r?\n/).map((line) => (line ? `> ${line}` : '>')).join('\n');
const or = (value: string | null | undefined, none: string) => (value === null || value === undefined || value === '' ? none : value);

export const BRIEF_HANDOFF_LINES = 40;

export function whereAmIText(input: WhereAmIInput, options: PageOptions = {}): string {
  const out: string[] = [];
  const section = (title: string, source: string, lines: readonly string[]) => {
    out.push('', `## ${title} · from ${source}`, '', ...lines);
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
    ? 'steward audit progress was not read.' : audit.kind === 'ready' ? '' : `${auditProblem(audit.kind)}.`];

  const where = ready?.where;
  section('Where it stands', SOURCES.audit, ready ? [
    `- branch ${or(where?.branch, 'unknown')} · project version ${or(where?.project_version, 'none')} · ` +
      `latest tag ${or(where?.latest_tag, 'none')} · toolkit ${or(where?.toolkit_version, 'unknown')}`,
    `- known issues listed for this version: ${where?.known_issues?.length ?? 0}`,
  ] : auditMissing);

  section('Gate', SOURCES.report, gateLines(input));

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
    section('You left off', SOURCES.handoff, [`No handoff yet (${handoff.path}). \`steward session close\` writes it.`]);
  } else {
    section('You left off', SOURCES.handoff, [`The handoff could not be read: ${handoff.reason}.`]);
  }

  const milestone = milestoneLine(input.timeline);
  const target = input.timeline?.kind === 'ready' ? nextMilestone(input.timeline.rows) : undefined;
  section('Next target', SOURCES.timeline, target
    ? [`- ${target.id}: ${target.title} (${target.kind}) · due ${target.due} · ${daysText(target.days_left)} · ${target.state.toUpperCase()}`,
      ...progressLines(target).map((line) => `  - ${line}`)]
    : [milestone.description.replace(` · ${SOURCES.timeline}`, '')]);

  if (next) {
    if (next.since !== undefined) {
      const sinceLines = next.since.length
        ? sinceNewestFirst(next.since).map((entry) => {
          const where = entry.line !== null ? `${entry.source}:${entry.line}` : entry.source;
          return `- ${entry.title} (${SINCE_KIND_WORDS[entry.kind] ?? entry.kind}${entry.time ? `, ${entry.time}` : ''}; ${where})`;
        })
        : ['- nothing since the last handoff'];
      section('Since then', NEXT_SOURCE, sinceLines);
    }
    const entryLines = (entries: readonly NextEntry[]) => entries.length
      ? entriesNewestFirst(entries).map((e) => `- ${e.title} (${KIND_WORDS[e.kind] ?? e.kind}${e.time ? `, ${e.time}` : ''}): \`${e.command}\``)
      : ['- nothing'];
    section('Waiting on you', NEXT_SOURCE, entryLines(next.waiting_on_human));
    section('Waiting on agents', NEXT_SOURCE, entryLines(next.waiting_on_agents));
    const counts = Object.entries(next.tidy.counts).filter(([, n]) => n > 0);
    section('Needs tidying', NEXT_SOURCE, counts.length
      ? [...counts.map(([key, n]) => `- ${n} ${TIDY_WORDS[key] ?? key}`), `- next step: \`${next.tidy.command}\``]
      : ['- nothing']);
    if (next.notes.length) section('Notes', NEXT_SOURCE, next.notes.map((note) => `- ${note}`));
  } else {
    section('Next steps', NEXT_SOURCE, [fullProblem(input.next && input.next.kind !== 'ready' ? input.next.kind : 'none', NEXT_SOURCE)]);
  }
  if (options.brief) {
    out.push('', 'Read-only orientation from Bio-STEWARD for VS Code. Run `steward check --summary` for the current verdict.');
  } else {
    out.push('', 'Next: **Bio-STEWARD: Resume** opens the handoff; **Bio-STEWARD: Copy as Agent Brief** copies this page ' +
      `for a new agent session (the handoff cut to ${BRIEF_HANDOFF_LINES} lines).`);
  }
  return `${out.join('\n')}\n`;
}

function gateLines(input: WhereAmIInput): string[] {
  const loaded = input.report;
  if (!loaded) return ['No check report in this session. Run **Bio-STEWARD: Run Check**.'];
  const gate = loaded.report.verdict.gates.find((g) => g.name === input.gate);
  if (!gate) return [`The report has no gate named ${input.gate} (freshness ${loaded.freshness}).`];
  const badge = gateBadge(gate, loaded.partial);
  return [`- ${gate.name}: ${badge.glyph} ${badge.text} · ${gate.blocking.length} blocking of ${gate.required_count} required · ` +
    `report ${loaded.freshness}`];
}

// ── P2: shown once on reopening ──────────────────────────────────────────────────────────────────────────────

export interface ReopenSettings {
  readonly showOnReopen: boolean;
  readonly afterDays: number;
}

// Shown once when a project is opened again after more than `afterDays` days. A first open (nothing recorded) is
// not a reopening; a time in the future or an unreadable one shows nothing.
export function reopenDue(lastSeen: string | undefined, now: Date, settings: ReopenSettings): boolean {
  if (!settings.showOnReopen || lastSeen === undefined) return false;
  const seen = Date.parse(lastSeen);
  if (!Number.isFinite(seen)) return false;
  const days = Number.isFinite(settings.afterDays) && settings.afterDays >= 1 ? settings.afterDays : 1;
  return now.getTime() - seen > days * 86_400_000;
}
