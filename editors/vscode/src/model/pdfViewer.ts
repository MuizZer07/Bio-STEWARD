// N03 (STW-062): the built-in PDF viewer's page, its Content Security Policy and its message protocol. No `vscode`
// import, so the unit tests check all three as plain text and data.
//
// The page (media/pdf/viewer.js) and the extension host talk in these messages, version 1:
//   page → host   { type: 'ready' }                                   the page is up and asks for the file
//                 { type: 'loaded', pages, worker }                   pdf.js opened the bytes: the page count, and
//                                                                     whether its worker runs in a Web Worker
//                 { type: 'view', page, pages, zoom, scale, drawn }   what the reader sees now (sent on a change only)
//                 { type: 'error', message }                          the file could not be shown
//   host → page   { type: 'open', version, name, data, options,       the file's bytes, read by the extension host,
//                   worker? }                                         and pdf.js's worker as text: only in the first
//                                                                     open after the page's ready (B03), since a page
//                                                                     starts its worker once and keeps it
// Anything else from the page is ignored.

export const PDF_VIEWER_TYPE = 'bioSteward.pdfViewer';
export const PDF_PROTOCOL_VERSION = 1;
export const PDF_LIMIT_BYTES = 50 * 1024 * 1024;

// The media/ folder the page may load from, and the files in it. pdfjs/ is copied in by the build (esbuild.mjs).
export const PDF_MEDIA = ['media', 'pdf'] as const;
export const PDF_PAGE_SCRIPT = 'viewer.js';
export const PDFJS_CORE = 'pdfjs/pdf.min.mjs';
export const PDFJS_WORKER = 'pdfjs/pdf.worker.min.mjs';

export type Zoom = 'fit-width' | 'fit-page' | number;
export const ZOOM_MIN = 0.25;
export const ZOOM_MAX = 4;

export type FromPage =
  | { readonly type: 'ready' }
  | { readonly type: 'loaded'; readonly pages: number; readonly worker: boolean }
  | { readonly type: 'view'; readonly page: number; readonly pages: number; readonly zoom: Zoom; readonly scale: number; readonly drawn: number }
  | { readonly type: 'error'; readonly message: string };

// The options pdf.js opens the bytes with. The page adds the bytes and nothing else:
// - no eval, no XFA forms, no scripting (pdf.js scripting is off unless asked for; the sandbox file is not shipped);
// - no fetch of any kind (no URL is given, so pdf.js reads only the bytes; no fonts, CMaps or wasm are fetched);
// - no ranges or streaming: the whole file is in memory already.
export const DOCUMENT_OPTIONS = Object.freeze({
  isEvalSupported: false,
  enableXfa: false,
  enableScripting: false,
  useWasm: false,
  useWorkerFetch: false,
  disableRange: true,
  disableStream: true,
  disableAutoFetch: true,
  stopAtErrors: false,
});

export type ToPage = {
  readonly type: 'open';
  readonly version: typeof PDF_PROTOCOL_VERSION;
  readonly name: string;
  readonly data: Uint8Array;
  readonly options: typeof DOCUMENT_OPTIONS;
  // The text of media/pdf/pdfjs/pdf.worker.min.mjs, read by the extension host: the page starts pdf.js's worker from
  // it (a worker that loads the file itself never starts in a webview, whose resources are on another origin).
  // Present in the first open after a page's ready only; later opens of the same page reuse its worker.
  readonly worker?: string;
};

export const openMessage = (name: string, data: Uint8Array, worker?: string): ToPage =>
  (worker === undefined
    ? { type: 'open', version: PDF_PROTOCOL_VERSION, name, data, options: DOCUMENT_OPTIONS }
    : { type: 'open', version: PDF_PROTOCOL_VERSION, name, data, options: DOCUMENT_OPTIONS, worker });

// B03: whether the next open message carries the worker text (about 1.3 MB). A page asks with its ready, which it
// sends once each time it starts (a new panel, or a hidden panel shown again, since no page is kept while hidden).
// The first open after that ready carries the worker; every other open (the same file sent again to a live page)
// does not. The host sends one open at a time per panel, so the worker cannot be overtaken by a later open.
export class WorkerHandOff {
  #due = false;

  // The page started and has no worker yet.
  ready(): void {
    this.#due = true;
  }

  // For the open being sent now: true once after each ready, then false.
  take(): boolean {
    const due = this.#due;
    this.#due = false;
    return due;
  }
}

const count = (value: unknown, min = 0): value is number =>
  typeof value === 'number' && Number.isInteger(value) && value >= min && value <= 1_000_000;

const zoom = (value: unknown): value is Zoom => value === 'fit-width' || value === 'fit-page'
  || (typeof value === 'number' && Number.isFinite(value) && value >= ZOOM_MIN && value <= ZOOM_MAX);

// A message from the page, checked field by field; undefined for anything that is not one of the four.
export function parseFromPage(message: unknown): FromPage | undefined {
  if (!message || typeof message !== 'object' || Array.isArray(message)) return undefined;
  const m = message as Record<string, unknown>;
  switch (m.type) {
    case 'ready':
      return { type: 'ready' };
    case 'loaded':
      return count(m.pages, 1) && typeof m.worker === 'boolean' ? { type: 'loaded', pages: m.pages, worker: m.worker } : undefined;
    case 'view':
      if (!count(m.pages, 1) || !count(m.page, 1) || m.page > m.pages || !count(m.drawn) || m.drawn > m.pages) return undefined;
      if (!zoom(m.zoom) || typeof m.scale !== 'number' || !Number.isFinite(m.scale) || m.scale <= 0) return undefined;
      return { type: 'view', page: m.page, pages: m.pages, zoom: m.zoom, scale: m.scale, drawn: m.drawn };
    case 'error':
      return typeof m.message === 'string' ? { type: 'error', message: m.message.slice(0, 500) } : undefined;
    default:
      return undefined;
  }
}

