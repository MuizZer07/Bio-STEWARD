import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import Module from 'node:module';
import { after, before, describe, it } from 'mocha';
import { parsePending, type PendingDocument, type PendingItem } from '../../src/model/full';
import { commands } from '../../src/cli/commands';
import { codeNonce, parsePhoneLink, waitingPage, signingCode, toolWords } from '../../src/cli/passkey';
import { approvalsHtml, bindJsonCard, PASSKEY_COMMAND, passkeyDialog, CARD_COMMANDS } from '../../src/model/approvals';

const NONCE = 'ab'.repeat(16);
const body = Buffer.from(['steward-authorization/1', `repo_id: ${'0'.repeat(8)}-0000-4000-8000-${'0'.repeat(12)}`, 'action: amend',
  'object: models/compare', 'scope: run=compare', 'budget: 10 USD', 'expires: 2099-01-01T00:00:00Z',
  `baseline: ${'1'.repeat(40)}`, `nonce: ${NONCE}`, 'summary: |', '  A request', ''].join('\n'));
const sha = createHash('sha256').update(body).digest('hex');
const PAGE = 'https://example.github.io/Bio-STEWARD/sign.html';
const link = (bytes: Buffer = body, page = PAGE) => `${page}#s=${Buffer.concat([Buffer.from([0, 0, 0, 9]), bytes]).toString('base64url')}`;
const printed = (address: string) => `amend, valid until 2099-01-01T00:00:00Z. Open on the phone:\n\n${address}\n\nSend it as a clickable link. Then: steward authorize receive CODE\n`;
const CODE = `SP1.${'A'.repeat(150)}`;

