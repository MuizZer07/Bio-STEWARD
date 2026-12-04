import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { pageLinks, VIEW_PAYLOAD_COMMAND } from '../../src/model/approvals';
import { parseNext } from '../../src/model/full';
import { inboxEntries } from '../../src/model/inbox';
import { parseNotifications } from '../../src/model/notifications';
import type { ViewNode } from '../../src/model/views';
import { DETAILS_SCHEME } from '../../src/ui/preview';
import { waitForDetection } from './detection';

async function until(condition: () => boolean, what: string, ms = 30000): Promise<void> {
  const end = Date.now() + ms;
  while (!condition()) {
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await new Promise((done) => setTimeout(done, 50));
  }
}

const example = process.env.BIO_STEWARD_TEST_EXAMPLE;
const fixture = (name: string) => readFileSync(join(__dirname, '..', '..', '..', 'test', 'recorded', 'today', name), 'utf8');

describe('Needs you and the status-bar bell', function () {
  this.timeout(90_000);
  let api: TestApi;

  before(async function () {
    if (example !== 'cockpit' && example !== 'multi-cockpit') this.skip();
    const extension = vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward');
    assert.ok(extension);
    api = await extension.activate();
    await waitForDetection(api);
  });

  beforeEach(async () => {
    await api.notifications.readStore.clear();
    api.notifications.bell.resetToasts();
    await vscode.commands.executeCommand('bioSteward.today.refresh');
  });

  afterEach(async () => {
    await vscode.workspace.getConfiguration('bioSteward').update('notifications.toasts', undefined, vscode.ConfigurationTarget.Global);
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
    await api.notifications.readStore.clear();
  });

  const inbox = () => {
    const section = api.today.tree.nodes.find((node) => node.label === 'Needs you');
    assert.ok(section?.children);
    return section.children;
  };

  function click<T>(row: ViewNode): Thenable<T> {
    const command = api.today.tree.getTreeItem(row).command;
    assert.ok(command, row.label);
    return vscode.commands.executeCommand<T>(command.command, ...command.arguments ?? []);
  }

  it('merges the 1.0 feeds and counts the same unread items in Today, the bell and the badge', () => {
    const pinnedDuplicates = api.notifications.bell.entriesOf(api.projects, true).filter((entry) =>
      entry.legacy?.kind === 'approval' || entry.legacy?.kind === 'exchange');
    assert.ok(pinnedDuplicates.length > 0);
    const rows = api.today.rows('inbox');
    assert.equal(rows.length, new Set(rows.map(({ id }) => id)).size);
    assert.equal(api.notifications.bell.view.unread, rows.length);
    assert.equal(api.today.tree.view?.badge?.value, rows.length);
    assert.ok(inbox().length <= 4);
    assert.equal(inbox().at(-1)?.label, 'See all…');
  });

  it('uses recorded 1.1 keys even when legacy identities differ and groups adoption responses', async () => {
    const document = parseNotifications(fixture('notifications-v1.1.json'));
    const doc = parseNext(fixture('next-v1.1.json'));
    assert.ok(document && doc);
    const { root, name } = api.project;
    const entries = inboxEntries([{ root, name, trusted: true, state: { kind: 'ready', document },
      next: { kind: 'ready', doc } }], {});
    assert.equal(entries.length, 5);
    assert.equal(entries.filter((entry) => entry.item.item_key === document.items[0].item_key).length, 1);
    api.today.update([api.project], true, entries);
    const group = inbox().find((node) => node.label === '3 projects adopted 1.0.2');
    assert.ok(group);
    assert.equal(inbox().find((node) => node.label.includes('reports a defect'))?.tooltip, document.items[0].excerpt);
    const list = await click<vscode.WebviewPanel>(group);
    assert.match(list.webview.html, /Messages about 1\.0\.2/);
    assert.equal((list.webview.html.match(/<li>/g) ?? []).length, 3);
    await vscode.commands.executeCommand('bioSteward.today.refresh');
  });

  it('opens the full list with See all and leaves read items there after marking all read and refreshing', async () => {
    const count = api.today.rows('inbox').length;
    assert.ok(count > 3, 'the workspace needs more than three items');
    const before = inbox();
    assert.equal(before.length, 4);
    const list = await click<vscode.WebviewPanel>(before[3]);
    assert.equal(list.title, 'Needs you');
    assert.equal(list.webview.options.enableScripts, false);
    assert.equal((list.webview.html.match(/<li>/g) ?? []).length, count);
    await vscode.commands.executeCommand('bioSteward.notifications.markAllRead');
    assert.deepEqual(inbox().map(({ label }) => label), ['See all…']);
    assert.equal(api.notifications.bell.text, undefined);
    assert.equal(api.today.tree.view?.badge, undefined);
    assert.equal((list.webview.html.match(/ · Read<\/span>|<span>Read<\/span>/g) ?? []).length, count);
    await vscode.commands.executeCommand('bioSteward.today.refresh');
    assert.equal(api.notifications.bell.view.unread, 0);
    const [read] = api.today.rows('inbox');
    assert.equal(read.kind, 'notification-read');
    await vscode.commands.executeCommand('bioSteward.notifications.markUnread', read);
    assert.equal(inbox()[0].notificationId, read.notificationId);
    await vscode.commands.executeCommand('bioSteward.notifications.markRead', inbox()[0]);
    assert.deepEqual(inbox().map(({ label }) => label), ['See all…']);
  });

  it('opens real records from both the native tree and the full list', async () => {
    const existing = new Set(vscode.workspace.textDocuments);
    const isApproval = (row: { root?: string; notificationId?: string }) =>
      api.notifications.bell.findEntry(api.projects, true, row)?.item.kind === 'approval';
    const expectedScheme = (row: ViewNode) => {
      const target = api.notifications.bell.findEntry(api.projects, true, row);
      return target?.sprintTarget || target?.milestoneId || target?.decision ? DETAILS_SCHEME : 'file';
    };
    const native = inbox().find((row) => row.command === 'openNotification' && !isApproval(row));
    assert.ok(native);
    const uri = await click<vscode.Uri>(native);
    assert.equal(uri.scheme, expectedScheme(native));
    assert.equal(api.today.rows('inbox').find((row) => row.id === native.id)?.kind, 'notification-read');
    const seeAll = inbox().at(-1);
    assert.ok(seeAll);
    const list = await click<vscode.WebviewPanel>(seeAll);
    assert.ok(list);
    for (const row of api.today.rows('inbox')) {
      if (isApproval(row)) continue; // An approval opens the Approvals view (tested below).
      const opened = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.today.openListRow', { list: 'inbox', id: row.id });
      assert.ok(opened, row.label);
      assert.equal(opened.scheme, expectedScheme(row));
    }
    assert.ok(vscode.workspace.textDocuments.every((doc) => existing.has(doc) || !doc.uri.path.endsWith('.jsonl')));
    assert.equal(await vscode.commands.executeCommand('bioSteward.today.openListRow', { list: 'inbox', id: 'unknown' }), undefined);
    const approval = api.today.rows('inbox').find(isApproval);
    assert.ok(approval);
    const entry = api.notifications.bell.findEntry(api.projects, true, approval);
    assert.ok(entry?.path);
    const nonce = /([0-9a-f]{32})\.txt$/.exec(entry.path)?.[1];
    assert.ok(nonce);
    const index = api.projects.findIndex(({ root }) => root === entry.root);
    await vscode.commands.executeCommand('bioSteward.approvals.refresh');
    await vscode.commands.executeCommand('bioSteward.today.openListRow', { list: 'inbox', id: approval.id });
    await until(() => api.approvals.view.visible === true, 'Approvals revealed');
    const first = () => {
      const card = api.approvals.view.html.split('<section>').at(1)?.split('</section>')[0] ?? '';
      const link = pageLinks(card).find((value) => value.startsWith(`command:${VIEW_PAYLOAD_COMMAND}?`));
      return link && JSON.parse(decodeURIComponent(link.split('?')[1])).slice(0, 2);
    };
    await until(() => JSON.stringify(first()) === JSON.stringify([nonce, index]), 'the selected request first');
    assert.deepEqual(first(), [nonce, index]);
  });

  it('test_s111_e3_f9_focuses_the_same_approval_from_today_list_toast_and_details', async () => {
    const entry = api.notifications.bell.entriesOf(api.projects, true).find(({ approvalNonce }) => approvalNonce);
    assert.ok(entry?.approvalNonce);
    const target = { root: entry.root, id: entry.item.id };
    const projectIndex = api.projects.findIndex(({ root }) => root === entry.root);
    const expected = [entry.approvalNonce, projectIndex];
    const capturedEditors = new Set(vscode.workspace.textDocuments);
    const focused = () => {
      const card = api.approvals.view.html.split('<section>').at(1)?.split('</section>')[0] ?? '';
      const link = pageLinks(card).find((value) => value.startsWith(`command:${VIEW_PAYLOAD_COMMAND}?`));
      return link && JSON.parse(decodeURIComponent(link.split('?')[1])).slice(0, 2);
    };
    const isRead = () => api.notifications.bell.findEntry(api.projects, true, target)?.read === true;
    const assertFocused = async () => {
      await until(() => api.approvals.view.visible && isRead(), 'the opened card is marked read');
      assert.deepEqual(focused(), expected);
      assert.ok(vscode.workspace.textDocuments.every((document) =>
        capturedEditors.has(document) || !document.uri.path.includes('/.steward/pending/')));
      await vscode.commands.executeCommand('bioSteward.today.focus');
    };

    await api.notifications.markAllRead();
    await api.notifications.markUnread(target);
    const native = inbox().find((row) => row.notificationId === entry.item.id);
    assert.ok(native);
    await click(native);
    await assertFocused();

    await api.notifications.markUnread(target);
    const inList = api.today.rows('inbox').find((row) => row.notificationId === entry.item.id);
    assert.ok(inList);
    await vscode.commands.executeCommand('bioSteward.today.openList', 'inbox');
    await vscode.commands.executeCommand('bioSteward.today.openListRow', { list: 'inbox', id: inList.id });
    await assertFocused();

    await api.notifications.markUnread(target);
    await api.notifications.openDetails(target);
    await assertFocused();

    await api.lastSeen.set(entry.root, new Date(Date.now() - 86_400_000).toISOString());
    try {
      api.notifications.bell.resetToasts();
      await api.notifications.markUnread(target);
      const toast = api.notifications.bell.shownToasts.find((shown) => shown.root === target.root && shown.id === target.id);
      assert.ok(toast);
      await api.notifications.bell.openToast(api.projects, true, toast);
      await assertFocused();
    } finally {
      await api.lastSeen.set(entry.root, undefined);
      await vscode.commands.executeCommand('notifications.clearAll');
    }
  });

  it('test_s111_e1_needs_you_and_notification_details_never_open_a_ledger', async () => {
    const rows = api.today.rows('inbox').filter((row) =>
      api.notifications.bell.findEntry(api.projects, true, row)?.sprintTarget);
    assert.ok(rows.length, 'the fixture contains waiting sprint tasks');
    for (const entry of api.notifications.bell.entriesOf(api.projects, true)) {
      if (!entry.sprintTarget) await api.notifications.markRead({ root: entry.root, id: entry.item.id });
    }
    const native = inbox().find((row) => rows.some(({ id }) => id === row.id));
    assert.ok(native, 'a sprint task is shown in the native Needs you section');
    const opened = await click<vscode.Uri>(native);
    assert.equal(opened?.scheme, DETAILS_SCHEME);
    assert.doesNotMatch(opened.path, /\.jsonl$/i);
    const list = await vscode.commands.executeCommand<vscode.WebviewPanel>('bioSteward.today.openList', 'inbox');
    assert.ok(list);
    for (const row of rows) {
      const uri = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.today.openListRow', { list: 'inbox', id: row.id });
      assert.ok(uri);
      assert.equal(uri.scheme, DETAILS_SCHEME);
      assert.doesNotMatch(uri.path, /\.jsonl$/i);
      const details = await api.notifications.openDetails(row);
      assert.equal(details?.scheme, DETAILS_SCHEME);
    }
  });

  it('test_s111_e2_opens_approval_history_and_launches_cleanup_only_on_request', async () => {
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
    const { createTerminal, showQuickPick } = vscode.window;
    const launches: vscode.TerminalOptions[] = [];
    const terminals: vscode.Terminal[] = [];
    const eligible = api.projects.filter((project) => api.sidebar.get(project.root)?.project && project.canPruneApprovals);
    assert.ok(eligible.length > 0, 'The pinned CLI supports cleanup');
    if (example === 'multi-cockpit') assert.ok(eligible.length > 1, 'The workspace exercises the project picker');
    const selected = eligible.at(-1)!;
    let choose = false;
    let history: vscode.WebviewPanel | undefined;
    Object.assign(vscode.window, {
      createTerminal(options: vscode.TerminalOptions): vscode.Terminal {
        launches.push(options);
        const output = new vscode.EventEmitter<string>();
        const terminal = createTerminal({
          name: options.name ?? 'Approval cleanup',
          pty: { onDidWrite: output.event, open() {}, close: () => output.dispose() },
        });
        terminals.push(terminal);
        return terminal;
      },
      async showQuickPick(items: readonly (vscode.QuickPickItem & { description?: string })[], options?: vscode.QuickPickOptions) {
        assert.match(options?.title ?? '', /Clean up approvals/);
        assert.equal(launches.length, 0, 'Selecting a project comes before opening the terminal');
        assert.deepEqual(items.map(({ description }) => description).sort(), eligible.map(({ root }) => root).sort());
        return choose ? items.find(({ description }) => description === selected.root) : undefined;
      },
    });
    try {
      assert.equal(vscode.window.tabGroups.activeTabGroup.activeTab, undefined);
      history = await vscode.commands.executeCommand<vscode.WebviewPanel>('bioSteward.approvals.history');
      assert.ok(history);
      await until(() => vscode.window.tabGroups.activeTabGroup.activeTab?.label === 'Approval History', 'Approval History to open');
      assert.equal(launches.length, 0, 'Opening history leaves the approval queue alone');
      if (eligible.length > 1) {
        assert.equal(await vscode.commands.executeCommand('bioSteward.approvals.prune'), undefined);
        assert.equal(launches.length, 0, 'Cancelling the project choice leaves cleanup unopened');
      }
      choose = true;
      assert.equal(await vscode.commands.executeCommand<vscode.Terminal>('bioSteward.approvals.prune'), terminals[0]);
      assert.equal(launches.length, 1);
      assert.equal(launches[0].cwd, selected.root);
      assert.equal(launches[0].shellPath, selected.cliPath);
      assert.deepEqual(launches[0].shellArgs, ['authorize', 'prune']);
    } finally {
      Object.assign(vscode.window, { createTerminal, showQuickPick });
      for (const terminal of terminals) terminal.dispose();
      history?.dispose();
      await vscode.commands.executeCommand('workbench.action.closeAllEditors');
    }
  });

  it('test_s111_e2_gates_cleanup_on_an_older_supported_cli', async () => {
    const config = vscode.workspace.getConfiguration('bioSteward');
    const original = config.inspect<string>('cliPath')?.globalValue;
    const pinned = api.project.cliPath;
    assert.ok(pinned);
    const contract = JSON.parse(execFileSync(pinned, ['interface', '--format', 'json'], { encoding: 'utf8' }));
    contract.tool_version = '1.0.0';
    const scratch = realpathSync(mkdtempSync(join(tmpdir(), 'steward-approval-host-')));
    const stub = join(scratch, 'steward-stub');
    const { createTerminal } = vscode.window;
    try {
      writeFileSync(stub, `#!/usr/bin/env node
const { spawnSync } = require('node:child_process');
const args = process.argv.slice(2);
if (args[0] === '--version') console.log('steward 1.0.0');
else if (args[0] === 'interface') console.log(${JSON.stringify(JSON.stringify(contract))});
else {
  const result = spawnSync(${JSON.stringify(pinned)}, args, { stdio: 'inherit' });
  process.exitCode = result.status ?? 1;
}
`, { mode: 0o700 });
      await config.update('cliPath', stub, vscode.ConfigurationTarget.Global);
      await until(() => api.projects.every(({ state, cliPath }) =>
        state.cli.kind === 'ready' && state.cli.version === '1.0.0' && cliPath === stub), 'the older supported CLI');
      assert.ok(api.projects.every((project) => !project.canPruneApprovals));
      Object.assign(vscode.window, {
        createTerminal: () => assert.fail('Cleanup must not open a terminal with the older CLI'),
      });
      assert.equal(await vscode.commands.executeCommand('bioSteward.approvals.prune'), undefined);
    } finally {
      Object.assign(vscode.window, { createTerminal });
      await config.update('cliPath', original, vscode.ConfigurationTarget.Global);
      await until(() => api.projects.every(({ state, cliPath }) =>
        state.cli.kind === 'ready' && cliPath === pinned), 'the restored pinned CLI');
      await waitForDetection(api);
      rmSync(scratch, { recursive: true, force: true });
    }
  });

  it('test_s111_e2_reveals_needs_you_from_the_bell_without_opening_an_editor_or_marking_read', async () => {
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
    assert.equal(vscode.window.tabGroups.activeTabGroup.activeTab, undefined);
    const count = api.notifications.bell.view.unread;
    await vscode.commands.executeCommand('bioSteward.notifications.openBell');
    assert.equal(api.today.tree.view?.visible, true);
    assert.equal(vscode.window.tabGroups.activeTabGroup.activeTab, undefined);
    assert.deepEqual(api.notifications.readStore.state, {});
    assert.equal(api.notifications.bell.view.unread, count);
  });

  it('toasts only for urgent items on a return visit and respects the setting', async () => {
    assert.equal(api.notifications.bell.shownToasts.length, 0);
    // A return visit to every project: rows that select their own project may have changed the active one.
    const roots = api.projects.map(({ root }) => root);
    for (const root of roots) await api.lastSeen.set(root, new Date(Date.now() - 86_400_000).toISOString());
    try {
      // Opening an approval elsewhere marks its notice read (F9): start this test from unread items.
      await api.notifications.readStore.clear();
      api.notifications.bell.resetToasts();
      await vscode.commands.executeCommand('bioSteward.today.refresh');
      const toasts = api.notifications.bell.shownToasts;
      assert.ok(toasts.length >= 1);
      assert.ok(toasts.every((toast) => ['approval', 'gate', 'task_failed'].includes(toast.kind)));
      await api.notifications.markAllRead();
      api.notifications.bell.resetToasts();
      await vscode.commands.executeCommand('bioSteward.today.refresh');
      assert.equal(api.notifications.bell.shownToasts.length, 0);
      await vscode.workspace.getConfiguration('bioSteward').update('notifications.toasts', false, vscode.ConfigurationTarget.Global);
      await api.notifications.readStore.clear();
      await vscode.commands.executeCommand('bioSteward.today.refresh');
      assert.ok(api.notifications.bell.view.unread >= 1);
      assert.equal(api.notifications.bell.shownToasts.length, 0);
    } finally {
      for (const root of roots) await api.lastSeen.set(root, undefined);
      await vscode.commands.executeCommand('notifications.clearAll');
    }
  });
});
