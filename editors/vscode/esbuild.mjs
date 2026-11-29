// Bundles the extension into dist/extension.js (CommonJS, Node, `vscode` left external).
// `node esbuild.mjs --production` minifies and drops source maps, for `vsce package`.
//
// N03 (STW-062): the built-in PDF viewer loads pdf.js in its webview, never in the extension host. The build copies
// pdf.js's core and worker (the minified builds of the pinned `pdfjs-dist`, unchanged) and its licence into
// media/pdf/pdfjs/, which is not committed. Nothing else of pdfjs-dist (the viewer UI, the sandbox, fonts, wasm) is
// copied.
import { copyFileSync, mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';

const production = process.argv.includes('--production');
const here = dirname(fileURLToPath(import.meta.url));

const PDFJS_FILES = ['build/pdf.min.mjs', 'build/pdf.worker.min.mjs', 'LICENSE'];

function copyPdfjs() {
  const source = join(here, 'node_modules', 'pdfjs-dist');
  const pinned = JSON.parse(readFileSync(join(here, 'package.json'), 'utf8')).devDependencies['pdfjs-dist'];
  const { version } = JSON.parse(readFileSync(join(source, 'package.json'), 'utf8'));
  if (version !== pinned) throw new Error(`pdfjs-dist ${version} is installed, ${pinned} is pinned: run npm ci`);
  const target = join(here, 'media', 'pdf', 'pdfjs');
  mkdirSync(target, { recursive: true });
  for (const file of PDFJS_FILES) copyFileSync(join(source, file), join(target, file.split('/').pop()));
}

copyPdfjs();
await build({
  entryPoints: ['src/extension.ts'],
  outfile: 'dist/extension.js',
  bundle: true,
  format: 'cjs',
  platform: 'node',
  target: 'node20',
  external: ['vscode'],
  minify: production,
  sourcemap: !production,
  sourcesContent: false,
  legalComments: 'linked',
  logLevel: 'info',
});
