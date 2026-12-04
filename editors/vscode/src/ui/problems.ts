import { createHash } from 'node:crypto';
import * as vscode from 'vscode';
import { isRuleId } from '../cli/commands';
import { isMachineEvidence, projectFiles, resultAnchors, severityFor, type Severity, type UnknownSeverity } from '../model/findings';
import { gateTags, type LoadedReport } from '../model/views';
import { commandUri, EXPLAIN_COMMAND } from './explain';

export const DIAGNOSTIC_SOURCE = 'Bio-STEWARD';
const SEVERITY: Record<Severity, vscode.DiagnosticSeverity> = {
  error: vscode.DiagnosticSeverity.Error,
  warning: vscode.DiagnosticSeverity.Warning,
  information: vscode.DiagnosticSeverity.Information,
};

export const PROBLEM_SCHEME = 'bio-steward-finding';

export class ProblemDocuments implements vscode.TextDocumentContentProvider, vscode.Disposable {
  readonly #documents = new Map<string, ReadonlyMap<string, string>>();
  readonly #provider = vscode.workspace.registerTextDocumentContentProvider(PROBLEM_SCHEME, this);

  set(root: vscode.Uri, documents: ReadonlyMap<string, string>): void {
    const key = root.toString();
    if (documents.size) this.#documents.set(key, documents);
    else this.#documents.delete(key);
  }

  provideTextDocumentContent(uri: vscode.Uri): string {
    return this.#documents.get(uri.query)?.get(uri.toString()) ?? 'This finding has changed. Open Checks to see the current results.';
  }

  dispose(): void {
    this.#provider.dispose();
    this.#documents.clear();
  }
}

export class ProblemsView implements vscode.Disposable {
  readonly #collection = vscode.languages.createDiagnosticCollection('bioSteward');
  #published = new Map<string, vscode.Uri>();
  #generation = 0;
  #report: LoadedReport | undefined;
  #unknown: UnknownSeverity | undefined;

  constructor(private readonly root: vscode.Uri, private readonly documents: ProblemDocuments) {}

  async update(loaded: LoadedReport | undefined, unknown: UnknownSeverity): Promise<void> {
    if (loaded === this.#report && unknown === this.#unknown) return;
    this.#report = loaded;
    this.#unknown = unknown;
    const generation = ++this.#generation;
    const next = new Map<string, [vscode.Uri, vscode.Diagnostic[]]>();
    const summaries = new Map<string, string>();
    if (loaded) {
      const file = projectFiles(this.root.fsPath);
      const uriFor = (path: string) => vscode.Uri.joinPath(this.root, path);
      const machine = (path: string) => isMachineEvidence(path, this.root.fsPath);
      for (const result of loaded.report.verdict.results) {
        if (generation !== this.#generation) return;
        const severity = severityFor(result.status, unknown);
        if (!severity) continue;
        const anchored = await resultAnchors(result, async (path) => {
          const resolved = await file(path);
          return resolved && (machine(path) ? path : resolved);
        });

        const tags = gateTags(loaded.report, result, loaded.partial);
        if (loaded.freshness !== 'fresh') tags.push(loaded.freshness === 'stale' ? 'check is out of date' : 'check may be out of date');
        const message = [result.reason, ...tags].join(' · ');
        const evidence = await Promise.all(result.evidence.map(async ({ path }) => ({
          path, resolved: await file(path),
        })));
        let findingUri: vscode.Uri | undefined;
        const addSummary = () => {
          if (findingUri) return findingUri;
          const title = result.name.replace(/[._]+/g, ' ').replace(/\s+/g, ' ').trim() || 'Check finding';
          const locations = result.details.flatMap(({ path, line, message }) => typeof path === 'string'
            ? [`${path}${typeof line === 'number' ? ` at line ${line}` : ''}.${typeof message === 'string' ? ` ${message}` : ''}`] : []);
          const files = evidence.map(({ path }) => `The check recorded evidence in ${path}.`);
          const summary = [title, message, ...new Set([...locations, ...files]),
            'Open Checks to review this finding or select its rule code for an explanation.'].join('\n\n');
          findingUri = vscode.Uri.from({
            scheme: PROBLEM_SCHEME,
            path: `/${title.replace(/[^\p{L}\p{N} ._-]/gu, ' ').slice(0, 80)}.txt`,
            query: this.root.toString(), fragment: createHash('sha256').update(summary).digest('hex'),
          });
          summaries.set(findingUri.toString(), summary);
          return findingUri;
        };
        const related = evidence.flatMap(({ path, resolved }) => {
          if (!resolved) return [];
          const uri = machine(path) || machine(resolved) ? addSummary() : uriFor(resolved);
          return [new vscode.DiagnosticRelatedInformation(new vscode.Location(uri, new vscode.Position(0, 0)), path)];
        });
        const targets = anchored.map((anchor) => machine(anchor.path)
          ? { ...anchor, uri: addSummary(), line: 1 } : { ...anchor, uri: uriFor(anchor.path) });
        if (!targets.length && findingUri) {
          targets.push({ path: '', uri: findingUri, line: 1 });
        }
        for (const anchor of targets) {
          const { uri } = anchor;
          const line = anchor.line - 1;
          const diagnostic = new vscode.Diagnostic(new vscode.Range(line, 0, line, 0), message, SEVERITY[severity]);
          diagnostic.source = DIAGNOSTIC_SOURCE;
          diagnostic.code = isRuleId(result.rule)
            ? { value: anchor.code ?? result.rule, target: commandUri(EXPLAIN_COMMAND, [result.rule, anchor.code]) }
            : result.rule;
          diagnostic.relatedInformation = related;
          const key = uri.toString();
          const entry = next.get(key);
          if (entry) entry[1].push(diagnostic);
          else next.set(key, [uri, [diagnostic]]);
        }
      }
    }
    if (generation !== this.#generation) return;
    const batch: [vscode.Uri, vscode.Diagnostic[] | undefined][] = [...next.values()];
    for (const [key, uri] of this.#published) {
      if (!next.has(key)) batch.push([uri, undefined]);
    }
    this.documents.set(this.root, summaries);
    this.#collection.set(batch);
    this.#published = new Map([...next].map(([key, [uri]]) => [key, uri]));
  }

  dispose(): void {
    this.#generation++;
    this.#collection.dispose();
    this.documents.set(this.root, new Map());
  }
}
