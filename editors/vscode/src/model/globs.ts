export function escapesRoot(pattern: string): boolean {
  return pattern.startsWith('/') || /^[A-Za-z]:[\\/]/.test(pattern) || pattern.includes('\\') || pattern.split('/').includes('..');
}

export function globRegExp(pattern: string): RegExp {
  let out = '';
  for (let i = 0; i < pattern.length;) {
    if (pattern.startsWith('**/', i)) {
      out += '(?:[^\\n]*/)?';
      i += 3;
    } else if (pattern.startsWith('**', i)) {
      out += '[^\\n]*';
      i += 2;
    } else if (pattern[i] === '*') {
      out += '[^/]*';
      i += 1;
    } else if (pattern[i] === '?') {
      out += '[^/]';
      i += 1;
    } else {
      const point = String.fromCodePoint(pattern.codePointAt(i) ?? 0);
      out += point.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&');
      i += point.length;
    }
  }
  // As Python's `re` without DOTALL (CLI 0.20.6 `fsutil._glob_regex`): `.` stops at a line break only, and `[^/]`
  // is one code point (U09).
  return new RegExp(`^${out}$`, 'u');
}

export function globMatch(path: string, pattern: string): boolean {
  return globRegExp(pattern).test(path);
}

// The folder a glob's matches all sit under (its segments before the first wildcard), so only that folder is walked.
export function globBase(pattern: string): string {
  const parts = pattern.split('/');
  const fixed: string[] = [];
  for (const part of parts.slice(0, -1)) {
    if (/[*?]/.test(part)) break;
    fixed.push(part);
  }
  return fixed.join('/');
}

