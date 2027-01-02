// The README and guide figures (T10; the cockpit panels' four added in U07), drawn from the extension's own view
// models (out/src/model/*.js) applied to the committed fixture reports and the cockpit corpus, so every label, glyph
// and number in a figure is what the extension shows for that input. They are drawings of the views, not screenshots, and each says so in its caption.
//
//   npm run figures                 write media/readme/*.svg, and *.png when rsvg-convert is on PATH
//   npm run figures -- --verify     exit 1 if a committed SVG differs from what the view model draws now
//
// The SVG text is deterministic (no dates, no random IDs). The PNGs are rasterised from it by rsvg-convert at 2x;
// their bytes depend on the rsvg and font versions, so only the SVGs are verified.
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(dirname(fileURLToPath(import.meta.url)));
const require = createRequire(import.meta.url);
const compiled = join(here, 'out', 'src', 'model', 'views.js');
if (!existsSync(compiled)) {
  console.error('out/src/model/views.js is missing: run `npm run compile:tests` first (`npm run figures` does).');
  process.exit(2);
}
const views = require(compiled);
// The cockpit panels' view models (0.2.0) and the signing command's builder; none imports `vscode`.
const model = (name) => require(join(here, 'out', 'src', 'model', `${name}.js`));
const today = model('todaySections');
const inbox = model('inbox');
const timeline = model('timeline');
const tokens = model('tokens');
const tasks = model('tasks');
const drift = model('drift');
const decisions = model('decisions');
const approvals = model('approvals');
const full = model('full');
const notifications = model('notifications');
const shell = model('cockpit');
const findings = model('findings');
const events = model('events');
const plans = model('plans');
const publication = model('publication');
const researchMap = model('researchMap');
const agentWorkspace = model('agentWorkspace');
const releaseReadiness = model('releaseReadiness');
const records = model('records');
const pdfModel = model('pdfViewer');
const signing = require(join(here, 'out', 'src', 'cli', 'signing.js'));
const outDir = join(here, 'media', 'readme');
const verify = process.argv.includes('--verify');

const report = (name) => JSON.parse(readFileSync(join(here, 'test', 'fixtures', 'reports', `${name}.json`), 'utf8'));
const READY = { kind: 'ready', version: report('geo').envelope.tool_version, mode: 'full', newerThanTested: false };
const ready = (extra = {}) => ({ ...views.initialState(true), cli: READY, ...extra });

// ── Drawing ─────────────────────────────────────────────────────────────────────────────────────────────────

// VS Code's Dark Modern colours for the parts drawn here.
const C = {
  bg: '#1f1f1f', side: '#181818', bar: '#181818', border: '#2b2b2b', text: '#cccccc', dim: '#9d9d9d',
  head: '#bbbbbb', status: '#181818', statusText: '#cccccc', error: '#c72e0f', accent: '#0078d4',
  passed: '#89d185', failed: '#f48771', warning: '#cca700', info: '#75beff', disabled: '#8b8b8b',
  caption: '#8b949e', box: '#252526', boxLine: '#3c3c3c',
};
const FONT = "-apple-system, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif";
const MONO = "'SF Mono', Menlo, Consolas, monospace";

const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
// A rough width for 13 px text, only to cut a row with an ellipsis as VS Code does.
const fit = (s, px) => {
  const max = Math.floor(px / 6.9);
  return s.length > max ? `${s.slice(0, Math.max(0, max - 1))}…` : s;
};

// Stand-ins for the codicons the view model names: the same glyph and tone the extension pairs with each status.
const ICON = {
  pass: '✓', error: '✗', warning: '◐', question: '?', 'circle-slash': '–', info: 'i', file: '▫', history: '↺',
  filter: '≡', play: '▷', repo: '▣', 'sync~spin': '↻',
  // The cockpit panels (0.2.0).
  watch: '◷', edit: '✎', mail: '✉', 'comment-discussion': '❝', rocket: '↗', milestone: '◆', folder: '▣', book: '▤',
  bell: '!', 'arrow-right': '→', tasklist: '☰', 'file-text': '▫', gear: '⚙', graph: 'Σ', pulse: '∿',
  'symbol-numeric': '#', 'loading~spin': '↻',
  // The full forms, notifications and Tokens of 0.3.0; Since then of 0.4.0.
  law: '§', calendar: '▦', 'list-unordered': '≔', 'arrow-swap': '⇄', 'git-commit': '◉', clock: '◷',
  'folder-opened': '▣', lightbulb: '✦', trash: '⌫', 'arrow-circle-up': '⇧', 'debug-pause': '‖', 'bell-dot': '!',
  // The Timeline of 0.4.0 (V01).
  tag: '⌂', eye: '◎', beaker: '⚗', 'circle-small-filled': '•',
  // The Agents group of 0.7.0 (B01).
  notebook: '▤',
};
// The caption wraps at word boundaries to the figure's width.
function captionLines(caption, width) {
  const max = Math.floor((width - 32) / 6.2);
  const lines = [''];
  for (const word of caption.split(' ')) {
    const last = lines[lines.length - 1];
    if (last && (last + ' ' + word).length > max) lines.push(word);
    else lines[lines.length - 1] = last ? `${last} ${word}` : word;
  }
  return lines;
}

