// 1.4.0: two parts of Today. D1, Tonight: the long runs that are ready and the command that approves them
// (`steward runs tonight --format json`). D2, the last refused push: what the pre-push hook left in .steward/last-push.json.
import { compareVersions } from '../cli/features';
import { plainSentence, timeAgo } from './inbox';
import { projectRelativePath } from './todayActions';
import type { ProjectState, ViewNode } from './views';

export const TONIGHT_CLI = '1.4.0';
export const LAST_PUSH_FILE = '.steward/last-push.json';

// CLI 1.7.0: a run on a rented machine, and the second choice that is part of its approval.
export interface RemoteRun {
  readonly machine: string;
  readonly high_mem: boolean;
  readonly max_hours: number;
  readonly max_units: number;
  readonly machines?: number;
  readonly second?: { readonly machine: string; readonly after_hours: number };
}

export interface ReadyRun {
  readonly id: string;
  readonly title: string;
  readonly command: readonly string[] | null;
  readonly runbook: string | null;
  readonly estimate_min: number | null;
  readonly mem_mb: number | null;
  readonly slot: string | null;
  readonly cost: 'none' | 'local' | 'paid';
  readonly state: 'ready' | 'approved';
  readonly cwd: string | null;
  readonly fits: boolean;
  readonly reasons: readonly string[];
  readonly start_min: number | null;
  readonly remote?: RemoteRun | null;
  readonly calibration: { readonly runs: number; readonly ratio: number | null; readonly adjusted_min: number | null };
}

export interface TonightDocument {
  readonly runs: readonly ReadyRun[];
  readonly together: readonly (readonly string[])[];
  readonly total_min: number | null;
  readonly adjusted_total_min: number | null;
  readonly queue: string;
}

export interface LastPush {
  readonly time: string;
  readonly refs: readonly string[];
  readonly causes: readonly { readonly text: string; readonly path: string | null; readonly check: boolean }[];
}

export const isRunId = (value: string): boolean => /^RUN-\d{3,6}$/.test(value);
const text = (value: unknown): value is string => typeof value === 'string';
const minutes = (value: unknown): value is number | null => value === null || (typeof value === 'number' && Number.isFinite(value) && value >= 0);
const textOrNull = (value: unknown): value is string | null => value === null || text(value);
const texts = (value: unknown): value is string[] => Array.isArray(value) && value.every(text);

const isRemote = (value: unknown): value is RemoteRun => {
  const run = value as Partial<RemoteRun> | null;
  const second = run?.second;
  return Boolean(run) && typeof run === 'object' && text(run?.machine) && /^[A-Za-z0-9]{1,12}$/.test(run.machine) && typeof run.high_mem === 'boolean'
    && typeof run.max_hours === 'number' && typeof run.max_units === 'number' && (run.machines === undefined || typeof run.machines === 'number')
    && (second === undefined || (text(second?.machine) && /^[A-Za-z0-9]{1,12}$/.test(second.machine) && typeof second.after_hours === 'number'));
};
const machineName = (machine: string): string => machine === 'here' ? 'this computer' : machine === 'cpu' ? 'Colab CPU' : `Colab ${machine}`;

function json(raw: string): Record<string, unknown> | undefined {
  try {
    const value: unknown = JSON.parse(raw);
    return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : undefined;
  } catch { return undefined; }
}

export function offersTonight(state: ProjectState): boolean {
  if (state.cli.kind !== 'ready') return false;
  try { return compareVersions(state.cli.version, TONIGHT_CLI) >= 0; } catch { return false; }
}

export function parseTonight(raw: string): TonightDocument | undefined {
  const doc = json(raw);
  if (doc?.schema !== 'steward.runs_tonight/0.1' || !Array.isArray(doc.runs) || !Array.isArray(doc.together)
    || !doc.together.every(texts) || !minutes(doc.total_min) || !minutes(doc.adjusted_total_min)
    || !text(doc.queue)) return;
  const good = doc.runs.every((run: Partial<ReadyRun> | null) => run && text(run.id) && isRunId(run.id) && text(run.title)
    && (run.command === null || texts(run.command)) && textOrNull(run.runbook) && minutes(run.estimate_min) && minutes(run.mem_mb)
    && textOrNull(run.slot) && ['none', 'local', 'paid'].includes(run.cost as string) && ['ready', 'approved'].includes(run.state as string)
    && (run.cwd === null || (text(run.cwd) && projectRelativePath(run.cwd))) && typeof run.fits === 'boolean'
    && texts(run.reasons) && minutes(run.start_min) && run.calibration && minutes(run.calibration.adjusted_min)
    && (run.remote === undefined || run.remote === null || isRemote(run.remote)));
  return good ? doc as unknown as TonightDocument : undefined;
}

export function parseLastPush(raw: string): LastPush | undefined {
  const doc = json(raw);
  if (doc?.schema !== 'steward.last_push/0.1' || !text(doc.time) || Number.isNaN(Date.parse(doc.time)) || !texts(doc.refs)
    || !Array.isArray(doc.causes) || !doc.causes.length) return;
  const good = doc.causes.every((cause: Partial<LastPush['causes'][number]> | null) => cause && text(cause.text)
    && textOrNull(cause.path) && typeof cause.check === 'boolean');
  return good ? doc as unknown as LastPush : undefined;
}

