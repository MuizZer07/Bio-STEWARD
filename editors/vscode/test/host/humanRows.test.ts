import { strict as assert } from 'node:assert';
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { progressLines, type MilestoneRow } from '../../src/model/timeline';
import type { Report } from '../../src/model/report';
import type { ViewNode } from '../../src/model/views';
import { DETAILS_SCHEME } from '../../src/ui/preview';
import type { NodeTree } from '../../src/ui/tree';
import { waitForDetection } from './detection';

const profile = process.env.BIO_STEWARD_TEST_EXAMPLE;
const reportFile = resolve(__dirname, '../../../test/fixtures/reports/geo.json');
const flatten = (nodes: readonly ViewNode[]): ViewNode[] => nodes.flatMap((node) => [node, ...flatten(node.children ?? [])]);

async function until(read: () => boolean): Promise<void> {
  const end = Date.now() + 15_000;
  while (!read()) {
    if (Date.now() > end) assert.fail('The expected row did not appear.');
    await new Promise((done) => setTimeout(done, 50));
  }
}

function click<T>(tree: NodeTree, node: ViewNode): Thenable<T> {
  const { command } = tree.getTreeItem(node);
  assert.ok(command, node.label);
  return vscode.commands.executeCommand<T>(command.command, ...command.arguments ?? []);
}

async function summary(uri: vscode.Uri): Promise<string> {
  assert.equal(uri?.scheme, DETAILS_SCHEME);
  return (await vscode.workspace.openTextDocument(uri)).getText();
}

function followSource(api: TestApi): Thenable<vscode.Uri> {
  const link = /href="command:(bioSteward\.details\.openSource)\?([^"]+)"/.exec(api.details.summaryHtml ?? '');
  assert.ok(link, 'An explicit link to the source is visible.');
  return vscode.commands.executeCommand<vscode.Uri>(link[1], ...JSON.parse(decodeURIComponent(link[2])));
}

