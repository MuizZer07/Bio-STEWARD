import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { existsSync, lstatSync, mkdirSync, readdirSync, readFileSync, readlinkSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { rm, writeFile } from 'node:fs/promises';
import { join, relative } from 'node:path';
import * as vscode from 'vscode';
import { guidedInitCommands, type GuidedInitOptions } from '../../src/cli/commands';
import type { TestApi } from '../../src/extension';

const powered = process.env.BIO_STEWARD_TEST_EXAMPLE === 'init';
const env = { ...process.env, STEWARD_NO_REGISTRY: '1' };

async function until<T>(read: () => T | undefined | false, what: string | (() => string)): Promise<T> {
  const deadline = Date.now() + 20_000;
  for (;;) {
    const current = read();
    if (current) return current;
    if (Date.now() > deadline) throw new Error(`Timed out waiting for ${typeof what === 'function' ? what() : what}`);
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
}

function subsets<T>(values: readonly T[]): T[][] {
  return values.reduce<T[][]>((sets, value) => [...sets, ...sets.map((set) => [...set, value])], [[]]);
}

function snapshot(root: string, folder = root): Map<string, Buffer | string> {
  const entries = new Map<string, Buffer | string>();
  for (const entry of readdirSync(folder, { withFileTypes: true })) {
    if (folder === root && entry.name === '.git') continue;
    const path = join(folder, entry.name);
    const key = relative(root, path);
    if (entry.isSymbolicLink()) entries.set(key, readlinkSync(path));
    else if (entry.isDirectory()) {
      entries.set(key, 'directory');
      for (const [child, value] of snapshot(root, path)) entries.set(child, value);
    } else entries.set(key, readFileSync(path));
  }
  return entries;
}

describe('Guided init (S6)', function () {
  let api: TestApi;
  let root: string;
  // The sidebar's state is keyed by the workspace folder as VS Code names it (not resolved through symlinks: on macOS
  // the temporary folder is under /var, which is /private/var).
  let folderPath: string;
  let cli: string;

  before(async function () {
    if (!powered) this.skip();
    const extension = vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward');
    assert.ok(extension);
    api = await extension.activate();
    const folder = vscode.workspace.workspaceFolders?.[0];
    assert.ok(folder);
    folderPath = folder.uri.fsPath;
    root = realpathSync(folderPath);
    cli = vscode.workspace.getConfiguration('bioSteward').get<string>('cliPath') ?? '';
    // The CLI the tests run on: the manifest's testedWithCli (rule G2).
    const tested: string = extension.packageJSON.bioSteward.testedWithCli;
    assert.equal(execFileSync(cli, ['--version'], { encoding: 'utf8' }).trim(), `steward ${tested}`);
    for (let i = 0; api.project.state.cli.kind === 'detecting' && i < 100; i++) {
      await new Promise((done) => setTimeout(done, 50));
    }
    assert.equal(api.project.state.cli.kind, 'ready');
    console.log(`    Guided init uses steward ${tested}`);
  });

  after(() => api?.init.dispose());

  it('shows only Today before setup and opens the verdict from the first check row', async function () {
    this.timeout(90_000);
    await vscode.commands.executeCommand('bioSteward.today.focus');
    await until(() => api.today.tree.view?.visible, 'Today to open');
    assert.deepEqual(api.sidebar.get(folderPath), { project: false, work: false, pending: false, paper: false, talk: false });
    assert.equal(api.checks.view.visible, false);
    assert.equal(api.work.view.visible, false);
    assert.equal(api.approvalsVisible, false);
    assert.equal(api.publication.view.visible, false);
    assert.equal(api.statusBar.view, undefined);

    const setup = await until(() => api.today.tree.nodes[0]?.children?.find((row) => row.command === 'setupProject'),
      'the setup row');
    assert.equal(setup.label, 'Set up this project');
    const before = snapshot(root);
    const version = join(root, 'pyproject.toml');
    try {
      await api.init.preview(api.project, {}, true);
      assert.match(api.init.html ?? '', /Quick setup creates these files/);
      assert.match(api.init.html ?? '', /<li>steward\.toml<\/li>/);
      assert.doesNotMatch(api.init.html ?? '', /<pre>/);
      assert.deepEqual(snapshot(root), before);
      assert.equal(await api.init.apply(async () => true), true);
      assert.equal(api.project.state.full, undefined, 'Quick setup leaves the first check to the user');
      await vscode.commands.executeCommand('bioSteward.today.focus');
      const row = await until(() => api.sidebar.get(folderPath)?.project &&
        api.today.tree.nodes[0]?.children?.find(({ label }) => label === 'Run your first check'),
        () => `the first check row (sidebar ${JSON.stringify(api.sidebar.get(folderPath))}, Today ${JSON.stringify(api.today.tree.nodes.map((n) => n.label))}, cli ${api.project.state.cli.kind})`);
      assert.deepEqual(api.sidebar.get(folderPath), { project: true, work: false, pending: false, paper: false, talk: false });
      await vscode.commands.executeCommand('bioSteward.overview.focus');
      await until(() => api.checks.view.visible, 'Checks to open in the configured project');
      assert.equal(api.work.view.visible, false);
      assert.equal(api.approvalsVisible, false);
      assert.equal(api.publication.view.visible, false);
      assert.ok(!api.project.recentRuns.some(({ args }) => args.startsWith('authorize pending')),
        'an empty approval queue does not ask the CLI for approval status');
      assert.deepEqual(api.today.tree.nodes[0]?.children, [row]);
      assert.equal(api.checks.tree.nodes[0]?.label, 'No check yet');
      await vscode.commands.executeCommand('workbench.action.closeSidebar');
      await until(() => !api.checks.view.visible, 'the sidebar to close before opening the verdict');
      const currentRow = api.today.tree.nodes[0]?.children?.find(({ id }) => id === row.id);
      assert.ok(currentRow, 'Today still offers the first check');
      const action = api.today.tree.getTreeItem(currentRow).command;
      assert.ok(action, 'the first check row has a click action');
      await vscode.commands.executeCommand(action.command, ...action.arguments ?? []);
      await until(() => api.checks.view.visible, 'the first check to open Checks');
      assert.ok(api.project.state.full, 'the pinned CLI produced a full report');
      assert.match(api.checks.tree.nodes[0]?.label ?? '', /^(All \d+ checks that apply pass|All checks pass|\d+ problems?(?: blocks? this project)?)$/);
      await until(() => !api.today.tree.nodes[0]?.children?.some((node) => node.label === row.label), 'Today to update');
      const hasRelease = async (expected: boolean) => api.chooseTool(async (items) => {
        assert.equal(items.some(({ label }) => label === 'Prepare release'), expected);
        return undefined;
      });
      await hasRelease(false);
      await writeFile(version, '[project]\nversion = "1.0.0"\n', { flag: 'wx' });
      await hasRelease(true);
    } finally {
      const created = [...snapshot(root).keys()].filter((path) => !before.has(path)).reverse();
      for (const path of created) await rm(join(root, path), { force: true, recursive: true });
      api.init.dispose();
      await until(() => !api.sidebar.get(folderPath)?.project && !api.checks.view.visible, 'the unconfigured view to return');
    }
  });

  it('opens the setup walkthrough from the registered command', async () => {
    await vscode.commands.executeCommand('bioSteward.openInitWalkthrough');
    assert.ok(vscode.window.tabGroups.all.some((group) => group.tabs.some((tab) =>
      tab.label === 'Welcome' || tab.label.includes('Set up a Bio-STEWARD project'))));
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
  });

  it('maps every selectable goal, profile, ordered harness and kit combination to exact arguments (AC-2.1)', () => {
    const harnesses = [[], ['.agents/skills'], ['.claude/skills'],
      ['.agents/skills', '.claude/skills'], ['.claude/skills', '.agents/skills']];
    let tested = 0;
    for (const goals of subsets(['reanalysis', 'benchmark', 'paper', 'agents', 'licence'] as const)) {
      for (const profile of ['exploratory', 'confirmatory'] as const) {
        for (const skills of harnesses) {
          for (const kits of skills.length ? subsets(['core', 'paper', 'talk'] as const) : [[]]) {
            const expected = ['init', '--profile', profile,
              ...goals.flatMap((goal) => ['--for', goal]), ...skills.flatMap((skill) => ['--skills', skill])];
            if (kits.length) expected.push('--kits', kits.join(','));
            const { preview, apply } = guidedInitCommands({ goals, profile, skills, kits });
            assert.deepEqual(apply.args, expected);
            assert.equal(apply.confirmation, true);
            assert.deepEqual(preview.args, [...expected, '--dry-run']);
            assert.equal(preview.confirmation, false);
            tested++;
          }
        }
      }
    }
    assert.equal(tested, 2112);
    console.log(`    ${tested} option combinations checked`);
  });

  it('shows CLI updates to existing files and blocks applying that plan (AC-2.3)', async () => {
    const ignore = join(root, '.gitignore');
    const original = Buffer.from('custom-ignore\n');
    writeFileSync(ignore, original);
    try {
      await api.init.preview(api.project, { profile: 'exploratory' });
      assert.match(api.init.html ?? '', /would update\s+\.gitignore/);
      assert.doesNotMatch(api.init.html ?? '', /href="command:bioSteward\.applyInit"/);
      const applied = await api.init.apply(async () => assert.fail('a blocked plan cannot ask for confirmation'));
      assert.equal(applied, false);
      assert.deepEqual(readFileSync(ignore), original);
      assert.equal(existsSync(join(root, 'steward.toml')), false);
    } finally {
      rmSync(ignore);
    }
  });

  it('rechecks after confirmation if the plan changed while the preview was open', async () => {
    const ignore = join(root, '.gitignore');
    try {
      await api.init.preview(api.project, { profile: 'exploratory' });
      assert.match(api.init.html ?? '', /href="command:bioSteward\.applyInit"/);
      // D2: the confirmation-gated exception enables exactly this one command; no scripts, no local resources.
      assert.deepEqual(api.init.webviewOptions?.enableCommandUris, ['bioSteward.applyInit']);
      assert.equal(api.init.webviewOptions?.enableScripts, false);
      assert.deepEqual(api.init.webviewOptions?.localResourceRoots, []);
      const applied = await api.init.apply(async () => {
        writeFileSync(ignore, 'created after preview\n');
        return true;
      });
      assert.equal(applied, false);
      assert.equal(readFileSync(ignore, 'utf8'), 'created after preview\n');
      assert.equal(existsSync(join(root, 'steward.toml')), false);
    } finally {
      rmSync(ignore);
    }
  });

  it('shows the exact dry run, applies the shown plan byte-safely and opens the first verdict (AC-2.2–2.4)', async () => {
    execFileSync('git', ['init', '-q', root]);
    for (const folder of ['development', 'paper', '.claude/skills/using-steward', '.steward']) {
      mkdirSync(join(root, folder), { recursive: true });
    }
    writeFileSync(join(root, '.gitignore'), 'custom-ignore\n# >>> steward\n.steward/\n# <<< steward\n');
    writeFileSync(join(root, '.steward/report.json'), 'previous report\n');
    writeFileSync(join(root, 'AGENTS.md'), 'existing instructions <&>\n');
    writeFileSync(join(root, 'development/DECISIONS.md'), 'existing decisions\n');
    writeFileSync(join(root, 'paper/main.tex'), 'existing manuscript\n');
    writeFileSync(join(root, '.claude/skills/using-steward/SKILL.md'), 'existing skill\n');
    const before = snapshot(root);

    const options: GuidedInitOptions = {
      profile: 'confirmatory', goals: ['reanalysis', 'paper', 'agents'],
      skills: ['.claude/skills', '.agents/skills'], kits: ['core', 'paper', 'talk'],
    };
    const args = ['init', '--repo', root, '--profile', 'confirmatory', '--for', 'reanalysis', '--for', 'paper',
      '--for', 'agents', '--skills', join(root, '.claude/skills'), '--skills', join(root, '.agents/skills'),
      '--kits', 'core,paper,talk'];
    const stdout = execFileSync(cli, [...args, '--dry-run'], { encoding: 'utf8', env });
    await api.init.preview(api.project, options);
    const preview = api.init.html ?? '';
    const shown = preview.match(/<pre><span>([\s\S]*)<\/span><\/pre>/)?.[1];
    assert.equal(shown?.replaceAll('&quot;', '"').replaceAll('&gt;', '>').replaceAll('&lt;', '<').replaceAll('&amp;', '&'), stdout);
    assert.deepEqual(snapshot(root), before);
    assert.equal(await api.init.apply(async () => false), false);
    assert.deepEqual(snapshot(root), before, 'dismissing confirmation writes nothing');

    const applied = await api.init.apply(async (program, argv) => {
      assert.equal(program, cli);
      assert.deepEqual(argv, args);
      return true;
    });
    assert.equal(applied, true);
    const after = snapshot(root);
    for (const [file, bytes] of before) assert.deepEqual(after.get(file), bytes, file);
    const planned = stdout.split('\n').filter((line) => line.startsWith('would create   '))
      .map((line) => line.split(/\s+/)[2].replace(/\/$/, ''));
    for (const path of planned) assert.ok(lstatSync(join(root, path)), path);
    for (const path of after.keys()) {
      if (!before.has(path)) assert.ok(planned.some((entry) => path === entry || path.startsWith(entry + '/') || entry.startsWith(path + '/')), path);
    }
    assert.ok(lstatSync(join(root, '.agents/skills')).isSymbolicLink());
    assert.equal(realpathSync(join(root, '.agents/skills')), join(root, '.claude/skills'));
    assert.equal(api.project.state.run, 'completed');
    assert.ok(api.project.state.full?.report);
    assert.ok(api.overview.tree.nodes.some((node) => node.id === 'full/gate:default'));
    assert.equal(api.project.lastReportLocation?.where, 'extension');
  });
});
