// The research timeline and the schedule (RELEASE_v0.24.0_SPEC V01): the Timeline panel of the Direction group, read
// from `steward timeline --events --format json` (steward.timeline_events/0.1), and the Schedule page, which shows the
// SVG `steward timeline --events --format svg` draws, as an image, with its text alternative.
//
// Every event, date, state and word is the CLI's. What the extension adds is presentation only: the events grouped by
// month (the first seven characters of the CLI's UTC time), newest first; with several projects open, one timeline
// across them (each project's own run with --all-projects, an event read twice kept once). Pure: no `vscode` import.
import Ajv from 'ajv';
import { isAbsolute, join, normalize } from 'node:path';
import { parseJson } from '../cli/output';
import type { FullRead } from './full';
import { stateLook } from './drift';
import { newestFirst } from './order';
import type { Tone, ViewNode } from './views';

// The CLI release that first draws the research timeline (task P02 of RELEASE_v0.24.0_SPEC).
export const EVENTS_MIN_CLI = '0.24.0';

export type EventKind = 'milestone' | 'milestone_moved' | 'milestone_outcome' | 'decision' | 'release' | 'paper' | 'review'
  | 'research' | 'sprint' | 'task';

export interface TimelineEvent {
  readonly id: string;
  readonly kind: EventKind | string;
  readonly project: string | null;
  readonly time: string;
  readonly day: boolean;
  readonly end: string | null;
  readonly internal: string | null;
  readonly moved_from: string | null;
  readonly moved_to: string | null;
  readonly state: string | null;
  readonly title: string;
  readonly path: string | null;
  readonly line: number | null;
  readonly ref: string | null;
}

export interface TimelineProject {
  readonly code: string | null;
  readonly path: string | null;
  readonly reachable: boolean;
  readonly note: string | null;
}

export interface TimelineEventsDocument {
  readonly schema: 'steward.timeline_events/0.1';
  readonly now: string;
  readonly projects: readonly TimelineProject[];
  readonly events: readonly TimelineEvent[];
  readonly notes: readonly string[];
}

const ajv = new Ajv({ ownProperties: true });
const text = { type: 'string', maxLength: 4000 } as const;
const nullableText = { type: ['string', 'null'], maxLength: 4000 } as const;
const validateEvents = ajv.compile<TimelineEventsDocument>({
  type: 'object',
  required: ['schema', 'now', 'projects', 'events', 'notes'],
  properties: {
    schema: { const: 'steward.timeline_events/0.1' },
    now: text,
    notes: { type: 'array', maxItems: 2000, items: text },
    projects: {
      type: 'array', maxItems: 1000,
      items: { type: 'object', required: ['code', 'path', 'reachable', 'note'],
        properties: { code: nullableText, path: nullableText, reachable: { type: 'boolean' }, note: nullableText } },
    },
    events: {
      type: 'array', maxItems: 50000,
      items: {
        type: 'object',
        required: ['id', 'kind', 'project', 'time', 'day', 'end', 'internal', 'moved_from', 'moved_to', 'state', 'title', 'path',
          'line', 'ref'],
        properties: {
          id: text, kind: text, project: nullableText, time: text, day: { type: 'boolean' }, end: nullableText,
          internal: nullableText, moved_from: nullableText, moved_to: nullableText, state: nullableText, title: text,
          path: nullableText, line: { type: ['integer', 'null'], minimum: 1 }, ref: nullableText,
        },
      },
    },
  },
});

export function parseTimelineEvents(stdout: string): TimelineEventsDocument | undefined {
  const parsed = parseJson(stdout, validateEvents);
  return parsed.kind === 'valid' ? parsed.value : undefined;
}

// ── The Timeline panel ───────────────────────────────────────────────────────────────────────────────────────

// The words for each kind of event, as the schema describes it.
export const KIND_WORDS: Readonly<Record<EventKind, string>> = Object.freeze({
  milestone: 'milestone',
  milestone_moved: 'milestone moved',
  milestone_outcome: 'milestone outcome',
  decision: 'decision',
  release: 'release',
  paper: 'paper',
  review: 'review',
  research: 'research record',
  sprint: 'sprint',
  task: 'sprint task',
});

