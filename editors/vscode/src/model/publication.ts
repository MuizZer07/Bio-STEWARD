// W01 (RELEASE_v0.25.0_SPEC; design v0.9 §1, §3): the Papers and Talks panels of the Publication group, from
// `steward paper status --format json` and `steward talk status --format json`. Every word, state and count shown is
// the CLI's; this file only arranges it. Papers the user pinned (kept per machine, src/ui/publication.ts) come first;
// otherwise both lists keep the CLI's order, which is newest first (by the spec's or the plan's modification time).
// Pure: no `vscode` import.
import { posix } from 'node:path';
import {
  fullProblem, type FullRead, type PathDocument, type PaperEntry, type PaperStatusDocument, type PublicationResult, type TalkEntry,
  type TalkStatusDocument,
} from './full';
import { findingText } from './cockpit';
import { pathNodes } from './pathReview';
import { projectRelativePath } from './todayActions';
import { COUNT_ORDER, STATUS_LOOK, type ViewNode } from './views';

export const PAPERS_SOURCE = 'steward paper status --format json';
export const TALKS_SOURCE = 'steward talk status --format json';

export async function publicationRecovery(kind: 'paper' | 'talk', path: string | undefined,
  hasFile: (path: string) => Promise<boolean>) {
  const record = kind === 'paper' ? 'paper spec' : 'talk plan';
  const source = `Open ${record}`;
  const folderReadme = path && projectRelativePath(path) && posix.join(posix.dirname(path), 'README.md');
  if (folderReadme && folderReadme !== 'README.md' && await hasFile(folderReadme)) {
    return { source, readme: { path: folderReadme, label: `Open ${kind} folder README` } };
  }
  if (await hasFile('README.md')) return { source, readme: { path: 'README.md', label: 'Open project README' } };
  const next = path && await hasFile(path) ? `Open the ${record} to continue.`
    : `Restore the ${record} and refresh Papers & Talks.`;
  return { source, next: `No README was found. ${next}` };
}


export const paperRowId = (root: string, name: string) => JSON.stringify([root, 'paper', name]);
export const talkRowId = (root: string, name: string) => JSON.stringify([root, 'talk', name]);
// The key a pin is kept under: the project folder and the paper's name in its steward.toml.
export const pinKey = (root: string, name: string) => JSON.stringify([root, name]);

// Pinned papers first, each group in the order the CLI gave (newest first). A stable partition.
export function pinnedFirst<T>(items: readonly T[], pinned: (item: T) => boolean): T[] {
  return [...items.filter(pinned), ...items.filter((item) => !pinned(item))];
}

const statusText = (status: PublicationResult['status']) => findingText[status];
const statusIcon = (status: PublicationResult['status']) =>
  ({ codicon: STATUS_LOOK[status].codicon, tone: STATUS_LOOK[status].tone });

// The worst status of a list of results, as the CLI ranks them in a summary (FAIL over INCOMPLETE over UNKNOWN over
// PASS; NOT APPLICABLE only when nothing else is there). Used for the talks, whose document has no summary.
const RANK: readonly PublicationResult['status'][] = ['FAIL', 'INCOMPLETE', 'UNKNOWN', 'PASS', 'NOT_APPLICABLE'];
export function worstOf(results: readonly PublicationResult[]): PublicationResult['status'] | null {
  return RANK.find((status) => results.some((result) => result.status === status)) ?? null;
}

export function countsLine(counts: Readonly<Record<string, number>>): string {
  return COUNT_ORDER.filter((status) => (counts[status] ?? 0) > 0)
    .map((status) => `${counts[status]} ${findingText[status]}`).join(' · ');
}

function resultNodes(prefix: string, kind: 'paper-result' | 'talk-result', results: readonly PublicationResult[],
  source: string, root: string, record: string): ViewNode[] {
  // The CLI's evaluation order: results carry no date, so there is nothing to put newest first.
  return results.map((result, index): ViewNode => ({
    id: `${prefix}/result/${index}`, kind,
    label: result.name, root, path: record,
    details: [`${statusText(result.status)}. ${result.reason}`, `Affected item: ${result.subject}`,
      ...(result.details ?? []).map(({ message, path, line }) => [message,
        path ? `See ${path}${line ? ` at line ${line}` : ''}.` : undefined].filter(Boolean).join(' ')),
      ...(result.evidence ?? []).map(({ path }) => `The check recorded evidence in ${path}.`)].filter(Boolean).join('\n'),
    description: `${statusText(result.status)} · ${result.subject}`,
    tooltip: `${statusText(result.status)}: ${result.reason}\nRule: ${result.rule}`,
    icon: statusIcon(result.status), source,
    next: 'Review the affected item, then refresh Papers & Talks to see the current result.',
  }));
}

