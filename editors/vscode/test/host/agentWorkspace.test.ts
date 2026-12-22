// Host suite for B01 (RELEASE_v0.27.0_SPEC): the Agents group's Handoffs, Sprint History and Token Trends in VS Code,
// on the geo-agents workspace (scripts/fixtures.mjs: three committed handoffs, the recorded sprint, a stand-in Claude
// Code log named in [tokens]). Each row click opens what the panel says; every read is the CLI's, read-only.
import { strict as assert } from 'node:assert';
import { spawnSync } from 'node:child_process';
import { readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import type { ViewNode } from '../../src/model/views';
import { DETAILS_SCHEME } from '../../src/ui/preview';
import { OPEN_ROW_COMMAND, type NodeTree } from '../../src/ui/tree';

async function until(condition: () => boolean, what: string, ms = 30000, poll = 50): Promise<void> {
  const end = Date.now() + ms;
  while (!condition()) {
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await new Promise((done) => setTimeout(done, poll));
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
  });

  it('Handoffs: newest first; the newest opens the handoff file, an older one as committed through its show_argv', async () => {
    await vscode.commands.executeCommand('bioSteward.handoffs.refresh');
    const tree = api.agentWorkspace.handoffsTree;
    // The panel draws its rows again whenever a project's state changes, so each click takes the rows as drawn now.
    const rows = () => tree.nodes.filter((node) => node.kind === 'handoff');
    await until(() => rows().length === 3, 'the three handoff rows');
    assert.deepEqual(rows().map((node) => node.label), ['2026-11-28', '2026-11-26', '2026-11-25']);
    const current = await click(tree, rows()[0]) as vscode.Uri;
    assert.equal(current.fsPath, join(api.project.root, 'development', 'HANDOFF.md'));
    // E02: an older handoff opens as committed, read-only (a document of the extension's own scheme, not the file),
    // through `steward session history --show COMMIT`, and its text is the file as the CLI printed it.
    const commit = rows()[1].code;
    assert.match(commit ?? '', /^[0-9a-f]{40}$/);
    const start = api.project.recentRuns.length;
    const older = await click(tree, rows()[1]) as vscode.Uri;
    assert.equal(older.scheme, DETAILS_SCHEME);
    assert.deepEqual(api.project.recentRuns.slice(start).map((run) => run.args), [`session history --show ${commit}`]);
    const text = (await vscode.workspace.openTextDocument(older)).getText();
    const printed = spawnSync(api.project.cliPath ?? '', ['session', 'history', '--repo', api.project.root, '--show', commit ?? ''],
      { encoding: 'utf8' });
    assert.equal(printed.status, 0, printed.stderr);
    assert.equal(text, printed.stdout);
    assert.match(text, /^# Session handoff\n/);
    assert.match(text, /- Second session/);
    assert.doesNotMatch(text, /Third session/);
    // A record added since the handoff before opens as a file of the project.
    const since = rows()[0].children?.find((node) => node.label === 'Since then')?.children?.[0];
    assert.ok(since?.path);
    const record = await click(tree, since) as vscode.Uri;
    assert.equal(record.fsPath, join(api.project.root, since.path));
  });

  it('test_s111_e1_history_opens_a_summary_when_no_report_was_written', async () => {
    await vscode.commands.executeCommand('bioSteward.sprintHistory.refresh');
    const tree = api.tasks.historyTree;
    await until(() => tree.nodes[0]?.kind === 'sprint-history', 'the sprint row');
    const [sprint] = tree.nodes;
    assert.equal(api.work.tree.nodes.at(-1)?.label, 'Past sprints (1)');
    assert.equal(sprint.kind, 'sprint-history');
    assert.equal(sprint.label, '2026-11-27-vscode-0.1');
    const read = api.project.state.sprintHistory;
    assert.ok(read?.kind === 'ready');
    assert.equal(sprint.description?.startsWith(`${read.doc.sprints[0].task_count} tasks`), true);
    const uri = await click(tree, sprint) as vscode.Uri;
    assert.equal(uri.scheme, DETAILS_SCHEME);
    assert.match((await vscode.workspace.openTextDocument(uri)).getText(), /The sprint recorded 12 tasks/);
  });

  it('Sprint History: a sprint closed by steward sprint close shows as closed (E02)', async () => {
    const root = api.project.root;
    const id = '2026-11-27-vscode-0.1';
    const ledger = join(root, 'development', 'sprints', `${id}.jsonl`);
    const report = join(root, 'development', 'sprints', `${id}-report.md`);
    const before = readFileSync(ledger);
    const tree = api.tasks.historyTree;
    try {
      // The test closes the sprint with the pinned CLI (the extension offers no sprint action), then reads it back.
      const closed = spawnSync(api.project.cliPath ?? '', ['sprint', 'close', '--repo', root, id], { encoding: 'utf8' });
      assert.equal(closed.status, 0, closed.stderr || closed.stdout);
      await vscode.commands.executeCommand('bioSteward.sprintHistory.refresh');
      await until(() => tree.nodes[0]?.description?.startsWith('closed · ') === true, 'the closed sprint row');
      const [sprint] = tree.nodes;
      const read = api.project.state.sprintHistory;
      assert.ok(read?.kind === 'ready');
      const cli = read.doc.sprints[0].closed;
      assert.equal(cli?.via, 'close');
      assert.equal(sprint.icon?.codicon, 'lock');
      assert.equal(sprint.children?.find((node) => node.label === 'Closed')?.description, `${cli?.time} · closed manually`);
      // sprint close writes the report, so the row now opens it.
      const uri = await click(tree, sprint) as vscode.Uri;
      assert.equal(uri.fsPath, report);
      assert.ok(vscode.window.tabGroups.all.some((group) => group.tabs.some((tab) =>
        tab.input instanceof vscode.TabInputWebview && /markdown/.test(tab.input.viewType))));
      rmSync(report);
      const fallback = await click(tree, tree.nodes[0]) as vscode.Uri;
      assert.equal(fallback.scheme, DETAILS_SCHEME);
      assert.match((await vscode.workspace.openTextDocument(fallback)).getText(), /The saved sprint report is unavailable/);
    } finally {
      writeFileSync(ledger, before);
      rmSync(report, { force: true });
      await vscode.commands.executeCommand('bioSteward.sprintHistory.refresh');
    }
    await until(() => tree.nodes[0]?.kind === 'sprint-history' && !tree.nodes[0].description?.startsWith('closed'), 'the sprint row again');
  });

  it('Token Trends: passes the machine\'s log settings as the log options, as Tokens does (E02)', async () => {
    const project = api.project;
    const log = realpathSync(join(project.root, 'logs', 'claude-sprint.jsonl'));
    const key = 'bioSteward.tokens.claudeLogs';
    const config = () => vscode.workspace.getConfiguration();
    const tree = api.tokens.view.trendsTree;
    const logsRow = () => tree.nodes.find((node) => node.id.endsWith('/token-trends/logs'));
    // The trend is read with Tokens, so it is there after a refresh, not before.
    await vscode.commands.executeCommand('bioSteward.tokenTrends.refresh');
    await until(() => logsRow()?.label === 'Agent logs: from project configuration', 'the logs row');
    const start = project.recentRuns.length;
    try {
      await config().update(key, [log], vscode.ConfigurationTarget.Global);
      await vscode.commands.executeCommand('bioSteward.tokenTrends.refresh');
      const runs = () => project.recentRuns.slice(start).map((run) => run.args);
      await until(() => runs().includes(`tokens trend --by sprint --format json --claude ${log}`), 'the trend read with the log');
      assert.ok(runs().includes(`tokens trend --by sprint --format svg --claude ${log}`), runs().join(' | '));
      await until(() => logsRow()?.label === 'Agent logs: 1 file from user settings', 'the logs row');
      const read = project.state.tokensTrend;
      assert.ok(read?.kind === 'ready');
      // The same log as [tokens] names, so the same totals as before.
      assert.equal(read.doc.totals.tokens, 53510);
    } finally {
      await config().update(key, undefined, vscode.ConfigurationTarget.Global);
    }
    await vscode.commands.executeCommand('bioSteward.tokenTrends.refresh');
    await until(() => logsRow()?.label === 'Agent logs: from project configuration', 'the logs row without a setting');
    // The settings change also reads Tokens and the trend again; let those reads end before the next test counts runs.
    let seen = -1;
    await until(() => {
      const quiet = project.recentRuns.length === seen;
      seen = project.recentRuns.length;
      return quiet;
    }, 'the reads after the settings change', 30000, 1000);
  });

  it('Token Trends: Group By re-reads the list and the chart, and the chart opens as an image', async () => {
    const project = api.project;
    const start = project.recentRuns.length;
    await vscode.commands.executeCommand('bioSteward.tokenTrends.groupBy', 'agent');
    assert.equal(project.state.tokensTrendBy, 'agent');
    assert.deepEqual(project.recentRuns.slice(start).map((run) => run.args),
      ['tokens trend --by agent --format json', 'tokens trend --by agent --format svg']);
    const tree = api.tokens.view.trendsTree;
    await until(() => tree.nodes.some((node) => node.label === 'claude'), 'the agent group');
    assert.deepEqual(tree.nodes.filter((node) => node.kind === 'trend-group').map((node) => node.label), ['claude']);
    const reasoning = tree.nodes.find((node) => node.kind === 'trend-total')?.children?.find((node) => node.label.startsWith('Reasoning'));
    assert.match(reasoning?.label ?? '', /^Reasoning: unavailable \(/);

    await new Promise((done) => setTimeout(done, 300)); // the panel's redraw after the reads
    assert.equal(api.tokens.view.tree.nodes[0].label, 'Trend');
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