describe('Sign with passkey (CLI 1.4.0)', () => {
  it('reads the one link the tool printed, only when it holds the request the card shows', () => {
    assert.deepEqual(parsePhoneLink(printed(link()), sha), { url: link(), page: PAGE });
    assert.equal(parsePhoneLink(printed(link(Buffer.from('another request'))), sha), undefined, 'another request in the link');
    assert.equal(parsePhoneLink(printed(link()), 'f'.repeat(64)), undefined, 'another SHA-256 on the card');
    assert.equal(parsePhoneLink(printed(link()) + link() + '\n', sha), undefined, 'two links');
    assert.equal(parsePhoneLink('nothing here\n', sha), undefined);
    for (const page of ['http://example.org/sign.html', 'https://user@example.org/sign.html', 'https://example.org:8443/sign.html',
      'https://example.org/sign.html?x=1', 'https://example.org/a b']) {
      assert.equal(parsePhoneLink(printed(link(body, page)), sha), undefined, page);
    }
    assert.equal(parsePhoneLink(printed(`${PAGE}#s=${'!'.repeat(40)}`), sha), undefined, 'not base64url');
    assert.equal(parsePhoneLink(printed(`${PAGE}#add`), sha), undefined, 'the page that makes a key');
  });

  it('takes a link with a way back only from a Steward that waits (CLI 1.8.0)', () => {
    const back = `${link()}&back=50123.${'A'.repeat(22)}`;
    assert.deepEqual(parsePhoneLink(printed(back), sha, true), { url: back, page: PAGE });
    assert.equal(parsePhoneLink(printed(back), sha), undefined, 'nobody waits');
    assert.equal(parsePhoneLink(printed(link()), sha, true), undefined, 'no way back');
    for (const bad of ['&back=80.x', `&back=50123.${'A'.repeat(22)}@evil.example`, `&back=50123.${'A'.repeat(22)}&back=1`, '&next=x']) {
      assert.equal(parsePhoneLink(printed(link() + bad), sha, true), undefined, bad);
    }
    const made = commands.authorizePhoneWait(NONCE);
    assert.deepEqual([made.args, made.confirmation], [['authorize', 'phone', 'link', NONCE, '--wait', '--minutes', '10'], true]);
  });

  it('takes a pasted code without its spaces and line breaks, and nothing that is not a code', () => {
    assert.equal(signingCode(` ${CODE.slice(0, 60)}\n${CODE.slice(60)} `), CODE);
    for (const wrong of [undefined, 7, '', 'SP1.short', `SK1.${'A'.repeat(150)}`, `${CODE};rm`, `--repo=/x${CODE}`, `${CODE}=`]) {
      assert.equal(signingCode(wrong), undefined, String(wrong));
    }
  });

  it('reads from a code which request it is for', () => {
    const made = `SP1.${Buffer.concat([Buffer.from(NONCE, 'hex'), Buffer.alloc(100, 7)]).toString('base64url')}`;
    assert.equal(codeNonce(made), NONCE);
    assert.notEqual(codeNonce(CODE), NONCE);
    assert.equal(codeNonce('SP1.short'), undefined);
  });

  it('builds the two commands: a read-only link, and a receive that needs confirmation', () => {
    const made = commands.authorizePhoneLink(NONCE);
    assert.deepEqual([made.args, made.confirmation], [['authorize', 'phone', 'link', NONCE], false]);
    const receive = commands.authorizeReceive(` ${CODE}\n`);
    assert.deepEqual([receive.args, receive.confirmation], [['authorize', 'receive', CODE], true]);
    for (const wrong of ['', 'abc', `${NONCE}0`, NONCE.toUpperCase(), `--repo=${NONCE}`]) {
      assert.throws(() => commands.authorizePhoneLink(wrong), /Invalid request nonce/, wrong);
    }
    assert.throws(() => commands.authorizeReceive('SP1.x --yes'), /Invalid signing code/);
  });

  it('says in the modal what opens, what is run and what the tool warned of', () => {
    const details = { project: 'Example', action: 'amend', summary: 'A request', expires: '2099-01-01T00:00:00Z', nonce: NONCE,
      sha256: sha, line: '/bin/steward authorize receive CODE --repo /project', page: PAGE };
    const dialog = passkeyDialog(details);
    assert.equal(dialog.title, 'Sign amend in Example with a passkey?');
    const text = dialog.detail.join('\n');
    for (const words of [`Signing page: ${PAGE}`, sha, NONCE, details.line, 'before anything is stored']) {
      assert.ok(text.includes(words), words);
    }
    assert.equal(text.includes('warns'), false);
    const waits = passkeyDialog({ ...details, waits: { page: 'https://example.org/other.html', line: '/bin/steward authorize phone link N --wait' } }).detail.join('\n');
    for (const words of ['Signing page: https://example.org/other.html', `on another device: ${PAGE}`, 'phone link N --wait', details.line]) assert.ok(waits.includes(words), words);
    assert.equal(waitingPage('https://muizzer07.github.io/Bio-STEWARD/sign-2.html'), 'https://muizzer07.github.io/Bio-STEWARD/sign-3.html');
    assert.equal(waitingPage('https://example.org/own.html'), 'https://example.org/own.html');
    assert.equal(/sends nothing/.test(text), false, 'no promise about a page the project configuration names');
    assert.ok(dialog.detail.length <= 12, 'a short modal');
    assert.ok(passkeyDialog({ ...details, warning: 'no phone key is trusted' }).detail.join('\n').includes('The command-line tool warns: no phone key is trusted'));
  });

  it('keeps the tool\'s words to one plain line', () => {
    assert.equal(toolWords('steward: the code does not match\u001b[31m\nnothing stored\n'), 'the code does not match[31m nothing stored');
    assert.equal(toolWords('x'.repeat(900)).length, 400);
  });

  it('offers the passkey link only on a bound card of a project whose CLI has it', () => {
    assert.ok(CARD_COMMANDS.includes(PASSKEY_COMMAND));
    const text = body.toString();
    const argv = ['steward', 'authorize', 'sign', NONCE, '--expect-sha256', sha];
    const item: PendingItem = { nonce: NONCE, payload_sha256: sha, repo_id: `${'0'.repeat(8)}-0000-4000-8000-${'0'.repeat(12)}`, project: 'GEO', peer: null,
      requester: null, action: 'amend', object: 'models/compare', scope: 'run=compare', budget: '10 USD', expires: '2099-01-01T00:00:00Z', baseline: '1'.repeat(40),
      state: 'waiting' as const, summary: 'A request', tag: `steward/auth/${NONCE}`, path: `.steward/pending/${NONCE}.txt`,
      sign_argv: argv, sign_command: argv.join(' ') };
    const doc: PendingDocument = { schema: 'steward.authorize_pending/0.1' as const, items: [item], waiting: 1, skipped: [] };
    const block = (passkey?: boolean, bound = true) => ({ root: '/project', name: 'Example', index: 0, approvals: { kind: 'ready' as const, doc },
      payloads: new Map([[NONCE, { kind: 'read' as const, nonce: NONCE, sha256: sha, ...(bound ? { binding: bindJsonCard(doc, 'GEO', NONCE, sha, text) } : {}) }]]),
      ...(passkey === undefined ? {} : { passkey }) });
    const html = (b: ReturnType<typeof block>) => approvalsHtml({ kind: 'ready', blocks: [b] }, 2);
    assert.ok(html(block(true)).includes('Sign with passkey') && html(block(true)).includes(PASSKEY_COMMAND));
    assert.ok(html(block(true)).includes('Sign in terminal'), 'the terminal stays');
    for (const without of [block(false), block(), block(true, false)]) {
      assert.equal(html(without).includes('Sign with passkey'), false);
    }
  });

  it('puts the passkey first when the CLI says one is trusted here (CLI 1.6.0), and names how to add one', () => {
    const text = body.toString();
    const argv = ['steward', 'authorize', 'sign', NONCE, '--expect-sha256', sha];
    const page = (passkey: string | null | undefined, can = true) => {
      const doc = { schema: 'steward.authorize_pending/0.1', waiting: 1, skipped: [], ...(passkey === undefined ? {} : { passkey }),
        items: [{ nonce: NONCE, payload_sha256: sha, repo_id: `${'0'.repeat(8)}-0000-4000-8000-${'0'.repeat(12)}`, project: 'GEO', peer: null,
          requester: null, action: 'amend', object: 'models/compare', scope: 'run=compare', budget: '10 USD', expires: '2099-01-01T00:00:00Z',
          baseline: '1'.repeat(40), state: 'waiting', summary: 'A request', tag: `steward/auth/${NONCE}`, path: `.steward/pending/${NONCE}.txt`,
          sign_argv: argv, sign_command: argv.join(' ') }] };
      const read = parsePending(JSON.stringify(doc));
      assert.ok(read, 'the document is accepted');
      return approvalsHtml({ kind: 'ready', blocks: [{ root: '/project', name: 'Example', index: 0, passkey: can, approvals: { kind: 'ready', doc: read },
        payloads: new Map([[NONCE, { kind: 'read' as const, nonce: NONCE, sha256: sha, binding: bindJsonCard(read, 'GEO', NONCE, sha, text) }]]) }] }, 2);
    };
    const first = (h: string) => h.indexOf('Sign with passkey') < h.indexOf('Sign in terminal');
    assert.ok(first(page('trusted')) && page('trusted').includes('Sign in terminal'));
    assert.equal(page('trusted').includes('phone add'), false);
    for (const other of [undefined, null, 'none', 'elsewhere', 'something newer']) assert.equal(first(page(other)), false, String(other));
    assert.ok(page('elsewhere').includes('phone add --existing') && page('none').includes('phone add'));
    assert.equal(page('trusted', false).includes('Sign with passkey'), false, 'a CLI that cannot make links offers none');
  });
});

