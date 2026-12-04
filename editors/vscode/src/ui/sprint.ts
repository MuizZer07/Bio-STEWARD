// Reads the active sprint files and ledgers for Work, and refreshes while they change.
import * as vscode from 'vscode';
import { canOrderTask, isShown, notices, orderCommand, sprintNodes, type Notice, type SprintSnapshot } from '../model/sprint';
import { closedEntry, closedReport, sprintActivity, sprintDiff } from '../model/sprintSummary';
import type { SprintStatusDocument } from '../model/full';
import type { ViewNode } from '../model/views';
import { SprintReader } from '../sprints';
import { copyText } from './clipboard';
import { NodeTree } from './tree';

export const SPRINT_VIEW = 'bioSteward.sprint';
export const SPRINT_REFRESH_COMMAND = 'bioSteward.sprint.refresh';
export const SPRINT_COPY_ORDER_COMMAND = 'bioSteward.sprint.copyOrderCommand';
export const SPRINT_SHOW_COMMAND = 'bioSteward.sprint.show';
export const MIN_REFRESH_MS = 1000;
// E04: the CLI's `sprint status` (which reads git) runs at most this often on file changes.
export const STATUS_MS = 10_000;
// The elapsed times move on without a read: the view is drawn again from what was last read.
const TICK_MS = 30_000;

export interface LiveSprintOptions {
  root: string;
  isTrusted: () => boolean;
  log: vscode.LogOutputChannel;
  notify: (notice: Notice) => void;
  watch?: boolean;
  // E04: `steward sprint status ID --format json` for a shown sprint, when the CLI offers it (undefined otherwise).
  statusVisible?: () => boolean;
  status?: (id: string) => Promise<SprintStatusDocument | undefined>;
}

export class LiveSprint implements vscode.Disposable {
  readonly #reader: SprintReader;
  readonly #changed = new vscode.EventEmitter<void>();
  readonly onDidChange = this.#changed.event;
  readonly #disposables: vscode.Disposable[] = [];
  #snapshots: readonly SprintSnapshot[] = [];
  #lastRead = 0;
  #reading: Promise<void> | undefined;
  #timer: NodeJS.Timeout | undefined;
  #again = false;
  #disposed = false;
  // For the tests: how many reads ran.
  reads = 0;

