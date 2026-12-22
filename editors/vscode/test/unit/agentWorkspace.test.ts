import { cliVersions } from './cliVersions';
// B01 (RELEASE_v0.27.0_SPEC): the Agents group's Handoffs, Sprint History and Token Trends, on the pinned CLI's
// fixture outputs (scripts/fixtures.mjs: the geo-agents workspace, the GEO example as published, geo-cockpit).
import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { chartInvocation, commands, handoffShowInvocation, isAllowed } from '../../src/cli/commands';
import { FeatureDetector } from '../../src/cli/features';
import {
  closedLine, countLines, elapsed, handoffNodes, handoffShowCommand, handoffsNewestFirst, parseHandoffs, parseSprints,
  parseTokensTrend, sprintHistoryNodes, sprintSummary, trendLogsLine, trendNodes, type HandoffsDocument, type SprintsDocument, type TokensTrendDocument,
} from '../../src/model/agentWorkspace';
import { pastSprintRows, pastSprintsSection } from '../../src/model/tasks';
import { trendSection, visibleTrendRows } from '../../src/model/agentWorkspace';
import { PANELS } from '../../src/model/panels';
import { chartHtml, parseChartImage } from '../../src/model/researchMap';
import type { ViewNode } from '../../src/model/views';

const extensionRoot = join(__dirname, '..', '..', '..');
const full = (file: string) => readFileSync(join(extensionRoot, 'test', 'fixtures', 'cockpit', 'full', file), 'utf8');
// The pinned CLI, as package.json names it; the fixtures come from it.
const pinnedCli: string = JSON.parse(readFileSync(join(extensionRoot, 'package.json'), 'utf8')).bioSteward.testedWithCli;
const fixtureManifest = JSON.parse(readFileSync(join(extensionRoot, 'test', 'fixtures', 'manifest.json'), 'utf8'));
const one = { root: '/project', name: 'geo-agents', supported: true };

const handoffs = (file = 'session-history/geo-agents.json') => parseHandoffs(full(file)) as HandoffsDocument;
const sprints = (file = 'sprint-list/geo-agents.json') => parseSprints(full(file)) as SprintsDocument;
const trend = (by = 'sprint', workspace = 'geo-agents') =>
  parseTokensTrend(full(`tokens-trend/${workspace}${workspace === 'geo' ? '' : `-${by}`}.json`)) as TokensTrendDocument;
const walk = (nodes: readonly ViewNode[]): ViewNode[] => nodes.flatMap((node) => [node, ...walk(node.children ?? [])]);