describe('Human row destinations', function () {
  this.timeout(90_000);
  let api: TestApi;

  before(async function () {
    if (profile !== 'rows' && profile !== 'rows-multi' && profile !== 'rows-cockpit') this.skip();
    const activated = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(activated);
    api = activated;
    await waitForDetection(api);
  });

  afterEach(async () => {
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
  });

  it('test_s3_u_22_opens_the_guarded_handoff_for_the_project_on_the_page', async function () {
    if (profile !== 'rows-multi') this.skip();
    const project = api.projects[0];
    const other = api.projects.find((candidate) => candidate !== project);
    assert.ok(other);
    const path = '.steward/fixture-handoff.md';
    const file = join(project.root, path);
    const text = 'This is the saved machine record.';
    const readHandoff = project.readHandoff;
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, text);
    project.readHandoff = async () => ({ kind: 'found', path, resolvedPath: path, text });
    try {
      const document = await vscode.commands.executeCommand<vscode.TextDocument>('bioSteward.whereAmI', project.root);
      const link = /\[Open saved handoff\]\(([^)]+)\)/.exec(document.getText());
      assert.ok(link);
      assert.doesNotMatch(document.getText(), /Open raw file|This is the saved machine record/);
      await vscode.commands.executeCommand('bioSteward.selectProject', other.root);
      const opened = await api.openWhereAmILink(vscode.Uri.parse(link[1]));
      assert.ok(opened);
      assert.match(await summary(opened), /Open raw file/);
      assert.doesNotMatch(api.details.summaryHtml ?? '', /This is the saved machine record/);
      assert.equal((await followSource(api)).fsPath, file);
    } finally {
      project.readHandoff = readHandoff;
      rmSync(file, { force: true });
    }
  });

  it('test_s3_u_9_opens_the_handoff_when_a_legacy_option_has_no_unique_owner', async function () {
    if (profile !== 'rows-cockpit') this.skip();
    const project = api.project;
    const next = await project.refreshNext();
    assert.ok(next?.kind === 'ready');
    const path = 'fixture-handoff-decision.md';
    const file = join(project.root, path);
    const title = 'Review the first draft.';
    writeFileSync(file, '# Handoff\n\nReview the draft in the next session.\n');
    const state = { ...project.state, next: { ...next, doc: { ...next.doc, waiting_on_human: [
      { id: 'fixture-option', kind: 'decision', title, source: path, command: '', time: null },
    ] } } };
    Object.defineProperty(project, 'state', { configurable: true, value: state });
    try {
      await vscode.commands.executeCommand('bioSteward.today.refresh');
      assert.ok(await vscode.commands.executeCommand('bioSteward.today.openList', 'inbox'));
      const row = api.today.rows('inbox').find(({ label }) => label === title);
      assert.ok(row);
      const uri = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.today.openListRow', { list: 'inbox', id: row.id });
      assert.match(await summary(uri), /Open the handoff to review this decision/);
      assert.doesNotMatch(api.details.summaryHtml ?? '', /No options were listed|Review the first draft/);
      assert.equal((await followSource(api)).fsPath, file);
    } finally {
      Reflect.deleteProperty(project, 'state');
      rmSync(file, { force: true });
      await vscode.commands.executeCommand('bioSteward.today.refresh');
    }
  });

  it('test_v130_h7_sprint_decision_row_opens_its_record', async function () {
    if (profile !== 'rows-cockpit') this.skip();
    const project = api.project;
    const next = await project.refreshNext();
    assert.ok(next?.kind === 'ready');
    const path = '.steward/sprints/night-1/decisions.jsonl';
    const file = join(project.root, path);
    const title = '1 decision waits in sprint night-1';
    const option = '[critical blocking] T2 failed -> steward sprint go night-1 T2 --retry';
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, '{"kind":"genesis","seq":0}\n');
    const state = { ...project.state, next: { ...next, doc: { ...next.doc, waiting_on_human: [
      { id: 'sprint/night-1', kind: 'decision', title, source: path, command: 'steward researcher decisions night-1',
        time: null, question: title, options: [option], line: 1, item_key: 'decision:sprint/night-1',
        action: { kind: 'open_file', target: path } },
    ] } } };
    Object.defineProperty(project, 'state', { configurable: true, value: state });
    try {
      await vscode.commands.executeCommand('bioSteward.today.refresh');
      assert.ok(await vscode.commands.executeCommand('bioSteward.today.openList', 'inbox'));
      const row = api.today.rows('inbox').find(({ label }) => label === `${title}.`);
      assert.ok(row);
      const uri = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.today.openListRow', { list: 'inbox', id: row.id });
      const text = await summary(uri);
      assert.match(text, /1 decision waits in sprint night-1/);
      assert.match(text, /steward sprint go night-1 T2 --retry/);
      assert.match(api.details.summaryHtml ?? '', /Open the decision record/);
      // The record is a ledger the CLI writes: it opens as machine evidence, with its raw file one click away.
      assert.equal((await followSource(api)).scheme, DETAILS_SCHEME);
      assert.match(api.details.summaryHtml ?? '', /decisions\.jsonl/);
      assert.match(api.details.summaryHtml ?? '', /Open raw file/);
    } finally {
      Reflect.deleteProperty(project, 'state');
      rmSync(dirname(file), { recursive: true, force: true });
      await vscode.commands.executeCommand('bioSteward.today.refresh');
    }
  });

  it('test_s111_e3_f48_searches_check_names_and_descriptions_and_highlights_the_result_code', async function () {
    if (profile !== 'rows') this.skip();
    const pick = api.explain.pickCheck;
    let picked = false;
    api.explain.pickCheck = async (choices) => {
      const choice = choices.find(({ label, detail }) => /data availability/i.test(label) && detail?.includes('accession'));
      assert.ok(choice);
      assert.equal(choice.description, 'R-85');
      picked = true;
      return choice;
    };
    try {
      await vscode.commands.executeCommand('bioSteward.explainRule');
      assert.equal(picked, true);
      assert.match(api.explain.html ?? '', /<h1>Paper data availability<\/h1>/);
      await vscode.commands.executeCommand('bioSteward.explainRule', 'R-85', 'R-85.accession_missing');
      assert.match(api.explain.html ?? '', /<mark>R-85\.accession_missing<\/mark>/);
      assert.match(api.explain.html ?? '', /<h1>Paper data availability<\/h1>/);
    } finally {
      api.explain.pickCheck = pick;
    }
  });

  it('test_s111_e3_f15_opens_the_work_milestone_from_the_row_and_context_command', async function () {
    if (profile !== 'rows-cockpit') this.skip();
    const file = join(api.project.root, 'development', 'milestones.toml');
    const original = readFileSync(file, 'utf8');
    try {
      writeFileSync(file, original + [
        '', '[[milestone]]', 'id = "working-review"', 'title = "Review the working draft"',
        'due = 1999-01-02T00:00:00Z', 'tasks = ["finish-the-working-draft"]', '',
      ].join('\n'));
      await vscode.commands.executeCommand('bioSteward.today.refresh');
      const work = () => api.work.tree.nodes.find((node) => node.kind === 'today-milestone');
      await until(() => !!work());
      const row = work();
      assert.ok(row);
      const timeline = api.project.state.timeline;
      assert.ok(timeline?.kind === 'ready');
      const milestone = timeline.rows.find(({ id }) => id === row.nextItemId);
      assert.ok(milestone);

      const opened = await click<vscode.Uri>(api.work.tree, row);
      const second = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.milestone', work());
      assert.equal(opened.toString(), second.toString());
      const text = await summary(second);
      assert.ok(text.includes(milestone.title));
      for (const detail of progressLines(milestone)) assert.ok(text.includes(detail));
      assert.match(text, /Edit milestone/);
      const source = await followSource(api);
      assert.equal(source.fsPath, file);
      const editor = vscode.window.activeTextEditor;
      assert.ok(editor);
      assert.equal(editor.document.lineAt(editor.selection.active.line).text.trim(), '[[milestone]]');
      assert.match(editor.document.lineAt(editor.selection.active.line + 1).text, new RegExp(`"${milestone.id}"`));
    } finally {
      writeFileSync(file, original);
      await vscode.commands.executeCommand('bioSteward.today.refresh');
    }
  });

  it('test_s111_e3_f14_removes_the_inactive_grouping_control_and_keeps_the_command_id', async function () {
    if (profile !== 'rows') this.skip();
    const extension = vscode.extensions.getExtension('MuizZer07.bio-steward');
    const manifest = extension?.packageJSON;
    const menus = manifest?.contributes.menus as Record<string, { command: string; when?: string }[]>;
    const group = 'bioSteward.results.groupBy';
    assert.ok(!menus['view/title'].some(({ command }) => command === group));
    assert.ok(menus.commandPalette.some(({ command, when }) => command === group && when === 'false'));
    assert.ok((await vscode.commands.getCommands(true)).includes(group));
  });

  it('test_s111_e3_f13_opens_the_named_finding_for_machine_evidence_and_jumps_to_markdown', async function () {
    if (profile !== 'rows') this.skip();
    const project = api.project;
    const report = JSON.parse(readFileSync(reportFile, 'utf8')) as Report;
    const [finding] = report.verdict.results;
    finding.status = 'FAIL';
    finding.reason = 'The recorded check found two missing entries.';
    finding.details = [
      { path: 'row-evidence.jsonl', line: 2, message: 'The history is missing an entry.' },
      { path: 'row-evidence.schema.json', line: 3, message: 'The schema is missing an entry.' },
      { path: 'row-evidence.md', line: 3, message: 'The notes name this entry.' },
    ];
    const testReport = join(project.root, 'row-check-report.json');
    try {
      for (const filename of ['row-evidence.jsonl', 'row-evidence.schema.json', 'row-evidence.md']) {
        writeFileSync(join(project.root, filename), 'First line\nSecond line\nThird line\n');
      }
      writeFileSync(testReport, JSON.stringify(report));
      assert.equal(await project.showReportFile(testReport), true);
      const tree = api.checks.tree;
      const location = (name: string) => flatten(tree.nodes).find(({ anchor }) => anchor?.path === name);
      for (const [name, evidence] of [
        ['row-evidence.jsonl', 'The history is missing an entry.'],
        ['row-evidence.schema.json', 'The schema is missing an entry.'],
      ]) {
        const row = location(name);
        assert.ok(row, name);
        const text = await summary(await click<vscode.Uri>(tree, row));
        assert.ok(text.includes(finding.reason));
        assert.ok(text.includes(evidence));
        assert.ok(text.toLowerCase().includes(finding.name.replace(/[._]+/g, ' ').toLowerCase()));
      }
      const docs = location('row-evidence.md');
      assert.ok(docs);
      const human = await click<vscode.Uri>(tree, docs);
      assert.equal(human.fsPath, join(project.root, 'row-evidence.md'));
      assert.equal(vscode.window.activeTextEditor?.selection.active.line, 2);
      assert.ok(vscode.window.visibleTextEditors.every(({ document }) =>
        !/row-evidence\.(?:jsonl|schema\.json)$/.test(document.uri.path)));
    } finally {
      for (const file of [testReport, ...['row-evidence.jsonl', 'row-evidence.schema.json', 'row-evidence.md']
        .map((name) => join(project.root, name))]) rmSync(file, { force: true });
      await project.runCheck();
    }
  });

  it('test_s111_e3_f11_opens_the_selected_handoff_question_with_its_options_and_anchor', async function () {
    if (profile !== 'rows-cockpit') this.skip();
    const handoff = join(api.project.root, 'development', 'HANDOFF.md');
    const original = readFileSync(handoff);
    const first = 'Which draft should we review?';
    const second = 'When should we meet?';
    try {
      writeFileSync(handoff, [
        '# Handoff', '', '## Open decisions', `- ${first}`, '  - The short draft',
        '  - The full draft', `- ${second}`, '  - Monday morning', '  - Tuesday afternoon', '',
      ].join('\n'));
      await vscode.commands.executeCommand('bioSteward.today.refresh');
      assert.ok(await vscode.commands.executeCommand('bioSteward.today.openList', 'inbox'));
      const row = api.today.rows('inbox').find(({ label }) => label === second);
      assert.ok(row);
      const uri = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.today.openListRow', { list: 'inbox', id: row.id });
      const text = await summary(uri);
      assert.ok(text.includes(second));
      assert.match(text, /Monday morning.*Tuesday afternoon/s);
      assert.ok(!text.includes(first));
      assert.equal((await followSource(api)).fsPath, handoff);
    } finally {
      writeFileSync(handoff, original);
      await vscode.commands.executeCommand('bioSteward.today.refresh');
    }
  });

  it('test_s111_e3_f10_opens_the_late_milestone_named_by_each_notification', async function () {
    if (profile !== 'rows-cockpit') this.skip();
    const file = join(api.project.root, 'development', 'milestones.toml');
    const original = readFileSync(file, 'utf8');
    try {
      const extra = ['first', 'second'].map((order, i) => [
        '[[milestone]]', `id = "review-${order}"`, `title = "Review the ${order} draft"`,
        `due = ${new Date(Date.now() - (i + 1) * 86_400_000).toISOString()}`,
        `tasks = ["finish-the-${order}-draft"]`,
      ].join('\n'));
      writeFileSync(file, [original, ...extra, ''].join('\n\n'));
      await vscode.commands.executeCommand('bioSteward.today.refresh');
      const timeline = api.project.state.timeline;
      assert.ok(timeline?.kind === 'ready');
      const late = timeline.rows.filter(({ id, state }) => id.startsWith('review-') && state === 'late');
      assert.equal(late.length, 2);
      const find = (milestone: MilestoneRow) => api.today.rows('inbox').find((row) =>
        api.notifications.bell.findEntry(api.projects, true, row)?.milestoneId === milestone.id);
      assert.ok(await vscode.commands.executeCommand('bioSteward.today.openList', 'inbox'));
      for (const milestone of late) {
        const row = find(milestone);
        assert.ok(row, milestone.title);
        const uri = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.today.openListRow', { list: 'inbox', id: row.id });
        const text = await summary(uri);
        assert.ok(text.includes(milestone.title));
        for (const detail of progressLines(milestone)) assert.ok(text.includes(detail), detail);
        const other = late.find(({ id }) => id !== milestone.id);
        assert.ok(other && !text.includes(other.title));
        assert.match(text, /Edit milestone/);
      }
    } finally {
      writeFileSync(file, original);
      await vscode.commands.executeCommand('bioSteward.today.refresh');
    }
  });

  it('test_s111_e3_f8_runs_a_full_check_in_the_project_named_by_the_stale_today_row', async function () {
    if (profile !== 'rows-multi') this.skip();
    const project = api.projects.find(({ root }) => basename(root) === 'geo');
    const other = api.projects.find((candidate) => candidate !== project);
    assert.ok(project && other);
    await vscode.commands.executeCommand('bioSteward.selectProject', project.root);
    assert.equal(await project.runCheck(), 'completed');
    const note = join(project.root, 'row-check-note.txt');
    try {
      writeFileSync(note, 'This input changed after the check.\n');
      await until(() => project.state.full?.freshness === 'stale');

      const tree = api.today.tree;
      await until(() => flatten(tree.nodes).some(({ label, root }) => label === 'Run a new check' && root === project.root));
      const row = flatten(tree.nodes).find(({ label, root }) => label === 'Run a new check' && root === project.root);
      assert.ok(row);
      const before = new Set(project.recentRuns);
      const otherBefore = new Set(other.recentRuns);
      const report = project.state.full?.report;
      await click(tree, row);
      const checks = (runs: typeof project.recentRuns, previous: Set<(typeof runs)[number]>) =>
        runs.filter((run) => !previous.has(run) && /^check .*--output /.test(run.args));
      assert.equal(checks(project.recentRuns, before).length, 1);
      assert.equal(checks(other.recentRuns, otherBefore).length, 0);
      assert.notEqual(project.state.full?.report, report);
      assert.equal(project.state.full?.freshness, 'fresh');
      // The view's visibility event follows the focus command asynchronously.
      await until(() => api.checks.view.visible);
    } finally {
      rmSync(note, { force: true });
    }
  });
});
