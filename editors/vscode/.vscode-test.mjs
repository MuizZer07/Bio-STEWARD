// Host-test configuration for @vscode/test-cli (`npm run test:host`).
//
// Feasibility finding F2:
// - the test host fails with `listen EINVAL` when its user-data folder path is longer than about 103 characters,
//   which a sprint worktree easily is, so every run gets a short temporary `--user-data-dir`;
// - VS Code (about 370 MB) is downloaded once into a folder shared by all worktrees, not once per worktree.
//   Set BIOSTEWARD_VSCODE_TEST_CACHE to choose that folder.
//
// The example workspaces come from the fixture generator and the pinned CLI (G2).
// Without .cli/, the suites that do not require the pinned CLI still run.
import { spawnSync } from 'node:child_process';
import { cpSync, existsSync, lstatSync, mkdirSync, mkdtempSync, realpathSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { homedir, platform, tmpdir } from 'node:os';
import { basename, delimiter, join, resolve } from 'node:path';
import { defineConfig } from '@vscode/test-cli';
import { downloadAndUnzipVSCode } from '@vscode/test-electron';
import { buildSprintWorkspace } from './scripts/sprint-workspace.mjs';
import { screenRefusal } from './scripts/screen-guard.mjs';

// Before anything is prepared or downloaded: no window opens on a developer's Mac, whichever command was used.
const refusal = screenRefusal();
if (refusal) {
  console.error(refusal);
  process.exit(2);
}

// The VS Code release the host tests run in (stable on 2026-11-26, as in the feasibility record).
const VSCODE_VERSION = '1.148.0';

const cachePath = process.env.BIOSTEWARD_VSCODE_TEST_CACHE || join(homedir(), '.cache', 'bio-steward-vscode-test');
const shortTmp = platform() === 'win32' ? tmpdir() : '/tmp';
const scratch = mkdtempSync(join(shortTmp, 'bsvw-'));
process.on('exit', () => rmSync(scratch, { recursive: true, force: true }));

const windows = platform() === 'win32';
const candidateRepo = process.env.BIO_STEWARD_TEST_CANDIDATE_REPO;
const candidateCli = process.env.BIO_STEWARD_TEST_CLI;
if (Boolean(candidateRepo) !== Boolean(candidateCli)) throw new Error('Set both candidate repo and CLI for host tests');
const steward = candidateCli || resolve('.cli', windows ? 'Scripts' : 'bin', windows ? 'steward.exe' : 'steward');
const cli = existsSync(steward) ? steward : '';
const examples = cli ? ['geo', 'toy', 'fresh', 'multi', 'init', 'offline-geo', 'offline-toy', 'cockpit', 'multi-cockpit', 'geo-records', 'geo-agents', 'audit'] : ['empty'];
if (cli) {
  const candidate = candidateRepo ? ['--candidate-repo', candidateRepo, '--candidate-cli', steward] : [];
  const made = spawnSync(process.execPath, ['scripts/fixtures.mjs', '--workspaces', scratch, ...candidate], { stdio: 'inherit' });
  if (made.status !== 0) throw new Error(`could not prepare the CLI fixture workspaces (${made.status})`);
  // T12 (T11-07): a clean copy of the GEO example for the freshness watcher and on-save tests only, so no other
  // test's late file events reach the project they measure.
  cpSync(join(scratch, 'geo'), join(scratch, 'fresh'), { recursive: true });
  // S2 (T06): a multi-root workspace with copies of both examples, so its runs never touch the other suites' folders.
  const multi = join(scratch, 'multi');
  mkdirSync(multi);
  for (const name of ['geo', 'toy']) cpSync(join(scratch, name), join(multi, name), { recursive: true });
  writeFileSync(join(multi, 'multi.code-workspace'), JSON.stringify({ folders: [{ path: 'geo' }, { path: 'toy' }] }, null, 2));
  // U02: Today and Where am I? on the U01 cockpit workspace (its peer stays beside it, as its [exchange] names
  // it), and three projects in one window: geo (nothing pending), geo-cockpit-peer and geo-cockpit, in that order.
  cpSync(join(scratch, 'geo-cockpit'), join(scratch, 'cockpit', 'geo-cockpit'), { recursive: true });
  cpSync(join(scratch, 'geo-cockpit-peer'), join(scratch, 'cockpit', 'geo-cockpit-peer'), { recursive: true });
  const multiCockpit = join(scratch, 'multi-cockpit');
  for (const name of ['geo', 'geo-cockpit-peer', 'geo-cockpit']) cpSync(join(scratch, name), join(multiCockpit, name), { recursive: true });
  writeFileSync(join(multiCockpit, 'multi.code-workspace'), JSON.stringify({
    folders: [{ path: 'geo' }, { path: 'geo-cockpit-peer' }, { path: 'geo-cockpit' }] }, null, 2));
  // The resource audit (1.0.x): the same three projects in a window of their own, with no other test before it.
  cpSync(multiCockpit, join(scratch, 'audit'), { recursive: true });
  // S1 E3 (1.1.1): the human-row destination tests run real checks, so they get copies of their own (rows = geo,
  // rows-multi = multi, rows-cockpit = cockpit) and run alone there, never leaving a report in another suite's folder.
  cpSync(join(scratch, 'geo'), join(scratch, 'rows'), { recursive: true });
  cpSync(multi, join(scratch, 'rows-multi'), { recursive: true });
  cpSync(join(scratch, 'cockpit'), join(scratch, 'rows-cockpit'), { recursive: true });
  examples.push('rows', 'rows-multi', 'rows-cockpit');
  cpSync(join(scratch, 'cockpit'), join(scratch, 'walk-cockpit'), { recursive: true });
  examples.push('walk-cockpit');
  cpSync(join(scratch, 'toy'), join(scratch, 'rows-publication'), { recursive: true });
  cpSync(join(scratch, 'geo-agents'), join(scratch, 'rows-metering'), { recursive: true });
  examples.push('rows-publication', 'rows-metering');
  mkdirSync(join(scratch, 'init'));
  for (const name of ['geo', 'toy']) {
    const offline = join(scratch, `offline-${name}`);
    cpSync(join(scratch, name), offline, { recursive: true });
    // Restore this config in the test, after the network guard is installed and before activation.
    renameSync(join(offline, 'steward.toml'), join(offline, 'fixture.toml'));
  }
} else {
  mkdirSync(join(scratch, 'empty'));
  console.log('test:host: no .cli/bin/steward (run `npm run cli:install`); the tests that need the CLI are pending');
}
// S9 (T13): the live sprint view needs git, not the CLI, so its workspace is made in both cases.
if (spawnSync('git', ['--version']).status === 0) {
  buildSprintWorkspace(join(scratch, 'sprint'));
  examples.push('sprint');
  if (cli) {
    const project = join(scratch, 'walk-sprint');
    const geo = join(scratch, 'geo');
    cpSync(geo, project, { recursive: true, filter: (path) => path !== join(geo, '.git') });
    buildSprintWorkspace(project);
    cpSync(join(geo, 'steward.toml'), join(project, 'steward.toml'));
    examples.push('walk-sprint');
  }
} else {
  console.log('test:host: no git on PATH; the live sprint view tests are not run');
}
const realProjects = process.env.BIOSTEWARD_WALK_PROJECTS?.split(delimiter).filter(Boolean) ?? [];
if (realProjects.length) {
  if (!cli) throw new Error('BIOSTEWARD_WALK_PROJECTS requires npm run cli:install');
  const dir = join(scratch, 'walk-real');
  mkdirSync(dir);
  const folders = realProjects.map((path, i) => {
    const source = realpathSync(resolve(path));
    if (!existsSync(join(source, 'steward.toml'))) throw new Error(`No steward.toml in ${source}`);
    const name = `project-${i + 1}`;
    cpSync(source, join(dir, name), {
      recursive: true,
      filter: (entry) => {
        const stat = lstatSync(entry);
        // A linked file or a worktree's .git pointer can lead back to the original checkout.
        return !stat.isSymbolicLink() && (basename(entry) !== '.git' || stat.isDirectory())
          && (stat.isFile() || stat.isDirectory());
      },
    });
    return { path: name };
  });
  writeFileSync(join(dir, 'multi.code-workspace'), JSON.stringify({ folders }));
  examples.push('walk-real');
}
const restricted = join(scratch, 'restricted');
mkdirSync(restricted);
writeFileSync(join(restricted, 'steward.toml'), '');
const spy = join(scratch, 'steward-spy');
const calls = join(scratch, 'steward-calls');
writeFileSync(spy, '#!/bin/sh\nprintf "%s\\n" "$*" >> "$BIO_STEWARD_TEST_CLI_CALLS"\n', { mode: 0o700 });
examples.push('restricted');
// The walks click every row, "Use this folder" included, which would point the token settings at the real agent log
// folders of this machine (~/.codex/sessions is shared by every project). Their profiles start with all three settings
// on an empty log of their own instead, so no host test reads a real ~/.claude, ~/.codex or ~/.gemini log.
// test/host/tasksTokens.test.ts keeps covering "Use this folder" with empty settings.
const walkLogs = join(scratch, 'walk-logs');
mkdirSync(walkLogs);
writeFileSync(join(walkLogs, 'empty.jsonl'), '');
const walkLogSettings = { 'bioSteward.tokens.claudeLogs': [walkLogs], 'bioSteward.tokens.codexLogs': [walkLogs],
  'bioSteward.tokens.geminiLogs': [walkLogs] };
const vscodeExecutable = await downloadAndUnzipVSCode({ version: VSCODE_VERSION, cachePath });
// @vscode/test-electron adds --disable-workspace-trust to every launch. Drop it for this profile only.
const trustLauncher = join(scratch, 'vscode-with-trust');
writeFileSync(trustLauncher, `#!/bin/bash
args=()
for arg in "$@"; do
  if [[ "$arg" != --disable-workspace-trust ]]; then args+=("$arg"); fi
done
exec "$BIO_STEWARD_TEST_VSCODE" "\${args[@]}"
`, { mode: 0o700 });
export default defineConfig(examples.map((example) => {
  const userDataDir = mkdtempSync(join(shortTmp, 'bsvt-'));
  process.on('exit', () => rmSync(userDataDir, { recursive: true, force: true }));
  mkdirSync(join(userDataDir, 'User'), { recursive: true });
  const isRestricted = example === 'restricted';
  const offline = example.startsWith('offline-');
  const hardening = isRestricted || offline;
  let workspaceFolder = ['multi', 'multi-cockpit', 'audit', 'rows-multi', 'walk-real'].includes(example) ? join(scratch, example, 'multi.code-workspace')
    : ['cockpit', 'rows-cockpit', 'walk-cockpit'].includes(example) ? join(scratch, example, 'geo-cockpit') : join(scratch, example);
  if (offline) {
    // Workspace settings must never override the machine's executable, even in trusted workspaces.
    workspaceFolder = join(scratch, `${example}.code-workspace`);
    writeFileSync(workspaceFolder, JSON.stringify({
      folders: [{ path: example }],
      settings: { 'bioSteward.cliPath': spy },
    }));
  }
  writeFileSync(join(userDataDir, 'User', 'settings.json'), JSON.stringify({
    'security.workspace.trust.enabled': isRestricted,
    'security.workspace.trust.startupPrompt': 'never',
    'security.workspace.trust.banner': 'always',
    'bioSteward.cliPath': isRestricted ? spy : cli,
    'bioSteward.registry': 'disable',
    ...(example.startsWith('walk-') ? { 'bioSteward.notifications.toasts': false, ...walkLogSettings } : {}),
  }, null, 2));
  return {
    label: hardening ? example : `trusted-${example}`,
    // B01: the Agents group's workspace (committed handoffs, a recorded sprint, an agent log in [tokens]).
    files: hardening ? 'out/test/host/hardening.test.js' : example === 'geo-records'
      ? 'out/test/host/records.test.js' : example === 'geo-agents' ? ['out/test/host/agentWorkspace.test.js', 'out/test/host/s3e2.test.js']
        : example === 'audit' ? 'out/test/host/resourceAudit.test.js'
        : example === 'rows-publication' || example === 'rows-metering' ? 'out/test/host/humanRowsE4.test.js'
        : example.startsWith('walk-') ? 'out/test/host/walkRows.test.js'
        : example.startsWith('rows') ? 'out/test/host/humanRows.test.js'
        : 'out/test/host/**/*.test.js',
    version: VSCODE_VERSION,
    useInstallation: { fromPath: isRestricted ? trustLauncher : vscodeExecutable },
    workspaceFolder,
    launchArgs: ['--user-data-dir', userDataDir, '--disable-extensions'],
    env: { BIO_STEWARD_TEST_EXAMPLE: example, BIO_STEWARD_TEST_CLI_CALLS: `${calls}-${example}`,
      BIO_STEWARD_TEST_VSCODE: vscodeExecutable },
    mocha: { ui: 'bdd', timeout: 20000 },
  };
}));
