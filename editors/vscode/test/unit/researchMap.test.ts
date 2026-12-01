import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { CliRunner } from '../../src/cli/runner';
import { chartHtml, chartNodes, parseChartImage, parseCharts, parseResearchMap, researchMapNodes } from '../../src/model/researchMap';

const fixtures = join(__dirname, '..', '..', '..', 'test', 'recorded', 'research-map');
const fixture = (name: string) => readFileSync(join(fixtures, name), 'utf8');

describe('N01 Research map and Charts', () => {
  for (const name of ['geo', 'toy']) {
    it(`uses the CLI grouping and newest-first order on ${name}`, () => {
      const map = parseResearchMap(fixture(`${name}.json`));
      const image = parseChartImage(fixture(`${name}.svg`));
      const charts = parseCharts(fixture(`${name}.charts.json`));
      assert.ok(map && image && charts);
      const input = { root: '/project', name, read: { kind: 'ready', doc: map } as const };
      const rows = researchMapNodes([{ ...input, image: { kind: 'ready', doc: image } }]);
      assert.equal(rows[0]?.kind, 'research-map-image');
      assert.deepEqual(rows.slice(1).map((row) => row.kind), [...new Set(map.nodes.map((node) => node.kind))].map(() => 'research-map-kind'));
      assert.deepEqual(rows.flatMap((group) => group.children ?? []).map(({ label, path, command }) => [label, path, command]),
        map.nodes.map((node) => [node.title, node.path, 'openFile']));
      assert.deepEqual(chartNodes([{ ...input, read: { kind: 'ready', doc: charts } }])
        .map(({ label, code, description }) => [label, code, description]),
        charts.charts.map(({ title, id, available, reason }) => [title, id, available ? 'Available' : reason]));
    });
  }

  it('keeps marked nodes and describes their marks in words', () => {
    const path = 'research/notes.md';
    const read = parseResearchMap(JSON.stringify({
      schema: 'steward.research_map/0.1', edges: [], dangling: [],
      nodes: [
        { id: 'new', kind: 'research record', state: 'recorded', title: 'Newer', marks: [], path },
        { id: 'earlier', kind: 'research record', state: 'recorded', title: 'Earlier', marks: ['dead-end'], path },
        { id: 'outcome', kind: 'validation', state: 'superseded', title: 'Outcome', marks: ['contradicts', 'stale'], path },
      ],
    }));
    assert.ok(read);
    const groups = researchMapNodes([{ root: '/project', name: 'A project', read: { kind: 'ready', doc: read } }]);
    assert.deepEqual(groups[1].children?.map(({ label }) => label), ['Newer', 'Earlier']);
    assert.match(groups[1].children?.[1].description ?? '', /Dead end/);
    assert.match(groups[2].children?.[0].description ?? '', /Contradicts · Stale/);
  });

  it('groups the records and charts by project and reports unreadable output', () => {
    const map = parseResearchMap(fixture('toy.json'));
    const charts = parseCharts(fixture('toy.charts.json'));
    assert.ok(map && charts);
    const first = { root: '/first', name: 'First project', supported: true };
    const second = { root: '/second', name: 'Second project', read: { kind: 'unreadable' } as const };
    const mapRows = researchMapNodes([{ ...first, read: { kind: 'ready', doc: map } }, second]);
    const chartRows = chartNodes([{ ...first, read: { kind: 'ready', doc: charts } }, second]);
    for (const rows of [mapRows, chartRows]) {
      assert.deepEqual(rows.map(({ root, label }) => [root, label]), [[first.root, first.name], [second.root, second.name]]);
      assert.match(rows[1].children?.map(({ label }) => label).join(' ') ?? '',
        rows === mapRows ? /Could not read the research map/ : /Could not read charts/);
    }
  });

  it('rejects invalid CLI responses', () => {
    assert.equal(parseResearchMap('{"schema":"steward.research_map/0.1","nodes":[null],"edges":[],"dangling":[]}'), undefined);
    assert.equal(parseCharts('{"schema":"steward.charts/0.1","project":"project","charts":[{"argv":"steward"}]}'), undefined);
    assert.equal(parseChartImage('Finished.'), undefined);
  });

  it('renders SVG bytes only in a data image and escapes surrounding content', () => {
    const svg = '<svg xmlns="http://www.w3.org/2000/svg" aria-label="Peak memory &amp; duration"><title>One bar</title>' +
      '<script>alert(0)</script><image href="https://example.invalid/image"/></svg>';
    const image = parseChartImage(svg);
    assert.equal(image?.title, 'Peak memory & duration');
    assert.ok(image);
    const html = chartHtml(image, '<script>alert(1)</script>');
    assert.match(html, /default-src 'none'; img-src data:; base-uri 'none'; form-action 'none'/);
    assert.doesNotMatch(html, /<svg|<script|https?:\/\//);
    assert.match(html, /alt="Peak memory &amp; duration"/);
    const base64 = /<img src="data:image\/svg\+xml;base64,([^"]+)"/.exec(html)?.[1];
    assert.equal(Buffer.from(base64 ?? '', 'base64').toString('utf8'), svg);
  });

  it('checks chart argv before the CLI runner can queue the invocation', async () => {
    const recorded: string[] = [];
    const cli = new CliRunner({ cli: process.execPath, root: tmpdir(), isTrusted: () => true,
      onRun: (args) => recorded.push(args.join(' ')) });
    const denied = [
      [], ['steward'], ['/path/to/steward', 'tokens', 'report', '--svg'],
      ['steward', 'tokens', 'report', '--svg', '--repo', '/elsewhere'],
      ['steward', 'diff', 'runs', '--metric', 'memory', '--svg', 'file.svg'],
      ['steward', 'authorize', 'sign-pending', '--yes'],
    ];
    for (const argv of denied) assert.equal((await cli.runChart(argv)).kind, 'process-error');
    assert.deepEqual(recorded, []);

    const document = parseCharts(fixture('toy.charts.json'));
    assert.ok(document);
    const untrusted = new CliRunner({ cli: process.execPath, root: tmpdir(), isTrusted: () => false });
    for (const entry of document.charts) {
      assert.deepEqual(await untrusted.runChart(entry.argv), { kind: 'untrusted' }, entry.id);
    }
  });
});
