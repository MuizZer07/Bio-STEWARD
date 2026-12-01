import { TASK_BRIEF_AGENTS, type TaskBriefAgent } from '../cli/commands';

const DISPATCH_AGENTS = ['auto', 'codex', 'antigravity', 'muse'] as const;
export type DispatchAgent = typeof DISPATCH_AGENTS[number];
type Agent = TaskBriefAgent | DispatchAgent;

const LABELS: Record<Agent, string> = {
  generic: 'Generic', codex: 'Codex', gemini: 'Gemini / Antigravity', claude: 'Claude Code',
  auto: 'Auto', antigravity: 'Antigravity', muse: 'Muse Code (beta)',
};

function delegation(stdout?: string): unknown[] {
  if (!stdout) return [];
  try {
    const doc = JSON.parse(stdout);
    return doc?.schema === 'steward.agents_status/0.1' && doc.configured === true && Array.isArray(doc.workers)
      ? [...doc.workers, doc.master] : [];
  } catch {
    return [];
  }
}

export function taskAgentOptions(mode: 'brief' | 'dispatch', stdout?: string) {
  const choices: readonly Agent[] = mode === 'brief' ? TASK_BRIEF_AGENTS : DISPATCH_AGENTS;
  const preferred = delegation(stdout).map((agent) => {
    if (mode === 'brief' && agent === 'claude-code') return 'claude';
    if (mode === 'brief' && agent === 'antigravity') return 'gemini';
    return agent;
  }).find((agent): agent is Agent => choices.some((choice) => choice === agent));
  return [...new Set(preferred ? [preferred, ...choices] : choices)].map((agent) => ({
    agent, label: LABELS[agent],
    description: agent === preferred ? 'Project delegation' : agent === 'auto' ? 'Pick the first available agent automatically' : undefined,
  }));
}
