// A tree view over the pure view-model nodes of src/model/views.ts.
import * as vscode from 'vscode';
import { literal, treeAccessibilityLabel, type Tone, type ViewNode } from '../model/views';
import { isMarkdown } from './preview';

export const OPEN_ROW_COMMAND = 'bioSteward.row.open';

const TONE_COLOURS: Readonly<Record<Tone, string>> = Object.freeze({
  passed: 'testing.iconPassed',
  failed: 'testing.iconFailed',
  warning: 'list.warningForeground',
  info: 'charts.blue',
  disabled: 'disabledForeground',
});

export const COMMANDS: Readonly<Record<NonNullable<ViewNode['command']>, vscode.Command>> = Object.freeze({
  openFolder: { command: 'workbench.action.files.openFolder', title: 'Open a folder' },
  manageTrust: { command: 'workbench.trust.manage', title: 'Manage workspace trust' },
  redetectCli: { command: 'bioSteward.redetect', title: 'Re-detect the command-line tool' },
  showWorkTask: { command: OPEN_ROW_COMMAND, title: 'Open this task in Work' },
  showChecks: { command: 'bioSteward.showOverview', title: 'Open Checks' },
  openHangar: { command: OPEN_ROW_COMMAND, title: 'Open the Hangar' },
  todayList: { command: 'bioSteward.today.openList', title: 'See all…' },
  pullMessages: { command: 'bioSteward.row.exchangePull', title: 'Pull messages' },
  approveRuns: { command: OPEN_ROW_COMMAND, title: 'Put the approval in a terminal' },
  settleMachine: { command: OPEN_ROW_COMMAND, title: 'Put the command for this machine in a terminal' },
  startRun: { command: OPEN_ROW_COMMAND, title: 'Put the start command in a terminal' },
  setupProject: { command: 'bioSteward.openInitWalkthrough', title: 'Set up this project' },
  runFirstCheck: { command: 'bioSteward.runFirstCheck', title: 'Run your first check' },
  installCli: { command: 'bioSteward.installCliHelp', title: 'Install the command-line tool' },
  runCheck: { command: 'bioSteward.runCheck', title: 'Run Check' },
  showLog: { command: 'bioSteward.showLog', title: 'Show Log' },
  checkSkills: { command: 'bioSteward.checkSkills', title: 'Check Skills' },
  installSkills: { command: 'bioSteward.installSkills', title: 'Install Agent Skills…' },
  resume: { command: 'bioSteward.resume', title: 'Resume' },
  showTimeline: { command: 'bioSteward.showTimeline', title: 'Show Milestones' },
  openFile: { command: 'bioSteward.row.open', title: 'Open File' },
  openTokenSettings: { command: 'workbench.action.openSettings', title: 'Open Settings', arguments: ['bioSteward.tokens'] },
  // A task file or a decisions log: opened by a command that checks the file again when it is clicked (U09).
  openTaskFile: { command: 'bioSteward.tasks.openFile', title: 'Open Task File' },
  openDecisionLog: { command: 'bioSteward.decisions.open', title: 'Open Decisions Log' },
  // E04: Tokens: write one agent's log setting (the row names the folder), and start a task window.
  useTokenFolder: { command: 'bioSteward.tokens.useFolder', title: 'Use This Folder' },
  startTokenWindow: { command: 'bioSteward.tokens.startWindow', title: 'Start Task Window…' },
  // E03: notification details page and Upgrade CLI modal.
  openNotification: { command: 'bioSteward.notifications.openDetails', title: 'Open Notification Details' },
  upgradeCli: { command: 'bioSteward.upgradeCli', title: 'Update Command-Line Tool…' },
});

export class NodeTree implements vscode.TreeDataProvider<ViewNode>, vscode.Disposable {
  #view?: vscode.TreeView<ViewNode>;

  get view(): vscode.TreeView<ViewNode> | undefined {
    return this.#view;
  }

  createView(id: string, options: Omit<vscode.TreeViewOptions<ViewNode>, 'treeDataProvider'> = {}): vscode.TreeView<ViewNode> {
    return this.#view = vscode.window.createTreeView(id, { ...options, treeDataProvider: this });
  }

