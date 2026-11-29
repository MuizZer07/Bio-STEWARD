// N03 (STW-062): the built-in PDF viewer. Open PDF (Papers) and Open Export (Talks, a PDF) show the file here, in a
// webview panel, with no other extension installed: read-only, offline and light.
//
// - One panel per file, reused when the file is opened again (it then shows the file as it is now).
// - The extension host reads the bytes (vscode.workspace.fs.readFile, never a write) and sends them to the page;
//   the page has no file-system access, and its CSP forbids every network load (src/model/pdfViewer.ts).
// - The text of pdf.js's worker goes with the first file after the page's ready only (B03): the page starts its
//   worker once and keeps it, so sending the same file again to a live page sends the bytes alone.
// - pdf.js runs in the webview only, and its code loads only when a PDF is first opened there.
// - The panel keeps no page alive while hidden (retainContextWhenHidden off): when shown again it asks for the file
//   again. Closing the panel frees everything: the webview, its worker and every listener here.
// - bioSteward.pdf.viewer = 'vscode' hands the file to VS Code instead, as extension 0.5.0 did.
import { randomBytes } from 'node:crypto';
import { basename } from 'node:path';
import * as vscode from 'vscode';
import {
  type FromPage, openMessage, parseFromPage, PDF_MEDIA, PDFJS_WORKER, PDF_PAGE_SCRIPT, PDF_VIEWER_TYPE, pdfViewerSetting,
  type PdfViewerSetting, viewerHtml, WorkerHandOff,
} from '../model/pdfViewer';

type Loaded = Extract<FromPage, { type: 'loaded' }>;
type View = Extract<FromPage, { type: 'view' }>;

interface Entry {
  readonly uri: vscode.Uri;
  readonly panel: vscode.WebviewPanel;
  readonly listeners: vscode.Disposable[];
  readonly nonce: string;
  readonly handOff: WorkerHandOff;
  // One open message at a time: each send waits for the one before it.
  sending: Promise<void>;
  // What was posted to the page: open messages, and how many of them carried the worker text.
  readonly sent: { opens: number; workers: number };
  loaded?: Loaded;
  view?: View;
  error?: string;
  waiters: { resolve: (loaded: Loaded) => void; reject: (error: Error) => void }[];
}

// What a test can see of one open panel.
export interface PdfPanelState {
  readonly panel: vscode.WebviewPanel;
  readonly html: string;
  readonly nonce: string;
  readonly loaded?: Loaded;
  readonly view?: View;
  readonly error?: string;
  // Open messages posted to this panel's pages, and how many carried the worker text (B03).
  readonly sent: { readonly opens: number; readonly workers: number };
}

export const pdfViewerChoice = (uri?: vscode.Uri): PdfViewerSetting =>
  pdfViewerSetting(vscode.workspace.getConfiguration('bioSteward', uri).get('pdf.viewer'));

export class PdfViewer implements vscode.Disposable {
  readonly #panels = new Map<string, Entry>();
  readonly #media: vscode.Uri;

  constructor(extensionUri: vscode.Uri, private readonly log: (line: string) => void = () => undefined) {
    this.#media = vscode.Uri.joinPath(extensionUri, ...PDF_MEDIA);
  }

  // Show a PDF: in this viewer, or (bioSteward.pdf.viewer = 'vscode') in the editor VS Code has for it.
  async show(uri: vscode.Uri): Promise<void> {
    if (pdfViewerChoice(uri) === 'vscode') {
      await vscode.commands.executeCommand('vscode.open', uri, { preview: true });
      return;
    }
    await this.open(uri);
  }

