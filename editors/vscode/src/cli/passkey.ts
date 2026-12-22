// 1.4.1 of the extension line (CLI 1.4.0+): signing a waiting request with a passkey. The CLI makes the link
// (`authorize phone link`), the signing page makes the code, and the CLI checks the code (`authorize receive`).
// The extension only carries the two between them, and checks that the link holds the request the card shows.
import { createHash } from 'node:crypto';

const LINK = /^(https:\/\/[^\s#?]+)#s=([A-Za-z0-9_-]+)$/;
const CODE = /^SP1\.[A-Za-z0-9_-]{120,8000}$/;

export interface PasskeyLink {
  // The whole address, request included.
  readonly url: string;
  // The signing page alone, to name it in the dialog.
  readonly page: string;
}

// The one link in what `steward authorize phone link NONCE` printed, when it is a plain https address and the
// request inside it has the SHA-256 the card shows. Anything else is no link.
export function parsePhoneLink(stdout: string, sha256: string): PasskeyLink | undefined {
  const found = stdout.split(/\r?\n/).map((line) => line.trim()).filter((line) => line.startsWith('https://'));
  if (found.length !== 1) return undefined;
  const match = LINK.exec(found[0]);
  if (!match) return undefined;
  let page: URL;
  try { page = new URL(match[1]); } catch { return undefined; }
  if (page.protocol !== 'https:' || page.username || page.password || page.port || page.search || page.hash
    || page.href !== match[1]) return undefined;
  const data = Buffer.from(match[2], 'base64url');
  // Four bytes of time, then the request file's bytes.
  if (data.length <= 4 || createHash('sha256').update(data.subarray(4)).digest('hex') !== sha256) return undefined;
  return Object.freeze({ url: found[0], page: match[1] });
}

// The code the signing page shows, as pasted: spaces and line breaks removed. Undefined when it is not one.
export function signingCode(text: unknown): string | undefined {
  if (typeof text !== 'string') return undefined;
  const code = text.replace(/\s+/g, '');
  return CODE.test(code) ? code : undefined;
}

// The request a signing code is for: the first 16 bytes of the code are the request's nonce.
export function codeNonce(code: string): string | undefined {
  const whole = signingCode(code);
  return whole ? Buffer.from(whole.slice(4), 'base64url').subarray(0, 16).toString('hex') : undefined;
}

// What the command-line tool said, for a message: the first lines, without control characters.
export function toolWords(text: string): string {
  return text.replace(/\r?\n/g, ' ').replace(/[\p{Cc}\p{Bidi_Control}]/gu, '').replace(/^steward: /, '').trim().slice(0, 400);
}
