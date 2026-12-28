import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { mcpServers } from '../../src/model/mcpServer';
import { todaySections } from '../../src/model/todaySections';
import {
  approveArgs, machineArgs, machineRows, offersTonight, parseLastPush, parseTonight, refusedPushRows, startArgs, tonightSection, type ReadyRun,
} from '../../src/model/tonight';
import { initialState, type ProjectState, type ViewNode } from '../../src/model/views';

const run = (id: string, more: Partial<ReadyRun> = {}): ReadyRun => ({
  id, title: `Run ${id}`, command: ['python', 'a.py'], runbook: null, estimate_min: 90, mem_mb: 500, slot: 'local', cost: 'none',
  state: 'ready', reasons: ['added today'], start_min: 0, cwd: null, fits: true, calibration: { runs: 0, ratio: null, adjusted_min: null }, ...more,
});
const doc = (runs: ReadyRun[], more = {}) => ({ schema: 'steward.runs_tonight/0.1', runs, together: [], total_min: 250,
  adjusted_total_min: null, queue: 'development/run-queue.jsonl', memory_cap_mb: 1000, waiting: 0, ...more });
const project = (state: Partial<ProjectState>, name = 'alpha') => ({ root: `/${name}`, name, state: { ...initialState(true), ...state } });
const ready = (runs: ReadyRun[], more = {}) => {
  const parsed = parseTonight(JSON.stringify(doc(runs, more)));
  assert.ok(parsed);
  return project({ tonight: { kind: 'ready', doc: parsed } });
};
const push = (causes: unknown[]) => JSON.stringify({ schema: 'steward.last_push/0.1', time: '2026-12-21T10:00:00Z', refs: ['main'], causes });
const cause = (text: string, more = {}) => ({ text, path: null, check: true, ...more });
const refused = (raw: string, state: Partial<ProjectState> = {}) => {
  const lastPush = parseLastPush(raw);
  assert.ok(lastPush);
  return refusedPushRows([project({ lastPush, ...state })], () => 'default', Date.parse('2026-12-21T12:00:00Z'));
};

describe('Tonight', () => {
  it('is hidden when nothing is ready or the tool has no queue', () => {
    assert.equal(tonightSection([project({})]), undefined);
    assert.equal(tonightSection([ready([])]), undefined);
    assert.equal(offersTonight(project({}).state), false);
  });

  it('names each run, when it starts, and stages one approval for all', () => {
    const section = tonightSection([ready([run('RUN-002'), run('RUN-001', { start_min: 0, title: 'Train' }),
      run('RUN-004', { start_min: 90, cost: 'paid' })], { together: [['RUN-002', 'RUN-001']] })]);
    assert.equal(section?.label, 'Tonight');
    assert.equal(section.description, '3 runs · about 4 h 10 min');
    assert.ok(!section.expanded);
    const rows = section.children ?? [];
    assert.deepEqual(rows.map((row) => row.description), ['1 h 30 min · starts first', '1 h 30 min · runs with #1',
      '1 h 30 min · starts after 1 h 30 min · paid', 'read them, then answer y']);
    assert.ok(rows.every((row) => row.command === 'approveRuns' && row.messageKeys?.length));
    assert.deepEqual(rows.at(-1)?.messageKeys, ['RUN-002', 'RUN-001', 'RUN-004']);
  });

  it('offers to start an approved run and has no batch row for one run', () => {
    const rows = tonightSection([ready([run('RUN-001', { state: 'approved' }), run('RUN-002')])])?.children ?? [];
    assert.deepEqual(rows.map((row) => row.command), ['startRun', 'approveRuns']);
  });

  it('says when a run never fits, and carries the folder it was approved for', () => {
    const section = tonightSection([ready([run('RUN-001', { fits: false, start_min: null, cwd: 'experiments' })], { total_min: 0 })]);
    assert.equal(section?.description, '1 run');
    const [row] = section?.children ?? [];
    assert.match(row.description ?? '', /needs more memory than allowed/);
    assert.equal(row.folder, 'experiments');
    assert.equal(parseTonight(JSON.stringify(doc([run('RUN-001', { cwd: '../elsewhere' })]))), undefined);
  });

  it('stages only well-formed run IDs and refuses a malformed document', () => {
    assert.deepEqual(approveArgs(['RUN-001', 'RUN-002']), ['runs', 'approve', 'RUN-001', 'RUN-002']);
    assert.throws(() => approveArgs(['RUN-001; rm']));
    assert.throws(() => startArgs('--help'));
    assert.equal(parseTonight(JSON.stringify(doc([run('x; y')]))), undefined);
    assert.equal(parseTonight('{'), undefined);
  });
});

