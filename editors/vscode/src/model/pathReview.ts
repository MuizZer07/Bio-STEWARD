import { fullProblem, type FullRead, type PathDocument, type ReviewImpactDocument, type ReviewRoundsDocument } from './full';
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

export function pathNodes(inputs: readonly (ProjectInput & { readonly path?: FullRead<PathDocument> })[], paperId?: string): ViewNode[] {
  return projectNodes(inputs, 'path', ({ root, path }, projectId) => {
    const id = paperId ? `${paperId}/path` : projectId;
    if (path?.kind !== 'ready') return [note(id, root, PATH_SOURCE,
      fullProblem(path?.kind ?? 'none', 'publication stages'))];
    if (!path.doc.stages.length) return [note(id, root, PATH_SOURCE, 'All publication stages are hidden.')];
    // Stage order and the newest-first record, rule and contradiction lists come from steward path.
    return path.doc.stages.flatMap((stage): ViewNode[] => {
      const key = `${id}/${stage.id}`;
      const children: ViewNode[] = [
        ...stage.records.map((path, index) => file(`${key}/record/${index}`, root, PATH_SOURCE, path)),
        ...stage.contradictions.map(({ path, claim }, index) =>
          file(`${key}/contradiction/${index}`, root, PATH_SOURCE, path, claim)),
        ...stage.rules.flatMap(({ state, summary, path }, index): ViewNode[] =>
          path ? [{ ...file(`${key}/rule/${index}`, root, PATH_SOURCE, path, summary), description: state }] : []),
      ];
      return children.length ? [{
        id: key, kind: 'path-stage', root, source: PATH_SOURCE, label: stage.label, description: stage.state,
        tooltip: stage.summary, children, command: 'openFile', path: children[0].path,
      }] : [];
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
    ...node, description: `${doc.unexplained} unexplained`, command: 'openFile', path: manifest,
    tooltip: [`Submitted numbers from ${doc.numbers_from}`, ...doc.notes].join('\n'),
    next: doc.unexplained ? 'Review the unexplained changes against the reviewer comments.' : 'Review the changes since submission.',
    // Individual changes are undated. The CLI supplies their order by kind and reference.
    children: [
      ...doc.changes.map((change, index): ViewNode => {
        const id = `${node.id}/change/${index}`;
        const explanation = change.unexplained ? 'Unexplained' : change.explained_by.join(', ');
        return {
          id, kind: 'publication-detail', root, source, label: change.ref,
          command: 'openFile', path: change.path && change.state !== 'removed' ? change.path : manifest,
          description: [change.kind, change.state, explanation].filter(Boolean).join(' · '),
          details: [change.before === null ? '' : `Before · ${change.before}`, change.after === null ? '' : `After · ${change.after}`,
            ...change.explained_by.map((comment) => `Explained by ${comment}`)].filter(Boolean).join('\n'),
        };
      }),
      ...doc.linked_but_unchanged.map(({ comment, change }, index) =>
        file(`${node.id}/unchanged/${index}`, root, source, manifest, `${comment} links ${change}, which has not changed.`)),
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
        path: round.path, command: 'openFile',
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
              path: comment.path, command: 'openFile',
              description: comment.disposition ?? 'No disposition',
              details: [`Comment\n${comment.comment}`, comment.reason ? `Reason\n${comment.reason}` : '',
                `Response\n${comment.response || 'No response recorded'}`,
                comment.missing.length ? `Missing · ${comment.missing.join(', ')}` : ''].filter(Boolean).join('\n\n'),
              next: comment.missing.length ? 'Open the comment file to complete the missing fields.' : 'Open the comment file to review the response.',
              children: [file(`${id}/file`, root, REVIEW_SOURCE, comment.path, 'Open comment file')],
            };
          }),
          ...highestFirst(round.invalid, (record) => record.path).map(({ path, error }, index): ViewNode => ({
            ...file(`${key}/invalid/${index}`, root, REVIEW_SOURCE, path), description: 'Invalid comment', tooltip: error,
          })),
          ...impactNodes(root, key, round.id, round.manifest, impacts?.get(round.id)),
          file(`${key}/record`, root, REVIEW_SOURCE, round.path, 'Open round record'),
          file(`${key}/manifest`, root, REVIEW_SOURCE, round.manifest, 'Open submitted manifest'),
        ],
      };
    });
  });
}
