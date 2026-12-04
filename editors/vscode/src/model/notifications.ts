// E03 (design v0.9 §4; RELEASE_vscode_0.3.0_SPEC E03): the notifications bell, Notifications at the top of Today,
// local per-machine read state keyed by notification ID and content hash, urgent toasts, and details pages.
// Pure: no `vscode` import.
import { createHash } from 'node:crypto';
import Ajv from 'ajv';
import { parseJson } from '../cli/output';
import { newestFirst } from './order';
import type { TodayFields } from './full';

export const NOTIFICATIONS_SCHEMA = 'steward.notifications/0.1';
export const NOTIFICATION_KINDS = Object.freeze([
  'upgrade', 'exchange', 'task_finished', 'task_failed', 'task_waiting', 'approval', 'gate', 'milestone', 'watchdog_stop', 'watchdog_pause',
] as const);

export type NotificationKind = typeof NOTIFICATION_KINDS[number];

// Design v0.9 §4: toasts appear only for these three urgent kinds.
export const URGENT_KINDS: readonly NotificationKind[] = Object.freeze(['gate', 'approval', 'task_failed']);

export function isUrgentKind(kind: NotificationKind): boolean {
  return URGENT_KINDS.includes(kind);
}

export interface NotificationItem extends TodayFields {
  readonly id: string;
  readonly kind: NotificationKind;
  readonly time: string | null;
  readonly source: string;
  readonly title: string;
  readonly state?: string | null;
  readonly command: string;
  readonly urgent: boolean;
}

export interface NotificationsDocument {
  readonly schema: typeof NOTIFICATIONS_SCHEMA;
  readonly tool_version: string;
  readonly now: string;
  readonly days: number;
  readonly items: readonly NotificationItem[];
  readonly notes: readonly string[];
}

export type NotificationsState =
  | { readonly kind: 'none' }
  | { readonly kind: 'loading' }
  | { readonly kind: 'ready'; readonly document: NotificationsDocument }
  | { readonly kind: 'not-configured' | 'unreadable' | 'failed' };

const ajv = new Ajv({ ownProperties: true });
const validateNotifications = ajv.compile<NotificationsDocument>({
  type: 'object',
  required: ['schema', 'tool_version', 'now', 'days', 'items', 'notes'],
  properties: {
    schema: { const: NOTIFICATIONS_SCHEMA },
    tool_version: { type: 'string', minLength: 1, maxLength: 128 },
    now: { type: 'string', minLength: 1, maxLength: 128 },
    days: { type: 'integer' },
    notes: { type: 'array', maxItems: 500, items: { type: 'string', maxLength: 1000 } },
    items: {
      type: 'array',
      maxItems: 1000,
      items: {
        type: 'object',
        required: ['id', 'kind', 'time', 'source', 'title', 'command', 'urgent'],
        properties: {
          id: { type: 'string', minLength: 1, maxLength: 300 },
          kind: { enum: [...NOTIFICATION_KINDS] },
          time: { type: ['string', 'null'], maxLength: 128 },
          source: { type: 'string', maxLength: 500 },
          title: { type: 'string', maxLength: 1000 },
          state: { type: ['string', 'null'], maxLength: 128 },
          command: { type: 'string', maxLength: 500 },
          urgent: { type: 'boolean' },
        },
      },
    },
  },
});

export function parseNotifications(stdout: string): NotificationsDocument | undefined {
  const parsed = parseJson(stdout, validateNotifications);
  return parsed.kind === 'valid' ? parsed.value : undefined;
}

// ── Local per-machine read state (ID + content hash) ──────────────────────────────────────────────────────────

export const MAX_READ_ENTRIES = 2000;

// Map of `<projectKey>/<item.id>` -> `<contentHash>`.
export type ReadState = Readonly<Record<string, string>>;

export function projectKey(root: string): string {
  return createHash('sha256').update(root).digest('hex').slice(0, 16);
}

export function notificationKey(root: string, id: string): string {
  return `${projectKey(root)}/${id}`;
}

// The key already identifies the item. Hash the fields that describe its current state and next action.
const CONTENT_HASH_PREFIX = 'v2:';
export function notificationContentHash(item: NotificationItem): string {
  const payload = JSON.stringify([item.kind, item.title, item.state, item.command]);
  return CONTENT_HASH_PREFIX + createHash('sha256').update(payload).digest('hex');
}

export function isNotificationRead(state: ReadState, root: string, item: NotificationItem): boolean {
  return state[notificationKey(root, item.id)] === notificationContentHash(item);
}

function capState(entries: Record<string, string>, max = MAX_READ_ENTRIES): ReadState {
  const keys = Object.keys(entries);
  if (keys.length <= max) return Object.freeze(entries);
  const trimmed: Record<string, string> = {};
  for (const key of keys.slice(keys.length - max)) trimmed[key] = entries[key];
  return Object.freeze(trimmed);
}

