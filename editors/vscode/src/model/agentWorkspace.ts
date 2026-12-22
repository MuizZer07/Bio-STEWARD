import type { MeteredTask } from './tokens';
import { sprintTarget } from './sprintSummary';
// The Agents group's history panels (RELEASE_v0.27.0_SPEC B01): Handoffs, Sprint History and Token Trends.
// Each reads one CLI document and shows it; every number and state is the CLI's. Pure: no `vscode` import.
//
// - Handoffs: `steward session history --format json` (steward.handoffs/0.1). E02 (CLI 1.0): an older handoff opens
//   as committed, read-only, through its `show_argv` (`steward session history --show COMMIT`).
// - Sprint History: `steward sprint list --format json` (steward.sprints/0.1); E02: a closed sprint says so.
// - Token Trends: `steward tokens trend --by sprint|agent|day --format json` (steward.tokens_trend/0.1), and the
//   chart the same command draws with `--format svg`; E02: with the machine's log settings, as Tokens passes them.
//   T8 (CLI 1.3): also by week, month, model and session, and two headline rows from the document's `headline`.
import Ajv from 'ajv';
import { TOKENS_TREND_BY } from '../cli/commands';
import { parseJson } from '../cli/output';
import { fullProblem, type FullRead } from './full';
import { newestFirst, whenMs } from './order';
import type { ChartImage } from './researchMap';
import type { ViewNode } from './views';

export const HANDOFFS_SOURCE = 'steward session history --format json';
export const SPRINT_HISTORY_SOURCE = 'steward sprint list --format json';
export const TREND_GROUPINGS = TOKENS_TREND_BY;
export type TrendGrouping = typeof TREND_GROUPINGS[number];
// The groupings every supported CLI has; week, month, model and session need CLI 1.3 (T5), which the feature
// detection reports as `tokensTrendPeriods`.
export const BASIC_TREND_GROUPINGS: readonly TrendGrouping[] = ['sprint', 'agent', 'day'];

// T8: the groupings to offer, given whether the CLI has the 1.3 ones.
export function trendGroupings(periods: boolean): readonly TrendGrouping[] {
  return periods ? TREND_GROUPINGS : BASIC_TREND_GROUPINGS;
}

// T8: the panel groups every open project the same way, so the 1.3 groupings are offered only when each project's
// CLI has them.
export function projectsOfferTrendPeriods(projects: readonly { readonly offersTrendPeriods: boolean }[]): boolean {
  return projects.length > 0 && projects.every((project) => project.offersTrendPeriods);
}

// T8: a requested grouping, when it is one this CLI offers; otherwise undefined.
export function offeredGrouping(by: unknown, periods: boolean): TrendGrouping | undefined {
  return trendGroupings(periods).find((choice) => choice === by);
}
export const trendSource = (by: TrendGrouping, format: 'json' | 'svg' = 'json') =>
  `steward tokens trend --by ${by} --format ${format}`;

// ── Documents ───────────────────────────────────────────────────────────────────────────────────────────────────

interface AddedRecords {
  readonly count: number;
  readonly paths: readonly string[];
}

export interface Handoff {
  readonly commit: string | null;
  readonly date: string | null;
  readonly path: string;
  readonly state: readonly string[];
  readonly tests: string | null;
  readonly next_steps: readonly string[];
  readonly open_decisions: readonly string[];
  readonly open_items: readonly string[];
  readonly working_agreements: readonly string[];
  readonly read_first: readonly string[];
  readonly signature: string | null;
  readonly since_previous: { readonly commits: number; readonly tasks: AddedRecords; readonly decisions: AddedRecords } | null;
  // CLI 1.0 (optional; with a commit only): the argv that prints this handoff as committed.
  readonly show_argv?: readonly string[];
}

export interface HandoffsDocument {
  readonly path: string;
  readonly note: string | null;
  readonly handoffs: readonly Handoff[];
}

