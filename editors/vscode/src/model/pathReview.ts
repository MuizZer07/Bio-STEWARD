import { fullProblem, type FullRead, type PathDocument, type ReviewImpactDocument, type ReviewRound, type ReviewRoundsDocument } from './full';
import { highestFirst, newestFirst } from './order';
import type { ViewNode } from './views';

export const PATH_SOURCE = 'steward path --format json';
export const REVIEW_SOURCE = 'steward review status --format json';
const IMPACT_SOURCE = 'steward review impact';

export type ReviewImpacts = ReadonlyMap<string, FullRead<ReviewImpactDocument>>;

interface ProjectInput {
  readonly root: string;
  readonly name: string;
}

function projectNodes<T extends ProjectInput>(
  inputs: readonly T[], panel: 'path' | 'reviews', build: (input: T, id: string) => ViewNode[],
): ViewNode[] {
  return inputs.flatMap((input) => {
    const id = JSON.stringify([input.root, panel]);
    const children = build(input, id);
    return inputs.length === 1 ? children : [
      { id, kind: 'publication-project', label: input.name, root: input.root, children, expanded: true },
    ];
  });
}

function file(id: string, root: string, source: string, path: string, label = path): ViewNode {
  return { id, kind: 'publication-file', label, root, path, source, command: 'openFile' };
}

function note(id: string, root: string, source: string, label: string): ViewNode {
  return { id, kind: 'publication-note', label, root, source, tooltip: `Source: ${source}` };
}

function pathStatus(state: string): string {
  switch (state) {
    case 'PASS': return 'The checks passed';
    case 'FAIL': return 'Some checks failed';
    case 'INCOMPLETE': return 'Work remains';
    case 'UNKNOWN': return 'The state could not be checked';
    case 'NOT_APPLICABLE': return 'The checks do not apply';
    default: return state;
  }
}

export function pathNodes(inputs: readonly (ProjectInput & { readonly path?: FullRead<PathDocument> })[], paperId?: string): ViewNode[] {
  return projectNodes(inputs, 'path', ({ root, path }, projectId) => {
    const id = paperId ? `${paperId}/path` : projectId;
    if (path?.kind !== 'ready') return [note(id, root, PATH_SOURCE,
      fullProblem(path?.kind ?? 'none', 'publication stages'))];
    if (!path.doc.stages.length) return [note(id, root, PATH_SOURCE, 'All publication stages are hidden.')];
    // Stage order and the newest-first record, rule and contradiction lists come from steward path.
    return path.doc.stages.map((stage): ViewNode => {
      const key = `${id}/${stage.id}`;
      const children: ViewNode[] = [
        ...stage.records.map((path, index) => file(`${key}/record/${index}`, root, PATH_SOURCE, path)),
        ...stage.contradictions.map(({ path, claim }, index) =>
          ({ ...file(`${key}/contradiction/${index}`, root, PATH_SOURCE, path, claim), kind: 'publication-detail' as const,
            details: `The path reports a contradiction for this claim. Review the record in ${path}.` })),
        ...stage.rules.map(({ state, summary, path }, index): ViewNode => ({
          id: `${key}/rule/${index}`, root, source: PATH_SOURCE, kind: 'publication-detail',
          label: summary, description: pathStatus(state), details: `${summary}\n${pathStatus(state)}.`, path: path ?? undefined,
        })),
      ];
      return {
        id: key, kind: 'path-stage', root, source: PATH_SOURCE, label: stage.label, description: pathStatus(stage.state),
        tooltip: stage.summary, details: `${stage.summary}\n${pathStatus(stage.state)}.`,
        next: stage.next, children,
      };
    });
  });
}

interface ReviewsInput extends ProjectInput {
  readonly reviews?: FullRead<ReviewRoundsDocument>;
  readonly impacts?: ReviewImpacts;
}

function impactNodes(root: string, key: string, round: string, manifest: string, impact?: FullRead<ReviewImpactDocument>): ViewNode[] {
  const source = `${IMPACT_SOURCE} ${round} --format json`;
  const node = { id: `${key}/impact`, kind: 'review-impact' as const, label: 'Impact since submission', root, source };
  if (impact?.kind !== 'ready') return [];
  const doc = impact.doc;
  return [{
    ...node, description: `${doc.unexplained} unexplained`, path: manifest,
    details: [`The CLI reported ${doc.unexplained} unexplained ${doc.unexplained === 1 ? 'change' : 'changes'}.`, `Submitted numbers came from ${doc.numbers_from}.`,
      ...doc.notes, ...doc.changes.map(({ ref, state }) => `${ref} was ${state}.`),
      ...doc.linked_but_unchanged.map(({ comment, change }) => `${comment} links ${change}, which has not changed.`)].join('\n'),
    next: doc.unexplained ? 'Review the unexplained changes against the reviewer comments.' : 'Review the changes since submission.',
    // Individual changes are undated. The CLI supplies their order by kind and reference.
    children: [
      ...doc.changes.map((change, index): ViewNode => {
        const id = `${node.id}/change/${index}`;
        const explanation = change.unexplained ? 'Unexplained' : change.explained_by.join(', ');
        const current = change.path && change.state !== 'removed' ? change.path : undefined;
        return {
          id, kind: 'publication-detail', root, source, label: change.ref,
          path: current ?? manifest, contexts: [current ? 'current-review-file' : 'submitted-baseline'],
          description: [change.kind, change.state, explanation].filter(Boolean).join(' · '),
          details: [`This ${change.kind} was ${change.state}.`, change.unexplained ? 'No reviewer comment explains the change.' : '', change.before === null ? '' : `Before · ${change.before}`, change.after === null ? '' : `After · ${change.after}`,
            ...change.explained_by.map((comment) => `Explained by ${comment}`)].filter(Boolean).join('\n'),
        };
      }),
      ...doc.linked_but_unchanged.map(({ comment, change }, index) =>
        ({ ...file(`${node.id}/unchanged/${index}`, root, source, manifest), kind: 'publication-detail' as const,
          label: change, contexts: ['submitted-baseline'], details: `${comment} links ${change}, which has not changed.` })),
    ],
  }];
}

