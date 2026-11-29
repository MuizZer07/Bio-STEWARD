import { readFileSync } from 'node:fs';
import { join } from 'node:path';

export const { bioSteward: cliVersions } = JSON.parse(readFileSync(join(__dirname, '..', '..', '..', 'package.json'), 'utf8')) as {
  bioSteward: { minimumCli: string; testedWithCli: string };
};