export interface SprintSummary {
  readonly id: string;
  readonly path: string;
  readonly window: { readonly start: string; readonly end: string };
  readonly dispatch: string;
  readonly max_parallel: number;
  readonly task_count: number;
  readonly state_counts: Readonly<Record<string, number>>;
  readonly agents: readonly { readonly agent: string; readonly tasks: number }[];
  readonly merged: number;
  readonly accepted: number;
  readonly reworked: number;
  readonly report: string | null;
  readonly started: string | null;
  readonly finished: string | null;
  readonly elapsed_seconds: number | null;
  // CLI 1.0 (optional; only for a closed sprint): when, and whether `sprint close` recorded it or a stop with every
  // task done or skipped.
  readonly closed?: { readonly time: string | null; readonly via: 'close' | 'stop' };
}

export interface SprintsDocument {
  readonly sprints: readonly SprintSummary[];
}

export const TREND_FIELDS = ['input', 'output', 'cache_read', 'cache_write', 'reasoning'] as const;
type TrendField = typeof TREND_FIELDS[number];

interface TrendCounts {
  readonly tokens: number | null;
  readonly input: number | null;
  readonly output: number | null;
  readonly cache_read: number | null;
  readonly cache_write: number | null;
  readonly reasoning: number | null;
  readonly records: number;
  readonly unknown_records: number;
  readonly tasks: number;
  readonly unavailable: readonly { readonly field: TrendField; readonly records: number; readonly reason: string }[];
}

export interface TrendGroup extends TrendCounts {
  readonly key: string | null;
  readonly label: string;
  readonly first: string;
  readonly last: string;
  readonly status: 'available' | 'partial' | 'unavailable';
  readonly issues: readonly string[];
}

// T8 (CLI 1.3): the two numbers above the chart. By day, week or month they are the newest period's (`period` is its
// key) with the period before; otherwise they cover all usage (`period` is "all"). `change` is a fraction (0.25 is a
// quarter more tokens per accepted task); `cache_share` runs from 0 to 1. Null where the logs do not record it.
export interface TrendHeadline {
  readonly period: string;
  readonly tokens_per_accepted_task: number | null;
  readonly previous: number | null;
  readonly change: number | null;
  readonly cache_share: number | null;
  readonly reason: string | null;
}

export interface TokensTrendDocument {
  readonly by: TrendGrouping;
  // Absent from a CLI older than 1.3.
  readonly headline?: TrendHeadline | null;
  readonly reason: string | null;
  readonly groups: readonly TrendGroup[];
  readonly totals: TrendCounts;
  readonly tasks_without_usage: readonly { readonly task: string; readonly issues: readonly string[] }[];
  readonly issues: readonly string[];
}

const ajv = new Ajv({ ownProperties: true });
const text = { type: 'string', maxLength: 4000 };
const nullableText = { type: ['string', 'null'], maxLength: 4000 };
const texts = { type: 'array', maxItems: 2000, items: text };
const count = { type: 'integer', minimum: 0 };
const nullableCount = { type: ['integer', 'null'], minimum: 0 };
const list = (items: object, maxItems = 5000) => ({ type: 'array', maxItems, items });
const object = (required: readonly string[], properties: object) => ({ type: 'object', required, properties });
const added = object(['count', 'paths'], { count, paths: texts });

const validateHandoffs = ajv.compile<HandoffsDocument>(object(['schema', 'path', 'note', 'handoffs'], {
  schema: { const: 'steward.handoffs/0.1' }, path: text, note: nullableText,
  handoffs: list(object(
    ['commit', 'date', 'path', 'state', 'tests', 'next_steps', 'open_decisions', 'open_items', 'working_agreements',
      'read_first', 'signature', 'since_previous'],
    {
      commit: { type: ['string', 'null'], pattern: '^[0-9a-f]{7,64}$' }, date: nullableText, path: text, state: texts,
      tests: nullableText, next_steps: texts, open_decisions: texts, open_items: texts, working_agreements: texts,
      read_first: texts, signature: nullableText,
      since_previous: { anyOf: [{ type: 'null' }, object(['commits', 'tasks', 'decisions'], { commits: count, tasks: added, decisions: added })] },
      show_argv: { type: 'array', minItems: 1, maxItems: 16, items: text },
    })),
}));

