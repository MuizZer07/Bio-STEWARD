// The bell and Today share one inbox and local read state.
import * as vscode from 'vscode';
import {
  bellStatusView, markNotificationsRead, markNotificationUnread,
  sanitizeReadState, urgentToToast, type BellView, type NotificationItem, type NotificationKind, type ReadState,
} from '../model/notifications';
import { inboxEntries, inboxTitle, type InboxEntry } from '../model/inbox';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';

export const OPEN_BELL_COMMAND = 'bioSteward.notifications.openBell';
export const MARK_READ_COMMAND = 'bioSteward.notifications.markRead';
export const MARK_UNREAD_COMMAND = 'bioSteward.notifications.markUnread';
export const MARK_ALL_READ_COMMAND = 'bioSteward.notifications.markAllRead';
export const OPEN_NOTIFICATION_DETAILS_COMMAND = 'bioSteward.notifications.openDetails';

const READ_STATE_KEY = 'bioSteward.notifications.read';

// Local, per-machine read state kept in VS Code globalState (never written to the repository).
// Each entry maps `<projectKey>/<notification.id>` -> `<contentHash>`.
export class NotificationsReadStore implements vscode.Disposable {
  #state: ReadState;
  readonly #changed = new vscode.EventEmitter<ReadState>();
  readonly onDidChange = this.#changed.event;

  constructor(private readonly memento: vscode.Memento) {
    this.#state = sanitizeReadState(memento.get<unknown>(READ_STATE_KEY));
  }

  get state(): ReadState {
    return this.#state;
  }

