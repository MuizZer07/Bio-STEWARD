import { commands, type Disposable } from 'vscode';
import { toolView } from '../model/cockpit';
import { blackoutRemaining, workerAvailabilityNodes } from '../model/workerAvailability';
import type { Project } from '../project';
import { NodeTree } from './tree';

export class WorkerAvailabilityView implements Disposable {
  readonly tree = new NodeTree();
  readonly view = this.tree.createView(toolView('workerAvailability'));
  #timer?: ReturnType<typeof setTimeout>;
  #project?: Project;
  #trusted?: boolean;
  readonly #expiryRefreshes = new WeakMap<Project, Set<string>>();

  update(project: Project | undefined, trusted: boolean): void {
    this.#project = project;
    if (this.#trusted !== trusted) {
      this.#trusted = trusted;
      void commands.executeCommand('setContext', 'bioSteward.workerAvailabilityAccess', trusted ? '' : 'untrusted');
    }
    this.#render();
  }

  #render(): void {
    clearTimeout(this.#timer);
    const project = this.#project;
    const cli = project?.state.cli.kind;
    const state = cli === 'ready' ? project?.state.workerAvailability
      : cli === 'too-old' ? { kind: 'update-cli' as const }
      : cli === 'detecting' ? { kind: 'loading' as const } : { kind: 'unavailable' as const };
    const now = performance.now();
    this.view.description = this.#trusted ? project?.name : undefined;
    this.tree.set(workerAvailabilityNodes(state, project?.root, this.#trusted === true, now));
    if (!project || !this.#trusted || !this.view.visible || (state?.kind !== 'ready' && state?.kind !== 'stale')) return;

    const refreshed = this.#expiryRefreshes.get(project) ?? new Set<string>();
    const current = new Set<string>();
    let nextTick = Infinity;
    let refresh = false;
    for (const row of state.doc.blackouts) {
      const key = JSON.stringify([row.id, row.expires]);
      if (refreshed.has(key)) current.add(key);
      const remaining = blackoutRemaining(state, row, now);
      if (remaining > 0) nextTick = Math.min(nextTick, remaining, 1000);
      else if (state.kind === 'ready' && row.state === 'BLACKOUT' && !current.has(key)) {
        current.add(key);
        refresh = true;
      }
    }
    this.#expiryRefreshes.set(project, current);
    if (Number.isFinite(nextTick)) this.#timer = setTimeout(() => this.#render(), Math.max(1, nextTick));
    if (refresh) void project.refreshWorkerAvailability();
  }

  dispose(): void {
    clearTimeout(this.#timer);
    this.view.dispose();
    this.tree.dispose();
  }
}
