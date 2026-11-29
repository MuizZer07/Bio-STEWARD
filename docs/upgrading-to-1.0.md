# Upgrade to 1.0

This page takes a project from steward 0.20 or later to 1.0. Nothing needs migrating: every command, option, JSON
document and `steward.toml` key of 0.27.0 still works in 1.0. Two forms are **deprecated**: they keep working, print
one notice on standard error, and are removed in 2.0. What 1.0 keeps fixed is on [the stability page](stability.md).

```mermaid
flowchart LR
    A["0.20 – 0.27<br/>your project"] --> U(["install 1.0"]):::cmd
    U --> C(["steward check --summary"]):::cmd
    C --> N{"a deprecation<br/>notice on stderr?"}
    N -- no --> D["done"]:::ok
    N -- yes --> R["replace the form<br/>(table below)"]
    R --> C
    classDef cmd fill:#1f6feb,color:#fff,stroke:#1f6feb
    classDef ok fill:#1d7a4e,color:#fff,stroke:#1d7a4e
```

## 1. Install

```bash
steward upgrade --check
steward upgrade --to 1.0.0
steward --version
```

The [upgrade guide for the CLI](guides/upgrade.md) shows the install command for each install method.

## 2. Replace the deprecated forms

| Deprecated in 1.0 | Use instead | Removed in |
|---|---|---|
| 🟠 the setting `[validation] require_validated` | `[gates.<name>] require_validated = true`, on each gate that should require it | 2.0 |
| 🟠 the option `--json` | `--format json`, whose document carries a `schema` tag (`steward.<name>/0.1`) | 2.0 |

### The legacy `--json` option

Every command that took `--json` still takes it, and its standard output is byte-identical to 0.27.0. It prints one
line on standard error:

```console
$ steward audit progress --json > audit.json
steward: --json is deprecated and will be removed in 2.0; use --format json (steward.progress_audit/0.1)
```

Change `--json` to `--format json`. The `--format json` document is the 1.0 contract: it names its schema in a
`schema` field, it has a schema in `schemas/`, and an error is a `steward.error/0.1` document instead of an empty
standard output. Some commands gained fields since 0.20 that only the `--format json` form carries. `steward
interface --format json` lists each command's argv and schema, and marks the legacy form `"deprecated": "2.0"`:

```bash
steward interface --format json
steward audit progress --format json
```

### The setting `[validation] require_validated`

Before 1.0, `[validation] require_validated = true` made R-90 INCOMPLETE for every claim without a current
validation, for every gate that requires R-90. In 1.0 the gate says it:

```toml
# before (deprecated, still read until 2.0)
[validation]
require_validated = true

# 1.0: the key goes in the gate that should need validations (a gate always lists its rules in `require`)
[gates.submission]
require = ["R-01", "R-10", "R-90"]
require_validated = true
```

The old key keeps its meaning until 2.0 and prints one notice on standard error when it is read:

```console
steward: [validation] require_validated is deprecated and will be removed in 2.0; use [gates.<name>] require_validated
```

A gate that sets `require_validated` itself follows its own setting; the old key applies only to the gates that
require R-90 and set nothing.

![Four gates and the deprecated key: submission sets require_validated = true and requires a current validation for each claim; preprint sets it false and its own setting wins; internal lists R-90 and sets nothing, so the deprecated key applies; the default gate does not require R-90, so the key does not apply](assets/require-validated-gates.svg)

## 3. Silence the notice

The notice goes to standard error only, once per run; standard output and exit codes do not change. To silence it,
for example in a CI job that you will move to the new forms later:

```bash
export STEWARD_NO_DEPRECATION_NOTICE=1
```

`STEWARD_NO_DEPRECATION_NOTICE=1` silences every deprecation notice. The forms are still removed in 2.0.

## 4. What changed from 0.20 to 1.0

Each release's CHANGELOG entry has its own upgrade notes; read them for the release you start from. In short, newest
first:

| From | What a script or a gate may notice |
|---|---|
| 0.27.0 → 1.0 | `--json` and `[validation] require_validated` print a deprecation notice; the report gains R-91 (advisory) and the area `review`; five documents gain optional fields ([the CI page](ci.md#optional-fields-added-in-s7-10)); the 1.0 contract holds (the [stability page](stability.md)) |
| 0.26.0 → 0.27.0 | `steward interface` and `steward charts` list more entries; `release readiness` runs the full check |
| 0.25.0 → 0.26.0 | `diff runs --svg -` prints the chart to standard output instead of writing a file named `-` |
| 0.24.0 → 0.25.0 | the check report gains R-90 (advisory) and the area `validation` |
| 0.23.0 → 0.24.0 | `steward next`, `task board` and `authorize pending` gain fields in their `--format json` documents |
| 0.22.0 → 0.23.0 | the report gains R-89; with `[delegation]`, a worker's passing task ends in `review`, not `done` |
| 0.21.x → 0.22.0 | lists print newest first in their text forms; the `--format json` order is unchanged |
| 0.20.x → 0.21.0 | no `steward.toml` exits 78, not 64; the report gains R-88 and the area `tidy` |

A script that compares a whole report or `steward interface` document byte for byte with a saved copy sees new
entries after an upgrade. Read entries by name, and read the `--format json` forms.

## 5. Check the upgrade

```bash
steward check --summary
steward interface --format json
```

Compare the summary with the one 0.27.0 printed, and read the 1.0.0 CHANGELOG entry for any rule it adds. The
checks report what your files declare; they say nothing more about the science.
