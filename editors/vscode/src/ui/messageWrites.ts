import * as vscode from 'vscode';
import { commands, isTodayPeer } from '../cli/commands';
import { compareVersions } from '../cli/features';
import type { RunResult } from '../cli/runner';
import { tidyRows } from '../model/todaySections';
import { replyOptions, type MessageTarget, type ReplyOption } from '../model/messageWrites';
import type { Project } from '../project';
import { stagePull } from './today';

export interface MessagePrompts {
  pick(options: readonly ReplyOption[]): Thenable<ReplyOption | undefined>;
  note(option: ReplyOption, validate: (value: string) => string | undefined): Thenable<string | undefined>;
  confirm(question: string, detail: string, button: string): Thenable<boolean>;
  report(message: string, problem?: boolean, reason?: string): void;
}

export const messagePrompts: MessagePrompts = {
  async pick(options) {
    const picked = await vscode.window.showQuickPick(options.map((option) => ({ label: option.label,
      detail: option.hint || undefined, option })), { title: 'How would you like to reply?' });
    return picked?.option;
  },
  note: (option, validateInput) => vscode.window.showInputBox({
    title: 'Write a reply note',
    prompt: option.hint || (option.note_required ? 'Write a note about the decision.' : 'You can leave this note blank.'),
    validateInput,
  }),
  async confirm(question, detail, button) {
    return await vscode.window.showInformationMessage(question, { modal: true, detail }, button) === button;
  },
  report(message, problem, reason) {
    const text = reason ? `${message}\n${reason}` : message;
    if (problem) void vscode.window.showErrorMessage(text);
    else void vscode.window.showInformationMessage(text);
  },
};

interface ProjectTarget {
  readonly project: Project;
  readonly current: () => boolean;
}

export interface InboxWriteTarget extends ProjectTarget {
  readonly message: MessageTarget;
}

interface MessageSnapshot extends InboxWriteTarget {
  readonly contents: string;
}

const UNCOMMITTED = 'This leaves uncommitted changes in this repository.';
const CHANGED = 'Nothing was written. The project or message changed while you were deciding.';

function noteError(value: string, required: boolean): string | undefined {
  if (/[\0\r\n]/.test(value)) return 'Enter the note on one line.';
  if (required && !value.trim()) return 'Write a note for this decision.';
  return undefined;
}

async function snapshot(target: InboxWriteTarget): Promise<MessageSnapshot | undefined> {
  const contents = target.current() ? await target.project.messageContents(target.message.path) : undefined;
  if (contents !== undefined && target.current()) return { ...target, contents };
  return undefined;
}

async function unchanged(target: MessageSnapshot): Promise<boolean> {
  return target.current() && await target.project.messageContents(target.message.path) === target.contents && target.current();
}

function reason(result: RunResult): string | undefined {
  if (result.kind !== 'completed') return;
  return (result.stderr.trim() || result.stdout.trim()).replace(/[\p{Cc}]+/gu, ' ')
    .replace(/^steward:\s*/i, '').slice(0, 1600) || undefined;
}

function interrupted(result: RunResult): boolean {
  return ['timeout', 'cancelled', 'unreadable', 'process-error'].includes(result.kind);
}

async function refresh(project: Project): Promise<void> {
  await Promise.all([project.refreshNext(), project.refreshNotifications(), project.refreshTidy()]);
}

export async function replyToMessage(target: InboxWriteTarget, ui: MessagePrompts): Promise<void> {
  if (target.message.write !== 'reply' || !target.current()) return;
  const item = await snapshot(target);
  if (!item) return ui.report(CHANGED, true);
  const { project, message, current } = item;
  const decision = await ui.pick(message.options);
  if (!decision || !message.options.includes(decision) || !current()) return;
  const validate = (value: string) => noteError(value, decision.note_required);
  const note = await ui.note(decision, validate);
  if (note === undefined || validate(note) || !current()) return;
  if (!await ui.confirm(`Reply to ${message.peer} with “${decision.label}”?`,
    'The reply is written into this repository as uncommitted changes.', 'Write Reply')) return;
  try {
    const rows = current() ? await project.messageStatus() : undefined;
    const matches = rows?.filter(({ id, place }) => id === message.id && place === 'inbox');
    const selected = matches?.length === 1 && matches[0].kind === message.kind
      ? replyOptions(matches[0].reply_options).find(({ state }) => state === decision.state) : undefined;
    if (!selected || selected.label !== decision.label || selected.hint !== decision.hint ||
      selected.note_required !== decision.note_required) return ui.report(CHANGED, true);
    const result = await project.writeMessage(commands.exchangeRespond(message.id, decision.state, note),
      current, () => unchanged(item));
    if (result.kind === 'completed' && result.exitCode === 0) ui.report(`The reply to ${message.peer} was written to this repository.`);
    else if (result.kind === 'completed') ui.report('The reply was refused. No reply was recorded.', true, reason(result));
    else if (interrupted(result)) ui.report('The reply did not finish. Check Today for the current state.', true);
    else ui.report(CHANGED, true);
  } finally {
    await refresh(project);
  }
}

