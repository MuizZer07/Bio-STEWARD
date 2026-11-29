import * as vscode from 'vscode';
import { PANELS } from '../model/panels';
import { recordsNodes, type RecordsPanel } from '../model/records';
import { orderProjects } from '../model/today';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';
import { NodeTree } from './tree';

export class RecordsView implements vscode.Disposable {
  readonly tree = new NodeTree();
  readonly #view: vscode.TreeView<ViewNode>;

  constructor(readonly panel: RecordsPanel) {
    this.#view = vscode.window.createTreeView(PANELS[panel].view, { treeDataProvider: this.tree, showCollapseAll: true });
  }

  update(projects: readonly Project[], trusted: boolean): void {
    const empty = !trusted ? 'untrusted' : projects.length ? '' : 'none';
    void vscode.commands.executeCommand('setContext', `bioSteward.${this.panel}Empty`, empty);
    const ordered = trusted ? orderProjects(projects.filter((p) => p.state.trusted), (p) => p.state.audit, (p) => p.state.next) : [];
    this.tree.set(recordsNodes(this.panel, ordered.map((p) => ({
      root: p.root, name: p.name, supported: p.capabilities[this.panel],
      researchRecords: p.state.researchRecords, studies: p.state.studies, recordPaths: p.state.recordPaths,
    }))));
  }

  dispose(): void {
    this.#view.dispose();
    this.tree.dispose();
  }
}
