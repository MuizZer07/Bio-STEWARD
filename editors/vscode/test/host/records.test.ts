import { strict as assert } from 'node:assert';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';

const profile = process.env.BIO_STEWARD_TEST_EXAMPLE;
const panels = ['researchRecords', 'studies'] as const;

describe('Records explorer in VS Code (N02)', () => {
  let api: TestApi;

  before(async function () {
    if (profile !== 'geo-records' && profile !== 'multi-cockpit') this.skip();
    this.timeout(60000);
    const extension = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(extension);
    api = extension;
    const deadline = Date.now() + 30000;
    while (!api.projects.length || api.projects.some((p) => p.state.recordPaths?.kind !== 'ready'
        || panels.some((panel) => p.state[panel]?.kind !== 'ready'))) {
      if (Date.now() >= deadline) throw new Error('Record lists and paths did not load during activation');
      await new Promise((done) => setTimeout(done, 50));
    }
    for (const panel of panels) await vscode.commands.executeCommand(`bioSteward.${panel}.refresh`);
  });

  it('keeps the projects separate in both panels', function () {
    if (profile !== 'multi-cockpit') this.skip();
    for (const panel of panels) {
      const groups = api[panel].tree.nodes;
      assert.deepEqual(new Set(groups.map(({ root }) => root)), new Set(api.projects.map(({ root }) => root)));
      assert.ok(groups.every(({ kind, root, children }) =>
        kind === 'records-project' && children?.every((child) => child.root === root)));
    }
  });

  it('opens every CLI-reported file, including the invalid research record', async function () {
    if (profile !== 'geo-records') this.skip();
    const { root } = api.project;
    assert.deepEqual(api.researchRecords.tree.nodes.map(({ path }) => path), [
      'development/record-notes/gap-10.toml', 'development/record-notes/gap-2.toml',
      'development/record-notes/gap-99.toml', 'development/record-notes/gap-invalid.toml',
    ]);
    assert.deepEqual(api.studies.tree.nodes.map(({ description }) => description?.split(' · ').at(-1)),
      ['Fingerprint: FAIL', 'Fingerprint: PASS']);
    try {
      for (const panel of panels) {
        const { tree } = api[panel];
        for (const path of tree.nodes.map((row) => row.path)) {
          assert.ok(path);
          const row = tree.nodes.find((item) => item.path === path);
          assert.ok(row);
          const command = tree.getTreeItem(row).command;
          assert.ok(command);
          const opened = await vscode.commands.executeCommand<vscode.Uri>(command.command, ...command.arguments ?? []);
          assert.ok(opened);
          assert.equal(opened.fsPath, join(root, path));
          assert.equal(vscode.window.activeTextEditor?.document.uri.fsPath, opened.fsPath);
          assert.equal(await vscode.commands.executeCommand(command.command, { ...row }), undefined);
        }
      }
    } finally {
      await vscode.commands.executeCommand('workbench.action.closeAllEditors');
    }
  });
});
