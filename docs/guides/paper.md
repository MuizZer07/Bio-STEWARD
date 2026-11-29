# Keep paper numbers true to results

- Numbers live in `paper/values.toml`, each with its result file and pointer; the manuscript uses `\val{name}`.
- Figures and tables are locked to their sources (`steward paper displays --record`, R-11).
- `steward check --final` adds the submission checks: no placeholders, the venue's limits, resolved citations.
- When a result changes, `steward diff impact` lists what in the paper is now stale.
- After submission, `steward review` answers the reviewers one comment per file and lists what changed since the
  submitted manifest: see [Answer a review round](review-rounds.md).
- A claim's validations (a supporting or a contradicting outcome) are kept one file each, and a paper that still
  states a contradicted claim is flagged: see [Record how a claim was validated](validation-records.md).

Ask your agent: *"Use the number-crosscheck skill before I send the draft."*

## See paper readiness

`steward paper status` lists each paper's spec, venue, built PDF and paper check results. Use
`steward paper status --format json` in scripts and CI to get `steward.paper_status/0.1`. Papers appear
newest first by spec file modification time. Paths are relative to the project root.

Save the submitted snapshot with `steward paper manifest --output paper/manifest-submitted.json`, using your
paper's directory. With a saved snapshot, `paper status` lists added, changed and removed inputs newest first by
file modification time, with removed inputs last. JSON includes the optional `since_submission` object with the
manifest path and the change list. If the snapshot cannot be compared, the object includes an `error`.

![steward paper status on the toy benchmark example: paper main, PASS, built, with its spec, venue, PDF, the submission manifest's inputs complete and one line per paper rule; then steward talk status: talk progress-update, its plan, export and the R-28 layout check](../assets/paper-talk-status.svg)

A `built` state means the configured or default PDF is present. The readiness results show what the
existing checks found in the current draft or final mode, including the build log where applicable.
The submission manifest state lists inputs that `steward paper manifest` would mark as missing,
including optional inputs. Use `steward paper manifest --output FILE` to save the submission record.
The status command reads local files and exits successfully when it can report their state, including findings
that need attention.
