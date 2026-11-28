import * as vscode from 'vscode';
import { VALIDATION_KINDS, type ValidationDraft } from '../cli/commands';
import { PANELS } from '../model/panels';
import { orderProjects } from '../model/today';
import { validationNodes } from '../model/validation';
import type { ViewNode } from '../model/views';
import type { Project } from '../project';
import { shellLine } from './skills';
import { NodeTree } from './tree';

export const NEW_VALIDATION_COMMAND = 'bioSteward.validation.new';

export class ValidationView implements vscode.Disposable {
  readonly tree = new NodeTree();
  readonly #view = vscode.window.createTreeView<ViewNode>(PANELS.validation.view, {
    treeDataProvider: this.tree, showCollapseAll: true,
  });

  update(projects: readonly Project[], trusted: boolean): void {
    const emptyKey = !trusted ? 'untrusted' : projects.length ? '' : 'none';
    void vscode.commands.executeCommand('setContext', 'bioSteward.validationEmpty', emptyKey);
    const ordered = trusted ? orderProjects(projects.filter((p) => p.state.trusted), (p) => p.state.audit, (p) => p.state.next) : [];
    this.tree.set(validationNodes(ordered.map((project) => ({
      root: project.root, name: project.name, supported: project.capabilities.validationList, validations: project.state.validations,
    }))));
  }

  dispose(): void {
    this.#view.dispose();
    this.tree.dispose();
  }
}

export async function pickValidationProject(projects: readonly Project[]): Promise<Project | undefined> {
  const eligible = orderProjects(projects.filter((p) => p.state.trusted && p.capabilities.validationList),
    (p) => p.state.audit, (p) => p.state.next);
  if (eligible.length === 1) return eligible[0];
  if (!eligible.length) {
    void vscode.window.showInformationMessage('Bio-STEWARD: New validation needs an open project with steward 0.25 or newer.');
    return;
  }
  const picked = await vscode.window.showQuickPick(eligible.map((project) => ({
    label: project.name, description: project.root, project,
  })), { title: 'New validation… Select a project' });
  return picked?.project;
}

async function field(prompt: string): Promise<string | undefined> {
  const input = await vscode.window.showInputBox({ title: 'New validation', prompt, ignoreFocusOut: true,
    validateInput: (value) => value.trim() && !/^\s*-|[\0\r\n]/.test(value) ? undefined : 'Enter a single value without a leading hyphen.',
  });
  return input?.trim();
}

export async function pickValidationDraft(): Promise<ValidationDraft | undefined> {
  const claim = await field('State the claim in one sentence');
  if (!claim) return;
  const where = await vscode.window.showQuickPick([
    { label: 'Claim map entry', source: 'claim-map', prompt: 'Claim map entry ID' },
    { label: 'Values registry key', source: 'value', prompt: 'Values registry key' },
    { label: 'Paper section', source: 'paper', prompt: 'Paper name' },
  ] as const, { title: 'New validation… Where is the claim made?' });
  if (!where) return;
  const ref = await field(where.prompt);
  if (!ref) return;
  let location: ValidationDraft['location'];
  if (where.source === 'paper') {
    const section = await field('Paper section heading');
    if (!section) return;
    location = { kind: 'paper', ref, section };
  } else {
    location = { kind: where.source, ref };
  }
  const study = await field('Study record ID');
  if (!study) return;
  const method = await vscode.window.showQuickPick(VALIDATION_KINDS.map((kind) => ({
    label: kind.replaceAll('_', ' '), method: kind,
  })), { title: 'New validation… How will you check the claim?' });
  if (!method) return;
  const note = method.method === 'other' ? await field('Describe the validation method') : undefined;
  if (method.method === 'other' && !note) return;
  const by = await field('Who is recording this validation?');
  return by ? { claim, location, study, kind: method.method, by, note } : undefined;
}

export async function confirmValidation(cli: string, args: readonly string[]): Promise<boolean> {
  const choice = 'Create Validation';
  return await vscode.window.showWarningMessage('Create a planned validation record?', {
    modal: true, detail: shellLine(cli, args),
  }, choice) === choice;
}