// The wait itself (CLI 1.8.0), with a stand-in for the editor and for the project.
describe('Waiting for the signature', () => {
  type Load = (request: string, ...more: unknown[]) => unknown;
  type Wait = Parameters<typeof import('../../src/ui/approvals').startWait>[0]['waitForPasskey'];
  const loader = Module as unknown as { _load: Load };
  const real = loader._load;
  let startWait: typeof import('../../src/ui/approvals').startWait;
  before(() => {
    const anything: unknown = new Proxy(class { }, { get: (target, key) => key === 'prototype' ? target.prototype : anything });
    loader._load = function load(request, ...more) { return request === 'vscode' ? anything : real.call(this, request, ...more); };
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    startWait = (require('../../src/ui/approvals') as typeof import('../../src/ui/approvals')).startWait;
  });
  after(() => { loader._load = real; });

  const back = `&back=50123.${'A'.repeat(22)}`;
  const begin = (wait: Wait) => startWait({ name: 'Example', waitForPasskey: wait } as unknown as Parameters<typeof startWait>[0],
    NONCE, sha, PAGE, () => Promise.resolve(true));

  it('hands back the link of the named page, and says "signed" only when the tool ended well', async () => {
    for (const exitCode of [0, 1]) {
      let end!: () => void;
      const wait = await begin((_nonce, _confirm, onText) => {
        onText(printed(link() + back));
        return new Promise((done) => { end = () => done({ kind: 'completed', exitCode, stdout: 'signed x', stderr: '' } as Awaited<ReturnType<Wait>>); });
      });
      assert.ok(wait && wait !== 'unavailable');
      assert.deepEqual([wait.url, wait.signed.aborted], [link() + back, false]);
      end();
      assert.equal(Boolean(await wait.settled()), exitCode === 0);
      assert.equal(wait.signed.aborted, exitCode === 0);
    }
  });

  it('gives up at once on another page, and opens nothing for a request that is gone', async () => {
    let stopped = false;
    assert.equal(await begin((_nonce, _confirm, onText, signal) => {
      signal.addEventListener('abort', () => { stopped = true; });
      onText(printed(link(body, 'https://evil.example/sign.html') + back));
      return new Promise(() => { /* it would wait for ten minutes */ });
    }), undefined);
    assert.equal(stopped, true);
    assert.equal(await begin(() => Promise.resolve({ kind: 'unconfirmed' })), 'unavailable');
  });
});
