// Approval cards use the versioned queue. Signing binds a fresh queue item to the request file on disk.
import { scriptFreeStyle } from './webviewStyle';
import { isSha256, matchesCliSignCommand } from '../cli/signing';
import type { FullRead, PendingDocument, PendingItem } from './full';
import { cliRequirement } from './views';
import { newestFirst } from './order';
import { PANELS } from './panels';
import type { TomlTable } from './toml';

export type ApprovalsState = FullRead<PendingDocument>;
const PAYLOAD_LABEL = 'See exactly what you approve';

export function approvalSummary(item: PendingItem, project: string) {
  const present = (value: string) => value && value !== '-';
  return {
    title: approvalTitle(item.action),
    payloadLabel: PAYLOAD_LABEL,
    lines: [
      `This request is for ${project}.`,
      ...(item.action === 'waive' ? ['Approval allows the finding to be waived within the requested scope.'] : []),
      item.summary || 'No reason was supplied with this request.',
      ...(present(item.object) ? [`The request applies to ${item.object}.`] : []),
      ...(present(item.scope) ? [`The requested scope is ${item.scope}.`] : []),
      ...(present(item.budget) ? [`The requested budget is ${item.budget}.`] : []),
      `The request expires on ${item.expires}.`,
      ...(item.state === 'unverified' ? ['The signature on this request could not be verified.'] : []),
    ],
  };
}

const PROBLEMS: Readonly<Record<Exclude<ApprovalsState['kind'], 'ready'>, string>> = Object.freeze({
  none: 'Approvals have not loaded yet',
  loading: 'Loading approvals…',
  'not-configured': 'This folder is not set up for Bio-STEWARD yet.',
  unreadable: 'Could not read waiting approvals.',
  failed: 'Could not finish loading approvals.',
});

export function approvalsSummary(state: ApprovalsState | undefined): string {
  if (!state || state.kind !== 'ready') return PROBLEMS[state?.kind ?? 'none'];
  return `${state.doc.waiting} ${state.doc.waiting === 1 ? 'needs' : 'need'} action`;
}

export function unverifiedMessage(item: PendingItem): string {
  const message = 'The signature on this approval could not be verified';
  return item.reason ? `${message}. ${item.reason}` : `${message}.`;
}

// The actions whose ✍ Sign also asks the person to type the action's name (design v0.8 §2.1).
export const TYPED_NAME_ACTIONS: readonly string[] = Object.freeze([
  'unseal', 'freeze.confirmatory', 'policy.change', 'waive', 'pin.retire', 'amend', 'freeze.supersede', 'freeze.retire',
]);

export const needsTypedName = (action: string): boolean => TYPED_NAME_ACTIONS.includes(action);

// What ✍ Sign's modal dialog says (src/ui/approvals.ts shows it; scripts/figures.mjs draws it). Pure text.
export interface SignDetails {
  readonly project: string;
  readonly action: string;
  readonly summary: string;
  readonly expires: string;
  readonly sha256: string;
  readonly line: string;
  readonly nonce: string;
  readonly cliCommand?: string;
}

export const SIGN_BUTTON = 'Sign in terminal';

export function signDialog(details: SignDetails): { readonly title: string; readonly detail: readonly string[] } {
  return {
    title: `Sign ${details.action} in ${details.project}?`,
    detail: [
      `Action: ${details.action}`,
      `Summary: ${details.summary}`,
      `Expires: ${details.expires}`,
      `Nonce: ${details.nonce}`,
      `Request SHA-256 (verified against the approvals list): ${details.sha256}`,
      '',
      'Bio-STEWARD opens a terminal to run this exact signing command:',
      `  ${details.line}`,
      '',
      'This dialog and the preview show what Bio-STEWARD read just now. The command-line tool checks --expect-sha256 against ' +
        'the request file on disk before signing and refuses if anything changed. Your key\'s own prompt ' +
        '(passphrase, agent confirmation or hardware touch) completes the signature.',
    ],
  };
}

// 1.4.0 of the CLI: the same request, signed with a passkey in the browser (this device's, or another device's).
export const PASSKEY_LABEL = 'Sign with passkey';
export const PASSKEY_OPEN_BUTTON = 'Open signing page';
export const PASSKEY_COPY_BUTTON = 'Copy link for another device';
export const PASSKEY_CODE_BUTTON = 'Paste existing code';
export type PasskeyStep = 'open' | 'copy' | 'code';

