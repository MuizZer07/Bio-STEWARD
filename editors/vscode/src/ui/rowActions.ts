import { join, relative, sep } from 'node:path';
import * as vscode from 'vscode';
import { toolView } from '../model/cockpit';
import { RECORD_SOURCES } from '../model/records';
import { commands } from '../cli/commands';
import { parseJson } from '../cli/output';
import { reportValidator } from '../model/report';
import { REPORT_EXITS } from '../reportRun';
import { taskAgentOptions, type DispatchAgent } from '../model/taskAgents';
import type { TaskBriefAgent } from '../cli/commands';
import { unlinkedFile } from '../cli/paths';
import { MILESTONES_FILE } from '../model/drift';
import { projectFiles, resultAnchors } from '../model/findings';
import { PATH_SOURCE, REVIEW_SOURCE } from '../model/pathReview';
import type { ResultItem } from '../model/report';
import type { PanelId } from '../model/panels';
import { planRowId, planSummary, planTasks, PLANS_SOURCE } from '../model/plans';
import { CHARTS_SOURCE, RESEARCH_MAP_SOURCE } from '../model/researchMap';
import { HANDOFFS_SOURCE, SPRINT_HISTORY_SOURCE, trendSource } from '../model/agentWorkspace';
import {
  isPdf, PAPERS_SOURCE, paperRowId, paperSummary, TALKS_SOURCE, talkRowId, talkSummary,
} from '../model/publication';
import { skillsResult } from '../model/skills';
import { waitsForOrder } from '../model/sprint';
import { nextMilestone, progressLines } from '../model/timeline';
import { VALIDATION_SOURCE } from '../model/validation';
import { gateResult, gateResultDetail, type ViewNode } from '../model/views';
import type { Project } from '../project';
import { copyForAgent } from './agent';
import { copyText } from './clipboard';
import { openDecisions } from './decisions';
import { RELEASE_READINESS_SOURCE } from '../model/releaseReadiness';
import { DetailsView, openFile } from './preview';
import type { ResumeView } from './resume';
import { copyBriefText } from './rowBrief';
import { shellLine } from './skills';
import type { LiveSprint } from './sprint';
import { openTaskFile } from './tasks';
import { COMMANDS, type NodeTree } from './tree';

type TreePanel = Exclude<PanelId, 'approvals'> | 'checkHeading' | 'milestoneTree';
const TECHNICAL_SOURCES: Record<TreePanel, string> = {
  overview: 'steward check',
  checkHeading: 'steward check',
  milestoneTree: 'steward timeline',
  results: 'steward check',
  releaseReadiness: RELEASE_READINESS_SOURCE,
  today: 'steward audit progress',
  tasks: 'Task files named by steward.toml',
  tokens: 'steward tokens report',
  decisions: 'Decisions logs named by steward.toml',
  drift: 'steward timeline',
  timeline: 'steward timeline --events',
  plans: PLANS_SOURCE,
  researchMap: RESEARCH_MAP_SOURCE,
  charts: CHARTS_SOURCE,
  handoffs: HANDOFFS_SOURCE,
  sprintHistory: SPRINT_HISTORY_SOURCE,
  tokenTrends: trendSource('sprint'),
  validation: VALIDATION_SOURCE,
  ...RECORD_SOURCES,
  path: PATH_SOURCE,
  reviews: REVIEW_SOURCE,
  papers: PAPERS_SOURCE,
  talks: TALKS_SOURCE,
  sprint: 'Sprint plan and ledger under development/sprints',
  skills: 'Skill folders and the R-60 result from steward check',
};

const SOURCES: Record<TreePanel, string> = {
  overview: 'Project checks', checkHeading: 'Project checks', results: 'Project checks',
  milestoneTree: 'Milestones', releaseReadiness: 'Release readiness', today: 'Project status',
  tasks: 'Project task files', tokens: 'Agent token usage', decisions: 'Project decisions',
  drift: 'Milestone progress', timeline: 'Project timeline', plans: 'Project plans',
  researchMap: 'Research map', charts: 'Research charts', handoffs: 'Session handoffs',
  sprintHistory: 'Sprint history', tokenTrends: 'Token trends', validation: 'Validation records',
  researchRecords: 'Research records', studies: 'Study records', path: 'Publication stages',
  reviews: 'Review rounds', papers: 'Paper status', talks: 'Talk status',
  sprint: 'Sprint plan and log', skills: 'Agent Skills',
};

