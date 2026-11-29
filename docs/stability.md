# The 1.0 CLI stability contract

This contract applies from Steward 1.0.0 until 2.0. It covers the CLI for terminal users, CI and agents.

## Commands and JSON

Every command, subcommand and option listed by `steward interface --format json` keeps its name
and meaning. New commands and options may be added. Removals and renames wait for 2.0.

Every `steward.<name>/0.1` JSON document keeps its existing fields, types and required fields.
Changes may add optional fields. A breaking change requires a new schema version, and Steward
continues to emit the old version for existing clients through 1.x.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Failed check or negative command outcome |
| 2 | Incomplete check or comparison |
| 3 | Unknown check outcome |
| 64 | Invalid usage or an invalid configuration |

## Configuration and rules

Every `steward.toml` key keeps its meaning. If a key is renamed, the previous name stays available
as a deprecated alias until 2.0.

Steward never reuses rule IDs and never raises a rule's default severity within 1.x.

## Deprecations

The 1.0 release deprecates `[validation] require_validated` in favor of
`[gates.<name>] require_validated`. It also deprecates the legacy `--json` flag in favor of
`--format json`. Both deprecated forms remain available through 1.x and are scheduled for
removal in 2.0. Each emits one notice on standard error and preserves standard output byte for byte.

Set `STEWARD_NO_DEPRECATION_NOTICE=1` to silence the `--json` notice. The interface marks
entries with legacy JSON arguments using `"deprecated": "2.0"`.

*Signature — 2026-11-28 · C01 implementation · Codex (harness version and exact model ID unknown) · OpenAI ·
Scope is the CLI 1.x contract.*
