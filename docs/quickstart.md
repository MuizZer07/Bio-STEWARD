# Quick start (core)

Five minutes in a fresh folder. Each command below is run by the test suite exactly as written.

```bash
steward init
steward check --summary
steward explain R-07
steward check --summary --all
```

- `steward init` writes `steward.toml`, a decisions log, the task template and an AGENTS.md block. It never
  overwrites anything. When an agent CLI is installed and both stdin and stdout are terminals, it offers to run
  `steward agents setup`; pass `--no-prompt` to skip the question in scripts or terminal sessions. New projects start
  on the `exploratory` profile (rules report, few demand); switch to
  `confirmatory` (or pass `--profile confirmatory`) when ready to require a benchmark contract and prior-work record
  and receive the pre-release red-team review recommendation. See [Concepts](concepts.md#words-you-will-meet-early)
  for other first-contact terms.
- `steward check --summary` evaluates every rule. Most are NOT_APPLICABLE until you add their table; they are named on
  one folded line. If `steward.toml` fails `R-01`, the summary prints `R-01` and folds the dependent `UNKNOWN` rules
  onto one line (`--all`, plain text and JSON still list every rule). A scoped run (`steward check <area> --summary`)
  labels its coverage line `Checked in scope:`.
- Expected gate: `Gate default: ELIGIBLE` with a short scope note beside it (`3 basic checks passed; nothing
  project-specific is checked yet`). A fresh project has nothing that blocks; each kit you add brings its own
  rules into the gate.
- `steward explain R-07` says what a rule checks, why, its result codes and fixes, and what a PASS does not mean.

## Next
1. Tell your agent: *"Run the using-steward skill."*
2. Add the kit you need: a benchmark contract ([guide](guides/benchmark.md)), a paper ([quick start](quickstart-paper.md)),
   or run limits and records (`[run]` in `steward.toml`).
3. In CI, run `steward check --gate default` ([CI guide](ci.md)).
