import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { parsePlans } from '../../src/model/full';
import { planRowId } from '../../src/model/plans';

const profile = process.env.BIO_STEWARD_TEST_EXAMPLE;

describe('Plans panel (V02)', () => {
  let api: TestApi;

  before(async function () {
    if (profile !== 'cockpit' && profile !== 'multi-cockpit') this.skip();
    this.timeout(60000);
    const activated = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(activated);
    api = activated;
    const deadline = Date.now() + 30000;
    while (!api.projects.length || api.projects.some((p) => p.state.plans?.kind !== 'ready')) {
      if (Date.now() >= deadline) {
        throw new Error(`Plans startup did not complete: ${api.projects.map((p) => p.state.plans?.kind).join(', ')}`);
      }
      await new Promise((done) => setTimeout(done, 50));
    }
  });

  afterEach(async () => {
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
  });

  it('uses the pinned CLI data in its newest-first order and groups each open project', async () => {
    await vscode.commands.executeCommand('bioSteward.plans.refresh');
    const { tree } = api.plans;
    if (profile === 'multi-cockpit') {
      assert.deepEqual(new Set(tree.nodes.map((node) => node.root)), new Set(api.projects.map((p) => p.root)));
      assert.ok(tree.nodes.every((node) => node.kind === 'plans-project'));
    }
    for (const project of api.projects) {
      assert.ok(project.cliPath);
      const raw = execFileSync(project.cliPath, ['plans', '--repo', project.root, '--format', 'json'], {
        encoding: 'utf8', env: { ...process.env, STEWARD_NO_REGISTRY: '1' },
      });
      const doc = parsePlans(raw);
      const state = project.state.plans;
      assert.ok(doc && state?.kind === 'ready');
      assert.deepEqual(state.doc, doc);
      const nodes = api.projects.length === 1 ? tree.nodes : tree.nodes.find((node) => node.root === project.root)?.children;
      assert.deepEqual(nodes?.filter((node) => node.kind === 'plan').map((node) => node.id),
        doc.plans.map((plan) => planRowId(project.root, plan)));
    }
  });

  it('opens the recorded source line, shows the plan tasks and copies a CLI brief', async function () {
    if (profile !== 'cockpit') this.skip();
    await vscode.commands.executeCommand('bioSteward.plans.refresh');
    const { project, plans: { tree } } = api;
    const state = project.state.plans;
    assert.ok(state?.kind === 'ready');
    const plan = state.doc.plans.find((row) => row.kind === 'sprint');
    assert.ok(plan?.kind === 'sprint' && plan.progress.tasks.length);
    const currentRow = () => {
      const row = tree.nodes.find((node) => node.id === planRowId(project.root, plan));
      assert.ok(row);
      return row;
    };

    const item = tree.getTreeItem(currentRow());
    assert.ok(item.command);
    // A Markdown plan opens in preview (Open as text gives its source); this sprint plan is TOML, so it opens as text.
    assert.equal(item.contextValue, 'plan editor-file');
    const source = await vscode.commands.executeCommand<vscode.Uri>(item.command.command, ...item.command.arguments ?? []);
    assert.equal(source.fsPath, join(project.root, plan.path));
    assert.equal(vscode.window.activeTextEditor?.selection.active.line, plan.line - 1);
    const menuSource = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.openPlan', currentRow());
    assert.equal(menuSource.fsPath, source.fsPath);
    assert.equal(vscode.window.activeTextEditor?.selection.active.line, plan.line - 1);

    const taskPage = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.planTasks', currentRow());
    const text = (await vscode.workspace.openTextDocument(taskPage)).getText();
    let cursor = -1;
    for (const task of plan.progress.tasks) {
      const index = text.indexOf(`${task.id} · ${task.state}`);
      assert.ok(index > cursor, task.id);
      cursor = index;
    }

    const clipboard = await vscode.commands.executeCommand<string>('bioSteward.row.handToAgent', currentRow());
    assert.ok(clipboard.includes(`Source: ${plan.path}:${plan.line}`));
    assert.match(clipboard, /Project brief:\n\S/);
    assert.equal(api.clipboard.text, clipboard);
    assert.ok(project.recentRuns.some(({ args }) => args === 'next --brief'));
  });

  it('rejects an object that did not come from the Plans tree', async () => {
    const forged = { kind: 'plan', root: api.project.root, anchor: { path: 'steward.toml', line: 1 } };
    for (const command of ['openPlan', 'planTasks', 'handToAgent']) {
      assert.equal(await vscode.commands.executeCommand(`bioSteward.row.${command}`, forged), undefined);
    }
  });
});