  async open(uri: vscode.Uri): Promise<vscode.WebviewPanel> {
    const existing = this.#panels.get(uri.toString());
    if (existing) {
      existing.panel.reveal();
      // A visible page is alive: send the file as it is now (a rebuilt PDF shows its new pages). A page that was
      // hidden starts again and asks for the file itself.
      if (existing.panel.visible) await this.#send(existing);
      return existing.panel;
    }
    const panel = vscode.window.createWebviewPanel(PDF_VIEWER_TYPE, `${basename(uri.fsPath)} · PDF`, vscode.ViewColumn.Active, {
      enableScripts: true,
      enableForms: false,
      enableCommandUris: false,
      enableFindWidget: false,
      retainContextWhenHidden: false,
      localResourceRoots: [this.#media],
    });
    const nonce = randomBytes(16).toString('hex');
    const entry: Entry = {
      uri, panel, listeners: [], nonce, handOff: new WorkerHandOff(), sending: Promise.resolve(), sent: { opens: 0, workers: 0 }, waiters: [],
    };
    this.#panels.set(uri.toString(), entry);
    entry.listeners.push(
      panel.webview.onDidReceiveMessage((message: unknown) => this.#receive(entry, message)),
      panel.onDidDispose(() => this.#forget(entry)),
    );
    panel.webview.html = viewerHtml({
      nonce,
      source: panel.webview.cspSource,
      script: panel.webview.asWebviewUri(vscode.Uri.joinPath(this.#media, PDF_PAGE_SCRIPT)).toString(),
      title: basename(uri.fsPath),
    });
    // VS Code opens a new panel as a preview tab, which the next opened editor replaces: keep this one, so each
    // file keeps its own tab until the reader closes it.
    if (panel.active) await vscode.commands.executeCommand('workbench.action.keepEditor');
    return panel;
  }

  // Send the file to the page, after any send still on its way, so the open that carries the worker text always
  // reaches the page first.
  #send(entry: Entry): Promise<void> {
    entry.sending = entry.sending.then(() => this.#sendNow(entry));
    return entry.sending;
  }

  async #sendNow(entry: Entry): Promise<void> {
    if (!this.#panels.has(entry.uri.toString())) return;
    entry.loaded = undefined;
    entry.view = undefined;
    entry.error = undefined;
    const withWorker = entry.handOff.take();
    let data: Uint8Array;
    let worker: string | undefined;
    try {
      data = await vscode.workspace.fs.readFile(entry.uri);
      if (withWorker) worker = new TextDecoder().decode(await vscode.workspace.fs.readFile(vscode.Uri.joinPath(this.#media, PDFJS_WORKER)));
    } catch (error) {
      // The page still has no worker: the next send tries again.
      if (withWorker) entry.handOff.ready();
      this.#fail(entry, `Could not read ${entry.uri.fsPath}: ${(error as Error).message}`);
      return;
    }
    if (!this.#panels.has(entry.uri.toString())) return;
    // readFile gives a Node Buffer, which reaches the page as a plain object; a plain Uint8Array of the same bytes
    // reaches it as a Uint8Array.
    const bytes = new Uint8Array(data.byteLength);
    bytes.set(data);
    entry.sent.opens += 1;
    if (worker !== undefined) entry.sent.workers += 1;
    await entry.panel.webview.postMessage(openMessage(basename(entry.uri.fsPath), bytes, worker));
  }

  #receive(entry: Entry, raw: unknown): void {
    if (this.#panels.get(entry.uri.toString()) !== entry) return;
    const message = parseFromPage(raw);
    if (!message) return;
    if (message.type === 'ready') {
      entry.handOff.ready();
      void this.#send(entry);
    } else if (message.type === 'loaded') {
      entry.loaded = message;
      this.log(`PDF viewer: ${entry.uri.fsPath}: ${message.pages} page(s)${message.worker ? '' : ' (pdf.js without a Web Worker)'}`);
      for (const waiter of entry.waiters.splice(0)) waiter.resolve(message);
    } else if (message.type === 'view') {
      entry.view = message;
    } else {
      this.#fail(entry, message.message);
    }
  }

  #fail(entry: Entry, text: string): void {
    entry.error = text;
    this.log(`PDF viewer: ${text}`);
    for (const waiter of entry.waiters.splice(0)) waiter.reject(new Error(text));
    void vscode.window.showWarningMessage(`Bio-STEWARD: ${text}`);
  }

  #forget(entry: Entry): void {
    if (this.#panels.get(entry.uri.toString()) === entry) this.#panels.delete(entry.uri.toString());
    for (const listener of entry.listeners.splice(0)) listener.dispose();
    for (const waiter of entry.waiters.splice(0)) waiter.reject(new Error('The PDF panel was closed.'));
  }

  // ── For the tests ──────────────────────────────────────────────────────────────────────────────────────────

  get openCount(): number {
    return this.#panels.size;
  }

  state(uri: vscode.Uri): PdfPanelState | undefined {
    const entry = this.#panels.get(uri.toString());
    if (!entry) return undefined;
    return { panel: entry.panel, html: entry.panel.webview.html, nonce: entry.nonce, loaded: entry.loaded, view: entry.view, error: entry.error,
      sent: { ...entry.sent },
    };
  }

  listenerCount(uri: vscode.Uri): number {
    return this.#panels.get(uri.toString())?.listeners.length ?? 0;
  }

  // The page count once pdf.js has opened the file (now, if it has).
  whenLoaded(uri: vscode.Uri): Promise<Loaded> {
    const entry = this.#panels.get(uri.toString());
    if (!entry) return Promise.reject(new Error(`No PDF panel for ${uri.fsPath}`));
    if (entry.loaded) return Promise.resolve(entry.loaded);
    return new Promise((resolve, reject) => entry.waiters.push({ resolve, reject }));
  }

  dispose(): void {
    for (const entry of [...this.#panels.values()]) entry.panel.dispose();
    this.#panels.clear();
  }
}
