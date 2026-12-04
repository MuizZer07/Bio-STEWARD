// Host suite, T13: the live sprint view (S9) in the test host, on the `sprint` workspace of
// scripts/sprint-workspace.mjs (no CLI needed; git only builds the fixture, the view never runs it). The recorded ledger's lines are appended one step at a
// time, as `steward sprint` would write them, and the view, Work and the three notifications follow.
// Nothing the view does may change a file of the workspace (AC-S9).
import { strict as assert } from 'node:assert';
import { createHash } from 'node:crypto';
import { appendFileSync, lstatSync, readdirSync, readFileSync, readlinkSync, realpathSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { parseSprintStatus } from '../../src/model/full';
import { LiveSprint } from '../../src/ui/sprint';
import { DETAILS_SCHEME } from '../../src/ui/preview';
import type { ViewNode } from '../../src/model/views';

const example = process.env.BIO_STEWARD_TEST_EXAMPLE;
const SID = '2026-11-27-vscode-0.1';

async function until(condition: () => boolean, what: string, ms = 15000): Promise<void> {
  const end = Date.now() + ms;
  while (!condition()) {
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await new Promise((done) => setTimeout(done, 50));
  }
}

const walk = (nodes: readonly ViewNode[]): ViewNode[] => nodes.flatMap((n) => [n, ...walk(n.children ?? [])]);

function treeDigest(root: string): Record<string, string> {
  const out: Record<string, string> = {};
  const visit = (dir: string, rel: string) => {
    for (const name of readdirSync(dir).sort()) {
      const path = join(dir, name);
      const key = rel ? `${rel}/${name}` : name;
      const st = lstatSync(path);
      if (st.isSymbolicLink()) out[key] = `link ${readlinkSync(path)}`;
      else if (st.isDirectory()) {
        out[key] = 'dir';
        visit(path, key);
      } else out[key] = `${st.size} ${st.mtimeMs} ${createHash('sha256').update(readFileSync(path)).digest('hex')}`;
    }
  };
  visit(root, '');
  return out;
}

describe('live sprint view in the test host (T13, S9)', function () {
  let api: TestApi;
  let root: string;
  let recorded: string[];
  let ledger: string;
  const node = (id: string) => walk(api.sprint.view.tree.nodes).find((n) => n.id === `sprint/${SID}/${id}`);

  before(async function () {
    if (example !== 'sprint') this.skip();
    const extension = vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward');
    assert.ok(extension);
    api = await extension.activate();
    root = realpathSync(vscode.workspace.workspaceFolders![0].uri.fsPath);
    ledger = join(root, 'development', 'sprints', `${SID}.jsonl`);
    recorded = readFileSync(join(__dirname, '..', '..', '..', 'test', 'recorded', 'sprint', `${SID}.jsonl`), 'utf8').split('\n');
    await until(() => node('task/T01') !== undefined, 'the first read of the sprint');
  });

  it('registers the sprint commands and contributes Work', async () => {
    const all = await vscode.commands.getCommands(true);
    for (const command of ['bioSteward.sprint.refresh', 'bioSteward.sprint.copyOrderCommand', 'bioSteward.sprint.show']) {
      assert.ok(all.includes(command), command);
    }
    await vscode.commands.executeCommand('bioSteward.sprint.show');
  });

  it('shows the running task from the ledger (no git), and shows its progress in Work', () => {
    assert.equal(api.work.tree.nodes[0]?.label, 'Sprint activity');
    assert.deepEqual(api.work.tree.nodes[0]?.sprintTarget, { sprint: SID });
    assert.match(node('task/T01')?.description ?? '', /^Running · .+ · shell$/);
    assert.equal(node('task/T01/git'), undefined, 'no git facts: the view reads no git (D1)');
    assert.match(node('task/T01')?.tooltip ?? '', /Live sprint details have not loaded yet/);
    assert.equal(node('task/T02')?.description, 'Planned (waits for T01)');
    assert.match(api.work.tree.nodes.find(({ kind }) => kind === 'sprint')?.description ?? '', /0 of 12 done/);
    assert.deepEqual(api.sprint.notices, []);
  });

  it('follows the ledger: T01 finished, T02 waits for an orderin Work', async function () {
    this.timeout(20000);
    appendFileSync(ledger, `${recorded[4]}\n${recorded[5]}\n`);
    await until(() => api.sprint.notices.length >= 2, 'the notifications');
    assert.deepEqual(api.sprint.notices.map((n) => [n.kind, n.task]), [['finished', 'T01'], ['waiting', 'T02']]);
    await until(() => node('task/T01')?.description === 'Done', 'T01 done in the view');
    assert.deepEqual([0, 1].map((i) => node(`task/T01/check/${i}`)?.description), ['Passed', 'Passed']);
    assert.equal(node('task/T01/commit')?.label, 'Recorded commit');
    assert.equal(node('task/T02')?.description, 'Ready · waiting for you to start it');
    assert.equal(node('task/T02')?.kind, 'sprint-task-waiting');
    assert.match(api.work.tree.nodes.find(({ kind }) => kind === 'sprint')?.description ?? '', /1 of 12 done/);
  });

  it('test_s111_e1_sprint_activity_rows_open_readable_summaries', async function () {
    this.timeout(60000);
    const status = parseSprintStatus(readFileSync(join(__dirname,
      '../../../test/fixtures/cockpit/full/sprint-status/geo-sprint.json'), 'utf8'));
    assert.ok(status);
    const logChannel = vscode.window.createOutputChannel('Sprint navigation test', { log: true });
    // The extension's own LiveSprint takes the folder path as VS Code gives it (on macOS /tmp is a link): so does this one.
    const live = new LiveSprint({ root: vscode.workspace.workspaceFolders![0].uri.fsPath, log: logChannel, isTrusted: () => true, notify: () => undefined, watch: false,
      status: async () => ({
        ...status, tasks: status.tasks.map((task) => task.id !== 'T01' ? task
          : { ...task, last_step: { tool: 'Shell', command: 'npm run check' } }),
      }),
    });
    try {
      await live.refresh();
      api.sprint.view.update(live, true);
      const { tree } = api.sprint.view;
      const visible = walk(tree.nodes).map(({ id }) => id);
      for (const type of ['check/0', 'commit', 'step']) assert.ok(visible.includes(`sprint/${SID}/task/T01/${type}`));
      for (const id of visible) {
        // The extension's own live sprint may redraw the shared view meanwhile: show this test's sprint again first.
        api.sprint.view.update(live, true);
        const current = walk(api.sprint.view.tree.nodes).find((entry) => entry.id === id);
        assert.ok(current, id);
        const { command } = api.sprint.view.tree.getTreeItem(current);
        assert.ok(command);
        const uri = await vscode.commands.executeCommand<vscode.Uri>(command.command, ...command.arguments ?? []);
        assert.equal(uri?.scheme, DETAILS_SCHEME, current.label);
        assert.doesNotMatch(uri.path, /\.jsonl$/i);
        if (current.sprintTarget?.task === 'T01') {
          const doc = await vscode.workspace.openTextDocument(uri);
          assert.match(doc.getText(), /Scaffold the extension/);
        }
      }
      const task = node('task/T01');
      assert.ok(task);
      const log = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.sprintLog', task);
      assert.equal(log?.scheme, DETAILS_SCHEME);
      assert.match((await vscode.workspace.openTextDocument(log)).getText(), /The run log is unavailable/);
    } finally {
      live.dispose();
      logChannel.dispose();
      api.sprint.view.update(api.sprint.live, true);
    }
  });

  it('test_s111_e1_diff_only_copies_the_command_and_stale_hold_opens_the_task', async function () {
    this.timeout(30000);
    const initial = readFileSync(ledger, 'utf8');
    const waiting = node('task/T02');
    assert.ok(waiting);
    assert.match(api.sprint.view.tree.getTreeItem(waiting).contextValue ?? '', /sprint-hold/);
    const base = 'a'.repeat(40);
    const lines = initial.trimEnd().split('\n').map((line) => {
      const entry = JSON.parse(line);
      return entry.kind === 'state' && entry.state === 'running' && entry.task === 'T01'
        ? JSON.stringify({ ...entry, base_commit: base }) : line;
    });
    try {
      writeFileSync(ledger, lines.join('\n') + '\n');
      await api.sprint.live?.refreshNow();
      const done = node('task/T01');
      assert.ok(done);
      assert.match(api.sprint.view.tree.getTreeItem(done).contextValue ?? '', /sprint-diff/);
      assert.doesNotMatch(api.sprint.view.tree.getTreeItem(done).contextValue ?? '', /sprint-hold/);
      const active = vscode.window.tabGroups.activeTabGroup.activeTab;
      assert.equal(await vscode.commands.executeCommand('bioSteward.row.sprintDiff', done), undefined);
      assert.equal(vscode.window.tabGroups.activeTabGroup.activeTab, active);
      assert.match(api.clipboard.text ?? '', new RegExp(`diff .* ${base} [a-f0-9]{40} --$`));
      writeFileSync(ledger, lines.join('\n') + '\n' + JSON.stringify({
        kind: 'order', task: 'T02', order: 'hold', time: '2026-11-26T20:23:00Z',
      }) + '\n');
      await api.sprint.live?.refreshNow();
      const stale = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.sprintHold', waiting);
      assert.equal(stale?.scheme, DETAILS_SCHEME);
    } finally {
      writeFileSync(ledger, initial);
      await api.sprint.live?.refreshNow();
    }
  });

  it('test_s111_e3_f18_offers_hold_only_on_a_ready_unheld_task', async function () {
    this.timeout(30_000);
    const original = readFileSync(ledger, 'utf8');
    const context = (id: string) => {
      const current = node(`task/${id}`);
      assert.ok(current);
      return api.sprint.view.tree.getTreeItem(current).contextValue ?? '';
    };
    assert.match(context('T02'), /(?:^| )sprint-hold(?: |$)/, 'waiting for an order');
    assert.doesNotMatch(context('T01'), /sprint-hold/, 'already finished');
    try {
      await vscode.commands.executeCommand('bioSteward.row.sprintHold', node('task/T02'));
      assert.match(api.clipboard.text ?? '', /sprint hold .* T02$/);
      const copied = api.clipboard.text;
      appendFileSync(ledger, `${recorded[6]}\n${recorded[7]}\n`);
      await until(() => node('task/T02')?.description?.startsWith('Running') === true, 'the task starts');
      assert.doesNotMatch(context('T02'), /sprint-hold/);
      appendFileSync(ledger, JSON.stringify({ kind: 'state', state: 'failed', task: 'T02', time: '2026-11-26T20:40:00Z' }) + '\n');
      await until(() => node('task/T02')?.description?.startsWith('Failed') === true, 'the task fails');
      assert.doesNotMatch(context('T02'), /sprint-hold/);
      await vscode.commands.executeCommand('bioSteward.row.sprintHold', node('task/T02'));
      assert.equal(api.clipboard.text, copied);
    } finally {
      writeFileSync(ledger, original);
      await api.sprint.live?.refreshNow();
    }
  });

  it('copies the order command for a waiting task, and never runs it', async () => {
    const copied = await vscode.commands.executeCommand<string>('bioSteward.sprint.copyOrderCommand', node('task/T02'));
    assert.equal(copied, `steward sprint go ${SID} T02`);
    assert.equal(api.clipboard.text, copied, 'what the extension copied, not the shared system clipboard');
  });

  it('tells when the watchdog stopped a task', async function () {
    this.timeout(20000);
    appendFileSync(ledger, `${recorded[6]}\n${recorded[7]}\n`);
    await until(() => (node('task/T02')?.description ?? '').startsWith('Running · '), 'T02 running');
    assert.match(api.work.tree.nodes.find(({ kind }) => kind === 'sprint')?.description ?? '', /1 of 12 done/);
    // Earlier tests rewrite and restore the ledger, which can add notices: count from here.
    const before = api.sprint.notices.length;
    appendFileSync(ledger, `${JSON.stringify({ branch: `sprint/${SID}/T02`, kind: 'state', note: 'steward run exited 124', state: 'failed', task: 'T02', time: '2026-11-26T20:40:00Z' })}\n`);
    await until(() => api.sprint.notices.length > before, 'the watchdog notification');
    assert.deepEqual(api.sprint.notices.slice(before).map((n) => [n.kind, n.task, n.level]), [['watchdog', 'T02', 'warning']]);
    assert.equal(node('task/T02/note')?.label, 'The task reached a run limit');
    assert.equal(node('task/T02/note')?.tooltip, 'steward run exited 124');
  });

  it('shows a broken ledger line as unreadable', async function () {
    this.timeout(20000);
    appendFileSync(ledger, 'not a ledger line\n');
    await until(() => node('unreadable') !== undefined, 'the unreadable line');
    assert.equal(node('unreadable')?.label, 'Sprint log unreadable from line 10');
    assert.match(api.sprint.view.tree.nodes[0]?.description ?? '', / · ledger incomplete$/);
  });

  it('reads at most once a second, however often the files change', async function () {
    this.timeout(20000);
    const live = api.sprint.live!;
    const start = Date.now();
    const reads = live.reads;
    for (let i = 0; i < 20; i++) {
      live.schedule();
      await new Promise((done) => setTimeout(done, 100));
    }
    await live.refresh();
    const elapsed = Date.now() - start;
    assert.ok(live.reads - reads <= Math.ceil(elapsed / 1000) + 1, `${live.reads - reads} reads in ${elapsed} ms`);
  });

  it('writes nothing: every view command and read leaves the workspace (and .git) unchanged', async function () {
    this.timeout(20000);
    await api.sprint.live!.refresh();
    const before = treeDigest(root);
    await vscode.commands.executeCommand('bioSteward.sprint.refresh');
    await vscode.commands.executeCommand('bioSteward.sprint.copyOrderCommand', node('task/T03'));
    await vscode.commands.executeCommand('bioSteward.sprint.show');
    api.sprint.live!.schedule();
    await api.sprint.live!.refresh();
    assert.deepEqual(treeDigest(root), before);
  });
});
