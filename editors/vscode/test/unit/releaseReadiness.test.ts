import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { commands, isAllowed } from '../../src/cli/commands';
import { FeatureDetector } from '../../src/cli/features';
import { parseReleaseReadiness, releaseReadinessNodes, readinessFix } from '../../src/model/releaseReadiness';

const root = join(__dirname, '..', '..', '..');
const full = join(root, 'test', 'fixtures', 'cockpit', 'full');
const fixture = () => readFileSync(join(full, 'release-readiness', 'toy.json'), 'utf8');

describe('Release Readiness (B02)', () => {
  it('opts in through the pinned CLI contract and builds a fixed read-only invocation', async () => {
    const { bioSteward } = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
    const published = readFileSync(join(full, 'interface.json'), 'utf8');
    for (const version of [bioSteward.testedWithCli, bioSteward.minimumCli]) {
      const pinned = version === bioSteward.testedWithCli;
      const detected = await new FeatureDetector(bioSteward).detect({
        cliPath: '/steward',
        async run({ args }) {
          if (args[0] === '--version') return { kind: 'completed', exitCode: 0, stdout: `steward ${version}\n`, stderr: '' };
          return { kind: 'completed', exitCode: pinned ? 0 : 64, stdout: pinned ? published : '', stderr: '' };
        },
      });
      assert.ok('capabilities' in detected);
      assert.equal(detected.capabilities.releaseReadiness, pinned);
    }
    const invocation = commands.releaseReadiness();
    assert.ok(isAllowed(invocation));
    assert.deepEqual(invocation.args, ['release', 'readiness', '--format', 'json']);
    assert.equal(invocation.repoIndex, 2);
    assert.equal(invocation.confirmation, false);
  });

  it('shows all CLI states and fixes in checklist order, grouped by project', () => {
    const doc = parseReleaseReadiness(fixture());
    assert.ok(doc);
    assert.deepEqual(doc, JSON.parse(fixture()));
    const project = { root: '/project', name: 'Project', supported: true, read: { kind: 'ready', doc } as const };
    const other = { ...project, root: '/other', name: 'Other', read: {
      kind: 'ready', doc: { ...doc, state: 'unknown', items: [{ ...doc.items[0], state: 'unknown' }] },
    } as const };
    const [first, second] = releaseReadinessNodes([project, other]);
    assert.deepEqual([first.label, second.label], ['Project', 'Other']);
    const [summary, ...items] = first.children ?? [];
    assert.equal(summary.label, doc.tag);
    assert.equal(summary.description, 'not ready');
    assert.equal(second.children?.[0].description, 'unknown');
    assert.deepEqual(items.map(({ code, label, description, details }) => ({ code, label, description, details })),
      doc.items.map(({ id, title, state, fix, detail }) => ({
        code: id, label: title, description: fix ? `${state} · ${fix}` : state, details: detail,
      })));
    assert.deepEqual(items.find(({ code }) => code === 'changelog')?.contexts, ['file']);
    assert.ok(items.every(({ root }) => root === project.root));
    assert.equal(releaseReadinessNodes([{ ...project, supported: false }])[0].kind, 'release-readiness-note');
  });

  it('keeps malformed data out of the panel and requires a single-line command or a project-relative file for actions', () => {
    const value = JSON.parse(fixture());
    assert.equal(parseReleaseReadiness(JSON.stringify({ ...value, state: 'passed' })), undefined);
    assert.equal(parseReleaseReadiness(JSON.stringify({ ...value, schema: 'steward.release_readiness/0.2' })), undefined);
    assert.equal(parseReleaseReadiness(JSON.stringify({ ...value, items: [{ ...value.items[0], fix: [] }] })), undefined);

    const item = { title: 'Example', detail: '', state: 'fail' } as const;
    assert.equal(readinessFix({ ...item, id: 'findings', fix: 'development/Review Findings.md' }), 'file');
    assert.equal(readinessFix({ ...item, id: 'gate', fix: 'steward check --summary' }), 'command');
    assert.equal(readinessFix({ ...item, id: 'public-release', fix: 'steward release status' }), 'command');
    for (const fix of ['steward release publish v1.0.0 --dry-run', 'steward release publish v1.0.0 --push']) {
      assert.equal(readinessFix({ ...item, id: 'public-release', fix }), undefined, `${fix} is shown, never run`);
    }
    for (const fix of ['../CHANGELOG.md', '.git/config', '/CHANGELOG.md', 'C:/CHANGELOG.md']) {
      assert.equal(readinessFix({ ...item, id: 'changelog', fix }), undefined);
    }
    for (const fix of ['git status\ngit tag v1.0.0', 'steward check --yes', 'steward check\u001b']) {
      assert.equal(readinessFix({ ...item, id: 'gate', fix }), undefined);
    }
  });
});
