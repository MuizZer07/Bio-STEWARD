import Ajv from 'ajv';
import { WORKER_AVAILABILITY_SCHEMA } from '../model/workerAvailability';
import { commands } from './commands';
import { parseJson } from './output';
import type { CliRunner, RunResult } from './runner';

interface PublishedInterface {
  schema: 'steward.interface/1';
  interface_version: 1;
  tool_version: string;
  commands: Record<string, { argv?: string[]; schema?: string | null }>;
}

const ajv = new Ajv({ ownProperties: true });
const validatePublishedInterface = ajv.compile<PublishedInterface>({
  type: 'object',
  required: ['schema', 'interface_version', 'tool_version', 'commands'],
  properties: {
    schema: { const: 'steward.interface/1' },
    interface_version: { const: 1 },
    tool_version: { type: 'string' },
    commands: {
      type: 'object',
      additionalProperties: {
        type: 'object',
        properties: {
          argv: { type: 'array', items: { type: 'string', minLength: 1 } },
          schema: { type: ['string', 'null'] },
        },
      },
    },
  },
});

function publishedCommands(document: PublishedInterface): string[][] {
  return Object.entries(document.commands).map(([words, spec]) => [...words.split(' ').filter(Boolean), ...(spec.argv ?? [])]);
}

// T8: the CLI release that brought `tokens profile` and the 1.3 token trend views.
export const TOKENS_1_3 = '1.3.0';

const versions = /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([A-Za-z0-9.-]+))?(?:\+[A-Za-z0-9.-]+)?$/;

function parseVersion(value: string) {
  const match = versions.exec(value);
  return match && { numbers: match.slice(1, 4).map(Number), prerelease: match[4] };
}

export function compareVersions(left: string, right: string): number {
  const a = parseVersion(left);
  const b = parseVersion(right);
  if (!a || !b) throw new Error('Invalid CLI version');
  for (let i = 0; i < a.numbers.length; i++) {
    if (a.numbers[i] !== b.numbers[i]) return a.numbers[i] - b.numbers[i];
  }
  if (a.prerelease === b.prerelease) return 0;
  if (!a.prerelease || !b.prerelease) return a.prerelease ? -1 : 1;
  const leftParts = a.prerelease.split('.');
  const rightParts = b.prerelease.split('.');
  for (let i = 0; i < Math.min(leftParts.length, rightParts.length); i++) {
    const x = leftParts[i];
    const y = rightParts[i];
    if (x === y) continue;
    if (/^\d+$/.test(x)) return /^\d+$/.test(y) ? Number(x) - Number(y) : -1;
    if (/^\d+$/.test(y)) return 1;
    return x < y ? -1 : 1;
  }
  return leftParts.length - rightParts.length;
}

type Capabilities = {
  readonly checkReport: boolean;
  readonly explainJson: boolean;
  readonly digest: boolean;
  readonly initPreviewJson: boolean;
  readonly skillsInventory: boolean;
  readonly next: boolean;
  readonly taskBoard: boolean;
  readonly plans: boolean;
  readonly researchRecords: boolean;
  readonly studies: boolean;
  readonly recordPaths: boolean;
  readonly validationList: boolean;
  readonly publicationPath: boolean;
  readonly reviewStatus: boolean;
  readonly reviewImpact: boolean;
  readonly pendingJson: boolean;
  readonly authorizePrune: boolean;
  // CLI 1.4.0+: `authorize phone link` and `authorize receive` (terminal commands, not in the JSON interface).
  readonly passkeySigning: boolean;
  readonly decisionsJson: boolean;
  readonly timelineJson: boolean;
  readonly sprintStatusJson: boolean;
  readonly tokensJson: boolean;
  readonly notifications: boolean;
  readonly upgradeCheck: boolean;
  readonly nextBrief: boolean;
  readonly timelineEvents: boolean;
  readonly paperStatus: boolean;
  readonly talkStatus: boolean;
  readonly researchMap: boolean;
  readonly charts: boolean;
  readonly releaseReadiness: boolean;
  readonly sessionHistory: boolean;
  readonly sprintList: boolean;
  readonly tokensTrend: boolean;
  readonly workerAvailability: boolean;
  // T8 (CLI 1.3): `tokens profile`, and `tokens trend` by week, month, model and session with its headline.
  readonly tokensProfile: boolean;
  readonly tokensTrendPeriods: boolean;
};
type InterfaceFeatures =
  | { mode: 'full'; capabilities: Capabilities }
  | { mode: 'unreadable'; probe: 'interface' };

export type Detection =
  | ({ path: string; version: string; newerThanTested: boolean } & (InterfaceFeatures | { mode: 'too-old' }))
  | { path: string; mode: 'unreadable'; probe: 'version' }
  | { path: string; mode: 'failed'; result: Exclude<RunResult, { kind: 'completed' }> };

interface CliVersions {
  minimumCli: string;
  testedWithCli: string;
}

type ProbeRunner = Pick<CliRunner, 'cliPath' | 'run'>;

export class FeatureDetector {
  readonly #cache = new Map<string, Promise<InterfaceFeatures | Exclude<RunResult, { kind: 'completed' }>>>();

  constructor(private readonly versions: CliVersions) {}

