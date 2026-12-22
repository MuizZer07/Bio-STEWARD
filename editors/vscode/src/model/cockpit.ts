import { posix } from 'node:path';
import { upgradeRequiredNode, gateResult, STATUS_LOOK, type ProjectState, type ViewNode } from './views';
import { resultCode } from './findings';
import type { GateRef, ResultItem } from './report';

export const TOOLS = {
  plans: 'Plans',
  timeline: 'Timeline',
  decisions: 'Decisions',
  validation: 'Validation',
  researchMap: 'Map',
  charts: 'Charts',
  researchRecords: 'Research Records',
  studies: 'Studies',
  skills: 'Agent Skills',
  handoffs: 'Handoffs',
  workerAvailability: 'Worker Availability',
  tokens: 'Tokens',
} as const;

export type Tool = keyof typeof TOOLS;

export const MERGED_VIEWS = {
  drift: 'timeline', sprintHistory: 'tasks', tokenTrends: 'tokens',
} as const;

export const legacyFocusCommands = Object.entries(MERGED_VIEWS).flatMap(([old, destination]) =>
  [`bioSteward.${old}.focus`, `bioSteward.tool.${old}.focus`].map((id) => ({ id, destination })));

export const toolView = (tool: Tool) => `bioSteward.tool.${tool}`;
export const toolContext = (tool: Tool) => `bioSteward.toolOpen.${tool}`;
export const toolCommand = (tool: Tool) => `bioSteward.${tool}.focus`;

export function hasActionableApprovals(state: ProjectState['approvals']): boolean {
  return state?.kind === 'ready' && state.doc.items.some((item) =>
    item.state === 'waiting' || item.state === 'unverified');
}

export function verdict(state: ProjectState, selectedGate = 'default'): { words: string; icon: string; tone?: 'error' | 'warning' } {
  if (!state.trusted) return { words: 'check unavailable', icon: 'lock' };
  if (state.cli.kind === 'missing' || state.cli.kind === 'invalid-setting') return { words: 'command-line tool not found', icon: 'warning' };
  if (state.cli.kind === 'too-old' || state.cli.kind === 'failed') return { words: 'check unavailable', icon: 'warning' };
  if (state.run === 'running') return { words: 'checking…', icon: 'sync~spin' };
  if (!state.full) return { words: 'no check yet', icon: 'circle-outline' };
  if (state.full.freshness !== 'fresh') return { words: 'run a new check', icon: 'history', tone: 'warning' };
  const { gates, summary: { counts: { FAIL, INCOMPLETE, UNKNOWN } } } = state.full.report.verdict;
  const gate = gates.find(({ name, evaluated }) => evaluated && name === selectedGate);
  const problems = gate ? gate.blocking.length : FAIL + INCOMPLETE + UNKNOWN;
  if (!problems) return { words: 'all checks pass', icon: 'pass' };
  const failed = gate ? gate.blocking.some(({ status }) => status === 'FAIL') : FAIL > 0;
  return { words: problems === 1 ? '1 problem' : `${problems} problems`, icon: failed ? 'error' : 'warning',
    tone: failed ? 'error' : 'warning' };
}

export function checkAge(state: ProjectState, now = Date.now()): string | undefined {
  const time = Date.parse(state.full?.report.envelope.created ?? '');
  if (!Number.isFinite(time)) return undefined;
  const minutes = Math.max(0, Math.floor((now - time) / 60_000));
  if (minutes < 1) return 'Checked just now.';
  const [amount, unit] = minutes < 60 ? [minutes, 'minute']
    : minutes < 1440 ? [Math.floor(minutes / 60), 'hour'] : [Math.floor(minutes / 1440), 'day'];
  return `Checked ${amount} ${unit}${amount === 1 ? '' : 's'} ago.`;
}

export const findingText = {
  FAIL: 'Failed', INCOMPLETE: 'Needs more information', UNKNOWN: 'Could not be checked',
  PASS: 'Passed', NOT_APPLICABLE: 'Does not apply',
};

