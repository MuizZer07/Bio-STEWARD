import Ajv from 'ajv';
import { parseJson } from '../cli/output';
import type { FullRead } from './full';
import { todayAction, type TodayAction } from './todayActions';
import { sprintTarget } from './sprintSummary';
import type { ViewNode } from './views';

export const RELEASE_READINESS_SOURCE = 'steward release readiness --format json';
export const RELEASE_READINESS_EXITS = [0, 1, 3] as const;
export const staleChecklistMessage = {
  panel: 'The checklist changed. Review the current item below and use its link.',
  closed: 'Open Release Readiness and review the current item.',
};

interface ReadinessItem {
  readonly id: string;
  readonly title: string;
  readonly state: 'pass' | 'fail' | 'unknown' | 'not applicable';
  readonly detail: string;
  readonly fix: string | null;
  readonly action?: unknown;
  readonly version_values?: readonly { readonly path: string; readonly current: string; readonly expected: string }[];
  readonly schema_check?: {
    readonly current: string; readonly expected: string; readonly exit_code: number | null;
    readonly outdated_files: readonly string[];
  };
}

export interface ReleaseReadinessDocument {
  readonly schema: 'steward.release_readiness/0.1';
  readonly project: string;
  readonly version: string;
  readonly tag: string;
  readonly previous: string | null;
  readonly state: 'ready' | 'not ready' | 'unknown';
  readonly items: readonly ReadinessItem[];
}

const string = { type: 'string' };
const nullableText = { type: ['string', 'null'] };
const validate = new Ajv({ ownProperties: true }).compile<ReleaseReadinessDocument>({
  type: 'object',
  required: ['schema', 'project', 'version', 'tag', 'previous', 'state', 'items'],
  properties: {
    schema: { const: 'steward.release_readiness/0.1' },
    project: string, version: string, tag: string, previous: nullableText,
    state: { enum: ['ready', 'not ready', 'unknown'] },
    items: {
      type: 'array',
      items: {
        type: 'object',
        required: ['id', 'title', 'state', 'detail', 'fix'],
        properties: {
          id: { enum: ['versions', 'changelog', 'gate', 'schemas', 'sprints', 'findings', 'worktree', 'tag', 'public-release', 'notices'] },
          title: string, state: { enum: ['pass', 'fail', 'unknown', 'not applicable'] }, detail: string, fix: nullableText,
          version_values: { type: 'array', items: { type: 'object', required: ['path', 'current', 'expected'],
            properties: { path: string, current: string, expected: string } } },
          schema_check: { type: 'object', required: ['current', 'expected', 'exit_code', 'outdated_files'],
            properties: { current: string, expected: string, exit_code: { type: ['integer', 'null'] },
              outdated_files: { type: 'array', items: string } } },
        },
      },
    },
  },
});

export function parseReleaseReadiness(stdout: string): ReleaseReadinessDocument | undefined {
  const parsed = parseJson(stdout, validate);
  return parsed.kind === 'valid' ? parsed.value : undefined;
}

export function readinessAction(item: ReadinessItem): TodayAction | undefined {
  const action = todayAction(item.action);
  return action?.kind === 'open_file' || action?.kind === 'run_check' || action?.kind === 'open_sprint' ? action : undefined;
}

const TITLES: Readonly<Record<string, string>> = {
  versions: 'Project version', changelog: 'Changelog', gate: 'Project checks', schemas: 'Schemas',
  sprints: 'Sprint work', findings: 'Review findings', worktree: 'Working tree', tag: 'Release tag',
  'public-release': 'Release settings', notices: 'Release notices',
};

function readinessFacts(item: ReadinessItem): string {
  if (item.id === 'versions' && item.version_values?.length) {
    return item.version_values.map(({ path, current, expected }) =>
      `${path} records version ${current}. The expected version is ${expected}.`).join('\n');
  }
  if (item.id === 'schemas' && item.schema_check) {
    const { current, expected, exit_code, outdated_files } = item.schema_check;
    return [`${current}. Expected result: ${expected}.`,
      ...(exit_code !== null ? [`The check exited with code ${exit_code}.`] : []),
      ...outdated_files.map((path) => `${path} needs to be regenerated.`),
    ].join('\n');
  }
  return item.detail;
}

export interface ReadinessProject {
  readonly root: string;
  readonly name: string;
  readonly read?: FullRead<ReleaseReadinessDocument>;
}

export function releaseReadinessNodes(inputs: readonly ReadinessProject[]): ViewNode[] {
  return inputs.flatMap(({ root, name, read }) => {
    const prefix = `${root}/release-readiness`;
    const source = RELEASE_READINESS_SOURCE;
    let children: ViewNode[];
    if (read?.kind !== 'ready') {
      const label = read?.kind === 'not-configured' ? 'Record a project version to see its release checklist.'
        : !read || read.kind === 'loading' ? 'Reading the release checklist…' : 'The release checklist could not be read.';
      children = [{ id: `${prefix}/note`, label, kind: 'release-readiness-note', root }];
    } else {
      const { doc } = read;
      const failed = doc.items.filter(({ state }) => state === 'fail');
      const unknown = doc.items.filter(({ state }) => state === 'unknown');
      const itemNode = (item: ReadinessItem): ViewNode => {
        const action = readinessAction(item);
        return {
          id: `${prefix}/item/${item.id}`, kind: 'release-readiness-item', root, code: item.id,
          label: TITLES[item.id] ?? 'Release check',
          description: item.state === 'fail' ? 'Needs attention' : item.state === 'unknown' ? 'Unknown' : undefined,
          details: readinessFacts(item),
          sprintTarget: action?.kind === 'open_sprint' ? sprintTarget(action.target) : undefined,
          contexts: action ? [action.kind] : undefined,
        };
      };
      const fold = (state: 'pass' | 'not applicable', label: string): ViewNode[] => {
        const rows = doc.items.filter((item) => item.state === state);
        return rows.length ? [{
          id: `${prefix}/${state}`, label: `${label} (${rows.length})`, kind: 'shell-section',
          children: rows.map(itemNode),
        }] : [];
      };
      children = [{
        id: `${prefix}/summary`, kind: 'release-readiness-summary', root,
        label: `${doc.version} · ${failed.length} ${failed.length === 1 ? 'blocker' : 'blockers'} · ${unknown.length} unknown`,
      }, ...failed.map(itemNode), ...unknown.map(itemNode), ...fold('pass', 'Passed'), ...fold('not applicable', 'Does not apply')];
    }
    return inputs.length === 1 ? children : [{
      id: prefix, kind: 'release-readiness-project', root, label: name, source, children, expanded: true,
    }];
  });
}
