# Record how a claim was validated

A study claims something: a gene is up in disease, a model generalises. A validation record notes how the claim was
tested by other means and what came out of it. `steward validation` keeps one file per validation, and keeps a
contradicting result next to a supporting one. Steward checks the records for completeness and for honesty over time;
it never judges the evidence or the biology.

![Validation records of one claim, newest first: VAL-003 supports and supersedes VAL-001, which was planned; VAL-002 contradicts and stays current, so it is shown in R-90, in the claim map's result and in steward path, and a paper that still states the claim is flagged until a new record supersedes VAL-002 or the paper names it](../assets/validation-records.svg)

## 1. Record a validation

```bash
steward validation new --claim "Probe sets differ in the disease group." --value n_significant \
  --study my-study --kind independent_cohort --by "A. Scientist"
```

This writes `development/validation/VAL-001.toml` and nothing else. Without evidence, the record is `planned`:

```toml
schema = "steward.validation/0.1"
id = "VAL-001"
dated = 2026-11-20
by = "A. Scientist"
model = ""                 # an agent's exact model ID, when an agent records it (--model)
kind = "independent_cohort"
note = ""
outcome = "planned"
supersedes = ""
study = "my-study"

[claim]
text = "Probe sets differ in the disease group."
value = "n_significant"

[evidence]
planned = true
```

| Field | What it holds |
|---|---|
| `claim` | the claim in one sentence, and where it is made: `claim_map` (an entry of the claim map, R-40), `value` (a values-registry key, R-10), or `paper` with `section` |
| `study` | the study record the claim comes from (R-75) |
| `kind` | `orthogonal_assay`, `independent_cohort`, `replication`, `perturbation`, `literature`, `simulation`, or `other` with a `note` |
| `evidence` | `file` (a file in the repository, with its SHA-256 written when recorded), `accession`, `doi`, or `planned = true` |
| `outcome` | `planned`, `running`, `supports`, `contradicts`, `inconclusive`; a decided outcome needs its evidence |
| `dated`, `by`, `model` | when, and who recorded it: a person, or an agent with its model |
| `supersedes` | the earlier record for the same claim that this one replaces |

The options name each field: `--claim-map ID`, `--value KEY` or `--paper NAME --section HEADING`;
`--evidence-file PATH`, `--accession ID` or `--doi DOI`; `--outcome`, `--note`, `--model`, `--supersedes ID`,
`--id ID` (default: the next `VAL-NNN`) and `--dated YYYY-MM-DD` (default: today). An existing file is never
overwritten.

## 2. Change an outcome with a new record

A record is never edited. When the assay finishes, record the result in a new file that supersedes the plan:

```bash
steward validation new --claim "Probe sets differ in the disease group." --value n_significant \
  --study my-study --kind independent_cohort --doi 10.5555/example.1 --outcome supports \
  --supersedes VAL-001 --by "A. Scientist"
```

A supersession must use the same value key, the same claim-map ID, or the same paper and section.
Section headings match regardless of case and whitespace. A different claim reference makes
`validation new` exit 65. If a record on disk has a wrong-claim link, R-90 reports
`R-90.supersedes_claim_mismatch` on the successor and leaves the earlier record current.

The superseded record stays on file and in the list. Once a record is committed, R-90 compares it with its first
committed version in every later commit and in the working tree, as R-38 does for the decisions log: an edited or
deleted record is a finding.

## 3. List and show

```bash
steward validation list          # every record, newest first
steward validation show VAL-002  # one record
```

```text
VAL-003  2026-11-24  supports  development/validation/VAL-003.toml
  Probe sets differ in the disease group. (value:n_significant; study my-study)
  independent cohort · evidence doi 10.5555/example.1 · by A. Scientist
VAL-002  2026-11-22  CONTRADICTS  development/validation/VAL-002.toml
  Probe sets differ in the disease group. (value:n_significant; study my-study)
  orthogonal assay · evidence file results/summary.toml · by A. Scientist
VAL-001  2026-11-20  planned  superseded by VAL-003  development/validation/VAL-001.toml
  Probe sets differ in the disease group. (value:n_significant; study my-study)
  independent cohort · evidence planned · by A. Scientist
contradicted: VAL-002 (kept visible until a later record supersedes it)
```

## 4. What R-90 checks

R-90 is advisory: the default gate does not require it.

| Finding | Meaning |
|---|---|
| `R-90.invalid` | a record does not parse or does not match its schema, or its `id` is not its file name |
| `R-90.claim_missing`, `R-90.study_missing`, `R-90.evidence_missing` | the claim, the study record or the evidence file it names does not exist |
| `R-90.evidence_changed` | the evidence file no longer has the SHA-256 recorded with the validation |
| `R-90.record_edited`, `R-90.record_removed` | a committed record was edited or deleted instead of superseded |
| `R-90.supersedes_unknown`, `R-90.supersedes_loop`, `R-90.superseded_twice` | the supersedes chain does not hold together |
| `R-90.contradicts` | a current `contradicts` outcome, listed (it does not change the result) |
| `R-90.paper_states_contradicted` | a paper still states a contradicted claim (INCOMPLETE) |
| `R-90.claim_unvalidated` | a claim of the claim map has no current validation past `planned` |

**Contradictions stay visible.** A current `contradicts` outcome is listed by R-90, named in R-40's claim-map result
(`R-40.contradicted`) and shown in the validation stage of `steward path`. A later supporting record does not hide it;
only a record that supersedes it does.

**A paper that still states the claim** is flagged. A paper states it when its text uses the claim's value key (or the
key of its claim-map entry), keeps the section the claim is made in, or contains the claim's sentence. The flag clears
when a new record supersedes the contradiction, or when the paper names the record's ID (for example "an orthogonal
assay does not reproduce this (validation VAL-002)").

## 5. Require a validation for each claim

```toml
[gates.submission]
require_validated = true
require = ["R-01", "R-07", "R-08", "R-09", "R-12"]
```

`steward check --gate submission` includes R-90 automatically. Each claim in the claim map needs a current
validation that is `running`, `supports`, `contradicts` or `inconclusive`. The requirement applies to this gate.
`[validation] dir` moves the records (default `development/validation`).

![Four gates and the deprecated key: submission sets require_validated = true and requires a current validation for each claim; preprint sets it false and its own setting wins; internal lists R-90 and sets nothing, so the deprecated key applies; the default gate does not require R-90, so the key does not apply](../assets/require-validated-gates.svg)

The deprecated `[validation] require_validated` alias still applies to gates that list R-90 and have no explicit
`require_validated` setting. It prints a notice on standard error. Set `STEWARD_NO_DEPRECATION_NOTICE=1` to
silence the notice.

## In CI and for agents

```bash
steward validation list --format json            # steward.validations/0.1
steward validation show VAL-002 --format json    # the same document, one record
steward check validation                         # R-90
```

The document and the record file (`steward.validation/0.1`) have schemas in `schemas/`. Nothing here reaches the
network: an accession or a DOI is recorded as written, not fetched.

Steward records these facts; whether the evidence is strong, and its statistics, are a scientist's call.
