# Third-party notices for Bio-STEWARD for VS Code

The extension is licensed under MIT (see [LICENSE](LICENSE)). Its bundle (`dist/extension.js`) includes the
following packages, each under its own licence. The exact versions are in `package-lock.json`.

| Package | Version | Licence | Why |
|---|---|---|---|
| ajv | 8.20.0 | MIT | JSON Schema validation of the CLI's output |
| fast-deep-equal | 3.1.3 | MIT | dependency of ajv |
| fast-uri | 3.1.9 | BSD-3-Clause | dependency of ajv |
| json-schema-traverse | 1.0.0 | MIT | dependency of ajv |
| require-from-string | 2.0.2 | MIT | dependency of ajv |

The built-in PDF viewer also ships, outside the bundle, these files of one more package, unchanged:

| Package | Version | Licence | Files | Why |
|---|---|---|---|---|
| pdfjs-dist | 6.5.438 | Apache-2.0 | `media/pdf/pdfjs/pdf.min.mjs`, `media/pdf/pdfjs/pdf.worker.min.mjs`, and its licence as `media/pdf/pdfjs/LICENSE` | pdf.js (Mozilla) draws the pages of a PDF in the viewer's webview; only its core library and worker are shipped, not its viewer, sandbox, fonts or wasm |

The build copies them from `node_modules/pdfjs-dist` (`esbuild.mjs`), and `npm ci` reproduces that version from
`package-lock.json`.

The development tools (TypeScript, esbuild, ESLint, mocha, the VS Code test runner, `@vscode/vsce` and their
dependencies) build and test the extension and are not distributed with it.

The extension does not include the `steward` CLI. It runs the copy the user installed, which carries its own
notices (the repository's `THIRD_PARTY_NOTICES.md`).

Checks package metadata only; this is not legal advice.
