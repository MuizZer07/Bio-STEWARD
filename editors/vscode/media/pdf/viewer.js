// N03 (STW-062): the page of the built-in PDF viewer. It runs in the webview, never in the extension host.
//
// - The extension host reads the file and sends its bytes ({ type: 'open' }); this page has no file-system access and
//   loads nothing from the network (the page's Content Security Policy forbids it).
// - pdf.js (pdfjs/, copied in by the build) is imported only when the first file arrives; its worker runs off the
//   page's thread, started once from the source text the extension host sends with the first file after this
//   page's ready (later files come without it and reuse the worker).
// - Pages are drawn to a canvas as they come near the view and released when they leave it, so only a few canvases
//   exist at a time. Nothing runs while the reader is idle: no timers, only scroll, resize and key events.
// - No annotation layer, text layer, links or forms: a page is pixels only.
// The message protocol is documented in src/model/pdfViewer.ts.

const vscode = acquireVsCodeApi();
const PDFJS_CORE = new URL('pdfjs/pdf.min.mjs', import.meta.url).href;
const ZOOM_MIN = 0.25;
const ZOOM_MAX = 4;
const STEP = 1.25;
const GAP = 12;
// At most this many canvas pixels per page (about 64 MB of memory at 4 bytes a pixel).
const MAX_PIXELS = 16 * 1024 * 1024;

const pagesEl = document.getElementById('pages');
const statusEl = document.getElementById('status');
const zoomEl = document.getElementById('zoom');
const buttons = {
  fitWidth: document.getElementById('fit-width'),
  fitPage: document.getElementById('fit-page'),
  zoomIn: document.getElementById('zoom-in'),
  zoomOut: document.getElementById('zoom-out'),
};

let pdfjs;
let worker;
// The worker's source text, kept from the first file that brings it: until it has arrived, a file without it waits
// for the one that answers this page's ready, which carries it.
let workerSource;
let loadingTask;
let doc;
let sizes = [];
let generation = 0;
let observer;
let current = 1;
let scale = 1;
let lastView = '';
let frame = 0;
const drawn = new Map();
const saved = vscode.getState() ?? {};
let zoom = validZoom(saved.zoom) ? saved.zoom : 'fit-width';

function validZoom(value) {
  return value === 'fit-width' || value === 'fit-page'
    || (typeof value === 'number' && Number.isFinite(value) && value >= ZOOM_MIN && value <= ZOOM_MAX);
}

const clamp = (value) => Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, value));

function message(text) {
  pagesEl.replaceChildren();
  const p = document.createElement('p');
  p.id = 'message';
  p.textContent = text;
  pagesEl.append(p);
}

async function close() {
  generation += 1;
  observer?.disconnect();
  observer = undefined;
  for (const n of [...drawn.keys()]) release(n);
  const task = loadingTask;
  loadingTask = undefined;
  doc = undefined;
  sizes = [];
  if (task) await task.destroy().catch(() => undefined);
}

