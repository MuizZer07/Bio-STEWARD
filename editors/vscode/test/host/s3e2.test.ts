import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import type { ViewNode } from '../../src/model/views';
import { WORKER_AVAILABILITY_SCHEMA } from '../../src/model/workerAvailability';
import { OPEN_ROW_COMMAND } from '../../src/ui/tree';

const fixture = (file: string) => readFileSync(join(__dirname, '../../../test/recorded/worker-availability', file), 'utf8');
const openAvailability = 'bioSteward.workerAvailability.focus';
const refreshAvailability = 'bioSteward.workerAvailability.refresh';

async function until<T>(condition: () => T | undefined | false, what: string): Promise<T> {
  const end = Date.now() + 30_000;
  while (Date.now() < end) {
    const value = condition();
    if (value) return value;
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  throw new Error(`Timed out waiting for ${what}.`);
}

describe('S3 E2 worker availability and watchdog in VS Code', function () {
  this.timeout(90_000);
  let api: TestApi;
  let pinned: string;
  const status = () => JSON.parse(fixture('status.json'));
  const events = fixture('watchdog.jsonl').trimEnd().split('\n');
  let planPath: string;
  let ledgerPath: string;

  before(async function () {
    if (process.env.BIO_STEWARD_TEST_EXAMPLE !== 'geo-agents') this.skip();
    const activated = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(activated);
    api = activated;
    pinned = await until(() => api.project.state.cli.kind === 'ready' && api.project.cliPath, 'the pinned command-line tool');
    const sprints = join(api.project.root, 'development', 'sprints');
    mkdirSync(sprints, { recursive: true });
    planPath = join(sprints, 'worker-demo.toml');
    ledgerPath = join(sprints, 'worker-demo.jsonl');
    writeFileSync(planPath, fixture('worker-demo.toml'));
  });

  after(async function () {
    if (!api) return;
    rmSync(planPath, { force: true });
    rmSync(ledgerPath, { force: true });
    await vscode.commands.executeCommand('bioSteward.closeTool');
  });

  async function click(node: ViewNode): Promise<void> {
    await vscode.commands.executeCommand(OPEN_ROW_COMMAND, node);
  }

  // The pinned CLI (1.2.0) answers agents status --availability; the update row for an older CLI is a unit test.
  it('test_s3_e2_offers_worker_availability_from_the_pinned_cli', async () => {
    let command: string | undefined;
    await api.chooseTool(async (items) => {
      const worker = items.find((item) => item.label === 'Worker Availability');
      assert.ok(worker);
      command = worker.command;
      return worker;
    });
    assert.equal(command, openAvailability);
    assert.equal(api.toolsPanel.active, 'workerAvailability');
    await vscode.commands.executeCommand(refreshAvailability);
    const labels = await until(() => {
      const found = api.workerAvailability.tree.nodes.map((node) => node.label);
      return found.includes('Blackouts') && found;
    }, 'worker availability from the pinned command-line tool');
    assert.ok(labels.includes('Active sprint workers'));
    assert.ok(!labels.some((label) => label.startsWith('Update the Bio-STEWARD command-line tool')));
    assert.ok(api.project.recentRuns.some((run) => run.args.includes('--availability')));
  });

  it('test_s3_e2_worker_availability_view_counts_down_and_shows_active_workers', async () => {
    const settings = vscode.workspace.getConfiguration('bioSteward', vscode.Uri.file(api.project.root));
    const original = settings.inspect<string>('cliPath')?.globalValue;
    const contract = JSON.parse(execFileSync(pinned, ['interface', '--format', 'json'], { encoding: 'utf8' }));
    contract.tool_version = '1.2.0';
    contract.commands['agents status --availability'] = { argv: ['--availability', '--format', 'json'], schema: WORKER_AVAILABILITY_SCHEMA };
    const scratch = realpathSync(mkdtempSync(join(tmpdir(), 'steward-worker-host-')));
    const stub = join(scratch, 'steward-test');
    const response = join(scratch, 'availability.json');
    const calls = join(scratch, 'availability-calls.jsonl');
    const writeStatus = (doc: unknown) => writeFileSync(response, JSON.stringify(doc));
    const callCount = () => readFileSync(calls, 'utf8').split('\n').filter(Boolean).length;
    const tree = api.workerAvailability.tree;
    const blackout = () => tree.nodes.find((node) => node.label === 'Blackouts')?.children?.[0];
    try {
      writeFileSync(ledgerPath, `${events.slice(0, 4).join('\n')}\n`);
      writeStatus(status());
      writeFileSync(calls, '');
      writeFileSync(stub, `#!/usr/bin/env node
const { readFileSync, appendFileSync } = require('node:fs');
const { spawnSync } = require('node:child_process');
const args = process.argv.slice(2);
if (args[0] === '--version') console.log('steward 1.2.0');
else if (args[0] === 'interface') console.log(${JSON.stringify(JSON.stringify(contract))});
else if (args[0] === 'agents' && args[1] === 'status' && args.includes('--availability')) {
  appendFileSync(${JSON.stringify(calls)}, JSON.stringify(args) + '\\n');
  process.stdout.write(readFileSync(${JSON.stringify(response)}, 'utf8'));
} else process.exitCode = spawnSync(${JSON.stringify(pinned)}, args, { stdio: 'inherit' }).status ?? 1;
`, { mode: 0o700 });
      await settings.update('cliPath', stub, vscode.ConfigurationTarget.Global);
      await until(() => api.project.state.cli.kind === 'ready' && api.project.cliPath === stub, 'the test interface');
      await vscode.commands.executeCommand(openAvailability);
      await vscode.commands.executeCommand(refreshAvailability);
      const initial = await until(() => blackout()?.label.includes('2 minutes') && blackout(), 'the initial countdown');
      assert.match(initial.label, /codex.*GMT[+-]\d{2}:\d{2}.*Wait for the next work window/);
      const assertArgv = () => {
        const argv = readFileSync(calls, 'utf8').trimEnd().split('\n').map((line) => JSON.parse(line) as string[]);
        assert.ok(argv.length > 0);
        assert.ok(argv.every((args) => JSON.stringify(args) === JSON.stringify(
          ['agents', 'status', '--repo', realpathSync(api.project.root), '--availability', '--format', 'json'])));
      };
      assertArgv();
      const workers = tree.nodes.find((node) => node.label === 'Active sprint workers')?.children;
      assert.deepEqual(workers?.map((row) => row.sprintTarget?.task), ['T2', 'T1']);
      assert.ok(workers?.[0]);
      await click(workers[0]);
      await until(() => api.work.view.selection[0]?.sprintTarget?.task === 'T2', 'the active task to open in Work');

      await vscode.commands.executeCommand(openAvailability);
      const doc = status();
      doc.as_of = '2026-12-03T16:02:08+00:00';
      doc.blackouts[1].remaining_s = 2;
      writeStatus(doc);
      await vscode.commands.executeCommand(refreshAvailability);
      await until(() => blackout()?.label.includes('Less than a minute'), 'the near-expiry countdown');
      const beforeExpiry = callCount();
      // The clock is still based on the returned snapshot. A failed expiry refresh keeps the blackout visible.
      writeFileSync(response, 'invalid JSON');
      await until(() => callCount() > beforeExpiry && tree.nodes[0]?.label.includes('out of date'), 'the expiry refresh');
      assert.match(blackout()?.label ?? '', /codex is still blocked\. Resume required/);
      assertArgv();
    } finally {
      await vscode.commands.executeCommand('bioSteward.closeTool');
      await settings.update('cliPath', original, vscode.ConfigurationTarget.Global);
      await until(() => api.project.state.cli.kind === 'ready' && api.project.cliPath === pinned, 'the restored CLI');
      rmSync(scratch, { recursive: true, force: true });
    }
  });

  it('test_s3_e2_shows_watchdog_readings_in_work_and_needs_you', async () => {
    const work = () => api.work.tree.nodes.find((node) => node.sprintTarget?.sprint === 'worker-demo')?.children
      ?.find((node) => node.sprintTarget?.task === 'T1' && node.kind === 'sprint-task');
    const needs = () => api.today.rows('inbox').filter((node) => node.kind === 'today-watchdog');
    writeFileSync(ledgerPath, `${events.slice(0, 4).join('\n')}\n`);
    await api.sprint.live?.refreshNow();
    assert.match(work()?.description ?? '', /The watchdog paused this task.*1200 MiB.*2.50/);
    const paused = await until(() => needs().find((row) => row.sprintTarget?.task === 'T1'), 'the paused task in Needs you');
    assert.match(paused.label, /The watchdog paused “Review the draft”.*1200 MiB.*2.50/);
    await click(paused);
    await until(() => api.work.view.selection[0]?.sprintTarget?.task === 'T1', 'the paused task to open in Work');

    writeFileSync(ledgerPath, `${events.slice(0, 5).join('\n')}\n`);
    await api.sprint.live?.refreshNow();
    await until(() => !needs().length, 'the resumed task to leave Needs you');

    writeFileSync(ledgerPath, `${events.join('\n')}\n`);
    await api.sprint.live?.refreshNow();
    assert.match(work()?.description ?? '', /The watchdog stopped this task.*400 MiB.*9790 MiB/);
    await until(() => needs().length === 2, 'the stopped tasks in Needs you');
    assert.deepEqual(needs().map((row) => row.sprintTarget?.task), ['T2', 'T1']);
    assert.ok(needs().every((row) => /The watchdog stopped.*400 MiB.*9790 MiB/.test(row.label)));
  });
});
