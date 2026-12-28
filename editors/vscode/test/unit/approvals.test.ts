import { strict as assert } from 'node:assert';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, renameSync, rmSync, statSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { commands, isAllowed, type Invocation } from '../../src/cli/commands';
import { boundSigningArgs, boundSigningCommand, expectedCliSignArgv, matchesCliSignCommand, signingEnvironment } from '../../src/cli/signing';
import {
  APPROVAL_DETAILS_COMMAND, approvalsHtml, bindJsonCard, pageLinks, SIGN_COMMAND, signDialog, VIEW_PAYLOAD_COMMAND,
} from '../../src/model/approvals';
import { hasActionableApprovals } from '../../src/model/cockpit';
import { parsePending, type PendingDocument, type PendingItem } from '../../src/model/full';
import { PAYLOAD_LIMIT_BYTES, pendingNames, readPendingPayload } from '../../src/pendingPayload';

// P5 Approvals as cards (task U04b, design v0.8): the text of `steward authorize pending --all-projects` of CLI
// 0.20.6 (the U01 corpus), one card per payload line, the payload read from `.steward/pending/<nonce>.txt`, and the
// signing command ✍ Sign runs in a terminal after the modal.

const extensionRoot = join(__dirname, '..', '..', '..');
// The CLI's flag that skips its question, assembled so this file is not itself a match for the source scan below.
const SKIP_FLAG = ['-', '-', 'y', 'e', 's'].join('');
const FULL = 'd3e83e998137' + 'a'.repeat(20);

// A payload in the format CLI 0.20.6 `authorize.prepare` writes.
function payloadText(nonce: string, summary = 'Spend for the model comparison', action = 'spend'): string {
  return ['steward-authorization/1', `repo_id: ${'0'.repeat(8)}-0000-4000-8000-${'0'.repeat(12)}`, `action: ${action}`,
    'object: models/compare', 'scope: run=compare', 'budget: 10 USD', 'expires: 2099-01-01T00:00:00Z',
    `baseline: ${'1'.repeat(40)}`, `nonce: ${nonce}`, 'summary: |', ...summary.split('\n').map((l) => `  ${l}`), ''].join('\n');
}

function files(dir: string, ext: RegExp): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path, ext) : ext.test(name) ? [path] : [];
  });
}

