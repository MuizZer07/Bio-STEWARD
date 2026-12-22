import { sprintHistoryNodes, type SprintsDocument } from './agentWorkspace';
import { escapesRoot, globRegExp } from './globs';
import { parseToml, type TomlTable } from './toml';
import type { BoardDocument, BoardTask, FullRead } from './full';
import { newestFirst } from './order';
import type { ViewNode } from './views';

const WINDOW_SOURCES: Readonly<Record<string, string>> = {
  'task-tokens': 'task window log', agents: 'agent activity log', sprint: 'sprint log',
};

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

export const priorityTask = (task: BoardTask): boolean =>
  /^(?:blocked|in review|ready for review)(?:$|\s+[—–-]\s|:)/i.test(task.status);

function boardNode(root: string, task: BoardTask): ViewNode {
  const stem = task.path.slice(task.path.lastIndexOf('/') + 1).replace(/\.md$/i, '');
  const title = stem.replace(task.id, '').replace(/^[-_ ]+/, '').replace(/[-_]+/g, ' ') || 'Open task';
  return {
    id: `tasks/${root}/${task.path}`, kind: 'task-file',
    label: title[0].toUpperCase() + title.slice(1), description: task.status === '(none)' ? 'no status yet' : task.status,
    tooltip: [
      task.path,
      ...(task.owner ? [`Owner: ${task.owner}`] : []),
      ...(task.implementer ? [`Implementer: ${task.implementer}`] : []),
      ...(task.window ? [`Time window: ${task.window.open ? 'open' : 'closed'} (${WINDOW_SOURCES[task.window.source] ?? task.window.source})`,
        `Source record: ${task.window.source}`] : []),
      ...(task.stale ? [`Stale: ${task.stale_reason ?? 'This task needs an update.'}`] : []),
    ].join('\n'),
    icon: { codicon: priorityTask(task) ? 'warning' : 'tasklist' },
    command: 'openTaskFile', path: `${root}/${task.path}`, root, code: task.id,
  };
}

export function tasksNodes(inputs: readonly TasksInput[]): ViewNode[] {
  return inputs.flatMap(({ root, name, board, taskChanges }) => {
    if (board?.kind !== 'ready') return [];
    const { open } = orderBoard(board.doc, taskChanges);
    const children = [...open.filter(priorityTask), ...open.filter((task) => !priorityTask(task))]
      .map((task) => boardNode(root, task));
    if (!children.length) return [];
    return inputs.length === 1 ? children : [{
      id: `tasks/${root}`, kind: 'task-project' as const, label: name, root,
      icon: { codicon: 'folder' }, expanded: true, children,
    }];
  });
}

export function pastSprintRows(inputs: readonly { root: string; name: string; read?: FullRead<SprintsDocument> }[]): ViewNode[] {
  return sprintHistoryNodes(inputs.filter(({ read }) => read?.kind === 'ready' && read.doc.sprints.length > 0));
}

export function pastSprintsSection(rows: readonly ViewNode[]): ViewNode[] {
  const count = rows.reduce((total, row) => total + (row.kind === 'sprint-history' ? 1 : row.children?.length ?? 0), 0);
  return count ? [{ id: 'work/past-sprints', kind: 'shell-section', label: `Past sprints (${count})`, children: rows }] : [];
}

export function windowCandidates(board: TasksInput['board'], changed?: ReadonlyMap<string, string>): BoardTask[] {
  if (board?.kind !== 'ready') return [];
  const { open, closed } = orderBoard(board.doc, changed);
  const seen = new Set<string>();
  return [...open, ...closed].filter(({ id }) => !seen.has(id) && seen.add(id));
}
