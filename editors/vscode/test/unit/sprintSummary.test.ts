import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { parseNext } from '../../src/model/full';
import { whereAmIText } from '../../src/model/today';
import { inboxEntries } from '../../src/model/inbox';
import { snapshotOf } from '../../src/model/sprint';
import { closedReport, sprintSummary, sprintTargetOf } from '../../src/model/sprintSummary';

// A closed sprint of this repository, copied: the public export has no development/ folder.
const sprintDir = join(__dirname, '../../../test/fixtures/sprint-summary');
const id = '2026-11-30-c1';

describe('Sprint summary', () => {
  it('test_s111_e1_closed_ledger_names_E4_done_two_checks_and_merged', () => {
    const plan = readFileSync(join(sprintDir, `${id}.toml`), 'utf8');
    const ledger = readFileSync(join(sprintDir, `${id}.jsonl`), 'utf8');
    const snapshot = snapshotOf(id, plan, ledger);
    const reportPath = closedReport(snapshot);
    assert.equal(reportPath, `development/sprints/${id}-report.md`);
    const report = readFileSync(join(sprintDir, `${id}-report.md`), 'utf8');
    const target = { sprint: id, task: 'E4' };
    const page = sprintSummary(target, snapshot, undefined, report);
    assert.equal(page.title, '1.1.0 wording pass and Marketplace README draft (UX-16), proposal only');
    assert.equal(page.tasks[0].id, 'E4');
    const facts = page.tasks[0].facts.join(' ');
    assert.match(facts, /The task is done\./);
    assert.match(facts, /2\/2 checks passed\./);
    assert.match(facts, /The closure report shows that the task was merged at /);
    assert.doesNotMatch(page.facts.join(' '), /incomplete/);
    const missing = sprintSummary(target, snapshot);
    assert.match(missing.tasks[0].facts.join(' '), /The recorded commit is .*Merge status is unavailable\./);
    assert.match(missing.facts.join(' '), /The saved sprint report is unavailable\./);
    assert.match(sprintSummary(target, snapshotOf(id, plan, ledger + 'partial')).facts.join(' '), /incomplete/);
  });

  it('test_s111_e1_inbox_uses_typed_or_legacy_sprint_identity_without_an_open_file', () => {
    const source = 'development/sprints/sprint-one.jsonl';
    const item = { kind: 'task_waiting' as const, id: 'task_waiting:sprint-one/T1', title: 'Review the comparison',
      source, command: 'arbitrary text', time: null, urgent: false };
    const [entry] = inboxEntries([{ root: '/project', name: 'Project', trusted: true,
      state: { kind: 'ready', document: { schema: 'steward.notifications/0.1', tool_version: '1.0.0', now: '2026-12-03T10:00:00Z', days: 7, notes: [], items: [item] } } }], {});
    assert.deepEqual(entry.sprintTarget, { sprint: 'sprint-one', task: 'T1' });
    assert.equal(entry.path, undefined);
    assert.deepEqual(sprintTargetOf({ kind: 'open_sprint', target: 'sprint-two/T2' }, item.id),
      { sprint: 'sprint-two', task: 'T2' });
    assert.equal(sprintTargetOf({ kind: 'open_sprint', target: '../../wrong' }, item.id), undefined);
  });
  it('test_s111_e1_where_am_i_links_named_tasks_and_groups_closed_sprint_updates', () => {
    const full = join(__dirname, '../../../test/fixtures/cockpit/full/next/geo-cockpit.json');
    const next = parseNext(readFileSync(full, 'utf8'));
    assert.ok(next);
    const event = (sprint: string, seq: number, state: string) => ({
      kind: 'sprint', id: `${sprint}/T1#${seq}`, title: `sprint ${sprint} task T1: ${state}`,
      source: `development/sprints/${sprint}.jsonl`, line: null, time: `2026-12-03T10:00:0${seq}Z`,
    });
    const page = whereAmIText({
      root: '/project', name: 'Project', trusted: true, gate: 'default', now: new Date('2026-12-03T10:00:00Z'),
      next: { kind: 'ready', doc: { ...next, since: [
        event('closed-sprint', 1, 'running'), event('open-sprint', 3, 'review'), event('closed-sprint', 2, 'done'),
      ] } },
      sprintHistory: new Map([
        ['open-sprint', { closed: false, titles: new Map([['T1', 'Review the comparison']]) }],
        ['closed-sprint', { closed: true, titles: new Map([['T1', 'Prepare the summary']]) }],
      ]),
    }, { sprintLink: ({ sprint, task }) => `vscode://extension/${sprint}${task ? `/${task}` : ''}` });
    assert.match(page, /\[Review the comparison\]\(vscode:\/\/extension\/open-sprint\/T1\)\. The task is ready for review\./);
    assert.equal(page.match(/Open closed sprint report/g)?.length, 1);
    assert.match(page, /Prepare the summary\. The task is done\..*\n.*The task is running\./);
    assert.doesNotMatch(page, /\.jsonl/);
  });

});
