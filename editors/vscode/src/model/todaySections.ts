import type { TidyDocument } from './full';
import { inboxTitle, plainSentence, timeAgo, type InboxEntry } from './inbox';
import { messageTarget } from './messageWrites';
import { newestFirst } from './order';
import { projectRelativePath, todayAction } from './todayActions';
import type { ProjectState, ViewNode } from './views';

export type TodayList = 'handoffs' | 'inbox' | 'tidy';

const LIST_LABELS: Record<TodayList, string> = {
  handoffs: 'Where you left off', inbox: 'Needs you', tidy: 'Tidy up',
};
const limit = 3;

export function gettingStarted(project: { root: string; state: ProjectState; configured: boolean; gate: string; name?: string } | undefined,
  hasFolder: boolean, trusted: boolean, now = Date.now()): ViewNode | undefined {
  // In a window with several projects, the row names the project it is about.
  const row = (label: string, command: ViewNode['command'], description?: string): ViewNode => ({
    id: 'today/start/step', kind: 'today-start', root: trusted ? project?.root : undefined, label, command,
    description: [project?.name, description].filter(Boolean).join(' · ') || undefined,
  });
  if (!hasFolder) return row('Open a project folder to get started', 'openFolder');
  if (!trusted) return row('Trust this workspace to use Bio-STEWARD', 'manageTrust');
  if (!project || project.state.cli.kind === 'detecting') return;
  const { state } = project;
  if (state.cli.kind === 'too-old') {
    return row('Update the Bio-STEWARD command-line tool', 'upgradeCli', `Version ${state.cli.minimum} or later is needed`);
  }
  if (state.cli.kind === 'missing' || state.cli.kind === 'invalid-setting') {
    return row('Install the Bio-STEWARD command-line tool', 'installCli');
  }
  if (state.cli.kind !== 'ready') return row('Check for the command-line tool again', 'redetectCli');
  if (!project.configured) return row('Set up this project', 'setupProject');
  if (!state.full) return row('Run your first check', 'runFirstCheck');
  const { gates, summary } = state.full.report.verdict;
  const gate = gates.find(({ name, evaluated }) => evaluated && name === project.gate);
  const { FAIL, INCOMPLETE, UNKNOWN } = summary.counts;
  const problems = gate?.blocking.length ?? FAIL + INCOMPLETE + UNKNOWN;
  if (problems) return row(`${problems} check ${problems === 1 ? 'problem needs' : 'problems need'} attention`, 'showChecks');
  if (state.full.freshness !== 'fresh') return row('Run a new check', 'runCheck', state.full.freshness === 'stale'
    ? 'Last full check is out of date' : 'Check may be out of date');
  const age = timeAgo(state.full.report.envelope.created, now);
  return row('All caught up', 'showChecks', age ? `Last check passed ${age}` : 'Last check passed.');
}

export function seeAll(list: TodayList): ViewNode {
  return { id: `today/${list}/all`, kind: 'today-see-all', label: 'See all…', command: 'todayList', code: list,
    accessibilityLabel: `See all items in ${LIST_LABELS[list]}` };
}