describe('A refused push', () => {
  it('is one row that opens the file to fix', () => {
    const [row, ...rest] = refused(push([cause('a conflict marker is left in a file', { path: 'src/a.py' })]));
    assert.equal(rest.length, 0);
    assert.equal(row.label, 'Push refused: A conflict marker is left in a file');
    assert.equal(row.command, 'openFile');
    assert.equal(row.path, 'src/a.py');
    assert.match(row.description ?? '', /^open a\.py · /);
  });

  it('counts several checks in one row and opens the checks', () => {
    const [row] = refused(push([cause('a'), cause('b'), cause('c')]));
    assert.equal(row.label, 'Push refused: 3 checks have problems');
    assert.equal(row.command, 'showChecks');
    assert.equal(refused(push([cause('a'), cause('b', { check: false })]))[0].label, 'Push refused for 2 reasons');
    assert.equal(refused(push([cause('a', { path: '../../etc/passwd' })]))[0].command, 'showChecks');
  });

  it('stands above the project status and never hides behind it', () => {
    const start: ViewNode = { id: 's', kind: 'today-start', label: 'All caught up', command: 'showChecks' };
    const rows = refused(push([cause('a')]));
    const [status, tonight, tidy] = todaySections(start, [], [], false, [{ id: 't', kind: 'today-item', label: 't' }], 1,
      { push: rows, tonight: tonightSection([ready([run('RUN-001')])]) });
    assert.deepEqual(status.children?.map(({ kind }) => kind), ['today-push', 'today-start']);
    assert.equal(status.label, 'Project status');
    assert.deepEqual([tonight.label, tidy.label], ['Tonight', 'Tidy up']);
    assert.equal(parseLastPush(push([])), undefined);
  });
});

describe('The MCP server for agents', () => {
  const at = { root: '/a', name: 'a', cliPath: '/bin/steward', cliVersion: '1.4.0', state: { trusted: true } };
  it('is offered only when turned on, trusted and installed', () => {
    assert.deepEqual(mcpServers([at], true, false), []);
    assert.deepEqual(mcpServers([at], false, true), []);
    assert.deepEqual(mcpServers([{ ...at, state: { trusted: false } }, { ...at, cliPath: undefined }], true, true), []);
    assert.deepEqual(mcpServers([at], true, true)[0].args, ['mcp', '--repo', '/a']);
  });

  it('is off by default and only a user setting turns it on', () => {
    const manifest = JSON.parse(readFileSync(join(__dirname, '../../../package.json'), 'utf8')) as {
      contributes: { configuration: { properties: Record<string, { default: unknown; scope: string }> } } };
    const setting = manifest.contributes.configuration.properties['bioSteward.agents.mcpServer'];
    assert.deepEqual([setting.default, setting.scope], [false, 'machine']);
  });
});

describe('Rented machines (1.7.0)', () => {
  const remote = { machine: 'T4', high_mem: false, max_hours: 6, max_units: 8 };
  it('says where a run runs, and does not ask for its memory here', () => {
    const [row] = tonightSection([ready([run('RUN-001', { remote: { ...remote, second: { machine: 'here', after_hours: 3 } }, mem_mb: null })])])?.children ?? [];
    assert.match(row.description ?? '', /^Colab T4, at most 8 units · about 1 h 30 min/);
    assert.equal(row.icon?.codicon, 'clock');
    assert.match(row.tooltip ?? '', /If none is free after 3 h: this computer\./);
    assert.doesNotMatch(row.tooltip ?? '', /Memory/);
    const [long] = tonightSection([ready([run('RUN-001', { remote: { ...remote, machines: 5 }, mem_mb: null })])])?.children ?? [];
    assert.match(long.tooltip ?? '', /units, on up to 5 machines one after another\./);
    assert.equal(parseTonight(JSON.stringify(doc([run('RUN-001', { remote: { ...remote, machine: '$(rm)' } })]))), undefined);
  });

  it('shows a machine that may still run as one red row, and rebuilds its command', () => {
    const next = (command: string, title = 'x') => project({ next: { kind: 'ready', doc: { waiting_on_human: [
      { kind: 'machine', id: 'r1', title, source: 's', command, time: null }] } } } as unknown as Partial<ProjectState>);
    const [row] = machineRows([next('steward compute stop 20261227T0000Z-ab12')]);
    assert.deepEqual([row.icon?.tone, row.description, row.command], ['failed', 'Open the stop command', 'settleMachine']);
    assert.equal(machineRows([next('steward compute resume r-1')])[0].description, 'Open the command that finishes the run');
    const between = next('steward compute resume r-1', 'run r-1 stopped between two Colab machines; no machine is running, its state is saved');
    const [waits] = machineRows([between]);
    assert.deepEqual([waits.label, waits.icon?.tone, waits.command, waits.code], ['Colab job paused', 'warning', 'settleMachine', 'steward compute resume r-1']);
    for (const bad of ['steward compute stop x; rm -rf ~', 'steward compute stop --none-of-these', 'steward compute stop', 'rm x', 'steward compute setup colab']) {
      assert.equal(machineArgs(bad), undefined, bad);
      assert.deepEqual(machineRows([next(bad)]), []);
    }
    assert.deepEqual(machineRows([project({})]), []);
  });
});
