import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { Socket as DatagramSocket } from 'node:dgram';
import { existsSync, readFileSync, renameSync, unlinkSync } from 'node:fs';
import { Socket } from 'node:net';
import { join } from 'node:path';
import { performance } from 'node:perf_hooks';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { pageLinks } from '../../src/model/approvals';
import type { Report } from '../../src/model/report';

const example = process.env.BIO_STEWARD_TEST_EXAMPLE;
const extension = () => {
  const ext = vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward');
  assert.ok(ext);
  return ext;
};

if (example === 'restricted') {
  describe('Restricted Mode (T09)', () => {
    it('test_AH25_shows_workspace_trust_action_and_never_invokes_steward', async () => {
      assert.equal(vscode.workspace.isTrusted, false);
      const calls = process.env.BIO_STEWARD_TEST_CLI_CALLS;
      const spy = vscode.workspace.getConfiguration('bioSteward').inspect<string>('cliPath')?.globalValue;
      assert.ok(calls && spy);
      const api = await extension().activate();
      assert.equal(api.project.state.trusted, false);
      assert.match(api.statusBar.view?.accessibility ?? '', /^Bio-STEWARD: check unavailable,/);
      assert.ok(api.statusBar.view?.tooltip.includes(api.project.name));
      assert.deepEqual(api.overview.tree.nodes, []);
      assert.deepEqual(api.results.tree.nodes, []);
      const { commands, viewsWelcome } = extension().packageJSON.contributes as {
        commands: { command: string; enablement?: string }[];
        viewsWelcome: { view: string; when: string; contents: string }[];
      };
      for (const view of ['bioSteward.overview']) {
        const welcome = viewsWelcome.find((item) => item.view === view && item.when === "bioSteward.empty == 'untrusted'");
        assert.match(welcome?.contents ?? '', /\[Manage Workspace Trust\]\(command:workbench\.trust\.manage\)/);
      }
      const args: Record<string, string> = {
        'bioSteward.explainRule': 'R-85',
        'bioSteward.runCheckForArea': 'skills',
        'bioSteward.runCheckForRule': 'R-60',
      };
      for (const { command } of commands.filter((item) => item.enablement === 'isWorkspaceTrusted')) {
        const arg = args[command];
        if (arg === undefined) await vscode.commands.executeCommand(command);
        else await vscode.commands.executeCommand(command, arg);
      }
      await vscode.commands.executeCommand('bioSteward.showOverview');
      // E01: every panel's refresh button was among those commands; in Restricted Mode none of them ran.
      assert.deepEqual(api.refreshes, [], 'no panel refresh ran');
      // E03: notifications bell and Upgrade CLI run nothing and show no toast or bell in Restricted Mode.
      assert.equal(api.notifications.bell.view.visible, false, 'bell is hidden in Restricted Mode');
      assert.deepEqual(api.notifications.bell.shownToasts, [], 'no notification toast in Restricted Mode');
      assert.equal(api.upgrade.lastContractCheck, undefined, 'no upgrade contract check ran');
      // U04b: ✍ Sign and View open nothing in Restricted Mode, and Approvals offers the workspace trust action.
      for (const command of ['bioSteward.approvals.sign', 'bioSteward.approvals.viewPayload']) {
        await vscode.commands.executeCommand(command, 'd3e83e998137', 0);
      }
      assert.equal(vscode.window.terminals.length, 0, 'no terminal was opened');
      // The panels are drawn after a short debounce (the refresh commands above return at once in Restricted Mode).
      for (let i = 0; i < 100 && !/Restricted Mode/.test(api.approvals.view.html); i++) await new Promise((done) => setTimeout(done, 50));
      const [gettingStarted] = api.today.tree.nodes;
      assert.equal(gettingStarted.label, 'Getting started');
      assert.deepEqual(gettingStarted.children?.map((row) => row.command), ['manageTrust']);
      assert.match(api.approvals.view.html, /Restricted Mode/);
      assert.deepEqual(pageLinks(api.approvals.view.html), ['command:workbench.trust.manage']);
      assert.equal(api.approvals.view.webviewOptions.enableScripts, false);
      // U05: Decisions and Drift show nothing, read nothing and open no file in Restricted Mode.
      assert.deepEqual(api.decisions.view.tree.nodes, []);
      assert.deepEqual(api.drift.tree.nodes, []);
      assert.deepEqual(api.plans.tree.nodes, []);
      assert.deepEqual(api.validation.view.tree.nodes, []);
      assert.equal(api.project.state.plans, undefined);
      assert.equal(api.project.state.validations, undefined);
      assert.deepEqual(api.researchRecords.tree.nodes, []);
      assert.deepEqual(api.studies.tree.nodes, []);
      assert.equal(api.project.state.researchRecords, undefined);
      assert.equal(api.project.state.studies, undefined);
      assert.equal(api.project.state.recordPaths, undefined);
      assert.deepEqual(api.path.tree.nodes, []);
      assert.deepEqual(api.reviews.tree.nodes, []);
      assert.equal(api.project.state.publicationPath, undefined);
      assert.equal(api.project.state.reviews, undefined);
      assert.deepEqual(api.researchMap.mapTree.nodes, []);
      assert.deepEqual(api.researchMap.chartsTree.nodes, []);
      assert.equal(api.project.state.researchMap, undefined);
      assert.equal(api.project.state.researchMapImage, undefined);
      assert.equal(api.project.state.charts, undefined);
      // B01: the Agents group's history panels show and read nothing in Restricted Mode.
      assert.deepEqual(api.agentWorkspace.handoffsTree.nodes, []);
      assert.deepEqual(api.agentWorkspace.sprintHistoryTree.nodes, []);
      assert.deepEqual(api.agentWorkspace.trendsTree.nodes, []);
      assert.equal(api.project.state.handoffs, undefined);
      assert.equal(api.project.state.sprintHistory, undefined);
      assert.equal(api.project.state.tokensTrend, undefined);
      assert.equal(api.project.state.tokensTrendImage, undefined);
      assert.equal(api.project.state.plans, undefined);
      // W01: Papers and Talks show and read nothing, and no pin is kept, in Restricted Mode.
      assert.deepEqual(api.papers.view.tree.nodes, []);
      assert.deepEqual(api.talks.tree.nodes, []);
      assert.equal(api.project.state.papers, undefined);
      assert.equal(api.project.state.talks, undefined);
      assert.equal(api.papers.pins.has(JSON.stringify([api.project.root, 'main'])), false);
      assert.equal(api.project.state.decisions, undefined, 'the decisions log was not looked for');
      assert.equal(await api.decisions.open(api.project.root), undefined);
      assert.equal(vscode.window.visibleTextEditors.some((e) => e.document.uri.scheme === 'file'), false, 'no file was opened');
      assert.equal(api.project.state.run, 'none');
      assert.equal(api.project.state.full, undefined);
      assert.equal(api.explain.html, undefined);
      assert.equal(existsSync(calls), false, 'the configured CLI was never invoked');
      execFileSync(spy, ['--version']);
      assert.equal(readFileSync(calls, 'utf8'), '--version\n', 'the spy records invocations');
      unlinkSync(calls);
    });

    it('test_s3_e2_restricted_mode_shows_trust_and_reads_no_worker_availability', async () => {
      const ext = extension();
      const api = await ext.activate();
      const calls = process.env.BIO_STEWARD_TEST_CLI_CALLS;
      assert.ok(calls);
      await vscode.commands.executeCommand('bioSteward.workerAvailability.focus');
      try {
        await vscode.commands.executeCommand('bioSteward.workerAvailability.refresh');
        assert.equal(api.toolsPanel.active, 'workerAvailability');
        assert.deepEqual(api.workerAvailability.tree.nodes, []);
        assert.equal(api.project.state.workerAvailability, undefined);
        assert.equal(existsSync(calls), false);
        const welcome = ext.packageJSON.contributes.viewsWelcome.find(({ view }: { view: string }) =>
          view === 'bioSteward.tool.workerAvailability');
        assert.match(welcome.contents, /Manage Workspace Trust/);
      } finally {
        await vscode.commands.executeCommand('bioSteward.closeTool');
      }
    });
  });
}

