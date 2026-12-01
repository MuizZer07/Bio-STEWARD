import { scriptFreeStyle } from '../model/webviewStyle';
import { lstat, realpath } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import * as vscode from 'vscode';
import { guidedInitCommands, SKILL_KITS, type GuidedInitOptions } from '../cli/commands';
import { confinedPath } from '../cli/paths';
import { HARNESS_FOLDERS } from '../model/skills';
import type { Project } from '../project';
import { canInitialize } from '../projects';
import { escapeHtml } from './explain';

export const INIT_COMMAND = 'bioSteward.initialize';
export const INIT_WALKTHROUGH_COMMAND = 'bioSteward.openInitWalkthrough';
export const APPLY_INIT_COMMAND = 'bioSteward.applyInit';

const goals = ['reanalysis', 'benchmark', 'paper', 'agents', 'licence'] as const;
const profiles = [
  { label: 'exploratory', description: 'For early investigation and iteration.' },
  { label: 'confirmatory', description: 'For work with a predeclared plan and verification requirements.' },
] as const;
const harnesses = HARNESS_FOLDERS;

export async function pickInitOptions(root: string): Promise<GuidedInitOptions | undefined> {
  const selectedGoals = await vscode.window.showQuickPick(goals.map((label) => ({ label })), {
    title: 'Bio-STEWARD: Project goals', canPickMany: true, placeHolder: 'Select any goals, or continue without a goal',
  });
  if (!selectedGoals) return;
  const profile = await vscode.window.showQuickPick(profiles, { title: 'Bio-STEWARD: Project profile' });
  if (!profile) return;

  const candidates = await Promise.all(harnesses.map(async (label) => {
    const detected = await lstat(join(root, label, '..')).then((entry) => entry.isDirectory(), () => false);
    return { label, description: detected ? 'Harness folder detected' : undefined };
  }));
  const selected = await vscode.window.showQuickPick(candidates, {
    title: 'Bio-STEWARD: Agent Skills folders', canPickMany: true, placeHolder: 'Select folders, or continue without skills',
  });
  if (!selected) return;
  const skills = selected.map(({ label }) => label);
  if (skills.length > 1) {
    const primary = await vscode.window.showQuickPick(selected, {
      title: 'Bio-STEWARD: Primary skills folder', placeHolder: 'This folder holds the skills. Other selected folders link to it.',
    });
    if (!primary) return;
    skills.splice(skills.indexOf(primary.label), 1);
    skills.unshift(primary.label);
  }

  const selectedKits = skills.length ? await vscode.window.showQuickPick(SKILL_KITS.map((label) => ({ label })), {
    title: 'Bio-STEWARD: Skill kits', canPickMany: true, placeHolder: 'Select kits, or continue with the CLI defaults',
  }) : [];
  if (!selectedKits) return;
  return {
    goals: selectedGoals.map(({ label }) => label),
    profile: profile.label,
    skills,
    kits: selectedKits.map(({ label }) => label),
  };
}

async function initRoot(project: Project): Promise<string | undefined> {
  if (!project.state.trusted || !await canInitialize(project.root)) return;
  const root = await realpath(project.root);
  // These files can be read by the CLI even when the plan leaves them untouched.
  for (const name of ['.gitignore', 'AGENTS.md']) {
    if (!await confinedPath(root, name, true)) return;
  }
  return root;
}

async function planBlockReason(root: string, stdout: string): Promise<string | undefined> {
  if (/^would update\s/m.test(stdout)) return 'This plan would change an existing file. Project setup preserves existing files.';
  const destinations = plannedFiles(stdout);
  if (!destinations.includes('steward.toml')) return 'The setup preview did not include a project configuration file (steward.toml).';
  for (const path of destinations) {
    const target = resolve(root, path);
    if (await confinedPath(root, path, true) !== target) {
      return 'A planned destination is outside the project, inaccessible, or redirected through a link.';
    }
    const missing = await lstat(target).then(() => false, (error: NodeJS.ErrnoException) => error.code === 'ENOENT');
    if (!missing) return 'A planned destination already exists or is inaccessible.';
  }
  return undefined;
}

function plannedFiles(stdout: string): string[] {
  return [...stdout.matchAll(/^would create {3}(.+?)(?: {2}\(.*\))?$/gm)].map((match) => match[1]);
}