type Row = { node: ViewNode; panel: TreePanel; project?: Project };

const rowSource = ({ panel, node }: Row): string =>
  `${SOURCES[panel]}\n${node.source ?? TECHNICAL_SOURCES[panel]}`;
export type TaskAgentPicker = (options: ReturnType<typeof taskAgentOptions>, title: string) =>
  Thenable<ReturnType<typeof taskAgentOptions>[number] | undefined>;
const showTaskAgentPicker: TaskAgentPicker = (options, title) => vscode.window.showQuickPick(options, { title });
export type ConfirmDispatch = (command: string) => Thenable<boolean>;
const confirmDispatch: ConfirmDispatch = async (command) => await vscode.window.showWarningMessage('Copy the dispatch command?', {
  modal: true, detail: `${command}\n\nRun this in your terminal when you are ready to launch the review.`,
}, 'Copy Command') === 'Copy Command';

function nextStep({ node, panel }: Row): string {
  if (node.next) return node.next;
  if (node.rerunGate) return `Rerun gate ${node.gate} to read its current evidence.`;
  if (node.ref) return 'Explain the rule, open its file if available, or re-check the rule.';
  if (node.kind === 'gate' || node.kind === 'blocking') return 'Review the blocking results before continuing.';
  if (node.kind === 'tokens-task') return 'Show the per-model split or open the corresponding task.';
  if (node.kind === 'today-milestone') return 'Show what blocks this milestone or open its configuration.';
  if (node.kind === 'sprint-task-waiting') return 'Copy the start command for the task and run it when you are ready.';
  if (node.kind === 'sprint-task') return 'Open the recorded run log to review the task.';
  if (node.children?.length) return 'Expand this row to inspect its entries.';
  if (node.command) return COMMANDS[node.command].title + '.';
  return `Refresh the ${panel === 'drift' ? 'Milestones and Drift' : panel} panel to check for updates.`;
}

export class RowActions {
  constructor(
    private readonly trees: Readonly<Record<TreePanel, NodeTree>>,
    private readonly projects: () => readonly Project[],
    private readonly liveSprint: (project: Project) => LiveSprint | undefined,
    private readonly details: DetailsView,
    private readonly resume: ResumeView,
    private readonly trusted: () => boolean,
    // N03: shows a PDF in the built-in viewer, or hands it to VS Code (bioSteward.pdf.viewer).
    private readonly showPdf: (uri: vscode.Uri) => Promise<void> = async (uri) => {
      await vscode.commands.executeCommand('vscode.open', uri, { preview: true });
    },
  ) {}

  resolve(input: unknown): Row | undefined {
    if (!this.trusted() || typeof input !== 'object' || input === null) return;
    const node = input as ViewNode;
    for (const panel of Object.keys(this.trees) as TreePanel[]) {
      const tree = this.trees[panel];
      if (!tree.has(node)) continue;
      const root = tree.rootFor(node);
      const project = this.projects().find((p) => p.root === root && p.state.trusted);
      if (root && !project) return;
      return { node, panel, project };
    }
    return undefined;
  }

