import { strict as assert } from 'node:assert';
import { spawnSync } from 'node:child_process';
import { appendFileSync, existsSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { parsePublicationPath, parseReviewImpact, parseReviewRounds } from '../../src/model/full';
import type { ViewNode } from '../../src/model/views';
import type { Project } from '../../src/project';

const profile = process.env.BIO_STEWARD_TEST_EXAMPLE;

function steward(project: Project, argv: string[], exit = 0): string {
  assert.ok(project.cliPath);
  const result = spawnSync(project.cliPath, [...argv, '--repo', project.root], {
    cwd: project.root, encoding: 'utf8', env: { ...process.env, STEWARD_NO_REGISTRY: '1' },
  });
  assert.equal(result.status, exit, result.stderr || argv.join(' '));
  return result.stdout;
}

function open(node: ViewNode): Thenable<vscode.Uri | undefined> {
  return vscode.commands.executeCommand('bioSteward.row.open', node);
}

describe('publication panels (W02)', () => {
  let api: TestApi;

  before(async function () {
    if (profile !== 'geo' && profile !== 'multi') this.skip();
    this.timeout(60000);
    const activated = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(activated);
    api = activated;
    const deadline = Date.now() + 30000;
    while (!api.projects.length || api.projects.some(({ state }) => state.publicationPath?.kind !== 'ready' || state.reviews?.kind !== 'ready')) {
      if (Date.now() >= deadline) throw new Error('Publication panels did not load from the CLI.');
      await new Promise((done) => setTimeout(done, 50));
    }
  });

  afterEach(async () => {
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
  });

  // Later suites in this window expect the first project to be the active one, as at start.
  after(async () => {
    if (!api || api.projects.length < 2 || api.project === api.projects[0]) return;
    await vscode.window.showTextDocument(vscode.Uri.file(join(api.projects[0].root, 'steward.toml')));
    const deadline = Date.now() + 10000;
    while (api.project !== api.projects[0] && Date.now() < deadline) await new Promise((done) => setTimeout(done, 50));
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
  });

  it('refreshes Path, groups projects, and opens a stage and its supporting record', async () => {
    await vscode.commands.executeCommand('bioSteward.path.refresh');
    if (profile === 'multi') {
      for (const tree of [api.path.tree, api.reviews.tree]) {
        assert.deepEqual(new Set(tree.nodes.map(({ root }) => root)), new Set(api.projects.map(({ root }) => root)));
        assert.ok(tree.nodes.every(({ kind }) => kind === 'publication-project'));
      }
    }
    for (const project of api.projects) {
      const doc = parsePublicationPath(steward(project, ['path', '--format', 'json']));
      assert.ok(doc);
      assert.deepEqual(project.state.publicationPath, { kind: 'ready', doc });
      const stages = () => {
        const { nodes } = api.path.tree;
        return profile === 'multi' ? nodes.find(({ root }) => root === project.root)?.children : nodes;
      };
      const manuscriptStage = () => stages()?.find(({ label }) => label === 'Manuscript');
      const supportingRecord = () => manuscriptStage()?.children?.find(({ kind }) => kind === 'publication-file');
      assert.deepEqual(stages()?.map(({ label, description }) => [label, description]),
        doc.stages.map(({ label, state }) => [label, state]));
      const manuscript = manuscriptStage();
      const record = supportingRecord();
      if (profile === 'multi' && !record) continue;
      assert.ok(manuscript && record?.path);
      const detail = await open(manuscript);
      assert.ok(detail);
      assert.match((await vscode.workspace.openTextDocument(detail)).getText(), /steward path --format json/);
      const current = supportingRecord();
      assert.ok(current);
      const file = await open(current);
      assert.equal(file?.fsPath, join(project.root, record.path));
    }
  });

  it('keeps exit-1 review and impact data and previews the CLI response letter', async function () {
    if (profile !== 'geo') this.skip();
    this.timeout(60000);
    const { project } = api;
    const original = 'paper/main.md';
    const manuscript = join(project.root, original);
    const before = readFileSync(manuscript);
    const manifest = 'review-test-submitted.json';
    const reviewsDir = join(project.root, 'development', 'reviews');
    const hadReviews = existsSync(reviewsDir);
    try {
      writeFileSync(join(project.root, manifest), steward(project, ['paper', 'manifest']));
      for (const [round, received] of [['round-2', '2026-11-02'], ['round-1', '2026-11-01']]) {
        steward(project, ['review', 'new', round, '--manifest', manifest, '--received', received]);
        steward(project, ['review', 'new', round, 'R1.1', '--text', 'Please clarify the scope.']);
      }
      const commentPath = join(project.root, 'development/reviews/round-2/comments/R1.1.toml');
      const response = 'The manuscript now states the scope.';
      const comment = readFileSync(commentPath, 'utf8').replace('disposition = ""', 'disposition = "partly"')
        .replace('response = """\n"""', `response = "${response}"`);
      writeFileSync(commentPath, comment);
      appendFileSync(manuscript, '\nScope statement added after submission.\n');

      await vscode.commands.executeCommand('bioSteward.reviews.refresh');
      const reviews = parseReviewRounds(steward(project, ['review', 'status', '--format', 'json'], 1));
      const impact = parseReviewImpact(steward(project, ['review', 'impact', 'round-2', '--format', 'json'], 1));
      assert.ok(reviews && impact?.changes.some((change) => change.path === original && change.unexplained));
      assert.deepEqual(project.state.reviews, { kind: 'ready', doc: reviews });
      assert.deepEqual(project.state.reviewImpacts?.get('round-2'), { kind: 'ready', doc: impact });

      const { nodes } = api.reviews.tree;
      assert.deepEqual(nodes.map(({ code }) => code), ['round-2', 'round-1']);
      assert.match(nodes[1].description ?? '', /Not eligible/);
      const commentRow = nodes[0].children?.find(({ kind }) => kind === 'review-comment');
      assert.ok(commentRow);
      assert.equal(commentRow.description, 'partly');
      const commentUri = await open(commentRow);
      assert.ok(commentUri);
      assert.ok((await vscode.workspace.openTextDocument(commentUri)).getText().includes(response));
      const changes = nodes[0].children?.find(({ kind }) => kind === 'review-impact')?.children;
      assert.ok(changes?.some(({ label, description }) => label.includes(original) && description?.includes('Unexplained')));

      const command = 'bioSteward.row.buildReviewLetter';
      assert.equal(await vscode.commands.executeCommand(command, { ...nodes[0] }), undefined);
      const uri = await vscode.commands.executeCommand<vscode.Uri>(command, api.reviews.tree.nodes[0]);
      assert.equal(uri.scheme, 'bio-steward-details');
      const preview = (await vscode.workspace.openTextDocument(uri)).getText();
      const stdout = steward(project, ['review', 'letter', 'round-2']);
      assert.equal(preview, `# Response letter\n\n${stdout.split('\n').map((line) => `    ${line}`).join('\n')}\n`);
      assert.ok(project.recentRuns.some(({ args }) => args === 'review letter round-2'));
      assert.equal(readFileSync(commentPath, 'utf8'), comment);
    } finally {
      writeFileSync(manuscript, before);
      rmSync(join(project.root, manifest), { force: true });
      for (const round of ['round-2', 'round-1']) {
        rmSync(join(reviewsDir, round), { recursive: true, force: true });
      }
      if (!hadReviews) rmSync(reviewsDir, { recursive: true, force: true });
      // Later suites run checks in this workspace: let the watcher deliver this test's events first, so none lands
      // during their runs and turns a fresh verdict "unknown".
      // The event list is bounded, so compare its length and its last entry.
      let seen: unknown;
      for (let quiet = 0; quiet < 3;) {
        const events = project.recentWatchEvents;
        const now = `${events.length}:${JSON.stringify(events.at(-1))}`;
        quiet = now === seen ? quiet + 1 : 0;
        seen = now;
        await new Promise((done) => setTimeout(done, 500));
      }
    }
  });
});