export interface PasskeyDetails extends SignDetails {
  // The signing page's address, without the request.
  readonly page: string;
  // CLI 1.8.0: the page that brings the signature back by itself on this computer, and the command that waits for it.
  readonly waits?: { readonly page: string; readonly line: string };
  // What the command-line tool warned of when it made the link (no trusted passkey here yet, for example).
  readonly warning?: string;
}

export function passkeyDialog(details: PasskeyDetails): { readonly title: string; readonly detail: readonly string[] } {
  return {
    title: `Sign ${details.action} in ${details.project} with a passkey?`,
    detail: [
      `Action: ${details.action}`,
      `Summary: ${details.summary}`,
      `Expires: ${details.expires}`,
      `Nonce: ${details.nonce}`,
      `Request SHA-256 (verified against the approvals list and the link): ${details.sha256}`,
      '',
      ...(details.warning ? [`The command-line tool warns: ${details.warning}`, ''] : []),
      `Signing page: ${details.waits && details.waits.page !== details.page ? `${details.waits.page} (on another device: ${details.page})` : details.page}`,
      '',
      (details.waits ? 'Review and sign the request on the signing page with your passkey. On this computer the page then goes back ' +
        'to Bio-STEWARD by itself. From another device, copy the code it shows and paste it back here. ' :
        'Review and sign the request on the signing page with your passkey. Copy the code it shows and paste it back here. ') +
        'The command-line tool checks the code against the request file and the passkeys this project trusts before ' +
        'anything is stored:',
      ...(details.waits ? [`  ${details.waits.line}`] : []),
      `  ${details.line}`,
    ],
  };
}

export function signingCodePrompt(waits = false): { readonly title: string; readonly prompt: string; readonly mismatch: string; readonly another: string } {
  return {
    title: waits ? 'Waiting for your signature' : 'Paste the code from the signing page',
    prompt: (waits ? 'Sign on the page in your browser; this box closes by itself. Only if the page shows a code: ' : '') + 'After you sign, the page shows a code that starts with SP1. Copy it and paste it here. You can close this ' +
      `box and come back later: ${PASSKEY_LABEL}, then ${PASSKEY_CODE_BUTTON}.`,
    mismatch: 'A signing code starts with SP1. and is one long word. Copy the whole code from the signing page.',
    another: 'This code is for another request. Paste the code the signing page showed for this one.',
  };
}

// The box a high-stakes action adds after the modal: the person types the action's name.
export function typedNamePrompt(action: string): { readonly title: string; readonly prompt: string; readonly mismatch: string } {
  return {
    title: `Bio-STEWARD: confirm ${action}`,
    prompt: `${action} is a high-stakes action. Type its name to continue.`,
    mismatch: `Type ${action} exactly`,
  };
}

export const isPrefix = (value: unknown): value is string => typeof value === 'string' && /^[0-9a-f]{12}$/.test(value);
export const isNonce = (value: unknown): value is string => typeof value === 'string' && /^[0-9a-f]{32}$/.test(value);

// ── One snapshot per card (U09, U08's third high finding) ─────────────────────────────────────────────────────
//
// CLI 0.20.6 `authorize.HEADER`, `FIELDS` and `ACTIONS`.
const PAYLOAD_HEADER = 'steward-authorization/1';
const PAYLOAD_FIELDS = ['repo_id', 'action', 'object', 'scope', 'budget', 'expires', 'baseline', 'nonce'] as const;
const PAYLOAD_ACTIONS: readonly string[] = ['spend', 'amend', 'unseal', 'freeze.confirmatory', 'waive', 'policy.change', 'anchor', 'pin.retire',
  'freeze.supersede', 'freeze.retire', 'run.approve'];

export type PayloadFields = Readonly<Record<typeof PAYLOAD_FIELDS[number] | 'summary', string>>;

// Python's str.splitlines() boundaries and str.strip() whitespace, as far as a payload's fields need them.
const LINE_BREAKS = new RegExp(`\r\n|[${[0x0a, 0x0d, 0x0b, 0x0c, 0x1c, 0x1d, 0x1e, 0x85, 0x2028, 0x2029].map((c) => `\\u${c.toString(16).padStart(4, '0')}`).join('')}]`, 'u');
// Python's whitespace: JavaScript's \s without U+FEFF, and with U+001C – U+001F and U+0085.
const isPySpace = (c: string) => {
  const point = c.codePointAt(0) ?? 0;
  return (point >= 0x1c && point <= 0x1f) || point === 0x85 || (point !== 0xfeff && /\s/u.test(c));
};
function pyStrip(text: string): string {
  const points = Array.from(text);
  let start = 0;
  let end = points.length;
  while (start < end && isPySpace(points[start])) start++;
  while (end > start && isPySpace(points[end - 1])) end--;
  return points.slice(start, end).join('');
}