function notedSummary(noted: number, total: number): string {
  if (noted === 0) return 'No responses were recorded as noted.';
  const count = noted === total ? `${noted}` : `${noted} of ${total}`;
  return `${count} ${total === 1 ? 'response was' : 'responses were'} recorded as noted.`;
}

export async function recordMessages(targets: readonly InboxWriteTarget[], ui: MessagePrompts): Promise<void> {
  if (!targets.length || targets.some(({ message, current }) => message.write !== 'noted' || !current())) return;
  const items = (await Promise.all(targets.map(snapshot))).filter((item) => item !== undefined);
  if (items.length !== targets.length) return ui.report(CHANGED, true);
  const byProject = new Map<Project, MessageSnapshot[]>();
  for (const item of items) {
    const list = byProject.get(item.project) ?? [];
    list.push(item);
    byProject.set(item.project, list);
  }
  const total = items.length;
  const effect = total === 1 ? `Record the response from ${targets[0].message.peer} as noted?`
    : `Record these ${total} responses as noted?`;
  const detail = byProject.size === 1 ? UNCOMMITTED
    : 'This leaves uncommitted changes in each repository that contains a selected response.';
  if (!await ui.confirm(effect, detail, 'Record as Noted')) return;

  let noted = 0;
  let uncertain = false;
  const reasons = new Set<string>();
  try {
    // Check every project and item before writing any part of the selection.
    const states = await Promise.all([...byProject].map(async ([project, group]) => ({
      group, rows: group.every(({ current }) => current()) ? await project.messageStatus() : undefined,
    })));
    for (const { group, rows } of states) {
      if (!rows || group.some(({ message }) => {
        const matches = rows.filter(({ id, place }) => id === message.id && place === 'inbox');
        return matches.length !== 1 || matches[0].kind !== 'response' || matches[0].state !== 'acknowledged';
      }) || !(await Promise.all(group.map(unchanged))).every(Boolean)) return ui.report(CHANGED, true);
    }
    for (const [project, group] of byProject) {
      const { cli } = project.state;
      const batches = cli.kind === 'ready' && compareVersions(cli.version, '1.1.0') >= 0 ? [group] : group.map((item) => [item]);
      for (const batch of batches) {
        const ids = batch.map(({ message }) => message.id);
        const result = await project.writeMessage(commands.exchangeNoted(ids),
          () => batch.every(({ current }) => current()),
          async () => (await Promise.all(batch.map(unchanged))).every(Boolean));
        if (result.kind === 'completed') {
          const lines = new Set(result.stdout.split(/\r?\n/));
          noted += result.exitCode === 0 ? ids.length : ids.filter((id) => lines.has(`${id}: noted`)).length;
          const why = result.exitCode && reason(result);
          if (why) reasons.add(why);
        } else if (interrupted(result)) uncertain = true;
      }
    }
    const summary = uncertain ? `${noted} of ${total} responses were confirmed as noted. Check Today for the current state.`
      : notedSummary(noted, total);
    ui.report(summary, uncertain || noted !== total, [...reasons].join(' ') || undefined);
  } finally {
    await Promise.all([...byProject.keys()].map(refresh));
  }
}

export async function pullMessages({ project, current }: ProjectTarget, peer: string, ui: MessagePrompts):
Promise<vscode.Terminal | undefined> {
  if (!isTodayPeer(peer) || !current()) return;
  const setting = await project.messagePeer(peer);
  const local = setting?.local;
  const samePeer = async () => (await project.messagePeer(peer))?.source === setting?.source;
  const detail = local ? `Messages are brought into this repository. ${UNCOMMITTED}`
    : 'Review and run the command in the terminal. It can leave uncommitted changes. A peer configured with a URL can fetch messages over the network.';
  if (!current() || !await ui.confirm(`Pull messages from ${peer}?`, detail, local ? 'Pull Messages' : 'Open Terminal')) return;
  try {
    const tidy = current() ? await project.refreshTidy() : undefined;
    const waiting = tidy?.kind === 'ready' && tidyRows([project]).rows.some((row) => row.command === 'pullMessages' && row.code === peer);
    if (!current() || !waiting || !await samePeer() || !current()) {
      ui.report('No pull was started. The project or peer changed while you were deciding.', true);
      return;
    }
    if (!local) return stagePull(project, peer);
    const result = await project.writeMessage(commands.exchangePull(peer), current, samePeer);
    const count = result.kind === 'completed'
      ? /^(?:[^\r\n]+): (\d+) new item\(s\) from [0-9a-f]+\s*$/m.exec(result.stdout)?.[1] : undefined;
    const summary = count === '0' ? `There were no new messages from ${peer}.`
      : count === '1' ? `1 new message from ${peer} was added.`
        : count ? `${count} new messages from ${peer} were added.` : undefined;
    if (result.kind === 'completed' && result.exitCode === 0) {
      ui.report(summary ?? `The pull from ${peer} finished.`);
    } else if (result.kind === 'completed' || interrupted(result)) {
      ui.report(summary ? `The pull from ${peer} did not finish successfully. ${summary}`
        : `The pull from ${peer} did not finish successfully. Check Today for the current state.`, true, reason(result));
    } else ui.report('No pull was started. The project or peer changed while you were deciding.', true);
  } finally {
    if (local) await refresh(project);
  }
  return undefined;
}
