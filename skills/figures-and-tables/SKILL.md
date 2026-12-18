---
name: figures-and-tables
description: Build every figure and table with a declared script from declared inputs, record the build, and keep displays cited and current. Use when making or changing a figure or table.
---

# Figures and tables

Start by saying in one line that you are using this skill and why.

A figure or table is evidence only if anyone can rebuild it from data. Each display is declared in the paper's
`displays.toml` with the script that builds it, the files it reads and the label the text cites; a lock records the
build, so a later change to the data or the script shows the display as stale.

## 1. Declare the display
```toml
schema = "steward.displays/0.1"
[displays.auroc_by_method]
kind   = "figure"                          # figure | table
output = "paper/figures/auroc.pdf"         # paths from the repository root
script = "analysis/plot_auroc.py"
inputs = ["results/metrics.json"]          # every file the script reads
params = { seed = 1 }                      # settings that change the output
label  = "fig:auroc"                       # the label the text cites
```

## 2. Build it with a script, then record
- Write the script with the project's own tools (matplotlib, seaborn, ggplot2, pgfplots, TikZ). steward does not
  plot.
- The script reads only the declared inputs and writes only the output. Never edit the output by hand.
- Numbers drawn in the artwork come from the same result files as the text (see `number-crosscheck`).
- After building: `steward paper displays --record` (writes `displays.lock` with script, input and output hashes).

## 3. Use it in the paper
- Include it (`\includegraphics{figures/auroc}` or `\input{tables/auroc}`) inside a figure or table environment with
  `\label{fig:auroc}`, and cite it (`Figure~\ref{fig:auroc}`) where its claim is made.
- One message per display; legible at print size (8 pt minimum); colour-blind-safe palette; no number shown
  twice across text, figure and table; no internal names or versions in artwork.

## 4. Check
`steward check paper --summary` runs **R-11** `paper.displays`:
- FAIL: the script or an input changed since the output was recorded (stale), a script is missing, the manifest is
  invalid, or (final mode) a figure is included with no manifest entry;
- INCOMPLETE: an output or input is missing, a display is not cited or not included, the build is not recorded, or
  (draft mode) a figure is unregistered.

After data or code changes: rebuild, inspect the new display, `--record`, re-read the sentences that describe it.

## Limits
The lock shows what was declared at build time; it cannot show that the script produced the file. Recording without
rebuilding defeats it: rebuild first.

## High-priority defaults for every document and presentation
- Printed text is at least 8 pt at the placed width; titles and key quantities are larger. Size panels to their content, removing dead space or using it for meaningful legends or insets.
- Make figures and captions self-contained: identify panel messages, axes, symbols, colour keys and every abbreviation and panel letter. Interpret figures in the body without repeating their captions.
- Use meaningful icons, data marks, circles, timelines, diamonds and other shapes as appropriate. Colour-code and label equation terms, matching them to the figure; illustrate key equations when useful.
- Let LaTeX figures and tables float using plain environments; avoid placement specifiers, forcing packages and `\FloatBarrier`.
- Run `steward paper figures --check FILE...` on each changed PDF and the LaTeX document before handover; report measured results and UNKNOWN checks. Resolve FAIL before reporting ready.

## Living technical and research draft
When asked to write or update the technical and research draft, maintain one master document. Use a dated, numbered status box declaring scope and development-result status; research problem, questions and intended/demonstrated contributions; cited prior work and verified/unverified novelty gaps; data, method and inference; evaluation including negative and inconclusive results; statistical assumptions and limitations; generalizability, biological validation, competitors and required/optional ablations; publication strategy and minimum meaningful deliverable; development and evidence roadmaps with decision gates; glossary and bibliography. Use completed, supported, negative, inconclusive, pending and proposed as status words.

Preserve previous content and negative findings, increment the draft number and record changes. Trace numbers to recorded results, define cited bibliography keys and cite all entries. Mark every proposed experiment or method change as requiring separate approval. Drafting never changes code, contracts, thresholds or frozen artifacts, opens sealed or held-out data, or runs experiments. Apply the figure standards above, configure `[paper.research_draft]` and check R-96.

Start a new draft from the bundled `research-draft.tex` template, filling its date, scope and recorded evidence. Use the existing draft when one is present.
