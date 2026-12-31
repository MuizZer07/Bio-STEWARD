import { pastSprintsSection } from './model/tasks';
import { SprintSummaryView, SPRINT_PAGE_ACTION } from './ui/sprintSummary';
import { sprintTarget, type SprintTarget } from './model/sprintSummary';
import * as vscode from 'vscode';
import { commands, isRuleId, sessionCloseArgs, type ValidationDraft } from './cli/commands';
import { FeatureDetector } from './cli/features';
import { gettingStarted } from './model/todaySections';
import { messageTarget } from './model/messageWrites';
import { isWithin, unlinkedFile } from './cli/paths';
import { printedSkillsTable } from './model/skills';
import { upgradeRequiredNode, emptyState } from './model/views';
import { SaveTrigger, triggersCheck } from './onSave';
import { Project, storageFor } from './project';
import { ActiveProject, canInitialize, localFolders, projectFolders, type Folder } from './projects';
import { CHECK_AREA_COMMAND, CHECK_RULE_COMMAND, checkArea, checkRule, COPY_FOR_AGENT_COMMAND, copyForAgent } from './ui/agent';
import { copyText, lastCopy } from './ui/clipboard';
import { pickMilestone, TIMELINE_COMMAND } from './ui/countdown';
import { COPY_EXPLAIN_COMMAND, EXPLAIN_COMMAND, ExplainView } from './ui/explain';
import { APPLY_INIT_COMMAND, INIT_COMMAND, INIT_WALKTHROUGH_COMMAND, InitView, pickInitOptions } from './ui/init';
import { OVERVIEW_VIEW, OverviewView } from './ui/overview';
import { ProblemDocuments, ProblemsView } from './ui/problems';
import { RESULTS_VIEW, ResultsView } from './ui/results';
import { RESUME_COMMAND, ResumeView } from './ui/resume';
import {
  APPLY_SKILLS_COMMAND, CHECK_SKILLS_COMMAND, INSTALL_SKILLS_COMMAND, pickSkillsInstall, REFRESH_SKILLS_COMMAND,
  SkillsInstall, SkillsView,
} from './ui/skills';
import {
  copyOrderCommand, LiveSprint, SPRINT_COPY_ORDER_COMMAND, SPRINT_REFRESH_COMMAND, SPRINT_SHOW_COMMAND,
  SPRINT_VIEW, SprintView,
} from './ui/sprint';
import { registerMcpServer } from './ui/mcpServer';
import { VerdictStatusBar } from './ui/statusbar';
import {
  chooseProject, COPY_BRIEF_COMMAND, copyBrief, LastSeen, offerCliInstall, stageMachine, stageRunStart, TODAY_REFRESH_COMMAND,
  OPEN_TODAY_LIST_COMMAND, OPEN_TODAY_LIST_ROW_COMMAND, TodayView, WHERE_AM_I_COMMAND, WhereAmIView,
} from './ui/today';
import { messagePrompts, pullMessages, recordMessages, replyToMessage, type MessagePrompts } from './ui/messageWrites';
import { OPEN_TASK_FILE_COMMAND, TASKS_REFRESH_COMMAND, TasksView } from './ui/tasks';
import { DECISIONS_REFRESH_COMMAND, DecisionsView, OPEN_DECISIONS_COMMAND } from './ui/decisions';
import { SchedulePages, SHOW_SCHEDULE_COMMAND, TIMELINE_REFRESH_COMMAND, TimelineView, type ScheduleShown } from './ui/timeline';
import { PublicationView } from './ui/pathReview';
import { PlansView } from './ui/plans';
import { READINESS_ACTION, ReleaseReadinessView, type ReadinessAction } from './ui/releaseReadiness';
import { ResearchMapViews } from './ui/researchMap';
import { WorkerAvailabilityView } from './ui/workerAvailability';
import { cliStateKey, pageText } from './model/rtcBoard';
import { RtcBoardView } from './ui/rtcBoard';
import { HANGAR_ACT, HANGAR_FIND, HANGAR_REFRESH, HANGAR_VIEW, HangarView } from './ui/hangar';
import { AgentWorkspaceViews } from './ui/agentWorkspace';
import { offeredGrouping, projectsOfferTrendPeriods } from './model/agentWorkspace';
import { RecordsView } from './ui/records';
import { confirmValidation, NEW_VALIDATION_COMMAND, pickValidationDraft, pickValidationProject, ValidationView } from './ui/validation';
import { PaperPins, PapersView, TalksView } from './ui/publication';
import {
  DONE_WINDOW_COMMAND, logSettings, START_WINDOW_COMMAND, taskWindow, TOKENS_REFRESH_COMMAND, TokensView, type Confirm,
  USE_FOLDER_COMMAND, useFolder,
} from './ui/tokens';
import { selectLogs } from './tokenLogs';
import {
  APPROVAL_DETAILS_COMMAND, APPROVALS_HISTORY_COMMAND, APPROVALS_PRUNE_COMMAND, APPROVALS_REFRESH_COMMAND,
  approvalUnavailable, showApprovalSummary, ApprovalsView, openApprovalCleanup, openRunApproval, PayloadDocuments, SIGN_COMMAND, signCard, VIEW_PAYLOAD_COMMAND, viewPayload,
  PASSKEY_COMMAND, signCardWithPasskey, type PasskeyHooks, type PasskeyOutcome,
  type SigningHooks, type SigningOutcome,
} from './ui/approvals';
import {
  MARK_ALL_READ_COMMAND, MARK_READ_COMMAND, MARK_UNREAD_COMMAND, NotificationsBell,
  NotificationsReadStore, OPEN_BELL_COMMAND, OPEN_NOTIFICATION_DETAILS_COMMAND,
} from './ui/notifications';
import {
  runPostUpgradeContractCheck, UPGRADE_CLI_COMMAND, upgradeCli, type UpgradeHooks, type UpgradeOutcome,
} from './ui/upgrade';
import { asUserRequest, type RunResult } from './cli/runner';
import { PANELS, panelTitle, Refreshes, type RefreshRecord } from './ui/refresh';
import { PANEL_KIT_AREAS, type PanelId } from './model/panels';
import { checksNodes, hasActionableApprovals, legacyFocusCommands, MERGED_VIEWS, TOOLS, toolCommand, toolView, type Tool } from './model/cockpit';
import { daysText, nextMilestone } from './model/timeline';
import type { ViewNode } from './model/views';
import {
  CLOSE_TOOL, CombinedView, declaresVersion, FIRST_CHECK, MORE_TOOLS, moreTools, RELEASE_TAB,
  section, sidebarFiles, ToolsPanel, UPDATE_HANDOFF, type SidebarFiles, type ToolPicker,
} from './ui/cockpit';
import { NodeTree } from './ui/tree';
import { todayAction } from './model/todayActions';
import { DetailsView, openFile } from './ui/preview';
import { RowActions, type ConfirmDispatch, type TaskAgentPicker } from './ui/rowActions';
import { PdfViewer } from './ui/pdfViewer';
import { COMMANDS, OPEN_ROW_COMMAND } from './ui/tree';
import { isRunId } from './model/tonight';
import { watchdogRows, type Notice } from './model/sprint';
import type { ContractCheckResult } from './model/upgrade';

export const OUTPUT_CHANNEL_NAME = 'Bio-STEWARD';
export const SELECT_PROJECT_COMMAND = 'bioSteward.selectProject';

// Returned from activate() only when VS Code runs the extension's own tests (ExtensionMode.Test).
export interface TestApi {
  // The active project (the one the views and the status bar show).
  readonly project: Project;
  readonly projects: readonly Project[];
  readonly selection: ActiveProject<Project>;
  readonly overview: OverviewView;
  readonly results: ResultsView;
  readonly statusBar: VerdictStatusBar;
  readonly checks: CombinedView;
  readonly work: CombinedView;
  readonly publication: CombinedView;
  readonly sidebar: ReadonlyMap<string, SidebarFiles>;
  readonly approvalsVisible: boolean;
  readonly toolsPanel: ToolsPanel;
  readonly walkTrees: ReadonlyMap<string, NodeTree>;
  readonly sprintPage: SprintSummaryView;
  readonly toolViews: Readonly<Partial<Record<Tool, vscode.TreeView<ViewNode>>>>;
  readonly chooseTool: ToolPicker;
  readonly lastSeen: LastSeen;
  readonly explain: ExplainView;
  readonly details: DetailsView;
  readonly resume: ResumeView;
  readonly init: InitView;
  readonly skills: SkillsView;
  readonly skillsInstall: SkillsInstall;
  readonly today: TodayView;
  setMessagePrompts(prompts?: MessagePrompts): void;
  setToolRowInteraction(hooks?: {
    readonly command?: (id: string, ...args: unknown[]) => Thenable<unknown>;
    readonly pickSkills?: typeof pickSkillsInstall;
  }): void;
  readonly whereAmI: WhereAmIView;
  readonly openWhereAmILink: (uri: vscode.Uri) => Promise<vscode.Uri | undefined>;
  // 0.2.0 P3 and P4: the Tasks and Tokens panels, and the task-window action with a test confirmation.
  readonly tasks: TasksView;
  readonly tokens: {
    readonly view: TokensView;
    window(action: 'start' | 'done', root: string, id: string, confirm: Confirm): Promise<RunResult | undefined>;
  };
  // 0.2.0 P5 (design v0.8): the Approvals cards, View exactly what you are approving, and ✍ Sign with
  // test hooks (the modal's answer, the typed name, the terminal). A link's arguments: full nonce, project index,
  // page generation (U09).
  readonly approvals: {
    readonly view: ApprovalsView;
    viewPayload(nonce: unknown, index: unknown, generation: unknown): Promise<{ uri: vscode.Uri; text: string } | undefined>;
    sign(nonce: unknown, index: unknown, generation: unknown, hooks: SigningHooks): Promise<SigningOutcome | undefined>;
    signWithPasskey(nonce: unknown, index: unknown, generation: unknown, hooks: PasskeyHooks): Promise<PasskeyOutcome | undefined>;
  };
  // 0.2.0 P6, P7: the Decisions panel and Open DECISIONS.md, and the Drift panel (timeline states only).
  readonly decisions: {
    readonly view: DecisionsView;
    open(root?: string): Promise<vscode.Uri | undefined>;
  };
  // V01: the Timeline panel and the Schedule page (the last one shown).
  readonly timeline: {
    readonly view: TimelineView;
    showSchedule(root?: string): Promise<ScheduleShown | undefined>;
  };
  readonly plans: PlansView;
  readonly releaseReadiness: ReleaseReadinessView;
  readonly researchMap: ResearchMapViews;
  // B01: the Agents group's Handoffs, Sprint History and Token Trends.
  readonly agentWorkspace: AgentWorkspaceViews;
  readonly workerAvailability: WorkerAvailabilityView;
  readonly researchRecords: RecordsView;
  readonly studies: RecordsView;
  readonly validation: {
    readonly view: ValidationView;
    create(root: string, draft: ValidationDraft, confirm: Confirm): Promise<vscode.Uri | undefined>;
  };
  readonly path: PublicationView;
  readonly reviews: PublicationView;
  // W01: the Papers panel with its per-machine pins, and the Talks panel.
  readonly papers: { readonly view: PapersView; readonly pins: PaperPins };
  readonly talks: TalksView;
  // N03: the built-in PDF viewer that Open PDF and Open Export use.
  readonly pdfViewer: PdfViewer;
  // The active sprint and its notifications.
  readonly sprint: {
    readonly view: SprintView;
    readonly live: LiveSprint | undefined;
    readonly notices: readonly Notice[];
  };
  // E01: every panel refresh that ran (panel, start, end), newest last.
  readonly refreshes: readonly RefreshRecord[];
  // E03: the notifications bell, local per-machine read state, details page, and Upgrade CLI with test hooks.
  readonly notifications: {
    readonly readStore: NotificationsReadStore;
    readonly bell: NotificationsBell;
    openDetails(target: unknown): Promise<vscode.Uri | undefined>;
    markRead(target: unknown): Promise<boolean>;
    markUnread(target: unknown): Promise<boolean>;
    markAllRead(target?: unknown): Promise<boolean>;
  };
  readonly upgrade: {
    run(root?: string, hooks?: UpgradeHooks): Promise<UpgradeOutcome | undefined>;
    contractCheck(project?: Project, beforeVersion?: string): Promise<ContractCheckResult>;
    readonly lastContractCheck: ContractCheckResult | undefined;
    setInstallerPicker(pick?: UpgradeHooks['pickInstaller']): void;
  };
  readonly taskActions: {
    brief(input: unknown, pick: TaskAgentPicker): Promise<string | undefined>;
    dispatch(input: unknown, pick: TaskAgentPicker, confirm: ConfirmDispatch): Promise<void>;
  };
  // The last text this extension copied, available without reading the shared system clipboard.
  readonly clipboard: typeof lastCopy;
  // bioSteward.check.onSave (D3): every save the extension saw, and whether it asked for a check.
  readonly saves: readonly { readonly path: string; readonly triggered: boolean }[];
  readonly onSave: SaveTrigger<Project>;
}

