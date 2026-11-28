import * as vscode from 'vscode';
import { PANELS } from '../model/panels';
import { plansNodes } from '../model/plans';
import { orderProjects } from '../model/today';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';
import { NodeTree } from './tree';

export class PlansView implements vscode.Disposable {
  readonly tree = new NodeTree();
  readonly #view = vscode.window.createTreeView<ViewNode>(PANELS.plans.view, {
    treeDataProvider: this.tree, showCollapseAll: true,
  });

  update(projects: readonly Project[], trusted: boolean): void {
    const emptyKey = !trusted ? 'untrusted' : projects.length ? '' : 'none';
    void vscode.commands.executeCommand('setContext', 'bioSteward.plansEmpty', emptyKey);
    const ordered = trusted ? orderProjects(projects.filter((p) => p.state.trusted), (p) => p.state.audit, (p) => p.state.next) : [];
    this.tree.set(plansNodes(ordered.map((p) => ({
      root: p.root, name: p.name, supported: p.capabilities.plans, plans: p.state.plans,
    }))));
  }

  dispose(): void {
    this.#view.dispose();
    this.tree.dispose();
  }
}
