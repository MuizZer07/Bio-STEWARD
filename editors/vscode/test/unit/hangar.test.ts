import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import Module from 'node:module';
import { join } from 'node:path';
import { commands, isAllowed, type Invocation } from '../../src/cli/commands';
import type { RunResult } from '../../src/cli/runner';
import { parseNext } from '../../src/model/full';
import { HANGAR_ACT, hangarDialog, hangarHtml, hangarOff, isModuleId, manualHtml, parseHangar, parseManual, type HangarDialog } from '../../src/model/hangar';
import { cliAtLeast } from '../../src/model/rtcBoard';
import { todaySections, toolRow, type TodayProject } from '../../src/model/todaySections';

// Recorded once from CLI 1.8.0 on a made-up project (test/recorded/README.md).
const recorded = (name: string) => readFileSync(join(__dirname, '../../../test/recorded/hangar', name), 'utf8');
const doc = parseHangar(recorded('hangar.json'))!;
const manual = parseManual(recorded('manual-paper.json'))!;
const PLAN = /Plan ([0-9a-f]{32})/.exec(recorded('import-decisions.txt'))![1];
const links = (html: string) => [...html.matchAll(/href="command:([^?"]+)\?([^"]+)"/g)].map((m) => ({ command: m[1], args: JSON.parse(decodeURIComponent(m[2])) as unknown[] }));