// ── Papers ────────────────────────────────────────────────────────────────────────────────────────────────────

export const buildLine = (paper: PaperEntry) =>
  paper.build.state === 'built' && paper.build.pdf ? 'PDF built' : 'no PDF built yet';
export const readinessLine = (paper: PaperEntry) => {
  const { worst } = paper.readiness.summary;
  return worst ? `readiness ${statusText(worst)}` : 'no readiness results';
};
export const manifestLine = (paper: PaperEntry) => {
  const { state, not_present: missing } = paper.readiness.submission_manifest;
  return state === 'complete' ? 'manifest complete' : `manifest ${state}${missing.length ? ` · ${missing.length} not present` : ''}`;
};

// What a paper is, in words, for its details page and its agent brief.
export function paperSummary(paper: PaperEntry): string[] {
  const venue = paper.venue.record?.name;
  const { summary, results, submission_manifest: manifest } = paper.readiness;
  return [
    `Paper ${paper.name}${venue ? ` for ${venue}` : ''}`,
    `Spec: ${paper.spec.path}${paper.spec.record ? '' : ' (not readable)'}`,
    `Venue: ${paper.venue.path}${paper.venue.record ? '' : ' (not readable)'}`,
    paper.build.state === 'built' && paper.build.pdf ? `Built PDF: ${paper.build.pdf}` : 'Built PDF: none yet',
    `Readiness: ${summary.worst ? statusText(summary.worst) : 'no results'}${countsLine(summary.counts) ? ` (${countsLine(summary.counts)})` : ''}`,
    ...results.filter((r) => r.status !== 'PASS' && r.status !== 'NOT_APPLICABLE')
      .map((r) => `  ${statusText(r.status)} ${r.rule} ${r.name} · ${r.subject}: ${r.reason}`),
    `Submission manifest: ${manifest.state}`,
    ...manifest.not_present.map((path) => `  not present: ${path}`),
  ];
}

function manifestChecklist(paper: PaperEntry, selected?: string): string {
  const { not_present: missing } = paper.readiness.submission_manifest;
  return [
    selected ? `${selected} is missing from the submission for ${paper.name}.`
      : missing.length ? `Some submission files for ${paper.name} are missing.`
        : `All expected submission files for ${paper.name} are present.`,
    ...missing.filter((path) => path !== selected).map((path) => `Still needed: ${path}`),
  ].join('\n');
}

function missingArtifactStep(paper: PaperEntry, path: string): string {
  if (path === paper.spec.path || path === paper.venue.path) return 'Restore this record, then refresh Papers & Talks.';
  if (/\.pdf$/i.test(path)) return 'Build the PDF with the project’s paper toolchain, then refresh Papers & Talks.';
  return 'Use the paper spec to restore or generate this file, then refresh Papers & Talks.';
}

