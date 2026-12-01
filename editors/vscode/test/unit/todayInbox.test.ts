import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { commands, installCliArgs, isAllowed, pullPeerArgs, upgradeCliArgs } from '../../src/cli/commands';
import { parseNext, parseTidy } from '../../src/model/full';
import { inboxEntries } from '../../src/model/inbox';
import { messageTarget, parseMessageStatus, peerSetting, replyOptions } from '../../src/model/messageWrites';
import { markNotificationsRead, parseNotifications, type ReadState } from '../../src/model/notifications';
import { handoffRows, tidyRows, todaySections, unreadRows } from '../../src/model/todaySections';
import { todayAction } from '../../src/model/todayActions';
import type { ProjectState } from '../../src/model/views';

const path = (name: string) => join(__dirname, '..', '..', '..', 'test', 'recorded', 'today', name);
const fixture = (name: string) => readFileSync(path(name), 'utf8');
const root = '/workspace';

describe('Today and the inbox with optional CLI fields', () => {
  const document = parseNotifications(fixture('notifications-v1.1.json'));
  const doc = parseNext(fixture('next-v1.1.json'));
  const tidy = parseTidy(fixture('tidy-v1.1.json'));
  assert.ok(document && doc && tidy);
  const input = { root, name: 'Project', trusted: true, state: { kind: 'ready', document },
    next: { kind: 'ready', doc } } as const;
  const read = (entries = inboxEntries([input], {})) => markNotificationsRead({}, entries.flatMap(({ root, readItems }) => readItems.map((item) => ({ root, item })))).state;

  it('uses optional reply choices and sends all grouped response IDs in newest-first order', () => {
    const entries = inboxEntries([input], {});
    const rows = unreadRows(entries, false, Date.parse(document.now));
    assert.deepEqual(rows[0].contexts, ['message-reply']);
    const [option] = replyOptions(document.items[0].reply_options);
    assert.deepEqual(messageTarget(entries[0])?.options, [option]);
    const group = rows.find(({ messageKeys }) => messageKeys?.length);
    assert.ok(group?.messageKeys);
    assert.deepEqual(group.contexts, ['message-noted']);
    const ids = group.messageKeys.map((key, index) => {
      const entry = entries.find((item) => item.key === key);
      assert.ok(entry);
      const message = messageTarget(entry);
      assert.ok(message);
      assert.equal(message.write, 'noted');
      assert.equal(entry.item.title, document.items[index + 1].title);
      return message.id;
    });
    const noted = commands.exchangeNoted(ids);
    assert.deepEqual(noted.args, ['exchange', 'state', ...ids, 'noted']);
    assert.equal(noted.confirmation, true);
    assert.equal(isAllowed(noted), true);
    const id = messageTarget(entries[0])!.id;
    assert.deepEqual(commands.exchangeRespond(id, option.state, '--yes').args, ['exchange', 'respond', id, 'verified', '--note=--yes']);
    assert.deepEqual(commands.exchangeRespond(id, option.state, '').args.at(-1), '--note=');
    assert.throws(() => commands.exchangeRespond(id, '--yes', ''));
    assert.throws(() => commands.exchangeRespond(id, 'superseded', ''));
    assert.throws(() => commands.exchangeRespond(id, option.state, 'first\nsecond'));
    assert.throws(() => commands.exchangeNoted([]));
    assert.throws(() => commands.exchangeNoted(['--yes']));
    assert.throws(() => commands.exchangePull('--fetch'));
    assert.deepEqual(replyOptions([{ ...option, state: '--yes' }, option, { ...option }]), []);
    const peer = messageTarget(entries[0])!.peer;
    assert.deepEqual(commands.exchangePull(peer).args, ['exchange', 'pull', peer]);
    assert.equal(peerSetting(`[exchange.peers]\n${peer} = { path = "../folder", ref = "main" }`, peer)?.local, true);
    assert.equal(peerSetting(`[exchange.peers]\n${peer} = "file:///example"`, peer)?.local, false);
    assert.equal(peerSetting(`[exchange.peers]\n${peer} = { url = "https://example.invalid/steward" }`, peer)?.local, false);
    assert.equal(peerSetting('[exchange.peers]', peer), undefined);
    assert.equal(parseMessageStatus(JSON.stringify({ schema: 'steward.exchange_status/0.1', items: [
      { id, kind: 'defect', place: 'inbox', state: 'acknowledged', reply_options: [option], future: true },
      { id: {}, kind: null, place: 'outbox', state: '(none)' },
    ] }))?.length, 1);
  });

  it('accepts canonical keys, falls back to kind and ID, and scopes identity to the project', () => {
    const entries = inboxEntries([input, { ...input, root: '/other' }], {});
    assert.equal(entries.length, 10);
    assert.equal(new Set(entries.map(({ key }) => key)).size, 10);
    const legacy = { ...document.items[0], item_key: undefined, action: undefined };
    const waiting = { ...doc.waiting_on_human[0], item_key: undefined, action: undefined, id: legacy.id.split(':')[1] };
    assert.equal(inboxEntries([{ ...input, state: { kind: 'ready', document: { ...document, items: [legacy] } },
      next: { kind: 'ready', doc: { ...doc, waiting_on_human: [waiting] } } }], {}).length, 1);
  });

  it('retains read status through time changes and returns an updated message to the inbox', () => {
    const initial = read();
    const replaceItems = (extra: Partial<typeof document.items[number]>, seen: ReadState) => inboxEntries([{
      ...input, state: { kind: 'ready', document: { ...document,
        items: document.items.map((item, index) => index === 0 ? { ...item, ...extra } : item) } },
    }], seen);
    assert.ok(replaceItems({ time: '2026-11-30T16:00:00Z' }, initial).every((entry) => entry.read));
    const edited = replaceItems({ excerpt: 'The result still opens at the wrong line.', time: '2026-11-30T16:00:00Z' }, initial);
    assert.equal(edited.filter((entry) => !entry.read).length, 1);
    assert.equal(edited[0].item.item_key, document.items[0].item_key);
    const onlyWaiting = inboxEntries([{ ...input, state: undefined }], initial);
    assert.ok(onlyWaiting.every((entry) => entry.read));
  });

  it('orders urgent entries first and newest first within urgency, with up to three rows plus See all', () => {
    const gate = { ...document.items[0], id: 'gate:default', item_key: 'gate:default', kind: 'gate',
      urgent: true, time: '2026-11-29T00:00:00Z', title: 'An earlier check failed' } as const;
    const entries = inboxEntries([{ ...input, state: { kind: 'ready', document: { ...document, items: [gate, ...document.items] } } }], {});
    const unread = unreadRows(entries, false, Date.parse(document.now));
    assert.equal(unread[0].label, 'A check that passed now has problems.');
    assert.match(unread[1].label, /reports a defect/);
    assert.equal(unread[2].label, '3 projects adopted 1.0.2');
    assert.equal(unread[3].label, 'Choose the paper outline.');
    const [section] = todaySections(undefined, [], unread, false, [], 0);
    assert.deepEqual(section.children, [...unread.slice(0, 3), {
      id: 'today/inbox/all', kind: 'today-see-all', label: 'See all…', command: 'todayList', code: 'inbox',
      accessibilityLabel: 'See all items in Needs you',
    }]);
    assert.deepEqual(todaySections(undefined, [], [], false, [], 0), []);
  });

  it('keeps one adoption group per repository, so one Record as noted never writes to two', () => {
    const entries = inboxEntries([input, { ...input, root: '/other', name: 'Other' }], {});
    const groups = unreadRows(entries, true, Date.parse(document.now)).filter((row) => /projects adopted/.test(row.label));
    assert.equal(groups.length, 2);
    assert.deepEqual(groups.map((row) => row.root).sort(), ['/other', root]);
    for (const group of groups) {
      assert.ok(group.messageKeys?.length);
      assert.ok(group.messageKeys.every((key) => entries.find((entry) => entry.key === key)?.root === group.root));
      assert.match(group.description ?? '', /^(Project|Other) · /);
    }
  });

  it('uses the last session summary and the CLI tidy reasons and destinations', () => {
    const state: ProjectState = { cli: { kind: 'detecting' }, trusted: true, run: 'none',
      next: { kind: 'ready', doc }, tidy: { kind: 'ready', doc: tidy } };
    const projects = [{ root, name: 'Project', state }];
    const [handoff] = handoffRows(projects);
    assert.equal(handoff.label, 'Last session 1 day ago.');
    assert.equal(handoff.description, 'Next, review the notes.');
    assert.equal(handoff.path, doc.resume?.path);
    const { rows, total } = tidyRows(projects);
    assert.equal(total, 2);
    assert.equal(rows[0].label, 'The handoff is 7 days old.');
    assert.equal(rows[0].path, doc.resume?.path);
    assert.equal(rows[1].command, 'pullMessages');
    const section = todaySections(undefined, [], [], false, rows, total)[0];
    assert.equal(section.children?.[0].expanded, undefined);
  });

  it('rejects unknown actions and unsafe arguments and chooses a host-specific install command', () => {
    for (const target of ['../outside.md', 'nest/../outside.md', '/absolute.md', '.git/config', 'C:/file']) {
      assert.equal(todayAction({ kind: 'open_file', target }), undefined);
    }
    assert.equal(todayAction({ kind: 'constructor', target: 'x' }), undefined);
    assert.equal(todayAction({ kind: 'pull_peer', target: '--fetch' }), undefined);
    assert.throws(() => pullPeerArgs('--fetch'));
    assert.deepEqual(installCliArgs('pip', 'win32'), ['py', '-m', 'pip', 'install', 'bio-steward']);
    assert.deepEqual(installCliArgs('pip', 'linux'), ['python3', '-m', 'pip', 'install', 'bio-steward']);
  });

  it('stages an upgrade, not an install, for a command-line tool that is too old', () => {
    assert.deepEqual(upgradeCliArgs('uv', 'darwin'), ['uv', 'tool', 'upgrade', 'bio-steward']);
    assert.deepEqual(upgradeCliArgs('pipx', 'linux'), ['pipx', 'upgrade', 'bio-steward']);
    assert.deepEqual(upgradeCliArgs('pip', 'win32'), ['py', '-m', 'pip', 'install', '--upgrade', 'bio-steward']);
  });
});
