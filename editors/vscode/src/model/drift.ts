// P7 Milestones and Drift (RELEASE_vscode_0.2.0_SPEC §3; design v0.3 §4.2, §4.3): the timeline states.
//
// `steward timeline --format json` gives each milestone's state: "on track", "at risk", "late", "due (record its outcome)",
// "ready", or a recorded outcome ("met", "moved", "dropped"). Each row shows that state in the CLI's own words, never
// a computed drift. Open milestones are soonest due first, followed by milestones with an outcome, newest due first.
// Pure: no `vscode` import.
import type { TimelineDrift } from './full';
import { highestFirst, newestFirst, whenMs } from './order';
import { daysText, progressLines, type MilestoneRow, type TimelineState } from './timeline';
import { projectRelativePath } from './todayActions';
import type { Tone, ViewNode } from './views';

export const MILESTONES_FILE = 'development/milestones.toml';
// The CLI's own line for an empty timeline (milestones.render).
export const NO_MILESTONES = 'No milestones yet';

// The milestone picker keeps its existing newest-first order.
export function milestonesLatestFirst(rows: readonly MilestoneRow[]): MilestoneRow[] {
  return newestFirst(rows, (row) => row.due, (row) => row.id);
}

export function milestonesInPlanOrder(rows: readonly MilestoneRow[]): MilestoneRow[] {
  const ordered = milestonesLatestFirst(rows);
  return [...ordered.filter((row) => !row.outcome).sort((a, b) => (whenMs(a.due) ?? Infinity) - (whenMs(b.due) ?? Infinity)),
    ...ordered.filter((row) => row.outcome)];
}

// How a state looks. The word is always the CLI's; an unknown state is still shown, with no tone.
export function stateLook(state: string): { codicon: string; tone?: Tone } {
  if (state === 'late') return { codicon: 'error', tone: 'failed' };
  if (state === 'at risk') return { codicon: 'warning', tone: 'warning' };
  if (state.startsWith('due')) return { codicon: 'bell', tone: 'warning' };
  if (state === 'on track') return { codicon: 'arrow-right', tone: 'info' };
  if (state === 'ready' || state === 'met') return { codicon: 'pass', tone: 'passed' };
  if (state === 'moved' || state === 'dropped') return { codicon: 'circle-slash', tone: 'disabled' };
  return { codicon: 'milestone' };
}

export interface DriftInput {
  readonly root: string;
  readonly name: string;
  readonly timeline?: TimelineState;
}

function milestoneNode(root: string, row: MilestoneRow, prefix: string, index: number): ViewNode {
  const outcome = row.outcome
    ? [`Outcome: ${row.outcome.state}${row.outcome.on ? ` on ${row.outcome.on}` : ''} · ${row.outcome.decision}`]
    : [];
  return {
    id: `${prefix}/${index}/${row.id}`, kind: 'drift-milestone', label: row.title,
    description: `${row.state} · ${daysText(row.days_left)}`,
    tooltip: [
      `${row.id}: ${row.title} (${row.kind})`,
      `State: ${row.state} (steward timeline)`,
      `Due ${row.due} (${daysText(row.days_left)}) · internal deadline ${row.internal} · open work: ${row.open_work}`,
      ...outcome,
      ...progressLines(row),
      `Configuration in ${MILESTONES_FILE}.`,
    ].join('\n'),
    icon: stateLook(row.state), code: row.id, path: `${root}/${MILESTONES_FILE}`, root,
    next: row.outcome ? 'Open the milestone record to review its outcome.' : 'Show what blocks this milestone to review the remaining work.',
  };
}

const PROBLEMS: Readonly<Record<Exclude<TimelineState['kind'], 'ready'> | 'unread', string>> = Object.freeze({
  unread: 'not read yet',
  loading: 'Loading milestones…',
  none: NO_MILESTONES,
  'not-configured': 'This folder is not set up for Bio-STEWARD yet.',
  invalid: 'Milestones file has a format error',
  unreadable: 'Could not read milestones',
  failed: 'Could not finish loading milestones',
});

