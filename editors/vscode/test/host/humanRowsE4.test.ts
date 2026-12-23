import { strict as assert } from 'node:assert';
import { mkdir, readFile, rename, rm, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import * as vscode from 'vscode';
import type { TestApi } from '../../src/extension';
import { parseReleaseReadiness } from '../../src/model/releaseReadiness';
import { parseResearchMap } from '../../src/model/researchMap';
import { skillsNodes, MAX_LISTED_SKILLS } from '../../src/model/skills';
import { NO_LOGS, tokensNodes, type TokensReport } from '../../src/model/tokens';
import type { ProjectState, ViewNode } from '../../src/model/views';
import { DETAILS_SCHEME } from '../../src/ui/preview';
import type { NodeTree } from '../../src/ui/tree';
import { waitForDetection } from './detection';

const profile = process.env.BIO_STEWARD_TEST_EXAMPLE;
const flatten = (nodes: readonly ViewNode[]): ViewNode[] => nodes.flatMap((node) => [node, ...flatten(node.children ?? [])]);

function find(tree: NodeTree, match: (node: ViewNode) => boolean): ViewNode {
  const row = flatten(tree.nodes).find(match);
  assert.ok(row, 'The expected row is in the tree.');
  return row;
}

// A refresh in the background replaces the rows, and the view then ignores a click on an old one. A person clicks the row
// on the screen, so a replaced row is clicked again under its id. An ignored click on a current row stays a failure.
async function click<T = vscode.Uri>(tree: NodeTree, node: ViewNode): Promise<T> {
  for (let row = node, attempt = 0; ; attempt++) {
    const command = tree.getTreeItem(row).command;
    assert.ok(command, row.label);
    const result = await vscode.commands.executeCommand<T>(command.command, ...command.arguments ?? []);
    if (result !== undefined || tree.has(row) || attempt === 5) return result;
    const { id } = row;
    row = find(tree, (current) => current.id === id);
  }
}

async function summary(uri: vscode.Uri): Promise<string> {
  assert.equal(uri?.scheme, DETAILS_SCHEME);
  return (await vscode.workspace.openTextDocument(uri)).getText();
}

function link(html: string | undefined, label: string): [string, ...unknown[]] {
  for (const match of (html ?? '').matchAll(/href="command:([\w.]+)\?([^"]+)">([^<]+)<\/a>/g)) {
    if (match[3] === label) return [match[1], ...JSON.parse(decodeURIComponent(match[2]))];
  }
  return assert.fail(`Expected an explicit ${label} link.`);
}

