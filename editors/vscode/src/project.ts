import { cliAtLeast } from './model/rtcBoard';
import { readBounded, SprintReader } from './sprints';
// One project (a folder with steward.toml): finds the CLI, runs `steward check`, holds the state the views show.
// Several projects in one window (S2) are several of these, each with its own runner, report, watcher and
// timeline (src/projects.ts).
import { createHash, randomUUID } from 'node:crypto';
import { constants } from 'node:fs';
import { homedir } from 'node:os';
import { lstat, mkdir, open, realpath } from 'node:fs/promises';
import { basename, dirname, join, relative } from 'node:path';
import * as vscode from 'vscode';
import { namedChart, commands, isRuleId, type Area, type Invocation, type Rule, type ValidationDraft } from './cli/commands';
import { FeatureDetector } from './cli/features';
import { reportIgnored } from './cli/git';
import { locateCli } from './cli/locator';
import { readJson } from './cli/output';
import { confinedPath, unlinkedFile, unlinkedFolder } from './cli/paths';
import { profileInProject } from './projectFiles';
import { CliRunner, type RunResult } from './cli/runner';
import { downgrade, freshnessOfRun, isWatchedInput, withInputChanged } from './model/freshness';
import { escapesRoot, globRegExp } from './model/globs';
import { handoffSetting } from './model/handoff';
import { taskWatchPatterns } from './model/tasks';
import { reportValidator, type Report } from './model/report';
import { parseTimeline, type TimelineState } from './model/timeline';
import {
  parseBoard, parseDecisions, parseDrift, parseNext, parsePaperStatus, parsePending, parsePlans, parseSprintStatus, parseTidy, parseValidations,
  parseTalkStatus, type FullRead,
  parsePublicationPath, parseReviewImpact, parseReviewRounds, type ReviewImpactDocument,
  type SprintStatusDocument,
} from './model/full';
import { parseRecordPaths, parseResearchRecords, parseStudies, type RecordsPanel } from './model/records';
import { parseSchedule, parseTimelineEvents, type Schedule } from './model/events';
import { parseReleaseReadiness, RELEASE_READINESS_EXITS } from './model/releaseReadiness';
import { parseChartImage, parseCharts, parseResearchMap, RESEARCH_MAP_SVG, type ChartImage } from './model/researchMap';
import { offeredGrouping, parseHandoffs, parseSprints, parseTokensTrend, type TrendGrouping } from './model/agentWorkspace';
import { LAST_PUSH_FILE, offersTonight, parseLastPush, parseTonight } from './model/tonight';
import { parseAuditProgress, type AuditState } from './model/today';
import {
  ALL_ACTIVITY, NO_LOGS, parseTokensProfile, parseTokensReport, profileTask, tokenSprintTask, type LogSelection, type MeteredTask,
  type ProfileState, type TokensState,
} from './model/tokens';
import { type ApprovalsState } from './model/approvals';
import { parseWorkerAvailability } from './model/workerAvailability';
import { parseNotifications, type NotificationsState } from './model/notifications';
import { peerSetting, parseMessageStatus, type MessageStatus } from './model/messageWrites';
import { parseUpgradeCheck, type UpgradeState } from './model/upgrade';
import { findDecisionLogs } from './decisionsFiles';
import type { DecisionsState } from './model/decisions';
import { PublishOrder, runReportRequest } from './reportRun';
import {
  initialState, withReport, withRunFailure, withRunning, type ProjectState,
} from './model/views';

interface Options {
  root: string;
  storage: string;
  detector: FeatureDetector;
  minimumCli: string;
  log: vscode.LogOutputChannel;
  isTrusted: () => boolean;
  // Every workspace folder: neither the CLI nor git is ever run from inside one (T2).
  workspaceRoots?: () => readonly string[];
  // Watch the project's files for freshness (S1). Off only in unit-style use without a VS Code watcher.
  watch?: boolean;
  onDetected?: (project: Project) => void;
  panelVisible?: (panel: 'today' | 'tasks' | 'decisions' | 'timeline') => boolean;
  // V01: several projects are open, so the research timeline reads them all (`timeline --events --all-projects`).
  allProjects?: () => boolean;
  // E02: the agent logs of the machine settings (bioSteward.tokens.*Logs), for `tokens trend` as for `tokens report`.
  tokenLogs?: () => Promise<LogSelection>;
}

export const HANDOFF_LIMIT_BYTES = 1024 * 1024;

export type Handoff =
  | { readonly kind: 'found'; readonly path: string; readonly resolvedPath: string; readonly text: string }
  | { readonly kind: 'missing'; readonly path: string }
  | { readonly kind: 'unreadable'; readonly reason: string };

// E02: one handoff as committed, read through its `show_argv` (`steward session history --show COMMIT`).
export type CommittedHandoff =
  | { readonly kind: 'ready'; readonly commit: string; readonly path: string; readonly text: string }
  | { readonly kind: 'unavailable'; readonly reason: string };

export type ReportLocation = { readonly path: string; readonly where: 'repository' | 'extension'; readonly why: string };

// S8: a scoped re-check, by area or by rule. Its report is marked partial and never shown as a gate verdict.
export type CheckScope = { readonly areas: readonly Area[]; readonly rule?: undefined } | { readonly rule: Rule; readonly areas?: undefined };

export function scopeLabel(scope: CheckScope): string {
  return scope.rule !== undefined ? `check --rule ${scope.rule}` : `check ${scope.areas.join(' ')}`;
}

// How a check run ended, for the commands that start one (the views read the state).
export type CheckOutcome = 'completed' | 'rejected' | 'failed' | 'cancelled' | 'not-run';

export class Project implements vscode.Disposable {
  #state: ProjectState;
  #runner: CliRunner | undefined;
  #timelineRunner: CliRunner | undefined;
  #summaryRunner: CliRunner | undefined;
  #auditRunner: CliRunner | undefined;
  #auditGeneration = 0;
  #reviewsGeneration = 0;
  #tokensRunner: CliRunner | undefined;
  #tokensGeneration = 0;
  // E04: one runner (flight) and one generation per full-form document, so a read never supersedes another panel's.
  readonly #fullRunners = new Map<string, CliRunner>();
  readonly #fullGenerations = new Map<string, number>();
  #cliPath: string | undefined;
  #notificationsRunner: CliRunner | undefined;
  #notificationsGeneration = 0;
  #offersWorkerAvailability = false;
  // T8 (CLI 1.3): `tokens profile`, and the trend's week, month, model and session groupings with its headline.
  #offersTokensProfile = false;
  #offersTrendPeriods = false;
  #upgradeRunner: CliRunner | undefined;
  #upgradeGeneration = 0;
  #tasksGeneration = 0;
  #taskWatchPaths: readonly RegExp[] = [];
  #decisionWatchPaths: readonly RegExp[] = [];
  #mapRead?: Promise<void>;
  #mapInputs = 0;
  #mapInputsRead = -1;
  #tasksTimer: ReturnType<typeof setTimeout> | undefined;
  #decisionsGeneration = 0;
  #decisionsTimer: ReturnType<typeof setTimeout> | undefined;
  // Canonical folders (the runner confines paths to canonical folders; /tmp is a link on macOS, for example).
  #paths: { root: string; storage: string } | undefined;
  #generation = 0;
  #timelineGeneration = 0;
  #cliVersion: string | undefined;
  readonly #watcher: vscode.FileSystemWatcher | undefined;
  #canonicalRoot: string | undefined;
  #running = 0;
  #changedDuringRun = false;
  // The last input paths that downgraded freshness (bounded). Read by the host tests, which share a workspace with
  // other tests' late file events; a candidate for a "stale because … changed" tooltip.
  readonly #inputChanges: string[] = [];
  // Every watcher event (bounded) and whether it was a project input: the tests await the event of a file they
  // wrote instead of sleeping (T11-07).
  readonly #watchEvents: { path: string; input: boolean }[] = [];
  // Every CLI invocation this project's runners queued (bounded): its arguments and when. The refresh tests read it
  // to see that a panel's refresh ran that panel's commands (E01).
  readonly #runs: { args: string; at: number }[] = [];
  #lastLocation: ReportLocation | undefined;
  #authorizePrune = false;
  #passkeySigning = false;
  readonly #fullOrder = new PublishOrder();
  readonly #scopedOrder = new PublishOrder();
  readonly #lifetime = new AbortController();
  readonly #changed = new vscode.EventEmitter<ProjectState>();
  readonly onDidChange = this.#changed.event;

  constructor(private readonly options: Options) {
    this.#state = { ...initialState(options.isTrusted()), name: basename(options.root) };
    realpath(options.root).then((path) => {
      this.#canonicalRoot = path;
    }, () => undefined);
    if (options.watch !== false) {
      try {
        const watcher = vscode.workspace.createFileSystemWatcher(new vscode.RelativePattern(vscode.Uri.file(options.root), '**'));
        const changed = (uri: vscode.Uri) => this.#fileChanged(uri);
        watcher.onDidCreate(changed);
        watcher.onDidChange(changed);
        watcher.onDidDelete(changed);
        this.#watcher = watcher;
      } catch (error) {
        options.log.warn(`No file watcher for ${options.root}; freshness is unknown · ${String(error)}`);
      }
    }
  }

  get root(): string {
    return this.options.root;
  }

  get name(): string {
    return this.#state.name ?? basename(this.root);
  }

  get recentInputChanges(): readonly string[] {
    return this.#inputChanges;
  }