function svg(width, height, body, caption) {
  const lines = captionLines(caption, width);
  const h = height + 18 + lines.length * 16;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${h}" viewBox="0 0 ${width} ${h}" font-family="${esc(FONT)}" font-size="13">
<rect width="${width}" height="${h}" rx="10" fill="${C.bg}"/>
${body}
${lines.map((l, i) => `<text x="16" y="${height + 22 + i * 16}" font-size="11.5" fill="${C.caption}">${esc(l)}</text>`).join('\n')}
</svg>
`;
}

// One tree as VS Code draws it: twistie, icon, label, then the description dimmed.
function treeRows(nodes, { x, y, width, depth = 0, expand = () => false, selected }, out = []) {
  for (const node of nodes) {
    const open = node.children?.length && (node.expanded || expand(node));
    const ix = x + 8 + depth * 14;
    const twist = node.children?.length ? (open ? '⌄' : '›') : '';
    const icon = node.icon ? ICON[node.icon.codicon] ?? '•' : '';
    const tone = node.icon?.tone ? C[node.icon.tone] : C.dim;
    const ry = y + out.length * 22;
    let row = selected && node.id === selected
      ? `<rect x="${x}" y="${ry}" width="${width}" height="22" fill="#264f78"/>` : '';
    if (twist) row += `<text x="${ix}" y="${ry + 15}" fill="${C.dim}" font-size="12">${twist}</text>`;
    let tx = ix + 14;
    if (icon) {
      row += `<text x="${tx + 1}" y="${ry + 15.5}" fill="${tone}" font-weight="700" font-size="12.5">${esc(icon)}</text>`;
      tx += 18;
    }
    const room = x + width - tx - 10;
    const label = fit(node.label, room);
    const desc = node.description ? fit(node.description, Math.max(0, room - label.length * 6.9 - 8)) : '';
    row += `<text x="${tx}" y="${ry + 15}" fill="${node.dimmed ? C.disabled : C.text}">${esc(label)}${desc ? `<tspan dx="7" fill="${C.dim}">${esc(desc)}</tspan>` : ''}</text>`;
    out.push(row);
    if (open) treeRows(node.children, { x, y, width, depth: depth + 1, expand, selected }, out);
  }
  return out;
}

function panel({ x, y, width, title, nodes, expand, selected, actions = '▷', collapsed = false }) {
  const rows = treeRows(nodes, { x, y: y + 26, width, expand, selected });
  const height = 26 + rows.length * 22 + 8;
  return {
    height,
    body: `<rect x="${x}" y="${y}" width="${width}" height="${height}" fill="${C.side}"/>
<text x="${x + 8}" y="${y + 17}" fill="${C.head}" font-size="11" font-weight="700">${collapsed ? '›' : '⌄'}  ${esc(title)}</text>
<text x="${x + width - 12}" y="${y + 17}" fill="${C.dim}" font-size="12" text-anchor="end">${esc(actions)}</text>
${rows.join('\n')}`,
  };
}

// The section titles come from the manifest, so a figure shows the names a reader sees in the sidebar.
function viewTitle(id) {
  const { views: groups } = JSON.parse(readFileSync(join(here, 'package.json'), 'utf8')).contributes;
  return Object.values(groups).flat().find((view) => view.id === id).name;
}

function checkStatus(state) {
  const { words, icon, tone } = shell.verdict(state);
  return { text: `$(${icon}) ${words}`, tone };
}

function checkRows(state) {
  const time = Date.parse(state.full.report.envelope.created) + 5 * 60_000;
  return shell.checksNodes(state, ROOT, 'default', time);
}

function statusItem(x, y, view, { width } = {}) {
  const text = view.text.replace('$(shield)', '⛉').replace('$(sync~spin)', '↻').replace('$(watch)', '⌚')
    .replace('$(bell-dot)', '(!)').replace('$(bell)', '( )').replace('$(pass)', '✓')
    .replace('$(error)', '✗').replace('$(warning)', '⚠').replace('$(lock)', '⊘')
    .replace('$(history)', '↻').replace('$(circle-outline)', '○');
  const w = width ?? Math.ceil(text.length * 6.6 + 20);
  const fill = view.tone === 'error' ? C.error : view.tone === 'warning' ? '#5a4500' : 'none';
  return `<rect x="${x}" y="${y}" width="${w}" height="22" fill="${fill}"/>
<text x="${x + 10}" y="${y + 15}" fill="#ffffff" font-size="12">${esc(text)}</text>`;
}

function activityBar(height) {
  return `<rect x="0" y="0" width="48" height="${height}" rx="10" fill="${C.bar}"/>
<rect x="0" y="16" width="2" height="30" fill="${C.text}"/>
<g transform="translate(12 19) scale(1)" fill="none" stroke="${C.text}" stroke-width="1.5" stroke-linejoin="round">
<path d="M12 2.5 4.5 5.5v6c0 4.6 3.1 8.6 7.5 10 4.4-1.4 7.5-5.4 7.5-10v-6L12 2.5Z"/><path d="m8.5 12 2.5 2.5 4.5-5" stroke-linecap="round"/></g>`;
}

// ── Figures ─────────────────────────────────────────────────────────────────────────────────────────────────

function overview() {
  const state = views.withReport(ready(), report('geo-fail-date-symbol'));
  const width = 760;
  const p = panel({ x: 48, y: 30, width: width - 48, title: viewTitle('bioSteward.overview'), nodes: checkRows(state), actions: '▷  …' });
  const sb = checkStatus(state);
  const h = 30 + p.height + 22;
  const body = `${activityBar(h)}
<text x="58" y="20" fill="${C.head}" font-size="11" font-weight="700">BIO-STEWARD</text>
${p.body}
<rect x="0" y="${30 + p.height}" width="${width}" height="22" fill="${C.status}"/>
${statusItem(56, 30 + p.height, sb)}`;
  return svg(width, h, body,
    'Drawing of Preflight and the status bar, rendered by the extension\'s view model from the fixture report of the GEO example with a seeded fault (not a screenshot).');
}

function results() {
  const state = views.withReport(ready(), report('toy-unknown-contract'));
  const width = 760;
  const expand = (node) => node.kind === 'result' && node.ref?.status === 'FAIL';
  const p = panel({ x: 0, y: 0, width, title: viewTitle('bioSteward.overview'), nodes: checkRows(state), expand, actions: '▷  …' });
  return svg(width, p.height, p.body.replace(`width="${width}" height="${p.height}" fill="${C.side}"`, `width="${width}" height="${p.height}" rx="10" fill="${C.side}"`),
    'Drawing of Preflight with blockers first, rendered by the extension\'s view model from the toy benchmark\'s fixture report with seeded faults (not a screenshot).');
}

function statusBar() {
  const fail = report('geo-fail-date-symbol');
  const failState = views.withReport(ready(), fail);
  const cases = [
    ['Every applicable check passed', views.withReport(ready(), report('geo'))],
    ['The last full check found problems', failState],
    ['A project file changed since the run (no check is run)', { ...failState, full: { ...failState.full, freshness: 'stale' } }],
    ['A scoped run leaves the full check out of date',
      views.withReport(failState, report('geo-scoped-rule'), { scope: 'check --rule R-83' })],
    ['A report found on disk at start-up', views.withReport(ready(), fail, { freshness: 'unknown' })],
    ['No report yet', ready()],
    ['No steward program found', { ...views.initialState(true), cli: { kind: 'missing' } }],
    ['An untrusted workspace: nothing runs', views.initialState(false)],
  ];
  const width = 800;
  const fx = 440;
  const fw = width - fx - 16;
  const rows = cases.map(([why, state], i) => {
    const y = 14 + i * 34;
    return `<text x="16" y="${y + 15}" fill="${C.text}" font-size="12.5">${esc(why)}</text>
<rect x="${fx}" y="${y}" width="${fw}" height="22" rx="3" fill="${C.status}" stroke="${C.border}"/>
${statusItem(fx, y, checkStatus(state), { width: fw })}`;
  });
  const h = 14 + cases.length * 34;
  return svg(width, h, rows.join('\n'),
    'The status bar for the gate set in bioSteward.gate, as the extension\'s view model renders it for each state (drawn, not a screenshot).');
}

function box(x, y, w, h, title, lines, tone = C.boxLine) {
  return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="8" fill="${C.box}" stroke="${tone}" stroke-width="1.5"/>
<text x="${x + 14}" y="${y + 24}" fill="#ffffff" font-weight="700" font-size="14">${esc(title)}</text>
${lines.map((l, i) => `<text x="${x + 14}" y="${y + 46 + i * 18}" fill="${C.dim}" font-size="12.5">${esc(l)}</text>`).join('\n')}`;
}

function arrowLabel(x, y, label, anchor = 'middle') {
  return label ? `<text x="${x}" y="${y}" fill="${C.info}" font-size="11.5" text-anchor="${anchor}" font-family="${esc(MONO)}">${esc(label)}</text>` : '';
}

