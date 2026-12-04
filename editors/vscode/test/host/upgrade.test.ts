// Host suite for E03 Upgrade CLI (RELEASE_vscode_0.3.0_SPEC E03; design v0.9 §5) on the `cockpit` workspace:
// - detects an available upgrade from `steward upgrade --check --format json` and shows Upgrade CLI in Overview;
// - declining the modal opens no terminal;
// - accepting the modal opens a visible terminal running `steward upgrade --repo ROOT --to VERSION` with strictEnv
//   and without any skip-prompt flag;
// - when the terminal closes, the extension detects the new CLI version and runs its contract check.
import { strict as assert } from 'node:assert';
import { chmodSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import type { UpgradeDialogDetails } from '../../src/model/upgrade';

// The upgrade simulated: from the pinned CLI (package.json) to the next minor version, then a broken one after it, so
// the CLI after the upgrade is newer than tested whatever the pin is.
const pinned: string = JSON.parse(readFileSync(join(__dirname, '..', '..', '..', 'package.json'), 'utf8')).bioSteward.testedWithCli;
const minorAfter = (version: string, step: number) => {
  const [major, minor] = version.split('.').map(Number);
  return `${major}.${minor + step}.0`;
};
const OLD = '0.27.0';
const BEFORE = pinned;
const AFTER = minorAfter(pinned, 1);
const BROKEN = minorAfter(pinned, 2);

const EXTENSION_ID = 'MuizZer07.bio-steward';
const example = process.env.BIO_STEWARD_TEST_EXAMPLE;
const SKIP_FLAG = ['-', '-', 'y', 'e', 's'].join('');
const fixtureReport = join(__dirname, '..', '..', '..', 'test', 'fixtures', 'reports', 'geo.json');

async function until(condition: () => boolean, what: string, ms = 30000): Promise<void> {
  const end = Date.now() + ms;
  while (!condition()) {
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await new Promise((done) => setTimeout(done, 50));
  }
}

function inertTerminal(calls: vscode.TerminalOptions[]) {
  return (options: vscode.TerminalOptions) => {
    calls.push(options);
    const write = new vscode.EventEmitter<string>();
    return vscode.window.createTerminal({
      name: options.name ?? 'inert-upgrade',
      pty: { onDidWrite: write.event, open: () => undefined, close: () => write.dispose() },
    });
  };
}

function writeStubCli(path: string, stateFile: string, reportFile: string): void {
  const script = `#!/usr/bin/env node
const fs = require('node:fs');
const state = JSON.parse(fs.readFileSync(${JSON.stringify(stateFile)}, 'utf8'));
const args = process.argv.slice(2);
if (args[0] === '--version') {
  console.log('steward ' + state.version);
  process.exit(0);
}
if (args[0] === 'interface') {
  if (state.brokenInterface) {
    console.log('{broken');
    process.exit(0);
  }
  console.log(JSON.stringify({
    schema: 'steward.interface/1',
    interface_version: 1,
    tool_version: state.version,
    commands: {
      check: { argv: ['--format', 'json'] },
      notifications: { argv: ['--format', 'json'] },
      'upgrade --check': { argv: ['--check', '--format', 'json'] },
    },
    exit_codes: {},
  }));
  process.exit(0);
}
if (args[0] === 'upgrade' && args.includes('--check')) {
  console.log(JSON.stringify({
    schema: 'steward.upgrade/0.1',
    installed_version: state.version,
    latest_version: state.upgradeAvailable ? state.latest : null,
    source: state.upgradeAvailable ? 'exchange' : null,
    install_method: 'uv-tool',
    channel: null,
    upgrade_available: Boolean(state.upgradeAvailable),
    command: state.upgradeAvailable ? ['uv', 'tool', 'install', '--upgrade', 'bio-steward==' + state.latest] : null,
    note: null,
  }));
  process.exit(0);
}
if (args[0] === 'notifications') {
  const items = state.upgradeAvailable ? [{
    id: 'upgrade:ZA-REL-001',
    kind: 'upgrade',
    time: '2026-11-27T10:00:00Z',
    source: 'exchange/inbox/ZA-REL-001.md',
    title: 'Bio-STEWARD ' + state.latest + ' is released, newer than this CLI (steward --version)',
    command: 'steward exchange status',
    urgent: false,
  }] : [];
  console.log(JSON.stringify({
    schema: 'steward.notifications/0.1',
    tool_version: state.version,
    now: '2026-11-27T12:00:00Z',
    days: 14,
    items,
    notes: [],
  }));
  process.exit(0);
}
if (args[0] === 'check') {
  const outIndex = args.indexOf('--output');
  if (outIndex >= 0 && args[outIndex + 1]) {
    const report = JSON.parse(fs.readFileSync(${JSON.stringify(reportFile)}, 'utf8'));
    report.envelope.tool_version = state.version;
    fs.writeFileSync(args[outIndex + 1], JSON.stringify(report));
  }
  process.exit(0);
}
if (args[0] === 'timeline') {
  console.log(JSON.stringify({ schema: 'steward.timeline/0.1', milestones: [],
    drift: { history: 'available', notes: [], date: [], scope: [], order: [], changes: [] } }));
  process.exit(0);
}
if (args[0] === 'audit' && args[1] === 'progress') {
  console.log(JSON.stringify({
    schema: 'steward.progress_audit/0.1',
    pending: { signatures_waiting: [], milestones: [], sprints: [] },
  }));
  process.exit(0);
}
if (args[0] === 'authorize' && args[1] === 'pending') {
  console.log(JSON.stringify({ schema: 'steward.authorize_pending/0.1', items: [], skipped: [], waiting: 0 }));
  process.exit(0);
}
process.exit(0);
`;
  writeFileSync(path, script);
  chmodSync(path, 0o700);
}

describe('Upgrade CLI from the extension (E03)', () => {
  let api: TestApi | undefined;

  before(async function () {
    if (example !== 'cockpit') this.skip();
    this.timeout(90000);
    api = await vscode.extensions.getExtension<TestApi | undefined>(EXTENSION_ID)?.activate();
    assert.ok(api);
    await until(() => api?.project.state.cli.kind === 'ready', 'initial CLI detection', 60000);
  });

  it('test_s111_e3_f44_opens_the_guided_update_picker_and_preserves_ready_cli_upgrade', async function () {
    this.timeout(90000);
    assert.ok(api);
    const config = vscode.workspace.getConfiguration('bioSteward');
    const originalCli = config.inspect<string>('cliPath')?.globalValue;
    const expectedOriginalCli = originalCli ? realpathSync(originalCli) : undefined;
    const scratch = realpathSync(mkdtempSync(join(tmpdir(), 'steward-upgrade-host-')));
    const stubCli = join(scratch, 'steward-stub');
    const stateFile = join(scratch, 'state.json');
    const reportCopy = join(scratch, 'geo.json');
    writeFileSync(reportCopy, readFileSync(fixtureReport, 'utf8'));
    writeFileSync(stateFile, JSON.stringify({ version: OLD }));
    writeStubCli(stubCli, stateFile, reportCopy);

    try {
      await api.notifications.readStore.clear();
      api.notifications.bell.resetToasts();
      const runsBefore = new Set(api.project.recentRuns); // the pinned CLI's earlier runs stay in the list
      await config.update('cliPath', stubCli, vscode.ConfigurationTarget.Global);
      const minimum = vscode.extensions.getExtension(EXTENSION_ID)?.packageJSON.bioSteward.minimumCli as string;
      const message = `Bio-STEWARD needs command-line tool version ${minimum} or newer`;
      await until(() => api!.project.state.cli.kind === 'too-old' && api!.approvals.view.html.includes(message),
        'shared upgrade state', 30000);
      for (const tree of [api.overview.tree, api.results.tree, api.tasks.tree, api.tokens.view.tree]) {
        assert.deepEqual(tree.nodes.map(({ label, description, command }) => [label, description, command]),
          [[message, 'Update', 'upgradeCli']]);
      }
      const start = api.today.tree.nodes.find((node) => node.label === 'Getting started');
      assert.equal(start?.children?.[0]?.command, 'upgradeCli');
      const pickerTitles: string[] = [];
      api.upgrade.setInstallerPicker(async (choices, options) => {
        assert.ok(choices.some(({ label }) => label === 'Update with pipx'));
        assert.ok(choices.some(({ label }) => label === 'Re-detect'));
        pickerTitles.push(options.title ?? '');
        return undefined;
      });
      try {
        const terminals = vscode.window.terminals.length;
        for (const [tree, row] of [[api.today.tree, start?.children?.[0]], [api.checks.tree, api.checks.tree.nodes[0]]] as const) {
          assert.ok(row);
          const click = tree.getTreeItem(row).command;
          assert.ok(click);
          await vscode.commands.executeCommand(click.command, ...click.arguments ?? []);
        }
        const updateLink = /href="command:(bioSteward\.upgradeCli)"/.exec(api.approvals.view.html);
        assert.ok(updateLink);
        await vscode.commands.executeCommand(updateLink[1]);
        assert.deepEqual(pickerTitles, Array(3).fill('Update the Bio-STEWARD command-line tool'));
        assert.equal(vscode.window.terminals.length, terminals);
      } finally {
        api.upgrade.setInstallerPicker();
      }
      assert.equal(api.project.recentRuns.some((run) => !runsBefore.has(run) && run.args.startsWith('interface')), false,
        'a CLI below the minimum is never asked for its interface');
      assert.match(api.approvals.view.html, /command:bioSteward.upgradeCli/);

      writeFileSync(stateFile, JSON.stringify({ version: BEFORE, upgradeAvailable: true, latest: AFTER }));
      await vscode.commands.executeCommand('bioSteward.redetect');
      await until(() => api!.project.state.cli.kind === 'ready'
        && api!.project.cliPath === stubCli
        && api!.project.state.upgrade?.kind === 'ready'
        && api!.project.state.upgrade.check.upgrade_available === true
        && api!.notifications.bell.view.unread === 1,
      'stub CLI detection, upgrade check and bell update', 30000);
      await vscode.commands.executeCommand('bioSteward.runCheck');
      await until(() => api!.overview.tree.nodes.some((n) => n.kind === 'upgrade'), 'Upgrade CLI row in Overview', 10000);

      // Overview shows Upgrade CLI and the bell shows the upgrade notification (without toasting).
      const upgradeRow = api.overview.tree.nodes.find((n) => n.kind === 'upgrade');
      assert.ok(upgradeRow, 'Upgrade CLI row shown in Overview');
      assert.equal(upgradeRow.label, 'Update command-line tool');
      assert.equal(upgradeRow.description, `${BEFORE} → ${AFTER}`);
      assert.equal(api.notifications.bell.view.unread, 1);
      // The upgrade notice itself never toasts. (Another project's urgent item, such as an approval read late after the
      // reset above, may toast; that is the bell working, not this notice.)
      assert.deepEqual(api.notifications.bell.shownToasts.filter((toast) => toast.kind === 'upgrade'), [],
        'upgrade notification never triggers an urgent toast');

      // Declining the modal runs nothing and opens no terminal.
      const declinedCalls: vscode.TerminalOptions[] = [];
      let seenDetails: UpgradeDialogDetails | undefined;
      const declined = await api.upgrade.run(api.project.root, {
        confirm: async (details) => {
          seenDetails = details;
          return false;
        },
        openTerminal: inertTerminal(declinedCalls),
      });
      assert.equal(declined, undefined);
      assert.equal(declinedCalls.length, 0);
      assert.ok(seenDetails);
      assert.equal(seenDetails.installed, BEFORE);
      assert.equal(seenDetails.target, AFTER);
      assert.ok(seenDetails.cliLine.includes(`--to ${AFTER}`));

      // Accepting the modal opens a visible terminal with exact args, strictEnv, and no skip flag.
      const acceptedCalls: vscode.TerminalOptions[] = [];
      const outcome = await api.upgrade.run(api.project.root, {
        confirm: async () => true,
        openTerminal: inertTerminal(acceptedCalls),
      });
      assert.ok(outcome);
      assert.equal(acceptedCalls.length, 1);
      const [termOpts] = acceptedCalls;
      assert.equal(termOpts.shellPath, stubCli);
      assert.deepEqual(termOpts.shellArgs, ['upgrade', '--repo', api.project.root, '--to', AFTER]);
      assert.equal(termOpts.strictEnv, true);
      assert.equal((termOpts.shellArgs as string[]).includes(SKIP_FLAG), false);

      // Simulate the upgrade succeeding: stub now reports AFTER and no further upgrade.
      writeFileSync(stateFile, JSON.stringify({ version: AFTER, upgradeAvailable: false, latest: null }));

      // Closing the terminal triggers re-detection and the post-upgrade contract check.
      outcome.terminal.dispose();
      await until(() => api!.upgrade.lastContractCheck?.afterVersion === AFTER,
        'post-upgrade detection and contract check', 30000);
      const check = api.upgrade.lastContractCheck!;
      assert.equal(check.ok, true);
      assert.equal(check.beforeVersion, BEFORE);
      assert.equal(check.afterVersion, AFTER);
      assert.equal(check.upgraded, true);
      assert.equal(check.newerThanTested, true);
      assert.ok(check.checks.some((c) => c.name === 'interface' && c.ok));
      assert.ok(check.checks.some((c) => c.name === 'notifications' && c.ok));
      assert.ok(check.checks.some((c) => c.name === 'upgrade-check' && c.ok));
      assert.ok(check.checks.some((c) => c.name === 'report-schema' && c.ok));
      assert.equal(api.project.cliVersion, AFTER);
      assert.equal(api.overview.tree.nodes.some((n) => n.kind === 'upgrade'), false, 'Upgrade CLI row gone once upgraded');

      // A broken CLI after upgrade fails the contract check cleanly.
      writeFileSync(stateFile, JSON.stringify({ version: BROKEN, brokenInterface: true }));
      const failed = await api.upgrade.contractCheck(api.project, AFTER);
      assert.equal(failed.ok, false);
      assert.equal(failed.afterVersion, undefined);
      assert.ok(failed.checks.some((c) => c.name === 'cli-detect' && !c.ok));
    } finally {
      await config.update('cliPath', originalCli, vscode.ConfigurationTarget.Global);
      await until(() => api!.project.state.cli.kind === 'ready' && api!.project.cliPath === expectedOriginalCli,
        'restored pinned CLI', 30000);
      rmSync(scratch, { recursive: true, force: true });
    }
  });
});
