// The resource audit of 1.0.x (ROADMAP_to_v1.0 §1): what the extension costs on three open projects. It prints the
// measurements (for development/assessment/) and holds the bounds the audit found, so a change that brings back a
// process storm, an idle CLI call or a memory climb fails here.
import { execFileSync } from 'node:child_process';
import { strict as assert } from 'node:assert';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { waitForDetection } from './detection';

const example = process.env.BIO_STEWARD_TEST_EXAMPLE;
const mb = (bytes: number) => Math.round(bytes / 1048576);

// The steward processes running now: the pinned CLI's program, whatever started it.
function stewardProcesses(cli: string): number {
  try {
    return execFileSync('pgrep', ['-f', cli], { encoding: 'utf8' }).split('\n').filter(Boolean).length;
  } catch {
    return 0; // pgrep exits 1 when nothing matches
  }
}

describe('resource audit on three projects (1.0.x)', function () {
  let api: TestApi | undefined;

  before(async function () {
    if (example !== 'audit') this.skip();
    this.timeout(120000);
    api = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(api);
    await waitForDetection(api);
    await new Promise((done) => setTimeout(done, 3000)); // let start-up reads settle
  });

  it('test_audit_starts_a_bounded_number_of_cli_processes_and_none_while_idle', async function () {
    this.timeout(120000);
    assert.ok(api);
    const startup = api.projects.map((project) => project.recentRuns.length);
    console.log(`    audit: CLI processes at start-up per project: ${startup.join(', ')} (total ${startup.reduce((a, b) => a + b, 0)})`);
    // Detection (--version, interface) and the three status-bar probes, plus the reads of the panels shown at start.
    for (const runs of startup) assert.ok(runs <= 12, `start-up runs per project: ${runs}`);
    const before = api.projects.map((project) => project.recentRuns.length);
    await new Promise((done) => setTimeout(done, 30000));
    const idle = api.projects.map((project, i) => project.recentRuns.length - before[i]);
    console.log(`    audit: CLI processes in 30 s idle: ${idle.join(', ')}`);
    assert.deepEqual(idle, idle.map(() => 0), 'no CLI process while nothing changes');
  });

  it('test_audit_refresh_all_stays_within_the_process_cap_and_memory_settles', async function () {
    this.timeout(600000);
    assert.ok(api);
    const cli = api.project.cliPath;
    assert.ok(cli);
    const heap0 = process.memoryUsage();
    let peak = 0;
    const cycles: number[] = [];
    for (let i = 0; i < 10; i++) {
      const runs = api.projects.reduce((n, p) => n + p.recentRuns.length, 0);
      let running = true;
      const sampler = (async () => {
        while (running) {
          peak = Math.max(peak, stewardProcesses(cli));
          await new Promise((done) => setTimeout(done, 40));
        }
      })();
      const start = Date.now();
      await vscode.commands.executeCommand('bioSteward.refreshAll');
      running = false;
      await sampler;
      cycles.push(Date.now() - start);
      if (i === 0) {
        const added = api.projects.reduce((n, p) => n + p.recentRuns.length, 0) - runs;
        console.log(`    audit: one Refresh All on three projects: ${added} CLI processes (bounded run log), ${cycles[0]} ms`);
      }
    }
    const heap1 = process.memoryUsage();
    console.log(`    audit: Refresh All x10: ${cycles.join(', ')} ms; peak concurrent steward processes ${peak}`);
    console.log(`    audit: extension host heap ${mb(heap0.heapUsed)} -> ${mb(heap1.heapUsed)} MB; rss ${mb(heap0.rss)} -> ${mb(heap1.rss)} MB`);
    // Background reads: at most 3 at once; user requests (Refresh All is one per panel): at most 6 in all. pgrep can
    // see a process for a moment after the runner released its slot, so allow a small margin.
    assert.ok(peak <= 8, `peak concurrent steward processes: ${peak}`);
    assert.ok(heap1.heapUsed - heap0.heapUsed < 150 * 1048576, 'the heap does not keep climbing with refreshes');
  });
});
