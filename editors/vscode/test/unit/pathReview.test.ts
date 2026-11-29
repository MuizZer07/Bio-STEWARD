import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { commands } from '../../src/cli/commands';
import { FeatureDetector } from '../../src/cli/features';
import type { RunResult } from '../../src/cli/runner';
import { parsePublicationPath, parseReviewImpact, parseReviewRounds } from '../../src/model/full';
import { pathNodes, reviewsNodes } from '../../src/model/pathReview';

// The pinned CLI (package.json bioSteward.testedWithCli): the fixtures come from it.
const PIN: string = JSON.parse(readFileSync(join(__dirname, '..', '..', '..', 'package.json'), 'utf8')).bioSteward.testedWithCli;

const project = { root: '/workspace', name: 'Research', supported: true };
const reviewDocument = (rounds: unknown[]) => JSON.stringify({ schema: 'steward.review_round/0.1', rounds });

describe('Path and Review Rounds (W02)', () => {
  it('detects the published commands on 0.25.0, and offers guidance on 0.20.6', async () => {
    const pin = PIN;
    const source = join(__dirname, '..', '..', '..', 'test', 'fixtures', 'cockpit', 'full', 'interface.json');
    for (const version of [pin, '0.20.6']) {
      const detected = await new FeatureDetector({ minimumCli: '0.20.6', testedWithCli: pin }).detect({
        cliPath: '/steward',
        run: async ({ args }): Promise<RunResult> => {
          if (args[0] === '--version') return { kind: 'completed', exitCode: 0, stdout: `steward ${version}\n`, stderr: '' };
          return { kind: 'completed', exitCode: version === pin ? 0 : 64,
            stdout: version === pin ? readFileSync(source, 'utf8') : '', stderr: '' };
        },
      });
      assert.ok('capabilities' in detected);
      for (const capability of ['publicationPath', 'reviewStatus', 'reviewImpact'] as const) {
        assert.equal(detected.capabilities[capability], version === pin);
      }
    }
    assert.match(pathNodes([{ ...project, supported: false }])[0].label, /steward path.*0.25/);
    assert.match(reviewsNodes([{ ...project, supported: false, impactSupported: false }])[0].label, /steward review status.*0.25/);
  });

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

  it('keeps the CLI stage and record order and exposes file and details actions', () => {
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
    assert.equal(nodes[0].description, stage.state);
    assert.equal(nodes[0].next, stage.next);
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
    const nodes = reviewsNodes([{ ...project, reviews: { kind: 'ready', doc }, impactSupported: true, impacts }]);
    assert.deepEqual(nodes.map(({ code }) => code), ['round-10', 'round-2', 'round-99']);
    assert.match(nodes[0].description ?? '', /1\/2 answered · Not eligible/);
    const comments = nodes[0].children?.filter(({ kind }) => kind === 'review-comment');
    assert.deepEqual(comments?.map(({ label }) => label), ['R1.10 · Reviewer 1', 'R1.2 · Reviewer 1']);
    assert.equal(comments?.[1].description, comment.disposition);
    assert.ok(comments?.[1].details?.includes(comment.response));
    assert.equal(comments?.[1].children?.[0].path, comment.path);
    const changes = nodes[0].children?.find(({ kind }) => kind === 'review-impact')?.children;
    assert.deepEqual(changes?.map(({ label, description, details }) => [label, description, details]),
      [['value:total', 'number · changed · Unexplained', 'Before · 2\nAfter · 3']]);
    assert.equal(parseReviewRounds(reviewDocument([{ ...round, id: '--draft' }])), undefined);
  });
});
