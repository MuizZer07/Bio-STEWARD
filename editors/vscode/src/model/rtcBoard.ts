import { compareVersions } from '../cli/features';
import type { RunResult } from '../cli/runner';

/** Read-only RTC board, following the CLI's reported permits and queue. */
export interface RtcSlot {
  name: string;
  permits: number;
  cleared: readonly { permit: number | null; project: string | null; run: string | null; label: string | null; since: string | null }[];
  unknown_busy: number;
  stale: readonly unknown[];
  holding: readonly { position: number; expected_start: string | null }[];
}
export interface RtcBoard {
  schema: 'steward.rtc_status/0.1';
  airspace: { scope: string };
  slots: readonly RtcSlot[];
  ground_stop: { reason: string; since: string } | null;
  notams: readonly { agent: string; until: string; reason: string; state: string }[];
  advisories: readonly { sprint: string; tasks: string[]; files: string[] }[];
  problems: readonly string[];
}

export function parseRtcBoard(raw: string): RtcBoard | undefined {
  try {
    const value = JSON.parse(raw) as RtcBoard;
    if (value.schema !== 'steward.rtc_status/0.1' || !value.airspace || !Array.isArray(value.slots) ||
        !Array.isArray(value.notams) || !Array.isArray(value.advisories) || !Array.isArray(value.problems)) return undefined;
    const textOrNull = (v: unknown) => v === null || typeof v === 'string';
    if (typeof value.airspace.scope !== 'string' || !value.slots.every(s => typeof s.name === 'string' &&
        Number.isSafeInteger(s.permits) && s.permits >= 0 && Number.isSafeInteger(s.unknown_busy) && s.unknown_busy >= 0 &&
        Array.isArray(s.cleared) && s.cleared.every((h: RtcSlot['cleared'][number]) => h && textOrNull(h.project) && textOrNull(h.run) && textOrNull(h.label) && textOrNull(h.since)) &&
        Array.isArray(s.stale) && Array.isArray(s.holding) && s.holding.every((h: RtcSlot['holding'][number]) => h && Number.isSafeInteger(h.position) && textOrNull(h.expected_start)))) return undefined;
    if (value.ground_stop !== null && (!value.ground_stop || typeof value.ground_stop.reason !== 'string' || typeof value.ground_stop.since !== 'string')) return undefined;
    if (!value.notams.every(n => n && typeof n.agent === 'string' && typeof n.until === 'string' && typeof n.reason === 'string' && typeof n.state === 'string') ||
        !value.advisories.every(a => a && typeof a.sprint === 'string' && Array.isArray(a.tasks) && a.tasks.every((t: unknown) => typeof t === 'string') && Array.isArray(a.files) && a.files.every((f: unknown) => typeof f === 'string')) ||
        !value.problems.every(p => typeof p === 'string')) return undefined;
    return value;
  } catch { return undefined; }
}

const esc = (v: unknown) => String(v ?? 'unknown').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!));