export function duration(value: number | null): string {
  if (value === null) return 'time unknown';
  const whole = Math.max(1, Math.round(value));
  const hours = Math.floor(whole / 60);
  return hours ? `${hours} h${whole % 60 ? ` ${whole % 60} min` : ''}` : `${whole} min`;
}

// `runs approve` shows each run and asks y or n itself. A start is typed in a terminal, and the person presses Enter.
export function approveArgs(ids: readonly string[]): readonly string[] {
  if (!ids.length || !ids.every(isRunId)) throw new Error('Invalid run');
  return ['runs', 'approve', ...ids];
}

export function startArgs(id: string): readonly string[] {
  if (!isRunId(id)) throw new Error('Invalid run');
  return ['run', '--queue', id];
}

// 1.7.0: a rented machine that nobody looks after. The command is rebuilt here from two known words and a checked run ID.
const RENTED = /^steward compute (stop|resume) ([A-Za-z0-9-]{1,80})$/;
export const machineArgs = (command: string): readonly string[] | undefined => {
  const found = RENTED.exec(command);
  return found && !found[2].startsWith('-') ? ['compute', found[1], found[2]] : undefined;
};

export interface TonightProject { readonly root: string; readonly name: string; readonly state: ProjectState }

export function tonightSection(projects: readonly TonightProject[]): ViewNode | undefined {
  const found = projects.flatMap(({ root, name, state }) =>
    state.tonight?.kind === 'ready' && state.tonight.doc.runs.length ? [{ root, name, doc: state.tonight.doc }] : []);
  if (!found.length) return;
  const many = projects.length > 1;
  const rows = found.flatMap(({ root, name, doc }): ViewNode[] => {
    const place = new Map(doc.runs.map((run, index) => [run.id, index + 1]));
    const runs = doc.runs.map((run): ViewNode => {
      const beside = doc.together.filter((pair) => pair.includes(run.id)).flatMap((pair) => pair.filter((id) => id !== run.id))
        .map((id) => place.get(id)).filter((index) => index !== undefined && index < place.get(run.id)!);
      const when = !run.fits ? 'needs more memory than allowed' : run.start_min === 0 && !beside.length ? 'starts first' : beside.length ? `runs with #${beside.join(' and #')}`
        : run.start_min === null ? 'starts last' : `starts after ${duration(run.start_min)}`;
      const approved = run.state === 'approved';
      const remote = run.remote ?? undefined;
      const usual = run.calibration.adjusted_min === null ? undefined
        : `Earlier runs like it suggest about ${duration(run.calibration.adjusted_min)}.`;
      return {
        id: `today/tonight/${root}/${run.id}`, kind: 'today-run', root, code: run.id, command: approved ? 'startRun' : 'approveRuns',
        messageKeys: [run.id], folder: run.cwd ?? undefined, label: `${place.get(run.id)}. ${run.title}`,
        description: [many ? name : undefined, remote && approved ? 'approved' : undefined, remote ? `${machineName(remote.machine)}, at most ${remote.max_units} units` : undefined,
          `${remote && run.estimate_min !== null ? 'about ' : ''}${duration(run.estimate_min)}`, when, run.cost === 'paid' ? 'paid' : undefined, !remote && approved ? 'approved' : undefined].filter(Boolean).join(' · '),
        icon: approved ? { codicon: 'pass', tone: 'passed' }
          : !run.fits || run.cost === 'paid' || run.estimate_min === null || (run.mem_mb === null && !remote) ? { codicon: 'warning', tone: 'warning' } : { codicon: 'clock' },
        tooltip: [run.command ? run.command.join(' ') : `Follow ${run.runbook}`,
          run.cwd ? `Folder: ${run.cwd}.` : undefined,
          remote ? `Runs on ${machineName(remote.machine)}${remote.high_mem ? ' with high memory' : ''}, at most ${duration(remote.max_hours * 60)} and ${remote.max_units} units${remote.machines ? `, on up to ${remote.machines} machines one after another` : ''}.${
            remote.second ? ` If none is free after ${duration(remote.second.after_hours * 60)}: ${machineName(remote.second.machine)}.` : ''}` : undefined,
          remote ? undefined : `Memory: ${run.mem_mb === null ? 'unknown' : `${Math.round(run.mem_mb)} MB`}. Slot: ${run.slot ?? 'none'}.`, usual,
          run.reasons.length ? `Order: ${run.reasons.join('; ')}.` : undefined,
          run.cost === 'paid' ? 'This run costs money and also needs your signature.' : undefined,
          approved ? 'Click to put the start command in a terminal. It does not press Enter.'
            : 'Click to read it in a terminal. Nothing is approved until you answer y.'].filter(Boolean).join('\n'),
      };
    });
    const open = doc.runs.filter((run) => run.state === 'ready').map((run) => run.id);
    return open.length < 2 ? runs : [...runs, {
      id: `today/tonight/${root}/all`, kind: 'today-run', root, command: 'approveRuns', messageKeys: open,
      label: `Approve all ${open.length} in a terminal`, description: [many ? name : undefined, 'read them, then answer y'].filter(Boolean).join(' · '),
      icon: { codicon: 'terminal' }, tooltip: 'Each approval is for one start within 24 hours. Nothing is approved until you answer y.',
    }];
  });
  const count = found.reduce((sum, { doc }) => sum + doc.runs.length, 0);
  // Two projects do not share a plan, so no total is claimed across them.
  const only = found.length === 1 ? found[0].doc : undefined;
  const total = only?.runs.some((run) => run.fits) ? only.adjusted_total_min ?? only.total_min : undefined;
  return {
    id: 'today/tonight', kind: 'today-section', label: 'Tonight', children: rows,
    description: [`${count} ${count === 1 ? 'run' : 'runs'}`, typeof total === 'number' ? `about ${duration(total)}` : undefined].filter(Boolean).join(' · '),
    tooltip: 'Long runs that are ready and wait for your approval.',
  };
}

