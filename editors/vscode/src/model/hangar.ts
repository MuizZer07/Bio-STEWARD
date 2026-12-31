import { escapeHtml } from './approvals';
import { scriptFreeStyle } from './webviewStyle';

// CLI 1.8.0 (STW-102): the Hangar. What would help in this project, what is on, and what else there is. The CLI finds
// all of it; this page only shows it. Every button first shows what would happen, and writes only after a second click.
export const HANGAR_VIEW = 'bioSteward.hangar';
export const HANGAR_ACT = 'bioSteward.hangar.act';
export const HANGAR_SINCE = 'The Hangar needs CLI 1.8.0 or newer. Update the command-line tool, then refresh.';

export type HangarVerb = 'on' | 'off' | 'import';
export type HangarAction = HangarVerb | 'manual' | 'no' | 'undo' | 'copy' | 'find';
const ACTIONS: readonly string[] = ['on', 'off', 'import', 'manual', 'no', 'undo', 'copy', 'find'];

export interface HangarSuggestion { readonly module: string; readonly kind: 'on' | 'import'; readonly title: string; readonly why: string; readonly file: string }
export interface HangarModule {
  readonly id: string; readonly name: string; readonly group: string; readonly line: string; readonly on: boolean;
  readonly seen: string | null; readonly switch: 'on' | 'off' | null; readonly words: number; readonly download: string | null;
}
export interface HangarDocument {
  readonly project: string;
  readonly suggestions: readonly HangarSuggestion[];
  readonly modules: readonly HangarModule[];
  readonly not_for_me: readonly { readonly module: string; readonly at: string }[];
}
export interface HangarManual extends HangarModule {
  readonly when: string; readonly gives: string; readonly does: string; readonly gets: string; readonly say: string;
  readonly start: string; readonly commands: readonly string[]; readonly guide: string; readonly picture: string;
}

export const isModuleId = (value: unknown): value is string => typeof value === 'string' && /^[a-z][a-z0-9-]{0,31}$/.test(value);
export const isHangarAction = (value: unknown): value is HangarAction => typeof value === 'string' && ACTIONS.includes(value);

const text = (value: unknown): value is string => typeof value === 'string' && value.length < 5000;
const maybe = (value: unknown) => value === null || value === undefined || text(value);
const row = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === 'object' && !Array.isArray(value);
const moduleRow = (m: unknown) => row(m) && isModuleId(m.id) && [m.name, m.group, m.line].every(text) && typeof m.on === 'boolean' && maybe(m.seen)
  && (m.switch === null || m.switch === 'on' || m.switch === 'off') && Number.isSafeInteger(m.words) && maybe(m.download);

function read(raw: string): Record<string, unknown> | undefined {
  try {
    const value: unknown = JSON.parse(raw);
    return row(value) ? value : undefined;
  } catch {
    return undefined;
  }
}

export function parseHangar(raw: string): HangarDocument | undefined {
  const doc = read(raw);
  if (!doc || doc.schema !== 'steward.hangar/0.1' || !text(doc.project) || !Array.isArray(doc.suggestions) || !Array.isArray(doc.modules)
    || !Array.isArray(doc.not_for_me)) return undefined;
  const good = doc.suggestions.every((s) => row(s) && isModuleId(s.module) && (s.kind === 'on' || s.kind === 'import') && [s.title, s.why, s.file].every(text))
    && doc.modules.every(moduleRow) && doc.not_for_me.every((n) => row(n) && isModuleId(n.module) && text(n.at));
  return good ? doc as unknown as HangarDocument : undefined;
}

export function parseManual(raw: string): HangarManual | undefined {
  const m = read(raw)?.manual;
  if (!row(m) || !isModuleId(m.id) || ![m.name, m.group, m.line, m.when, m.gives, m.does, m.gets, m.say, m.start, m.guide].every(text)
    || typeof m.picture !== 'string' || m.picture.length > 50_000 || !Array.isArray(m.commands) || !m.commands.every(text)
    || !(m.switch === null || m.switch === 'on' || m.switch === 'off') || !Number.isSafeInteger(m.words) || !maybe(m.seen) || !maybe(m.download)) return undefined;
  return m as unknown as HangarManual;
}

function link(action: HangarAction, id: string, page: number, label: string, button = false): string {
  const args = encodeURIComponent(JSON.stringify([action, id, page]));
  return `<a${button ? ' class="action"' : ''} href="command:${HANGAR_ACT}?${args}">${escapeHtml(label)}</a>`;
}

const PREVIEW: Record<HangarSuggestion['kind'], string> = { import: 'Preview the import', on: 'Preview' };

const page = (body: string, images = false) => `<!doctype html><html lang="en"><head><meta charset="utf-8">${scriptFreeStyle(images)}</head><body>${body}</body></html>`;

