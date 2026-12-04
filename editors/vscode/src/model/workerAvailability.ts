import Ajv from 'ajv';
import { parseJson } from '../cli/output';
import { newestFirst } from './order';
import type { ViewNode } from './views';

export const WORKER_AVAILABILITY_SCHEMA = 'steward.agents_availability/0.1';

interface Blackout {
  readonly id: string;
  readonly agent: string;
  readonly reason: string;
  readonly created: string;
  readonly expires: string;
  readonly remaining_s: number;
  readonly state: 'BLACKOUT' | 'RECOVERY_PENDING';
}

interface ActiveWorker {
  readonly sprint: string;
  readonly task: string;
  readonly run: string;
  readonly agent: string;
  readonly started: string;
  readonly state: 'running' | 'paused';
}

interface AvailabilityDocument {
  readonly schema: typeof WORKER_AVAILABILITY_SCHEMA;
  readonly as_of: string;
  readonly blackouts: readonly Blackout[];
  readonly active: readonly ActiveWorker[];
  readonly notes: readonly string[];
}

interface AvailabilitySnapshot {
  readonly doc: AvailabilityDocument;
  readonly receivedAt: number;
}

export type WorkerAvailabilityState =
  | { readonly kind: 'loading' | 'update-cli' | 'unavailable' }
  | ({ readonly kind: 'ready' | 'stale' } & AvailabilitySnapshot);

const text = { type: 'string', minLength: 1 };
const instant = { ...text, pattern: '^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d+)?(?:Z|[+-]\\d{2}:\\d{2})$' };
const worker = { enum: ['claude-code', 'codex', 'antigravity', 'muse'] };
const nullableText = { type: ['string', 'null'] };
const validate = new Ajv({ ownProperties: true }).compile<AvailabilityDocument>({
  type: 'object',
  required: ['schema', 'as_of', 'scope', 'blackouts', 'active', 'agents', 'notes'],
  properties: {
    schema: { const: WORKER_AVAILABILITY_SCHEMA },
    as_of: instant,
    scope: { const: 'local-user-machine' },
    blackouts: { type: 'array', items: {
      type: 'object',
      required: ['id', 'agent', 'provider', 'reason', 'created', 'expires', 'resume_required', 'state', 'remaining_s', 'label'],
      properties: {
        id: text, agent: worker, provider: text, reason: text, created: instant, expires: instant,
        resume_required: { const: true }, state: { enum: ['BLACKOUT', 'RECOVERY_PENDING'] },
        remaining_s: { type: 'number', minimum: 0 }, label: { enum: ['Blackout', 'Resume required'] },
      },
    } },
    active: { type: 'array', items: {
      type: 'object',
      required: ['sprint', 'task', 'run', 'agent', 'model', 'started', 'state'],
      properties: { sprint: text, task: text, run: text, agent: worker, model: nullableText, started: instant,
        state: { enum: ['running', 'paused'] } },
    } },
    agents: { type: 'array', items: {
      type: 'object',
      required: ['agent', 'policy_state', 'installed', 'observed_state', 'observed_until'],
      properties: {
        agent: worker, policy_state: { enum: ['AVAILABLE', 'BLACKOUT', 'RECOVERY_PENDING'] },
        installed: { type: 'boolean' }, observed_state: { enum: ['available', 'limited', 'signed_out', 'missing', null] },
        observed_until: nullableText,
      },
    } },
    notes: { type: 'array', items: { type: 'string' } },
  },
});

export function parseWorkerAvailability(stdout: string): AvailabilityDocument | undefined {
  const parsed = parseJson(stdout, validate);
  if (parsed.kind !== 'valid') return;
  const doc = parsed.value;
  const dates = [doc.as_of, ...doc.blackouts.flatMap((row) => [row.created, row.expires]), ...doc.active.map((row) => row.started)];
  return dates.every((date) => Number.isFinite(Date.parse(date))) ? doc : undefined;
}

const localClock = new Intl.DateTimeFormat(undefined, {
  year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit', timeZoneName: 'longOffset',
});

const localTime = (instant: string): string => localClock.formatToParts(Date.parse(instant))
  .map(({ type, value }) => type === 'timeZoneName' && value === 'GMT' ? 'GMT+00:00' : value).join('');

