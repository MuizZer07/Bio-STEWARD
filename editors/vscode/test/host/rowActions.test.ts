import { waitForDetection } from './detection';
import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { relative } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { MAX_BRIEF_BYTES } from '../../src/model/agent';
import { APPROVAL_DETAILS_COMMAND, pageLinks } from '../../src/model/approvals';
import type { ViewNode } from '../../src/model/views';
import { DETAILS_SCHEME } from '../../src/ui/preview';
import type { NodeTree } from '../../src/ui/tree';

const profile = process.env.BIO_STEWARD_TEST_EXAMPLE;
const flatten = (nodes: readonly ViewNode[]): ViewNode[] => nodes.flatMap((node) => [node, ...flatten(node.children ?? [])]);
const hasPreview = () => vscode.window.tabGroups.all.some((group) => group.tabs.some((tab) =>
  tab.input instanceof vscode.TabInputWebview && tab.input.viewType.includes('markdown.preview')));

async function openRow(tree: NodeTree, node: ViewNode): Promise<vscode.Uri> {
  const item = tree.getTreeItem(node);
  assert.ok(item.command, node.kind);
  const uri = await vscode.commands.executeCommand<vscode.Uri>(item.command.command, ...item.command.arguments ?? []);
  assert.ok(uri, node.kind);
  return uri;
}

async function inspect(record: vscode.Uri): Promise<string> {
  assert.equal(record.scheme, DETAILS_SCHEME);
  const document = await vscode.workspace.openTextDocument(record);
  const text = document.getText();
  if (vscode.window.tabGroups.activeTabGroup.activeTab?.input instanceof vscode.TabInputWebview
    && vscode.window.tabGroups.activeTabGroup.activeTab.input.viewType.includes('bioSteward.rowSummary')) return text;
  for (const heading of ['Item', 'Source', 'What it means', 'Next step']) assert.ok(text.includes(`## ${heading}\n`));
  // The preview tab registers shortly after markdown.showPreview returns; wait for it (at most 3 s).
  for (let waited = 0; !hasPreview() && waited < 3000; waited += 100) await new Promise((resolve) => setTimeout(resolve, 100));
  assert.ok(hasPreview(), 'Markdown preview is open');
  return text;
}