describe('Agents group: Handoffs, Sprint History, Token Trends (B01)', () => {
  it('reads fixtures made by the pinned CLI', () => {
    assert.equal(fixtureManifest.cli.version, pinnedCli);
    for (const name of ['full/session-history/geo-agents', 'full/sprint-list/geo-agents', 'full/tokens-trend/geo-agents-sprint',
      'full/tokens-trend-svg/geo-agents-sprint']) {
      assert.equal(fixtureManifest.cockpit.outputs[name].exit_code, 0, name);
    }
  });

  it('detects the three reads from the pinned CLI\'s interface, and builds fixed read-only invocations', async () => {
    const versions = { ...cliVersions };
    const detected = await new FeatureDetector(versions).detect({
      cliPath: '/steward',
      async run({ args }) {
        if (args[0] === '--version') return { kind: 'completed', exitCode: 0, stdout: `steward ${pinnedCli}\n`, stderr: '' };
        return { kind: 'completed', exitCode: 0, stdout: full('interface.json'), stderr: '' };
      },
    });
    assert.ok('capabilities' in detected);
    assert.equal(detected.capabilities.sessionHistory, true);
    assert.equal(detected.capabilities.sprintList, true);
    assert.equal(detected.capabilities.tokensTrend, true);
    for (const [invocation, args] of [
      [commands.sessionHistory(), ['session', 'history', '--format', 'json']],
      [commands.sprintList(), ['sprint', 'list', '--format', 'json']],
      [commands.tokensTrend('agent', 'json'), ['tokens', 'trend', '--by', 'agent', '--format', 'json']],
      [commands.tokensTrend('day', 'svg'), ['tokens', 'trend', '--by', 'day', '--format', 'svg']],
    ] as const) {
      assert.ok(isAllowed(invocation));
      assert.deepEqual(invocation.args, args);
      assert.equal(invocation.repoIndex, 2);
      assert.equal(invocation.confirmation, false);
      assert.deepEqual(invocation.paths, []);
    }
    assert.throws(() => commands.tokensTrend('year' as 'day', 'json'));
    assert.throws(() => commands.tokensTrend('day', 'text' as 'json'));
    // The chart index's tokens-trend entry (CLI 0.27) runs as its stdout form only.
    assert.deepEqual(chartInvocation(['tokens', 'trend', '--format', 'svg'])?.args, ['tokens', 'trend', '--format', 'svg']);
    assert.equal(chartInvocation(['tokens', 'trend', '--format', 'svg', '--output', 'x.svg']), undefined);
  });

  it('puts the three panels in the Agents group, each with a refresh command', () => {
    for (const id of ['handoffs', 'sprintHistory', 'tokenTrends'] as const) {
      assert.equal(PANELS[id].group, id === 'handoffs' ? 'Agents' : 'Work');
      assert.equal(PANELS[id].refresh, `bioSteward.${id}.refresh`);
    }
  });

  it('rejects documents that are not the CLI\'s', () => {
    assert.equal(parseHandoffs(full('sprint-list/geo-agents.json')), undefined);
    assert.equal(parseSprints(full('session-history/geo-agents.json')), undefined);
    assert.equal(parseTokensTrend('{"schema":"steward.tokens_trend/0.2"}'), undefined);
    assert.equal(parseTokensTrend('not json'), undefined);
  });

  describe('Handoffs', () => {
    it('lists the committed handoffs newest first; the newest opens the current file, an older one as committed', () => {
      const doc = handoffs();
      const nodes = handoffNodes([{ ...one, read: { kind: 'ready', doc } }]);
      const rows = nodes.filter((n) => n.kind === 'handoff');
      assert.deepEqual(rows.map((n) => n.label), ['2026-11-28', '2026-11-26', '2026-11-25']);
      assert.equal(rows[0].command, 'openFile');
      assert.equal(rows[0].path, 'development/HANDOFF.md');
      assert.match(rows[0].description ?? '', /Third session · current/);
      for (const [index, older] of rows.slice(1).entries()) {
        const handoff = handoffsNewestFirst(doc)[index + 1];
        assert.equal(older.command, undefined);
        assert.equal(older.path, undefined);
        // E02: the row's code is the commit its click reads through the handoff's show_argv.
        assert.equal(older.code, handoff.commit);
        assert.deepEqual(handoff.show_argv, ['steward', 'session', 'history', '--show', handoff.commit]);
        assert.equal(older.next, 'Open a read-only copy of this handoff.');
        assert.match(older.tooltip ?? '', /steward session history --show [0-9a-f]{40}$/);
        assert.doesNotMatch(older.next ?? '', /git show/);
        assert.match(older.details ?? '', /Next steps:\n- /);
      }
    });

    it('runs a handoff\'s show_argv in its one allowed form, for its own commit only (E02)', () => {
      const [, older] = handoffsNewestFirst(handoffs());
      const commit = older.commit as string;
      const invocation = handoffShowInvocation(older.show_argv, commit);
      assert.ok(invocation && isAllowed(invocation));
      assert.deepEqual(invocation.args, ['session', 'history', '--show', commit]);
      assert.equal(invocation.repoIndex, 2);
      assert.equal(invocation.confirmation, false);
      assert.deepEqual(invocation.paths, []);
      assert.equal(handoffShowCommand(older), `steward session history --show ${commit}`);
      const refused: (readonly string[] | undefined)[] = [
        undefined, [], ['git', 'show', commit], ['steward', 'session', 'history', '--show', 'b'.repeat(40)],
        ['steward', 'session', 'history', '--show', commit, '--repo', '/elsewhere'],
        ['steward', 'session', 'history', '--format', commit], ['steward', 'session', 'show', '--show', commit],
        ['/bin/sh', 'session', 'history', '--show', commit], ['steward', 'session', 'history', '--show', `${commit}..HEAD`],
      ];
      for (const argv of refused) assert.equal(handoffShowInvocation(argv, commit), undefined, JSON.stringify(argv));
      assert.equal(handoffShowInvocation(older.show_argv, null), undefined);
      assert.equal(handoffShowInvocation(['steward', 'session', 'history', '--show', '--all'], '--all'), undefined);
      assert.throws(() => commands.sessionHistoryShow('HEAD'));
      assert.throws(() => commands.sessionHistoryShow('-p'));
    });

    it('opens an older handoff\'s details page when the CLI gave no show_argv', () => {
      const doc = handoffs();
      const stripped = { ...doc, handoffs: doc.handoffs.map((handoff) => ({ ...handoff, show_argv: undefined })) };
      const rows = handoffNodes([{ ...one, read: { kind: 'ready', doc: stripped } }]).filter((n) => n.kind === 'handoff');
      assert.equal(rows[1].code, undefined);
      assert.equal(rows[1].next, 'This handoff has no commit to read it from.');
    });

    it('shows next steps, open decisions and what was added since the handoff before, as the CLI counted it', () => {
      const [newest, second, first] = handoffNodes([{ ...one, read: { kind: 'ready', doc: handoffs() } }]);
      const child = (node: ViewNode, label: string) => node.children?.find((c) => c.label === label);
      assert.deepEqual(child(newest, 'Next steps')?.children?.map((c) => c.label), ['Draw the figures.', 'Record the outcome.']);
      assert.deepEqual(child(newest, 'Open decisions')?.children?.map((c) => c.label), ['Which figure style?']);
      assert.equal(child(newest, 'Since then')?.description, '2 commits · 1 task record · 0 decision records');
      assert.deepEqual(child(newest, 'Since then')?.children?.map((c) => [c.path, c.command]),
        [['development/tasks/GEO-002-normalise.md', 'openFile']]);
      assert.equal(child(second, 'Since then')?.description, '1 commit · 1 task record · 1 decision record');
      assert.equal(child(second, 'Open decisions'), undefined);
      assert.equal(child(first, 'Since then')?.description, 'the first handoff');
    });

    it('shows the CLI\'s note when nothing was committed, and what the CLI needs when it is older', () => {
      const none = handoffNodes([{ ...one, read: { kind: 'ready', doc: handoffs('session-history/geo.json') } }]);
      assert.deepEqual(none.map((n) => n.label), ['No committed handoffs and no current handoff file.']);
      const failed = handoffNodes([{ ...one, read: { kind: 'failed' } }]);
      assert.match(failed[0].label, /Could not finish loading handoffs/);
    });

    it('keeps two handoffs of one day in the CLI\'s order and puts an undated one last', () => {
      const base = handoffs().handoffs[0];
      const doc = { ...handoffs(), handoffs: [
        { ...base, date: null, commit: null }, { ...base, date: '2026-11-20', commit: 'a'.repeat(40) },
        { ...base, date: '2026-11-21', commit: 'b'.repeat(40) }, { ...base, date: '2026-11-21', commit: 'c'.repeat(40) },
      ] };
      assert.deepEqual(handoffsNewestFirst(doc).map((h) => h.commit?.[0] ?? null), ['b', 'c', 'a', null]);
      assert.equal(handoffShowCommand({ ...doc.handoffs[0], show_argv: undefined }), undefined);
    });
  });

  describe('Sprint History', () => {
    it('shows each sprint\'s counts as the CLI gives them, and opens its sprint file when it has no report', () => {
      const doc = sprints();
      const [row] = sprintHistoryNodes([{ ...one, read: { kind: 'ready', doc } }]);
      const sprint = doc.sprints[0];
      assert.equal(row.label, sprint.id);
      assert.equal(row.description, '12 tasks · 6 done · 3 planned · 2 skipped · 1 ready · 2 h 09 min');
      assert.deepEqual(row.sprintTarget, { sprint: sprint.id, task: undefined });
      assert.equal(row.path, undefined);
      const labels = Object.fromEntries((row.children ?? []).map((c) => [c.label, c]));
      assert.equal(labels.States.description, '6 done · 3 planned · 2 skipped · 1 ready');
      assert.deepEqual(labels.Agents.children?.map((c) => [c.label, c.description]), [['shell', '8 tasks']]);
      assert.equal(labels.Outcome.description, 'merged 0 · accepted 0 · reworked 0');
      assert.equal(labels['Open sprint plan'].path, sprint.path);
      assert.equal(labels.Report, undefined);
      // The state counts sum to the CLI's task count; nothing is computed here.
      assert.equal(Object.values(sprint.state_counts).reduce((a, b) => a + b, 0), sprint.task_count);
    });

    it('uses the sprint destination and lists a sprint not started yet', () => {
      const base = sprints().sprints[0];
      const [row] = sprintHistoryNodes([{ ...one, read: { kind: 'ready', doc: { sprints: [{ ...base, report: 'development/sprints/report.md' }] } } }]);
      assert.deepEqual(row.sprintTarget, { sprint: base.id, task: undefined });
      assert.equal(row.path, undefined);
      assert.ok(!row.children?.some((c) => c.label === 'Report'));
      const [planned] = sprintHistoryNodes([{ ...one, read: { kind: 'ready', doc: sprints('sprint-list/geo-cockpit.json') } }]);
      assert.equal(planned.description, '5 tasks · 5 ready');
      assert.equal(planned.children?.find((c) => c.label === 'Ran')?.description, 'not started');
      assert.equal(planned.children?.find((c) => c.label === 'Agents')?.description, 'none recorded');
      const none = sprintHistoryNodes([{ ...one, read: { kind: 'ready', doc: sprints('sprint-list/geo.json') } }]);
      assert.deepEqual(none.map((n) => n.label), ['No sprints recorded.']);
    });

    it('shows a closed sprint as closed, with when and how the CLI recorded it (E02)', () => {
      const base = sprints().sprints[0];
      assert.equal(base.closed, undefined);
      const open = sprintHistoryNodes([{ ...one, read: { kind: 'ready', doc: sprints() } }])[0];
      assert.doesNotMatch(open.description ?? '', /closed/);
      assert.equal(open.children?.some((c) => c.label === 'Closed'), false);
      const closed = { ...base, closed: { time: '2026-11-28T10:00:00Z', via: 'close' as const } };
      const doc = parseSprints(JSON.stringify({ schema: 'steward.sprints/0.1', sprints: [closed] }));
      assert.ok(doc);
      const [row] = sprintHistoryNodes([{ ...one, read: { kind: 'ready', doc } }]);
      assert.match(row.description ?? '', /^closed · 12 tasks · /);
      assert.equal(row.icon?.codicon, 'lock');
      assert.equal(row.children?.find((c) => c.label === 'Closed')?.description, '2026-11-28T10:00:00Z · closed manually');
      assert.match(sprintSummary(doc.sprints[0]), /\nClosed: 2026-11-28T10:00:00Z · closed manually$/);
      assert.equal(closedLine({ time: null, via: 'stop' }), 'time not recorded · stopped with every task done or skipped');
      // A `closed` that is not the CLI's shape is refused, not guessed.
      assert.equal(parseSprints(JSON.stringify({ schema: 'steward.sprints/0.1', sprints: [{ ...base, closed: { via: 'later' } }] })), undefined);
    });

    it('lists sprints newest first by window start, then ID highest first', () => {
      const base = sprints().sprints[0];
      const at = (id: string, start: string) => ({ ...base, id, window: { start, end: start } });
      const doc = { sprints: [at('S1', '2026-11-01T00:00:00Z'), at('S9', '2026-11-20T00:00:00Z'), at('S10', '2026-11-20T00:00:00Z')] };
      assert.deepEqual(sprintHistoryNodes([{ ...one, read: { kind: 'ready', doc } }]).map((n) => n.label), ['S10', 'S9', 'S1']);
    });

    it('writes the CLI\'s elapsed seconds as minutes or hours', () => {
      assert.equal(elapsed(null), undefined);
      assert.equal(elapsed(150), '3 min');
      assert.equal(elapsed(7723), '2 h 09 min');
    });
  });

  describe('Token Trends', () => {
    it('shows the total and each group with every count, and names an unavailable count with the CLI\'s reason', () => {
      const doc = trend('agent');
      const nodes = trendNodes([{ ...one, by: 'agent', read: { kind: 'ready', doc } }]);
      assert.equal(nodes.find((node) => node.kind === 'trend-image')?.kind, 'trend-image');
      assert.equal(nodes.find((node) => node.kind === 'trend-image')?.source, 'steward tokens trend --by agent --format svg');
      const total = nodes.find((n) => n.kind === 'trend-total');
      assert.equal(total?.description, '53,510 tokens · 3 tasks · reasoning unavailable');
      const group = nodes.find((n) => n.kind === 'trend-group');
      assert.equal(group?.label, 'claude');
      const lines = group?.children?.map((c) => c.label) ?? [];
      assert.ok(lines.includes('Input: 51,800'));
      assert.ok(lines.includes('Reasoning: unavailable (5 of 5 usage records do not record it (claude))'));
      // Never shown as zero.
      assert.ok(walk(nodes).every((n) => !/Reasoning: 0\b/.test(n.label)));
      const without = nodes.find((n) => n.label === 'Tasks without usage');
      assert.equal(without?.description, '5');
      assert.deepEqual(without?.children?.map((c) => c.label), doc.tasks_without_usage.map((t) => t.task));
    });

    it('passes the machine\'s log settings as the log options, as Tokens does, and says where the logs came from (E02)', () => {
      const logs = { claude: ['/logs/a.jsonl', '/logs/b.jsonl'], codex: ['/logs/c.jsonl'], gemini: [],
        boundaries: { '/logs/a.jsonl': '/logs', '/logs/b.jsonl': '/logs', '/logs/c.jsonl': '/logs/c.jsonl' } };
      for (const format of ['json', 'svg'] as const) {
        const invocation = commands.tokensTrend('sprint', format, logs);
        assert.ok(isAllowed(invocation));
        assert.deepEqual(invocation.args, ['tokens', 'trend', '--by', 'sprint', '--format', format,
          '--claude', '/logs/a.jsonl', '--claude', '/logs/b.jsonl', '--codex', '/logs/c.jsonl']);
        assert.deepEqual(invocation.paths, [{ index: 7, use: 'log', boundary: '/logs' }, { index: 9, use: 'log', boundary: '/logs' },
          { index: 11, use: 'log', boundary: '/logs/c.jsonl' }]);
        // The same options as tokens report.
        assert.deepEqual(invocation.args.slice(6), commands.tokensReport(logs).args.slice(4));
      }
      assert.throws(() => commands.tokensTrend('sprint', 'json', { claude: ['--codex'] }));
      const nodes = trendNodes([{ ...one, by: 'sprint', read: { kind: 'ready', doc: trend('sprint') }, logs: 3 }]);
      assert.equal(nodes.find((node) => node.label.startsWith('Agent logs:'))?.label, 'Agent logs: 3 files from user settings');
      assert.equal(trendLogsLine(undefined), 'Agent logs: from project configuration');
      assert.equal(trendLogsLine(1), 'Agent logs: 1 file from user settings');
    });

    it('reads the same totals by sprint, agent and day', () => {
      const totals = ['sprint', 'agent', 'day'].map((by) => trend(by).totals);
      assert.deepEqual(totals[1], totals[0]);
      assert.deepEqual(totals[2], totals[0]);
      assert.deepEqual(['sprint', 'agent', 'day'].map((by) => trend(by).by), ['sprint', 'agent', 'day']);
    });

    it('shows the CLI\'s reason when no agent log is named, with every count unavailable', () => {
      const doc = trend('sprint', 'geo');
      const nodes = trendNodes([{ ...one, by: 'sprint', read: { kind: 'ready', doc } }]);
      assert.ok(nodes.some((n) => n.label === 'no agent logs named in steward.toml [tokens]'));
      assert.equal(nodes.filter((n) => n.kind === 'trend-group').length, 0);
      assert.deepEqual(countLines(doc.totals).slice(0, 2),
        ['Tokens: unavailable', 'Input: unavailable (no usable usage records)']);
    });

    it('lists the groups newest first by their last usage record, then key highest first', () => {
      const base = trend('day').groups[0];
      const at = (key: string, last: string) => ({ ...base, key, label: key, last });
      const doc = { ...trend('day'), groups: [at('2026-11-01', '2026-11-01T10:00:00Z'), at('b', '2026-11-03T10:00:00Z'),
        at('c', '2026-11-03T10:00:00Z')] };
      const labels = trendNodes([{ ...one, by: 'day', read: { kind: 'ready', doc } }])
        .filter((n) => n.kind === 'trend-group').map((n) => n.label);
      assert.deepEqual(labels, ['c', 'b', '2026-11-01']);
    });

    it('shows the CLI\'s chart as an image in a page that runs nothing', () => {
      const image = parseChartImage(full('tokens-trend-svg/geo-agents-sprint.svg'));
      assert.ok(image);
      assert.equal(image.title, 'Observed tokens by sprint: biology-geo');
      const html = chartHtml(image, 'Token trend by sprint · geo-agents');
      assert.match(html, /content="default-src 'none'; img-src data:;/);
      assert.match(html, /<img src="data:image\/svg\+xml;base64,/);
      assert.doesNotMatch(html, /<script/i);
      const reason = parseChartImage(full('tokens-trend-svg/geo.svg'));
      assert.match(reason?.description ?? '', /no agent logs named in steward\.toml \[tokens\]/);
    });

    it('says what is missing when the CLI is older, and when the chart could not be read', () => {
      const nodes = trendNodes([{ ...one, by: 'day', read: { kind: 'ready', doc: trend('day') }, image: { kind: 'unreadable' } }]);
      assert.match(nodes.find((node) => node.kind === 'trend-image')?.description ?? '', /Could not read the token trends chart/);
    });
  });

  it('groups every panel by project when several are open', () => {
    const two = [{ ...one, read: { kind: 'ready' as const, doc: sprints() } }, { ...one, root: '/other', name: 'other', read: { kind: 'ready' as const, doc: sprints('sprint-list/geo.json') } }];
    const nodes = sprintHistoryNodes(two);
    assert.deepEqual(nodes.map((n) => [n.kind, n.label]), [['agents-project', 'geo-agents'], ['agents-project', 'other']]);
  });
});

it('D3 hides empty history and trend sections, and keeps populated sections collapsed', () => {
  assert.deepEqual(pastSprintsSection(pastSprintRows([{ ...one, read: { kind: 'ready', doc: { sprints: [] } } }])), []);
  assert.deepEqual(pastSprintsSection(pastSprintRows([one])), []);
  assert.deepEqual(trendSection(visibleTrendRows([{ ...one, by: 'sprint', read: { kind: 'ready', doc: trend('sprint', 'geo') } }])), []);
  assert.deepEqual(trendSection(visibleTrendRows([{ ...one, by: 'sprint' }])), []);
  const history = pastSprintsSection(pastSprintRows([{ ...one, read: { kind: 'ready', doc: sprints() } }]));
  assert.equal(history[0].label, `Past sprints (${sprints().sprints.length})`);
  assert.ok(!history[0].expanded);
  const trendRows = visibleTrendRows([{ ...one, by: 'sprint', read: { kind: 'ready', doc: trend() } }]);
  const section = trendSection(trendRows)[0];
  assert.equal(section.label, 'Trend');
  assert.ok(!section.expanded);
  assert.equal(section.children, trendRows);
});