const KIND_ICONS: Readonly<Record<EventKind, string>> = Object.freeze({
  milestone: 'milestone', milestone_moved: 'calendar', milestone_outcome: 'pass', decision: 'law', release: 'tag',
  paper: 'book', review: 'eye', research: 'beaker', sprint: 'rocket', task: 'tasklist',
});

const kindWords = (kind: string) => KIND_WORDS[kind as EventKind] ?? kind;

export const TIMELINE_SOURCE = 'steward timeline --events';

export const TIMELINE_NOTE = 'Everything the records date, on one time axis, as `steward timeline --events --format json` ' +
  'gives it: milestones (with their moves and outcomes), decisions, releases, papers and their reviews, research ' +
  'records, sprint windows and their tasks. Newest first, grouped by month (UTC). Click an event to open its source ' +
  'at its line. Show Schedule draws the same events as the CLI\'s chart. Nothing is computed here.';

export const TIMELINE_UNSUPPORTED = `The research timeline needs steward ${EVENTS_MIN_CLI.replace(/\.0$/, '')} or newer ` +
  '(`steward timeline --events`): Upgrade CLI.';

// One open project, its CLI, and its read of `steward timeline --events --format json` (with --all-projects when
// several projects are open).
export interface EventsInput {
  readonly root: string;
  readonly name: string;
  readonly supported: boolean;
  readonly read?: FullRead<TimelineEventsDocument>;
}

// Where an event's source is: the open project whose file it is, or the other project that holds it.
// `label` names the project in a row (the open folder's name, or the exchange code); `code` is its exchange code.
type Owner =
  | { readonly kind: 'open'; readonly root: string; readonly label: string; readonly code: string | null }
  | { readonly kind: 'elsewhere'; readonly root: string; readonly label: string; readonly code: null; readonly at: string | null };

// The folder a project of the document lives in, as the CLI names it (relative paths are the reading project's).
export function projectFolder(root: string, project: TimelineProject | undefined): string | undefined {
  if (!project?.reachable || !project.path) return undefined;
  return normalize(isAbsolute(project.path) ? project.path : join(root, project.path));
}

export interface EventsOptions {
  // A folder as the file system resolves it (links followed), so one project reached by two paths is one project.
  // Identity by default.
  readonly canonical?: (folder: string) => string;
}

interface Placed {
  readonly event: TimelineEvent;
  readonly owner: Owner;
  readonly reader: string;
  readonly order: number;
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
  'November', 'December'];

// "2099-07" → "July 2099"; another value is shown as the CLI gave it.
export function monthLabel(key: string): string {
  const match = /^(\d{4})-(\d{2})$/.exec(key);
  const month = match ? Number(match[2]) : 0;
  return match && month >= 1 && month <= 12 ? `${MONTHS[month - 1]} ${match[1]}` : key;
}

// The CLI's time as a reader sees it: the day for a record that dates a day, else the day and the UTC time.
export function eventWhen(event: Pick<TimelineEvent, 'time' | 'day'>): string {
  const day = event.time.slice(0, 10);
  const clock = /T(\d{2}:\d{2})/.exec(event.time)?.[1];
  return event.day || !clock ? day : `${day} ${clock} UTC`;
}

function eventTone(event: TimelineEvent): { codicon: string; tone?: Tone } {
  if ((event.kind === 'milestone' || event.kind === 'milestone_outcome') && event.state) {
    const look = stateLook(event.state);
    return { codicon: event.kind === 'milestone' ? 'milestone' : look.codicon, tone: look.tone };
  }
  if (event.kind === 'milestone_moved') return { codicon: 'calendar', tone: 'warning' };
  return { codicon: KIND_ICONS[event.kind as EventKind] ?? 'circle-small-filled' };
}