describe('Approvals (U04b, cards)', () => {
  it('opens the sidebar only for CLI items waiting for review or with an unverified signature', () => {
    const path = join(extensionRoot, 'test', 'recorded', 'approvals', 'unverified.json');
    const queue = parsePending(readFileSync(path, 'utf8'));
    assert.ok(queue);
    assert.equal(hasActionableApprovals(undefined), false);
    assert.equal(hasActionableApprovals({ kind: 'loading' }), false);
    assert.equal(hasActionableApprovals({ kind: 'ready', doc: queue }), true);
    const withState = (state: string) => ({
      ...queue, items: [{ ...queue.items[0], state }], waiting: state === 'waiting' ? 1 : 0,
    });
    assert.equal(hasActionableApprovals({ kind: 'ready', doc: withState('waiting') }), true);
    for (const state of ['signed', 'expired']) {
      assert.equal(hasActionableApprovals({ kind: 'ready', doc: withState(state) }), false, state);
    }
  });

  describe('the payload read (.steward/pending/<nonce>.txt)', () => {
    let root: string;
    const pending = () => join(root, '.steward', 'pending');
    beforeEach(() => {
      root = mkdtempSync(join(tmpdir(), 'bsw-pending-'));
      mkdirSync(pending(), { recursive: true });
    });
    afterEach(() => rmSync(root, { recursive: true, force: true }));

    it('reads the file the prefix names, unchanged, with its SHA-256', async () => {
      const hostile = 'action = spend\nsummary = <script>alert(1)</script>\u001b[2J\u0007 ‮ done\n';
      writeFileSync(join(pending(), `${FULL}.txt`), hostile);
      const read = await readPendingPayload(root, 'd3e83e998137');
      assert.equal(read.kind, 'read');
      if (read.kind !== 'read') return;
      assert.equal(read.text, hostile);
      assert.equal(read.nonce, FULL);
      assert.equal(read.sha256, createHash('sha256').update(hostile).digest('hex'));
      assert.equal((await readPendingPayload(root, FULL)).kind, 'read', 'the full nonce names it too');
      assert.equal((await readPendingPayload(root, 'd3e83e998137' + 'b'.repeat(20))).kind, 'unreadable', 'another nonce of that prefix');
    });

    it('refuses a link, a large file, non-UTF-8 text, an ambiguous or malformed prefix, and a linked queue folder', async () => {
      const outside = mkdtempSync(join(tmpdir(), 'bsw-outside-'));
      try {
        writeFileSync(join(outside, 'secret.txt'), 'secret');
        symlinkSync(join(outside, 'secret.txt'), join(pending(), `${FULL}.txt`));
        assert.match(JSON.stringify(await readPendingPayload(root, 'd3e83e998137')), /without following a link/);
        rmSync(join(pending(), `${FULL}.txt`));
        writeFileSync(join(pending(), `${FULL}.txt`), Buffer.alloc(PAYLOAD_LIMIT_BYTES + 1, 0x61));
        assert.match(JSON.stringify(await readPendingPayload(root, 'd3e83e998137')), /larger than/);
        writeFileSync(join(pending(), `${FULL}.txt`), Buffer.from([0xff, 0xfe, 0x00]));
        assert.match(JSON.stringify(await readPendingPayload(root, 'd3e83e998137')), /not UTF-8/);
        writeFileSync(join(pending(), `d3e83e998137${'c'.repeat(20)}.txt`), 'other');
        assert.match(JSON.stringify(await readPendingPayload(root, 'd3e83e998137')), /not in this project/);
        for (const bad of ['d3e83e99813', '../../secret', 'D3E83E998137']) {
          assert.match(JSON.stringify(await readPendingPayload(root, bad)), /not named by a nonce/, bad);
        }
        rmSync(join(root, '.steward'), { recursive: true });
        mkdirSync(join(outside, 'pending'));
        writeFileSync(join(outside, 'pending', `${FULL}.txt`), 'x');
        symlinkSync(outside, join(root, '.steward'));
        assert.match(JSON.stringify(await readPendingPayload(root, 'd3e83e998137')), /link or not a folder/);
        assert.ok(!(await pendingNames(root) instanceof Map));
      } finally {
        rmSync(outside, { recursive: true, force: true });
      }
    });
  });

  describe('the payload read keeps its boundary across the open (U09)', () => {
    let root: string;
    let outside: string;
    const steward = () => join(root, '.steward');
    beforeEach(() => {
      root = mkdtempSync(join(tmpdir(), 'bsw-race-'));
      outside = mkdtempSync(join(tmpdir(), 'bsw-race-outside-'));
      mkdirSync(join(steward(), 'pending'), { recursive: true });
      writeFileSync(join(steward(), 'pending', `${FULL}.txt`), 'inside');
      mkdirSync(join(outside, 'pending'));
      writeFileSync(join(outside, 'pending', `${FULL}.txt`), 'outside');
    });
    afterEach(() => {
      rmSync(root, { recursive: true, force: true });
      rmSync(outside, { recursive: true, force: true });
    });
    // `.steward` replaced by a link to another folder after the folder checks, so the open goes through the link.
    const swap = () => {
      renameSync(steward(), join(root, '.steward-real'));
      symlinkSync(outside, steward());
    };
    const back = () => {
      unlinkSync(steward());
      renameSync(join(root, '.steward-real'), steward());
    };

    it('refuses an ancestor replaced by a link between the checks and the open', async () => {
      const read = await readPendingPayload(root, FULL, { beforeOpen: swap });
      assert.deepEqual(read, { kind: 'unreadable', reason: 'changed, or was reached through a link, while it was read' });
    });

    it('refuses it also when the link is put back to the real folder before the checks after the read', async () => {
      const read = await readPendingPayload(root, FULL, { beforeOpen: swap, afterOpen: back });
      assert.deepEqual(read, { kind: 'unreadable', reason: 'changed, or was reached through a link, while it was read' });
      const plain = await readPendingPayload(root, FULL);
      assert.equal(plain.kind === 'read' && plain.text, 'inside', 'without a swap, the file inside is read');
    });
  });

  describe('the signing command', () => {
    it('runs with the extension host\'s environment only, without VS Code\'s internal variables', () => {
      const env = signingEnvironment({ PATH: '/usr/bin', HOME: '/var/empty', SSH_AUTH_SOCK: '/tmp/agent', VSCODE_IPC_HOOK: 'x',
        ELECTRON_RUN_AS_NODE: '1', 'BAD\nKEY': 'x', NUL: 'a\0b', EMPTY: undefined });
      assert.deepEqual(env, { PATH: '/usr/bin', HOME: '/var/empty', SSH_AUTH_SOCK: '/tmp/agent', TERM: 'xterm-256color' });
      assert.ok(Object.isFrozen(env));
    });

    it('is never an allow-listed invocation: the runner refuses it, and the builders only read the queue', () => {
      const pendingRead = commands.authorizePendingJson();
      assert.deepEqual(pendingRead.args, ['authorize', 'pending', '--all-projects', '--format', 'json']);
      assert.ok(isAllowed(pendingRead));
      for (const args of [['authorize', 'sign-pending'], ['authorize', 'sign-pending', '--all-projects'], ['authorize', 'sign', FULL]]) {
        const forged: Invocation = { args, repoIndex: 2, paths: [], confirmation: true };
        assert.equal(isAllowed(forged), false, args.join(' '));
      }
      for (const builder of Object.values(commands) as ((...a: never[]) => Invocation)[]) {
        let built: Invocation | undefined;
        try {
          built = builder();
        } catch {
          continue;
        }
        if (built?.args?.[0] === 'authorize') assert.deepEqual(built.args.slice(0, 2), ['authorize', 'pending']);
      }
    });

    it('signing keeps its single terminal path and staged commands wait for Enter', () => {
      const sources = files(join(extensionRoot, 'src'), /\.ts$/);
      const bundle = join(extensionRoot, 'dist', 'extension.js');
      assert.ok(sources.length > 20);
      for (const file of [...sources, ...(existsSync(bundle) ? [bundle] : [])]) {
        assert.equal(readFileSync(file, 'utf8').includes(SKIP_FLAG), false, file);
      }
      const rel = (file: string) => file.slice(extensionRoot.length);
      const holding = (pattern: RegExp) => sources.filter((file) => pattern.test(readFileSync(file, 'utf8'))).map(rel).sort();
      assert.deepEqual(holding(/\.sendText\(/), ['/src/extension.ts', '/src/ui/today.ts']);
      const staged = (file: string) => readFileSync(join(extensionRoot, 'src', file), 'utf8').split('\n')
        .filter((line) => line.includes('.sendText(')).map((line) => line.trim());
      assert.deepEqual(staged('extension.ts'), ["terminal.sendText(['steward', ...sessionCloseArgs()].join(' '), false);"]);
      assert.deepEqual(staged('ui/today.ts'), [
        "terminal.sendText((update ? upgradeCliArgs : installCliArgs)(installer.tool, process.platform).join(' '), false);",
        "terminal.sendText(['steward', ...pullPeerArgs(peer)].join(' '), false);",
        "terminal.sendText(['steward', ...args].join(' '), false);", // 1.4.0 (D1): runs approve, or run --queue
        "terminal.sendText(['steward', ...args].join(' '), false);", // 1.7.0 (E): compute stop or resume, from machineArgs
      ]);
      assert.deepEqual(holding(/createTerminal\(/), ['/src/extension.ts', '/src/ui/approvals.ts', '/src/ui/today.ts', '/src/ui/upgrade.ts']);
      assert.deepEqual(holding(/boundSigningCommand\(/), ['/src/cli/signing.ts', '/src/ui/approvals.ts']);
      assert.deepEqual(holding(/--expect-sha256/), ['/src/cli/signing.ts', '/src/model/approvals.ts']);
      assert.deepEqual(holding(/shellPath/), ['/src/ui/approvals.ts', '/src/ui/upgrade.ts']);
      // Only the signing module, and the panel's words about it, name the signing command; the allow-list does not.
    });
  });

  describe('JSON-bound ✍ Sign (V03, CLI 0.24.0+)', () => {
    const body = payloadText(FULL);
    const sha = createHash('sha256').update(body).digest('hex');
    const argv = ['steward', 'authorize', 'sign', FULL, '--expect-sha256', sha];
    const cmd = argv.join(' ');
    const item = (extra: Partial<PendingItem> = {}): PendingItem => ({
      nonce: FULL,
      payload_sha256: sha,
      repo_id: `${'0'.repeat(8)}-0000-4000-8000-${'0'.repeat(12)}`,
      project: 'GEO',
      peer: null,
      requester: null,
      action: 'spend',
      object: 'models/compare',
      scope: 'run=compare',
      budget: '10 USD',
      expires: '2099-01-01T00:00:00Z',
      baseline: '1'.repeat(40),
      state: 'waiting',
      summary: 'Spend for the model comparison',
      tag: `steward/auth/${FULL}`,
      path: `.steward/pending/${FULL}.txt`,
      sign_argv: argv,
      sign_command: cmd,
      ...extra,
    });
    const doc = (items: PendingItem[] = [item()]): PendingDocument => ({
      schema: 'steward.authorize_pending/0.1',
      items,
      waiting: items.filter((i) => i.state === 'waiting').length,
      skipped: [],
    });

    it('renders queue items and their bound actions with a locked-down webview', () => {
      const summary = '<script>alert(1)</script>';
      const html = approvalsHtml({ kind: 'ready', blocks: [{
        root: '/project', name: 'Example', index: 0, approvals: { kind: 'ready', doc: doc([item({ summary })]) },
        payloads: new Map([[FULL, { kind: 'read', nonce: FULL, sha256: sha, binding: bindJsonCard(doc(), item().project, FULL, sha, body) }]]),
      }] }, 2);
      assert.match(html, /default-src 'none'/);
      assert.ok(html.includes('&lt;script&gt;'));
      assert.ok(!html.includes(summary));
      for (const command of [APPROVAL_DETAILS_COMMAND, VIEW_PAYLOAD_COMMAND, SIGN_COMMAND]) {
        assert.ok(pageLinks(html).some((link) => link.startsWith(`command:${command}?`)));
      }
      assert.ok(html.includes(sha));
      assert.ok(html.includes('1 needs action'));
    });

    it('test_stw067_a7_shows_cli_unverified_reason_and_action_count_without_sign', () => {
      const path = join(extensionRoot, 'test', 'recorded', 'approvals', 'unverified.json');
      const queue = parsePending(readFileSync(path, 'utf8'));
      assert.ok(queue);
      assert.equal(queue.items[0].state, 'unverified');
      const nonce = queue.items[0].nonce;
      const payload = payloadText(nonce);
      const hash = createHash('sha256').update(payload).digest('hex');
      const binding = bindJsonCard(queue, queue.items[0].project, nonce, hash, payload);
      assert.deepEqual(binding, { kind: 'display-only', reason: 'the queue item is unverified, not waiting',
        explanation: 'the approval is no longer waiting for a signature' });
      const html = approvalsHtml({ kind: 'ready', blocks: [{
        root: '/project', name: 'Example', index: 0, approvals: { kind: 'ready', doc: queue },
        payloads: new Map([[nonce, { kind: 'read', nonce, sha256: hash, binding }]]),
      }] }, 2);
      assert.match(html, /The signature on this approval could not be verified\. The tag has no signature\./);
      assert.match(html, /1 needs action/);
      assert.ok(pageLinks(html).some((link) => link.startsWith(`command:${VIEW_PAYLOAD_COMMAND}?`)));
      assert.ok(pageLinks(html).every((link) => !link.startsWith(`command:${SIGN_COMMAND}?`)));
    });

    it('builds the hash-bound authorize sign command without a shell or skip flag, and validates the CLI command', () => {
      assert.deepEqual(expectedCliSignArgv(FULL, sha), argv);
      assert.deepEqual(boundSigningArgs(FULL, sha, '/w/geo'), ['authorize', 'sign', FULL, '--expect-sha256', sha, '--repo', '/w/geo']);
      assert.deepEqual(boundSigningCommand('/opt/bin/steward', FULL, sha, '/w/geo'), {
        program: '/opt/bin/steward',
        args: ['authorize', 'sign', FULL, '--expect-sha256', sha, '--repo', '/w/geo'],
        line: `/opt/bin/steward authorize sign ${FULL} --expect-sha256 ${sha} --repo /w/geo`,
        cliCommand: cmd,
      });
      assert.equal(matchesCliSignCommand(argv, cmd, FULL, sha), true);
      assert.equal(matchesCliSignCommand([...argv, SKIP_FLAG], `${cmd} ${SKIP_FLAG}`, FULL, sha), false);
      assert.equal(matchesCliSignCommand([...argv, '--repo', '/w/other'], `${cmd} --repo /w/other`, FULL, sha), false);
      assert.equal(matchesCliSignCommand(['steward', 'authorize', 'sign', FULL, '--expect-sha256', '0'.repeat(64)],
        `steward authorize sign ${FULL} --expect-sha256 ${'0'.repeat(64)}`, FULL, sha), false);
      assert.equal(matchesCliSignCommand(argv, 'steward authorize sign other', FULL, sha), false);
      assert.equal(matchesCliSignCommand(null, null, FULL, sha), false);
      for (const bad of ['short', FULL.toUpperCase(), `${FULL}0`]) {
        assert.throws(() => boundSigningCommand('/opt/bin/steward', bad, sha, '/w/geo'), /Invalid nonce/);
      }
      for (const bad of ['short', 'f'.repeat(63), 'g'.repeat(64)]) {
        assert.throws(() => boundSigningCommand('/opt/bin/steward', FULL, bad, '/w/geo'), /Invalid SHA-256/);
      }
    });

    it('binds when the JSON item, full nonce, SHA-256, bytes and CLI sign command all agree, even with a peer prefix collision', () => {
      const peerSamePrefix = item({
        nonce: 'd3e83e998137' + 'b'.repeat(20),
        project: 'PEER',
        peer: 'PEER',
      });
      const result = bindJsonCard(doc([item(), peerSamePrefix]), 'GEO', FULL, sha, body);
      assert.equal(result.kind, 'bound');
      if (result.kind === 'bound') {
        assert.equal(result.item.nonce, FULL);
        assert.deepEqual(result.signArgv, argv);
        assert.equal(result.signCommand, cmd);
        assert.equal(result.fields.action, 'spend');
      } else {
        assert.fail('expected json binding');
      }
    });

    it('fails closed on every U09 violation or tampered sign command', () => {
      const multiline = payloadText(FULL, 'Short\nSecond line');
      const multilineSha = createHash('sha256').update(multiline).digest('hex');
      const multilineArgv = ['steward', 'authorize', 'sign', FULL, '--expect-sha256', multilineSha];
      const ctrl = payloadText(FULL, 'a\u001b[2Jb');
      const ctrlSha = createHash('sha256').update(ctrl).digest('hex');
      const ctrlArgv = ['steward', 'authorize', 'sign', FULL, '--expect-sha256', ctrlSha];
      const cases: [PendingDocument | undefined, string | undefined, string, string, string, RegExp][] = [
        [undefined, 'GEO', FULL, sha, body, /no fresh/],
        [doc(), undefined, FULL, sha, body, /queue code/],
        [doc([item(), item()]), 'GEO', FULL, sha, body, /in 2 queue items/],
        [doc([item({ nonce: 'a'.repeat(32) })]), 'GEO', FULL, sha, body, /is not in the queue/],
        [doc([item({ peer: 'PEER', project: 'PEER' })]), 'GEO', FULL, sha, body, /not this project's GEO/],
        [doc([item({ path: '.steward/pending/other.txt' })]), 'GEO', FULL, sha, body, /path does not match/],
        [doc([item({ payload_sha256: '0'.repeat(64) })]), 'GEO', FULL, sha, body, /SHA-256 does not match/],
        [doc(), 'GEO', FULL, sha, payloadText(FULL, 'Changed summary'), /does not describe the payload/],
        [doc([item({ state: 'expired', sign_argv: null, sign_command: null })]), 'GEO', FULL, sha, body, /is expired, not waiting/],
        [doc([item({ state: 'foreign', sign_argv: null, sign_command: null })]), 'GEO', FULL, sha, body, /is foreign, not waiting/],
        [doc([item({ sign_argv: [...argv, SKIP_FLAG], sign_command: `${cmd} ${SKIP_FLAG}` })]), 'GEO', FULL, sha, body, /CLI sign command does not match/],
        [doc([item({ sign_argv: null, sign_command: null })]), 'GEO', FULL, sha, body, /CLI sign command does not match/],
        [doc([item({ summary: 'Short\nSecond line', payload_sha256: multilineSha, sign_argv: multilineArgv, sign_command: multilineArgv.join(' ') })]),
          'GEO', FULL, multilineSha, multiline, /spans lines or holds control characters/],
        [doc([item({ summary: 'a\u001b[2Jb', payload_sha256: ctrlSha, sign_argv: ctrlArgv, sign_command: ctrlArgv.join(' ') })]),
          'GEO', FULL, ctrlSha, ctrl, /spans lines or holds control characters/],
      ];
      for (const [pendingDoc, code, nonce, digest, rawBody, pattern] of cases) {
        const result = bindJsonCard(pendingDoc, code, nonce, digest, rawBody);
        assert.equal(result.kind, 'display-only', String(pattern));
        if (result.kind === 'display-only') assert.match(result.reason, pattern);
      }
    });

    it('words the modal for JSON-bound single-card signing with full nonce, --expect-sha256 and no skip flag', () => {
      const command = boundSigningCommand('/opt/bin/steward', FULL, sha, '/w/geo');
      const dialog = signDialog({
        project: 'geo', action: 'spend', summary: 'Spend for the model comparison',
        expires: '2099-01-01T00:00:00Z', nonce: FULL, sha256: sha, line: command.line, cliCommand: cmd,
      });
      assert.equal(dialog.title, 'Sign spend in geo?');
      assert.ok(dialog.detail.includes(`Nonce: ${FULL}`));
      assert.ok(dialog.detail.includes(`Request SHA-256 (verified against the approvals list): ${sha}`));
      assert.ok(dialog.detail.includes(`  ${command.line}`));
      assert.match(dialog.detail.join('\n'), /--expect-sha256/);
      assert.match(dialog.detail.join('\n'), /Your key's own prompt/);
      assert.equal(dialog.detail.join('\n').includes(SKIP_FLAG), false);
    });
  });
});

it('test_AH25_approvals_trust_action_and_hashed_style', () => {
  const html = approvalsHtml({ kind: 'untrusted' });
  assert.deepEqual(pageLinks(html), ['command:workbench.trust.manage']);
  const style = /<style>([\s\S]*?)<\/style>/.exec(html)?.[1];
  assert.ok(style);
  const hash = createHash('sha256').update(style, 'utf8').digest('base64');
  assert.ok(html.includes(`style-src 'sha256-${hash}'`), 'the policy allows exactly this style block');
  assert.match(html, /--vscode-panel-border/);
  assert.doesNotMatch(html, /<script|script-src|nonce/);
  // The same page renders the same HTML, so a redraw that changes nothing keeps the page's generation and its links.
  assert.equal(approvalsHtml({ kind: 'untrusted' }), html);
});
