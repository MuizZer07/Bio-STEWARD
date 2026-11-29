// Approval cards use the versioned queue. Signing binds a fresh queue item to the payload bytes on disk.
import { scriptFreeStyle } from './webviewStyle';
import { isSha256, matchesCliSignCommand } from '../cli/signing';
import type { FullRead, PendingDocument, PendingItem } from './full';
import { cliRequirement } from './views';
import { newestFirst } from './order';
import { PANELS } from './panels';
import type { TomlTable } from './toml';

export type ApprovalsState = FullRead<PendingDocument>;

export const APPROVALS_FULL_NOTE = 'Approval cards from steward authorize pending --all-projects --format json. ' +
  'Sign checks the full nonce and SHA-256 against the payload file before opening the CLI in a terminal.';

const PROBLEMS: Readonly<Record<Exclude<ApprovalsState['kind'], 'ready'>, string>> = Object.freeze({
  none: 'not read yet',
  loading: 'reading steward authorize pending…',
  'not-configured': 'not set up: the CLI found no steward.toml it accepts',
  unreadable: 'the output of steward authorize pending was unreadable',
  failed: 'steward authorize pending did not finish',
});

export function approvalsSummary(state: ApprovalsState | undefined): string {
  if (!state || state.kind !== 'ready') return PROBLEMS[state?.kind ?? 'none'];
  return `${state.doc.waiting} waiting`;
}