const validateSprints = ajv.compile<SprintsDocument>(object(['schema', 'sprints'], {
  schema: { const: 'steward.sprints/0.1' },
  sprints: list(object(
    ['id', 'path', 'window', 'dispatch', 'max_parallel', 'task_count', 'state_counts', 'agents', 'merged', 'accepted',
      'reworked', 'report', 'started', 'finished', 'elapsed_seconds'],
    {
      id: text, path: text, window: object(['start', 'end'], { start: text, end: text }), dispatch: text,
      max_parallel: count, task_count: count, state_counts: { type: 'object', additionalProperties: count },
      agents: list(object(['agent', 'tasks'], { agent: text, tasks: count })), merged: count, accepted: count,
      reworked: count, report: nullableText, started: nullableText, finished: nullableText,
      elapsed_seconds: { type: ['number', 'null'], minimum: 0 },
      closed: object(['time', 'via'], { time: nullableText, via: { enum: ['close', 'stop'] } }),
    })),
}));

const countsSchema = {
  tokens: nullableCount, input: nullableCount, output: nullableCount, cache_read: nullableCount,
  cache_write: nullableCount, reasoning: nullableCount, records: count, unknown_records: count, tasks: count,
  unavailable: list(object(['field', 'records', 'reason'], { field: { enum: TREND_FIELDS }, records: count, reason: text })),
};
const countsRequired = Object.keys(countsSchema);
const validateTrend = ajv.compile<TokensTrendDocument>(object(
  ['schema', 'project', 'by', 'reason', 'groups', 'totals', 'tasks_without_usage', 'sources', 'issues'], {
    schema: { const: 'steward.tokens_trend/0.1' }, project: text, by: { enum: TREND_GROUPINGS }, reason: nullableText,
    groups: list(object([...countsRequired, 'key', 'label', 'first', 'last', 'status', 'issues'], {
      ...countsSchema, key: nullableText, label: text, first: text, last: text,
      status: { enum: ['available', 'partial', 'unavailable'] }, issues: texts,
    })),
    totals: object(countsRequired, countsSchema),
    tasks_without_usage: list(object(['task', 'issues'], { task: text, issues: texts })),
    sources: { type: 'object' }, issues: texts,
    headline: { anyOf: [{ type: 'null' }, object(
      ['period', 'tokens_per_accepted_task', 'previous', 'change', 'cache_share', 'reason'], {
        period: text, tokens_per_accepted_task: nullableCount, previous: nullableCount,
        change: { type: ['number', 'null'] }, cache_share: { type: ['number', 'null'], minimum: 0, maximum: 1 },
        reason: nullableText,
      })] },
  }));

export function parseHandoffs(stdout: string): HandoffsDocument | undefined {
  const result = parseJson(stdout, validateHandoffs);
  return result.kind === 'valid' ? result.value : undefined;
}

export function parseSprints(stdout: string): SprintsDocument | undefined {
  const result = parseJson(stdout, validateSprints);
  return result.kind === 'valid' ? result.value : undefined;
}

export function parseTokensTrend(stdout: string): TokensTrendDocument | undefined {
  const result = parseJson(stdout, validateTrend);
  return result.kind === 'valid' ? result.value : undefined;
}

// ── Newest first (roadmap §2 item 9) ─────────────────────────────────────────────────────────────────────────────
// Each document already lists its entries newest first (its schema says so). The extension sorts again by the same
// key, so the panel's order holds whatever order a later CLI documents.

// Handoffs carry a day only. Two on one day keep the CLI's order (git's date order, newest commit first); undated
// ones (a current file never committed) come last.
export function handoffsNewestFirst(doc: HandoffsDocument): Handoff[] {
  return doc.handoffs.map((handoff, index) => ({ handoff, index, ms: whenMs(handoff.date) }))
    .sort((a, b) => a.ms === b.ms ? a.index - b.index : a.ms === undefined ? 1 : b.ms === undefined ? -1 : b.ms - a.ms)
    .map(({ handoff }) => handoff);
}
// Sprints by window start, then ID highest first; groups by their last usage record, then key highest first (as the
// schemas say).
export const sprintsNewestFirst = (doc: SprintsDocument) => newestFirst(doc.sprints, (sprint) => sprint.window.start, (sprint) => sprint.id);
export const groupsNewestFirst = (doc: TokensTrendDocument) => newestFirst(doc.groups, (group) => group.last, (group) => group.key ?? group.label);

// ── Wording ─────────────────────────────────────────────────────────────────────────────────────────────────────

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const number = (n: number) => n.toLocaleString('en-US');

