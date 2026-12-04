import { scriptFreeStyle } from '../model/webviewStyle';
import * as vscode from 'vscode';
import { isRuleId, type Rule } from '../cli/commands';
import { resultCode } from '../model/findings';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';

export const EXPLAIN_COMMAND = 'bioSteward.explainRule';
export const COPY_EXPLAIN_COMMAND = 'bioSteward.copyExplainCommand';

export function commandUri(command: typeof EXPLAIN_COMMAND | typeof COPY_EXPLAIN_COMMAND, args: readonly unknown[]): vscode.Uri {
  return vscode.Uri.from({ scheme: 'command', path: command, query: JSON.stringify(args) });
}

export function escapeHtml(text: string): string {
  return text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
}

function checkName(name: string): string {
  const words = name.replace(/[._]+/g, ' ').trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

interface CheckChoice extends vscode.QuickPickItem {
  readonly rule: Rule;
}

function catalogue(stdout: string): CheckChoice[] {
  try {
    const doc: unknown = JSON.parse(stdout);
    if (!doc || typeof doc !== 'object' || !('schema' in doc) || doc.schema !== 'steward.explain/0.1'
      || !('rules' in doc) || !Array.isArray(doc.rules)) return [];
    return doc.rules.flatMap((entry: unknown) => {
      if (!entry || typeof entry !== 'object' || !('rule' in entry) || !isRuleId(entry.rule)
        || !('name' in entry) || typeof entry.name !== 'string' || !entry.name.trim()) return [];
      return [{ rule: entry.rule, label: checkName(entry.name), description: entry.rule,
        detail: 'checks' in entry && typeof entry.checks === 'string' ? entry.checks : undefined }];
    });
  } catch {
    return [];
  }
}

export function explainHtml(rule: string, stdout: string, code?: string, name = rule): string {
  // Match a catalogue entry, so a mention of the code in an explanation is left alone.
  const lines = stdout.split('\n');
  const catalogue = lines.indexOf('Result codes:');
  const index = code && catalogue !== -1
    ? lines.findIndex((line, i) => i > catalogue && (line === `  ${code}` || line.startsWith(`  ${code}:`)))
    : -1;
  const content = lines.map((line, i) => i === index && code
    ? `  <mark>${escapeHtml(code)}</mark>${escapeHtml(line.slice(2 + code.length))}`
    : escapeHtml(line)).join('\n');
  const copy = escapeHtml(commandUri(COPY_EXPLAIN_COMMAND, [rule]).toString());
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
${scriptFreeStyle()}
<title>Bio-STEWARD Explain ${escapeHtml(name)}</title>
</head>
<body>
<h1>${escapeHtml(name)}</h1>
<a href="${copy}">Copy command</a>
<pre><span>${content}</span></pre>
</body>
</html>`;
}

export class ExplainView implements vscode.Disposable {
  #panel: vscode.WebviewPanel | undefined;
  #request: AbortController | undefined;

  // The active project (S2): explanations come from its CLI.
  constructor(private readonly activeProject: () => Project | undefined) {}

  private get project(): Project {
    const project = this.activeProject();
    if (!project) throw new Error('no project');
    return project;
  }

  get html(): string | undefined {
    return this.#panel?.webview.html;
  }

  // The webview's options (D2: exactly one enabled command URI, no scripts, no local resources), for the tests.
  get webviewOptions(): vscode.WebviewOptions | undefined {
    return this.#panel?.webview.options;
  }

  pickCheck(choices: readonly CheckChoice[]): Thenable<CheckChoice | undefined> {
    return vscode.window.showQuickPick(choices, {
      title: 'Explain a Check', placeHolder: 'Search check names or descriptions',
      matchOnDescription: true, matchOnDetail: true,
    });
  }

  async show(input?: unknown, code?: unknown): Promise<void> {
    if (!this.activeProject()?.state.trusted) return;
    const project = this.project;
    if (project.state.cli.kind !== 'ready') {
      void vscode.window.showWarningMessage('Bio-STEWARD: Install or update the command-line tool to view check explanations.');
      return;
    }
    const node = typeof input === 'object' && input !== null ? input as Partial<ViewNode> : undefined;
    this.#request?.abort();
    const request = this.#request = new AbortController();
    try {
      let rule = node ? node.ref?.rule : input;
      let chosen: CheckChoice | undefined;
      if (input === undefined) {
        const listed = await project.explain(undefined, request.signal);
        if (request.signal.aborted || this.activeProject() !== project || !project.state.trusted) return;
        const choices = listed?.kind === 'completed' && listed.exitCode === 0 ? catalogue(listed.stdout) : [];
        if (choices.length) {
          chosen = await this.pickCheck(choices);
          rule = chosen?.rule;
        } else {
          rule = (await vscode.window.showInputBox({
            title: 'Explain a Check', prompt: 'The check list is unavailable. Enter a check ID, such as R-01.',
            validateInput: (value) => isRuleId(value.trim()) ? undefined : 'Enter a check ID such as R-01.',
          }))?.trim();
        }
      }
      if (rule === undefined || request.signal.aborted || this.activeProject() !== project) return;
      if (!isRuleId(rule)) {
        void vscode.window.showWarningMessage('Enter a check ID such as R-01.');
        return;
      }
      await this.showRule(project, rule, resultCode(rule, node ? node.code : code), request, chosen?.label);
    } finally {
      if (this.#request === request) this.#request = undefined;
    }
  }

  private async showRule(project: Project, rule: Rule, highlight: string | undefined, request: AbortController, name?: string): Promise<void> {
    const result = await project.explain(rule, request.signal);
    if (request.signal.aborted || this.#request !== request || this.activeProject() !== project) return;
    if (!result || result.kind === 'cancelled' || result.kind === 'superseded' || result.kind === 'untrusted') return;
    if (result.kind !== 'completed' || result.exitCode !== 0 || !result.stdout.trim()) {
      const action = await vscode.window.showWarningMessage(`Bio-STEWARD: Could not explain ${rule}.`, 'Show Log');
      if (action) await vscode.commands.executeCommand('bioSteward.showLog');
      return;
    }
    if (!this.#panel) {
      const panel = vscode.window.createWebviewPanel('bioSteward.explain', '', vscode.ViewColumn.Beside, {
        enableCommandUris: [COPY_EXPLAIN_COMMAND],
        enableScripts: false,
        localResourceRoots: [],
      });
      this.#panel = panel;
      panel.onDidDispose(() => {
        this.#panel = undefined;
      });
    }
    const firstLine = result.stdout.split('\n', 1)[0];
    const printedName = firstLine.startsWith(`${rule} `) ? firstLine.slice(rule.length + 1).split(' (version ', 1)[0] : '';
    const title = name ?? (checkName(printedName) || 'Check explanation');
    this.#panel.title = title;
    this.#panel.webview.html = explainHtml(rule, result.stdout, highlight, title);
    this.#panel.reveal();
  }

  dispose(): void {
    this.#request?.abort();
    this.#panel?.dispose();
  }
}
