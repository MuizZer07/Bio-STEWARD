import * as vscode from 'vscode';
import { pathNodes, reviewsNodes } from '../model/pathReview';
import { orderProjects } from '../model/today';
import type { Project } from '../project';
import { NodeTree } from './tree';

export class PublicationView implements vscode.Disposable {
  readonly tree = new NodeTree();

  constructor(private readonly panel: 'path' | 'reviews') {}

  update(projects: readonly Project[], trusted: boolean): void {
    const emptyKey = !trusted ? 'untrusted' : projects.length ? '' : 'none';
    void vscode.commands.executeCommand('setContext', `bioSteward.${this.panel}Empty`, emptyKey);
    const ordered = trusted ? orderProjects(projects.filter((p) => p.state.trusted), (p) => p.state.audit, (p) => p.state.next) : [];
    this.tree.set(this.panel === 'path' ? pathNodes(ordered.map((p) => ({
      root: p.root, name: p.name, path: p.state.publicationPath,
    }))) : reviewsNodes(ordered.map((p) => ({
      root: p.root, name: p.name, reviews: p.state.reviews,
 impacts: p.state.reviewImpacts,
    }))));
  }

  dispose(): void {
    this.tree.dispose();
  }
}
