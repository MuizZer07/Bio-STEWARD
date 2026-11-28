import { fullProblem, type FullRead, type PathDocument, type ReviewImpactDocument, type ReviewRoundsDocument } from './full';
import { highestFirst, newestFirst } from './order';
import { PANELS } from './panels';
import type { ViewNode } from './views';

export const PATH_SOURCE = 'steward path --format json';
export const REVIEW_SOURCE = 'steward review status --format json';
const IMPACT_SOURCE = 'steward review impact';

export type ReviewImpacts = ReadonlyMap<string, FullRead<ReviewImpactDocument>>;

interface ProjectInput {
  readonly root: string;
  readonly name: string;
  readonly supported: boolean;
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
  return { id, kind: 'publication-note', label, root, source };
}

export function pathNodes(inputs: readonly (ProjectInput & { readonly path?: FullRead<PathDocument> })[]): ViewNode[] {
  return projectNodes(inputs, 'path', ({ root, supported, path }, id) => {
    if (!supported) return [note(id, root, PATH_SOURCE, `${PANELS.path.helps} Requires steward path (0.25 or newer).`)];
    if (path?.kind !== 'ready') return [note(id, root, PATH_SOURCE,
      `${PANELS.path.helps} ${fullProblem(path?.kind ?? 'none', PATH_SOURCE)}`)];
    if (!path.doc.stages.length) return [note(id, root, PATH_SOURCE, `${PANELS.path.helps} All publication stages are hidden.`)];
    // Stage order and the newest-first record, rule and contradiction lists come from steward path.
    return path.doc.stages.map((stage): ViewNode => {
      const key = `${id}/${stage.id}`;
      return {
        id: key, kind: 'path-stage', root, source: PATH_SOURCE, label: stage.label, description: stage.state,
        tooltip: stage.summary, next: stage.next,
        details: [stage.summary, `Check areas · ${stage.areas.join(', ')}`, ...stage.records].join('\n'),
        children: [
          ...stage.records.map((path, index) => file(`${key}/record/${index}`, root, PATH_SOURCE, path)),
          ...stage.contradictions.map(({ path, claim }, index): ViewNode => ({
            id: `${key}/contradiction/${index}`, kind: 'publication-detail', root, source: PATH_SOURCE,
            label: `Contradiction · ${claim}`, path, command: 'openFile',
          })),
          ...stage.rules.map(({ id, state, summary, path }, index): ViewNode => ({
            id: `${key}/rule/${index}`, kind: 'publication-detail', root, source: PATH_SOURCE, label: id,
            description: state, tooltip: summary, ...(path ? { path, command: 'openFile' } : {}),
          })),
        ],
      };
    });
  });
}

interface ReviewsInput extends ProjectInput {
  readonly reviews?: FullRead<ReviewRoundsDocument>;
  readonly impactSupported: boolean;
  readonly impacts?: ReviewImpacts;
}

function impactNode(root: string, key: string, round: string, supported: boolean, impact?: FullRead<ReviewImpactDocument>): ViewNode {
  const source = `${IMPACT_SOURCE} ${round} --format json`;
  const node = { id: `${key}/impact`, kind: 'review-impact' as const, label: 'Impact since submission', root, source };
  if (!supported) return { ...node, description: 'Requires a CLI that offers steward review impact.' };
  if (impact?.kind !== 'ready') return { ...node, description: fullProblem(impact?.kind ?? 'none', source) };
  const doc = impact.doc;
  return {
    ...node, description: `${doc.unexplained} unexplained`,
    tooltip: [`Submitted numbers from ${doc.numbers_from}`, ...doc.notes].join('\n'),
    next: doc.unexplained ? 'Review the unexplained changes against the reviewer comments.' : 'Review the changes since submission.',
    // Individual changes are undated. The CLI supplies their order by kind and reference.
    children: [
      ...doc.changes.map((change, index): ViewNode => {
        const id = `${node.id}/change/${index}`;
        const explanation = change.unexplained ? 'Unexplained' : change.explained_by.join(', ');
        return {
          id, kind: 'publication-detail', root, source, label: change.ref,
          description: [change.kind, change.state, explanation].filter(Boolean).join(' · '),
          details: [change.before === null ? '' : `Before · ${change.before}`, change.after === null ? '' : `After · ${change.after}`,
            ...change.explained_by.map((comment) => `Explained by ${comment}`)].filter(Boolean).join('\n'),
          children: change.path && change.state !== 'removed' ? [file(`${id}/file`, root, source, change.path)] : undefined,
        };
      }),
      ...doc.linked_but_unchanged.map(({ comment, change }, index) =>
        note(`${node.id}/unchanged/${index}`, root, source, `${comment} links ${change}, which has not changed.`)),
      ...(!doc.changes.length ? [note(`${node.id}/none`, root, source, 'No changes reported.')] : []),
    ],
  };
}

export function reviewsNodes(inputs: readonly ReviewsInput[]): ViewNode[] {
  return projectNodes(inputs, 'reviews', ({ root, supported, reviews, impactSupported, impacts }, id) => {
    if (!supported) return [note(id, root, REVIEW_SOURCE, `${PANELS.reviews.helps} Requires steward review status (0.25 or newer).`)];
    if (reviews?.kind !== 'ready') return [note(id, root, REVIEW_SOURCE,
      `${PANELS.reviews.helps} ${fullProblem(reviews?.kind ?? 'none', REVIEW_SOURCE)}`)];
    if (!reviews.doc.rounds.length) return [note(id, root, REVIEW_SOURCE, `${PANELS.reviews.helps} No review rounds recorded.`)];
    return newestFirst(reviews.doc.rounds, (round) => round.received, (round) => round.id).map((round): ViewNode => {
      const key = `${id}/${round.id}`;
      return {
        id: key, kind: 'review-round', root, code: round.id, source: REVIEW_SOURCE,
        label: [round.id, round.title || round.paper].join(' · '),
        description: `${round.received} · ${round.counts.answered}/${round.counts.comments} answered · ${round.gate.eligible ? 'Eligible' : 'Not eligible'}`,
        tooltip: round.gate.notes.join('\n'),
        next: round.gate.eligible ? 'Build the response letter.' : 'Complete the review responses and resolve the gate findings.',
        children: [
          ...highestFirst(round.comments, (comment) => comment.id).map((comment, index): ViewNode => {
            const id = `${key}/comment/${index}`;
            return {
              id, kind: 'review-comment', root, source: REVIEW_SOURCE, label: `${comment.id} · ${comment.reviewer}`,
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
          impactNode(root, key, round.id, impactSupported, impacts?.get(round.id)),
          file(`${key}/record`, root, REVIEW_SOURCE, round.path, 'Open round record'),
          file(`${key}/manifest`, root, REVIEW_SOURCE, round.manifest, 'Open submitted manifest'),
        ],
      };
    });
  });
}