// The actions whose ✍ Sign also asks the person to type the action's name (design v0.8 §2.1).
export const TYPED_NAME_ACTIONS: readonly string[] = Object.freeze([
  'unseal', 'freeze.confirmatory', 'policy.change', 'waive', 'pin.retire', 'amend',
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

export const SIGN_BUTTON = 'Sign in a Terminal';

export function signDialog(details: SignDetails): { readonly title: string; readonly detail: readonly string[] } {
  return {
    title: `Sign ${details.action} in ${details.project}?`,
    detail: [
      `Action: ${details.action}`,
      `Summary: ${details.summary}`,
      `Expires: ${details.expires}`,
      `Nonce: ${details.nonce}`,
      `Payload SHA-256 (verified against steward authorize pending): ${details.sha256}`,
      '',
      'Bio-STEWARD then runs the CLI\'s signing command for this card in a new terminal:',
      `  ${details.line}`,
      '',
      'This dialog and the preview show what Bio-STEWARD read just now. The CLI checks --expect-sha256 against ' +
        'the payload bytes on disk before signing and refuses if anything changed. Your key\'s own prompt ' +
        '(passphrase, agent confirmation or hardware touch) completes the signature.',
    ],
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

// One icon per action family (design v0.8 §1); unknown actions get a plain mark.
export function actionIcon(action: string): string {
  const family = action.split('.')[0];
  const icons: Readonly<Record<string, string>> = {
    spend: '💳', unseal: '🔓', amend: '✏️', freeze: '❄️', waive: '⚐', policy: '⚖️', anchor: '⚓', pin: '📌',
  };
  return Object.hasOwn(icons, family) ? icons[family] : '•';
}

export const isPrefix = (value: unknown): value is string => typeof value === 'string' && /^[0-9a-f]{12}$/.test(value);
export const isNonce = (value: unknown): value is string => typeof value === 'string' && /^[0-9a-f]{32}$/.test(value);

// ── One snapshot per card (U09, U08's third high finding) ─────────────────────────────────────────────────────
//
// CLI 0.20.6 `authorize.HEADER`, `FIELDS` and `ACTIONS`.
const PAYLOAD_HEADER = 'steward-authorization/1';
const PAYLOAD_FIELDS = ['repo_id', 'action', 'object', 'scope', 'budget', 'expires', 'baseline', 'nonce'] as const;
const PAYLOAD_ACTIONS: readonly string[] = ['spend', 'amend', 'unseal', 'freeze.confirmatory', 'waive', 'policy.change', 'anchor', 'pin.retire'];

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
  | { readonly kind: 'display-only'; readonly reason: string };

const CONTROL = /[\p{Cc}\p{Bidi_Control}]/u;

// Whether a fresh `authorize pending --format json` document and one payload read describe the same waiting card,
// for this project only (V03). Every U09 safeguard stays: exact full nonce, matching SHA-256, parsed bytes equal to
// the JSON item, no multiline or control characters, and exact match with the CLI's `--expect-sha256` command.
export function bindJsonCard(pending: PendingDocument | undefined, code: string | undefined, nonce: string, sha256: string,
  text: string): Binding {
  const refuse = (reason: string): Binding => ({ kind: 'display-only', reason });
  if (!pending) return refuse('no fresh steward authorize pending --format json read');
  if (code === undefined) return refuse('steward.toml does not give this project\'s queue code');
  if (!isNonce(nonce) || !isSha256(sha256)) return refuse('the payload nonce or SHA-256 is not valid');
  const same = pending.items.filter((item) => item.nonce === nonce);
  if (same.length !== 1) return refuse(same.length ? `the nonce ${nonce} is in ${same.length} queue items` : `${nonce.slice(0, 12)} is not in the queue`);
  const [item] = same;
  if (item.peer !== null || item.project !== code) {
    return refuse(`the queue item of ${nonce.slice(0, 12)} is under ${item.project}, not this project's ${code}`);
  }
  if (item.path !== `.steward/pending/${nonce}.txt`) return refuse('the queue item path does not match this project\'s pending file');
  if (item.payload_sha256 !== sha256) return refuse('the queue item SHA-256 does not match the payload read now');
  const fields = parsePayload(text);
  if (!fields || fields.nonce !== nonce) return refuse('the payload file is not one the CLI would list under this name');
  if (item.action !== fields.action || item.expires !== fields.expires || item.object !== fields.object
    || item.scope !== fields.scope || item.budget !== fields.budget || item.baseline !== fields.baseline
    || item.repo_id !== fields.repo_id || (item.summary ?? '') !== fields.summary) {
    return refuse('the queue item does not describe the payload read now');
  }
  if (fields.summary.includes('\n') || CONTROL.test(fields.summary) || CONTROL.test(fields.action) || CONTROL.test(fields.expires)) {
    return refuse('the payload\'s summary spans lines or holds control characters');
  }
  if (item.state !== 'waiting') return refuse(`the queue item is ${item.state}, not waiting`);
  if (!matchesCliSignCommand(item.sign_argv, item.sign_command, nonce, sha256)) {
    return refuse('the CLI sign command does not match this payload\'s nonce and SHA-256');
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
}

function detailRows(item: PendingItem | undefined): string[] {
  if (!item) return [];
  const rows: [string, string | null][] = [
    ['Scope', item.scope], ['Budget', item.budget], ['Object', item.object], ['Asked by', item.requester ?? 'not recorded'],
    ['Peer', item.peer], ['Baseline', item.baseline], ['Payload SHA-256 (steward authorize pending)', item.payload_sha256],
    ['Signed tag', item.tag],
    ...(item.sign_command ? [['Sign command (steward authorize pending)', item.sign_command] as [string, string]] : []),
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
export const APPROVAL_DETAILS_COMMAND = 'bioSteward.approvals.details';
export const WORKSPACE_TRUST_COMMAND = 'workbench.trust.manage';
export const CARD_COMMANDS: readonly string[] = Object.freeze([VIEW_PAYLOAD_COMMAND, SIGN_COMMAND, APPROVAL_DETAILS_COMMAND, 'bioSteward.upgradeCli', WORKSPACE_TRUST_COMMAND]);

export function escapeHtml(text: string): string {
  return text.replace(/[\p{Cc}\p{Bidi_Control}]/gu, (character) =>
    `\\u{${character.codePointAt(0)?.toString(16)}}`).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

// A command URI with exactly the three arguments a card may carry: the full nonce, the project index and the
// generation of the page it is on.
export function cardUri(command: typeof VIEW_PAYLOAD_COMMAND | typeof SIGN_COMMAND, nonce: string, index: number, generation: number): string {
  if (!isNonce(nonce) || !Number.isSafeInteger(index) || index < 0 || !Number.isSafeInteger(generation) || generation < 0) {
    throw new Error('Invalid card reference');
  }
  return `command:${command}?${encodeURIComponent(JSON.stringify([nonce, index, generation]))}`;
}

function card(item: PendingItem, block: ApprovalsBlock, generation: number, position: number): string {
  const action = item.action ?? '';
  const read = block.payloads.get(item.nonce);
  const bound = read?.kind === 'read' && read.binding?.kind === 'bound';
  const details = `command:${APPROVAL_DETAILS_COMMAND}?${encodeURIComponent(JSON.stringify([position, block.index, generation]))}`;
  const parts = [
    `<h3><a href="${escapeHtml(details)}">${actionIcon(action)} ${escapeHtml(action)}</a> <small>· ${escapeHtml(item.project ?? '')} ${escapeHtml(item.nonce.slice(0, 12))} · ` +
      `${escapeHtml(item.state ?? '')}</small></h3>`,
    `<p>${escapeHtml(item.summary ?? '')}</p>`,
    `<p>expires ${escapeHtml(item.expires ?? '')}</p>`,
    ...detailRows(item),
  ];
  if (read?.kind === 'read') parts.push(`<p>Payload SHA-256 <i>(read from the file)</i>:<br><code>${escapeHtml(read.sha256)}</code></p>`);
  if (read?.kind === 'read') {
    parts.push(`<p><a href="${escapeHtml(cardUri(VIEW_PAYLOAD_COMMAND, read.nonce, block.index, generation))}">View exactly what you are approving</a></p>`);
  }
  if (item.state === 'waiting') {
    if (read?.kind === 'read' && bound) {
      parts.push(`<p><a href="${escapeHtml(cardUri(SIGN_COMMAND, read.nonce, block.index, generation))}"><b>✍ Sign</b></a></p>`);
    } else if (read?.kind === 'read') {
      const reason = read.binding?.kind === 'display-only' ? read.binding.reason : 'the queue item was not checked against the file';
      parts.push(`<p>Display only, no ✍ Sign here: ${escapeHtml(reason)}. Refresh Approvals and review the payload again.</p>`);
    } else if (read?.kind === 'unreadable') parts.push(`<p>Not signable here: the payload file ${escapeHtml(read.reason)}.</p>`);
    else parts.push(`<p>This payload is in ${escapeHtml(item.project ?? '')}'s checkout. Open that project to view and sign it.</p>`);
  } else if (item.state === 'signed') {
    parts.push(`<p><b>✓ Signed</b> <code>${escapeHtml(item.tag)}</code></p>`);
  } else if (item.state === 'expired') {
    parts.push('<p>⏱ Expired: it can no longer be signed.</p>');
  }
  return `<section>\n${parts.join('\n')}\n</section>`;
}

function blockHtml(block: ApprovalsBlock, heading: boolean, generation: number): string {
  const state = block.approvals;
  const out: string[] = heading ? [`<h2>${escapeHtml(block.name)} <small>· ${escapeHtml(approvalsSummary(state))}</small></h2>`] : [];
  if (!state || state.kind !== 'ready') return [...out, `<p>${escapeHtml(approvalsSummary(state))}</p>`].join('\n');
  const items = newestFirst(state.doc.items, (item) => {
    const payload = block.payloads.get(item.nonce);
    return payload?.kind === 'read' ? payload.changed : undefined;
  }, (item) => item.nonce);
  for (const item of items) out.push(card(item, block, generation, state.doc.items.indexOf(item)));
  for (const { peer, reason } of state.doc.skipped) out.push(`<p>${escapeHtml(peer)}: ${escapeHtml(reason)}</p>`);
  if (!heading) out.push(`<p>${escapeHtml(approvalsSummary(state))}</p>`);
  return out.join('\n<hr>\n');
}

// CLI and file text is escaped. Card links carry the page's generation.
export function approvalsHtml(page: ApprovalsPage, generation = 0): string {
  let body: string;
  if (page.kind === 'untrusted') {
    body = `<p>${escapeHtml(PANELS.approvals.helps)}</p>\n<p>This workspace is not trusted, so Bio-STEWARD reads and runs ` +
      `nothing (Restricted Mode).</p>
<p><a class="action" href="command:${WORKSPACE_TRUST_COMMAND}">Manage Workspace Trust</a></p>`;
  } else if (page.kind === 'too-old') {
    body = `<p>${escapeHtml(cliRequirement(page.minimum))}</p><p><a href="command:bioSteward.upgradeCli">Upgrade CLI</a></p>`;
  } else if (page.kind === 'none' || !page.blocks.length) {
    body = `<p>${escapeHtml(PANELS.approvals.helps)}</p>\n<p>Open a folder that holds a steward.toml to see what waits ` +
      'for your signature.</p>';
  } else {
    body = [`<p><small><b>Source.</b> ${escapeHtml(APPROVALS_FULL_NOTE)}</small></p>`,
      ...page.blocks.map((block) => blockHtml(block, page.blocks.length > 1, generation))].join('\n<hr>\n');
  }
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
${scriptFreeStyle()}
<title>Bio-STEWARD Approvals</title>
</head>
<body>
${body}
</body>
</html>`;
}

// The links a page holds, for the tests and the handler's own check.
export function pageLinks(html: string): string[] {
  return [...html.matchAll(/href="([^"]*)"/g)].map((match) => match[1].replaceAll('&amp;', '&'));
}
