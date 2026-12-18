import type { FullRead, NextDocument, NextEntry, OpenDecision } from './full';
import { isNotificationRead, isUrgentKind, notificationContentHash, notificationKey, type NotificationItem,
  type NotificationKind, type NotificationsInput, type ProjectNotification, type ReadState } from './notifications';
import { newestFirst, whenMs } from './order';
import { sprintTargetOf, type SprintTarget } from './sprintSummary';
import { projectRelativePath, todayAction } from './todayActions';

export interface InboxInput extends NotificationsInput {
  readonly next?: FullRead<NextDocument>;
}

export interface InboxEntry extends ProjectNotification {
  readonly path?: string;
  readonly approvalNonce?: string;
  readonly milestoneId?: string;
  readonly decision?: { readonly path: string; readonly question: string; readonly options?: readonly string[]; readonly line?: number };
  readonly sprintTarget?: SprintTarget;
  readonly checks: boolean;
  readonly readItems: readonly NotificationItem[];
  readonly legacy?: NotificationItem;
}

export function handoffDecisionSummary(decision: NonNullable<InboxEntry['decision']>, entries: readonly OpenDecision[]) {
  let { question, options, line } = decision;
  if (!options || line === undefined) {
    const questions = entries.filter((entry) => entry.path === decision.path);
    const exact = questions.filter((entry) => entry.question === question);
    // Older Next feeds list nested bullets as separate questions.
    const matches = exact.length || options ? exact : questions.filter((entry) => entry.options.includes(question));
    if (matches.length === 1) {
      question = matches[0].question;
      options ??= matches[0].options;
      line ??= matches[0].line;
    } else if (!options) {
      return { title: 'Open the handoff to review this decision', lines: [], line };
    }
  }
  return { title: question, lines: options?.length ? options : ['No options were listed for this question.'], line };
}

// 1.3 H7: a sprint's decision row (`steward next`) opens its decisions file, not the handoff.
const SPRINT_DECISIONS = /^\.steward\/sprints\/[a-z0-9][a-z0-9._-]{0,63}\/decisions\.jsonl$/;

export function decisionSourceLabel(path: string): string {
  return SPRINT_DECISIONS.test(path) ? 'Open the decision record' : 'Open the handoff';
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

function destination(item: NotificationItem): Pick<InboxEntry, 'path' | 'approvalNonce' | 'milestoneId' | 'decision' | 'sprintTarget' | 'checks'> | undefined {
  const action = todayAction(item.action);
  if (item.kind === 'gate') return { checks: true };
  if (action?.kind === 'pull_peer') return;
  if (item.kind === 'approval') {
    const legacy = /^\.steward\/pending\/([0-9a-f]{32})\.txt$/.exec(item.source)?.[1];
    const nonce = action?.kind === 'review_approval' ? action.target : legacy;
    return nonce && (!legacy || nonce === legacy) ? { approvalNonce: nonce, path: item.source, checks: false } : undefined;
  }
  if (item.kind === 'milestone') {
    const legacy = /^(?:milestone:)?([^:]+):(?:late|at-risk)$/.exec(item.id)?.[1];
    const id = action?.kind === 'open_milestone' ? action.target
      : typeof item.milestone_id === 'string' ? item.milestone_id : legacy;
    return { milestoneId: id, checks: false };
  }
  if (action?.kind === 'open_decision' || item.id.startsWith('decision:')) {
    if (!projectRelativePath(item.source)) return;
    const options = Array.isArray(item.options) && item.options.every((value) => typeof value === 'string')
      ? item.options as string[] : undefined;
    const line = typeof item.line === 'number' && Number.isSafeInteger(item.line) && item.line > 0 ? item.line : undefined;
    return { decision: { path: item.source, question: typeof item.question === 'string' ? item.question : item.title,
      options, line }, checks: false };
  }
  if (action?.kind === 'open_sprint' || item.kind.startsWith('task_')) {
    const target = sprintTargetOf(item.action, item.id.replace(/^task_[^:]+:/, ''));
    if (target) return { sprintTarget: target, checks: false };
    if (item.source.endsWith('.jsonl')) return;
  }
  const path = action?.kind === 'open_file' ? action.target : item.source;
  if (!projectRelativePath(path)) return;
  if (item.kind === 'exchange' || item.kind === 'upgrade') {
    const id = /^(?:exchange|upgrade):([A-Z]{2,6}-[A-Z]{1,8}-\d{1,6})$/.exec(item.id)?.[1];
    const target = action && ['open_message', 'reply', 'record_noted'].includes(action.kind) ? action.target : id;
    if (!target || !['inbox', 'outbox', 'responses'].some((place) => path === `exchange/${place}/${target}.md`)) return;
  }
  return { path, checks: false };
}

function readItem(item: NotificationItem, id: string): NotificationItem {
  const facts = [item.decision, item.excerpt, todayAction(item.action)];
  return { ...item, id, command: JSON.stringify(item.question === undefined && item.options === undefined
    ? facts : [...facts, item.question, item.options]) };
}

export function inboxEntries(inputs: readonly InboxInput[], read: ReadState): InboxEntry[] {
  const result: InboxEntry[] = [];
  for (const input of inputs) {
    if (!input.trusted) continue;
    const candidates: Candidate[] = [];
    if (input.state?.kind === 'ready') {
      for (const item of input.state.document.items) {
        // The current task rows come from the sprint ledger, including pauses before the alert threshold.
        if (item.kind !== 'watchdog_stop' && item.kind !== 'watchdog_pause') candidates.push({ item, notification: true });
      }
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
  if (entry.sprintTarget && task) {
    const readable = task[1].replace(/ waits for an order$/, ' is waiting for you to start it')
      .replace(/ passed its checks; the master reviews it.*$/, ' passed its checks and needs review')
      .replace(/ is done; branch .* waits for your review$/, ' is ready for review')
      .replace(/ failed: .*$/, ' failed');
    return plainSentence(readable) ?? 'A sprint task needs your attention.';
  }
  const milestone = /^\S+ "(.*)" (is .*)$/i.exec(title);
  const milestoneTitle = typeof entry.item.milestone_title === 'string' ? entry.item.milestone_title : milestone?.[1];
  return plainSentence(task?.[1] ?? (milestone && milestoneTitle ? `${milestoneTitle} ${milestone[2]}` : title)) ?? 'A record needs your attention.';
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
