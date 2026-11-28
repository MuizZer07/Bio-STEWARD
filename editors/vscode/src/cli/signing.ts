// P5 (design v0.8 §2 – §3; RELEASE_v0.24.0_SPEC V03): the signing flow's one write path.
//
// The extension never signs. After the person accepts the modal confirmation of a card's ✍ Sign (and, for the
// high-stakes actions, types the action's name), it runs the CLI's signing command as the process of a dedicated,
// visible terminal:
// - With CLI 0.24.0 and later (`authorize pending --format json` gives `sign_argv` / `sign_command`):
//   `steward authorize sign <nonce> --expect-sha256 <sha256> --repo ROOT`, bound to the exact payload bytes shown.
//   The CLI checks `--expect-sha256` before signing and refuses if anything changed; the key's own prompt completes it.
// - With an older CLI (0.20.6 – 0.23.x): `steward authorize sign-pending --repo ROOT`, where the CLI prints each
//   waiting payload and asks before each signature.
//
// What this module holds, and why it is safe:
// - Neither command is an `Invocation`, so the background runner (src/cli/runner.ts) refuses it: `isAllowed` knows
//   only what src/cli/commands.ts built.
// - The flags are fixed (`authorize sign <32-hex> --expect-sha256 <64-hex> --repo ROOT`, or `authorize sign-pending
//   --repo ROOT`). Nothing here can add another; the CLI's flag that skips its question is never written in this
//   extension's source.
// - No shell runs it and no text is sent to any terminal: the terminal's process is the CLI itself, so nothing can
//   be typed after it, and a path cannot be read as shell syntax.
// - No key is read and no file is opened here.
import { isAbsolute } from 'node:path';

// The CLI arguments before `--repo ROOT` (CLI 0.20.6 `authorize sign-pending`, and CLI 0.24.0 `authorize sign`).
const SIGN_PENDING: readonly string[] = Object.freeze(['authorize', 'sign-pending']);
const NONCE = /^[0-9a-f]{32}$/;
const SHA256 = /^[0-9a-f]{64}$/;

// Any control character (line breaks, tabs, escape, DEL and the C1 range).
const CONTROL = /\p{Cc}/u;

export const isSha256 = (value: unknown): value is string => typeof value === 'string' && SHA256.test(value);

function absolute(value: string, what: string): string {
  if (typeof value !== 'string' || !isAbsolute(value) || CONTROL.test(value)) throw new Error(`Invalid ${what} for the signing command`);
  return value;
}

function validNonce(value: string): string {
  if (typeof value !== 'string' || !NONCE.test(value)) throw new Error('Invalid nonce for the signing command');
  return value;
}

function validSha256(value: string): string {
  if (!isSha256(value)) throw new Error('Invalid SHA-256 for the signing command');
  return value;
}

// POSIX single quotes, as src/ui/skills.ts shows a command line (macOS, Linux and WSL only, VX10). Display only.
function quote(part: string): string {
  return /^[\w./:=,-]+$/.test(part) ? part : `'${part.replaceAll("'", "'\\''")}'`;
}

// The arguments after the program (older CLI): `authorize sign-pending --repo ROOT`.
export function signingArgs(root: string): readonly string[] {
  return Object.freeze([...SIGN_PENDING, '--repo', absolute(root, 'project root')]);
}

// The CLI's own argument vector for signing one waiting payload of this project (CLI 0.24.0 `authorize.sign_argv`).
export function expectedCliSignArgv(nonce: string, sha256: string): readonly string[] {
  return Object.freeze(['steward', 'authorize', 'sign', validNonce(nonce), '--expect-sha256', validSha256(sha256)]);
}

// Whether a JSON pending item's `sign_argv` and `sign_command` match the exact hash-bound command for this payload.
export function matchesCliSignCommand(signArgv: readonly string[] | null | undefined, signCommand: string | null | undefined,
  nonce: string, sha256: string): boolean {
  if (!NONCE.test(nonce) || !SHA256.test(sha256) || !Array.isArray(signArgv) || typeof signCommand !== 'string') return false;
  const expected = expectedCliSignArgv(nonce, sha256);
  return signArgv.length === expected.length && signArgv.every((part, i) => part === expected[i])
    && signCommand === expected.join(' ');
}

// The arguments after the program (CLI 0.24.0+): `authorize sign <nonce> --expect-sha256 <sha256> --repo ROOT`.
export function boundSigningArgs(nonce: string, sha256: string, root: string): readonly string[] {
  return Object.freeze(['authorize', 'sign', validNonce(nonce), '--expect-sha256', validSha256(sha256), '--repo', absolute(root, 'project root')]);
}

export interface SigningCommand {
  // The terminal's process: the CLI the extension found, by its absolute path.
  readonly program: string;
  readonly args: readonly string[];
  // The same command as one line, to show the person and to log.
  readonly line: string;
  // The CLI's own `sign_command` when bound to a JSON item (CLI 0.24.0+).
  readonly cliCommand?: string;
}

export function signingCommand(cli: string, root: string): SigningCommand {
  const program = absolute(cli, 'CLI path');
  const args = signingArgs(root);
  return Object.freeze({ program, args, line: [program, ...args].map(quote).join(' ') });
}

export function boundSigningCommand(cli: string, nonce: string, sha256: string, root: string): SigningCommand {
  const program = absolute(cli, 'CLI path');
  const args = boundSigningArgs(nonce, sha256, root);
  const cliCommand = expectedCliSignArgv(nonce, sha256).join(' ');
  return Object.freeze({ program, args, line: [program, ...args].map(quote).join(' '), cliCommand });
}

// The signing terminal's whole environment (U08's first high finding). The terminal is opened with `strictEnv: true`
// and this object, so VS Code adds nothing: neither a workspace's `terminal.integrated.env.*` settings nor another
// extension's environment collection (a workspace interpreter's PATH, for example) reach the CLI. The variables come
// from the extension host's own environment, which is the user's (a repository's settings cannot change it), without
// VS Code's and Electron's internal ones. TERM is set because no shell sets it here.
const INTERNAL = /^(?:VSCODE_|ELECTRON_)/;

export function signingEnvironment(host: Readonly<Record<string, string | undefined>>): Readonly<Record<string, string>> {
  const env: Record<string, string> = {};
  for (const [key, value] of Object.entries(host)) {
    if (typeof value !== 'string' || INTERNAL.test(key) || CONTROL.test(key) || key.includes('=') || !key) continue;
    if (value.includes('\0')) continue;
    env[key] = value;
  }
  env.TERM = 'xterm-256color';
  return Object.freeze(env);
}