// The Content Security Policy of the page. `source` is the webview's own resource origin (webview.cspSource); the
// webview's localResourceRoots limit it to media/pdf/. Nothing else may load:
// - default-src 'none': no fetch, XHR or WebSocket (connect-src falls back to it), no frames, no objects, no images;
// - scripts: the page's one script tag by its nonce, and the pdf.js modules it imports from media/pdf/; no eval;
// - worker-src blob: the page starts pdf.js's worker from a blob of the worker's text, which the host sent;
// - styles: the page's one style tag by its nonce; fonts only as data the page made itself (pdf.js's embedded fonts).
export function viewerCsp(nonce: string, source: string): string {
  return [
    "default-src 'none'",
    `script-src 'nonce-${nonce}' ${source}`,
    'worker-src blob:',
    `style-src 'nonce-${nonce}'`,
    'font-src data:',
    "base-uri 'none'",
    "form-action 'none'",
  ].join('; ');
}

const escapeHtml = (text: string) => text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

// The page has a toolbar for navigation and zoom, followed by the pages. `script` is the webview URI of
// media/pdf/viewer.js; it finds pdf.js beside it (PDFJS_CORE, PDFJS_WORKER) and imports it only when a file arrives.
export function viewerHtml(input: { nonce: string; source: string; script: string; title: string }): string {
  const { nonce } = input;
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${viewerCsp(nonce, input.source)}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${escapeHtml(input.title)}</title>
<style nonce="${nonce}">
  html, body { margin: 0; padding: 0; height: 100%; overflow: hidden; }
  body { background: var(--vscode-editor-background); color: var(--vscode-foreground);
    font-family: var(--vscode-font-family); font-size: var(--vscode-font-size); display: flex; flex-direction: column; }
  #bar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 4px 8px; flex: none;
    border-bottom: 1px solid var(--vscode-panel-border, transparent); background: var(--vscode-editorWidget-background); }
  #bar button { background: var(--vscode-button-secondaryBackground); color: var(--vscode-button-secondaryForeground);
    border: none; padding: 2px 8px; cursor: pointer; font: inherit; border-radius: 2px; }
  #bar button:hover { background: var(--vscode-button-secondaryHoverBackground); }
  #bar button[aria-pressed="true"] { background: var(--vscode-button-background); color: var(--vscode-button-foreground); }
  #bar label { display: flex; align-items: center; gap: 4px; }
  #jump-page { width: 5ch; font: inherit; background: var(--vscode-input-background);
    color: var(--vscode-input-foreground); border: 1px solid var(--vscode-input-border, transparent); }
  #bar button:focus-visible, #jump-page:focus-visible, #pages:focus-visible {
    outline: 2px solid var(--vscode-focusBorder); outline-offset: 2px; }
  #pages:focus-visible { outline-offset: -2px; }
  #bar button:disabled, #bar button[aria-disabled="true"] { color: var(--vscode-disabledForeground); cursor: default; }
  #bar .spacer { flex: 1; }
  #status { min-width: 9em; }
  #pages { position: relative; flex: 1; overflow: auto; padding: 12px 0; }
  #pages:has(> .page)::after { content: ""; display: block; height: max(0px, calc(100% - 24px)); }
  .page { position: relative; margin: 0 auto 12px; background: #fff; box-shadow: 0 1px 4px rgba(0, 0, 0, 0.35); }
  .page canvas { display: block; width: 100%; height: 100%; }
  #message { padding: 16px; }
</style>
</head>
<body>
<div id="bar" role="toolbar" aria-label="PDF">
  <span id="status" aria-live="polite">Opening…</span>
  <button id="previous-page" type="button" title="Previous page (Page Up)" aria-disabled="true">Previous</button>
  <button id="next-page" type="button" title="Next page (Page Down)" aria-disabled="true">Next</button>
  <label for="jump-page">Page <input id="jump-page" type="number" min="1" step="1" title="Jump to page (Enter)" disabled></label>
  <button id="go-page" type="button" aria-label="Go to page" disabled>Go</button>
  <span class="spacer"></span>
  <button id="fit-width" type="button" title="Fit the page width to the panel">Fit width</button>
  <button id="fit-page" type="button" title="Show a whole page">Fit page</button>
  <button id="zoom-out" type="button" title="Zoom out (−)" aria-label="Zoom out">−</button>
  <span id="zoom" aria-live="polite"></span>
  <button id="zoom-in" type="button" title="Zoom in (+)" aria-label="Zoom in">+</button>
</div>
<div id="pages" tabindex="0" aria-label="Pages"></div>
<script nonce="${nonce}" type="module" src="${input.script}"></script>
</body>
</html>`;
}

export type PdfViewerSetting = 'builtin' | 'vscode';
export const pdfViewerSetting = (value: unknown): PdfViewerSetting => (value === 'vscode' ? 'vscode' : 'builtin');
