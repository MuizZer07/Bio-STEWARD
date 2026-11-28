import { strict as assert } from 'node:assert';
import { parsePlans, type Plan } from '../../src/model/full';
import { planSummary, plansNodes, planTasks } from '../../src/model/plans';

const source = { title: 'Example plan', state: 'recorded', path: 'development/INDEX.md', line: 8 };
const noDrift = { date: null, scope: [], order: [], changes: [] };
const stored = [
  { ...source, id: 'sprint-3', kind: 'sprint', date: '2099-06-01',
    progress: { done: 1, total: 2, tasks: [{ id: 'T2', state: 'done' }, { id: 'T10', state: 'ready' }] },
    drift: { unplanned_tasks: ['T10'], missing_tasks: [] } },
  { ...source, id: 'milestone-2', kind: 'milestone', date: '2099-05-01',
    progress: { gate: { passed: 4, required: 5 }, tasks: { done: 3, total: 6, open: ['T2', 'T9', 'T10'], unknown: ['T9'] } },
    drift: { ...noDrift, date: { moves: 2, days: -4, recorded_move: true }, order: [{}] } },
  { ...source, id: 'release-1', kind: 'release', date: '2099-01-01', progress: { tag: 'v1.0.0' },
    drift: { changed_since_tag: true } },
  { ...source, id: 'roadmap-1', kind: 'roadmap', date: null, progress: null, drift: noDrift },
];
const raw = (plans: readonly unknown[] = stored, schema = 'steward.plans/0.1') =>
  JSON.stringify({ schema, plans, history: 'available', notes: [] });

describe('V02 Plans model', () => {
  it('validates the published document and preserves the CLI order and source anchors', () => {
    const doc = parsePlans(raw());
    assert.ok(doc);
    const nodes = plansNodes([{ root: '/project', name: 'Project', supported: true, plans: { kind: 'ready', doc } }]);
    assert.deepEqual(nodes.map((row) => row.label), stored.map((plan) => `${plan.id} · ${plan.title}`));
    for (const [index, row] of nodes.entries()) {
      const plan = stored[index];
      assert.deepEqual(row.anchor, { path: plan.path, line: plan.line });
      assert.ok(row.description?.includes(plan.state));
    }
  });

  it('shows each kind of progress and drift using the supplied fields', () => {
    const doc = parsePlans(raw());
    assert.ok(doc);
    assert.deepEqual(doc.plans.map(planSummary), [
      ['recorded', '1/2 tasks done', 'Drift: unplanned tasks · T10'],
      ['recorded', '4/5 required rules passed', '3/6 tasks done', 'Drift: 2 deadline changes · -4 days · move recorded',
        'Drift: 1 order findings'],
      ['recorded', 'Tag v1.0.0', 'Drift: specification changed since the tag'],
      ['recorded', 'No progress recorded', 'No drift reported'],
    ]);
  });

  it('keeps sprint task chronology and uses highest ID first for undated milestone tasks', () => {
    const doc = parsePlans(raw());
    assert.ok(doc);
    const [sprint, milestone, release] = doc.plans;
    assert.equal(planTasks(sprint), '1/2 tasks done\nT2 · done\nT10 · ready');
    assert.equal(planTasks(milestone), '3/6 tasks done\nT10 · open\nT9 · unknown\nT2 · open');
    assert.match(planTasks(release), /no task entries/);
  });

  it('supports older and empty projects alongside a project with plan records', () => {
    const empty = parsePlans(raw([]));
    assert.ok(empty);
    const nodes = plansNodes([
      { root: '/old', name: 'Older project', supported: false },
      { root: '/empty', name: 'Empty project', supported: true, plans: { kind: 'ready', doc: empty } },
    ]);
    assert.deepEqual(nodes.map((node) => node.root), ['/old', '/empty']);
    assert.match(nodes[0].children?.[0].label ?? '', /needs a CLI/);
    assert.equal(nodes[1].children?.[0].label, 'No plans recorded.');
  });

  it('rejects unknown tags, absolute paths, invalid lines and malformed progress or drift', () => {
    const [sprint] = stored;
    assert.equal(parsePlans(raw(stored, 'steward.plans/9')), undefined);
    for (const change of [{ path: '/outside' }, { path: 'C:\\outside' }, { line: 0 },
      { progress: { done: 1, total: '2', tasks: [] } }, { drift: { missing_tasks: 1 } }]) {
      assert.equal(parsePlans(raw([{ ...sprint, ...change }])), undefined);
    }
    assert.equal(parsePlans(raw([{ ...sprint, drift: null }]))?.plans[0].drift, null);
  });

  it('uses a distinct note when drift is unavailable', () => {
    const [release] = parsePlans(raw())!.plans.filter((plan): plan is Extract<Plan, { kind: 'release' }> => plan.kind === 'release');
    assert.ok(planSummary({ ...release, drift: null }).includes('Drift unavailable'));
  });
});
