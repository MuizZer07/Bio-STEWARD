#!/usr/bin/env node
// `npm run test:host` (S7, E02): the host tests, one VS Code at a time. When the CLI offers `steward sprint serial`
// (CLI 1.0), the tests run under its serial lock: the sprint-wide one inside a sprint (the lock the dispatcher takes
// for `serial = true` checks), a repository-wide one outside. Without it, they run directly, as before.
//
// The CLI: the pinned one of `npm run cli:install` (.cli/), else `steward` on PATH. It is used for the lock only; the
// tests themselves run the pinned CLI (rule G2). Nothing here passes --yes, signs or makes a network call.
//
//   node scripts/host-serial.mjs              run the host tests (`npm run test:host:direct`), through the lock if offered
//   node scripts/host-serial.mjs --dry-run    print the plan as JSON and run nothing
//   node scripts/host-serial.mjs --cli PATH   use this steward program for the lock
//
// BIO_STEWARD_HOST_SERIAL=off runs the tests directly.
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { screenRefusal } from './screen-guard.mjs';

const extensionRoot = join(dirname(fileURLToPath(import.meta.url)), '..');
const windows = process.platform === 'win32';
const args = process.argv.slice(2);
const option = (name) => (args.includes(name) ? args[args.indexOf(name) + 1] : undefined);
const dryRun = args.includes('--dry-run');

// The command that runs the tests: npm's own program when npm started this script, else `npm` on PATH.
const npmExec = process.env.npm_execpath;
const inner = npmExec && /\.(c?js|mjs)$/.test(npmExec)
  ? [process.execPath, npmExec, 'run', 'test:host:direct']
  : [windows ? 'npm.cmd' : 'npm', 'run', 'test:host:direct'];

function stewardProgram() {
  const given = option('--cli');
  if (given) return given;
  const pinned = join(extensionRoot, '.cli', windows ? 'Scripts' : 'bin', windows ? 'steward.exe' : 'steward');
  return existsSync(pinned) ? pinned : 'steward';
}

// Whether this CLI has `sprint serial`: its help exits 0 (an older CLI rejects the subcommand with exit 2).
function offersSerial(cli) {
  const probe = spawnSync(cli, ['sprint', 'serial', '--help'], { encoding: 'utf8', timeout: 30_000 });
  return probe.status === 0 && /serial/.test(probe.stdout ?? '');
}

// The repository the lock belongs to: the git top level holding the extension, when it is a steward project.
function repository() {
  const top = spawnSync('git', ['rev-parse', '--show-toplevel'], { cwd: extensionRoot, encoding: 'utf8', timeout: 30_000 });
  const path = top.status === 0 ? top.stdout.trim() : '';
  return path && existsSync(join(path, 'steward.toml')) ? path : undefined;
}

function plan() {
  if (/^(off|0|no|false)$/i.test(process.env.BIO_STEWARD_HOST_SERIAL ?? '')) {
    return { serial: false, reason: 'BIO_STEWARD_HOST_SERIAL is off', argv: inner };
  }
  const cli = stewardProgram();
  if (!offersSerial(cli)) return { serial: false, reason: `${cli} does not offer steward sprint serial`, argv: inner };
  const repo = repository();
  if (!repo) return { serial: false, reason: 'the extension is not inside a git repository with a steward.toml', argv: inner };
  return { serial: true, reason: 'steward sprint serial is offered', argv: [cli, 'sprint', 'serial', '--repo', repo, '--', ...inner] };
}

const chosen = plan();
if (dryRun) {
  console.log(JSON.stringify(chosen));
  process.exit(0);
}
const refusal = screenRefusal();
if (refusal) {
  console.error(refusal);
  process.exit(2);
}
console.log(chosen.serial
  ? 'test:host: running through steward sprint serial (one VS Code at a time)'
  : `test:host: running directly (${chosen.reason})`);
const [program, ...rest] = chosen.argv;
const run = spawnSync(program, rest, { cwd: extensionRoot, stdio: 'inherit' });
if (run.error) {
  console.error(`test:host: ${program}: ${run.error.message}`);
  process.exit(1);
}
process.exit(run.status ?? 1);