  get recentWatchEvents(): readonly { readonly path: string; readonly input: boolean }[] {
    return this.#watchEvents;
  }

  get recentRuns(): readonly { readonly args: string; readonly at: number }[] {
    return this.#runs;
  }

  get state(): ProjectState {
    return this.#state;
  }

  // Where the last check wrote its report, and why (for the log and the tests).
  get lastReportLocation(): ReportLocation | undefined {
    return this.#lastLocation;
  }

  #set(state: ProjectState): void {
    if (state === this.#state || this.#lifetime.signal.aborted) return;
    this.#state = state;
    this.#changed.fire(state);
  }

  dispose(): void {
    clearTimeout(this.#timelineTimer);
    clearTimeout(this.#tasksTimer);
    clearTimeout(this.#decisionsTimer);
    this.#lifetime.abort();
    this.#watcher?.dispose();
    this.#changed.dispose();
  }

  #trusted(): boolean {
    return this.options.isTrusted() && !this.#lifetime.signal.aborted;
  }

  // S1: a watched input changed. Downgrade only; a running check's report will be "unknown".
  #fileChanged(uri: vscode.Uri): void {
    let path = relative(this.root, uri.fsPath);
    // Events can name the canonical path (macOS: /tmp is /private/tmp).
    if (this.#canonicalRoot && (path === '..' || path.startsWith('..'))) path = relative(this.#canonicalRoot, uri.fsPath);
    path = path.replaceAll('\\', '/');
    const input = isWatchedInput(path);
    this.#watchEvents.push({ path, input });
    if (path === LAST_PUSH_FILE) void this.refreshLastPush();
    if (path === (this.#state.tonight?.kind === 'ready' ? this.#state.tonight.doc.queue : 'development/run-queue.jsonl') && this.options.panelVisible?.('today') !== false) void this.refreshTonight();
    if (this.#watchEvents.length > 200) this.#watchEvents.splice(0, this.#watchEvents.length - 200);
    if (!input) return;
    this.#mapInputs++;
    const configChanged = path === 'steward.toml';
    if (configChanged || this.#taskWatchPaths.some((pattern) => pattern.test(path))) this.#scheduleTasks();
    if (configChanged || this.#decisionWatchPaths.some((pattern) => pattern.test(path))) this.#scheduleDecisions();
    this.#inputChanges.push(path);
    if (this.#inputChanges.length > 200) this.#inputChanges.splice(0, this.#inputChanges.length - 200);
    if (this.#running) this.#changedDuringRun = true;
    this.#set(withInputChanged(this.#state));
    if (path === 'development/milestones.toml') this.#scheduleTimeline();
  }

  #timelineTimer: ReturnType<typeof setTimeout> | undefined;

  #scheduleTasks(): void {
    if (this.#state.board === undefined) return;
    clearTimeout(this.#tasksTimer);
    this.#tasksTimer = setTimeout(() => {
      if (this.options.panelVisible?.('tasks') !== false) void this.refreshTasks();
    }, 500);
  }

  #scheduleDecisions(): void {
    if (this.#state.decisions === undefined && this.#state.events === undefined) return;
    clearTimeout(this.#decisionsTimer);
    this.#decisionsTimer = setTimeout(() => {
      if (this.#state.decisions && this.options.panelVisible?.('decisions') !== false) void this.refreshDecisions();
      if (this.#state.events && this.options.panelVisible?.('timeline') !== false) void this.refreshEvents();
    }, 500);
  }

  #scheduleTimeline(): void {
    clearTimeout(this.#timelineTimer);
    this.#timelineTimer = setTimeout(() => {
      void this.refreshTimeline();
      if (this.options.panelVisible?.('today') !== false) {
        if (this.#state.audit) void this.refreshAudit();
        if (this.#state.next) void this.refreshNext();
        if (this.#state.tidy) void this.refreshTidy();
      }
      if (this.#state.events && this.options.panelVisible?.('timeline') !== false) void this.refreshEvents();
    }, 1000);
  }

  #runnerFor(cli: string, flight?: string, recordRun = true): CliRunner {
    const config = vscode.workspace.getConfiguration('bioSteward', vscode.Uri.file(this.root));
    return new CliRunner({
      cli,
      root: this.root,
      storageRoot: this.options.storage,
      flight,
      isTrusted: () => this.#trusted(),
      timeoutMs: config.get('timeoutSeconds', 120) * 1000,
      // VX8: respect the CLI's project registry unless the user opts out (a machine-scoped setting).
      registry: config.get<'respect' | 'disable'>('registry', 'respect') === 'disable' ? 'disable' : 'respect',
      logStderr: (stderr) => {
        if (!this.#lifetime.signal.aborted) this.options.log.warn(stderr);
      },
      onRun: recordRun ? (args) => {
        this.#runs.push({ args: args.join(' '), at: Date.now() });
        if (this.#runs.length > 200) this.#runs.splice(0, this.#runs.length - 200);
      } : undefined,
    });
  }

  // Locate the CLI and detect its features (M1). Runs nothing in an untrusted workspace.
  async detect(): Promise<void> {
    const generation = ++this.#generation;
    const current = () => generation === this.#generation && this.#trusted();
    this.#runner = undefined;
    this.#timelineRunner = undefined;
    this.#summaryRunner = undefined;
    this.#auditRunner = undefined;
    this.#tokensRunner = undefined;
    this.#fullRunners.clear();
    this.#mapRead = undefined;
    this.#reviewsGeneration++;
    this.#cliPath = undefined;
    this.#notificationsRunner = undefined;
    this.#upgradeRunner = undefined;
    this.#paths = undefined;
    if (!this.#trusted()) {
      this.#set({ ...this.#state, trusted: false });
      return;
    }
    this.#set({ ...this.#state, trusted: true, plans: undefined, validations: undefined, papers: undefined, talks: undefined,
      releaseReadiness: undefined, publicationPath: undefined, reviews: undefined, reviewImpacts: undefined, researchMap: undefined,
      researchMapImage: undefined, charts: undefined, researchRecords: undefined, studies: undefined, recordPaths: undefined,
      handoffs: undefined, workerAvailability: undefined, sprintHistory: undefined, tokensTrend: undefined, tokensTrendImage: undefined,
      tokensProfile: undefined, tonight: undefined,
      cli: { kind: 'detecting' } });
    const { log } = this.options;
    const config = vscode.workspace.getConfiguration('bioSteward', vscode.Uri.file(this.root));
    try {
      const location = await locateCli({
        setting: config.inspect<string>('cliPath'),
        workspaceRoots: this.#workspaceRoots(),
        env: process.env,
        home: homedir(),
      });
      if (!current()) return;
      if (location.kind !== 'found') {
        log.info(location.kind === 'missing'
          ? 'No steward CLI on PATH or in the pipx and uv tool folders' : 'The bioSteward.cliPath setting does not point to a program');
        this.#set({ ...this.#state, cli: { kind: location.kind === 'missing' ? 'missing' : 'invalid-setting' } });
        return;
      }
      await mkdir(this.options.storage, { recursive: true });
      const paths = { root: await realpath(this.root), storage: await realpath(this.options.storage) };
      const runner = this.#runnerFor(location.path);
      const detected = await this.options.detector.detect(runner, this.#lifetime.signal);
      if (!current()) return;
      if (!('version' in detected)) {
        log.warn(`CLI detection failed · ${detected.path}`);
        this.#set({ ...this.#state, cli: { kind: 'failed' } });
        return;
      }
      if (detected.mode === 'too-old') {
        log.warn(`steward ${detected.version} is older than ${this.options.minimumCli} · ${detected.path}`);
        this.#set({ ...this.#state, notifications: undefined, upgrade: undefined,
          cli: { kind: 'too-old', version: detected.version, minimum: this.options.minimumCli } });
        return;
      }
      if (detected.mode === 'unreadable') {
        log.warn(`CLI interface output unreadable · ${detected.path}`);
        this.#set({ ...this.#state, cli: { kind: 'failed' } });
        return;
      }
      const newer = detected.newerThanTested ? ' · CLI newer than tested' : '';
      log.info(`[${this.name}] steward ${detected.version} · ${detected.mode}${newer} · ${detected.path}`);
      this.#runner = runner;
      this.#timelineRunner = this.#runnerFor(location.path, 'timeline');
      this.#summaryRunner = this.#runnerFor(location.path, 'summary');
      this.#auditRunner = this.#runnerFor(location.path, 'audit');
      this.#tokensRunner = this.#runnerFor(location.path, 'tokens');
      this.#cliPath = location.path;
      this.#notificationsRunner = this.#runnerFor(location.path, 'notifications');
      this.#upgradeRunner = this.#runnerFor(location.path, 'upgrade');
      this.#paths = paths;
      // A report made by another CLI version is stale (design v0.1 §5.3: a tool-version change).
      const changedCli = this.#cliVersion !== undefined && this.#cliVersion !== detected.version;
      this.#cliVersion = detected.version;
      this.#authorizePrune = detected.capabilities.authorizePrune;
      this.#passkeySigning = detected.capabilities.passkeySigning;
      this.#offersWorkerAvailability = detected.capabilities.workerAvailability;
      this.#offersTokensProfile = detected.capabilities.tokensProfile;
      this.#offersTrendPeriods = detected.capabilities.tokensTrendPeriods;
      const state = changedCli ? downgrade(this.#state, 'stale') : this.#state;
      this.#set({
        ...state,
        cli: { kind: 'ready', version: detected.version, mode: detected.mode, newerThanTested: detected.newerThanTested },
      });
      if (!this.#state.full && !this.#state.partial && this.#state.run === 'none') await this.#loadSavedReport(generation);
      if (!current()) return;
      // Status bar and the upgrade action need these local probes even with the sidebar closed.
      await Promise.all([this.refreshTimeline(), this.refreshNotifications(), this.refreshUpgrade()]);
      if (current()) this.options.onDetected?.(this);
    } catch (error) {
      if (!current()) return;
      log.warn(`CLI detection failed · ${String(error)}`);
      this.#set({ ...this.#state, cli: { kind: 'failed' } });
    }
  }

  #workspaceRoots(): readonly string[] {
    return this.options.workspaceRoots?.() ?? [this.root];
  }

  async runInit(invocation: Invocation, options: {
    confirm?: (cli: string, args: readonly string[]) => Promise<boolean>;
    recheck?: boolean;
  } = {}): Promise<RunResult> {
    const runner = this.#runner;
    if (!runner || !this.#trusted()) return { kind: 'cancelled' };
    const { confirm, recheck } = options;
    // During confirmation the write holds the main flight, so only its recheck uses a separate queue.
    const result = await (recheck ? this.#runnerFor(runner.cliPath, 'init-recheck') : runner)
      .run(invocation, {
        signal: this.#lifetime.signal,
        confirm: confirm && (async (cli, args) => await confirm(cli, args) && runner === this.#runner),
      });
    if (result.kind !== 'unconfirmed') {
      const outcome = result.kind === 'completed' ? `exit ${result.exitCode}` : result.kind;
      this.options.log.info(`[${this.name}] steward init${invocation.confirmation ? '' : ' --dry-run'} · ${outcome}`);
    }
    return result;
  }

  // Where `check --output` writes (bioSteward.report.location, VX5; S10). `auto`: `.steward/report.json` when git
  // says it is ignored, otherwise the extension's storage (Muiz, 2026-11-26, option (a)).
  async #reportLocation(paths: { root: string; storage: string }, signal?: AbortSignal): Promise<ReportLocation> {
    const setting = vscode.workspace.getConfiguration('bioSteward', vscode.Uri.file(this.root)).get<string>('report.location', 'auto');
    const repository = join(paths.root, '.steward', 'report.json');
    const extension = join(paths.storage, 'report.json');
    if (setting === 'repository') return { path: repository, where: 'repository', why: 'setting: repository' };
    if (setting === 'extension') return { path: extension, where: 'extension', why: 'setting: extension' };
    const answer = await reportIgnored({
      root: paths.root,
      workspaceRoots: this.#workspaceRoots(),
      env: process.env,
      isTrusted: () => this.#trusted(),
      signal: signal ? AbortSignal.any([signal, this.#lifetime.signal]) : this.#lifetime.signal,
    });
    return answer.ignored
      ? { path: repository, where: 'repository', why: `auto · ${answer.why}` }
      : { path: extension, where: 'extension', why: `auto · ${answer.why}` };
  }

  // At start-up, the last report at the report location is shown, marked "unknown": the extension cannot tell
  // what changed since it was written (an agent may share it, VX5). Nothing is run for it.
  async #loadSavedReport(generation: number): Promise<void> {
    const paths = this.#paths;
    if (!paths) return;
    const location = await this.#reportLocation(paths);
    if (generation !== this.#generation || this.#state.full || this.#state.partial || this.#state.run !== 'none') return;
    const boundary = location.where === 'repository' ? paths.root : paths.storage;
    const output = await confinedPath(boundary, location.path);
    if (!output) return;
    const read = await readJson<Report>(location.path, reportValidator());
    if (read.kind !== 'valid' || generation !== this.#generation || this.#state.full || this.#state.partial ||
        this.#state.run !== 'none') return;
    this.options.log.info(`[${this.name}] showing the saved report ${location.path} (freshness unknown)`);
    this.#set(withReport(this.#state, read.value, { freshness: 'unknown' }));
  }

  // Run `steward check --format json --output FILE` (M2) and show its report. Returns when the run has ended.
  runCheck(signal?: AbortSignal, preserveExistingReport = false, gate?: string): Promise<CheckOutcome> {
    return this.#check(undefined, signal, preserveExistingReport, gate);
  }

  // S8: `steward check AREA … --format json --output FILE` or `check --rule R-xx …`. The report goes to the
  // extension's storage, never to the shared `.steward/report.json`, so whoever reads that file (an agent, VX5)
  // never takes a partial run for the verdict. The view marks it partial; the full verdict is kept, marked stale.
  runScopedCheck(scope: CheckScope, signal?: AbortSignal): Promise<CheckOutcome> {
    if (scope.rule !== undefined ? !isRuleId(scope.rule) : !scope.areas.length) return Promise.resolve('not-run');
    return this.#check(scope, signal, false);
  }

  async #check(scope: CheckScope | undefined, signal: AbortSignal | undefined, preserveExistingReport: boolean, gate?: string): Promise<CheckOutcome> {
    const runner = this.#runner;
    const paths = this.#paths;
    if (!runner || !paths || this.#state.cli.kind !== 'ready' || !this.#trusted()) return 'not-run';
    const { log } = this.options;
    const before = this.#state.run;
    this.#set(withRunning(this.#state));
    this.#running++;
    if (this.#running === 1) this.#changedDuringRun = false;
    try {
      let location: ReportLocation = scope
        ? { path: paths.storage, where: 'extension', why: `${scopeLabel(scope)} · scoped runs stay out of the repository` }
        : await this.#reportLocation(paths, signal);
      if (preserveExistingReport && location.where === 'repository') {
        const missing = await lstat(location.path).then(() => false,
          (error: NodeJS.ErrnoException) => error.code === 'ENOENT');
        if (!missing || !await confinedPath(paths.root, location.path, true)) {
          location = { path: join(paths.storage, 'report.json'), where: 'extension', why: 'guided init · preserve repository files' };
        }
      }
      if (!scope) this.#lastLocation = location;
      const boundary = location.where === 'repository' ? paths.root : paths.storage;
      log.info(`[${this.name}] report location: ${location.where} (${location.why})`);
      // T11-05: a private output per request; the saved report is replaced only by a check that succeeded.
      const run = await runReportRequest<Report>({
        boundary,
        destination: scope ? { folder: paths.storage } : { replace: location.path },
        order: scope ? this.#scopedOrder : this.#fullOrder,
        validate: reportValidator(),
        execute: (output) => {
          const invocation = commands.check({ mode: 'report', output, areas: scope?.areas, rule: scope?.rule, gate });
          log.info(`steward ${invocation.args.join(' ')}`);
          return runner.run(invocation, { signal });
        },
        show: (report) => {
          const freshness = freshnessOfRun({ watching: this.#watcher !== undefined, changedDuringRun: this.#changedDuringRun });
          if (freshness !== 'fresh') log.info(`[${this.name}] a project file changed during the run: freshness unknown`);
          this.#set(withReport(this.#state, report, { freshness, scope: scope && scopeLabel(scope) }));
        },
      });
      const keep = () => {
        if (this.#state.run === 'running') this.#set({ ...this.#state, run: before === 'running' ? 'none' : before });
      };
      switch (run.kind) {
        case 'path':
          log.warn(`[${this.name}] report path is outside its allowed directory or inaccessible`);
          this.#set(withRunFailure(this.#state, 'failed'));
          return 'failed';
        case 'run': {
          const { result } = run;
          if (result.kind === 'cancelled' || result.kind === 'superseded' || result.kind === 'untrusted') {
            log.info(`steward check ${result.kind}`);
            keep();
            return 'cancelled';
          }
          log.warn(`steward check: ${result.kind === 'process-error' ? result.message : result.kind}`);
          this.#set(withRunFailure(this.#state, result.kind === 'unreadable' ? 'unreadable' : 'failed'));
          return 'failed';
        }
        case 'exit':
          log.info(`steward check exited ${run.exitCode}`);
          if (run.exitCode === 78) {
            this.#set(withRunFailure(this.#state, 'not-configured'));
            return 'failed';
          }
          if (run.exitCode === 64) {
            // A scoped run's usage error (a rule the CLI does not have, for example) says nothing about the project.
            if (scope) {
              keep();
              return 'rejected';
            }
            this.#set(withRunFailure(this.#state, 'not-configured'));
            return 'failed';
          }
          this.#set(withRunFailure(this.#state, 'failed'));
          return 'failed';
        case 'unreadable':
          log.warn(`steward check exited ${run.exitCode}; its report is unreadable (missing, invalid JSON, too large, or not steward.report/0.1)`);
          this.#set(withRunFailure(this.#state, 'unreadable'));
          return 'failed';
        case 'outdated':
          log.info(`steward check exited; a later ${scope ? 'scoped ' : ''}check was already shown, so this report is not`);
          keep();
          return 'cancelled';
        case 'published':
          log.info(`steward check exited ${run.exitCode}`);
          break;
      }
    } catch (error) {
      log.warn(`steward check failed · ${String(error)}`);
      this.#set(withRunFailure(this.#state, 'failed'));
      return 'failed';
    } finally {
      this.#running--;
    }
    // The countdown reads gates too; it follows a completed full run, never a file change (no background checks).
    if (!scope) {
      void this.refreshTimeline();
      if (this.options.panelVisible?.('today') !== false) {
        if (this.#state.audit) void this.refreshAudit();
        if (this.#state.next) void this.refreshNext();
        if (this.#state.tidy) void this.refreshTidy();
      }
      void this.refreshNotifications();
    }
    return 'completed';
  }

  // S5: `steward check [--rule R-xx] --summary`, the CLI's bounded text (TOK-2), on its own flight so it never
  // supersedes a queued check. Read-only; nothing is written.
  async summary(rule: Rule | undefined, signal?: AbortSignal): Promise<RunResult | undefined> {
    const runner = this.#summaryRunner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return undefined;
    if (rule !== undefined && !isRuleId(rule)) return undefined;
    const invocation = commands.check({ mode: 'summary', rule });
    this.options.log.info(`[${this.name}] steward ${invocation.args.join(' ')}`);
    const result = await runner.run(invocation, {
      signal: signal ? AbortSignal.any([signal, this.#lifetime.signal]) : this.#lifetime.signal,
    });
    return runner === this.#summaryRunner && this.#trusted() ? result : undefined;
  }

  async rowRead(invocation: Invocation): Promise<RunResult | undefined> {
    const runner = this.#runner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return undefined;
    const result = await this.#runnerFor(runner.cliPath, 'row-read').run(invocation, { signal: this.#lifetime.signal });
    return runner === this.#runner && this.#trusted() ? result : undefined;
  }

  // T8: whether this project's CLI groups the token trend by week, month, model and session (CLI 1.3).
  get offersTrendPeriods(): boolean {
    return this.#state.cli.kind === 'ready' && this.#offersTrendPeriods;
  }

  // The CLI version the project's runner uses, when it is ready.
  get cliVersion(): string | undefined {
    return this.#state.cli.kind === 'ready' ? this.#state.cli.version : undefined;
  }

  // Show a report file the extension did not just produce (used by the host tests). Its freshness is unknown.
  async showReportFile(path: string, scope?: string): Promise<boolean> {
    const read = await readJson<Report>(path, reportValidator());
    if (read.kind !== 'valid') {
      this.#set(withRunFailure(this.#state, 'unreadable'));
      return false;
    }
    this.#set(withReport(this.#state, read.value, { scope, freshness: 'unknown' }));
    return true;
  }

  // E04: one read of a full-form document on its own flight. Undefined when the read was superseded by a later one,
  // cancelled, or the workspace is not trusted (the state is then left as it is).
  async #readDocument<T>(flight: string, invocation: Invocation | readonly string[], parse: (stdout: string) => T | undefined,
    acceptedExits: readonly number[] = [0], notConfiguredExits: readonly number[] = [78]):
    Promise<FullRead<T> | undefined> {
    const cli = this.#cliPath;
    if (!cli || this.#state.cli.kind !== 'ready' || !this.#trusted()) return undefined;
    let runner = this.#fullRunners.get(flight);
    if (!runner) {
      runner = this.#runnerFor(cli, flight);
      this.#fullRunners.set(flight, runner);
    }
    const generation = (this.#fullGenerations.get(flight) ?? 0) + 1;
    this.#fullGenerations.set(flight, generation);
    const options = { signal: this.#lifetime.signal };
    const result = await ('args' in invocation ? runner.run(invocation, options) : runner.runChart(invocation, options));
    if (generation !== this.#fullGenerations.get(flight) || runner !== this.#fullRunners.get(flight)) return undefined;
    if (result.kind === 'cancelled' || result.kind === 'superseded' || result.kind === 'untrusted') return undefined;
    let read: FullRead<T>;
    if (result.kind === 'unreadable') read = { kind: 'unreadable' };
    else if (result.kind !== 'completed') read = { kind: 'failed' };
    // The interface distinguishes a missing project configuration from a usage error.
    else if (notConfiguredExits.includes(result.exitCode ?? -1)) read = { kind: 'not-configured' };
    else if (!acceptedExits.includes(result.exitCode ?? -1)) read = { kind: 'failed' };
    else {
      const doc = parse(result.stdout);
      read = doc === undefined ? { kind: 'unreadable' } : { kind: 'ready', doc };
    }
    if (read.kind !== 'ready' && read.kind !== 'not-configured') {
      const command = 'args' in invocation ? ['steward', ...invocation.args] : invocation;
      this.options.log.warn(`[${this.name}] ${command.join(' ')}: ${read.kind}` +
        `${result.kind === 'completed' ? ` (exit ${result.exitCode})` : ''}`);
    }
    return read;
  }

  // P1 Today, full form (E04): `steward next --format json`, when the CLI offers it. Read-only.
  async refreshNext(): Promise<ProjectState['next']> {
    if (!this.cliPath) return this.#state.next;
    if (!this.#state.next || this.#state.next.kind === 'none') this.#set({ ...this.#state, next: { kind: 'loading' } });
    const next = await this.#readDocument('next', commands.next(), parseNext);
    if (next) this.#set({ ...this.#state, next });
    return this.#state.next;
  }

  async refreshTidy(): Promise<ProjectState['tidy']> {
    const tidy = await this.#readDocument('tidy', commands.tidy(), parseTidy);
    if (tidy) this.#set({ ...this.#state, tidy });
    return this.#state.tidy;
  }

  // 1.4.0 (D1): the runs ready tonight, when the CLI has a run queue.
  async refreshTonight(): Promise<ProjectState['tonight']> {
    if (!offersTonight(this.#state)) return this.#state.tonight;
    const tonight = await this.#readDocument('tonight', commands.runsTonight(), parseTonight);
    if (tonight) this.#set({ ...this.#state, tonight });
    return this.#state.tonight;
  }

  // 1.4.0 (D2): the pre-push hook writes this file when it refuses a push and removes it when one passes.
  async refreshLastPush(): Promise<ProjectState['lastPush']> {
    if (!this.#trusted()) return undefined;
    const folder = await unlinkedFolder(this.root, '.steward');
    const read = folder ? await readBounded(folder, 'last-push.json', 64 * 1024) : undefined;
    const lastPush = read && 'text' in read && read.text !== undefined ? parseLastPush(read.text) : undefined;
    if (this.#trusted() && JSON.stringify(lastPush) !== JSON.stringify(this.#state.lastPush)) this.#set({ ...this.#state, lastPush });
    return this.#state.lastPush;
  }

  async messageStatus(): Promise<readonly MessageStatus[] | undefined> {
    const result = await this.#readDocument('message-status', commands.exchangeStatus(), parseMessageStatus);
    return result?.kind === 'ready' ? result.doc : undefined;
  }

  async messageContents(path: string): Promise<string | undefined> {
    if (!this.#trusted()) return undefined;
    try {
      const file = await unlinkedFile(this.root, path);
      if (file) return await readText(file, HANDOFF_LIMIT_BYTES);
    } catch {
      return undefined;
    }
    return undefined;
  }

  async messagePeer(peer: string): Promise<ReturnType<typeof peerSetting>> {
    if (!this.#trusted()) return;
    try {
      return peerSetting(await readText(join(this.root, 'steward.toml'), HANDOFF_LIMIT_BYTES), peer);
    } catch {
      return undefined;
    }
  }

  async writeMessage(invocation: Invocation, current: () => boolean, checkTarget: () => Promise<boolean>): Promise<RunResult> {
    const runner = this.#runner;
    if (!runner || !this.#trusted() || !current()) return { kind: 'unconfirmed' };
    const stillCurrent = () => this.#trusted() && runner === this.#runner && current();
    // Do not retain the reply note in the recent command log.
    return this.#runnerFor(runner.cliPath, 'message-write', false).run(invocation, {
      signal: this.#lifetime.signal,
      confirm: async () => stillCurrent(),
      beforeSpawn: async () => stillCurrent() && await checkTarget() && stillCurrent(),
    });
  }

  // CLI 1.8.0 (STW-102): one change of the Hangar, after the person's yes.
  hangarWrite(invocation: Invocation, current: () => boolean): Promise<RunResult> {
    return this.writeMessage(invocation, current, () => Promise.resolve(true));
  }

  // V01: whether the research timeline reads every project the exchange names (several projects are open).
  get allProjects(): boolean {
    return this.options.allProjects?.() ?? false;
  }

  // V01 Timeline: `steward timeline --events --format json`, with --all-projects when several projects are open,
  // when the CLI offers it. Read-only.
  async refreshEvents(): Promise<ProjectState['events']> {
    if (!this.cliPath) return this.#state.events;
    if (!this.#state.events || this.#state.events.kind === 'none') this.#set({ ...this.#state, events: { kind: 'loading' } });
    const events = await this.#readDocument('timeline-events',
      commands.timelineEvents({ format: 'json', allProjects: this.allProjects }), parseTimelineEvents);
    if (events) this.#set({ ...this.#state, events });
    return this.#state.events;
  }

  // V01 Schedule: the SVG `steward timeline --events --format svg` draws (with --all-projects when several projects
  // are open), and its text alternative. Undefined when the CLI does not offer it or the read was superseded.
  async readSchedule(): Promise<FullRead<Schedule> | undefined> {
    if (!this.cliPath) return undefined;
    return this.#readDocument('timeline-schedule', commands.timelineEvents({ format: 'svg', allProjects: this.allProjects }),
      parseSchedule);
  }

  // The live sprint view, full form (E04): `steward sprint status ID --format json`, when the CLI offers it.
  async sprintStatus(id: string): Promise<SprintStatusDocument | undefined> {
    if (!this.cliPath) return undefined;
    let invocation: Invocation;
    try {
      invocation = commands.sprintStatus(id);
    } catch {
      return undefined;
    }
    const read = await this.#readDocument(`sprint-status:${id}`, invocation, parseSprintStatus);
    return read?.kind === 'ready' && read.doc.id === id ? read.doc : undefined;
  }

  // S3: `steward timeline --format json`, on its own flight so it never supersedes a queued check. With CLI 0.21 and later,
  // `timeline --format json`, whose drift fields the Milestones and Drift panel shows (E04).
  // A caller whose read a newer one supersedes (a debounced file change, say) gets the newer read's result, never
  // the state from before it (AH5: reads now queue for a CLI slot, so a newer request can overtake an awaited one).
  #timelineRead?: Promise<TimelineState | undefined>;

  refreshTimeline(): Promise<TimelineState | undefined> {
    const read = this.#readTimeline();
    this.#timelineRead = read;
    return read.then((result) => (this.#timelineRead && this.#timelineRead !== read ? this.#timelineRead : result));
  }

  async #readTimeline(): Promise<TimelineState | undefined> {
    const runner = this.#timelineRunner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return this.#state.timeline;
    const generation = ++this.#timelineGeneration;
    if (!this.#state.timeline || this.#state.timeline.kind === 'none') this.#set({ ...this.#state, timeline: { kind: 'loading' } });
    const result = await runner.run(commands.timeline(), { signal: this.#lifetime.signal });
    if (generation !== this.#timelineGeneration || runner !== this.#timelineRunner) return this.#state.timeline;
    let timeline: TimelineState;
    if (result.kind === 'cancelled' || result.kind === 'superseded' || result.kind === 'untrusted') return this.#state.timeline;
    if (result.kind === 'unreadable') timeline = { kind: 'unreadable' };
    else if (result.kind !== 'completed') timeline = { kind: 'failed' };
    else if (result.exitCode === 64 || result.exitCode === 78) timeline = { kind: 'not-configured' };
    else if (result.exitCode === 65) timeline = { kind: 'invalid' };
    else if (result.exitCode !== 0) timeline = { kind: 'failed' };
    else {
      const parsed = parseTimeline(result.stdout);
      const drift = parseDrift(result.stdout);
      if (!parsed || !drift) timeline = { kind: 'unreadable' };
      else timeline = parsed.milestones.length || drift.date.length || drift.scope.length || drift.order.length ||
        drift.changes.some((change) => change.decision === null) || drift.notes.length || drift.history !== 'available'
        ? { kind: 'ready', rows: parsed.milestones, drift } : { kind: 'none' };
    }
    if (timeline.kind !== 'ready' && timeline.kind !== 'none' && timeline.kind !== 'not-configured') {
      this.options.log.warn(`[${this.name}] steward timeline: ${timeline.kind}${result.kind === 'completed' ? ` (exit ${result.exitCode})` : ''}`);
    }
    this.#set({ ...this.#state, timeline });
    return timeline;
  }

  // P1, P2 (0.2.0): `steward audit progress --format json`, on its own flight so it never supersedes a check or
  // the timeline. Read-only. Loaded by Today or "Where am I?" and refreshed after a check or milestone change.
  async refreshAudit(): Promise<AuditState | undefined> {
    const runner = this.#auditRunner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return this.#state.audit;
    const generation = ++this.#auditGeneration;
    if (!this.#state.audit || this.#state.audit.kind === 'none') this.#set({ ...this.#state, audit: { kind: 'loading' } });
    const result = await runner.run(commands.auditProgress(), { signal: this.#lifetime.signal });
    if (generation !== this.#auditGeneration || runner !== this.#auditRunner) return this.#state.audit;
    if (result.kind === 'cancelled' || result.kind === 'superseded' || result.kind === 'untrusted') return this.#state.audit;
    let audit: AuditState;
    if (result.kind === 'unreadable') audit = { kind: 'unreadable' };
    else if (result.kind !== 'completed') audit = { kind: 'failed' };
    else if (result.exitCode === 64 || result.exitCode === 78) audit = { kind: 'not-configured' };
    else if (result.exitCode !== 0) audit = { kind: 'failed' };
    else {
      const parsed = parseAuditProgress(result.stdout);
      audit = parsed ? { kind: 'ready', audit: parsed } : { kind: 'unreadable' };
    }
    if (audit.kind !== 'ready' && audit.kind !== 'not-configured') {
      this.options.log.warn(`[${this.name}] steward audit progress: ${audit.kind}${result.kind === 'completed' ? ` (exit ${result.exitCode})` : ''}`);
    }
    this.#set({ ...this.#state, audit });
    return audit;
  }

  async refreshTasks(): Promise<ProjectState['board']> {
    clearTimeout(this.#tasksTimer);
    const runner = this.#runner;
    if (!runner || !this.#trusted()) return this.#state.board;
    if (!this.#state.board) this.#set({ ...this.#state, board: { kind: 'loading' } });
    const generation = ++this.#tasksGeneration;
    const [board, patterns] = await Promise.all([
      this.#readDocument('task-board', commands.taskBoard(), parseBoard),
      readText(join(this.root, 'steward.toml'), HANDOFF_LIMIT_BYTES).then(taskWatchPatterns, () => []),
    ]);
    if (!board || runner !== this.#runner || !this.#trusted()) return this.#state.board;
    const taskChanges = new Map<string, string>();
    if (board.kind === 'ready') {
      for (const { path } of board.doc.tasks) {
        const file = await unlinkedFile(this.root, path);
        if (!file) continue;
        const stat = await lstat(file).catch(() => undefined);
        if (stat?.isFile()) taskChanges.set(path, stat.mtime.toISOString());
      }
    }
    if (runner === this.#runner && this.#trusted() && generation === this.#tasksGeneration) {
      this.#taskWatchPaths = patterns;
      this.#set({ ...this.#state, board, taskChanges });
    }
    return this.#state.board;
  }

  async refreshPlans(): Promise<ProjectState['plans']> {
    if (!this.cliPath) return undefined;
    if (!this.#state.plans) this.#set({ ...this.#state, plans: { kind: 'loading' } });
    const plans = await this.#readDocument('plans', commands.plans(), parsePlans);
    if (plans) this.#set({ ...this.#state, plans });
    return this.#state.plans;
  }

  async refreshReleaseReadiness(): Promise<void> {
    if (!this.cliPath) return;
    if (!this.#state.releaseReadiness) this.#set({ ...this.#state, releaseReadiness: { kind: 'loading' } });
    const releaseReadiness = await this.#readDocument('release-readiness', commands.releaseReadiness(),
      // 64: no file names the project's version (CLI 1.0 asks for VERSION), so there is no release to check yet.
      parseReleaseReadiness, RELEASE_READINESS_EXITS, [78, 64]);
    if (releaseReadiness) this.#set({ ...this.#state, releaseReadiness });
  }

  async refreshResearchMap(reuseMap = false): Promise<void> {
    if (!this.cliPath) return;
    if (!this.#state.researchMapImage) this.#set({ ...this.#state, researchMapImage: { kind: 'loading' } });
    const map = this.#refreshMapDocument(reuseMap);
    const image = await this.#readDocument('research-map-svg', RESEARCH_MAP_SVG, parseChartImage);
    if (image) this.#set({ ...this.#state, researchMapImage: image });
    await map;
  }

  #refreshMapDocument(reuse = false): Promise<void> {
    if (!this.cliPath) return Promise.resolve();
    if (this.#mapRead) return this.#mapRead;
    if (reuse && this.#mapInputs === this.#mapInputsRead &&
        this.#state.researchMap?.kind === 'ready' && this.#state.recordPaths?.kind === 'ready') return Promise.resolve();
    const inputs = this.#mapInputs;
    const request = this.#readDocument('research-map-json', commands.researchMap(), (stdout) => ({
      map: parseResearchMap(stdout), paths: parseRecordPaths(stdout),
    })).then((read) => {
      if (!read) return;
      const researchMap = read.kind !== 'ready' ? read : read.doc.map
        ? { kind: 'ready' as const, doc: read.doc.map } : { kind: 'unreadable' as const };
      const recordPaths = read.kind !== 'ready' ? read : read.doc.paths
        ? { kind: 'ready' as const, doc: read.doc.paths } : { kind: 'unreadable' as const };
      this.#mapInputsRead = inputs;
      this.#set({ ...this.#state, researchMap, recordPaths });
    }).finally(() => {
      if (this.#mapRead === request) this.#mapRead = undefined;
    });
    this.#mapRead = request;
    return request;
  }

  async refreshCharts(): Promise<void> {
    if (!this.cliPath) return;
    if (!this.#state.charts) this.#set({ ...this.#state, charts: { kind: 'loading' } });
    const charts = await this.#readDocument('charts', commands.charts(), parseCharts);
    if (charts) this.#set({ ...this.#state, charts });
  }

  readChart(id: string): Promise<FullRead<ChartImage> | undefined> {
    const index = this.#state.charts;
    const chart = index?.kind === 'ready' && index.doc.charts.find((entry) => entry.id === id);
    if (!this.cliPath || !chart || !chart.available) return Promise.resolve(undefined);
    const invocation = namedChart(chart.id);
    return invocation ? this.#readDocument(`chart-svg:${chart.id}`, invocation, parseChartImage) : Promise.resolve(undefined);
  }

  // B01 Handoffs: `steward session history --format json`, when the CLI offers it. Read-only.
  async refreshHandoffs(): Promise<void> {
    if (!this.cliPath) return;
    if (!this.#state.handoffs) this.#set({ ...this.#state, handoffs: { kind: 'loading' } });
    const handoffs = await this.#readDocument('session-history', commands.sessionHistory(), parseHandoffs);
    if (handoffs) this.#set({ ...this.#state, handoffs });
  }

  // E02: an older handoff as committed, through the `show_argv` the CLI gave with it (allow-listed in the runner:
  // `steward session history --show COMMIT` only). Read-only: the CLI reads the Git objects and prints the file.
  async readCommittedHandoff(commit: string): Promise<CommittedHandoff> {
    const cli = this.#cliPath;
    const read = this.#state.handoffs;
    const handoff = read?.kind === 'ready' ? read.doc.handoffs.find((entry) => entry.commit === commit) : undefined;
    if (!handoff) return { kind: 'unavailable', reason: 'the handoff is no longer in steward session history' };
    if (!handoff.show_argv) return { kind: 'unavailable', reason: 'steward session history gave no show_argv for it' };
    if (!cli || this.#state.cli.kind !== 'ready' || !this.#trusted()) return { kind: 'unavailable', reason: 'the CLI is not ready' };
    let runner = this.#fullRunners.get('session-history-show');
    if (!runner) {
      runner = this.#runnerFor(cli, 'session-history-show');
      this.#fullRunners.set('session-history-show', runner);
    }
    const result = await runner.runHandoffShow(handoff.show_argv, handoff.commit, { signal: this.#lifetime.signal });
    if (result.kind === 'process-error') return { kind: 'unavailable', reason: result.message };
    if (result.kind !== 'completed') return { kind: 'unavailable', reason: `the CLI did not finish (${result.kind})` };
    if (result.exitCode !== 0) {
      this.options.log.warn(`[${this.name}] steward session history --show ${commit}: exit ${result.exitCode}`);
      return { kind: 'unavailable', reason: `steward session history --show exited ${result.exitCode}` };
    }
    if (Buffer.byteLength(result.stdout) > HANDOFF_LIMIT_BYTES) return { kind: 'unavailable', reason: 'the handoff is larger than 1 MiB' };
    return { kind: 'ready', commit, path: handoff.path, text: result.stdout };
  }

  async refreshWorkerAvailability(): Promise<void> {
    if (this.#state.cli.kind !== 'ready' || !this.#trusted()) return;
    if (!this.#offersWorkerAvailability) {
      if (this.#state.workerAvailability?.kind !== 'update-cli') {
        this.#set({ ...this.#state, workerAvailability: { kind: 'update-cli' } });
      }
      return;
    }
    const previous = this.#state.workerAvailability;
    if (!previous) this.#set({ ...this.#state, workerAvailability: { kind: 'loading' } });
    const read = await this.#readDocument('worker-availability', commands.workerAvailability(), parseWorkerAvailability);
    if (!read || !this.#trusted()) return;
    const workerAvailability = read.kind === 'ready' ? { ...read, receivedAt: performance.now() }
      : previous?.kind === 'ready' || previous?.kind === 'stale' ? { ...previous, kind: 'stale' as const }
      : { kind: 'unavailable' as const };
    this.#set({ ...this.#state, workerAvailability });
  }

  // B01 Sprint History: `steward sprint list --format json`, when the CLI offers it. Read-only.
  async refreshSprintHistory(): Promise<void> {
    if (!this.cliPath) return;
    if (!this.#state.sprintHistory) this.#set({ ...this.#state, sprintHistory: { kind: 'loading' } });
    const sprintHistory = await this.#readDocument('sprint-list', commands.sprintList(), parseSprints);
    if (sprintHistory) this.#set({ ...this.#state, sprintHistory });
  }

  // B01 Token Trends: `steward tokens trend --by BY` as JSON and as the chart the CLI draws, when the CLI offers it.
  // With `by`, the grouping changes and both are read again. Read-only.
  #tokenTrendGeneration = 0;

  async refreshTokensTrend(by?: TrendGrouping): Promise<void> {
    if (!this.cliPath) return;
    const generation = ++this.#tokenTrendGeneration;
    // T8: a grouping this CLI does not offer (week, month, model or session before 1.3) falls back to sprint.
    const grouping = offeredGrouping(by ?? this.#state.tokensTrendBy ?? 'sprint', this.#offersTrendPeriods) ?? 'sprint';
    if (!this.#state.tokensTrend || grouping !== this.#state.tokensTrendBy) {
      this.#set({ ...this.#state, tokensTrendBy: grouping, tokensTrend: { kind: 'loading' }, tokensTrendImage: { kind: 'loading' } });
    }
    // E02: the machine's log settings, as Tokens passes them; with none set, the CLI reads steward.toml [tokens].
    const selection = await this.options.tokenLogs?.().catch(() => NO_LOGS) ?? NO_LOGS;
    const logs = { ...selection.files, boundaries: selection.boundaries };
    const files = Object.values(selection.files).reduce((sum, list) => sum + list.length, 0);
    if (this.#state.tokensTrendLogs !== files) this.#set({ ...this.#state, tokensTrendLogs: files });
    // The two reads publish independently; a read for a grouping no longer chosen is dropped.
    await Promise.all([
      this.#readDocument('tokens-trend-json', commands.tokensTrend(grouping, 'json', logs), parseTokensTrend).then(async (tokensTrend) => {
        if (!tokensTrend || this.#state.tokensTrendBy !== grouping) return;
        const tokenTrendTaskTitles = tokensTrend.kind === 'ready'
          ? await this.tokenTaskTitles(tokensTrend.doc.tasks_without_usage.map(({ task }) => task)) : undefined;
        if (this.#trusted() && generation === this.#tokenTrendGeneration && this.#state.tokensTrendBy === grouping) {
          this.#set({ ...this.#state, tokensTrend, tokenTrendTaskTitles });
        }
      }),
      this.#readDocument('tokens-trend-svg', commands.tokensTrend(grouping, 'svg', logs), parseChartImage).then((tokensTrendImage) => {
        if (tokensTrendImage && this.#state.tokensTrendBy === grouping) this.#set({ ...this.#state, tokensTrendImage });
      }),
    ]);
  }

  async refreshRecords(panel?: RecordsPanel, reuseMap = false): Promise<void> {
    if (!this.#trusted()) return;
    const reads: Promise<void>[] = [];
    if (panel !== 'studies') reads.push(this.#refreshResearchRecords());
    if (panel !== 'researchRecords') reads.push(this.#refreshStudies());
    if (reads.length) reads.push(this.#refreshMapDocument(reuseMap));
    await Promise.all(reads);
  }

  async #refreshResearchRecords(): Promise<void> {
    const researchRecords = await this.#readDocument('research-list', commands.researchList(), parseResearchRecords);
    if (researchRecords) this.#set({ ...this.#state, researchRecords });
  }

  async #refreshStudies(): Promise<void> {
    const studies = await this.#readDocument('study-list', commands.studyList(), parseStudies);
    if (studies) this.#set({ ...this.#state, studies });
  }

  async refreshValidation(): Promise<ProjectState['validations']> {
    if (!this.cliPath) return undefined;
    if (!this.#state.validations) this.#set({ ...this.#state, validations: { kind: 'loading' } });
    const validations = await this.#readDocument('validation-list', commands.validationList(), parseValidations);
    if (validations) this.#set({ ...this.#state, validations });
    return this.#state.validations;
  }

  async newValidation(draft: ValidationDraft,
    confirm: (cli: string, args: readonly string[]) => Promise<boolean>): Promise<RunResult> {
    const runner = this.#runner;
    if (!runner || !this.#trusted()) return { kind: 'cancelled' };
    const result = await this.#runnerFor(runner.cliPath, 'validation-new').run(commands.validationNew(draft), {
      signal: this.#lifetime.signal,
      confirm: async (cli, args) => await confirm(cli, args) && runner === this.#runner,
    });
    if (result.kind !== 'unconfirmed') {
      this.options.log.info(`[${this.name}] steward validation new · ${result.kind === 'completed' ? `exit ${result.exitCode}` : result.kind}`);
    }
    return result;
  }

  async refreshPublicationPath(): Promise<void> {
    if (!this.cliPath) return;
    if (!this.#state.publicationPath) this.#set({ ...this.#state, publicationPath: { kind: 'loading' } });
    const publicationPath = await this.#readDocument('path', commands.path(), parsePublicationPath);
    if (publicationPath) this.#set({ ...this.#state, publicationPath });
  }

  async refreshReviews(): Promise<void> {
    if (!this.cliPath) return;
    const generation = ++this.#reviewsGeneration;
    if (!this.#state.reviews) this.#set({ ...this.#state, reviews: { kind: 'loading' } });
    const reviews = await this.#readDocument('review-status', commands.reviewStatus(), parseReviewRounds, [0, 1]);
    if (!reviews || generation !== this.#reviewsGeneration || !this.#trusted()) return;
    this.#set({ ...this.#state, reviews, reviewImpacts: undefined });
    if (reviews.kind !== 'ready') return;
    // Compare one round at a time. A newer refresh supersedes the remaining comparisons.
    const impacts = new Map<string, FullRead<ReviewImpactDocument>>();
    for (const round of reviews.doc.rounds) {
      const impact = await this.#readDocument('review-impact', commands.reviewImpact(round.id), (stdout) => {
        const doc = parseReviewImpact(stdout);
        return doc?.round === round.id && doc.paper === round.paper && doc.manifest === round.manifest ? doc : undefined;
      }, [0, 1]);
      if (generation !== this.#reviewsGeneration || !this.#trusted()) return;
      if (impact) impacts.set(round.id, impact);
      this.#set({ ...this.#state, reviewImpacts: new Map(impacts) });
    }
  }

  async buildReviewLetter(id: string): Promise<FullRead<string> | undefined> {
    const reviews = this.#state.reviews;
    if (!this.cliPath || reviews?.kind !== 'ready' || !reviews.doc.rounds.some((round) => round.id === id)) return;
    return this.#readDocument('review-letter', commands.reviewLetter(id), (stdout) => stdout.trim() ? stdout : undefined);
  }

  // W01: the Papers and Talks panels, from `paper status` / `talk status --format json` (CLI 0.25 and later).
  // Read-only: the CLI reads the records and the files on disk; nothing is built or exported.
  async refreshPapers(): Promise<ProjectState['papers']> {
    if (!this.cliPath) return undefined;
    if (!this.#state.papers) this.#set({ ...this.#state, papers: { kind: 'loading' } });
    const papers = await this.#readDocument('paper-status', commands.paperStatus(), parsePaperStatus);
    if (papers) this.#set({ ...this.#state, papers });
    return this.#state.papers;
  }

  async refreshTalks(): Promise<ProjectState['talks']> {
    if (!this.cliPath) return undefined;
    if (!this.#state.talks) this.#set({ ...this.#state, talks: { kind: 'loading' } });
    const talks = await this.#readDocument('talk-status', commands.talkStatus(), parseTalkStatus);
    if (talks) this.#set({ ...this.#state, talks });
    return this.#state.talks;
  }

  // P6: the decisions logs steward.toml names, found on disk. No CLI call; the logs are not read.
  async refreshDecisions(): Promise<DecisionsState | undefined> {
    if (!this.#trusted()) return this.#state.decisions;
    clearTimeout(this.#decisionsTimer);
    const generation = ++this.#decisionsGeneration;
    if (this.#state.decisions === undefined) this.#set({ ...this.#state, decisions: { kind: 'loading' } });
    let decisions: DecisionsState;
    try {
      decisions = await findDecisionLogs(this.#canonicalRoot ?? await realpath(this.root));
    } catch (error) {
      decisions = { kind: 'unreadable', reason: error instanceof Error ? error.message : String(error) };
    }
    if (generation !== this.#decisionsGeneration || !this.#trusted()) return this.#state.decisions;
    this.#decisionWatchPaths = decisions.kind === 'ready'
      ? decisions.settings.patterns.filter((pattern) => !escapesRoot(pattern)).map(globRegExp) : [];
    this.#set({ ...this.#state, decisions });
    if (!this.#state.decisionsDoc || this.#state.decisionsDoc.kind === 'none') this.#set({ ...this.#state, decisionsDoc: { kind: 'loading' } });
    const doc = await this.#readDocument('decisions', commands.decisions(), parseDecisions);
    if (doc) this.#set({ ...this.#state, decisionsDoc: doc });
    return this.#state.decisions;
  }

  // P4: `steward tokens report --format json` with the agent logs of the settings, on its own flight. Read-only.
  private async tokenTaskTitles(ids: readonly string[]): Promise<ReadonlyMap<string, MeteredTask>> {
    const unique = [...new Set(ids)].filter((id) => id !== ALL_ACTIVITY);
    if (!unique.length) return new Map();
    const board = unique.some((id) => !tokenSprintTask(id)) && (this.#state.board?.kind === 'ready'
      ? this.#state.board : await this.refreshTasks());
    const byId = new Map<string, string[]>();
    if (board && board.kind === 'ready') {
      for (const { id, path } of board.doc.tasks) {
        const paths = byId.get(id) ?? [];
        paths.push(path);
        byId.set(id, paths);
      }
    }
    const reader = new SprintReader(this.root);
    const sprints = new Map<string, Awaited<ReturnType<SprintReader['readOne']>>>();
    const titles = new Map<string, MeteredTask>();
    for (const id of unique) {
      if (!this.#trusted()) break;
      const target = tokenSprintTask(id);
      if (target?.task) {
        if (!sprints.has(target.sprint)) sprints.set(target.sprint, await reader.readOne(target.sprint));
        const task = sprints.get(target.sprint)?.plan?.byId.get(target.task);
        if (task) titles.set(id, { title: task.title, sprint: target });
        continue;
      }
      const matches = byId.get(id);
      if (matches?.length !== 1) continue;
      const [path] = matches;
      const file = await unlinkedFile(this.root, path);
      if (!file) continue;
      const read = await readBounded(dirname(file), basename(file), HANDOFF_LIMIT_BYTES);
      const heading = 'text' in read ? /^#\s+([^\r\n]+)/m.exec(read.text)?.[1]?.trim() : undefined;
      const title = heading?.startsWith(id) ? heading.slice(id.length).replace(/^[\s:\-–—]+/u, '') : heading;
      titles.set(id, { title: title || 'Task window', path });
    }
    return titles;
  }

  async refreshTokens(logs: LogSelection = NO_LOGS): Promise<TokensState | undefined> {
    const runner = this.#tokensRunner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return this.#state.tokens;
    const generation = ++this.#tokensGeneration;
    if (!this.#state.tokens || this.#state.tokens.kind === 'none') this.#set({ ...this.#state, tokens: { kind: 'loading' } });
    const invocation = commands.tokensReport({ ...logs.files, boundaries: logs.boundaries });
    this.options.log.info(`[${this.name}] steward ${invocation.args.slice(0, 4).join(' ')} (${invocation.paths.length} agent log${invocation.paths.length === 1 ? '' : 's'})`);
    const result = await runner.run(invocation, { signal: this.#lifetime.signal });
    if (generation !== this.#tokensGeneration || runner !== this.#tokensRunner) return this.#state.tokens;
    if (result.kind === 'cancelled' || result.kind === 'superseded' || result.kind === 'untrusted') return this.#state.tokens;
    let tokens: TokensState;
    if (result.kind === 'unreadable') tokens = { kind: 'unreadable' };
    else if (result.kind === 'process-error') tokens = { kind: 'refused', message: result.message };
    else if (result.kind !== 'completed') tokens = { kind: 'failed' };
    else if (result.exitCode === 64 || result.exitCode === 78) tokens = { kind: 'not-configured' };
    else if (result.exitCode !== 0) tokens = { kind: 'failed' };
    else {
      const report = parseTokensReport(result.stdout);
      tokens = report ? { kind: 'ready', report } : { kind: 'unreadable' };
    }
    if (tokens.kind !== 'ready') {
      this.options.log.warn(`[${this.name}] steward tokens report: ${tokens.kind}${result.kind === 'completed' ? ` (exit ${result.exitCode})` : ''}`);
    }
    const tokenTaskTitles = tokens.kind === 'ready' ? await this.tokenTaskTitles(tokens.report.tasks.map(({ task }) => task)) : undefined;
    if (generation !== this.#tokensGeneration || runner !== this.#tokensRunner || !this.#trusted()) return this.#state.tokens;
    this.#set({ ...this.#state, tokens, tokenTaskTitles });
    await this.#refreshTokensProfile(logs, tokens.kind === 'ready' ? profileTask(tokens.report) : undefined, generation);
    return tokens;
  }

  // T8: `steward tokens profile --format json` with the same logs, for the one task the report shows (else all
  // activity). With a CLI older than 1.3, the panel says to update it. Read-only.
  async #refreshTokensProfile(logs: LogSelection, task: string | undefined, generation: number): Promise<void> {
    if (!this.#offersTokensProfile) {
      if (this.#state.tokensProfile?.kind !== 'update-cli') this.#set({ ...this.#state, tokensProfile: { kind: 'update-cli' } });
      return;
    }
    const read = await this.#readDocument('tokens-profile',
      commands.tokensProfile({ task, logs: { ...logs.files, boundaries: logs.boundaries } }), parseTokensProfile);
    if (!read || generation !== this.#tokensGeneration || !this.#trusted()) return;
    const doc = read.kind === 'ready' ? await profileInProject(this.root, read.doc) : undefined;
    if (generation !== this.#tokensGeneration || !this.#trusted()) return;
    const tokensProfile: ProfileState = doc ? { kind: 'ready', doc } : read;
    this.#set({ ...this.#state, tokensProfile });
  }

  async refreshApprovals(): Promise<ApprovalsState | undefined> {
    if (!this.cliPath || !this.#trusted()) return undefined;
    if (!this.#state.approvals) this.#set({ ...this.#state, approvals: { kind: 'loading' } });
    const approvals = await this.#readDocument('approvals', commands.authorizePendingJson(), parsePending);
    if (approvals) this.#set({ ...this.#state, approvals });
    return approvals;
  }

  // E03: `steward notifications --format json`, on its own flight. Read-only.
  async refreshNotifications(): Promise<NotificationsState | undefined> {
    const runner = this.#notificationsRunner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return this.#state.notifications;
    const generation = ++this.#notificationsGeneration;
    if (!this.#state.notifications || this.#state.notifications.kind === 'none') {
      this.#set({ ...this.#state, notifications: { kind: 'loading' } });
    }
    const result = await runner.run(commands.notifications(), { signal: this.#lifetime.signal });
    if (generation !== this.#notificationsGeneration || runner !== this.#notificationsRunner) return this.#state.notifications;
    if (result.kind === 'cancelled' || result.kind === 'superseded' || result.kind === 'untrusted') return this.#state.notifications;
    let notifications: NotificationsState;
    if (result.kind === 'unreadable') notifications = { kind: 'unreadable' };
    else if (result.kind !== 'completed') notifications = { kind: 'failed' };
    else if (result.exitCode === 78 || result.exitCode === 64) notifications = { kind: 'not-configured' };
    else if (result.exitCode !== 0) notifications = { kind: 'failed' };
    else {
      const parsed = parseNotifications(result.stdout);
      notifications = parsed ? { kind: 'ready', document: parsed } : { kind: 'unreadable' };
    }
    if (notifications.kind !== 'ready' && notifications.kind !== 'not-configured') {
      this.options.log.warn(`[${this.name}] steward notifications: ${notifications.kind}${result.kind === 'completed' ? ` (exit ${result.exitCode})` : ''}`);
    }
    this.#set({ ...this.#state, notifications });
    return notifications;
  }

  // E03: `steward upgrade --check --format json` (local only, never --online), on its own flight. Read-only.
  async refreshUpgrade(): Promise<UpgradeState | undefined> {
    const runner = this.#upgradeRunner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return this.#state.upgrade;
    const generation = ++this.#upgradeGeneration;
    if (!this.#state.upgrade || this.#state.upgrade.kind === 'none') {
      this.#set({ ...this.#state, upgrade: { kind: 'loading' } });
    }
    const result = await runner.run(commands.upgradeCheck(), { signal: this.#lifetime.signal });
    if (generation !== this.#upgradeGeneration || runner !== this.#upgradeRunner) return this.#state.upgrade;
    if (result.kind === 'cancelled' || result.kind === 'superseded' || result.kind === 'untrusted') return this.#state.upgrade;
    let upgrade: UpgradeState;
    if (result.kind === 'unreadable') upgrade = { kind: 'unreadable' };
    else if (result.kind !== 'completed') upgrade = { kind: 'failed' };
    else if (result.exitCode === 78 || result.exitCode === 64) upgrade = { kind: 'not-configured' };
    else if (result.exitCode !== 0) upgrade = { kind: 'failed' };
    else {
      const parsed = parseUpgradeCheck(result.stdout);
      upgrade = parsed ? { kind: 'ready', check: parsed } : { kind: 'unreadable' };
    }
    if (upgrade.kind !== 'ready' && upgrade.kind !== 'not-configured') {
      this.options.log.warn(`[${this.name}] steward upgrade --check: ${upgrade.kind}${result.kind === 'completed' ? ` (exit ${result.exitCode})` : ''}`);
    }
    this.#set({ ...this.#state, upgrade });
    return upgrade;
  }

  // The steward program the extension found (an absolute path), once the CLI is ready; for the signing line.
  get canPruneApprovals(): boolean {
    return Boolean(this.cliPath && this.#authorizePrune && this.#trusted());
  }

  get canSignWithPasskey(): boolean {
    return Boolean(this.cliPath && this.#passkeySigning && this.#trusted());
  }

  // CLI 1.4.0+: `steward authorize phone link NONCE`. Read-only; what the tool printed is returned as it is.
  async passkeyLink(nonce: string): Promise<RunResult> {
    const runner = this.#runner;
    if (!runner || !this.canSignWithPasskey) return { kind: 'cancelled' };
    return this.#runnerFor(runner.cliPath, 'passkey-link').run(commands.authorizePhoneLink(nonce), { signal: this.#lifetime.signal });
  }

  // CLI 1.8.0+ (STW-104): the page can bring the signature back by itself. Not when VS Code runs on another machine
  // than the browser: 127.0.0.1 is then two different computers.
  get canWaitForPasskey(): boolean {
    return this.canSignWithPasskey && cliAtLeast(this.#state.cli, '1.8.0') && !vscode.env.remoteName;
  }

  // Each wait has a flight of its own: a box that is still open for another request never holds this one up.
  // `steward authorize phone link NONCE --wait`: prints the link, then ends when the request is signed.
  async waitForPasskey(nonce: string, confirm: () => Promise<boolean>, onText: (soFar: string) => void, signal: AbortSignal): Promise<RunResult> {
    const runner = this.#runner;
    if (!runner || !this.canWaitForPasskey) return { kind: 'cancelled' };
    return this.#runnerFor(runner.cliPath, `passkey-wait ${randomUUID()}`, false).run(commands.authorizePhoneWait(nonce), {
      signal: AbortSignal.any([signal, this.#lifetime.signal]), waits: { timeoutMs: 11 * 60_000, onText },
      confirm: async () => await confirm() && runner === this.#runner,
    });
  }

  // CLI 1.4.0+: `steward authorize receive CODE`, after `confirm`. The CLI checks the code against the request file
  // and the trusted passkeys, and stores the signed tag or refuses; its own words are returned. The code is kept out of
  // the list of recent runs.
  async receivePasskeyCode(code: string, confirm: () => Promise<boolean>): Promise<RunResult> {
    const runner = this.#runner;
    if (!runner || !this.canSignWithPasskey) return { kind: 'cancelled' };
    const result = await this.#runnerFor(runner.cliPath, 'passkey-receive', false).run(commands.authorizeReceive(code), {
      signal: this.#lifetime.signal,
      confirm: async () => await confirm() && runner === this.#runner,
    });
    if (result.kind !== 'unconfirmed') {
      this.options.log.info(`[${this.name}] steward authorize receive · ${result.kind === 'completed' ? `exit ${result.exitCode}` : result.kind}`);
    }
    return result;
  }

  get cliPath(): string | undefined {
    return this.#state.cli.kind === 'ready' ? this.#runner?.cliPath : undefined;
  }

  // P4: `steward task start ID` / `steward task done ID`, after `confirm` (the exact command line). The CLI writes
  // the window to `.steward/task-tokens.jsonl`; its own message is returned, errors included.
  async taskWindow(action: 'start' | 'done', id: string, confirm: (cli: string, args: readonly string[]) => Promise<boolean>): Promise<RunResult> {
    const runner = this.#runner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return { kind: 'cancelled' };
    const invocation = action === 'start' ? commands.taskStart(id) : commands.taskDone(id);
    // Its own flight, so it never supersedes a queued check (and a check never supersedes it).
    const result = await this.#runnerFor(runner.cliPath, 'task-window').run(invocation, {
      signal: this.#lifetime.signal,
      confirm: async (cli, args) => await confirm(cli, args) && runner === this.#runner,
    });
    if (result.kind !== 'unconfirmed') {
      this.options.log.info(`[${this.name}] steward task ${action} ${id} · ${result.kind === 'completed' ? `exit ${result.exitCode}` : result.kind}`);
    }
    return result;
  }

  // S4: the session handoff file's text, unchanged. Read-only; confined to the project; no CLI call.
  async readHandoff(): Promise<Handoff> {
    if (!this.#trusted()) return { kind: 'unreadable', reason: 'the workspace is not trusted' };
    let toml: string;
    try {
      toml = await readText(join(this.root, 'steward.toml'), HANDOFF_LIMIT_BYTES);
    } catch {
      return { kind: 'unreadable', reason: 'steward.toml could not be read' };
    }
    const setting = handoffSetting(toml);
    if (setting.kind === 'unreadable') return { kind: 'unreadable', reason: `steward.toml: ${setting.reason}` };
    const path = await confinedPath(this.root, setting.path);
    if (!path) {
      const outside = await confinedPath(this.root, setting.path, true);
      return outside
        ? { kind: 'missing', path: setting.path }
        : { kind: 'unreadable', reason: `${setting.path} is outside the project` };
    }
    try {
      const resolvedPath = relative(await realpath(this.root), path);
      return { kind: 'found', path: setting.path, resolvedPath, text: await readText(path, HANDOFF_LIMIT_BYTES) };
    } catch (error) {
      return { kind: 'unreadable', reason: `${setting.path}: ${error instanceof Error ? error.message : String(error)}` };
    }
  }

  async explain(rule: unknown, signal: AbortSignal): Promise<RunResult | undefined> {
    const runner = this.#runner;
    if (!runner || !this.#trusted() || (rule !== undefined && !isRuleId(rule))) return undefined;
    const result = await runner.run(rule === undefined ? commands.explainCatalog() : commands.explain(rule), {
      signal: AbortSignal.any([signal, this.#lifetime.signal]),
    });
    return runner === this.#runner && this.#trusted() ? result : undefined;
  }
}

// A regular file as UTF-8, at most `limit` bytes, not through a final symlink.
async function readText(path: string, limit: number): Promise<string> {
  const file = await open(path, constants.O_RDONLY | constants.O_NONBLOCK | constants.O_NOFOLLOW);
  try {
    const status = await file.stat();
    if (!status.isFile()) throw new Error('not a file');
    if (status.size > limit) throw new Error(`larger than ${limit} bytes`);
    const buffer = Buffer.alloc(limit + 1);
    let length = 0;
    for (;;) {
      const { bytesRead } = await file.read(buffer, length, buffer.length - length, length);
      if (!bytesRead) break;
      length += bytesRead;
      if (length > limit) throw new Error(`larger than ${limit} bytes`);
    }
    return new TextDecoder('utf-8', { fatal: true }).decode(buffer.subarray(0, length));
  } finally {
    await file.close();
  }
}

// The extension's own folder for one root's files, never shared across roots (design v0.1 §4.1).
export function storageFor(base: string, root: string): string {
  return join(base, 'roots', createHash('sha256').update(root).digest('hex').slice(0, 16));
}