function projectNodes(input: DriftInput, prefix: string): ViewNode[] {
  const state = input.timeline;
  if (!state || state.kind !== 'ready') {
    const kind = state?.kind ?? 'unread';
    if (kind === 'none' || kind === 'unread' || kind === 'not-configured') return [];
    return [{
      id: `${prefix}/state`, kind: 'drift-note', label: PROBLEMS[kind],
      tooltip: kind === 'invalid' ? `Check ${MILESTONES_FILE}. steward timeline exited 65. Open the log for details.` : undefined,
      icon: kind === 'loading' ? { codicon: 'sync~spin' } : { codicon: 'warning', tone: 'warning' },
      root: input.root,
    }];
  }
  const groups = state.drift ? driftGroups(input.root, state.drift, prefix, state.rows) : [];
  const linked = new Set<ViewNode>();
  const rows = milestonesInPlanOrder(state.rows).map((row, index) => {
    const node = milestoneNode(input.root, row, prefix, index);
    const children = groups.flatMap((group) => group.children ?? []).filter((item) => item.nextItemId === row.id);
    children.forEach((item) => linked.add(item));
    return children.length ? { ...node, description: `${node.description} · ${children.length} drift`, children } : node;
  });
  const remaining = groups.flatMap((group) => {
    if (!group.children) return [group];
    const children = group.children.filter((item) => !linked.has(item));
    return children.length ? [{ ...group, label: group.label.replace(/\(\d+\)$/, `(${children.length})`), children }] : [];
  });
  return [...rows, ...(remaining.length ? [{ id: `${prefix}/remaining-drift`, kind: 'drift-group' as const, root: input.root,
    label: 'Drift', children: remaining }] : [])];
}

// ── P7 full form: the drift fields of steward timeline --format json (E04) ────────────────────────────────────

export const DRIFT_FULL_NOTE = 'Each milestone\'s state as `steward timeline --format json` gives it, in the CLI\'s ' +
  'own words, open milestones soonest due first; then its drift fields: moved dates, scope (tasks without a milestone, ' +
  'missing or dropped ones), order (a later milestone\'s work started before an earlier one), and plan changes without ' +
  'a recorded decision, newest first. Nothing is computed here.';

const SCOPE_WORDS: Readonly<Record<string, string>> = Object.freeze({
  unassigned_task: 'no milestone names it', missing_task: 'a milestone names a task that has no file',
  dropped_task: 'dropped from its milestone', unstarted_task: 'not started, its milestone is close',
  roadmap_without_task: 'on the roadmap, with no task',
});

function driftGroups(root: string, drift: TimelineDrift, prefix: string, rows: readonly MilestoneRow[]): ViewNode[] {
  const byId = new Map(rows.map((row) => [row.id, row]));
  const title = (id: string) => byId.get(id)?.title ?? id;
  const group = (key: string, label: string, tooltip: string, children: ViewNode[], warn = true): ViewNode => ({
    id: `${prefix}/drift/${key}`, kind: 'drift-group', label: `${label} (${children.length})`,
    description: children.length ? undefined : 'None', tooltip,
    icon: { codicon: children.length && warn ? 'warning' : 'pass', tone: children.length && warn ? 'warning' : undefined },
    expanded: children.length > 0 && children.length <= 5, root, children,
  });
  const moved = newestFirst(drift.date, (row) => row.current_due, (row) => row.id).map((row, i): ViewNode => ({
    id: `${prefix}/drift/date/${i}`, kind: 'drift-item', label: title(row.id), nextItemId: row.id, root,
    description: `${row.first_due ?? '?'} → ${row.current_due}${row.days === null ? '' : ` (${row.days >= 0 ? '+' : ''}${row.days} days)`}` +
      `${row.recorded_move ? '' : ' · no decision recorded'}`,
    details: `The due date moved from ${row.first_due ?? 'an unknown date'} to ${row.current_due}.`
      + (row.recorded_move ? '' : ' No decision was recorded.'),
    icon: { codicon: 'calendar', tone: row.recorded_move ? undefined : 'warning' },
  }));
  const scope = highestFirst(drift.scope, (row) => row.id).map((row, i): ViewNode => ({
    id: `${prefix}/drift/scope/${i}`, kind: 'drift-item', label: row.milestone ? `${title(row.milestone)} · ${row.id}` : row.id,
    root, nextItemId: row.milestone ?? undefined, path: projectRelativePath(row.path) ? `${root}/${row.path}` : undefined, line: row.line ?? undefined,
    description: `${SCOPE_WORDS[row.reason] ?? row.reason}${row.milestone ? ` · ${title(row.milestone)}` : ''}`,
    details: `The plan reports that ${row.id} ${SCOPE_WORDS[row.reason] ?? row.reason}.`,
    icon: { codicon: 'list-unordered' },
  }));
  const order = newestFirst(drift.order, ({ later }) => byId.get(later)?.due, ({ earlier }) => earlier).map((row, i): ViewNode => ({
    id: `${prefix}/drift/order/${i}`, kind: 'drift-item', label: `${title(row.later)} started before ${title(row.earlier)} finished`,
    nextItemId: row.later, root, contexts: ['order-drift'],
    description: `started: ${highestFirst(row.started_tasks, (id) => id).join(', ')}`,
    details: [`Work for ${title(row.later)} started while ${title(row.earlier)} was still open.`,
      ...highestFirst(row.started_tasks, (id) => id).map((id) => `Work started on ${id}.`)].join('\n'),
    icon: { codicon: 'arrow-swap' },
  }));
  const changes = newestFirst(drift.changes, (row) => row.time, (row) => row.id).filter((row) => row.decision === null)
    .map((row, i): ViewNode => ({
      id: `${prefix}/drift/changes/${i}`, kind: 'drift-item',
      label: `${typeof row.milestone_title === 'string' && row.kind === 'milestone' ? row.milestone_title : title(row.id)} changed`,
      nextItemId: row.kind === 'milestone' ? row.id : undefined, root,
      path: typeof row.path === 'string' && projectRelativePath(row.path) ? `${root}/${row.path}` : undefined,
      description: [row.due ? `${row.due.before} → ${row.due.after}` : undefined, row.time?.slice(0, 10)].filter(Boolean).join(' · '),
      details: [`The plan changed ${row.fields.join(', ')} without a recorded decision.`,
        ...(row.time ? [`The change was recorded on ${row.time.slice(0, 10)}.`] : []),
        ...(row.due ? [`The deadline changed from ${row.due.before} to ${row.due.after}.`] : []),
      ].join('\n'),
      icon: { codicon: 'git-commit', tone: 'warning' },
    }));
  return [
    group('date', 'Moved dates', 'Milestones whose due date moved, from the git history of the milestones file.', moved),
    group('scope', 'Scope', 'Tasks and roadmap items that sit outside the plan, or were dropped from it.', scope),
    group('order', 'Order', 'Later milestones whose work started before an earlier one was finished.', order),
    group('changes', 'Changes without a decision', 'Plan changes in the history with no recorded decision.', changes),
    ...(drift.history !== 'available' ? [{ id: `${prefix}/drift/history`, kind: 'drift-note' as const,
      label: `history ${drift.history}`, tooltip: 'The git history the drift is read from is not complete.',
      icon: { codicon: 'info' }, root }] : []),
    ...drift.notes.map((note, i): ViewNode => ({ id: `${prefix}/drift/note/${i}`, kind: 'drift-note', label: note,
      tooltip: 'Source: steward timeline', icon: { codicon: 'info' }, root })),
  ];
}

