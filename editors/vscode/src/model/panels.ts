// Panel data sources and legacy command IDs.
export type PanelGroup = 'Now' | 'Quality' | 'Work' | 'Direction' | 'Publication' | 'Research' | 'Agents';

export interface Panel {
  readonly view: string;
  readonly group: PanelGroup;
  readonly name: string;
  readonly refresh: string;
  // One sentence on how the panel helps when developing with agents: the first words of its empty states and of
  // its `?` help (media/help/panels.md).
  readonly helps: string;
}

export const PANELS = Object.freeze({
  today: {
    view: 'bioSteward.today', group: 'Now', name: 'Today', refresh: 'bioSteward.today.refresh',
    helps: 'Today shows what waits for you and what your agents are on, so each session starts where the work is.',
  },
  approvals: {
    view: 'bioSteward.approvals', group: 'Now', name: 'Approvals', refresh: 'bioSteward.approvals.refresh',
    helps: 'Approvals lists what your agents prepared that only you can sign, with the exact text you approve.',
  },
  releaseReadiness: {
    view: 'bioSteward.releaseReadiness', group: 'Quality', name: 'Release Readiness',
    refresh: 'bioSteward.releaseReadiness.refresh',
    helps: 'Release Readiness shows what you and your agents still need to address before the next release.',
  },
  overview: {
    view: 'bioSteward.overview', group: 'Quality', name: 'Checks', refresh: 'bioSteward.overview.refresh',
    helps: 'Checks shows what passed and what needs attention.',
  },
  results: {
    view: 'bioSteward.results', group: 'Quality', name: 'Checks', refresh: 'bioSteward.results.refresh',
    helps: 'Checks lists findings you can open, explain, or hand to an agent.',
  },
  tasks: {
    view: 'bioSteward.tasks', group: 'Work', name: 'Work', refresh: 'bioSteward.tasks.refresh',
    helps: 'Work shows what is blocked, ready for review, or still open.',
  },
  sprint: {
    view: 'bioSteward.sprint', group: 'Work', name: 'Sprint', refresh: 'bioSteward.sprint.refresh',
    helps: 'Sprint shows what each agent of a running sprint is doing and which of its checks passed.',
  },
  tokens: {
    view: 'bioSteward.tokens', group: 'Work', name: 'Tokens', refresh: 'bioSteward.tokens.refresh',
    helps: 'Tokens shows what each agent task cost, counted from the agents\' own logs on this machine.',
  },
  plans: {
    view: 'bioSteward.plans', group: 'Direction', name: 'Plans', refresh: 'bioSteward.plans.refresh',
    helps: 'Plans shows the state, progress and drift of each plan, with a link to its source.',
  },
  drift: {
    view: 'bioSteward.drift', group: 'Direction', name: 'Milestones and Drift', refresh: 'bioSteward.drift.refresh',
    helps: 'Milestones and Drift shows whether the work your agents do keeps to the plan, the latest target first.',
  },
  decisions: {
    view: 'bioSteward.decisions', group: 'Direction', name: 'Decisions', refresh: 'bioSteward.decisions.refresh',
    helps: 'Decisions keeps the owner\'s decisions one click away, so you and your agents work from the same record.',
  },
  timeline: {
    view: 'bioSteward.timeline', group: 'Direction', name: 'Timeline', refresh: 'bioSteward.timeline.refresh',
    helps: 'Timeline puts everything your records date on one axis, newest first, so you and your agents see what happened when.',
  },
  validation: {
    view: 'bioSteward.validation', group: 'Direction', name: 'Validation', refresh: 'bioSteward.validation.refresh',
    helps: 'Validation shows how claims held up to independent checks, so you and your agents can see what still needs work.',
  },
  path: {
    view: 'bioSteward.path', group: 'Publication', name: 'Path', refresh: 'bioSteward.path.refresh',
    helps: 'Path shows which records and checks support each publication stage so you can direct your agents to the next step.',
  },
  papers: {
    view: 'bioSteward.papers', group: 'Publication', name: 'Papers & Talks', refresh: 'bioSteward.papers.refresh',
    helps: 'Papers & Talks shows what is ready to submit or present.',
  },
  reviews: {
    view: 'bioSteward.reviews', group: 'Publication', name: 'Review Rounds', refresh: 'bioSteward.reviews.refresh',
    helps: 'Review Rounds helps you and your agents track responses to reviewers and see what changed since submission.',
  },
  talks: {
    view: 'bioSteward.talks', group: 'Publication', name: 'Talks', refresh: 'bioSteward.talks.refresh',
    helps: 'Talks shows each talk\'s plan, its exported deck and its layout checks, so you know what is ready to present.',
  },
  researchMap: {
    view: 'bioSteward.researchMap', group: 'Research', name: 'Map', refresh: 'bioSteward.researchMap.refresh',
    helps: 'Map shows how questions, evidence and outputs connect, so you can point your agents to the records behind a claim.',
  },
  charts: {
    view: 'bioSteward.charts', group: 'Research', name: 'Charts', refresh: 'bioSteward.charts.refresh',
    helps: 'Charts opens the figures your project can draw, so you and your agents can review the same research records.',
  },
  researchRecords: {
    view: 'bioSteward.researchRecords', group: 'Research', name: 'Research Records', refresh: 'bioSteward.researchRecords.refresh',
    helps: 'Research Records shows recent research decisions and checks so you and your agents can find records that need attention.',
  },
  studies: {
    view: 'bioSteward.studies', group: 'Research', name: 'Studies', refresh: 'bioSteward.studies.refresh',
    helps: 'Studies shows whether each study’s recorded inputs still match.',
  },
  skills: {
    view: 'bioSteward.skills', group: 'Agents', name: 'Agent Skills', refresh: 'bioSteward.refreshSkills',
    helps: 'Agent Skills shows whether every agent in this project reads the same working rules.',
  },
  // B01 (RELEASE_v0.27.0_SPEC): the agent workspace's history.
  handoffs: {
    view: 'bioSteward.handoffs', group: 'Agents', name: 'Handoffs', refresh: 'bioSteward.handoffs.refresh',
    helps: 'Handoffs lists every session handoff your agents committed, newest first, with what changed since the one before.',
  },
  workerAvailability: {
    view: 'bioSteward.workerAvailability', group: 'Agents', name: 'Worker Availability', refresh: 'bioSteward.workerAvailability.refresh',
    helps: 'Worker Availability shows which workers are blocked by a blackout and which are active in this project.',
  },
  sprintHistory: {
    view: 'bioSteward.sprintHistory', group: 'Agents', name: 'Sprint History', refresh: 'bioSteward.sprintHistory.refresh',
    helps: 'Sprint History shows how each past sprint of your agents went: its task states, agents, outcome and time.',
  },
  tokenTrends: {
    view: 'bioSteward.tokenTrends', group: 'Agents', name: 'Token Trends', refresh: 'bioSteward.tokenTrends.refresh',
    helps: 'Token Trends shows how many tokens your agents used over time, and per task accepted after review, counted from their own logs.',
  },
} satisfies Record<string, Panel>);

export type PanelId = keyof typeof PANELS;

export const panelTitle = (panel: Panel) => panel.name;

// These reads need a paper or talk configured in the project.
export const PANEL_KIT_AREAS: Partial<Record<PanelId, 'paper' | 'talk'>> = {
  path: 'paper', papers: 'paper', reviews: 'paper', talks: 'talk',
};
