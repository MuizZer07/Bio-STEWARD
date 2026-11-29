// S7, E02: `npm run test:host` runs the host tests through `steward sprint serial` when the CLI offers it (one VS
// Code at a time across a sprint), and directly when it does not. Checked with `--dry-run`, which runs nothing but
// the probe, against stand-in `steward` programs.
import { strict as assert } from 'node:assert';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const extensionRoot = join(__dirname, '..', '..', '..');
const script = join(extensionRoot, 'scripts', 'host-serial.mjs');
const manifest = JSON.parse(readFileSync(join(extensionRoot, 'package.json'), 'utf8')) as { scripts: Record<string, string> };
const windows = process.platform === 'win32';

type Plan = { serial: boolean; reason: string; argv: string[] };

function plan(cli: string, env: Record<string, string> = {}): Plan {
  const run = spawnSync(process.execPath, [script, '--dry-run', '--cli', cli], {
    cwd: extensionRoot, encoding: 'utf8', env: { ...process.env, npm_execpath: '', ...env },
  });
  assert.equal(run.status, 0, run.stderr);
  return JSON.parse(run.stdout) as Plan;
}

describe('test:host through steward sprint serial (E02)', function () {
  let dir: string;
  let offers: string;
  let older: string;

  before(function () {
    if (windows) this.skip(); // the stand-in programs are shell scripts
    dir = mkdtempSync(join(tmpdir(), 'host-serial-'));
    offers = join(dir, 'steward-serial');
    older = join(dir, 'steward-older');
    // A CLI with `sprint serial`: its help exits 0. An older one rejects the subcommand with exit 2, as argparse does.
    writeFileSync(offers, '#!/bin/sh\n[ "$1 $2 $3" = "sprint serial --help" ] && { echo "usage: steward sprint serial"; exit 0; }\nexit 9\n', { mode: 0o700 });
    writeFileSync(older, '#!/bin/sh\necho "steward: invalid choice: \'serial\'" >&2\nexit 2\n', { mode: 0o700 });
  });

  after(() => {
    if (dir) rmSync(dir, { recursive: true, force: true });
  });

  it('keeps the tests themselves in test:host:direct, which test:host runs', () => {
    assert.equal(manifest.scripts['test:host'], 'node scripts/host-serial.mjs');
    assert.equal(manifest.scripts['test:host:direct'], 'npm run build && npm run compile:tests && vscode-test');
  });

  it('runs the tests under the serial lock when the CLI offers sprint serial', function () {
    const top = spawnSync('git', ['rev-parse', '--show-toplevel'], { cwd: extensionRoot, encoding: 'utf8' }).stdout.trim();
    if (!top || !existsSync(join(top, 'steward.toml'))) this.skip(); // outside this repository the lock has no project to belong to
    const chosen = plan(offers);
    assert.equal(chosen.serial, true);
    assert.deepEqual(chosen.argv, [offers, 'sprint', 'serial', '--repo', top, '--', 'npm', 'run', 'test:host:direct']);
    assert.ok(chosen.argv.every((arg) => arg !== '--yes'));
  });

  it('runs them directly when the CLI is older, missing, or the lock is turned off', () => {
    for (const [cli, reason] of [[older, /does not offer steward sprint serial/], [join(dir, 'missing'), /does not offer/]] as const) {
      const chosen = plan(cli);
      assert.equal(chosen.serial, false);
      assert.match(chosen.reason, reason);
      assert.deepEqual(chosen.argv, ['npm', 'run', 'test:host:direct']);
    }
    const off = plan(offers, { BIO_STEWARD_HOST_SERIAL: 'off' });
    assert.deepEqual([off.serial, off.reason], [false, 'BIO_STEWARD_HOST_SERIAL is off']);
  });

  it('runs npm\'s own program when npm started it', () => {
    const chosen = plan(older, { npm_execpath: '/opt/npm/bin/npm-cli.js' });
    assert.deepEqual(chosen.argv, [process.execPath, '/opt/npm/bin/npm-cli.js', 'run', 'test:host:direct']);
  });
});
