import Ajv from 'ajv';
import { isMessageId, isReplyState, isTodayPeer } from '../cli/commands';
import { parseJson } from '../cli/output';
import type { InboxEntry } from './inbox';
import { todayAction } from './todayActions';
import { parseToml, type TomlTable, type TomlValue } from './toml';

export interface ReplyOption {
  readonly state: string;
  readonly label: string;
  readonly note_required: boolean;
  readonly hint: string;
}

export function replyOptions(value: unknown): ReplyOption[] {
  if (!Array.isArray(value) || value.length > 50) return [];
  const options = value.filter((option): option is ReplyOption => Boolean(option && typeof option === 'object' &&
    typeof option.state === 'string' && isReplyState(option.state) &&
    typeof option.label === 'string' && option.label.trim() && option.label.length <= 200 && !/[\p{Cc}]/u.test(option.label) &&
    typeof option.hint === 'string' && option.hint.length <= 1000 && !/[\p{Cc}]/u.test(option.hint) &&
    typeof option.note_required === 'boolean'));
  return options.filter((option) => options.filter(({ state }) => state === option.state).length === 1);
}

export interface MessageTarget {
  readonly id: string;
  readonly peer: string;
  readonly path: string;
  readonly kind: 'request' | 'defect' | 'response';
  readonly options: readonly ReplyOption[];
  readonly write: 'reply' | 'noted' | undefined;
  readonly missingOptions: boolean;
}

export function messageTarget(entry: InboxEntry): MessageTarget | undefined {
  if (entry.item.kind !== 'exchange' || !entry.path) return;
  const prefix = /^exchange\/inbox\/([^/]+)\.md$/.exec(entry.path);
  const title = /^(request|defect|response) from ([A-Z]{2,6}):/.exec(entry.item.title);
  if (!prefix || !isMessageId(prefix[1]) || !title) return;
  const id = prefix[1];
  const kind = title[1] as MessageTarget['kind'];
  const peer = title[2];
  if (!id.startsWith(peer + '-')) return;
  const action = todayAction(entry.item.action);
  const options = replyOptions(entry.item.reply_options);
  const legacy = entry.item.action === undefined;
  const write = kind === 'response'
    ? legacy || (action?.kind === 'record_noted' && action.target === id) ? 'noted' : undefined
    : options.length && (legacy || (action?.kind === 'reply' && action.target === id))
      ? 'reply' : undefined;
  return { id, peer, path: entry.path, kind, options, write,
    missingOptions: kind !== 'response' && entry.item.reply_options === undefined };
}

export interface MessageStatus {
  readonly id: string;
  readonly place: string;
  readonly kind: unknown;
  readonly state: string;
  readonly reply_options?: unknown;
}

const validateStatus = new Ajv({ ownProperties: true }).compile<{
  items: (Omit<MessageStatus, 'id'> & { id: unknown })[];
}>({
  type: 'object', required: ['schema', 'items'],
  properties: {
    schema: { const: 'steward.exchange_status/0.1' },
    items: { type: 'array', items: {
      type: 'object', required: ['id', 'place', 'kind', 'state'],
      properties: { place: { type: 'string' }, state: { type: 'string' } },
    } },
  },
});

export function parseMessageStatus(stdout: string): MessageStatus[] | undefined {
  const parsed = parseJson(stdout, validateStatus);
  return parsed.kind === 'valid'
    ? parsed.value.items.filter((item): item is MessageStatus => typeof item.id === 'string') : undefined;
}

function table(value: TomlValue | undefined): TomlTable | undefined {
  if (value && typeof value === 'object' && Object.getPrototypeOf(value) === null) return value as TomlTable;
  return undefined;
}

// Mirrors the CLI's two peer forms. Only a peer explicitly declared as a path can run here.
export function peerSetting(toml: string, peer: string): { local: boolean; source: string } | undefined {
  if (!isTodayPeer(peer)) return undefined;
  try {
    const source = table(table(parseToml(toml).exchange)?.peers)?.[peer];
    const config = table(source);
    if (config && Object.keys(config).some((key) => !['path', 'url', 'ref'].includes(key))) return undefined;
    const location = config ? config.url ?? config.path : source;
    if (typeof location === 'string' && location.trim()) {
      return { local: config?.url === undefined && !location.includes('://'), source: JSON.stringify(source) };
    }
  } catch {
    return undefined;
  }
  return undefined;
}
