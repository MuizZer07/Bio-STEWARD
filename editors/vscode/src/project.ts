// One project (a folder with steward.toml): finds the CLI, runs `steward check`, holds the state the views show.
// Several projects in one window (S2) are several of these, each with its own runner, report, watcher and
// timeline (src/projects.ts).
import { createHash } from 'node:crypto';
import { constants } from 'node:fs';
import { homedir } from 'node:os';
import { lstat, mkdir, open, realpath } from 'node:fs/promises';
import { basename, join, relative } from 'node:path';
import * as vscode from 'vscode';
import { commands, isRuleId, type Area, type Invocation, type Rule, type ValidationDraft } from './cli/commands';
import { FeatureDetector } from './cli/features';
import { reportIgnored } from './cli/git';
import { locateCli } from './cli/locator';
import { readJson } from './cli/output';
import { confinedPath } from './cli/paths';
import { CliRunner, type RunResult } from './cli/runner';
import { downgrade, freshnessOfRun, isWatchedInput, withInputChanged } from './model/freshness';
import { handoffSetting } from './model/handoff';
import { reportValidator, type Report } from './model/report';
import { parseTimeline, type TimelineState } from './model/timeline';
import {
  parseBoard, parseDecisions, parseDrift, parseNext, parsePaperStatus, parsePending, parsePlans, parseSprintStatus, parseValidations,
  parseTalkStatus, type FullRead,
  parsePublicationPath, parseReviewImpact, parseReviewRounds, type ReviewImpactDocument,
  type PendingDocument, type SprintStatusDocument,
} from './model/full';
import { NO_CAPABILITIES, type Capabilities } from './cli/features';
import { parseRecordPaths, parseResearchRecords, parseStudies, type RecordsPanel } from './model/records';
import { parseSchedule, parseTimelineEvents, type Schedule } from './model/events';
import { parseReleaseReadiness, RELEASE_READINESS_EXITS } from './model/releaseReadiness';
import { parseChartImage, parseCharts, parseResearchMap, RESEARCH_MAP_SVG, type ChartImage } from './model/researchMap';
import { parseHandoffs, parseSprints, parseTokensTrend, type TrendGrouping } from './model/agentWorkspace';
import { parseAuditProgress, type AuditState } from './model/today';
import { NO_LOGS, parseTokensReport, type LogSelection, type TokensState } from './model/tokens';
import { parsePendingText, type ApprovalsState } from './model/approvals';
import { NOTIFICATIONS_MIN_CLI, parseNotifications, type NotificationsState } from './model/notifications';
import { parseUpgradeCheck, UPGRADE_MIN_CLI, type UpgradeState } from './model/upgrade';
import { listTaskFiles } from './taskFiles';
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
  // V01: several projects are open, so the research timeline reads them all (`timeline --events --all-projects`).
  allProjects?: () => boolean;
}

export const HANDOFF_LIMIT_BYTES = 1024 * 1024;