// The payload's fields as CLI 0.20.6 `authorize.parse` reads them, or undefined where it would refuse the text.
export function parsePayload(text: string): PayloadFields | undefined {
  const body = text.split('-----BEGIN SSH SIGNATURE-----')[0].split('-----BEGIN PGP SIGNATURE-----')[0];
  const lines = body.split(LINE_BREAKS);
  if (lines.at(-1) === '' && LINE_BREAKS.test(body.slice(-2))) lines.pop();
  if (!lines.length || pyStrip(lines[0]) !== PAYLOAD_HEADER) return undefined;
  const out: Record<string, string> = {};
  for (let i = 1; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith('summary: |')) {
      out.summary = pyStrip(lines.slice(i + 1).filter((l) => l.startsWith('  ')).map((l) => l.slice(2)).join('\n'));
      break;
    }
    const at = line.indexOf(': ');
    if (at < 0) return undefined;
    const key = line.slice(0, at);
    if (!(PAYLOAD_FIELDS as readonly string[]).includes(key) || Object.hasOwn(out, key)) return undefined;
    out[key] = pyStrip(line.slice(at + 2));
  }
  if (PAYLOAD_FIELDS.some((field) => !Object.hasOwn(out, field)) || !PAYLOAD_ACTIONS.includes(out.action)) return undefined;
  out.summary ??= '';
  return Object.freeze(out as PayloadFields);
}

// Python's `s[:n]` and `f"{s:<n}"` count code points, not UTF-16 units.
// The code the CLI prints for this project's own payloads: `[exchange] code`, or "." without an exchange.
export function queueCode(toml: TomlTable): string | undefined {
  const exchange = toml.exchange;
  if (exchange === undefined) return '.';
  if (typeof exchange !== 'object' || exchange === null || Array.isArray(exchange)) return undefined;
  const code = (exchange as TomlTable).code;
  return typeof code === 'string' && /^[A-Z]{2,6}$/.test(code) ? code : undefined;
}

export type Binding =
  | {
    readonly kind: 'bound';
    readonly item: PendingItem;
    readonly fields: PayloadFields;
    readonly signArgv: readonly string[];
    readonly signCommand: string;
  }
  | { readonly kind: 'display-only'; readonly reason: string; readonly explanation: string };

const CONTROL = /[\p{Cc}\p{Bidi_Control}]/u;

// Whether a fresh `authorize pending --format json` document and one payload read describe the same waiting card,
// for this project only (V03). Every U09 safeguard stays: exact full nonce, matching SHA-256, parsed bytes equal to
// the JSON item, no multiline or control characters, and exact match with the CLI's `--expect-sha256` command.
export function bindJsonCard(pending: PendingDocument | undefined, code: string | undefined, nonce: string, sha256: string,
  text: string): Binding {
  const refuse = (reason: string, explanation: string): Binding => ({ kind: 'display-only', reason, explanation });
  if (!pending) return refuse('no fresh steward authorize pending --format json read', 'the approvals list needs a refresh');
  if (code === undefined) return refuse('steward.toml does not give this project\'s queue code', 'the project configuration is missing a valid project code');
  if (!isNonce(nonce) || !isSha256(sha256)) return refuse('the payload nonce or SHA-256 is not valid', 'the request identifier or file checksum is invalid');
  const same = pending.items.filter((item) => item.nonce === nonce);
  if (same.length !== 1) return refuse(same.length ? `the nonce ${nonce} is in ${same.length} queue items` : `${nonce.slice(0, 12)} is not in the queue`,
    same.length ? 'more than one approval has this request identifier' : 'the request is missing from the approvals list');
  const [item] = same;
  if (item.peer !== null || item.project !== code) {
    return refuse(`the queue item of ${nonce.slice(0, 12)} is under ${item.project}, not this project's ${code}`,
      'the approval is not listed under this project');
  }
  if (item.path !== `.steward/pending/${nonce}.txt`) return refuse('the queue item path does not match this project\'s pending file', 'the listed file path differs from the request file path');
  if (item.payload_sha256 !== sha256) return refuse('the queue item SHA-256 does not match the payload read now', 'the file contents do not match what the approvals list recorded');
  const fields = parsePayload(text);
  if (!fields || fields.nonce !== nonce) return refuse('the payload file is not one the CLI would list under this name', 'the request file is invalid or its identifier differs from its filename');
  if (item.action !== fields.action || item.expires !== fields.expires || item.object !== fields.object
    || item.scope !== fields.scope || item.budget !== fields.budget || item.baseline !== fields.baseline
    || item.repo_id !== fields.repo_id || (item.summary ?? '') !== fields.summary) {
    return refuse('the queue item does not describe the payload read now', 'the request details differ from the approvals list');
  }
  if (fields.summary.includes('\n') || CONTROL.test(fields.summary) || CONTROL.test(fields.action) || CONTROL.test(fields.expires)) {
    return refuse('the payload\'s summary spans lines or holds control characters', 'the request summary has multiple lines or the request contains unsupported characters');
  }
  if (item.state !== 'waiting') return refuse(`the queue item is ${item.state}, not waiting`, 'the approval is no longer waiting for a signature');
  if (!matchesCliSignCommand(item.sign_argv, item.sign_command, nonce, sha256)) {
    return refuse('the CLI sign command does not match this payload\'s nonce and SHA-256', 'the signing command points to a different request or file version');
  }
  return {
    kind: 'bound', item, fields,
    signArgv: Object.freeze([...item.sign_argv!]),
    signCommand: item.sign_command!,
  };
}

