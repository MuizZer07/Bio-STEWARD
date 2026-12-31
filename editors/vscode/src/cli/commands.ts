import { isModuleId } from '../model/hangar';
import { signingCode } from './passkey';
export const CHECK_AREAS = Object.freeze([
  'agents', 'benchmark', 'boundary', 'branches', 'changelog', 'compare', 'config', 'containers',
  'contract', 'data', 'dependencies', 'docs', 'evidence', 'files', 'frozen', 'governance',
  'integrity', 'licence', 'milestones', 'models', 'paper', 'pins', 'policy', 'prior-work',
  'privacy', 'release', 'repro', 'research', 'review', 'run', 'session', 'skills', 'spend', 'sprints',
  'stages', 'storage', 'studies', 'talk', 'tasks', 'tidy', 'validation',
] as const);

export const SKILL_KITS = Object.freeze(['core', 'paper', 'talk', 'manage', 'research', 'licence'] as const);

export const TASK_BRIEF_AGENTS = ['generic', 'codex', 'gemini', 'claude', 'muse'] as const;
export type TaskBriefAgent = typeof TASK_BRIEF_AGENTS[number];

export type Area = typeof CHECK_AREAS[number];
export type Rule = `R-${number}`;

export function isArea(value: unknown): value is Area {
  return typeof value === 'string' && (CHECK_AREAS as readonly string[]).includes(value);
}
// `log`: an agent's session log named by a machine setting (P4): an existing regular file anywhere on this machine,
// passed to `tokens report` only, which reads usage counts from it. With a `boundary` (the file or folder the
// setting named, canonical), the runner checks again just before the CLI starts that the file is still inside it and
// reached without a link (U09).
type PathUse = 'input' | 'output' | 'projectInput' | 'projectDestination' | 'log';

export interface Invocation {
  readonly args: readonly string[];
  readonly repoIndex: number | undefined;
  readonly paths: readonly Readonly<{ index: number; use: PathUse; boundary?: string }>[];
  readonly confirmation: boolean;
}

const built = new WeakSet<Invocation>();

function command(prefix: readonly string[], repo = true) {
  const args = [...prefix];
  const paths: { index: number; use: PathUse; boundary?: string }[] = [];
  return {
    args,
    path(value: string, use: PathUse, boundary?: string) {
      paths.push(Object.freeze(boundary === undefined ? { index: args.length, use } : { index: args.length, use, boundary }));
      args.push(argument(value));
    },
    finish(confirmation = false): Invocation {
      const invocation = Object.freeze({
        args: Object.freeze(args),
        paths: Object.freeze(paths),
        repoIndex: repo ? prefix.length : undefined,
        confirmation,
      });
      built.add(invocation);
      return invocation;
    },
  };
}

function moduleId(value: string): string {
  if (!isModuleId(value)) throw new Error('Invalid module');
  return value;
}

export function isAllowed(invocation: Invocation): boolean {
  return built.has(invocation);
}

function argument(value: string): string {
  if (typeof value !== 'string' || !value.trim() || value.startsWith('-') || /[\0\r\n]/.test(value)) {
    throw new Error('Invalid CLI argument');
  }
  return value;
}

function requestNonce(value: string): string {
  if (typeof value !== 'string' || !/^[0-9a-f]{32}$/.test(value)) throw new Error('Invalid request nonce');
  return value;
}

function choice<T extends string>(value: T, choices: readonly T[]): T {
  if (!choices.includes(value)) throw new Error('Unsupported CLI option');
  return value;
}

export function isRuleId(value: unknown): value is Rule {
  return typeof value === 'string' && /^R-\d{2,}$/.test(value);
}

function ruleId(value: Rule): Rule {
  if (!isRuleId(value)) throw new Error('Invalid rule ID');
  return value;
}

// The CLI's task window identifier (CLI 0.20.6 `token_logs.identifier`).
function windowId(value: string): string {
  if (typeof value !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9._:/+-]{0,159}$/.test(value)) throw new Error('Invalid task ID');
  return value;
}

// A sprint ID as the sprint files name it (`development/sprints/<id>.toml`).
function sprintId(value: string): string {
  if (typeof value !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(value)) throw new Error('Invalid sprint ID');
  return value;
}

// A commit ID as `steward.handoffs/0.1` gives it (and as `session history --show` takes it): hexadecimal digits only.
function commitId(value: string): string {
  if (typeof value !== 'string' || !/^[0-9a-f]{7,64}$/.test(value)) throw new Error('Invalid commit ID');
  return value;
}

