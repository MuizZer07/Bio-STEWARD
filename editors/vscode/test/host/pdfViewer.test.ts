import { waitForDetection } from './detection';
// Host suite for N03 (STW-062) and B03: the built-in PDF viewer on the toy worked example as published: its built paper
// (paper/main.pdf) through Open PDF and its exported talk (talks/progress-update/slides.pdf) through Open Export.
// The page count pdf.js reports is checked against a count made here without pdf.js.
import { strict as assert } from 'node:assert';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, truncateSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { inflateSync } from 'node:zlib';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { PDF_LIMIT_BYTES, PDF_VIEWER_TYPE, viewerCsp } from '../../src/model/pdfViewer';
import { paperRowId, talkRowId } from '../../src/model/publication';

const profile = process.env.BIO_STEWARD_TEST_EXAMPLE;
const sha256 = (path: string) => createHash('sha256').update(readFileSync(path)).digest('hex');
const tabs = () => vscode.window.tabGroups.all.flatMap((group) => group.tabs);
const viewerTabs = () => tabs().filter((tab) => tab.input instanceof vscode.TabInputWebview && tab.input.viewType.endsWith(PDF_VIEWER_TYPE));
const textTabs = (path: string) => tabs().filter((tab) => (tab.input as { uri?: vscode.Uri } | undefined)?.uri?.fsPath === path);

// The pages of a PDF, counted without pdf.js: every `/Type /Page` object, in the file and in its deflated streams
// (object streams hold them in PDF 1.5 and later).
function countPages(path: string): number {
  const bytes = readFileSync(path);
  const text = bytes.toString('latin1');
  const parts = [text];
  const stream = /stream\r?\n/g;
  for (let m = stream.exec(text); m; m = stream.exec(text)) {
    const start = m.index + m[0].length;
    const end = text.indexOf('endstream', start);
    if (end < 0) break;
    try {
      parts.push(inflateSync(bytes.subarray(start, end), { finishFlush: 2 }).toString('latin1'));
    } catch {
      // not a deflated stream
    }
    stream.lastIndex = end + 'endstream'.length;
  }
  return parts.join('\n').match(/\/Type\s*\/Page(?![A-Za-z])/g)?.length ?? 0;
}

async function within<T>(promise: Promise<T>, what: string, ms = 20000): Promise<T> {
  let timer: NodeJS.Timeout | undefined;
  const late = new Promise<never>((_, reject) => { timer = setTimeout(() => reject(new Error(`${what}: no answer in ${ms} ms`)), ms); });
  try {
    return await Promise.race([promise, late]);
  } finally {
    clearTimeout(timer);
  }
}

async function until(test: () => boolean, what: string, ms = 20000): Promise<void> {
  const deadline = Date.now() + ms;
  while (!test()) {
    if (Date.now() >= deadline) throw new Error(`${what}: not within ${ms} ms`);
    await new Promise((done) => setTimeout(done, 50));
  }
}

