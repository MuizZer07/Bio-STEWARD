# Freeze, seal and approve

| Need | Command | Rule |
|---|---|---|
| Replace the file list of a non-confirmatory frozen set | `steward freeze release-snapshot --supersede --files results.json` | R-35, R-38 |
| Put a new version in the place of an old set | `steward integrity replace design-v1 --by design-v2` | R-35, R-38 |
| Stop checking a design that has ended | `steward integrity retire design --authorization TAG --decision HEADING` | R-35, R-38, R-40 |
| Fix a confirmatory design before results | `steward freeze design --files … --contract …` | R-35, R-39 |
| Keep held-out data unused | `steward seal DATASET`; unsealing needs a signed approval | R-36, R-37 |
| Know who may use a dataset for what | `steward integrity access DATASET --consumer STUDY --use develop\|confirm\|metadata` | R-36 |
| Run outcome stages only after a GO | `[[stages]]` and `steward stage run NAME -- CMD` | R-68 |
| Approve spend, amendments, unsealing, waivers | `steward authorize prepare …`, then **you** run `steward authorize sign` | R-33, R-34, R-38 |

Approvals are signed git tags verified against a trust root pinned outside the repository
(`steward authorize pin`). An agent prepares them; only a human signs. Setup: [CI and the approval key](../ci.md).

After a signed `steward amend apply`, the frozen set keeps the confirmatory status recorded at freeze.
`steward integrity status` shows it in both text and JSON. This also applies to earlier amendments.

If a snapshot input cannot be read, `steward freeze` reports the path and OS error number and exits 70.
The local [last-error diagnostic](report-a-defect.md) keeps the same details. Amendments report snapshot
read errors in the same way.

## Replace a non-confirmatory frozen set

At freeze time, Steward warns on standard error if a path supplied with `--files` already belongs to
another active frozen set. The warning names the file and the other set. The freeze can still proceed,
and `--dry-run` also shows the warning.

Pass the complete replacement list with `--files`. Steward normalizes path spellings, so reordering paths
or adding `./` preserves the same list. Pass `--files` with zero paths to explicitly
clear the list. Supply any cohort, parameter file or contract that the replacement should retain. For a
confirmatory set, follow the signed amendment route starting with `steward amend propose NAME`.

The integrity ledger appends a `supersede` record whose `supersedes` field names the previous record by
its ledger hash. Both records remain available. R-35 and `steward integrity status` use the replacement,
and an amendment proposal for the prior snapshot is closed.

Steward treats a set as cited if any of its snapshots supplies a source to a configured paper value, a
paper display input or a claim map, or if a paper contribution or claim map cites its contract. It
checks the working tree and local Git history reachable from HEAD, including earlier configurations of
those registries. A citation recorded on a prior supersession also counts. References in prose and
references removed before being committed or recorded are outside this check.

A cited set requires both `--decision` and `--authorization`. Run the replacement command with
`--dry-run` to get the `freeze.supersede` authorization object. It binds the previous ledger record
and the new snapshot. Provide the recorded decision and the human's signed authorization tag when
applying the replacement. The tag is single-use, and R-38 checks it at the time recorded in the ledger.

## Close a frozen set

```mermaid
flowchart LR
  F[frozen: checked by R-35] -->|new version frozen| R["integrity replace OLD --by NEW"]
  F -->|design ended| T["integrity retire NAME"]
  R --> H[history: listed, not checked]
  T --> H
  H -->|freeze again| F
```

| | `replace OLD --by NEW` | `retire NAME` |
|---|---|---|
| Confirmatory set | refused | allowed |
| Signature | only if a paper or claim cites OLD (`freeze.supersede`) | always (`freeze.retire`) |
| Afterwards | R-35 lists it as "replaced by NEW" | R-35 lists it as "retired" |

`--dry-run` prints the object to sign. Both work when the files have already changed. The records stay in the ledger,
and a ledger line added by hand has no effect: without a valid signature the set is still checked.

A claim on a contract is judged by when its runs started. Runs from before the set was closed keep their claims; R-40
refuses a run that started afterwards, until the contract is frozen again.

