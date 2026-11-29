// @ts-check
import js from '@eslint/js';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  // media/pdf/pdfjs/ holds pdf.js as the build copies it from the pinned pdfjs-dist (not this project's code).
  { ignores: ['dist/**', 'out/**', 'node_modules/**', '.vscode-test/**', '.cli/**', 'media/pdf/pdfjs/**'] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    // N03: the PDF viewer's page script runs in a webview (a browser module), not in Node.
    files: ['media/pdf/viewer.js'],
    languageOptions: {
      sourceType: 'module',
      globals: {
        acquireVsCodeApi: 'readonly', document: 'readonly', window: 'readonly', URL: 'readonly', Worker: 'readonly', Blob: 'readonly',
        IntersectionObserver: 'readonly', requestAnimationFrame: 'readonly',
      },
    },
  },
  {
    files: ['**/*.mjs'],
    languageOptions: {
      globals: { process: 'readonly', console: 'readonly' },
    },
  },
  {
    rules: {
      eqeqeq: ['error', 'always'],
      'no-eval': 'error',
      'no-implied-eval': 'error',
      'no-new-func': 'error',
    },
  },
);