  async open(row: Row, asText = false): Promise<vscode.Uri | undefined> {
    const { node, project } = row;
    if (row.panel === 'sprint' && (node.kind === 'sprint-task' || node.kind === 'sprint-task-waiting')) {
      return this.sprint(row, 'log');
    }
    if (node.kind === 'plan') return this.openPlan(row, asText);
    // W01: a paper opens its spec, a talk its plan (Markdown in preview, Open as text for the source); the Build row
    // opens the built PDF and the Export row the exported deck.
    if (node.kind === 'paper' || node.kind === 'talk') return this.openPublicationSource(row, asText);
    // E02: an older handoff opens as committed, read-only, through its show_argv (its code is the commit).
    if (node.kind === 'handoff' && !node.path && node.code && project) return this.openCommittedHandoff(row, node.code, asText);
    if (node.kind === 'paper-build' && !asText && this.paperFor(row)?.build.pdf) return this.openPdf(row);
    if (node.kind === 'talk-export' && !asText && this.talkFor(row)?.export.path) return this.openExport(row);
    switch (node.command) {
      case 'openTaskFile': return openTaskFile(this.projects(), node, asText);
      case 'openDecisionLog': return openDecisions(this.projects(), node, asText);
      // V01: a Timeline event opens its source at the line the CLI names; V03: a Since row at its anchor's line.
      case 'openFile': return project && node.path ? this.projectFile(project, node.path, asText, 'open', node.line ?? node.anchor?.line) : undefined;
      case 'resume': {
        const uri = await this.resume.show(project, asText);
        if (uri || asText) return uri;
        break;
      }
      // Rows whose click is an action of its own (E03: notifications, Upgrade CLI; E04: Tokens), not a page to open.
      case 'useTokenFolder':
        if (!asText && node.path !== undefined && node.code !== undefined) {
          await vscode.commands.executeCommand(COMMANDS.useTokenFolder.command, { agent: node.code, path: node.path });
        }
        return;
      case 'startTokenWindow':
        if (!asText) await vscode.commands.executeCommand(COMMANDS.startTokenWindow.command);
        return;
      case 'upgradeCli':
        if (!asText) await vscode.commands.executeCommand(COMMANDS.upgradeCli.command, node.root);
        return;
    }
    if (asText) return;
    if (node.rerunGate && node.ref && node.gate && project) return this.rerunGate(project, node.gate, node.ref);
    if (['today', 'papers', 'talks', 'path', 'reviews', 'tasks', 'milestoneTree', 'checkHeading'].includes(row.panel)) return;
    const model = row.node.kind === 'tokens-task' ? this.modelSplit(row.node) : '';
    const meaning = [...new Set([node.description, node.details ?? node.tooltip, model].filter(Boolean))].join('\n') || node.label;
    return this.details.show(node.label, rowSource(row), meaning, nextStep(row));
  }

  async openCommittedHandoff(row: Row, commit: string, asText = false): Promise<vscode.Uri | undefined> {
    const project = row.project;
    if (!project) return;
    const read = await vscode.window.withProgress(
      { location: { viewId: toolView('handoffs') }, title: 'Reading the handoff as committed' },
      () => project.readCommittedHandoff(commit),
    );
    if (!this.trusted() || !this.projects().includes(project)) return;
    if (read.kind === 'ready') {
      return this.details.showCommitted(`${read.path} at ${commit.slice(0, 12)}`, read.text, asText);
    }
    void vscode.window.showWarningMessage('Bio-STEWARD: Could not load that older handoff. Showing its saved summary instead.');
    const { node } = row;
    return this.details.show(node.label, rowSource(row), [node.details ?? node.label, `Could not read commit ${commit}: ${read.reason}`].join('\n\n'), nextStep(row));
  }

  async buildReviewLetter({ node, project, panel }: Row): Promise<vscode.Uri | undefined> {
    if (panel !== 'reviews' || node.kind !== 'review-round' || !project || !node.code) return;
    const round = node.code;
    const letter = await vscode.window.withProgress(
      { location: { viewId: 'bioSteward.papers' }, title: 'Building response letter' },
      () => project.buildReviewLetter(round),
    );
    if (!letter || !this.trusted() || !this.projects().includes(project)) return;
    if (letter.kind === 'ready') return this.details.showReviewLetter(round, letter.doc);
    void vscode.window.showWarningMessage('Bio-STEWARD: Could not build the response letter. Open the log for details.');
    return undefined;
  }

