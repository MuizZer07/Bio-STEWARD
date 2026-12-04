import type { SprintStatusDocument } from './full';
import { newestFirst } from './order';
import { SPRINT_DIR, tasksNewestFirst, type Check, type LedgerEntry, type SprintSnapshot } from './sprint';
import { projectRelativePath, todayAction } from './todayActions';

export interface SprintTarget {
  readonly sprint: string;
  readonly task?: string;
}

export function sprintTarget(value: unknown): SprintTarget | undefined {
  const action = todayAction({ kind: 'open_sprint', target: value });
  if (!action) return;
  const [sprint, task] = action.target.split('/');
  return { sprint, task };
}

export function sprintTargetOf(action: unknown, legacy: string): SprintTarget | undefined {
  const typed = todayAction(action);
  return sprintTarget(typed?.kind === 'open_sprint' ? typed.target : legacy);
}

export function closedEntry(snapshot?: SprintSnapshot) {
  return snapshot?.ledger?.entries.slice().reverse().find((entry) => entry.kind === 'closed');
}

export function closedReport(snapshot?: SprintSnapshot): string | undefined {
  const path = closedEntry(snapshot)?.raw.report;
  return typeof path === 'string' && /\.m(?:d|arkdown|down|kd|kdn)$/i.test(path) && projectRelativePath(path)
    && !path.toLowerCase().split('/').includes('.steward') ? path : undefined;
}

export const sprintLedgerPath = (id: string) => `${SPRINT_DIR}/${id}.jsonl`;

const STATE_SENTENCES: Readonly<Record<string, string>> = {
  done: 'The task is done.', review: 'The task is ready for review.', failed: 'The task failed.',
  checking: 'The checks are running.', running: 'The task is running.', ready: 'The task is ready.',
  planned: 'The task is planned.', proposed: 'The task was proposed.', blocked: 'The task is blocked.',
  skipped: 'The task was skipped.', waiting: 'The task is waiting for an agent.',
  redelegated: 'The task was reassigned.', rework: 'The task was sent back for changes.',
};

export function sprintStateSentence(state?: string): string {
  return state && Object.hasOwn(STATE_SENTENCES, state) ? STATE_SENTENCES[state] : 'The task state is unavailable.';
}

// The CLI puts its Git result in the saved report. Require a matching checked revision before using the result.
function mergeSentence(report: string | undefined, id: string, commit: string | null | undefined, state?: string): string | undefined {
  if (!commit || state !== 'done') return;
  for (const line of report?.split('\n') ?? []) {
    if (!line.startsWith(`| ${id} |`)) continue;
    const [, , , reportedState, , , checked, outcome] = line.split('|').map((cell) => cell.trim());
    if (reportedState !== 'done' || !checked || !/^[a-f\d]{12,64}$/i.test(checked) || !commit.startsWith(checked)) continue;
    const merged = /^(yes|checked commit only) @ ([a-f\d]{12,64})$/i.exec(outcome ?? '');
    if (merged?.[1] === 'yes') return `The closure report shows that the task was merged at ${merged[2]}.`;
    if (merged) return `The closure report shows that the checked commit ${merged[2]} was merged.`;
    if (outcome === 'no') return 'The closure report shows that the task was still waiting to be merged.';
  }
  return 'Merge status is unavailable.';
}

type Activity = {
  run?: LedgerEntry['raw'];
  latest?: LedgerEntry['raw'];
  review?: string;
  checks?: readonly Check[];
  commit?: string;
  agent?: string;
};

export function sprintActivity(snapshot?: SprintSnapshot) {
  const tasks = new Map<string, Activity>();
  for (const { kind, raw } of snapshot?.ledger?.entries ?? []) {
    if (kind !== 'state' || typeof raw.task !== 'string') continue;
    const task = tasks.get(raw.task) ?? {};
    if (raw.state === 'running') {
      task.run = raw;
      task.review = undefined;
      task.checks = undefined;
      task.commit = undefined;
    }
    task.latest = raw;
    if (typeof raw.review === 'string') task.review = raw.review;
    if (Array.isArray(raw.checks)) task.checks = raw.checks as Check[];
    if (typeof raw.commit === 'string') task.commit = raw.commit;
    if (typeof raw.agent === 'string') task.agent = raw.agent;
    tasks.set(raw.task, task);
  }
  return tasks;
}

