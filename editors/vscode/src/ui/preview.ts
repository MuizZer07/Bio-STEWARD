import { createHash, randomUUID } from 'node:crypto';
import * as vscode from 'vscode';
import { escapeHtml } from '../model/events';
import { scriptFreeStyle } from '../model/webviewStyle';
import type { Project } from '../project';

const DETAILS_ACTION = 'bioSteward.details.openSource';
export type ProjectFileOpener = (project: Project, path: string) => Promise<vscode.Uri | undefined>;
export type SourceLink = { readonly label: string; readonly open: () => Thenable<unknown> };

export const DETAILS_SCHEME = 'bio-steward-details';

export function isMarkdown(path: string): boolean {
  return /\.(md|markdown|mdown|mkd|mkdn)$/i.test(path);
}

export async function openFile(uri: vscode.Uri, asText = false, line?: number): Promise<vscode.Uri> {
  if (!asText && isMarkdown(uri.path)) {
    await vscode.commands.executeCommand('markdown.showPreview', uri, { line: line === undefined ? undefined : line - 1 });
  } else {
    const selection = line === undefined ? undefined : new vscode.Range(line - 1, 0, line - 1, 0);
    try {
      await vscode.window.showTextDocument(uri, { preview: true, selection });
    } catch {
      // A binary file (a data file a check names, for example) has no text editor: VS Code's own editor explains it.
      await vscode.commands.executeCommand('vscode.open', uri, { preview: true });
    }
  }
  return uri;
}

// Treat every report field as literal text. Indented code blocks cannot contain active links, HTML or images.
function literalBlock(text: string): string {
  // eslint-disable-next-line no-control-regex -- remove terminal control characters while retaining tabs and line breaks.
  return text.replace(/[\x00-\x08\x0b-\x1f\x7f]/g, ' ').split('\n').map((line) => `    ${line}`).join('\n');
}

export class DetailsView implements vscode.TextDocumentContentProvider, vscode.Disposable {
  readonly #texts = new Map<string, string>();
  readonly #provider = vscode.workspace.registerTextDocumentContentProvider(DETAILS_SCHEME, this);

  #panel?: vscode.WebviewPanel;
  #actions = new Map<string, SourceLink>();
  readonly #command = vscode.commands.registerCommand(DETAILS_ACTION, (id: unknown) => {
    if (typeof id === 'string') return this.#actions.get(id)?.open();
    return undefined;
  });

  get summaryHtml(): string | undefined {
    return this.#panel?.webview.html;
  }

  provideTextDocumentContent(uri: vscode.Uri): string {
    return this.#texts.get(uri.toString()) ?? '';
  }

  async show(title: string, source: string, meaning: string, next: string): Promise<vscode.Uri> {
    // Escape a report title before placing it outside a literal block.
    const heading = escapeHtml(title.replace(/\s+/g, ' ').trim().replace(/[\\`*_[\]~#!]/g, '\\$&'));
    const markdown = [
      `# ${heading || 'Details'}`, '## Item', literalBlock(title), '## Source', literalBlock(source),
      '## What it means', literalBlock(meaning), '## Next step', literalBlock(next),
    ].join('\n\n') + '\n';
    return this.#preview(title, markdown);
  }

  showSummary(title: string, lines: readonly (string | SourceLink)[], source?: SourceLink | readonly SourceLink[]): vscode.Uri {
    if (!this.#panel) {
      const panel = this.#panel = vscode.window.createWebviewPanel('bioSteward.rowSummary', title, vscode.ViewColumn.Active, {
        enableScripts: false, enableCommandUris: [DETAILS_ACTION], localResourceRoots: [],
      });
      panel.onDidDispose(() => { this.#panel = undefined; this.#actions.clear(); });
    }
    this.#actions.clear();
    const visible = (value: string) => value.replace(/\p{Bidi_Control}/gu, (character) =>
      `\\u{${character.codePointAt(0)?.toString(16)}}`);
    const links = !source ? [] : 'open' in source ? [source] : source;
    const content = [...lines, ...links];
    const body = content.map((entry) => {
      if (typeof entry === 'string') return `<p>${escapeHtml(visible(entry)).replace(/\n/g, '<br>')}</p>`;
      const id = randomUUID();
      this.#actions.set(id, entry);
      return `<p><a href="command:${DETAILS_ACTION}?${encodeURIComponent(JSON.stringify([id]))}">${escapeHtml(visible(entry.label))}</a></p>`;
    }).join('');
    this.#panel.title = visible(title);
    this.#panel.webview.html = `<!doctype html><html lang="en"><head><meta charset="utf-8">${scriptFreeStyle()}</head><body>`
      + `<h1>${escapeHtml(visible(title))}</h1>`
      + body + '</body></html>';
    this.#panel.reveal();
    return this.remember(title, [title, ...content.map((entry) => typeof entry === 'string' ? entry : entry.label)]
      .map((value) => literalBlock(visible(value))).join('\n\n'));
  }

  // A saved handoff or a run log in a read-only document.
  showSavedText(title: string, text: string, asText = false): Promise<vscode.Uri> {
    return this.#preview(title, text, asText);
  }

  showReviewLetter(round: string, letter: string): Promise<vscode.Uri> {
    return this.#preview(`Response letter ${round}`, `# Response letter\n\n${literalBlock(letter)}\n`);
  }

  #preview(title: string, markdown: string, asText = false): Promise<vscode.Uri> {
    return openFile(this.remember(title, markdown), asText);
  }

  remember(title: string, markdown: string): vscode.Uri {
    const key = createHash('sha256').update(markdown).digest('hex');
    const name = title.replace(/[^\p{L}\p{N} ._-]/gu, ' ').trim().slice(0, 80) || 'Details';
    const uri = vscode.Uri.from({ scheme: DETAILS_SCHEME, path: `/${name}.md`, query: key });
    this.#texts.delete(uri.toString());
    this.#texts.set(uri.toString(), markdown);
    if (this.#texts.size > 64) this.#texts.delete(this.#texts.keys().next().value!);
    return uri;
  }

  dispose(): void {
    this.#panel?.dispose();
    this.#command.dispose();
    this.#provider.dispose();
    this.#texts.clear();
  }
}