  // Clear cached interface probes so a post-upgrade detection re-runs `steward interface --format json`.
  clear(): void {
    this.#cache.clear();
  }

  async detect(runner: ProbeRunner, signal?: AbortSignal): Promise<Detection> {
    const path = runner.cliPath;
    const result = await runner.run(commands.version(), { signal });
    if (result.kind !== 'completed' && result.kind !== 'unreadable') return { path, mode: 'failed', result };
    const version = result.kind === 'completed' && result.exitCode === 0
      ? /^steward\s+(\S+)$/.exec(result.stdout.trim())?.[1]
      : undefined;
    if (!version || !parseVersion(version)) return { path, mode: 'unreadable', probe: 'version' };

    const base = { path, version, newerThanTested: compareVersions(version, this.versions.testedWithCli) > 0 };
    if (compareVersions(version, this.versions.minimumCli) < 0) return { ...base, mode: 'too-old' };

    const key = JSON.stringify([path, version]);
    let probe = this.#cache.get(key);
    if (!probe) {
      probe = this.#detectInterface(runner, version, signal);
      this.#cache.set(key, probe);
    }
    const features = await probe;
    if ('kind' in features) {
      if (this.#cache.get(key) === probe) this.#cache.delete(key);
      return { path, mode: 'failed', result: features };
    }
    return { ...base, ...features };
  }

  async #detectInterface(runner: ProbeRunner, version: string, signal?: AbortSignal): Promise<InterfaceFeatures | Exclude<RunResult, { kind: 'completed' }>> {
    const result = await runner.run(commands.interface(), { signal });
    if (result.kind !== 'completed' && result.kind !== 'unreadable') return result;
    if (result.kind === 'completed' && result.exitCode === 0) {
      const published = parseJson(result.stdout, validatePublishedInterface);
      const parsed = published.kind === 'valid'
        ? { tool_version: published.value.tool_version, json_commands: publishedCommands(published.value) }
        : undefined;
      if (published.kind === 'valid' && parsed?.tool_version === version) {
        const availability = published.value.commands['agents status --availability'];
        const offers = (...prefix: string[]) => parsed.json_commands.some((args) =>
          args.length >= prefix.length && prefix.every((arg, index) => args[index] === arg));
        const tokensProfile = offers('tokens', 'profile', '--format', 'json');
        return {
          mode: 'full',
          capabilities: Object.freeze({
            checkReport: parsed.json_commands.some(([command, ...flags]) =>
              command === 'check' && !flags.includes('--digest-only')),
            explainJson: offers('explain'),
            digest: offers('check', '--digest-only'),
            initPreviewJson: offers('init', '--dry-run'),
            skillsInventory: offers('skills', 'list'),
            next: offers('next', '--format', 'json'),
            taskBoard: offers('task', 'board', '--format', 'json'),
            plans: offers('plans', '--format', 'json'),
            researchRecords: offers('research', 'list', '--format', 'json'),
            studies: offers('study', 'list', '--format', 'json'),
            recordPaths: offers('research', 'map', '--format', 'json'),
            validationList: offers('validation', 'list', '--format', 'json'),
            publicationPath: offers('path', '--format', 'json'),
            reviewStatus: offers('review', 'status', '--format', 'json'),
            reviewImpact: offers('review', 'impact', 'ROUND', '--format', 'json'),
            // The published interface enumerates JSON commands. Prune is terminal-only.
            authorizePrune: offers('authorize', 'prune') || compareVersions(version, '1.1.0') >= 0,
            passkeySigning: compareVersions(version, '1.4.0') >= 0,
            pendingJson: offers('authorize', 'pending', '--format', 'json'),
            decisionsJson: offers('decisions', '--format', 'json'),
            timelineJson: offers('timeline', '--format', 'json'),
            sprintStatusJson: offers('sprint', 'status', '--format', 'json'),
            tokensJson: offers('tokens', 'report', '--format', 'json'),
            notifications: offers('notifications'),
            upgradeCheck: offers('upgrade', '--check'),
            nextBrief: offers('next'),
            timelineEvents: offers('timeline', '--events'),
            paperStatus: offers('paper', 'status', '--format', 'json'),
            talkStatus: offers('talk', 'status', '--format', 'json'),
            researchMap: offers('research', 'map', '--format', 'json'),
            charts: offers('charts', '--format', 'json'),
            releaseReadiness: offers('release', 'readiness', 'VERSION', '--format', 'json') ||
              offers('release', 'readiness', '--format', 'json'),
            sessionHistory: offers('session', 'history', '--format', 'json'),
            sprintList: offers('sprint', 'list', '--format', 'json'),
            tokensTrend: offers('tokens', 'trend', '--format', 'json'),
            workerAvailability: availability?.schema === WORKER_AVAILABILITY_SCHEMA
              && availability.argv?.join(' ') === '--availability --format json',
            tokensProfile,
            // The interface lists commands, not the values of `--by`: the new groupings and the headline came in the
            // same release as `tokens profile` (1.3, T1 and T5), so either that command or the version says so.
            tokensTrendPeriods: tokensProfile || compareVersions(version, TOKENS_1_3) >= 0,
          }),
        };
      }
    }
    return { mode: 'unreadable', probe: 'interface' };
  }
}
