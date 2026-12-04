import { isMessageId, isTodayPeer } from '../cli/commands';

const targets = {
  open_file: /^(?![~/])(?!.*(?:^|\/)\.{1,2}(?:\/|$))(?!.*(?:^|\/)\.git(?:\/|$))[^/:\\]+(?:\/[^/:\\]+)*$/i,
  run_check: /^[a-z0-9][a-z0-9_-]{0,31}$/,
  review_approval: /^[0-9a-f]{32}$/,
  open_decision: /^[0-9a-f]{12}$/,
  open_milestone: /^[a-z0-9][a-z0-9._-]{0,63}$/,
  open_run: /^[^/\\]{1,4000}$/,
  open_sprint: /^[a-z0-9][a-z0-9._-]{0,63}(?:\/[A-Za-z0-9][A-Za-z0-9._-]{0,63})?$/,
};

export type TodayAction = {
  readonly kind: keyof typeof targets | 'open_message' | 'reply' | 'record_noted' | 'pull_peer';
  readonly target: string;
};

export function projectRelativePath(value: string): boolean {
  return !/[\p{Cc}]/u.test(value) && targets.open_file.test(value);
}

export function todayAction(value: unknown): TodayAction | undefined {
  if (!value || typeof value !== 'object') return;
  const { kind, target } = value as Partial<TodayAction>;
  if (typeof target !== 'string' || /[\p{Cc}]/u.test(target)) return;
  if (kind === 'pull_peer') return isTodayPeer(target) ? { kind, target } : undefined;
  if (kind === 'open_message' || kind === 'reply' || kind === 'record_noted') {
    return isMessageId(target) ? { kind, target } : undefined;
  }
  if (!kind || !Object.hasOwn(targets, kind) || !targets[kind].test(target)) return;
  return { kind, target };
}