describe('Built-in PDF viewer (N03)', () => {
  let api: TestApi;
  let paper: string;
  let slides: string;

  before(async function () {
    // tools/host_tests_docker.sh sets this: pdf.js never answers inside the Linux container, so the viewer runs in the
    // macOS host run before each tag instead.
    if (profile !== 'toy' || process.env.BIO_STEWARD_HOST_SKIP_PDF === '1') this.skip();
    this.timeout(60000);
    const activated = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(activated);
    api = activated;
    await waitForDetection(api);
    await vscode.commands.executeCommand('bioSteward.papers.refresh');
    await vscode.commands.executeCommand('bioSteward.talks.refresh');
    paper = join(api.project.root, 'paper', 'main.pdf');
    slides = join(api.project.root, 'talks', 'progress-update', 'slides.pdf');
  });

  afterEach(async () => {
    await vscode.workspace.getConfiguration('bioSteward').update('pdf.viewer', undefined, vscode.ConfigurationTarget.Global);
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
  });

  const paperRow = () => api.papers.view.tree.nodes.find((node) => node.id === paperRowId(api.project.root, 'main'))!;
  const talkRow = () => api.talks.tree.nodes.find((node) => node.id === talkRowId(api.project.root, 'progress-update'))!;

  it('test_AH25_built_pdf_exposes_navigation_in_the_offline_webview', async function () {
    this.timeout(40000);
    const before = sha256(paper);
    const expected = countPages(paper);
    assert.ok(expected >= 1, 'the fixture PDF has pages');
    const opened = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.openPdf', paperRow());
    assert.equal(opened.fsPath, paper);
    const uri = vscode.Uri.file(paper);
    const loaded = await within(api.pdfViewer.whenLoaded(uri), 'pdf.js opening the paper');
    assert.equal(loaded.pages, expected, 'pdf.js counts the pages the file holds');
    assert.equal(loaded.worker, true, 'pdf.js parses in a Web Worker, off the page and off the extension host');
    const state = api.pdfViewer.state(uri)!;
    assert.equal(state.error, undefined);
    assert.ok(state.panel.viewType.endsWith(PDF_VIEWER_TYPE));
    assert.ok(state.html.includes(`content="${viewerCsp(state.nonce, state.panel.webview.cspSource)}"`), 'the strict CSP is the page\'s');
    for (const id of ['previous-page', 'next-page', 'jump-page', 'go-page']) assert.ok(state.html.includes(`id="${id}"`));
    assert.match(state.html, /:focus-visible[^}]+--vscode-focusBorder/);
    assert.equal(state.panel.webview.options.enableForms, false);
    assert.deepEqual(state.panel.webview.options.localResourceRoots?.map((root) => root.path.split('/').slice(-2).join('/')), ['media/pdf']);
    // The first page is drawn, and not more pages than the file has.
    await until(() => (api.pdfViewer.state(uri)?.view?.drawn ?? 0) >= 1, 'the first page drawn');
    const view = api.pdfViewer.state(uri)!.view!;
    assert.equal(view.pages, expected);
    assert.equal(view.page, 1);
    assert.equal(view.zoom, 'fit-width');
    assert.ok(view.drawn <= expected);
    assert.equal(viewerTabs().length, 1);
    assert.equal(textTabs(paper).length, 0, 'not opened as a text editor');
    assert.equal(vscode.workspace.textDocuments.some((d) => d.uri.fsPath === paper), false);
    assert.equal(sha256(paper), before, 'the PDF is unchanged');
  });

  it('reuses the panel when the same file is opened again, from the Build row too', async function () {
    this.timeout(40000);
    await vscode.commands.executeCommand('bioSteward.row.openPdf', paperRow());
    const uri = vscode.Uri.file(paper);
    await within(api.pdfViewer.whenLoaded(uri), 'first open');
    const first = api.pdfViewer.state(uri)!.panel;
    const build = paperRow().children!.find((child) => child.kind === 'paper-build')!;
    await vscode.commands.executeCommand('bioSteward.row.open', build);
    const action = /href="command:(bioSteward\.details\.openSource)\?([^"]+)">Open PDF<\/a>/.exec(api.details.summaryHtml ?? '');
    assert.ok(action);
    await vscode.commands.executeCommand(action[1], ...JSON.parse(decodeURIComponent(action[2])));
    await within(api.pdfViewer.whenLoaded(uri), 'second open');
    assert.equal(api.pdfViewer.state(uri)!.panel, first, 'the same panel');
    assert.equal(api.pdfViewer.openCount, 1);
    assert.equal(viewerTabs().length, 1);
  });

  it('test_AH21_caches_the_worker_across_panel_restarts: sends the worker text with the first open after a page\'s ready only, not with every open (B03)', async function () {
    this.timeout(60000);
    const uri = vscode.Uri.file(paper);
    await vscode.commands.executeCommand('bioSteward.row.openPdf', paperRow());
    await within(api.pdfViewer.whenLoaded(uri), 'first open');
    assert.deepEqual(api.pdfViewer.state(uri)!.sent, { opens: 1, workers: 1 }, 'the first open carries the worker');
    for (let again = 1; again <= 3; again += 1) {
      await vscode.commands.executeCommand('bioSteward.row.openPdf', paperRow());
      const loaded = await within(api.pdfViewer.whenLoaded(uri), `open ${again + 1}`);
      assert.equal(loaded.pages, countPages(paper), 'the file is shown again');
      assert.equal(loaded.worker, true, 'the page still parses in its Web Worker');
      assert.deepEqual(api.pdfViewer.state(uri)!.sent, { opens: again + 1, workers: 1 }, `open ${again + 1}: the bytes alone`);
    }
    // Another file in the same tab group hides the paper; its page is not kept, so the paper shown again is a new
    // page, which asks with its ready and gets the worker once more.
    await vscode.commands.executeCommand('bioSteward.row.openExport', talkRow());
    await within(api.pdfViewer.whenLoaded(vscode.Uri.file(slides)), 'the slides');
    assert.deepEqual(api.pdfViewer.state(vscode.Uri.file(slides))!.sent, { opens: 1, workers: 1 });
    await until(() => !api.pdfViewer.state(uri)!.panel.visible, 'the paper hidden');
    await vscode.commands.executeCommand('bioSteward.row.openPdf', paperRow());
    await until(() => api.pdfViewer.state(uri)!.sent.workers === 2 && api.pdfViewer.state(uri)!.loaded !== undefined,
      'the restarted page given the worker and the file');
    const restarted = api.pdfViewer.state(uri)!;
    assert.equal(restarted.error, undefined);
    assert.equal(restarted.loaded!.worker, true);
    assert.equal(restarted.loaded!.pages, countPages(paper));
    assert.equal(api.pdfViewer.workerReads, 1, 'both panels and the restarted page share the same worker source');
  });

  it('test_AH21_rejects_pdfs_over_50_mib_before_allocating_a_panel', async () => {
    const scratch = mkdtempSync(join(tmpdir(), 'steward-large-pdf-'));
    try {
      const file = join(scratch, 'large.pdf');
      writeFileSync(file, '%PDF-1.7');
      truncateSync(file, PDF_LIMIT_BYTES + 1);
      const before = api.pdfViewer.openCount;
      assert.equal(await api.pdfViewer.open(vscode.Uri.file(file)), undefined);
      assert.equal(api.pdfViewer.openCount, before);
      await vscode.commands.executeCommand('notifications.clearAll');
    } finally {
      rmSync(scratch, { recursive: true, force: true });
    }
  });

  it('shows an exported talk with Open Export in its own panel', async function () {
    this.timeout(40000);
    const before = sha256(slides);
    const exported = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.openExport', talkRow());
    assert.equal(exported.fsPath, slides);
    const loaded = await within(api.pdfViewer.whenLoaded(vscode.Uri.file(slides)), 'pdf.js opening the slides');
    assert.equal(loaded.pages, countPages(slides));
    const second = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.openPdf', paperRow());
    assert.equal(second?.fsPath, paper);
    assert.ok(api.pdfViewer.state(vscode.Uri.file(slides)), 'the slides panel stays open');
    await within(api.pdfViewer.whenLoaded(vscode.Uri.file(paper)), 'pdf.js opening the paper');
    assert.ok(api.pdfViewer.state(vscode.Uri.file(slides)), 'the slides tab is not replaced by the paper');
    assert.equal(api.pdfViewer.openCount, 2, 'one panel per file');
    assert.equal(viewerTabs().length, 2);
    assert.ok(viewerTabs().every((tab) => !tab.isPreview), 'each file keeps its own tab');
    assert.equal(sha256(slides), before);
  });

  it('frees the panel and its listeners on close', async function () {
    this.timeout(40000);
    await vscode.commands.executeCommand('bioSteward.row.openPdf', paperRow());
    const uri = vscode.Uri.file(paper);
    await within(api.pdfViewer.whenLoaded(uri), 'open');
    assert.equal(api.pdfViewer.listenerCount(uri), 2);
    let disposed = false;
    api.pdfViewer.state(uri)!.panel.onDidDispose(() => { disposed = true; });
    await vscode.commands.executeCommand('workbench.action.closeActiveEditor');
    await until(() => disposed, 'the panel disposed');
    assert.equal(api.pdfViewer.openCount, 0);
    assert.equal(api.pdfViewer.state(uri), undefined);
    assert.equal(api.pdfViewer.listenerCount(uri), 0);
    assert.equal(viewerTabs().length, 0);
    await assert.rejects(api.pdfViewer.whenLoaded(uri), /No PDF panel/);
  });

  it('leaves no panel, tab or listener after ten open and close cycles', async function () {
    this.timeout(120000);
    const uri = vscode.Uri.file(paper);
    const before = sha256(paper);
    for (let cycle = 0; cycle < 10; cycle += 1) {
      await vscode.commands.executeCommand('bioSteward.row.openPdf', paperRow());
      const loaded = await within(api.pdfViewer.whenLoaded(uri), `cycle ${cycle + 1}`);
      assert.equal(loaded.pages, countPages(paper));
      const panel = api.pdfViewer.state(uri)!.panel;
      panel.dispose();
      assert.equal(api.pdfViewer.openCount, 0, `cycle ${cycle + 1}`);
    }
    await until(() => viewerTabs().length === 0, 'no viewer tab left');
    assert.equal(api.pdfViewer.listenerCount(uri), 0);
    assert.equal(sha256(paper), before);
  });

  it('hands the PDF to VS Code when bioSteward.pdf.viewer is vscode', async function () {
    this.timeout(40000);
    await vscode.workspace.getConfiguration('bioSteward').update('pdf.viewer', 'vscode', vscode.ConfigurationTarget.Global);
    const opened = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.openPdf', paperRow());
    assert.equal(opened.fsPath, paper);
    assert.equal(api.pdfViewer.openCount, 0, 'the built-in viewer is not used');
    assert.equal(viewerTabs().length, 0);
    await until(() => textTabs(paper).length === 1, 'a VS Code tab for the PDF');
  });
});