export function previewHtml(stdout: string, blocked: string | undefined, quick = false): string {
  const plan = quick
    ? `<p>Quick setup creates these files.</p><ul>${plannedFiles(stdout).map((path) => `<li>${escapeHtml(path)}</li>`).join('')}</ul>`
    : `<pre><span>${escapeHtml(stdout)}</span></pre>`;
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
${scriptFreeStyle()}
<title>${quick ? 'Quick setup' : 'Project setup preview'}</title>
</head>
<body>
<h1>${quick ? 'Quick setup' : 'Project setup preview'}</h1>
${blocked ? `<p>${escapeHtml(blocked)}</p>` : `<p><a href="command:${APPLY_INIT_COMMAND}">${quick ? 'Set up this project…' : 'Review command and confirm…'}</a></p>`}
${plan}
</body>
</html>`;
}

type Confirm = (cli: string, args: readonly string[]) => Promise<boolean>;

async function confirmInit(cli: string, args: readonly string[]): Promise<boolean> {
  const command = [cli, ...args].map((part) =>
    /^[\w./:=,-]+$/.test(part) ? part : "'" + part.replaceAll("'", "'\\''") + "'").join(' ');
  const answer = await vscode.window.showWarningMessage('Set up this Bio-STEWARD project?', {
    modal: true, detail: command,
  }, 'Set up project');
  return answer === 'Set up project';
}

interface Preview {
  project: Project;
  root: string;
  commands: ReturnType<typeof guidedInitCommands>;
  stdout: string;
  blocked?: string;
  quick: boolean;
}

export class InitView implements vscode.Disposable {
  #panel: vscode.WebviewPanel | undefined;
  #preview: Preview | undefined;
  #applying = false;

  constructor(private readonly onInitialized: (root: string, quick: boolean) => Promise<void>) {}

  get html(): string | undefined {
    return this.#panel?.webview.html;
  }

  // The webview's options (D2: exactly one enabled command URI, no scripts, no local resources), for the tests.
  get webviewOptions(): vscode.WebviewOptions | undefined {
    return this.#panel?.webview.options;
  }

  get applying(): boolean {
    return this.#applying;
  }

  async preview(project: Project, options: GuidedInitOptions, quick = false): Promise<void> {
    if (this.#applying) return;
    this.dispose();
    const root = await initRoot(project);
    if (!root) {
      void vscode.window.showWarningMessage('Bio-STEWARD: Choose a folder Bio-STEWARD can set up. It must have no existing project configuration and its setup files must be accessible.');
      return;
    }
    const commands = guidedInitCommands(options);
    const result = await project.runInit(commands.preview);
    if (result.kind !== 'completed' || result.exitCode !== 0) {
      void vscode.window.showWarningMessage('Bio-STEWARD: Could not preview project setup. Open the log for details.');
      return;
    }
    const blocked = await planBlockReason(root, result.stdout);
    const panel = vscode.window.createWebviewPanel('bioSteward.initPreview', quick ? 'Quick setup' : 'Project setup preview', vscode.ViewColumn.Active, {
      enableCommandUris: [APPLY_INIT_COMMAND], enableScripts: false, localResourceRoots: [],
    });
    this.#panel = panel;
    this.#preview = { project, root, commands, stdout: result.stdout, blocked, quick };
    panel.onDidDispose(() => {
      this.#panel = undefined;
      this.#preview = undefined;
    });
    panel.webview.html = previewHtml(result.stdout, blocked, quick);
  }

  async apply(confirm?: Confirm): Promise<boolean> {
    const preview = this.#preview;
    if (!preview || preview.blocked || this.#applying) return false;
    const confirmSetup = confirm ?? (preview.quick ? async () => await vscode.window.showWarningMessage(
      'Set up this project?', { modal: true, detail: 'The files in the preview will be created in this project.' },
      'Set Up Project') === 'Set Up Project' : confirmInit);
    this.#applying = true;
    const { project, root, commands, stdout } = preview;
    try {
      let changed = false;
      const result = await project.runInit(commands.apply, { confirm: async (cli, args) => {
        if (!await confirmSetup(cli, args) || this.#preview !== preview) return false;
        const currentRoot = await initRoot(project);
        const latest = currentRoot === root ? await project.runInit(commands.preview, { recheck: true }) : undefined;
        changed = latest?.kind !== 'completed' || latest.exitCode !== 0 || latest.stdout !== stdout
          || Boolean(await planBlockReason(root, stdout));
        return !changed && this.#preview === preview;
      } });
      if (changed) {
        this.dispose();
        void vscode.window.showWarningMessage('Bio-STEWARD: The setup plan changed. Run Set Up Project again to review it.');
        return false;
      }
      if (result.kind === 'unconfirmed' || result.kind === 'cancelled') return false;
      if (result.kind !== 'completed' || result.exitCode !== 0) {
        this.dispose();
        void vscode.window.showWarningMessage('Bio-STEWARD: Project setup did not finish. Open the log for details.');
        return false;
      }
      this.dispose();
      await this.onInitialized(project.root, preview.quick);
      return true;
    } finally {
      this.#applying = false;
    }
  }

  dispose(): void {
    this.#panel?.dispose();
  }
}