export type Handoff =
  | { readonly kind: 'found'; readonly path: string; readonly text: string }
  | { readonly kind: 'missing'; readonly path: string }
  | { readonly kind: 'unreadable'; readonly reason: string };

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
  #approvalsRunner: CliRunner | undefined;
  #approvalsGeneration = 0;
  // E04: one runner (flight) and one generation per full-form document, so a read never supersedes another panel's.
  readonly #fullRunners = new Map<string, CliRunner>();
  readonly #fullGenerations = new Map<string, number>();
  #cliPath: string | undefined;
  #notificationsRunner: CliRunner | undefined;
  #notificationsGeneration = 0;
  #upgradeRunner: CliRunner | undefined;
  #upgradeGeneration = 0;
  #tasksGeneration = 0;
  #tasksTimer: ReturnType<typeof setTimeout> | undefined;
  #decisionsGeneration = 0;
  #decisionsTimer: ReturnType<typeof setTimeout> | undefined;
  // Canonical folders (the runner confines paths to canonical folders; /tmp is a link on macOS, for example).
  #paths: { root: string; storage: string } | undefined;
  #generation = 0;
  #timelineGeneration = 0;
  #cliVersion: string | undefined;
  #nextBrief = false;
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
    this.#watchEvents.push({ path: path.replaceAll('\\', '/'), input: isWatchedInput(path) });
    if (this.#watchEvents.length > 200) this.#watchEvents.splice(0, this.#watchEvents.length - 200);
    // P3: a Markdown file or steward.toml changed: list the task files again (debounced; no CLI call).
    if (/\.md$/i.test(path) || path === 'steward.toml') this.#scheduleTasks();
    // P6: steward.toml or a decisions log may have changed: find the logs again (debounced; no CLI call).
    if (/\.md$/i.test(path) || path === 'steward.toml' || this.#isDecisionLog(path)) this.#scheduleDecisions();
    if (!isWatchedInput(path)) return;
    this.#inputChanges.push(path.replaceAll('\\', '/'));
    if (this.#inputChanges.length > 200) this.#inputChanges.splice(0, this.#inputChanges.length - 200);
    if (this.#running) this.#changedDuringRun = true;
    this.#set(withInputChanged(this.#state));
    if (path.replaceAll('\\', '/') === 'development/milestones.toml') this.#scheduleTimeline();
  }

  #timelineTimer: ReturnType<typeof setTimeout> | undefined;

  #scheduleTasks(): void {
    if (this.#state.tasks === undefined) return;
    clearTimeout(this.#tasksTimer);
    this.#tasksTimer = setTimeout(() => void this.refreshTasks(), 500);
  }

  #isDecisionLog(path: string): boolean {
    const state = this.#state.decisions;
    return state?.kind === 'ready' && state.logs.some((log) => log.path === path.replaceAll('\\', '/'));
  }

  #scheduleDecisions(): void {
    if (this.#state.decisions === undefined) return;
    clearTimeout(this.#decisionsTimer);
    this.#decisionsTimer = setTimeout(() => {
      void this.refreshDecisions();
      // V01: a decision or another dated record may have changed.
      void this.refreshEvents();
    }, 500);
  }

  #scheduleTimeline(): void {
    clearTimeout(this.#timelineTimer);
    this.#timelineTimer = setTimeout(() => {
      void this.refreshTimeline();
      void this.refreshAudit();
      void this.refreshNext();
      void this.refreshEvents();
    }, 1000);
  }

  #runnerFor(cli: string, flight?: string): CliRunner {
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
      onRun: (args) => {
        this.#runs.push({ args: args.join(' '), at: Date.now() });
        if (this.#runs.length > 200) this.#runs.splice(0, this.#runs.length - 200);
      },
    });
  }

  // Locate the CLI and detect its features (M1). Runs nothing in an untrusted workspace.
  async detect(): Promise<void> {
    const generation = ++this.#generation;
    const current = () => generation === this.#generation && this.#trusted();
    this.#runner = undefined;
    this.#nextBrief = false;
    this.#timelineRunner = undefined;
    this.#summaryRunner = undefined;
    this.#auditRunner = undefined;
    this.#tokensRunner = undefined;
    this.#approvalsRunner = undefined;
    this.#fullRunners.clear();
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
      handoffs: undefined, sprintHistory: undefined, tokensTrend: undefined, tokensTrendImage: undefined,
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
        log.info(location.kind === 'missing' ? 'CLI not found' : 'The configured CLI path is invalid');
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
        this.#set({ ...this.#state, cli: { kind: 'too-old', version: detected.version, minimum: this.options.minimumCli } });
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
      this.#nextBrief = detected.capabilities.nextBrief;
      this.#timelineRunner = this.#runnerFor(location.path, 'timeline');
      this.#summaryRunner = this.#runnerFor(location.path, 'summary');
      this.#auditRunner = this.#runnerFor(location.path, 'audit');
      this.#tokensRunner = this.#runnerFor(location.path, 'tokens');
      this.#approvalsRunner = this.#runnerFor(location.path, 'approvals');
      this.#cliPath = location.path;
      this.#notificationsRunner = this.#runnerFor(location.path, 'notifications');
      this.#upgradeRunner = this.#runnerFor(location.path, 'upgrade');
      this.#paths = paths;
      // A report made by another CLI version is stale (design v0.1 §5.3: a tool-version change).
      const changedCli = this.#cliVersion !== undefined && this.#cliVersion !== detected.version;
      this.#cliVersion = detected.version;
      const state = changedCli ? downgrade(this.#state, 'stale') : this.#state;
      this.#set({
        ...state,
        cli: { kind: 'ready', version: detected.version, mode: detected.mode, newerThanTested: detected.newerThanTested,
          capabilities: detected.capabilities },
      });
      if (!this.#state.full && !this.#state.partial && this.#state.run === 'none') await this.#loadSavedReport(generation);
      void this.refreshTimeline();
      void this.refreshAudit();
      void this.refreshTasks();
      void this.refreshPlans();
      void this.refreshReleaseReadiness();
      void this.refreshResearchMap();
      void this.refreshCharts();
      void this.refreshHandoffs();
      void this.refreshSprintHistory();
      void this.refreshTokensTrend();
      void this.refreshRecords();
      void this.refreshValidation();
      void this.refreshPublicationPath();
      void this.refreshReviews();
      void this.refreshPapers();
      void this.refreshTalks();
      void this.refreshApprovals();
      void this.refreshDecisions();
      void this.refreshNext();
      void this.refreshNotifications();
      void this.refreshUpgrade();
      void this.refreshEvents();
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
  runCheck(signal?: AbortSignal, preserveExistingReport = false): Promise<CheckOutcome> {
    return this.#check(undefined, signal, preserveExistingReport);
  }

  // S8: `steward check AREA … --format json --output FILE` or `check --rule R-xx …`. The report goes to the
  // extension's storage, never to the shared `.steward/report.json`, so whoever reads that file (an agent, VX5)
  // never takes a partial run for the verdict. The view marks it partial; the full verdict is kept, marked stale.
  runScopedCheck(scope: CheckScope, signal?: AbortSignal): Promise<CheckOutcome> {
    if (scope.rule !== undefined ? !isRuleId(scope.rule) : !scope.areas.length) return Promise.resolve('not-run');
    return this.#check(scope, signal, false);
  }

  async #check(scope: CheckScope | undefined, signal: AbortSignal | undefined, preserveExistingReport: boolean): Promise<CheckOutcome> {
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
          const invocation = commands.check({ mode: 'report', output, areas: scope?.areas, rule: scope?.rule });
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
      void this.refreshAudit();
      void this.refreshNext();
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

  get supportsNextBrief(): boolean {
    return this.#state.cli.kind === 'ready' && this.#nextBrief;
  }

  async rowRead(invocation: Invocation): Promise<RunResult | undefined> {
    const runner = this.#runner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return undefined;
    const result = await this.#runnerFor(runner.cliPath, 'row-read').run(invocation, { signal: this.#lifetime.signal });
    return runner === this.#runner && this.#trusted() ? result : undefined;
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

  // What the CLI's interface offers (E04); nothing beyond CLI 0.20.6 until it is ready.
  get capabilities(): Capabilities {
    return this.#state.cli.kind === 'ready' ? this.#state.cli.capabilities ?? NO_CAPABILITIES : NO_CAPABILITIES;
  }

  // E04: one read of a full-form document on its own flight. Undefined when the read was superseded by a later one,
  // cancelled, or the workspace is not trusted (the state is then left as it is).
  async #readDocument<T>(flight: string, invocation: Invocation | readonly string[], parse: (stdout: string) => T | undefined,
    acceptedExits: readonly number[] = [0]):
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
    // 78: not configured (CLI 0.21 and later); 64: a usage error, which is how 0.20.6 says it.
    else if (result.exitCode === 78 || result.exitCode === 64) read = { kind: 'not-configured' };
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
    if (!this.capabilities.next) return this.#state.next;
    if (!this.#state.next || this.#state.next.kind === 'none') this.#set({ ...this.#state, next: { kind: 'loading' } });
    const next = await this.#readDocument('next', commands.next(), parseNext);
    if (next) this.#set({ ...this.#state, next });
    return this.#state.next;
  }

  // V01: whether the research timeline reads every project the exchange names (several projects are open).
  get allProjects(): boolean {
    return this.options.allProjects?.() ?? false;
  }

  // V01 Timeline: `steward timeline --events --format json`, with --all-projects when several projects are open,
  // when the CLI offers it. Read-only.
  async refreshEvents(): Promise<ProjectState['events']> {
    if (!this.capabilities.timelineEvents) return this.#state.events;
    if (!this.#state.events || this.#state.events.kind === 'none') this.#set({ ...this.#state, events: { kind: 'loading' } });
    const events = await this.#readDocument('timeline-events',
      commands.timelineEvents({ format: 'json', allProjects: this.allProjects }), parseTimelineEvents);
    if (events) this.#set({ ...this.#state, events });
    return this.#state.events;
  }

  // V01 Schedule: the SVG `steward timeline --events --format svg` draws (with --all-projects when several projects
  // are open), and its text alternative. Undefined when the CLI does not offer it or the read was superseded.
  async readSchedule(): Promise<FullRead<Schedule> | undefined> {
    if (!this.capabilities.timelineEvents) return undefined;
    return this.#readDocument('timeline-schedule', commands.timelineEvents({ format: 'svg', allProjects: this.allProjects }),
      parseSchedule);
  }

  // The live sprint view, full form (E04): `steward sprint status ID --format json`, when the CLI offers it.
  async sprintStatus(id: string): Promise<SprintStatusDocument | undefined> {
    if (!this.capabilities.sprintStatusJson) return undefined;
    let invocation: Invocation;
    try {
      invocation = commands.sprintStatus(id);
    } catch {
      return undefined;
    }
    const read = await this.#readDocument(`sprint-status:${id}`, invocation, parseSprintStatus);
    return read?.kind === 'ready' && read.doc.id === id ? read.doc : undefined;
  }

  // S3: `steward timeline --json`, on its own flight so it never supersedes a queued check. With CLI 0.21 and later,
  // `timeline --format json`, whose drift fields the Milestones and Drift panel shows (E04).
  async refreshTimeline(): Promise<TimelineState | undefined> {
    const runner = this.#timelineRunner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return this.#state.timeline;
    const generation = ++this.#timelineGeneration;
    if (!this.#state.timeline || this.#state.timeline.kind === 'none') this.#set({ ...this.#state, timeline: { kind: 'loading' } });
    const versioned = this.capabilities.timelineJson;
    const result = await runner.run(versioned ? commands.timelineFull() : commands.timeline(), { signal: this.#lifetime.signal });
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
      const drift = versioned ? parseDrift(result.stdout) : undefined;
      if (!parsed || (versioned && !drift)) timeline = { kind: 'unreadable' };
      else timeline = parsed.milestones.length ? { kind: 'ready', rows: parsed.milestones, ...(drift ? { drift } : {}) } : { kind: 'none' };
    }
    if (timeline.kind !== 'ready' && timeline.kind !== 'none' && timeline.kind !== 'not-configured') {
      this.options.log.warn(`[${this.name}] steward timeline: ${timeline.kind}${result.kind === 'completed' ? ` (exit ${result.exitCode})` : ''}`);
    }
    this.#set({ ...this.#state, timeline });
    return timeline;
  }

  // P1, P2 (0.2.0): `steward audit progress --json`, on its own flight so it never supersedes a check or
  // the timeline. Read-only. Run after detection, after a full check, when the milestones file changes, and when
  // Today or "Where am I?" is refreshed; never on other file changes.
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
    else if (result.exitCode === 64) audit = { kind: 'not-configured' };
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

  // P3: the task files and their Status lines, read from the files. No CLI call; trusted workspaces only.
  async refreshTasks(): Promise<ProjectState['tasks']> {
    if (!this.#trusted()) return this.#state.tasks;
    // A direct read supersedes one a file change scheduled.
    clearTimeout(this.#tasksTimer);
    const generation = ++this.#tasksGeneration;
    if (this.#state.tasks === undefined) this.#set({ ...this.#state, tasks: { kind: 'loading' } });
    let tasks: NonNullable<ProjectState['tasks']>;
    try {
      tasks = await listTaskFiles(this.#canonicalRoot ?? await realpath(this.root));
    } catch (error) {
      tasks = { kind: 'unreadable', reason: error instanceof Error ? error.message : String(error) };
    }
    if (generation !== this.#tasksGeneration || !this.#trusted()) return this.#state.tasks;
    this.#set({ ...this.#state, tasks });
    await this.refreshBoard();
    return tasks;
  }

  // P3 Tasks, full form (E04): `steward task board --format json`, when the CLI offers it. Read-only.
  async refreshBoard(): Promise<ProjectState['board']> {
    if (!this.capabilities.taskBoard) return this.#state.board;
    if (!this.#state.board || this.#state.board.kind === 'none') this.#set({ ...this.#state, board: { kind: 'loading' } });
    const board = await this.#readDocument('task-board', commands.taskBoard(), parseBoard);
    if (board) this.#set({ ...this.#state, board });
    return this.#state.board;
  }

  async refreshPlans(): Promise<ProjectState['plans']> {
    if (!this.capabilities.plans) return undefined;
    if (!this.#state.plans) this.#set({ ...this.#state, plans: { kind: 'loading' } });
    const plans = await this.#readDocument('plans', commands.plans(), parsePlans);
    if (plans) this.#set({ ...this.#state, plans });
    return this.#state.plans;
  }

  async refreshReleaseReadiness(): Promise<void> {
    if (!this.capabilities.releaseReadiness || !this.#trusted()) return;
    if (!this.#state.releaseReadiness) this.#set({ ...this.#state, releaseReadiness: { kind: 'loading' } });
    const releaseReadiness = await this.#readDocument('release-readiness', commands.releaseReadiness(),
      parseReleaseReadiness, RELEASE_READINESS_EXITS);
    if (releaseReadiness) this.#set({ ...this.#state, releaseReadiness });
  }

  async refreshResearchMap(): Promise<void> {
    if (!this.capabilities.researchMap || !this.#trusted()) return;
    if (!this.#state.researchMap) {
      this.#set({ ...this.#state, researchMap: { kind: 'loading' }, researchMapImage: { kind: 'loading' } });
    }
    // Each request publishes independently, through the document reader's per-command generation check.
    await Promise.all([
      this.#readDocument('research-map-json', commands.researchMap(), parseResearchMap).then((researchMap) => {
        if (researchMap) this.#set({ ...this.#state, researchMap });
      }),
      this.#readDocument('research-map-svg', RESEARCH_MAP_SVG, parseChartImage).then((researchMapImage) => {
        if (researchMapImage) this.#set({ ...this.#state, researchMapImage });
      }),
    ]);
  }

  async refreshCharts(): Promise<void> {
    if (!this.capabilities.charts || !this.#trusted()) return;
    if (!this.#state.charts) this.#set({ ...this.#state, charts: { kind: 'loading' } });
    const charts = await this.#readDocument('charts', commands.charts(), parseCharts);
    if (charts) this.#set({ ...this.#state, charts });
  }

  readChart(id: string): Promise<FullRead<ChartImage> | undefined> {
    const index = this.#state.charts;
    const chart = index?.kind === 'ready' && index.doc.charts.find((entry) => entry.id === id);
    if (!this.capabilities.charts || !chart || !chart.available) return Promise.resolve(undefined);
    // The runner restricts argv to the CLI's known stdout-only chart forms.
    return this.#readDocument(`chart-svg:${chart.id}`, chart.argv, parseChartImage);
  }

  // B01 Handoffs: `steward session history --format json`, when the CLI offers it. Read-only.
  async refreshHandoffs(): Promise<void> {
    if (!this.capabilities.sessionHistory || !this.#trusted()) return;
    if (!this.#state.handoffs) this.#set({ ...this.#state, handoffs: { kind: 'loading' } });
    const handoffs = await this.#readDocument('session-history', commands.sessionHistory(), parseHandoffs);
    if (handoffs) this.#set({ ...this.#state, handoffs });
  }

  // B01 Sprint History: `steward sprint list --format json`, when the CLI offers it. Read-only.
  async refreshSprintHistory(): Promise<void> {
    if (!this.capabilities.sprintList || !this.#trusted()) return;
    if (!this.#state.sprintHistory) this.#set({ ...this.#state, sprintHistory: { kind: 'loading' } });
    const sprintHistory = await this.#readDocument('sprint-list', commands.sprintList(), parseSprints);
    if (sprintHistory) this.#set({ ...this.#state, sprintHistory });
  }

  // B01 Token Trends: `steward tokens trend --by BY` as JSON and as the chart the CLI draws, when the CLI offers it.
  // With `by`, the grouping changes and both are read again. Read-only.
  async refreshTokensTrend(by?: TrendGrouping): Promise<void> {
    if (!this.capabilities.tokensTrend || !this.#trusted()) return;
    const grouping = by ?? this.#state.tokensTrendBy ?? 'sprint';
    if (!this.#state.tokensTrend || grouping !== this.#state.tokensTrendBy) {
      this.#set({ ...this.#state, tokensTrendBy: grouping, tokensTrend: { kind: 'loading' }, tokensTrendImage: { kind: 'loading' } });
    }
    // The two reads publish independently; a read for a grouping no longer chosen is dropped.
    await Promise.all([
      this.#readDocument('tokens-trend-json', commands.tokensTrend(grouping, 'json'), parseTokensTrend).then((tokensTrend) => {
        if (tokensTrend && this.#state.tokensTrendBy === grouping) this.#set({ ...this.#state, tokensTrend });
      }),
      this.#readDocument('tokens-trend-svg', commands.tokensTrend(grouping, 'svg'), parseChartImage).then((tokensTrendImage) => {
        if (tokensTrendImage && this.#state.tokensTrendBy === grouping) this.#set({ ...this.#state, tokensTrendImage });
      }),
    ]);
  }

  async refreshRecords(panel?: RecordsPanel): Promise<void> {
    if (!this.#trusted()) return;
    const reads: Promise<void>[] = [];
    if (panel !== 'studies' && this.capabilities.researchRecords) reads.push(this.#refreshResearchRecords());
    if (panel !== 'researchRecords' && this.capabilities.studies) reads.push(this.#refreshStudies());
    if (reads.length && this.capabilities.recordPaths) reads.push(this.#refreshRecordPaths());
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

  async #refreshRecordPaths(): Promise<void> {
    const recordPaths = await this.#readDocument('record-paths', commands.recordPaths(), parseRecordPaths);
    if (recordPaths) this.#set({ ...this.#state, recordPaths });
  }

  async refreshValidation(): Promise<ProjectState['validations']> {
    if (!this.capabilities.validationList) return undefined;
    if (!this.#state.validations) this.#set({ ...this.#state, validations: { kind: 'loading' } });
    const validations = await this.#readDocument('validation-list', commands.validationList(), parseValidations);
    if (validations) this.#set({ ...this.#state, validations });
    return this.#state.validations;
  }

  async newValidation(draft: ValidationDraft,
    confirm: (cli: string, args: readonly string[]) => Promise<boolean>): Promise<RunResult> {
    const runner = this.#runner;
    if (!runner || !this.capabilities.validationList || !this.#trusted()) return { kind: 'cancelled' };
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
    if (!this.capabilities.publicationPath || !this.#trusted()) return;
    if (!this.#state.publicationPath) this.#set({ ...this.#state, publicationPath: { kind: 'loading' } });
    const publicationPath = await this.#readDocument('path', commands.path(), parsePublicationPath);
    if (publicationPath) this.#set({ ...this.#state, publicationPath });
  }

  async refreshReviews(): Promise<void> {
    if (!this.capabilities.reviewStatus || !this.#trusted()) return;
    const generation = ++this.#reviewsGeneration;
    if (!this.#state.reviews) this.#set({ ...this.#state, reviews: { kind: 'loading' } });
    const reviews = await this.#readDocument('review-status', commands.reviewStatus(), parseReviewRounds, [0, 1]);
    if (!reviews || generation !== this.#reviewsGeneration || !this.#trusted()) return;
    this.#set({ ...this.#state, reviews, reviewImpacts: undefined });
    if (reviews.kind !== 'ready' || !this.capabilities.reviewImpact) return;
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
    if (!this.capabilities.reviewStatus || reviews?.kind !== 'ready' || !reviews.doc.rounds.some((round) => round.id === id)) return;
    return this.#readDocument('review-letter', commands.reviewLetter(id), (stdout) => stdout.trim() ? stdout : undefined);
  }

  // W01: the Papers and Talks panels, from `paper status` / `talk status --format json` (CLI 0.25 and later).
  // Read-only: the CLI reads the records and the files on disk; nothing is built or exported.
  async refreshPapers(): Promise<ProjectState['papers']> {
    if (!this.capabilities.paperStatus) return undefined;
    if (!this.#state.papers) this.#set({ ...this.#state, papers: { kind: 'loading' } });
    const papers = await this.#readDocument('paper-status', commands.paperStatus(), parsePaperStatus);
    if (papers) this.#set({ ...this.#state, papers });
    return this.#state.papers;
  }

  async refreshTalks(): Promise<ProjectState['talks']> {
    if (!this.capabilities.talkStatus) return undefined;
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
    this.#set({ ...this.#state, decisions });
    // P6 full form (E04): the entries and open questions of `steward decisions --format json`, when offered.
    if (this.capabilities.decisionsJson) {
      if (!this.#state.decisionsDoc || this.#state.decisionsDoc.kind === 'none') this.#set({ ...this.#state, decisionsDoc: { kind: 'loading' } });
      const doc = await this.#readDocument('decisions', commands.decisions(), parseDecisions);
      if (doc) this.#set({ ...this.#state, decisionsDoc: doc });
    }
    return this.#state.decisions;
  }

  // P4: `steward tokens report --json` with the agent logs of the settings, on its own flight. Read-only.
  async refreshTokens(logs: LogSelection = NO_LOGS): Promise<TokensState | undefined> {
    const runner = this.#tokensRunner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return this.#state.tokens;
    const generation = ++this.#tokensGeneration;
    if (!this.#state.tokens || this.#state.tokens.kind === 'none') this.#set({ ...this.#state, tokens: { kind: 'loading' } });
    const invocation = commands.tokensReport({ ...logs.files, boundaries: logs.boundaries }, this.capabilities.tokensJson);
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
    this.#set({ ...this.#state, tokens });
    return tokens;
  }

  // P5: `steward authorize pending --all-projects`, its text kept as printed, on its own flight. Read-only.
  // Run after detection, on Refresh Approvals, and when a signing terminal the extension opened is closed.
  async refreshApprovals(): Promise<ApprovalsState | undefined> {
    return (await this.#readApprovals()).state;
  }

  // The same read, but only its own answer: undefined unless this very call ran the CLI to the end (a superseded,
  // cancelled or untrusted read gives no state, so a card is never bound to an earlier queue; U09).
  async readApprovalsNow(): Promise<ApprovalsState | undefined> {
    const read = await this.#readApprovals();
    return read.fresh ? read.state : undefined;
  }

  // V03: fresh snapshot of both the text queue and (when offered) `authorize pending --format json` from this very
  // call; undefined if either read was superseded, cancelled or untrusted.
  async readApprovalsSnapshotNow(): Promise<{ readonly approvals: ApprovalsState; readonly pending?: FullRead<PendingDocument> } | undefined> {
    const read = await this.#readApprovals();
    if (!read.fresh || read.state?.kind !== 'ready') return undefined;
    if (this.capabilities.pendingJson && !read.pendingFresh) return undefined;
    return { approvals: read.state, pending: read.pending };
  }

  async #readApprovals(): Promise<{
    state: ApprovalsState | undefined;
    pending: FullRead<PendingDocument> | undefined;
    fresh: boolean;
    pendingFresh: boolean;
  }> {
    const runner = this.#approvalsRunner;
    const stale = () => ({ state: this.#state.approvals, pending: this.#state.pending, fresh: false, pendingFresh: false });
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return stale();
    const generation = ++this.#approvalsGeneration;
    if (!this.#state.approvals || this.#state.approvals.kind === 'none') this.#set({ ...this.#state, approvals: { kind: 'loading' } });
    const result = await runner.run(commands.authorizePending(), { signal: this.#lifetime.signal });
    if (generation !== this.#approvalsGeneration || runner !== this.#approvalsRunner) return stale();
    if (result.kind === 'cancelled' || result.kind === 'superseded' || result.kind === 'untrusted') return stale();
    let approvals: ApprovalsState;
    if (result.kind === 'unreadable') approvals = { kind: 'unreadable' };
    else if (result.kind !== 'completed') approvals = { kind: 'failed' };
    else if (result.exitCode === 64) approvals = { kind: 'not-configured' };
    else if (result.exitCode !== 0) approvals = { kind: 'failed', message: result.stderr.trim() || undefined };
    else approvals = parsePendingText(result.stdout);
    if (approvals.kind !== 'ready') {
      this.options.log.warn(`[${this.name}] steward authorize pending: ${approvals.kind}${result.kind === 'completed' ? ` (exit ${result.exitCode})` : ''}`);
    }
    this.#set({ ...this.#state, approvals });
    // P5 full form (E04 / V03): each payload's scope, budget, object, requester, hashes and signing command from
    // `authorize pending --format json`.
    let pending: FullRead<PendingDocument> | undefined;
    let pendingFresh = false;
    if (this.capabilities.pendingJson) {
      pending = await this.#readDocument('approvals-json', commands.authorizePendingJson(), parsePending);
      if (pending) {
        this.#set({ ...this.#state, pending });
        pendingFresh = this.#trusted() && generation === this.#approvalsGeneration && runner === this.#approvalsRunner;
      }
    }
    return { state: approvals, pending, fresh: this.#trusted() && generation === this.#approvalsGeneration, pendingFresh };
  }

  // E03: `steward notifications --format json`, on its own flight. Read-only.
  async refreshNotifications(): Promise<NotificationsState | undefined> {
    const runner = this.#notificationsRunner;
    if (!runner || this.#state.cli.kind !== 'ready' || !this.#trusted()) return this.#state.notifications;
    const generation = ++this.#notificationsGeneration;
    if (this.#state.cli.capabilities && !this.#state.cli.capabilities.notifications) {
      const unsupported: NotificationsState = { kind: 'unsupported', minimum: NOTIFICATIONS_MIN_CLI };
      this.#set({ ...this.#state, notifications: unsupported });
      return unsupported;
    }
    if (!this.#state.notifications || this.#state.notifications.kind === 'none') {
      this.#set({ ...this.#state, notifications: { kind: 'loading' } });
    }
    const result = await runner.run(commands.notifications(), { signal: this.#lifetime.signal });
    if (generation !== this.#notificationsGeneration || runner !== this.#notificationsRunner) return this.#state.notifications;
    if (result.kind === 'cancelled' || result.kind === 'superseded' || result.kind === 'untrusted') return this.#state.notifications;
    let notifications: NotificationsState;
    if (result.kind === 'unreadable') notifications = { kind: 'unreadable' };
    else if (result.kind !== 'completed') notifications = { kind: 'failed' };
    else if (result.exitCode === 78) notifications = { kind: 'not-configured' };
    else if (result.exitCode === 64) {
      notifications = this.#state.cli.capabilities?.notifications
        ? { kind: 'not-configured' }
        : { kind: 'unsupported', minimum: NOTIFICATIONS_MIN_CLI };
    } else if (result.exitCode !== 0) notifications = { kind: 'failed' };
    else {
      const parsed = parseNotifications(result.stdout);
      notifications = parsed ? { kind: 'ready', document: parsed } : { kind: 'unreadable' };
    }
    if (notifications.kind !== 'ready' && notifications.kind !== 'not-configured' && notifications.kind !== 'unsupported') {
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
    if (this.#state.cli.capabilities && !this.#state.cli.capabilities.upgradeCheck) {
      const unsupported: UpgradeState = { kind: 'unsupported', minimum: UPGRADE_MIN_CLI };
      this.#set({ ...this.#state, upgrade: unsupported });
      return unsupported;
    }
    if (!this.#state.upgrade || this.#state.upgrade.kind === 'none') {
      this.#set({ ...this.#state, upgrade: { kind: 'loading' } });
    }
    const result = await runner.run(commands.upgradeCheck(), { signal: this.#lifetime.signal });
    if (generation !== this.#upgradeGeneration || runner !== this.#upgradeRunner) return this.#state.upgrade;
    if (result.kind === 'cancelled' || result.kind === 'superseded' || result.kind === 'untrusted') return this.#state.upgrade;
    let upgrade: UpgradeState;
    if (result.kind === 'unreadable') upgrade = { kind: 'unreadable' };
    else if (result.kind !== 'completed') upgrade = { kind: 'failed' };
    else if (result.exitCode === 78) upgrade = { kind: 'not-configured' };
    else if (result.exitCode === 64) {
      upgrade = this.#state.cli.capabilities?.upgradeCheck
        ? { kind: 'not-configured' }
        : { kind: 'unsupported', minimum: UPGRADE_MIN_CLI };
    } else if (result.exitCode !== 0) upgrade = { kind: 'failed' };
    else {
      const parsed = parseUpgradeCheck(result.stdout);
      upgrade = parsed ? { kind: 'ready', check: parsed } : { kind: 'unreadable' };
    }
    if (upgrade.kind !== 'ready' && upgrade.kind !== 'not-configured' && upgrade.kind !== 'unsupported') {
      this.options.log.warn(`[${this.name}] steward upgrade --check: ${upgrade.kind}${result.kind === 'completed' ? ` (exit ${result.exitCode})` : ''}`);
    }
    this.#set({ ...this.#state, upgrade });
    return upgrade;
  }

  // The steward program the extension found (an absolute path), once the CLI is ready; for the signing line.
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
      return { kind: 'found', path: setting.path, text: await readText(path, HANDOFF_LIMIT_BYTES) };
    } catch (error) {
      return { kind: 'unreadable', reason: `${setting.path}: ${error instanceof Error ? error.message : String(error)}` };
    }
  }

  async explain(rule: unknown, signal: AbortSignal): Promise<RunResult | undefined> {
    const runner = this.#runner;
    if (!runner || !this.#trusted() || !isRuleId(rule)) return undefined;
    const result = await runner.run(commands.explain(rule), {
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