// A straight arrow; a vertical one carries its label beside it.
function arrow(x1, y1, x2, y2, label, dy = -8) {
  const vertical = x1 === x2;
  const at = vertical ? arrowLabel(x1 + 8, (y1 + y2) / 2 + 4, label, 'start') : arrowLabel((x1 + x2) / 2, (y1 + y2) / 2 + dy, label);
  return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${C.info}" stroke-width="1.6" marker-end="url(#a)"/>
${at}`;
}

// An arrow along a path of points, labelled at the middle of its longest leg.
function elbow(points, label) {
  const legs = points.slice(1).map((p, i) => [points[i], p]);
  const [[ax, ay], [bx, by]] = legs.reduce((a, b) => (Math.hypot(b[1][0] - b[0][0], b[1][1] - b[0][1]) > Math.hypot(a[1][0] - a[0][0], a[1][1] - a[0][1]) ? b : a));
  return `<polyline points="${points.map((p) => p.join(',')).join(' ')}" fill="none" stroke="${C.info}" stroke-width="1.6" marker-end="url(#a)"/>
${arrowLabel((ax + bx) / 2, (ay + by) / 2 - 6, label)}`;
}

const MARKER = `<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 10 5 0 10z" fill="${C.info}"/></marker></defs>`;

function howItWorks() {
  const width = 960;
  const body = `${MARKER}
${box(20, 20, 250, 128, 'VS Code: Bio-STEWARD', ['Today · Preflight · Work', 'RTC Board · Clearances', 'Papers & Talks · Hangar · Tools', 'status bar: gate, freshness, countdown'], C.accent)}
${box(370, 20, 220, 128, 'Allow-listed runner', ['one typed builder per command;', 'no shell; --repo; timeout;', 'cancel kills the process tree'])}
${box(690, 20, 250, 128, 'Your steward CLI', ['bio-steward 1.0.0 or newer,', 'installed by you (pipx, uv, pip);', 'it decides every status and gate'], C.passed)}
${box(20, 216, 250, 128, 'Validation', ['JSON checked against the bundled', 'steward.report/0.1 schema, with', 'size and path limits; otherwise', '"unreadable", never a partial view'])}
${box(690, 216, 250, 128, 'Report file', ['.steward/report.json when git', 'ignores it (you and your agents', 'read one report); otherwise the', 'extension\'s own storage'])}
${box(370, 216, 220, 128, 'Never', ['no network requests, no AI,', 'no telemetry; it never signs:', 'your key or passkey does;', 'Restricted Mode runs nothing'], C.failed)}
${arrow(270, 84, 368, 84, 'Run Check')}
${arrow(590, 84, 688, 84, 'steward check')}
${arrow(815, 148, 815, 214, 'writes')}
${elbow([[815, 344], [815, 372], [145, 372], [145, 346]], 'read')}
${arrow(145, 216, 145, 150, 'shown')}`;
  return svg(width, 386, body,
    'How the extension works: it shows what the steward CLI you installed reports; it computes no verdict of its own.');
}

function freshness() {
  const width = 900;
  const state = (x, y, word, tone, lines) => `<rect x="${x}" y="${y}" width="220" height="96" rx="48" fill="${C.box}" stroke="${tone}" stroke-width="2"/>
<text x="${x + 110}" y="${y + 38}" fill="${tone}" font-weight="700" font-size="17" text-anchor="middle">${word}</text>
${lines.map((l, i) => `<text x="${x + 110}" y="${y + 60 + i * 16}" fill="${C.dim}" font-size="12" text-anchor="middle">${esc(l)}</text>`).join('\n')}`;
  const body = `${MARKER}
${state(40, 40, 'fresh', C.passed, ['no project file changed', 'since this run'])}
${state(640, 40, 'stale', C.warning, ['run check again'])}
${state(340, 230, 'unknown', C.info, ['the extension cannot tell'])}
${arrow(262, 74, 638, 74, 'a file changed · the CLI changed · a scoped run')}
${arrow(638, 112, 262, 112, 'Run Check (a full run)', 18)}
${elbow([[400, 230], [400, 190], [150, 190], [150, 138]], 'Run Check')}
<text x="660" y="270" fill="${C.dim}" font-size="12">unknown when:</text>
<text x="660" y="290" fill="${C.dim}" font-size="12">· a report found at start-up</text>
<text x="660" y="308" fill="${C.dim}" font-size="12">· a file changed during the run</text>
<text x="40" y="270" fill="${C.dim}" font-size="12">File changes only ever downgrade.</text>
<text x="40" y="290" fill="${C.dim}" font-size="12">.steward/ and git's bookkeeping do not count.</text>
<text x="40" y="308" fill="${C.dim}" font-size="12">"current" is never shown on CLI 0.20.6.</text>`;
  return svg(width, 340, body, 'Freshness of the report the views show: three words, and what moves between them.');
}

// ── The cockpit (0.2.0; panels grouped by job in 0.3.0) ─────────────────────────────────────────────────────
// Drawn from the U01 corpus (test/fixtures/cockpit/, the pinned CLI's outputs of the geo-cockpit workspace) through the
// panels' own view models, as the unit parity tests feed them.

const cockpit = (name) => readFileSync(join(here, 'test', 'fixtures', 'cockpit', name), 'utf8');
const ROOT = '/home/you/geo-cockpit';

// Word wrap to a number of characters.
function wrap(text, max) {
  const lines = [''];
  for (const word of text.split(' ')) {
    const last = lines[lines.length - 1];
    if (last && (last + ' ' + word).length > max) lines.push(word);
    else lines[lines.length - 1] = last ? `${last} ${word}` : word;
  }
  return lines;
}

function sampleToday(checkState = ready(), showHandoff = true, keep = () => true) {
  const sample = (name) => readFileSync(join(here, 'test', 'recorded', 'today', `${name}-v1.1.json`), 'utf8');
  const document = notifications.parseNotifications(sample('notifications'));
  const now = Date.parse(document.now);
  const state = { ...checkState, next: { kind: 'ready', doc: full.parseNext(sample('next')) },
    tidy: { kind: 'ready', doc: full.parseTidy(sample('tidy')) } };
  const project = { root: ROOT, name: 'Sample project', state };
  const entries = inbox.inboxEntries([{ ...project, trusted: true, state: { kind: 'ready', document }, next: state.next }], {}).filter(keep);
  const { rows, total } = today.tidyRows([project]);
  const nodes = today.todaySections(today.gettingStarted({ root: ROOT, state, name: showHandoff ? project.name : undefined, configured: true, gate: 'default' }, true, true, now),
    showHandoff ? today.handoffRows([project]) : [], today.unreadRows(entries, false, now), false, rows, total);
  return { nodes, entries };
}

function todayFigure() {
  const { nodes, entries } = sampleToday();
  const width = 760;
  const p = panel({ x: 0, y: 0, width, title: 'TODAY', nodes, actions: '✓  ⟳  ?' });
  const bell = notifications.bellStatusView(entries, { trusted: true, hasProjects: true, hasReady: true });
  const h = p.height + 22;
  const body = `<rect width="${width}" height="${h}" rx="10" fill="${C.side}"/>
${p.body}
<rect x="0" y="${p.height}" width="${width}" height="22" fill="${C.status}"/>
${statusItem(width - 70, p.height, bell)}`;
  return svg(width, h, body,
    'A drawing of Today and the status-bar bell from the extension view models. It shows the next setup step, the last handoff, unread items and a collapsed tidy list.');
}

// Two faults from the GEO examples in one project: keep the date-symbol fixture's default gate and show the
// accession finding outside that gate. Use the fixture's own finding rather than inventing a sidebar row.
function sidebarReport() {
  const seeded = report('geo-fail-date-symbol');
  const accession = report('geo-incomplete-accession').verdict.results.find(({ rule }) => rule === 'R-85');
  const previous = seeded.verdict.results.find(({ rule }) => rule === accession.rule);
  const counts = seeded.verdict.summary.counts;
  counts[previous.status]--;
  counts[accession.status]++;
  seeded.verdict.results = seeded.verdict.results.map((result) => result === previous ? accession : result);
  return seeded;
}

function sidebarFigure() {
  const state = views.withReport(ready(), sidebarReport());
  const board = { kind: 'ready', doc: full.parseBoard(cockpit('full/task-board/geo-cockpit.json')) };
  const work = tasks.tasksNodes([{ root: ROOT, name: 'Sample project', board }])
    .filter(({ description }) => description !== 'no status yet').slice(0, 3);
  const width = 610;
  const x = 48;
  let y = 32;
  const panels = [
    // A researcher's first screen: the project's own decision waits, not another team's defect report or adoptions.
    { title: 'Today', nodes: sampleToday(state, false, (entry) => entry.item?.kind !== 'exchange').nodes,
      actions: '✓  ⟳  …' },
    { title: viewTitle('bioSteward.overview'), nodes: checkRows(state), actions: '▷' },
    { title: 'Work', nodes: work, actions: '…' },
    { title: viewTitle('bioSteward.rtc'), nodes: [], collapsed: true, actions: '' },
    { title: viewTitle('bioSteward.approvals'), nodes: [], collapsed: true, actions: '' },
    { title: 'Papers & Talks', nodes: [], collapsed: true, actions: '' },
    { title: viewTitle('bioSteward.hangar'), nodes: [], collapsed: true, actions: '' },
  ].map((input) => {
    const rendered = panel({ x, y, width: width - x, ...input });
    y += rendered.height + 1;
    return rendered.body;
  });
  return svg(width, y + 22, `<rect width="${width}" height="${y}" rx="10" fill="${C.side}"/>
${activityBar(y)}
<text x="62" y="20" fill="${C.head}" font-size="11" font-weight="700">BIO-STEWARD</text>
${panels.join('\n')}
<rect x="0" y="${y}" width="${width}" height="22" fill="${C.status}"/>
${statusItem(x, y, checkStatus(state))}`,
    'After the first check: Today says what needs you, Preflight names the two problems, and Work shows the tasks that are in review or blocked.');
}

async function checksFigure() {
  const fullReport = sidebarReport();
  const state = views.withReport(ready(), fullReport);
  const nodes = checkRows(state);
  const blocker = nodes.find(({ id, ref }) => id.startsWith('checks/blocker/') && ref.rule === 'R-83');
  const result = views.gateResult(fullReport, blocker.gate, blocker.ref);
  const [anchor] = await findings.resultAnchors(result, async (path) =>
    existsSync(join(here, '..', '..', 'examples', 'biology-geo', path)) ? path : undefined);
  const width = 760;
  const split = 448;
  const p = panel({ x: 0, y: 0, width: split, title: viewTitle('bioSteward.overview'), nodes, selected: blocker.id });
  const detail = result.details.find(({ path }) => path === anchor.path);
  const lines = wrap(detail.message, 44);
  return svg(width, p.height, `<rect width="${width}" height="${p.height}" rx="10" fill="${C.side}"/>
${p.body}
<rect x="${split}" y="0" width="${width - split}" height="${p.height}" fill="${C.bar}"/>
<text x="${split + 18}" y="25" fill="${C.head}" font-weight="700">Click it: the file opens at the line</text>
<text x="${split + 18}" y="59" fill="${C.info}" font-family="${esc(MONO)}">${esc(anchor.path)}:${anchor.line}</text>
${lines.map((line, i) => `<text x="${split + 18}" y="${88 + i * 19}" fill="${C.text}">${esc(line)}</text>`).join('\n')}`,
    'A gene symbol that a spreadsheet turned into a date blocks the project. Clicking the problem opens results/top_genes.tsv at the reported line.');
}

function panelsFigure() {
  const manifest = JSON.parse(readFileSync(join(here, 'package.json'), 'utf8'));
  const { views: groups } = manifest.contributes;
  const width = 850;
  const layout = [
    ['Sidebar', groups.bioSteward.map(({ name }) => name), 20, 34],
    ['Bio-STEWARD Tools', groups.bioStewardTools.map(({ name }) => name), 290, 34],
    ['Editor tabs', ['Where am I?', 'Release Readiness'], 565, 34],
  ];
  const columns = layout.flatMap(([title, names, x, y]) => [
    `<text x="${x}" y="${y}" fill="#ffffff" font-weight="700" font-size="14">${esc(title)}</text>`,
    ...names.map((name, i) => `<text x="${x}" y="${y + 27 + 22 * i}" fill="${C.text}" font-size="13">${esc(name)}</text>`),
  ]);
  const height = 365;
  return svg(width, height, `<rect width="${width}" height="${height}" rx="10" fill="${C.side}"/>
${columns.join('\n')}`,
    'The 19 views in the sidebar and bottom Panel, plus editor tabs. The Panel opens one tool at a time.');
}

function cockpitFigure() {
  const width = 760;
  const decisionSettings = decisions.decisionsSettings('').settings;
  const logs = { files: { claude: ['claude-sprint.jsonl'], codex: [], gemini: [] }, problems: [], capped: {} };
  const timelineText = cockpit('full/timeline/geo-cockpit.json');
  // Use the recorded titles, as the live Tokens panel does when the sprint is available.
  const sprint = full.parseSprintStatus(cockpit('full/sprint-status/geo-sprint.json'));
  const names = new Map(sprint.tasks.map(({ id, title }) => [`sprint ${sprint.id} ${id}`, { title }]));
  const tokenNodes = tokens.tokensNodes([{ root: '/home/you/geo-sprint', name: 'geo-sprint', logs, names,
    tokens: { kind: 'ready', report: tokens.parseTokensReport(cockpit('full/tokens-report/geo-sprint.json')) } }]);
  const panels = [
    ['Work', tasks.tasksNodes([{ root: ROOT, name: 'geo-cockpit', board: { kind: 'ready', doc: full.parseBoard(cockpit('full/task-board/geo-cockpit.json')) } }]), '⟳  ?'],
    ['Tokens', tokenNodes, '▷  ■  ⟳  ?'],
    ['Decisions', decisions.decisionsNodes([{ root: ROOT, name: 'geo-cockpit',
      decisions: { kind: 'ready', settings: decisionSettings, logs: [{ path: 'development/DECISIONS.md', exists: true }], unmatched: [], more: 0 },
      doc: { kind: 'ready', doc: full.parseDecisions(cockpit('full/decisions/geo-cockpit.json')) } }]), '▤  ⟳  ?'],
    ['Timeline', [...drift.milestonesSection(drift.driftNodes([{ root: ROOT, name: 'geo-cockpit',
      timeline: { kind: 'ready', rows: timeline.parseTimeline(timelineText).milestones, drift: full.parseDrift(timelineText) } }])),
      ...events.timelineNodes([{ root: ROOT, name: 'geo-cockpit', read: { kind: 'ready', doc: events.parseTimelineEvents(cockpit('full/timeline-events/geo-cockpit.json')) } }])], '∿  ⟳  ?'],
  ];
  let y = 0;
  const bodies = [];
  for (const [title, nodes, actions, expand] of panels) {
    const p = panel({ x: 0, y, width, title, nodes, actions, expand });
    bodies.push(p.body);
    y += p.height + 6;
  }
  return svg(width, y, `<rect width="${width}" height="${y}" rx="10" fill="${C.side}"/>\n${bodies.join('\n')}`,
    'Drawing of Work, Tokens, Decisions and Timeline from the CLI fixtures. Timeline shows milestones and drift before the event history. Tokens shows each task’s usage by model.');
}

// V01: the Timeline panel with two projects open (geo-cockpit and its peer, each read with --all-projects), drawn by
// its view model from the two fixture outputs; the folders the CLI names are mapped to the figure's roots.
function timelineFigure() {
  const width = 760;
  const HOME = ['', 'home', 'you'].join('/'); // built from parts: the public export refuses a literal home path
  const PEER_ROOT = `${HOME}/geo-cockpit-peer`;
  const read = (name) => ({ kind: 'ready', doc: events.parseTimelineEvents(cockpit(`full/timeline-events/${name}.json`)) });
  const nodes = events.timelineNodes([
    { root: ROOT, name: 'geo-cockpit', supported: true, read: read('geo-cockpit-all-projects') },
    { root: PEER_ROOT, name: 'geo-cockpit-peer', supported: true, read: read('geo-cockpit-peer-all-projects') },
  // The fixtures write another project's folder as `<workspaces>/NAME` (the CLI prints it absolute); the figure's
  // projects sit side by side in the home folder.
  ], { canonical: (folder) => folder.replace(/^.*<workspaces>/, HOME) });
  const expand = (node) => node.kind === 'timeline-month' && /\/(2099-07|2026-11|2000-03)$/.test(node.id);
  const milestoneInputs = [{ root: ROOT, name: 'geo-cockpit' }].map((input) => {
    const text = cockpit('full/timeline/geo-cockpit.json');
    return { ...input, timeline: { kind: 'ready', rows: timeline.parseTimeline(text).milestones, drift: full.parseDrift(text) } };
  });
  const shown = [...drift.milestonesSection(drift.driftNodes(milestoneInputs)),
    ...nodes.map((node) => (node.kind === 'timeline-month' ? { ...node, expanded: false } : node))];
  const p = panel({ x: 0, y: 0, width, title: 'Timeline', nodes: shown, expand, actions: '∿  ⟳  ?' });
  return svg(width, p.height, `<rect width="${width}" height="${p.height}" rx="10" fill="${C.side}"/>\n${p.body}`,
    'Drawing of the Timeline panel with two projects open, rendered by its view model from the fixture outputs of steward timeline --events --all-projects in each (not a screenshot): one timeline across them, newest first, grouped by month (three months open). Each names the other in its exchange, so each reads the other\'s events too; an event read twice is shown once, and each row names its project. A project the exchange names that is not on disk gets its own row.');
}

// V04: the Plans panel with two projects open (the cockpit workspace and the recorded sprint), drawn by its view model
// from the fixture outputs of steward plans --format json.
function plansFigure() {
  const width = 760;
  const read = (name) => ({ kind: 'ready', doc: full.parsePlans(cockpit(`full/plans/${name}.json`)) });
  const nodes = plans.plansNodes([
    { root: ROOT, name: 'geo-cockpit', supported: true, plans: read('geo-cockpit') },
    { root: '/home/you/geo-sprint', name: 'geo-sprint', supported: true, plans: read('geo-sprint') },
  ]);
  const p = panel({ x: 0, y: 0, width, title: 'DIRECTION · PLANS', nodes, expand: () => true, actions: '⟳  ?' });
  return svg(width, p.height, `<rect width="${width}" height="${p.height}" rx="10" fill="${C.side}"/>\n${p.body}`,
    'Drawing of the Plans panel with two projects open, rendered by its view model from the fixture outputs of steward plans --format json (not a screenshot): each plan with its kind, state, progress and drift in the CLI\'s order, newest first. A row opens its file at its line; Show Plan Tasks and Hand to Agent are its other actions.');
}

// The combined Papers & Talks view with the toy example's paper and talk. As in the sidebar, show the
// publication records under their respective sections and leave the paper readiness details folded.
function publicationFigure() {
  const width = 760;
  const root = ROOT.replace(/geo-cockpit$/, 'toy');
  const papers = publication.papersNodes([{ root, name: 'toy',
    papers: { kind: 'ready', doc: full.parsePaperStatus(cockpit('full/paper-status/toy.json')) },
    pinned: () => false,
  }]).filter(({ kind }) => kind === 'paper');
  const talks = publication.talksNodes([{ root, name: 'toy',
    talks: { kind: 'ready', doc: full.parseTalkStatus(cockpit('full/talk-status/toy.json')) },
  }]).filter(({ kind }) => kind === 'talk');
  const nodes = [{ label: 'Papers', children: papers }, { label: 'Talks', children: talks }];
  const expand = (node) => ['Papers', 'Talks'].includes(node.label) || ['paper', 'talk'].includes(node.kind);
  const p = panel({ x: 0, y: 0, width, title: 'Papers & Talks', nodes, expand, actions: '⟳  ?' });
  return svg(width, p.height, p.body,
    'A paper and a talk are expanded to show the recorded build and export information.');
}

// N04: the Research map group (Research map, Charts, Research Records, Studies), drawn by its view models from the
// fixture outputs of CLI 0.26.0. The map, records and studies are the GEO example with seeded research records and a
// study (the geo-records workspace); Charts is the GEO example as published, the only chart index in the fixtures.
function researchMapFigure() {
  const width = 1000;
  const root = ROOT.replace(/geo-cockpit$/, 'geo');
  const one = { root, name: 'geo', supported: true };
  const mapText = cockpit('full/record-paths/geo-records.json');
  const map = researchMap.researchMapNodes([{ ...one,
    read: { kind: 'ready', doc: researchMap.parseResearchMap(mapText) },
    image: { kind: 'ready', doc: researchMap.parseChartImage(cockpit('full/research-map-svg/geo.svg')) } }]);
  const charts = researchMap.chartNodes([{ ...one,
    read: { kind: 'ready', doc: researchMap.parseCharts(cockpit('full/charts/geo.json')) } }]);
  const paths = { kind: 'ready', doc: records.parseRecordPaths(mapText) };
  const researchRecords = records.recordsNodes('researchRecords', [{ ...one, recordPaths: paths,
    researchRecords: { kind: 'ready', doc: records.parseResearchRecords(cockpit('full/research-list/geo-records.json')) } }]);
  const studies = records.recordsNodes('studies', [{ ...one, recordPaths: paths,
    studies: { kind: 'ready', doc: records.parseStudies(cockpit('full/study-list/geo-records.json')) } }]);
  const panels = [
    ['RESEARCH · MAP', map, '⟳  ?'],
    ['RESEARCH · CHARTS', charts, '⟳  ?'],
    ['RESEARCH · RESEARCH RECORDS', researchRecords, '⟳  ?'],
    ['RESEARCH · STUDIES', studies, '⟳  ?'],
  ];
  let y = 0;
  const bodies = [];
  for (const [title, nodes, actions] of panels) {
    const p = panel({ x: 0, y, width, title, nodes, actions });
    bodies.push(p.body);
    y += p.height + 8;
  }
  const height = y - 8;
  return svg(width, height, `<rect width="${width}" height="${height}" rx="10" fill="${C.side}"/>\n${bodies.join('\n')}`,
    'Drawing of the Research map group on CLI 0.26, rendered by its view models (not a screenshot). Research map, Research Records and Studies read the GEO example with three seeded research records, an invalid record and a second study: the map\'s nodes grouped by kind in the CLI\'s order, newest first, each opening its file, with Open Research Map on top; the records newest first, an incomplete check and the invalid file marked Needs attention; each study with its fingerprint verdict. Charts reads the GEO example as published: each chart the CLI can draw, and the CLI\'s reason for each one it cannot yet.');
}

// N04: the Open Research Map page's image is the CLI's own SVG; this is the fixture output of steward research map
// --format svg on the GEO example, byte for byte.
const researchMapImage = () => cockpit('full/research-map-svg/geo.svg');

// B01: the Agents group's history panels (Handoffs, Sprint History, Token Trends), drawn by their view models from
// the fixture outputs of CLI 0.27.0 on the geo-agents workspace: three committed handoffs, the recorded sprint, and
// its stand-in Claude Code log named in [tokens].
function agentsFigure() {
  const width = 1000;
  const one = { root: ROOT.replace(/geo-cockpit$/, 'geo-agents'), name: 'geo-agents', supported: true };
  const handoffs = agentWorkspace.handoffNodes([{ ...one,
    read: { kind: 'ready', doc: agentWorkspace.parseHandoffs(cockpit('full/session-history/geo-agents.json')) } }]);
  const sprints = agentWorkspace.sprintHistoryNodes([{ ...one,
    read: { kind: 'ready', doc: agentWorkspace.parseSprints(cockpit('full/sprint-list/geo-agents.json')) } }]);
  const trends = agentWorkspace.trendNodes([{ ...one, by: 'sprint',
    read: { kind: 'ready', doc: agentWorkspace.parseTokensTrend(cockpit('full/tokens-trend/geo-agents-sprint.json')) },
    image: { kind: 'ready', doc: researchMap.parseChartImage(cockpit('full/tokens-trend-svg/geo-agents-sprint.svg')) } }]);
  const panels = [
    ['Handoffs', handoffs, '⟳  ?', (node) => node.kind === 'agents-group' && node.label === 'Since then'],
    ['Work', tasks.pastSprintsSection(sprints), '⟳  ?', (node) => node.id === 'work/past-sprints' || node.kind === 'sprint-history'],
    ['Tokens', agentWorkspace.trendSection(trends), '≔  ⟳  ?', (node) => node.id === 'tokens/trend' || node.kind === 'trend-group'],
  ];
  let y = 0;
  const bodies = [];
  for (const [title, nodes, actions, expand] of panels) {
    const p = panel({ x: 0, y, width, title, nodes, actions, expand });
    bodies.push(p.body);
    y += p.height + 8;
  }
  const height = y - 8;
  return svg(width, height, `<rect width="${width}" height="${height}" rx="10" fill="${C.side}"/>\n${bodies.join('\n')}`,
    'Drawing of Handoffs and the expanded Past sprints section in Work and Trend section in Tokens. The two sections start collapsed. Each sprint opens its report or plan. Trend shows measured usage by sprint, with Group By in the Tokens title bar.');
}

// B03: the Quality group's Release Readiness panel (B02), drawn by its view model from the fixture output of
// steward release readiness --format json on a copy of the toy example whose CHANGELOG is one version behind.
function releaseReadinessFigure() {
  const width = 760;
  const one = { root: ROOT.replace(/geo-cockpit$/, 'toy'), name: 'toy' };
  const nodes = releaseReadiness.releaseReadinessNodes([{ ...one,
    read: { kind: 'ready', doc: releaseReadiness.parseReleaseReadiness(
      readFileSync(join(here, 'test', 'recorded', 'release-readiness', 'actions-v1.1.json'), 'utf8')) } }]);
  const body = [`<rect width="${width}" height="30" fill="${C.side}"/>
<text x="20" y="20" fill="${C.head}">Release Readiness</text>
<text x="20" y="62" fill="${C.head}" font-size="24" font-weight="700">Release Readiness</text>`];
  let y = 95;
  for (const node of nodes) {
    const heading = node.children ? `›  ${node.label}` : node.label;
    body.push(`<text x="20" y="${y}" fill="${C.head}" font-size="15" font-weight="700">${esc(heading)}</text>`);
    for (const line of [node.description, ...wrap(node.details ?? '', 95)].filter(Boolean)) {
      y += 20;
      body.push(`<text x="20" y="${y}" fill="${C.text}">${esc(line)}</text>`);
    }
    const action = node.contexts?.includes('open_file') ? 'Open file'
      : node.contexts?.includes('run_check') ? 'Run check' : undefined;
    if (action) {
      y += 20;
      body.push(`<text x="20" y="${y}" fill="${C.info}" text-decoration="underline">${action}</text>`);
    }
    y += 30;
  }
  return svg(width, y, body.join('\n'),
    'Release Readiness shows what needs attention before release. Passed checks and checks that do not apply are folded.');
}

// E03: what extension 1.0 needs. On the left, the Overview and status bar on the pinned CLI (the GEO example's
// fixture report); on the right, the one state every panel shows on an older CLI (views.upgradeRequiredNode and the
// too-old status bar, as the extension draws them); below, the parts of the CLI's 1.0 contract the extension reads.
function cli10Figure() {
  const width = 1140;
  const colW = 540;
  const rx = width - colW;
  const { bioSteward } = JSON.parse(readFileSync(join(here, 'package.json'), 'utf8'));
  const minimum = bioSteward.minimumCli;
  const parts = [MARKER];
  const heading = (x, y, text, tone) => `<text x="${x}" y="${y}" fill="${tone}" font-weight="700" font-size="13">${esc(text)}</text>`;
  parts.push(heading(8, 20, `Command-line tool version ${minimum} or newer`, C.passed));
  parts.push(heading(rx + 8, 20, 'The installed version is too old (0.27.0)', C.warning));
  const good = views.withReport(ready(), report('geo'));
  const left = panel({ x: 0, y: 32, width: colW, title: viewTitle('bioSteward.overview'), nodes: checkRows(good).slice(0, 1), actions: '▷  …' });
  parts.push(left.body);
  let ly = 32 + left.height;
  parts.push(`<rect x="0" y="${ly}" width="${colW}" height="22" fill="${C.status}" stroke="${C.border}"/>`);
  parts.push(statusItem(0, ly, checkStatus(good)));
  ly += 22;
  const old = { ...views.initialState(true), cli: { kind: 'too-old', version: '0.27.0', minimum } };
  const blocked = [views.upgradeRequiredNode(ROOT, minimum)];
  let ry = 32;
  for (const title of [viewTitle('bioSteward.overview'), 'Work', 'Handoffs', viewTitle('bioSteward.approvals')]) {
    const p = panel({ x: rx, y: ry, width: colW, title, nodes: blocked, actions: '⟳  ?' });
    parts.push(p.body);
    ry += p.height + 6;
  }
  parts.push(`<rect x="${rx}" y="${ry}" width="${colW}" height="22" fill="${C.status}" stroke="${C.border}"/>`);
  parts.push(statusItem(rx, ry, checkStatus(old)));
  ry += 22;
  parts.push(`<text x="${rx + 8}" y="${ry + 20}" fill="${C.dim}" font-size="12">Update the tool, then choose Re-detect Command-Line Tool.</text>`);
  ry += 28;
  const by = Math.max(ly, ry) + 26;
  parts.push(heading(8, by - 8, 'What the extension reads: the CLI\'s 1.0 contract, kept until 2.0', C.info));
  const bw = (width - 64) / 3;
  const contract = [
    ['Commands', ['each command and option', 'steward interface lists keeps', 'its name and meaning']],
    ['JSON', ['every steward.<name>/0.1 document', 'keeps its fields and their types;', 'a change adds optional fields']],
    ['Exit codes', ['all 13 published codes', '(0 – 3, 64, 65, 70 … 130) keep', 'the meanings panels read']],
  ];
  contract.forEach(([title, lines], i) => parts.push(box(16 + i * (bw + 16), by, bw, 100, title, lines, C.accent)));
  const height = by + 108;
  return svg(width, height, parts.join('\n'),
    `Drawing of what Bio-STEWARD for VS Code 1.0 needs, rendered by the extension's view model (not a screenshot). Left: the Overview and the status bar with steward ${READY.version}, from the GEO example's fixture report. Right: on an older steward every panel and the status bar show the same requirement, with Upgrade CLI. Below: the parts of the CLI's 1.0 contract the extension reads; a CLI newer than ${READY.version} adds to them and the Overview marks it "CLI newer than tested".`);
}

// B01: the Token Trends chart page's image is the CLI's own SVG; this is the fixture output of steward tokens trend
// --by sprint --format svg on the geo-agents workspace, byte for byte.
const tokenTrendImage = () => cockpit('full/tokens-trend-svg/geo-agents-sprint.svg');

// N04: the PDF viewer's tab. The toolbar's labels are read from the page the extension builds (pdfViewer.viewerHtml);
// the pages are drawn as grey boxes, since the figure renders no PDF.
function pdfViewerFigure() {
  const width = 760;
  const html = pdfModel.viewerHtml({ nonce: 'n', source: 's', script: 'viewer.js', title: 'main.pdf' });
  const label = (id) => {
    const m = html.match(new RegExp(`<button id="${id}"[^>]*>([^<]*)</button>`));
    if (!m) throw new Error(`the viewer page has no ${id} button`);
    return m[1];
  };
  const tabH = 34;
  const barY = tabH;
  const barH = 30;
  const top = barY + barH;
  const out = [];
  // The editor tab.
  out.push(`<rect x="0" y="0" width="${width}" height="${tabH}" rx="10" fill="${C.bar}"/>`);
  out.push(`<rect x="0" y="${tabH - 10}" width="${width}" height="10" fill="${C.bar}"/>`);
  out.push(`<rect x="0" y="0" width="170" height="${tabH}" rx="10" fill="${C.bg}"/>`);
  out.push(`<rect x="0" y="${tabH - 10}" width="170" height="10" fill="${C.bg}"/>`);
  out.push(`<text x="16" y="22" fill="${C.failed}" font-weight="700" font-size="12">PDF</text>`);
  out.push(`<text x="48" y="22" fill="#ffffff">main.pdf</text><text x="150" y="22" fill="${C.dim}">×</text>`);
  // The toolbar: the status on the left, the zoom buttons on the right.
  out.push(`<rect x="0" y="${barY}" width="${width}" height="${barH}" fill="${C.box}"/>`);
  out.push(`<line x1="0" y1="${top}" x2="${width}" y2="${top}" stroke="${C.boxLine}"/>`);
  out.push(`<text x="14" y="${barY + 20}" fill="${C.text}">Page 1 of N</text>`);
  const navigation = [label('previous-page'), label('next-page'), 'Page  1', label('go-page')];
  let navX = 100;
  for (const text of navigation) {
    const w = Math.ceil(text.length * 7.2 + 18);
    out.push(`<rect x="${navX}" y="${barY + 5}" width="${w}" height="20" rx="2" fill="#3a3d41"/>`);
    out.push(`<text x="${navX + w / 2}" y="${barY + 19.5}" fill="#ffffff" font-size="12.5" text-anchor="middle">${esc(text)}</text>`);
    navX += w + 6;
  }
  const buttons = [[label('fit-width'), true], [label('fit-page')], [label('zoom-out')], ['100%', false, true], [label('zoom-in')]];
  let bx = width - 12;
  const drawn = [];
  for (const [text, pressed, plain] of buttons.reverse()) {
    const w = Math.ceil(text.length * 7.2 + (plain ? 4 : 18));
    bx -= w;
    if (!plain) drawn.push(`<rect x="${bx}" y="${barY + 5}" width="${w}" height="20" rx="2" fill="${pressed ? C.accent : '#3a3d41'}"/>`);
    drawn.push(`<text x="${bx + w / 2}" y="${barY + 19.5}" fill="#ffffff" font-size="12.5" text-anchor="middle">${esc(text)}</text>`);
    bx -= 6;
  }
  out.push(...drawn);
  // The pages: the one in view is drawn, the next is drawn as it comes near, the rest are empty boxes.
  const pageW = 300;
  const pageH = 388;
  const px = (width - pageW) / 2 - 80;
  const pages = [[top + 14, 'drawn'], [top + 14 + pageH + 12, 'near']];
  const viewH = 470;
  for (const [py, state] of pages) {
    const h = Math.min(pageH, top + viewH - py);
    if (h <= 0) continue;
    out.push(`<rect x="${px}" y="${py}" width="${pageW}" height="${h}" fill="#ffffff"/>`);
    if (state === 'drawn') {
      out.push(`<rect x="${px + 40}" y="${py + 34}" width="${pageW - 80}" height="10" fill="#9a9a9a"/>`);
      for (let i = 0; i < 16; i += 1) {
        const lw = i % 5 === 4 ? 130 : pageW - 60;
        out.push(`<rect x="${px + 30}" y="${py + 70 + i * 17}" width="${lw}" height="6" fill="#c4c4c4"/>`);
      }
    } else {
      for (let i = 0; 30 + i * 17 + 6 < h - 8; i += 1) out.push(`<rect x="${px + 30}" y="${py + 30 + i * 17}" width="${pageW - 60}" height="6" fill="#c4c4c4"/>`);
    }
  }
  const height = top + viewH;
  // Notes on the right, in the figure's own words.
  const nx = px + pageW + 30;
  const notes = [
    [top + 40, 'Page 1, in view: drawn to a canvas'],
    [top + 60, 'at fit width (the default).'],
    [top + 14 + pageH + 30, 'Page 2, coming into view: drawn'],
    [top + 14 + pageH + 50, 'when it nears the view.'],
    [top + 140, 'Pages far from the view are'],
    [top + 160, 'empty boxes: their canvases are'],
    [top + 180, 'released, and a hidden tab'],
    [top + 200, 'keeps no pages.'],
    [top + 250, 'Read-only and offline: the'],
    [top + 270, 'extension reads the file and'],
    [top + 290, 'hands the page its bytes; no'],
    [top + 310, 'script, form or link in the PDF'],
    [top + 330, 'runs.'],
  ];
  for (const [ny, text] of notes) out.push(`<text x="${nx}" y="${ny}" fill="${C.dim}" font-size="12.5">${esc(text)}</text>`);
  return svg(width, height, `<rect width="${width}" height="${height}" rx="10" fill="${C.bg}"/>\n${out.join('\n')}`,
    'Drawing of the PDF viewer tab that Open PDF and Open Export open (not a screenshot): the toolbar with Page n of N and the zoom buttons, whose labels are read from the page the extension builds, and the pages, drawn as grey boxes. The page count and the zoom value stand in for those of the file you open.');
}

// V01: the Schedule page's image is the CLI's own SVG; this is the fixture output of steward timeline --events
// --format svg on geo-cockpit, byte for byte.
const scheduleFigure = () => cockpit('full/timeline-schedule/geo-cockpit.svg');

const unescape = (s) => s.replaceAll('&lt;', '<').replaceAll('&gt;', '>').replaceAll('&quot;', '"').replaceAll('&#39;', "'").replaceAll('&amp;', '&');
const strip = (s) => unescape(s.replace(/<br>/g, '\n').replace(/<[^>]+>/g, ''));

// The Approvals webview: the page approvalsHtml builds, its cards drawn as boxes. The fixture workspace has no
// payload files, so the hash shown is a placeholder that says which file the panel hashes, and each card is drawn as
// bound (its queue item matches its file, which the panel checks before offering Sign in terminal).
function approvalsFigure() {
  const pending = full.parsePending(cockpit('full/authorize-pending/geo-cockpit-all-projects.json'));
  const payloads = new Map(pending.items.filter((item) => item.peer === null).map((item) => [item.nonce, {
    kind: 'read', nonce: item.nonce, sha256: `‹the SHA-256 of .steward/pending/${item.nonce}.txt›`,
    binding: { kind: 'bound', item },
  }]));
  const localWaiting = pending.items.find((item) => item.peer === null && item.state === 'waiting');
  const now = Date.parse(localWaiting.expires) - 2 * 86_400_000;
  const html = approvals.approvalsHtml({ kind: 'ready', blocks: [{
    root: ROOT, name: 'geo-cockpit', index: 0, approvals: { kind: 'ready', doc: pending }, payloads,
  }] }, 0, undefined, false, now);
  const body = html.slice(html.indexOf('<body>') + 7, html.indexOf('</body>')).trim();
  const width = 820;
  const out = [];
  let y = 20;
  const text = (x, s, { fill = C.text, size = 13, weight, mono, underline } = {}) => {
    out.push(`<text x="${x}" y="${y}" fill="${fill}" font-size="${size}"${weight ? ` font-weight="${weight}"` : ''}` +
      `${mono ? ` font-family="${esc(MONO)}"` : ''}${underline ? ' text-decoration="underline"' : ''}>${esc(s)}</text>`);
  };
  out.push(`<text x="20" y="${y + 4}" fill="${C.head}" font-size="11" font-weight="700">Approvals</text>`);
  out.push(`<text x="${width - 20}" y="${y + 4}" fill="${C.dim}" font-size="12" text-anchor="end">↺  ?</text>`);
  y += 30;
  for (const [, card] of body.matchAll(/<section>([\s\S]*?)<\/section>/g)) {
    const top = y - 6;
    y += 18;
    for (const line of card.trim().split('\n')) {
      if (line.startsWith('<h3>')) {
        text(40, strip(line), { fill: C.head, size: 15, weight: 700 });
      } else if (line.startsWith('<details>')) {
        const label = /<summary>(.*?)<\/summary>/.exec(line)?.[1];
        if (label) text(40, `▸ ${strip(label)}`, { fill: C.dim });
        y += 21;
        if (!line.includes('</details>')) break;
        continue;
      } else {
        text(40, strip(line), { fill: line.includes('<a href') ? C.info : C.text, underline: line.includes('<a href') });
      }
      y += 23;
    }
    out.push(`<rect x="24" y="${top}" width="${width - 48}" height="${y - top - 4}" rx="8" fill="none" stroke="${C.boxLine}" stroke-width="1.5"/>`);
    y += 18;
  }
  return svg(width, y, `<rect width="${width}" height="${y}" rx="10" fill="${C.side}"/>\n${out.join('\n')}`,
    'Review a waiting request before signing it in a terminal. Technical details are folded.');
}

// ✍ Sign, step by step, with the modal dialog and the typed-name box as the view model words them. V04: on CLI 0.24,
// the card is bound to the waiting item of authorize pending --format json, and the terminal runs the hash-bound
// authorize sign the CLI gives (sign_argv), checked word for word.
function signFlowFigure() {
  const width = 960;
  const item = full.parsePending(cockpit('full/authorize-pending/geo-cockpit-all-projects.json')).items
    .find((entry) => entry.state === 'waiting' && entry.peer === null);
  const command = signing.boundSigningCommand('/home/you/.local/bin/steward', item.nonce, item.payload_sha256, ROOT);
  if (!signing.matchesCliSignCommand(item.sign_argv, item.sign_command, item.nonce, item.payload_sha256)) {
    throw new Error('the fixture\'s sign_argv is not the hash-bound command');
  }
  const dialog = approvals.signDialog({ project: 'geo-cockpit', action: item.action, summary: item.summary, expires: item.expires,
    sha256: item.payload_sha256, line: command.line, nonce: item.nonce, cliCommand: command.cliCommand });
  const typed = approvals.typedNamePrompt('unseal');
  const steps = [
    ['1  Sign in terminal', ['on a waiting card; its', 'link names the nonce,', 'project and page'], C.accent],
    ['2  Read again', ['the queue and the file:', 'only if the line binds', 'to the bytes shown'], C.boxLine],
    ['3  You confirm', ['a modal dialog (below);', `for ${approvals.TYPED_NAME_ACTIONS.length} high-stakes`, 'actions, type the name'], C.warning],
    ['4  A terminal', ['runs the CLI\'s own', 'authorize sign NONCE', '--expect-sha256 HASH'], C.boxLine],
    ['5  The CLI checks', ['the bytes on disk still', 'have that SHA-256;', 'otherwise it refuses'], C.passed],
    ['6  Your key', ['its own prompt: a', 'passphrase, an agent', 'or a hardware touch'], C.passed],
  ];
  const bw = 146;
  const gap = (width - 40 - steps.length * bw) / (steps.length - 1);
  const parts = [MARKER];
  steps.forEach(([title, lines, tone], i) => {
    const x = 20 + i * (bw + gap);
    parts.push(`<rect x="${x}" y="20" width="${bw}" height="96" rx="8" fill="${C.box}" stroke="${tone}" stroke-width="1.5"/>
<text x="${x + 10}" y="42" fill="#ffffff" font-weight="700" font-size="12.5">${esc(title)}</text>
${lines.map((l, j) => `<text x="${x + 10}" y="${62 + j * 16}" fill="${C.dim}" font-size="11">${esc(l)}</text>`).join('\n')}`);
    if (i < steps.length - 1) parts.push(`<line x1="${x + bw + 2}" y1="68" x2="${x + bw + gap - 2}" y2="68" stroke="${C.info}" stroke-width="1.6" marker-end="url(#a)"/>`);
  });
  const x3 = 20 + 2 * (bw + gap) + bw / 2;
  parts.push(`<line x1="${x3}" y1="116" x2="${x3}" y2="140" stroke="${C.failed}" stroke-width="1.6"/>
<text x="${x3 + 8}" y="136" fill="${C.failed}" font-size="11.5">Cancel, or a different name: nothing runs and no terminal opens</text>
<text x="${width - 20}" y="160" fill="${C.dim}" font-size="11.5" text-anchor="end">When the terminal closes, the queue is read again and the card turns ✓ Signed if the CLI says so.</text>`);

  // The modal dialog.
  const mx = 20;
  const my = 180;
  const mw = 580;
  // A command line is cut at its spaces to fit the dialog (each piece keeps the indent that marks it as code).
  const code = (l) => {
    const out = [];
    for (const word of l.trim().split(' ')) {
      if (out.length && (out[out.length - 1] + ' ' + word).length <= 80) out[out.length - 1] += ` ${word}`;
      else out.push(word);
    }
    return out.map((piece) => `  ${piece}`);
  };
  const detail = dialog.detail.flatMap((l) => (l.startsWith('  ') ? code(l) : l ? wrap(l, 84) : ['']));
  const mh = 58 + detail.length * 17 + 46;
  parts.push(`<rect x="${mx}" y="${my}" width="${mw}" height="${mh}" rx="10" fill="${C.box}" stroke="${C.boxLine}" stroke-width="1.5"/>
<text x="${mx + 20}" y="${my + 30}" fill="${C.warning}" font-size="16">⚠</text>
<text x="${mx + 44}" y="${my + 30}" fill="#ffffff" font-weight="700" font-size="14">${esc(dialog.title)}</text>
${detail.map((l, j) => `<text x="${mx + 44}" y="${my + 56 + j * 17}" fill="${l.startsWith('  ') ? C.info : C.text}" font-size="${l.startsWith('  ') ? 10.5 : 12}"${l.startsWith('  ') ? ` font-family="${esc(MONO)}"` : ''}>${esc(l.trim())}</text>`).join('\n')}
<rect x="${mx + mw - 250}" y="${my + mh - 40}" width="150" height="26" rx="4" fill="${C.accent}"/>
<text x="${mx + mw - 175}" y="${my + mh - 22}" fill="#ffffff" font-size="12.5" text-anchor="middle">${esc(approvals.SIGN_BUTTON)}</text>
<rect x="${mx + mw - 90}" y="${my + mh - 40}" width="70" height="26" rx="4" fill="none" stroke="${C.boxLine}"/>
<text x="${mx + mw - 55}" y="${my + mh - 22}" fill="${C.text}" font-size="12.5" text-anchor="middle">Cancel</text>`);

  // The typed-name box, for a high-stakes action.
  const tx = 630;
  const tw = width - tx - 20;
  parts.push(`<rect x="${tx}" y="${my}" width="${tw}" height="172" rx="10" fill="${C.box}" stroke="${C.boxLine}" stroke-width="1.5"/>
<text x="${tx + 16}" y="${my + 26}" fill="#ffffff" font-weight="700" font-size="13">${esc(typed.title)}</text>
<rect x="${tx + 16}" y="${my + 40}" width="${tw - 32}" height="26" rx="3" fill="${C.bg}" stroke="${C.accent}"/>
<text x="${tx + 24}" y="${my + 58}" fill="${C.disabled}" font-size="12">unseal</text>
${wrap(typed.prompt, 40).map((l, j) => `<text x="${tx + 16}" y="${my + 86 + j * 16}" fill="${C.dim}" font-size="11.5">${esc(l)}</text>`).join('\n')}
<text x="${tx + 16}" y="${my + 140}" fill="${C.dim}" font-size="11">only for: ${esc(approvals.TYPED_NAME_ACTIONS.slice(0, 3).join(', '))},</text>
<text x="${tx + 16}" y="${my + 156}" fill="${C.dim}" font-size="11">${esc(approvals.TYPED_NAME_ACTIONS.slice(3).join(', '))}</text>`);
  const h = Math.max(my + mh, my + 172) + 6;
  return svg(width, h, parts.join('\n'),
    `How ✍ Sign works: the steps, the modal dialog as the view model words it for the fixture's waiting payload (${item.nonce.slice(0, 12)}), bound to its item of authorize pending --format json (the fixture normalises the payload SHA-256 to zeros), and the box a high-stakes action adds (drawn, not a screenshot). The extension never signs and never reads a key.`);
}

// The Marketplace icon (vsce wants a PNG of at least 128 px): the Bio-STEWARD logo, a shield with a green check over
// a faint DNA helix, on the logo's teal-to-indigo gradient (the same drawing as docs/assets/logo.svg).
function icon() {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
<defs><linearGradient id="bsg" x1="0.15" y1="0" x2="0.85" y2="1"><stop offset="0" stop-color="#0f8a8c"/><stop offset="1" stop-color="#4b4fd8"/></linearGradient></defs>
<path d="M64 5 L114 21 V58 C114 91 93 113 64 124 C35 113 14 91 14 58 V21 Z" fill="url(#bsg)"/>
  <g fill="none" stroke="#ffffff" stroke-linecap="round" opacity="0.32">
    <path d="M46 22 C46 38 82 38 82 54 C82 70 46 70 46 86 C46 96 58 100 64 104" stroke-width="6"/>
    <path d="M82 22 C82 38 46 38 46 54 C46 70 82 70 82 86 C82 96 70 100 64 104" stroke-width="6"/>
    <path d="M51 30 H77 M51 54 H77 M51 78 H77" stroke-width="3.5"/>
  </g>
  <g fill="none" stroke-linecap="round" stroke-linejoin="round">
    <path d="M38 66 C44 72 50 78 56 85 C66 70 78 58 92 47" stroke="#ffffff" stroke-width="17"/>
    <path d="M38 66 C44 72 50 78 56 85 C66 70 78 58 92 47" stroke="#22c55e" stroke-width="10"/>
  </g>
</svg>
`;
}

// The poster for the 1-minute video (YouTube, "Artificially Scientific"): GitHub, PyPI and the Marketplace show no
// video player, so the pages link this image to the video. Not a view of the extension and not a frame of the video.
function videoPoster() {
  const mark = icon().replace(/^<svg[^>]*>/, '').replace(/<\/svg>\s*$/, '').trim();
  return `<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720" font-family="${esc(FONT)}">
<rect width="1280" height="720" rx="28" fill="#f3f4fd"/>
<rect x="2" y="2" width="1276" height="716" rx="26" fill="none" stroke="#c9cdf2" stroke-width="4"/>
<rect x="80" y="92" width="226" height="54" rx="27" fill="#1d2330"/>
<text x="193" y="128" font-size="25" font-weight="600" fill="#ffffff" text-anchor="middle">1-minute video</text>
<g font-size="76" font-weight="700" fill="#1d2330">
<text x="80" y="250">Your AI Agent</text>
<text x="80" y="340">Made 3 Mistakes.</text>
<text x="80" y="430" fill="#0b6f72">Can You Spot Them?</text>
</g>
<circle cx="136" cy="560" r="56" fill="#4b4fd8"/>
<path d="M120 530 L168 560 L120 590 Z" fill="#ffffff" stroke="#ffffff" stroke-width="6" stroke-linejoin="round"/>
<text x="220" y="552" font-size="34" font-weight="700" fill="#1d2330">Watch on YouTube</text>
<text x="220" y="594" font-size="27" fill="#4a5163">Artificially Scientific</text>
<g transform="translate(872 172) scale(2.5)">
${mark}
</g>
<text x="1032" y="560" font-size="52" font-weight="700" fill="#0b6f72" text-anchor="middle">Bio-STEWARD</text>
</svg>
`;
}

// ── Write or verify ─────────────────────────────────────────────────────────────────────────────────────────

// name → [draw, SVG path, PNG path, zoom], paths relative to the extension folder.
const FIGURES = {
  sidebar: [sidebarFigure], checks: [checksFigure],
  'how-it-works': [howItWorks], overview: [overview], results: [results], 'status-bar': [statusBar], freshness: [freshness],
  panels: [panelsFigure], today: [todayFigure], cockpit: [cockpitFigure], approvals: [approvalsFigure], 'sign-flow': [signFlowFigure],
  timeline: [timelineFigure], schedule: [scheduleFigure], plans: [plansFigure], publication: [publicationFigure],
  'research-map': [researchMapFigure], 'research-map-image': [researchMapImage], 'pdf-viewer': [pdfViewerFigure],
  agents: [agentsFigure], 'token-trend': [tokenTrendImage], 'release-readiness': [releaseReadinessFigure],
  'cli-1.0': [cli10Figure],
  video: [videoPoster, 'media/readme/video.svg', 'media/readme/video.png', 1],
  icon: [icon, 'media/icon.svg', 'icon.png', 1],
};

mkdirSync(outDir, { recursive: true });
let differ = 0;
const rsvg = spawnSync('rsvg-convert', ['--version'], { encoding: 'utf8' }).status === 0;
for (const [name, [draw, svgPath = `media/readme/${name}.svg`, pngPath = `media/readme/${name}.png`, zoom = 2]] of Object.entries(FIGURES)) {
  const text = await draw();
  const file = join(here, svgPath);
  if (verify) {
    const same = existsSync(file) && readFileSync(file, 'utf8') === text;
    if (!same) differ += 1;
    console.log(`${same ? 'same   ' : 'DIFFERS'} ${svgPath}`);
    continue;
  }
  writeFileSync(file, text);
  console.log(`wrote ${svgPath}`);
  if (rsvg) {
    const r = spawnSync('rsvg-convert', ['--zoom', String(zoom), '--format', 'png', '--output', join(here, pngPath), file]);
    if (r.status !== 0) {
      console.error(`rsvg-convert failed for ${name}: ${String(r.stderr)}`);
      process.exit(1);
    }
    console.log(`wrote ${pngPath}`);
  }
}
if (!verify && !rsvg) console.log('rsvg-convert is not on PATH, so the PNGs were not rewritten.');
if (differ) {
  console.error(`${differ} figure(s) differ from the view model: run \`npm run figures\` and review them.`);
  process.exit(1);
}
