import { strict as assert } from 'node:assert';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { escapeHtml } from '../../src/model/events';
import type { ViewNode } from '../../src/model/views';
import { DETAILS_SCHEME } from '../../src/ui/preview';
import { OPEN_ROW_COMMAND } from '../../src/ui/tree';

describe('N01 research map and charts in VS Code', () => {
  it('opens source records and shows each available CLI chart as an image', async function () {
    if (process.env.BIO_STEWARD_TEST_EXAMPLE !== 'toy') this.skip();
    this.timeout(90000);
    const api = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(api);
    const project = api.project;
    while (project.state.cli.kind === 'detecting') await new Promise((done) => setTimeout(done, 50));

    await vscode.commands.executeCommand('bioSteward.researchMap.refresh');
    const nodes = api.researchMap.mapTree.nodes;
    const record = nodes.flatMap((group) => group.children ?? []).find((node) => node.path?.endsWith('.toml'));
    assert.ok(record?.path);
    const uri = await vscode.commands.executeCommand<vscode.Uri>(OPEN_ROW_COMMAND, record);
    assert.equal(uri.fsPath, join(project.root, record.path));
    assert.equal(vscode.window.activeTextEditor?.document.uri.fsPath, uri.fsPath);

    const mapRow = api.researchMap.mapTree.nodes.find((node) => node.kind === 'research-map-image');
    const mapPage = await vscode.commands.executeCommand<vscode.WebviewPanel | undefined>(OPEN_ROW_COMMAND, mapRow);
    assert.ok(mapPage);
    try {
      assertImage(mapPage);
      assert.match(mapPage.webview.html, /Text alternative/);
      await vscode.commands.executeCommand('bioSteward.researchMap.refresh');
      const read = project.state.researchMapImage;
      assert.ok(read?.kind === 'ready');
      assert.ok(mapPage.webview.html.includes(Buffer.from(read.doc.svg).toString('base64')));
    } finally {
      mapPage.dispose();
    }

    await vscode.commands.executeCommand('bioSteward.charts.refresh');
    const read = project.state.charts;
    assert.ok(read?.kind === 'ready');
    const entries = read.doc.charts;
    const chartRows = api.researchMap.chartsTree.nodes;
    assert.deepEqual(chartRows.map(({ code }) => code), entries.map(({ id }) => id));
    for (const entry of entries) {
      const row: ViewNode | undefined = api.researchMap.chartsTree.nodes.find(({ code }) => code === entry.id);
      assert.ok(row);
      const start = project.recentRuns.length;
      const page: vscode.WebviewPanel | vscode.Uri | undefined = await vscode.commands.executeCommand(OPEN_ROW_COMMAND, row);
      try {
        const argv = entry.argv.slice(1).join(' ');
        const calls = project.recentRuns.slice(start).filter((run) => run.args === argv);
        if (entry.available) {
          assert.ok(page && !(page instanceof vscode.Uri), entry.title);
          assert.equal(calls.length, 1, entry.title);
          assertImage(page);
        } else {
          assert.ok(page instanceof vscode.Uri, entry.title);
          assert.equal(page.scheme, DETAILS_SCHEME);
          assert.equal(calls.length, 0);
          assert.equal(row.description, entry.reason);
          const reason = entry.reason ?? 'This chart is unavailable.';
          const summary = await vscode.workspace.openTextDocument(page);
          assert.ok(summary.getText().includes(reason), entry.title);
          assert.ok(api.details.summaryHtml?.includes(escapeHtml(reason)), entry.title);
        }
      } finally {
        if (page instanceof vscode.Uri) await vscode.commands.executeCommand('workbench.action.closeActiveEditor');
        else page?.dispose();
      }
    }
  });
});

function assertImage(page: vscode.WebviewPanel): void {
  assert.equal(page.webview.options.enableScripts, false);
  assert.equal(page.webview.options.enableCommandUris, false);
  assert.deepEqual(page.webview.options.localResourceRoots, []);
  assert.match(page.webview.html, /default-src 'none'; img-src data:/);
  assert.match(page.webview.html, /<img src="data:image\/svg\+xml;base64,/);
  assert.doesNotMatch(page.webview.html, /<script|<svg/);
}