// The CLI's elapsed seconds, written as hours and minutes.
export function elapsed(seconds: number | null): string | undefined {
  if (seconds === null) return undefined;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, '0')} min`;
}

const FIELD_LABELS: Readonly<Record<TrendField, string>> = {
  input: 'Input', output: 'Output', cache_read: 'Cache read', cache_write: 'Cache write', reasoning: 'Reasoning',
};

export function sinceLine(since: NonNullable<Handoff['since_previous']>): string {
  return [plural(since.commits, 'commit'), plural(since.tasks.count, 'task record'),
    plural(since.decisions.count, 'decision record')].join(' · ');
}

export function stateLine(counts: Readonly<Record<string, number>>): string {
  // The CLI's states, most first, then by name; the counts are the CLI's.
  return Object.entries(counts).sort(([a, m], [b, n]) => (n - m) || a.localeCompare(b))
    .map(([state, n]) => `${n} ${state}`).join(' · ');
}

// Every count of a trend group or the totals, unavailable ones named with the CLI's reason (never shown as zero).
export function countLines(counts: TrendCounts): string[] {
  const missing = new Map(counts.unavailable.map((entry) => [entry.field, entry.reason]));
  return [
    `Tokens: ${counts.tokens === null ? 'unavailable' : number(counts.tokens)}`,
    ...TREND_FIELDS.map((field) => {
      const value = counts[field];
      return `${FIELD_LABELS[field]}: ${value === null ? `unavailable (${missing.get(field) ?? 'not recorded'})` : number(value)}`;
    }),
    `Usage records: ${number(counts.records)}${counts.unknown_records ? ` · ${number(counts.unknown_records)} missing or incomplete` : ''}`,
    `Tasks with usage: ${number(counts.tasks)}`,
  ];
}

function countSummary(counts: TrendCounts): string {
  const parts = [counts.tokens === null ? 'tokens unavailable' : `${number(counts.tokens)} tokens`,
    plural(counts.tasks, 'task')];
  const missing = counts.unavailable.map((entry) => FIELD_LABELS[entry.field].toLowerCase());
  if (counts.tokens !== null && missing.length) parts.push(`${missing.join(', ')} unavailable`);
  if (counts.unknown_records) parts.push(`${number(counts.unknown_records)} unknown`);
  return parts.join(' · ');
}

// The details page text of a handoff (as `steward session history` parsed it).
export function handoffSummary(handoff: Handoff): string {
  const section = (title: string, items: readonly string[]) => items.length ? [`${title}:`, ...items.map((item) => `- ${item}`)] : [];
  const since = handoff.since_previous;
  return [
    `${handoff.path} · ${handoff.date ?? 'not committed'}${handoff.commit ? ` · commit ${handoff.commit.slice(0, 12)}` : ''}`,
    ...section('State', handoff.state),
    ...(handoff.tests ? [`Tests (as reported): ${handoff.tests}`] : []),
    ...section('Next steps', handoff.next_steps),
    ...section('Open decisions', handoff.open_decisions),
    ...section('Open items', handoff.open_items),
    ...section('Working agreements', handoff.working_agreements),
    ...section('Read first', handoff.read_first),
    ...(since ? [`Since the previous handoff: ${sinceLine(since)}`, ...section('Task records added', since.tasks.paths),
      ...section('Decision records added', since.decisions.paths)] : ['Since the previous handoff: this is the first one.']),
    ...(handoff.signature ? [`Signature: ${handoff.signature}`] : []),
  ].join('\n');
}

// E02: the command that prints an older handoff as committed: its `show_argv`, as the CLI gave it.
export function handoffShowCommand(handoff: Handoff): string | undefined {
  return handoff.commit && handoff.show_argv ? handoff.show_argv.join(' ') : undefined;
}

// E02: a closed sprint, in words (the time and how it was closed are the CLI's).
export function closedLine(closed: NonNullable<SprintSummary['closed']>): string {
  return `${closed.time ?? 'time not recorded'} · ${closed.via === 'close' ? 'closed manually'
    : 'stopped with every task done or skipped'}`;
}

export function sprintSummary(sprint: SprintSummary): string {
  const time = elapsed(sprint.elapsed_seconds);
  return [
    `${sprint.path} · window ${sprint.window.start} → ${sprint.window.end}`,
    `Dispatch: ${sprint.dispatch} · at most ${sprint.max_parallel} at once`,
    `Tasks: ${sprint.task_count}${Object.keys(sprint.state_counts).length ? ` (${stateLine(sprint.state_counts)})` : ''}`,
    `Agents: ${sprint.agents.length ? sprint.agents.map((a) => `${a.agent} ${plural(a.tasks, 'task')}`).join(', ') : 'none recorded'}`,
    `Merged ${sprint.merged} · accepted ${sprint.accepted} · reworked ${sprint.reworked}`,
    sprint.started ? `Ran ${sprint.started} → ${sprint.finished ?? '…'}${time ? ` (${time})` : ''}` : 'Not started: the ledger has no entry yet.',
    `Report: ${sprint.report ?? 'none written'}`,
    ...(sprint.closed ? [`Closed: ${closedLine(sprint.closed)}`] : []),
  ].join('\n');
}

// ── Tree nodes ─────────────────────────────────────────────────────────────────────────────────────────────────

interface ProjectInput<T> {
  readonly root: string;
  readonly name: string;
  readonly read?: FullRead<T>;
}


function perProject<I extends ProjectInput<unknown>>(inputs: readonly I[], key: string,
  body: (input: I, note: (label: string) => ViewNode) => ViewNode[]): ViewNode[] {
  return inputs.flatMap((input) => {
    const note = (label: string): ViewNode => ({ id: `${input.root}/${key}/note/${label}`, kind: 'agents-note', root: input.root, label });
    const children = body(input, note);
    return inputs.length === 1 ? children : [{
      id: `${input.root}/${key}`, kind: 'agents-project', label: input.name, root: input.root, children, expanded: true,
    }];
  });
}

const fileRow = (root: string, id: string, label: string, path: string, source: string, description?: string): ViewNode => ({
  id, kind: 'agents-file', root, label, description, tooltip: path, path, command: 'openFile', source,
});

const itemRows = (root: string, id: string, items: readonly string[]): ViewNode[] =>
  items.map((item, index) => ({ id: `${id}/${index}`, kind: 'agents-item', root, label: item, tooltip: item }));

export function handoffNodes(inputs: readonly ProjectInput<HandoffsDocument>[]): ViewNode[] {
  return perProject(inputs, 'handoffs', ({ root, read }, note) => {
        if (read?.kind !== 'ready') return [note(fullProblem(read?.kind ?? 'none', 'handoffs'))];
    const rows: ViewNode[] = [];
    if (read.doc.note) rows.push(note(read.doc.note));
    handoffsNewestFirst(read.doc).forEach((handoff, index) => {
      const id = JSON.stringify([root, 'handoff', handoff.commit, handoff.date, index]);
      const children: ViewNode[] = [];
      const group = (key: string, label: string, items: readonly string[]) => {
        if (items.length) {
          children.push({ id: `${id}/${key}`, kind: 'agents-group', root, label, description: String(items.length),
            children: itemRows(root, `${id}/${key}`, items), expanded: key === 'next' });
        }
      };
      group('next', 'Next steps', handoff.next_steps);
      group('decisions', 'Open decisions', handoff.open_decisions);
      group('items', 'Open items', handoff.open_items);
      const since = handoff.since_previous;
      if (since) {
        const paths = [...since.tasks.paths, ...since.decisions.paths];
        children.push({
          id: `${id}/since`, kind: 'agents-group', root, label: 'Since then', description: sinceLine(since),
          tooltip: 'Added between the handoff before this one and this one, as the CLI counted them.',
          children: paths.map((path, n) => fileRow(root, `${id}/since/${n}`, path, path, HANDOFFS_SOURCE)),
        });
      } else {
        children.push({ id: `${id}/since`, kind: 'agents-item', root, label: 'Since then', description: 'the first handoff' });
      }
      const current = index === 0;
      rows.push({
        id, kind: 'handoff', root, label: handoff.date ?? 'Not committed',
        description: [handoff.state[0], current ? 'current' : undefined].filter(Boolean).join(' · '),
        tooltip: [handoff.path, handoff.commit, handoffShowCommand(handoff)].filter(Boolean).join('\n'), details: handoffSummary(handoff), source: HANDOFFS_SOURCE,
        icon: { codicon: current ? 'history' : 'git-commit' }, children, expanded: current,
        // The newest handoff opens the current file (Markdown preview). An older one opens as committed, read-only,
        // through its show_argv (E02; the row's code is its commit); without one, its details page.
        ...(current ? { path: handoff.path, command: 'openFile' as const }
          : handoff.commit && handoff.show_argv ? { code: handoff.commit } : {}),
        next: current ? 'Open the handoff file to resume from it.'
          : handoffShowCommand(handoff) ? 'Open a read-only copy of this handoff.'
            : 'This handoff has no commit to read it from.',
      });
    });
    if (!read.doc.handoffs.length && !read.doc.note) rows.push(note('No handoffs recorded.'));
    return rows;
  });
}

export function sprintHistoryNodes(inputs: readonly ProjectInput<SprintsDocument>[]): ViewNode[] {
  return perProject(inputs, 'sprint-history', ({ root, read }, note) => {
        if (read?.kind !== 'ready') return [note(fullProblem(read?.kind ?? 'none', 'sprint history'))];
    const rows = sprintsNewestFirst(read.doc).map((sprint): ViewNode => {
      const id = JSON.stringify([root, 'sprint-history', sprint.id]);
      const time = elapsed(sprint.elapsed_seconds);
      const children: ViewNode[] = [
        { id: `${id}/states`, kind: 'agents-item', root, label: 'States',
          description: stateLine(sprint.state_counts) || 'no tasks' },
        { id: `${id}/agents`, kind: 'agents-group', root, label: 'Agents',
          description: sprint.agents.length ? String(sprint.agents.length) : 'none recorded',
          children: sprint.agents.map((agent) => ({ id: `${id}/agents/${agent.agent}`, kind: 'agents-item' as const, root,
            label: agent.agent, description: plural(agent.tasks, 'task') })) },
        { id: `${id}/outcome`, kind: 'agents-item', root, label: 'Outcome',
          description: `merged ${sprint.merged} · accepted ${sprint.accepted} · reworked ${sprint.reworked}` },
        { id: `${id}/ran`, kind: 'agents-group', root, label: 'Ran',
          description: sprint.started ? `${sprint.started} → ${sprint.finished ?? '…'}${time ? ` · ${time}` : ''}` : 'not started',
          children: [
            { id: `${id}/flight-start`, kind: 'agents-item', root, label: 'Flight track · Started',
              description: sprint.started ?? 'not recorded' },
            { id: `${id}/flight-finish`, kind: 'agents-item', root, label: 'Flight track · Finished',
              description: sprint.finished ?? 'not recorded' },
          ] },
        ...(sprint.closed ? [{ id: `${id}/closed`, kind: 'agents-item' as const, root, label: 'Closed',
          description: closedLine(sprint.closed), icon: { codicon: 'lock' } }] : []),
      ];
      const target = sprintTarget(sprint.id);
      if (sprint.closed?.via === 'close' && target) children.push({
        id: `${id}/report`, root, label: 'Report', kind: 'agents-item', sprintTarget: target,
      });
      children.push(fileRow(root, `${id}/file`, 'Open sprint plan', sprint.path, SPRINT_HISTORY_SOURCE, sprint.path));
      return {
        id, kind: 'sprint-history', root, label: sprint.id,
        description: [sprint.closed ? 'closed' : undefined, plural(sprint.task_count, 'task'), stateLine(sprint.state_counts), time]
          .filter(Boolean).join(' · '),
        tooltip: sprint.report ?? sprint.path, details: sprintSummary(sprint), source: SPRINT_HISTORY_SOURCE,
        icon: { codicon: sprint.closed ? 'lock' : sprint.report ? 'notebook' : 'history' },
        sprintTarget: target, code: sprint.id, children,
      };
    });
    if (!rows.length) rows.push(note('No sprints recorded.'));
    return rows;
  });
}

interface TrendInput extends ProjectInput<TokensTrendDocument> {
  readonly names?: ReadonlyMap<string, MeteredTask>;
  readonly by: TrendGrouping;
  readonly image?: FullRead<ChartImage>;
  // E02: the agent log files of the machine settings the read passed (0 or none: steward.toml [tokens]).
  readonly logs?: number;
}

// E02: where the trend's agent logs came from, as the extension passed them.
export function trendLogsLine(files: number | undefined): string {
  return files ? `Agent logs: ${plural(files, 'file')} from user settings`
    : 'Agent logs: from project configuration';
}

const GROUPING_LABELS: Readonly<Record<TrendGrouping, string>> = {
  sprint: 'By sprint', agent: 'By agent', day: 'By day', week: 'By week', month: 'By month', model: 'By model',
  session: 'By session',
};

// -- T8: the headline (CLI 1.3) --------------------------------------------------------------------------------
// Two plain sentences above the chart, from the document's `headline`: measured use only, never a saving. A figure
// the logs do not hold reads "not recorded", never zero.

const PERIOD_WORDS: Readonly<Partial<Record<TrendGrouping, string>>> = { day: 'day', week: 'week', month: 'month' };

// The CLI's reasons for a missing tokens-per-accepted-task figure, in plain words.
function noFigure(reason: string | null, period: string | undefined): string {
  if (reason?.startsWith('no task accepted by review')) {
    return period ? `No task accepted by review in the latest ${period}` : 'No task accepted by review yet';
  }
  if (reason === 'no usable token counts') return 'Tokens per accepted task: not recorded by these agents\' logs';
  if (!reason) return 'Tokens per accepted task: not recorded';
  return `Tokens per accepted task: ${reason}`;
}

const percent = (fraction: number) => `${Math.round(fraction * 100)}%`;

// "Tokens per accepted task, latest week: 300 — 80% more than the week before (167)"; by sprint, agent, model or
// session, "Tokens per accepted task: 234" (all usage).
export function headlineTaskLine(headline: TrendHeadline, by: TrendGrouping): string {
  const period = headline.period !== 'all' ? PERIOD_WORDS[by] : undefined;
  const value = headline.tokens_per_accepted_task;
  if (value === null) return noFigure(headline.reason, period);
  const first = `Tokens per accepted task${period ? `, latest ${period}` : ''}: ${number(value)}`;
  if (!period) return first;
  const before = `the ${period} before`;
  const { previous, change } = headline;
  if (previous === null) return `${first} — no figure for ${before}`;
  if (change === null) return `${first} — ${before}: ${number(previous)}`;
  const size = Math.round(Math.abs(change) * 100);
  const compared = size === 0 ? 'about the same as' : `${size}% ${change > 0 ? 'more' : 'fewer'} than`;
  return `${first} — ${compared} ${before} (${number(previous)})`;
}

// "Cache share: 50% of input read from cache", or "Cache share: not recorded by these agents' logs".
export function headlineCacheLine(headline: TrendHeadline): string {
  return headline.cache_share === null ? 'Cache share: not recorded by these agents\' logs'
    : `Cache share: ${percent(headline.cache_share)} of input read from cache`;
}

// The two headline rows; none when the CLI sent no headline (older than 1.3) or the trend has nothing to count.
// Each opens the trend chart, which draws the same headline above the bars.
export function headlineNodes(root: string, doc: TokensTrendDocument): ViewNode[] {
  const headline = doc.headline;
  if (!headline || !doc.groups.length) return [];
  const period = headline.period === 'all' ? undefined : headline.period;
  const source = trendSource(doc.by);
  const row = (key: string, label: string, codicon: string, tooltip: string): ViewNode => ({
    id: `${root}/token-trends/headline/${key}`, kind: 'trend-headline', root, label, description: period,
    tooltip: `${tooltip}${period ? ` Period: ${period}.` : ' Over all recorded usage.'} Opens the trend chart.`,
    icon: { codicon }, code: doc.by, source,
  });
  return [
    row('per-task', headlineTaskLine(headline, doc.by), 'tasklist',
      'Tokens the agents used, divided by the tasks accepted after review.'),
    row('cache', headlineCacheLine(headline), 'database',
      'Input tokens the agents read from the model\'s cache, as a share of all input tokens.'),
  ];
}

// Omit a trend with no measured groups or unmatched tasks. Keep diagnostic rows when a read failed.
export function visibleTrendRows(inputs: readonly TrendInput[]): ViewNode[] {
  return trendNodes(inputs.filter(({ read }) => read?.kind === 'failed' || read?.kind === 'unreadable' ||
    (read?.kind === 'ready' && (read.doc.groups.length > 0 || read.doc.tasks_without_usage.length > 0 || read.doc.issues.length > 0))));
}

export function trendSection(rows: readonly ViewNode[]): ViewNode[] {
  return rows.length ? [{ id: 'tokens/trend', kind: 'shell-section', label: 'Trend', children: rows }] : [];
}

export function trendNodes(inputs: readonly TrendInput[]): ViewNode[] {
  return perProject(inputs, 'token-trends', ({ root, read, by, image, logs, names }, note) => {
    // T8: the headline first, above the chart row, when the CLI sent one.
    const rows: ViewNode[] = read?.kind === 'ready' ? headlineNodes(root, read.doc) : [];
    rows.push({
      id: `${root}/token-trends/image`, kind: 'trend-image', root, label: 'Open Token Trend Chart',
      icon: { codicon: 'graph' }, code: by, source: trendSource(by, 'svg'),
      description: image?.kind === 'ready' ? GROUPING_LABELS[by] : fullProblem(image?.kind ?? 'none', 'the token trends chart'),
    }, {
      id: `${root}/token-trends/logs`, kind: 'agents-note', root, label: trendLogsLine(logs),
      icon: { codicon: 'file' }, source: trendSource(by),
      tooltip: logs ? 'User settings: bioSteward.tokens.*Logs.' : 'Project configuration: steward.toml [tokens].',
    });
    if (read?.kind !== 'ready') return [...rows, note(fullProblem(read?.kind ?? 'none', 'token trends'))];
    const doc = read.doc;
    const source = trendSource(doc.by);
    if (doc.reason) rows.push({ id: `${root}/token-trends/reason`, kind: 'agents-note', root, label: doc.reason,
      icon: { codicon: 'info', tone: 'info' }, source });
    const countRows = (id: string, counts: TrendCounts, issues: readonly string[] = []) => [
      ...countLines(counts).map((line, n) => ({ id: `${id}/count/${n}`, kind: 'agents-item' as const, root, label: line })),
      ...issues.map((issue, n) => ({ id: `${id}/issue/${n}`, kind: 'agents-item' as const, root, label: issue,
        icon: { codicon: 'warning', tone: 'warning' as const } })),
    ];
    rows.push({
      id: `${root}/token-trends/total`, kind: 'trend-total', root, label: 'Total', description: countSummary(doc.totals),
      details: countLines(doc.totals).join('\n'), source, icon: { codicon: 'symbol-numeric' },
      children: countRows(`${root}/token-trends/total`, doc.totals, doc.issues),
    });
    for (const group of groupsNewestFirst(doc)) {
      const id = JSON.stringify([root, 'token-trends', doc.by, group.key, group.label]);
      const tone = group.status === 'available' ? undefined : group.status === 'partial' ? 'warning' as const : 'disabled' as const;
      rows.push({
        id, kind: 'trend-group', root, label: group.label,
        description: `${countSummary(group)}${group.status === 'available' ? '' : ` · ${group.status}`}`,
        details: [`${group.first} → ${group.last} · ${group.status}`, ...countLines(group), ...group.issues].join('\n'),
        source, icon: { codicon: group.status === 'unavailable' ? 'circle-slash' : 'pulse', tone },
        children: countRows(id, group, group.issues),
      });
    }
    if (doc.tasks_without_usage.length) {
      const id = `${root}/token-trends/without-usage`;
      rows.push({
        id, kind: 'agents-group', root, label: 'Tasks without usage', description: String(doc.tasks_without_usage.length),
        tooltip: 'Tasks with a window and no usage record the CLI could match to it.',
        children: doc.tasks_without_usage.map((task, n) => ({
          id: `${id}/${n}`, kind: 'agents-item' as const, root, label: names?.get(task.task)?.title ?? (names ? 'Task window' : task.task),
          description: names ? [task.task, ...task.issues].join(' · ') : task.issues.join('; '),
        })),
      });
    }
    if (!doc.groups.length && !doc.reason) rows.push(note('No token use recorded.'));
    return rows;
  });
}

export const TREND_GROUPING_LABELS = GROUPING_LABELS;
