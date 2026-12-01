import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { cpSync, existsSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import type { ViewNode } from '../../src/model/views';
import type { MessagePrompts } from '../../src/ui/messageWrites';
import { waitForDetection } from './detection';

const fixture = join(__dirname, '..', '..', '..', 'test', 'recorded', 'today', 'notifications-v1.1.json');

describe('Today message writes', function () {
  this.timeout(120_000);
  let api: TestApi;
  let root: string;
  let cli: string;
  let peer: string;
  let peerRoot: string;
  let scratch: string;
  let configPath: string;
  let originalConfig: string;
  let localConfig: string;
  let originalCliSetting: string | undefined;
  let request: { id: string; title: string };
  let response: { id: string; title: string };
  let defect: { id: string; title: string };
  const reports: { message: string; problem?: boolean; reason?: string }[] = [];
  const modals: { question: string; detail: string; button: string }[] = [];
  const env = { ...process.env, STEWARD_NO_REGISTRY: '1' };
  const run = (cwd: string, ...args: string[]) => execFileSync(cli, args, { cwd, env, encoding: 'utf8' });
  const status = (cwd: string, kind: string, place: string) =>
    JSON.parse(run(cwd, 'exchange', 'status', '--format', 'json')).items.filter(
      (row: { kind: string; place: string }) => row.kind === kind && row.place === place);
  const refresh = () => vscode.commands.executeCommand('bioSteward.today.refresh');
  const projectConfig = () => vscode.workspace.getConfiguration('bioSteward');
  const prompts = (overrides: Partial<MessagePrompts> = {}) => api.setMessagePrompts({
    async pick() { throw new Error('unexpected picker'); },
    async note() { throw new Error('unexpected note prompt'); },
    async confirm(question, detail, button) {
      modals.push({ question, detail, button });
      return true;
    },
    report(message, problem, reason) { reports.push({ message, problem, reason }); },
    ...overrides,
  });

  before(async function () {
    if (process.env.BIO_STEWARD_TEST_EXAMPLE !== 'cockpit') this.skip();
    const extension = vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward');
    assert.ok(extension);
    api = await extension.activate();
    await waitForDetection(api);
    root = api.project.root;
    assert.ok(api.project.cliPath);
    cli = api.project.cliPath;
    originalCliSetting = projectConfig().inspect<string>('cliPath')?.globalValue;
    configPath = join(root, 'steward.toml');
    originalConfig = readFileSync(configPath, 'utf8');
    const peers = /^peers = \{(.*)\}$/m.exec(originalConfig)?.[1] ?? '';
    const checkout = [...peers.matchAll(/([A-Z]{2,6})\s*=\s*"(\.\.\/[^"]+)"/g)]
      .find(([, , path]) => existsSync(join(root, path)));
    const code = /^code = "([A-Z]{2,6})"$/m.exec(originalConfig);
    assert.ok(checkout && code);
    peer = checkout[1];
    // Resolved: on macOS the temporary folder is a symlink (/var is /private/var), and the CLI and the extension
    // report real paths.
    scratch = realpathSync(mkdtempSync(join(tmpdir(), 'steward-message-writes-')));
    peerRoot = join(scratch, basename(checkout[2]));
    cpSync(join(root, checkout[2]), peerRoot, { recursive: true });
    cpSync(join(root, 'exchange'), join(scratch, 'original-exchange'), { recursive: true });
    localConfig = originalConfig.replace(checkout[2], peerRoot);
    writeFileSync(configPath, localConfig);
    request = status(root, 'request', 'inbox')[0];
    const [question] = status(root, 'question', 'outbox');
    assert.ok(request && question);
    run(peerRoot, 'exchange', 'receive', join(root, 'exchange', 'outbox', question.id + '.md'));
    run(peerRoot, 'exchange', 'respond', question.id, 'verified', '--note=The example result was checked.');
    run(peerRoot, 'exchange', 'new', 'defect', '--to', code[1], '--title', 'The test example opens at the wrong line');
    [response] = status(peerRoot, 'response', 'responses');
    [defect] = status(peerRoot, 'defect', 'outbox');
    assert.ok(response && defect);
    // Hermetic git: a developer's global ignore file (one that hides *.md, say) must not keep the messages out.
    const gitEnv = { ...process.env, GIT_CONFIG_GLOBAL: '/dev/null', GIT_CONFIG_NOSYSTEM: '1' };
    execFileSync('git', ['add', 'exchange'], { cwd: peerRoot, env: gitEnv });
    execFileSync('git', ['-c', 'commit.gpgsign=false', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
      'commit', '-m', 'Seed messages for the Today write tests'], { cwd: peerRoot, env: gitEnv });
  });

  after(async function () {
    if (!scratch) return;
    api.setMessagePrompts();
    await projectConfig().update('cliPath', originalCliSetting, vscode.ConfigurationTarget.Global);
    writeFileSync(configPath, originalConfig);
    if (existsSync(join(scratch, 'original-exchange'))) {
      rmSync(join(root, 'exchange'), { force: true, recursive: true });
      cpSync(join(scratch, 'original-exchange'), join(root, 'exchange'), { recursive: true });
    }
    rmSync(scratch, { force: true, recursive: true });
    await vscode.commands.executeCommand('bioSteward.redetect');
    await waitForDetection(api);
    await api.notifications.readStore.clear();
    await refresh();
  });

  beforeEach(async () => {
    reports.length = 0;
    modals.length = 0;
    prompts();
    await api.notifications.readStore.clear();
    await refresh();
  });

  const rowFor = (id: string): ViewNode | undefined => api.today.rows('inbox')
    .find((row) => api.notifications.bell.findEntry(api.projects, true, row)?.path?.endsWith('/' + id + '.md'));
  const pull = () => api.today.tree.nodes.find((row) => row.label === 'Tidy up')?.children?.[0].children
    ?.find((row) => row.code === peer && row.command === 'pullMessages');

  it('rechecks a changed peer and pulls from a configured local folder after one confirmation', async () => {
    const target = pull();
    assert.ok(target);
    const command = api.today.tree.getTreeItem(target).command;
    assert.ok(command);
    prompts({
      async confirm() {
        writeFileSync(configPath, localConfig.replace(peerRoot, 'https://example.invalid/messages.git'));
        return true;
      },
    });
    const terminals = vscode.window.terminals.length;
    try {
      await vscode.commands.executeCommand(command.command, ...command.arguments ?? []);
      assert.match(reports.at(-1)?.message ?? '', /No pull was started/);
      assert.equal(vscode.window.terminals.length, terminals);
      assert.equal(existsSync(join(root, 'exchange', 'inbox', defect.id + '.md')), false);
    } finally {
      writeFileSync(configPath, localConfig);
    }

    prompts();
    await refresh();
    const current = pull();
    assert.ok(current);
    await vscode.commands.executeCommand('bioSteward.row.exchangePull', current);
    assert.deepEqual(modals.map(({ question, button }) => [question, button]), [[`Pull messages from ${peer}?`, 'Pull Messages']]);
    assert.match(modals[0].detail, /uncommitted changes/);
    assert.match(reports.at(-1)?.message ?? '', /2 new messages .* were added/);
    assert.equal(vscode.window.terminals.length, terminals);
    assert.ok(rowFor(defect.id));
    assert.ok(rowFor(response.id));
    assert.equal(pull(), undefined);
  });

  it('records a response as noted using the pinned tool and refreshes the inbox', async () => {
    const row = rowFor(response.id);
    assert.ok(row);
    assert.match(api.today.tree.getTreeItem(row).contextValue ?? '', /message-noted/);
    await vscode.commands.executeCommand('bioSteward.today.openList', 'inbox');
    await vscode.commands.executeCommand('bioSteward.today.openListRow', { list: 'inbox', id: row.id, action: 'noted' });
    assert.equal(modals.length, 1);
    assert.match(modals[0].detail, /uncommitted changes/);
    assert.match(reports.at(-1)?.message ?? '', /1 response was recorded as noted/);
    assert.equal(status(root, 'response', 'inbox').find(({ id }: { id: string }) => id === response.id).state, 'noted');
    assert.equal(rowFor(response.id), undefined);
  });

  it('opens a legacy message, then uses recorded reply choices and shows the real CLI refusal', async () => {
    const legacy = rowFor(request.id);
    assert.ok(legacy);
    assert.doesNotMatch(api.today.tree.getTreeItem(legacy).contextValue ?? '', /message-reply/);
    assert.match(legacy.tooltip ?? '', /1\.1 or later to reply from here/);
    await vscode.commands.executeCommand('bioSteward.today.openList', 'inbox');
    const opened = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.today.openListRow', { list: 'inbox', id: legacy.id });
    assert.equal(opened.scheme, 'file');
    await api.notifications.readStore.clear();

    // The pinned CLI performs the writes. The adapter adds only the optional 1.1 reply fields to its reads.
    const adapter = join(scratch, 'steward-with-reply-options');
    const calls = join(scratch, 'reply-calls.jsonl');
    writeFileSync(adapter, `#!/usr/bin/env node
const { spawnSync } = require('node:child_process');
const { appendFileSync, readFileSync } = require('node:fs');
const args = process.argv.slice(2);
const command = args.slice(0, args[0] === 'exchange' ? 2 : 1).join(' ');
const id = ${JSON.stringify(request.id)};
if (command === 'exchange respond') appendFileSync(${JSON.stringify(calls)}, JSON.stringify(args) + '\\n');
const result = spawnSync(${JSON.stringify(cli)}, args, { encoding: 'utf8' });
process.stderr.write(result.stderr || '');
if (result.status === 0 && ['next', 'notifications', 'exchange status'].includes(command) && args.includes('json')) {
  const doc = JSON.parse(result.stdout);
  const option = JSON.parse(readFileSync(${JSON.stringify(fixture)}, 'utf8')).items[0].reply_options;
  for (const item of doc.items || doc.waiting_on_human || []) {
    if ((item.id === id || item.id === 'exchange:' + id) &&
      (command !== 'exchange status' || item.place === 'inbox' && item.state === 'acknowledged')) item.reply_options = option;
  }
  process.stdout.write(JSON.stringify(doc));
} else process.stdout.write(result.stdout || '');
process.exit(result.status ?? 1);
`, { mode: 0o755 });
    await projectConfig().update('cliPath', adapter, vscode.ConfigurationTarget.Global);
    await vscode.commands.executeCommand('bioSteward.redetect');
    await waitForDetection(api);
    assert.equal(api.project.cliPath, adapter);
    await refresh();

    const write = async (note: string) => {
      prompts({
        async pick(options) {
          assert.deepEqual(options, JSON.parse(readFileSync(fixture, 'utf8')).items[0].reply_options);
          return options[0];
        },
        async note(option, validate) {
          assert.equal(option.hint, 'Write a note about the decision.');
          assert.match(validate('  ') ?? '', /Write a note/);
          assert.equal(validate(note), undefined);
          return note;
        },
      });
      await vscode.commands.executeCommand('bioSteward.today.openList', 'inbox');
      const row = rowFor(request.id);
      assert.ok(row);
      assert.match(api.today.tree.getTreeItem(row).contextValue ?? '', /message-reply/);
      await vscode.commands.executeCommand('bioSteward.today.openListRow', { list: 'inbox', id: row.id, action: 'reply' });
    };

    const responses = () => readdirSync(join(root, 'exchange', 'responses'));
    const before = responses();
    // A URL peer with no recorded IDs makes the pinned CLI refuse to issue a response number.
    writeFileSync(configPath, localConfig.replace(peerRoot, 'https://example.invalid/messages.git'));
    try {
      await write('The example result was checked.');
      assert.match(reports.at(-1)?.message ?? '', /No reply was recorded/);
      assert.match(reports.at(-1)?.reason ?? '', /URL peer with no recorded IDs/);
      assert.deepEqual(responses(), before);
      assert.ok(rowFor(request.id));
    } finally {
      writeFileSync(configPath, localConfig);
    }

    const note = '--yes is just text in this note.';
    await write(note);
    assert.equal(modals.length, 2);
    assert.ok(modals.every(({ question, detail }) => question.includes(peer) && question.includes('Verified') &&
      detail.includes('uncommitted changes')));
    assert.match(reports.at(-1)?.message ?? '', /was written to this repository/);
    const [written] = responses().filter((file) => !before.includes(file));
    assert.ok(written);
    assert.match(readFileSync(join(root, 'exchange', 'responses', written), 'utf8'), /--yes is just text in this note\./);
    assert.equal(status(root, 'request', 'inbox').find(({ id }: { id: string }) => id === request.id).state, 'verified');
    assert.equal(rowFor(request.id), undefined);
    const argv = readFileSync(calls, 'utf8').trim().split('\n').map((line) => JSON.parse(line) as string[]);
    assert.equal(argv.length, 2);
    assert.deepEqual(argv[1].slice(-3), [request.id, 'verified', '--note=' + note]);
    assert.ok(argv.every((args) => !args.includes('--yes')));
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
  });
});
