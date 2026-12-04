import * as vscode from 'vscode';
import { orderProjects } from '../model/today';
import { readinessAction, releaseReadinessNodes, staleChecklistMessage, type ReadinessProject } from '../model/releaseReadiness';
import { escapeHtml } from '../model/approvals';
import { scriptFreeStyle } from '../model/webviewStyle';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';
import { NodeTree } from './tree';

export const READINESS_ACTION = 'bioSteward.releaseReadiness.act';
const READINESS_EDITOR = 'bioSteward.releaseReadiness';
const ACTIONS = ['open_file', 'run_check', 'open_sprint'] as const;
export type ReadinessAction = typeof ACTIONS[number];

export class ReleaseReadinessView implements vscode.Disposable {
  readonly tree = new NodeTree();
  #displayed: readonly ReadinessProject[] = [];
  #panel?: vscode.WebviewPanel;
  #generation = 0;
  #items: ViewNode[] = [];
  #staleLink = false;

  get visible(): boolean {
    return this.#panel?.visible ?? false;
  }

  get html(): string | undefined {
    return this.#panel?.webview.html;
  }

  show(): vscode.WebviewPanel {
    if (this.#panel) {
      this.#panel.reveal();
      return this.#panel;
    }
    const panel = this.#panel = vscode.window.createWebviewPanel(READINESS_EDITOR, 'Release Readiness', vscode.ViewColumn.Active, {
      enableScripts: false, enableCommandUris: [READINESS_ACTION], localResourceRoots: [],
    });
    panel.onDidDispose(() => {
      this.#panel = undefined;
      this.#items = [];
      this.#staleLink = false;
      this.#generation++;
    });
    this.#render();
    return panel;
  }

  resolve(index: unknown, generation: unknown, action: unknown): ViewNode | undefined {
    if (!this.#panel || generation !== this.#generation || typeof index !== 'number' || !Number.isSafeInteger(index)
      || (action !== 'open_file' && action !== 'run_check' && action !== 'open_sprint')) return;
    const node = this.#items[index];
    return node?.contexts?.includes(action) ? node : undefined;
  }

  staleLink(): void {
    if (!this.#panel) {
      void vscode.window.showInformationMessage(staleChecklistMessage.closed);
      return;
    }
    this.#staleLink = true;
    this.#render(false);
  }

  #render(refresh = true): void {
    if (!this.#panel) return;
    if (refresh) this.#generation++;
    const generation = this.#generation;
    this.#items = [];
    const render = (node: ViewNode): string => {
      if (node.children) {
        const content = node.children.map(render).join('');
        const title = escapeHtml(node.label);
        return node.kind === 'shell-section' ? `<details><summary>${title}</summary>${content}</details>`
          : `<h2>${title}</h2>${content}`;
      }
      const index = this.#items.push(node) - 1;
      const action = ACTIONS.find((kind) => node.contexts?.includes(kind));
      const link = action ? `<p><a href="command:${READINESS_ACTION}?${encodeURIComponent(JSON.stringify([index, generation, action]))}">${action === 'open_file' ? node.code === 'schemas' ? 'Open schema check script' : node.code === 'versions' ? 'Open version source' : 'Open file' : action === 'run_check' ? 'Run check'
        : node.sprintTarget?.task ? 'Open task summary' : 'Open sprint summary'}</a></p>` : '';
      const body = [node.description, node.details].filter(Boolean).map((part) => `<p>${escapeHtml(part!).replace(/\n/g, '<br>')}</p>`).join('');
      return `<section><h3>${escapeHtml(node.label)}</h3>${body}${link}</section>`;
    };
    this.#panel.webview.html = `<!doctype html><html lang="en"><head><meta charset="utf-8">${scriptFreeStyle()}</head><body><h1>Release Readiness</h1>${this.#staleLink
      ? `<p role="status">${escapeHtml(staleChecklistMessage.panel)}</p>` : ''}${this.tree.nodes.map(render).join('') || '<p>What needs attention before release? Open a trusted project to see its checklist.</p>'}</body></html>`;
  }

  update(projects: readonly Project[], trusted: boolean): void {
    const ordered = trusted ? orderProjects(projects.filter((p) => p.state.trusted), (p) => p.state.audit, (p) => p.state.next) : [];
    const inputs = ordered.map((project) => ({
      root: project.root, name: project.name,
      read: project.state.releaseReadiness,
    }));
    if (inputs.length === this.#displayed.length && inputs.every((input, index) => {
      const shown = this.#displayed[index];
      return input.root === shown.root && input.name === shown.name &&
        input.read === shown.read;
    })) return;
    this.#displayed = inputs;
    this.#staleLink = false;
    this.tree.set(releaseReadinessNodes(inputs));
    this.#render();
  }

  act(project: Project, node: ViewNode, kind: ReadinessAction, current: () => boolean,
    open: (path: string) => Promise<vscode.Uri | undefined>, run: (gate: string) => Promise<unknown>, sprint?: (target: string) => Promise<unknown>): Promise<unknown> | undefined {
    const read = project.state.releaseReadiness;
    if (!current() || !this.#displayed.some((entry) => entry.root === project.root && entry.read === read)
        || !this.tree.has(node) || this.tree.rootFor(node) !== project.root || read?.kind !== 'ready') return;
    const item = read.doc.items.find(({ id }) => id === node.code);
    const action = item && readinessAction(item);
    if (action?.kind !== kind) return;
    return kind === 'open_file' ? open(action.target) : kind === 'run_check' ? run(action.target) : sprint?.(action.target);
  }

  dispose(): void {
    this.#displayed = [];
    this.#panel?.dispose();
    this.tree.dispose();
  }
}
