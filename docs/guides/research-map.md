# Map the research record

Run the map from a configured project to follow the references among its research records. The command reads
local files and writes to standard output.

```sh
steward research map
steward research map --format json
steward research map --format svg > research-map.svg
```

The text view groups nodes by kind and indents each node's outgoing references. Within a kind, dated records
appear newest first and undated records follow in descending ID order. The JSON document has the
`steward.research_map/0.1` schema tag. Each node has an ID, kind, title, repository-relative path, state and list of
marks. Edges name the source node, target node and recorded relation. The `dangling` list gives the reference and
the path of the file that names it, including when an ID matches multiple nodes.

Run nodes give the recorded `run_id`, label and `state`. The `open_run` action names the run, and
the node's `path` identifies its ledger as evidence. When the ledger lists project-relative
`inputs` or `outputs`, the node includes those paths. Each output has a `state` of `recorded` or
`missing` according to whether the run outcome recorded a fingerprint for it.

The map reads questions from research reviews, prior-work records and paper specs. It reads results from files
declared by studies, benchmark contracts and recorded runs. A benchmark contract can name a study record ID
in `study` and a prior-work record ID in `prior_work`. The text, JSON and SVG views show an edge to each resolved
record. Links to local files connect to nodes when the
target is a kind shown in the map. Accession and citation references are resolved only against compatible local
records where available. A matching name by itself cannot establish a relationship between a study and a benchmark.

- **dead-end** identifies a dead-end research record.
- **contradicts** identifies a validation that records a contradicting outcome.
- **superseded** identifies a validation that a newer record explicitly supersedes.
- **stale** identifies a changed or missing file with a recorded fingerprint. For result files with dated run
  fingerprints, the latest recorded fingerprint takes precedence.

The figure shows the worked public-data reanalysis. The study names its results and the paper, and the paper's
values registry references the summary. The SVG has light and dark styles, a dashed outline and label for dead
ends, and a warning colour and label for contradicting validations. The text alternative lists every node and
edge. Large drawings show up to eight nodes per column and report how many were omitted.

![Research map of the worked public-data reanalysis, showing one question, the study, its three result files and the paper](../assets/research-map.svg)

*Record — 2026-12-03 · 2026-12-03-s1 C3, edit-and-run · Codex (harness version unknown) · OpenAI ·
exact model ID unknown · Scope is JSON run node details.*

*Signature — 2026-11-28 · M01 implementation · Codex (harness version unknown) · OpenAI · model ID unknown ·
The figure shows the records in the worked example.*
