import Ajv, { type ValidateFunction } from 'ajv';
import { parseJson } from '../cli/output';
import { findingText } from './cockpit';
import type { Status } from './report';
import { fullProblem, type FullRead } from './full';
import { highestFirst, newestFirst } from './order';
import { PANELS } from './panels';
import type { ViewNode } from './views';

export type RecordsPanel = 'researchRecords' | 'studies';

interface ResearchRecord {
  readonly id: string;
  readonly kind: string;
  readonly title: string;
  readonly date: string;
  readonly check: string;
}

interface Study {
  readonly id: string;
  readonly title: string;
  readonly kind: string;
  readonly status: string;
  readonly check: string | null;
}

export interface ResearchRecordsDocument {
  readonly records: readonly ResearchRecord[];
  readonly invalid: readonly string[];
}

export interface StudiesDocument {
  readonly studies: readonly Study[];
  readonly invalid: readonly string[];
}

export const RECORD_SOURCES = {
  researchRecords: 'steward research list --format json',
  studies: 'steward study list --format json',
};

const ajv = new Ajv({ ownProperties: true });
const text = { type: 'string', maxLength: 4000 } as const;
const object = (properties: Record<string, object>) => ({ type: 'object', required: Object.keys(properties), properties });
const list = (items: object) => ({ type: 'array', items });
const tag = (schema: string) => ({ const: schema });
const record = { id: text, kind: text, title: text };
const validateResearchRecords = ajv.compile<ResearchRecordsDocument>(object({
  schema: tag('steward.research_list/0.1'),
  records: list(object({ ...record, date: text, check: text })),
  invalid: list(text),
}));
const validateStudies = ajv.compile<StudiesDocument>(object({
  schema: tag('steward.study_list/0.1'),
  studies: list(object({ ...record, status: text, check: { ...text, type: ['string', 'null'] },
    inputs: { type: 'integer', minimum: 0 }, papers: list(text) })),
  invalid: list(text),
}));
const validatePaths = ajv.compile<{ nodes: readonly { id: string; kind: string; path: string }[] }>(object({
  schema: tag('steward.research_map/0.1'),
  nodes: list(object({ id: text, kind: text, path: text })),
}));

function read<T>(stdout: string, validate: ValidateFunction<T>): T | undefined {
  const parsed = parseJson(stdout, validate);
  return parsed.kind === 'valid' ? parsed.value : undefined;
}

export const parseResearchRecords = (stdout: string) => read(stdout, validateResearchRecords);
export const parseStudies = (stdout: string) => read(stdout, validateStudies);
export type RecordPaths = ReadonlyMap<string, string>;

// The list contracts omit source paths for valid entries. The map uses a kind-prefixed record ID
// and supplies the actual path, including when the project configures a custom record directory.
export function parseRecordPaths(stdout: string): RecordPaths | undefined {
  const doc = read(stdout, validatePaths);
  if (!doc) return undefined;
  const paths = new Map<string, string>();
  const ambiguous = new Set<string>();
  for (const { id, kind, path } of doc.nodes) {
    if ((kind !== 'research record' && kind !== 'study') || !id.startsWith(`${kind}:`)) continue;
    if (paths.has(id)) ambiguous.add(id);
    paths.set(id, path);
  }
  for (const id of ambiguous) paths.delete(id);
  return paths;
}

interface RecordsInput {
  readonly root: string;
  readonly name: string;
  readonly researchRecords?: FullRead<ResearchRecordsDocument>;
  readonly studies?: FullRead<StudiesDocument>;
  readonly recordPaths?: FullRead<RecordPaths>;
}

function checkText(check: string | null): string {
  if (!check) return 'Could not be checked';
  return Object.hasOwn(findingText, check) ? findingText[check as Status] : check;
}

function listRows(panel: RecordsPanel, input: RecordsInput): ViewNode[] {
  const { root, recordPaths } = input;
  const { helps } = PANELS[panel];
  const source = RECORD_SOURCES[panel];
  const note = (message: string): ViewNode => ({
    id: JSON.stringify([root, panel, 'note']), kind: 'records-note', root, label: message, tooltip: `${helps}\nSource: ${source}`,
  });
  const current = input[panel];
  if (current?.kind !== 'ready') {
    return [note(current?.kind === 'not-configured' ? `No ${panel === 'researchRecords' ? 'research records' : 'studies'} are configured for this project.`
      : fullProblem(current?.kind ?? 'none', panel === 'studies' ? 'studies' : 'research records'))];
  }
  const paths = recordPaths?.kind === 'ready' ? recordPaths.doc : undefined;
  const row = (id: string, label: string, description: string, path: string | undefined, attention = false): ViewNode => ({
    id: JSON.stringify([root, panel, id]), kind: 'records-file', root, label,
    description: path ? description : `${description} · File unavailable`,
    tooltip: [`Record ID: ${id}`, path].filter(Boolean).join('\n'), source, path, command: path ? 'openFile' : undefined,
    icon: attention ? { codicon: 'warning', tone: 'warning' } : undefined,
  });
  const researchDoc = input.researchRecords?.kind === 'ready' ? input.researchRecords.doc : undefined;
  const studiesDoc = input.studies?.kind === 'ready' ? input.studies.doc : undefined;
  const rows = panel === 'researchRecords'
    ? newestFirst(researchDoc?.records ?? [], (item) => item.date, (item) => item.id).map((item) => {
      const needsAttention = item.check === 'INCOMPLETE' || item.check === 'FAIL' || item.check === 'UNKNOWN';
      return row(item.id, item.title, [item.date, item.kind, checkText(item.check)].join(' · '), paths?.get(`research record:${item.id}`), needsAttention);
    })
    : highestFirst(studiesDoc?.studies ?? [], (item) => item.id).map((item) =>
      row(item.id, item.title, [item.kind, item.status, `Inputs: ${checkText(item.check)}`].join(' · '),
        paths?.get(`study:${item.id}`)));
  // The CLI supplies no date for an invalid entry. Use the file name as its ID for presentation.
  const invalid = highestFirst(current.doc.invalid, (path) => path.split('/').at(-1));
  rows.push(...invalid.map((path) => row(`invalid:${path}`, path, 'Invalid record · Needs attention', path, true)));
  return rows.length ? rows : [note(panel === 'researchRecords' ? 'No research records.' : 'No studies.')];
}

export function recordsNodes(panel: RecordsPanel, inputs: readonly RecordsInput[]): ViewNode[] {
  return inputs.flatMap((input) => {
    const children = listRows(panel, input);
    return inputs.length === 1 ? children : [{
      id: JSON.stringify([input.root, panel]), kind: 'records-project', root: input.root, label: input.name,
      children, expanded: true,
    }];
  });
}