export function todaySections(start: ViewNode | undefined, handoffs: readonly ViewNode[],
  unread: readonly ViewNode[], hasRead: boolean, tidy: readonly ViewNode[], tidyTotal: number,
  extra: { readonly push?: readonly ViewNode[]; readonly tonight?: ViewNode; readonly tool?: ViewNode } = {}): ViewNode[] {
  const section = (id: string, label: string, children: readonly ViewNode[]): ViewNode => ({
    id: `today/${id}`, kind: 'today-section', label, children, expanded: true,
  });
  const rows = (list: TodayList, entries: readonly ViewNode[], always = false) => [
    ...entries.slice(0, limit), ...(always || entries.length > limit ? [seeAll(list)] : []),
  ];
  const pull = tidy.find((row) => row.command === 'pullMessages');
  const tidyPreview = pull && tidy.indexOf(pull) >= limit ? [...tidy.slice(0, limit - 1), pull, ...tidy.slice(limit - 1).filter((row) => row !== pull)] : tidy;
  const push = extra.push ?? [];
  return [
    // "Getting started" until the first check has run; after that the same row is the project's status (round 8).
    // A refused push comes first, so that "All caught up" never stands above it.
    ...(start || push.length ? [section('getting-started', !start || push.length || start.command === 'showChecks' || start.command === 'runCheck'
      ? 'Project status' : 'Getting started', [...push, ...(start ? [start] : [])])] : []),
    ...(handoffs.length ? [section('handoffs', LIST_LABELS.handoffs, rows('handoffs', handoffs))] : []),
    ...(unread.length || hasRead ? [{ ...section('inbox', LIST_LABELS.inbox, rows('inbox', unread, true)), kind: 'today-notifications' as const }] : []),
    ...(extra.tonight ? [extra.tonight] : []),
    ...(tidy.length ? [{
      ...section('tidy', LIST_LABELS.tidy, [{
        id: 'today/tidy/items', kind: 'today-tidy' as const, label: `${tidyTotal} ${tidyTotal === 1 ? 'thing' : 'things'} to tidy`,
        children: rows('tidy', tidyPreview),
      }]),
    }] : []),
    ...(extra.tool ? [section('tool', 'A tool for this project', [extra.tool])] : []),
  ];
}

export interface TodayProject {
  readonly root: string;
  readonly name: string;
  readonly state: ProjectState;
}

// STW-102: one quiet row at the end, for the first project that has a suggestion. "Not for me" is in the Hangar.
export function toolRow(projects: readonly TodayProject[]): ViewNode | undefined {
  for (const project of projects) {
    const tool = project.state.next?.kind === 'ready' ? project.state.next.doc.hangar : undefined;
    if (tool) return { id: `today/tool/${project.root}`, root: project.root, kind: 'today-item', command: 'openHangar',
      label: plainSentence(tool.title) ?? tool.title, ...(projects.length > 1 ? { description: project.name } : {}),
      tooltip: 'Open the Hangar to see it, or to say that it is not for you.' };
  }
  return undefined;
}

export function handoffRows(projects: readonly TodayProject[]): ViewNode[] {
  const handoffs = projects.flatMap((project) => {
    const resume = project.state.next?.kind === 'ready' ? project.state.next.doc.resume : undefined;
    return resume && projectRelativePath(resume.path) ? [{ project, resume }] : [];
  });
  return newestFirst(handoffs, ({ resume }) => resume.age_days === null ? undefined : -resume.age_days,
    ({ project }) => project.name).map(({ project, resume }) => {
    const summaryStep = typeof resume.summary === 'string' ? /(?:^|[.!?]\s+)(Next,\s+.*)$/i.exec(resume.summary)?.[1] : undefined;
    const days = resume.age_days;
    const age = days === null ? 'Open your last session handoff.'
      : days < 1 ? 'Last session was less than a day ago.' : `Last session ${days} ${days === 1 ? 'day' : 'days'} ago.`;
    return { id: `today/handoff/${project.root}`, root: project.root, kind: 'today-resume', command: 'openFile',
      path: resume.path, label: age, description: plainSentence(summaryStep) ?? plainSentence(resume.next[0]),
      tooltip: plainSentence(resume.summary) };
  });
}

function adoption(entry: InboxEntry): { version: string; peer: string } | undefined {
  if (entry.item.decision !== 'adopted') return;
  const peer = /^response from ([^:]+):/i.exec(entry.item.title)?.[1];
  const version = /\b(?:v)?(\d+\.\d+\.\d+(?:-[\w.-]+)?)\b/.exec(
    typeof entry.item.excerpt === 'string' ? entry.item.excerpt : '')?.[1];
  return peer && version ? { peer, version } : undefined;
}