export function checksNodes(state: ProjectState, root: string, selectedGate: string, now = Date.now()): ViewNode[] {
  if (!state.trusted) return [];
  if (state.cli.kind === 'too-old') return [upgradeRequiredNode(root, state.cli.minimum)];
  const outcome = verdict(state, selectedGate);
  const loaded = state.full;
  const report = loaded?.report;
  const gate = report?.verdict.gates.find((entry) => entry.evaluated && entry.name === selectedGate);
  const blockers = gate?.blocking ?? [];
  const counts = report?.verdict.summary.counts;
  const passed = gate
    ? gate.pass_count ?? (gate.not_applicable_count === undefined ? undefined : gate.evaluated_count - gate.not_applicable_count)
    : counts?.PASS;
  const allPass = outcome.words === 'all checks pass';
  const label = allPass && passed !== undefined
    ? `All ${passed} checks that apply pass`
    : blockers.length && /^\d+ problems?$/.test(outcome.words)
      ? blockers.length === 1 ? '1 problem blocks this project' : `${blockers.length} problems block this project`
      : outcome.words[0].toUpperCase() + outcome.words.slice(1);
  const heading: ViewNode = {
    id: 'checks/verdict', kind: 'verdict', root, label,
    description: [gate && loaded?.freshness === "fresh" ? (gate.eligible ? "GO" : "NO-GO") : undefined, checkAge(state, now)?.replace(/^Checked/, 'checked').replace(/\.$/, '')].filter(Boolean).join(" · ") || undefined,
    tooltip: `${gate && loaded?.freshness === "fresh" ? (gate.eligible ? "GO" : "NO-GO") + " · " : ""}A PASS means declared checks held. Scientific validity and correctness of research remain to be established.`,
    icon: { codicon: outcome.icon, tone: outcome.tone === 'error' ? 'failed' : outcome.tone },
    command: outcome.words === 'command-line tool not found' ? 'installCli'
      : state.cli.kind === 'ready' && state.run !== 'running' ? 'runCheck' : undefined,
  };
  const finding = (result: ResultItem | undefined, id: string, ref: GateRef, gateName?: string, index?: number): ViewNode => {
    const key = `checks/${id}`;
    const name = result?.name.replace(/[._]+/g, ' ') || 'Required check';
    const label = name.charAt(0).toUpperCase() + name.slice(1);
    const reference = { ...ref, index };
    const locations = (result?.details ?? []).flatMap((detail, i): ViewNode[] => {
      if (typeof detail.path !== 'string') return [];
      const line = typeof detail.line === 'number' && Number.isSafeInteger(detail.line) && detail.line > 0 ? detail.line : undefined;
      return [{
        id: `${key}/detail/${i}`, kind: 'detail', root, label: posix.basename(detail.path.replaceAll('\\', '/')) || 'Open the affected file',
        description: line ? `${detail.path}:${line}` : detail.path, ref: reference, gate: gateName,
        tooltip: typeof detail.message === 'string' ? detail.message : undefined,
        code: resultCode(ref.rule, detail.code), anchor: { path: detail.path, line },
      }];
    });
    return {
      id: key, kind: 'result', root, label,
      description: findingText[ref.status], tooltip: result?.reason,
      icon: { codicon: STATUS_LOOK[ref.status].codicon, tone: STATUS_LOOK[ref.status].tone },
      ref: reference, gate: gateName, children: locations.length > 1 ? locations : undefined,
      anchor: result ? undefined : { path: ref.subject },
    };
  };
  const matches = (result: ResultItem) => blockers.some(({ rule, subject, status }) =>
    rule === result.rule && subject === result.subject && status === result.status);
  const rank = ['FAIL', 'INCOMPLETE', 'UNKNOWN'];
  const blockingRows = report ? blockers
    .map((ref, i) => finding(gateResult(report, gate?.name, ref), `blocker/${i}`, ref, gate?.name))
    .sort((a, b) => rank.indexOf(a.ref!.status) - rank.indexOf(b.ref!.status)) : [];
  const other: ViewNode[] = [];
  const passedRows: ViewNode[] = [];
  const results = report?.verdict.results ?? [];
  results.forEach((result, index) => {
    if (result.status === 'NOT_APPLICABLE' || matches(result)) return;
    const row = finding(result, `result/${index}`, { rule: result.rule, subject: result.subject, status: result.status }, undefined, index);
    (result.status === 'PASS' ? passedRows : other).push(row);
  });
  const group = (id: string, title: string, children: ViewNode[]): ViewNode[] =>
    children.length ? [{ id: `checks/${id}`, label: title, kind: 'shell-section', children }] : [];
  return [heading, ...targetedSection(state.partial, finding), ...distinguish(blockingRows),
    ...group('other', 'Other findings', distinguish(other)), ...group('passed', 'Passed checks', distinguish(passedRows))];
}

// One rule can report on several files: rows that would read the same name their subject, so two "Data contracts"
// rows (one failed, one passed) can be told apart.
function distinguish(rows: ViewNode[]): ViewNode[] {
  const seen = new Map<string, number>();
  for (const { label } of rows) seen.set(label, (seen.get(label) ?? 0) + 1);
  return rows.map((row) => (seen.get(row.label) ?? 0) > 1 && row.ref?.subject
    ? { ...row, description: [row.description, row.ref.subject].filter(Boolean).join(' · ') } : row);
}

// The latest targeted check (`check AREA`, `check --rule`), shown beside the full verdict and never as one: without it
// a re-check of one rule looked as if it did nothing while the old failure stayed (round 7, Q7). A targeted run marks
// the full report stale and the next full check clears it, so whenever it is present it is the newer result.
function targetedSection(
  partial: ProjectState['partial'],
  finding: (result: ResultItem, id: string, ref: GateRef, gateName?: string, index?: number) => ViewNode,
): ViewNode[] {
  if (!partial) return [];
  const rank = ['FAIL', 'INCOMPLETE', 'UNKNOWN', 'PASS'];
  const mark = (node: ViewNode): ViewNode => ({ ...node, fromPartial: true, children: node.children?.map(mark) });
  const rows = partial.report.verdict.results
    .map((result, index) => ({ result, index }))
    .filter(({ result }) => result.status !== 'NOT_APPLICABLE')
    .sort((a, b) => rank.indexOf(a.result.status) - rank.indexOf(b.result.status))
    .map(({ result, index }) => mark(finding(result, `targeted/result/${index}`,
      { rule: result.rule, subject: result.subject, status: result.status }, undefined, index)));
  const open = rows.filter((row) => row.ref!.status !== 'PASS').length;
  // In words, not the command line (UX-00): "data only", "one rule"; the exact command is in the tooltip.
  const rule = /^check --rule (\S+)$/.exec(partial.scope ?? '');
  const areas = /^check (.+)$/.exec(partial.scope ?? '');
  const what = rule ? 'one rule' : areas ? `${areas[1].split(' ').join(', ')} only` : 'part of the project';
  return [{
    id: 'checks/targeted', kind: 'shell-section', label: 'Latest targeted check',
    description: [what, rows.length ? open ? `${open} not passing` : 'all passed' : 'nothing applied'].join(' · '),
    tooltip: ['A check of some rules or areas only. It never changes the verdict above; run a full check to update that.',
      ...(partial.scope ? [`Ran: steward ${partial.scope}`] : [])].join('\n'),
    children: distinguish(rows),
  }];
}
