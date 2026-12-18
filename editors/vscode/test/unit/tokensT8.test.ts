import { cliVersions } from './cliVersions';
// T8 (DESIGN_token_optimization_v1.3): the Token Trends headline and groupings, and the Tokens panel's "Where it went",
// on documents the 1.3 CLI code printed (test/recorded/tokens-1.3/, see its README) and on the pinned 1.2 fixtures
// for the older-CLI states. Measured use only: no row claims a saving, and a missing figure reads "not recorded".
import { strict as assert } from 'node:assert';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import Ajv2020 from 'ajv/dist/2020';
import { commands, isAllowed } from '../../src/cli/commands';
import { FeatureDetector } from '../../src/cli/features';
import {
  BASIC_TREND_GROUPINGS, headlineCacheLine, headlineTaskLine, offeredGrouping, parseTokensTrend, projectsOfferTrendPeriods,
  TREND_GROUPINGS, trendGroupings, trendNodes, type TokensTrendDocument, type TrendHeadline,
} from '../../src/model/agentWorkspace';
import {
  categoryLine, kilobytes, parseTokensProfile, parseTokensReport, profileTask, tokensNodes,
  whereItWentNodes, type ProfileState, type TokensProfile, type TokensReport,
} from '../../src/model/tokens';
import type { ViewNode } from '../../src/model/views';
import { profileInProject } from '../../src/projectFiles';

const extensionRoot = join(__dirname, '..', '..', '..');
const recorded = (name: string) => readFileSync(join(extensionRoot, 'test', 'recorded', 'tokens-1.3', name), 'utf8');
const pinned = (file: string) => readFileSync(join(extensionRoot, 'test', 'recorded', 'v1.2', file), 'utf8');
const walk = (nodes: readonly ViewNode[]): ViewNode[] => nodes.flatMap((node) => [node, ...walk(node.children ?? [])]);
const ROOT = '/w/demo';

const trendDoc = (name: string): TokensTrendDocument => {
  const doc = parseTokensTrend(recorded(name));
  assert.ok(doc, name);
  return doc;
};
const profileDoc = (name: string): TokensProfile => {
  const doc = parseTokensProfile(recorded(name));
  assert.ok(doc, name);
  return doc;
};
const trendRows = (doc: TokensTrendDocument) =>
  trendNodes([{ root: ROOT, name: 'demo', by: doc.by, read: { kind: 'ready', doc } }]);
const ready = (doc: TokensProfile): ProfileState => ({ kind: 'ready', doc });
const where = (state: ProfileState | undefined, names?: ReadonlyMap<string, { title: string }>) =>
  whereItWentNodes(state, 'tokens/demo', ROOT, names);
// No saving claimed anywhere (design T8: the panel shows measured usage).
const claimsNoSaving = (nodes: readonly ViewNode[]) => {
  for (const node of walk(nodes)) {
    for (const text of [node.label, node.description, node.tooltip, node.details]) {
      assert.doesNotMatch(text ?? '', /sav(e|ed|es|ing)\b/i, node.label);
    }
  }
};

