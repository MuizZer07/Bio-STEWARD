// Host suite for B01 (RELEASE_v0.27.0_SPEC): the Agents group's Handoffs, Sprint History and Token Trends in VS Code,
// on the geo-agents workspace (scripts/fixtures.mjs: three committed handoffs, the recorded sprint, a stand-in Claude
// Code log named in [tokens]). Each row click opens what the panel says; every read is the CLI's, read-only.
import { strict as assert } from 'node:assert';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import type { ViewNode } from '../../src/model/views';
import { DETAILS_SCHEME } from '../../src/ui/preview';
import { OPEN_ROW_COMMAND, type NodeTree } from '../../src/ui/tree';

async function until(condition: () => boolean, what: string, ms = 30000): Promise<void> {
  const end = Date.now() + ms;
  while (!condition()) {
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await new Promise((done) => setTimeout(done, 50));
  }
}

async function click(tree: NodeTree, node: ViewNode): Promise<unknown> {
  const item = tree.getTreeItem(node);
  assert.ok(item.command, `${node.kind} has a click`);
  assert.equal(item.command.command, OPEN_ROW_COMMAND);
  return vscode.commands.executeCommand(item.command.command, ...item.command.arguments ?? []);
}

function assertImage(page: vscode.WebviewPanel): void {
  assert.equal(page.webview.options.enableScripts, false);
  assert.equal(page.webview.options.enableCommandUris, false);
  assert.deepEqual(page.webview.options.localResourceRoots, []);
  assert.match(page.webview.html, /default-src 'none'; img-src data:/);
  assert.match(page.webview.html, /<img src="data:image\/svg\+xml;base64,/);
  assert.doesNotMatch(page.webview.html, /<script|<svg/);
}

describe('B01 the Agents group in VS Code', function () {
  this.timeout(90000);
  let api: TestApi;

  before(async function () {
    if (process.env.BIO_STEWARD_TEST_EXAMPLE !== 'geo-agents') this.skip();
    const activated = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(activated);
    api = activated;
    await until(() => api.project.state.cli.kind === 'ready', 'CLI detection', 60000);
    assert.ok(api.project.capabilities.sessionHistory && api.project.capabilities.sprintList && api.project.capabilities.tokensTrend);
  });

  it('Handoffs: newest first; the newest opens the handoff file, an older one its details with the git show line', async () => {
    await vscode.commands.executeCommand('bioSteward.handoffs.refresh');
    const tree = api.agentWorkspace.handoffsTree;
    // The panel draws its rows again whenever a project's state changes, so each click takes the rows as drawn now.
    const rows = () => tree.nodes.filter((node) => node.kind === 'handoff');
    await until(() => rows().length === 3, 'the three handoff rows');
    assert.deepEqual(rows().map((node) => node.label), ['2026-11-28', '2026-11-26', '2026-11-25']);
    const current = await click(tree, rows()[0]) as vscode.Uri;
    assert.equal(current.fsPath, join(api.project.root, 'development', 'HANDOFF.md'));
    const older = await click(tree, rows()[1]) as vscode.Uri;
    assert.equal(older.scheme, DETAILS_SCHEME);
    const text = (await vscode.workspace.openTextDocument(older)).getText();
    assert.match(text, /git show [0-9a-f]{40}:development\/HANDOFF\.md/);
    assert.match(text, /Second session/);
    // A record added since the handoff before opens as a file of the project.
    const since = rows()[0].children?.find((node) => node.label === 'Since then')?.children?.[0];
    assert.ok(since?.path);
    const record = await click(tree, since) as vscode.Uri;
    assert.equal(record.fsPath, join(api.project.root, since.path));
  });

  it('Sprint History: each sprint opens its sprint file when no report was written', async () => {
    await vscode.commands.executeCommand('bioSteward.sprintHistory.refresh');
    const tree = api.agentWorkspace.sprintHistoryTree;
    await until(() => tree.nodes[0]?.kind === 'sprint-history', 'the sprint row');
    const [sprint] = tree.nodes;
    assert.equal(sprint.kind, 'sprint-history');
    assert.equal(sprint.label, '2026-11-27-vscode-0.1');
    const read = api.project.state.sprintHistory;
    assert.ok(read?.kind === 'ready');
    assert.equal(sprint.description?.startsWith(`${read.doc.sprints[0].task_count} tasks`), true);
    const uri = await click(tree, sprint) as vscode.Uri;
    assert.equal(uri.fsPath, join(api.project.root, 'development', 'sprints', '2026-11-27-vscode-0.1.toml'));
    assert.equal(vscode.window.activeTextEditor?.document.uri.fsPath, uri.fsPath);
  });

  it('Token Trends: Group By re-reads the list and the chart, and the chart opens as an image', async () => {
    const project = api.project;
    const start = project.recentRuns.length;
    await vscode.commands.executeCommand('bioSteward.tokenTrends.groupBy', 'agent');
    assert.equal(project.state.tokensTrendBy, 'agent');
    assert.deepEqual(project.recentRuns.slice(start).map((run) => run.args),
      ['tokens trend --by agent --format json', 'tokens trend --by agent --format svg']);
    const tree = api.agentWorkspace.trendsTree;
    await until(() => tree.nodes.some((node) => node.label === 'claude'), 'the agent group');
    assert.deepEqual(tree.nodes.filter((node) => node.kind === 'trend-group').map((node) => node.label), ['claude']);
    const reasoning = tree.nodes.find((node) => node.kind === 'trend-total')?.children?.find((node) => node.label.startsWith('Reasoning'));
    assert.match(reasoning?.label ?? '', /^Reasoning: unavailable \(/);

    await new Promise((done) => setTimeout(done, 300)); // the panel's redraw after the reads
    const imageRow = tree.nodes.find((node) => node.kind === 'trend-image');
    assert.ok(imageRow);
    const page = await click(tree, imageRow) as vscode.WebviewPanel | undefined;
    assert.ok(page);
    try {
      assertImage(page);
      assert.match(page.title, /Token trend by agent/);
      // A new grouping redraws the open page.
      await vscode.commands.executeCommand('bioSteward.tokenTrends.groupBy', 'day');
      const read = project.state.tokensTrendImage;
      assert.ok(read?.kind === 'ready');
      await until(() => page.webview.html.includes(Buffer.from(read.doc.svg).toString('base64')), 'the redrawn chart');
      assert.match(page.title, /Token trend by day/);
    } finally {
      page.dispose();
      await vscode.commands.executeCommand('bioSteward.tokenTrends.groupBy', 'sprint');
    }
  });

  it('runs read-only commands only, never with --yes', () => {
    const runs = api.project.recentRuns.map((run) => run.args);
    assert.ok(runs.some((args) => args.startsWith('session history')));
    assert.ok(runs.every((args) => !/(^| )--yes( |$)/.test(args)), runs.join(' | '));
    assert.ok(runs.every((args) => !/^(sprint (start|order|hold)|authorize sign|release (?!readiness |status))/.test(args)), runs.join(' | '));
  });
});
