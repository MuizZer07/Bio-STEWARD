import { strict as assert } from 'node:assert';
import { mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { basename, dirname, join, sep } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { toolCommand, type Tool } from '../../src/model/cockpit';
import { isMachineEvidence } from '../../src/model/findings';
import { parseSprintStatus } from '../../src/model/full';
import { PANELS } from '../../src/model/panels';
import type { Report } from '../../src/model/report';
import { SETTING_KEYS, TOKEN_AGENTS, type TokenAgent } from '../../src/model/tokens';
import type { TodayList } from '../../src/model/todaySections';
import type { ProjectState, ViewNode } from '../../src/model/views';
import { APPROVAL_DETAILS_COMMAND, APPROVALS_HISTORY_COMMAND, APPROVALS_PRUNE_COMMAND, PAYLOAD_SCHEME, SIGN_COMMAND, VIEW_PAYLOAD_COMMAND } from '../../src/ui/approvals';
import { DETAILS_SCHEME, isMarkdown } from '../../src/ui/preview';
import { PROBLEM_SCHEME } from '../../src/ui/problems';
import { SPRINT_COPY_ORDER_COMMAND } from '../../src/ui/sprint';
import type { NodeTree } from '../../src/ui/tree';
import { waitForDetection } from './detection';

const profile = process.env.BIO_STEWARD_TEST_EXAMPLE;
const SPRINT_ID = '2026-11-27-vscode-0.1';
const fixtureRoot = join(__dirname, '../../../test');
const tabs = () => vscode.window.tabGroups.all.flatMap((group) => group.tabs);
const activeTab = () => vscode.window.tabGroups.activeTabGroup.activeTab;
const closeEditors = () => vscode.commands.executeCommand('workbench.action.closeAllEditors');
const walk = (tree: NodeTree, parent?: ViewNode): ViewNode[] => tree.getChildren(parent)
  .flatMap((row) => [row, ...walk(tree, row)]);

async function until<T>(read: () => T | undefined | false, message: string): Promise<T> {
  // Markdown previews and webviews can take several seconds in a loaded headless container.
  const deadline = Date.now() + 15000;
  do {
    const value = read();
    if (value) return value;
    await new Promise((done) => setTimeout(done, 30));
  } while (Date.now() < deadline);
  assert.fail(message);
}

interface Link {
  id: string;
  args: unknown[];
  title: string;
}

function links(html: string | undefined): Link[] {
  return [...(html ?? '').matchAll(/<a\b[^>]*href="command:([\w.]+)(?:\?([^"]+))?"[^>]*>(.*?)<\/a>/gs)]
    .map(([, id, query, title]) => ({
      id, args: query ? JSON.parse(decodeURIComponent(query)) as unknown[] : [],
      title: title.replace(/<[^>]*>/g, '').replace(/&amp;/g, '&').replace(/&#39;|&apos;/g, "'")
        .replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>'),
    }));
}

const execute = (link: Link) => vscode.commands.executeCommand(link.id, ...link.args);
function titleText(text: string): string {
  return text.normalize('NFKC').replace(/[^\p{L}\p{N}]+/gu, ' ').trim().toLowerCase();
}
// The Markdown source escapes < > & " in a heading; the preview shows them as typed. Compare the decoded text.
function markdownText(source: string): string {
  return source.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;|&apos;/g, "'").replace(/&amp;/g, '&');
}
function sameTitle(actual: string, expected: string): void {
  assert.ok(titleText(actual).includes(titleText(expected)), `Expected “${expected}” in “${actual}”`);
}
function htmlPage(html: string, title: string): void {
  const heading = /<h1\b[^>]*>([^<]+)<\/h1>/.exec(html)?.[1];
  assert.ok(heading, 'The page has a heading');
  sameTitle(heading.replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/&#39;/g, "'"), title);
  const body = html.split('</h1>')[1]?.split('</body>')[0] ?? '';
  assert.ok(body.replace(/<[^>]*>/g, '').trim() || /<(?:svg|img)\b/.test(body), 'The page has content below its heading');
}

describe('Walk every Bio-STEWARD row', function () {
  // Real projects (walk-real) can have thousands of rows: ten minutes for each project walked.
  const realProjects = vscode.workspace.workspaceFolders?.length ?? 1;
  this.timeout(600_000 * (profile === 'walk-real' ? Math.max(1, realProjects) : 1));
  let api: TestApi;
  let manifestViews: string[];
  const warnings: string[] = [];
  const confirmations: string[] = [];
  const picks: { title: string; choices: string[] }[] = [];
  const nativeCommands: string[] = [];
  const terminalOptions: vscode.TerminalOptions[] = [];
  const window = vscode.window;
  const original = {
    showWarningMessage: window.showWarningMessage, showQuickPick: window.showQuickPick,
    createTerminal: window.createTerminal,
  };

  before(async function () {
    if (!profile?.startsWith('walk-')) this.skip();
    const extension = vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward');
    assert.ok(extension);
    api = await extension.activate();
    const views = extension.packageJSON.contributes.views as Record<string, { id: string }[]>;
    manifestViews = Object.values(views).flatMap((group) => group.map(({ id }) => id));
    await waitForDetection(api);

    // Stop at prompts that could write state or start terminal programs. Observe what the actual command offered.
    Object.assign(window, {
      async showWarningMessage(message: string, options?: vscode.MessageOptions) {
        if (options?.modal) confirmations.push(message);
        else warnings.push(message);
        return undefined;
      },
      async showQuickPick(items: vscode.QuickPickItem[] | string[] | Thenable<vscode.QuickPickItem[] | string[]>, options?: vscode.QuickPickOptions) {
        picks.push({ title: options?.title ?? '', choices: (await items).map((item) => typeof item === 'string' ? item : item.label) });
        return undefined;
      },
      createTerminal(options: vscode.TerminalOptions) {
        terminalOptions.push(options);
        return { name: options.name, show() {}, dispose() {} } as vscode.Terminal;
      },
    });
    api.setToolRowInteraction({
      command: async (id, ...args) => {
        nativeCommands.push(id);
        if (id === 'workbench.action.openSettings') return undefined;
        return vscode.commands.executeCommand(id, ...args);
      },
    });
    api.setMessagePrompts({
      async pick(options) {
        picks.push({ title: 'Reply', choices: options.map(({ label }) => label) });
        return undefined;
      },
      async confirm(question) { confirmations.push(question); return false; },
      async note() { assert.fail('A cancelled reply should never ask for a note'); },
      report(message, problem, reason) { if (problem) warnings.push(`${message} ${reason ?? ''}`); },
    });
  });

  after(async function () {
    if (!api) return;
    Object.assign(window, original);
    api.setMessagePrompts();
    api.setToolRowInteraction();
    await closeEditors();
  });

  function machineUri(uri: vscode.Uri): boolean {
    if (uri.scheme !== 'file') return false;
    const project = api.projects.find(({ root }) => uri.fsPath.startsWith(root + sep));
    return isMachineEvidence(uri.fsPath, project?.root);
  }

  function assertSafeEditors(): void {
    for (const tab of tabs()) {
      if (tab.input instanceof vscode.TabInputText) assert.ok(!machineUri(tab.input.uri), `Opened ${tab.input.uri.fsPath}`);
    }
  }

  async function activateDocument(uri: vscode.Uri, line?: number): Promise<void> {
    assert.ok(!machineUri(uri), `Opened ${uri.fsPath}`);
    assert.ok(['file', DETAILS_SCHEME, 'bio-steward-handoff'].includes(uri.scheme), uri.toString());
    if (uri.scheme === 'file' && api.projects.some(({ root }) => uri.fsPath === root)) {
      assert.equal(api.project.root, uri.fsPath, 'Checks focused the selected project');
      assert.ok(api.checks.view.visible, 'Checks is visible');
      return;
    }
    // A binary file opens in VS Code's own editor, which explains that it is binary: there is no text to read.
    const tabUri = (activeTab()?.input as { uri?: vscode.Uri } | undefined)?.uri?.toString();
    const binary = !isMarkdown(uri.path) && tabUri === uri.toString()
      && !(await vscode.workspace.openTextDocument(uri).then(() => true, () => false));
    if (binary) return;
    const editor = vscode.window.activeTextEditor;
    const isEditor = editor?.document.uri.toString() === uri.toString();
    if (line !== undefined && isEditor) {
      assert.equal(editor.selection.active.line, Math.min(line - 1, editor.document.lineCount - 1), 'Selected source line');
    }
    if (!isEditor) {
      assert.ok(isMarkdown(uri.path), `Expected a text editor for ${uri.path}`);
      await until(() => {
        const tab = activeTab();
        return tab?.input instanceof vscode.TabInputWebview && tab.input.viewType.includes('markdown')
          && tab.label.includes(basename(uri.path).replace(/\.(?:md|markdown|mdown|mkd|mkdn)$/i, '')) && tab;
      }, `Markdown preview did not open for ${uri.toString()} (active tab: ${activeTab()?.label ?? 'none'}, ${(activeTab()?.input as { viewType?: string } | undefined)?.viewType ?? ''})`);
    }
    const text = (await vscode.workspace.openTextDocument(uri)).getText();
    assert.ok(text.trim(), `Empty ${uri.path}`);
  }

  async function documentDestination(uri: vscode.Uri, row?: ViewNode, expected?: string): Promise<void> {
    const tab = uri.scheme === DETAILS_SCHEME ? await until(() => {
      const active = activeTab();
      // The page that was clicked (e.g. the Needs you list) is itself a webview: wait for a different one.
      return active?.input instanceof vscode.TabInputWebview && !/todayList/.test(active.input.viewType) && active;
    }, 'The details page did not open') : activeTab();
    if (uri.scheme === DETAILS_SCHEME && tab?.input instanceof vscode.TabInputWebview
      && /bioSteward\.(?:rowSummary|sprintSummary)/.test(tab.input.viewType)) {
      const html = tab.input.viewType.endsWith('sprintSummary') ? api.sprintPage.html : api.details.summaryHtml;
      assert.ok(html);
      const title = basename(uri.path, '.md');
      htmlPage(html, expected ?? (row?.sprintTarget?.task ? title : row?.sprintTarget ? 'Sprint summary' : title));
      const text = (await vscode.workspace.openTextDocument(uri)).getText();
      const facts = text.split('\n\n').map((part) => part.trim()).filter(Boolean);
      sameTitle(markdownText(facts[0]), expected ?? title);
      assert.ok(facts.length > 1, 'The summary includes supporting facts');
      if (row?.sprintTarget?.task && /^(sprint-task|sprint-task-waiting)$/.test(row.kind)) sameTitle(facts[0], row.label);
      if (row?.kind === 'sprint-check') assert.match(text, /selected check|Checks? /i);
      if (row?.kind === 'detail' && row.tooltip) assert.ok(text.includes(row.tooltip));
      if (row?.kind === 'chart') sameTitle(facts[0], row.label);
      return;
    }

    const expectedPath = row && (row.command === 'openFile' || row.command === 'openTaskFile' || row.command === 'openDecisionLog'
      ? row.path : row.kind === 'paper' || row.kind === 'talk' || row.kind === 'plan' ? row.anchor?.path : undefined);
    const root = row?.root ?? api.project.root;
    if (uri.scheme === 'file' && expectedPath) {
      assert.equal(uri.fsPath, expectedPath.startsWith(root + '/') ? expectedPath : join(root, expectedPath));
    }
    if (uri.scheme === 'file' && row?.sprintTarget) assert.match(uri.path, /\.md$/i, 'Sprint report');
    await activateDocument(uri, uri.scheme === 'file' ? row?.line ?? row?.anchor?.line : undefined);
    if (uri.scheme === DETAILS_SCHEME) {
      const text = (await vscode.workspace.openTextDocument(uri)).getText();
      assert.match(text, /^#\s+\S/m, 'The preview includes a heading');
      if (row && !['handoff', 'tokens-task'].includes(row.kind)) sameTitle(markdownText(text.split('\n')[0]), expected ?? row.label);
    }
  }

  async function destination(result: unknown, row?: ViewNode, expected?: string): Promise<void> {
    if (result instanceof vscode.Uri) return documentDestination(result, row, expected);
    assert.ok(result && typeof result === 'object' && 'webview' in result, 'The command opened a document or a page');
    const page = result as vscode.WebviewPanel;
    assert.ok(page.visible, `The page ${page.title} is visible`);
    htmlPage(page.webview.html, expected ?? (row?.kind === 'chart' ? row.label : page.title));
  }

  async function clickRow(tree: NodeTree, row: ViewNode): Promise<void> {
    const item = tree.getTreeItem(row);
    if (!item.command) {
      assert.ok(item.collapsibleState !== vscode.TreeItemCollapsibleState.None || row.kind === 'verdict'
        || row.kind === 'today-section' || row.kind === 'today-notifications' || row.kind === 'availability-note',
        'Expected an expandable or informational row');
      assert.deepEqual(tree.getChildren(row), row.children ?? []);
      return;
    }
    await openRow({ id: item.command.command, args: item.command.arguments ?? [], title: row.label }, row);
  }

  async function openRow(link: Link, row: ViewNode): Promise<void> {
    if (link.id === 'bioSteward.today.openListRow') {
      await closeEditors();
      const { list } = link.args[0] as { list: string };
      await vscode.commands.executeCommand('bioSteward.today.openList', list);
    }
    const started = warnings.length;
    const priorPicks = picks.length;
    const priorConfirmations = confirmations.length;
    const priorNative = nativeCommands.length;
    const project = api.projects.find(({ root }) => root === row.root) ?? api.project;
    const full = project.state.full;
    const partial = project.state.partial;
    const entry = row.notificationId && api.notifications.bell.findEntry(api.projects, true, row);
    const opened: vscode.Uri[] = [];
    const watch = vscode.workspace.onDidOpenTextDocument(({ uri }) => opened.push(uri));
    const result = await Promise.resolve(execute(link)).finally(() => watch.dispose());
    assert.ok(opened.every((uri) => !machineUri(uri)), 'The click loaded a machine file');
    const study = profile === 'walk-cockpit' && row.kind === 'result' && !row.fromPartial
      && row.ref?.rule === 'R-75' && row.ref.status === 'PASS' ? row.ref.subject : undefined;
    if (row.command === 'runCheck' || row.command === 'runFirstCheck') {
      assert.ok(project.state.full && project.state.full !== full, 'A new check report was loaded');
    } else if (row.command === 'checkSkills') {
      assert.ok(project.state.partial && project.state.partial !== partial, 'A targeted skills check was loaded');
    } else if (row.command === 'showChecks' || (entry && entry.checks)) {
      assert.ok(api.checks.view.visible);
      assert.equal(api.project.root, project.root);
    } else if (entry && entry.approvalNonce) {
      const expected = [entry.approvalNonce, api.projects.indexOf(project)];
      await until(() => {
        if (!api.approvals.view.visible) return false;
        const first = /<section>(.*?)<\/section>/s.exec(api.approvals.view.html)?.[1];
        const payload = links(first).find(({ id }) => id === VIEW_PAYLOAD_COMMAND);
        return JSON.stringify(payload?.args.slice(0, 2)) === JSON.stringify(expected);
      }, 'Approvals opens with the selected request first');
      assert.equal(api.notifications.bell.findEntry(api.projects, true, row)?.read, true,
        'The request is marked read after the card is shown');
    } else if (row.command === 'pullMessages') {
      assert.equal(confirmations.length, priorConfirmations + 1);
      assert.match(confirmations.at(-1) ?? '', /Pull messages/);
    } else if (row.command === 'openTokenSettings' || row.command === 'showLog') {
      assert.deepEqual(nativeCommands.slice(priorNative), [
        row.command === 'openTokenSettings' ? 'workbench.action.openSettings' : 'bioSteward.showLog',
      ]);
    } else if (['installSkills', 'installCli', 'upgradeCli', 'setupProject', 'startTokenWindow'].some((command) => command === row.command)) {
      const picker = picks.slice(priorPicks)[0];
      assert.ok(picker?.title && picker.choices.some((choice) => titleText(choice)), 'The action offered named choices');
    } else if (row.command === 'useTokenFolder') {
      assert.ok(TOKEN_AGENTS.some((agent) => agent === row.code));
      assert.deepEqual(vscode.workspace.getConfiguration().inspect(SETTING_KEYS[row.code as TokenAgent])?.globalValue, [row.path]);
    } else if (study) {
      assert.ok(result instanceof vscode.Uri, 'Studies records opens its readable study source');
      assert.equal(result.fsPath, join(project.root, study));
      await activateDocument(result, 1);
    } else if (result === undefined && row.ref) {
      assert.ok(api.explain.html, 'The finding opened its explanation');
      htmlPage(api.explain.html, row.label);
      const tab = activeTab();
      assert.ok(tab?.input instanceof vscode.TabInputWebview && tab.input.viewType.endsWith('bioSteward.explain'));
    } else {
      await destination(result, row);
    }
    assert.deepEqual(warnings.slice(started), [], 'The click showed a warning');
    assertSafeEditors();
  }

  async function walkTree(tree: NodeTree): Promise<void> {
    const visited = new Set<string>();
    // Re-read rows after every click. Checks and notification reads can replace the published row objects.
    for (;;) {
      // Closing an editor can redraw the provider. Take the current row after VS Code closes the tab.
      await closeEditors();
      const next = walk(tree).filter(({ id }) => !visited.has(id));
      const row = next.find(({ command }) => command !== 'runCheck' && command !== 'runFirstCheck') ?? next[0];
      if (!row) break;
      visited.add(row.id);
      if (visited.size % 100 === 0) console.log(`walk: ${visited.size} rows opened, now ${row.id}`);
      try {
        await clickRow(tree, row);
      } catch (error) {
        throw new Error(`${row.label} (${row.id}): ${error instanceof Error ? error.message : String(error)}`, { cause: error });
      }
    }
  }

  async function walkTodayLists(): Promise<void> {
    for (const list of ['inbox', 'tidy', 'handoffs'] as const satisfies readonly TodayList[]) {
      const page = await vscode.commands.executeCommand<vscode.WebviewPanel | undefined>('bioSteward.today.openList', list);
      if (!page) {
        assert.equal(api.today.rows(list).length, 0);
        continue;
      }
      const entries = links(page.webview.html);
      for (const entry of entries) {
        const target = entry.args[0] as { id: string; action?: string };
        const row = api.today.rows(list).find(({ id }) => id === target.id);
        assert.ok(row, entry.title);
        if (!target.action) await openRow(entry, row);
        else {
          // Primary clicks close editors. Recreate the list so its current rendered link is active.
          const current = await vscode.commands.executeCommand<vscode.WebviewPanel>('bioSteward.today.openList', list);
          const action = links(current.webview.html).find(({ args }) => JSON.stringify(args) === JSON.stringify(entry.args));
          assert.ok(action, entry.title);
          const before = target.action === 'reply' ? picks.length : confirmations.length;
          await execute(action);
          assert.equal(target.action === 'reply' ? picks.length : confirmations.length, before + 1, entry.title);
        }
      }
    }
  }

  async function walkReadiness(): Promise<void> {
    const id = 'bioSteward.releaseReadiness.focus';
    const page = await vscode.commands.executeCommand<vscode.WebviewPanel | undefined>(id);
    if (!page) return;
    htmlPage(page.webview.html, 'Release Readiness');
    const targets = links(page.webview.html).map((link) => {
      const [index, generation, action] = link.args;
      const row = api.releaseReadiness.resolve(index, generation, action);
      assert.ok(row);
      return { id: row.id, action };
    });
    for (const target of targets) {
      await closeEditors();
      const current = await vscode.commands.executeCommand<vscode.WebviewPanel>(id);
      const link = links(current.webview.html).find(({ args: [index, generation, action] }) =>
        action === target.action && api.releaseReadiness.resolve(index, generation, action)?.id === target.id);
      assert.ok(link, target.id);
      const started = warnings.length;
      const result = await execute(link);
      if (target.action === 'run_check') assert.equal(result, 'completed');
      else await destination(result);
      assert.deepEqual(warnings.slice(started), [], link.title);
      assertSafeEditors();
    }
  }

  async function walkApprovals(): Promise<void> {
    await vscode.commands.executeCommand('bioSteward.approvals.refresh');
    if (api.approvalsVisible) await vscode.commands.executeCommand('bioSteward.approvals.focus');
    const visited = new Set<string>();
    for (;;) {
      const entries = links(api.approvals.view.html);
      // The final arg for each card is the page generation and can change when the view refreshes.
      const key = ({ id, args }: Link) => JSON.stringify([id, ...args.slice(0, 2)]);
      const link = entries.find((entry) => !visited.has(key(entry)));
      if (!link) break;
      visited.add(key(link));
      await closeEditors();
      const before = warnings.length;
      if (link.id === APPROVAL_DETAILS_COMMAND) {
        await destination(await execute(link), undefined, link.title);
      } else if (link.id === VIEW_PAYLOAD_COMMAND) {
        const payload = await execute(link) as { uri: vscode.Uri; text: string };
        assert.equal(payload.uri.scheme, PAYLOAD_SCHEME);
        assert.equal(vscode.window.activeTextEditor?.document.getText(), payload.text);
        assert.ok(payload.text.trim(), 'The exact request is visible');
      } else if (link.id === SIGN_COMMAND) {
        const count = confirmations.length;
        await execute(link);
        assert.equal(confirmations.length, count + 1, 'Signing stops at the confirmation');
        assert.match(confirmations.at(-1) ?? '', /sign/i);
      } else if (link.id === APPROVALS_HISTORY_COMMAND) {
        await destination(await execute(link), undefined, 'Approval history');
      } else if (link.id === APPROVALS_PRUNE_COMMAND) {
        const count = terminalOptions.length;
        const pickCount = picks.length;
        await execute(link);
        if (picks.length > pickCount) {
          assert.match(picks.at(-1)?.title ?? '', /Clean up approvals/);
          assert.ok((picks.at(-1)?.choices.length ?? 0) > 1);
        } else {
          assert.equal(terminalOptions.length, count + 1);
          assert.deepEqual(terminalOptions.at(-1)?.shellArgs, ['authorize', 'prune']);
        }
      } else {
        await execute(link);
        assert.ok(picks.length || activeTab(), `No destination for ${link.title}`);
      }
      assert.deepEqual(warnings.slice(before), [], link.title);
      assertSafeEditors();
    }
  }

  it('test_s3_u_3_opens_the_older_task_log_when_the_preferred_run_log_cannot_be_read', async function () {
    if (profile !== 'walk-sprint') this.skip();
    const project = api.project;
    const status = parseSprintStatus(await readFile(join(fixtureRoot, 'fixtures/cockpit/full/sprint-status/geo-sprint.json'), 'utf8'));
    assert.ok(status);
    const folder = '.steward/fixture-run-logs';
    const preferred = `${folder}/run.log`;
    const older = `${folder}/task.log`;
    const oldText = 'The task wrote its result to the saved report.';
    const sprintStatus = project.sprintStatus;
    await mkdir(join(project.root, folder), { recursive: true });
    await writeFile(join(project.root, preferred), Buffer.from([0xff]));
    await writeFile(join(project.root, older), oldText);
    project.sprintStatus = async (id) => id === SPRINT_ID ? {
      ...status, tasks: status.tasks.map((task) => task.id === 'T01' ? { ...task, run_log: preferred, log: older } : task),
    } : sprintStatus.call(project, id);
    try {
      await vscode.commands.executeCommand(PANELS.sprint.refresh);
      const tree = api.sprint.view.tree;
      const task = walk(tree).find((row) => row.kind === 'sprint-task' && row.sprintTarget?.task === 'T01');
      assert.ok(task);
      await clickRow(tree, task);
      const log = links(api.sprintPage.html).find(({ title }) => title === 'Open run log');
      assert.ok(log);
      const result = await execute(log);
      assert.ok(result instanceof vscode.Uri);
      assert.equal(result.scheme, DETAILS_SCHEME);
      assert.equal((await vscode.workspace.openTextDocument(result)).getText(), oldText);
      assertSafeEditors();
    } finally {
      project.sprintStatus = sprintStatus;
      await rm(join(project.root, folder), { recursive: true, force: true });
      await closeEditors();
      await vscode.commands.executeCommand(PANELS.sprint.refresh);
    }
  });

  it('test_s111_e2_walks_every_contributed_view_and_sprint_activity', async function () {
    try {
      assert.deepEqual([...api.walkTrees.keys(), 'bioSteward.approvals', 'bioSteward.rtc', 'bioSteward.hangar'].sort(), manifestViews.sort());
      for (const project of api.projects) {
        await vscode.commands.executeCommand('bioSteward.selectProject', project.root);
        await vscode.commands.executeCommand(PANELS.today.refresh);
        await vscode.commands.executeCommand(PANELS.tasks.refresh);
        await vscode.commands.executeCommand(PANELS.sprint.refresh);
        await vscode.commands.executeCommand(PANELS.papers.refresh);
        await vscode.commands.executeCommand(PANELS.reviews.refresh);
        await vscode.commands.executeCommand(PANELS.talks.refresh);
        for (const [viewId, tree] of api.walkTrees) {
          if (tree === api.checks.tree) await vscode.commands.executeCommand('bioSteward.selectProject', project.root);
          if (viewId.startsWith('bioSteward.tool.')) {
            const tool = viewId.split('.').at(-1) as Tool;
            await vscode.commands.executeCommand(toolCommand(tool));
            await vscode.commands.executeCommand(PANELS[tool].refresh);
          }
          await walkTree(tree);
        }
        await vscode.commands.executeCommand('bioSteward.selectProject', project.root);
        await vscode.commands.executeCommand(PANELS.sprint.refresh);
        await walkTree(api.sprint.view.tree);
      }
      await walkTodayLists();
      await walkApprovals();
      await walkReadiness();
    } finally {
      await closeEditors();
    }
  });

  it('test_s111_e2_walks_recorded_checks_and_copies_the_waiting_task_command', async function () {
    if (profile !== 'walk-sprint') this.skip();
    const tree = api.sprint.view.tree;
    const ledger = `${SPRINT_ID}.jsonl`;
    const recorded = await readFile(join(fixtureRoot, 'recorded/sprint', ledger), 'utf8');
    const liveLedger = join(api.project.root, 'development/sprints', ledger);
    const original = await readFile(liveLedger);
    try {
      // The first task's completion makes the dependent task ready for the start and hold controls.
      await writeFile(liveLedger, recorded.split('\n').slice(0, 6).join('\n') + '\n');
      await vscode.commands.executeCommand(PANELS.sprint.refresh);
      const waiting = walk(tree).find(({ kind }) => kind === 'sprint-task-waiting');
      assert.ok(waiting);
      const copy = api.clipboard.count;
      await vscode.commands.executeCommand(SPRINT_COPY_ORDER_COMMAND, waiting);
      assert.equal(api.clipboard.count, copy + 1);
      assert.match(api.clipboard.text ?? '', /steward.*sprint.*go/);
      assert.ok(waiting.sprintTarget?.task && api.clipboard.text?.includes(waiting.sprintTarget.task));
      const task = walk(tree).find(({ sprintTarget, contexts }) => sprintTarget?.task && contexts?.includes('sprint-hold'));
      if (task) {
        const before = api.clipboard.count;
        await closeEditors();
        await vscode.commands.executeCommand('bioSteward.row.sprintHold', task);
        assert.equal(api.clipboard.count, before + 1);
        assert.match(api.clipboard.text ?? '', /steward.*sprint.*hold/);
        assert.equal(tabs().length, 0, 'Copying a hold command leaves the editor alone');
      }

      await writeFile(liveLedger, recorded);
      await vscode.commands.executeCommand(PANELS.sprint.refresh);
      assert.ok(walk(tree).some(({ kind }) => kind === 'sprint-check'));
      await walkTree(tree);
      await closeEditors();
      const difference = walk(tree).find(({ contexts }) => contexts?.includes('sprint-diff'));
      if (difference) {
        const before = api.clipboard.count;
        await vscode.commands.executeCommand('bioSteward.row.sprintDiff', difference);
        assert.equal(api.clipboard.count, before + 1);
        assert.match(api.clipboard.text ?? '', /git.*diff/);
        assert.equal(tabs().length, 0, 'Copying a diff command leaves the editor alone');
      }
    } finally {
      await closeEditors();
      await writeFile(liveLedger, original);
      await vscode.commands.executeCommand(PANELS.sprint.refresh);
    }
  });

  it('test_s111_e2_applies_the_guard_to_direct_work_decisions_and_handoff_commands', async function () {
    if (profile !== 'walk-cockpit') this.skip();
    const project = api.project;
    const config = join(project.root, 'steward.toml');
    const original = await readFile(config, 'utf8');
    const path = '.steward/row-private-notes.md';
    const file = join(project.root, path);
    const contents = 'This is the fixture machine record.';
    await mkdir(dirname(file), { recursive: true });
    await writeFile(file, contents);
    await writeFile(config, original + `\n[session]\nhandoff = "${path}"\n`);
    const state: ProjectState = {
      ...project.state,
      board: { kind: 'ready', doc: { schema: 'steward.task_board/0.1', board: null, tasks: [
        { id: 'fixture-row', path, status: 'open', closed: false, archived: false },
      ] } },
      decisions: { kind: 'ready', settings: { source: 'integrity.decisions', patterns: [path] },
        logs: [{ path, exists: true }], unmatched: [], more: 0 },
    };
    Object.defineProperty(project, 'state', { configurable: true, value: state });
    try {
      for (const [command, input] of [
        ['bioSteward.tasks.openFile', { root: project.root, path: file }],
        ['bioSteward.decisions.open', project.root],
        ['bioSteward.resume', project.root],
      ] as const) {
        await closeEditors();
        const before = warnings.length;
        const opened = await vscode.commands.executeCommand<vscode.Uri>(command, input);
        assert.equal(opened.scheme, DETAILS_SCHEME, command);
        await documentDestination(opened, undefined, basename(file));
        assert.ok(!api.details.summaryHtml?.includes(contents));
        assert.deepEqual(warnings.slice(before), [], command);
        assertSafeEditors();
      }
    } finally {
      Reflect.deleteProperty(project, 'state');
      await writeFile(config, original);
      await closeEditors();
    }
  });

  it('test_s111_e2_guards_opens_reveals_and_native_diagnostic_links', async function () {
    if (profile !== 'walk-cockpit') this.skip();
    const { root } = api.project;
    const readable = 'row-notes.md';
    const machine = ['fixtures/report.json', 'row-evidence.JSONL', 'row-evidence.lock', 'row-evidence.schema.json', '.steward/internal/notes.md'];
    for (const path of [readable, ...machine]) {
      await mkdir(dirname(join(root, path)), { recursive: true });
      await writeFile(join(root, path), '# Recorded notes\n\nA readable source line.\n');
    }
    const report = JSON.parse(await readFile(join(fixtureRoot, 'fixtures/reports/geo.json'), 'utf8')) as Report;
    const [finding] = report.verdict.results;
    finding.status = 'FAIL';
    finding.reason = 'The recorded check found an incomplete entry.';
    finding.details = [readable, ...machine].map((path) => ({ path, line: 3, message: `Review the entry in ${path}.` }));
    finding.evidence = [readable, ...machine].map((path) => ({ path, sha256: '0'.repeat(64) }));
    const reportFile = join(root, 'walk-check-report.json');
    await writeFile(reportFile, JSON.stringify(report));
    assert.equal(await api.project.showReportFile(reportFile), true);
    const published = () => vscode.languages.getDiagnostics().filter(([, diagnostics]) =>
      diagnostics.some(({ message }) => message.includes(finding.reason)));
    await until(() => published().some(([uri]) => uri.scheme === PROBLEM_SCHEME), 'Machine evidence should have a readable Problems target');
    const feedback = published();
    const source = feedback.find(([uri]) => uri.fsPath === join(root, readable));
    assert.equal(source?.[1][0].range.start.line, 2);
    assert.ok(feedback.every(([uri, diagnostics]) => !machineUri(uri) && diagnostics.every(({ relatedInformation }) =>
      relatedInformation?.every(({ location }) => !machineUri(location.uri)))));
    const virtual = feedback.find(([uri]) => uri.scheme === PROBLEM_SCHEME);
    assert.ok(virtual);
    try {
      // A re-read of the project gives the finding a new address; the old one then says that the finding has changed.
      let summary = await vscode.window.showTextDocument(virtual[0]);
      for (let tries = 0; tries < 5 && !summary.document.getText().includes(finding.reason); tries++) {
        assert.match(summary.document.getText(), /^This finding has changed\./);
        await until(() => published().some(([uri]) => uri.scheme === PROBLEM_SCHEME && uri.toString() !== summary.document.uri.toString()),
          'A changed finding should have a new readable Problems target');
        const next = published().find(([uri]) => uri.scheme === PROBLEM_SCHEME && uri.toString() !== summary.document.uri.toString());
        assert.ok(next);
        summary = await vscode.window.showTextDocument(next[0]);
      }
      assert.ok(summary.document.getText().includes(finding.reason), summary.document.getText());
      for (const path of machine) assert.ok(summary.document.getText().includes(path));

      // Use a mounted source tree so each command carries a row recognised by the same resolver as a normal click.
      const tree = api.today.tree;
      const sources: ViewNode[] = machine.map((path) => ({ id: path, label: path, kind: 'today-item', root, path, command: 'openFile' }));
      for (const row of sources) {
        for (const id of ['bioSteward.row.open', 'bioSteward.row.openText', 'bioSteward.row.reveal']) {
          await closeEditors();
          tree.set(sources);
          const opened = await vscode.commands.executeCommand<vscode.Uri>(id, row);
          assert.equal(opened.scheme, DETAILS_SCHEME);
          await documentDestination(opened, undefined, basename(row.path!));
          assert.match(api.details.summaryHtml ?? '', /This file stores data for the command-line tool/);
          assertSafeEditors();
        }
        const raw = links(api.details.summaryHtml).find(({ title }) => title === 'Open raw file');
        assert.ok(raw);
        const opened = await execute(raw) as vscode.Uri;
        assert.equal(opened.fsPath, join(root, row.path!));
        assert.equal(vscode.window.activeTextEditor?.document.uri.toString(), opened.toString());
      }
    } finally {
      await closeEditors();
    }
  });
});