interface Session extends vscode.Disposable {
  readonly projects: readonly Project[];
  readonly selection: ActiveProject<Project>;
  readonly sprints: ReadonlyMap<Project, LiveSprint>;
  add(folder: Folder): Project;
}

export async function activate(context: vscode.ExtensionContext): Promise<TestApi | undefined> {
  const log = vscode.window.createOutputChannel(OUTPUT_CHANNEL_NAME, { log: true });
  const lifetime = new AbortController();
  context.subscriptions.push(log, { dispose: () => lifetime.abort() });

  const manifest = context.extension.packageJSON as {
    version: string;
    bioSteward: { minimumCli: string; testedWithCli: string };
  };
  const detector = new FeatureDetector(manifest.bioSteward);
  const isTrusted = () => vscode.workspace.isTrusted && !lifetime.signal.aborted;

  log.info(`Bio-STEWARD extension ${manifest.version} activated`);
  log.info(`Workspace trusted: ${vscode.workspace.isTrusted}`);

  const overview = new OverviewView();
  const results = new ResultsView(context.workspaceState);
  const statusBar = new VerdictStatusBar();
  const explain = new ExplainView(() => session?.selection.active);
  const resume = new ResumeView();
  const notificationsReadStore = new NotificationsReadStore(context.globalState);
  const today = new TodayView(() => firstUse(), (root) => {
    const project = session?.projects.find((item) => item.root === root);
    return project ? selectedGate(project) : 'default';
  });
  let todayMessagePrompts = messagePrompts;
  const details = new DetailsView();
  const sprintPage = new SprintSummaryView(details);
  context.subscriptions.push(sprintPage);
  const notificationsBell = new NotificationsBell(notificationsReadStore, async (entry) => {
    const project = projectAt(entry.root);
    if (!isTrusted() || !project) return;
    if (entry.checks) {
      await openProjectChecks(project);
      return vscode.Uri.file(project.root);
    }
    if (entry.sprintTarget) return rows.openSprint(project, entry.sprintTarget);
    if (entry.approvalNonce) {
      const current = session;
      if (!current) return;
      if (project.state.approvals?.kind !== 'ready') await readPendingApprovals(project);
      if (current !== session || !isTrusted()) return;
      await approvals.update(current.projects, true);
      if (current !== session || !isTrusted()) return;
      if (!approvals.focus(project.root, entry.approvalNonce)) {
        await approvalUnavailable(current.projects, approvals, current.projects.indexOf(project));
        return;
      }
      await updateApprovalsContext();
      if (await approvals.reveal() && current === session && isTrusted()) return true as const;
      return;
    }
    if (entry.decision) return rows.openHandoffDecision(project, entry.decision);
    if (entry.item.kind === 'milestone') {
      if (!entry.milestoneId) return details.showSummary(entry.item.title, ['The command-line tool did not identify this milestone.']);
      return rows.milestone(project, entry.milestoneId, entry.item.title);
    }
    return entry.path ? rows.projectFile(project, entry.path) : undefined;
  }, (root) => lastSeen.before(root) !== undefined);
  const tasks = new TasksView();
  const approvals = new ApprovalsView();
  const payloadDocuments = new PayloadDocuments();
  const decisions = new DecisionsView();
  const timeline = new TimelineView();
  const schedules = new SchedulePages();
  const plans = new PlansView();
  const releaseReadiness = new ReleaseReadinessView();
  const researchMap = new ResearchMapViews(details);
  const agentWorkspace = new AgentWorkspaceViews();
  const workerAvailability = new WorkerAvailabilityView();
  const validation = new ValidationView();
  const researchRecords = new RecordsView('researchRecords');
  const studies = new RecordsView('studies');
  const paperPins = new PaperPins(context.globalState);
  const papers = new PapersView(paperPins);
  const talks = new TalksView();
  const pdfViewer = new PdfViewer(context.extensionUri, (line) => log.info(line));
  context.subscriptions.push(pdfViewer);
  const path = new PublicationView('path');
  const reviews = new PublicationView('reviews');
  const tokens = new TokensView(() => session?.projects ?? [], isTrusted);
  const lastSeen = new LastSeen(context.globalState, () => (session?.projects ?? []).map((project) => project.root));
  const selectedGate = (project: Project) =>
    vscode.workspace.getConfiguration('bioSteward', vscode.Uri.file(project.root)).get('gate', 'default');
  const whereAmI = new WhereAmIView({
    gate: selectedGate,
    extensionId: context.extension.id,
    lastSeen: (project) => lastSeen.before(project.root),
  });
  const init = new InitView(async (root, quick) => {
    const folder = vscode.workspace.workspaceFolders?.find(({ uri }) => uri.fsPath === root);
    if (!folder) return;
    const current = session;
    let project = current?.projects.find((candidate) => candidate.root === root);
    if (project) {
      uninitialized.delete(root);
    } else if (current && !uninitialized.size) {
      project = current.add(folder);
    } else {
      project = await build(root);
    }
    if (!project) return;
    await updateSidebar(session?.projects ?? []);
    session?.selection.select(project);
    if (project.state.cli.kind !== 'ready') await project.detect();
    if (!quick) await project.runCheck(undefined, true);
    void vscode.commands.executeCommand('setContext', 'bioSteward.initCompleted', true);
    if (quick) render();
    else await vscode.commands.executeCommand(`${OVERVIEW_VIEW}.focus`);
  });
  const skills = new SkillsView();
  const skillsInstall = new SkillsInstall(async (project, stdout) => {
    log.info(`[${project.name}] Agent Skills installed`);
    const table = printedSkillsTable(stdout);
    if (table) {
      log.info(`[${project.name}] Add the printed [skills] table to steward.toml for rule R-60.`);
      void vscode.window.showInformationMessage(
        'Bio-STEWARD: Agent Skills were installed. Add the printed skills section to your project configuration so Bio-STEWARD can check that skill folders stay in sync.',
        'Copy Table').then(async (action) => {
        if (action) await copyText(`${table}\n`);
      });
    }
    await project.runScopedCheck({ areas: ['skills'] });
    if (project === session?.selection.active) await skills.update(project, (session?.projects.length ?? 0) > 1 ? project.name : undefined);
  });
  const sprintView = new SprintView();
  const toolsPanel = new ToolsPanel();
  const files = new Map<string, SidebarFiles>();
  const problemDocuments = new ProblemDocuments();
  context.subscriptions.push(problemDocuments);
  const checkHeading = new NodeTree();
  const milestoneTree = new NodeTree();
  const checks = new CombinedView(OVERVIEW_VIEW, [checkHeading], () => checkHeading.nodes);
  const checkClock = setInterval(() => {
    const project = session?.selection.active;
    if (project?.state.full && checks.view.visible && files.get(project.root)?.project) {
      checkHeading.set(checksNodes(project.state, project.root, selectedGate(project)));
    }
  }, 60_000);
  context.subscriptions.push({ dispose: () => clearInterval(checkClock) });
  const work = new CombinedView(PANELS.tasks.view, [sprintView.tree, tasks.tree, milestoneTree, tasks.historyTree], () => [
    ...sprintView.tree.nodes.filter((node) => node.contexts?.includes('running')),
    ...tasks.tree.nodes,
    ...milestoneTree.nodes,
    ...sprintView.tree.nodes.filter((node) => !node.contexts?.includes('running')),
    ...pastSprintsSection(tasks.historyTree.nodes),
  ]);
  const publication = new CombinedView(PANELS.papers.view, [papers.tree, path.tree, reviews.tree, talks.tree], () => {
    const rows = (tree: NodeTree, kind: ViewNode['kind']): ViewNode[] => tree.nodes.flatMap((node) => {
      if (node.kind === kind) return [node];
      const children = node.children?.filter((child) => child.kind === kind);
      return children?.length ? [{ ...node, kind: 'shell-section' as const, children }] : [];
    });
    return [
      ...section('publication/papers', 'Papers', rows(papers.tree, 'paper')),
      ...section('publication/path', 'Publication path', rows(path.tree, 'path-stage')),
      ...section('publication/reviews', 'Review rounds', rows(reviews.tree, 'review-round')),
      ...section('publication/talks', 'Talks', rows(talks.tree, 'talk')),
    ];
  });
  const shownNotices: Notice[] = [];
  const refreshes = new Refreshes();
  const saves: { path: string; triggered: boolean }[] = [];
  // D3: a full check after a save, debounced 2 s, one at a time per project, trusted workspaces only.
  const onSave = new SaveTrigger<Project>(async (project) => {
    if (!isTrusted() || !session?.projects.includes(project)) return;
    log.info(`[${project.name}] steward check after a save (bioSteward.check.onSave)`);
    await project.runCheck();
  });
  context.subscriptions.push(overview, results, statusBar, checks, work, publication, checkHeading, milestoneTree, explain, resume, init, skills, skillsInstall,
    sprintView, onSave, today, whereAmI, lastSeen, tasks, tokens, approvals,
    payloadDocuments, decisions, timeline, schedules, plans, releaseReadiness, researchMap, agentWorkspace, workerAvailability, validation, researchRecords, studies,
    paperPins, papers, talks, path, reviews, notificationsReadStore, notificationsBell, details);

  let session: Session | undefined;
  const rtcBoard = new RtcBoardView(() => session?.selection.active, isTrusted);
  const hangar = new HangarView(() => session?.selection.active, isTrusted);
  context.subscriptions.push(hangar, vscode.window.registerWebviewViewProvider(HANGAR_VIEW, hangar),
    vscode.commands.registerCommand(HANGAR_REFRESH, () => hangar.refresh()),
    vscode.commands.registerCommand(HANGAR_FIND, () => hangar.find()),
    vscode.commands.registerCommand(HANGAR_ACT, (action: unknown, id: unknown, page: unknown) => hangar.act(action, id, page)));
  context.subscriptions.push(rtcBoard, vscode.window.registerWebviewViewProvider('bioSteward.rtc', rtcBoard),
    vscode.commands.registerCommand('bioSteward.rtc.refresh', () => rtcBoard.refresh()),
    ...(['story', 'debrief'] as const).map(kind => vscode.commands.registerCommand(`bioSteward.${kind}.open`, async () => {
      const project = session?.selection.active;
      if (!isTrusted() || !project) return;
      if (kind === 'story') {
        const story = await project.rowRead(commands.storyJson());
        if (!isTrusted() || project !== session?.selection.active) return;
        if (story?.kind === 'completed' && story.exitCode === 0) {
          try {
            const document = JSON.parse(story.stdout);
            if (document.schema === 'steward.story/0.1' && document.story?.exists === true &&
                typeof document.story.path === 'string') {
              const path = await unlinkedFile(project.root, document.story.path);
              if (!isTrusted() || project !== session?.selection.active) return;
              if (path) { await openFile(vscode.Uri.file(path)); return; }
            }
          } catch { /* An unreadable story record falls back to the CLI facts below. */ }
        }
      }
      const result = await project.rowRead(kind === 'story' ? commands.story() : commands.debrief());
      if (!isTrusted() || project !== session?.selection.active) return;
      details.showSummary(kind === 'story' ? 'Research story' : 'Researcher debrief', [pageText(result, project.state.cli)]);
    })));

  let initProject: Project | undefined;
  let pickingInit = false;
  let uninitialized = new Set<string>();
  const workspaceRoots = () => (vscode.workspace.workspaceFolders ?? []).map(({ uri }) => uri.fsPath);
  const queueBeforeDiscovery = new WeakMap<Project, Project['state']['approvals']>();
  let approvalsVisible = false;
  let approvalsContext: Thenable<unknown> | undefined;
  const updateApprovalsContext = () => {
    const visible = Boolean(isTrusted() && session?.projects.some((project) => {
      const queue = project.state.approvals;
      return files.get(project.root)?.pending && (project.state.cli.kind === 'too-old'
        || (queue !== queueBeforeDiscovery.get(project) && hasActionableApprovals(queue)));
    }));
    if (visible !== approvalsVisible) {
      approvalsVisible = visible;
      approvalsContext = vscode.commands.executeCommand('setContext', 'bioSteward.shell.approvals', visible);
    }
    return approvalsContext;
  };
  const approvalReads = new WeakMap<Project, ReturnType<Project['refreshApprovals']>>();
  const readPendingApprovals = (project: Project, force = false) => {
    if (!isTrusted() || !files.get(project.root)?.pending || !session?.projects.includes(project)) return;
    const running = approvalReads.get(project);
    if (running && !force) return running;
    const read = project.refreshApprovals().finally(() => {
      if (approvalReads.get(project) === read) approvalReads.delete(project);
    });
    approvalReads.set(project, read);
    return read;
  };
  let filesGeneration = 0;
  const updateSidebar = async (projects: readonly Project[], changedQueues: ReadonlySet<string> = new Set()) => {
    const generation = ++filesGeneration;
    const inspected = await Promise.all(projects.map(async ({ root }) => [root, await sidebarFiles(root, isTrusted())] as const));
    if (generation !== filesGeneration || lifetime.signal.aborted) return;
    const knownQueues = new Set([...files].filter(([, state]) => state.pending).map(([root]) => root));
    files.clear();
    for (const [root, state] of inspected) files.set(root, state);
    const newlyPending = new Set(projects.filter(({ root }) => files.get(root)?.pending && !knownQueues.has(root)));
    for (const project of newlyPending) queueBeforeDiscovery.set(project, project.state.approvals);
    updateApprovalsContext();
    if (![...files.values()].some((state) => state.project)) await toolsPanel.show();
    if (generation !== filesGeneration || lifetime.signal.aborted) return;
    const project = inspected.some(([, state]) => state.project);
    await vscode.commands.executeCommand('setContext', 'bioSteward.hasProject', project);
    if (generation !== filesGeneration || lifetime.signal.aborted) return;
    await Promise.all(Object.entries({
      project,
      work: inspected.some(([, state]) => state.work),
      publication: inspected.some(([, state]) => state.paper || state.talk),
    }).map(([key, value]) => vscode.commands.executeCommand('setContext', `bioSteward.shell.${key}`, value)));
    if (generation !== filesGeneration || lifetime.signal.aborted) return;
    for (const project of projects) {
      if (detectedProjects.has(project) && (newlyPending.has(project) || changedQueues.has(project.root))) {
        void readPendingApprovals(project);
      }
    }
  };
  const firstUse = (): ViewNode | undefined => {
    const project = session?.selection.active;
    if (project?.state.cli.kind === 'ready' && isTrusted() && !files.has(project.root)) return;
    return gettingStarted(project && {
      root: project.root, state: project.state, configured: files.get(project.root)?.project === true, gate: selectedGate(project),
      name: (session?.projects.length ?? 0) > 1 ? project.name : undefined,
    }, Boolean(vscode.workspace.workspaceFolders?.length), isTrusted());
  };

  const storageBase = (context.storageUri ?? context.globalStorageUri).fsPath;
  const createProject = (root: string, watch = true) => new Project({
    root, storage: storageFor(storageBase, root), detector, minimumCli: manifest.bioSteward.minimumCli,
    log, isTrusted: () => isTrusted() && workspaceRoots().includes(root), workspaceRoots, watch,
    // V01: with several projects open, the research timeline reads them all.
    allProjects: () => (session?.projects.length ?? 0) > 1,
    // E02: Token Trends passes the machine's log settings, as Tokens does (the CLI reads the files).
    tokenLogs: () => selectLogs(logSettings()),
    panelVisible: (panel) => panelVisibility(panel),
    onDetected: (project) => {
      detectedProjects.add(project);
      mcpServer.changed();
      if (!session?.projects.includes(project)) return;
      void readPendingApprovals(project);
      if (project === session.selection.active && workerAvailability.view.visible) void project.refreshWorkerAvailability();
      renderToday();
      for (const panel of panelReads) {
        if (panel.view.visible) {
          void panel.read(project, true);
        }
      }
    },
  });

  const renderSprint = () => {
    const project = session?.selection.active;
    const live = project && session?.sprints.get(project);
    const named = project && (session?.projects.length ?? 0) > 1 ? project.name : undefined;
    sprintView.update(live, isTrusted(), Date.now(), named);
    const timeline = project?.state.timeline;
    const next = project?.state.next;
    const target = (next?.kind === 'ready' ? next.doc.milestone : undefined)
      ?? (timeline?.kind === 'ready' ? nextMilestone(timeline.rows) : undefined);
    const action = target && 'action' in target ? todayAction(target.action) : undefined;
    milestoneTree.set(project && target && target.open_work > 0 && isTrusted() ? [{
      id: 'work/next-milestone', kind: 'today-milestone', root: project.root,
      nextItemId: action?.kind === 'open_milestone' ? action.target : target.id, label: target.title,
      description: [named, `${target.open_work} open`, daysText(target.days_left)].filter(Boolean).join(' · '),
      tooltip: 'Open the milestone to review what it needs.',
    }] : []);
  };

  const renderRecords = () => {
    researchRecords.update(session?.projects ?? [], isTrusted());
    studies.update(session?.projects ?? [], isTrusted());
  };

  const mcpServer = registerMcpServer(() => session?.projects ?? [], isTrusted);
  context.subscriptions.push(mcpServer);

  // Today shows every project, so any project's change redraws it (debounced: a check changes the state often).
  let todayTimer: ReturnType<typeof setTimeout> | undefined;
  const renderToday = () => {
    clearTimeout(todayTimer);
    todayTimer = setTimeout(() => {
      renderInbox();
      // P3 and P4 show every project too.
      tasks.update(session?.projects ?? [], isTrusted());
      tokens.update();
      void approvals.update(session?.projects ?? [], isTrusted());
      // P6 and P7 show every project too.
      decisions.update(session?.projects ?? [], isTrusted());
      void timeline.update(session?.projects ?? [], isTrusted());
      plans.update(session?.projects ?? [], isTrusted());
      releaseReadiness.update(session?.projects ?? [], isTrusted());
      researchMap.update(session?.projects ?? [], isTrusted());
      agentWorkspace.update(session?.projects ?? [], isTrusted());
      validation.update(session?.projects ?? [], isTrusted());
      renderRecords();
      path.update(session?.projects ?? [], isTrusted());
      reviews.update(session?.projects ?? [], isTrusted());
      papers.update(session?.projects ?? [], isTrusted());
      talks.update(session?.projects ?? [], isTrusted());
    }, 100);
  };
  const renderInbox = () => {
    const projects = (session?.projects ?? []).filter((project) => files.get(project.root)?.project);
    const trusted = isTrusted();
    const entries = notificationsBell.update(projects, trusted);
    const watchdog = trusted ? projects.filter((project) => project.state.trusted)
      .flatMap((project) => watchdogRows(session?.sprints.get(project)?.snapshots ?? [], project.root)) : [];
    today.update(projects, trusted, entries, watchdog);
    const count = notificationsBell.view.unread;
    today.tree.view!.badge = count ? { value: count, tooltip: notificationsBell.view.accessibility } : undefined;
    void vscode.commands.executeCommand('setContext', 'bioSteward.inboxUnread', count > 0);
  };
  context.subscriptions.push({ dispose: () => clearTimeout(todayTimer) }, notificationsReadStore.onDidChange(renderInbox),
    paperPins.onDidChange(() => papers.update(session?.projects ?? [], isTrusted())));
  // Refresh the owning project's queue after an approval terminal closes.
  const approvalTerminals = new Map<vscode.Terminal, Project>();
  // E03: the terminals Upgrade CLI opened, and the last post-upgrade contract check result.
  const upgradeTerminals = new Map<vscode.Terminal, { readonly project: Project; readonly beforeVersion: string }>();
  let lastContractCheck: ContractCheckResult | undefined;
  let pickInstaller: UpgradeHooks['pickInstaller'];
  const logInfo = (text: string) => log.info(text);
  const runUpgrade = async (root?: unknown, hooks?: UpgradeHooks): Promise<UpgradeOutcome | undefined> => {
    if (!isTrusted() || !session) return undefined;
    const outcome = await upgradeCli(session.projects, session.selection.active, root, { pickInstaller, ...hooks }, logInfo);
    if (outcome) {
      upgradeTerminals.set(outcome.terminal, { project: outcome.project, beforeVersion: outcome.beforeVersion });
    }
    return outcome;
  };
  const sign = async (nonce: unknown, index: unknown, generation: unknown, hooks?: SigningHooks): Promise<SigningOutcome | undefined> => {
    if (!isTrusted() || !session) return undefined;
    const outcome = await signCard(session.projects, approvals, nonce, index, generation, hooks, logInfo);
    if (outcome) {
      approvalTerminals.set(outcome.terminal, outcome.project);
      log.info(`[${outcome.project.name}] Sign: confirmed in the modal; running in a terminal: ${outcome.line}`);
    }
    return outcome;
  };
  const signWithPasskey = async (nonce: unknown, index: unknown, generation: unknown, hooks?: PasskeyHooks): Promise<PasskeyOutcome | undefined> => {
    if (!isTrusted() || !session) return undefined;
    const outcome = await signCardWithPasskey(session.projects, approvals, nonce, index, generation, hooks, logInfo);
    if (outcome) {
      log.info(`[${outcome.project.name}] Sign with passkey: ${outcome.step}; steward authorize receive · ${outcome.result.kind === 'completed' ? `exit ${outcome.result.exitCode}` : outcome.result.kind}`);
      if (isTrusted() && session?.projects.includes(outcome.project)) {
        void readPendingApprovals(outcome.project, true);
        void outcome.project.refreshNotifications();
      }
    }
    return outcome;
  };
  const showPayload = (nonce: unknown, index: unknown, generation: unknown) => isTrusted() && session
    ? viewPayload(session.projects, approvals, payloadDocuments, nonce, index, generation, logInfo) : Promise.resolve(undefined);
  const projectAt = (root: unknown) => session?.projects.find((project) => project.root === root);
  const openWhereAmILink = async (uri: vscode.Uri): Promise<vscode.Uri | undefined> => {
    const link = whereAmI.link(uri);
    const project = link && projectAt(link.root);
    if (!link || !project?.state.trusted || !isTrusted()) return;
    return link.target ? rows.openSprint(project, link.target) : rows.showHandoff(project);
  };

  const trees = {
    drift: timeline.milestonesTree, sprintHistory: tasks.historyTree, tokenTrends: tokens.trendsTree,
    overview: overview.tree, results: results.tree, checkHeading, milestoneTree, today: today.tree, tasks: tasks.tree, tokens: tokens.tree,
    decisions: decisions.tree, timeline: timeline.tree, plans: plans.tree, validation: validation.tree, path: path.tree, reviews: reviews.tree, skills: skills.tree, sprint: sprintView.tree,
    papers: papers.tree, talks: talks.tree,
    releaseReadiness: releaseReadiness.tree, researchMap: researchMap.mapTree, charts: researchMap.chartsTree,
    workerAvailability: workerAvailability.tree,
    handoffs: agentWorkspace.handoffsTree,
    researchRecords: researchRecords.tree, studies: studies.tree,
  };
  // Shared panes reveal and refresh their original data sources together.
  const detectedProjects = new WeakSet<Project>();
  const panelVisibility = (panel: PanelId): boolean => {
    if (panel === 'releaseReadiness') return releaseReadiness.visible;
    if (panel === 'drift') return trees.timeline.view?.visible === true;
    if (panel === 'tokenTrends') return trees.tokens.view?.visible === true;
    if (panel === 'tasks' || panel === 'sprint' || panel === 'sprintHistory') return work.view.visible;
    if (panel === 'overview' || panel === 'results') return checks.view.visible;
    if (panel === 'papers' || panel === 'reviews' || panel === 'path' || panel === 'talks') return publication.view.visible;
    if (panel === 'approvals') return approvals.visible;
    return trees[panel].view?.visible === true;
  };
  const panelReads = [
    { view: trees.today.view, read: (p: Project, detecting?: boolean) => Promise.all([
      p.refreshAudit(), p.refreshNext(), p.refreshTidy(), p.refreshTonight(), p.refreshLastPush(), ...(detecting ? [] : [p.refreshTimeline(), p.refreshNotifications()]),
    ]) },
    { view: work.view, read: (p: Project) => Promise.all([p.refreshTasks(), p.refreshSprintHistory()]) },
    { view: trees.decisions.view, read: (p: Project) => p.refreshDecisions() },
    { view: trees.timeline.view, read: (p: Project, detecting?: boolean) => Promise.all([p.refreshEvents(), ...(detecting ? [] : [p.refreshTimeline()])]) },
    { view: trees.plans.view, read: (p: Project) => p.refreshPlans() },
    { view: trees.researchMap.view, read: (p: Project) => p.refreshResearchMap(true) },
    { view: trees.charts.view, read: (p: Project) => p.refreshCharts() },
    { view: trees.researchRecords.view, read: (p: Project) => p.refreshRecords('researchRecords', true) },
    { view: trees.studies.view, read: (p: Project) => p.refreshRecords('studies', true) },
    { view: trees.handoffs.view, read: (p: Project) => p.refreshHandoffs() },
    { view: trees.validation.view, read: (p: Project) => p.refreshValidation() },
    { view: publication.view, read: (p: Project) => {
      const configured = files.get(p.root);
      return Promise.all([
        ...(configured?.paper ? [p.refreshPapers(), p.refreshReviews(), p.refreshPublicationPath()] : []),
        ...(configured?.talk ? [p.refreshTalks()] : []),
      ]);
    } },
  ].flatMap(({ view, read }) => view ? [{ view, read }] : []);
  for (const { view, read } of panelReads) {
    context.subscriptions.push(view.onDidChangeVisibility(() => {
      if (!view.visible || !isTrusted()) return;
      for (const project of session?.projects ?? []) {
        if (detectedProjects.has(project) && project.state.cli.kind === 'ready') void read(project);
      }
    }));
  }
  context.subscriptions.push(workerAvailability.view.onDidChangeVisibility(({ visible }) => {
    const project = session?.selection.active;
    workerAvailability.update(project, isTrusted());
    if (visible && isTrusted()) void project?.refreshWorkerAvailability();
  }));
  context.subscriptions.push(work.view.onDidChangeVisibility(() => {
    const project = session?.selection.active;
    if (work.view.visible && project && detectedProjects.has(project)) void session?.sprints.get(project)?.refreshNow();
  }));

  const rows = new RowActions(trees, () => session?.projects ?? [], sprintPage,
  details, resume, isTrusted,
  (uri) => pdfViewer.show(uri));
  const createValidation = async (project: Project | undefined, draft: ValidationDraft, confirm: Confirm) => {
    if (!isTrusted() || !project || !session?.projects.includes(project)) return;
    const result = await project.newValidation(draft, confirm);
    if (result.kind === 'unconfirmed' || result.kind === 'cancelled' || !isTrusted() || !session?.projects.includes(project)) return;
    if (result.kind !== 'completed' || result.exitCode !== 0) {
      const reason = result.kind === 'completed' ? result.stderr.trim() : '';
      void vscode.window.showWarningMessage(`Bio-STEWARD: Could not create the validation record. ${reason || 'See the output log.'}`);
      return;
    }
    await project.refreshValidation();
    validation.update(session?.projects ?? [], isTrusted());
    const recordPath = /^([^\r\n]+\.toml): created;/.exec(result.stdout)?.[1];
    if (recordPath) return rows.projectFile(project, recordPath);
    void vscode.window.showWarningMessage('Bio-STEWARD: Validation was created. Open the record from the Validation panel.');
    return undefined;
  };
  // W01: Pin / Unpin a paper: only one the project's current paper status names; kept per machine (PaperPins).
  const pinPaper = async (row: NonNullable<ReturnType<RowActions['resolve']>>, pinned: boolean) => {
    const paper = row.node.kind === 'paper' ? rows.paperFor(row) : undefined;
    if (!paper || !row.project) return false;
    return paperPins.set(row.project.root, paper.name, pinned);
  };
  const actOnReadiness = ({ project, node }: NonNullable<ReturnType<RowActions['resolve']>>, action: ReadinessAction) => {
    if (!project) return;
    return releaseReadiness.act(project, node, action,
      () => isTrusted() && project.state.trusted && (session?.projects.includes(project) ?? false),
      (path) => rows.projectFile(project, path), async (gate) => runCheck(project, gate), async (value) => {
        const target = sprintTarget(value);
        return target && rows.openSprint(project, target);
      });
  };
  const currentMessageProject = (project: Project) => {
    const cli = project.state.cli;
    return () => isTrusted() && cli.kind === 'ready' && project.state.cli === cli && project.state.trusted
      && Boolean(session?.projects.includes(project) && files.get(project.root)?.project);
  };
  const writeTodayRow = (node: ViewNode, action: 'reply' | 'noted') => {
    if (!isTrusted() || !node.contexts?.includes(action === 'reply' ? 'message-reply' : 'message-noted')) return;
    const projects = session?.projects ?? [];
    const entries = notificationsBell.entriesOf(projects, true);
    const targets = (node.messageKeys ?? [node.id]).map((key) => {
      const entry = entries.find((item) => item.key === key);
      const project = entry && projectAt(entry.root);
      const message = entry && messageTarget(entry);
      return project && message?.write === action ? { project, message, current: currentMessageProject(project) } : undefined;
    });
    if (!targets.length || targets.some((target) => !target)) return;
    return asUserRequest(async () => {
      if (action === 'reply' && targets[0] && targets.length === 1) await replyToMessage(targets[0], todayMessagePrompts);
      if (action === 'noted') await recordMessages(targets.filter((target) => target !== undefined), todayMessagePrompts);
      renderInbox();
    });
  };
  const runProjectCheck = async (project: Project) => {
    const current = session;
    if (await runCheck(project) === 'completed' && current === session && isTrusted()) await openProjectChecks(project);
  };
  const revealWorkTask = async (project: Project, target: SprintTarget): Promise<void> => {
    const current = session;
    if (!isTrusted() || !target.task || !current?.projects.includes(project) || !project.state.trusted) return;
    current.selection.select(project);
    await current.sprints.get(project)?.refresh();
    if (!isTrusted() || current !== session || current.selection.active !== project) return;
    const sprint = work.tree.nodes.find((node) => node.sprintTarget?.sprint === target.sprint);
    const task = sprint?.children?.find((node) => node.sprintTarget?.task === target.task);
    if (task) await work.view.reveal(task, { select: true, focus: true });
    else void vscode.window.showInformationMessage('This task is no longer shown in Work.');
  };
  const openTodayRow = (node: ViewNode, project?: Project) => {
    switch (node.command) {
      case 'openFolder': case 'manageTrust':
        return vscode.commands.executeCommand(COMMANDS[node.command].command);
      case 'redetectCli': case 'installCli':
        return vscode.commands.executeCommand(COMMANDS[node.command].command);
      case 'upgradeCli': return runUpgrade(project?.root);
      case 'runCheck': return project && runProjectCheck(project);
      case 'runFirstCheck': return project && runFirstCheck(project);
      case 'showChecks': return project && openProjectChecks(project);
      case 'setupProject': return project && setupProject(project);
      case 'openHangar':
        if (project && session?.projects.includes(project)) session.selection.select(project);
        return vscode.commands.executeCommand(`${HANGAR_VIEW}.focus`);
      case 'todayList': return today.showList(node.code, node.nextItemId, node.messageKeys);
      case 'showWorkTask': return project && node.sprintTarget && revealWorkTask(project, node.sprintTarget);
      case 'openNotification': return notificationsBell.openDetails(session?.projects ?? [], isTrusted(), node);
      case 'openFile': return project && node.path && rows.projectFile(project, node.path);
      case 'approveRuns': case 'startRun': {
        const ids = node.messageKeys ?? [];
        if (!project || !isTrusted() || !project.state.trusted || !ids.length || !ids.every(isRunId)) return;
        return node.command === 'startRun' ? stageRunStart(project, ids[0], node.folder) : openRunApproval(project, ids);
      }
      case 'settleMachine': return project && isTrusted() && project.state.trusted && node.code ? stageMachine(project, node.code) : undefined;
      case 'pullMessages': {
        const peer = node.code;
        if (!project || !peer) return;
        return asUserRequest(async () => {
          const terminal = await pullMessages({ project, current: currentMessageProject(project) }, peer, todayMessagePrompts);
          renderInbox();
          return terminal;
        });
      }
      default: return undefined;
    }
  };
  let runToolCommand: (id: string, ...args: unknown[]) => Thenable<unknown> = vscode.commands.executeCommand;
  let pickSkillFolders = pickSkillsInstall;
  const nextRowAction = ({ node, project }: NonNullable<ReturnType<RowActions['resolve']>>) => {
    switch (node.command) {
      case 'checkSkills': return checkArea(project, 'skills');
      case 'installSkills': return runToolCommand(INSTALL_SKILLS_COMMAND, project?.root);
      case 'openTokenSettings': return runToolCommand(COMMANDS.openTokenSettings.command,
        node.code ? `@id:${node.description}` : 'bioSteward.tokens');
      case 'showLog': return runToolCommand(COMMANDS.showLog.command);
      case 'startTokenWindow': return project && runToolCommand(START_WINDOW_COMMAND, project.root);
      case 'runCheck': return project && runCheck(project);
      default: return undefined;
    }
  };
  const rowCommands: Record<string, (row: NonNullable<ReturnType<RowActions['resolve']>>) => unknown> = {
    [OPEN_ROW_COMMAND]: (row) => {
      const { project, node } = row;
      if (row.panel === 'today' || node.command === 'showWorkTask' || node.command === 'installCli' || node.command === 'upgradeCli') return openTodayRow(node, project);
      if (node.command === 'runCheck' || node.command === 'checkSkills' || node.command === 'installSkills'
        || node.command === 'openTokenSettings' || node.command === 'showLog' || node.command === 'startTokenWindow') return nextRowAction(row);
      if (row.panel === 'releaseReadiness') return showReadiness();
      if (row.panel === 'checkHeading' && node.ref) {
        return rows.openFinding(row, true).then(async (uri) => {
          if (!uri && isTrusted() && session?.selection.active === project) await explain.show(node);
          return uri;
        });
      }
      if (row.panel === 'overview' && node.kind === 'ref' && !node.rerunGate) {
        return rows.openFinding(row, true).then((uri) => uri ?? rows.open(row));
      }
      if (project) {
        const current = () => isTrusted() && (session?.projects.includes(project) ?? false);
        if (row.panel === 'researchMap' && node.kind === 'research-map-image') return researchMap.showMap(project, current);
        if (row.panel === 'charts' && node.kind === 'chart') return researchMap.showChart(project, node, current);
        // T8: a headline row opens the same chart, which draws the headline above the bars.
        if (row.panel === 'tokenTrends' && (node.kind === 'trend-image' || node.kind === 'trend-headline')) {
          return agentWorkspace.showChart(project, current);
        }
      }
      return rows.open(row);
    },
    'bioSteward.row.openReadinessFix': (row) => actOnReadiness(row, row.node.sprintTarget ? 'open_sprint' : 'open_file') ?? showReadiness(),
    'bioSteward.row.copyReadinessFix': () => showReadiness(),
    'bioSteward.row.buildReviewLetter': (row) => rows.buildReviewLetter(row),
    'bioSteward.row.openPlan': (row) => rows.openPlan(row),
    'bioSteward.row.planTasks': (row) => rows.showPlanTasks(row),
    // W01: Papers and Talks.
    'bioSteward.row.openPdf': (row) => rows.openPdf(row),
    'bioSteward.row.openExport': (row) => rows.openExport(row),
    'bioSteward.row.publicationDetails': (row) => rows.openPublicationSource(row),
    'bioSteward.row.pinPaper': (row) => pinPaper(row, true),
    'bioSteward.row.unpinPaper': (row) => pinPaper(row, false),
    'bioSteward.row.resume': (row) => row.panel === 'today' ? openTodayRow(row.node, row.project) : rows.open(row),
    'bioSteward.row.openText': (row) => row.panel === 'today' && !row.node.path
      ? openTodayRow(row.node, row.project) : rows.open(row, true),
    'bioSteward.row.copyPath': (row) => rows.useFile(row, 'copy'),
    'bioSteward.row.reveal': (row) => rows.useFile(row, 'reveal'),
    'bioSteward.row.openFinding': (row) => rows.openFinding(row),
    'bioSteward.row.handToAgent': (row) => rows.handToAgent(row),
    'bioSteward.row.dispatch': (row) => rows.dispatch(row),
    'bioSteward.row.tokenTask': (row) => rows.openTokenTask(row),
    'bioSteward.row.models': (row) => rows.showModels(row),
    'bioSteward.row.milestone': (row) => rows.openMilestone(row),
    'bioSteward.row.blockers': (row) => rows.showBlockers(row),
    'bioSteward.row.openDecision': (row) => rows.openDecision(row),
    'bioSteward.row.recordDecision': (row) => rows.openDecisions(session?.projects ?? [], row.node, true, true),
    'bioSteward.row.todayApproval': (row) => openTodayRow(row.node, row.project),
    'bioSteward.row.todaySprint': (row) => openTodayRow(row.node, row.project),
    'bioSteward.row.milestoneBrief': (row) => rows.handToAgent(row),
    'bioSteward.row.exchangeOpen': (row) => openTodayRow(row.node, row.project),
    'bioSteward.row.exchangePull': (row) => row.node.command === 'pullMessages' ? openTodayRow(row.node, row.project) : undefined,
    'bioSteward.row.exchangeRead': (row) => notificationsBell.markRead(session?.projects ?? [], isTrusted(), row.node),
    'bioSteward.row.exchangeRespond': (row) => row.node.contexts?.includes('message-reply')
      ? writeTodayRow(row.node, 'reply') : openTodayRow(row.node, row.project),
    'bioSteward.row.exchangeNoted': (row) => writeTodayRow(row.node, 'noted'),
    'bioSteward.row.sprintLog': (row) => rows.sprint(row, 'log'),
    'bioSteward.row.sprintHold': (row) => rows.sprint(row, 'hold'),
    'bioSteward.row.sprintDiff': (row) => rows.sprint(row, 'diff'),
    'bioSteward.row.next': nextRowAction,
  };

  const render = () => {
    const project = session?.selection.active;
    const cli = project?.state.cli;
    void vscode.commands.executeCommand('setContext', 'bioSteward.canPruneApprovals',
      (session?.projects ?? []).some((p) => p.canPruneApprovals && files.get(p.root)?.project));
    const blocked = project?.state.trusted && cli?.kind === 'too-old' ? upgradeRequiredNode(project.root, cli.minimum) : undefined;
    // All project runners use the same machine-level CLI locator.
    for (const [id, tree] of Object.entries(trees)) {
      if (id !== 'checkHeading' && id !== 'milestoneTree' && id !== 'today' && id !== 'workerAvailability') tree.setOverride(blocked);
    }
    workerAvailability.update(project, isTrusted());
    renderSprint();
    renderToday();
    if (!project) {
      overview.tree.set([]);
      statusBar.update(undefined);
      checkHeading.set([]);
      void skills.update(undefined);
      void vscode.commands.executeCommand('setContext', 'bioSteward.empty', 'no-folder');
      return;
    }
    const { state } = project;
    const configured = files.get(project.root)?.project;
    checks.view.description = (session?.projects.length ?? 0) > 1 ? project.name : undefined;
    overview.update(state, project.root);
    void results.update(state, project.root);
    const gate = selectedGate(project);
    statusBar.update(configured ? state : undefined, project.name, gate);
    checkHeading.set(configured ? checksNodes(state, project.root, gate) : []);
    const several = (session?.projects.length ?? 0) > 1 ? project.name : undefined;
    void skills.update(blocked ? undefined : project, several);
    const empty = emptyState(state);
    void vscode.commands.executeCommand('setContext', 'bioSteward.empty',
      empty === 'no-report' && !configured ? 'uninitialized' : empty ?? '');
  };

  const build = async (initializedRoot?: string): Promise<Project | undefined> => {
    const folders = await projectFolders(vscode.workspace.workspaceFolders ?? []);
    const unconfigured = await Promise.all(folders.map(async ({ uri }) => await canInitialize(uri.fsPath) ? uri.fsPath : undefined));
    if (lifetime.signal.aborted) return;
    uninitialized = new Set(unconfigured.filter((root) => root !== undefined));
    session?.dispose();
    session = undefined;
    mcpServer.changed(); // a removed project's server is offered no longer
    if (!folders.length) {
      await updateSidebar([]);
      render();
      return;
    }
    const disposables: vscode.Disposable[] = [];
    const sprints = new Map<Project, LiveSprint>();
    const attach = (folder: Folder) => {
      const project = createProject(folder.uri.fsPath);
      const live = new LiveSprint({
        root: folder.uri.fsPath, log,
        // E04: the full form, when the project's CLI offers `sprint status --format json`.
        statusVisible: () => Boolean(work.view.visible && session?.selection.active === project && detectedProjects.has(project)),
        status: (id) => project.sprintStatus(id),
        isTrusted: () => isTrusted() && workspaceRoots().includes(folder.uri.fsPath),
        notify: (notice) => {
          shownNotices.push(notice);
          log.info(`[${project.name}] ${notice.message}${notice.detail ? ` ${notice.detail}` : ''}`);
        },
      });
      sprints.set(project, live);
      let snapshots = live.snapshots;
      disposables.push(live, live.onDidChange(() => {
        if (project === session?.selection.active) renderSprint();
        if (snapshots !== live.snapshots) {
          snapshots = live.snapshots;
          renderToday();
        }
      }));
      void live.refresh();
      const problems = new ProblemsView(folder.uri, problemDocuments);
      const updateProblems = () => {
        const settings = vscode.workspace.getConfiguration('bioSteward', folder.uri);
        const unknown = settings.get<string>('diagnostics.unknownSeverity') === 'warning' ? 'warning' : 'information';
        void problems.update(project.state.trusted && project.state.cli.kind !== 'too-old' ? project.state.full : undefined, unknown);
      };
      let cliKey = cliStateKey(project.state.cli);
      disposables.push(project, problems, project.onDidChange(() => {
        // The board's first read can precede CLI detection; it re-reads when the active project's CLI changes.
        const key = cliStateKey(project.state.cli);
        if (key !== cliKey) {
          cliKey = key;
          if (project === session?.selection.active) { void rtcBoard.refresh(); void hangar.refresh(true); }
        }
        updateProblems();
        updateApprovalsContext();
        renderToday();
        if (project === session?.selection.active) render();
      }), vscode.workspace.onDidChangeConfiguration((event) => {
        if (event.affectsConfiguration('bioSteward.diagnostics.unknownSeverity', folder.uri)) updateProblems();
      }));
      return project;
    };
    const projects = folders.map(attach);
    log.info(`Projects: ${projects.map((p) => `${p.name} (${p.root})`).join(' · ')}`);
    const selection = new ActiveProject(projects);
    selection.follow(vscode.window.activeTextEditor?.document.uri);
    const initialized = projects.find((project) => project.root === initializedRoot);
    if (initialized) selection.select(initialized);
    disposables.push(selection, selection.onDidChange((project) => {
      render();
      void rtcBoard.refresh();
      void hangar.refresh(true);
      if (work.view.visible && detectedProjects.has(project)) void sprints.get(project)?.refreshNow();
      if (workerAvailability.view.visible && isTrusted()) void project.refreshWorkerAvailability();
    }));
    session = {
      projects, selection, sprints,
      add(folder) {
        const project = attach(folder);
        projects.push(project);
        void vscode.commands.executeCommand('setContext', 'bioSteward.multiProject', true);
        return project;
      },
      dispose: () => {
        projects.forEach((project) => onSave.forget(project));
        disposables.forEach((d) => d.dispose());
      },
    };
    void vscode.commands.executeCommand('setContext', 'bioSteward.multiProject', projects.length > 1);
    await updateSidebar(projects);
    render();
    // Detection runs in the background; activation does not wait for the CLI.
    void Promise.all(projects.filter((project) => project !== initialized).map((project) => project.detect()));
    await initialized?.detect();
    return initialized;
  };

  const runCheck = (project: Project | undefined, gate?: string) => {
    if (!isTrusted() || !project) return undefined;
    return vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: `Checking ${project.name}…`, cancellable: true },
      async (_progress, token) => {
        const cancel = new AbortController();
        const subscription = token.onCancellationRequested(() => cancel.abort());
        try {
          return await project.runCheck(cancel.signal, false, gate);
        } finally {
          subscription.dispose();
        }
      });
  };

  const runFirstCheck = async (project = session?.selection.active) => {
    const current = session;
    if (!project || !files.get(project.root)?.project || project.state.full || project.state.run === 'running') return;
    if (await runCheck(project) === 'completed' && session === current && isTrusted()) {
      session?.selection.select(project);
      await vscode.commands.executeCommand(`${OVERVIEW_VIEW}.focus`);
    }
  };
  const showReadiness = async () => {
    if (!isTrusted() || !session?.projects.some((p) => files.get(p.root)?.project)) return;
    releaseReadiness.update(session.projects, true);
    const panel = releaseReadiness.show();
    await Promise.all(session.projects.map((project) => project.refreshReleaseReadiness()));
    releaseReadiness.update(session?.projects ?? [], isTrusted());
    return panel;
  };
  const openProjectChecks = async (project: Project) => {
    session?.selection.select(project);
    await vscode.commands.executeCommand(`${OVERVIEW_VIEW}.focus`);
  };
  const openToday = async () => {
    await vscode.commands.executeCommand('bioSteward.today.focus');
    await today.revealInbox();
  };
  const setupProject = async (project: Project) => {
    if (!isTrusted() || pickingInit || init.applying) return;
    pickingInit = true;
    try {
      const choice = await vscode.window.showQuickPick(['Quick setup', 'Custom setup…'], {
        title: 'Set up this project',
      });
      if (!isTrusted() || !session?.projects.includes(project) || !project.cliPath) return;
      if (choice === 'Custom setup…') return await vscode.commands.executeCommand(INIT_WALKTHROUGH_COMMAND);
      if (choice === 'Quick setup') await init.preview(project, {}, true);
      return undefined;
    } finally {
      pickingInit = false;
    }
  };
  const showChecks = () => vscode.commands.executeCommand(
    [...files.values()].some((state) => state.project) ? `${OVERVIEW_VIEW}.focus` : 'bioSteward.today.focus');
  const showWork = () => vscode.commands.executeCommand(
    [...files.values()].some((state) => state.work) ? `${PANELS.tasks.view}.focus` : 'bioSteward.today.focus');
  const showPublication = () => vscode.commands.executeCommand(
    [...files.values()].some((state) => state.paper || state.talk) ? `${PANELS.papers.view}.focus` : 'bioSteward.today.focus');
  const chooseToolFrom: ToolPicker = async (pick) => {
    const project = session?.selection.active;
    const hasVersion = Boolean(isTrusted() && project && files.get(project.root)?.project && await declaresVersion(project.root));
    const choice = await pick(moreTools(hasVersion));
    if (choice?.command) await vscode.commands.executeCommand(choice.command);
  };
  const watcher = vscode.workspace.createFileSystemWatcher(
    // A string glob is matched against the full path, so every entry starts with **/ (a bare steward.toml never fires).
    '**/{steward.toml,.steward/pending/*.txt,*.md,development/sprints/*,development/milestones.toml}');
  let sidebarTimer: ReturnType<typeof setTimeout> | undefined;
  const changedQueues = new Set<string>();
  const diskChanged = (uri?: vscode.Uri) => {
    const folder = uri && vscode.workspace.getWorkspaceFolder(uri);
    if (folder && uri?.path.includes('/.steward/pending/')) changedQueues.add(folder.uri.fsPath);
    clearTimeout(sidebarTimer);
    sidebarTimer = setTimeout(() => {
      const current = session;
      const queues = new Set(changedQueues);
      changedQueues.clear();
      void updateSidebar(current?.projects ?? [], queues).then(() => {
        if (current === session && !lifetime.signal.aborted) render();
      });
    }, 150);
  };

  context.subscriptions.push(
    watcher, watcher.onDidCreate(diskChanged), watcher.onDidDelete(diskChanged), watcher.onDidChange((uri) => {
      if (uri.path.endsWith('/steward.toml') || uri.path.includes('/.steward/pending/')) diskChanged(uri);
    }),
    { dispose: () => { clearTimeout(sidebarTimer); session?.dispose(); initProject?.dispose(); } },
    ...Object.keys(TOOLS).map((id) => vscode.commands.registerCommand(toolCommand(id as Tool), () =>
      [...files.values()].some((state) => state.project) ? toolsPanel.show(id as Tool) : openToday())),
    ...legacyFocusCommands.map(({ id, destination }) =>
      vscode.commands.registerCommand(id, () => destination === 'tasks' ? showWork() : vscode.commands.executeCommand(toolCommand(destination)))),
    vscode.commands.registerCommand(CLOSE_TOOL, () => toolsPanel.show()),
    vscode.commands.registerCommand(RESULTS_VIEW + '.focus', showChecks),
    vscode.commands.registerCommand(SPRINT_VIEW + '.focus', showWork),
    ...(['reviews', 'talks'] as const).map((id) =>
      vscode.commands.registerCommand(PANELS[id].view + '.focus', showPublication)),
    vscode.commands.registerCommand(PANELS.path.view + '.focus', async () => {
      await showPublication();
      await vscode.commands.executeCommand(PANELS.path.refresh);
      const stages = publication.tree.nodes.find(({ id }) => id === 'publication/path');
      if (stages) await publication.view.reveal(stages, { expand: 2, select: false });
    }),
    vscode.commands.registerCommand(RELEASE_TAB, showReadiness),
    vscode.window.registerUriHandler({ handleUri: async (uri) => { await openWhereAmILink(uri); } }),
    vscode.commands.registerCommand(SPRINT_PAGE_ACTION, (key: unknown) => sprintPage.act(key)),
    vscode.commands.registerCommand(READINESS_ACTION, async (index: unknown, generation: unknown, action: unknown): Promise<unknown> => {
      const row = rows.resolve(releaseReadiness.resolve(index, generation, action));
      if (row && (action === 'open_file' || action === 'run_check' || action === 'open_sprint')) {
        const work = actOnReadiness(row, action);
        if (work) return work;
      }
      if (isTrusted()) releaseReadiness.staleLink();
      return undefined;
    }),
    vscode.commands.registerCommand(MORE_TOOLS, () => chooseToolFrom((items) => vscode.window.showQuickPick(items, {
      title: 'More tools', placeHolder: 'Find a Bio-STEWARD tool', matchOnDescription: true,
    }))),
    vscode.commands.registerCommand(UPDATE_HANDOFF, () => {
      const project = session?.selection.active;
      if (!isTrusted() || !project?.cliPath || !files.get(project.root)?.project) return;
      const terminal = vscode.window.createTerminal({ name: 'Update handoff', cwd: project.root });
      terminal.show();
      terminal.sendText(['steward', ...sessionCloseArgs()].join(' '), false);
      void vscode.window.showInformationMessage('Add your next step and confirm that you recorded the decisions.');
      return terminal;
    }),
    vscode.commands.registerCommand(FIRST_CHECK, () => runFirstCheck()),
    vscode.commands.registerCommand('bioSteward.installCliHelp', () => offerCliInstall(isTrusted,
      session?.selection.active?.state.cli.kind === 'too-old')),
    ...Object.entries(rowCommands).map(([id, action]) => vscode.commands.registerCommand(id, (input: unknown) => {
      if (id === OPEN_ROW_COMMAND && today.tree.nodes[0]?.children?.[0] === input) {
        const start = input as ViewNode;
        if (start.command === 'openFolder' || start.command === 'manageTrust') return openTodayRow(start);
      }
      const row = rows.resolve(input);
      if (row) return action(row);
      if (id === 'bioSteward.row.sprintHold' && isTrusted()) {
        const root = sprintView.staleHoldRoot(input);
        const project = root && projectAt(root);
        if (project) return rows.sprint({ node: input as ViewNode, project, panel: 'sprint' }, 'hold');
      }
      return undefined;
    })),
    vscode.commands.registerCommand(OPEN_TODAY_LIST_COMMAND, (list?: unknown) => isTrusted() && today.showList(list ?? 'inbox')),
    vscode.commands.registerCommand(OPEN_TODAY_LIST_ROW_COMMAND, (target: unknown) => {
      if (!isTrusted()) return;
      const row = today.listRow(target);
      if (!row) return;
      const action = (target as { action?: unknown }).action;
      if (action === 'reply' || action === 'noted') return writeTodayRow(row, action);
      if (action === undefined) return openTodayRow(row, projectAt(row.root));
      return undefined;
    }),
    vscode.commands.registerCommand('bioSteward.showLog', () => log.show(true)),
    vscode.commands.registerCommand('bioSteward.runCheck', () => runCheck(session?.selection.active)),
    ...(Object.keys(HELP_SECTIONS) as (keyof typeof HELP_SECTIONS)[]).map((panel) =>
      vscode.commands.registerCommand(`bioSteward.help.${panel}`, () => showPanelHelp(context, panel))),
    vscode.commands.registerCommand('bioSteward.openPanelHelp', async () => {
      const options = Object.entries(PANELS).filter(([panel]) => !Object.hasOwn(MERGED_VIEWS, panel)).map(([panel, info]) => ({ label: panelTitle(info), panel: panel as PanelId }));
      const pick = await vscode.window.showQuickPick(options, { title: 'Bio-STEWARD: Open Panel Help' });
      if (pick) await showPanelHelp(context, pick.panel);
    }),
    vscode.commands.registerCommand('bioSteward.refreshAll', async () => {
      const current = session;
      if (!isTrusted() || !current) return;
      const configured = [...files.values()];
      await Promise.all([
        runCheck(current.selection.active),
        ...current.projects.map((project) => project.refreshUpgrade()),
        ...(Object.keys(PANELS) as PanelId[]).filter((panel) => {
          const area = PANEL_KIT_AREAS[panel];
          if (panel === 'approvals') return configured.some((state) => state.pending);
          return !Object.hasOwn(MERGED_VIEWS, panel) && panel !== 'overview' && panel !== 'results' && panel !== 'releaseReadiness' &&
            (!area || configured.some((state) => state[area]));
        }).map((panel) => vscode.commands.executeCommand(PANELS[panel].refresh)),
      ]);
    }),
    vscode.commands.registerCommand('bioSteward.redetect', () =>
      Promise.all((session?.projects ?? []).map((project) => project.detect()))),
    vscode.commands.registerCommand('bioSteward.showOverview', showChecks),
    vscode.commands.registerCommand(INIT_WALKTHROUGH_COMMAND, () =>
      isTrusted() ? vscode.commands.executeCommand('workbench.action.openWalkthrough', `${context.extension.id}#guidedInit`) : undefined),
    vscode.commands.registerCommand(INIT_COMMAND, async () => {
      if (!isTrusted() || pickingInit || init.applying) return;
      pickingInit = true;
      try {
        const folders = localFolders(vscode.workspace.workspaceFolders ?? []);
        const candidates = (await Promise.all(folders.map(async (folder) =>
          await canInitialize(folder.uri.fsPath) ? folder : undefined))).filter((folder) => folder !== undefined);
        if (!candidates.length) {
          // Pilot finding (0.0.3): in an existing project, say so and offer the next step.
          const choice = await vscode.window.showInformationMessage(
            'Bio-STEWARD: This folder is already set up for Bio-STEWARD. Run a check instead?',
            'Run Check', 'Open Checks');
          if (choice === 'Run Check') await vscode.commands.executeCommand('bioSteward.runCheck');
          else if (choice === 'Open Checks') await vscode.commands.executeCommand('bioSteward.showOverview');
          return;
        }
        const picked = candidates.length === 1 ? candidates[0] : (await vscode.window.showQuickPick(
          candidates.map((folder) => ({ label: folder.name, description: folder.uri.fsPath, folder })),
          { title: 'Bio-STEWARD: Choose a folder to set up' }))?.folder;
        if (!picked) return;
        const root = picked.uri.fsPath;
        const options = await pickInitOptions(root);
        if (!options || !isTrusted() || init.applying || !workspaceRoots().includes(root)) return;
        const project = createProject(root, false);
        init.dispose();
        initProject?.dispose();
        initProject = project;
        await project.detect();
        if (project.state.cli.kind !== 'ready') {
          void vscode.window.showWarningMessage('Bio-STEWARD: Install or update the Bio-STEWARD command-line tool to set up a project. Open the log for details.');
          return;
        }
        await init.preview(project, options);
      } catch (error) {
        log.warn(`Guided init: ${String(error)}`);
        void vscode.window.showWarningMessage('Bio-STEWARD: Could not prepare project setup. Open the log for details.');
      } finally {
        pickingInit = false;
      }
    }),
    vscode.commands.registerCommand(APPLY_INIT_COMMAND, () => init.apply()),
    vscode.commands.registerCommand('bioSteward.results.groupBy', (choice?: unknown) =>
      choice === undefined ? showChecks() : results.chooseGroup(choice)),
    vscode.commands.registerCommand(EXPLAIN_COMMAND, (rule?: unknown, code?: unknown) => {
      if (!session?.selection.active) {
        return vscode.window.showInformationMessage('Bio-STEWARD: Open a project folder to view a check explanation.');
      }
      return explain.show(rule, code);
    }),
    vscode.commands.registerCommand(COPY_EXPLAIN_COMMAND, async (rule?: unknown) => {
      if (isTrusted() && isRuleId(rule)) await copyText(['steward', ...commands.explain(rule).args].join(' '));
    }),
    vscode.commands.registerCommand(RESUME_COMMAND, (root?: unknown) =>
      rows.showHandoff(projectAt(root) ?? session?.selection.active)),
    // E01: each panel's refresh button runs that panel's commands now, with the panel's progress bar.
    vscode.commands.registerCommand(TODAY_REFRESH_COMMAND, () => refreshes.run('today', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).flatMap((project) => [
        project.refreshNotifications(), project.refreshAudit(), project.refreshTimeline(), project.refreshNext(), project.refreshTidy(),
        project.refreshTonight(), project.refreshLastPush(),
      ]));
      renderInbox();
    })),
    vscode.commands.registerCommand(PANELS.overview.refresh, () => refreshes.run('overview', isTrusted(), async () => {
      const project = session?.selection.active;
      await Promise.all([runCheck(project), project?.refreshTimeline(), project?.refreshUpgrade()]);
    })),
    vscode.commands.registerCommand(PANELS.results.refresh, () => refreshes.run('results', isTrusted(), async () => {
      await session?.selection.active?.runCheck();
    })),
    // E03: notifications bell, read/unread actions, details page, and Upgrade CLI.
    vscode.commands.registerCommand(OPEN_BELL_COMMAND, openToday),
    vscode.commands.registerCommand(OPEN_NOTIFICATION_DETAILS_COMMAND, (target?: unknown) => target === undefined
      ? openToday() : notificationsBell.openDetails(session?.projects ?? [], isTrusted(), target)),
    vscode.commands.registerCommand(MARK_READ_COMMAND, (target?: unknown) =>
      notificationsBell.markRead(session?.projects ?? [], isTrusted(), target)),
    vscode.commands.registerCommand(MARK_UNREAD_COMMAND, (target?: unknown) =>
      notificationsBell.markUnread(session?.projects ?? [], isTrusted(), target)),
    vscode.commands.registerCommand(MARK_ALL_READ_COMMAND, (target?: unknown) =>
      notificationsBell.markAllRead(session?.projects ?? [], isTrusted(), target)),
    vscode.commands.registerCommand(UPGRADE_CLI_COMMAND, async (root?: unknown) => {
      await runUpgrade(root);
    }),
    vscode.commands.registerCommand(WHERE_AM_I_COMMAND, async (input?: unknown) => {
      if (!isTrusted() || !session) return undefined;
      const project = rows.resolve(input)?.project
        ?? await chooseProject(session.projects, input, whereAmI, 'Choose a project to see where you left off');
      if (project?.state.cli.kind === 'too-old') {
        await runUpgrade(project.root);
        return undefined;
      }
      return project && whereAmI.show(project);
    }),
    vscode.commands.registerCommand(COPY_BRIEF_COMMAND, async (input?: unknown) => {
      if (!isTrusted() || !session) return undefined;
      const project = await chooseProject(session.projects, input, whereAmI, 'Bio-STEWARD: Copy as Agent Brief');
      if (project?.state.cli.kind === 'too-old') {
        await runUpgrade(project.root);
        return undefined;
      }
      return copyBrief(project, whereAmI);
    }),
    vscode.commands.registerCommand(TASKS_REFRESH_COMMAND, () => refreshes.run('tasks', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => Promise.all([project.refreshTasks(), project.refreshSprintHistory()])));
      tasks.update(session?.projects ?? [], isTrusted());
    })),
    // A Tasks row's file, checked again when it is clicked (U09).
    vscode.commands.registerCommand(OPEN_TASK_FILE_COMMAND, (input?: unknown) =>
      isTrusted() && session ? rows.openTask(session.projects, input) : undefined),
    // E04: Use this folder writes one agent's log setting (machine scope), then reads the report.
    vscode.commands.registerCommand(USE_FOLDER_COMMAND, (input?: unknown) =>
      isTrusted() && session ? useFolder(session.projects, tokens, input) : false),
    vscode.commands.registerCommand(TOKENS_REFRESH_COMMAND, () => refreshes.run('tokens', isTrusted(), () => tokens.refresh())),
    vscode.commands.registerCommand(START_WINDOW_COMMAND, (first?: unknown, second?: unknown) =>
      isTrusted() && session ? taskWindow('start', session.projects, tokens, first, second) : undefined),
    vscode.commands.registerCommand(DONE_WINDOW_COMMAND, (first?: unknown, second?: unknown) =>
      isTrusted() && session ? taskWindow('done', session.projects, tokens, first, second) : undefined),
    vscode.commands.registerCommand(APPROVALS_REFRESH_COMMAND, () => refreshes.run('approvals', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => readPendingApprovals(project, true)));
      await approvals.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(APPROVAL_DETAILS_COMMAND, (position: unknown, index: unknown, generation: unknown) =>
      isTrusted() && session ? showApprovalSummary(session.projects, approvals, details, position, index, generation, logInfo) : undefined),
    vscode.commands.registerCommand(APPROVALS_HISTORY_COMMAND, async () => {
      if (!isTrusted() || !session) return;
      const current = session;
      const panel = approvals.showHistory();
      await Promise.all(current.projects.map((project) => readPendingApprovals(project, true)));
      if (current === session && isTrusted()) await approvals.update(current.projects, true);
      return panel;
    }),
    vscode.commands.registerCommand(APPROVALS_PRUNE_COMMAND, async () => {
      if (!isTrusted() || !session) return;
      const current = session;
      // Approvals lists every project, so in a multi-folder window Clean up asks which one rather than acting on
      // whichever editor is active (round 7, Q4). One eligible project runs at once.
      const active = current.selection.active;
      const eligible = current.projects.filter((p) => files.get(p.root)?.project && p.canPruneApprovals)
        .sort((a, b) => Number(b === active) - Number(a === active));
      let project = eligible.length === 1 ? eligible[0] : undefined;
      if (eligible.length > 1) {
        const pick = await vscode.window.showQuickPick(eligible.map((p) => ({ label: p.name, description: p.root, project: p })), {
          title: 'Bio-STEWARD: Clean up approvals', placeHolder: 'Clean up finished requests in which project? The terminal asks before it removes anything.',
        });
        project = pick?.project;
      }
      if (!project || current !== session || !isTrusted() || !current.projects.includes(project)) return;
      const terminal = openApprovalCleanup(project);
      if (terminal) approvalTerminals.set(terminal, project);
      return terminal;
    }),
    // The signing and payload links. An agent's executeCommand reaches the same modal; no test hook is reachable here.
    vscode.commands.registerCommand(VIEW_PAYLOAD_COMMAND, (nonce?: unknown, index?: unknown, generation?: unknown) =>
      showPayload(nonce, index, generation)),
    vscode.commands.registerCommand(SIGN_COMMAND, async (nonce?: unknown, index?: unknown, generation?: unknown) => {
      await sign(nonce, index, generation);
    }),
    vscode.commands.registerCommand(PASSKEY_COMMAND, async (nonce?: unknown, index?: unknown, generation?: unknown) => {
      await signWithPasskey(nonce, index, generation);
    }),
    vscode.commands.registerCommand(DECISIONS_REFRESH_COMMAND, () => refreshes.run('decisions', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshDecisions()));
      decisions.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(OPEN_DECISIONS_COMMAND, (input?: unknown) => {
      if (!isTrusted() || !session) return;
      const row = rows.resolve(input);
      return row?.node.kind === 'decisions-entry' ? rows.openDecision(row) : rows.openDecisions(session.projects, input);
    }),
    vscode.commands.registerCommand(PANELS.path.refresh, () => refreshes.run('path', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshPublicationPath()));
      path.update(session?.projects ?? [], isTrusted());
      papers.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(PANELS.reviews.refresh, () => refreshes.run('reviews', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshReviews()));
      reviews.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(PANELS.plans.refresh, () => refreshes.run('plans', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshPlans()));
      plans.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(PANELS.releaseReadiness.refresh, () => refreshes.run('releaseReadiness', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshReleaseReadiness()));
      releaseReadiness.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(PANELS.researchMap.refresh, () => refreshes.run('researchMap', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshResearchMap()));
      researchMap.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(PANELS.charts.refresh, () => refreshes.run('charts', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshCharts()));
      researchMap.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(PANELS.workerAvailability.refresh, () => refreshes.run('workerAvailability', isTrusted(), async () => {
      await session?.selection.active?.refreshWorkerAvailability();
    })),
    // B01: the Agents group's history panels.
    vscode.commands.registerCommand(PANELS.handoffs.refresh, () => refreshes.run('handoffs', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshHandoffs()));
      agentWorkspace.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(PANELS.sprintHistory.refresh, () => refreshes.run('sprintHistory', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshSprintHistory()));
      tasks.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(PANELS.tokenTrends.refresh, () => refreshes.run('tokenTrends', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshTokensTrend()));
      tokens.update();
      agentWorkspace.update(session?.projects ?? [], isTrusted());
    })),
    // B01: the Token Trends grouping (sprint, agent or day; T8: week, month, model, session with CLI 1.3); `by` skips
    // the picker (the host tests pass it).
    vscode.commands.registerCommand('bioSteward.tokenTrends.groupBy', async (by?: unknown) => {
      if (!isTrusted() || !session) return;
      const projects = session.projects;
      // T8: week, month, model and session only when every project's CLI offers them (1.3); otherwise the picker.
      const grouping = offeredGrouping(by, projectsOfferTrendPeriods(projects))
        ?? await agentWorkspace.pickGrouping(projects);
      if (!grouping || !isTrusted()) return;
      await refreshes.run('tokenTrends', isTrusted(), async () => {
        await Promise.all(projects.map((project) => project.refreshTokensTrend(grouping)));
        tokens.update();
        agentWorkspace.update(session?.projects ?? [], isTrusted());
      });
    }),
    ...(['researchRecords', 'studies'] as const).map((panel) =>
      vscode.commands.registerCommand(PANELS[panel].refresh, () => refreshes.run(panel, isTrusted(), async () => {
        await Promise.all((session?.projects ?? []).map((project) => project.refreshRecords(panel)));
        renderRecords();
      }))),
    vscode.commands.registerCommand(PANELS.validation.refresh, () => refreshes.run('validation', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshValidation()));
      validation.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(NEW_VALIDATION_COMMAND, async () => {
      if (!isTrusted() || !session) return;
      const project = await pickValidationProject(session.projects);
      if (!project) return;
      const draft = await pickValidationDraft();
      return draft ? createValidation(project, draft, confirmValidation) : undefined;
    }),
    // W01: Papers and Talks read `paper status` / `talk status` again for every project.
    vscode.commands.registerCommand(PANELS.papers.refresh, () => refreshes.run('papers', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map(async (project) => {
        const stages = files.get(project.root)?.paper ? [project.refreshPublicationPath()] : [];
        await Promise.all([project.refreshPapers(), ...stages]);
      }));
      papers.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(PANELS.talks.refresh, () => refreshes.run('talks', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshTalks()));
      talks.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(PANELS.drift.refresh, () => refreshes.run('drift', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => project.refreshTimeline()));
      await timeline.update(session?.projects ?? [], isTrusted());
    })),
    // V01: Timeline reads every project's events again; Show Schedule opens the CLI's drawing of one project.
    vscode.commands.registerCommand(TIMELINE_REFRESH_COMMAND, () => refreshes.run('timeline', isTrusted(), async () => {
      await Promise.all((session?.projects ?? []).map((project) => Promise.all([project.refreshEvents(), project.refreshTimeline()])));
      await timeline.update(session?.projects ?? [], isTrusted());
    })),
    vscode.commands.registerCommand(SHOW_SCHEDULE_COMMAND, (input?: unknown) =>
      isTrusted() && session ? schedules.show(session.projects, rows.resolve(input)?.project?.root ?? input) : undefined),
    // A signing or upgrade terminal that closes: refresh approvals/notifications, or detect the new CLI & run contract check.
    vscode.window.onDidCloseTerminal((terminal) => {
      const signing = approvalTerminals.get(terminal);
      if (signing) {
        approvalTerminals.delete(terminal);
        if (isTrusted() && session?.projects.includes(signing)) {
          void readPendingApprovals(signing, true);
          void signing.refreshNotifications();
        }
        return;
      }
      const upgrade = upgradeTerminals.get(terminal);
      if (upgrade) {
        upgradeTerminals.delete(terminal);
        if (isTrusted() && session?.projects.includes(upgrade.project)) {
          void runPostUpgradeContractCheck({
            projects: session.projects,
            upgradedProject: upgrade.project,
            beforeVersion: upgrade.beforeVersion,
            detector,
            log: logInfo,
          }).then((result) => {
            lastContractCheck = result;
            renderInbox();
            render();
          });
        }
      }
    }),
    vscode.commands.registerCommand(COPY_FOR_AGENT_COMMAND, (input?: unknown) => copyForAgent(session?.selection.active, input)),
    vscode.commands.registerCommand(CHECK_AREA_COMMAND, (input?: unknown) => checkArea(session?.selection.active, input)),
    vscode.commands.registerCommand(CHECK_RULE_COMMAND, (input?: unknown) => checkRule(session?.selection.active, input)),
    vscode.commands.registerCommand(CHECK_SKILLS_COMMAND, () => checkArea(session?.selection.active, 'skills')),
    vscode.commands.registerCommand(REFRESH_SKILLS_COMMAND, () => refreshes.run('skills', isTrusted(), () => skills.refresh())),
    vscode.commands.registerCommand(INSTALL_SKILLS_COMMAND, async (root?: unknown) => {
      const project = root === undefined ? session?.selection.active : projectAt(root);
      if (!isTrusted() || !project || skillsInstall.applying) return false;
      if (project.state.cli.kind !== 'ready') {
        void vscode.window.showWarningMessage('Bio-STEWARD: Install or update the Bio-STEWARD command-line tool to install Agent Skills.');
        return false;
      }
      const options = await pickSkillFolders(project);
      if (!options || !isTrusted() || !session?.projects.includes(project)) return false;
      return skillsInstall.preview(project, options);
    }),
    vscode.commands.registerCommand(APPLY_SKILLS_COMMAND, () => skillsInstall.apply()),
    vscode.commands.registerCommand(TIMELINE_COMMAND, async (root?: unknown) => {
      const project = projectAt(root) ?? session?.selection.active;
      if (!isTrusted() || !project) return;
      await toolsPanel.show('timeline');
      const timeline = await project.refreshTimeline();
      const id = await pickMilestone(timeline);
      if (id) return rows.milestone(project, id, 'Milestone');
      return undefined;
    }),
    // With an argument (a project root, for tests and keybindings), or from a quick pick.
    vscode.commands.registerCommand(SELECT_PROJECT_COMMAND, async (root?: unknown) => {
      if (!session) return;
      const { projects, selection } = session;
      let chosen = projects.find((project) => project.root === root);
      if (!chosen) {
        const picked = await vscode.window.showQuickPick(projects.map((project) => ({
          label: project.name, description: project.root, picked: project === selection.active, project,
        })), { title: 'Bio-STEWARD: Select Project' });
        chosen = picked?.project;
      }
      selection.select(chosen);
    }),
    vscode.window.onDidChangeActiveTextEditor((editor) => session?.selection.follow(editor?.document.uri)),
    vscode.workspace.onDidSaveTextDocument((document) => {
      if (!isTrusted() || document.uri.scheme !== 'file' || !session) return;
      const file = document.uri.fsPath;
      // The innermost project that holds the file.
      const project = session.projects.filter((p) => isWithin(p.root, file))
        .sort((a, b) => b.root.length - a.root.length)[0];
      const enabled = vscode.workspace.getConfiguration('bioSteward', document.uri).get<boolean>('check.onSave', false);
      const triggered = Boolean(project && enabled && project.state.cli.kind === 'ready' && triggersCheck(project.root, file));
      saves.push({ path: file, triggered });
      if (saves.length > 100) saves.splice(0, saves.length - 100);
      if (triggered) onSave.saved(project);
    }),
    vscode.workspace.onDidChangeWorkspaceFolders(() => {
      log.info('Workspace folders changed');
      init.dispose();
      initProject?.dispose();
      initProject = undefined;
      void build();
    }),
    vscode.commands.registerCommand(SPRINT_REFRESH_COMMAND, () => refreshes.run('sprint', isTrusted(), async () => {
      const project = session?.selection.active;
      await (project && session?.sprints.get(project))?.refreshNow();
    })),
    vscode.commands.registerCommand(SPRINT_COPY_ORDER_COMMAND, (node?: unknown) => {
      const project = session?.selection.active;
      return copyOrderCommand(project && session?.sprints.get(project), node);
    }),
    vscode.commands.registerCommand(SPRINT_SHOW_COMMAND, showWork),
    vscode.workspace.onDidGrantWorkspaceTrust(() => {
      log.info('Workspace trust granted');
      diskChanged();
      void rtcBoard.refresh();
      void hangar.refresh(true);
      for (const live of session?.sprints.values() ?? []) live.schedule();
      void Promise.all((session?.projects ?? []).map((project) => project.detect()));
    }),
    vscode.workspace.onDidChangeConfiguration((event) => {
      if (['bioSteward.cliPath', 'bioSteward.timeoutSeconds', 'bioSteward.registry'].some((key) => event.affectsConfiguration(key))) {
        init.dispose();
        initProject?.dispose();
        initProject = undefined;
        void Promise.all((session?.projects ?? []).map((project) => project.detect()));
      } else if (event.affectsConfiguration('bioSteward.gate')) {
        render();
      }
      if (event.affectsConfiguration('bioSteward.tokens') && isTrusted()) {
        if (trees.tokens.view?.visible) void tokens.refresh();
      }
      if (event.affectsConfiguration('bioSteward.notifications.toasts')) {
        renderInbox();
      }
    }),
  );

  await build();
  if (isTrusted()) await lastSeen.touch();
  if (context.extensionMode !== vscode.ExtensionMode.Test || !session) return undefined;
  const current = () => session as Session;
  return {
    get project() {
      const active = current().selection.active;
      if (!active) throw new Error('no project');
      return active;
    },
    get projects() {
      return current().projects;
    },
    get selection() {
      return current().selection;
    },
    overview, results, statusBar, checks, work, publication, sidebar: files, toolsPanel, chooseTool: chooseToolFrom, lastSeen,
    get approvalsVisible() { return approvalsVisible; },
    walkTrees: new Map([
      ['bioSteward.today', today.tree], ['bioSteward.overview', checks.tree], ['bioSteward.tasks', work.tree],
      ['bioSteward.papers', publication.tree],
      ...(Object.keys(TOOLS) as Tool[]).map((tool): [string, NodeTree] => [toolView(tool), trees[tool]]),
    ]),
    sprintPage,
    toolViews: Object.fromEntries((Object.keys(TOOLS) as Tool[]).map((tool) => [tool, trees[tool].view])),
    explain, details, resume, init, skills, skillsInstall, today, whereAmI, openWhereAmILink,
    setMessagePrompts: (prompts) => { todayMessagePrompts = prompts ?? messagePrompts; },
    setToolRowInteraction: (hooks) => {
      runToolCommand = hooks?.command ?? vscode.commands.executeCommand;
      pickSkillFolders = hooks?.pickSkills ?? pickSkillsInstall;
    },
    tasks,
    approvals: { view: approvals, viewPayload: showPayload, sign: (nonce, index, generation, hooks) => sign(nonce, index, generation, hooks),
      signWithPasskey: (nonce, index, generation, hooks) => signWithPasskey(nonce, index, generation, hooks) },
    decisions: { view: decisions, open: async (root) => isTrusted() ? rows.openDecisions(current().projects, root) : undefined },
    timeline: { view: timeline, showSchedule: async (root) => isTrusted() ? schedules.show(current().projects, root) : undefined },
    plans, path, reviews, releaseReadiness, researchMap, agentWorkspace, workerAvailability,
    researchRecords, studies,
    validation: { view: validation, create: (root, draft, confirm) => createValidation(projectAt(root), draft, confirm) },
    papers: { view: papers, pins: paperPins },
    talks,
    pdfViewer,
    tokens: {
      view: tokens,
      window: (action, root, id, confirm) => taskWindow(action, current().projects, tokens, root, id, confirm),
    },
    sprint: {
      view: sprintView,
      get live() {
        const active = current().selection.active;
        return active && current().sprints.get(active);
      },
      notices: shownNotices,
    },
    refreshes: refreshes.records,
    notifications: {
      readStore: notificationsReadStore,
      bell: notificationsBell,
      openDetails: (target) => notificationsBell.openDetails(current().projects, isTrusted(), target),
      markRead: (target) => notificationsBell.markRead(current().projects, isTrusted(), target),
      markUnread: (target) => notificationsBell.markUnread(current().projects, isTrusted(), target),
      markAllRead: (target) => notificationsBell.markAllRead(current().projects, isTrusted(), target),
    },
    upgrade: {
      run: (root, hooks) => runUpgrade(root, hooks),
      setInstallerPicker: (pick) => { pickInstaller = pick; },
      contractCheck: async (project, beforeVersion) => {
        const target = project ?? current().selection.active;
        if (!target) throw new Error('no project');
        const before = beforeVersion ?? (target.state.cli.kind === 'ready' ? target.state.cli.version : 'unknown');
        const result = await runPostUpgradeContractCheck({
          projects: current().projects,
          upgradedProject: target,
          beforeVersion: before,
          detector,
          log: logInfo,
          notify: false,
        });
        lastContractCheck = result;
        renderInbox();
        render();
        return result;
      },
      get lastContractCheck() {
        return lastContractCheck;
      },
    },
    taskActions: {
      async brief(input, pick) {
        const row = rows.resolve(input);
        return row ? rows.handToAgent(row, pick) : undefined;
      },
      async dispatch(input, pick, confirm) {
        const row = rows.resolve(input);
        if (row) await rows.dispatch(row, pick, confirm);
      },
    },
    clipboard: lastCopy,
    saves,
    onSave,
  };
}

