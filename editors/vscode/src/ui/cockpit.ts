import { lstat, readdir } from 'node:fs/promises';
import { basename, dirname, join, relative, sep } from 'node:path';
import * as vscode from 'vscode';
import { unlinkedFile, unlinkedFolder } from '../cli/paths';
import { TOOLS, toolCommand, toolContext, toolView, type Tool } from '../model/cockpit';
import { parseToml, type TomlTable, type TomlValue } from '../model/toml';
import type { ViewNode } from '../model/views';
import { readBounded } from '../sprints';
import { NodeTree } from './tree';

export const MORE_TOOLS = 'bioSteward.moreTools';
export const CLOSE_TOOL = 'bioSteward.closeTool';
export const UPDATE_HANDOFF = 'bioSteward.session.updateHandoff';
export const RELEASE_TAB = 'bioSteward.releaseReadiness.focus';
export const FIRST_CHECK = 'bioSteward.runFirstCheck';

export interface SidebarFiles {
  readonly project: boolean;
  readonly work: boolean;
  readonly pending: boolean;
  readonly paper: boolean;
  readonly talk: boolean;
}

const empty = { project: false, work: false, pending: false, paper: false, talk: false };
const table = (value: TomlValue | undefined): TomlTable =>
  value && typeof value === 'object' && Object.getPrototypeOf(value) === null ? value as TomlTable : {};

async function smallText(root: string, relativePath: string): Promise<string> {
  const path = await unlinkedFile(root, relativePath);
  if (!path) return '';
  const read = await readBounded(dirname(path), basename(path), 256 * 1024);
  return 'text' in read ? read.text : '';
}

function config(text: string): TomlTable {
  try {
    return parseToml(text);
  } catch {
    return {};
  }
}

async function hasFile(root: string, folder: string, pattern: RegExp): Promise<boolean> {
  const path = await unlinkedFolder(root, folder);
  const entries = path ? await readdir(path, { withFileTypes: true }).catch(() => []) : [];
  return entries.some((entry) => entry.isFile() && pattern.test(entry.name));
}

export async function sidebarFiles(root: string, trusted: boolean): Promise<SidebarFiles> {
  const project = await lstat(join(root, 'steward.toml')).then((stat) => stat.isFile(), () => false);
  if (!project || !trusted) return { ...empty, project };
  const values = config(await smallText(root, 'steward.toml'));
  const tasks = table(values.tasks);
  const specs = Array.isArray(tasks.specs) ? tasks.specs.filter((spec): spec is string =>
    typeof spec === 'string' && !spec.startsWith('/') && !spec.split('/').includes('..')) : [];
  const [pending, taskFile, sprint, milestone, customTasks, board] = await Promise.all([
    hasFile(root, '.steward/pending', /\.txt$/),
    vscode.workspace.findFiles(new vscode.RelativePattern(root, 'development/tasks/**/*.md'), null, 1),
    hasFile(root, 'development/sprints', /\.(toml|jsonl)$/),
    unlinkedFile(root, 'development/milestones.toml'),
    Promise.all(specs.map((spec) => vscode.workspace.findFiles(new vscode.RelativePattern(root, spec), null, 1))),
    typeof tasks.board === 'string' ? unlinkedFile(root, tasks.board) : undefined,
  ]);
  return {
    project, pending, work: Boolean(taskFile.length || sprint || milestone || board || customTasks.some((files) => files.length)),
    paper: Object.values(table(values.paper)).some((value) => Object.keys(table(value)).length > 0),
    talk: Object.values(table(values.talk)).some((value) => Object.keys(table(value)).length > 0),
  };
}