  #normalNodes: readonly ViewNode[] = [];
  #normalRoot?: string;
  #override?: ViewNode;
  #nodes: readonly ViewNode[] = [];
  readonly #roots = new Map<ViewNode, string | undefined>();
  readonly #parents = new Map<string, ViewNode>();
  readonly #changed = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this.#changed.event;

  get nodes(): readonly ViewNode[] {
    return this.#nodes;
  }

  has(node: ViewNode): boolean {
    return this.#roots.has(node);
  }

  rootFor(node: ViewNode): string | undefined {
    return this.#roots.get(node);
  }

  set(nodes: readonly ViewNode[], root?: string): void {
    this.#normalNodes = nodes;
    this.#normalRoot = root;
    if (!this.#override) this.#render(nodes, root);
  }

  setOverride(node?: ViewNode): void {
    if (this.#override?.id === node?.id) return;
    this.#override = node;
    if (node) this.#render([node], node.root);
    else this.#render(this.#normalNodes, this.#normalRoot);
  }

  #render(nodes: readonly ViewNode[], root?: string): void {
    this.#nodes = nodes;
    this.#parents.clear();
    this.#roots.clear();
    const walk = (parent: ViewNode, inheritedRoot?: string) => {
      const projectRoot = parent.root ?? inheritedRoot;
      this.#roots.set(parent, projectRoot);
      for (const child of parent.children ?? []) {
        this.#parents.set(child.id, parent);
        walk(child, projectRoot);
      }
    };
    nodes.forEach((node) => walk(node, root));
    this.#changed.fire();
  }

  getChildren(node?: ViewNode): ViewNode[] {
    return [...(node ? node.children ?? [] : this.#nodes)];
  }

  getParent(node: ViewNode): ViewNode | undefined {
    return this.#parents.get(node.id);
  }

  getTreeItem(node: ViewNode): vscode.TreeItem {
    const state = node.children?.length
      ? node.expanded ? vscode.TreeItemCollapsibleState.Expanded : vscode.TreeItemCollapsibleState.Collapsed
      : vscode.TreeItemCollapsibleState.None;
    const item = new vscode.TreeItem(literal(node.label), state);
    item.id = node.id;
    item.description = node.description === undefined ? undefined : literal(node.description);
    // A plain string tooltip is never rendered as markdown.
    item.tooltip = node.tooltip;
    item.contextValue = node.kind;
    // W01: the row's own words (pinned, unpinned, pdf, export) come right after its kind; the file words stay last.
    if (node.contexts?.length) item.contextValue += ` ${node.contexts.join(' ')}`;
    if (node.icon) {
      item.iconPath = new vscode.ThemeIcon(node.icon.codicon,
        node.icon.tone ? new vscode.ThemeColor(TONE_COLOURS[node.icon.tone]) : undefined);
    }
    if (node.kind === 'today-item' && node.nextKind) item.contextValue += ` ${node.nextKind}`;
    if (node.command && ['showLog', 'runCheck', 'checkSkills', 'installSkills', 'openTokenSettings'].includes(node.command)) {
      item.contextValue += ' next-action';
    }
    if (node.path && node.command && ['openFile', 'openTaskFile', 'openDecisionLog', 'resume'].includes(node.command)) {
      item.contextValue += isMarkdown(node.path) ? ' markdown-file' : ' editor-file';
    }
    // A plan, a paper (its spec) and a talk (its plan) open their source file on click.
    if ((node.kind === 'plan' || node.kind === 'paper' || node.kind === 'talk') && node.anchor?.path) {
      item.contextValue += isMarkdown(node.anchor.path) ? ' markdown-file' : ' editor-file';
    }
    if (!['shell-section', 'today-section', 'today-notifications', 'today-tidy', 'task-project', 'availability-note'].includes(node.kind)
      && (node.kind !== 'verdict' || node.command)
      && (node.kind !== 'availability-worker' || node.command)) item.command = { command: OPEN_ROW_COMMAND, title: node.rerunGate ? `Rerun gate ${node.gate}` : 'Open', arguments: [node] };
    item.accessibilityInformation = { label: node.accessibilityLabel ?? treeAccessibilityLabel(node.label, node.description) };
    return item;
  }

  dispose(): void {
    this.#changed.dispose();
  }
}