export function sanitizeReadState(raw: unknown): ReadState {
  if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) return Object.freeze({});
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
    if (typeof value === 'string' && /^v2:[0-9a-f]{64}$/.test(value)) out[key] = value;
  }
  return capState(out);
}

export function markNotificationsRead(
  state: ReadState,
  entries: readonly { readonly root: string; readonly item: NotificationItem }[],
): { readonly state: ReadState; readonly changed: boolean } {
  let changed = false;
  const next: Record<string, string> = { ...state };
  for (const { root, item } of entries) {
    const key = notificationKey(root, item.id);
    const hash = notificationContentHash(item);
    if (next[key] !== hash) {
      delete next[key];
      next[key] = hash;
      changed = true;
    }
  }
  return { state: changed ? capState(next) : state, changed };
}

export function markNotificationUnread(
  state: ReadState,
  root: string,
  id: string,
): { readonly state: ReadState; readonly changed: boolean } {
  const key = notificationKey(root, id);
  if (!(key in state)) return { state, changed: false };
  const next: Record<string, string> = { ...state };
  delete next[key];
  return { state: Object.freeze(next), changed: true };
}

// ── Project-scoped notifications and ordering ────────────────────────────────────────────────────────────────

export interface ProjectNotification {
  readonly root: string;
  readonly project: string;
  readonly item: NotificationItem;
  readonly key: string;
  readonly hash: string;
  readonly read: boolean;
}

export interface NotificationsInput {
  readonly root: string;
  readonly name: string;
  readonly trusted: boolean;
  readonly state: NotificationsState | undefined;
}

export function projectNotifications(input: NotificationsInput, readState: ReadState): ProjectNotification[] {
  if (!input.trusted || input.state?.kind !== 'ready') return [];
  return input.state.document.items.map((item) => {
    const key = notificationKey(input.root, item.id);
    const hash = notificationContentHash(item);
    return {
      root: input.root,
      project: input.name,
      item,
      key,
      hash,
      read: readState[key] === hash,
    };
  });
}

// Unread first (newest first), then read (newest first). Never mutates the input.
export function orderNotifications<T extends ProjectNotification>(entries: readonly T[]): T[] {
  const unread = newestFirst(entries.filter((entry) => !entry.read), (e) => e.item.time, (e) => e.item.id);
  const read = newestFirst(entries.filter((entry) => entry.read), (e) => e.item.time, (e) => e.item.id);
  return [...unread, ...read];
}

export function collectNotifications(inputs: readonly NotificationsInput[], readState: ReadState): ProjectNotification[] {
  return orderNotifications(inputs.flatMap((input) => projectNotifications(input, readState)));
}

// Which notifications should trigger a VS Code toast right now:
// - only when toasts are enabled;
// - only unread items (a read item never toasts again);
// - only the three urgent kinds (`gate`, `approval`, `task_failed`) with `item.urgent === true`;
// - not already toasted for this `(key, hash)` (a changed item has a new hash and can toast again).
export function urgentToToast<T extends ProjectNotification>(
  entries: readonly T[],
  toasted: Readonly<Record<string, string>>,
  toastsEnabled: boolean,
): T[] {
  if (!toastsEnabled) return [];
  return orderNotifications(entries).filter((entry) =>
    !entry.read && entry.item.urgent && isUrgentKind(entry.item.kind) && toasted[entry.key] !== entry.hash);
}

// ── Status-bar bell model ────────────────────────────────────────────────────────────────────────────────────

export interface BellView {
  readonly visible: boolean;
  readonly unread: number;
  readonly total: number;
  readonly urgentUnread: number;
  readonly text: string;
  readonly tooltip: readonly string[];
  readonly accessibility: string;
  readonly tone?: 'warning';
}

export function bellStatusView(
  entries: readonly ProjectNotification[],
  options: { readonly trusted: boolean; readonly hasProjects: boolean; readonly hasReady: boolean },
): BellView {
  if (!options.trusted || !options.hasProjects || !options.hasReady) {
    return { visible: false, unread: 0, total: 0, urgentUnread: 0, text: '', tooltip: [], accessibility: '' };
  }
  const ordered = orderNotifications(entries);
  const unreadItems = ordered.filter((e) => !e.read);
  const unread = unreadItems.length;
  const urgentUnread = unreadItems.filter((e) => e.item.urgent && isUrgentKind(e.item.kind)).length;
  const accessibility = `${unread} unread Bio-STEWARD ${unread === 1 ? 'item' : 'items'}`;
  const text = unread ? `$(bell-dot) ${unread}` : '';
  const tooltip = unread ? [accessibility, 'Open Today.'] : [];
  return {
    visible: unread > 0,
    unread,
    total: ordered.length,
    urgentUnread,
    text,
    tooltip,
    accessibility,
    tone: urgentUnread > 0 ? 'warning' : undefined,
  };
}