// pdf.js's worker, started once per page from the worker's source text, which the extension host read from
// media/pdf/pdfjs/ and sent with the first file after this page's ready. (A worker that imports the file itself
// never starts in a webview: the webview's resources are on another origin.) Without a worker, pdf.js parses on this
// page's thread instead. The text is let go once the worker runs.
function startWorker(source) {
  if (worker || typeof source !== 'string' || typeof Worker !== 'function') return;
  const url = URL.createObjectURL(new Blob([source], { type: 'text/javascript' }));
  try {
    worker = new Worker(url, { type: 'module' });
    pdfjs.GlobalWorkerOptions.workerPort = worker;
    workerSource = '';
  } catch {
    worker = undefined;
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function open(file) {
  await close();
  const mine = generation;
  statusEl.textContent = 'Opening…';
  try {
    pdfjs ??= await import(PDFJS_CORE);
    startWorker(workerSource);
    // The options come from the extension (DOCUMENT_OPTIONS): no eval, no scripting, no forms, no fetch.
    const task = pdfjs.getDocument({ ...file.options, data: file.data });
    loadingTask = task;
    const opened = await task.promise;
    if (mine !== generation) return;
    const next = [];
    for (let n = 1; n <= opened.numPages; n += 1) {
      const viewport = (await opened.getPage(n)).getViewport({ scale: 1 });
      next.push({ width: viewport.width, height: viewport.height });
    }
    if (mine !== generation) return;
    doc = opened;
    sizes = next;
    vscode.postMessage({ type: 'loaded', pages: doc.numPages, worker: worker !== undefined });
    current = Math.min(Math.max(1, Number((vscode.getState() ?? {}).page) || 1), doc.numPages);
    layout(current);
  } catch (error) {
    if (mine !== generation) return;
    const text = `This PDF could not be shown: ${error?.message ?? String(error)}`;
    statusEl.textContent = 'Not shown';
    message(text);
    vscode.postMessage({ type: 'error', message: text });
  }
}

function fitScale() {
  if (typeof zoom === 'number') return zoom;
  const width = Math.max(1, pagesEl.clientWidth - 2 * GAP);
  const widest = Math.max(...sizes.map((s) => s.width));
  if (zoom === 'fit-width') return clamp(width / widest);
  const page = sizes[current - 1] ?? sizes[0];
  return clamp(Math.min(width / page.width, Math.max(1, pagesEl.clientHeight - 2 * GAP) / page.height));
}

// Lay the pages out at the zoom (empty boxes of the right size), then draw only those near the view.
function layout(anchor) {
  if (!doc) return;
  observer?.disconnect();
  for (const n of [...drawn.keys()]) release(n);
  scale = fitScale();
  const boxes = sizes.map((size, i) => {
    const box = document.createElement('div');
    box.className = 'page';
    box.dataset.page = String(i + 1);
    box.style.width = `${Math.floor(size.width * scale)}px`;
    box.style.height = `${Math.floor(size.height * scale)}px`;
    return box;
  });
  pagesEl.replaceChildren(...boxes);
  observer = new IntersectionObserver(onIntersect, { root: pagesEl, rootMargin: '50% 0px' });
  for (const box of boxes) observer.observe(box);
  scrollToPage(anchor);
  update();
}

function onIntersect(entries) {
  for (const entry of entries) {
    const n = Number(entry.target.dataset.page);
    if (entry.isIntersecting) void draw(n, entry.target);
    else release(n);
  }
}

async function draw(n, box) {
  if (!doc || drawn.has(n)) return;
  const mine = generation;
  const entry = { canvas: document.createElement('canvas'), task: undefined };
  drawn.set(n, entry);
  try {
    const page = await doc.getPage(n);
    if (mine !== generation || drawn.get(n) !== entry) return;
    const base = page.getViewport({ scale });
    const ratio = Math.min(window.devicePixelRatio || 1, Math.sqrt(MAX_PIXELS / Math.max(1, base.width * base.height)));
    const viewport = page.getViewport({ scale: scale * ratio });
    entry.canvas.width = Math.floor(viewport.width);
    entry.canvas.height = Math.floor(viewport.height);
    box.append(entry.canvas);
    entry.task = page.render({ canvas: entry.canvas, viewport, annotationMode: pdfjs.AnnotationMode.ENABLE });
    update();
    await entry.task.promise;
  } catch (error) {
    if (error?.name !== 'RenderingCancelledException' && drawn.get(n) === entry) {
      vscode.postMessage({ type: 'error', message: `Page ${n} could not be drawn: ${error?.message ?? String(error)}` });
    }
  }
}

// A page that left the view gives its canvas memory back, and pdf.js its parsed page data.
function release(n) {
  const entry = drawn.get(n);
  if (!entry) return;
  drawn.delete(n);
  entry.task?.cancel();
  entry.canvas.width = 0;
  entry.canvas.height = 0;
  entry.canvas.remove();
  const opened = doc;
  if (opened) void opened.getPage(n).then((page) => { if (!drawn.has(n)) page.cleanup(); }).catch(() => undefined);
  update();
}

function scrollToPage(n) {
  const box = pagesEl.children[n - 1];
  if (box) pagesEl.scrollTop = Math.max(0, box.offsetTop - GAP);
}

// The page the reader is on: the first one whose lower edge is below a third of the view.
function pageInView() {
  const line = pagesEl.scrollTop + pagesEl.clientHeight / 3;
  const boxes = pagesEl.children;
  for (let i = 0; i < boxes.length; i += 1) {
    if (boxes[i].offsetTop + boxes[i].offsetHeight > line) return i + 1;
  }
  return Math.max(1, boxes.length);
}

function update() {
  if (!doc) return;
  current = pageInView();
  statusEl.textContent = `Page ${current} of ${doc.numPages}`;
  zoomEl.textContent = `${Math.round(scale * 100)}%`;
  buttons.fitWidth.setAttribute('aria-pressed', String(zoom === 'fit-width'));
  buttons.fitPage.setAttribute('aria-pressed', String(zoom === 'fit-page'));
  buttons.zoomIn.disabled = scale >= ZOOM_MAX;
  buttons.zoomOut.disabled = scale <= ZOOM_MIN;
  const view = { type: 'view', page: current, pages: doc.numPages, zoom, scale, drawn: drawn.size };
  const key = JSON.stringify(view);
  if (key === lastView) return;
  lastView = key;
  vscode.setState({ page: current, zoom });
  vscode.postMessage(view);
}

// At most one update per frame while scrolling or resizing, and none after the event stops.
function onFrame(resize) {
  if (frame) return;
  frame = requestAnimationFrame(() => {
    frame = 0;
    if (resize && typeof zoom !== 'number') layout(current);
    else update();
  });
}

function setZoom(next) {
  zoom = next;
  layout(current);
}

buttons.fitWidth.addEventListener('click', () => setZoom('fit-width'));
buttons.fitPage.addEventListener('click', () => setZoom('fit-page'));
buttons.zoomIn.addEventListener('click', () => setZoom(clamp(Math.round(scale * STEP * 100) / 100)));
buttons.zoomOut.addEventListener('click', () => setZoom(clamp(Math.round((scale / STEP) * 100) / 100)));
pagesEl.addEventListener('scroll', () => onFrame(false), { passive: true });
window.addEventListener('resize', () => onFrame(true));
document.addEventListener('keydown', (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey || !doc) return;
  if (event.key === '+' || event.key === '=') buttons.zoomIn.click();
  else if (event.key === '-') buttons.zoomOut.click();
});
// An error nothing else caught is reported too, so a page that cannot draw never fails silently.
window.addEventListener('error', (event) => {
  vscode.postMessage({ type: 'error', message: `The PDF viewer page failed: ${event.message}` });
});
window.addEventListener('unhandledrejection', (event) => {
  vscode.postMessage({ type: 'error', message: `The PDF viewer page failed: ${event.reason?.message ?? String(event.reason)}` });
});
window.addEventListener('message', (event) => {
  const data = event.data;
  if (!data || data.type !== 'open' || data.version !== 1 || !(data.data instanceof Uint8Array)) return;
  // A file sent before this page's ready was answered (a panel shown again while its page restarts): the answer to
  // the ready brings the file again, with the worker text.
  if (workerSource === undefined && typeof data.worker === 'string') workerSource = data.worker;
  if (workerSource === undefined) return;
  void open(data);
});
vscode.postMessage({ type: 'ready' });