export function inboxRow(entry: InboxEntry, multi: boolean, now: number): ViewNode {
  const age = timeAgo(entry.item.time, now);
  const target = messageTarget(entry);
  return { id: entry.key, kind: entry.read ? 'notification-read' : 'notification-unread',
    root: entry.root, notificationId: entry.item.id, code: adoption(entry)?.version, command: 'openNotification', label: inboxTitle(entry),
    description: [multi ? entry.project : undefined, age].filter(Boolean).join(' · ') || undefined,
    tooltip: [plainSentence(entry.item.excerpt), target?.missingOptions
      ? 'Update the command-line tool to 1.1 or later to reply from here.' : undefined].filter(Boolean).join(' ') || undefined,
    contexts: target?.write ? [target.write === 'reply' ? 'message-reply' : 'message-noted'] : undefined };
}

export function unreadRows(entries: readonly InboxEntry[], multi: boolean, now: number): ViewNode[] {
  const unread = entries.filter((entry) => !entry.read);
  const ordered = [...unread.filter(({ item }) => item.urgent), ...unread.filter(({ item }) => !item.urgent)];
  const groups = new Map<string, { peers: Set<string>; entries: InboxEntry[] }>();
  for (const entry of ordered) {
    const fact = adoption(entry);
    if (!fact) continue;
    // One group per repository: a single Record as noted never writes to two repositories.
    const id = `${entry.root}\0${fact.version}`;
    const group = groups.get(id) ?? { peers: new Set<string>(), entries: [] };
    group.peers.add(fact.peer);
    group.entries.push(entry);
    groups.set(id, group);
  }
  const seen = new Set<string>();
  return ordered.flatMap((entry): ViewNode[] => {
    const fact = adoption(entry);
    const id = fact && `${entry.root}\0${fact.version}`;
    const group = id ? groups.get(id) : undefined;
    if (!fact || !id || !group || group.peers.size < 2) return [inboxRow(entry, multi, now)];
    if (seen.has(id)) return [];
    seen.add(id);
    return [{ id: `today/inbox/adopted/${entry.root}/${fact.version}`, kind: 'today-see-all', root: entry.root,
      label: `${group.peers.size} projects adopted ${fact.version}`, command: 'todayList', code: 'inbox', nextItemId: fact.version,
      messageKeys: group.entries.map(({ key }) => key),
      contexts: group.entries.every((item) => messageTarget(item)?.write === 'noted') ? ['message-noted'] : undefined,
      description: [multi ? entry.project : undefined, timeAgo(entry.item.time, now)].filter(Boolean).join(' · ') || undefined,
      tooltip: 'Open the messages about this release.' }];
  });
}

export function tidyRows(projects: readonly TodayProject[]): { rows: ViewNode[]; total: number } {
  let total = 0;
  const entries = projects.flatMap(({ root, name, state }) => {
    if (state.tidy?.kind !== 'ready') return [];
    const doc: TidyDocument = state.tidy.doc;
    total += doc.total;
    return doc.items.map((entry) => ({ root, name, entry, time: entry.age_days === null ? undefined
      : Date.parse(doc.now) - entry.age_days * 86_400_000 }));
  });
  const peers = new Set<string>();
  const rows = newestFirst(entries, ({ time }) => time, () => undefined)
    .flatMap(({ root, name, entry }): ViewNode[] => {
      const action = todayAction(entry.action);
      const peer = action?.kind === 'pull_peer' ? action.target
        : /^\d+ messages? from ([A-Z]{2,6}) not pulled yet$/.exec(entry.subject)?.[1]
          ?? /^([A-Z]{2,6}) outbox$/.exec(entry.subject)?.[1];
      const id = `today/tidy/${root}/${entry.id}`;
      const project = projects.length > 1 ? name : undefined;
      if (peer) {
        const key = `${root}/${peer}`;
        if (peers.has(key)) return [];
        peers.add(key);
        return [{ id: `today/tidy/pull/${key}`, kind: 'today-item', root, code: peer, label: `Pull messages from ${peer}`,
          description: project, tooltip: 'Messages from this project are waiting.', command: 'pullMessages' }];
      }
      const path = action?.kind === 'open_file' ? action.target : entry.subject;
      if (entry.kind === 'leftover' || !projectRelativePath(path)) return [];
      const label = plainSentence(entry.message);
      return label ? [{ id, kind: 'today-item', root, path, label, description: project, command: 'openFile' }] : [];
    });
  return { rows, total };
}