export function rtcBoardHtml(board?: RtcBoard, message = 'Refresh to read Resource Traffic Control.'): string {
  const body = !board ? `<p>${esc(message)}</p>` : `<p>${esc(board.airspace.scope)} airspace</p>` +
    (board.ground_stop ? `<div class="stop"><strong>Ground stop</strong><p>${esc(board.ground_stop.reason)} · ${esc(board.ground_stop.since)}</p></div>` : '') +
    (board.slots.length ? board.slots.map(slot => `<section><h3>${esc(slot.name)}</h3><p><strong>${slot.cleared.length + slot.unknown_busy}/${slot.permits}</strong> permits occupied · ${slot.holding.length} holding</p>` +
       `<div class="permits" aria-label="${slot.cleared.length + slot.unknown_busy} of ${slot.permits} permits occupied">${Array.from({length: Math.min(slot.permits, 100)}, (_, i) => `<span class="${i < slot.cleared.length ? 'cleared' : i < slot.cleared.length + slot.unknown_busy ? 'unknown' : 'free'}"></span>`).join('')}</div>` +
       slot.cleared.map(h => `<p class="row"><b>Cleared</b> ${esc(h.label ?? h.run ?? 'Run')} · ${esc(h.project)}</p>`).join('') +
       (slot.unknown_busy ? `<p>${slot.unknown_busy} occupied permit(s) without a holder record</p>` : '') +
       slot.holding.map(h => `<p class="row"><b>Holding ${h.position}</b> · expected ${esc(h.expected_start)}</p>`).join('') +
       (slot.stale.length ? `<p>${slot.stale.length} stale holder record(s)</p>` : '') + '</section>').join('') : '<p>No configured run slots.</p>') +
    board.notams.map(n => `<section><h3>NOTAM · ${esc(n.agent)}</h3><p>${esc(n.state)} until ${esc(n.until)} · ${esc(n.reason)}</p></section>`).join('') +
    board.advisories.map(a => `<section><h3>Traffic advisory · ${esc(a.sprint)}</h3><p>${esc(a.tasks.join(', '))}</p><p>${esc(a.files.join(', '))}</p></section>`).join('') +
    board.problems.map(p => `<p class="stop">${esc(p)}</p>`).join('');
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">` +
    `<style>body{font:var(--vscode-font-size) var(--vscode-font-family);color:var(--vscode-foreground);padding:8px}section{border:1px solid var(--vscode-panel-border);padding:8px;margin:8px 0}h3,p{margin:4px 0}.permits{display:flex;gap:4px;flex-wrap:wrap;padding:6px 0}.permits span{display:block;width:16px;height:12px;border:1px solid var(--vscode-panel-border)}.cleared{background:var(--vscode-charts-green)}.unknown{background:var(--vscode-charts-yellow)}.free{background:transparent}.stop{border-left:3px solid var(--vscode-errorForeground);padding:4px}.row{overflow-wrap:anywhere}</style></head><body><h2>Resource Traffic Control</h2>${body}</body></html>`;
}

/** The CLI release that brought `steward rtc status`, `steward story` and `steward researcher debrief`. */
export const PAGES_1_3 = '1.3.0';

type PageCli = { readonly kind: string; readonly version?: string };

/**
 * The RTC board re-reads when the active project's CLI state changes (detection finishing, an upgrade, a lost
 * CLI); the key changes exactly then, so ordinary project updates (a check, an approval) do not re-run the CLI.
 */
export function cliStateKey(cli: PageCli): string {
  return cli.version === undefined ? cli.kind : `${cli.kind}@${cli.version}`;
}

/** Whether the CLI is ready and at least `version`. A preview of that version counts. */
export function cliAtLeast(cli: PageCli, version: string): boolean {
  if (cli.kind !== 'ready' || cli.version === undefined) return false;
  try { return compareVersions(cli.version.replace(/-.*$/, ''), version) >= 0; } catch { return false; }
}

/** Whether the CLI is a release that offers the 1.3 pages, so its own error message is the one to show. */
export function cliOffersPages(cli: PageCli): boolean {
  if (cli.kind !== 'ready' || cli.version === undefined) return false;
  try { return compareVersions(cli.version, PAGES_1_3) >= 0; } catch { return false; }
}

/**
 * What a story or debrief page shows: the CLI's output on success; its own error (trimmed) when a CLI that offers
 * the command refuses, e.g. "no sprint to debrief"; otherwise a generic unavailable notice.
 */
export function pageText(result: RunResult | undefined, cli: PageCli): string {
  if (result?.kind === 'completed' && result.exitCode === 0) return result.stdout;
  const stderr = result?.kind === 'completed' ? result.stderr.trim() : '';
  if (stderr && cliOffersPages(cli)) return stderr;
  return "This view is unavailable. Check the project’s CLI version and records.";
}