// What the extension read of `.steward/pending/<nonce>.txt` for one card (src/pendingPayload.ts), and whether the
// queue binds to it (a card without a `bound` binding has no ✍ Sign).
export type PayloadRead =
  | { readonly kind: 'read'; readonly nonce: string; readonly sha256: string; readonly changed?: string; readonly binding?: Binding }
  | { readonly kind: 'unreadable'; readonly reason: string };

export interface ApprovalsBlock {
  readonly root: string;
  readonly name: string;
  // The project's index in the open projects, the only project reference a link carries.
  readonly index: number;
  readonly approvals: ApprovalsState | undefined;
  // By full nonce: the payload files of this project's own `.steward/pending/`. A prefix not here is a
  // peer's payload (or a file the extension cannot read): its card has no View and no Sign.
  readonly payloads: ReadonlyMap<string, PayloadRead>;
  // The project's CLI makes signing links and checks signing codes (1.4.0+): its cards offer the passkey too.
  readonly passkey?: boolean;
}

function detailRows(item: PendingItem | undefined): string[] {
  if (!item) return [];
  const rows: [string, string | null][] = [
    ['Scope', item.scope], ['Budget', item.budget], ['Object', item.object], ['Asked by', item.requester ?? 'not recorded'],
    ['Peer', item.peer], ['Request', item.nonce], ['Baseline', item.baseline], ['Request SHA-256', item.payload_sha256],
    [item.state === 'unverified' ? 'Tag' : 'Signed tag', item.tag],
    ...(item.sign_command ? [['Signing command', item.sign_command] as [string, string]] : []),
  ];
  return [`<p>${rows.filter(([, value]) => value !== null)
    .map(([key, value]) => `${escapeHtml(key)}: <code>${escapeHtml(value!)}</code>`).join('<br>')}</p>`];
}

export type ApprovalsPage =
  | { readonly kind: 'too-old'; readonly minimum: string }
  | { readonly kind: 'untrusted' }
  | { readonly kind: 'none' }
  | { readonly kind: 'ready'; readonly blocks: readonly ApprovalsBlock[] };

export const VIEW_PAYLOAD_COMMAND = 'bioSteward.approvals.viewPayload';
export const SIGN_COMMAND = 'bioSteward.approvals.sign';
export const PASSKEY_COMMAND = 'bioSteward.approvals.signWithPasskey';
export const APPROVAL_DETAILS_COMMAND = 'bioSteward.approvals.details';
export const WORKSPACE_TRUST_COMMAND = 'workbench.trust.manage';
export const CARD_COMMANDS: readonly string[] = Object.freeze([VIEW_PAYLOAD_COMMAND, SIGN_COMMAND, PASSKEY_COMMAND, APPROVAL_DETAILS_COMMAND, 'bioSteward.upgradeCli', WORKSPACE_TRUST_COMMAND]);

