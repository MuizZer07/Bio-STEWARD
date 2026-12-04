import { randomUUID } from 'node:crypto';
import * as vscode from 'vscode';
import { escapeHtml } from '../model/events';
import { scriptFreeStyle } from '../model/webviewStyle';
import type { sprintSummary } from '../model/sprintSummary';
import type { DetailsView } from './preview';

export const SPRINT_PAGE_ACTION = 'bioSteward.sprint.summaryAction';
export const SPRINT_SUMMARY_VIEW = 'bioSteward.sprintSummary';

type Link = { readonly text: string; readonly open: () => Promise<unknown> };
type Summary = ReturnType<typeof sprintSummary>;

export class SprintSummaryView implements vscode.Disposable {
  #panel?: vscode.WebviewPanel;
  #links = new Map<string, Link>();

  constructor(private readonly details: DetailsView) {}

  get html(): string | undefined {
    return this.#panel?.webview.html;
  }

  act(key: unknown): Promise<unknown> | undefined {
    return typeof key === 'string' ? this.#links.get(key)?.open() : undefined;
  }

  show(summary: Summary, taskLinks: (id: string) => readonly Link[], links: Link[], raw?: Link): vscode.Uri {
    const { title, facts, tasks } = summary;
    if (!this.#panel) {
      const panel = this.#panel = vscode.window.createWebviewPanel(SPRINT_SUMMARY_VIEW, title, vscode.ViewColumn.Active, {
        enableScripts: false, enableCommandUris: [SPRINT_PAGE_ACTION], localResourceRoots: [],
      });
      panel.onDidDispose(() => {
        this.#panel = undefined;
        this.#links.clear();
      });
    }
    this.#links.clear();
    const link = (action: Link) => {
      const key = randomUUID();
      this.#links.set(key, action);
      const args = encodeURIComponent(JSON.stringify([key]));
      return `<a class="action" href="command:${SPRINT_PAGE_ACTION}?${args}">${escapeHtml(action.text)}</a>`;
    };
    const paragraphs = (lines: readonly string[]) => lines.map((line) => `<p>${escapeHtml(line)}</p>`).join('');
    const focused = tasks.length === 1 && tasks[0].title === title;
    this.#panel.title = title;
    this.#panel.webview.html = `<!doctype html><html lang="en"><head><meta charset="utf-8">${scriptFreeStyle()}</head><body>`
      + `<h1>${escapeHtml(title)}</h1>${paragraphs(facts)}${links.map(link).join(' ')}`
      + tasks.map((task) => `<section>${focused ? '' : `<h2>${escapeHtml(task.title)}</h2>`}`
        + `${paragraphs(task.facts)}${taskLinks(task.id).map(link).join(' ')}</section>`).join('')
      + (raw ? `<details><summary>Technical details</summary><p>${link(raw)}</p></details>` : '') + '</body></html>';
    this.#panel.reveal();
    const text = (value: string) => value.split(/\r?\n/).map((line) => `    ${line}`).join('\n');
    return this.details.remember(title, [text(title), ...facts.map(text),
      ...tasks.flatMap((task) => [text(task.title), ...task.facts.map(text)])].join('\n\n'));
  }

  dispose(): void {
    this.#panel?.dispose();
    this.#links.clear();
  }
}
