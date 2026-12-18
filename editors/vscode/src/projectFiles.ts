import { readdir } from 'node:fs/promises';
import { join } from 'node:path';
import { unlinkedFile, unlinkedFolder } from './cli/paths';
import { PROFILE_ROWS, type TokensProfile } from './model/tokens';

export const MAX_WALKED = 20_000;

// `budget.truncated` is
// set when the entry limit stopped the walk.
export async function walk(root: string, base: string, out: Set<string>, budget: { left: number; truncated?: boolean }): Promise<void> {
  // The canonical root, when the walk's first folder is reached without a link.
  const top = await unlinkedFolder(root, '');
  if (!top || !await unlinkedFolder(root, base)) return;
  const stack: string[] = [base];
  while (stack.length) {
    if (budget.left <= 0) {
      budget.truncated = true;
      return;
    }
    const rel = stack.pop()!;
    const entries = await readdir(rel ? join(top, rel) : top, { withFileTypes: true }).catch(() => []);
    for (const entry of entries) {
      if (--budget.left <= 0) {
        budget.truncated = true;
        return;
      }
      if (entry.name === '.git') continue;
      const child = rel ? `${rel}/${entry.name}` : entry.name;
      if (entry.isDirectory()) stack.push(child);
      else if (entry.isFile()) out.add(child);
    }
  }
}


// T8 "Where it went": keep only the file rows that name a plain file inside this project, the same test a click on the
// row makes before it opens anything. The CLI resolves a relative path recorded in a log against the project it was
// asked about, so a session started in another folder (Codex keeps one log folder for every project) can name a file
// that is not here. Such a row could only warn on a click, so it is not shown. The category sizes are left as the CLI
// counted them. Only the rows the panel shows are kept (the largest first, as it orders them), so at most a few paths
// past the shown ones are checked on each refresh.
export async function profileInProject(root: string, doc: TokensProfile): Promise<TokensProfile> {
  const present = new Map<string, boolean>();
  const inProject = async (path: string) => {
    if (!present.has(path)) present.set(path, Boolean(await unlinkedFile(root, path)));
    return present.get(path)!;
  };
  const keep = async <T extends { path: string; bytes: number }>(rows: readonly T[], count: (row: T) => number) => {
    const kept: T[] = [];
    for (const row of [...rows].sort((a, b) => b.bytes - a.bytes || count(b) - count(a))) {
      if (kept.length >= PROFILE_ROWS) break;
      if (await inProject(row.path)) kept.push(row);
    }
    return kept;
  };
  return { ...doc, files: await keep(doc.files, (row) => row.reads), rereads: await keep(doc.rereads, (row) => row.count) };
}