function paperNode(root: string, paper: PaperEntry, pinned: boolean): ViewNode {
  const id = paperRowId(root, paper.name);
  const venue = paper.venue.record?.name;
  const built = paper.build.state === 'built' && paper.build.pdf !== null;
  const { summary, results, submission_manifest: manifest } = paper.readiness;
  const counts = countsLine(summary.counts);
  const file = (key: string, label: string, path: string, readable: boolean, about?: string): ViewNode => ({
    id: `${id}/${key}`, kind: 'paper-file', label, root, path,
    details: [readable ? `The ${label.toLowerCase()} for ${paper.name} is recorded in ${path}.`
      : `The ${label.toLowerCase()} for ${paper.name} could not be read.`, ...paperSummary(paper)].join('\n'),
    next: readable ? `Open the ${label.toLowerCase()} to review it.` : `Restore or correct ${path}, then refresh Papers & Talks.`,
    description: [path, readable ? about : 'not readable'].filter(Boolean).join(' · '), source: PAPERS_SOURCE,
  });
  return {
    id, kind: 'paper', root, source: PAPERS_SOURCE, anchor: { path: paper.spec.path },
    label: venue ? `${paper.name} · ${venue}` : paper.name,
    description: [...(pinned ? ['pinned'] : []), buildLine(paper), readinessLine(paper), manifestLine(paper)].join(' · '),
    tooltip: paperSummary(paper).join('\n'),
    icon: pinned ? { codicon: 'pinned' } : summary.worst ? statusIcon(summary.worst) : { codicon: 'book' },
    contexts: [pinned ? 'pinned' : 'unpinned', ...(built ? ['pdf'] : [])],
    next: built ? 'Open the PDF, or open the spec to work on the paper.' : 'Build the paper, then refresh Papers & Talks to open its PDF.',
    children: [
      {
        id: `${id}/build`, kind: 'paper-build', root, source: PAPERS_SOURCE, label: 'Build',
        path: built ? paper.build.pdf! : paper.spec.path,
        details: built ? `The PDF for ${paper.name} is available at ${paper.build.pdf}.` : `No PDF has been built for ${paper.name} yet.`,
        description: built ? `PDF built · ${paper.build.pdf}` : 'no PDF built yet',
        icon: { codicon: built ? 'file-pdf' : 'circle-outline' },
        contexts: built ? ['pdf'] : [],
        next: built ? 'Open the PDF to review the build.' : 'Build the PDF, then refresh Papers & Talks.',
      },
      {
        id: `${id}/readiness`, kind: 'paper-readiness', root, source: PAPERS_SOURCE, label: 'Readiness',
        description: [summary.worst ? statusText(summary.worst) : 'no results', ...(counts ? [counts] : [])].join(' · '),
        icon: summary.worst ? statusIcon(summary.worst) : undefined,
        expanded: summary.worst === 'FAIL' || summary.worst === 'INCOMPLETE',
        details: [`Readiness for ${paper.name}. ${summary.worst ? statusText(summary.worst) : 'No results were reported'}.`,
          ...results.map((result) => `${result.name} — ${statusText(result.status)}. ${result.reason}`)].join('\n'),
        next: 'Open an individual check to see its affected item.',
        children: resultNodes(id, 'paper-result', results, PAPERS_SOURCE, root, paper.spec.path),
        path: paper.spec.path,
      },
      {
        id: `${id}/manifest`, kind: 'paper-manifest', root, source: PAPERS_SOURCE, label: 'Submission manifest',
        path: paper.spec.path,
        description: manifest.state === 'complete' ? 'complete'
          : `${manifest.state}${manifest.not_present.length ? ` · ${manifest.not_present.length} not present` : ''}`,
        icon: { codicon: manifest.state === 'complete' ? 'pass' : 'warning',
          tone: manifest.state === 'complete' ? 'passed' : 'warning' },
        details: manifestChecklist(paper),
        next: 'Restore missing inputs or regenerate the named outputs, then refresh Papers & Talks.',
        // The CLI's order (descending natural order of the paths).
        children: manifest.not_present.map((path, index): ViewNode => ({
          id: `${id}/manifest/${index}`, kind: 'paper-missing', root, label: path, description: 'not present', path: paper.spec.path,
          source: PAPERS_SOURCE, details: manifestChecklist(paper, path),
          next: missingArtifactStep(paper, path),
        })),
      },
      file('spec', 'Spec', paper.spec.path, paper.spec.record !== null, paper.spec.record?.type),
      file('venue', 'Venue', paper.venue.path, paper.venue.record !== null, venue),
    ],
  };
}

interface PapersInput {
  readonly root: string;
  readonly name: string;
  readonly papers?: FullRead<PaperStatusDocument>;
  readonly path?: FullRead<PathDocument>;
  readonly pinned: (key: string) => boolean;
}

export function papersNodes(inputs: readonly PapersInput[]): ViewNode[] {
  return inputs.flatMap((input) => {
    const { root, name, papers, pinned } = input;
    const note = (label: string, index = 0): ViewNode => ({ id: `${root}/papers/note/${index}`, kind: 'papers-note', label, root });
    let children: ViewNode[];
    if (papers?.kind !== 'ready') children = [note(fullProblem(papers?.kind ?? 'none', 'papers'))];
    else {
      const isPinned = (paper: PaperEntry) => pinned(pinKey(root, paper.name));
      children = pinnedFirst(papers.doc.papers, isPinned).map((paper) => paperNode(root, paper, isPinned(paper)));
      if (!children.length) children.push(note('No papers are configured for this project.'));
    }
    // The publication path is project-wide (steward path names no paper), so it is shown once, after the papers,
    // and collapsed: under every paper it read as if each paper had its own stages (round 7, Q5).
    const stages = input.path?.kind === 'ready' ? pathNodes([{ root, name, path: input.path }], `${root}/papers`) : [];
    if (stages.length) children.push({ id: `${root}/papers/path`, kind: 'shell-section', label: 'Publication path', root, children: stages });
    return inputs.length === 1 ? children : [{
      id: `${root}/papers`, kind: 'papers-project' as const, label: name, root, children, expanded: true,
    }];
  });
}

// ── Talks ─────────────────────────────────────────────────────────────────────────────────────────────────────

const usable = (value: unknown): value is string | number =>
  (typeof value === 'string' && value !== 'TBD' && value !== 'unknown' && value !== '') || typeof value === 'number';

