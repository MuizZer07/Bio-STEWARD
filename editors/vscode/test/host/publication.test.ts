import { waitForDetection } from './detection';
// Host suite for W01 (RELEASE_v0.25.0_SPEC): the Papers and Talks panels of the Publication group, on the worked
// examples as published: toy (a built paper and an exported talk), geo (a paper with no PDF yet, no talk) and both in
// one window (multi). Every row is checked against what the pinned CLI prints for the same project.
import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { parsePaperStatus, parseTalkStatus } from '../../src/model/full';
import { paperRowId, pinKey, talkRowId } from '../../src/model/publication';
import type { ViewNode } from '../../src/model/views';
import { PaperPins, PINS_KEY } from '../../src/ui/publication';

const profile = process.env.BIO_STEWARD_TEST_EXAMPLE;
const sha256 = (path: string) => createHash('sha256').update(readFileSync(path)).digest('hex');
const tabUris = () => vscode.window.tabGroups.all.flatMap((group) => group.tabs)
  .map((tab) => (tab.input as { uri?: vscode.Uri } | undefined)?.uri?.fsPath).filter(Boolean);

describe('Papers and Talks panels (W01)', () => {
  let api: TestApi;

  before(async function () {
    if (profile !== 'toy' && profile !== 'geo' && profile !== 'multi') this.skip();
    this.timeout(60000);
    const activated = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(activated);
    api = activated;
    await waitForDetection(api);
    await vscode.commands.executeCommand('bioSteward.papers.refresh');
    await vscode.commands.executeCommand('bioSteward.talks.refresh');
  });

  afterEach(async () => {
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
  });

  const rowsOf = (tree: { nodes: readonly ViewNode[] }, root: string) =>
    api.projects.length === 1 ? tree.nodes : tree.nodes.find((node) => node.root === root)?.children ?? [];

  it('shows exactly what paper status and talk status print, in their order, one group per project', async function () {
    this.timeout(60000);
    await vscode.commands.executeCommand('bioSteward.papers.refresh');
    await vscode.commands.executeCommand('bioSteward.talks.refresh');
    if (profile === 'multi') {
      assert.deepEqual(api.papers.view.tree.nodes.map((n) => n.kind), ['papers-project', 'papers-project']);
      assert.deepEqual(api.talks.tree.nodes.map((n) => n.kind), ['talks-project', 'talks-project']);
    }
    for (const project of api.projects) {
      assert.ok(project.cliPath);
      const read = (args: string[]) => execFileSync(project.cliPath!, [...args, '--repo', project.root, '--format', 'json'], {
        encoding: 'utf8', env: { ...process.env, STEWARD_NO_REGISTRY: '1' },
      });
      const papers = parsePaperStatus(read(['paper', 'status']));
      const talks = parseTalkStatus(read(['talk', 'status']));
      assert.ok(papers && talks && project.state.papers?.kind === 'ready' && project.state.talks?.kind === 'ready');
      assert.deepEqual(project.state.papers.doc, papers);
      assert.deepEqual(project.state.talks.doc, talks);
      assert.deepEqual(rowsOf(api.papers.view.tree, project.root).filter((n) => n.kind === 'paper').map((n) => n.id),
        papers.papers.map((paper) => paperRowId(project.root, paper.name)));
      assert.deepEqual(rowsOf(api.talks.tree, project.root).filter((n) => n.kind === 'talk').map((n) => n.id),
        talks.talks.map((talk) => talkRowId(project.root, talk.name)));
    }
  });

  it('opens the built PDF in the PDF viewer without changing it, and the spec on a click', async function () {
    if (profile !== 'toy') this.skip();
    const { project } = api;
    const tree = api.papers.view.tree;
    const row = () => tree.nodes.find((node) => node.id === paperRowId(project.root, 'main'))!;
    const item = tree.getTreeItem(row());
    assert.equal(item.contextValue, 'paper unpinned pdf editor-file');
    const pdf = join(project.root, 'paper', 'main.pdf');
    const before = sha256(pdf);

    const opened = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.openPdf', row());
    assert.equal(opened.fsPath, pdf);
    // N03: the built-in viewer (the default of bioSteward.pdf.viewer) shows it; the viewer's own suite checks it.
    assert.ok(api.pdfViewer.state(vscode.Uri.file(pdf)), 'a viewer panel shows the PDF');
    assert.equal(vscode.workspace.textDocuments.some((d) => d.uri.fsPath === pdf && d.isDirty), false);
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
    // The Build row opens a status page with the artifact action.
    const build = row().children!.find((child) => child.kind === 'paper-build')!;
    assert.equal(tree.getTreeItem(build).contextValue, 'paper-build pdf');
    const clicked = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.open', build);
    assert.match((await vscode.workspace.openTextDocument(clicked)).getText(), /PDF for main is available/);
    assert.equal(sha256(pdf), before, 'the PDF is unchanged');

    // The tree may have been drawn again meanwhile: click the row as it is now.
    const click = tree.getTreeItem(row()).command!;
    const spec = await vscode.commands.executeCommand<vscode.Uri>(click.command, ...click.arguments ?? []);
    assert.equal(spec.fsPath, join(project.root, 'paper', 'spec.toml'));
    assert.equal(vscode.window.activeTextEditor?.document.uri.fsPath, spec.fsPath);

    const details = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.publicationDetails', row());
    assert.equal(details.fsPath, spec.fsPath);
    await vscode.commands.executeCommand('bioSteward.path.refresh');
    assert.ok(!row().children?.some(({ label }) => label === 'Publication path'), 'the path is not repeated under the paper');
    const path = rowsOf(tree, project.root).find(({ label }) => label === 'Publication path');
    assert.ok(path?.children?.some((stage) => stage.kind === 'path-stage'));
    assert.ok(api.publication.tree.nodes.some(({ label }) => label === 'Publication path'));
    const brief = await vscode.commands.executeCommand<string>('bioSteward.row.handToAgent', row());
    assert.ok(brief.startsWith('Paper main for Generic preprint server (example)'), brief);
    assert.equal(api.clipboard.text, brief);
  });

  it('pins a paper first and unpins it', async function () {
    if (profile !== 'toy' && profile !== 'multi') this.skip();
    const project = api.projects.find((p) => p.state.papers?.kind === 'ready' && p.state.papers.doc.papers.some((x) => x.build.pdf))!;
    const tree = api.papers.view.tree;
    const row = () => rowsOf(tree, project.root).find((node) => node.id === paperRowId(project.root, 'main'))!;
    const key = pinKey(project.root, 'main');
    try {
      assert.equal(await vscode.commands.executeCommand('bioSteward.row.pinPaper', row()), true);
      assert.ok(api.papers.pins.has(key));
      assert.equal(rowsOf(tree, project.root)[0].id, paperRowId(project.root, 'main'), 'the pinned paper comes first');
      assert.equal(tree.getTreeItem(row()).contextValue, 'paper pinned pdf editor-file');
      assert.ok(row().description!.startsWith('pinned · '));
      assert.equal(await vscode.commands.executeCommand('bioSteward.row.pinPaper', row()), false, 'already pinned');
    } finally {
      assert.equal(await vscode.commands.executeCommand('bioSteward.row.unpinPaper', row()), true);
    }
    assert.equal(api.papers.pins.has(key), false);
    assert.equal(tree.getTreeItem(row()).contextValue, 'paper unpinned pdf editor-file');
    assert.ok(!row().description!.includes('pinned'));
  });

  it('keeps pins in the storage it is given, read back the same, and never marks them for Settings Sync', async () => {
    const values = new Map<string, unknown>();
    const memento = {
      keys: () => [...values.keys()],
      get: <T>(key: string, fallback?: T) => (values.has(key) ? values.get(key) as T : fallback),
      update: async (key: string, value: unknown) => { values.set(key, value); },
    } as vscode.Memento;
    const first = new PaperPins(memento);
    assert.equal(await first.set('/w/toy', 'main', true), true);
    assert.equal(await first.set('/w/geo', 'main', true), true);
    assert.equal(await first.set('/w/geo', 'main', false), true);
    first.dispose();
    assert.deepEqual(values.get(PINS_KEY), [pinKey('/w/toy', 'main')]);
    const again = new PaperPins(memento);
    assert.ok(again.has(pinKey('/w/toy', 'main')) && !again.has(pinKey('/w/geo', 'main')));
    again.dispose();
    values.set(PINS_KEY, 'not a list');
    assert.equal(new PaperPins(memento).has(pinKey('/w/toy', 'main')), false, 'unreadable storage pins nothing');
    const bundle = readFileSync(join(__dirname, '..', '..', '..', 'dist', 'extension.js'), 'utf8');
    assert.doesNotMatch(bundle, /setKeysForSync/, 'nothing is synchronised across machines');
  });

  it('opens a talk\'s plan on a click and its exported PDF with Open Export', async function () {
    if (profile !== 'toy') this.skip();
    const { project } = api;
    const tree = api.talks.tree;
    const row = () => tree.nodes.find((node) => node.id === talkRowId(project.root, 'progress-update'))!;
    const item = tree.getTreeItem(row());
    assert.equal(item.contextValue, 'talk export editor-file');
    const plan = await vscode.commands.executeCommand<vscode.Uri>(item.command!.command, ...item.command!.arguments ?? []);
    assert.equal(plan.fsPath, join(project.root, 'talks', 'progress-update', 'talk.toml'));
    const pdf = join(project.root, 'talks', 'progress-update', 'slides.pdf');
    const before = sha256(pdf);
    const exported = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.openExport', row());
    assert.equal(exported.fsPath, pdf);
    assert.ok(api.pdfViewer.state(vscode.Uri.file(pdf)), 'a viewer panel shows the exported PDF');
    assert.equal(sha256(pdf), before);
    const layout = row().children!.find((child) => child.kind === 'talk-layout')!;
    assert.equal(layout.children?.length, 1);
    assert.doesNotMatch(layout.children![0].label, /^R-\d+/);
    const page = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.open', layout.children![0]);
    assert.equal(page.scheme, 'bio-steward-details');
  });

  it('offers no PDF for a paper that is not built, and says there is no talk', async function () {
    if (profile !== 'geo') this.skip();
    const { project } = api;
    const row = api.papers.view.tree.nodes.find((node) => node.id === paperRowId(project.root, 'main'))!;
    assert.equal(api.papers.view.tree.getTreeItem(row).contextValue, 'paper unpinned editor-file');
    assert.ok(row.description!.startsWith('no PDF built yet · '));
    assert.equal(await vscode.commands.executeCommand('bioSteward.row.openPdf', row), undefined);
    assert.equal(tabUris().length, 0);
    assert.equal(api.pdfViewer.openCount, 0);
    assert.deepEqual(api.talks.tree.nodes.map((n) => [n.kind, n.label]),
      [['talks-note', 'No talks are configured for this project.']]);
  });

  it('acts on nothing that did not come from its tree', async () => {
    const root = api.projects[0].root;
    const forged = [
      { id: paperRowId(root, 'main'), kind: 'paper', root, contexts: ['unpinned', 'pdf'] },
      { id: talkRowId(root, 'progress-update'), kind: 'talk', root, contexts: ['export'] },
    ];
    for (const node of forged) {
      for (const command of ['openPdf', 'openExport', 'pinPaper', 'unpinPaper', 'publicationDetails', 'handToAgent']) {
        assert.equal(await vscode.commands.executeCommand(`bioSteward.row.${command}`, node), undefined, command);
      }
    }
    assert.equal(api.papers.pins.has(pinKey(root, 'main')), false);
    assert.equal(tabUris().length, 0);
    assert.equal(api.pdfViewer.openCount, 0);
  });
});
