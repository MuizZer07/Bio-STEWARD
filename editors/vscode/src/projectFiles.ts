import { readdir } from 'node:fs/promises';
import { join } from 'node:path';
import { unlinkedFolder } from './cli/paths';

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

