import { createHash } from 'node:crypto';
import * as vscode from 'vscode';
import { escapeHtml } from '../model/events';

export const DETAILS_SCHEME = 'bio-steward-details';

export function isMarkdown(path: string): boolean {
  return /\.(md|markdown|mdown|mkd|mkdn)$/i.test(path);
}

export async function openFile(uri: vscode.Uri, asText = false, line?: number): Promise<vscode.Uri> {
  if (!asText && isMarkdown(uri.path)) {
    await vscode.commands.executeCommand('markdown.showPreview', uri, { line: line === undefined ? undefined : line - 1 });
  } else {
    const selection = line === undefined ? undefined : new vscode.Range(line - 1, 0, line - 1, 0);
    await vscode.window.showTextDocument(uri, { preview: true, selection });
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

  // E02: a project file as committed (an older handoff, from `steward session history --show COMMIT`), shown as
  // the file itself in a read-only document: Markdown in preview, or as text.
  showCommitted(title: string, text: string, asText = false): Promise<vscode.Uri> {
    return this.#preview(title, text, asText);
  }

  showReviewLetter(round: string, letter: string): Promise<vscode.Uri> {
    return this.#preview(`Response letter ${round}`, `# Response letter\n\n${literalBlock(letter)}\n`);
  }

  #preview(title: string, markdown: string, asText = false): Promise<vscode.Uri> {
    const key = createHash('sha256').update(markdown).digest('hex');
    const name = title.replace(/[^\p{L}\p{N} ._-]/gu, ' ').trim().slice(0, 80) || 'Details';
    const uri = vscode.Uri.from({ scheme: DETAILS_SCHEME, path: `/${name}.md`, query: key });
    this.#texts.delete(uri.toString());
    this.#texts.set(uri.toString(), markdown);
    if (this.#texts.size > 64) this.#texts.delete(this.#texts.keys().next().value!);
    return openFile(uri, asText);
  }

  dispose(): void {
    this.#provider.dispose();
    this.#texts.clear();
  }
}