function eventNode(placed: Placed, id: string, several: boolean): ViewNode {
  const { event, owner } = placed;
  const day = (value: string | null) => value?.slice(0, 10);
  const facts = [
    several || owner.kind === 'elsewhere' ? owner.label : undefined,
    eventWhen(event),
    kindWords(event.kind),
    event.state ?? undefined,
    event.kind === 'milestone_moved' && event.moved_from && event.moved_to ? undefined
      : event.moved_from ? `first due ${day(event.moved_from)}` : undefined,
    event.end ? `until ${day(event.end)}` : undefined,
  ].filter((part): part is string => Boolean(part));
  const where = event.path === null ? (event.ref ? `tag ${event.ref}` : 'no file') : `${event.path}${event.line ? `:${event.line}` : ''}`;
  const tooltip = [
    `${event.title}`,
    `${kindWords(event.kind)} · ${eventWhen(event)}${event.end ? ` until ${eventWhen({ time: event.end, day: event.day })}` : ''}`,
    ...(event.state ? [`State: ${event.state} (steward timeline)`] : []),
    ...(event.internal ? [`Internal deadline: ${day(event.internal)}`] : []),
    ...(event.moved_from ? [`Moved from ${day(event.moved_from)}${event.moved_to ? ` to ${day(event.moved_to)}` : ''}`] : []),
    ...(event.ref && event.path !== null ? [`Commit or tag: ${event.ref}`] : []),
    `Source: ${owner.label}${owner.code ? ` (${owner.code})` : ''} · ${where}`,
    ...(owner.kind === 'elsewhere'
      ? [`${owner.label} is not open in this window${owner.at ? ` (${owner.at})` : ''}; open it to open its files.`] : []),
  ].join('\n');
  const opens = owner.kind === 'open' && event.path !== null;
  return {
    id, kind: 'timeline-event', label: event.title, description: facts.join(' · '), tooltip, icon: eventTone(event),
    root: opens ? owner.root : placed.reader,
    source: `${TIMELINE_SOURCE} · ${owner.label} · ${where}`,
    code: event.kind,
    ...(opens ? { command: 'openFile' as const, path: join(owner.root, event.path!), ...(event.line ? { line: event.line } : {}) } : {}),
    next: opens ? 'Open the source to read the record at its line.'
      : event.path === null ? 'A tag has no file; `git show` the tag in the project to read it.'
        : `Open ${owner.label} in this window to open ${event.path}.`,
  };
}

const PROBLEMS = Object.freeze({
  none: 'not read yet',
  loading: 'reading steward timeline --events…',
  'not-configured': 'not set up: the CLI found no steward.toml it accepts',
  unreadable: 'the output of steward timeline --events was unreadable; see the log',
  failed: 'steward timeline --events did not finish; see the log',
});

// Each open project's events placed at their source, then one list, newest first. Within one document the CLI's
// order is kept (it is newest first already); an event that two open projects read (one names the other in its
// exchange) is kept once, from the project whose own record it is.
export function placeEvents(inputs: readonly EventsInput[], options: EventsOptions = {}): Placed[] {
  const canonical = options.canonical ?? ((folder: string) => folder);
  const open = new Map(inputs.map((input) => [canonical(normalize(input.root)), input]));
  const own: Placed[] = [];
  const others: Placed[] = [];
  let order = 0;
  for (const input of inputs) {
    if (input.read?.kind !== 'ready') continue;
    const doc = input.read.doc;
    const selfCode = doc.projects[0]?.code ?? null;
    for (const event of doc.events) {
      let owner: Owner;
      if (event.project === null) {
        owner = { kind: 'open', root: input.root, label: input.name, code: selfCode };
      } else {
        const entry = doc.projects.find((project) => project.code === event.project);
        const folder = projectFolder(input.root, entry);
        const opened = folder === undefined ? undefined : open.get(canonical(folder));
        owner = opened
          ? { kind: 'open', root: opened.root, label: opened.name, code: event.project }
          : { kind: 'elsewhere', root: input.root, label: event.project, code: null, at: folder === undefined ? null : canonical(folder) };
      }
      (event.project === null ? own : others).push({ event, owner, reader: input.root, order: order++ });
    }
  }
  const seen = new Set<string>();
  const kept: Placed[] = [];
  for (const placed of [...own, ...others]) {
    const { event, owner } = placed;
    const key = JSON.stringify([owner.kind === 'open' ? canonical(normalize(owner.root)) : owner.label, event.kind, event.time,
      event.path, event.line, event.title]);
    if (seen.has(key)) continue;
    seen.add(key);
    kept.push(placed);
  }
  // Newest first by the CLI's time; at one time, the order the documents give (`order`, the sort is stable).
  return newestFirst(kept.sort((a, b) => a.order - b.order), (placed) => placed.event.time, () => undefined);
}

