import { strict as assert } from 'node:assert';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { MERGED_VIEWS, TOOLS, toolCommand, type Tool } from '../../src/model/cockpit';
import { PANELS } from '../../src/model/panels';

const scenario = process.env.BIO_STEWARD_TEST_EXAMPLE;
const extension = () => vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')!;

async function until<T>(read: () => T | undefined | false, what: string): Promise<T> {
  const deadline = Date.now() + 20_000;
  for (;;) {
    const current = read();
    if (current) return current;
    if (Date.now() > deadline) throw new Error(`Timed out waiting for ${what}`);
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
}

function sidebar(api: TestApi): string[] {
  const files = [...api.sidebar.values()];
  const active = new Set<string>(['']);
  if (files.some((root) => root.project)) active.add('bioSteward.shell.project');
  if (files.some((root) => root.work)) active.add('bioSteward.shell.work');
  if (api.approvalsVisible) active.add('bioSteward.shell.approvals');
  if (files.some((root) => root.paper || root.talk)) active.add('bioSteward.shell.publication');
  const views = extension().packageJSON.contributes.views.bioSteward as { name: string; when?: string }[];
  return views.filter(({ when }) => active.has(when ?? '')).map(({ name }) => name);
}

describe('Cockpit shell', function () {
  it('uses seven plain sidebar titles and preserves the old view commands', async function () {
    if (scenario !== 'cockpit') this.skip();
    this.timeout(90_000);
    const api = await extension().activate();
    await until(() => api.approvalsVisible, 'the CLI to report a waiting approval');
    const titles = sidebar(api);
    assert.deepEqual(titles, ['Today', 'Preflight', 'Work', 'RTC Board', 'Clearances', 'Papers & Talks', 'Hangar']);
    const allViews = Object.values(extension().packageJSON.contributes.views).flat() as { name: string }[];
    assert.ok(allViews.every(({ name }) => !name.includes('·')));
    assert.equal(allViews.length, 19);
    const registered = await vscode.commands.getCommands(true);
    for (const old of Object.keys(MERGED_VIEWS)) {
      assert.ok(registered.includes(`bioSteward.${old}.refresh`));
      assert.ok(registered.includes(`bioSteward.${old}.focus`));
    }
    assert.ok(registered.includes('bioSteward.tokenTrends.groupBy'));
    for (const panel of Object.values(PANELS)) {
      await vscode.commands.executeCommand(`${panel.view}.focus`);
      const old = panel.view.split('.').at(-1)!;
      const id: string = Object.hasOwn(MERGED_VIEWS, old) ? MERGED_VIEWS[old as keyof typeof MERGED_VIEWS] : old;
      if (Object.hasOwn(TOOLS, id)) {
        await until(() => api.toolViews[id as Tool]?.visible, panel.name);
      } else if (id === 'releaseReadiness') {
        assert.equal(api.releaseReadiness.visible, true);
        await vscode.commands.executeCommand('workbench.action.closeActiveEditor');
      } else {
        const view = id === 'today' ? api.today.tree.view
          : id === 'overview' || id === 'results' ? api.checks.view
          : id === 'tasks' || id === 'sprint' ? api.work.view
          : id === 'approvals' ? api.approvals.view : api.publication.view;
        await until(() => view?.visible, panel.name);
      }
    }
    await vscode.commands.executeCommand('bioSteward.closeTool');
    await vscode.commands.executeCommand('workbench.action.closePanel');
    await vscode.commands.executeCommand('workbench.action.closeSidebar');
  });

  it('uses one picker to reveal one panel tool at a time and can close it', async function () {
    if (scenario !== 'cockpit') this.skip();
    this.timeout(60_000);
    const api = await extension().activate();
    const visible = () => Object.entries(api.toolViews).filter(([, view]) => view?.visible).map(([name]) => name);
    for (const tool of ['skills', 'researchMap', 'timeline', 'plans'] as const) {
      await api.chooseTool(async (items) => {
        assert.equal(items[0].label, 'Session');
        assert.ok(items.some(({ label }) => label === 'Timeline'));
        assert.ok(!items.some(({ label }) => ['Milestones and Drift', 'Sprint History', 'Token Trends'].includes(label)));
        assert.ok(items.filter(({ command }) => command).every(({ description }) => description?.endsWith('.')));
        return items.find(({ command }) => command === toolCommand(tool));
      });
      await until(() => visible().join() === tool, tool);
      assert.equal(api.toolsPanel.active, tool);
    }
    await vscode.commands.executeCommand('bioSteward.closeTool');
    await until(() => !visible().length, 'the tool to close');
    assert.equal(api.toolsPanel.active, undefined);
  });

  it('shows the verdict, blockers, and collapsed groups in Checks', async function () {
    if (scenario !== 'toy' && scenario !== 'geo') this.skip();
    this.timeout(60_000);
    const api = await extension().activate();
    await until(() => api.project.cliPath, 'the CLI');
    await vscode.commands.executeCommand('bioSteward.runCheck');
    const [verdict, ...findings] = api.checks.tree.getChildren();
    assert.equal(verdict.kind, 'verdict');
    assert.match(verdict.description ?? '', /^(?:GO|NO-GO) · checked /);
    assert.ok(findings.every((node) => node.kind === 'result' || node.kind === 'shell-section'));
    const passed = findings.at(-1);
    assert.equal(passed?.label, 'Passed checks');
    assert.equal(passed?.expanded, undefined);
    const blockers = findings.filter((node) => node.kind === 'result');
    const rank = ['FAIL', 'INCOMPLETE', 'UNKNOWN'];
    const order = blockers.map((node) => rank.indexOf(node.ref!.status));
    assert.deepEqual(order, [...order].sort());
    const anchored = blockers.find((node) => node.children?.length)?.children?.[0];
    if (anchored) {
      const command = api.checks.tree.getTreeItem(anchored).command!;
      const uri = await vscode.commands.executeCommand<vscode.Uri>(command.command, ...command.arguments ?? []);
      assert.ok(uri?.fsPath.endsWith(anchored.anchor!.path));
      if (anchored.anchor?.line) assert.equal(vscode.window.activeTextEditor?.selection.active.line, anchored.anchor.line - 1);
    }
  });
});