export async function declaresVersion(root: string): Promise<boolean> {
  const pyproject = config(await smallText(root, 'pyproject.toml'));
  const version = table(pyproject.project).version;
  if (typeof version === 'string' && version.trim()) return true;
  if (/^version:\s*["']?[^"'\s#]+/m.test(await smallText(root, 'CITATION.cff'))) return true;
  for (const path of ['plugin/.claude-plugin/plugin.json', '.claude-plugin/plugin.json']) {
    try {
      const manifest = JSON.parse(await smallText(root, path));
      if (typeof manifest?.version === 'string' && manifest.version.trim()) return true;
    } catch {
      // No version in this manifest.
    }
  }
  const name = table(pyproject.project).name;
  const packageName = typeof name === 'string' ? name.replace(/[-.]+/g, '_').toLowerCase() : '';
  const candidates = await vscode.workspace.findFiles(new vscode.RelativePattern(root, 'src/*/__init__.py'), null, 32);
  const paths = candidates.map((uri) => relative(root, uri.fsPath).split(sep).join('/'));
  const wheel = table(table(table(table(table(pyproject.tool).hatch).build).targets).wheel);
  if (Array.isArray(wheel.packages)) {
    for (const path of wheel.packages) if (typeof path === 'string') paths.push(`${path.replace(/\/$/, '')}/__init__.py`);
  }
  if (/^\w+$/.test(packageName)) paths.push(`${packageName}/__init__.py`, `src/${packageName}/__init__.py`);
  return (await Promise.all(paths.map((path) => smallText(root, path))))
    .some((source) => /^__version__\s*(?::\s*str\s*)?=\s*["'][^"']+/m.test(source));
}

// Each source retains ownership of its rows for command validation.
export class CombinedView implements vscode.Disposable {
  readonly tree = new NodeTree();
  readonly view: vscode.TreeView<ViewNode>;
  readonly #subscriptions: vscode.Disposable[];

  constructor(id: string, sources: readonly NodeTree[], nodes: () => readonly ViewNode[]) {
    this.view = this.tree.createView(id, { showCollapseAll: true });
    const update = () => this.tree.set(nodes());
    this.#subscriptions = sources.map((source) => source.onDidChangeTreeData(update));
    update();
  }

  dispose(): void {
    this.#subscriptions.forEach((subscription) => subscription.dispose());
    this.view.dispose();
    this.tree.dispose();
  }
}

export function section(id: string, label: string, children: readonly ViewNode[]): ViewNode[] {
  return children.length ? [{ id, label, children, kind: 'shell-section' }] : [];
}

interface ToolPick extends vscode.QuickPickItem {
  readonly command?: string;
}

export type ToolPicker = (pick: (items: readonly ToolPick[]) => Thenable<ToolPick | undefined>) => Promise<void>;

const pick = (label: string, description: string, command: string): ToolPick => ({ label, description, command });
const tool = (id: Tool, description: string, label: string = TOOLS[id]) => pick(label, description, toolCommand(id));

export function moreTools(hasVersion: boolean): ToolPick[] {
  const group = (label: string): ToolPick => ({ label, kind: vscode.QuickPickItemKind.Separator });
  return [
    group('Session'),
    pick('Where am I?', 'See what changed since your last session.', 'bioSteward.whereAmI'),
    pick('Copy brief for your agent', 'Copy the current project summary and next steps.', 'bioSteward.whereAmI.copyBrief'),
    pick('Update handoff', 'Open a terminal to record where you left off.', UPDATE_HANDOFF),
    group('Plan and track'),
    tool('plans', 'See the progress and source of each plan.'),
    tool('timeline', 'See what happened and when.'),
    tool('drift', 'See which milestones are coming up or behind schedule.', 'Milestones and Drift'),
    tool('decisions', 'Open the record of decisions.'),
    tool('validation', 'See how research claims were checked.'),
    group('Research'),
    tool('researchMap', 'See how questions, evidence and outputs connect.'),
    tool('charts', 'Open figures drawn from the research records.'),
    tool('researchRecords', 'Find decisions and checks recorded during research.', 'Research Records'),
    tool('studies', 'Review the recorded inputs for each study.'),
    group('Agents'),
    tool('workerAvailability', 'See which workers have blackouts and which are active in this project.'),
    tool('skills', 'See the working rules installed for your agents.'),
    tool('handoffs', 'Read what agents left for the next session.'),
    tool('sprintHistory', 'Review the outcomes of earlier sprints.'),
    tool('tokens', 'Review token use for each task.'),
    tool('tokenTrends', 'Compare token use over time.'),
    ...(hasVersion ? [group('Release'), pick('Prepare release', 'Open the release checklist.', RELEASE_TAB)] : []),
  ];
}

export class ToolsPanel {
  #active: Tool | undefined;
  #pending = Promise.resolve();

  get active(): Tool | undefined {
    return this.#active;
  }

  show(tool?: Tool): Promise<void> {
    const update = async () => {
      if (this.#active && this.#active !== tool) {
        await vscode.commands.executeCommand('setContext', toolContext(this.#active), false);
      }
      this.#active = tool;
      if (tool) {
        await vscode.commands.executeCommand('setContext', toolContext(tool), true);
        await vscode.commands.executeCommand(`${toolView(tool)}.focus`);
      }
    };
    const next = this.#pending.then(update);
    this.#pending = next.catch(() => {});
    return next;
  }
}
