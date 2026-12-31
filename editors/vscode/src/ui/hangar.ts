import * as vscode from 'vscode';
import { commands } from '../cli/commands';
import { toolWords } from '../cli/passkey';
import type { RunResult } from '../cli/runner';
import {
  HANGAR_ACT, HANGAR_SINCE, HANGAR_VIEW, hangarDialog, hangarHtml, hangarOff, isHangarAction, isModuleId, manualHtml, parseHangar, parseManual,
  type HangarAction, type HangarDialog, type HangarDocument, type HangarManual, type HangarVerb,
} from '../model/hangar';
import { cliAtLeast } from '../model/rtcBoard';
import type { Project } from '../project';

export { HANGAR_ACT, HANGAR_VIEW };
export const HANGAR_REFRESH = 'bioSteward.hangar.refresh';
export const HANGAR_FIND = 'bioSteward.hangar.find';

// Replaced only through the test API.
export interface HangarPrompts {
  confirm(dialog: HangarDialog, everything: string): Promise<boolean>;
  tell(message: string, warning?: boolean): void;
  // "Not for me" is one click; the way back stands beside the message.
  undo(message: string): Promise<boolean>;
  copy(text: string): Promise<void>;
  pick(doc: HangarDocument): Promise<string | undefined>;
}

export const hangarPrompts: HangarPrompts = {
  async confirm(dialog, everything) {
    const more = 'Show Everything';
    const answer = await vscode.window.showInformationMessage(dialog.title, { modal: true, detail: dialog.detail }, dialog.yes, ...(dialog.long ? [more] : []));
    if (answer !== more) return answer === dialog.yes;
    // Nobody can scroll behind a box, so reading ends this round; the next click asks again.
    const document = await vscode.workspace.openTextDocument({ content: everything, language: 'markdown' });
    await vscode.window.showTextDocument(document, { preview: true });
    void vscode.window.showInformationMessage(`Nothing was written. When you have read it, click the same button in the Hangar again and choose ${dialog.yes}.`);
    return false;
  },
  tell: (message, warning) => { void (warning ? vscode.window.showWarningMessage(message) : vscode.window.showInformationMessage(message)); },
  undo: async (message) => await vscode.window.showInformationMessage(message, 'Undo') === 'Undo',
  copy: async (text) => { await vscode.env.clipboard.writeText(text); },
  pick: async (doc) => (await vscode.window.showQuickPick(doc.modules.map((m) => ({ label: m.name, description: m.on ? 'on' : '', detail: m.line, id: m.id })),
    { title: 'Hangar: find a tool', placeHolder: 'Type what you want to do', matchOnDetail: true }))?.id,
};

const ok = (result: RunResult | undefined): string | undefined => result?.kind === 'completed' && result.exitCode === 0 ? result.stdout : undefined;
const why = (result: RunResult | undefined): string => (result?.kind === 'completed' && toolWords(result.stderr)) || 'the command-line tool did not finish';

export class HangarView implements vscode.WebviewViewProvider, vscode.Disposable {
  #view?: vscode.WebviewView;
  #manual?: vscode.WebviewPanel;
  #sequence = 0;
  #busy = false;
  // What the section and the manual page show now: a link of an earlier drawing, or of another project, does nothing.
  #shown?: { readonly number: number; readonly project: Project; readonly doc: HangarDocument };
  #page?: { readonly number: number; readonly project: Project; readonly manual: HangarManual };
  html = hangarHtml(undefined, 0);
  prompts: HangarPrompts = hangarPrompts;

  constructor(private readonly active: () => Project | undefined, private readonly trusted: () => boolean) {}

