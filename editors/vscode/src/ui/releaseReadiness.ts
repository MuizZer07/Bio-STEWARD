import { lstat } from 'node:fs/promises';
import { join } from 'node:path';
import * as vscode from 'vscode';
import { orderProjects } from '../model/today';
import { readinessFix, releaseReadinessNodes, type ReadinessProject } from '../model/releaseReadiness';
import { PANELS } from '../model/panels';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';
import { copyText } from './clipboard';
import { NodeTree } from './tree';

type ConfirmCopy = (command: string, root: string) => Thenable<boolean>;

async function confirmCopy(command: string, root: string): Promise<boolean> {
  const answer = await vscode.window.showInformationMessage('Copy release readiness command?', {
    modal: true, detail: `Project folder: ${root}\n\n${command}`,
  }, 'Copy Command');
  return answer === 'Copy Command';
}

async function missingChangelog(root: string, path: string): Promise<boolean> {
  if (path !== 'CHANGELOG.md') return false;
  try {
    await lstat(join(root, path));
    return false;
  } catch (error) {
    return (error as NodeJS.ErrnoException).code === 'ENOENT';
  }
}

export class ReleaseReadinessView implements vscode.Disposable {
  readonly tree = new NodeTree();
  #displayed: readonly ReadinessProject[] = [];
  readonly #view = vscode.window.createTreeView(PANELS.releaseReadiness.view, { treeDataProvider: this.tree });

  update(projects: readonly Project[], trusted: boolean): void {
    const empty = !trusted ? 'untrusted' : projects.length ? '' : 'none';
    void vscode.commands.executeCommand('setContext', 'bioSteward.releaseReadinessEmpty', empty);
    const ordered = trusted ? orderProjects(projects.filter((p) => p.state.trusted), (p) => p.state.audit, (p) => p.state.next) : [];
    const inputs = ordered.map((project) => ({
      root: project.root, name: project.name, supported: project.capabilities.releaseReadiness,
      read: project.state.releaseReadiness,
    }));
    if (inputs.length === this.#displayed.length && inputs.every((input, index) => {
      const shown = this.#displayed[index];
      return input.root === shown.root && input.name === shown.name &&
        input.supported === shown.supported && input.read === shown.read;
    })) return;
    this.#displayed = inputs;
    this.tree.set(releaseReadinessNodes(inputs));
  }

  async fix(project: Project, node: ViewNode, action: 'file' | 'command', current: () => boolean,
    open: (path: string) => Promise<vscode.Uri | undefined>, confirm: ConfirmCopy = confirmCopy): Promise<vscode.Uri | void> {
    const read = project.state.releaseReadiness;
    const stillCurrent = () => current() && project.state.releaseReadiness === read;
    if (!stillCurrent() || !this.#displayed.some((entry) => entry.root === project.root && entry.read === read) || !this.tree.has(node) || this.tree.rootFor(node) !== project.root ||
        node.kind !== 'release-readiness-item' || read?.kind !== 'ready') return;
    const item = read.doc.items.find(({ id }) => id === node.code);
    if (!item?.fix || readinessFix(item) !== action) return;
    if (action === 'file') {
      const missing = await missingChangelog(project.root, item.fix);
      if (!stillCurrent()) return;
      if (!missing) return open(item.fix);
      const draft = vscode.Uri.file(join(project.root, item.fix)).with({ scheme: 'untitled' });
      await vscode.window.showTextDocument(draft);
      return draft;
    }
    if (await confirm(item.fix, project.root) && stillCurrent()) {
      await copyText(item.fix);
    }
  }

  dispose(): void {
    this.#displayed = [];
    this.#view.dispose();
    this.tree.dispose();
  }
}