describe('T8: token views of CLI 1.3', () => {
  describe('the recorded documents', () => {
    const schemas = join(extensionRoot, '..', '..', 'schemas');
    it('validate against the repository\'s schemas (when the schemas are there)', function () {
      if (!existsSync(join(schemas, 'steward.tokens_profile-0.1.schema.json'))) this.skip();
      const ajv = new Ajv2020({ strict: false, allErrors: true });
      const trend = ajv.compile(JSON.parse(readFileSync(join(schemas, 'steward.tokens_trend-0.1.schema.json'), 'utf8')));
      const profile = ajv.compile(JSON.parse(readFileSync(join(schemas, 'steward.tokens_profile-0.1.schema.json'), 'utf8')));
      for (const by of TREND_GROUPINGS.filter((g) => g !== 'sprint')) {
        assert.ok(trend(JSON.parse(recorded(`trend-${by}.json`))), `${by}: ${JSON.stringify(trend.errors)}`);
      }
      for (const name of ['trend-week-none-accepted.json', 'trend-week-no-cache.json']) {
        assert.ok(trend(JSON.parse(recorded(name))), `${name}: ${JSON.stringify(trend.errors)}`);
      }
      for (const name of ['profile-all.json', 'profile-empty.json']) {
        assert.ok(profile(JSON.parse(recorded(name))), `${name}: ${JSON.stringify(profile.errors)}`);
      }
    });

    it('parse for every 1.3 grouping, with the headline; the pinned 1.2 trend parses without one', () => {
      for (const by of ['agent', 'day', 'week', 'month', 'model', 'session'] as const) {
        const doc = trendDoc(`trend-${by}.json`);
        assert.equal(doc.by, by);
        assert.ok(doc.headline, by);
      }
      const older = parseTokensTrend(pinned('tokens-trend/geo-agents-sprint.json'));
      assert.ok(older);
      assert.equal(older.headline, undefined);
      assert.equal(parseTokensTrend(recorded('trend-week.json').replaceAll('"cache_share": 0.5', '"cache_share": 5')), undefined,
        'a cache share above 1 is refused');
    });
  });

  describe('Token Trends headline', () => {
    it('by week: tokens per accepted task with the week before, and the cache share; both open the chart', () => {
      const rows = trendRows(trendDoc('trend-week.json'));
      assert.deepEqual(rows.slice(0, 3).map((row) => [row.kind, row.label, row.description]), [
        ['trend-headline', 'Tokens per accepted task, latest week: 300 — 80% more than the week before (167)', '2026-W47'],
        ['trend-headline', 'Cache share: 50% of input read from cache', '2026-W47'],
        ['trend-image', 'Open Token Trend Chart', 'Loading…'],
      ]);
      for (const row of rows.slice(0, 2)) {
        // The extension opens the chart for this kind (src/extension.ts); no other command.
        assert.equal(row.command, undefined);
        assert.equal(row.root, ROOT);
        assert.equal(row.source, 'steward tokens trend --by week --format json');
        assert.match(row.tooltip ?? '', /Opens the trend chart\./);
      }
      claimsNoSaving(rows);
    });

    it('by sprint, agent, model or session: the figures over all use, with no period', () => {
      for (const by of ['agent', 'model', 'session']) {
        const rows = trendRows(trendDoc(`trend-${by}.json`)).filter((row) => row.kind === 'trend-headline');
        assert.deepEqual(rows.map((row) => [row.label, row.description]), [
          ['Tokens per accepted task: 234', undefined], ['Cache share: 46% of input read from cache', undefined]], by);
      }
    });

    it('by day or month with no figure for the period before', () => {
      assert.equal(trendRows(trendDoc('trend-day.json'))[0].label,
        'Tokens per accepted task, latest day: 300 — no figure for the day before');
      assert.equal(trendRows(trendDoc('trend-month.json'))[0].label,
        'Tokens per accepted task, latest month: 234 — no figure for the month before');
    });

    it('says when no task was accepted by review, and when the logs record no cache reads, never zero', () => {
      const none = trendRows(trendDoc('trend-week-none-accepted.json')).filter((row) => row.kind === 'trend-headline');
      assert.deepEqual(none.map((row) => row.label), ['No task accepted by review in the latest week',
        'Cache share: 50% of input read from cache']);
      const noCache = trendRows(trendDoc('trend-week-no-cache.json')).filter((row) => row.kind === 'trend-headline');
      assert.deepEqual(noCache.map((row) => row.label), [
        'Tokens per accepted task, latest week: 300 — 80% more than the week before (167)',
        'Cache share: not recorded by these agents\' logs']);
      assert.ok(walk(noCache).every((row) => !/\b0%/.test(row.label)));
    });

    it('words every headline case in plain sentences', () => {
      const base: TrendHeadline = { period: '2026-W47', tokens_per_accepted_task: 120, previous: 160, change: -0.25,
        cache_share: 0.004, reason: null };
      assert.equal(headlineTaskLine(base, 'week'), 'Tokens per accepted task, latest week: 120 — 25% fewer than the week before (160)');
      assert.equal(headlineTaskLine({ ...base, tokens_per_accepted_task: 160, change: 0.001 }, 'week'),
        'Tokens per accepted task, latest week: 160 — about the same as the week before (160)');
      assert.equal(headlineTaskLine({ ...base, tokens_per_accepted_task: 12345, previous: 0, change: null }, 'month'),
        'Tokens per accepted task, latest month: 12,345 — the month before: 0');
      const all = { ...base, period: 'all', previous: null, change: null };
      assert.equal(headlineTaskLine({ ...all, tokens_per_accepted_task: null,
        reason: 'no task accepted by review in the sprint records' }, 'sprint'), 'No task accepted by review yet');
      assert.equal(headlineTaskLine({ ...all, tokens_per_accepted_task: null, reason: 'no usable token counts' }, 'agent'),
        'Tokens per accepted task: not recorded by these agents\' logs');
      assert.equal(headlineCacheLine(base), 'Cache share: 0% of input read from cache');
      assert.equal(headlineCacheLine({ ...base, cache_share: null }), 'Cache share: not recorded by these agents\' logs');
    });

    it('is hidden with an older CLI (no headline) and when the trend has nothing to count', () => {
      const older = parseTokensTrend(pinned('tokens-trend/geo-agents-sprint.json'));
      assert.ok(older);
      const rows = trendRows(older);
      assert.equal(rows[0].kind, 'trend-image');
      assert.ok(!rows.some((row) => row.kind === 'trend-headline'));
      const empty = { ...trendDoc('trend-week.json'), groups: [], reason: 'no agent logs named in steward.toml [tokens]' };
      assert.ok(!trendRows(empty).some((row) => row.kind === 'trend-headline'));
      assert.ok(!trendRows({ ...trendDoc('trend-week.json'), headline: null }).some((row) => row.kind === 'trend-headline'));
    });
  });

  describe('Group by: week, month, model and session need CLI 1.3', () => {
    it('offers the 1.3 groupings only when every project\'s CLI has them', () => {
      assert.deepEqual(trendGroupings(false), ['sprint', 'agent', 'day']);
      assert.deepEqual(trendGroupings(false), BASIC_TREND_GROUPINGS);
      assert.deepEqual(trendGroupings(true), ['sprint', 'agent', 'day', 'week', 'month', 'model', 'session']);
      assert.equal(offeredGrouping('week', false), undefined);
      assert.equal(offeredGrouping('day', false), 'day');
      assert.equal(offeredGrouping('session', true), 'session');
      assert.equal(offeredGrouping('year', true), undefined);
      assert.equal(offeredGrouping(undefined, true), undefined);
      assert.equal(projectsOfferTrendPeriods([]), false);
      assert.equal(projectsOfferTrendPeriods([{ offersTrendPeriods: true }, { offersTrendPeriods: false }]), false);
      assert.equal(projectsOfferTrendPeriods([{ offersTrendPeriods: true }, { offersTrendPeriods: true }]), true);
    });

    const detect = async (version: string, document: string) => new FeatureDetector({ ...cliVersions }).detect({
      cliPath: '/steward',
      async run({ args }) {
        if (args[0] === '--version') return { kind: 'completed', exitCode: 0, stdout: `steward ${version}\n`, stderr: '' };
        const published = JSON.parse(document) as { tool_version: string };
        published.tool_version = version;
        return { kind: 'completed', exitCode: 0, stdout: JSON.stringify(published), stderr: '' };
      },
    });

    it('detects them from the interface (tokens profile) or from the version (1.3.0 and later)', async () => {
      const development = await detect('1.2.0', recorded('interface.json'));
      assert.ok('capabilities' in development);
      assert.equal(development.capabilities.tokensProfile, true);
      assert.equal(development.capabilities.tokensTrendPeriods, true);
      const released = await detect('1.2.0', pinned('interface.json'));
      assert.ok('capabilities' in released);
      assert.equal(released.capabilities.tokensProfile, false);
      assert.equal(released.capabilities.tokensTrendPeriods, false);
      const later = await detect('1.3.0', pinned('interface.json'));
      assert.ok('capabilities' in later);
      assert.equal(later.capabilities.tokensProfile, false);
      assert.equal(later.capabilities.tokensTrendPeriods, true);
    });

    it('builds the trend for every grouping and the profile, read-only, with the log options of tokens report', () => {
      for (const by of TREND_GROUPINGS) {
        assert.deepEqual(commands.tokensTrend(by, 'json').args, ['tokens', 'trend', '--by', by, '--format', 'json']);
      }
      const logs = { claude: ['/logs/a.jsonl'], codex: ['/logs/c.jsonl'], boundaries: { '/logs/a.jsonl': '/logs' } };
      const all = commands.tokensProfile({ logs });
      assert.ok(isAllowed(all));
      assert.equal(all.confirmation, false);
      assert.equal(all.repoIndex, 2);
      assert.deepEqual(all.args, ['tokens', 'profile', '--format', 'json', '--claude', '/logs/a.jsonl', '--codex', '/logs/c.jsonl']);
      assert.deepEqual(all.args.slice(4), commands.tokensReport(logs).args.slice(4));
      assert.deepEqual(all.paths, [{ index: 5, use: 'log', boundary: '/logs' }, { index: 7, use: 'log' }]);
      assert.deepEqual(commands.tokensProfile({ task: 'GEO-005' }).args, ['tokens', 'profile', '--task', 'GEO-005', '--format', 'json']);
      assert.deepEqual(commands.tokensProfile().args, ['tokens', 'profile', '--format', 'json']);
      assert.throws(() => commands.tokensProfile({ task: '--all' }));
      assert.throws(() => commands.tokensProfile({ task: 'sprint 2026-11-30-s1 T1' }));
    });
  });

  describe('Tokens: Where it went', () => {
    it('shows the categories of at least 5%, then the files read most, then the files read again', () => {
      const [section] = where(ready(profileDoc('profile-all.json')));
      assert.equal(section.label, 'Where it went');
      assert.equal(section.description, 'all activity');
      assert.equal(section.kind, 'tokens-group');
      assert.deepEqual(section.children?.map((row) => row.label), [
        'Reading files — 85% of tool output (11 calls)',
        'Searching — 14% of tool output (1 call)',
        'Files read most',
        'Read again',
      ]);
      const files = section.children?.[2].children ?? [];
      assert.deepEqual(files.map((row) => [row.label, row.description]), [
        ['src/big.py', '3 reads, 28 KB'],
        ['docs/guide.md', '2 reads, 5.4 KB'],
        ['README.md', '1 read, 1.3 KB'],
        ['src/small.py', '1 read, 0.4 KB'],
        ['src/a.py', '1 read, 0.3 KB'],
      ]);
      const again = section.children?.[3].children ?? [];
      assert.deepEqual(again.map((row) => [row.label, row.description]), [
        ['src/big.py', 'read 3 times'], ['docs/guide.md', 'read 2 times']]);
      claimsNoSaving([section]);
    });

    it('opens each file in the project (its path relative to the project root); a category opens its details', () => {
      const [section] = where(ready(profileDoc('profile-all.json')));
      const fileRows = walk([section]).filter((row) => row.path !== undefined);
      assert.equal(fileRows.length, 7);
      for (const row of fileRows) {
        assert.equal(row.command, 'openFile');
        assert.equal(row.root, ROOT);
        assert.ok(!row.path?.startsWith('/') && !row.path?.startsWith('(outside)'), row.path);
        assert.equal(row.label, row.path);
      }
      // A file outside the project cannot be opened, so it is not listed.
      assert.ok(!walk([section]).some((row) => row.label.includes('(outside)')));
      const reading = section.children?.[0];
      assert.equal(reading?.root, ROOT);
      assert.match(reading?.details ?? '', /^Reading files: 36,550 bytes, 7,765 words, 11 calls; 84.5% of all recorded tool output\./);
      assert.match(reading?.details ?? '', /never converted to tokens/);
    });

    it('lists only files that are in the project: a path from a log shared with another project is left out', async () => {
      const root = mkdtempSync(join(tmpdir(), 'bs-where-'));
      try {
        mkdirSync(join(root, 'src'));
        writeFileSync(join(root, 'src', 'here.py'), 'x');
        writeFileSync(join(root, 'elsewhere.md'), 'x');
        symlinkSync(join(root, 'elsewhere.md'), join(root, 'linked.md'));
        const base = profileDoc('profile-all.json');
        const row = (path: string) => ({ path, reads: 1, bytes: 2048 });
        const again = (path: string) => ({ path, count: 2, bytes: 1024, sessions: 1 });
        const doc: TokensProfile = { ...base,
          files: ['src/here.py', 'development/tasks/OTHER-001.md', 'linked.md', '../x.md', 'src', '(outside)/y.md'].map(row),
          rereads: ['development/tasks/OTHER-001.md', 'src/here.py'].map(again) };
        const kept = await profileInProject(root, doc);
        assert.deepEqual(kept.files.map(({ path }) => path), ['src/here.py']);
        assert.deepEqual(kept.rereads.map(({ path }) => path), ['src/here.py']);
        assert.deepEqual(kept.by_category, base.by_category, 'the measured sizes are kept as the CLI gave them');
        // Only the rows shown are kept: the five largest files that are in the project.
        for (const name of ['a', 'b', 'c', 'd', 'e', 'f']) writeFileSync(join(root, `${name}.md`), 'x');
        const many = await profileInProject(root, { ...doc,
          files: ['a', 'b', 'c', 'gone', 'd', 'e', 'f'].map((name, n) => ({ path: `${name}.md`, reads: 1, bytes: 100 - n })) });
        assert.deepEqual(many.files.map(({ path }) => path), ['a.md', 'b.md', 'c.md', 'd.md', 'e.md']);
        const [section] = whereItWentNodes({ kind: 'ready', doc: kept }, 'tokens/p', root);
        assert.deepEqual(walk([section]).filter((node) => node.command === 'openFile').map((node) => node.path),
          ['src/here.py', 'src/here.py']);
      } finally {
        rmSync(root, { recursive: true, force: true });
      }
    });

    it('keeps at most five categories, largest first, and the 5% rule at its edge', () => {
      const doc = profileDoc('profile-all.json');
      const entry = (category: TokensProfile['by_category'][number]['category'], bytes: number, share: number) =>
        ({ category, bytes, share, calls: 2, words: 1 });
      const many = { ...doc, by_category: [entry('web', 100, 10), entry('git', 700, 20), entry('other', 50, 5),
        entry('listing', 300, 12), entry('steward', 200, 11), entry('editing', 40, 4.9), entry('tests_builds', 500, 18)] };
      const [section] = where(ready(many));
      const labels = section.children?.filter((row) => !row.children).map((row) => row.label);
      assert.deepEqual(labels, ['Git — 20% of tool output (2 calls)', 'Tests and builds — 18% of tool output (2 calls)',
        'Listing folders — 12% of tool output (2 calls)', 'Steward — 11% of tool output (2 calls)',
        'Web and browser — 10% of tool output (2 calls)']);
      const edge = where(ready({ ...doc, by_category: [entry('other', 50, 5), entry('editing', 40, 4.9)], files: [], rereads: [] }));
      assert.deepEqual(edge[0].children?.map((row) => row.label), ['Other — 5% of tool output (2 calls)']);
      assert.equal(categoryLine(entry('reading', 1, 66.4)), 'Reading files — 66% of tool output (2 calls)');
      assert.equal(kilobytes(28467), '28 KB');
      assert.equal(kilobytes(512), '0.5 KB');
    });

    it('hides an empty part, and the whole section when there is no tool output', () => {
      const doc = profileDoc('profile-all.json');
      const noRereads = where(ready({ ...doc, rereads: [] }));
      assert.ok(!noRereads[0].children?.some((row) => row.label === 'Read again'));
      const onlyOutside = where(ready({ ...doc, files: [{ path: '(outside)/notes.txt', reads: 1, bytes: 65 }], rereads: [] }));
      assert.ok(!onlyOutside[0].children?.some((row) => row.label === 'Files read most'));
      assert.deepEqual(where(ready(profileDoc('profile-empty.json'))), []);
      assert.deepEqual(where(ready({ ...doc, by_category: [], files: [], rereads: [] })), []);
      for (const kind of ['none', 'loading', 'failed', 'unreadable', 'not-configured'] as const) assert.deepEqual(where({ kind }), []);
      assert.deepEqual(where(undefined), []);
    });

    it('with a CLI older than 1.3, the section is hidden (no update row before 1.3 is published)', () => {
      assert.deepEqual(where({ kind: 'update-cli' }), []);
    });

    it('names the task the profile covers, by its title where known', () => {
      const doc = profileDoc('profile-all.json');
      const scoped = { ...doc, scope: { task: 'GEO-005', since: null } };
      assert.equal(where(ready(scoped))[0].description, 'task GEO-005');
      assert.equal(where(ready(scoped), new Map([['GEO-005', { title: 'Write the methods' }]]))[0].description,
        'task Write the methods');
    });

    it('profiles the one task the report shows, otherwise all activity', () => {
      const report = (...tasks: string[]): TokensReport => ({ tasks: tasks.map((task) => ({ task, tokens: 1, cost: null,
        status: 'available', issues: [], models: [], agents: [], files_read: [] })), sources: {}, issues: [], currency: null });
      assert.equal(profileTask(report('GEO-005')), 'GEO-005');
      assert.equal(profileTask(report('GEO-005', 'all activity')), 'GEO-005');
      assert.equal(profileTask(report('GEO-005', 'GEO-006')), undefined);
      assert.equal(profileTask(report('all activity')), undefined);
      assert.equal(profileTask(report('sprint 2026-11-30-s1 T1')), undefined);
      assert.equal(profileTask(undefined), undefined);
    });

    it('sits under the tasks in the Tokens panel, before the sources', () => {
      const tokens = parseTokensReport(readFileSync(join(extensionRoot, 'test', 'fixtures', 'cockpit', 'tokens-report',
        'claude-session.json'), 'utf8'));
      assert.ok(tokens);
      const logs = { files: { claude: ['/logs/a.jsonl'], codex: [], gemini: [] }, problems: [], capped: {} };
      const nodes = tokensNodes([{ root: ROOT, name: 'demo', tokens: { kind: 'ready', report: tokens }, logs,
        profile: ready(profileDoc('profile-all.json')) }]);
      const labels = nodes.map((node) => node.label);
      const at = labels.indexOf('Where it went');
      assert.ok(at > 0);
      assert.ok(nodes.slice(0, at).some((node) => node.kind === 'tokens-task'));
      assert.ok(!nodes.slice(at).some((node) => node.kind === 'tokens-task'));
      assert.ok(at < labels.indexOf('Sources'));
      const older = tokensNodes([{ root: ROOT, name: 'demo', tokens: { kind: 'ready', report: tokens }, logs,
        profile: { kind: 'update-cli' } }]);
      assert.ok(!older.some((node) => /where it went|update the cli/i.test(String(node.label))));
    });
  });
});
