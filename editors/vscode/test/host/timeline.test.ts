import { waitForDetection } from './detection';
// Host suite for V01 (RELEASE_v0.24.0_SPEC): the Timeline panel and the Schedule page, on the cockpit workspaces:
// `cockpit` (geo-cockpit alone; its peer is on disk beside it) and `multi-cockpit` (geo, geo-cockpit-peer and
// geo-cockpit in one window). The panel is compared with what the pinned CLI prints in the same folders. Nothing here
// changes a folder.
import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { realpathSync } from 'node:fs';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { eventWhen, monthKey, parseSchedule, parseTimelineEvents, type TimelineEventsDocument } from '../../src/model/events';
import type { ViewNode } from '../../src/model/views';

const EXTENSION_ID = 'MuizZer07.bio-steward';
const example = process.env.BIO_STEWARD_TEST_EXAMPLE;

async function until(condition: () => boolean, what: string, ms = 30000): Promise<void> {
  const end = Date.now() + ms;
  while (!condition()) {
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await new Promise((done) => setTimeout(done, 50));
  }
}

const cli = () => vscode.workspace.getConfiguration('bioSteward').get<string>('cliPath') ?? '';
const run = (root: string, args: string[]) => execFileSync(cli(), [...args, '--repo', root], { encoding: 'utf8',
  env: { ...process.env, STEWARD_NO_REGISTRY: '1' } });
function events(root: string, allProjects: boolean): TimelineEventsDocument {
  const parsed = parseTimelineEvents(run(root, ['timeline', '--events', '--format', 'json', ...(allProjects ? ['--all-projects'] : [])]));
  assert.ok(parsed, 'the CLI\'s timeline events are readable');
  return parsed;
}
const walk = (node: ViewNode): ViewNode[] => [node, ...(node.children ?? []).flatMap(walk)];
const rows = (nodes: readonly ViewNode[]) => nodes.flatMap(walk).filter((node) => node.kind === 'timeline-event');

