import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { commands, isAllowed } from '../../src/cli/commands';
import { FeatureDetector } from '../../src/cli/features';
import { parseReleaseReadiness, releaseReadinessNodes, readinessAction } from '../../src/model/releaseReadiness';

const root = join(__dirname, '..', '..', '..');
const full = join(root, 'test', 'fixtures', 'cockpit', 'full');
const fixture = () => readFileSync(join(full, 'release-readiness', 'toy.json'), 'utf8');

describe('Release Readiness (B02)', () => {
  it('opts in through the pinned CLI contract and builds a fixed read-only invocation', async () => {
    const { bioSteward } = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
    for (const version of [bioSteward.testedWithCli, bioSteward.minimumCli]) {
      const published = JSON.parse(readFileSync(join(full, 'interface.json'), 'utf8'));
      published.tool_version = version;
      const detected = await new FeatureDetector(bioSteward).detect({
        cliPath: '/steward',
        async run({ args }) {
          if (args[0] === '--version') return { kind: 'completed', exitCode: 0, stdout: `steward ${version}\n`, stderr: '' };
          return { kind: 'completed', exitCode: 0, stdout: JSON.stringify(published), stderr: '' };
        },
      });
      assert.ok('capabilities' in detected);
      assert.equal(detected.capabilities.releaseReadiness, true);
    }
    const invocation = commands.releaseReadiness();
    assert.ok(isAllowed(invocation));
    assert.deepEqual(invocation.args, ['release', 'readiness', '--format', 'json']);
    assert.equal(invocation.repoIndex, 2);
    assert.equal(invocation.confirmation, false);
  });

  it('orders blockers before unknown items and folds the remaining checks', () => {
    const doc = parseReleaseReadiness(fixture());
    assert.ok(doc);
    assert.deepEqual(doc, JSON.parse(fixture()));
    const project = { root: '/project', name: 'Project', read: { kind: 'ready', doc } as const };
    const [first, second] = releaseReadinessNodes([project, { ...project, root: '/other', name: 'Other' }]);
    assert.deepEqual([first.label, second.label], ['Project', 'Other']);
    const [summary, ...rows] = first.children ?? [];
    const failures = doc.items.filter(({ state }) => state === 'fail');
    const unknown = doc.items.filter(({ state }) => state === 'unknown');
    assert.equal(summary.label, `${doc.version} · ${failures.length} blocker · ${unknown.length} unknown`);
    assert.deepEqual(rows.filter(({ code }) => code).map(({ code }) => code), [...failures, ...unknown].map(({ id }) => id));
    assert.deepEqual(rows.filter(({ children }) => children).map(({ expanded }) => expanded), [undefined, undefined]);
    assert.deepEqual(rows.find(({ code }) => code === 'changelog')?.contexts, ['open_file']);
    const legacy = { ...doc.items[0], action: undefined };
    assert.equal(readinessAction(legacy), undefined);
  });

  it('reads only the recorded typed actions and ignores a legacy fix or an invalid action', () => {
    const raw = readFileSync(join(root, 'test', 'recorded', 'release-readiness', 'actions-v1.1.json'), 'utf8');
    const doc = parseReleaseReadiness(raw);
    assert.ok(doc);
    const [summary, ...rows] = releaseReadinessNodes([{ root: '/project', name: 'Project', read: { kind: 'ready', doc } }]);
    assert.equal(summary.label, '1.0.3 · 2 blockers · 1 unknown');
    assert.deepEqual(rows.slice(0, 3).map(({ code, contexts }) => [code, contexts]),
      [['changelog', ['open_file']], ['gate', ['run_check']], ['worktree', undefined]]);
    assert.ok(rows.every(({ label, description }) => !/ELIGIBLE|steward check/.test(`${label} ${description}`)));
    assert.equal(parseReleaseReadiness(JSON.stringify({ ...doc, state: 'passed' })), undefined);
    for (const action of [{ kind: 'open_file', target: '../CHANGELOG.md' },
      { kind: 'run_check', target: 'default --final' }, { kind: 'reply', target: 'example' },
      { kind: 'run_check', target: '--help' }, null, { kind: 'command', target: 'git status' }]) {
      assert.equal(readinessAction({ ...doc.items[0], action, fix: 'steward check' }), undefined);
    }
  });
  it('test_s111_e1_release_readiness_preserves_the_typed_sprint_task', () => {
    const doc = parseReleaseReadiness(fixture());
    assert.ok(doc);
    const sprint = { id: 'sprints', title: 'Sprint work', state: 'fail' as const, detail: 'Review the task.',
      fix: 'arbitrary command text', action: { kind: 'open_sprint', target: 'example-sprint/T1' } };
    const [, row] = releaseReadinessNodes([{
      root: '/project', name: 'Project', read: { kind: 'ready', doc: { ...doc, items: [sprint] } },
    }]);
    assert.deepEqual(row.contexts, ['open_sprint']);
    assert.deepEqual(row.sprintTarget, { sprint: 'example-sprint', task: 'T1' });
    assert.equal(row.path, undefined);
  });

});
