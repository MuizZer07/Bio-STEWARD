// P1 Today and P2 "Where am I?" (RELEASE_vscode_0.2.0_SPEC §3). Today is a tree over every open
// project; "Where am I?" is a read-only virtual markdown document holding the page of src/model/today.ts, and
// **Copy as Agent Brief** copies the same page with the handoff cut short. Read-only: the CLI calls are
// `next --format json`, `audit progress --format json` and `timeline --format json`.
import { createHash } from 'node:crypto';
import * as vscode from 'vscode';
import { installCliArgs, INSTALL_TOOLS, pullPeerArgs, upgradeCliArgs } from '../cli/commands';
import {
  BRIEF_HANDOFF_LINES, orderProjects, pendingSummary, whereAmIText, type HandoffInfo,
  type WhereAmIInput,
} from '../model/today';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';
import { copyText } from './clipboard';
import { type InboxEntry } from '../model/inbox';
import { handoffRows, inboxRow, tidyRows, todaySections, unreadRows, type TodayList } from '../model/todaySections';
import { scriptFreeStyle } from '../model/webviewStyle';
import { escapeHtml } from './explain';
import { NodeTree } from './tree';

export const TODAY_VIEW = 'bioSteward.today';
export const TODAY_REFRESH_COMMAND = 'bioSteward.today.refresh';
export const WHERE_AM_I_COMMAND = 'bioSteward.whereAmI';
export const COPY_BRIEF_COMMAND = 'bioSteward.whereAmI.copyBrief';
export const WHERE_SCHEME = 'bio-steward-where';

async function handoffOf(project: Project): Promise<HandoffInfo> {
  return project.readHandoff();
}

export const OPEN_TODAY_LIST_COMMAND = 'bioSteward.today.openList';
export const OPEN_TODAY_LIST_ROW_COMMAND = 'bioSteward.today.openListRow';

export async function offerCliInstall(trusted: () => boolean, update = false): Promise<vscode.Terminal | undefined> {
  if (!trusted()) return;
  const redetect = { label: 'Re-detect' };
  const verb = update ? 'Update' : 'Install';
  const choices = INSTALL_TOOLS.map((tool) => ({ label: `${verb} with ${tool}`, tool }));
  const choice = await vscode.window.showQuickPick([...choices, redetect], {
    title: `${verb} the Bio-STEWARD command-line tool`,
    placeHolder: update ? 'Choose how it was installed, or re-detect it' : 'Choose an installer or re-detect the command-line tool',
  });
  if (!choice || !trusted()) return;
  const installer = choices.find((option) => option === choice);
  if (!installer) {
    await vscode.commands.executeCommand('bioSteward.redetect');
    return;
  }
  const terminal = vscode.window.createTerminal({ name: `${verb} the command-line tool` });
  terminal.show();
  terminal.sendText((update ? upgradeCliArgs : installCliArgs)(installer.tool, process.platform).join(' '), false);
  return terminal;
}

export function stagePull(project: Project, peer: string): vscode.Terminal {
  const terminal = vscode.window.createTerminal({ name: 'Pull messages', cwd: project.root });
  terminal.show();
  terminal.sendText(['steward', ...pullPeerArgs(peer)].join(' '), false);
  return terminal;
}

const LIST_TITLES: Record<TodayList, string> = { handoffs: 'Where you left off', inbox: 'Needs you', tidy: 'Tidy up' };

export class TodayView implements vscode.Disposable {
  readonly tree = new NodeTree();
  readonly #view = this.tree.createView(TODAY_VIEW);
  readonly #panels = new Map<TodayList, vscode.WebviewPanel>();
  #lists: Record<TodayList, readonly ViewNode[]> = { inbox: [], handoffs: [], tidy: [] };
  #trusted = false;
  #inboxVersion?: string;
  #inboxKeys?: ReadonlySet<string>;

  constructor(private readonly firstUse: () => ViewNode | undefined) {}

