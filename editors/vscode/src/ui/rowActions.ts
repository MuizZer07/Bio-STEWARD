import { basename, dirname, isAbsolute, join, relative, sep } from 'node:path';
import { constants } from 'node:fs';
import * as vscode from 'vscode';
import { findingText, toolView } from '../model/cockpit';
import { RECORD_SOURCES } from '../model/records';
import { commands, sprintClipboard } from '../cli/commands';
import { parseJson } from '../cli/output';
import { reportValidator } from '../model/report';
import { REPORT_EXITS } from '../reportRun';
import { taskAgentOptions, type DispatchAgent } from '../model/taskAgents';
import type { TaskBriefAgent } from '../cli/commands';
import { access, realpath } from 'node:fs/promises';
import { confinedPath, unlinkedFile } from '../cli/paths';
import { decisionSourceLabel, handoffDecisionSummary, plainSentence, type InboxEntry } from '../model/inbox';
import { MILESTONES_FILE } from '../model/drift';
import { isMachineEvidence, projectFiles, resultAnchors } from '../model/findings';
import { parseSubmittedManifest } from '../model/full';
import { roundFacts, PATH_SOURCE, REVIEW_SOURCE } from '../model/pathReview';
import type { ResultItem } from '../model/report';
import type { PanelId } from '../model/panels';
import { planRowId, planSummary, planTasks, PLANS_SOURCE } from '../model/plans';
import { CHARTS_SOURCE, RESEARCH_MAP_SOURCE } from '../model/researchMap';
import { HANDOFFS_SOURCE, SPRINT_HISTORY_SOURCE, trendSource } from '../model/agentWorkspace';
import {
  isPdf, PAPERS_SOURCE, paperRowId, paperSummary, publicationRecovery, TALKS_SOURCE, talkRowId, talkSummary,
} from '../model/publication';
import { skillFile, skillNames } from '../skillFolders';
import { skillsResult } from '../model/skills';
import { tokenSprintTask } from '../model/tokens';
import { canOrderTask, MAX_SPRINT_FILE_BYTES } from '../model/sprint';
import { closedEntry, closedReport, sprintActivity, sprintLedgerPath, sprintSummary, type SprintTarget } from '../model/sprintSummary';
import { openRecordedRunLog, readBounded, SprintReader } from '../sprints';
import { projectRelativePath } from '../model/todayActions';
import { daysText, nextMilestone, progressLines, type TimelineState } from '../model/timeline';
import { parseToml, tableLine, TomlError } from '../model/toml';
import { VALIDATION_SOURCE } from '../model/validation';
import { gateResult, gateResultDetail, type ViewNode } from '../model/views';
import type { Project } from '../project';
import { copyForAgent } from './agent';
import { copyText } from './clipboard';
import { openDecisions } from './decisions';
import { RELEASE_READINESS_SOURCE } from '../model/releaseReadiness';
import { DetailsView, openFile, type SourceLink } from './preview';
import type { ResumeView } from './resume';
import { copyBriefText } from './rowBrief';
import { shellLine } from './skills';
import type { SprintSummaryView } from './sprintSummary';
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
  workerAvailability: 'steward agents status --availability',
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
  sprintHistory: 'Sprint history', workerAvailability: 'Worker availability', tokenTrends: 'Token trends', validation: 'Validation records',
  researchRecords: 'Research records', studies: 'Study records', path: 'Publication stages',
  reviews: 'Review rounds', papers: 'Paper status', talks: 'Talk status',
  sprint: 'Sprint plan and log', skills: 'Agent Skills',
};

type Row = { node: ViewNode; panel: TreePanel; project?: Project };

const rowSource = ({ panel, node, project }: Row): string =>
  `${SOURCES[panel]}\n${node.source ?? (panel === 'tokenTrends' ? trendSource(project?.state.tokensTrendBy ?? 'sprint') : TECHNICAL_SOURCES[panel])}`;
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
  return `Refresh the ${panel === 'drift' ? 'Timeline' : panel === 'tokenTrends' ? 'Tokens' : panel === 'sprintHistory' ? 'Work' : panel} panel to check for updates.`;
}