export function deactivate(): void {
  // VS Code disposes context.subscriptions.
}

// The plain-language help for each panel, bundled with the extension (media/help/panels.md), opened in VS Code's
// Markdown preview at the panel's section. It works offline and before the guide is published.
const HELP_SECTIONS = {
  overview: 'checks', results: 'results', skills: 'agent-skills', sprint: 'sprint', today: 'today', whereAmI: 'where-am-i',
  tasks: 'work', tokens: 'tokens', approvals: 'approvals', decisions: 'decisions', drift: 'milestones-and-drift',
  timeline: 'timeline', plans: 'plans', validation: 'validation', papers: 'papers--talks', talks: 'talks', path: 'path', reviews: 'review-rounds',
  releaseReadiness: 'release-readiness', researchMap: 'map', charts: 'charts',
  researchRecords: 'research-records', studies: 'studies',
  handoffs: 'handoffs', workerAvailability: 'worker-availability', sprintHistory: 'sprint-history', tokenTrends: 'token-trends',
} as const;

export function panelHelpUri(extensionUri: vscode.Uri, panel: keyof typeof HELP_SECTIONS): vscode.Uri {
  return vscode.Uri.joinPath(extensionUri, 'media', 'help', 'panels.md').with({ fragment: HELP_SECTIONS[panel] });
}

async function showPanelHelp(context: vscode.ExtensionContext, panel: keyof typeof HELP_SECTIONS): Promise<void> {
  await vscode.commands.executeCommand('markdown.showPreview', panelHelpUri(context.extensionUri, panel));
}
