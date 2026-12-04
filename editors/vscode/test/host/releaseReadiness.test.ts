import { waitForDetection } from './detection';
import { strict as assert } from 'node:assert';
import { readFile, rm, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import * as vscode from 'vscode';
import { panelHelpUri, type TestApi } from '../../src/extension';
import { parseReleaseReadiness } from '../../src/model/releaseReadiness';
import type { Project } from '../../src/project';
import { ReleaseReadinessView } from '../../src/ui/releaseReadiness';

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
    assert.equal(releaseReadiness.visible, true);
    assert.equal(vscode.window.tabGroups.activeTabGroup.activeTab?.label, 'Release Readiness');
    assert.match(releaseReadiness.html ?? '', /<h1>Release Readiness<\/h1>/);
    await vscode.commands.executeCommand('workbench.action.closeActiveEditor');
  });

  it('test_s111_e2_refreshes_the_pinned_cli_checklist_and_opens_its_typed_source', async function () {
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
      const blockers = read.doc.items.filter(({ state }) => state === 'fail').length;
      const unknown = read.doc.items.filter(({ state }) => state === 'unknown').length;
      assert.equal(view.tree.nodes[0].label, `${read.doc.version} · ${blockers} ${blockers === 1 ? 'blocker' : 'blockers'} · ${unknown} unknown`);
      const changelog = view.tree.nodes.find(({ code }) => code === 'changelog');
      assert.ok(changelog);
      assert.equal(changelog.details, read.doc.items.find(({ id }) => id === 'changelog')?.detail);
      assert.deepEqual(changelog.contexts, ['open_file']);
      const opened = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.openReadinessFix', changelog);
      assert.equal(opened.fsPath, files[1][0]);
      assert.equal(panelHelpUri(extension.extensionUri, 'releaseReadiness').fragment, 'release-readiness');
    } finally {
      for (const path of created.reverse()) await rm(path, { force: true });
    }
  });

  it('opens the typed file and runs only the typed check for the current panel', async function () {
    if (process.env.BIO_STEWARD_TEST_EXAMPLE !== 'toy') this.skip();
    const api = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(api);
    const { project } = api;
    await waitForDetection(api);
    const path = join(__dirname, '..', '..', '..', 'test', 'recorded', 'release-readiness', 'actions-v1.1.json');
    const doc = parseReleaseReadiness(await readFile(path, 'utf8'));
    assert.ok(doc);
    const recordedProject = {
      root: project.root, name: project.name, state: { ...project.state, releaseReadiness: { kind: 'ready', doc } },
    } as Project;
    const view = new ReleaseReadinessView();
    try {
      view.update([recordedProject], true);
      view.show();
      assert.match(view.html ?? '', /<details><summary>Passed/);
      assert.match(view.html ?? '', /<details><summary>Does not apply/);
      const [file, check] = view.tree.nodes.slice(1);
      const actions: string[] = [];
      const open = async (path: string) => {
        actions.push(path);
        return vscode.Uri.file(join(project.root, path));
      };
      const run = async (gate: string) => { actions.push(gate); };
      await view.act(recordedProject, file, 'open_file', () => true, open, run);
      await view.act(recordedProject, check, 'run_check', () => true, open, run);
      await view.act(recordedProject, { ...check }, 'run_check', () => true, open, run);
      await view.act(recordedProject, check, 'run_check', () => false, open, run);
      await view.act(recordedProject, file, 'run_check', () => true, open, run);
      assert.deepEqual(actions, ['CHANGELOG.md', 'default']);
    } finally {
      view.dispose();
    }
  });
});
