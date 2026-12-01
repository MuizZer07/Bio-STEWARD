import type { FullRead, NextDocument, NextEntry } from './full';
import { isNotificationRead, isUrgentKind, notificationContentHash, notificationKey, type NotificationItem,
  type NotificationKind, type NotificationsInput, type ProjectNotification, type ReadState } from './notifications';
import { newestFirst, whenMs } from './order';
import { SPRINT_DIR } from './sprint';
import { projectRelativePath, todayAction } from './todayActions';

export interface InboxInput extends NotificationsInput {
  readonly next?: FullRead<NextDocument>;
}

export interface InboxEntry extends ProjectNotification {
  readonly path?: string;
  readonly fallbackPath?: string;
  readonly checks: boolean;
  readonly readItems: readonly NotificationItem[];
  readonly legacy?: NotificationItem;
}

const kindOf = (kind: string): NotificationKind | 'decision' | 'task_review' | undefined => {
  switch (kind) {
    case 'signature': return 'approval';
    case 'task_done': return 'task_finished';
    case 'decision': case 'task_review': case 'approval': case 'exchange': case 'gate': case 'upgrade':
    case 'milestone': case 'task_failed': case 'task_finished': case 'task_waiting': return kind;
    default: return undefined;
  }
};

function fromNext(entry: NextEntry): NotificationItem | undefined {
  const kind = kindOf(entry.kind);
  if (!kind) return;
  // Decision and review rows have no corresponding notification on the 1.0 CLI.
  return { ...entry, kind: kind === 'decision' || kind === 'task_review' ? 'task_waiting' : kind,
    id: `${kind}:${entry.id}`, urgent: kind !== 'decision' && kind !== 'task_review' && isUrgentKind(kind) };
}
type Candidate = { item: NotificationItem; notification: boolean };

function canonicalKey(item: NotificationItem): string | undefined {
  return typeof item.item_key === 'string' && item.item_key.trim() ? item.item_key : undefined;
}

function fallbackKey(item: NotificationItem): string {
  const id = item.id.startsWith(`${item.kind}:`) ? item.id.slice(item.kind.length + 1) : item.id;
  if (item.id.startsWith('decision:') || item.id.startsWith('task_review:')) return item.id;
  const kind = item.kind === 'upgrade' ? 'exchange' : item.kind;
  return `${kind}:${id}`;
}

function destination(item: NotificationItem): Pick<InboxEntry, 'path' | 'fallbackPath' | 'checks'> | undefined {
  const action = todayAction(item.action);
  if (item.kind === 'gate') return { checks: true };
  if (action?.kind === 'pull_peer') return;
  const path = action?.kind === 'open_file' ? action.target : item.source;
  if (!projectRelativePath(path)) return;
  if (item.kind === 'exchange' || item.kind === 'upgrade') {
    const id = /^(?:exchange|upgrade):([A-Z]{2,6}-[A-Z]{1,8}-\d{1,6})$/.exec(item.id)?.[1];
    const target = action && ['open_message', 'reply', 'record_noted'].includes(action.kind) ? action.target : id;
    if (!target || !['inbox', 'outbox', 'responses'].some((place) => path === `exchange/${place}/${target}.md`)) return;
  }
  if (item.kind === 'approval') {
    const nonce = /^\.steward\/pending\/([0-9a-f]{32})\.txt$/.exec(path)?.[1];
    if (!nonce || (action?.kind === 'review_approval' && nonce !== action.target)) return;
  }
  if (item.kind.startsWith('task_') && path.endsWith('.jsonl')) {
    const target = action?.kind === 'open_sprint' ? action.target : item.id.split(':')[1];
    const sprint = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}(?=\/|$)/.exec(target ?? '')?.[0];
    if (sprint && path === `${SPRINT_DIR}/${sprint}.jsonl`) {
      return { path, fallbackPath: `${SPRINT_DIR}/${sprint}.toml`, checks: false };
    }
  }
  return { path, checks: false };
}

function readItem(item: NotificationItem, id: string): NotificationItem {
  return { ...item, id, command: JSON.stringify([item.decision, item.excerpt, todayAction(item.action)]) };
}

