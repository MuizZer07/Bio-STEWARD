import { waitForDetection } from './detection';
// Host suite for U02 (0.2.0 P1 Today and P2 "Where am I?") on the U01 cockpit workspaces:
// `cockpit` (geo-cockpit with its peer beside it) and `multi-cockpit` (geo, geo-cockpit-peer and geo-cockpit as
// three folders of one window). Each compares the panels with what the pinned CLI prints in the same folder.
import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { parseNext, type NextDocument } from '../../src/model/full';
import { parseAuditProgress, type AuditProgress } from '../../src/model/today';
import { gettingStarted, todaySections } from '../../src/model/todaySections';
import type { ProjectState, ViewNode } from '../../src/model/views';
import type { Report } from '../../src/model/report';

const EXTENSION_ID = 'MuizZer07.bio-steward';
const example = process.env.BIO_STEWARD_TEST_EXAMPLE;

const cli = () => vscode.workspace.getConfiguration('bioSteward').get<string>('cliPath') ?? '';
function audit(root: string): AuditProgress {
  const stdout = execFileSync(cli(), ['audit', 'progress', '--repo', root, '--format', 'json'], { encoding: 'utf8',
    env: { ...process.env, STEWARD_NO_REGISTRY: '1' } });
  const parsed = parseAuditProgress(stdout);
  assert.ok(parsed, 'the CLI\'s audit progress is readable');
  return parsed;
}
// E04: the full form reads `steward next --format json` (CLI 0.21 and later); the pinned CLI offers it.
function next(root: string): NextDocument {
  const stdout = execFileSync(cli(), ['next', '--repo', root, '--format', 'json'], { encoding: 'utf8',
    env: { ...process.env, STEWARD_NO_REGISTRY: '1' } });
  const parsed = parseNext(stdout);
  assert.ok(parsed, 'the CLI\'s next document is readable');
  return parsed;
}
describe('Today and Where am I? (U02)', () => {
  let api: TestApi | undefined;

  before(async function () {
    if (example !== 'cockpit' && example !== 'multi-cockpit') this.skip();
    this.timeout(90000);
    api = await vscode.extensions.getExtension<TestApi | undefined>(EXTENSION_ID)?.activate();
    assert.ok(api);
    await waitForDetection(api);
    await vscode.commands.executeCommand('bioSteward.today.refresh');
  });

  it('renders exactly one Getting started row for each state in priority order', () => {
    assert.ok(api);
    const root = api.project.root;
    const base: ProjectState = { trusted: true, cli: { kind: 'ready', version: '1.0.0', mode: 'local',
      newerThanTested: false }, run: 'none' };
    const report = (name: string): Report => JSON.parse(readFileSync(
      join(__dirname, '..', '..', '..', 'test', 'fixtures', 'reports', name + '.json'), 'utf8')) as Report;
    const pass = report('geo');
    const fail = report('geo-fail-date-symbol');
    const now = Date.parse(pass.envelope.created) + 2 * 3_600_000;
    const ready = (value: Report): ProjectState => ({ ...base, full: { report: value, freshness: 'fresh', partial: false } });
    const cases = [
      [false, false, false, base, 'Open a project folder to get started', 'openFolder'],
      [true, false, false, base, 'Trust this workspace to use Bio-STEWARD', 'manageTrust'],
      [true, true, false, { ...base, cli: { kind: 'missing' } }, 'Install the Bio-STEWARD command-line tool', 'installCli'],
      [true, true, false, { ...base, cli: { kind: 'too-old', version: '0.19.0', minimum: '1.0.0' } },
        'Update the Bio-STEWARD command-line tool', 'upgradeCli'],
      [true, true, false, base, 'Set up this project', 'setupProject'],
      [true, true, true, base, 'Run your first check', 'runFirstCheck'],
      [true, true, true, ready(fail), '2 check problems need attention', 'showChecks'],
      [true, true, true, ready(pass), 'All caught up', 'showChecks'],
    ] as const;
    for (const [folder, trusted, configured, state, label, command] of cases) {
      const row = gettingStarted({ root, state, configured, gate: 'default' }, folder, trusted, now);
      const [section] = todaySections(row, [], [], false, [], 0);
      assert.equal(section.label, command === 'showChecks' ? 'Project status' : 'Getting started');
      assert.equal(section.children?.length, 1);
      assert.equal(row?.label, label);
      assert.equal(row?.command, command);
      assert.ok(api.today.tree.getTreeItem(row).command);
      if (label === 'All caught up') assert.equal(row.description, 'Last check passed 2 h ago');
    }
    // With several projects open, the row names the project it is about.
    const named = gettingStarted({ root, state: ready(pass), configured: true, gate: 'default', name: 'Alpha' }, true, true, now);
    assert.equal(named?.description, 'Alpha · Last check passed 2 h ago');
  });

  describe('one project (geo-cockpit)', () => {
    before(function () {
      if (example !== 'cockpit') this.skip();
    });
    const root = () => vscode.workspace.workspaceFolders![0].uri.fsPath;

    it('shows only actionable Today sections and opens the handoff itself', async () => {
      assert.ok(api);
      const nodes = api.today.tree.nodes;
      assert.ok(['Getting started', 'Project status'].includes(nodes[0].label), nodes[0].label);
      assert.ok(nodes.every((node) => ['Getting started', 'Project status', 'Where you left off', 'Needs you', 'Tidy up'].includes(node.label)));
      assert.ok(nodes.every((node) => api!.today.tree.getTreeItem(node).command === undefined));
      const handoff = nodes.find((node) => node.label === 'Where you left off')?.children?.[0];
      assert.ok(handoff);
      const { command } = api.today.tree.getTreeItem(handoff);
      assert.ok(command);
      const opened = await vscode.commands.executeCommand<vscode.Uri>(command.command, ...command.arguments ?? []);
      assert.equal(opened.scheme, 'file');
      assert.equal(opened.fsPath, join(root(), next(root()).resume!.path));
      assert.ok(audit(root()).pending);
      await vscode.commands.executeCommand('workbench.action.closeAllEditors');
    });

    it('Where am I? opens a read-only page whose parts name their sources; the handoff is quoted as written', async function () {
      this.timeout(60000);
      assert.ok(api);
      const handoff = join(root(), 'development', 'HANDOFF.md');
      // The fixture workspace has a handoff of its own (E04: steward next resumes from it); it is put back after.
      const original = existsSync(handoff) ? readFileSync(handoff, 'utf8') : undefined;
      const text = '# Session handoff\n\nNext: run the model comparison `$(bug)` <b>not HTML</b>\n';
      try {
        writeFileSync(handoff, text);
        await vscode.commands.executeCommand('bioSteward.whereAmI');
        const document = api.whereAmI.document;
        assert.ok(document);
        assert.equal(document.uri.scheme, 'bio-steward-where');
        assert.equal(document.languageId, 'markdown');
        // Shown as a preview, not as text to edit.
        assert.notEqual(vscode.window.activeTextEditor?.document.uri.toString(), document.uri.toString());
        const page = document.getText();
        assert.ok(page.startsWith('# Where am I? · geo-cockpit\n\nThis session summary'));
        assert.ok(page.includes('\n## You left off\n\n> # Session handoff\n>\n' +
          '> Next: run the model comparison `$(bug)` <b>not HTML</b>\n'));
        const liveNext = next(root());
        for (const entry of liveNext.waiting_on_human) {
          if (entry.kind.startsWith('task_')) {
            assert.ok(page.includes(`${vscode.env.uriScheme}://`));
            assert.ok(!page.includes(entry.source), entry.id);
          } else assert.ok(page.includes(entry.title), entry.id);
          assert.ok(!page.includes(`\`${entry.command}\``), entry.id);
        }
        if (liveNext.since !== undefined) assert.ok(page.includes('\n## Since then\n'));
        assert.ok(page.includes('\n## Next target\n'));
        assert.equal(readFileSync(handoff, 'utf8'), text, 'nothing written');

        await vscode.commands.executeCommand('bioSteward.whereAmI.copyBrief', document.uri);
        const brief = api.clipboard.text ?? '';
        assert.ok(brief.startsWith('# Bio-STEWARD agent brief · geo-cockpit\n'));
        assert.ok(brief.includes('> Next: run the model comparison'));
        assert.ok(brief.includes('## Waiting on you · from steward next'));
        for (const entry of liveNext.waiting_on_human) assert.ok(brief.includes(`\`${entry.command}\``), entry.id);
      } finally {
        if (original === undefined) rmSync(handoff, { force: true });
        else writeFileSync(handoff, original);
        await vscode.commands.executeCommand('workbench.action.closeAllEditors');
      }
    });

    it('opens Where am I? on request with the previous visit', async function () {
      this.timeout(60000);
      assert.ok(api);
      const { lastSeen, project, whereAmI } = api;
      const original = lastSeen.before(project.root);
      const previous = new Date(Date.now() - 10 * 86_400_000).toISOString();
      try {
        await vscode.commands.executeCommand('workbench.action.closeAllEditors');
        await lastSeen.set(project.root, previous);
        await vscode.commands.executeCommand('bioSteward.today.refresh');
        assert.equal(vscode.window.tabGroups.activeTabGroup.activeTab, undefined);
        await vscode.commands.executeCommand('bioSteward.whereAmI', project.root);
        assert.match(whereAmI.document?.getText() ?? '', /Last open in VS Code:/);
      } finally {
        await lastSeen.set(project.root, original);
        await lastSeen.touch();
        await vscode.commands.executeCommand('workbench.action.closeAllEditors');
      }
    });

    it('Resume acts on the project a Today row names', async () => {
      assert.ok(api);
      const handoff = join(root(), 'development', 'HANDOFF.md');
      const original = existsSync(handoff) ? readFileSync(handoff, 'utf8') : undefined;
      try {
        writeFileSync(handoff, 'resume me\n');
        await vscode.commands.executeCommand('bioSteward.resume', root());
        assert.equal(api.resume.document?.getText(), 'resume me\n');
      } finally {
        if (original === undefined) rmSync(handoff, { force: true });
        else writeFileSync(handoff, original);
        await vscode.commands.executeCommand('workbench.action.closeAllEditors');
      }
    });
  });

  describe('three projects in one window', () => {
    before(function () {
      if (example !== 'multi-cockpit') this.skip();
    });

    it('shows one inbox for the open projects', () => {
      assert.ok(api);
      const sections: readonly ViewNode[] = api.today.tree.nodes;
      assert.equal(sections.filter(({ label }) => label === 'Needs you').length, 1);
      const entries = api.notifications.bell.entriesOf(api.projects, true);
      assert.ok(new Set(entries.map(({ root }) => root)).size > 1);
      assert.equal(api.today.rows('inbox').length, entries.length);
      assert.equal(api.today.tree.view?.badge?.value, entries.filter(({ read }) => !read).length);
    });

    it('Where am I? with a project named shows that project\'s page', async function () {
      this.timeout(60000);
      assert.ok(api);
      const peer = api.projects[1];
      await vscode.commands.executeCommand('bioSteward.whereAmI', peer.root);
      assert.ok(api.whereAmI.document?.getText().startsWith('# Where am I? · geo-cockpit-peer\n'));
      const page = api.whereAmI.document?.getText() ?? '';
      for (const entry of next(peer.root).waiting_on_human) {
        if (entry.kind.startsWith('task_')) assert.ok(!page.includes(entry.source), entry.id);
        else assert.ok(page.includes(entry.title), entry.id);
        assert.ok(!page.includes(`\`${entry.command}\``), entry.id);
      }
      await vscode.commands.executeCommand('workbench.action.closeAllEditors');
    });
  });
});