describe('E02 row clicks and actions', function () {
  this.timeout(90_000);
  let api: TestApi;

  before(async function () {
    if (profile !== 'cockpit' && profile !== 'sprint') this.skip();
    const activated = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(activated);
    api = activated;
    await waitForDetection(api);
  });

  afterEach(async () => {
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
  });

  it('opens the available row kinds across the cockpit panels and every approval card', async function () {
    if (profile !== 'cockpit') this.skip();
    for (const panel of ['overview', 'results', 'today', 'approvals', 'tasks', 'tokens', 'decisions', 'drift', 'timeline']) {
      await vscode.commands.executeCommand(`bioSteward.${panel}.refresh`);
    }
    await vscode.commands.executeCommand('bioSteward.refreshSkills');
    await vscode.commands.executeCommand('bioSteward.results.groupBy', 'status');
    const trees = [api.overview.tree, api.results.tree, api.tasks.tree, api.tokens.view.tree,
      api.decisions.view.tree, api.timeline.view.tree, api.skills.tree];
    for (const tree of trees) {
      assert.ok(tree.nodes.length);
      const kinds = new Map(flatten(tree.nodes).map((node) => [node.kind === 'today-item' ? `${node.kind}/${node.nextKind ?? node.code}` : node.kind, node.id]));
      kinds.delete('task-project');
      kinds.delete('shell-section');
      // Chart actions open a webview and are checked in agentWorkspace.test.ts.
      kinds.delete('trend-image');
      kinds.delete('trend-headline');
      for (const id of kinds.values()) {
        const node = flatten(tree.nodes).find((current) => current.id === id);
        assert.ok(node);
        // Action rows (a setting written, a window started, a terminal opened) have tests of their own.
        if (node.command && ['runFirstCheck', 'useTokenFolder', 'startTokenWindow', 'upgradeCli',
          'openTokenSettings', 'showLog', 'checkSkills', 'installSkills'].includes(node.command)) continue;
        const uri = await openRow(tree, node);
        if (node.command === 'openTaskFile' || node.command === 'openDecisionLog') {
          assert.equal(uri.fsPath, node.path);
          assert.ok(hasPreview(), 'Markdown file preview is open');
        } else if (node.kind === 'timeline-event' && node.command === 'openFile') {
          // V01: a Timeline event opens its source (at its line; test/host/timeline.test.ts checks the line).
          assert.equal(uri.fsPath, node.path);
        } else if (node.kind === 'skill' && uri.scheme === 'file') {
          assert.ok(uri.path.endsWith('/SKILL.md'));
          assert.ok(hasPreview(), 'Skill documentation is open');
        } else if (uri.scheme === 'bio-steward-handoff') {
          assert.ok(hasPreview(), 'handoff preview is open');
        } else if (node.kind === 'ref' && uri.scheme === 'file' && /\.md$/i.test(uri.path)) {
          // S1 E2 (CLI 1.1.0): a gate blocker whose evidence is a readable Markdown record opens that record.
          assert.ok(uri.fsPath.startsWith(`${node.root ?? api.project.root}/`), uri.fsPath);
          assert.ok(hasPreview() || vscode.window.activeTextEditor?.document.uri.fsPath === uri.fsPath, 'the record is open');
        } else {
          assert.equal(uri.scheme, 'bio-steward-details', `row ${node.kind}/${node.nextKind ?? node.code ?? ''} (${node.id}) opened ${uri.toString()}`);
          await inspect(uri);
        }
      }
    }
    const links = pageLinks(api.approvals.view.html).filter((link) => link.startsWith(`command:${APPROVAL_DETAILS_COMMAND}?`));
    assert.ok(links.length);
    const args = JSON.parse(decodeURIComponent(links[0].split('?')[1])) as number[];
    const approval = await vscode.commands.executeCommand<vscode.Uri>(APPROVAL_DETAILS_COMMAND, ...args);
    assert.equal(approval?.scheme, DETAILS_SCHEME);
    assert.match((await vscode.workspace.openTextDocument(approval)).getText(), /request expires/);
    // The row as the panel holds it now (a project's state change redraws the panel with new rows).
    const milestone = () => {
      const node = api.timeline.view.milestonesTree.nodes.find((current) => current.kind === 'drift-milestone');
      assert.ok(node);
      return node;
    };
    const progress = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.milestone', milestone());
    assert.equal(progress?.scheme, DETAILS_SCHEME);
    const blockers = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.blockers', milestone());
    assert.equal(blockers.toString(), progress.toString());
    assert.match((await vscode.workspace.openTextDocument(blockers)).getText(), /Edit milestone/);
  });

  it('test_AH26_hands_selected_task_briefs_to_the_clipboard_and_copies_dispatch', async function () {
    if (profile !== 'cockpit') this.skip();
    await vscode.commands.executeCommand('bioSteward.tasks.refresh');
    await vscode.commands.executeCommand('bioSteward.drift.refresh');
    const task = flatten(api.tasks.tree.nodes).find((node) => node.kind === 'task-file');
    assert.ok(task?.path);
    const before = Date.now();
    const text = await api.taskActions.brief(task, async (options) => {
      assert.deepEqual(new Set(options.map(({ agent }) => agent)), new Set(['generic', 'codex', 'gemini', 'claude', 'muse']));
      return options.find(({ agent }) => agent === 'gemini');
    });
    assert.ok(text);
    assert.equal(api.clipboard.text, text);
    assert.ok(Buffer.byteLength(text) <= MAX_BRIEF_BYTES);
    const command = api.project.recentRuns.find(({ args, at }) => at >= before && args.startsWith('task brief '));
    assert.ok(command?.args.includes(relative(api.project.root, task.path)));
    const cli = api.project.cliPath;
    assert.ok(cli);
    assert.equal(text, execFileSync(cli, ['task', 'brief', '--repo', api.project.root, task.path, '--for', 'gemini'],
      { encoding: 'utf8', env: { ...process.env, STEWARD_NO_REGISTRY: '1' } }));
    // The board may have been drawn again since the brief: dispatch from the row now shown.
    const shown = flatten(api.tasks.tree.nodes).find((node) => node.kind === 'task-file' && node.path === task.path);
    assert.ok(shown);
    await api.taskActions.dispatch(shown, async (options) => {
      assert.deepEqual(new Set(options.map(({ agent }) => agent)), new Set(['auto', 'codex', 'antigravity', 'muse']));
      return options.find(({ agent }) => agent === 'antigravity');
    }, async (line) => {
      assert.match(line, /task dispatch .* --to antigravity$/);
      return true;
    });
    assert.match(api.clipboard.text, /--to antigravity$/);
    assert.ok(!api.project.recentRuns.some(({ args }) => args.startsWith('task dispatch')));
    const milestone = api.timeline.view.milestonesTree.nodes.find((node) => node.kind === 'drift-milestone');
    assert.ok(milestone);
    const brief = await vscode.commands.executeCommand<string>('bioSteward.row.milestoneBrief', milestone);
    assert.ok(brief);
    assert.equal(api.clipboard.text, brief);
    assert.ok(Buffer.byteLength(brief) <= MAX_BRIEF_BYTES);
    assert.ok(api.project.recentRuns.some(({ args }) => args.startsWith('next ') && args.endsWith('--brief')));
  });

  it('opens sprint, task, ledger event and acceptance-check rows', async function () {
    if (profile !== 'sprint') this.skip();
    await vscode.commands.executeCommand('bioSteward.sprint.refresh');
    const tree = api.sprint.view.tree;
    const kinds = new Map(flatten(tree.nodes).map((node) => [node.kind, node.id]));
    for (const required of ['sprint', 'sprint-task', 'sprint-event', 'sprint-check'] as const) assert.ok(kinds.has(required), required);
    for (const id of kinds.values()) {
      const node = flatten(tree.nodes).find((current) => current.id === id);
      assert.ok(node);
      const uri = await openRow(tree, node);
      assert.equal(uri.scheme, DETAILS_SCHEME, node.kind);
      assert.doesNotMatch(uri.path, /\.jsonl$/i);
      assert.ok(node.sprintTarget, node.kind);
    }
  });
});
