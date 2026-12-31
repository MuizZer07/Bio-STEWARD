// The card handlers verify a fresh CLI queue and fresh payload bytes before they open a preview or terminal.
import { realpath } from 'node:fs/promises';
import { isDeepStrictEqual } from 'node:util';
import * as vscode from 'vscode';
import {
  actionableApproval, approvalSummary, APPROVAL_DETAILS_COMMAND, approvalsHtml, bindJsonCard, CARD_COMMANDS, isNonce, needsTypedName, SIGN_BUTTON,
  SIGN_COMMAND, signDialog, typedNamePrompt, VIEW_PAYLOAD_COMMAND, type ApprovalFocus, type ApprovalsBlock, type ApprovalsPage, type ApprovalsState,
  type Binding, type PayloadRead, type SignDetails,
  PASSKEY_CODE_BUTTON, PASSKEY_COMMAND, PASSKEY_COPY_BUTTON, PASSKEY_OPEN_BUTTON, passkeyDialog, signingCodePrompt,
  type PasskeyDetails, type PasskeyStep,
} from '../model/approvals';
import { orderProjects } from '../model/today';
import type { PendingItem } from '../model/full';
import type { DetailsView } from './preview';
import type { Project } from '../project';
import { payloadRead, readPendingPayload, readQueueCode, type PayloadText } from '../pendingPayload';
import { authorizePruneArgs } from '../cli/commands';
import { boundSigningCommand, signingEnvironment } from '../cli/signing';
import { codeNonce, parsePhoneLink, waitingPage, signingCode, toolWords } from '../cli/passkey';
import type { RunResult } from '../cli/runner';
import { approveArgs } from '../model/tonight';

export { APPROVAL_DETAILS_COMMAND, PASSKEY_COMMAND, SIGN_COMMAND, VIEW_PAYLOAD_COMMAND };
export const APPROVALS_VIEW = 'bioSteward.approvals';
export const APPROVALS_REFRESH_COMMAND = 'bioSteward.approvals.refresh';
export const APPROVALS_HISTORY_COMMAND = 'bioSteward.approvals.history';
export const APPROVALS_PRUNE_COMMAND = 'bioSteward.approvals.prune';
export const PAYLOAD_SCHEME = 'bio-steward-payload';

// The CLI includes unverified approvals in its waiting total.
const actionCount = (state: ApprovalsState | undefined) => (state?.kind === 'ready' ? state.doc.waiting : 0);

// A card of the page now shown: the project root, the full nonce and the SHA-256 the card displays.
export interface RenderedCard {
  readonly root: string;
  readonly nonce: string;
  readonly sha256: string;
  readonly item: PendingItem;
}

function renderedCards(page: ApprovalsPage): ReadonlyMap<string, RenderedCard> {
  const cards = new Map<string, RenderedCard>();
  if (page.kind !== 'ready') return cards;
  for (const block of page.blocks) {
    if (block.approvals?.kind !== 'ready') continue;
    for (const item of block.approvals.doc.items) {
      if (!actionableApproval(item) || item.peer !== null) continue;
      const read = block.payloads.get(item.nonce);
      if (read?.kind === 'read') cards.set(`${block.index}/${read.nonce}`, { root: block.root, nonce: read.nonce, sha256: read.sha256, item });
    }
  }
  return cards;
}

export class ApprovalsView implements vscode.WebviewViewProvider, vscode.Disposable {
  static readonly options: vscode.WebviewOptions = Object.freeze({
    enableScripts: false, enableCommandUris: CARD_COMMANDS, localResourceRoots: [],
  });

  #view: vscode.WebviewView | undefined;
  readonly #visibility = new vscode.EventEmitter<void>();
  readonly onDidChangeVisibility = this.#visibility.event;