export class RowActions {
  constructor(
    private readonly trees: Readonly<Record<TreePanel, NodeTree>>,
    private readonly projects: () => readonly Project[],
    private readonly sprintPage: SprintSummaryView,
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
    if (project && node.sprintTarget) return this.openSprint(project, node.sprintTarget, undefined, node);
    if (!asText && (node.kind === 'today-milestone' || node.kind === 'drift-milestone')) return this.openMilestone(row);
    if (node.kind === 'decisions-entry') return this.openDecision(row, asText);
    if (project && node.kind === 'skill') return this.openSkill(project, node);
    if (!asText && project && node.kind === 'drift-item') {
      if (node.contexts?.includes('order-drift')) return this.openMilestone(row);
      return this.openSummary(project, node, 'Open the plan source',
        node.path ?? (node.nextItemId ? MILESTONES_FILE : undefined));
    }
    if (!asText && project && node.kind === 'timeline-event' && node.code?.startsWith('milestone')) {
      return this.milestone(project, node.nextItemId, node.label, undefined, node);
    }
    if (!asText && project && node.kind === 'research-map-file' && node.details) {
      const links = (node.evidence ?? []).map((path): SourceLink => ({
        label: `Open ${path}`, open: () => this.projectFile(project, path, false, isPdf(path) ? 'view' : 'open'),
      }));
      const ledger = node.path;
      if (ledger) links.push({ label: 'Open the run ledger', open: () => this.openRawProjectFile(project, ledger) });
      return this.openSummary(project, { ...node, path: undefined }, 'Open source', undefined, links);
    }
    if (!asText && project && node.kind === 'skills-detail') return this.openSummary(project, node, 'Open source');
    if (project && ['papers', 'talks', 'path', 'reviews'].includes(row.panel)) {
      if (asText && node.path) return this.projectFile(project, node.path, true, 'open', node.line);
      if (!asText && (node.details || node.code === 'submitted-manifest')) return this.openPublicationDetail(row, project);
    }
    if (node.kind === 'plan') return this.openPlan(row, asText);
    // The paper and talk titles still open their spec and plan.
    if (node.kind === 'paper' || node.kind === 'talk') return this.openPublicationSource(row, asText);
    // E02: an older handoff opens as committed, read-only, through its show_argv (its code is the commit).
    if (node.kind === 'handoff' && !node.path && node.code && project) return this.openCommittedHandoff(row, node.code, asText);
    switch (node.command) {
      case 'openTaskFile': return this.openTask(this.projects(), node, asText);
      case 'openDecisionLog': return this.openDecisions(this.projects(), node, asText);
      // V01: a Timeline event opens its source at the line the CLI names; V03: a Since row at its anchor's line.
      case 'openFile': return project && node.path ? this.projectFile(project, node.path, asText, 'open', node.line ?? node.anchor?.line) : undefined;
      case 'resume': {
        const uri = await this.showHandoff(project, asText);
        if (uri || asText) return uri;
        break;
      }
      // Rows whose click is an action of its own (E03: notifications, Upgrade CLI; E04: Tokens), not a page to open.
      case 'useTokenFolder':
        if (!asText && node.path !== undefined && node.code !== undefined) {
          await vscode.commands.executeCommand(COMMANDS.useTokenFolder.command, { agent: node.code, path: node.path });
        }
        return;
      case 'upgradeCli':
        if (!asText) await vscode.commands.executeCommand(COMMANDS.upgradeCli.command, node.root);
        return;
    }
    if (asText) return;
    if (node.kind === 'tokens-task') return this.showModels(row);
    if (node.rerunGate && node.ref && node.gate && project) return this.rerunGate(project, node.gate, node.ref);
    if (['today', 'papers', 'talks', 'path', 'reviews', 'tasks', 'milestoneTree', 'checkHeading'].includes(row.panel)) return;
    const meaning = [...new Set([node.description, node.details ?? node.tooltip].filter(Boolean))].join('\n') || node.label;
    return this.details.show(node.label, rowSource(row), meaning, nextStep(row));
  }