// These argv are for clipboard labels only. They are never registered as executable invocations.
export const sprintClipboard = {
  order(kind: 'go' | 'hold', sprint: string, task: string, root?: string): readonly string[] {
    return ['sprint', choice(kind, ['go', 'hold']), ...(root ? ['--repo', argument(root)] : []), sprintId(sprint), sprintId(task)];
  },
  diff(root: string, base: string, commit: string): readonly string[] {
    return ['-C', argument(root), 'diff', '--no-ext-diff', '--no-textconv', commitId(base), commitId(commit), '--'];
  },
};

// `steward tokens trend --by`: sprint, agent and day since CLI 0.27; week, month, model and session since 1.3 (T5).
export const TOKENS_TREND_BY = ['sprint', 'agent', 'day', 'week', 'month', 'model', 'session'] as const;
export type TokensTrendBy = typeof TOKENS_TREND_BY[number];

export interface TokenLogs {
  claude?: readonly string[];
  codex?: readonly string[];
  gemini?: readonly string[];
  // Per file: the file or folder its setting named (src/tokenLogs.ts), kept to the moment the CLI starts.
  boundaries?: Readonly<Record<string, string>>;
}

// `--claude FILE`, `--codex FILE`, `--gemini FILE` for each log the settings gave, each checked by the runner again.
function logOptions(spec: ReturnType<typeof command>, logs: TokenLogs): void {
  for (const agent of ['claude', 'codex', 'gemini'] as const) {
    for (const file of logs[agent] ?? []) {
      spec.args.push(`--${agent}`);
      spec.path(file, 'log', logs.boundaries?.[file]);
    }
  }
}

function name(value: string): string {
  if (typeof value !== 'string' || !/^[A-Za-z0-9_][A-Za-z0-9_.-]*$/.test(value)) throw new Error('Invalid scaffold name');
  return value;
}

type CheckOptions = {
  areas?: readonly Area[];
  rule?: Rule;
  gate?: string;
} & ({ mode: 'report'; output: string } | { mode: 'summary' } | { mode: 'digest' } | { mode: 'json' });

interface InitOptions {
  profile?: 'exploratory' | 'confirmatory';
  goals?: readonly ('agents' | 'benchmark' | 'licence' | 'paper' | 'reanalysis')[];
  agentsMd?: boolean;
  skills?: readonly string[];
  kits?: readonly (typeof SKILL_KITS[number])[];
  paper?: true | string;
  talk?: string;
  project?: string;
  templates?: readonly ('contract' | 'prior-work')[];
  configOverlay?: string;
  preview?: 'text' | 'json';
}

export type GuidedInitOptions = Pick<InitOptions, 'profile' | 'goals' | 'skills' | 'kits'>;

export const VALIDATION_KINDS = [
  'orthogonal_assay', 'independent_cohort', 'replication', 'perturbation', 'literature', 'simulation', 'other',
] as const;

export type ValidationDraft = {
  claim: string;
  location: { kind: 'claim-map' | 'value'; ref: string } | { kind: 'paper'; ref: string; section: string };
  study: string;
  kind: typeof VALIDATION_KINDS[number];
  by: string;
  note?: string;
};

export function guidedInitCommands(options: GuidedInitOptions) {
  return {
    preview: commands.init({ ...options, preview: 'text' }),
    apply: commands.init(options),
  };
}

export type SkillsInstallOptions = { skills: readonly string[]; kits?: GuidedInitOptions['kits'] };

// S7: `init --skills DIR … [--kits …]`, with its dry run. The first folder holds the copy, the others link to it.
export function skillsInstallCommands(options: SkillsInstallOptions) {
  if (!options.skills.length) throw new Error('No skills folder');
  const init = { skills: options.skills, kits: options.kits };
  return {
    preview: commands.init({ ...init, preview: 'text' }),
    apply: commands.init(init),
  };
}

export const REVIEW_ROUND_ID = /^[a-z0-9][a-z0-9._-]{0,63}$/;

function reviewRoundId(id: string): string {
  if (typeof id !== 'string' || !REVIEW_ROUND_ID.test(id)) throw new Error('Invalid review round ID');
  return argument(id);
}

// The user runs this in a visible terminal. It cannot be passed to the background runner.
export const INSTALL_TOOLS = ['uv', 'pipx', 'pip'] as const;
export type InstallTool = typeof INSTALL_TOOLS[number];