// "1 late · 1 on track · 1 met": each state the CLI gave, counted, in the order it first appears.
export function stateCounts(state: TimelineState | undefined): string {
  if (!state || state.kind !== 'ready') return state?.kind === 'none' ? 'no milestones' : PROBLEMS[state?.kind ?? 'unread'];
  const counts = new Map<string, number>();
  for (const row of state.rows) counts.set(row.state, (counts.get(row.state) ?? 0) + 1);
  return [...counts].map(([word, count]) => `${count} ${word}`).join(' · ');
}

// One block per project, omitting projects without milestones or drift.
export function driftNodes(inputs: readonly DriftInput[]): ViewNode[] {
  const milestones: ViewNode[] = [];
  const remaining: ViewNode[] = [];
  for (const input of inputs) {
    const rows = projectNodes(input, `drift/${input.root}`);
    const drift = rows.find((row) => row.id === `drift/${input.root}/remaining-drift`);
    const children = rows.filter((row) => row !== drift);
    const block = (id: string, items: readonly ViewNode[], description?: string): ViewNode => ({
      id, kind: 'drift-project', label: input.name, description,
      tooltip: input.root, icon: { codicon: 'folder' }, expanded: true, root: input.root, children: items,
    });
    if (children.length) milestones.push(...(inputs.length === 1 ? children
      : [block(`drift/${input.root}`, children, stateCounts(input.timeline))]));
    if (drift?.children?.length) remaining.push(...(inputs.length === 1 ? drift.children
      : [block(`drift/${input.root}/remaining-drift`, drift.children)]));
  }
  return [...milestones, ...(remaining.length ? [{ id: 'timeline/drift', kind: 'drift-group' as const,
    label: 'Drift', children: remaining }] : [])];
}

export function milestonesSection(rows: readonly ViewNode[]): ViewNode[] {
  return rows.length ? [{ id: 'timeline/milestones', kind: 'shell-section', label: 'Milestones', children: rows, expanded: true, tooltip: DRIFT_FULL_NOTE }] : [];
}
