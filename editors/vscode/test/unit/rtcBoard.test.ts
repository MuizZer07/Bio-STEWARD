import { strict as assert } from 'node:assert';
import { commands, isAllowed } from '../../src/cli/commands';
import { cliOffersPages, cliStateKey, pageText, parseRtcBoard, rtcBoardHtml } from '../../src/model/rtcBoard';

describe('1.3 RTC board and read-only pages', () => {
  it('shows cleared permits, holding, expected start and ground stop from CLI facts', () => {
    const board = parseRtcBoard(JSON.stringify({schema:'steward.rtc_status/0.1',airspace:{scope:'shared'},slots:[{
      name:'gpu',permits:2,cleared:[{permit:1,project:'demo',run:'R1',label:'<script>',since:null}],unknown_busy:0,stale:[],holding:[{position:1,expected_start:null}]
    }],ground_stop:{reason:'owner pause',since:'now'},notams:[],advisories:[],problems:[]}));
    assert.ok(board);
    const html = rtcBoardHtml(board);
    assert.match(html,/1\/2/); assert.match(html,/Holding 1/); assert.match(html,/Ground stop/);
    assert.match(html,/&lt;script&gt;/); assert.doesNotMatch(html,/<script>/);
    assert.equal(parseRtcBoard('{"schema":"unknown"}'),undefined);
    assert.match(rtcBoardHtml(undefined,'Update the CLI'),/Update the CLI/);
  });
  it('only builds allowlisted read commands for the new pages', () => {
    for (const invocation of [commands.rtcStatus(),commands.story(),commands.storyJson(),commands.debrief()]) {
      assert.ok(isAllowed(invocation)); assert.equal(invocation.confirmation,false);
    }
  });
  it('re-reads the board when the active CLI is detected or changes, not on other project updates', () => {
    const detecting = cliStateKey({ kind: 'detecting' });
    const ready = cliStateKey({ kind: 'ready', version: '1.3.0' });
    assert.notEqual(detecting, ready);
    assert.equal(ready, cliStateKey({ kind: 'ready', version: '1.3.0' }));
    assert.notEqual(ready, cliStateKey({ kind: 'ready', version: '1.3.1' }));
    assert.notEqual(ready, cliStateKey({ kind: 'too-old', version: '1.3.0' }));
  });
  it('shows the CLI\'s own refusal for story and debrief when the CLI offers them, else the generic notice', () => {
    const cli13 = { kind: 'ready', version: '1.3.0' };
    const cli12 = { kind: 'ready', version: '1.2.0' };
    const refused = { kind: 'completed' as const, exitCode: 1, stdout: '', stderr: '  no sprint to debrief: start one with steward sprint go\n' };
    assert.equal(pageText({ kind: 'completed', exitCode: 0, stdout: 'The night', stderr: 'warn' }, cli13), 'The night');
    assert.equal(pageText(refused, cli13), 'no sprint to debrief: start one with steward sprint go');
    assert.match(pageText(refused, cli12), /This view is unavailable/);
    assert.match(pageText({ ...refused, stderr: '  ' }, cli13), /This view is unavailable/);
    assert.match(pageText({ kind: 'timeout' }, cli13), /This view is unavailable/);
    assert.match(pageText(undefined, cli13), /This view is unavailable/);
    assert.equal(cliOffersPages({ kind: 'ready', version: '1.4.0-rc.1' }), true);
    assert.equal(cliOffersPages({ kind: 'ready', version: 'not a version' }), false);
    assert.equal(cliOffersPages({ kind: 'too-old', version: '1.3.0' }), false);
  });
});
