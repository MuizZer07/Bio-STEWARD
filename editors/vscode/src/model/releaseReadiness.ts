import Ajv from 'ajv';
import { parseJson } from '../cli/output';
import { fullProblem, type FullRead } from './full';
import type { ViewNode } from './views';

export const RELEASE_READINESS_SOURCE = 'steward release readiness --format json';
export const RELEASE_READINESS_EXITS = [0, 1, 3] as const;

interface ReadinessItem {
  readonly id: string;
  readonly title: string;
  readonly state: 'pass' | 'fail' | 'unknown' | 'not applicable';
  readonly detail: string;
  readonly fix: string | null;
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
        },
      },
    },
  },
});

export function parseReleaseReadiness(stdout: string): ReleaseReadinessDocument | undefined {
  const parsed = parseJson(stdout, validate);
  return parsed.kind === 'valid' ? parsed.value : undefined;
}

const commandFixes: Readonly<Partial<Record<string, RegExp>>> = Object.freeze({
  gate: /^steward check(?: --summary)?$/,
  schemas: /^python tools\/regenerate_schemas\.py(?: --check)?$/,
  sprints: /^steward sprint status [A-Za-z0-9][A-Za-z0-9._-]*$/,
  worktree: /^git (?:init|status)$/,
  tag: /^git (?:tag --list|show --no-patch v[A-Za-z0-9][A-Za-z0-9._+-]*)$/,
  // The panel never runs `release publish`, not even a dry run (RELEASE_v0.27.0_SPEC B02): such a fix is shown only.
  'public-release': /^steward release status$/,
  notices: /^(?:git tag --list|steward exchange announce v[A-Za-z0-9][A-Za-z0-9._+-]*)$/,
});

export function readinessFix({ id, fix }: ReadinessItem): 'file' | 'command' | undefined {
  // The CLI gives a string, with the fix's kind determined by the checklist item.
  if (!fix || /\p{Cc}|\p{Cf}|\p{Zl}|\p{Zp}/u.test(fix)) return;
  if (id === 'versions' || id === 'changelog' || id === 'findings') {
    if (!/[\\:]/.test(fix) && fix.split('/').every((part) =>
      part && part !== '.' && part !== '..' && part.toLowerCase() !== '.git')) return 'file';
    return;
  }
  return commandFixes[id]?.test(fix) ? 'command' : undefined;
}

export interface ReadinessProject {
  readonly root: string;
  readonly name: string;
  readonly supported: boolean;
  readonly read?: FullRead<ReleaseReadinessDocument>;
}

export function releaseReadinessNodes(inputs: readonly ReadinessProject[]): ViewNode[] {
  return inputs.flatMap(({ root, name, supported, read }) => {
    const prefix = `${root}/release-readiness`;
    const source = RELEASE_READINESS_SOURCE;
    const note = (label: string): ViewNode => ({
      id: `${prefix}/note`, kind: 'release-readiness-note', root, label, source, next: 'Refresh Release Readiness after updating the project or CLI.',
    });
    let children: ViewNode[];
    if (!supported) {
      children = [note('Release Readiness needs a CLI that offers steward release readiness (0.27 or newer).')];
    } else if (read?.kind === 'not-configured') {
      children = [note('Configure the project and record its release version, then refresh Release Readiness.')];
    } else if (read?.kind !== 'ready') {
      children = [note(fullProblem(read?.kind ?? 'none', source))];
    } else {
      const { doc } = read;
      // The CLI schema defines a fixed checklist order. The items have no dates.
      children = [{
        id: `${prefix}/summary`, kind: 'release-readiness-summary', root, label: doc.tag, description: doc.state,
        details: doc.previous ? `Previous tag: ${doc.previous}` : undefined, source,
        next: 'Review the checklist below and refresh Release Readiness after changes.',
      }, ...doc.items.map((item): ViewNode => {
        const action = readinessFix(item);
        return {
          id: `${prefix}/item/${item.id}`, kind: 'release-readiness-item', root, code: item.id,
          label: item.title, description: [item.state, item.fix].filter(Boolean).join(' · '),
          details: item.detail, tooltip: item.detail, source,
          contexts: action ? [action] : undefined,
          next: action === 'file' ? 'Open Fix File' : action === 'command' ? 'Copy Fix Command' : 'Review the checklist.',
        };
      })];
    }
    return inputs.length === 1 ? children : [{
      id: prefix, kind: 'release-readiness-project', root, label: name, source, children, expanded: true,
    }];
  });
}