export function reviewsNodes(inputs: readonly ReviewsInput[]): ViewNode[] {
  return projectNodes(inputs, 'reviews', ({ root, reviews, impacts }, id) => {
    if (reviews?.kind !== 'ready') return [note(id, root, REVIEW_SOURCE,
      fullProblem(reviews?.kind ?? 'none', 'review rounds'))];
    if (!reviews.doc.rounds.length) return [note(id, root, REVIEW_SOURCE, 'No review rounds recorded yet.')];
    return newestFirst(reviews.doc.rounds, (round) => round.received, (round) => round.id).map((round): ViewNode => {
      const key = `${id}/${round.id}`;
      return {
        id: key, kind: 'review-round', root, code: round.id, source: REVIEW_SOURCE,
        label: round.title || round.id,
        description: `${round.received} · ${round.counts.answered} of ${round.counts.comments} answered`,
        path: round.path, details: roundFacts(round).join('\n'),
        tooltip: round.gate.notes.join('\n'),
        next: round.gate.eligible ? 'Build the response letter.' : 'Complete the review responses and resolve the gate findings.',
        children: [
          ...highestFirst(round.comments, (comment) => comment.id).map((comment, index): ViewNode => {
            const id = `${key}/comment/${index}`;
            const firstLine = Array.from(comment.comment.split(/\r?\n/, 1)[0]);
            const preview = firstLine.length > 55 ? `${firstLine.slice(0, 54).join('')}…` : firstLine.join('');
            return {
              id, kind: 'review-comment', root, source: REVIEW_SOURCE, label: preview || `Comment from ${comment.reviewer}`,
              tooltip: comment.comment,
              path: comment.path,
              description: comment.disposition ?? 'No disposition',
              details: [`Comment from ${comment.reviewer}\n${comment.comment}`, comment.disposition ? `Disposition: ${comment.disposition}.` : '', comment.reason ? `Reason\n${comment.reason}` : '',
                `Response\n${comment.response || 'No response recorded'}`,
                comment.missing.length ? `Missing · ${comment.missing.join(', ')}` : ''].filter(Boolean).join('\n\n'),
              next: comment.missing.length ? 'Open the comment file to complete the missing fields.' : 'Open the comment file to review the response.',
              children: [file(`${id}/file`, root, REVIEW_SOURCE, comment.path, 'Open comment file')],
            };
          }),
          ...highestFirst(round.invalid, (record) => record.path).map(({ path, error }, index): ViewNode => ({
            id: `${key}/invalid/${index}`, kind: 'review-comment', root, source: REVIEW_SOURCE, path,
            label: 'Invalid comment', description: path, details: `The comment could not be read. ${error}`,
            next: 'Open the comment file to fix the reported problem.',
          })),
          ...impactNodes(root, key, round.id, round.manifest, impacts?.get(round.id)),
          file(`${key}/record`, root, REVIEW_SOURCE, round.path, 'Open round record'),
          { id: `${key}/manifest`, kind: 'publication-detail', root, source: REVIEW_SOURCE, path: round.manifest,
            label: 'Submitted manifest', code: 'submitted-manifest' },
        ],
      };
    });
  });
}

export function roundFacts(round: ReviewRound): string[] {
  return [
    `Reviews for ${round.paper} arrived on ${round.received}.`,
    `${round.counts.answered} of ${round.counts.comments} comments have an answer.`,
    round.gate.eligible ? 'The response letter can be built.' : 'The response letter has outstanding blockers.',
    ...round.gate.notes,
    ...highestFirst(round.comments, (comment) => comment.id)
      .filter(({ missing }) => missing.length)
      .map(({ id, missing }) => `Comment ${id} still needs ${missing.join(', ')}.`),
    ...highestFirst(round.invalid, ({ path }) => path).map(({ path, error }) => `${path} could not be read. ${error}`),
  ];
}