  constructor(private readonly options: LiveSprintOptions) {
    this.#reader = new SprintReader(options.root);
    if (options.watch !== false) {
      const glob = 'development/sprints/*.{toml,jsonl}';
      try {
        const watcher = vscode.workspace.createFileSystemWatcher(new vscode.RelativePattern(vscode.Uri.file(options.root), glob));
        const changed = () => this.schedule();
        this.#disposables.push(watcher, watcher.onDidCreate(changed), watcher.onDidChange(changed), watcher.onDidDelete(changed));
      } catch (error) {
        options.log.warn(`Sprint view: no file watcher for ${glob} · ${String(error)}`);
      }
      const tick = setInterval(() => {
        if (this.#snapshots.length) this.#changed.fire();
      }, TICK_MS);
      this.#disposables.push({ dispose: () => clearInterval(tick) });
    }
  }

  get root(): string {
    return this.options.root;
  }

  get snapshots(): readonly SprintSnapshot[] {
    return this.#snapshots;
  }

  // E04: the CLI's status document of each shown sprint, from the last read.
  get statuses(): ReadonlyMap<string, SprintStatusDocument> {
    return this.#statuses;
  }

  #statuses: ReadonlyMap<string, SprintStatusDocument> = new Map();
  #lastStatus = 0;

  // Read again: now, or as soon as a second has passed since the last read; never two reads at once.
  schedule(): void {
    if (this.#disposed) return;
    if (this.#reading) {
      this.#again = true;
      return;
    }
    if (this.#timer) return;
    const wait = Math.max(0, this.#lastRead + MIN_REFRESH_MS - Date.now());
    this.#timer = setTimeout(() => {
      this.#timer = undefined;
      void this.refresh();
    }, wait);
  }

  // Waits for the current read, or reads now when the last read is at least a second old.
  async refresh(forceStatus = false): Promise<void> {
    if (this.#disposed) return;
    if (this.#reading) {
      this.#again = true;
      return this.#reading;
    }
    this.#reading = this.#read(forceStatus).finally(() => {
      this.#reading = undefined;
      if (this.#again) {
        this.#again = false;
        this.schedule();
      }
    });
    return this.#reading;
  }

  // The panel's refresh button (E01): read now, past the one-read-a-second pacing; after a read in progress ends,
  // a new one starts at once.
  async refreshNow(): Promise<void> {
    if (this.#disposed) return;
    if (this.#reading) await this.#reading;
    if (this.#timer) clearTimeout(this.#timer);
    this.#timer = undefined;
    this.#again = false;
    this.#lastRead = 0;
    this.#lastStatus = 0;
    return this.refresh(true);
  }

  async #read(forceStatus: boolean): Promise<void> {
    const wait = this.#lastRead + MIN_REFRESH_MS - Date.now();
    if (wait > 0) await new Promise((done) => setTimeout(done, wait));
    if (this.#disposed) return;
    this.#lastRead = Date.now();
    this.reads++;
    if (!this.options.isTrusted()) {
      this.#snapshots = [];
      this.#changed.fire();
      return;
    }
    let next: SprintSnapshot[];
    try {
      next = await this.#reader.read();
    } catch (error) {
      this.options.log.warn(`Sprint view: ${String(error)}`);
      next = [];
    }
    if (this.#disposed) return;
    const before = new Map(this.#snapshots.map((s) => [s.id, s]));
    const first = this.reads === 1;
    // Only the sprints the view shows are kept (T11-03); a sprint that stops being shown in this read still gets
    // its notifications, because the read before kept it.
    const now = Date.now();
    this.#snapshots = next.filter((s) => isShown(s, now));
    if (!first) for (const s of next) for (const n of notices(before.get(s.id), s)) this.options.notify(n);
    this.#changed.fire();
    // The CLI's status reads git, so it runs at most every STATUS_MS while the ledgers change (and at once on the
    // panel's refresh button).
    const status = forceStatus || this.options.statusVisible?.() !== false ? this.options.status : undefined;
    if (status && this.#snapshots.length && Date.now() - this.#lastStatus < STATUS_MS) return;
    if (status && this.#snapshots.length) {
      const read = await Promise.all(this.#snapshots.filter((s) => s.plan).map(async (s) => [s.id, await status(s.id)] as const));
      if (this.#disposed) return;
      this.#statuses = new Map(read.filter((entry): entry is readonly [string, SprintStatusDocument] => entry[1] !== undefined));
      // Paced only once the CLI answered (before its detection ends, the next read asks again).
      if (this.#statuses.size) this.#lastStatus = Date.now();
      this.#changed.fire();
    } else {
      this.#statuses = new Map();
    }
  }

  dispose(): void {
    this.#disposed = true;
    if (this.#timer) clearTimeout(this.#timer);
    this.#disposables.forEach((d) => d.dispose());
    this.#changed.dispose();
  }
}

export class SprintView implements vscode.Disposable {
  readonly tree = new NodeTree();
  readonly #holdRows = new WeakMap<ViewNode, string>();

  staleHoldRoot(input: unknown): string | undefined {
    return typeof input === 'object' && input ? this.#holdRows.get(input as ViewNode) : undefined;
  }

  // `projectName` is given in a multi-folder window, where Work groups tasks by project but shows the sprint of the
  // active project only: the row names it (round 7, Q2).
  update(live: LiveSprint | undefined, trusted: boolean, now = Date.now(), projectName?: string): void {
    const nodes = live && trusted ? sprintNodes(live.snapshots, { now, statuses: live.statuses }).map((node): ViewNode => {
      const sprint = live.snapshots.find(({ id }) => node.id === `sprint/${id}`);
      if (!sprint) return node;
      const running = [...sprint.states.values()].some(({ state }) => state === 'running' || state === 'checking' || state === 'paused');
      const closed = closedEntry(sprint);
      const report = closedReport(sprint);
      const activity = sprintActivity(sprint);
      const record = (row: ViewNode): ViewNode => {
        const sprintTask = row.kind === 'sprint-task' || row.kind === 'sprint-task-waiting';
        const label = sprintTask ? sprint.plan?.byId.get(row.code ?? '')?.title ?? row.label
          : row.id.endsWith('/commit') ? 'Recorded commit'
            : row.kind === 'sprint-check' ? 'Acceptance check' : row.label;
        const taskId = /^sprint\/[^/]+\/task\/([^/]+)/.exec(row.id)?.[1] ?? (row.kind === 'sprint-event' ? row.code : undefined);
        const state = taskId && sprint.states.get(taskId);
        const contexts = report ? ['sprint-report'] : [];
        const hold = sprintTask && taskId && canOrderTask(sprint, live.statuses.get(sprint.id), taskId, 'hold', !!closed);
        if (hold) contexts.push('sprint-hold');
        if (sprintTask && taskId && state && sprintDiff(state.state, activity.get(taskId)?.run?.base_commit, state.commit)) {
          contexts.push('sprint-diff');
        }
        const technical = row.kind === 'sprint-check' || row.id.endsWith('/step') || row.id.includes('/commits');
        const mapped: ViewNode = {
          ...row, label, contexts, sprintTarget: { sprint: sprint.id, task: taskId },
          description: row.kind === 'sprint-check' ? row.label : technical ? undefined : row.description,
          children: row.children?.map(record),
        };
        if (hold) this.#holdRows.set(mapped, live.root);
        return mapped;
      };
      return {
        ...node, label: 'Sprint activity', contexts: [...(running ? ['running'] : []), ...(report ? ['sprint-report'] : [])],
        description: projectName ? [projectName, node.description].filter(Boolean).join(' · ') : node.description,
        sprintTarget: { sprint: sprint.id }, children: node.children?.map(record),
      };
    }) : [];
    this.tree.set([
      ...nodes.filter((node) => node.contexts?.includes('running')),
      ...nodes.filter((node) => !node.contexts?.includes('running')),
    ], live?.root);
  }

  dispose(): void {
    this.tree.dispose();
  }
}

// The order command for a waiting task, copied for the human to run (the view never orders anything).
export async function copyOrderCommand(live: LiveSprint | undefined, input: unknown): Promise<string | undefined> {
  const node = input as Partial<ViewNode> | undefined;
  const id = typeof node?.id === 'string' ? /^sprint\/([^/]+)\/task\/([^/]+)$/.exec(node.id) : null;
  if (!live || !id) return undefined;
  const snapshot = live.snapshots.find((s) => s.id === id[1]);
  if (!snapshot?.plan || !snapshot.states.has(id[2])) return undefined;
  const command = orderCommand(snapshot.plan.id, id[2]);
  await copyText(command);
  return command;
}