describe('Publication and Tools row destinations', function () {
  this.timeout(90_000);
  let api: TestApi;

  before(async function () {
    if (profile !== 'rows-publication' && profile !== 'rows-metering') this.skip();
    const activated = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
    assert.ok(activated);
    api = activated;
    await waitForDetection(api);
  });

  afterEach(async () => {
    api.setToolRowInteraction();
    await vscode.commands.executeCommand('workbench.action.closeAllEditors');
  });

  // Feed the upcoming action fields through the ordinary view and row dispatch.
  async function withState<T>(patch: Partial<ProjectState>, action: () => Promise<T>): Promise<T> {
    const project = api.project;
    Object.defineProperty(project, 'state', { configurable: true, value: { ...project.state, ...patch } });
    try {
      return await action();
    } finally {
      Reflect.deleteProperty(project, 'state');
    }
  }

  const source = (label: string) => vscode.commands.executeCommand<vscode.Uri>(...link(api.details.summaryHtml, label));

  describe('Papers & Talks', function () {
    before(async function () {
      if (profile !== 'rows-publication') this.skip();
      await vscode.commands.executeCommand('bioSteward.papers.refresh');
      await vscode.commands.executeCommand('bioSteward.talks.refresh');
    });

    const papers = () => api.publication.tree;
    const refresh = (panel: 'papers' | 'talks') => vscode.commands.executeCommand(`bioSteward.${panel}.refresh`);
    const byKind = (kind: ViewNode['kind']) => find(papers(), (row) => row.kind === kind);

    async function without(path: string, panel: 'papers' | 'talks', examine: () => Promise<void>) {
      const file = join(api.project.root, path);
      await rename(file, `${file}.held`);
      try {
        await refresh(panel);
        await examine();
      } finally {
        await rename(`${file}.held`, file);
        await refresh(panel);
      }
    }

    it('test_s3_u_12_opens_the_named_readme_and_offers_the_source_when_no_readme_exists', async () => {
      const root = api.project.root;
      const folder = 'fixture-publication-recovery';
      const guide = join(root, folder, 'README.md');
      const projectGuide = join(root, 'README.md');
      const held = await readFile(projectGuide).then(() => true, () => false);
      await mkdir(join(root, folder));
      try {
        if (held) await rename(projectGuide, projectGuide + '.held');
        for (const [kind, name, label, sourceLabel] of [
          ['talk-export', 'plan.toml', 'Open talk folder README', 'Open talk plan'],
          ['paper-build', 'spec.toml', 'Open paper folder README', 'Open paper spec'],
        ] as const) {
          const path = `${folder}/${name}`;
          await writeFile(join(root, path), 'title = "Review the draft"\n');
          const row: ViewNode = { id: kind, kind, label: 'Review the output', root, path, details: 'The output is missing.' };
          const open = async () => {
            const tree = kind === 'talk-export' ? api.talks.tree : api.papers.view.tree;
            tree.set([row], root);
            return summary(await click(papers(), row));
          };
          await writeFile(guide, '# Build the output\n');
          assert.match(await open(), new RegExp(label));
          assert.equal((await source(label)).fsPath, guide);
          await rm(guide);
          await writeFile(projectGuide, '# Project instructions\n');
          assert.match(await open(), /Open project README/);
          assert.equal((await source('Open project README')).fsPath, projectGuide);
          await rm(projectGuide);
          assert.match(await open(), /No README was found/);
          assert.equal((await source(sourceLabel)).fsPath, join(root, path));
        }
      } finally {
        await rm(join(root, folder), { recursive: true, force: true });
        await rm(projectGuide, { force: true });
        if (held) await rename(projectGuide + '.held', projectGuide);
        await refresh('papers');
        await refresh('talks');
      }
    });

    it('test_s111_e4_f22_shows_spec_and_venue_recovery', async () => {
      for (const name of ['Spec', 'Venue']) {
        const current = () => find(papers(), (row) => row.kind === 'paper-file' && row.label === name);
        assert.match(await summary(await click(papers(), current())), /is recorded/);
        await without(current().path!, 'papers', async () => {
          const text = await summary(await click(papers(), current()));
          assert.match(text, /could not be read/);
          assert.match(text, /Restore or correct/);
          assert.ok(text.includes(current().path!));
        });
      }
    });

    it('test_s111_e4_f23_shows_the_build_status_and_artifact_or_instructions', async () => {
      const available = byKind('paper-build');
      assert.match(await summary(await click(papers(), available)), /PDF .* is available/);
      assert.equal((await source('Open PDF')).fsPath, join(api.project.root, available.path!));
      await without(available.path!, 'papers', async () => {
        const text = await summary(await click(papers(), byKind('paper-build')));
        assert.match(text, /No PDF has been built/);
        assert.match(text, /Open (?:paper folder|project) README|No README was found/);
      });
    });

    it('test_s111_e4_f24_shows_readiness_and_the_selected_check_evidence', async () => {
      const parent = byKind('paper-readiness');
      assert.match(await summary(await click(papers(), parent)), /Readiness for/);
      const finding = parent.children!.find((row) => /fail|incomplete/i.test(row.description ?? '')) ?? parent.children![0];
      const text = await summary(await click(papers(), finding));
      assert.ok(text.includes(finding.label));
      assert.match(text, /Affected item/);
      assert.notEqual(text, await summary(await click(papers(), byKind('paper-readiness'))));
    });

    it('test_s111_e4_f25_highlights_the_missing_submission_item', async () => {
      await without(byKind('paper-build').path!, 'papers', async () => {
        const manifest = byKind('paper-manifest');
        assert.match(await summary(await click(papers(), manifest)), /submission files .* are missing/);
        const missing = manifest.children!.find(({ label }) => label.endsWith('.pdf'));
        assert.ok(missing);
        const text = await summary(await click(papers(), missing));
        assert.ok(text.includes(`${missing.label} is missing`));
        assert.match(text, /Build the PDF/);
      });
    });

    it('test_s111_e4_f26_shows_the_export_status_with_and_without_the_deck', async () => {
      const available = byKind('talk-export');
      assert.match(await summary(await click(papers(), available)), /export .* is available/);
      assert.equal((await source('Open export')).fsPath, join(api.project.root, available.path!));
      await without(available.path!, 'talks', async () => {
        assert.match(await summary(await click(papers(), byKind('talk-export'))), /has no export yet.*(?:Open (?:talk folder|project) README|No README was found)/s);
      });
    });

    it('test_s111_e4_f27_shows_layout_summary_and_a_focused_finding', async () => {
      const layout = byKind('talk-layout');
      assert.match(await summary(await click(papers(), layout)), /Layout checks for/);
      const [finding] = layout.children!;
      assert.match(await summary(await click(papers(), finding)), /Affected item/);
      assert.ok((await summary(await click(papers(), finding))).includes(finding.label));
    });

    const reviewPath = 'review-fixture/round.toml';
    const manifest = 'review-fixture/submitted.json';
    const commentPath = 'review-fixture/comment.toml';
    const invalidPath = 'review-fixture/invalid.toml';
    const round = {
      id: 'round-1', path: reviewPath, paper: 'main', title: 'First review', received: '2026-12-01', manifest,
      counts: { answered: 0, comments: 1 }, gate: { eligible: false, notes: ['The round has an unreadable comment.'] },
      comments: [{ id: 'R1.1', path: commentPath, reviewer: 'Reviewer 1', comment: 'Please explain the result.',
        disposition: null, reason: null, response: 'The response describes the comparison.', missing: ['disposition'] }],
      invalid: [{ path: invalidPath, error: 'An equals sign is missing.' }],
    };
    const roundState: Partial<ProjectState> = {
      reviews: { kind: 'ready', doc: { rounds: [round] } },
      reviewImpacts: new Map([[round.id, { kind: 'ready', doc: {
        round: round.id, paper: round.paper, manifest, numbers_from: 'manifest file', unexplained: 1, notes: [],
        changes: [
          { kind: 'file', ref: 'file:old.txt', path: 'old.txt', state: 'removed', before: 'Submitted copy', after: null, explained_by: [], unexplained: true },
          { kind: 'number', ref: 'value:total', path: null, state: 'changed', before: '8', after: '9', explained_by: ['R1.1'], unexplained: false },
        ],
        linked_but_unchanged: [{ comment: 'R1.1', change: 'value:mean' }],
      } }]]),
    };

    async function review(action: () => Promise<void>) {
      const root = api.project.root;
      await mkdir(join(root, 'review-fixture'), { recursive: true });
      const files = [[reviewPath, 'title = "First review"'], [commentPath, 'comment = "Please explain the result."'],
        [invalidPath, 'broken TOML'], [manifest, JSON.stringify({ schema: 'steward.submission_manifest/0.1', paper: 'main',
          files: [{ path: 'submitted-report.md', sha256: 'a'.repeat(64) }], not_present: ['output.pdf'] })]];
      for (const [path, contents] of files) await writeFile(join(root, path), contents);
      try {
        await withState(roundState, async () => {
          api.reviews.update(api.projects, true);
          await action();
        });
      } finally {
        await rm(join(root, 'review-fixture'), { recursive: true, force: true });
        api.reviews.update(api.projects, true);
      }
    }

    it('test_s111_e4_f28_opens_the_round_comment_response_and_parse_error', () => review(async () => {
      assert.match(await summary(await click(papers(), byKind('review-round'))), /2026-12-01/);
      for (const [label, text, path] of [
        ['Please explain the result.', 'The response describes the comparison.', commentPath],
        ['Invalid comment', 'An equals sign is missing.', invalidPath],
      ]) {
        const row = find(papers(), (row) => row.label === label);
        assert.ok((await summary(await click(papers(), row))).includes(text));
        assert.equal((await source('Open comment file')).fsPath, join(api.project.root, path));
      }
    }));

    it('test_s111_e4_f29a_renders_impact_changed_removed_and_unchanged', () => review(async () => {
      assert.match(await summary(await click(papers(), byKind('review-impact'))), /1 unexplained change/);
      for (const [label, evidence] of [
        ['file:old.txt', /removed.*Submitted copy/s],
        ['value:total', /Before .*8.*After .*9.*R1\.1/s],
        ['value:mean', /R1\.1.*has not changed/s],
      ] as const) {
        const row = find(papers(), (node) => node.label === label);
        assert.match(await summary(await click(papers(), row)), evidence);
      }
    }));

    it('test_s111_e4_f29b_shows_the_immutable_inventory_and_exact_source', () => review(async () => {
      const file = join(api.project.root, manifest);
      const before = await readFile(file, 'utf8');
      const row = find(papers(), (node) => node.label === 'Submitted manifest');
      const text = await summary(await click(papers(), row));
      assert.match(text, /Submitted file: submitted-report\.md/);
      assert.match(text, /Missing at submission: output\.pdf/);
      assert.doesNotMatch(text, /"sha256"|"schema"/);
      assert.equal((await source('Open submitted manifest file')).fsPath, file);
      assert.equal(await readFile(file, 'utf8'), before);
    }));

    it('test_s111_e4_g_f17_explains_why_the_letter_cannot_be_built', () => review(async () => {
      const before = api.project.recentRuns.length;
      const result = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.buildReviewLetter', byKind('review-round'));
      assert.match(await summary(result), /outstanding blockers.*needs disposition.*equals sign/s);
      assert.ok(api.project.recentRuns.slice(before).every(({ args }) => !args.startsWith('review letter')));
    }));

    it('test_s111_e4_f30_mounts_publication_stages_through_alias_and_refresh', async () => {
      await vscode.commands.executeCommand('bioSteward.path.focus');
      await vscode.commands.executeCommand('bioSteward.path.refresh');
      const stage = find(papers(), (node) => node.kind === 'path-stage' && node.label === 'Manuscript');
      assert.match(await summary(await click(papers(), stage)), /Manuscript/);
      const evidence = stage.children?.find((node) => node.kind === 'publication-detail');
      assert.ok(evidence);
      assert.ok((await summary(await click(papers(), evidence))).includes(evidence.label));
    });
  });

  describe('Tools', function () {
    before(function () {
      if (profile !== 'rows-publication') this.skip();
    });

    it('test_s111_e4_f31_names_milestones_and_retains_historical_facts', async () => {
      const tree = api.timeline.view.tree;
      const path = 'event-milestones.toml';
      await writeFile(join(api.project.root, path), '# Milestone source\n');
      const base = { project: null, day: true, end: null, internal: null, moved_from: null, moved_to: null,
        state: 'met', time: '2026-12-03T00:00:00Z', title: 'Legacy event title', path, line: 1, ref: null,
        milestone_id: 'review', milestone_title: 'Review the results', action: { kind: 'open_milestone', target: 'review' } };
      await withState({ events: { kind: 'ready', doc: { schema: 'steward.timeline_events/0.1', now: base.time, projects: [], notes: [],
        events: [
          { ...base, kind: 'milestone_outcome', id: 'milestone_outcome:review', decision: 'The reviewer accepted the result.' },
          { ...base, kind: 'milestone_moved', id: 'milestone_moved:review:abc', moved_from: '2026-12-01', moved_to: '2026-12-02' },
          { ...base, kind: 'milestone', id: 'milestone:review' },
        ],
      } } }, async () => {
        await api.timeline.view.update(api.projects, true);
        for (const [kind, match] of [
          ['milestone_outcome', /reviewer accepted the result/],
          ['milestone_moved', /2026-12-01 to 2026-12-02/],
          ['milestone', /due on 2026-12-03/],
        ] as const) {
          const node = find(tree, (row) => row.code === kind);
          assert.equal(node.label, base.milestone_title);
          assert.match(await summary(await click(tree, node)), match);
          assert.equal((await source('Open the milestone source')).fsPath, join(api.project.root, path));
        }
      });
    });

    it('test_s3_u_8_opens_later_milestone_progress_and_preserves_other_drift_destinations', async () => {
      const tree = api.timeline.view.milestonesTree;
      const row = { id: 'release', title: 'Release the report', due: '2026-12-03', internal: '2026-12-02',
        kind: 'deadline', days_left: 0, state: 'ready', open_work: 0, progress: {} };
      const timeline: ProjectState['timeline'] = { kind: 'ready', rows: [row, { ...row, id: 'review', title: 'Review the report' }],
        drift: { history: 'available', notes: [],
          date: [{ id: 'release', first_due: '2026-12-01', current_due: row.due, days: 2, moves: 1, recorded_move: false }],
          scope: [{ reason: 'missing_task', id: 'write-report', milestone: 'release', path: 'development/milestones.toml', line: 1 }],
          order: [{ earlier: 'review', later: 'release', started_tasks: ['publish-report'] }],
          changes: [{ kind: 'milestone', id: 'release', path: 'development/milestones.toml', commit: null, time: row.due,
            fields: ['due'], due: { before: '2026-12-01', after: row.due }, decision: null }],
        } };
      await withState({ timeline }, async () => {
        await api.timeline.view.update(api.projects, true);
        for (const [kind, match] of [
          ['date', /moved from 2026-12-01 to 2026-12-03/],
          ['scope', /write-report.*no file/s], ['order', /Review the report.*publish-report/s],
          ['changes', /deadline changed from 2026-12-01 to 2026-12-03/],
        ] as const) {
          const node = find(tree, (row) => row.id.includes(`/drift/${kind}/`));
          assert.match(node.label, /Release the report/);
          const text = await summary(await click(tree, node));
          assert.match(text, match);
          if (kind === 'order') {
            assert.equal(text.trimStart().split('\n')[0], row.title);
            assert.match(text, /There are 0 open items/);
            assert.match(text, /Edit milestone/);
          }
        }
      });
    });

    it('test_s111_e4_f34_opens_question_options_and_exact_recorded_lines', async () => {
      await vscode.commands.executeCommand('bioSteward.decisions.refresh');
      const path = 'decision-fixture.md';
      await writeFile(join(api.project.root, path), '# Decisions\nWhich plot?\n- Scatter plot\n- Line plot\n## 2026-12-02 Report\n## 2026-12-01 Dataset\n');
      const entry = { path, date: '2026-12-02', title: 'Report', heading: 'Report', line: 5, decision: 'Publish the report.',
        quotes: [], consequences: null, body: 'Publish the report.' };
      await withState({ decisionsDoc: { kind: 'ready', doc: { schema: 'steward.decisions/0.1',
        open_decisions: [{ path, line: 2, question: 'Which plot?', options: ['Scatter plot', 'Line plot'] }],
        entries: [entry, { ...entry, line: 6, title: 'Dataset', date: '2026-12-01', body: 'Use the baseline data.' }],
      } } }, async () => {
        const tree = api.decisions.view.tree;
        api.decisions.view.update(api.projects, true);
        for (const label of ['Which plot?', 'Line plot']) {
          const text = await summary(await click(tree, find(tree, (row) => row.label === label)));
          assert.match(text, /Which plot\?.*Scatter plot.*Line plot/s);
        }
        for (const [label, line, text] of [['Report', 5, 'Publish the report.'], ['Dataset', 6, 'Use the baseline data.']] as const) {
          const node = find(tree, (row) => row.kind === 'decisions-entry' && row.label.endsWith(label));
          assert.ok((await summary(await click(tree, node))).includes(text));
          assert.equal((await source('Open decision source')).fsPath, join(api.project.root, path));
          // A file watcher may redraw the tree meanwhile (rows resolve by identity): use the row on screen now.
          const current = find(tree, (row) => row.kind === 'decisions-entry' && row.label.endsWith(label));
          const opened = await vscode.commands.executeCommand<vscode.Uri>('bioSteward.row.openText', current);
          assert.equal(vscode.window.activeTextEditor?.document.uri.toString(), opened.toString());
          assert.equal(vscode.window.activeTextEditor?.selection.active.line, line - 1);
        }
      });
    });

    it('test_s111_e4_f35_shows_run_state_inputs_outputs_and_explicit_evidence', async () => {
      const raw = 'run-fixture.jsonl';
      const report = 'run-report.md';
      await writeFile(join(api.project.root, raw), '{"kind":"started"}\n');
      await writeFile(join(api.project.root, report), '# Run report\n');
      const doc = parseResearchMap(JSON.stringify({ schema: 'steward.research_map/0.1', edges: [], dangling: [],
        nodes: [{ id: 'run:example', kind: 'run', run_id: 'example', action: { kind: 'open_run', target: 'example' },
          title: 'Compare two results', path: raw, state: 'completed', marks: [], inputs: ['input.csv'],
          outputs: [{ path: report, state: 'recorded' }, { path: 'missing.txt', state: 'missing' }] }],
      }));
      assert.ok(doc);
      await withState({ researchMap: { kind: 'ready', doc } }, async () => {
        api.researchMap.update(api.projects, true);
        const tree = api.researchMap.mapTree;
        const text = await summary(await click(tree, find(tree, (row) => row.label === 'Compare two results')));
        assert.match(text, /completed.*input\.csv.*run-report\.md is recorded.*missing\.txt is missing/s);
        assert.equal((await source(`Open ${report}`)).fsPath, join(api.project.root, report));
        assert.equal((await source('Open the run ledger')).fsPath, join(api.project.root, raw));
      });
    });

    it('test_s111_e4_g_f21_retains_the_unavailable_chart_reason', async () => {
      await vscode.commands.executeCommand('bioSteward.charts.refresh');
      const tree = api.researchMap.chartsTree;
      const row = find(tree, (node) => node.kind === 'chart' && node.description === 'no runs yet');
      assert.match(await summary(await click(tree, row)), /no runs yet.*refresh Charts/s);
      assert.match(api.details.summaryHtml ?? '', /no runs yet/);
    });

    it('test_s111_e4_f36_runs_a_scoped_skills_check_on_primary_click', async () => {
      const tree = api.skills.tree;
      tree.set(skillsNodes({ ...api.project.state, full: undefined, partial: undefined }, []), api.project.root);
      await click(tree, find(tree, (row) => row.command === 'checkSkills'));
      assert.equal(api.project.state.partial?.scope, 'check skills');
      assert.ok(api.project.state.partial?.report.verdict.results.some(({ rule }) => rule === 'R-60'));
    });

    it('test_s111_e4_f37_opens_the_skills_picker_route_and_previews_the_plan', async () => {
      const tree = api.skills.tree;
      tree.set(skillsNodes(api.project.state, []), api.project.root);
      let chosen = false;
      api.setToolRowInteraction({ pickSkills: async (project) => {
        assert.equal(project, api.project);
        chosen = true;
        return { skills: ['fixture-skills'], kits: ['core'] };
      } });
      assert.equal(await click<boolean>(tree, find(tree, (row) => row.command === 'installSkills')), true);
      assert.ok(chosen);
      assert.match(api.skillsInstall.html ?? '', /fixture-skills/);
    });

    it('test_s3_u_16_opens_a_readable_skill_from_the_overflow_listing', async () => {
      const folder = '.agents/skills';
      const root = api.project.root;
      const folders = Array.from({ length: MAX_LISTED_SKILLS + 1 }, (_, i) => `sample-${String(i).padStart(3, '0')}`);
      for (const name of folders) await mkdir(join(root, folder, name), { recursive: true });
      try {
        await writeFile(join(root, folder, folders[0], 'SKILL.md'), '# Sample skill\n');
        const last = folders.at(-1)!;
        const overflowSkill = join(root, folder, last, 'SKILL.md');
        await writeFile(overflowSkill, '# Overflow skill\n');
        await api.skills.update(api.project);
        const tree = api.skills.tree;
        const named = find(tree, (row) => row.label === folders[0]);
        assert.equal((await click(tree, named)).fsPath, join(root, folder, folders[0], 'SKILL.md'));
        const overflow = find(tree, (row) => row.kind === 'skill' && row.label.startsWith('…'));
        assert.ok((await summary(await click(tree, overflow))).includes(last));
        assert.ok(api.details.summaryHtml?.includes(`<p>${folders[1]}</p>`));
        assert.equal((await source(last)).fsPath, overflowSkill);
      } finally {
        for (const name of folders) await rm(join(root, folder, name), { recursive: true, force: true });
      }
    });

    it('test_s111_e4_f41_shows_log_from_the_token_failure_row', async () => {
      const { project } = api;
      const tree = api.tokens.view.tree;
      const calls: unknown[][] = [];
      api.setToolRowInteraction({ command: async (...args) => { calls.push(args); } });
      tree.set(tokensNodes([{ root: project.root, name: project.name, logs: NO_LOGS, tokens: { kind: 'failed' } }]));
      const row = find(tree, (row) => row.command === 'showLog');
      assert.ok(row.description?.length);
      await click(tree, row);
      assert.deepEqual(calls, [['bioSteward.showLog']]);
    });

    function readiness(withScript: boolean) {
      const doc = parseReleaseReadiness(JSON.stringify({ schema: 'steward.release_readiness/0.1', project: 'Example',
        version: '1.1.0', tag: 'v1.1.0', previous: null, state: 'not ready', items: [
          { id: 'versions', title: 'Versions', state: 'fail', detail: 'Versions differ', fix: null,
            version_values: [{ path: 'version.json', current: '1.0.0', expected: '1.1.0' }],
            action: { kind: 'open_file', target: 'version.json' } },
          { id: 'gate', title: 'Project checks', state: 'fail', detail: 'A check failed', fix: null,
            action: { kind: 'run_check', target: 'default' } },
          { id: 'schemas', title: 'Schemas', state: withScript ? 'fail' : 'not applicable', detail: 'Schema check result', fix: null,
            schema_check: { current: withScript ? 'Schema check found differences' : 'Schema check tool unavailable',
              expected: 'Generated schemas are current', exit_code: withScript ? 1 : null,
              outdated_files: withScript ? ['generated/report.schema.json'] : [] },
            ...(withScript ? { action: { kind: 'open_file', target: 'fixture-tools/check.py' } } : {}) },
        ],
      }));
      assert.ok(doc);
      return { kind: 'ready' as const, doc };
    }

    it('test_s111_e4_f45_renders_version_values_and_schema_results_even_without_a_script', async () => {
      const root = api.project.root;
      const script = join(root, 'fixture-tools/check.py');
      await mkdir(dirname(script), { recursive: true });
      await writeFile(script, '# Check the generated schema.\n');
      const view = api.releaseReadiness;
      await withState({ releaseReadiness: readiness(true) }, async () => {
        view.update(api.projects, true);
        view.show();
        assert.match(view.html ?? '', /version\.json records version 1\.0\.0.*expected version is 1\.1\.0/s);
        assert.match(view.html ?? '', /Schema check found differences.*code 1.*generated\/report\.schema\.json/s);
        assert.equal((await vscode.commands.executeCommand<vscode.Uri>(...link(view.html, 'Open schema check script'))).fsPath, script);
      });
      await withState({ releaseReadiness: readiness(false) }, async () => {
        view.update(api.projects, true);
        assert.match(view.html ?? '', /Schema check tool unavailable/);
        assert.doesNotMatch(view.html ?? '', /Open schema check script/);
      });
    });

    it('test_s3_u_18_rejects_stale_links_and_names_the_next_step_in_both_states', async () => {
      const view = api.releaseReadiness;
      const panel = view.show();
      const stale = await withState({ releaseReadiness: readiness(true) }, async () => {
        view.update(api.projects, true);
        return ['Open version source', 'Run check'].map((label) => ({ label, args: link(view.html, label) }));
      });
      await withState({ releaseReadiness: readiness(false) }, async () => {
        view.update(api.projects, true);
        for (const { label, args } of stale) {
          assert.equal(await vscode.commands.executeCommand(...args), undefined);
          assert.match(view.html ?? '', /The checklist changed\. Review the current item below and use its link\./);
          assert.notDeepEqual(link(view.html, label), args);
        }
      });
      panel.dispose();
      const showInformationMessage = vscode.window.showInformationMessage;
      const messages: string[] = [];
      Object.assign(vscode.window, { async showInformationMessage(message: string) { messages.push(message); } });
      try {
        assert.equal(await vscode.commands.executeCommand(...stale[0].args), undefined);
        assert.deepEqual(messages, ['Open Release Readiness and review the current item.']);
      } finally {
        Object.assign(vscode.window, { showInformationMessage });
      }
    });
  });

  describe('Sprint and token records', function () {
    before(function () {
      if (profile !== 'rows-metering') this.skip();
    });

    it('test_s111_e4_f32_opens_sprint_and_task_events_with_their_recorded_times', async () => {
      await vscode.commands.executeCommand('bioSteward.timeline.refresh');
      const tree = api.timeline.view.tree;
      for (const task of [true, false]) {
        const row = find(tree, (node) => node.kind === 'timeline-event' && !!node.sprintTarget && !!node.sprintTarget.task === task);
        const text = await summary(await click(tree, row));
        assert.ok(text.includes(row.label));
        assert.ok(text.includes(row.description!.split(' · ')[0]));
      }
      const task = find(tree, (node) => node.kind === 'timeline-event' && !!node.sprintTarget?.task);
      const plan = join(api.project.root, 'development', 'sprints', `${task.sprintTarget!.sprint}.toml`);
      await rename(plan, `${plan}.held`);
      try {
        assert.match(await summary(await click(tree, task)), /could not be read|activity record/i);
      } finally {
        await rename(`${plan}.held`, plan);
      }
    });

    const emptyReport: TokensReport = { tasks: [], sources: {}, issues: [], currency: null };
    it('test_s111_e4_f40_primary_click_uses_filtered_token_settings_or_starts_a_window', async () => {
      const { project } = api;
      const tree = api.tokens.view.tree;
      const calls: unknown[][] = [];
      api.setToolRowInteraction({ command: async (...args) => { calls.push(args); } });
      const input = { root: project.root, name: project.name, tokens: { kind: 'ready' as const, report: emptyReport }, logs: NO_LOGS };
      tree.set(tokensNodes([input]));
      await click(tree, find(tree, (row) => row.kind === 'tokens-setup'));
      await click(tree, find(tree, (row) => row.command === 'openTokenSettings' && row.code === 'claude'));
      await click(tree, find(tree, (row) => row.kind === 'tokens-empty'));
      tree.set(tokensNodes([{ ...input, logs: { ...NO_LOGS, files: { ...NO_LOGS.files, claude: ['agent-log.jsonl'] } } }]));
      await click(tree, find(tree, (row) => row.command === 'startTokenWindow'));
      assert.deepEqual(calls, [
        ['workbench.action.openSettings', 'bioSteward.tokens'], ['workbench.action.openSettings', '@id:bioSteward.tokens.claudeLogs'],
        ['workbench.action.openSettings', 'bioSteward.tokens'], ['bioSteward.tokens.startWindow', project.root],
      ]);
    });

    it('test_s111_e4_f42_uses_board_and_sprint_titles_in_the_window_and_model_split', async () => {
      const project = api.project;
      const board = await project.refreshTasks();
      assert.ok(board?.kind === 'ready');
      const boardTask = board.doc.tasks.find(({ id }) => board.doc.tasks.filter((t) => t.id === id).length === 1);
      assert.ok(boardTask);
      const taskFile = join(project.root, boardTask.path);
      const original = await readFile(taskFile, 'utf8');
      const title = 'Review the metered comparison';
      await writeFile(taskFile, original.replace(/^# .+/m, `# ${title}`));
      const accept = async () => true;
      try {
        const result = await api.tokens.window('start', project.root, boardTask.id, accept);
        assert.equal(result?.kind === 'completed' && result.exitCode, 0);
        const tree = api.tokens.view.tree;
        const row = find(tree, (node) => node.kind === 'tokens-task' && node.code === boardTask.id);
        assert.equal(row.label, title);
        assert.ok(row.description?.includes(boardTask.id));
        assert.match(await summary(await click(tree, row)), /Review the metered comparison/);
        assert.equal((await source('Open associated task')).fsPath, taskFile);
        for (const [taskId, expectedTitle] of [
          ['T08', 'Agent Skills, copy for agent, scoped check'],
          ['T01', 'Scaffold the extension (layout, manifest, toolchain, CLI install script)'],
        ] as const) {
          const id = `sprint 2026-11-27-vscode-0.1 ${taskId}`;
          const sprint = find(tree, (node) => node.kind === 'tokens-task' && node.code === id);
          assert.equal(sprint.label, expectedTitle);
          assert.ok(sprint.description?.includes(id));
          const text = await summary(await click(tree, sprint));
          assert.ok(text.includes(expectedTitle) && text.includes(id));
          const task = await summary(await source('Open associated task'));
          assert.equal(task.trimStart().split('\n')[0], expectedTitle);
        }
      } finally {
        await api.tokens.window('done', project.root, boardTask.id, accept);
        await writeFile(taskFile, original);
      }
    });

    it('test_s3_u_17_shows_unmatched_window_starts_and_opens_the_recorded_details', async () => {
      const project = api.project;
      const board = await project.refreshTasks();
      assert.ok(board?.kind === 'ready');
      const boardTask = board.doc.tasks.find((task) => !task.archived && !task.closed);
      assert.ok(boardTask);
      const duplicate = join(project.root, dirname(boardTask.path), 'fixture-duplicate-task.md');
      await writeFile(duplicate, await readFile(join(project.root, boardTask.path)));
      const ids = [boardTask.id, 'fixture-unmatched-window'];
      const started: string[] = [];
      const accept = async () => true;
      try {
        const ambiguous = await project.refreshTasks();
        assert.ok(ambiguous?.kind === 'ready' && ambiguous.doc.tasks.filter(({ id }) => id === boardTask.id).length > 1);
        for (const id of ids) {
          const result = await api.tokens.window('start', project.root, id, accept);
          assert.equal(result?.kind === 'completed' && result.exitCode, 0);
          started.push(id);
        }
        const tree = api.tokens.view.tree;
        for (const id of ids) {
          const row = find(tree, (node) => node.kind === 'tokens-task' && node.code === id);
          const report = project.state.tokens;
          assert.ok(report?.kind === 'ready');
          const start = report.report.tasks.find(({ task }) => task === id)?.windows?.at(-1)?.start;
          assert.ok(start);
          assert.equal(row.label, `Task window started ${new Date(start).toLocaleString()}`);
          assert.ok((await summary(await click(tree, row))).includes(id));
          assert.doesNotMatch(api.details.summaryHtml ?? '', /Open associated task/);
        }
        await vscode.commands.executeCommand('bioSteward.tokenTrends.refresh');
        for (const id of ids) {
          const row = find(api.tokens.view.trendsTree, (node) => node.kind === 'agents-item'
            && node.description?.split(' · ')[0] === id);
          assert.equal(row.label, 'Task window');
        }
      } finally {
        for (const id of started) await api.tokens.window('done', project.root, id, accept);
        await rm(duplicate, { force: true });
        await project.refreshTasks();
      }
    });
  });
});