export function planLine(talk: TalkEntry): string {
  const record = talk.plan.record;
  if (!record) return 'plan not readable';
  return [
    ...(usable(record.purpose) ? [record.purpose] : []),
    ...(usable(record.audience) ? [record.audience] : []),
    ...(usable(record.duration_min) ? [`${record.duration_min} min`] : []),
    ...(usable(record.stage) ? [`stage ${record.stage}`] : []),
  ].join(' · ') || 'plan recorded';
}

export const exportLine = (talk: TalkEntry) =>
  talk.export.state === 'available' && talk.export.path ? 'export available' : 'not exported yet';
export const layoutLine = (talk: TalkEntry) => {
  const worst = worstOf(talk.layout_checks);
  return worst ? `layout ${statusText(worst)}` : 'no layout checks';
};

export function talkSummary(talk: TalkEntry): string[] {
  return [
    `Talk ${talk.name} (${talk.engine})`,
    `Plan: ${talk.plan.path} · ${planLine(talk)}`,
    talk.export.state === 'available' && talk.export.path ? `Export: ${talk.export.path}` : 'Export: none yet',
    `Layout checks: ${talk.layout_checks.length ? '' : 'none'}`,
    ...talk.layout_checks.map((r) => `  ${statusText(r.status)} ${r.rule} ${r.name} · ${r.subject}: ${r.reason}`),
  ];
}

function talkNode(root: string, talk: TalkEntry): ViewNode {
  const id = talkRowId(root, talk.name);
  const exported = talk.export.state === 'available' && talk.export.path !== null;
  const worst = worstOf(talk.layout_checks);
  return {
    id, kind: 'talk', root, source: TALKS_SOURCE, anchor: { path: talk.plan.path },
    label: talk.name,
    description: [talk.engine, planLine(talk), exportLine(talk), layoutLine(talk)].join(' · '),
    tooltip: talkSummary(talk).join('\n'),
    icon: worst ? statusIcon(worst) : { codicon: 'device-camera-video' },
    contexts: exported ? ['export'] : [],
    next: exported ? 'Open the exported deck, or open the plan.' : 'Export the talk with its own toolchain, then refresh Papers & Talks.',
    children: [
      {
        id: `${id}/plan`, kind: 'talk-plan', root, label: 'Plan', command: 'openFile', path: talk.plan.path,
        description: `${talk.plan.path} · ${planLine(talk)}`, source: TALKS_SOURCE,
      },
      {
        id: `${id}/export`, kind: 'talk-export', root, source: TALKS_SOURCE, label: 'Export',
        path: exported ? talk.export.path! : talk.plan.path,
        details: exported ? `The export for ${talk.name} is available at ${talk.export.path}.` : `${talk.name} has no export yet.`,
        description: exported ? `${talk.export.path}` : 'not exported yet',
        icon: { codicon: exported ? 'file-pdf' : 'circle-outline' },
        contexts: exported ? ['export'] : [],
        next: exported ? 'Open the exported deck to review it.'
          : 'Export the deck, then refresh Papers & Talks.',
      },
      {
        id: `${id}/layout`, kind: 'talk-layout', root, source: TALKS_SOURCE, label: 'Layout checks',
        description: worst ? [statusText(worst), `${talk.layout_checks.length} ${talk.layout_checks.length === 1 ? 'check' : 'checks'}`].join(' · ') : 'none',
        icon: worst ? statusIcon(worst) : undefined,
        expanded: worst === 'FAIL' || worst === 'INCOMPLETE',
        children: resultNodes(id, 'talk-result', talk.layout_checks, TALKS_SOURCE, root, talk.plan.path),
        path: talk.plan.path,
        details: [`Layout checks for ${talk.name}. ${worst ? statusText(worst) : 'No layout checks were reported'}.`,
          ...talk.layout_checks.map((result) => `${result.name} — ${statusText(result.status)}. ${result.reason}`)].join('\n'),
        next: 'Open an individual check to see its affected item.',
      },
    ],
  };
}

interface TalksInput {
  readonly root: string;
  readonly name: string;
  readonly talks?: FullRead<TalkStatusDocument>;
}

export function talksNodes(inputs: readonly TalksInput[]): ViewNode[] {
  return inputs.flatMap((input) => {
    const { root, name, talks } = input;
    const note = (label: string, index = 0): ViewNode => ({ id: `${root}/talks/note/${index}`, kind: 'talks-note', label, root });
    let children: ViewNode[];
    if (talks?.kind !== 'ready') children = [note(fullProblem(talks?.kind ?? 'none', 'talks'))];
    else {
      children = talks.doc.talks.map((talk) => talkNode(root, talk));
      if (!children.length) children.push(note('No talks are configured for this project.'));
    }
    return inputs.length === 1 ? children : [{
      id: `${root}/talks`, kind: 'talks-project' as const, label: name, root, children, expanded: true,
    }];
  });
}

export const isPdf = (path: string) => /\.pdf$/i.test(path);