  update(projects: readonly Project[], trusted: boolean, inbox: readonly InboxEntry[]): void {
    this.#trusted = trusted;
    if (!trusted) {
      this.#lists = { inbox: [], handoffs: [], tidy: [] };
      for (const panel of this.#panels.values()) panel.dispose();
    }
    const now = Date.now();
    const available = trusted ? projects.filter((project) => project.state.trusted && project.cliPath) : [];
    // The count names only rows Today lists, so expanding it never shows fewer.
    const { rows: tidy } = tidyRows(available);
    const handoffs = handoffRows(available);
    const inboxRows = trusted ? inbox.map((entry) => inboxRow(entry, available.length > 1, now)) : [];
    this.#lists = { handoffs, tidy, inbox: inboxRows };
    this.tree.set(todaySections(this.firstUse(), handoffs,
      trusted ? unreadRows(inbox, available.length > 1, now) : [], trusted && inbox.some((entry) => entry.read), tidy, tidy.length));
    for (const [list, panel] of this.#panels) this.#render(list, panel);
  }

  async revealInbox(): Promise<void> {
    const inbox = this.tree.nodes.find((node) => node.kind === 'today-notifications');
    const row = inbox?.children?.[0];
    if (row) {
      await this.#view.reveal(inbox, { expand: true, select: false, focus: false });
      if (this.tree.has(row)) await this.#view.reveal(row, { select: false, focus: true });
    }
  }

  rows(list: TodayList): readonly ViewNode[] {
    return this.#lists[list];
  }

  listRow(input: unknown): ViewNode | undefined {
    if (!this.#trusted || !input || typeof input !== 'object') return;
    const { list, id } = input as { list?: unknown; id?: unknown };
    if (!this.#list(list) || typeof id !== 'string' || !this.#panels.has(list)) return;
    return this.#shown(list).find((row) => row.id === id);
  }

  // A grouped row passes its members, so the tab lists exactly what its Record as noted covers.
  showList(list: unknown, version?: string, keys?: readonly string[]): vscode.WebviewPanel | undefined {
    if (!this.#trusted || !this.#list(list) || !this.#lists[list].length) return;
    if (list === 'inbox') {
      this.#inboxVersion = version;
      this.#inboxKeys = version && keys?.length ? new Set(keys) : undefined;
    }
    const existing = this.#panels.get(list);
    if (existing) {
      this.#render(list, existing);
      existing.reveal();
      return existing;
    }
    const panel = vscode.window.createWebviewPanel('bioSteward.todayList', LIST_TITLES[list], vscode.ViewColumn.Active, {
      enableCommandUris: [OPEN_TODAY_LIST_ROW_COMMAND], enableScripts: false, localResourceRoots: [],
    });
    this.#panels.set(list, panel);
    panel.onDidDispose(() => this.#panels.delete(list));
    this.#render(list, panel);
    return panel;
  }

  #list(list: unknown): list is TodayList {
    return typeof list === 'string' && Object.hasOwn(LIST_TITLES, list);
  }

  #shown(list: TodayList): readonly ViewNode[] {
    const keys = this.#inboxKeys;
    if (list === 'inbox' && keys) return this.#lists.inbox.filter((row) => keys.has(row.id));
    return list === 'inbox' && this.#inboxVersion
      ? this.#lists.inbox.filter((row) => row.code === this.#inboxVersion)
      : this.#lists[list];
  }

  #render(list: TodayList, panel: vscode.WebviewPanel): void {
    const title = list === 'inbox' && this.#inboxVersion ? `Messages about ${this.#inboxVersion}` : LIST_TITLES[list];
    const rows = this.#shown(list).map((row) => {
      const args = encodeURIComponent(JSON.stringify([{ list, id: row.id }]));
      const context = [row.description, row.kind === 'notification-read' ? 'Read' : undefined].filter(Boolean).join(' · ');
      const action = row.contexts?.includes('message-reply') ? { kind: 'reply', label: 'Reply…' }
        : row.contexts?.includes('message-noted') ? { kind: 'noted', label: 'Record as noted' } : undefined;
      const actionArgs = action && encodeURIComponent(JSON.stringify([{ list, id: row.id, action: action.kind }]));
      const hint = row.tooltip ? ` title="${escapeHtml(row.tooltip)}"` : '';
      return `<li><a href="command:${OPEN_TODAY_LIST_ROW_COMMAND}?${escapeHtml(args)}"${hint}>${escapeHtml(row.label)}</a>` +
        (context ? ` <span>${escapeHtml(context)}</span>` : '') +
        (action && actionArgs ? ` <a href="command:${OPEN_TODAY_LIST_ROW_COMMAND}?${escapeHtml(actionArgs)}">${action.label}</a>` : '') + '</li>';
    });
    const contents = rows.length ? `<ul>${rows.join('')}</ul>` : '<p>There is nothing to show right now.</p>';
    const html = `<!doctype html><html lang="en"><head><meta charset="utf-8">${scriptFreeStyle()}<title>${escapeHtml(title)}</title></head>` +
      `<body><h1>${escapeHtml(title)}</h1>${contents}</body></html>`;
    if (panel.webview.html !== html) panel.webview.html = html;
  }

  dispose(): void {
    for (const panel of this.#panels.values()) panel.dispose();
    this.#view.dispose();
    this.tree.dispose();
  }
}

export interface WhereAmIContext {
  readonly gate: (project: Project) => string;
  readonly lastSeen: (project: Project) => string | undefined;
}

// The page as a read-only document, one per project (the query keeps two projects apart, as in Resume).
export class WhereAmIView implements vscode.TextDocumentContentProvider, vscode.Disposable {
  readonly #texts = new Map<string, string>();
  readonly #roots = new Map<string, string>();
  readonly #changed = new vscode.EventEmitter<vscode.Uri>();
  readonly onDidChange = this.#changed.event;
  readonly #registration = vscode.workspace.registerTextDocumentContentProvider(WHERE_SCHEME, this);
  #last: vscode.TextDocument | undefined;

  constructor(private readonly context: WhereAmIContext) {}

  get document(): vscode.TextDocument | undefined {
    return this.#last;
  }

  provideTextDocumentContent(uri: vscode.Uri): string {
    return this.#texts.get(uri.toString()) ?? '';
  }

  // The project a page belongs to (for the Copy as Agent Brief button in the page's title bar).
  rootOf(uri: vscode.Uri): string | undefined {
    return this.#roots.get(uri.toString());
  }

  // Refresh the CLI outputs, then compose. Nothing is written.
  async input(project: Project): Promise<WhereAmIInput> {
    await Promise.all([project.refreshAudit(), project.refreshTimeline(), project.refreshNext()]);
    const { state } = project;
    return {
      root: project.root, name: project.name, trusted: state.trusted, audit: state.audit, timeline: state.timeline, next: state.next,
      handoff: await handoffOf(project), gate: this.context.gate(project), report: state.full,
      lastSeen: this.context.lastSeen(project), now: new Date(),
    };
  }

  async show(project: Project): Promise<vscode.TextDocument> {
    const text = whereAmIText(await this.input(project));
    const uri = vscode.Uri.from({ scheme: WHERE_SCHEME, path: `/${project.name}/Where am I.md`, query: encodeURIComponent(project.root) });
    const key = uri.toString();
    const changed = this.#texts.has(key) && this.#texts.get(key) !== text;
    this.#texts.set(key, text);
    this.#roots.set(key, project.root);
    if (changed) this.#changed.fire(uri);
    const document = await vscode.workspace.openTextDocument(uri);
    // An open page takes the new text asynchronously after the change event; show it only once it has.
    if (document.getText() !== text) await textOf(document, text);
    this.#last = await vscode.languages.setTextDocumentLanguage(document, 'markdown');
    // Read-only page: shown as a Markdown preview, like every Markdown file a panel opens.
    await vscode.commands.executeCommand('markdown.showPreview', uri);
    return this.#last;
  }

  async brief(project: Project): Promise<string> {
    return whereAmIText(await this.input(project), { brief: true, handoffLines: BRIEF_HANDOFF_LINES });
  }

  dispose(): void {
    this.#registration.dispose();
    this.#changed.dispose();
  }
}

function textOf(document: vscode.TextDocument, text: string, ms = 5000): Promise<void> {
  return new Promise((done) => {
    const timer = setTimeout(finish, ms);
    const subscription = vscode.workspace.onDidChangeTextDocument((event) => {
      if (event.document === document && document.getText() === text) finish();
    });
    function finish() {
      clearTimeout(timer);
      subscription.dispose();
      done();
    }
  });
}

// The project a command acts on: the one named by its argument (a root, or a page URI), else the only one, else
// a quick pick with one line per project in the Today order (v0.3 §3).
export async function chooseProject(projects: readonly Project[], argument: unknown, view: WhereAmIView,
  title: string): Promise<Project | undefined> {
  const root = typeof argument === 'string' ? argument : argument instanceof vscode.Uri ? view.rootOf(argument) : undefined;
  const named = projects.find((project) => project.root === root);
  if (named) return named;
  if (projects.length <= 1) return projects[0];
  await Promise.all(projects.flatMap((project) => [project.refreshAudit(), project.refreshNext()]));
  const ordered = orderProjects(projects, (project) => project.state.audit, (project) => project.state.next);
  const picked = await vscode.window.showQuickPick(ordered.map((project) => ({
    label: project.name, description: pendingSummary(project.state.audit), detail: project.root, project,
  })), { title, matchOnDescription: true });
  return picked?.project;
}

export async function copyBrief(project: Project | undefined, view: WhereAmIView): Promise<string | undefined> {
  if (!project) return undefined;
  const text = await view.brief(project);
  await copyText(text);
  void vscode.window.showInformationMessage(`Bio-STEWARD: Agent brief for ${project.name} copied.`);
  return text;
}

// Last visit for the on-demand session summary.

const LAST_SEEN_KEY = 'bioSteward.lastSeen';

// When the extension last saw each project open, kept in the extension's own global state by a hash of the root
// (never in the repository). Updated at start-up and every 30 minutes while the window is open.
export class LastSeen implements vscode.Disposable {
  readonly #timer: ReturnType<typeof setInterval>;
  // The times as they were at start-up, before this session recorded itself.
  readonly #before = new Map<string, string | undefined>();

  constructor(private readonly memento: vscode.Memento, private readonly roots: () => readonly string[]) {
    this.#timer = setInterval(() => void this.touch(), 30 * 60 * 1000);
  }

  static key(root: string): string {
    return createHash('sha256').update(root).digest('hex').slice(0, 16);
  }

  #all(): Record<string, string> {
    const value = this.memento.get<unknown>(LAST_SEEN_KEY);
    return typeof value === 'object' && value !== null ? { ...(value as Record<string, string>) } : {};
  }

  // The time recorded before this session (what "Where am I?" reports as the last open).
  before(root: string): string | undefined {
    return this.#before.has(root) ? this.#before.get(root) : this.#all()[LastSeen.key(root)];
  }

  // Remember the earlier times of `roots` (once per root), then record now for every open project.
  async touch(now = new Date()): Promise<void> {
    const all = this.#all();
    for (const root of this.roots()) {
      if (!this.#before.has(root)) this.#before.set(root, all[LastSeen.key(root)]);
      all[LastSeen.key(root)] = now.toISOString();
    }
    await this.memento.update(LAST_SEEN_KEY, all);
  }

  // For the host tests: set the recorded time of one root, as if from an earlier session.
  async set(root: string, iso: string | undefined): Promise<void> {
    const all = this.#all();
    if (iso === undefined) delete all[LastSeen.key(root)];
    else all[LastSeen.key(root)] = iso;
    this.#before.delete(root);
    await this.memento.update(LAST_SEEN_KEY, all);
  }

  dispose(): void {
    clearInterval(this.#timer);
  }
}

// Wait until a project's CLI detection has ended (ready or not), at most `ms`.
export function detected(project: Project, ms = 60_000): Promise<void> {
  if (project.state.cli.kind !== 'detecting') return Promise.resolve();
  return new Promise((done) => {
    const timer = setTimeout(finish, ms);
    const subscription = project.onDidChange((state) => {
      if (state.cli.kind !== 'detecting') finish();
    });
    function finish() {
      clearTimeout(timer);
      subscription.dispose();
      done();
    }
  });
}
