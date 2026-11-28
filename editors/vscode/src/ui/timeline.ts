// V01 Timeline and Schedule (RELEASE_v0.24.0_SPEC): the Timeline panel of the Direction group shows `steward timeline
// --events --format json`, newest first, grouped by month, each event opening its source; with several projects open,
// one timeline across them (`--all-projects`). Show Schedule opens a page with the SVG the CLI draws, as an image (no
// script can run), and its text alternative. Nothing here computes a date or a state.
import { realpath } from 'node:fs/promises';
import { normalize } from 'node:path';
import * as vscode from 'vscode';
import { projectFolder, scheduleHtml, timelineNodes, type EventsInput, type Schedule } from '../model/events';
import { fullProblem, type FullRead } from '../model/full';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';
import { NodeTree } from './tree';

export const TIMELINE_VIEW = 'bioSteward.timeline';
export const TIMELINE_REFRESH_COMMAND = 'bioSteward.timeline.refresh';
export const SHOW_SCHEDULE_COMMAND = 'bioSteward.timeline.showSchedule';

export class TimelineView implements vscode.Disposable {
  readonly tree = new NodeTree();
  readonly #view: vscode.TreeView<ViewNode>;
  #generation = 0;

  constructor() {
    this.#view = vscode.window.createTreeView(TIMELINE_VIEW, { treeDataProvider: this.tree, showCollapseAll: true });
  }

  // Every project in one timeline, in the order the projects are open. Resolves when the tree is set.
  async update(projects: readonly Project[], trusted: boolean): Promise<void> {
    const generation = ++this.#generation;
    const emptyKey = !projects.length ? 'none' : trusted ? '' : 'untrusted';
    void vscode.commands.executeCommand('setContext', 'bioSteward.timelineEmpty', emptyKey);
    if (!trusted || !projects.length) {
      this.tree.set([]);
      return;
    }
    const open = projects.filter((project) => project.state.trusted);
    const inputs: EventsInput[] = open.map((project) => ({
      root: project.root, name: project.name, read: project.state.events,
      supported: project.state.cli.kind !== 'ready' || project.capabilities.timelineEvents,
    }));
    const canonical = await canonicalFolders(inputs);
    if (generation !== this.#generation) return;
    this.tree.set(timelineNodes(inputs, { canonical: (folder) => canonical.get(folder) ?? folder }));
  }

  dispose(): void {
    this.#view.dispose();
    this.tree.dispose();
  }
}

// The open roots and the folders the documents name, as the file system resolves them (macOS /tmp is /private/tmp),
// so a project open in this window and named by another project's exchange is recognised as one project. Only
// `realpath` is called; nothing is read.
async function canonicalFolders(inputs: readonly EventsInput[]): Promise<Map<string, string>> {
  const folders = new Set<string>();
  for (const input of inputs) {
    folders.add(normalize(input.root));
    if (input.read?.kind === 'ready') {
      for (const project of input.read.doc.projects) {
        const folder = projectFolder(input.root, project);
        if (folder) folders.add(folder);
      }
    }
  }
  const pairs = await Promise.all([...folders].map(async (folder) => [folder, await realpath(folder).catch(() => folder)] as const));
  return new Map(pairs);
}

// The project a command acts on: a row's root, a root given as an argument, the only project, or a pick.
async function chooseProject(projects: readonly Project[], input: unknown): Promise<Project | undefined> {
  const root = typeof input === 'string' ? input : typeof input === 'object' && input !== null ? (input as Partial<ViewNode>).root : undefined;
  if (root !== undefined) return projects.find((project) => project.root === root);
  if (projects.length <= 1) return projects[0];
  const picked = await vscode.window.showQuickPick(projects.map((project) => ({
    label: project.name, description: project.root, project,
  })), { title: 'Bio-STEWARD: Show the schedule of… (with the projects its exchange names)' });
  return picked?.project;
}

export interface ScheduleShown {
  readonly project: Project;
  readonly panel: vscode.WebviewPanel;
  readonly html: string;
  readonly schedule: Schedule;
  readonly command: string;
}

// The Schedule page: one per project, reused when it is shown again.
export class SchedulePages implements vscode.Disposable {
  readonly #panels = new Map<string, vscode.WebviewPanel>();
  // The last page shown (for the host tests).
  last: ScheduleShown | undefined;

  async show(projects: readonly Project[], input: unknown): Promise<ScheduleShown | undefined> {
    if (!vscode.workspace.isTrusted) return undefined;
    const project = await chooseProject(projects.filter((candidate) => candidate.state.trusted), input);
    if (!project) return undefined;
    if (project.state.cli.kind === 'ready' && !project.capabilities.timelineEvents) {
      void vscode.window.showInformationMessage('Bio-STEWARD: The schedule needs steward 0.24 or newer (`steward timeline --events ' +
        '--format svg`). Upgrade CLI, then show it again.');
      return undefined;
    }
    const command = `steward timeline --events --format svg${project.allProjects ? ' --all-projects' : ''}`;
    const read: FullRead<Schedule> | undefined = await project.readSchedule();
    if (!read) return undefined;
    if (read.kind !== 'ready') {
      void vscode.window.showWarningMessage(`Bio-STEWARD: No schedule for ${project.name}: ${fullProblem(read.kind, command)}.`);
      return undefined;
    }
    const html = scheduleHtml(read.doc, { project: project.name, command });
    let panel = this.#panels.get(project.root);
    if (!panel) {
      panel = vscode.window.createWebviewPanel('bioSteward.schedule', `Schedule · ${project.name}`, vscode.ViewColumn.Active, {
        enableScripts: false, enableCommandUris: false, localResourceRoots: [],
      });
      const root = project.root;
      panel.onDidDispose(() => this.#panels.delete(root));
      this.#panels.set(root, panel);
    }
    panel.webview.html = html;
    panel.reveal();
    this.last = { project, panel, html, schedule: read.doc, command };
    return this.last;
  }

  dispose(): void {
    for (const panel of this.#panels.values()) panel.dispose();
    this.#panels.clear();
  }
}
