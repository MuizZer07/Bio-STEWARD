import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { commands } from '../../src/cli/commands';
import { FeatureDetector } from '../../src/cli/features';
import { inboxEntries } from '../../src/model/inbox';
import { parseNotifications } from '../../src/model/notifications';
import { isShown, snapshotOf, sprintNodes, watchdogRows } from '../../src/model/sprint';
import { parseWorkerAvailability, workerAvailabilityNodes, WORKER_AVAILABILITY_SCHEMA } from '../../src/model/workerAvailability';
import { cliVersions } from './cliVersions';

const fixture = (file: string) => readFileSync(join(__dirname, '../../../test/recorded/worker-availability', file), 'utf8');
const status = fixture('status.json');
const root = '/project';
const plan = fixture('worker-demo.toml');
const events = fixture('watchdog.jsonl').trimEnd().split('\n');
const snapshot = (count: number, after: object[] = []) => snapshotOf('worker-demo', plan,
  [...events.slice(0, count), ...after.map((entry) => JSON.stringify(entry)), ''].join('\n'));

describe('S3 E2 worker availability and watchdog', () => {
  it('test_s3_e2_negotiates_the_opt_in_response_and_uses_a_typed_read', async () => {
    const argv = ['--availability', '--format', 'json'];
    const detect = (schema?: string) => new FeatureDetector(cliVersions).detect({
      cliPath: '/steward',
      async run(invocation) {
        const stdout = invocation.args[0] === '--version' ? 'steward 1.2.0'
          : JSON.stringify({ schema: 'steward.interface/1', interface_version: 1, tool_version: '1.2.0',
            commands: { 'agents status': { argv: ['--format', 'json'], schema: 'steward.agents_status/0.1' },
              ...(schema ? { 'agents status --availability': { argv, schema } } : {}) } });
        return { kind: 'completed', exitCode: 0, stdout, stderr: '' };
      },
    });
    for (const [schema, expected] of [[undefined, false], ['steward.agents_availability/2', false], [WORKER_AVAILABILITY_SCHEMA, true]] as const) {
      const result = await detect(schema);
      assert.equal(result.mode, 'full');
      if (result.mode === 'full') assert.equal(result.capabilities.workerAvailability, expected);
    }
    const invocation = commands.workerAvailability();
    assert.deepEqual(invocation.args, ['agents', 'status', ...argv]);
    assert.equal(invocation.repoIndex, 2);
    assert.equal(invocation.confirmation, false);
  });

  it('test_s3_e2_counts_down_the_cli_snapshot_and_keeps_expired_workers_blocked', () => {
    const doc = parseWorkerAvailability(status);
    assert.ok(doc);
    const state = { kind: 'ready' as const, doc, receivedAt: 50 };
    const initial = workerAvailabilityNodes(state, root, true, 50);
    const [blackouts, active] = initial.map((row) => row.children ?? []);
    assert.deepEqual(blackouts.map((row) => row.id.split('/').at(-1)), ['blackout-newer', 'blackout-older']);
    assert.match(blackouts[0].label, /GMT[+-]\d{2}:\d{2}.*2 minutes.*Wait for the next work window/);
    assert.match(blackouts[1].label, /muse is still blocked\. Resume required/);
    assert.deepEqual(active.map((row) => row.sprintTarget?.task), ['T2', 'T1']);
    assert.match(active[0].label, /codex is running on task T2 in sprint worker-demo/);
    assert.match(active[1].label, /muse is paused/);
    const near = workerAvailabilityNodes(state, root, true, 130_049)[0].children?.[0].label;
    const zero = workerAvailabilityNodes(state, root, true, 130_050)[0].children?.[0].label;
    assert.match(near ?? '', /Less than a minute remains/);
    assert.match(zero ?? '', /codex is still blocked\. Resume required/);
  });

  it('test_s3_e2_distinguishes_empty_stale_untrusted_unavailable_and_older_cli', () => {
    const doc = parseWorkerAvailability(status);
    assert.ok(doc);
    assert.equal(parseWorkerAvailability(status.replace('/0.1', '/2')), undefined);
    assert.equal(parseWorkerAvailability(status.replace('16:02:10+00:00', '16:02:10')), undefined);
    assert.equal(parseWorkerAvailability(status.replace('"state": "running"', '"state": "checking"')), undefined);
    const empty = workerAvailabilityNodes({ kind: 'ready', receivedAt: 0, doc: { ...doc, active: [], blackouts: [] } }, root, true, 0);
    assert.deepEqual(empty.map((row) => row.children?.[0].label), ['There are no blackouts.', 'There are no active sprint workers.']);
    const stale = workerAvailabilityNodes({ kind: 'stale', receivedAt: 0, doc }, root, true, 130_000);
    assert.match(stale[0].label, /out of date/);
    assert.match(stale[1].children?.[0].label ?? '', /Resume required/);
    assert.equal(stale.at(-1)?.children?.[0].command, undefined);
    assert.deepEqual(workerAvailabilityNodes({ kind: 'stale', receivedAt: 0, doc }, root, false, 0), []);
    assert.match(workerAvailabilityNodes({ kind: 'update-cli' }, root, true, 0)[0].label, /^Update/);
    assert.match(workerAvailabilityNodes({ kind: 'unavailable' }, root, true, 0)[0].label, /unavailable/);
  });

  it('test_s3_e2_keeps_other_notifications_readable_when_the_cli_reports_a_watchdog_stop', () => {
    const source = {
      schema: 'steward.notifications/0.1', tool_version: '1.2.0', now: '2026-12-03T16:00:00Z', days: 7, notes: [],
      items: [
        { id: 'watchdog_stop:worker-demo/6', kind: 'watchdog_stop', time: '2026-12-03T15:00:00Z',
          source: 'development/sprints/worker-demo.jsonl', title: 'Sprint worker-demo stopped by watchdog.',
          command: 'steward sprint resume worker-demo', urgent: true },
        { id: 'gate:default', kind: 'gate', time: '2026-12-03T14:00:00Z', source: '', title: 'A check has problems.',
          command: 'steward check', urgent: true },
      ],
    };
    const document = parseNotifications(JSON.stringify(source));
    assert.ok(document);
    const inbox = inboxEntries([{ root, name: 'Project', trusted: true, state: { kind: 'ready', document } }], {});
    assert.deepEqual(inbox.map(({ item }) => item.kind), ['gate']);
  });

  it('test_s3_e2_folds_watchdog_pause_resume_stop_and_dispatch_recovery', () => {
    const paused = snapshot(4);
    const resumed = snapshot(5);
    const stopped = snapshot(8);
    const now = Date.parse('2026-12-04T00:00:00Z');
    assert.equal(paused.incomplete, undefined);
    assert.equal(stopped.incomplete, undefined);
    assert.ok(isShown(paused, now));
    assert.ok(isShown(stopped, now));
    assert.equal(paused.states.get('T1')?.runningTime, resumed.states.get('T1')?.runningTime);
    assert.equal(watchdogRows([resumed], root).length, 0);
    assert.match(watchdogRows([paused], root)[0].row.label, /paused “Review the draft”.*1200 MiB.*164 MiB.*64 MiB.*9800 MiB.*2.50/);
    const tasks = sprintNodes([stopped], { now })[0].children?.filter((row) => row.kind === 'sprint-task');
    assert.deepEqual(tasks?.map((row) => row.code), ['T2', 'T1']);
    assert.match(tasks?.[0].description ?? '', /^The watchdog stopped this task\. The system had 400 MiB.*9790 MiB/);
    const recovered = snapshot(8, [
      { kind: 'order', by: 'human', task: 'T2', order: 'go', retry: true, recovery: true },
      { kind: 'dispatch_resumed' },
    ]);
    assert.equal(recovered.stopped, undefined);
    assert.equal(recovered.states.get('T2')?.state, 'ready');
    assert.deepEqual(watchdogRows([recovered], root).map(({ row }) => row.sprintTarget?.task), ['T1']);
  });
});
