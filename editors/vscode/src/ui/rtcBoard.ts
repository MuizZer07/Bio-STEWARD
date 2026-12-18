import * as vscode from 'vscode';
import { commands } from '../cli/commands';
import { parseRtcBoard, rtcBoardHtml } from '../model/rtcBoard';
import type { Project } from '../project';

export class RtcBoardView implements vscode.WebviewViewProvider, vscode.Disposable {
  #view?: vscode.WebviewView;
  #sequence = 0;
  constructor(private readonly active: () => Project | undefined, private readonly trusted: () => boolean) {}
  resolveWebviewView(view: vscode.WebviewView): void {
    this.#view = view;
    view.webview.options = { enableScripts: false, localResourceRoots: [] };
    view.webview.html = rtcBoardHtml();
    view.onDidChangeVisibility(() => { if (view.visible) void this.refresh(); });
    view.onDidDispose(() => { if (this.#view === view) this.#view = undefined; });
    void this.refresh();
  }
  async refresh(): Promise<void> {
    const view = this.#view;
    if (!view?.visible) return;
    const mine = ++this.#sequence;
    const project = this.active();
    if (!project || !this.trusted()) { view.webview.html = rtcBoardHtml(undefined, 'Trust and select a project to read the board.'); return; }
    view.webview.html = rtcBoardHtml(undefined, 'Reading run slots…');
    const result = await project.rowRead(commands.rtcStatus());
    if (mine !== this.#sequence || view !== this.#view || !this.trusted() || project !== this.active()) return;
    const board = result?.kind === 'completed' && result.exitCode === 0 ? parseRtcBoard(result.stdout) : undefined;
    view.webview.html = rtcBoardHtml(board, 'RTC board unavailable. Update the CLI to 1.3 or check the command-line tool.');
  }
  dispose(): void { this.#sequence++; this.#view = undefined; }
}
