// Unit suite for N03 (STW-062): the built-in PDF viewer's message protocol, its Content Security Policy and page,
// what its page script may do, what the .vsix carries of pdf.js, and how much that adds.
import { strict as assert } from 'node:assert';
import { readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { deflateRawSync } from 'node:zlib';
import {
  DOCUMENT_OPTIONS, openMessage, parseFromPage, PDF_PROTOCOL_VERSION, pdfViewerSetting, viewerCsp, viewerHtml, WorkerHandOff,
} from '../../src/model/pdfViewer';

const root = join(__dirname, '..', '..', '..');
const manifest = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
const lock = JSON.parse(readFileSync(join(root, 'package-lock.json'), 'utf8'));
const SOURCE = 'https://*.vscode-cdn.net';
const NONCE = '0123456789abcdef0123456789abcdef';
const directives = (csp: string) => new Map(csp.split(';').map((part) => part.trim().split(/\s+/))
  .map(([name, ...values]) => [name, values] as const));

describe('PDF viewer: the message protocol (N03)', () => {
  it('accepts the four messages a page sends, with their fields', () => {
    assert.deepEqual(parseFromPage({ type: 'ready' }), { type: 'ready' });
    assert.deepEqual(parseFromPage({ type: 'loaded', pages: 2, worker: true }), { type: 'loaded', pages: 2, worker: true });
    assert.deepEqual(parseFromPage({ type: 'view', page: 1, pages: 2, zoom: 'fit-width', scale: 1.5, drawn: 2 }),
      { type: 'view', page: 1, pages: 2, zoom: 'fit-width', scale: 1.5, drawn: 2 });
    assert.deepEqual(parseFromPage({ type: 'view', page: 2, pages: 2, zoom: 1.25, scale: 1.25, drawn: 0 }),
      { type: 'view', page: 2, pages: 2, zoom: 1.25, scale: 1.25, drawn: 0 });
    assert.deepEqual(parseFromPage({ type: 'error', message: 'bad file' }), { type: 'error', message: 'bad file' });
  });

  it('drops extra fields and caps an error text', () => {
    assert.deepEqual(parseFromPage({ type: 'ready', command: 'workbench.action.terminal.new' }), { type: 'ready' });
    const long = parseFromPage({ type: 'error', message: 'x'.repeat(5000) });
    assert.equal(long?.type === 'error' && long.message.length, 500);
  });

  it('ignores anything else', () => {
    const bad: unknown[] = [
      undefined, null, 'ready', 42, [], ['ready'], {}, { type: 'open' }, { type: 'command', command: 'x' },
      { type: 'loaded' }, { type: 'loaded', pages: 0, worker: true }, { type: 'loaded', pages: 1.5, worker: true },
      { type: 'loaded', pages: '2', worker: true }, { type: 'loaded', pages: 2 },
      { type: 'view', page: 3, pages: 2, zoom: 'fit-page', scale: 1, drawn: 0 },
      { type: 'view', page: 0, pages: 2, zoom: 'fit-page', scale: 1, drawn: 0 },
      { type: 'view', page: 1, pages: 2, zoom: 'fit-all', scale: 1, drawn: 0 },
      { type: 'view', page: 1, pages: 2, zoom: 9, scale: 1, drawn: 0 },
      { type: 'view', page: 1, pages: 2, zoom: 'fit-page', scale: 0, drawn: 0 },
      { type: 'view', page: 1, pages: 2, zoom: 'fit-page', scale: Number.NaN, drawn: 0 },
      { type: 'view', page: 1, pages: 2, zoom: 'fit-page', scale: 1, drawn: 3 },
      { type: 'error' }, { type: 'error', message: 7 },
    ];
    for (const message of bad) assert.equal(parseFromPage(message), undefined, JSON.stringify(message));
  });

  it('sends the bytes with options that turn off eval, scripting, forms and every fetch', () => {
    const data = new Uint8Array([37, 80, 68, 70]);
    const message = openMessage('main.pdf', data, 'worker source');
    assert.equal(message.type, 'open');
    assert.equal(message.version, PDF_PROTOCOL_VERSION);
    assert.equal(message.name, 'main.pdf');
    assert.equal(message.data, data, 'the bytes given, unchanged');
    assert.equal(message.worker, 'worker source');
    assert.deepEqual(Object.keys(message).sort(), ['data', 'name', 'options', 'type', 'version', 'worker']);
    assert.equal(message.options, DOCUMENT_OPTIONS);
    assert.equal(DOCUMENT_OPTIONS.isEvalSupported, false);
    assert.equal(DOCUMENT_OPTIONS.enableScripting, false);
    assert.equal(DOCUMENT_OPTIONS.enableXfa, false);
    assert.equal(DOCUMENT_OPTIONS.useWasm, false);
    assert.equal(DOCUMENT_OPTIONS.useWorkerFetch, false);
    assert.ok(Object.isFrozen(DOCUMENT_OPTIONS));
    for (const key of Object.keys(DOCUMENT_OPTIONS)) assert.doesNotMatch(key, /url|src/i, `no location given to pdf.js: ${key}`);
  });

  it('sends the worker text only when given, and no worker key otherwise (B03)', () => {
    const data = new Uint8Array([37, 80, 68, 70]);
    const again = openMessage('main.pdf', data);
    assert.deepEqual(Object.keys(again).sort(), ['data', 'name', 'options', 'type', 'version']);
    assert.equal('worker' in again, false, 'a later open carries the bytes alone');
    assert.equal(again.data, data);
    assert.equal(again.options, DOCUMENT_OPTIONS);
  });

  it('hands the worker over once after each ready of a page, never with a later open (B03)', () => {
    const handOff = new WorkerHandOff();
    assert.equal(handOff.take(), false, 'no page has asked yet');
    handOff.ready();
    assert.equal(handOff.take(), true, 'the first open after the ready carries the worker');
    for (let reopen = 0; reopen < 5; reopen += 1) assert.equal(handOff.take(), false, `reopen ${reopen + 1}: bytes only`);
    // A hidden panel shown again starts a new page, which sends ready again and needs the worker again.
    handOff.ready();
    handOff.ready();
    assert.equal(handOff.take(), true);
    assert.equal(handOff.take(), false, 'two readies before one open still send the worker once');
  });

  it('reads the setting as builtin unless it says vscode', () => {
    assert.equal(pdfViewerSetting('vscode'), 'vscode');
    for (const value of ['builtin', undefined, '', 'VSCODE', 3]) assert.equal(pdfViewerSetting(value), 'builtin');
  });
});

describe('PDF viewer: the Content Security Policy and the page (N03)', () => {
  const csp = viewerCsp(NONCE, SOURCE);
  const policy = directives(csp);

  it('allows nothing by default, so no fetch, socket, frame, object or image can load', () => {
    assert.deepEqual(policy.get('default-src'), ["'none'"]);
    for (const name of ['connect-src', 'frame-src', 'child-src', 'object-src', 'img-src', 'media-src', 'manifest-src']) {
      assert.equal(policy.has(name), false, `${name} falls back to default-src 'none'`);
    }
    assert.deepEqual(policy.get('base-uri'), ["'none'"]);
    assert.deepEqual(policy.get('form-action'), ["'none'"]);
  });

  it('binds scripts to the nonce and the webview\'s own resources, with no eval and no inline code', () => {
    assert.deepEqual(policy.get('script-src'), [`'nonce-${NONCE}'`, SOURCE]);
    assert.deepEqual(policy.get('style-src'), [`'nonce-${NONCE}'`]);
    assert.deepEqual(policy.get('worker-src'), ['blob:']);
    assert.deepEqual(policy.get('font-src'), ['data:']);
    assert.doesNotMatch(csp, /unsafe-(eval|inline|hashes)|wasm-unsafe-eval|strict-dynamic/);
    assert.doesNotMatch(csp, /\bhttps?:(?!\/\/\*\.vscode-cdn\.net)/, 'no remote origin but the webview resource origin');
    assert.doesNotMatch(csp, /(^|\s)\*(\s|;|$)/, 'no bare wildcard');
  });

  it('puts the CSP first, and only nonce-bound script and style tags in the page', () => {
    const script = 'https://file+.vscode-resource.vscode-cdn.net/ext/media/pdf/viewer.js';
    const html = viewerHtml({ nonce: NONCE, source: SOURCE, script, title: 'a <b>"quoted"</b> & name.pdf' });
    assert.ok(html.includes(`<meta http-equiv="Content-Security-Policy" content="${csp}">`));
    assert.ok(html.indexOf('Content-Security-Policy') < html.indexOf('<style'), 'the policy comes before any content');
    assert.deepEqual(html.match(/<script\b[^>]*>/g), [`<script nonce="${NONCE}" type="module" src="${script}">`]);
    assert.deepEqual(html.match(/<style\b[^>]*>/g), [`<style nonce="${NONCE}">`]);
    assert.doesNotMatch(html, /\son[a-z]+\s*=/i, 'no inline event handlers');
    assert.doesNotMatch(html, /<(iframe|object|embed|form|link|img|base)\b/i);
    assert.ok(html.includes('<title>a &#60;b&#62;&#34;quoted&#34;&#60;/b&#62; &#38; name.pdf</title>'));
    for (const id of ['status', 'fit-width', 'fit-page', 'zoom-in', 'zoom-out', 'zoom', 'pages']) assert.ok(html.includes(`id="${id}"`), id);
  });
});

describe('PDF viewer: the page script (N03)', () => {
  const page = readFileSync(join(root, 'media', 'pdf', 'viewer.js'), 'utf8');
  const code = page.replace(/^\s*\/\/.*$/gm, '');

  it('loads nothing from outside and runs no generated code', () => {
    assert.doesNotMatch(code, /\b(fetch|XMLHttpRequest|WebSocket|EventSource|importScripts|eval)\s*\(/);
    assert.doesNotMatch(code, /new\s+Function\b|innerHTML|outerHTML|insertAdjacentHTML|document\.write/);
    assert.doesNotMatch(code, /https?:\/\//);
    // pdf.js is imported only from beside the page, and only once a file arrives (lazy).
    assert.deepEqual(code.match(/import\(([^)]*)\)/g), ['import(PDFJS_CORE)']);
    assert.ok(code.includes("new URL('pdfjs/pdf.min.mjs', import.meta.url)"));
    assert.doesNotMatch(code, /^\s*import\s/m, 'no static import: nothing of pdf.js loads before a file');
    // The worker starts from the text the extension host sent, as a blob (worker-src blob:), never from a URL.
    assert.ok(code.includes("URL.createObjectURL(new Blob([source], { type: 'text/javascript' }))"));
    assert.ok(code.includes('pdfjs.GlobalWorkerOptions.workerPort = worker'));
    assert.doesNotMatch(code, /workerSrc/);
  });

  it('keeps the worker text from the first file that brings it, and waits for it before opening (B03)', () => {
    assert.ok(code.includes("if (workerSource === undefined && typeof data.worker === 'string') workerSource = data.worker;"));
    assert.match(code, /if \(workerSource === undefined\) return;\s*void open\(data\);/, 'a file before the worker text waits for the answer to ready');
    assert.ok(code.includes('startWorker(workerSource)'));
    assert.match(code, /function startWorker\(source\) \{\s*if \(worker \|\|/, 'the worker starts once per page');
    assert.match(code, /workerPort = worker;\s*workerSource = '';/, 'the text is let go once the worker runs');
    assert.equal(code.match(/postMessage\(\{ type: 'ready' \}\)/g)?.length, 1, 'one ready per page start');
  });

  it('draws pixels only: no annotation, text or form layer, no links, and no timers', () => {
    assert.doesNotMatch(code, /AnnotationLayer|TextLayer|XfaLayer|enableScripting|ENABLE_FORMS|ENABLE_STORAGE|createElement\('a'\)|\.href\s*=[^=]|window\.open|location\s*=/);
    assert.ok(code.includes('annotationMode: pdfjs.AnnotationMode.ENABLE'));
    assert.doesNotMatch(code, /setInterval|setTimeout/);
    // The document options are the extension's, with only the bytes added.
    assert.ok(code.includes('pdfjs.getDocument({ ...file.options, data: file.data })'));
  });

  it('sends only the messages of the protocol, and accepts only version 1 open messages with bytes', () => {
    const sent = [...code.matchAll(/(?:postMessage\(\{|const view = \{) type: '([a-z]+)'/g)].map((m) => m[1]);
    assert.deepEqual([...new Set(sent)].sort(), ['error', 'loaded', 'ready', 'view']);
    // Each postMessage is a literal of one of them, or the view object built just before it.
    assert.equal(code.match(/postMessage\(/g)?.length, sent.length, 'every postMessage sends one of them');
    assert.ok(code.includes("data.type !== 'open' || data.version !== 1 || !(data.data instanceof Uint8Array)"));
  });

  it('test_AH21_sizes_page_one_then_sizes_other_pages_as_they_intersect', () => {
    const opening = code.slice(code.indexOf('async function open('), code.indexOf('function fitScale('));
    assert.deepEqual(opening.match(/opened\.getPage\([^)]*\)/g), ['opened.getPage(1)']);
    assert.match(code, /sizeBox\(box, sizes\.get\(Number\(box\.dataset\.page\)\) \?\? sizes\.get\(1\)\)/);
    assert.match(code, /if \(!observer\) \{/);
    const drawing = code.slice(code.indexOf('async function draw('), code.indexOf('function release('));
    assert.match(drawing, /await doc\.getPage\(n\)/);
    assert.match(drawing, /sizeBox\(box, sizes\.get\(n\)\)/);
  });

  it('draws pages as they come into view and releases them when they leave', () => {
    assert.ok(code.includes('new IntersectionObserver(onIntersect'));
    assert.match(code, /if \(entry\.isIntersecting\) void draw\(n, entry\.target\);\s*else release\(n\);/);
    assert.match(code, /entry\.task\?\.cancel\(\);\s*entry\.canvas\.width = 0;\s*entry\.canvas\.height = 0;\s*entry\.canvas\.remove\(\);/);
  });
});

describe('PDF viewer: pdf.js as packaged (N03)', () => {
  const PDFJS = ['media/pdf/pdfjs/pdf.min.mjs', 'media/pdf/pdfjs/pdf.worker.min.mjs', 'media/pdf/pdfjs/LICENSE'];

  it('pins pdfjs-dist exactly, Apache-2.0, in the manifest and the lock file, as a build input only', () => {
    const pinned = manifest.devDependencies['pdfjs-dist'];
    assert.match(pinned, /^\d+\.\d+\.\d+$/);
    assert.equal(manifest.dependencies['pdfjs-dist'], undefined, 'copied into media/ by the build, not bundled');
    const locked = lock.packages['node_modules/pdfjs-dist'];
    assert.equal(locked.version, pinned);
    assert.equal(locked.license, 'Apache-2.0');
    assert.match(locked.integrity, /^sha512-/);
    const notices = readFileSync(join(root, 'THIRD_PARTY_NOTICES.md'), 'utf8');
    assert.ok(notices.includes(`| pdfjs-dist | ${pinned} | Apache-2.0 |`), 'named in THIRD_PARTY_NOTICES.md');
  });

  it('ships the core, the worker and the licence only, as the build copied them', () => {
    const ignore = readFileSync(join(root, '.vscodeignore'), 'utf8');
    const shipped = ignore.split('\n').filter((line) => line.startsWith('!media/pdf/')).map((line) => line.slice(1));
    assert.deepEqual(shipped, ['media/pdf/viewer.js', ...PDFJS]);
    for (const [copy, original] of [[PDFJS[0], 'build/pdf.min.mjs'], [PDFJS[1], 'build/pdf.worker.min.mjs'], [PDFJS[2], 'LICENSE']]) {
      assert.ok(readFileSync(join(root, copy)).equals(readFileSync(join(root, 'node_modules', 'pdfjs-dist', original))), copy);
    }
  });

  it('adds at most 2 MB to the .vsix (its zip entries, deflated)', () => {
    const files = ['media/pdf/viewer.js', ...PDFJS];
    const added = files.reduce((sum, file) => sum + deflateRawSync(readFileSync(join(root, file)), { level: 9 }).length, 0);
    const raw = files.reduce((sum, file) => sum + statSync(join(root, file)).size, 0);
    assert.ok(added <= 2 * 1024 * 1024, `${added} bytes compressed (${raw} on disk)`);
  });
});

it('test_AH25_pdf_has_keyboard_focus_and_page_controls', () => {
  const html = viewerHtml({ nonce: NONCE, source: SOURCE, title: 'A paper', script: 'viewer.js' });
  assert.match(html, /:focus-visible[^}]+--vscode-focusBorder/);
  for (const id of ['previous-page', 'next-page', 'jump-page']) assert.ok(html.includes(`id="${id}"`));
});
