// 1.4.0 (D0): host tests never open windows on a developer's Mac. Nothing here starts VS Code.
import { strict as assert } from 'node:assert';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const extensionRoot = join(__dirname, '..', '..', '..');
const guard = join(extensionRoot, 'scripts', 'screen-guard.mjs');

function refusal(platform: string, env: Record<string, string>, tty: boolean): string {
  const code = `import { screenRefusal } from ${JSON.stringify(guard)};`
    + `process.stdout.write(screenRefusal(${JSON.stringify(platform)}, ${JSON.stringify(env)}, ${tty}) ?? '')`;
  const run = spawnSync(process.execPath, ['--input-type=module', '-e', code], { encoding: 'utf8' });
  assert.equal(run.status, 0, run.stderr);
  return run.stdout;
}

describe('the host tests never take the screen (D0)', () => {
  it('refuses on macOS and names the container script', () => {
    assert.match(refusal('darwin', {}, true), /refused on macOS[\s\S]*tools\/host_tests_docker\.sh/);
  });

  it('accepts the override only from a terminal', () => {
    const env = { BIO_STEWARD_HOST_TESTS_ON_MY_SCREEN: 'yes' };
    assert.equal(refusal('darwin', env, true), '');
    assert.match(refusal('darwin', env, false), /refused/);
  });

  it('runs on Linux, where the container and CI are', () => {
    assert.equal(refusal('linux', {}, false), '');
  });

  it('guards both ways of starting the tests, before anything is prepared', () => {
    const config = readFileSync(join(extensionRoot, '.vscode-test.mjs'), 'utf8');
    assert.ok(config.indexOf('screenRefusal()') > 0 && config.indexOf('screenRefusal()') < config.indexOf('mkdtempSync(join(shortTmp'));
    const serial = readFileSync(join(extensionRoot, 'scripts', 'host-serial.mjs'), 'utf8');
    assert.ok(serial.lastIndexOf('screenRefusal()') < serial.lastIndexOf('spawnSync(program'));
  });
});
