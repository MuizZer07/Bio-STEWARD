import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { commands, isAllowed } from '../../src/cli/commands';
import { FeatureDetector } from '../../src/cli/features';
import { parseRecordPaths, parseResearchRecords, parseStudies, recordsNodes, type ResearchRecordsDocument, type StudiesDocument } from '../../src/model/records';

const fixtures = join(__dirname, '..', '..', '..', 'test', 'fixtures', 'cockpit', 'full');
const raw = (file: string) => readFileSync(join(fixtures, file), 'utf8');
const project = { root: '/project', name: 'Example', supported: true };

describe('Records explorer (N02)', () => {
  it('detects the three JSON reads by capability and builds fixed read-only invocations', async () => {
    // The pinned CLI, as package.json names it (the fixtures come from it).
    const pinnedCli = JSON.parse(readFileSync(join(__dirname, '..', '..', '..', 'package.json'), 'utf8')).bioSteward.testedWithCli;
    const versions = { minimumCli: '0.20.6', testedWithCli: pinnedCli };
    for (const version of [versions.testedWithCli, versions.minimumCli]) {
      const pinned = version === versions.testedWithCli;
      const detected = await new FeatureDetector(versions).detect({
        cliPath: '/steward',
        async run({ args }) {
          if (args[0] === '--version') return { kind: 'completed', exitCode: 0, stdout: `steward ${version}\n`, stderr: '' };
          return { kind: 'completed', exitCode: pinned ? 0 : 64, stdout: pinned ? raw('interface.json') : '', stderr: '' };
        },
      });
      assert.ok('capabilities' in detected);
      for (const capability of ['researchRecords', 'studies', 'recordPaths'] as const) {
        assert.equal(detected.capabilities[capability], pinned);
      }
    }
    for (const [invocation, group, action] of [
      [commands.researchList(), 'research', 'list'],
      [commands.studyList(), 'study', 'list'],
      [commands.recordPaths(), 'research', 'map'],
    ] as const) {
      assert.ok(isAllowed(invocation));
      assert.deepEqual(invocation.args, [group, action, '--format', 'json']);
      assert.equal(invocation.repoIndex, 2);
      assert.equal(invocation.confirmation, false);
    }
  });

  it('orders CLI research records by date and natural ID, marks attention and resolves custom paths', () => {
    const doc = parseResearchRecords(raw('research-list/geo-records.json'));
    const paths = parseRecordPaths(raw('record-paths/geo-records.json'));
    assert.ok(doc && paths);
    const nodes = recordsNodes('researchRecords', [{
      ...project, researchRecords: { kind: 'ready', doc }, recordPaths: { kind: 'ready', doc: paths },
    }]);
    const ids = ['gap-10', 'gap-2', 'gap-99'];
    assert.deepEqual(nodes.map(({ path }) => path), [...ids, 'gap-invalid'].map((id) => `development/record-notes/${id}.toml`));
    for (const [index, id] of ids.entries()) {
      const item: ResearchRecordsDocument['records'][number] | undefined = doc.records.find((record) => record.id === id);
      assert.ok(item);
      assert.equal(nodes[index].label, item.title);
      assert.ok(nodes[index].description?.startsWith([item.date, item.kind, item.id, item.check].join(' · ')));
    }
    assert.deepEqual(nodes.map((node) => node.description?.includes('Needs attention')), [true, false, false, true]);
    assert.ok(nodes.every(({ command }) => command === 'openFile'));
  });

  it('shows each CLI study verdict in highest-ID order and keeps projects separate', () => {
    const doc = parseStudies(raw('study-list/geo-records.json'));
    assert.ok(doc);
    const paths = parseRecordPaths(raw('record-paths/geo-records.json'));
    assert.ok(paths);
    const input = { ...project, studies: { kind: 'ready', doc } as const, recordPaths: { kind: 'ready', doc: paths } as const };
    const nodes = recordsNodes('studies', [input, { ...input, root: '/other', name: 'Other' }]);
    assert.deepEqual(nodes.map(({ root }) => root), ['/project', '/other']);
    for (const group of nodes) {
      assert.deepEqual(group.children?.map(({ path }) => path),
        ['development/studies/study-10.toml', 'development/studies/pd-substantia-nigra.toml']);
      for (const node of group.children ?? []) {
        const study: StudiesDocument['studies'][number] | undefined = doc.studies.find(({ title }) => title === node.label);
        assert.ok(study);
        assert.equal(node.description, `${study.id} · ${study.kind} · ${study.status} · Fingerprint: ${study.check ?? 'unavailable'}`);
        assert.equal(node.root, group.root);
      }
    }
  });

  it('handles unavailable verdicts or paths and refuses unreadable documents', () => {
    const study = { id: 'study', title: 'Study', kind: 'reanalysis', status: 'active', check: null, inputs: 0, papers: [] };
    const doc = parseStudies(JSON.stringify({ schema: 'steward.study_list/0.1', studies: [study], invalid: [] }));
    assert.ok(doc);
    const [row] = recordsNodes('studies', [{ ...project, studies: { kind: 'ready', doc } }]);
    assert.match(row.description ?? '', /Fingerprint: unavailable · File unavailable/);
    assert.equal(row.command, undefined);
    assert.equal(parseStudies(JSON.stringify({ schema: 'steward.study_list/0.1', studies: [{ ...study, check: 3 }], invalid: [] })), undefined);
    assert.equal(parseResearchRecords('{"schema":"steward.research_list/0.1","records":[]}'), undefined);
    assert.equal(parseRecordPaths('{"schema":"steward.research_map/0.2","nodes":[]}'), undefined);
    assert.match(recordsNodes('studies', [{ ...project, supported: false }])[0].label, /needs a CLI that offers steward study list/);
  });
});
