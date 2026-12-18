# Check performance, document quality and adoption

## Check budgets

`steward check --rule R-37` evaluates the rule and its required prerequisites. Full checks reuse the repository walk and R-37 caches sealed dataset hashes for that run. `steward check --max-seconds 60` bounds a check on POSIX. Configure a default with `[check] max_seconds = 60`. Long checks print progress to stderr. When a budget expires, the command exits 2 with INCOMPLETE and identifies the rule or report assembly. A timed-out JSON invocation returns a versioned error document; rerun with a suitable budget to generate a complete report.

## Figure and draft checks

`steward paper figures --check figures/plot.pdf paper/main.tex` runs the standalone quality checks with defaults. Enable R-95 for configured LaTeX documents:

```toml
[paper.figures]
min_pt = 8
max_empty = 0.30
max_repeat_words = 12
text_width_pt = 345
cell_inches = 0.5
min_caption_words = 12
```

The default placed width is 345 pt; set it for the actual document layout. Common literal `includegraphics` width options are supported. Pypdf provides vector font data, optional `pdftotext` supplies word bounds and optional `pdftoppm` plus Pillow measures empty grid cells. Poppler executables are invoked externally and are not bundled. Missing tools, unreadable PDFs and unsupported measurements give UNKNOWN. Figures with text overlap, overflow or undersize text fail; captions, caption repetition and empty cells report incomplete. Shape variety is advisory. These deterministic checks cover the identified measurements; inspect the finished document for visual and scientific meaning.

```toml
[paper.research_draft]
path = "research/draft.tex"
results = ["results", "development"]
```

R-96 checks headings, status/version, roadmap and evaluation status words, citations, proposal markers, and advisory number matches to configured records. The draft-number check is a pre-commit check: it compares the working copy with the draft committed at `HEAD`, so run it before committing a changed draft; a change already committed without a new draft number is not reported afterwards. The bundled draft template gives the default headings; set `sections` to customize names. Both checks are advisory to the default gate, and may be required by a configured named gate. Standalone figure checks exit nonzero for incomplete, unknown or failed measurements.

## Adoption pilot

`steward adoption explain run-recording` works outside a project. `steward adoption status --from 2026-01-01 --to 2026-02-01` assesses an explicit half-open UTC window from local declarations in `.steward/adoption.jsonl`. A declaration is one JSON line, for example:

```json
{"schema":"steward.adoption_declaration/0.1","id":"decl-1","toolkit_version":"1.2.0","capability":"run-recording","from":"2026-01-01","to":"2026-02-01","applicability":"applicable","runs":["eligible-run-id"]}
```

Use the actual installed version. Only select eligible research runs; a run with a verified start and terminal outcome can provide evidence even when the workload failed. Older records without version provenance cannot establish version-specific observed use. Add `reported_use`, or `disposition: deferred` with a reason and review condition, as applicable. A correction names its predecessor in `supersedes`. Use `--share --capability run-recording` to preview an allowlisted summary. Review a summary before explicitly filing feedback through exchange. A preview from a source checkout is labelled development and is local assessment evidence. Assessment is offline and read-only.

## Release clearance

Mirror pushes and go-public apply require a single-use SSH signature over the exact plan and source commit in every terminal mode. The executor requires its owner-held checkout pin; environment-supplied CI trust is unavailable for release clearance. Prepare the plan with the command printed by a refused attempt and have the owner independently review and sign its exact digest. The executor must be isolated from agent-controlled configuration, credentials, clock and consumption records. An interrupted push consumes its clearance; inspect the remote and prepare a new plan rather than replaying the old one. Deployment with separate owner and executor principals requires its own operational validation.
