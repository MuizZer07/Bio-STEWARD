import { createHash } from 'node:crypto';

// The one style block of the script-free webviews (AH25). It is static, so the policy allows it by its SHA-256
// hash: a page's HTML stays the same while its content does, and the Approvals page keeps its generation (and its
// card links) across redraws that change nothing.
const STYLE = `
  body { background: var(--vscode-editor-background); color: var(--vscode-editor-foreground); overflow-wrap: anywhere; }
  pre { white-space: pre-wrap; }
  mark { background: var(--vscode-editor-findMatchHighlightBackground); color: inherit;
    outline: 1px solid var(--vscode-editor-findMatchHighlightBorder, var(--vscode-contrastActiveBorder, transparent)); }
  section { border: 1px solid var(--vscode-panel-border, var(--vscode-contrastBorder, transparent));
    border-radius: 4px; padding: 0.75rem; margin-block: 0.75rem; }
  img { max-width: 100%; height: auto; }
  .action { display: inline-block; padding: 4px 10px; background: var(--vscode-button-background);
    color: var(--vscode-button-foreground); border: 1px solid var(--vscode-contrastBorder, transparent); text-decoration: none; }
  .action:hover { background: var(--vscode-button-hoverBackground); color: var(--vscode-button-foreground); }
  a:focus-visible { outline: 2px solid var(--vscode-focusBorder); outline-offset: 2px; }
`;
const STYLE_HASH = `sha256-${createHash('sha256').update(STYLE, 'utf8').digest('base64')}`;

export function scriptFreeStyle(images = false): string {
  const imagePolicy = images ? ' img-src data:;' : '';
  return `<meta http-equiv="Content-Security-Policy" content="default-src 'none';${imagePolicy} base-uri 'none'; form-action 'none'; style-src '${STYLE_HASH}'">
<style>${STYLE}</style>`;
}