export function sprintDiff(state: string | undefined, base: unknown, commit: unknown) {
  const sha = (value: unknown): value is string => typeof value === 'string' && /^[a-f\d]{40,64}$/i.test(value);
  return state === 'done' && sha(base) && sha(commit) ? { base, commit } : undefined;
}

export function sprintSummary(target: SprintTarget, snapshot?: SprintSnapshot, status?: SprintStatusDocument, report?: string, activity = sprintActivity(snapshot)) {
  const closed = closedEntry(snapshot);
  const statusTasks = new Map(status?.tasks.map((task) => [task.id, task]));
  const taskIds = target.task ? [target.task] : status
    ? newestFirst(status.tasks, (task) => snapshot?.states.get(task.id)?.changedTime ?? task.ended ?? task.started,
      (task) => task.id).map(({ id }) => id)
    : snapshot?.plan ? tasksNewestFirst(snapshot)
    : newestFirst([...activity.keys()], (id) => {
      const time = activity.get(id)?.latest?.time;
      return typeof time === 'string' ? time : undefined;
    }, (id) => id);
  const tasks = taskIds.map((id) => {
    const cli = statusTasks.get(id);
    const plan = snapshot?.plan?.byId.get(id);
    const folded = snapshot?.states.get(id);
    const record = activity.get(id);
    const latest = record?.latest;
    const state = cli?.state ?? (folded && !folded.derived ? folded.state
      : typeof latest?.state === 'string' ? latest.state : undefined);
    const agent = cli?.delegation?.agent ?? record?.agent ?? cli?.agent ?? plan?.agent;
    const checks = cli?.checks ?? record?.checks;
    const commit = cli?.commit ?? record?.commit;
    const time = cli?.ended ?? cli?.started ?? folded?.endedTime ?? folded?.runningTime ?? latest?.time;
    const waiting = state === 'ready' && (status?.dispatch ?? snapshot?.plan?.dispatch) === 'order'
      && (cli?.ordered ?? folded?.go) === false && (cli?.held ?? folded?.hold) === false;
    const step = cli?.last_step?.tool;
    return {
      id, state, title: cli?.title ?? plan?.title ?? 'Sprint task',
      facts: [
        waiting ? 'The task is waiting for you to start it.' : sprintStateSentence(state),
        agent && `The agent is ${agent}.`,
        checks?.length ? `${checks.filter(({ exit }) => exit === 0).length}/${checks.length} checks passed.` : 'No checks are recorded.',
        !cli?.title && !plan?.title && `The sprint identifies this task as ${id}.`,
        commit && `The recorded commit is ${commit}.`,
        mergeSentence(report, id, commit, state),
        typeof time === 'string' && `Recorded at ${time}.`,
        step && `The last recorded step used ${step}.`,
        waiting && 'Use Copy start command when you are ready.',
      ].filter((fact): fact is string => Boolean(fact)),
      waiting,
      diff: sprintDiff(state, record?.run?.base_commit, commit),
    };
  });
  const facts = [
    closed || status?.closed?.via === 'close' ? 'The sprint is closed.' : snapshot?.stopped || status?.closed?.via === 'stop' ? 'The sprint was stopped.' : undefined,
    closed && report === undefined ? 'The saved sprint report is unavailable.' : undefined,
    !snapshot?.plan && !status ? 'The sprint plan could not be read.' : undefined,
    !snapshot?.ledger || snapshot.incomplete || snapshot.ledger.partialTail ? 'The activity record may be incomplete.' : undefined,
    !taskIds.length ? 'No task details are available.' : undefined,
    !target.task ? `The sprint is recorded as ${target.sprint}.` : undefined,
  ].filter((fact): fact is string => Boolean(fact));
  return { title: target.task ? tasks[0].title : 'Sprint summary', facts, tasks };
}
