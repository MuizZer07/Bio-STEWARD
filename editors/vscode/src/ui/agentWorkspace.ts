// The Agents group's history panels (RELEASE_v0.27.0_SPEC B01): Handoffs, Sprint History and Token Trends, and the
// Token Trends chart page. The chart is the CLI's SVG shown as an <img> data URI in a webview with no script, no
// command links and no local resources, under a content security policy that allows data images only.
import * as vscode from 'vscode';
import {
  handoffNodes, sprintHistoryNodes, TREND_GROUPING_LABELS, TREND_GROUPINGS, trendNodes, trendSource, type TrendGrouping,
} from '../model/agentWorkspace';
import { fullProblem } from '../model/full';
import { PANELS } from '../model/panels';
import { chartHtml, type ChartImage } from '../model/researchMap';
import { orderProjects } from '../model/today';
import type { Project } from '../project';
import { NodeTree } from './tree';

interface ChartPage {
  readonly panel: vscode.WebviewPanel;
  image?: ChartImage;
}

const trendTitle = (project: Project, by: TrendGrouping) => `Token trend ${TREND_GROUPING_LABELS[by].toLowerCase()} · ${project.name}`;

export class AgentWorkspaceViews implements vscode.Disposable {
  readonly handoffsTree = new NodeTree();
  readonly sprintHistoryTree = new NodeTree();
  readonly trendsTree = new NodeTree();
  readonly #views = [
    vscode.window.createTreeView(PANELS.handoffs.view, { treeDataProvider: this.handoffsTree, showCollapseAll: true }),
    vscode.window.createTreeView(PANELS.sprintHistory.view, { treeDataProvider: this.sprintHistoryTree, showCollapseAll: true }),
    vscode.window.createTreeView(PANELS.tokenTrends.view, { treeDataProvider: this.trendsTree, showCollapseAll: true }),
  ];
  readonly #pages = new Map<Project, ChartPage>();

  update(projects: readonly Project[], trusted: boolean): void {
    const empty = !trusted ? 'untrusted' : projects.length ? '' : 'none';
    for (const key of ['handoffsEmpty', 'sprintHistoryEmpty', 'tokenTrendsEmpty']) {
      void vscode.commands.executeCommand('setContext', `bioSteward.${key}`, empty);
    }
    const ordered = trusted ? orderProjects(projects.filter((p) => p.state.trusted), (p) => p.state.audit, (p) => p.state.next) : [];
    this.handoffsTree.set(handoffNodes(ordered.map((p) => ({
      root: p.root, name: p.name, supported: p.capabilities.sessionHistory, read: p.state.handoffs,
    }))));
    this.sprintHistoryTree.set(sprintHistoryNodes(ordered.map((p) => ({
      root: p.root, name: p.name, supported: p.capabilities.sprintList, read: p.state.sprintHistory,
    }))));
    this.trendsTree.set(trendNodes(ordered.map((p) => ({
      root: p.root, name: p.name, supported: p.capabilities.tokensTrend, read: p.state.tokensTrend,
      image: p.state.tokensTrendImage, by: p.state.tokensTrendBy ?? 'sprint',
    }))));
    for (const [project, page] of this.#pages) {
      if (!ordered.includes(project)) {
        page.panel.dispose();
        continue;
      }
      const read = project.state.tokensTrendImage;
      if (read?.kind === 'ready') this.#render(page, read.doc, trendTitle(project, project.state.tokensTrendBy ?? 'sprint'));
    }
  }

  // The grouping picker: one choice for every open project (the panel shows them together).
  async pickGrouping(projects: readonly Project[]): Promise<TrendGrouping | undefined> {
    const current = projects[0]?.state.tokensTrendBy ?? 'sprint';
    const picked = await vscode.window.showQuickPick(TREND_GROUPINGS.map((by) => ({
      label: TREND_GROUPING_LABELS[by], description: by === current ? 'current' : undefined, detail: trendSource(by), by,
    })), { title: 'Token Trends: group by', placeHolder: 'Group the observed tokens by sprint, agent or day' });
    return picked?.by;
  }

  async showChart(project: Project, current: () => boolean): Promise<vscode.WebviewPanel | undefined> {
    if (!project.capabilities.tokensTrend || !current()) return;
    if (project.state.tokensTrendImage?.kind !== 'ready') await project.refreshTokensTrend();
    if (!current()) return;
    const by = project.state.tokensTrendBy ?? 'sprint';
    const read = project.state.tokensTrendImage;
    if (read?.kind !== 'ready') {
      void vscode.window.showWarningMessage(fullProblem(read?.kind ?? 'none', trendSource(by, 'svg')));
      return;
    }
    let page = this.#pages.get(project);
    if (!page) {
      const panel = vscode.window.createWebviewPanel('bioSteward.tokenTrend', trendTitle(project, by), vscode.ViewColumn.Active, {
        enableScripts: false, enableCommandUris: false, localResourceRoots: [],
      });
      const created: ChartPage = { panel };
      page = created;
      this.#pages.set(project, created);
      panel.onDidDispose(() => {
        if (this.#pages.get(project) === created) this.#pages.delete(project);
      });
    } else page.panel.reveal();
    this.#render(page, read.doc, trendTitle(project, by));
    return page.panel;
  }

  #render(page: ChartPage, image: ChartImage, title: string): void {
    if (page.image === image) return;
    page.panel.title = title;
    page.panel.webview.html = chartHtml(image, title);
    page.image = image;
  }

  dispose(): void {
    for (const page of this.#pages.values()) page.panel.dispose();
    this.#pages.clear();
    for (const view of this.#views) view.dispose();
    this.handoffsTree.dispose();
    this.sprintHistoryTree.dispose();
    this.trendsTree.dispose();
  }
}
