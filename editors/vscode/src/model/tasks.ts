import { escapesRoot, globRegExp } from './globs';
import { parseToml, type TomlTable } from './toml';
import { fullProblem, type BoardDocument, type BoardTask, type FullRead } from './full';
import { newestFirst } from './order';
import type { ViewNode } from './views';

// Match the paths task board reads, including its default when [tasks] is absent.
export function taskWatchPatterns(toml: string): readonly RegExp[] {
  try {
    const tasks = parseToml(toml).tasks as TomlTable | undefined;
    if (tasks === undefined) return [globRegExp('development/tasks/**/*.md')];
    const patterns = [tasks.board, ...(Array.isArray(tasks.specs) ? tasks.specs : []),
      ...(Array.isArray(tasks.archive) ? tasks.archive : [])];
    return patterns.flatMap((path) => typeof path === 'string' && path && !escapesRoot(path) ? [globRegExp(path)] : []);
  } catch {
    return [];
  }
}

export interface TasksInput {
  readonly root: string;
  readonly name: string;
  readonly taskChanges?: ReadonlyMap<string, string>;
  readonly board?: FullRead<BoardDocument>;
}

// ── P3 full form: the CLI's task board (E04) ────────────────────────────────────────────────────────────────

export const BOARD_SOURCE = 'steward task board';
export const BOARD_NOTE = 'The tasks steward task board reads from the project\'s task records: each one\'s status, ' +
  'owner, implementer, newest recorded window, stale mark (from the same rule as steward tidy), and whether it is ' +
  'closed or archived, in the CLI\'s words. Open tasks come first; in each group the latest change (of the task file) ' +
  'comes first, then the highest ID.';

// Open, closed and archived, each newest first: the file's latest change (from the task files listing, where it has
// the file), then the ID, highest first.
export function orderBoard(board: BoardDocument, changed?: ReadonlyMap<string, string>):
  { open: BoardTask[]; closed: BoardTask[]; archived: BoardTask[] } {
  const sorted = newestFirst(board.tasks, (task) => changed?.get(task.path), (task) => task.id);
  return {
    open: sorted.filter((task) => !task.closed && !task.archived),
    closed: sorted.filter((task) => task.closed && !task.archived),
    archived: sorted.filter((task) => task.archived),
  };
}

export function boardTaskDescription(task: BoardTask): string {
  return [
    task.status,
    ...(task.closed ? ['closed'] : []),
    ...(task.archived ? ['archived'] : []),
    ...(task.stale ? ['stale'] : []),
    ...(task.owner ? [`owner ${task.owner}`] : []),
    ...(task.implementer ? [`implementer ${task.implementer}`] : []),
    ...(task.window ? [task.window.open ? 'window open' : `window ${task.window.source}`] : []),
  ].join(' · ');
}

function boardNode(root: string, task: BoardTask, prefix: string): ViewNode {
  const tooltip = [
    task.path,
    `Status: ${task.status}`,
    ...(task.owner ? [`Owner: ${task.owner}`] : []),
    ...(task.implementer ? [`Implementer: ${task.implementer}`] : []),
    ...(task.window ? [`Window: ${task.window.open ? 'open' : 'closed'} (${task.window.source}, started ${task.window.start}${task.window.end ? `, ended ${task.window.end}` : ''})`] : []),
    ...(task.stale ? [`Stale: ${task.stale_reason ?? 'marked stale by steward tidy'}`] : []),
    `From ${BOARD_SOURCE}. Click to open the task file.`,
  ].join('\n');
  const icon = task.closed
    ? { codicon: 'pass', tone: 'passed' as const }
    : task.stale
      ? { codicon: 'warning', tone: 'warning' as const }
      : { codicon: 'tasklist' };
  return {
    id: `${prefix}/${task.path}`, kind: 'task-file', label: `${task.id} · ${basename(task.path)}`,
    description: boardTaskDescription(task),
    tooltip,
    icon,
    command: 'openTaskFile', path: `${root}/${task.path}`, root, code: task.id,
  };
}

function boardNodes(input: TasksInput, board: BoardDocument, prefix: string): ViewNode[] {
  if (!board.tasks.length) {
    return [{ id: `${prefix}/none`, kind: 'task-note', label: 'No tasks', description: `${BOARD_SOURCE} lists none`,
      tooltip: board.board ? `The board ${board.board} lists no task files.` : 'No task files match the [tasks] specs.' }];
  }
  const { open, closed, archived } = orderBoard(board, input.taskChanges);
  const group = (key: string, label: string, rows: readonly BoardTask[], icon: string): ViewNode => ({
    id: `${prefix}/${key}`, kind: 'task-group', label: `${label} (${rows.length})`, description: BOARD_SOURCE,
    tooltip: `${label} tasks, as ${BOARD_SOURCE} reports them, newest first.`, icon: { codicon: icon }, expanded: false,
    children: rows.map((task) => boardNode(input.root, task, `${prefix}/${key}`)),
  });
  return [
    ...open.map((task) => boardNode(input.root, task, `${prefix}/open`)),
    ...(closed.length ? [group('closed', 'Closed', closed, 'pass')] : []),
    ...(archived.length ? [group('archived', 'Archived', archived, 'archive')] : []),
  ];
}

const basename = (path: string) => path.slice(path.lastIndexOf('/') + 1);

function projectNodes(input: TasksInput, prefix: string): ViewNode[] {
  const { board } = input;
  if (board?.kind === 'ready') return boardNodes(input, board.doc, prefix);
  return [{ id: `${prefix}/board`, kind: 'task-note', label: fullProblem(board?.kind ?? 'none', BOARD_SOURCE),
    command: 'showLog' }];
}

function summary(input: TasksInput): string {
  if (input.board?.kind !== 'ready') return fullProblem(input.board?.kind ?? 'none', BOARD_SOURCE);
  const { open, closed, archived } = orderBoard(input.board.doc, input.taskChanges);
  const staleCount = open.filter((task) => task.stale).length;
  return `${open.length} open${staleCount ? ` (${staleCount} stale)` : ''} · ${closed.length} closed${archived.length ? ` · ${archived.length} archived` : ''}`;
}

export function tasksNodes(inputs: readonly TasksInput[]): ViewNode[] {
  if (!inputs.length) return [];
  const note: ViewNode = {
    id: 'tasks/source', kind: 'task-note', label: 'Tasks', description: `${BOARD_SOURCE} · latest change first`,
    tooltip: BOARD_NOTE, icon: { codicon: 'info', tone: 'info' },
  };
  if (inputs.length === 1) return [note, ...projectNodes(inputs[0], `tasks/${inputs[0].root}`)];
  return [note, ...inputs.map((input): ViewNode => ({
    id: `tasks/${input.root}`, kind: 'task-project', label: input.name, description: summary(input),
    tooltip: input.root, icon: { codicon: 'folder' }, expanded: true, children: projectNodes(input, `tasks/${input.root}`),
  }))];
}

export function windowCandidates(board: TasksInput['board'], changed?: ReadonlyMap<string, string>): BoardTask[] {
  if (board?.kind !== 'ready') return [];
  const { open, closed } = orderBoard(board.doc, changed);
  const seen = new Set<string>();
  return [...open, ...closed].filter(({ id }) => !seen.has(id) && seen.add(id));
}
