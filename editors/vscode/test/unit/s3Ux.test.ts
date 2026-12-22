import { strict as assert } from 'node:assert';
import { mkdir, mkdtemp, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { approvalSummary } from '../../src/model/approvals';
import { driftNodes } from '../../src/model/drift';
import type { PendingItem } from '../../src/model/full';
import { decisionSourceLabel, handoffDecisionSummary } from '../../src/model/inbox';
import { publicationRecovery } from '../../src/model/publication';
import { staleChecklistMessage } from '../../src/model/releaseReadiness';
import { whereAmIText, type WhereAmIInput } from '../../src/model/today';
import { NO_LOGS, tokensNodes, type TokenTask } from '../../src/model/tokens';
import { skillFile, skillNames } from '../../src/skillFolders';
import { openRecordedRunLog } from '../../src/sprints';

describe('S3-U extension UX', () => {
  it('test_s3_u_22_links_only_the_machine_backed_handoff_explanation', () => {
    const input: WhereAmIInput = { root: '/project', name: 'Project', trusted: true, gate: 'default', now: new Date(),
      handoff: { kind: 'machine' } };
    const url = 'vscode://example.extension/handoff/key';
    const options = { handoffLink: () => url };
    const page = whereAmIText(input, options);
    assert.ok(page.includes(`[Open saved handoff](${url})`));
    assert.doesNotMatch(page, /Open raw file/);
    assert.doesNotMatch(whereAmIText(input, { ...options, brief: true }), /Open saved handoff/);
    assert.doesNotMatch(whereAmIText({ ...input, handoff: { kind: 'unreadable', reason: 'the file is too large' } },
      options), /Open saved handoff/);
  });

  it('test_s3_u_18_names_a_next_step_in_each_checklist_state', () => {
    assert.equal(staleChecklistMessage.panel, 'The checklist changed. Review the current item below and use its link.');
    assert.equal(staleChecklistMessage.closed, 'Open Release Readiness and review the current item.');
  });

  it('test_s3_u_17_labels_windows_by_the_latest_valid_local_start_and_keeps_the_id', () => {
    const starts = ['2026-12-03T05:30:00Z', '2026-12-03T08:30:00Z', 'unavailable'];
    const task: TokenTask = { task: 'sample-window', tokens: null, cost: null, status: 'unavailable', issues: [],
      models: [], agents: [], files_read: [],
      windows: starts.map((start) => ({ source: 'run', ledger: null, start, end: null })) };
    const row = (entry: TokenTask, title?: string) => tokensNodes([{ root: '/project', name: 'Project', logs: NO_LOGS,
      tokens: { kind: 'ready', report: { tasks: [entry], sources: {}, issues: [], currency: null } },
      ...(title ? { names: new Map([[entry.task, { title }]]) } : {}),
    }]).find((n) => n.kind === 'tokens-task')!;
    const unmatched = row(task);
    assert.equal(unmatched.label, `Task window started ${new Date(starts[1]).toLocaleString()}`);
    assert.ok(unmatched.details?.includes(task.task));
    const fallback = row({ ...task, windows: undefined });
    assert.equal(fallback.label, 'Task window');
    assert.ok(fallback.description?.includes(task.task));
    assert.equal(row(task, 'Review the draft').label, 'Review the draft');
    assert.equal(row({ ...task, task: 'all activity', windows: [] }).label, 'all activity');
  });

  it('test_s3_u_16_keeps_folder_names_and_only_selects_readable_in_project_skill_files', async () => {
    const root = await mkdtemp(join(tmpdir(), 'steward-skills-'));
    try {
      for (const name of ['plain', 'linked', 'missing']) await mkdir(join(root, 'skills', name), { recursive: true });
      await writeFile(join(root, 'skills/plain/SKILL.md'), '# Sample skill\n');
      await symlink('../plain/SKILL.md', join(root, 'skills/linked/SKILL.md'));
      assert.deepEqual(await skillNames(join(root, 'skills')), ['linked', 'missing', 'plain']);
      assert.equal(await skillFile(root, 'skills', 'plain'), 'skills/plain/SKILL.md');
      assert.equal(await skillFile(root, 'skills', 'linked'), undefined);
      assert.equal(await skillFile(root, 'skills', 'missing'), undefined);
    } finally {
      await rm(root, { recursive: true, force: true });
    }
  });

  it('test_s3_u_12_names_folder_and_project_readmes_and_falls_back_to_the_source', async () => {
    const found = (...paths: string[]) => async (path: string) => paths.includes(path);
    assert.deepEqual((await publicationRecovery('paper', 'paper/spec.toml', found('README.md', 'paper/README.md'))).readme,
      { path: 'paper/README.md', label: 'Open paper folder README' });
    assert.deepEqual((await publicationRecovery('talk', 'talk/plan.toml', found('talk/README.md'))).readme,
      { path: 'talk/README.md', label: 'Open talk folder README' });
    assert.deepEqual((await publicationRecovery('talk', 'talk/plan.toml', found('README.md'))).readme,
      { path: 'README.md', label: 'Open project README' });
    const recovery = await publicationRecovery('paper', 'paper/spec.toml', found('paper/spec.toml'));
    assert.equal(recovery.readme, undefined);
    assert.equal(recovery.source, 'Open paper spec');
    assert.match(recovery.next ?? '', /No README was found.*paper spec/);
  });

  it('test_s3_u_9_keeps_a_unique_owner_and_uses_the_handoff_for_ambiguous_options', () => {
    const path = 'development/HANDOFF.md';
    const option = 'Review the short draft.';
    const entry = { path, question: option };
    const owner = { path, question: 'Which draft should we review?', options: [option], line: 8 };
    assert.deepEqual(handoffDecisionSummary(entry, [owner, { ...owner, path: 'OTHER.md' }]),
      { title: owner.question, lines: [option], line: 8 });
    for (const questions of [[], [owner, { ...owner, question: 'What comes next?' }]]) {
      assert.deepEqual(handoffDecisionSummary(entry, questions),
        { title: 'Open the handoff to review this decision', lines: [], line: undefined });
    }
    assert.equal(handoffDecisionSummary({ ...entry, line: 4 }, []).line, 4);
    assert.equal(handoffDecisionSummary({ ...entry, options: [], line: 4 }, []).title, option);
  });

  it('test_v130_h7_sprint_decision_row_opens_its_record', () => {
    const source = '.steward/sprints/night-1/decisions.jsonl';
    assert.equal(decisionSourceLabel(source), 'Open the decision record');
    assert.equal(decisionSourceLabel('development/HANDOFF.md'), 'Open the handoff');
    assert.equal(decisionSourceLabel('.steward/sprints/../decisions.jsonl'), 'Open the handoff');
    const options = ['[critical blocking] T2 failed -> steward sprint go night-1 T2 --retry'];
    const entry = { path: source, question: '1 decision waits in sprint night-1', options, line: 1 };
    assert.deepEqual(handoffDecisionSummary(entry, []), { title: entry.question, lines: options, line: 1 });
  });

  it('test_s3_u_8_marks_only_order_drift_as_milestone_progress_and_names_the_earlier_milestone', () => {
    const groups = driftNodes([{ root: '/project', name: 'Project', timeline: { kind: 'ready', rows: [], drift: {
      history: 'available', notes: [], date: [{ id: 'later', first_due: null, current_due: '2026-12-04', days: null,
        moves: 0, recorded_move: false }], scope: [], order: [{ earlier: 'earlier', later: 'later', started_tasks: [] }],
      changes: [],
    } } }]);
    const rows = groups.flatMap(({ children }) => children ?? []).flatMap(({ children }) => children ?? []);
    assert.equal(rows[1].nextItemId, 'later');
    assert.deepEqual(rows[1].contexts, ['order-drift']);
    assert.match(rows[1].details ?? '', /while earlier was still open/);
    assert.ok(!rows[0].contexts?.includes('order-drift'));
  });

  it('test_s3_u_6_offers_the_exact_request_from_the_approval_summary', () => {
    const item = { action: 'waive', summary: 'Review this exception.', object: '-', scope: 'one report',
      budget: '-', expires: '2099-01-01', state: 'waiting' } as PendingItem;
    const summary = approvalSummary(item, 'Project');
    assert.equal(summary.payloadLabel, 'See exactly what you approve');
    assert.ok(summary.lines.includes('The requested scope is one report.'));
  });

  it('test_s3_u_3_tries_logs_in_order_after_unsafe_paths_reads_and_opens_fail', async () => {
    const root = await mkdtemp(join(tmpdir(), 'steward-logs-'));
    try {
      for (const path of ['ledger.jsonl', 'run.log', 'older-run.log', 'task.log']) await writeFile(join(root, path), path);
      const visited: string[] = [];
      const paths = ['missing.log', '../outside.log', 'ledger.jsonl', 'run.log', 'older-run.log', 'task.log'];
      const result = await openRecordedRunLog(root, paths, async (path) => {
        visited.push(path);
        if (path === 'run.log') throw new Error('Could not open.');
        return path === 'task.log' ? path : undefined;
      });
      assert.equal(result, 'task.log');
      assert.deepEqual(visited, ['run.log', 'older-run.log', 'task.log']);
      assert.equal(await openRecordedRunLog(root, paths, async () => undefined), undefined);
    } finally {
      await rm(root, { recursive: true, force: true });
    }
  });
});