  private openSummary(project: Project, node: ViewNode, sourceLabel: string, path: string | undefined = node.path,
    extra: readonly SourceLink[] = []): vscode.Uri {
    const links = path ? [...extra, { label: sourceLabel, open: () => this.projectFile(project, path, false, 'open', node.line) }] : extra;
    return this.details.showSummary(node.label, [node.details ?? node.tooltip ?? node.label, ...(node.next ? [node.next] : [])], links);
  }

  async openDecision(row: Row, asText = false): Promise<vscode.Uri | undefined> {
    const { node, project } = row;
    if (!project) return;
    if (node.kind !== 'decisions-entry') return this.openDecisions(this.projects(), node, asText);
    if (asText) return node.path ? this.projectFile(project, node.path, true, 'open', node.line) : undefined;
    return this.openSummary(project, { ...node, label: node.code ?? node.label }, 'Open decision source', node.path);
  }

  private async openPublicationDetail(row: Row, project: Project): Promise<vscode.Uri | undefined> {
    const { node } = row;
    if (node.code === 'submitted-manifest') return this.openSubmittedManifest(project, node);
    const built = node.kind === 'paper-build' && node.contexts?.includes('pdf');
    const exported = node.kind === 'talk-export' && node.contexts?.includes('export');
    const artifact: SourceLink[] = built ? [{ label: 'Open PDF', open: () => this.openPdf(row) }]
      : exported ? [{ label: 'Open export', open: () => this.openExport(row) }] : [];
    const buildHelp = node.kind === 'paper-build' || node.kind === 'talk-export' || node.kind === 'paper-missing';
    const recovery = buildHelp && !built && !exported
      ? await publicationRecovery(node.kind === 'talk-export' ? 'talk' : 'paper', node.path,
        async (path) => Boolean(await unlinkedFile(project.root, path))) : undefined;
    const readme = recovery?.readme;
    if (readme) artifact.push({ label: readme.label, open: () => this.projectFile(project, readme.path) });
    const source = node.kind === 'review-comment' ? 'Open comment file'
      : node.kind === 'review-round' ? 'Open round record'
        : node.kind === 'review-impact' || node.contexts?.includes('submitted-baseline') ? 'Open submitted manifest file'
          : node.contexts?.includes('current-review-file') ? 'Open current file' : 'Open source file';
    const target = !built && !exported && node.path && await unlinkedFile(project.root, node.path) ? node.path : undefined;
    if (!this.trusted() || !this.projects().includes(project)) return;
    const next = node.kind === 'paper-missing' ? [node.next, recovery?.next].filter(Boolean).join(' ') : recovery?.next ?? node.next;
    return this.openSummary(project, { ...node, path: target, next },
      recovery?.source ?? source, target, artifact);
  }

  private async openSubmittedManifest(project: Project, node: ViewNode): Promise<vscode.Uri | undefined> {
    const selected = node.path;
    const path = selected && projectRelativePath(selected) && await unlinkedFile(project.root, selected);
    const read = path && await readBounded(dirname(path), basename(path), 4 * 1024 * 1024);
    const manifest = read && 'text' in read ? parseSubmittedManifest(read.text) : undefined;
    if (!this.trusted() || !this.projects().includes(project)) return;
    const facts = manifest ? [
      `This is the submission snapshot for ${manifest.paper}.`,
      ...manifest.files.map(({ path }) => `Submitted file: ${path}`),
      ...(manifest.not_present ?? []).map((path) => `Missing at submission: ${path}`),
    ] : ['The submitted snapshot could not be read. Restore the submitted manifest for this round.'];
    const source = path && selected ? { label: 'Open submitted manifest file', open: () => this.openRawProjectFile(project, selected) } : undefined;
    return this.details.showSummary(node.label, facts, source);
  }

