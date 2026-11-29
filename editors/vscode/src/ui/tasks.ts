import * as vscode from 'vscode';
import { unlinkedFile } from '../cli/paths';
import { tasksNodes } from '../model/tasks';
import { orderProjects } from '../model/today';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';
import { NodeTree } from './tree';
import { openFile } from './preview';

export const TASKS_VIEW = 'bioSteward.tasks';
export const TASKS_REFRESH_COMMAND = 'bioSteward.tasks.refresh';
export const OPEN_TASK_FILE_COMMAND = 'bioSteward.tasks.openFile';

export class TasksView implements vscode.Disposable {
  readonly tree = new NodeTree();
  readonly #view: vscode.TreeView<ViewNode>;

  constructor() {
    this.#view = this.tree.createView(TASKS_VIEW, { showCollapseAll: true });
  }

  // Every project, in the Today order (one block each, never mixed).
  update(projects: readonly Project[], trusted: boolean): void {
    const emptyKey = !projects.length ? 'none' : trusted ? '' : 'untrusted';
    void vscode.commands.executeCommand('setContext', 'bioSteward.tasksEmpty', emptyKey);
    if (!trusted || !projects.length) {
      this.tree.set([]);
      return;
    }
    const ordered = orderProjects(projects.filter((project) => project.state.trusted), (project) => project.state.audit, (project) => project.state.next);
    this.tree.set(tasksNodes(ordered.map((project) => ({
      root: project.root, name: project.name, taskChanges: project.state.taskChanges, board: project.state.board,
    }))));
  }

  dispose(): void {
    this.#view.dispose();
    this.tree.dispose();
  }
}

// A row's file, opened only if it is still a task file the panel listed for that project and still a regular file
// inside the project reached without a link and not through `.git` (checked when it is clicked).
export async function openTaskFile(projects: readonly Project[], input: unknown, asText = false): Promise<vscode.Uri | undefined> {
  if (!vscode.workspace.isTrusted || typeof input !== 'object' || input === null) return undefined;
  const { root, path } = input as Partial<ViewNode>;
  const project = projects.find((p) => p.root === root);
  const board = project?.state.board;
  if (!project || !project.state.trusted || typeof path !== 'string') return undefined;
  const listed = (board?.kind === 'ready' ? board.doc.tasks : []).find((task) => `${project.root}/${task.path}` === path);
  if (!listed) return undefined;
  if (!await unlinkedFile(project.root, listed.path)) {
    void vscode.window.showWarningMessage(`Bio-STEWARD: ${listed.path} is no longer a regular file reached without a link. Nothing was opened.`);
    return undefined;
  }
  const uri = vscode.Uri.file(`${project.root}/${listed.path}`);
  await openFile(uri, asText);
  return uri;
}
