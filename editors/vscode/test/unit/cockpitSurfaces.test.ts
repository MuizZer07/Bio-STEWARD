import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { authorizePruneArgs, commands, isAllowed } from '../../src/cli/commands';
import { FeatureDetector } from '../../src/cli/features';
import { approvalsHtml, pageLinks, SIGN_COMMAND } from '../../src/model/approvals';
import { checksNodes } from '../../src/model/cockpit';
import { parsePending } from '../../src/model/full';
import { reportValidator } from '../../src/model/report';
import { initialState, withReport } from '../../src/model/views';

const testRoot = join(__dirname, '..', '..', '..', 'test');

describe('Human-first cockpit surfaces', () => {
  it('uses CLI pass counts and age in Checks', () => {
    const report: unknown = JSON.parse(readFileSync(join(testRoot, 'fixtures', 'reports', 'toy.json'), 'utf8'));
    assert.ok(reportValidator()(report));
    const state = withReport(initialState(true), report);
    const time = Date.parse(report.envelope.created) + 300_000;
    const [summary, ...rows] = checksNodes(state, '/project', 'default', time);
    const gate = report.verdict.gates.find(({ name }) => name === 'default');
    assert.ok(gate);
    assert.equal(summary.label, `All ${gate.pass_count} checks that apply pass`);
    assert.equal(summary.description, 'GO · checked 5 minutes ago');
    assert.equal(rows.at(-1)?.label, 'Passed checks');
    assert.ok(rows.every(({ label }) => !/^R-\d+/.test(label)));
  });

  it('shows the latest targeted check beside the full verdict, never as it, until the next full check (round 7, Q7)', () => {
    const full: unknown = JSON.parse(readFileSync(join(testRoot, 'fixtures', 'reports', 'toy.json'), 'utf8'));
    const scoped: unknown = JSON.parse(readFileSync(join(testRoot, 'fixtures', 'reports', 'geo-incomplete-accession.json'), 'utf8'));
    assert.ok(reportValidator()(full) && reportValidator()(scoped));
    const before = checksNodes(withReport(initialState(true), full), '/project', 'default');
    assert.ok(!before.some(({ id }) => id === 'checks/targeted'), 'no section without a targeted run');
    const state = withReport(withReport(initialState(true), full), scoped, { scope: 'check --rule R-60' });
    const [summary, section] = checksNodes(state, '/project', 'default');
    assert.equal(summary.label, 'Run a new check', 'the full verdict is stale, and the targeted run is not shown as one');
    assert.equal(section.label, 'Latest targeted check');
    assert.ok(!section.expanded);
    assert.match(section.description!, /^one rule · /);
    assert.match(section.tooltip!, /Ran: steward check --rule R-60/);
    const rows = section.children!;
    const applied = scoped.verdict.results.filter(({ status }) => status !== 'NOT_APPLICABLE');
    assert.equal(rows.length, applied.length);
    assert.ok(rows.every((row) => row.fromPartial && scoped.verdict.results[row.ref!.index!].rule === row.ref!.rule));
    assert.notEqual(rows[0].ref!.status, 'PASS', 'findings that need work come first');
    const repeated = rows.filter((row) => rows.filter(({ label }) => label === row.label).length > 1);
    for (const row of repeated) assert.ok(row.description!.endsWith(` · ${row.ref!.subject}`), 'a repeated name says which file');
    const after = checksNodes(withReport(state, full), '/project', 'default');
    assert.ok(!after.some(({ id }) => id === 'checks/targeted'), 'the next full check clears it');
  });

  it('keeps a gate blocker visible when its detailed result is absent', () => {
    const report: unknown = JSON.parse(readFileSync(join(testRoot, 'fixtures', 'reports', 'geo-incomplete-accession.json'), 'utf8'));
    assert.ok(reportValidator()(report));
    const gate = report.verdict.gates[0];
    const [blocker] = gate.blocking;
    assert.ok(blocker);
    report.verdict.results = report.verdict.results.filter((item) => item.rule !== blocker.rule);
    gate.results = undefined;
    const [summary, finding] = checksNodes(withReport(initialState(true), report), '/project', gate.name);
    assert.equal(summary.label, '1 problem blocks this project');
    assert.equal(finding.label, 'Required check');
    assert.equal(finding.anchor?.path, blocker.subject);
  });

  it('moves the chosen nonce to the front and keeps approval history out of the queue', () => {
    const raw = readFileSync(join(testRoot, 'recorded', 'approvals', 'unverified.json'), 'utf8');
    const doc = parsePending(raw);
    assert.ok(doc);
    const original = doc.items[0];
    const waiting = { ...original, nonce: 'b'.repeat(32), action: 'spend', state: 'waiting' };
    const expired = { ...original, nonce: 'a'.repeat(32), action: 'amend', state: 'expired' };
    const page = { kind: 'ready' as const, blocks: [
      { root: '/first', name: 'First', index: 0, payloads: new Map(),
        approvals: { kind: 'ready' as const, doc: { ...doc, items: [waiting, expired] } } },
      { root: '/second', name: 'Second', index: 1, payloads: new Map(), approvals: { kind: 'ready' as const, doc } },
    ] };
    const focused = approvalsHtml(page, 1, { root: '/second', nonce: original.nonce });
    assert.match(focused.split('<section>')[1], /See why it failed/);
    assert.match(focused, /<summary>Technical details<\/summary>/);
    assert.doesNotMatch(focused, /Amend the protocol/);
    const history = approvalsHtml(page, 1, undefined, true);
    assert.match(history, /Amend the protocol/);
    assert.doesNotMatch(history, /Approve spending|See why it failed/);
    assert.ok(pageLinks(history).every((link) => !link.startsWith(`command:${SIGN_COMMAND}`)));
  });

  it('offers terminal cleanup on CLI 1.1.0 even though its JSON interface only lists read commands', async () => {
    const detector = new FeatureDetector({ minimumCli: '1.0.0', testedWithCli: '1.0.0' });
    for (const [version, supported] of [['1.0.0', false], ['1.1.0', true], ['1.4.0', true]] as const) {
      const detected = await detector.detect({
        cliPath: '/steward',
        async run({ args }) {
          const stdout = args[0] === '--version' ? `steward ${version}\n`
            : JSON.stringify({ schema: 'steward.interface/1', interface_version: 1, tool_version: version, commands: {} });
          return { kind: 'completed', exitCode: 0, stdout, stderr: '' };
        },
      });
      assert.ok('capabilities' in detected);
      assert.equal(detected.capabilities.authorizePrune, supported);
      assert.equal(detected.capabilities.passkeySigning, version === '1.4.0', 'a passkey needs CLI 1.4.0');
    }
  });

  it('builds cleanup for the terminal and a gate check for the runner', () => {
    assert.deepEqual(authorizePruneArgs(), ['authorize', 'prune']);
    const check = commands.check({ mode: 'report', output: '/report.json', gate: 'default' });
    assert.ok(isAllowed(check));
    assert.deepEqual(check.args, ['check', '--format', 'json', '--output', '/report.json', '--gate', 'default']);
  });
});