export function escapeHtml(text: string): string {
  return text.replace(/[\p{Cc}\p{Bidi_Control}]/gu, (character) =>
    `\\u{${character.codePointAt(0)?.toString(16)}}`).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

// A command URI with exactly the three arguments a card may carry: the full nonce, the project index and the
// generation of the page it is on.
export function cardUri(command: typeof VIEW_PAYLOAD_COMMAND | typeof SIGN_COMMAND | typeof PASSKEY_COMMAND, nonce: string, index: number, generation: number): string {
  if (!isNonce(nonce) || !Number.isSafeInteger(index) || index < 0 || !Number.isSafeInteger(generation) || generation < 0) {
    throw new Error('Invalid card reference');
  }
  return `command:${command}?${encodeURIComponent(JSON.stringify([nonce, index, generation]))}`;
}

export const actionableApproval = (item: PendingItem) => item.state === 'waiting' || item.state === 'unverified';

export const approvalTitle = (action: string): string => {
  const titles: Readonly<Record<string, string>> = {
    spend: 'Approve spending', amend: 'Amend the protocol', unseal: 'Unseal the data',
    'freeze.confirmatory': 'Freeze the protocol', waive: 'Waive a finding', 'policy.change': 'Change the policy',
    anchor: 'Record an anchor', 'pin.retire': 'Retire a pin', 'freeze.supersede': 'Replace a frozen set',
    'freeze.retire': 'Retire a frozen set', 'run.approve': 'Start one long run',
  };
  return Object.hasOwn(titles, action) ? titles[action] : 'Review an approval request';
};

function expiryText(expiry: string, now: number): string | undefined {
  const time = Date.parse(expiry);
  if (!Number.isFinite(time)) return;
  const hours = Math.max(0, Math.ceil((time - now) / 3_600_000));
  if (!hours) return 'expired';
  const [value, unit] = hours < 24 ? [hours, 'hour'] : [Math.ceil(hours / 24), 'day'];
  return `expires in ${value} ${unit}${value === 1 ? '' : 's'}`;
}

function card(item: PendingItem, block: ApprovalsBlock, generation: number, position: number, now: number, history: boolean): string {
  const read = block.payloads.get(item.nonce);
  const bound = read?.kind === 'read' && read.binding?.kind === 'bound';
  const details = `command:${APPROVAL_DETAILS_COMMAND}?${encodeURIComponent(JSON.stringify([position, block.index, generation]))}`;
  const title = escapeHtml(approvalTitle(item.action));
  const status = item.state === 'unverified' ? 'signature could not be verified'
    : history ? item.state : expiryText(item.expires, now);
  const summary = [status, item.requester && `asked by ${item.requester}`].filter(Boolean).join(' · ');
  const heading = history || read?.kind !== 'read' ? title
    : `<a href="${escapeHtml(details)}">${title}</a>`;
  const parts = [`<h3>${heading}${summary ? ` <small>· ${escapeHtml(summary)}</small>` : ''}</h3>`];
  if (!history && read?.kind === 'read') {
    parts.push(`<p><a href="${escapeHtml(cardUri(VIEW_PAYLOAD_COMMAND, read.nonce, block.index, generation))}">${PAYLOAD_LABEL}</a></p>`);
  }
  if (!history && item.state === 'waiting') {
    if (read?.kind === 'read' && bound) {
      const terminal = `<a href="${escapeHtml(cardUri(SIGN_COMMAND, read.nonce, block.index, generation))}"><b>${SIGN_BUTTON}</b></a>`;
      const passkey = `<a href="${escapeHtml(cardUri(PASSKEY_COMMAND, read.nonce, block.index, generation))}"><b>${PASSKEY_LABEL}</b></a>`;
      // CLI 1.6.0 says whether a passkey is trusted here: then it comes first. An older CLI says nothing: the order stays.
      const known = block.approvals?.kind === 'ready' ? block.approvals.doc.passkey : undefined;
      const ways = !block.passkey ? [terminal] : known === 'trusted' ? [passkey, terminal] : [terminal, passkey];
      parts.push(`<p>${ways.join(' · ')}</p>`);
      if (block.passkey && (known === 'elsewhere' || known === 'none')) {
        parts.push(known === 'elsewhere'
          ? '<p>You already have a passkey in another project. To use it here: <code>steward authorize phone add --existing</code></p>'
          : '<p>To sign with Face ID or a fingerprint, add a passkey once: <code>steward authorize phone add</code></p>');
      }
    } else if (read?.kind === 'read') {
      const reason = read.binding?.kind === 'display-only' ? read.binding.explanation : 'the approval has not been checked against its request file';
      parts.push(`<p>Cannot be signed here: ${escapeHtml(reason)}. Refresh Approvals and review the request again.</p>`);
    } else if (read?.kind === 'unreadable') parts.push(`<p>The request file ${escapeHtml(read.reason)}.</p>`);
    else parts.push(`<p>This approval belongs to ${escapeHtml(item.project ?? '')}. Open that project to review and sign it.</p>`);
  }
  if (item.state === 'unverified') {
    parts.push(`<details><summary>See why it failed</summary><p>${escapeHtml(unverifiedMessage(item))}</p></details>`);
  }
  parts.push('<details><summary>Technical details</summary>',
    `<p>${escapeHtml(item.summary ?? '')}</p>`, ...detailRows(item));
  if (read?.kind === 'read') parts.push(`<p>Request SHA-256 <i>(from file)</i>:<br><code>${escapeHtml(read.sha256)}</code></p>`);
  if (read?.kind === 'read' && read.binding?.kind === 'display-only') {
    parts.push(`<p>Signing check: <code>${escapeHtml(read.binding.reason)}</code></p>`);
  }
  parts.push('</details>');
  return `<section>\n${parts.join('\n')}\n</section>`;
}

export interface ApprovalFocus {
  readonly root: string;
  readonly nonce: string;
}

function blockHtml(block: ApprovalsBlock, heading: boolean, generation: number, now: number, history: boolean, focus?: ApprovalFocus): string {
  const state = block.approvals;
  const title = heading ? `<h2>${escapeHtml(block.name)} <small>${state?.kind === 'ready' && state.doc.waiting ? escapeHtml(approvalsSummary(state)) : ''}</small></h2>` : '';
  if (state?.kind !== 'ready') return history ? '' : title;
  const items = newestFirst(state.doc.items.filter((item) => history !== actionableApproval(item)), (item) => {
    const payload = block.payloads.get(item.nonce);
    return payload?.kind === 'read' ? payload.changed : undefined;
  }, (item) => item.nonce);
  if (!items.length) return history ? '' : title;
  const at = focus?.root === block.root ? items.findIndex((item) => item.peer === null && item.nonce === focus.nonce) : -1;
  if (at > 0) items.unshift(...items.splice(at, 1));
  const out: string[] = title ? [title] : [];
  for (const item of items) out.push(card(item, block, generation, state.doc.items.indexOf(item), now, history));
  if (!history) out.push(`<p>${escapeHtml(approvalsSummary(state))}</p>`);
  return out.join('\n');
}

// CLI and file text is escaped. Card links carry the page's generation.
export function approvalsHtml(page: ApprovalsPage, generation = 0, focus?: ApprovalFocus, history = false, now = Date.now()): string {
  let body: string;
  if (history && page.kind !== 'ready') {
    body = '<p>Open a trusted project to see its approval history.</p>';
  } else if (page.kind === 'untrusted') {
    body = `<p>${escapeHtml(PANELS.approvals.helps)}</p>\n<p>This workspace is not trusted, so Bio-STEWARD reads and runs ` +
      `nothing (Restricted Mode).</p>
<p><a class="action" href="command:${WORKSPACE_TRUST_COMMAND}">Manage Workspace Trust</a></p>`;
  } else if (page.kind === 'too-old') {
    body = `<p>${escapeHtml(cliRequirement(page.minimum))}</p><p><a href="command:bioSteward.upgradeCli">Update command-line tool</a></p>`;
  } else if (page.kind === 'none' || !page.blocks.length) {
    body = `<p>${escapeHtml(PANELS.approvals.helps)}</p>\n<p>Open a Bio-STEWARD project folder to see requests waiting for your approval.</p>`;
  } else {
    const blocks = [...page.blocks];
    const at = focus ? blocks.findIndex(({ root, approvals }) => root === focus.root && approvals?.kind === 'ready' &&
      approvals.doc.items.some((item) => actionableApproval(item) && item.peer === null && item.nonce === focus.nonce)) : -1;
    if (at > 0) blocks.unshift(...blocks.splice(at, 1));
    body = blocks.map((block) => blockHtml(block, blocks.length > 1, generation, now, history, focus)).filter(Boolean).join('\n<hr>\n')
      || (history ? '<p>No past approvals are recorded.</p>' : '<p>What needs your approval? No requests are waiting.</p>');
  }
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
${scriptFreeStyle()}
<title>Bio-STEWARD Approvals</title>
</head>
<body>
${history ? '<h1>Approval History</h1>' : ''}
${body}
</body>
</html>`;
}

// The links a page holds, for the tests and the handler's own check.
export function pageLinks(html: string): string[] {
  return [...html.matchAll(/href="([^"]*)"/g)].map((match) => match[1].replaceAll('&amp;', '&'));
}