  async useFile(row: Row, action: 'copy' | 'reveal'): Promise<vscode.Uri | undefined> {
    if (row.node.command === 'resume' && row.project) {
      const handoff = await row.project.readHandoff();
      return handoff.kind === 'found' ? this.projectFile(row.project, handoff.path, false, action) : undefined;
    }
    // W01: a paper's row stands for its spec, a talk's for its plan.
    const source = row.node.kind === 'paper' ? this.paperFor(row)?.spec.path
      : row.node.kind === 'talk' ? this.talkFor(row)?.plan.path : undefined;
    if (source && row.project) return this.projectFile(row.project, source, false, action);
    if (!row.project || !row.node.path) return;
    return this.projectFile(row.project, row.node.path, false, action);
  }

  async projectFile(project: Project, path: string, asText = false, action = 'open', line?: number): Promise<vscode.Uri | undefined> {
    const rel = path.startsWith(`${project.root}/`) ? relative(project.root, path).split(sep).join('/') : path;
    if (rel.split('/').some((part) => part.toLowerCase() === '.git') || !await unlinkedFile(project.root, rel) || !this.trusted() || !this.projects().includes(project)) {
      void vscode.window.showWarningMessage('Bio-STEWARD: This file is no longer available inside the project.');
      return;
    }
    const uri = vscode.Uri.joinPath(vscode.Uri.file(project.root), rel);
    if (action === 'copy') await copyText(uri.fsPath);
    else if (action === 'reveal') await vscode.commands.executeCommand('revealInExplorer', uri);
    // N03: a PDF opens in the built-in viewer (or VS Code's, by the setting); nothing in the extension writes to it.
    else if (action === 'view') await this.showPdf(uri);
    else await openFile(uri, asText, line);
    return uri;
  }

  // ── W01: Papers and Talks ───────────────────────────────────────────────────────────────────────────────────

  // The paper (or talk) a row belongs to, in the document the project holds now; nothing when it has gone.
  paperFor({ node, project }: Row) {
    const papers = project?.state.papers;
    if (!project?.cliPath || papers?.kind !== 'ready' || !node.kind.startsWith('paper')) return;
    return papers.doc.papers.find((paper) => {
      const id = paperRowId(project.root, paper.name);
      return node.id === id || node.id.startsWith(`${id}/`);
    });
  }

  talkFor({ node, project }: Row) {
    const talks = project?.state.talks;
    if (!project?.cliPath || talks?.kind !== 'ready' || !node.kind.startsWith('talk')) return;
    return talks.doc.talks.find((talk) => {
      const id = talkRowId(project.root, talk.name);
      return node.id === id || node.id.startsWith(`${id}/`);
    });
  }

  async openPublicationSource(row: Row, asText = false): Promise<vscode.Uri | undefined> {
    if (!row.project) return;
    const path = row.node.kind === 'paper' ? this.paperFor(row)?.spec.path : this.talkFor(row)?.plan.path;
    return path ? this.projectFile(row.project, path, asText) : undefined;
  }

  // Open PDF: the built PDF the CLI names, in the PDF viewer. Only a path inside the project, not through a link.
  async openPdf(row: Row): Promise<vscode.Uri | undefined> {
    const pdf = this.paperFor(row)?.build.pdf;
    if (!row.project || !pdf) {
      void vscode.window.showInformationMessage('Bio-STEWARD: This paper has no built PDF yet. Build it, then refresh Papers & Talks.');
      return;
    }
    return this.projectFile(row.project, pdf, false, 'view');
  }

  // Open the exported deck: a PDF in the PDF viewer; a deck VS Code cannot show (a .pptx) is revealed in Explorer.
  async openExport(row: Row): Promise<vscode.Uri | undefined> {
    const path = this.talkFor(row)?.export.path;
    if (!row.project || !path) {
      void vscode.window.showInformationMessage('Bio-STEWARD: This talk has no export yet. Export it, then refresh Papers & Talks.');
      return;
    }
    return this.projectFile(row.project, path, false, isPdf(path) ? 'view' : 'reveal');
  }

