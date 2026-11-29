import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { parseTimeline, type TimelineState } from '../../src/model/timeline';
import {
  BRIEF_HANDOFF_LINES, parseAuditProgress, reopenDue,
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
      assert.ok(text.includes('No handoff yet (development/HANDOFF.md).'));
      assert.ok(text.includes('steward audit progress did not finish; see the log.'));
      assert.ok(text.includes('\n## Next target · from steward timeline\n\nno milestones\n'));
      assert.ok(!text.includes('## Sprints'), 'no audit, no audit lists');
    });

    it('names the last open as kept by the extension', () => {
      const text = page({ lastSeen: '2026-11-17T00:00:00.000Z' });
      assert.ok(text.includes('Last open in VS Code: 2026-11-17 (10.0 days ago; kept by the extension, not the repository).'));
    });
  });

  describe('P2 shown once on reopening', () => {
    const now = new Date('2026-11-27T00:00:00Z');
    const on = { showOnReopen: true, afterDays: 3 };
    it('is due after more than N days, never on a first open, and never with the setting off', () => {
      assert.equal(reopenDue('2026-11-20T00:00:00Z', now, on), true);
      assert.equal(reopenDue('2026-11-24T00:00:00Z', now, on), false, 'exactly 3 days is not more than 3');
      assert.equal(reopenDue('2026-11-26T00:00:00Z', now, on), false);
      assert.equal(reopenDue(undefined, now, on), false, 'first open');
      assert.equal(reopenDue('2026-11-01T00:00:00Z', now, { ...on, showOnReopen: false }), false, 'off switch');
      assert.equal(reopenDue('2026-11-25T00:00:00Z', now, { ...on, afterDays: 1 }), true);
      assert.equal(reopenDue('garbage', now, on), false);
      assert.equal(reopenDue('2027-01-01T00:00:00Z', now, on), false, 'a time in the future');
      assert.equal(reopenDue('2026-11-25T00:00:00Z', now, { ...on, afterDays: 0 }), true, 'below 1 day counts as 1');
    });
  });
});
