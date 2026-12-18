import * as vscode from 'vscode';
import { checkAge, verdict } from '../model/cockpit';
import type { ProjectState } from '../model/views';

interface StatusBarView {
  readonly text: string;
  readonly tooltip: readonly string[];
  readonly accessibility: string;
}

export class VerdictStatusBar implements vscode.Disposable {
  readonly #item = vscode.window.createStatusBarItem('bioSteward.verdict', vscode.StatusBarAlignment.Left, 50);
  #view: StatusBarView | undefined;
  #last: { state: ProjectState; project: string } | undefined;
  readonly #ticker = setInterval(() => this.#updateTooltip(), 60_000);

  get view(): StatusBarView | undefined {
    return this.#view;
  }

  get text(): string {
    return this.#view?.text ?? '';
  }

  update(state: ProjectState | undefined, project?: string, gate?: string): void {
    if (!state || !project) {
      this.#last = undefined;
      this.#view = undefined;
      this.#item.hide();
      return;
    }
    this.#last = { state, project };
    const { words, icon, tone } = verdict(state, gate);
    this.#view = {
      text: `$(${icon}) ${words}`,
      tooltip: [],
      accessibility: `Bio-STEWARD: ${words}, ${project}`,
    };
    this.#item.name = 'Bio-STEWARD';
    this.#item.command = words === 'command-line tool not found'
      ? { command: 'bioSteward.today.focus', title: 'Open Today' }
      : { command: 'bioSteward.showOverview', title: 'Open Checks' };
    this.#item.text = this.#view.text;
    this.#updateTooltip();
    this.#item.accessibilityInformation = { label: this.#view.accessibility };
    this.#item.backgroundColor = tone ? new vscode.ThemeColor(`statusBarItem.${tone}Background`) : undefined;
    this.#item.show();
  }

  #updateTooltip(): void {
    if (!this.#last || !this.#view) return;
    const { state, project } = this.#last;
    const tooltip = [project, checkAge(state) ?? 'Not checked yet.', 'A PASS means declared checks held. Scientific validity is outside these checks.'];
    this.#view = { ...this.#view, tooltip };
    this.#item.tooltip = tooltip.join('\n');
  }

  dispose(): void {
    clearInterval(this.#ticker);
    this.#item.dispose();
  }
}
