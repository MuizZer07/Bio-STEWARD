import * as vscode from 'vscode';
import { fullProblem } from '../model/full';
import { PANELS } from '../model/panels';
import { chartHtml, chartNodes, researchMapNodes, RESEARCH_MAP_SVG, type ChartImage } from '../model/researchMap';
import { orderProjects } from '../model/today';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';
import { NodeTree } from './tree';

interface ImagePage {
  readonly panel: vscode.WebviewPanel;
  image?: ChartImage;
}

export class ResearchMapViews implements vscode.Disposable {
  readonly mapTree = new NodeTree();
  readonly chartsTree = new NodeTree();
  readonly #mapView = vscode.window.createTreeView(PANELS.researchMap.view, {
    treeDataProvider: this.mapTree, showCollapseAll: true,
  });
  readonly #chartsView = vscode.window.createTreeView(PANELS.charts.view, { treeDataProvider: this.chartsTree });
  readonly #pages = new Map<Project, Map<string | undefined, ImagePage>>();

  update(projects: readonly Project[], trusted: boolean): void {
    const empty = !trusted ? 'untrusted' : projects.length ? '' : 'none';
    void vscode.commands.executeCommand('setContext', 'bioSteward.researchMapEmpty', empty);
    void vscode.commands.executeCommand('setContext', 'bioSteward.chartsEmpty', empty);
    const ordered = trusted ? orderProjects(projects.filter((p) => p.state.trusted), (p) => p.state.audit, (p) => p.state.next) : [];
    this.mapTree.set(researchMapNodes(ordered.map((p) => ({
      root: p.root, name: p.name, supported: p.capabilities.researchMap, read: p.state.researchMap,
      image: p.state.researchMapImage,
    }))));
    this.chartsTree.set(chartNodes(ordered.map((p) => ({
      root: p.root, name: p.name, supported: p.capabilities.charts, read: p.state.charts,
    }))));
    for (const [project, pages] of this.#pages) {
      if (!ordered.includes(project)) {
        for (const page of pages.values()) page.panel.dispose();
        continue;
      }
      const page = pages.get(undefined);
      const read = project.state.researchMapImage;
      if (page && read?.kind === 'ready') this.#render(page, read.doc, `Research map · ${project.name}`);
    }
  }

  async showMap(project: Project, current: () => boolean): Promise<vscode.WebviewPanel | undefined> {
    if (!project.capabilities.researchMap || !current()) return;
    if (project.state.researchMapImage?.kind !== 'ready') await project.refreshResearchMap();
    if (!current()) return;
    const read = project.state.researchMapImage;
    if (read?.kind !== 'ready') {
      void vscode.window.showWarningMessage(fullProblem(read?.kind ?? 'none', RESEARCH_MAP_SVG.join(' ')));
      return;
    }
    return this.#show(project, undefined, read.doc, `Research map · ${project.name}`);
  }

  async showChart(project: Project, row: ViewNode, current: () => boolean): Promise<vscode.WebviewPanel | undefined> {
    const read = project.state.charts;
    const chart = read?.kind === 'ready' && read.doc.charts.find((entry) => entry.id === row.code);
    if (!project.capabilities.charts || !chart || !current()) return;
    if (!chart.available) {
      void vscode.window.showInformationMessage(chart.reason ?? 'Chart unavailable.');
      return;
    }
    const image = await vscode.window.withProgress(
      { location: { viewId: PANELS.charts.view }, title: 'Drawing chart' },
      () => project.readChart(chart.id),
    );
    if (!image || !current()) return;
    if (image.kind !== 'ready') {
      void vscode.window.showWarningMessage(fullProblem(image.kind, chart.title));
      return;
    }
    return this.#show(project, chart.id, image.doc, `${chart.title} · ${project.name}`);
  }

  #render(page: ImagePage, image: ChartImage, title: string): void {
    if (page.image === image) return;
    page.panel.title = title;
    page.panel.webview.html = chartHtml(image, title);
    page.image = image;
  }

  #show(project: Project, id: string | undefined, image: ChartImage, title: string): vscode.WebviewPanel {
    const pages = this.#pages.get(project) ?? new Map<string | undefined, ImagePage>();
    let page = pages.get(id);
    if (!page) {
      const panel = vscode.window.createWebviewPanel('bioSteward.researchChart', title, vscode.ViewColumn.Active, {
        enableScripts: false, enableCommandUris: false, localResourceRoots: [],
      });
      page = { panel };
      pages.set(id, page);
      this.#pages.set(project, pages);
      panel.onDidDispose(() => {
        pages.delete(id);
        if (!pages.size) this.#pages.delete(project);
      });
    } else page.panel.reveal();
    this.#render(page, image, title);
    return page.panel;
  }

  dispose(): void {
    for (const pages of this.#pages.values()) {
      for (const page of pages.values()) page.panel.dispose();
    }
    this.#pages.clear();
    this.#mapView.dispose();
    this.#chartsView.dispose();
    this.mapTree.dispose();
    this.chartsTree.dispose();
  }
}
