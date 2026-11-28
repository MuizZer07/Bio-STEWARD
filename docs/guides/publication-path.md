# Follow a project's path to publication

Run `steward path` from a configured project. Each visible stage shows its state, a suggested next step, and the
local rule results and records behind it. Use `steward path --format json` from CI or an agent. The JSON document
uses `steward.path/0.1`, which `steward interface` lists with its schema file.

<figure>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 620 226" width="100%" role="img"
     aria-labelledby="path-title path-desc">
  <title id="path-title">Publication stages in the order displayed</title>
  <desc id="path-desc">Review, submission, manuscript, validation, runs and results, benchmark, data and studies,
  and prior work. The display starts with the latest stage. Projects can hide any stage.</desc>
  <style>
    .page { fill: #f1f5f9; }
    .tile { fill: #fff; stroke: #cbd5e1; }
    .arrow { fill: none; stroke: #45637f; stroke-width: 1.5; }
    text { fill: #16283d; font: 600 16px system-ui, sans-serif; }
    @media (prefers-color-scheme: dark) {
      .page { fill: #182432; }
      .tile { fill: #25374a; stroke: #65809e; }
      .arrow { stroke: #9db5cc; }
      text { fill: #eef4fc; }
    }
  </style>
  <rect class="page" x="0" y="0" width="620" height="226" rx="12"/>
  <g class="tile">
    <rect x="24" y="16" width="268" height="40" rx="7"/><rect x="328" y="16" width="268" height="40" rx="7"/>
    <rect x="24" y="67" width="268" height="40" rx="7"/><rect x="328" y="67" width="268" height="40" rx="7"/>
    <rect x="24" y="118" width="268" height="40" rx="7"/><rect x="328" y="118" width="268" height="40" rx="7"/>
    <rect x="24" y="169" width="268" height="40" rx="7"/><rect x="328" y="169" width="268" height="40" rx="7"/>
  </g>
  <path class="arrow" d="M300 36h18m-5-5 5 5-5 5 M320 87h-18m5-5-5 5 5 5
                         M300 138h18m-5-5 5 5-5 5 M320 189h-18m5-5-5 5 5 5
                         M462 57v8m-4-4 4 4 4-4 M158 108v8m-4-4 4 4 4-4 M462 159v8m-4-4 4 4 4-4"/>
  <g text-anchor="middle" dominant-baseline="middle">
    <text x="158" y="36">Review</text><text x="462" y="36">Submission</text>
    <text x="462" y="87">Manuscript</text><text x="158" y="87">Validation</text>
    <text x="158" y="138">Runs and results</text><text x="462" y="138">Benchmark</text>
    <text x="462" y="189">Data and studies</text><text x="158" y="189">Prior work</text>
  </g>
</svg>
<figcaption>The view starts with the latest stage and works back to prior work.</figcaption>
</figure>

The command reads local files and runs local checks. It exits successfully when it can display the path, including
when stages are incomplete. Use `steward check --gate submission --final` to evaluate a submission gate configured in
your project. A stage's `PASS` means its applicable checks passed.

| Stage ID | What to open |
|---|---|
| `review` | The review rounds of `steward review` (`development/reviews/<round>/round.toml`) and review milestones. `INCOMPLETE` while a round's gate is not eligible (a comment lacks a disposition or a response), `PASS` when every round is eligible. |
| `submission` | The paper's `manifest-submitted.json` (or, once reviews come, the `submitted.json` a review round keeps), preprint or submission milestones, and final-mode build and venue results. Use `steward paper manifest --output paper/manifest-submitted.json`, adjusting the output path to your paper directory. |
| `manuscript` | The manuscript and its paper-area results, including source values, displays and citations. |
| `validation` | The records of `steward validation` (`development/validation/<ID>.toml`) and R-90. `INCOMPLETE` while a current outcome contradicts a claim (each one is listed under the stage) or a validation is planned or running; `FAIL` when a record cannot be read; `PASS` when each validated claim has a current, decided outcome. See [Record how a claim was validated](validation-records.md). |
| `runs-and-results` | The run ledger and the claim map. |
| `benchmark` | Contracts and the benchmark checks for splits, datasets, recorded results and comparisons. |
| `data-and-studies` | Study records and the tables checked against their declared data contracts. |
| `prior-work` | Prior-work and research-direction records, including the links to contracts for claimed differences. |

Among applicable check results, the stage shows the most severe state in this order from highest to lowest severity
`FAIL`, `INCOMPLETE`, `UNKNOWN`, `PASS`. A stage with no applicable checks or records that establish a state
shows `NOT_APPLICABLE`. Record paths are relative to the project and appear newest first by file modification time.

To omit stages, put their IDs in `steward.toml`.

```toml
[path]
hide = ["review", "benchmark"]
```

The remaining stages appear in both formats. This setting applies only to the path view.

*Signature: 2026-11-28 · Q01 implementation · Codex CLI 0.171.0 · OpenAI · exact model ID unknown ·
limitations: review progress depends on applicable local checks and records.*