// The month an event is filed under: its UTC year and month, as the CLI's time writes them.
export const monthKey = (event: Pick<TimelineEvent, 'time'>) => event.time.slice(0, 7);

// The panel: a note, then one group per month, newest first, each with its events newest first. With several
// projects open, one timeline across them (each row names its project); a project whose read gave nothing says why.
export function timelineNodes(inputs: readonly EventsInput[], options: EventsOptions = {}): ViewNode[] {
  if (!inputs.length) return [];
  const several = inputs.length > 1;
  const note: ViewNode = {
    id: 'timeline/source', kind: 'timeline-note', label: several ? 'Research timeline across the open projects' : 'Research timeline',
    description: `${TIMELINE_SOURCE}${several ? ' --all-projects' : ''} · newest first`, tooltip: TIMELINE_NOTE,
    icon: { codicon: 'info', tone: 'info' },
  };
  const problems: ViewNode[] = inputs.flatMap((input): ViewNode[] => {
    if (!input.supported) {
      return [{ id: `timeline/problem/${input.root}`, kind: 'timeline-note', label: several ? `${input.name}: ${TIMELINE_UNSUPPORTED}` : TIMELINE_UNSUPPORTED,
        icon: { codicon: 'warning', tone: 'warning' }, root: input.root, command: 'upgradeCli' }];
    }
    const kind = input.read?.kind ?? 'none';
    if (kind === 'ready') return [];
    return [{ id: `timeline/problem/${input.root}`, kind: 'timeline-note', label: several ? `${input.name}: ${PROBLEMS[kind]}` : PROBLEMS[kind],
      icon: kind === 'loading' ? { codicon: 'sync~spin' } : { codicon: 'warning', tone: 'warning' }, root: input.root }];
  });
  const notes: ViewNode[] = inputs.flatMap((input) => input.read?.kind === 'ready'
    ? [...input.read.doc.notes.map((text, i): ViewNode => ({ id: `timeline/note/${input.root}/${i}`, kind: 'timeline-note',
      label: several ? `${input.name}: ${text}` : text, description: 'steward timeline --events', icon: { codicon: 'info' }, root: input.root })),
    ...input.read.doc.projects.filter((project) => !project.reachable).map((project, i): ViewNode => ({
      id: `timeline/unreachable/${input.root}/${i}`, kind: 'timeline-note',
      label: `${project.code ?? 'a project'}: ${project.note ?? 'not read'}`,
      description: several ? `named by ${input.name}` : 'named by the exchange', icon: { codicon: 'info' }, root: input.root,
      tooltip: `steward timeline --events --all-projects could not read ${project.code ?? 'this project'}: ${project.note ?? 'not read'}.`,
    }))] : []);
  const placed = placeEvents(inputs, options);
  const months = new Map<string, Placed[]>();
  for (const item of placed) {
    const key = monthKey(item.event);
    months.set(key, [...(months.get(key) ?? []), item]);
  }
  const groups = [...months].map(([key, items], index): ViewNode => ({
    id: `timeline/month/${key}`, kind: 'timeline-month', label: monthLabel(key),
    description: `${items.length} event${items.length === 1 ? '' : 's'}`,
    tooltip: `${items.length} dated record${items.length === 1 ? '' : 's'} in ${monthLabel(key)} (UTC), newest first.`,
    icon: { codicon: 'calendar' }, expanded: index < 3,
    children: items.map((item, i) => eventNode(item, `timeline/month/${key}/${i}`, several)),
  }));
  const empty: ViewNode[] = !groups.length && !problems.length
    ? [{ id: 'timeline/empty', kind: 'timeline-note', label: 'No dated records yet', icon: { codicon: 'info' },
      tooltip: 'steward timeline --events found no dated milestone, decision, release, paper, review, research record or sprint.' }]
    : [];
  return [note, ...problems, ...notes, ...empty, ...groups];
}