  get document(): HangarDocument | undefined { return this.#shown?.doc; }
  get manualHtml(): string | undefined { return this.#manual?.webview.html; }

  resolveWebviewView(view: vscode.WebviewView): void {
    this.#view = view;
    view.webview.options = { enableScripts: false, enableCommandUris: [HANGAR_ACT], localResourceRoots: [] };
    view.webview.html = this.html;
    view.onDidChangeVisibility(() => { if (view.visible) void this.refresh(); });
    view.onDidDispose(() => { if (this.#view === view) this.#view = undefined; });
    void this.refresh();
  }

  #draw(doc: HangarDocument | undefined, message?: string): void {
    this.html = hangarHtml(doc, this.#sequence, message);
    if (this.#view) this.#view.webview.html = this.html;
  }

  /** `quiet`: a change of the project's CLI; a hidden section waits until it is opened. */
  async refresh(quiet = false): Promise<void> {
    if (quiet && !this.#view?.visible) return;
    const mine = ++this.#sequence;
    const project = this.active();
    const before = this.#shown?.project === project ? this.#shown?.doc : undefined;
    this.#shown = undefined;
    if (!project || !this.trusted()) return this.#draw(undefined, 'Trust and select a project to see its tools.');
    if (project.state.cli.kind !== 'ready') return this.#draw(undefined, 'Looking for the command-line tool…');
    if (!cliAtLeast(project.state.cli, '1.8.0')) return this.#draw(undefined, HANGAR_SINCE);
    if (!before) this.#draw(undefined);
    const result = await project.rowRead(commands.hangar());
    if (mine !== this.#sequence || !this.trusted() || project !== this.active()) return;
    const doc = parseHangar(ok(result) ?? '');
    if (doc) this.#shown = { number: mine, project, doc };
    this.#draw(doc, `The Hangar cannot be shown: ${why(result)}.`);
  }

  async find(): Promise<void> {
    if (!this.#shown) await this.refresh();
    const shown = this.#shown;
    if (!shown) return this.prompts.tell('The Hangar has nothing to show for this project yet. Open its section to see why.', true);
    const id = await this.prompts.pick(shown.doc);
    if (isModuleId(id)) await this.#open(shown.project, id);
  }

  async act(action: unknown, id: unknown, number: unknown): Promise<void> {
    if (!isHangarAction(action) || !isModuleId(id) || this.#busy || !this.trusted()) return;
    const at = this.#shown?.number === number ? this.#shown : this.#page && this.#page.number === number && this.#page.manual.id === id ? this.#page : undefined;
    if (!at || at.project !== this.active()) return;
    this.#busy = true;
    try {
      await this.#act(at.project, action, id);
    } finally {
      this.#busy = false;
    }
  }

  async #act(project: Project, action: HangarAction, id: string): Promise<void> {
    if (action === 'find') return this.find();
    if (action === 'manual') return this.#open(project, id);
    if (action === 'copy') {
      if (this.#page?.manual.id !== id) return;
      await this.prompts.copy(this.#page.manual.say);
      return this.prompts.tell('Copied. Paste it into the chat with your agent.');
    }
    if (action === 'no' || action === 'undo') {
      const done = await project.hangarWrite(commands.hangarMute(id, action === 'undo'), () => this.#same(project));
      if (ok(done) === undefined) return this.prompts.tell(`Nothing was changed: ${why(done)}.`, true);
      await this.#after(project);
      if (action === 'no') void this.prompts.undo(id === 'all' ? 'No suggestions are shown in this project any more.' : 'This is not suggested here any more.')
        .then((back) => back ? this.#act(project, 'undo', id) : undefined);
      return;
    }
    return this.#change(project, action, id);
  }

  #same(project: Project): boolean { return this.trusted() && project === this.active(); }

  async #change(project: Project, verb: HangarVerb, id: string): Promise<void> {
    const plan = await project.rowRead(commands.hangarPlan(verb, id));
    const words = ok(plan);
    if (!this.#same(project)) return;
    if (words === undefined) return this.prompts.tell(`Nothing was changed: ${why(plan)}.`, true);
    const name = this.document?.modules.find((m) => m.id === id)?.name ?? this.#page?.manual.name ?? id;
    const dialog = hangarDialog(verb, name, words);
    if (!dialog) return this.prompts.tell(`${name}: there is nothing to change here. ${words.trim().split('\n').slice(1).join(' ')}`.trim());
    if (!await this.prompts.confirm(dialog, words)) return;
    // The files may have changed while the question stood there: the CLI writes what was agreed to, or nothing.
    const done = await project.hangarWrite(commands.hangarDo(verb, id, dialog.plan), () => this.#same(project));
    if (ok(done) === undefined) this.prompts.tell(done.kind === 'completed' ? `This did not finish: ${why(done).replace(/\.$/, '')}.`
      : done.kind === 'unconfirmed' ? 'Nothing was changed: the project changed while you were reading.' : 'This did not finish. Look at your uncommitted changes.', true);
    else this.prompts.tell(verb === 'on' ? `${name} is on. The new files are uncommitted changes.` : verb === 'off' ? hangarOff(name, words)
      : `Copied into ${name}. Your own file stayed as it is; the new lines are uncommitted changes.`);
    await this.#after(project);
  }

  async #after(project: Project): Promise<void> {
    await Promise.all([this.refresh(), project.state.next ? project.refreshNext() : undefined]);
    if (this.#manual && this.#page?.project === project) await this.#open(project, this.#page.manual.id, true);
  }

  async #open(project: Project, id: string, keep = false): Promise<void> {
    const result = await project.rowRead(commands.hangarManual(id));
    if (!this.#same(project)) return;
    const manual = parseManual(ok(result) ?? '');
    if (!manual) return this.prompts.tell(`This page cannot be shown: ${why(result)}.`, true);
    if (!this.#manual) {
      const panel = this.#manual = vscode.window.createWebviewPanel('bioSteward.hangarManual', manual.name, vscode.ViewColumn.Active,
        { enableScripts: false, enableCommandUris: [HANGAR_ACT], localResourceRoots: [] });
      panel.onDidDispose(() => { this.#manual = undefined; this.#page = undefined; });
    } else if (!keep) this.#manual.reveal();
    // Its own number, below zero: never the number of a drawing of the section.
    this.#page = { number: -(++this.#pages), project, manual };
    this.#manual.title = manual.name;
    this.#manual.webview.html = manualHtml(manual, this.#page.number);
  }
  #pages = 0;

  dispose(): void { this.#sequence++; this.#view = undefined; this.#manual?.dispose(); }
}