describe('The Hangar (CLI 1.8.0)', () => {
  it('shows suggestions first, then what is on, then the rest in groups, without a script', () => {
    const html = hangarHtml(doc, 7);
    assert.ok(html.indexOf('Suggested for this project') < html.indexOf('On in this project (2)') && html.indexOf('On in this project (2)') < html.indexOf('Available (32)'));
    assert.ok(html.includes('Copy 2 decisions from notes/decisions.md into the decision log') && html.includes('Find tools for this project'));
    assert.doesNotMatch(html, /<script|onclick|style=/);
    const all = links(html);
    assert.ok(all.length > 40 && all.every(({ command, args }) => command === HANGAR_ACT && args.length === 3 && args[2] === 7));
    assert.ok(all.some(({ args }) => args[0] === 'import' && args[1] === 'decisions') && all.some(({ args }) => args[0] === 'no' && args[1] === 'all'));
    assert.equal(all.some(({ args }) => args[0] === 'off' && args[1] === 'checks'), false, 'the checks have no switch');
  });

  it('says what stays when a tool is not wholly off', () => {
    assert.equal(hangarOff('Papers', 'Papers: this would happen\n  remove  .claude/skills/a/SKILL.md'), 'Papers is off. Your own files stayed.');
    assert.match(hangarOff('Papers', recorded('off-paper.txt')), /only partly off.*: \.agents\/skills\/paper-kit\.$/);
  });

  it('refuses a document of another form, and shows hostile words as text', () => {
    for (const bad of ['', 'x', '{}', '{"schema":"steward.hangar/0.1"}', recorded('hangar.json').replace('"decisions"', '"../decisions"'), recorded('hangar.json').replace('steward.hangar/0.1', 'steward.hangar/9')]) {
      assert.equal(parseHangar(bad), undefined, bad.slice(0, 30));
    }
    assert.equal(parseManual('{"manual":{"id":"x"}}'), undefined);
    const html = hangarHtml({ ...doc, suggestions: [{ ...doc.suggestions[0], title: '<img src=x onerror=1>', why: '"><script>' }] }, 1);
    assert.ok(html.includes('&lt;img') && !html.includes('<img') && !html.includes('<script'));
    assert.ok(hangarHtml(undefined, 1, 'Update <it>').includes('Update &lt;it&gt;'));
    for (const id of ['', 'A', '--yes', 'a b', 'a/b', 7]) assert.equal(isModuleId(id), false);
  });

  it('shows one tool on one page: picture, sentence for the agent, cost, guide', () => {
    const html = manualHtml(manual, -1);
    assert.match(html, /src="data:image\/svg\+xml;base64,/);
    assert.ok(!html.includes('<svg') && html.includes('Set up our paper with Steward') && html.includes('181 words') && html.includes('blob/main/docs/guides/paper.md'));
    assert.deepEqual(links(html).map(({ args }) => args[0]), ['copy', 'on']);
    assert.equal(manualHtml({ ...manual, guide: 'https://evil.example' }, 1).includes('evil'), false);
  });

  it('asks with the words of the CLI, and only when there is something to do', () => {
    const dialog = hangarDialog('import', 'Decisions', recorded('import-decisions.txt'));
    assert.equal(dialog?.title, 'Copy what you have into Decisions?');
    assert.ok(dialog.detail.includes('add to   development/DECISIONS.md') && dialog.detail.includes('not touched') && !dialog.detail.includes('--yes'));
    assert.equal(hangarDialog('on', 'The checks', recorded('on-checks.txt')), undefined);
  });

  it('builds reads without, and writes with, a confirmation', () => {
    for (const read of [commands.hangar(), commands.hangarManual('paper'), commands.hangarPlan('import', 'decisions')]) assert.ok(isAllowed(read) && !read.confirmation && !read.args.includes('--yes'));
    assert.deepEqual([commands.hangarDo('off', 'story', PLAN).args, commands.hangarDo('off', 'story', PLAN).confirmation], [['hangar', 'off', 'story', '--plan', PLAN], true]);
    assert.deepEqual([commands.hangarMute('all').args, commands.hangarMute('paper', true).args, commands.hangarMute('all').confirmation], [['hangar', 'no', 'all'], ['hangar', 'undo', 'paper'], true]);
    assert.throws(() => commands.hangarPlan('on', '--yes'), /Invalid module/);
    assert.throws(() => commands.hangarDo('delete' as 'on', 'paper', PLAN));
    assert.throws(() => commands.hangarDo('on', 'paper', '--repo'), /Invalid plan/);
  });

  it('puts one quiet row at the end of Today, and none for an older CLI', () => {
    const next = parseNext(recorded('next.json'));
    assert.equal(next?.hangar?.module, 'decisions');
    const project = (tool: typeof next) => ({ root: '/p', name: 'P', state: { next: { kind: 'ready', doc: tool } } }) as unknown as TodayProject;
    const row = toolRow([project(next)]);
    assert.ok(row?.command === 'openHangar' && row.label.startsWith('Copy 2 decisions'));
    assert.equal(todaySections(undefined, [], [], false, [{ id: 't', kind: 'today-item', label: 't' }], 1, { tool: row }).at(-1)?.id, 'today/tool');
    assert.equal(toolRow([project({ ...next, hangar: undefined }), project({ ...next, hangar: null })]), undefined);
    assert.ok(cliAtLeast({ kind: 'ready', version: '1.8.0-rc.1' }, '1.8.0') && !cliAtLeast({ kind: 'ready', version: '1.7.9' }, '1.8.0') && !cliAtLeast({ kind: 'detecting' }, '1.8.0'));
  });
});

// The view itself, with a stand-in for the editor: no window is opened.
describe('The Hangar section', () => {
  type Load = (request: string, ...more: unknown[]) => unknown;
  const loader = Module as unknown as { _load: Load };
  const real = loader._load;
  let View: typeof import('../../src/ui/hangar').HangarView;
  let panels: { webview: { html: string }; title: string }[];
  before(() => {
    panels = [];
    const vscode = { ViewColumn: { Active: 1 }, window: { createWebviewPanel: (_: string, title: string) => {
      const panel = { title, webview: { html: '' }, reveal() { /* shown */ }, dispose() { /* gone */ }, onDidDispose() { /* later */ } };
      panels.push(panel);
      return panel;
    } } };
    loader._load = function load(request, ...more) { return request === 'vscode' ? vscode : real.call(this, request, ...more); };
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    View = (require('../../src/ui/hangar') as typeof import('../../src/ui/hangar')).HangarView;
  });
  after(() => { loader._load = real; });

  function setup(options: { version?: string; yes?: boolean; plan?: () => string; write?: RunResult } = {}) {
    const ran: string[] = [];
    const said: string[] = [];
    const asked: HangarDialog[] = [];
    let back = false;
    const done = (stdout: string): RunResult => ({ kind: 'completed', exitCode: 0, stdout, stderr: '' });
    const project = {
      root: '/p', state: { cli: { kind: 'ready', version: options.version ?? '1.8.0' }, next: undefined },
      rowRead: (i: Invocation) => {
        ran.push(i.args.join(' '));
        return Promise.resolve(done(i.args[1] === 'manual' ? recorded('manual-paper.json') : i.args[1] === '--format' ? recorded('hangar.json')
          : options.plan?.() ?? recorded('import-decisions.txt')));
      },
      hangarWrite: (i: Invocation, current: () => boolean) => {
        ran.push(`WRITE ${i.args.join(' ')}`);
        return Promise.resolve(current() ? options.write ?? done('done') : { kind: 'unconfirmed' } as RunResult);
      },
    };
    let active: unknown = project;
    const view = new View(() => active as never, () => true);
    view.prompts = { confirm: (d) => { asked.push(d); return Promise.resolve(options.yes ?? true); }, tell: (m) => { said.push(m); },
      undo: () => { const now = back; back = false; return Promise.resolve(now); }, copy: (t) => { said.push(`copied ${t}`); return Promise.resolve(); }, pick: () => Promise.resolve('paper') };
    const page = () => Number(links(view.html)[0]?.args[2]);
    return { view, ran, said, asked, page, leave: () => { active = undefined; }, undoNext: () => { back = true; } };
  }
  const writes = (ran: string[]) => ran.filter((r) => r.startsWith('WRITE'));

  it('imports only after a yes, and says that the own file stayed', async () => {
    const no = setup({ yes: false });
    await no.view.refresh();
    await no.view.act('import', 'decisions', no.page());
    assert.deepEqual([no.asked.length, writes(no.ran)], [1, []]);
    const yes = setup();
    await yes.view.refresh();
    await yes.view.act('import', 'decisions', yes.page());
    assert.deepEqual(writes(yes.ran), [`WRITE hangar import decisions --plan ${PLAN}`]);
    assert.match(yes.said[0], /Your own file stayed as it is/);
  });

  it('writes nothing when the project changed while the question stood there, and does not call a failure done', async () => {
    const moved = setup({ write: { kind: 'unconfirmed' } });
    await moved.view.refresh();
    await moved.view.act('import', 'decisions', moved.page());
    assert.match(moved.said[0], /Nothing was changed/);
    const failed = setup({ write: { kind: 'completed', exitCode: 65, stdout: '', stderr: 'steward: disk full\n' } });
    await failed.view.refresh();
    await failed.view.act('import', 'decisions', failed.page());
    assert.match(failed.said[0], /did not finish: disk full/);
  });

  it('ignores a link of an earlier page, of another project, and one that nobody drew', async () => {
    const t = setup();
    await t.view.refresh();
    const old = t.page();
    await t.view.refresh();
    const before = t.ran.length;
    for (const args of [['import', 'decisions', old], ['import', '../x', t.page()], ['delete', 'paper', t.page()], ['import', 'decisions', undefined]] as [unknown, unknown, unknown][]) await t.view.act(...args);
    t.leave();
    await t.view.act('import', 'decisions', t.page());
    assert.equal(t.ran.length, before);
  });

  it('takes "Not for me" back with one click, opens the page of a tool, and copies its sentence', async () => {
    const t = setup();
    await t.view.refresh();
    t.undoNext();
    await t.view.act('no', 'paper', t.page());
    await new Promise((r) => setTimeout(r, 20));
    assert.deepEqual(writes(t.ran), ['WRITE hangar no paper', 'WRITE hangar undo paper']);
    await t.view.find();
    const html = panels.at(-1)!.webview.html;
    assert.ok(html.includes('<h1>Papers</h1>'));
    await t.view.act('copy', 'paper', links(html)[0].args[2]);
    assert.ok(t.said.includes('copied Set up our paper with Steward, and tie its numbers to our results.'));
  });

  it('names the version it needs when the CLI is older, and runs nothing', async () => {
    const t = setup({ version: '1.7.0' });
    await t.view.refresh();
    assert.ok(t.view.html.includes('needs CLI 1.8.0'));
    assert.deepEqual(t.ran, []);
  });
});
