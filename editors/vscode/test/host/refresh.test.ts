import { waitForDetection } from './detection';
// Host suite for E01 (RELEASE_vscode_0.3.0_SPEC): the refresh button in every panel's title bar, on the U01 cockpit
// workspace (geo-cockpit). Each refresh must run that panel's CLI commands (or re-read its files) at once, past the
// debounce timers and the sprint view's pacing, with the panel's progress shown while it runs. The commands a
// project ran are read from Project.recentRuns; the progress from the refresh records (TestApi.refreshes), which
// the extension writes around VS Code's `withProgress` in the panel.
import { strict as assert } from 'node:assert';
import { utimesSync } from 'node:fs';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { PANELS, type PanelId } from '../../src/model/panels';

const EXTENSION_ID = 'MuizZer07.bio-steward';
const example = process.env.BIO_STEWARD_TEST_EXAMPLE;

describe('a refresh button on every panel (E01)', () => {
  let api: TestApi | undefined;

  before(async function () {
    if (example !== 'cockpit') this.skip();
    this.timeout(90000);
    api = await vscode.extensions.getExtension<TestApi | undefined>(EXTENSION_ID)?.activate();
    assert.ok(api);
    await waitForDetection(api);
  });

  // Run a panel's refresh command; return the CLI commands the project queued while it ran, and its record.
  async function refresh(panel: PanelId): Promise<{ runs: string[]; ms: number }> {
    assert.ok(api);
    const project = api.projects[0];
    // The project keeps its last 200 runs, so new runs are found by identity, not by index.
    const before = new Set(project.recentRuns);
    const records = api.refreshes.length;
    const started = Date.now();
    await vscode.commands.executeCommand(PANELS[panel].refresh);
    const ms = Date.now() - started;
    const record = api.refreshes[records];
    assert.ok(record, `${panel}: a refresh record (the progress shown in the panel)`);
    assert.equal(record.panel, panel);
    assert.ok(record.ended !== undefined && record.ended >= record.started, `${panel}: the progress ended when the refresh did`);
    assert.equal(api.refreshes.length, records + 1, `${panel}: one refresh`);
    return { runs: project.recentRuns.filter((r) => !before.has(r)).map((r) => r.args), ms };
  }
  const ran = (runs: string[], prefix: string) => runs.some((args) => args.startsWith(prefix));

  it('test_AH24_refresh_all_runs_one_full_check_for_the_shared_verdict', async function () {
    this.timeout(120_000);
    assert.ok(api);
    const project = api.project;
    const before = new Set(project.recentRuns);
    await vscode.commands.executeCommand('bioSteward.refreshAll');
    const fullChecks = project.recentRuns.filter((run) => !before.has(run) && run.args.startsWith('check --format json --output'));
    assert.equal(fullChecks.length, 1);
    assert.ok(project.state.full);
    assert.ok(api.refreshes.some(({ panel, ended }) => panel === 'tasks' && ended !== undefined));
  });

  it('refreshes Today from the CLI, including the full tidy list', async function () {
    this.timeout(60000);
    const { runs } = await refresh('today');
    assert.ok(ran(runs, 'notifications'), runs.join(' | '));
    assert.ok(ran(runs, 'next'), runs.join(' | '));
    assert.ok(ran(runs, 'tidy'), runs.join(' | '));
    assert.ok(ran(runs, 'audit progress'), runs.join(' | '));
    assert.ok(ran(runs, 'timeline'), runs.join(' | '));
    assert.ok(['Getting started', 'Project status'].includes(api?.today.tree.nodes[0].label ?? ''));
  });

  it('Now · Approvals runs steward authorize pending', async function () {
    this.timeout(60000);
    const { runs } = await refresh('approvals');
    assert.ok(runs.some((args) => args.startsWith('authorize pending') && args.includes('--all-projects')), runs.join(' | '));
    assert.equal(api?.projects[0].state.approvals?.kind, 'ready');
  });

  it('Quality · Overview runs steward check, steward timeline and steward upgrade --check', async function () {
    this.timeout(120000);
    const { runs } = await refresh('overview');
    assert.ok(ran(runs, 'check '), runs.join(' | '));
    assert.ok(ran(runs, 'timeline'), runs.join(' | '));
    assert.ok(ran(runs, 'upgrade --check'), runs.join(' | '));
    assert.ok(api?.projects[0].state.full, 'a report is shown');
  });

  it('Quality · Results runs steward check', async function () {
    this.timeout(120000);
    const { runs } = await refresh('results');
    assert.ok(ran(runs, 'check '), runs.join(' | '));
    assert.ok((api?.results.tree.nodes.length ?? 0) > 0, 'the results are shown');
  });

  it('Work · Tasks reads the task files again at once, past the 500 ms debounce of a file change', async function () {
    this.timeout(60000);
    assert.ok(api);
    const project = api.projects[0];
    // AH5: panels load when shown, so the board's first read is a cold start; time a second one, as Sprint does.
    await refresh('tasks');
    const file = join(project.root, 'development', 'tasks', 'GEO-004-figures.md');
    const before = project.state.board;
    // Later than every file's own time (the workspace was copied just now), so this file is the latest change.
    const when = new Date(Math.floor(Date.now() / 1000) * 1000 + 3_600_000);
    utimesSync(file, when, when);
    const { runs } = await refresh('tasks');
    assert.notEqual(project.state.board, before, 'a new read');
    assert.ok(ran(runs, 'task board'));
    assert.ok(ran(runs, 'sprint list'));
    // Newest first: the file changed last is the first open task.
    const first = api.tasks.tree.nodes.find((n) => n.kind === 'task-file');
    assert.equal(first?.path, file, 'the board row of the file changed last');
    assert.equal(project.state.taskChanges?.get('development/tasks/GEO-004-figures.md'), when.toISOString());
  });

  it('Work · Sprint reads the sprint files at once, twice in a row, past the one-read-a-second pacing', async function () {
    this.timeout(60000);
    assert.ok(api);
    const live = api.sprint.live;
    assert.ok(live);
    await refresh('sprint');
    const reads = live.reads;
    const { ms } = await refresh('sprint');
    assert.equal(live.reads, reads + 1, 'one more read');
    assert.ok(ms < 900, `no wait for the pacing (${ms} ms)`);
  });

  it('Work · Tokens runs steward tokens report', async function () {
    this.timeout(60000);
    const { runs } = await refresh('tokens');
    assert.ok(ran(runs, 'tokens report'), runs.join(' | '));
    assert.ok(ran(runs, 'tokens trend'));
    assert.equal(api?.projects[0].state.tokens?.kind, 'ready');
  });

  it('Direction · Milestones and Drift runs steward timeline', async function () {
    this.timeout(60000);
    const { runs } = await refresh('drift');
    assert.ok(ran(runs, 'timeline'), runs.join(' | '));
    assert.equal(api?.timeline.view.tree.nodes[0].label, 'Milestones');
  });

  it('Direction · Plans reads the CLI plans again', async function () {
    this.timeout(60000);
    const { runs } = await refresh('plans');
    assert.ok(ran(runs, 'plans --format json'), runs.join(' | '));
    assert.equal(api?.project.state.plans?.kind, 'ready');
  });

  it('Direction · Decisions finds the decisions log again and runs steward decisions (E04)', async function () {
    this.timeout(60000);
    assert.ok(api);
    const before = api.projects[0].state.decisions;
    const { runs } = await refresh('decisions');
    assert.notEqual(api.projects[0].state.decisions, before, 'a new read');
    assert.deepEqual(runs, ['decisions --format json'], 'the full form\'s one command');
  });

  it('Timeline refresh reads milestones and history', async function () {
    this.timeout(60000);
    assert.ok(api);
    const { runs } = await refresh('timeline');
    const several = api.projects.length > 1;
    assert.ok(runs.includes(`timeline --events --format json${several ? ' --all-projects' : ''}`));
    assert.ok(runs.includes('timeline --format json'));
    assert.equal(api.projects[0].state.events?.kind, 'ready');
  });

  it('Publication · Papers refreshes paper status and publication stages (W01, F30)', async function () {
    this.timeout(60000);
    assert.ok(api);
    const { runs } = await refresh('papers');
    assert.deepEqual(runs.sort(), ['paper status --format json', 'path --format json'], 'the panel\'s two commands');
    assert.equal(api.projects[0].state.papers?.kind, 'ready');
    assert.equal(api.projects[0].state.publicationPath?.kind, 'ready');
  });

  it('Publication · Talks runs steward talk status (W01)', async function () {
    this.timeout(60000);
    assert.ok(api);
    const { runs } = await refresh('talks');
    assert.deepEqual(runs, ['talk status --format json'], 'the panel\'s one command');
    assert.equal(api.projects[0].state.talks?.kind, 'ready');
  });

  it('Publication · Path runs steward path (W02)', async function () {
    this.timeout(60000);
    assert.ok(api);
    const { runs } = await refresh('path');
    assert.deepEqual(runs, ['path --format json'], 'the panel\'s one command');
    assert.equal(api.projects[0].state.publicationPath?.kind, 'ready');
  });

  it('Publication · Review Rounds runs steward review status (W02)', async function () {
    this.timeout(60000);
    assert.ok(api);
    const { runs } = await refresh('reviews');
    assert.ok(ran(runs, 'review status --format json'), runs.join(' | '));
    assert.equal(api.projects[0].state.reviews?.kind, 'ready');
  });

  it('Research map refresh reads the map records and redraws the SVG', async function () {
    this.timeout(60000);
    const { runs } = await refresh('researchMap');
    assert.deepEqual(runs, ['research map --format json', 'research map --format svg']);
    assert.equal(api?.project.state.researchMap?.kind, 'ready');
    assert.equal(api?.project.state.researchMapImage?.kind, 'ready');
  });

  it('Charts refresh reads the chart index', async function () {
    this.timeout(60000);
    const { runs } = await refresh('charts');
    assert.deepEqual(runs, ['charts --format json']);
    assert.equal(api?.project.state.charts?.kind, 'ready');
  });
  for (const [panel, command] of [['researchRecords', 'research list'], ['studies', 'study list']] as const) {
    it(`Research · ${PANELS[panel].name} reloads its list and the file paths`, async function () {
      this.timeout(60000);
      assert.ok(api);
      const { runs } = await refresh(panel);
      assert.deepEqual(runs, [`${command} --format json`, 'research map --format json']);
      assert.equal(api.projects[0].state[panel]?.kind, 'ready');
      assert.equal(api.projects[0].state.recordPaths?.kind, 'ready');
    });
  }

  // B01: the Agents group's history panels, each read again at once.
  it('Quality · Release Readiness runs steward release readiness', async function () {
    this.timeout(120000);
    const { runs } = await refresh('releaseReadiness');
    assert.deepEqual(runs, ['release readiness --format json']);
    // A worked example names no release version, so the CLI's answer may be that readiness is not configured there.
    assert.ok(['ready', 'not-configured'].includes(api?.project.state.releaseReadiness?.kind ?? ''), api?.project.state.releaseReadiness?.kind);
  });

  it('Agents · Handoffs runs steward session history', async function () {
    this.timeout(60000);
    const { runs } = await refresh('handoffs');
    assert.deepEqual(runs, ['session history --format json']);
    assert.equal(api?.project.state.handoffs?.kind, 'ready');
  });

  it('Agents · Sprint History runs steward sprint list', async function () {
    this.timeout(60000);
    const { runs } = await refresh('sprintHistory');
    assert.deepEqual(runs, ['sprint list --format json']);
    assert.equal(api?.project.state.sprintHistory?.kind, 'ready');
  });

  it('Agents · Token Trends runs steward tokens trend for its list and its chart', async function () {
    this.timeout(60000);
    const { runs } = await refresh('tokenTrends');
    assert.deepEqual(runs, ['tokens trend --by sprint --format json', 'tokens trend --by sprint --format svg']);
    assert.equal(api?.project.state.tokensTrend?.kind, 'ready');
    assert.equal(api?.project.state.tokensTrendImage?.kind, 'ready');
  });

  it('Agents · Agent Skills lists the skill folders again', async function () {
    this.timeout(60000);
    assert.ok(api);
    const renders = api.skills.renders;
    await refresh('skills');
    assert.ok(api.skills.renders > renders, 'the tree was drawn again');
  });

  it('covered every panel', () => {
    assert.ok(api);
    const refreshed = new Set(api.refreshes.map((r) => r.panel));
    assert.deepEqual([...refreshed].sort(), Object.keys(PANELS).sort());
  });
});