// Reject TCP and UDP connections from the extension host. Named pipes and Unix sockets carry VS Code IPC.
// Every rejected attempt is attributed by its stack: this extension's bundle (`extensionDist`), this test's own
// probe, or anything else in the shared extension host (VS Code's built-in components, which also try to sign in).
// The requirement is that the extension makes none (TOK-1, AC-X.2); the others are logged, not blamed on it.
function blockNetwork(extensionDist: string) {
  const connect = Socket.prototype.connect;
  const datagram = { connect: DatagramSocket.prototype.connect, send: DatagramSocket.prototype.send };
  let fromExtension = 0;
  let probes = 0;
  let others = 0;
  const deny = () => {
    // Only the callers count: drop the frames of `deny` and of the patched `connect` below, which live in this file.
    const frames = (new Error().stack ?? '').split('\n').slice(1);
    const patched = frames.findIndex((frame) => /Socket\.connect \(.*hardening\.test/.test(frame) ||
      /Socket\.(connect|send) \(.*hardening\.test/.test(frame));
    const callers = (patched >= 0 ? frames.slice(patched + 1) : frames.slice(1)).join('\n');
    if (callers.includes(extensionDist)) fromExtension++;
    else if (callers.includes('hardening.test')) probes++;
    else others++;
    throw new Error('Test network disabled');
  };
  Socket.prototype.connect = function (this: Socket, ...args: unknown[]) {
    // net.connect passes normalized arguments as one array. Direct Socket.connect calls pass them separately.
    const first: unknown = Array.isArray(args[0]) ? args[0][0] : args[0];
    if ((typeof first === 'string' && Number.isNaN(Number(first))) ||
        (typeof first === 'object' && first !== null && 'path' in first && typeof first.path === 'string')) {
      return Reflect.apply(connect, this, args);
    }
    return deny();
  };
  Object.assign(DatagramSocket.prototype, { connect: deny, send: deny });
  return {
    fromExtension: () => fromExtension,
    probes: () => probes,
    others: () => others,
    restore() {
      Socket.prototype.connect = connect;
      Object.assign(DatagramSocket.prototype, datagram);
    },
  };
}

if (example?.startsWith('offline-')) {
  describe('Extension host with networking blocked (T09)', () => {
    it('activates, checks the example and explains a rule without TCP or UDP access', async function () {
      this.timeout(60000);
      const ext = extension();
      assert.equal(ext.isActive, false, 'the guard must be in place before activation');
      const root = vscode.workspace.workspaceFolders![0].uri.fsPath;
      const name = example.slice('offline-'.length);
      const fixture = JSON.parse(readFileSync(join(__dirname, '../../../test/fixtures/reports', name + '.json'), 'utf8')) as Report;
      const guard = blockNetwork(join(ext.extensionPath, 'dist'));
      try {
        const probe = new Socket();
        try {
          assert.throws(() => probe.connect(80, '127.0.0.1'), /Test network disabled/);
        } finally {
          probe.destroy();
        }
        assert.equal(guard.probes(), 1, 'the guard rejects a connection');

        renameSync(join(root, 'fixture.toml'), join(root, 'steward.toml'));
        const start = performance.now();
        const api = await ext.activate();
        await vscode.commands.executeCommand('bioSteward.showOverview');
        const sidebarMs = performance.now() - start;
        assert.ok(api.statusBar.view, 'the sidebar and status bar have an initial state');
        const deadline = performance.now() + 15000;
        while (api.project.state.cli.kind === 'detecting' && performance.now() < deadline) {
          await new Promise((done) => setTimeout(done, 25));
        }
        const cli = api.project.state.cli;
        assert.equal(cli.kind === 'ready' && cli.version, ext.packageJSON.bioSteward.testedWithCli);
        const checkStart = performance.now();
        await vscode.commands.executeCommand('bioSteward.runCheck');
        const checkMs = performance.now() - checkStart;
        assert.equal(api.project.state.run, 'completed');
        const full = api.project.state.full;
        assert.ok(full);
        const gates = (report: Report) => report.verdict.gates.map(({ name, evaluated, eligible, blocking, waived }) =>
          ({ name, evaluated, eligible, blocking, waived }));
        assert.deepEqual(full.report.verdict.summary, fixture.verdict.summary);
        assert.deepEqual(gates(full.report), gates(fixture));
        assert.equal(full.report.verdict.coverage.statement, fixture.verdict.coverage.statement);
        assert.ok(api.overview.tree.getChildren().length);
        const groups = api.results.tree.getChildren().map((node) =>
          api.results.tree.getTreeItem(node).accessibilityInformation?.label);
        const { counts } = full.report.verdict.summary;
        assert.deepEqual(groups, [
          `FAIL, ${counts.FAIL}`, `INCOMPLETE, ${counts.INCOMPLETE}`, `UNKNOWN, ${counts.UNKNOWN}`,
          `PASS, ${counts.PASS}`, `NOT APPLICABLE, ${counts.NOT_APPLICABLE}`,
        ]);
        const gate = api.overview.tree.nodes.find((node) => node.id === 'full/gate:default');
        assert.ok(gate);
        assert.match(api.overview.tree.getTreeItem(gate).accessibilityInformation?.label ?? '',
          /^Gate default, (?:Passed|Blocked), \d+ blocking of \d+ required$/);
        assert.match(api.statusBar.view?.accessibility ?? '', /(?:checks pass|problems?),/);
        await vscode.commands.executeCommand('bioSteward.explainRule', 'R-60');
        assert.match(api.explain.html ?? '', /Copy command/);
        await vscode.commands.executeCommand('bioSteward.researchRecords.refresh');
        await vscode.commands.executeCommand('bioSteward.studies.refresh');
        assert.equal(api.project.state.recordPaths?.kind, 'ready');
        await vscode.commands.executeCommand('bioSteward.path.refresh');
        await vscode.commands.executeCommand('bioSteward.reviews.refresh');
        await vscode.commands.executeCommand('bioSteward.researchMap.refresh');
        await vscode.commands.executeCommand('bioSteward.charts.refresh');
        assert.equal(api.project.state.researchMap?.kind, 'ready');
        assert.equal(api.project.state.researchMapImage?.kind, 'ready');
        assert.equal(api.project.state.charts?.kind, 'ready');
        // B01: the Agents group's reads make no connection either.
        await vscode.commands.executeCommand('bioSteward.handoffs.refresh');
        await vscode.commands.executeCommand('bioSteward.sprintHistory.refresh');
        await vscode.commands.executeCommand('bioSteward.tokenTrends.groupBy', 'day');
        assert.equal(api.project.state.handoffs?.kind, 'ready');
        assert.equal(api.project.state.sprintHistory?.kind, 'ready');
        assert.equal(api.project.state.tokensTrend?.kind, 'ready');
        assert.equal(api.project.state.tokensTrendImage?.kind, 'ready');
        assert.equal(api.project.state.publicationPath?.kind, 'ready');
        assert.equal(api.project.state.reviews?.kind, 'ready');
        const calls = process.env.BIO_STEWARD_TEST_CLI_CALLS;
        assert.ok(calls);
        assert.equal(existsSync(calls), false, 'the workspace-configured executable was ignored');
        assert.equal(guard.fromExtension(), 0, 'the extension attempted no TCP or UDP connection');
        assert.equal(guard.probes(), 1, 'only the deliberate probe came from the test');
        console.log(`    ${name}: network attempts rejected: extension ${guard.fromExtension()}, test probe ${guard.probes()}, VS Code built-ins ${guard.others()}`);
        console.log(`    ${name}: activation + Overview focus ${sidebarMs.toFixed(1)} ms; Run Check ${checkMs.toFixed(1)} ms (steward ${cli.kind === 'ready' ? cli.version : '?'})`);
        assert.ok(sidebarMs <= 300, `activation + Overview focus took ${sidebarMs.toFixed(1)} ms (PERF-2)`);
      } finally {
        guard.restore();
      }
    });
  });
}