// Terminal text is staged for the user to review and run.
export function installCliArgs(tool: InstallTool, platform: NodeJS.Platform): readonly string[] {
  switch (choice(tool, INSTALL_TOOLS)) {
    case 'uv': return ['uv', 'tool', 'install', 'bio-steward'];
    case 'pipx': return ['pipx', 'install', 'bio-steward'];
    case 'pip': return [platform === 'win32' ? 'py' : 'python3', '-m', 'pip', 'install', 'bio-steward'];
  }
}

// The same installers, upgrading a copy that is older than this extension needs.
export function upgradeCliArgs(tool: InstallTool, platform: NodeJS.Platform): readonly string[] {
  switch (choice(tool, INSTALL_TOOLS)) {
    case 'uv': return ['uv', 'tool', 'upgrade', 'bio-steward'];
    case 'pipx': return ['pipx', 'upgrade', 'bio-steward'];
    case 'pip': return [platform === 'win32' ? 'py' : 'python3', '-m', 'pip', 'install', '--upgrade', 'bio-steward'];
  }
}

export function isTodayPeer(value: string): boolean {
  return /^[A-Z]{2,6}$/.test(value);
}

export function pullPeerArgs(peer: string): readonly string[] {
  if (!isTodayPeer(peer)) throw new Error('Invalid peer');
  return ['exchange', 'pull', peer];
}

export function isMessageId(value: string): boolean {
  return /^[A-Z]{2,6}-[A-Z]{1,8}-\d{1,6}$/.test(value);
}

export function isReplyState(value: string): boolean {
  return /^[a-z][a-z0-9-]{0,39}$/.test(value) && value !== 'superseded';
}

export function authorizePruneArgs(): readonly ['authorize', 'prune'] {
  return ['authorize', 'prune'];
}

export function sessionCloseArgs(): readonly ['session', 'close'] {
  return ['session', 'close'];
}

