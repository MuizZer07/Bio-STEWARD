// W01 (RELEASE_v0.25.0_SPEC): the Papers and Talks views of the Publication group, and the paper pins.
import * as vscode from 'vscode';
import { PANELS } from '../model/panels';
import { papersNodes, pinKey, talksNodes } from '../model/publication';
import { orderProjects } from '../model/today';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';
import { NodeTree } from './tree';

export const PINS_KEY = 'bioSteward.papers.pinned';

// The papers the user pinned, kept per machine in VS Code's global state (never written to the repository, and not
// synchronised: the key is not passed to setKeysForSync). Each entry is pinKey(project folder, paper name).
export class PaperPins implements vscode.Disposable {
  #pins: ReadonlySet<string>;
  readonly #changed = new vscode.EventEmitter<void>();
  readonly onDidChange = this.#changed.event;

  constructor(private readonly memento: vscode.Memento) {
    const stored = memento.get<unknown>(PINS_KEY);
    this.#pins = new Set(Array.isArray(stored) ? stored.filter((key): key is string => typeof key === 'string') : []);
  }

  has(key: string): boolean {
    return this.#pins.has(key);
  }

  async set(root: string, name: string, pinned: boolean): Promise<boolean> {
    const key = pinKey(root, name);
    if (this.#pins.has(key) === pinned) return false;
    const next = new Set(this.#pins);
    if (pinned) next.add(key);
    else next.delete(key);
    this.#pins = next;
    await this.memento.update(PINS_KEY, [...next]);
    this.#changed.fire();
    return true;
  }

  dispose(): void {
    this.#changed.dispose();
  }
}

const trustedProjects = (projects: readonly Project[], trusted: boolean) =>
  trusted ? orderProjects(projects.filter((p) => p.state.trusted), (p) => p.state.audit, (p) => p.state.next) : [];

export class PapersView implements vscode.Disposable {
  readonly tree = new NodeTree();
  readonly #view = vscode.window.createTreeView<ViewNode>(PANELS.papers.view, {
    treeDataProvider: this.tree, showCollapseAll: true,
  });

  constructor(private readonly pins: PaperPins) {}

  update(projects: readonly Project[], trusted: boolean): void {
    const emptyKey = !trusted ? 'untrusted' : projects.length ? '' : 'none';
    void vscode.commands.executeCommand('setContext', 'bioSteward.papersEmpty', emptyKey);
    this.tree.set(papersNodes(trustedProjects(projects, trusted).map((p) => ({
      root: p.root, name: p.name, supported: p.capabilities.paperStatus, papers: p.state.papers,
      pinned: (key: string) => this.pins.has(key),
    }))));
  }

  dispose(): void {
    this.#view.dispose();
    this.tree.dispose();
  }
}

export class TalksView implements vscode.Disposable {
  readonly tree = new NodeTree();
  readonly #view = vscode.window.createTreeView<ViewNode>(PANELS.talks.view, {
    treeDataProvider: this.tree, showCollapseAll: true,
  });

  update(projects: readonly Project[], trusted: boolean): void {
    const emptyKey = !trusted ? 'untrusted' : projects.length ? '' : 'none';
    void vscode.commands.executeCommand('setContext', 'bioSteward.talksEmpty', emptyKey);
    this.tree.set(talksNodes(trustedProjects(projects, trusted).map((p) => ({
      root: p.root, name: p.name, supported: p.capabilities.talkStatus, talks: p.state.talks,
    }))));
  }

  dispose(): void {
    this.#view.dispose();
    this.tree.dispose();
  }
}
