import { waitForDetection } from './detection';
import { strict as assert } from 'node:assert';
import { rm, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import * as vscode from 'vscode';
import { panelHelpUri, type TestApi } from '../../src/extension';
import { DETAILS_SCHEME } from '../../src/ui/preview';
import { OPEN_ROW_COMMAND } from '../../src/ui/tree';

describe('Release Readiness in VS Code (B02)', () => {
  it('test_AH5_refreshes_release_readiness_when_revealed', async function () {
    if (process.env.BIO_STEWARD_TEST_EXAMPLE !== 'toy') this.skip();
    this.timeout(30000);
    const api = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(api);
    await waitForDetection(api);
    const { project, releaseReadiness } = api;
    assert.ok(project.recentRuns.every(({ args }) => args !== 'release readiness --format json'));
    await vscode.commands.executeCommand('workbench.action.closeSidebar');
    await vscode.commands.executeCommand('bioSteward.releaseReadiness.focus');
    const deadline = Date.now() + 15000;
    while (!project.state.releaseReadiness || project.state.releaseReadiness.kind === 'loading') {
      if (Date.now() >= deadline) throw new Error('Release Readiness did not refresh on reveal');
      await new Promise((done) => setTimeout(done, 50));
    }
    assert.ok(project.recentRuns.some(({ args }) => args === 'release readiness --format json'));
    assert.equal(releaseReadiness.tree.view?.visible, true);
    await vscode.commands.executeCommand('workbench.action.closeSidebar');
  });

  it('refreshes the CLI checklist, opens a fix file, and copies a command after confirmation', async function () {
    if (process.env.BIO_STEWARD_TEST_EXAMPLE !== 'toy') this.skip();
    this.timeout(90000);
    const extension = vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward');
    assert.ok(extension);
    const api = await extension.activate();
    const { project, releaseReadiness: view } = api;
    while (project.state.cli.kind === 'detecting') await new Promise((done) => setTimeout(done, 50));
    const files = [
      [join(project.root, 'pyproject.toml'), '[project]\nname = "fixture-project"\nversion = "1.0.0"\n'],
      [join(project.root, 'CHANGELOG.md'), '# Changelog\n\n## 0.9.0\n'],
    ];
    const created: string[] = [];
    try {
      for (const [path, contents] of files) {
        await writeFile(path, contents, { flag: 'wx' });
        created.push(path);
      }
      const start = project.recentRuns.length;
      await vscode.commands.executeCommand('bioSteward.releaseReadiness.refresh');
      assert.ok(api.refreshes.some(({ panel, ended }) => panel === 'releaseReadiness' && ended !== undefined));
      assert.ok(project.recentRuns.slice(start).some(({ args }) => args === 'release readiness --format json'));
      const read = project.state.releaseReadiness;
      assert.ok(read?.kind === 'ready');
      assert.equal(read.doc.state, 'not ready');
      assert.deepEqual(view.tree.nodes.slice(1).map(({ code }) => code), read.doc.items.map(({ id }) => id));

      const changelog = view.tree.nodes.find(({ code }) => code === 'changelog');
      assert.ok(changelog);
      assert.equal(changelog.description, 'fail · CHANGELOG.md');
      const details = await vscode.commands.executeCommand<vscode.Uri>(OPEN_ROW_COMMAND, changelog);
      assert.equal(details?.scheme, DETAILS_SCHEME);
      const opened = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.openReadinessFix', changelog);
      assert.equal(opened?.fsPath, files[1][0]);
      assert.equal(panelHelpUri(extension.extensionUri, 'releaseReadiness').fragment, 'release-readiness');

      const worktree = view.tree.nodes.find(({ code }) => code === 'worktree');
      assert.ok(worktree);
      const before = api.clipboard.count;
      const terminals = vscode.window.terminals.length;
      const open = async () => { throw new Error('A command fix cannot open a file'); };
      await vscode.commands.executeCommand('bioSteward.row.copyReadinessFix', { ...worktree });
      await view.fix(project, worktree, 'command', () => true, open, async () => false);
      assert.equal(api.clipboard.count, before);
      await view.fix(project, worktree, 'command', () => true, open, async (command, root) => {
        assert.equal(command, 'git status');
        assert.equal(root, project.root);
        return true;
      });
      assert.equal(api.clipboard.count, before + 1);
      assert.equal(api.clipboard.text, 'git status');
      assert.equal(vscode.window.terminals.length, terminals);
    } finally {
      for (const path of created.reverse()) await rm(path, { force: true });
    }
  });
});
