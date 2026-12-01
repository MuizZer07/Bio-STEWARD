// The Overview tree (M4): the CLI, the report, every gate with its blocking and waived lists, the five counts,
// the worst status and the coverage statement.
import * as vscode from 'vscode';
import { overviewNodes, type ProjectState } from '../model/views';
import { NodeTree } from './tree';

export const OVERVIEW_VIEW = 'bioSteward.overview';

export class OverviewView implements vscode.Disposable {
  readonly tree = new NodeTree();

  update(state: ProjectState, root?: string): void {
    this.tree.set(overviewNodes(state), root);
  }

  dispose(): void {
    this.tree.dispose();
  }
}
