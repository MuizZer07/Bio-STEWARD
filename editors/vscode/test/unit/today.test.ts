import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { parseNext } from '../../src/model/full';
import { inboxEntries } from '../../src/model/inbox';
import { parseNotifications } from '../../src/model/notifications';
import { parseTimeline, type TimelineState } from '../../src/model/timeline';
import {
  BRIEF_HANDOFF_LINES, parseAuditProgress,
  whereAmIText, type AuditProgress, type AuditState, type TodayInput, type WhereAmIInput,
} from '../../src/model/today';

// P1 Today and P2 "Where am I?" (task U02): parity against the U01 corpus of test/fixtures/cockpit/, the
// 0.20.6 outputs these panels read. Every pending item must appear exactly as the CLI wrote it, under a part that
// names its source.

const fixtures = join(__dirname, '..', '..', '..', 'test', 'fixtures');
const cockpit = (name: string) => readFileSync(join(fixtures, 'cockpit', name), 'utf8');
const auditOf = (name: string): AuditProgress => {
  const audit = parseAuditProgress(cockpit(`audit-progress/${name}.json`));
  assert.ok(audit, name);
  return audit;
};
const timelineOf = (name: string): TimelineState => {
  const parsed = parseTimeline(cockpit(`timeline/${name}.json`));
  assert.ok(parsed, name);
  return parsed.milestones.length ? { kind: 'ready', rows: parsed.milestones } : { kind: 'none' };
};
const ready = (audit: AuditProgress): AuditState => ({ kind: 'ready', audit });

const input = (name: string, root = `/w/${name}`): TodayInput => ({
  root, name, trusted: true, audit: ready(auditOf(name)), timeline: timelineOf(name),
  handoff: { kind: 'missing', path: 'development/HANDOFF.md' },
});

describe('Today and Where am I? (U02)', () => {
  it('test_s111_e3_f11_reads_typed_destinations_alongside_legacy_rows', () => {
    const nonce = 'c'.repeat(32);
    const base = { title: 'A record needs review', command: 'never run this text', time: null };
    const next = parseNext(JSON.stringify({
      ...JSON.parse(cockpit('full/next/geo-cockpit.json')),
      waiting_on_human: [
        { ...base, id: '0123456789ab', kind: 'decision', source: 'development/HANDOFF.md', line: 12,
          question: 'Which draft should we review?', options: ['The short draft', 'The full draft'],
          action: { kind: 'open_decision', target: '0123456789ab' } },
        { ...base, id: 'abcdef012345', kind: 'decision', source: 'development/HANDOFF.md', title: 'When should we meet?' },
      ],
    }));
    const notices = parseNotifications(JSON.stringify({
      schema: 'steward.notifications/0.1', tool_version: '1.1.1', now: '2026-12-03T00:00:00Z', notes: [], days: 7,
      items: [
        { ...base, id: 'approval:legacy-label', kind: 'approval', source: `.steward/pending/${nonce}.txt`, urgent: true,
          action: { kind: 'review_approval', target: nonce } },
        { ...base, id: 'milestone:legacy-label:late', kind: 'milestone', urgent: false, source: 'development/milestones.toml',
          action: { kind: 'open_milestone', target: 'draft-review' } },
        { ...base, id: 'milestone:earlier-review:late', kind: 'milestone', urgent: false, source: 'development/milestones.toml' },
      ],
    }));
    assert.ok(next && notices);
    const entries = inboxEntries([{ root: '/project', name: 'Project', trusted: true,
      next: { kind: 'ready', doc: next }, state: { kind: 'ready', document: notices } }], {});
    assert.equal(entries.find((entry) => entry.approvalNonce)?.approvalNonce, nonce);
    assert.deepEqual(entries.flatMap(({ milestoneId }) => milestoneId ? [milestoneId] : []).sort(), ['draft-review', 'earlier-review']);
    const decision = entries.find((entry) => entry.decision?.line === 12)?.decision;
    assert.equal(decision?.question, 'Which draft should we review?');
    assert.deepEqual(decision.options, ['The short draft', 'The full draft']);
    assert.ok(entries.some((entry) => entry.decision?.question === 'When should we meet?' && entry.decision.line === undefined));
  });

  describe('steward audit progress --format json', () => {
    it('reads both U01 fixtures and refuses other documents', () => {
      assert.equal(auditOf('geo').pending.signatures_waiting.length, 0);
      assert.equal(auditOf('geo-cockpit').pending.signatures_waiting.length, 1);
      const good = JSON.parse(cockpit('audit-progress/geo-cockpit.json'));
      for (const bad of [
        { ...good, schema: 'steward.progress_audit/0.2' },
        { ...good, pending: undefined },
        { ...good, pending: { ...good.pending, signatures_waiting: 'spend' } },
        { ...good, pending: { ...good.pending, sprints: [{ open: [] }] } },
        { ...good, pending: { ...good.pending, milestones: [{ id: 'x', state: 'late' }] } },
      ]) assert.equal(parseAuditProgress(JSON.stringify(bad)), undefined);
      assert.equal(parseAuditProgress('not json'), undefined);
    });
  });

  describe('P2 Where am I?', () => {
    const page = (extra: Partial<WhereAmIInput> = {}, options = {}) => whereAmIText({
      ...input('geo-cockpit'), gate: 'default', now: new Date('2026-11-27T00:00:00Z'), ...extra,
    }, options);

    it('quotes the handoff as written; the agent brief cuts it to its first lines and says so', () => {
      const lines = Array.from({ length: BRIEF_HANDOFF_LINES + 5 }, (_, i) => `line ${i + 1} <b>$(bug)</b>`);
      const handoff = { kind: 'found' as const, path: 'development/HANDOFF.md', text: `${lines.join('\n')}\n` };
      const full = page({ handoff });
      for (const line of lines) assert.ok(full.includes(`\n> ${line}\n`), line);
      const brief = page({ handoff }, { brief: true, handoffLines: BRIEF_HANDOFF_LINES });
      assert.ok(brief.startsWith('# Bio-STEWARD agent brief · geo-cockpit\n'));
      assert.ok(brief.includes(`> line ${BRIEF_HANDOFF_LINES} `));
      assert.ok(!brief.includes(`> line ${BRIEF_HANDOFF_LINES + 1} `));
      assert.ok(brief.includes(`(The first ${BRIEF_HANDOFF_LINES} of ${lines.length} lines; read development/HANDOFF.md for the rest.)`));
      assert.ok(brief.length < 6000, 'a brief stays short');
    });

    it('says what is missing instead of guessing (no report, no handoff, no audit)', () => {
      const text = page({ audit: { kind: 'failed' }, handoff: { kind: 'missing', path: 'development/HANDOFF.md' }, timeline: { kind: 'none' } });
      assert.ok(text.includes('No check report in this session.'));
      assert.ok(text.includes('No session handoff yet. Use Update handoff to create one.'));
      assert.ok(text.includes('Expected file: development/HANDOFF.md'));
      assert.ok(text.includes('Could not finish reading project status.'));
      assert.ok(text.includes('\n## Next target\n\nno milestones\n\nSource: steward timeline\n'));
      assert.ok(!text.includes('## Sprints'), 'no audit, no audit lists');
    });

    it('names the last open as kept by the extension', () => {
      const text = page({ lastSeen: '2026-11-17T00:00:00.000Z' });
      assert.ok(text.includes('Last open in VS Code: 2026-11-17 (10.0 days ago; kept by the extension, not the repository).'));
    });
  });
});