export function inboxEntries(inputs: readonly InboxInput[], read: ReadState): InboxEntry[] {
  const result: InboxEntry[] = [];
  for (const input of inputs) {
    if (!input.trusted) continue;
    const candidates: Candidate[] = [];
    if (input.state?.kind === 'ready') {
      for (const item of input.state.document.items) candidates.push({ item, notification: true });
    }
    if (input.next?.kind === 'ready') {
      for (const next of input.next.doc.waiting_on_human) {
        const item = fromNext(next);
        if (item) candidates.push({ item, notification: false });
      }
    }
    const merged = new Map<string, Candidate[]>();
    // Use the canonical identity from either source when the other still supplies only the legacy identity.
    const canonical = new Map<string, string>();
    for (const { item } of candidates) {
      const key = canonicalKey(item);
      if (key) canonical.set(fallbackKey(item), key);
    }
    for (const candidate of candidates) {
      const fallback = fallbackKey(candidate.item);
      const id = canonicalKey(candidate.item) ?? canonical.get(fallback) ?? fallback;
      const rows = merged.get(id) ?? [];
      rows.push(candidate);
      merged.set(id, rows);
    }
    for (const [id, rows] of merged) {
      const ordered = newestFirst(rows, ({ item }) => item.time, () => undefined);
      const usable = ordered.flatMap(({ item, notification }) => {
        const target = destination(item);
        return target ? [{ item, notification, target }] : [];
      });
      const selected = usable[0];
      if (!selected) continue;
      const idForRead = `inbox/${id}`;
      const legacy = usable.find((row) => row.notification)?.item;
      const pending = usable.find((row) => !row.notification)?.item;
      const item = { ...selected.item, id: idForRead, excerpt: selected.item.excerpt ?? legacy?.excerpt ?? pending?.excerpt,
        decision: selected.item.decision ?? legacy?.decision ?? pending?.decision,
        reply_options: selected.item.reply_options ?? legacy?.reply_options ?? pending?.reply_options };
      const readItems = [legacy && readItem(legacy, `${idForRead}/notification`), pending && readItem(pending, `${idForRead}/waiting`)]
        .filter((value) => value !== undefined);
      // Feed-specific fingerprints keep an item read when one of the two lists stops reporting it.
      const remembered = readItems.filter((value) => notificationKey(input.root, value.id) in read);
      const seen = remembered.length ? remembered.every((value) => isNotificationRead(read, input.root, value))
        : Boolean(legacy && isNotificationRead(read, input.root, legacy));
      result.push({ ...selected.target, root: input.root, project: input.name, item,
        key: notificationKey(input.root, idForRead), hash: notificationContentHash(readItem(item, idForRead)),
        read: seen, readItems, legacy });
    }
  }
  return newestFirst(result, ({ item }) => item.time, ({ item }) => item.id);
}

export function plainSentence(text: unknown): string | undefined {
  if (typeof text !== 'string') return;
  const line = text.trim().split(/\r?\n/, 1)[0]
    .replace(/^[\s*#>-]+/, '')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/`[^`]*`/g, '')
    .replace(/\b(?:steward|git|npm|python3?|uv|pipx?)\s+(?:check|exchange|authorize|sprint|tidy|session|run|install|pull|status|test|diff|show|tool)\b.*$/i, '')
    .replace(/\([^)]*\b(?:--[a-z]+|R-\d+)\b[^)]*\)/gi, '')
    .replace(/\b(?:R-\d+|[A-Z]{2,8}-(?:[A-Z]{1,8}-)?\d{1,6}|[a-f\d]{12,64})\b/g, '')
    .replace(/\bnot eligible\b/gi, 'has problems')
    .replace(/\beligible\b/gi, 'ready')
    .replace(/\bpayload\b/gi, 'request')
    .replace(/\bexchange\b/gi, 'messages')
    .replace(/\bfresh\b/gi, 'current')
    .replace(/\s+/g, ' ').trim().replace(/^[,:;\s]+|[,:;\s]+$/g, '');
  if (!line || !/[\p{L}\p{N}]/u.test(line)) return;
  return line[0].toUpperCase() + line.slice(1) + (/[.!?…]$/.test(line) ? '' : '.');
}

export function inboxTitle(entry: InboxEntry): string {
  const { kind, title } = entry.item;
  if (kind === 'gate') return 'A check that passed now has problems.';
  if (kind === 'upgrade') {
    const version = /Bio-STEWARD (\d+\.\d+\.\d+(?:[-+.\w]*))/.exec(title)?.[1];
    return version ? `Bio-STEWARD ${version} is available.` : 'An update is available.';
  }
  if (kind === 'exchange') {
    const message = /^(defect|request|response|feedback|release) from ([^:]+):\s*(.+)$/i.exec(title);
    if (message) {
      const [, type, peer, subject] = message;
      const verb = type === 'defect' ? 'reports a defect' : type === 'request' ? 'asks for a change'
        : type === 'release' ? 'announces a release' : 'sent a response';
      return plainSentence(`${peer} ${verb}: ${subject}`) ?? 'A message is waiting.';
    }
  }
  if (kind === 'approval') {
    return /could not be verified/i.test(title) ? 'An approval could not be verified.' : 'An approval needs your review.';
  }
  const task = /^sprint \S+ task \S+:\s*(.+)$/i.exec(title);
  if (task && /^[A-Z]{2,8}-\d+ (?:waits|failed|is done|passed)\b/.test(task[1])) return plainSentence(
    task[1].replace(/^[A-Z]{2,8}-\d+/, 'A sprint task')) ?? 'A sprint task needs your attention.';
  const milestone = /^\S+ "(.*)" (is .*)$/i.exec(title);
  return plainSentence(task?.[1] ?? (milestone ? `${milestone[1]} ${milestone[2]}` : title)) ?? 'A record needs your attention.';
}

export function timeAgo(when: string | null, now: number): string | undefined {
  const ms = whenMs(when);
  if (ms === undefined || !Number.isFinite(now)) return;
  const minutes = Math.floor((now - ms) / 60_000);
  if (minutes < 0) return;
  if (minutes === 0) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)} h ago`;
  const days = Math.floor(minutes / 1440);
  return `${days} ${days === 1 ? 'day' : 'days'} ago`;
}