describe('Timeline and Schedule (V01)', () => {
  let api: TestApi | undefined;

  before(async function () {
    if (example !== 'cockpit' && example !== 'multi-cockpit') this.skip();
    this.timeout(90000);
    api = await vscode.extensions.getExtension<TestApi | undefined>(EXTENSION_ID)?.activate();
    assert.ok(api);
    await waitForDetection(api);
    await vscode.commands.executeCommand('bioSteward.timeline.refresh');
  });

  it('reads timeline --events once per project, with --all-projects only when several projects are open', () => {
    assert.ok(api);
    const several = api.projects.length > 1;
    for (const project of api.projects) {
      const runs = project.recentRuns.map((r) => r.args).filter((args) => args.startsWith('timeline --events --format json'));
      assert.ok(runs.length > 0, project.name);
      for (const args of runs) {
        assert.equal(args.includes('--all-projects'), several, args);
        assert.ok(!args.includes('--yes'), args);
      }
    }
    const refresh = api.refreshes.filter((r) => r.panel === 'timeline');
    assert.ok(refresh.length > 0 && refresh.every((r) => r.ended !== undefined), 'the refresh button ran with its progress bar');
  });

  describe('one project (geo-cockpit)', () => {
    before(function () {
      if (example !== 'cockpit') this.skip();
    });
    const root = () => vscode.workspace.workspaceFolders![0].uri.fsPath;

    it('shows every event the CLI gives, newest first, grouped by month', () => {
      assert.ok(api);
      const doc = events(root(), false);
      const nodes = api.timeline.view.tree.nodes;
      assert.equal(nodes[0].label, 'Milestones');
      assert.equal(nodes[1].label, 'Research timeline');
      assert.equal(rows(nodes).length, doc.events.length);
      assert.ok(rows(nodes).every((row, i) => row.description?.startsWith(eventWhen(doc.events[i]))));
      const months = nodes.filter((node) => node.kind === 'timeline-month').map((node) => node.id.split('/').pop());
      assert.deepEqual(months, [...new Set(doc.events.map(monthKey))]);
    });

    it('opens an event\'s source at its line', async () => {
      assert.ok(api);
      const doc = events(root(), false);
      const event = doc.events.find((e) => e.kind === 'milestone' && e.title === 'Internal review');
      assert.ok(event?.path && event.line);
      const row = rows(api.timeline.view.tree.nodes).find((node) => node.label === 'Internal review' && node.code === 'milestone');
      assert.ok(row);
      await vscode.commands.executeCommand('bioSteward.row.open', row);
      const link = /href="command:(bioSteward\.details\.openSource)\?([^"]+)"/.exec(api.details.summaryHtml ?? '');
      assert.ok(link);
      await vscode.commands.executeCommand(link[1], ...JSON.parse(decodeURIComponent(link[2])));
      await until(() => vscode.window.activeTextEditor?.document.uri.fsPath.endsWith(event.path!) ?? false, 'the milestones file');
      const editor = vscode.window.activeTextEditor!;
      assert.equal(realpathSync(editor.document.uri.fsPath), realpathSync(join(root(), event.path)));
      assert.equal(editor.selection.active.line, event.line - 1);
      await vscode.commands.executeCommand('workbench.action.closeActiveEditor');
    });

    it('shows the schedule the CLI draws as an image with its text alternative, with no script', async () => {
      assert.ok(api);
      const shown = await api.timeline.showSchedule(root());
      assert.ok(shown);
      assert.equal(shown.command, 'steward timeline --events --format svg');
      assert.equal(shown.panel.webview.options.enableScripts, false);
      const drawn = parseSchedule(run(root(), ['timeline', '--events', '--format', 'svg']));
      assert.ok(drawn);
      assert.equal(shown.schedule.title, drawn.title);
      const src = /<img src="data:image\/svg\+xml;base64,([A-Za-z0-9+/=]+)"/.exec(shown.html)?.[1];
      assert.ok(src);
      assert.ok(Buffer.from(src, 'base64').toString('utf8').startsWith('<svg'));
      assert.doesNotMatch(shown.html, /<script/i);
      assert.ok(shown.html.includes('<h2>Text alternative</h2>'));
      assert.ok(shown.html.includes(drawn.title));
      shown.panel.dispose();
    });
  });

  describe('several projects (multi-cockpit)', () => {
    before(function () {
      if (example !== 'multi-cockpit') this.skip();
    });

    it('gives one timeline across them: each event once, each row naming its open project and opening there', () => {
      assert.ok(api);
      const nodes = api.timeline.view.tree.nodes;
      assert.equal(nodes[0].label, 'Milestones');
      assert.equal(nodes[1].label, 'Research timeline across the open projects');
      const shown = rows(nodes);
      const byRoot = new Map(api.projects.map((project) => [project.root, project]));
      // Every event the projects date about themselves, once: each project's own events, read by itself.
      const own = api.projects.flatMap((project) => events(project.root, true).events.filter((e) => e.project === null)
        .map((e) => `${project.name} ${eventWhen(e)}`));
      assert.deepEqual(shown.map((row) => row.description?.split(' · ').slice(0, 2).join(' ')).sort(), own.sort());
      for (const row of shown) {
        const project = row.root ? byRoot.get(row.root) : undefined;
        assert.ok(project, row.label);
        assert.equal(row.description?.split(' · ')[0], project.name, row.label);
        if (row.path) assert.ok(row.path.startsWith(`${project.root}/`), row.label);
      }
    });

    it('asks which project\'s schedule to show, and draws it with the projects its exchange names', async () => {
      assert.ok(api);
      const cockpit = api.projects.find((project) => project.name === 'geo-cockpit');
      assert.ok(cockpit);
      const shown = await api.timeline.showSchedule(cockpit.root);
      assert.ok(shown);
      assert.equal(shown.command, 'steward timeline --events --format svg --all-projects');
      assert.ok(cockpit.recentRuns.some((r) => r.args.startsWith('timeline --events --format svg --all-projects')));
      shown.panel.dispose();
    });
  });
});
