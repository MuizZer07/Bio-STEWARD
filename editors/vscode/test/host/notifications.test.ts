import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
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
    const native = inbox().find((row) => row.command === 'openNotification' && !isApproval(row));
    assert.ok(native);
    const uri = await click<vscode.Uri>(native);
    assert.equal(uri.scheme, 'file');
    assert.equal(api.today.rows('inbox').find((row) => row.id === native.id)?.kind, 'notification-read');
    const seeAll = inbox().at(-1);
    assert.ok(seeAll);
    const list = await click<vscode.WebviewPanel>(seeAll);
    assert.ok(list);
    for (const row of api.today.rows('inbox')) {
      if (isApproval(row)) continue; // An approval opens the Approvals view (tested below).
      const opened = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.today.openListRow', { list: 'inbox', id: row.id });
      assert.ok(opened, row.label);
      assert.equal(opened.scheme, 'file');
    }
    assert.ok(vscode.workspace.textDocuments.every((doc) => existing.has(doc) || doc.uri.scheme !== DETAILS_SCHEME));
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

  it('opens approval history only by choice and gates cleanup on the detected CLI', async () => {
    const before = vscode.window.terminals.length;
    assert.equal(await vscode.commands.executeCommand('bioSteward.approvals.prune'), undefined);
    assert.equal(vscode.window.terminals.length, before);
    await vscode.commands.executeCommand('bioSteward.approvals.history');
    assert.equal(vscode.window.tabGroups.activeTabGroup.activeTab?.label, 'Approval History');
  });

  it('reveals Needs you from the bell without opening an editor or marking anything read', async () => {
    const editor = vscode.window.tabGroups.activeTabGroup.activeTab;
    const count = api.notifications.bell.view.unread;
    await vscode.commands.executeCommand('bioSteward.notifications.openBell');
    assert.equal(api.today.tree.view?.visible, true);
    assert.equal(vscode.window.tabGroups.activeTabGroup.activeTab, editor);
    assert.deepEqual(api.notifications.readStore.state, {});
    assert.equal(api.notifications.bell.view.unread, count);
  });

  it('toasts only for urgent items on a return visit and respects the setting', async () => {
    assert.equal(api.notifications.bell.shownToasts.length, 0);
    const root = api.project.root;
    await api.lastSeen.set(root, new Date(Date.now() - 86_400_000).toISOString());
    try {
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
      await api.lastSeen.set(root, undefined);
      await vscode.commands.executeCommand('notifications.clearAll');
    }
  });
});