export const commands = Object.freeze({
  version: () => command(['--version'], false).finish(),
  interface: () => jsonCommand(['interface'], false),
  rtcStatus: () => jsonCommand(['rtc', 'status']),
  story: () => command(['story']).finish(),
  storyJson: () => jsonCommand(['story']),
  debrief: () => command(['researcher', 'debrief']).finish(),
  check(options: CheckOptions): Invocation {
    const spec = command(['check']);
    switch (options.mode) {
      case 'report':
        spec.args.push('--format', 'json', '--output');
        spec.path(options.output, 'output');
        break;
      case 'json':
        spec.args.push('--format', 'json');
        break;
      case 'summary':
        spec.args.push('--summary');
        break;
      case 'digest':
        spec.args.push('--digest-only', '--format', 'json');
        break;
      default:
        throw new Error('Unsupported check mode');
    }
    if (options.rule !== undefined) spec.args.push('--rule', ruleId(options.rule));
    if (options.gate !== undefined) spec.args.push('--gate', argument(options.gate));
    for (const area of options.areas ?? []) spec.args.push(choice(area, CHECK_AREAS));
    return spec.finish();
  },
  explain(rule: Rule, format: 'text' | 'json' = 'text'): Invocation {
    const spec = command(['explain']);
    spec.args.push(ruleId(rule));
    if (format === 'json') spec.args.push('--format', 'json');
    return spec.finish();
  },
  explainCatalog: () => jsonCommand(['explain', '--all']),
  report(file: string, options: { format?: 'md' | 'text' | 'summary'; rule?: Rule } = {}): Invocation {
    const spec = command(['report']);
    if (options.format !== undefined) spec.args.push('--format', choice(options.format, ['md', 'text', 'summary']));
    if (options.rule !== undefined) spec.args.push('--rule', ruleId(options.rule));
    spec.path(file, 'input');
    return spec.finish();
  },
  timeline: () => jsonCommand(['timeline']),
  skillsList: () => jsonCommand(['skills', 'list']),
  auditProgress: () => jsonCommand(['audit', 'progress']),
  tidy: () => jsonCommand(['tidy']),
  runsTonight: () => jsonCommand(['runs', 'tonight']),
  exchangeStatus: () => jsonCommand(['exchange', 'status']),
  exchangeRespond(id: string, state: string, note: string): Invocation {
    if (!isMessageId(id) || !isReplyState(state) || /[\0\r\n]/.test(note)) throw new Error('Invalid reply');
    const spec = command(['exchange', 'respond']);
    spec.args.push(id, state, `--note=${note}`);
    return spec.finish(true);
  },
  exchangeNoted(ids: readonly string[]): Invocation {
    if (!ids.length || !ids.every(isMessageId)) throw new Error('Invalid message selection');
    const spec = command(['exchange', 'state']);
    spec.args.push(...ids, 'noted');
    return spec.finish(true);
  },
  exchangePull(peer: string): Invocation {
    const [group, verb, target] = pullPeerArgs(peer);
    const spec = command([group, verb]);
    spec.args.push(target);
    return spec.finish(true);
  },
  // E03: one feed of notifications (steward.notifications/0.1), read-only.
  notifications: () => jsonCommand(['notifications']),
  // E03: local upgrade check (steward.upgrade/0.1), read-only; never passes --online (no network call).
  // Upgrading itself (`upgrade --to VERSION`) runs only in a visible terminal after confirmation (src/cli/upgrade.ts).
  upgradeCheck(): Invocation {
    const spec = command(['upgrade']);
    spec.args.push('--check', '--format', 'json');
    return spec.finish();
  },
  nextBrief(): Invocation {
    const spec = command(['next']);
    spec.args.push('--brief');
    return spec.finish();
  },
  agentsStatus: () => jsonCommand(['agents', 'status']),
  workerAvailability(): Invocation {
    const spec = command(['agents', 'status']);
    spec.args.push('--availability', '--format', 'json');
    return spec.finish();
  },
  taskBrief(file: string, agent: TaskBriefAgent): Invocation {
    const spec = command(['task', 'brief']);
    spec.path(file, 'projectInput');
    spec.args.push('--for', choice(agent, TASK_BRIEF_AGENTS));
    return spec.finish();
  },
  // E04, the full forms (CLI 0.21 and later, found through `steward interface`). Each is read-only.
  next: () => jsonCommand(['next']),
  taskBoard: () => jsonCommand(['task', 'board']),
  decisions: () => jsonCommand(['decisions']),
  // The timeline as a versioned document: the milestones and the drift fields.
  // V01 (CLI 0.24 and later): every dated record on one time axis, as JSON for the Timeline panel or as the SVG of
  // the Schedule page; with `allProjects`, also the projects the exchange names that are on disk. Read-only.
  timelineEvents(options: { format: 'json' | 'svg'; allProjects?: boolean }): Invocation {
    const spec = command(['timeline']);
    spec.args.push('--events', '--format', choice(options.format, ['json', 'svg']));
    if (options.allProjects === true) spec.args.push('--all-projects');
    return spec.finish();
  },
  releaseReadiness: () => jsonCommand(['release', 'readiness']),
  plans: () => jsonCommand(['plans']),
  researchMap: () => jsonCommand(['research', 'map']),
  charts: () => jsonCommand(['charts']),
  // B01 (CLI 0.27 and later), the Agents group. Each is read-only.
  sessionHistory: () => jsonCommand(['session', 'history']),
  // E02 (CLI 1.0): one handoff as committed at COMMIT, printed as text; read-only (the CLI reads Git objects only).
  sessionHistoryShow(commit: string): Invocation {
    const spec = command(['session', 'history']);
    spec.args.push('--show', commitId(commit));
    return spec.finish();
  },
  sprintList: () => jsonCommand(['sprint', 'list']),
  // E02 (CLI 1.0): with the machine's log settings, as `tokens report` takes them (they replace steward.toml [tokens]).
  // T8 (CLI 1.3): also by week, month, model and session; the caller offers those only to a CLI that has them.
  tokensTrend(by: TokensTrendBy, format: 'json' | 'svg', logs: TokenLogs = {}): Invocation {
    const spec = command(['tokens', 'trend']);
    spec.args.push('--by', choice(by, TOKENS_TREND_BY), '--format', choice(format, ['json', 'svg']));
    logOptions(spec, logs);
    return spec.finish();
  },
  // T8 (CLI 1.3): where an agent's context went, for one task's windows or for all activity, with the same log
  // options as `tokens report`. Read-only: the CLI reads the logs and prints sizes, never content.
  tokensProfile(options: { task?: string; logs?: TokenLogs } = {}): Invocation {
    const spec = command(['tokens', 'profile']);
    if (options.task !== undefined) spec.args.push('--task', windowId(options.task));
    spec.args.push('--format', 'json');
    logOptions(spec, options.logs ?? {});
    return spec.finish();
  },
  // CLI 1.8.0+ (STW-102): the Hangar. `hangarPlan` only says what would happen; `hangarDo` and `hangarMute` write.
  hangar: () => jsonCommand(['hangar']),
  hangarManual: (id: string) => jsonCommand(['hangar', 'manual', moduleId(id)]),
  hangarPlan(verb: 'on' | 'off' | 'import', id: string): Invocation {
    const spec = command(['hangar', choice(verb, ['on', 'off', 'import'])]);
    spec.args.push(moduleId(id));
    return spec.finish();
  },
  // Exactly the plan that the person saw: the CLI refuses when it would now do something else.
  hangarDo(verb: 'on' | 'off' | 'import', id: string, plan: string): Invocation {
    if (!/^[0-9a-f]{32}$/.test(plan)) throw new Error('Invalid plan');
    const spec = command(['hangar', choice(verb, ['on', 'off', 'import'])]);
    spec.args.push(moduleId(id), '--plan', plan);
    return spec.finish(true);
  },
  hangarMute(id: string, undo = false): Invocation {
    const spec = command(['hangar', undo ? 'undo' : 'no']);
    spec.args.push(moduleId(id));
    return spec.finish(true);
  },
  researchList: () => jsonCommand(['research', 'list']),
  studyList: () => jsonCommand(['study', 'list']),
  recordPaths: () => jsonCommand(['research', 'map']),
  validationList: () => jsonCommand(['validation', 'list']),
  validationNew(draft: ValidationDraft): Invocation {
    const spec = command(['validation', 'new']);
    const { location } = draft;
    spec.args.push('--claim', argument(draft.claim),
      `--${choice(location.kind, ['claim-map', 'value', 'paper'])}`, argument(location.ref));
    if (location.kind === 'paper') spec.args.push('--section', argument(location.section));
    spec.args.push('--study', argument(draft.study), '--kind', choice(draft.kind, VALIDATION_KINDS), '--by', argument(draft.by));
    if (draft.kind === 'other' || draft.note !== undefined) spec.args.push('--note', argument(draft.note ?? ''));
    return spec.finish(true);
  },
  path: () => jsonCommand(['path']),
  reviewStatus: () => jsonCommand(['review', 'status']),
  reviewImpact(id: string): Invocation {
    const spec = command(['review', 'impact']);
    spec.args.push(reviewRoundId(id), '--format', 'json');
    return spec.finish();
  },
  reviewLetter(id: string): Invocation {
    const spec = command(['review', 'letter']);
    spec.args.push(reviewRoundId(id));
    return spec.finish();
  },
  // W01 (CLI 0.25 and later): each paper's spec, venue, build state, built PDF and readiness, and each talk's plan,
  // export and layout checks. Read-only: neither builds nor exports anything.
  paperStatus: () => jsonCommand(['paper', 'status']),
  talkStatus: () => jsonCommand(['talk', 'status']),
  authorizePendingJson(): Invocation {
    const spec = command(['authorize', 'pending']);
    spec.args.push('--all-projects', '--format', 'json');
    return spec.finish();
  },
  // CLI 1.4.0+: the link that carries one waiting request to the signing page. Read-only.
  authorizePhoneLink(nonce: string): Invocation {
    const spec = command(['authorize', 'phone', 'link']);
    spec.args.push(requestNonce(nonce));
    return spec.finish();
  },
  // CLI 1.8.0+: the same link with a way back, and then a wait of ten minutes at most until the page brings the
  // signature. It can store a signed tag, so it needs confirmation.
  authorizePhoneWait(nonce: string): Invocation {
    const spec = command(['authorize', 'phone', 'link']);
    spec.args.push(requestNonce(nonce), '--wait', '--minutes', '10');
    return spec.finish(true);
  },
  // CLI 1.4.0+: check a code from the signing page and store the signed tag. A write, so it needs confirmation; the
  // CLI refuses a code that no trusted passkey made for this request.
  authorizeReceive(code: string): Invocation {
    const spec = command(['authorize', 'receive']);
    const whole = signingCode(code);
    if (!whole) throw new Error('Invalid signing code');
    spec.args.push(whole);
    return spec.finish(true);
  },
  sprintStatus(id: string): Invocation {
    const spec = command(['sprint', 'status']);
    spec.args.push(sprintId(id), '--format', 'json');
    return spec.finish();
  },
  // The CLI reads the supplied logs and reports counts, task windows and their sources.
  tokensReport(logs: TokenLogs = {}): Invocation {
    const spec = command(['tokens', 'report']);
    spec.args.push('--format', 'json');
    logOptions(spec, logs);
    return spec.finish();
  },
  // P4: open or close a task window in `.steward/task-tokens.jsonl`; each is a write, so each needs confirmation.
  taskStart: (id: string): Invocation => {
    const spec = command(['task', 'start']);
    spec.args.push(windowId(id));
    return spec.finish(true);
  },
  taskDone: (id: string): Invocation => {
    const spec = command(['task', 'done']);
    spec.args.push(windowId(id));
    return spec.finish(true);
  },
  init(options: InitOptions = {}): Invocation {
    const spec = command(['init']);
    if (options.profile !== undefined) {
      spec.args.push('--profile', choice(options.profile, ['exploratory', 'confirmatory']));
    }
    for (const goal of options.goals ?? []) {
      spec.args.push('--for', choice(goal, ['agents', 'benchmark', 'licence', 'paper', 'reanalysis']));
    }
    if (options.agentsMd === true) spec.args.push('--agents-md');
    for (const directory of options.skills ?? []) {
      spec.args.push('--skills');
      spec.path(directory, 'projectDestination');
    }
    if (options.kits?.length) {
      spec.args.push('--kits', options.kits.map((kit) => choice(kit, SKILL_KITS)).join(','));
    }
    if (options.paper !== undefined) {
      spec.args.push('--paper');
      if (options.paper !== true) spec.args.push(name(options.paper));
    }
    if (options.talk !== undefined) spec.args.push('--talk', name(options.talk));
    if (options.project !== undefined) spec.args.push('--project', argument(options.project));
    if (options.templates?.length) {
      spec.args.push('--templates', options.templates.map((template) => choice(template, ['contract', 'prior-work'])).join(','));
    }
    if (options.configOverlay !== undefined) {
      spec.args.push('--config-overlay');
      spec.path(options.configOverlay, 'projectInput');
    }
    if (options.preview !== undefined) {
      spec.args.push('--dry-run');
      if (choice(options.preview, ['text', 'json']) === 'json') spec.args.push('--format', 'json');
    }
    return spec.finish(options.preview === undefined);
  },
});