export function blackoutRemaining(snapshot: AvailabilitySnapshot, row: Blackout, tick: number): number {
  if (row.state === 'RECOVERY_PENDING') return 0;
  // The CLI measures remaining_s at as_of. Advance that snapshot using elapsed monotonic time.
  return Math.max(0, row.remaining_s * 1000 - Math.max(0, tick - snapshot.receivedAt));
}

function remainingText(ms: number): string {
  const minutes = Math.floor(ms / 60_000);
  if (!minutes) return 'Less than a minute remains';
  const hours = Math.floor(minutes / 60);
  const unit = (count: number, name: string) => `${count} ${name}${count === 1 ? '' : 's'}`;
  return hours ? `About ${unit(hours, 'hour')} and ${unit(minutes % 60, 'minute')} remain`
    : `About ${unit(minutes, 'minute')} ${minutes === 1 ? 'remains' : 'remain'}`;
}

export function workerAvailabilityNodes(state: WorkerAvailabilityState | undefined, root: string | undefined,
  trusted: boolean, tick: number): ViewNode[] {
  const note = (id: string, label: string): ViewNode => ({ id: `availability/${id}`, kind: 'availability-note', label, root });
  if (!trusted) return [];
  if (!root) return [note('no-project', 'Open a Bio-STEWARD project to see worker availability.')];
  if (state?.kind !== 'ready' && state?.kind !== 'stale') {
    const messages = {
      loading: 'Reading worker availability from the command-line tool.',
      'update-cli': 'Update the Bio-STEWARD command-line tool to see worker availability.',
      unavailable: 'Worker availability is unavailable. Refresh this view to try again.',
    };
    const kind = state?.kind ?? 'loading';
    // The update row does what it says: it opens the guided update, as the CLI requirement row does.
    return [kind === 'update-cli'
      ? { ...note(kind, messages[kind]), description: 'Update', command: 'upgradeCli', icon: { codicon: 'warning', tone: 'warning' } }
      : note(kind, messages[kind])];
  }
  const { doc } = state;
  const stale = state.kind === 'stale';
  const asOf = `The command-line tool last checked at ${localTime(doc.as_of)}.`;
  const group = (id: string, label: string, children: ViewNode[]): ViewNode => ({
    id: `availability/${id}`, kind: 'shell-section', label, children, expanded: true, root,
  });
  const blackouts = newestFirst(doc.blackouts, (row) => row.created, (row) => row.id).map((row) => {
    const remaining = blackoutRemaining(state, row, tick);
    const expiry = localTime(row.expires);
    const label = remaining
      ? `${row.agent} is blocked by a blackout until ${expiry}. ${remainingText(remaining)} before the blackout ends.`
      : `${row.agent} is still blocked. Resume required. The blackout ended at ${expiry}.`;
    const reason = row.reason.trim();
    return { ...note(`blackouts/${row.id}`, `${label} The recorded reason is “${reason}”.`), tooltip: asOf };
  });
  const active = newestFirst(doc.active, (row) => row.started, (row) => row.run).map((row): ViewNode => {
    const target = `task ${row.task} in sprint ${row.sprint}`;
    const started = localTime(row.started);
    const activity = stale ? `was ${row.state} on` : `is ${row.state} on`;
    return { ...note(`active/${row.run}`, `${row.agent} ${activity} ${target}. The worker started at ${started}.`),
      kind: 'availability-worker', command: stale ? undefined : 'showWorkTask',
      tooltip: stale ? asOf : `${asOf} Open this task in Work.`, sprintTarget: { sprint: row.sprint, task: row.task } };
  });
  const activeUnavailable = doc.notes.some((line) => line.startsWith('Active sprint attempts unavailable.')
    || line === 'Project observations unavailable. Check steward.toml.');
  return [
    ...(stale ? [note('stale', `Worker availability is out of date. ${asOf}`)] : []),
    ...doc.notes.map((line, index) => note(`note/${index}`, line)),
    group('blackouts', 'Blackouts', blackouts.length ? blackouts : [note('no-blackouts',
      stale ? 'There were no blackouts at the last check.' : 'There are no blackouts.')]),
    group('active', 'Active sprint workers', active.length ? active : [note('no-active', activeUnavailable
      ? 'The command-line tool could not confirm active sprint workers.'
      : stale ? 'There were no active sprint workers at the last check.' : 'There are no active sprint workers.')]),
  ];
}