  get visible(): boolean {
    return this.#view?.visible ?? false;
  }
  #focus?: ApprovalFocus;
  #history?: vscode.WebviewPanel;
  #html = approvalsHtml({ kind: 'none' });
  #badge: vscode.ViewBadge | undefined;
  #updates = 0;
  // The page now shown: its generation (named in every link it holds) and its cards, by `index/nonce`.
  #generation = 0;
  #page: ApprovalsPage = { kind: 'none' };
  #cards: ReadonlyMap<string, RenderedCard> = new Map();
  #reads = new WeakMap<ApprovalsState, ReadonlyMap<string, PayloadRead>>();
  readonly #registration = vscode.window.registerWebviewViewProvider(APPROVALS_VIEW, this);

  resolveWebviewView(view: vscode.WebviewView): void {
    this.#view = view;
    view.webview.options = ApprovalsView.options;
    view.webview.html = this.#html;
    const visibility = view.onDidChangeVisibility(() => this.#visibility.fire());
    view.onDidDispose(() => {
      visibility.dispose();
      if (this.#view === view) this.#view = undefined;
    });
    this.#visibility.fire();
  }

  // The page's HTML and options (the tests read them even while the panel is hidden).
  get html(): string {
    return this.#html;
  }

  get webviewOptions(): vscode.WebviewOptions {
    return this.#view?.webview.options ?? ApprovalsView.options;
  }

  get badge(): vscode.ViewBadge | undefined {
    return this.#badge;
  }

  get generation(): number {
    return this.#generation;
  }

  // A card of the page now shown, or undefined: a link of an earlier page (or a forged one) names nothing.
  renderedCard(nonce: string, index: number, generation: number): RenderedCard | undefined {
    return generation === this.#generation ? this.#cards.get(`${index}/${nonce}`) : undefined;
  }

  notifyUnavailable(): void {
    void vscode.window.showInformationMessage('This approval request has changed or is no longer available. Check the refreshed Approvals list.');
  }

  focus(root: string, nonce: string): boolean {
    if (!isNonce(nonce) || this.#page.kind !== 'ready' || !this.#page.blocks.some((block) =>
      block.root === root && block.approvals?.kind === 'ready' && block.approvals.doc.items.some((item) =>
        actionableApproval(item) && item.peer === null && item.nonce === nonce))) return false;
    this.#focus = { root, nonce };
    this.#render(this.#page);
    return true;
  }

  async reveal(): Promise<boolean> {
    // VS Code can complete the focus command before it creates or shows the webview.
    let resolveVisible!: (visible: boolean) => void;
    const visible = new Promise<boolean>((resolve) => { resolveVisible = resolve; });
    const change = this.onDidChangeVisibility(() => {
      if (this.visible) resolveVisible(true);
    });
    const timeout = setTimeout(() => resolveVisible(false), 5000);
    try {
      await vscode.commands.executeCommand(`${APPROVALS_VIEW}.focus`);
      return this.visible || await visible;
    } finally {
      change.dispose();
      clearTimeout(timeout);
    }
  }

  previewArgs(position: unknown, index: unknown, generation: unknown): [string, number, number] | undefined {
    if (this.#page.kind !== 'ready' || this.#generation !== generation
      || typeof position !== 'number' || !Number.isSafeInteger(position) || position < 0) return;
    const block = this.#page.blocks.find((candidate) => candidate.index === index);
    const item = block?.approvals?.kind === 'ready' ? block.approvals.doc.items[position] : undefined;
    if (item && block && item.peer === null && this.renderedCard(item.nonce, block.index, this.#generation)) {
      return [item.nonce, block.index, this.#generation];
    }
    return undefined;
  }

  showHistory(): vscode.WebviewPanel {
    if (this.#history) {
      this.#history.reveal();
      return this.#history;
    }
    const panel = this.#history = vscode.window.createWebviewPanel('bioSteward.approvalsHistory', 'Approval History',
      vscode.ViewColumn.Active, { enableScripts: false, localResourceRoots: [] });
    panel.webview.html = approvalsHtml(this.#page, 0, undefined, true);
    panel.onDidDispose(() => { this.#history = undefined; });
    return panel;
  }

  #render(page: ApprovalsPage): void {
    const now = Date.now();
    const html = approvalsHtml(page, this.#generation, this.#focus, false, now);
    this.#page = page;
    this.#cards = renderedCards(page);
    if (html !== this.#html) {
      this.#html = approvalsHtml(page, ++this.#generation, this.#focus, false, now);
      if (this.#view) this.#view.webview.html = this.#html;
    }
    if (this.#history) this.#history.webview.html = approvalsHtml(page, 0, undefined, true, now);
  }

  // Every project, in the Today order (one block each, never mixed). The links carry each project's index in
  // `projects`, the order the session holds them in.
  async update(projects: readonly Project[], trusted: boolean): Promise<void> {
    const update = ++this.#updates;
    let page: ApprovalsPage;
    let needsAction = 0;
    const old = projects.find((project) => project.state.cli.kind === 'too-old')?.state.cli;
    if (!trusted) page = { kind: 'untrusted' };
    else if (old?.kind === 'too-old') page = { kind: 'too-old', minimum: old.minimum };
    else if (!projects.length) page = { kind: 'none' };
    else {
      const ordered = orderProjects(projects.filter((project) => project.state.trusted), (project) => project.state.audit);
      const blocks = await Promise.all(ordered.map(async (project): Promise<ApprovalsBlock> => {
        return {
          root: project.root, name: project.name, index: projects.indexOf(project), approvals: project.state.approvals,
          payloads: await this.#payloads(project.root, project.state.approvals),
          passkey: project.canSignWithPasskey,
        };
      }));
      page = { kind: 'ready', blocks };
      needsAction = blocks.reduce((sum, block) => sum + actionCount(block.approvals), 0);
    }
    if (update !== this.#updates) return;
    this.#render(page);
    this.#badge = needsAction ? { value: needsAction, tooltip: `${needsAction} ${needsAction === 1 ? 'needs' : 'need'} action` } : undefined;
  }

  async #payloads(root: string, state: ApprovalsState | undefined): Promise<ReadonlyMap<string, PayloadRead>> {
    if (state?.kind !== 'ready') return new Map();
    const known = this.#reads.get(state);
    if (known) return known;
    const reads = new Map<string, PayloadRead>();
    const code = await readQueueCode(root);
    for (const item of state.doc.items) {
      if (item.peer !== null || !isNonce(item.nonce) || reads.has(item.nonce)) continue;
      const read = await payloadRead(root, item.nonce, state.doc, code);
      if (read) reads.set(item.nonce, read);
    }
    this.#reads.set(state, reads);
    return reads;
  }

  dispose(): void {
    this.#visibility.dispose();
    this.#history?.dispose();
    this.#registration.dispose();
  }
}

// The read-only documents **View exactly what you are approving** opens: the payload text exactly as read.
export class PayloadDocuments implements vscode.TextDocumentContentProvider, vscode.Disposable {
  readonly #texts = new Map<string, string>();
  readonly #changed = new vscode.EventEmitter<vscode.Uri>();
  readonly onDidChange = this.#changed.event;
  readonly #registration = vscode.workspace.registerTextDocumentContentProvider(PAYLOAD_SCHEME, this);

  provideTextDocumentContent(uri: vscode.Uri): string {
    return this.#texts.get(uri.toString()) ?? '';
  }

  // The URI shows a friendly tab name. Its query carries the canonical root, full nonce and SHA-256,
  // so two projects of the same name, or a request that changed,
  // never share (or update) one document (U09).
  set(project: string, canonicalRoot: string, nonce: string, sha256: string, text: string): vscode.Uri {
    const uri = vscode.Uri.from({
      scheme: PAYLOAD_SCHEME, path: `/${project.replaceAll('/', '∕')}/Approval request.txt`,
      query: new URLSearchParams({ root: canonicalRoot, nonce, sha256 }).toString(),
    });
    this.#texts.set(uri.toString(), text);
    this.#changed.fire(uri);
    return uri;
  }

  dispose(): void {
    this.#registration.dispose();
    this.#changed.dispose();
  }
}

// A card the link names, found again on the page now shown and in a fresh `authorize pending` read of that project,
// with its payload read now (twice, around the queue read).
interface Card {
  readonly project: Project;
  readonly canonicalRoot: string;
  readonly payload: Extract<PayloadText, { kind: 'read' }>;
  readonly binding: Binding;
  readonly item: PendingItem;
}

async function findCard(projects: readonly Project[], view: ApprovalsView, nonce: unknown, index: unknown, generation: unknown,
  log?: (text: string) => void, shown?: RenderedCard): Promise<Card | undefined> {
  if (!vscode.workspace.isTrusted || !isNonce(nonce) || typeof index !== 'number' || !Number.isSafeInteger(index)
    || index < 0 || index >= projects.length || typeof generation !== 'number' || !Number.isSafeInteger(generation)) {
    log?.('Approvals: a card link with an invalid nonce, project index or page generation was ignored');
    return undefined;
  }
  const project = projects[index];
  const nothing = (why: string): undefined => {
    log?.(`[${project.name}] Approvals: ${nonce.slice(0, 12)} ${why}; nothing done`);
    return undefined;
  };
  const rendered = shown ?? view.renderedCard(nonce, index, generation);
  if (!rendered || rendered.root !== project.root) return nothing('is not a card of the page now shown');
  if (!project.state.trusted || !project.cliPath) return undefined;
  const before = await readPendingPayload(project.root, nonce);
  if (before.kind !== 'read') return nothing(`cannot be read: the payload file ${before.reason}`);
  if (before.sha256 !== rendered.sha256) return nothing('changed since the card was drawn (another SHA-256)');
  // A background read (the file watcher's, after a payload file changed) can supersede this one, which then returns
  // no state: read again, at most twice. A failed read is still refused, and the SHA-256 is compared below.
  let fresh = await project.refreshApprovals();
  for (let attempt = 0; fresh === undefined && attempt < 2 && project.state.trusted && project.cliPath; attempt++) {
    fresh = await project.refreshApprovals();
  }
  if (fresh?.kind !== 'ready') return nothing('could not be checked against a fresh approval queue');
  const payload = await readPendingPayload(project.root, nonce);
  if (payload.kind !== 'read' || payload.sha256 !== before.sha256) return nothing('changed while the queue was read');
  const canonicalRoot = await realpath(project.root).catch(() => undefined);
  if (!canonicalRoot) return nothing('cannot be shown: the project folder cannot be read');
  const binding = bindJsonCard(fresh.doc, await readQueueCode(project.root), nonce, payload.sha256, payload.text);
  const matches = fresh.doc.items.filter((item) => item.nonce === nonce);
  const item = matches.length === 1 ? matches[0] : undefined;
  if (!item || !actionableApproval(item) || item.peer !== null || item.payload_sha256 !== payload.sha256
    || !isDeepStrictEqual(item, rendered.item)) return nothing('changed or is no longer waiting in the queue');
  if (!vscode.workspace.isTrusted || !project.state.trusted || !project.cliPath) return;
  return { project, canonicalRoot, payload, binding, item };
}

export async function approvalUnavailable(projects: readonly Project[], view: ApprovalsView, index: unknown): Promise<void> {
  if (!vscode.workspace.isTrusted) return;
  view.notifyUnavailable();
  const project = typeof index === 'number' && Number.isSafeInteger(index) ? projects[index] : undefined;
  if (project?.state.trusted && project.cliPath) await project.refreshApprovals();
  await view.update(projects, vscode.workspace.isTrusted);
}

export async function showApprovalSummary(projects: readonly Project[], view: ApprovalsView, details: DetailsView,
  position: unknown, index: unknown, generation: unknown, log?: (text: string) => void): Promise<vscode.Uri | undefined> {
  const args = view.previewArgs(position, index, generation);
  const card = args && await findCard(projects, view, ...args, log);
  if (!args || !card) {
    await approvalUnavailable(projects, view, index);
    return;
  }
  const { title, lines, payloadLabel } = approvalSummary(card.item, card.project.name);
  return details.showSummary(title, lines, {
    label: payloadLabel, open: () => vscode.commands.executeCommand(VIEW_PAYLOAD_COMMAND, ...args),
  });
}

// View exactly what you are approving: the payload, read now from the file, unchanged, in a read-only document.
export async function viewPayload(projects: readonly Project[], view: ApprovalsView, documents: PayloadDocuments, nonce: unknown,
  index: unknown, generation: unknown, log?: (text: string) => void): Promise<{ uri: vscode.Uri; text: string } | undefined> {
  const card = await findCard(projects, view, nonce, index, generation, log);
  if (!card) {
    if (isNonce(nonce)) await approvalUnavailable(projects, view, index);
    return;
  }
  const uri = documents.set(card.project.name, card.canonicalRoot, card.payload.nonce, card.payload.sha256, card.payload.text);
  const document = await vscode.workspace.openTextDocument(uri);
  await vscode.languages.setTextDocumentLanguage(document, 'plaintext');
  await vscode.window.showTextDocument(document, { preview: true });
  log?.(`[${card.project.name}] Opened .steward/pending/${card.payload.nonce}.txt (SHA-256 ${card.payload.sha256})`);
  vscode.window.setStatusBarMessage('Bio-STEWARD: Showing the read-only approval request from disk.', 15000);
  return { uri, text: card.payload.text };
}

export type { SignDetails };

// The modal, the typed name and the terminal. Replaced only through the test API (Test mode).
export interface SigningHooks {
  confirm?: (details: SignDetails) => Promise<boolean>;
  typeName?: (action: string) => Promise<string | undefined>;
  openTerminal?: (options: vscode.TerminalOptions) => vscode.Terminal;
}

export interface SigningOutcome {
  readonly project: Project;
  readonly line: string;
  readonly terminal: vscode.Terminal;
}

export async function confirmSigning(details: SignDetails): Promise<boolean> {
  const dialog = signDialog(details);
  const answer = await vscode.window.showWarningMessage(dialog.title, { modal: true, detail: dialog.detail.join('\n') }, SIGN_BUTTON);
  return answer === SIGN_BUTTON;
}

export async function typeActionName(action: string): Promise<string | undefined> {
  const box = typedNamePrompt(action);
  return vscode.window.showInputBox({
    title: box.title,
    prompt: box.prompt,
    placeHolder: action,
    ignoreFocusOut: true,
    validateInput: (value) => (value === action ? undefined : box.mismatch),
  });
}

// ✍ Sign. Returns the terminal it opened, or undefined when nothing ran (a forged or stale link, a card the fresh
// queue does not bind, a declined modal, a wrong name, a changed payload).
export async function signCard(projects: readonly Project[], view: ApprovalsView, nonce: unknown, index: unknown,
  generation: unknown, hooks: SigningHooks = {}, log?: (text: string) => void): Promise<SigningOutcome | undefined> {
  const card = await findCard(projects, view, nonce, index, generation, log);
  if (!card) return undefined;
  const { project, payload, binding } = card;
  if (binding.kind !== 'bound') {
    log?.(`[${project.name}] Approvals: ${payload.nonce.slice(0, 12)} is display-only (${binding.reason}); nothing done`);
    return undefined;
  }
  const cli = project.cliPath;
  if (!cli) return undefined;
  const command = boundSigningCommand(cli, binding.item.nonce, binding.item.payload_sha256, project.root);
  const { action, summary, expires } = binding.fields;
  const details: SignDetails = { project: project.name, action, summary, expires, nonce: binding.item.nonce,
    sha256: payload.sha256, line: command.line, cliCommand: binding.signCommand };
  if (!await (hooks.confirm ?? confirmSigning)(details)) return undefined;
  if (needsTypedName(action) && await (hooks.typeName ?? typeActionName)(action) !== action) return undefined;
  // The world may have changed while the modal was open: run only if the project, its CLI and the bytes shown stand.
  if (!vscode.workspace.isTrusted || !project.state.trusted || project.cliPath !== cli) return undefined;
  const fresh = await findCard(projects, view, nonce, index, generation, log,
    { root: project.root, nonce: payload.nonce, sha256: payload.sha256, item: card.item });
  if (fresh?.binding.kind !== 'bound' || fresh.project !== project || project.cliPath !== cli) {
    await approvalUnavailable(projects, view, index);
    return;
  }
  const open = hooks.openTerminal ?? ((options: vscode.TerminalOptions) => vscode.window.createTerminal(options));
  // strictEnv: the environment is exactly this object; VS Code adds neither terminal.integrated.env.* nor any
  // extension's environment collection (U08's first high finding).
  const terminal = open({
    name: `Sign approval · ${project.name}`, cwd: project.root, shellPath: command.program, shellArgs: [...command.args],
    env: { ...signingEnvironment(process.env) }, strictEnv: true, isTransient: true,
  });
  terminal.show(false);
  return { project, line: command.line, terminal };
}


// 1.4.0 of the CLI. Sign with passkey: the modal, the typed name, the browser (or the clipboard), the code box.
// Replaced only through the test API (Test mode).
export interface PasskeyHooks {
  choose?: (details: PasskeyDetails) => Promise<PasskeyStep | undefined>;
  typeName?: (action: string) => Promise<string | undefined>;
  openPage?: (url: string) => Promise<boolean>;
  copyLink?: (url: string) => Promise<void>;
  // `signed`: the page brought the signature back by itself, so the box closes (CLI 1.8.0).
  askCode?: (nonce: string, signed?: AbortSignal) => Promise<string | undefined>;
  // What the person is told at the end (the tool's own words on a refusal).
  tell?: (kind: 'stored' | 'refused', text: string) => void;
}

export interface PasskeyOutcome {
  readonly project: Project;
  readonly step: PasskeyStep;
  // The link that was opened or copied; undefined when the person brought a code.
  readonly url?: string;
  readonly result: RunResult;
}

export async function choosePasskeyStep(details: PasskeyDetails): Promise<PasskeyStep | undefined> {
  const dialog = passkeyDialog(details);
  const answer = await vscode.window.showWarningMessage(dialog.title, { modal: true, detail: dialog.detail.join('\n') },
    PASSKEY_OPEN_BUTTON, PASSKEY_COPY_BUTTON, PASSKEY_CODE_BUTTON);
  return answer === PASSKEY_OPEN_BUTTON ? 'open' : answer === PASSKEY_COPY_BUTTON ? 'copy' : answer === PASSKEY_CODE_BUTTON ? 'code' : undefined;
}

export async function askSigningCode(nonce: string, signed?: AbortSignal): Promise<string | undefined> {
  const box = signingCodePrompt(Boolean(signed));
  if (signed?.aborted) return undefined;
  const close = new vscode.CancellationTokenSource();
  signed?.addEventListener('abort', () => close.cancel(), { once: true });
  return vscode.window.showInputBox({
    title: box.title, prompt: box.prompt, placeHolder: 'SP1.…', ignoreFocusOut: true,
    validateInput: (value) => (!signingCode(value) ? box.mismatch : codeNonce(value) !== nonce ? box.another : undefined),
  }, close.token);
}

function tellPasskey(kind: 'stored' | 'refused', text: string): void {
  if (kind === 'stored') void vscode.window.showInformationMessage(text);
  else void vscode.window.showErrorMessage(text);
}

// Sign with passkey. Returns undefined when nothing ran (a forged or stale link, a card the fresh queue does not
// bind, no link, a declined modal, a wrong name, no code, a changed payload).
export async function signCardWithPasskey(projects: readonly Project[], view: ApprovalsView, nonce: unknown, index: unknown,
  generation: unknown, hooks: PasskeyHooks = {}, log?: (text: string) => void): Promise<PasskeyOutcome | undefined> {
  const tell = hooks.tell ?? tellPasskey;
  const card = await findCard(projects, view, nonce, index, generation, log);
  if (!card) return undefined;
  const { project, payload, binding } = card;
  if (binding.kind !== 'bound') {
    log?.(`[${project.name}] Approvals: ${payload.nonce.slice(0, 12)} is display-only (${binding.reason}); nothing done`);
    return undefined;
  }
  const cli = project.cliPath;
  if (!cli || !project.canSignWithPasskey) return undefined;
  const made = await project.passkeyLink(binding.item.nonce);
  const link = made.kind === 'completed' && made.exitCode === 0 ? parsePhoneLink(made.stdout, payload.sha256) : undefined;
  if (!link) {
    const why = made.kind === 'completed' ? toolWords(made.stderr) : '';
    tell('refused', `Bio-STEWARD made no signing link for this request.${why ? ` The command-line tool says: ${why}` : ''} You can still sign in the terminal.`);
    return undefined;
  }
  const warning = made.kind === 'completed' ? toolWords(made.stderr.replace(/^steward: warning: /, '')) : '';
  const { action, summary, expires } = binding.fields;
  const line = `${cli} authorize receive CODE --repo ${project.root}`;
  const back = project.canWaitForPasskey ? waitingPage(link.page) : undefined;
  const details: PasskeyDetails = { project: project.name, action, summary, expires, nonce: binding.item.nonce,
    sha256: payload.sha256, line, page: link.page,
    ...(back ? { waits: { page: back, line: `${cli} authorize phone link ${binding.item.nonce} --wait --minutes 10 --repo ${project.root}` } } : {}), ...(warning ? { warning } : {}) };
  const step = await (hooks.choose ?? choosePasskeyStep)(details);
  if (!step) return undefined;
  if (needsTypedName(action) && await (hooks.typeName ?? typeActionName)(action) !== action) return undefined;
  // The world may have changed while a dialog was open: go on only if the project, its CLI and the bytes shown stand.
  const stands = async (): Promise<boolean> => {
    if (!vscode.workspace.isTrusted || !project.state.trusted || project.cliPath !== cli) return false;
    const fresh = await findCard(projects, view, nonce, index, generation, log,
      { root: project.root, nonce: payload.nonce, sha256: payload.sha256, item: card.item });
    return fresh?.binding.kind === 'bound' && fresh.project === project && project.cliPath === cli;
  };
  if (!await stands()) {
    await approvalUnavailable(projects, view, index);
    return undefined;
  }
  // CLI 1.8.0: Steward waits while the box stands open. Without its link (the page is not there, for example) it is as before.
  const waiting = step === 'open' && back
    ? await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: 'Bio-STEWARD: Preparing the signing link…' },
      () => startWait(project, binding.item.nonce, payload.sha256, back, stands, log)) : undefined;
  if (waiting === 'unavailable') {
    await approvalUnavailable(projects, view, index);
    return undefined;
  }
  try {
    if (step === 'open') {
      const opened = await (hooks.openPage ?? ((url: string) => Promise.resolve(vscode.env.openExternal(vscode.Uri.parse(url, true)))))(waiting?.url ?? link.url);
      if (!opened) {
        tell('refused', 'Bio-STEWARD could not open the signing page in a browser. Choose Copy link and open it yourself.');
        return undefined;
      }
    } else if (step === 'copy') {
      await (hooks.copyLink ?? ((url: string) => Promise.resolve(vscode.env.clipboard.writeText(url))))(link.url);
      vscode.window.setStatusBarMessage('Bio-STEWARD: The signing link is copied. Open it on the device that holds your passkey.', 15000);
    }
    const typed = await (hooks.askCode ?? askSigningCode)(binding.item.nonce, waiting?.signed);
    // The page may bring the signature in the very second in which the person closes the box or pastes the code.
    const brought = async (): Promise<PasskeyOutcome | undefined> => {
      const result = await waiting?.settled();
      if (!waiting || !result) return undefined;
      tell('stored', `Bio-STEWARD: ${toolWords(result.stdout.slice(result.stdout.indexOf('\nsigned ') + 1)) || 'the signature is stored'}.`);
      return { project, step, url: waiting.url, result };
    };
    const code = signingCode(typed);
    if (!code || waiting?.signed.aborted) return await brought();
    // The code names its request: one made for another request is never passed on, whatever the box let through.
    if (codeNonce(code) !== binding.item.nonce) {
      tell('refused', `Bio-STEWARD: ${signingCodePrompt().another}`);
      return undefined;
    }
    const result = await project.receivePasskeyCode(code, stands);
    if (result.kind === 'unconfirmed') {
      const stored = await brought();   // the request may be gone because the page has just brought its signature
      if (stored) return stored;
      await approvalUnavailable(projects, view, index);
      return undefined;
    }
    if (result.kind === 'completed' && result.exitCode === 0) {
      tell('stored', `Bio-STEWARD: ${toolWords(result.stdout) || 'the signature is stored'}.`);
    } else {
      const stored = await brought();
      if (stored) return stored;
      const why = result.kind === 'completed' ? toolWords(result.stderr) || `exit ${result.exitCode}` : result.kind;
      tell('refused', `Bio-STEWARD: the code was not accepted. The command-line tool says: ${why}`);
    }
    return { project, step, ...(step === 'code' ? {} : { url: waiting?.url ?? link.url }), result };
  } finally {
    waiting?.stop();
  }
}

export interface PasskeyWait {
  readonly url: string;
  // Fires when the request is signed.
  readonly signed: AbortSignal;
  // What the command-line tool said when the request was signed; it gets three more seconds to say it.
  settled(): Promise<Completed | undefined>;
  stop(): void;
}

type Completed = Extract<RunResult, { kind: 'completed' }>;

// Start `steward authorize phone link NONCE --wait` and hand back its link, or nothing when it gives none.
// 'unavailable': the request no longer stands, so no page may open for it.
export async function startWait(project: Project, nonce: string, sha256: string, page: string, stands: () => Promise<boolean>,
  log?: (text: string) => void): Promise<PasskeyWait | 'unavailable' | undefined> {
  const end = new AbortController();
  const signed = new AbortController();
  const state: { stored?: Completed; gone?: boolean } = {};
  let over: Promise<void> = Promise.resolve();
  const url = await new Promise<string | undefined>((resolve) => {
    const late = setTimeout(() => resolve(undefined), 40_000);
    over = project.waitForPasskey(nonce, stands, (soFar) => {
      const whole = soFar.slice(0, soFar.lastIndexOf('\n') + 1);
      if (!/^\s*https:\/\//m.test(whole)) return;
      const found = parsePhoneLink(whole, sha256, true);
      clearTimeout(late);
      resolve(found?.page === page ? found.url : undefined);   // another link than the one that was named: not this way
    }, end.signal).then((result) => {
      if (result.kind === 'completed' && result.exitCode === 0) { state.stored = result; signed.abort(); }
      else if (result.kind === 'unconfirmed') state.gone = true;
      else if (result.kind === 'completed') log?.(`[${project.name}] The signing page brings nothing back: ${toolWords(result.stderr)}`);
      clearTimeout(late);
      resolve(undefined);
    });
  });
  if (state.gone) return 'unavailable';
  if (!url) { end.abort(); return undefined; }
  return { url, signed: signed.signal, stop: () => end.abort(),
    settled: async () => { await Promise.race([over, new Promise((done) => setTimeout(done, 3000))]); return state.stored; } };
}

export function openApprovalCleanup(project: Project): vscode.Terminal | undefined {
  const program = project.cliPath;
  if (!program || !project.canPruneApprovals || !vscode.workspace.isTrusted) return;
  const terminal = vscode.window.createTerminal({
    name: `Clean up approvals · ${project.name}`, cwd: project.root, shellPath: program, shellArgs: [...authorizePruneArgs()],
    strictEnv: true, env: { ...signingEnvironment(process.env) }, isTransient: true,
  });
  terminal.show();
  return terminal;
}

// 1.4.0 (D1): an approval opens as signing does: the checked program itself, in an environment that no workspace setting
// changes. The program shows each run and asks y or n.
export function openRunApproval(project: Project, ids: readonly string[]): vscode.Terminal | undefined {
  const program = project.cliPath;
  if (!program || !vscode.workspace.isTrusted) return;
  const terminal = vscode.window.createTerminal({ name: 'Approve runs', cwd: project.root, shellPath: program,
    shellArgs: [...approveArgs(ids)], strictEnv: true, env: { ...signingEnvironment(process.env) }, isTransient: true });
  terminal.show();
  return terminal;
}