  async markRead(entries: readonly { readonly root: string; readonly item: NotificationItem }[]): Promise<boolean> {
    const result = markNotificationsRead(this.#state, entries);
    if (!result.changed) return false;
    this.#state = result.state;
    await this.memento.update(READ_STATE_KEY, this.#state);
    this.#changed.fire(this.#state);
    return true;
  }

  async markUnread(root: string, ids: readonly string[]): Promise<boolean> {
    const state = ids.reduce((current, id) => markNotificationUnread(current, root, id).state, this.#state);
    if (state === this.#state) return false;
    this.#state = state;
    await this.memento.update(READ_STATE_KEY, this.#state);
    this.#changed.fire(this.#state);
    return true;
  }

  // For tests: reset the persisted read state cleanly.
  async clear(): Promise<void> {
    this.#state = Object.freeze({});
    await this.memento.update(READ_STATE_KEY, this.#state);
    this.#changed.fire(this.#state);
  }

  dispose(): void {
    this.#changed.dispose();
  }
}

export interface ShownToast {
  readonly root: string;
  readonly project: string;
  readonly id: string;
  readonly kind: NotificationKind;
  readonly title: string;
  readonly hash: string;
}

export class NotificationsBell implements vscode.Disposable {
  readonly #item = vscode.window.createStatusBarItem('bioSteward.notifications', vscode.StatusBarAlignment.Left, 47);
  #view: BellView = bellStatusView([], { trusted: false, hasProjects: false, hasReady: false });
  readonly #toasted: Record<string, string> = {};
  readonly #shownToasts: ShownToast[] = [];

  constructor(
    readonly readStore: NotificationsReadStore,
    private readonly open: (entry: InboxEntry) => Promise<vscode.Uri | true | undefined>,
    private readonly hasVisited: (root: string) => boolean,
  ) {
    this.#item.name = 'Bio-STEWARD notifications';
    this.#item.command = { command: OPEN_BELL_COMMAND, title: 'Open Today' };
  }

  get view(): BellView {
    return this.#view;
  }

  get text(): string | undefined {
    return this.#view.visible ? this.#item.text : undefined;
  }

  get shownToasts(): readonly ShownToast[] {
    return this.#shownToasts;
  }

  // Machine-scoped setting: a repository cannot mute urgent toasts.
  toastsEnabled(): boolean {
    const inspected = vscode.workspace.getConfiguration('bioSteward').inspect<boolean>('notifications.toasts');
    return inspected?.globalValue ?? true;
  }

  // For tests: clear session toast memory so a test can observe toasts from a clean slate.
  resetToasts(): void {
    for (const key of Object.keys(this.#toasted)) delete this.#toasted[key];
    this.#shownToasts.length = 0;
  }

  entriesOf(projects: readonly Project[], trusted: boolean): InboxEntry[] {
    if (!trusted) return [];
    return inboxEntries(projects.map((project) => ({
      root: project.root, name: project.name, trusted: project.state.trusted && Boolean(project.cliPath),
      state: project.state.notifications, next: project.state.next,
    })), this.readStore.state);
  }

  update(projects: readonly Project[], trusted: boolean): InboxEntry[] {
    const entries = this.entriesOf(projects, trusted);
    const hasReady = entries.length > 0;
    const view = bellStatusView(entries, { trusted, hasProjects: projects.length > 0, hasReady });
    this.#view = view;
    if (!view.visible) {
      this.#item.hide();
      return entries;
    }
    this.#item.text = view.text;
    const tooltip = new vscode.MarkdownString(undefined, false);
    tooltip.isTrusted = false;
    tooltip.supportHtml = false;
    view.tooltip.forEach((line, i) => {
      if (i) tooltip.appendMarkdown('\n\n');
      tooltip.appendText(line);
    });
    this.#item.tooltip = tooltip;
    this.#item.accessibilityInformation = { label: view.accessibility };
    this.#item.backgroundColor = view.tone === 'warning'
      ? new vscode.ThemeColor('statusBarItem.warningBackground')
      : undefined;
    this.#item.show();

    const toToast = urgentToToast(entries, this.#toasted, this.toastsEnabled());
    for (const entry of toToast) {
      this.#toasted[entry.key] = entry.hash;
      if (!this.hasVisited(entry.root)) continue;
      const record: ShownToast = {
        root: entry.root, project: entry.project, id: entry.item.id, kind: entry.item.kind,
        title: entry.item.title, hash: entry.hash,
      };
      this.#shownToasts.push(record);
      if (this.#shownToasts.length > 200) this.#shownToasts.splice(0, this.#shownToasts.length - 200);
      const prefix = projects.length > 1 ? `[${entry.project}] ` : '';
      void vscode.window.showWarningMessage(
        `Bio-STEWARD: ${prefix}${inboxTitle(entry)}`,
        'Open Item',
        'Mark Read',
      ).then(async (choice) => {
        if (choice === 'Open Item') {
          await this.openToast(projects, trusted, record);
        } else if (choice === 'Mark Read') {
          await this.#markRead([entry]);
        }
      });
    }
    return entries;
  }

  findEntry(projects: readonly Project[], trusted: boolean, target: unknown): InboxEntry | undefined {
    const resolved = notificationTarget(target);
    if (!resolved) return undefined;
    return this.entriesOf(projects, trusted).find((entry) => entry.root === resolved.root
      && (entry.item.id === resolved.id || entry.legacy?.id === resolved.id));
  }

  openToast(projects: readonly Project[], trusted: boolean, toast: ShownToast): Promise<vscode.Uri | undefined> | undefined {
    const target = { root: toast.root, id: toast.id };
    const entry = this.findEntry(projects, trusted, target);
    if (entry?.hash === toast.hash) return this.openDetails(projects, trusted, target);
    return undefined;
  }

  async openDetails(projects: readonly Project[], trusted: boolean, target: unknown): Promise<vscode.Uri | undefined> {
    if (!trusted) return;
    const entry = this.findEntry(projects, trusted, target);
    if (!entry) return;
    const opened = await this.open(entry);
    if (opened && !entry.read) await this.#markRead([entry]);
    return opened === true ? undefined : opened;
  }

  async markRead(projects: readonly Project[], trusted: boolean, target: unknown): Promise<boolean> {
    if (!trusted) return false;
    const entry = this.findEntry(projects, trusted, target);
    if (!entry) return false;
    const changed = await this.#markRead([entry]);
    this.update(projects, trusted);
    return changed;
  }

  async markUnread(projects: readonly Project[], trusted: boolean, target: unknown): Promise<boolean> {
    if (!trusted) return false;
    const entry = this.findEntry(projects, trusted, target);
    if (!entry) return false;
    const ids = entry.readItems.map((item) => item.id);
    if (entry.legacy) ids.push(entry.legacy.id);
    const changed = await this.readStore.markUnread(entry.root, ids);
    this.update(projects, trusted);
    return changed;
  }

  async markAllRead(projects: readonly Project[], trusted: boolean, target?: unknown): Promise<boolean> {
    if (!trusted) return false;
    const root = rootTarget(target);
    const scope = root ? projects.filter((p) => p.root === root) : projects;
    const entries = this.entriesOf(scope, trusted);
    const changed = await this.#markRead(entries);
    this.update(projects, trusted);
    return changed;
  }

  #markRead(entries: readonly InboxEntry[]): Promise<boolean> {
    return this.readStore.markRead(entries.flatMap(({ root, readItems }) => readItems.map((item) => ({ root, item }))));
  }

  dispose(): void {
    this.#item.dispose();
  }
}

function notificationTarget(input: unknown): { root: string; id: string } | undefined {
  if (typeof input !== 'object' || input === null) return undefined;
  const candidate = input as Partial<ViewNode> & { root?: unknown; id?: unknown };
  if (typeof candidate.root === 'string' && typeof candidate.notificationId === 'string') {
    return { root: candidate.root, id: candidate.notificationId };
  }
  if (typeof candidate.root === 'string' && typeof candidate.id === 'string' && !candidate.kind) {
    return { root: candidate.root, id: candidate.id };
  }
  return undefined;
}

function rootTarget(input: unknown): string | undefined {
  if (typeof input === 'string') return input;
  if (typeof input === 'object' && input !== null && typeof (input as { root?: unknown }).root === 'string') {
    return (input as { root: string }).root;
  }
  return undefined;
}