  private async openSkill(project: Project, node: ViewNode, name = node.path ? node.label : undefined): Promise<vscode.Uri | undefined> {
    const folder = node.anchor?.path;
    if (!this.currentProject(project) || !folder || !projectRelativePath(folder)) return;
    // The installed folder may be an in-project link to the primary skills folder.
    const canonical = await realpath(project.root).catch(() => undefined);
    const resolved = await confinedPath(project.root, folder);
    const rel = canonical && resolved ? relative(canonical, resolved).split(sep).join('/') : undefined;
    if (rel && projectRelativePath(rel)) {
      if (name) {
        const selected = await skillFile(project.root, rel, name);
        if (selected) return this.projectFile(project, selected);
      } else if (resolved) {
        const names = await skillNames(resolved).catch(() => []);
        const entries = await Promise.all(names.map(async (label): Promise<string | SourceLink> =>
          await skillFile(project.root, rel, label)
            ? { label, open: () => this.openSkill(project, node, label) }
            : label));
        if (!this.currentProject(project)) return;
        if (entries.length) return this.details.showSummary('Skills in this folder', entries);
      }
    }
    if (!this.currentProject(project)) return;
    return this.details.showSummary(name ?? 'Skills in this folder',
      [name ? 'This skill has no readable SKILL.md inside the project.' : 'No skills could be listed in this folder.']);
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
      if (isMachineEvidence(read.path, project.root)) {
        return this.details.showSummary(row.node.label, ['The saved handoff points to a file that stores data for the command-line tool.'], {
          label: 'Open raw file as committed',
          open: async () => this.trusted() && this.projects().includes(project) && project.state.trusted
            ? this.details.showSavedText(`${read.path} at ${commit.slice(0, 12)}`, read.text, true) : undefined,
        });
      }
      return this.details.showSavedText(`${read.path} at ${commit.slice(0, 12)}`, read.text, asText);
    }
    void vscode.window.showWarningMessage('Bio-STEWARD: Could not load that older handoff. Showing its saved summary instead.');
    const { node } = row;
    return this.details.show(node.label, rowSource(row), [node.details ?? node.label, `Could not read commit ${commit}: ${read.reason}`].join('\n\n'), nextStep(row));
  }

  async buildReviewLetter({ node, project, panel }: Row): Promise<vscode.Uri | undefined> {
    if (panel !== 'reviews' || node.kind !== 'review-round' || !project || !node.code) return;
    const round = node.code;
    const currentRound = () => {
      const state = project.state.reviews;
      return state?.kind === 'ready' ? state.doc.rounds.find(({ id }) => id === round) : undefined;
    };
    const showBlockers = (selected: NonNullable<ReturnType<typeof currentRound>>) =>
      this.details.showSummary('Response letter blockers', [...roundFacts(selected),
        'Refresh Review rounds after you have updated the comment files.'], {
        label: 'Open round record', open: () => this.projectFile(project, selected.path),
      });
    const selected = currentRound();
    if (selected && !selected.gate.eligible) return showBlockers(selected);
    const letter = await vscode.window.withProgress(
      { location: { viewId: 'bioSteward.papers' }, title: 'Building response letter' },
      () => project.buildReviewLetter(round),
    );
    if (!letter || !this.trusted() || !this.projects().includes(project)) return;
    if (letter.kind === 'ready') return this.details.showReviewLetter(round, letter.doc);
    await project.refreshReviews();
    if (!this.trusted() || !this.projects().includes(project)) return;
    const updated = currentRound();
    if (updated && !updated.gate.eligible) return showBlockers(updated);
    return this.details.showSummary('Response letter unavailable', ['The command-line tool could not build the response letter.'], {
      label: 'Show Log', open: () => vscode.commands.executeCommand(COMMANDS.showLog.command),
    });
  }

  async useFile(row: Row, action: 'copy' | 'reveal'): Promise<vscode.Uri | undefined> {
    const target = row.node.sprintTarget;
    if (target && row.project) {
      const project = row.project;
      const report = closedReport(await new SprintReader(project.root).readOne(target.sprint));
      if (report && await unlinkedFile(project.root, report)) return this.projectFile(project, report, false, action);
      return this.openSprint(project, target);
    }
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

  private relativeFile(project: Project, path: string): string {
    return isAbsolute(path) ? relative(project.root, path).split(sep).join('/') : path;
  }

  private async availableFile(project: Project, rel: string, warn = true): Promise<vscode.Uri | undefined> {
    if (rel.split('/').some((part) => part.toLowerCase() === '.git') || !await unlinkedFile(project.root, rel)
      || !this.trusted() || !this.projects().includes(project) || !project.state.trusted) {
      if (warn) void vscode.window.showWarningMessage('Bio-STEWARD: This file is no longer available inside the project.');
      return;
    }
    return vscode.Uri.joinPath(vscode.Uri.file(project.root), rel);
  }

  private async openRawProjectFile(project: Project, path: string): Promise<vscode.Uri | undefined> {
    const uri = await this.availableFile(project, this.relativeFile(project, path));
    return uri && openFile(uri, true);
  }

  async projectFile(project: Project, path: string, asText = false, action = 'open', line?: number): Promise<vscode.Uri | undefined> {
    const rel = this.relativeFile(project, path);
    const uri = await this.availableFile(project, rel);
    if (!uri) return;
    if (action === 'copy') {
      await copyText(uri.fsPath);
      return uri;
    }
    if (isMachineEvidence(rel)) {
      return this.details.showSummary(basename(rel), ['This file stores data for the command-line tool.'], {
        label: 'Open raw file', open: () => this.openRawProjectFile(project, rel),
      });
    }
    if (action === 'reveal') await vscode.commands.executeCommand('revealInExplorer', uri);
    // N03: a PDF opens in the built-in viewer (or VS Code's, by the setting); nothing in the extension writes to it.
    else if (action === 'view') await this.showPdf(uri);
    else await openFile(uri, asText, line);
    return uri;
  }

  showHandoff(project: Project | undefined, asText = false): Promise<vscode.Uri | undefined> {
    return this.resume.show(project, asText, (owner, path) => this.projectFile(owner, path, asText));
  }

  openTask(projects: readonly Project[], input: unknown, asText = false): Promise<vscode.Uri | undefined> {
    return openTaskFile(projects, input, (project, path) => this.projectFile(project, path, asText));
  }

  openDecisions(projects: readonly Project[], input: unknown, asText = false, draft = false): Promise<vscode.Uri | undefined> {
    return openDecisions(projects, input, (project, path) => this.projectFile(project, path, asText), draft);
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
    const human = async (path: string) => {
      if (isMachineEvidence(path, project.root)) return;
      const found = await lookup(path);
      return found && !isMachineEvidence(found) ? found : undefined;
    };
    const detail = node.anchor && await human(node.anchor.path);
    if (detail && node.anchor) {
      const line = node.anchor.line;
      // A known file without a usable line opens at its first line, not wherever the editor last was.
      return this.projectFile(project, detail, panel === 'checkHeading', 'open', line && Number.isSafeInteger(line) && line > 0 ? line : 1);
    }
    const [anchor] = result && !node.anchor ? await resultAnchors(result, human) : [];
    if (anchor) return this.projectFile(project, anchor.path, panel === 'checkHeading', 'open', anchor.line ?? 1);
    if (result && this.trusted() && this.projects().includes(project)) {
      const evidence = result.details.map(({ message, path, line, field }) => [
        typeof message === 'string' ? message : undefined,
        typeof path === 'string' ? `Reported in ${path}${typeof line === 'number' ? ` at line ${line}` : ''}.` : undefined,
        typeof field === 'string' ? `Affected field: ${field}.` : undefined,
      ].filter(Boolean).join(' ')).filter(Boolean);
      const files = result.evidence.map(({ path }) => `The check recorded evidence in ${path}.`);
      const title = result.name.replace(/[._]+/g, ' ') || 'Check finding';
      return this.details.showSummary(title[0].toUpperCase() + title.slice(1),
        [`${findingText[result.status]}.`, result.reason, ...(node.anchor && node.tooltip ? [node.tooltip] : []),
          ...new Set([...evidence, ...files])]);
    }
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
    const task = node.code && project.state.tokenTaskTitles?.get(node.code);
    if (task && task.path) return this.projectFile(project, task.path);
    const target = (task && task.sprint) || (node.code && tokenSprintTask(node.code));
    if (target) return this.openSprint(project, target);
    return this.showModels({ node, project, panel: 'tokens' });
  }

  modelSplit(node: ViewNode): string {
    return (node.children ?? []).filter((child) => child.kind === 'tokens-model')
      .map((child) => `${child.label}\n${child.tooltip ?? child.description ?? ''}`).join('\n\n');
  }

  async showModels(row: Row): Promise<vscode.Uri> {
    const { node, project } = row;
    const task = node.code && project?.state.tokenTaskTitles?.get(node.code);
    return this.details.showSummary(node.label, [node.details ?? node.description ?? node.label,
      this.modelSplit(node) || 'The CLI reported no per-model counts.'],
    task ? { label: 'Open associated task', open: () => this.openTokenTask(row) } : undefined);
  }

  async showBlockers(row: Row): Promise<vscode.Uri | undefined> {
    return this.openMilestone(row);
  }

  #sprintNavigation = 0;

  private currentProject(project: Project): boolean {
    return this.trusted() && project.state.trusted && this.projects().includes(project);
  }

  private async sprintFile(project: Project, ...paths: unknown[]): Promise<string | undefined> {
    for (const path of paths) {
      if (typeof path === 'string' && projectRelativePath(path) && await unlinkedFile(project.root, path)) return path;
    }
    return undefined;
  }

  async openSprint(project: Project, target: SprintTarget, notice?: string, selected?: ViewNode): Promise<vscode.Uri | undefined> {
    if (!this.currentProject(project)) return;
    const navigation = ++this.#sprintNavigation;
    const current = () => navigation === this.#sprintNavigation && this.currentProject(project);
    const snapshot = await new SprintReader(project.root).readOne(target.sprint);
    const reportPath = await this.sprintFile(project, closedReport(snapshot));
    const read = reportPath && await readBounded(join(project.root, dirname(reportPath)), basename(reportPath), MAX_SPRINT_FILE_BYTES);
    const report = read && 'text' in read ? read.text : undefined;
    if (!current()) return;
    if (!target.task && selected?.kind !== 'timeline-event' && reportPath && report !== undefined) {
      const opened = await this.projectFile(project, reportPath).catch(() => undefined);
      if (opened) return opened;
    }
    const status = snapshot?.plan ? await project.sprintStatus(target.sprint) : undefined;
    const activity = sprintActivity(snapshot);
    const summary = sprintSummary(target, snapshot, status, report, activity);
    if (notice) summary.facts.unshift(notice);
    if (selected?.kind === 'timeline-event' && selected.details) summary.facts.push(...selected.details.split('\n'));
    if (selected?.kind === 'sprint-event' && selected.details) summary.facts.push(selected.details);
    if (selected?.kind === 'sprint-check' && target.task) {
      const check = activity.get(target.task)?.checks?.[Number(selected.id.split('/').at(-1))];
      if (check) {
        summary.tasks[0].facts.push(check.exit === null ? 'The selected check did not finish.'
          : check.exit === 0 ? 'The selected check passed.' : `The selected check failed with exit code ${check.exit}.`);
        const note = plainSentence(check.note);
        if (note) summary.tasks[0].facts.push(note);
      }
    }
    if (target.task && selected?.id.includes('/commits/')) {
      const subject = plainSentence(selected.label);
      if (subject) summary.tasks[0].facts.push(`The selected commit is titled “${subject}”`);
    }
    const history = project.state.sprintHistory;
    const seen = history?.kind === 'ready' ? history.doc.sprints.find(({ id }) => id === target.sprint) : undefined;
    if (!target.task && seen) {
      summary.facts.push(`The sprint recorded ${seen.task_count} tasks. It recorded ${seen.accepted} accepted, ${seen.merged} merged, and ${seen.reworked} sent back for changes.`);
    }
    const actions = await Promise.all(summary.tasks.map(async (task) => {
      const focus = { sprint: target.sprint, task: task.id };
      const { run, review } = activity.get(task.id) ?? {};
      const cli = status?.tasks.find(({ id }) => id === task.id);
      const log = await openRecordedRunLog(project.root, [cli?.run_log, run?.run_log, cli?.log, run?.log], async (path) => path);
      const brief = await this.sprintFile(project, ...[cli?.delegation?.review, review]
        .filter((path) => typeof path === 'string' && /\.md$/i.test(path)));
      return [task.id, [
        ...(!target.task ? [{ text: 'Open task summary', open: () => this.openSprint(project, focus) }] : []),
        ...(log ? [{ text: 'Open run log', open: () => this.sprintAction(project, focus, 'log') }] : []),
        ...(brief && task.state === 'review' ? [{ text: 'Open review brief', open: () => this.projectFile(project, brief) }] : []),
        ...(task.diff ? [{ text: 'Copy diff command', open: () => this.sprintAction(project, focus, 'diff') }] : []),
        ...(task.waiting && !snapshot?.stopped && !closedEntry(snapshot)
          ? [{ text: 'Copy start command', open: () => this.sprintAction(project, focus, 'go') }] : []),
      ]] as const;
    }));
    const raw = await this.sprintFile(project, sprintLedgerPath(target.sprint));
    if (!current()) return;
    const byTask = new Map(actions);
    return this.sprintPage.show(summary, (id) => byTask.get(id) ?? [],
      reportPath && report !== undefined ? [{
        text: 'Open sprint report', open: async () => await this.projectFile(project, reportPath).catch(() => undefined)
          ?? this.openSprint(project, { sprint: target.sprint }),
      }] : [],
      raw ? { text: 'Open raw ledger', open: () => this.openRawProjectFile(project, raw) } : undefined);
  }

  async sprint({ node, project }: Row, action: 'log' | 'hold' | 'diff'): Promise<vscode.Uri | undefined> {
    return project && node.sprintTarget ? this.sprintAction(project, node.sprintTarget, action) : undefined;
  }

  private async sprintAction(project: Project, target: SprintTarget, action: 'log' | 'hold' | 'diff' | 'go'): Promise<vscode.Uri | undefined> {
    const { sprint, task } = target;
    if (!task || !this.currentProject(project)) return;
    const snapshot = await new SprintReader(project.root).readOne(sprint);
    const status = snapshot?.plan ? await project.sprintStatus(sprint) : undefined;
    if (!this.currentProject(project)) return;
    const current = status?.tasks.find(({ id }) => id === task);
    if (action === 'hold' || action === 'go') {
      if (snapshot && canOrderTask(snapshot, status, task, action, !!closedEntry(snapshot))) {
        await this.copyCommand(action === 'hold' ? 'hold' : 'start', 'steward', sprintClipboard.order(action, sprint, task, project.root));
        return;
      }
      void vscode.window.showInformationMessage('This task can no longer take that order. Its summary shows the latest status.');
      return this.openSprint(project, target);
    }
    if (action === 'diff') {
      const diff = sprintSummary(target, snapshot, status).tasks[0]?.diff;
      if (diff) await this.copyCommand('diff', 'git', sprintClipboard.diff(project.root, diff.base, diff.commit));
      else void vscode.window.showInformationMessage('The comparison command is unavailable for this task.');
      return;
    }
    const run = sprintActivity(snapshot).get(task)?.run;
    const candidates = [current?.run_log, run?.run_log, current?.log, run?.log];
    const opened = await openRecordedRunLog(project.root, candidates, async (log, file) => {
      if (!this.currentProject(project)) return;
      if (!isMachineEvidence(log)) {
        await access(file, constants.R_OK);
        const uri = await this.availableFile(project, log, false);
        return uri && openFile(uri);
      }
      const read = await readBounded(dirname(file), basename(file), MAX_SPRINT_FILE_BYTES);
      if (this.currentProject(project) && 'text' in read) {
        return this.details.showSavedText(`Run log for ${task}`, read.text, true);
      }
      return undefined;
    });
    return opened ?? this.openSprint(project, target, 'The run log is unavailable.');
  }

  async copyCommand(label: string, cli: string, args: readonly string[]): Promise<void> {
    await copyText(shellLine(cli, args));
    void vscode.window.showInformationMessage(`Bio-STEWARD: Copied the ${label} command.`);
  }

  openMilestone({ project, node }: Row): Promise<vscode.Uri | undefined> | undefined {
    return project && this.milestone(project, node.nextItemId ?? node.code, node.label,
      node.kind === 'drift-item' ? node.details ?? node.tooltip : undefined);
  }

  async milestone(project: Project, id: string | undefined, title: string, context?: string, event?: ViewNode): Promise<vscode.Uri | undefined> {
    if (event) {
      const decision = event.anchor;
      return this.openSummary(project, event, 'Open the milestone source', event.path, decision ? [{
        label: 'Open the recorded decision', open: () => this.projectFile(project, decision.path, true, 'open', decision.line),
      }] : []);
    }
    const find = (timeline: TimelineState | undefined) => timeline?.kind === 'ready'
      ? id ? timeline.rows.find((row) => row.id === id) : nextMilestone(timeline.rows) : undefined;
    const milestone = find(project.state.timeline) ?? find(await project.refreshTimeline());
    if (!this.trusted() || !this.projects().includes(project)) return;
    if (!milestone) return this.details.showSummary(title,
      [...(context ? [context] : []), 'The command-line tool could not find this milestone.']);
    const progress = progressLines(milestone);
    const outcome = milestone.outcome;
    return this.details.showSummary(milestone.title, [
      `The milestone is ${milestone.state}.`,
      `It is due on ${milestone.due} (${daysText(milestone.days_left)}).`,
      ...(milestone.internal !== milestone.due ? [`The internal deadline is ${milestone.internal}.`] : []),
      `There are ${milestone.open_work} open items.`,
      ...(context ? [context] : []),
      ...(outcome?.decision ? [outcome.decision] : []),
      ...(progress.length ? progress : ['The command-line tool did not report blocker details for this milestone.']),
    ], { label: 'Edit milestone', open: async () => {
      if (!this.trusted() || !this.projects().includes(project)) return;
      const file = await unlinkedFile(project.root, MILESTONES_FILE);
      if (!file) return this.projectFile(project, MILESTONES_FILE, true);
      const read = await readBounded(dirname(file), basename(file), MAX_SPRINT_FILE_BYTES);
      let line: number | undefined;
      if ('text' in read) {
        try {
          const tables = parseToml(read.text).milestone;
          const table = Array.isArray(tables) ? tables.find((value) => value && typeof value === 'object'
            && 'id' in value && value.id === milestone.id) : undefined;
          if (table && typeof table === 'object' && 'id' in table) line = tableLine(table, read.text);
        } catch (error) {
          // The file may be mid-edit. Open it without a cursor target.
          if (!(error instanceof TomlError)) throw error;
        }
      }
      return this.projectFile(project, MILESTONES_FILE, true, 'open', line);
    } });
  }

  async openHandoffDecision(project: Project, decision: NonNullable<InboxEntry['decision']>): Promise<vscode.Uri | undefined> {
    const { path } = decision;
    if (!decision.options || decision.line === undefined) await project.refreshDecisions();
    const state = project.state.decisionsDoc;
    const { title, lines, line } = handoffDecisionSummary(decision, state?.kind === 'ready' ? state.doc.open_decisions : []);
    if (!this.trusted() || !this.projects().includes(project)) return;
    return this.details.showSummary(title, lines,
      { label: decisionSourceLabel(path), open: () => this.projectFile(project, path, false, 'open', line) });
  }
}