// ── The Schedule page ────────────────────────────────────────────────────────────────────────────────────────

export interface Schedule {
  readonly svg: string;
  // The chart's own text alternative: its <title> and <desc>.
  readonly title: string;
  readonly description: string;
}

const ENTITIES: Readonly<Record<string, string>> = Object.freeze({ amp: '&', lt: '<', gt: '>', quot: '"', apos: '\'' });

export function decodeSvgText(value: string): string {
  return value.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (whole, name: string) => {
    if (name[0] === '#') {
      const code = name[1].toLowerCase() === 'x' ? parseInt(name.slice(2), 16) : Number(name.slice(1));
      return Number.isSafeInteger(code) && code > 0 && code <= 0x10ffff ? String.fromCodePoint(code) : whole;
    }
    return ENTITIES[name.toLowerCase()] ?? whole;
  }).replace(/\s+/g, ' ').trim();
}

// The CLI's SVG, when it is one: a single <svg> element with its <title> and <desc> (the text alternative charts.py
// writes). Anything else is unreadable.
export function parseSchedule(stdout: string): Schedule | undefined {
  const svg = stdout.trim();
  if (!/^<svg[\s>]/.test(svg) || !svg.endsWith('</svg>') || !/xmlns="http:\/\/www\.w3\.org\/2000\/svg"/.test(svg.slice(0, 400))) return undefined;
  const title = /<title(?:\s[^>]*)?>([^<]*)<\/title>/.exec(svg)?.[1];
  const description = /<desc(?:\s[^>]*)?>([^<]*)<\/desc>/.exec(svg)?.[1];
  if (title === undefined || description === undefined) return undefined;
  return { svg, title: decodeSvgText(title), description: decodeSvgText(description) };
}

export function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', '\'': '&#39;' })[char]!);
}

// The Schedule page: the CLI's SVG as an image (a data: URL in an <img>, so nothing in it runs), then its text
// alternative. No script; the content security policy allows data: images and nothing else.
export function scheduleHtml(schedule: Schedule, options: { project: string; command: string }): string {
  const image = `data:image/svg+xml;base64,${Buffer.from(schedule.svg, 'utf8').toString('base64')}`;
  // The description lists the events after "Newest first:", separated by "; ".
  const [summary, list] = splitDescription(schedule.description);
  const items = list.length ? `<ol>${list.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ol>` : '';
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:">
<title>${escapeHtml(`Schedule: ${options.project}`)}</title>
</head>
<body>
<h1>${escapeHtml(`Schedule: ${options.project}`)}</h1>
<p>Drawn by <code>${escapeHtml(options.command)}</code>: deadlines, buffers, moved dates (the old date faint), sprint windows and today. The image is the CLI's own; the text below is its text alternative.</p>
<img src="${image}" width="100%" alt="${escapeHtml(`${schedule.title}. ${schedule.description}`)}">
<h2>Text alternative</h2>
<p><strong>${escapeHtml(schedule.title)}</strong></p>
<p>${escapeHtml(summary)}</p>
${items}
</body>
</html>
`;
}

// The description before "Newest first:", and the events after it, one per entry.
export function splitDescription(description: string): [string, string[]] {
  const at = description.indexOf('Newest first: ');
  if (at < 0) return [description, []];
  const list = description.slice(at + 'Newest first: '.length).replace(/\.$/, '');
  return [`${description.slice(0, at).trim()} Newest first:`, list.split('; ').map((item) => item.trim()).filter(Boolean)];
}