/** The section in the side bar. `number` names this drawing: a link of an earlier one does nothing. */
export function hangarHtml(doc: HangarDocument | undefined, number: number, message = 'Looking at this project…'): string {
  const head = '<h2>Hangar</h2><p>Find tools for this project</p>';
  if (!doc) return page(`${head}<p>${escapeHtml(message)}</p>`);
  const name = (id: string) => id === 'all' ? 'All suggestions' : doc.modules.find((m) => m.id === id)?.name ?? id;
  const on = doc.modules.filter((m) => m.on);
  const rest = doc.modules.filter((m) => !m.on);
  const suggested = doc.suggestions.map((s) => `<section><strong>${escapeHtml(s.title)}</strong><p>${escapeHtml(s.why)}</p><p>${
    link(s.kind, s.module, number, PREVIEW[s.kind], true)}</p><p>${link('manual', s.module, number, 'How it works')} · ${link('no', s.module, number, 'Not for me')}</p></section>`);
  const groups = [...new Set(rest.map((m) => m.group))].map((group) => `<details><summary>${escapeHtml(group)} (${rest.filter((m) => m.group === group).length})</summary>${
    rest.filter((m) => m.group === group).map((m) => `<p><strong>${escapeHtml(m.name)}</strong><br>${escapeHtml(m.line)}<br>${
      link('manual', m.id, number, 'How it works')}${m.switch === 'on' ? ` · ${link('on', m.id, number, 'Switch on…')}` : ''}</p>`).join('')}</details>`);
  return page(head
    + (suggested.length ? `<h3>Suggested for this project</h3>${suggested.join('')}` : '<p>No suggestion for this project now.</p>')
    + `<p>${link('find', 'all', number, 'Search all tools…')}</p>`
    + `<h3>On in this project (${on.length})</h3>${on.map((m) => `<p><strong>${escapeHtml(m.name)}</strong><br>${escapeHtml(m.seen ?? '')}<br>${
      link('manual', m.id, number, 'How it works')}${m.switch === 'off' ? ` · ${link('off', m.id, number, 'Switch off…')}` : ''}</p>`).join('')}`
    + `<h3>Available (${rest.length})</h3>${groups.join('')}`
    + (doc.not_for_me.length ? `<h3>Not for me</h3>${doc.not_for_me.map((n) => `<p>${escapeHtml(name(n.module))} · ${link('undo', n.module, number, 'Suggest again')}</p>`).join('')}` : '')
    + (doc.suggestions.length ? `<p>${link('no', 'all', number, 'Show no suggestions in this project')}</p>` : ''));
}

const GUIDES = 'https://github.com/MuizZer07/Bio-STEWARD/blob/main/';

/** One tool on one page. The picture is shown as an image, so nothing in it can run. */
export function manualHtml(m: HangarManual, number: number): string {
  const cost = [...(m.words ? [`${m.words} words that your agent loads in every session`] : []), ...(m.download ? [m.download] : [])];
  const guide = /^docs\/guides\/[a-z0-9-]+\.md$|^docs\/(?:reference\/)?[a-z0-9-]+\.md$/.test(m.guide) ? `<p><a href="${GUIDES}${m.guide}">Read the whole guide</a></p>` : '';
  const facts = [['When', m.when], ['In this project', m.seen ?? 'not in use'], ['Costs', cost.join('; ') || 'nothing until you use it'],
    ['Commands', m.commands.map((c) => `steward ${c}`).join(', ') || 'steward check']];
  return page(`<h1>${escapeHtml(m.name)}</h1><p>${escapeHtml(m.line)}</p>`
    + `<p><img alt="${escapeHtml(`You give: ${m.gives}. Steward: ${m.does}. You get: ${m.gets}.`)}" src="data:image/svg+xml;base64,${Buffer.from(m.picture, 'utf8').toString('base64')}"></p>`
    + `<section><strong>Tell your agent</strong><p>“${escapeHtml(m.say)}”</p><p>${link('copy', m.id, number, 'Copy', true)}</p></section>`
    + facts.map(([k, v]) => `<p><strong>${escapeHtml(k)}</strong><br>${escapeHtml(v)}</p>`).join('')
    + (m.switch ? `<p>${link(m.switch, m.id, number, m.switch === 'on' ? 'Switch on…' : 'Switch off…')}</p>` : '') + guide, true);
}

export interface HangarDialog { readonly title: string; readonly detail: string; readonly yes: string; readonly long: boolean; readonly plan: string }

/** After switching off: what stayed is said, because then the tool is not wholly off. */
export function hangarOff(name: string, plan: string): string {
  const stays = plan.split('\n').map((line) => /^\s*(?:[-·]\s*)?Stays: ([^,]+)/.exec(line)?.[1]).filter(Boolean);
  return stays.length ? `${name} is only partly off. This stays, because it was changed: ${stays.join(', ')}.` : `${name} is off. Your own files stayed.`;
}

/** The second look before anything is written: the CLI's own words on what would happen. Undefined: there is nothing to do. */
export function hangarDialog(verb: HangarVerb, name: string, plan: string): HangarDialog | undefined {
  // The CLI ends with these two lines exactly when there is something to do.
  const end = /\n*Nothing was written\. To do it: [^\n]*\nPlan ([0-9a-f]{32})\s*$/.exec(plan);
  if (!end) return undefined;
  const words = plan.slice(0, end.index).trim();
  const [first, ...rest] = words.split('\n');
  const body = (first.includes(': this would happen') ? rest : [first, ...rest]).join('\n').trim();
  const long = body.length > 1200;
  return {
    title: verb === 'on' ? `Switch on ${name}?` : verb === 'off' ? `Switch off ${name}?` : `Copy what you have into ${name}?`,
    plan: end[1], detail: long ? `${body.slice(0, 1200)}\n…` : body, long,
    yes: verb === 'on' ? 'Switch On' : verb === 'off' ? 'Switch Off' : 'Copy It In',
  };
}
