import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { readFileSync, realpathSync, unlinkSync } from 'node:fs';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { ValidationDraft } from '../../src/cli/commands';
import type { TestApi } from '../../src/extension';
import { parseValidations } from '../../src/model/full';

const profile = process.env.BIO_STEWARD_TEST_EXAMPLE;
const draft = {
  claim: 'The export contains one row per sample',
  location: { kind: 'value', ref: 'sample_count' },
  study: 'STUDY-001', kind: 'replication', by: 'Fixture author',
} satisfies ValidationDraft;

describe('Validation panel (W03)', () => {
  let api: TestApi;

  before(async function () {
    if (profile !== 'cockpit' && profile !== 'multi-cockpit') this.skip();
    this.timeout(60000);
    const activated = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(activated);
    api = activated;
    const deadline = Date.now() + 30000;
    while (!api.projects.length || api.projects.some((p) => p.state.validations?.kind !== 'ready')) {
      if (Date.now() >= deadline) throw new Error('Validation did not load during activation');
      await new Promise((done) => setTimeout(done, 50));
    }
  });

  function run(root: string, action: string, ...args: string[]) {
    const cli = api.projects.find((project) => project.root === root)?.cliPath;
    assert.ok(cli);
    return execFileSync(cli, ['validation', action, '--repo', root, ...args], {
      encoding: 'utf8', env: { ...process.env, STEWARD_NO_REGISTRY: '1' },
    });
  }

  it('groups each project and reads its CLI data on refresh', async () => {
    await vscode.commands.executeCommand('bioSteward.validation.refresh');
    const { nodes } = api.validation.view.tree;
    if (profile === 'multi-cockpit') {
      assert.deepEqual(new Set(nodes.map((node) => node.root)), new Set(api.projects.map((p) => p.root)));
      assert.ok(nodes.every((node) => node.kind === 'validation-project'));
    }
    for (const project of api.projects) {
      const doc = parseValidations(run(project.root, 'list', '--format', 'json'));
      assert.ok(doc);
      assert.deepEqual(project.state.validations, { kind: 'ready', doc });
    }
  });

  it('shows the newest outcomes first, marks contradictions and opens each CLI-reported file', async function () {
    if (profile !== 'cockpit') this.skip();
    const { root } = api.project;
    const seeded: string[] = [];
    try {
      for (const [id, outcome, extra] of [
        ['VAL-009', 'planned', []],
        ['VAL-010', 'contradicts', ['--supersedes', 'VAL-009', '--evidence-file', 'steward.toml']],
      ] as const) {
        const stdout = run(root, 'new', '--id', id, '--dated', '2020-01-01', '--outcome', outcome, '--claim', draft.claim,
          '--value', draft.location.ref, '--study', draft.study, '--kind', draft.kind, '--by', draft.by, ...extra);
        const path = /^(.+\.toml): created;/.exec(stdout)?.[1];
        assert.ok(path);
        seeded.push(path);
      }
      await vscode.commands.executeCommand('bioSteward.validation.refresh');
      const { tree } = api.validation.view;
      const doc = parseValidations(run(root, 'list', '--format', 'json'));
      assert.deepEqual(doc?.records.map((record) => record.id), ['VAL-010', 'VAL-009']);
      assert.deepEqual(tree.nodes.map((row) => [row.label, row.description, row.path]), [
        [draft.claim, 'Contradicts claim · current · 2020-01-01 · VAL-010', seeded[1]],
        [draft.claim, 'planned · superseded · 2020-01-01 · VAL-009', seeded[0]],
      ]);
      for (const path of [...seeded].reverse()) {
        const row = tree.nodes.find((node) => node.path === path);
        assert.ok(row);
        const command = tree.getTreeItem(row).command;
        assert.ok(command);
        const uri = await vscode.commands.executeCommand<vscode.Uri>(command.command, ...command.arguments ?? []);
        assert.equal(uri.fsPath, join(root, path));
        assert.equal(vscode.window.activeTextEditor?.document.uri.fsPath, uri.fsPath);
        assert.equal(await vscode.commands.executeCommand(command.command, { ...row }), undefined);
      }
    } finally {
      await vscode.commands.executeCommand('workbench.action.closeAllEditors');
      for (const path of seeded) unlinkSync(join(root, path));
      await vscode.commands.executeCommand('bioSteward.validation.refresh');
    }
  });

  it('passes the exact write to confirmation, creates nothing on cancellation, and opens the planned record on approval', async function () {
    if (profile !== 'cockpit') this.skip();
    const { root, cliPath } = api.project;
    const before = run(root, 'list', '--format', 'json');
    let confirmed = false;
    const inspect = (cli: string, args: readonly string[]) => {
      confirmed = true;
      assert.equal(cli, cliPath);
      assert.deepEqual(args, ['validation', 'new', '--repo', realpathSync(root), '--claim', draft.claim,
        '--value', draft.location.ref, '--study', draft.study, '--kind', draft.kind, '--by', draft.by]);
      assert.equal(run(root, 'list', '--format', 'json'), before);
    };
    assert.equal(await api.validation.create(root, draft, async (...args) => { inspect(...args); return false; }), undefined);
    assert.ok(confirmed);
    assert.equal(run(root, 'list', '--format', 'json'), before);
    const opened = await api.validation.create(root, draft, async (...args) => { inspect(...args); return true; });
    assert.ok(opened);
    try {
      assert.equal(vscode.window.activeTextEditor?.document.uri.fsPath, opened.fsPath);
      assert.match(readFileSync(opened.fsPath, 'utf8'), /^outcome = "planned"$/m);
      assert.match(api.validation.view.tree.nodes[0].description ?? '', /^planned · current/);
      const record = parseValidations(run(root, 'list', '--format', 'json'))?.records[0];
      assert.ok(record);
      assert.equal(opened.fsPath, join(root, record.path));
    } finally {
      await vscode.commands.executeCommand('workbench.action.closeAllEditors');
      unlinkSync(opened.fsPath);
      await vscode.commands.executeCommand('bioSteward.validation.refresh');
    }
  });
});