## Frozen files that git does not carry

A frozen set may name a file that is ignored by git, or that lies under a symbolic link to another disk. A push check
and a linked worktree see only the commit, so Steward reads such a file where it is:

| The file is absent from the commit because | Result |
|---|---|
| it is ignored or under a link, and was never committed | compared in the pushing checkout, then in the main worktree |
| it was committed earlier and then deleted | FAIL: restore it, or amend the set |
| it was forgotten: not committed, not ignored | FAIL: "not in the commit; add it or ignore it" |
| no checkout has it, or the clone is too shallow to tell | UNKNOWN, which also blocks |

`steward freeze` and `steward frozen record` warn when a file will not travel with commits. A fresh clone can never check
such a file. Only the repository's own ignore rules count, not a personal ignore file.

## Who may use a dataset

`development/datasets.toml` gives each dataset a role, and may give each study or paper (a *consumer*) a role of its
own. `steward integrity access DATASET --consumer STUDY --use develop|confirm|metadata` prints `ALLOW` or `DENY` with
the reason, and exits 0 or 1.

```toml
schema = "steward.datasets/0.1"

[datasets.series-b]
role = "development"
identifier = "accession:geo:GSE12345"      # also doi:, pmid:, arxiv:, url:, local:<id>
links = ["report-a"]                       # access also needs report-a to allow the same use
consumers = { study1 = "development", study2 = { spent = true }, study3 = { excluded = true } }

[datasets.report-a]
role = "unclear"
identifier = "local:report-a"

[consumers.study4]
deny_develop_if_spent_for = ["*"]          # or a list of consumers
```

| Setting | develop | confirm | Who it affects |
|---|---|---|---|
| role `development` | allowed | denied | everyone without a role of their own |
| role `spent` (dataset-wide, or a consumer's plain `"spent"`) | allowed | denied | confirm is denied for **everyone** |
| role `sealed` | denied | denied | everyone, until a signed unseal |
| role `reserved` | denied | denied | that consumer, or everyone without a role |
| role `census-only` | denied | denied | metadata only |
| role `unclear` (on the dataset or on any consumer) | denied | denied | consumers without a role of their own, and the consumer whose role is `unclear` |
| `{ spent = true }` for a consumer | denied | denied | that consumer; confirm is also denied for everyone, as for any spent data |
| `{ excluded = true }` for a consumer | denied | denied | that consumer only |
| `[consumers.X] deny_develop_if_spent_for` | denied | – | consumer X, on data spent for a listed consumer (`"*"`: any) |
| `links = [...]` | as the strictest link | as the strictest link | everyone; links are followed through chains, and a cycle ends |

The answer is worked out in this order; the first DENY wins:

```mermaid
flowchart TD
  Q[DATASET, consumer, use] --> M{use = metadata?}
  M -- yes --> A[✅ ALLOW]
  M -- no --> X{the consumer's own excluded or spent?}
  X -- yes --> D[🔴 DENY]
  X -- no --> R{"role: own, else ledger, else dataset<br/>(an active seal overrides)"}
  R -- "unclear, or no own role and an unclear role on the dataset" --> D
  R -- "census-only, sealed, reserved" --> D
  R -- other --> U{develop: spent for a consumer in deny_develop_if_spent_for?<br/>confirm: spent anywhere, or development?}
  U -- yes --> D
  U -- no --> L{every linked dataset allows the same use?}
  L -- no --> D
  L -- yes --> A
```

`metadata` is always allowed. The table form takes `role` too: `study1 = { role = "development" }` is the same as
`study1 = "development"`. A plain `"spent"` keeps its earlier meaning (that consumer may still develop on the data);
use `{ spent = true }` to close the consumer's own use. R-36 fails a link to a dataset that is not declared.

*Record — 2026-12-03 · 2026-12-03-s3 C4, edit-and-run · Codex CLI 0.171.0 · OpenAI ·
exact model ID unknown · Citation coverage is limited to declared records and available local history.*