export function machineRows(projects: readonly TonightProject[]): ViewNode[] {
  return projects.flatMap(({ root, name, state }): ViewNode[] => (state.next?.kind === 'ready' ? state.next.doc.waiting_on_human : [])
    .flatMap((entry): ViewNode[] => {
      const args = entry.kind === 'machine' ? machineArgs(entry.command) : undefined;
      if (!args) return [];
      const resume = args[1] === 'resume';
      if (/between two Colab machines/.test(entry.title ?? '')) return [{
        id: `today/machine/${root}/${args[2]}`, kind: 'today-machine', root, code: entry.command, command: 'settleMachine',
        label: 'Colab job paused',
        description: [projects.length > 1 ? name : undefined, 'Show the command that continues it'].filter(Boolean).join(' · '),
        icon: { codicon: 'debug-pause', tone: 'warning' },
        tooltip: [`Run ${args[2]} stopped between two machines. No machine is running and no units are used. Its saved state is on this computer.`,
          'Click to put the command in a terminal. Nothing continues until you press Enter there.'].join('\n'),
      }];
      return [{
        id: `today/machine/${root}/${args[2]}`, kind: 'today-machine', root, code: entry.command, command: 'settleMachine',
        label: 'Colab may still be using your units',
        description: [projects.length > 1 ? name : undefined, resume ? 'Open the command that finishes the run' : 'Open the stop command'].filter(Boolean).join(' · '),
        icon: { codicon: 'error', tone: 'failed' },
        tooltip: [`The rented machine of run ${args[2]} may still be running.`, resume ? 'Its job was not finished when Bio-STEWARD stopped looking after it. The command takes the run up again, then stops the machine.'
          : 'The command stops this one machine and asks Colab to confirm it.', 'Click to put the command in a terminal. Nothing stops until you press Enter there.'].join('\n'),
      }];
    }));
}

export function refusedPushRows(projects: readonly TonightProject[], gate: (root: string) => string, now = Date.now()): ViewNode[] {
  return projects.flatMap(({ root, name, state }): ViewNode[] => {
    const push = state.lastPush;
    if (!push) return [];
    const refused = Date.parse(push.time);
    const report = state.full;
    const ready = report?.freshness === 'fresh' && Date.parse(report.report.envelope.created) > refused
      && push.causes.every((cause) => cause.check)
      && report.report.verdict.gates.some((item) => item.name === gate(root) && item.evaluated && item.eligible);
    const [first] = push.causes;
    const one = push.causes.length === 1;
    const checks = push.causes.filter((cause) => cause.check).length;
    const plain = (cause: LastPush['causes'][number]) => plainSentence(cause.text) ?? 'A check has problems.';
    const path = one && first.path && projectRelativePath(first.path) ? first.path : undefined;
    const label = ready ? 'Last push was refused · ready to retry' : one ? `Push refused: ${plain(first).replace(/\.$/, '')}`
      : checks === push.causes.length ? `Push refused: ${checks} checks have problems` : `Push refused for ${push.causes.length} reasons`;
    const more = push.causes.length - 5;
    return [{
      id: `today/push/${root}`, kind: 'today-push', root, label, path, command: path ? 'openFile' : 'showChecks',
      description: [projects.length > 1 ? name : undefined, ready ? 'the checks pass now' : path ? `open ${path.split('/').at(-1)}` : 'open the checks',
        timeAgo(push.time, now)].filter(Boolean).join(' · '),
      icon: ready ? { codicon: 'info', tone: 'info' } : { codicon: 'error', tone: 'failed' },
      tooltip: [`Pushing ${push.refs.join(', ')}:`, ...push.causes.slice(0, 5).map((cause) => `• ${plain(cause)}`),
        more > 0 ? `and ${more} more` : undefined, 'This row clears after a push that passes.'].filter(Boolean).join('\n'),
    }];
  });
}