const chartCommands = {
  'research-map': ['research', 'map', '--format', 'svg'],
  'research-schedule': ['timeline', '--events', '--format', 'svg'],
  'tokens-per-task': ['tokens', 'report', '--svg'],
  'tokens-trend': ['tokens', 'trend', '--format', 'svg'],
  'runs-compared': ['diff', 'runs', '--metric', 'memory', '--svg', '-'],
  'run-duration': ['diff', 'runs', '--metric', 'duration', '--svg', '-'],
} as const;

export function namedChart(id: string): Invocation | undefined {
  if (!Object.hasOwn(chartCommands, id)) return;
  return command(chartCommands[id as keyof typeof chartCommands]).finish();
}

// Only the stdout SVG forms are on the allow-list. The index cannot supply an executable, a file destination,
// a repository override, or extra flags.
export function chartInvocation(args: readonly string[]): Invocation | undefined {
  const match = Object.values(chartCommands).find((allowed) =>
    args.length === allowed.length && allowed.every((arg, index) => args[index] === arg));
  return match && command(match).finish();
}

// E02: a handoff's `show_argv` (steward.handoffs/0.1, CLI 1.0) runs only in its one known form,
// `steward session history --show COMMIT`, and only for the commit of the handoff it came with. Anything else (another
// command, an extra flag, a range, a repository override) is refused.
export function handoffShowInvocation(argv: readonly string[] | undefined, commit: string | null): Invocation | undefined {
  if (!argv || commit === null || argv.length !== 5) return undefined;
  const [program, ...args] = argv;
  if (program !== 'steward' || args[0] !== 'session' || args[1] !== 'history' || args[2] !== '--show') return undefined;
  if (args[3] !== commit || !/^[0-9a-f]{7,64}$/.test(commit)) return undefined;
  return commands.sessionHistoryShow(commit);
}

function jsonCommand(prefix: readonly string[], repo = true): Invocation {
  const spec = command(prefix, repo);
  spec.args.push('--format', 'json');
  return spec.finish();
}
