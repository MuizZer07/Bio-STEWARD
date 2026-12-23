import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { describe, it } from 'mocha';
import { parsePending, type PendingDocument, type PendingItem } from '../../src/model/full';
import { commands } from '../../src/cli/commands';
import { codeNonce, parsePhoneLink, signingCode, toolWords } from '../../src/cli/passkey';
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