  // Hand to agent: the paper's or talk's status (from the CLI) and the project's next-step brief, as one bounded text.
  async handPublicationToAgent(row: Row): Promise<string | undefined> {
    const { project } = row;
    const paper = this.paperFor(row);
    const talk = paper ? undefined : this.talkFor(row);
    if (!project || (!paper && !talk)) return;
    const context = (paper ? paperSummary(paper) : talkSummary(talk!)).join('\n');
    const result = await project.rowRead(commands.nextBrief());
    if ((paper && this.paperFor(row) !== paper) || (talk && this.talkFor(row) !== talk)) return;
    if (result?.kind === 'completed' && result.exitCode === 0 && result.stdout.trim()) {
      return copyBriefText(`${context}\n\nProject brief:\n${result.stdout}`);
    }
    return copyBriefText(context);
  }

  private async rerunGate(project: Project, gate: string, ref: NonNullable<ViewNode['ref']>): Promise<vscode.Uri | undefined> {
    const run = await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: `Re-checking ${gate}…` },
      () => project.rowRead(commands.check({ mode: 'json', gate })),
    );
    if (!this.trusted() || !this.projects().includes(project)) return;
    const report = run?.kind === 'completed' && REPORT_EXITS.includes(run.exitCode)
      ? parseJson(run.stdout, reportValidator()) : undefined;
    if (report?.kind !== 'valid') {
      void vscode.window.showWarningMessage(`Bio-STEWARD: Could not re-check ${gate}. Open the log for details.`);
      return;
    }
    const currentGate = report.value.verdict.gates.find((entry) => entry.name === gate);
    const sameSubject = (entry: { rule: string; subject: string }) => entry.rule === ref.rule && entry.subject === ref.subject;
    const result = currentGate?.results?.find(sameSubject) ?? report.value.verdict.results.find(sameSubject);
    return this.details.show(`${gate} check`, `steward check --gate ${gate} · ${ref.rule}`,
      result ? gateResultDetail(result) : currentGate?.reason ?? 'The CLI returned no matching result.',
      'Run Check to update Checks.');
  }

  async openFinding({ project, node, panel }: Row, quiet = false): Promise<vscode.Uri | undefined> {
    if (!project || !node.ref) return;
    const { state } = project;
    const loaded = node.fromPartial ? state.partial
      : panel === 'overview' || panel === 'checkHeading' ? state.full : state.partial ?? state.full;
    const ref = node.ref;
    const results = loaded?.report.verdict.results;
    const matches = (result: ResultItem | undefined) =>
      result?.rule === ref.rule && result.subject === ref.subject && result.status === ref.status;
    const indexed = ref.index === undefined ? undefined : results?.[ref.index];
    const fromReport = node.gate && loaded ? gateResult(loaded.report, node.gate, ref)
      : matches(indexed) ? indexed : results?.find(matches);
    const result = panel === 'skills' ? skillsResult(state)?.result : fromReport;
    const lookup = projectFiles(project.root);
    const detail = node.anchor && await lookup(node.anchor.path);
    if (detail && node.anchor) {
      const line = node.anchor.line;
      // A known file without a usable line opens at its first line, not wherever the editor last was.
      return this.projectFile(project, detail, panel === 'checkHeading', 'open', line && Number.isSafeInteger(line) && line > 0 ? line : 1);
    }
    const [anchor] = result && !node.anchor ? await resultAnchors(result, lookup) : [];
    if (anchor) return this.projectFile(project, anchor.path, panel === 'checkHeading', 'open', anchor.line ?? 1);
    if (!quiet) void vscode.window.showInformationMessage('Bio-STEWARD: This result has no project file to open.');
    return undefined;
  }

  private planFor({ node, project }: Row) {
    const plans = project?.state.plans;
    if (node.kind !== 'plan' || !project?.cliPath || plans?.kind !== 'ready') return;
    return plans.doc.plans.find((plan) => planRowId(project.root, plan) === node.id);
  }

  // A Markdown plan (a release specification, the index) opens in preview; Open as text gives the source.
  async openPlan(row: Row, asText = false): Promise<vscode.Uri | undefined> {
    const plan = this.planFor(row);
    if (!plan || !row.project) return;
    return this.projectFile(row.project, plan.path, asText, 'open', plan.line);
  }

  async showPlanTasks(row: Row): Promise<vscode.Uri | undefined> {
    const plan = this.planFor(row);
    if (!plan) return;
    return this.details.show(plan.title, PLANS_SOURCE, planTasks(plan), 'Open the plan source for its scope and context.');
  }

  async handToAgent(row: Row, pickAgent = showTaskAgentPicker): Promise<string | undefined> {
    const { node, project } = row;
    if (!project) return;
    if (node.kind === 'paper' || node.kind === 'talk') return this.handPublicationToAgent(row);
    const plan = this.planFor(row);
    if (node.kind === 'plan' && !plan) return;
    if (node.ref) return copyForAgent(project, node);
    const task = node.kind === 'task-file' ? await this.taskPath(row) : undefined;
    if (node.kind === 'task-file' && !task) return;
    // Relative to the project: the runner resolves it against its canonical root, so a project reached through a
    // link (macOS /tmp is /private/tmp) is still recognised as the project's own file.
    const agent = task ? await this.pickTaskAgent(project, 'brief', pickAgent) : undefined;
    if (task && !agent) return;
    const invocation = task && agent ? commands.taskBrief(task, agent) : commands.nextBrief();
    const result = await project.rowRead(invocation);
    if (result?.kind === 'completed' && result.exitCode === 0 && result.stdout.trim()) {
      if (!plan) return copyBriefText(result.stdout);
      if (this.planFor(row) !== plan) return;
      const context = [
        `Plan (${plan.kind}): ${plan.id} · ${plan.title}`, `Source: ${plan.path}:${plan.line}`,
        ...planSummary(plan), '', planTasks(plan),
      ].join('\n');
      return copyBriefText(`${context}\n\nProject brief:\n${result.stdout}`);
    }
    void vscode.window.showWarningMessage(task ? 'Bio-STEWARD: Could not generate the task brief. See the Bio-STEWARD log.'
      : 'Bio-STEWARD: Could not generate the next-step brief. Check the project configuration and Show Log.');
    return undefined;
  }

  async taskPath({ project, node }: Row): Promise<string | undefined> {
    const tasks = project?.state.board;
    const file = project && tasks?.kind === 'ready' && tasks.doc.tasks.find(({ path }) => `${project.root}/${path}` === node.path);
    if (file && await unlinkedFile(project.root, file.path)) return file.path;
    void vscode.window.showWarningMessage('Bio-STEWARD: Refresh Work to locate this task file.');
    return undefined;
  }

  private pickTaskAgent(project: Project, mode: 'brief', pick: TaskAgentPicker): Promise<TaskBriefAgent | undefined>;
  private pickTaskAgent(project: Project, mode: 'dispatch', pick: TaskAgentPicker): Promise<DispatchAgent | undefined>;
  private async pickTaskAgent(project: Project, mode: 'brief' | 'dispatch', pickAgent: TaskAgentPicker):
    Promise<TaskBriefAgent | DispatchAgent | undefined> {
    const result = await project.rowRead(commands.agentsStatus());
    if (!this.trusted() || !this.projects().includes(project)) return;
    const options = taskAgentOptions(mode, result?.kind === 'completed' && result.exitCode === 0 ? result.stdout : undefined);
    const pick = await pickAgent(options, mode === 'brief' ? 'Hand to Agent' : 'Dispatch Task');
    return this.trusted() && this.projects().includes(project) && pick && options.includes(pick) ? pick.agent : undefined;
  }

  async dispatch(row: Row, pickAgent = showTaskAgentPicker, confirm = confirmDispatch): Promise<void> {
    const project = row.project;
    if (!project?.cliPath) return;
    const task = await this.taskPath(row);
    if (!task) return;
    const agent = await this.pickTaskAgent(project, 'dispatch', pickAgent);
    if (!agent || !project.cliPath) return;
    const command = shellLine(project.cliPath, ['task', 'dispatch', '--repo', project.root, join(project.root, task), '--to', agent]);
    if (await confirm(command) && this.trusted() && this.projects().includes(project)) await copyText(command);
  }

  async openTokenTask({ node, project }: Row): Promise<vscode.Uri | undefined> {
    if (!project) return;
    const tasks = project.state.board;
    const matches = tasks?.kind === 'ready' ? tasks.doc.tasks.filter((file) => file.id === node.label) : [];
    if (matches.length === 1) return openTaskFile(this.projects(), { root: project.root, path: `${project.root}/${matches[0].path}` });
    if (matches.length > 1) {
      const chosen = await vscode.window.showQuickPick(matches.map((file) => file.path), { title: 'Open task file' });
      if (chosen) return openTaskFile(this.projects(), { root: project.root, path: `${project.root}/${chosen}` });
      return;
    }
    void vscode.window.showInformationMessage('Bio-STEWARD: No task file matches this token window.');
    return undefined;
  }

  modelSplit(node: ViewNode): string {
    return (node.children ?? []).filter((child) => child.kind === 'tokens-model')
      .map((child) => `${child.label}\n${child.tooltip ?? child.description ?? ''}`).join('\n\n');
  }

  async showModels(row: Row): Promise<vscode.Uri> {
    const { node } = row;
    return this.details.show(node.label, rowSource(row), this.modelSplit(node) || 'The CLI reported no per-model counts.',
      'Open the task to review the work associated with this window.');
  }

  async showBlockers(row: Row): Promise<vscode.Uri | undefined> {
    const { node, project } = row;
    const timeline = project?.state.timeline;
    const id = node.nextItemId ?? node.code;
    const milestone = timeline?.kind === 'ready'
      ? id ? timeline.rows.find((m) => m.id === id) : nextMilestone(timeline.rows) : undefined;
    const progress = milestone ? progressLines(milestone) : [];
    return this.details.show(milestone?.title ?? node.label, rowSource(row),
      [...(milestone ? [milestone.state] : []), ...(progress.length ? progress : ['The CLI reported no blocker details for this milestone.'])].join('\n'),
      'Open the milestones file to review its configured work, or use Hand to Agent for the CLI next-step brief.');
  }

  async sprint({ node, project }: Row, action: 'log' | 'hold' | 'diff'): Promise<vscode.Uri | undefined> {
    if (!project) return;
    const [, sprintId, , taskId] = node.id.split('/');
    const sprint = this.liveSprint(project)?.snapshots.find((s) => s.id === sprintId);
    const task = sprint?.states.get(taskId);
    if (!sprint?.plan || !task) return;
    if (action === 'hold') {
      if (!waitsForOrder(sprint.plan, task) && !(task.state === 'ready' && task.go && !task.hold)) return;
      await this.copyCommand('hold', 'steward', ['sprint', 'hold', '--repo', project.root, sprintId, taskId]);
      return;
    }
    const entries = sprint.ledger?.entries ?? [];
    const run = [...entries].reverse().find((e) => e.kind === 'state' && e.raw.task === taskId && e.raw.state === 'running')?.raw;
    if (action === 'diff') {
      const sha = (v: unknown): v is string => typeof v === 'string' && /^[a-f\d]{40,64}$/i.test(v);
      if (task.state === 'done' && sha(run?.base_commit) && sha(task.commit)) {
        await this.copyCommand('diff', 'git', ['-C', project.root, 'diff', '--no-ext-diff', '--no-textconv', run.base_commit, task.commit, '--']);
      }
      return this.projectFile(project, sprint.ledgerFile);
    }
    for (const log of [run?.run_log, run?.log]) {
      if (typeof log === 'string' && await unlinkedFile(project.root, log)) return this.projectFile(project, log);
    }
    return this.projectFile(project, sprint.ledgerFile);
  }

  async copyCommand(label: string, cli: string, args: readonly string[]): Promise<void> {
    await copyText(shellLine(cli, args));
    void vscode.window.showInformationMessage(`Bio-STEWARD: Copied the ${label} command.`);
  }

  async openMilestone({ project }: Row): Promise<vscode.Uri | undefined> {
    return project && this.projectFile(project, MILESTONES_FILE);
  }
}

