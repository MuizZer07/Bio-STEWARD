import { fullProblem, type FullRead, type Plan, type PlansDocument } from './full';
import { highestFirst } from './order';
import type { ViewNode } from './views';

export const PLANS_SOURCE = 'steward plans --format json';

function progressLine(label: string, progress: { readonly error: string } | { readonly done: number; readonly total: number },
  unit: string): string {
  return 'error' in progress ? `${label}: ${progress.error}` : `${progress.done}/${progress.total} ${label} ${unit}`;
}

function progressLines(plan: Plan): string[] {
  if (plan.kind === 'release') return [plan.progress.tag ? `Tag ${plan.progress.tag}` : 'No tag recorded'];
  if (plan.kind === 'milestone') {
    const { gate, tasks, items, signatures } = plan.progress;
    return [
      ...(gate ? ['error' in gate ? `Gate: ${gate.error}` : `${gate.passed}/${gate.required} required rules passed`] : []),
      ...(tasks ? [progressLine('tasks', tasks, 'done')] : []),
      ...(items ? [progressLine('items', items, 'settled')] : []),
      ...(signatures ? [`${signatures.waiting.length} signature actions waiting`] : []),
    ];
  }
  return plan.progress ? [progressLine('tasks', plan.progress, 'done')] : [];
}

function driftLines(plan: Plan): string[] {
  if (!plan.drift) return ['Drift unavailable'];
  if (plan.kind === 'release') {
    return [plan.drift.changed_since_tag ? 'Drift: specification changed since the tag' : 'Specification unchanged since the tag'];
  }
  if (plan.kind === 'sprint') {
    const { unplanned_tasks, missing_tasks } = plan.drift;
    return [
      ...(unplanned_tasks.length ? [`Drift: unplanned tasks · ${unplanned_tasks.join(', ')}`] : []),
      ...(missing_tasks.length ? [`Drift: missing tasks · ${missing_tasks.join(', ')}`] : []),
    ];
  }
  const { date, scope, order, changes } = plan.drift;
  const dayChange = date && date.days !== null ? ` · ${date.days > 0 ? '+' : ''}${date.days} days` : '';
  return [
    ...(date ? [`Drift: ${date.moves} deadline changes${dayChange}${date.recorded_move ? ' · move recorded' : ''}`] : []),
    ...(scope.length ? [`Drift: ${scope.length} scope findings`] : []),
    ...(order.length ? [`Drift: ${order.length} order findings`] : []),
    ...(changes.length ? [`Drift: ${changes.length} changes`] : []),
  ];
}

export function planSummary(plan: Plan): readonly string[] {
  const progress = progressLines(plan);
  const drift = driftLines(plan);
  return [plan.state, ...(progress.length ? progress : ['No progress recorded']), ...(drift.length ? drift : ['No drift reported'])];
}

export function planTasks(plan: Plan): string {
  if (plan.kind === 'roadmap' || plan.kind === 'sprint') {
    const progress = plan.progress;
    if (progress) return [progressLine('tasks', progress, 'done'),
      ...progress.tasks.map(({ id, state }) => `${id} · ${state}`)].join('\n');
  } else if (plan.kind === 'milestone' && plan.progress.tasks) {
    const tasks = plan.progress.tasks;
    if ('error' in tasks) return tasks.error;
    const unknown = new Set(tasks.unknown);
    const ids = highestFirst([...new Set([...tasks.open, ...tasks.unknown])], (id) => id);
    return [progressLine('tasks', tasks, 'done'),
      ...ids.map((id) => `${id} · ${unknown.has(id) ? 'unknown' : 'open'}`)].join('\n');
  }
  return 'The CLI returned no task entries for this plan.';
}

export function planRowId(root: string, plan: Plan): string {
  return JSON.stringify([root, plan.kind, plan.id, plan.path, plan.line]);
}

interface PlansInput {
  readonly root: string;
  readonly name: string;
  readonly supported: boolean;
  readonly plans?: FullRead<PlansDocument>;
}

export function plansNodes(inputs: readonly PlansInput[]): ViewNode[] {
  return inputs.flatMap((input) => {
    const { root, name, supported, plans } = input;
    const note = (label: string, index = 0): ViewNode => ({ id: `${root}/plans/note/${index}`, kind: 'plans-note', label, root });
    let children: ViewNode[];
    if (!supported) children = [note('Plans needs a CLI that offers steward plans (0.24 or newer).')];
    else if (plans?.kind !== 'ready') children = [note(fullProblem(plans?.kind ?? 'none', PLANS_SOURCE))];
    else {
      const { history, notes } = plans.doc;
      // The CLI orders plans and the task lists that carry a recorded chronology.
      children = plans.doc.plans.map((plan): ViewNode => {
        const summary = planSummary(plan);
        return {
          id: planRowId(root, plan), kind: 'plan', root,
          label: plan.title === plan.id ? plan.id : `${plan.id} · ${plan.title}`,
          description: [plan.kind, ...summary].join(' · '),
          tooltip: [`${plan.path}:${plan.line}`, plan.date, ...summary].filter(Boolean).join('\n'),
          source: PLANS_SOURCE, anchor: { path: plan.path, line: plan.line },
        };
      });
      if (!children.length) children.push(note('No plans recorded.'));
      if (history !== 'available') children.push(note(`Drift history: ${history}`, 1));
      children.push(...notes.map((label, index) => note(label, index + 2)));
    }
    return inputs.length === 1 ? children : [{
      id: `${root}/plans`, kind: 'plans-project' as const, label: name, root, children, expanded: true,
    }];
  });
}
