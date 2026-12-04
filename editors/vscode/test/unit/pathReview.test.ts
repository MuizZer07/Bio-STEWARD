import { strict as assert } from 'node:assert';
import { commands } from '../../src/cli/commands';
import { parsePublicationPath, parseReviewImpact, parseReviewRounds } from '../../src/model/full';
import { pathNodes, reviewsNodes } from '../../src/model/pathReview';

// The pinned CLI (package.json bioSteward.testedWithCli): the fixtures come from it.

const project = { root: '/workspace', name: 'Research', supported: true };
const reviewDocument = (rounds: unknown[]) => JSON.stringify({ schema: 'steward.review_round/0.1', rounds });

describe('Path and Review Rounds (W02)', () => {
  it('builds only fixed local invocations and validates the round argument', () => {
    assert.deepEqual(commands.path().args, ['path', '--format', 'json']);
    assert.deepEqual(commands.reviewStatus().args, ['review', 'status', '--format', 'json']);
    assert.deepEqual(commands.reviewImpact('round-2').args, ['review', 'impact', 'round-2', '--format', 'json']);
    assert.deepEqual(commands.reviewLetter('round-2').args, ['review', 'letter', 'round-2']);
    assert.equal(commands.reviewLetter('round-2').confirmation, false);
    for (const id of ['../round', '--draft', '--yes', 'round\n', 'two words']) {
      assert.throws(() => commands.reviewImpact(id), /Invalid review round ID/);
      assert.throws(() => commands.reviewLetter(id), /Invalid review round ID/);
    }
  });

  it('keeps the CLI stage and record order and opens the supporting record', () => {
    const stage = {
      id: 'review', label: 'Review', state: 'INCOMPLETE', summary: 'One round needs a response', next: 'Record the response.',
      areas: ['review'], records: ['development/reviews/round-2/round.toml', 'development/reviews/round-1/round.toml'],
      rules: [{ id: 'R-13', state: 'INCOMPLETE', summary: 'A record is missing', path: null }],
      contradictions: [],
    };
    const json = { schema: 'steward.path/0.1', stages: [stage, { ...stage, id: 'manuscript', label: 'Manuscript' }] };
    const doc = parsePublicationPath(JSON.stringify(json));
    assert.ok(doc);
    const nodes = pathNodes([{ ...project, path: { kind: 'ready', doc } }]);
    assert.deepEqual(nodes.map(({ label }) => label), ['Review', 'Manuscript']);
    assert.equal(nodes[0].description, 'Work remains');
    assert.ok(nodes[0].details?.includes(stage.summary));
    assert.deepEqual(nodes[0].children?.filter(({ command }) => command === 'openFile').map(({ path }) => path), stage.records);
    assert.equal(parsePublicationPath(JSON.stringify({ ...json, stages: [{ ...stage, records: [42] }] })), undefined);
  });

  it('renders review rounds by date and natural ID, with dispositions, responses and CLI impact', () => {
    const comment = {
      id: 'R1.2', reviewer: 'Reviewer 1', path: 'development/reviews/round-10/comments/R1.2.toml',
      comment: 'Please explain the comparison.', disposition: 'declined', reason: 'Outside the study scope.',
      response: 'The manuscript now states the scope.', missing: [],
    };
    const round = { id: 'round-10', path: 'development/reviews/round-10/round.toml', paper: 'main', title: 'Study',
      received: '2026-11-02', comments: [comment, { ...comment, id: 'R1.10', disposition: null, response: '', missing: ['response'] }],
      manifest: 'development/reviews/round-10/submitted.json', counts: { comments: 2, answered: 1 },
      gate: { eligible: false, notes: [] }, invalid: [],
    };
    const doc = parseReviewRounds(reviewDocument([{ ...round, id: 'round-2' }, { ...round, id: 'round-99', received: '2026-11-01' }, round]));
    assert.ok(doc);
    const impact = parseReviewImpact(JSON.stringify({
      schema: 'steward.review_impact/0.1', round: round.id, paper: round.paper, manifest: round.manifest, numbers_from: 'manifest file',
      unexplained: 1, notes: [], linked_but_unchanged: [],
      changes: [{ kind: 'number', ref: 'value:total', path: null, state: 'changed', before: '2', after: '3',
        explained_by: [], unexplained: true }],
    }));
    assert.ok(impact);
    const impacts = new Map([[round.id, { kind: 'ready' as const, doc: impact }]]);
    const nodes = reviewsNodes([{ ...project, reviews: { kind: 'ready', doc }, impacts }]);
    assert.deepEqual(nodes.map(({ code }) => code), ['round-10', 'round-2', 'round-99']);
    assert.match(nodes[0].description ?? '', /1 of 2 answered/);
    const comments = nodes[0].children?.filter(({ kind }) => kind === 'review-comment');
    assert.deepEqual(comments?.map(({ label }) => label), [comment.comment, comment.comment]);
    assert.ok(comments?.every(({ path }) => path === comment.path));
    assert.equal(comments?.[1].description, comment.disposition);
    assert.ok(comments?.[1].details?.includes(comment.response));
    assert.equal(comments?.[1].children?.[0].path, comment.path);
    const changes = nodes[0].children?.find(({ kind }) => kind === 'review-impact')?.children;
    assert.deepEqual(changes?.map(({ label, description, details }) => [label, description, details]),
      [['value:total', 'number · changed · Unexplained', 'This number was changed.\nNo reviewer comment explains the change.\nBefore · 2\nAfter · 3']]);
    assert.equal(parseReviewRounds(reviewDocument([{ ...round, id: '--draft' }])), undefined);
  });
});
