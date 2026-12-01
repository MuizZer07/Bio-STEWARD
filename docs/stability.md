# The 1.0 CLI stability contract

This contract applies from Steward 1.0.0 until 2.0. It covers the CLI for terminal users, CI and agents.

## Commands and JSON

Every command, subcommand and option listed in `steward.interface/1` by
`steward interface --format json` keeps its name and meaning. New commands and options may be
added. Removals and renames wait for 2.0.

Every `steward.<name>/0.1` JSON document and `steward.interface/1` keeps its existing fields,
types and required fields. Changes may add optional fields. Clients that accept output from a
newer 1.x CLI must ignore unrecognized optional fields at every object level, including nested
objects and objects in arrays such as gate entries. Releases may add documented enum values.
In `steward.authorize_pending/0.1`, `unverified` marks an existing tag whose verification failed.
The optional `reason` explains the failure, and the existing `waiting` count includes these items.
A client validating the complete payload
can use the schema shipped with that CLI version. A frozen schema with
`additionalProperties: false` rejects properties added in later versions. For CycloneDX output,
use the CycloneDX version advertised by the interface.

A field with a fixed set of values (a JSON Schema `enum`, such as an agent's name) keeps every
value it has and may gain new values in a minor release (from 1.1.0; the first is the agent
`muse`). Clients should treat a value they do not recognise as unknown rather than as an error.

A breaking change requires a new schema version, and Steward continues to emit the old
version for existing clients through 1.x.

Starting in 1.1.0, `exchange status --format json` includes optional `reply_options` on each
item. The `next` and `notifications` JSON documents include it on exchange entries. Each option
has a `state` to pass to `steward exchange respond ID STATE --note TEXT`, a human-readable `label`,
a `note_required` flag for nonblank text, and a `hint` for writing the note. Always pass `--note`
to `respond`. An empty string works when `note_required` is false.

A closed item or an item outside the local inbox has an empty list. When a local release tag
is available, `shipped` requires a note that starts with that tag. Use `--by ID` for `superseded`.
The list covers replies that take a note alone. Refresh it after replying, because the available
states depend on the current ledger state. Reply text still goes through the project's outbound
checks. If `reply_options` is missing, open the exchange item to read it.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Failed check or negative command outcome |
| 2 | Incomplete check or comparison |
| 3 | Unknown check outcome |
| 64 | Invalid usage or an invalid configuration |
| 65 | Invalid data or refused operation |
| 70 | Internal error |
| 73 | Could not create the requested files |
| 75 | Run slot unavailable |
| 77 | Operation refused by the project policy |
| 78 | Not configured: no steward.toml (a steward.error/0.1 document with --format json) |
| 124 | Run limit reached |
| 130 | Interrupted |

For a full `steward check`, the exit code and standard output distinguish a check verdict from an
invocation error.

| Scenario | Outcome | Exit | Standard output with `--format json` |
| --- | --- | --- | --- |
| Unknown gate in a readable, valid configuration | Invocation error | 64 | `steward.error/0.1` with `code: invalid_input` |
| Missing `steward.toml` | Invocation error | 78 | `steward.error/0.1` with `code: not_configured` |
| Malformed TOML or a configuration that fails R-01 | Check verdict | 1 | `steward.report/0.1` with R-01 FAIL |

Unknown-gate and missing-config errors also write a diagnostic to standard error. If the
configuration fails R-01, the check reports the failure even when a named gate was requested.

## Configuration and rules

Every `steward.toml` key keeps its meaning. If a key is renamed, the previous name stays available
as a deprecated alias until 2.0.

Steward never reuses rule IDs and never raises a rule's default severity within 1.x. The
default severity is the rule's advisory or blocking role. Advisory rules can still report FAIL.
An individual project's named gates use the rule lists declared in its configuration.

## Deprecations

The 1.0 release deprecates `[validation] require_validated` in favor of
`[gates.<name>] require_validated`. It also deprecates the legacy `--json` flag in favor of
`--format json`. Both deprecated forms remain available through 1.x and are scheduled for
removal in 2.0. Each emits one notice on standard error and preserves standard output byte for byte.

Set `STEWARD_NO_DEPRECATION_NOTICE=1` to silence the `--json` notice. The interface marks
entries with legacy JSON arguments using `"deprecated": "2.0"`.

*Record — 2026-11-30 · STW-068 C2, edit-and-run · Codex CLI 0.171.0 · OpenAI · exact model ID unknown ·
Scope is CLI JSON reply options.*

*Record — 2026-11-29 · F1 implementation · Codex (harness version and exact model ID unknown) · OpenAI ·
Scope is the CLI and report contract.*

*Signature — 2026-11-28 · C01 implementation · Codex (harness version and exact model ID unknown) · OpenAI ·
Scope is the CLI 1.x contract.*
