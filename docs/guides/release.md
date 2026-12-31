# Release software and containers

## Release readiness: one checklist before you tag

`steward release readiness [VERSION]` reads the records the project already keeps and prints one checklist for the
next release. VERSION defaults to the version `pyproject.toml` names; `1.2.0` and `v1.2.0` mean the same release.
The command is advisory: it signs nothing, tags nothing and writes nothing, and it opens no network connection.

![Release readiness of an example project at 1.2.0: NOT READY. Ten rows, each with its state badge (pass in green, fail in red, unknown in amber, not applicable in grey), its id, its detail and, for a fail or unknown, the fix: the changelog and the working tree fail, the public release is unknown, findings and notices are not applicable](../assets/release-readiness.svg)

```bash
steward release readiness 1.2.0                  # the checklist as text
steward release readiness 1.2.0 --format json    # steward.release_readiness/0.1, for CI and agents
```

| # | Item (`id`) | Passes when | Fix it with |
|---|---|---|---|
| 1 | `versions` | `pyproject.toml`, the package `__init__`, `CITATION.cff` and the plugin manifest (where present) all say VERSION | the file named |
| 2 | `changelog` | the top `## ` entry of `CHANGELOG.md` is VERSION; not applicable when the project keeps no CHANGELOG | `CHANGELOG.md` |
| 3 | `gate` | the default gate is ELIGIBLE | `steward check --summary` |
| 4 | `schemas` | `tools/regenerate_schemas.py --check` exits 0 (when the project has that script) | `python tools/regenerate_schemas.py` |
| 5 | `sprints` | no task is running or failed in a sprint whose window is open and that is not closed (`steward sprint close`) | `steward sprint status ID` |
| 6 | `findings` | no critical or high finding is open in the findings record | the findings record |
| 7 | `worktree` | `git status` is clean, apart from the process ledgers (sprint, run, exchange and other configured ledgers) | `git status` |
| 8 | `tag` | no tag vVERSION exists yet | choose the next version |
| 9 | `public-release` | every earlier release tag is public (`steward release status`) | `steward release publish TAG --dry-run` |
| 10 | `notices` | every declared consumer has a notice of the previous tag (`steward exchange status`) | `steward exchange announce TAG` |

Each item is `pass`, `fail`, `unknown` (the record could not be read, for example outside a git repository) or
`not applicable` (the project does not keep that record), with a `detail` and a `fix` (the command or file to act
on). The overall state is `not ready` when any item fails, else `unknown` when any item could not be read, else
`ready`; the exit code is 0, 1 or 3 to match. A release still needs your own tag and, where the project requires it,
a signed approval: readiness only says what is left.

```text
Release readiness for demo 1.2.0 (v1.2.0): NOT READY
   1. PASS    versions        1.2.0 in pyproject.toml, src/demo/__init__.py, CITATION.cff
   2. FAIL    changelog       the top entry of CHANGELOG.md is `1.1.0`, not 1.2.0
                              fix: CHANGELOG.md
   3. PASS    gate            ELIGIBLE (PASS 24, FAIL 0, INCOMPLETE 0, UNKNOWN 0)
   ...
Advisory: this signs nothing, tags nothing and writes nothing.
```

In JSON, a readiness item can include an `action` with a typed destination, such as a file to open or a gate
to run. See [JSON for cockpit clients](next-and-tidy.md#json-for-cockpit-clients) for the action kinds.
The version item provides `version_values`, with a `path`, `current` and `expected` version for each
file that names one. The schema item provides `schema_check` with a readable `current` and
`expected` result, the tool's `exit_code` (null when unavailable), and any `outdated_files` named
by the schema check. Its file action opens the check script when available.
The sprint item includes `sprint_id` for its selected sprint and `task_id` when it points to a
running, checking or failed task. Its `open_sprint` action targets a sprint ID or `sprint/task`.

## Building and recording a release

- **Python packages:** build, then `steward release audit` to check distributions for development files, secrets, private terms and
  controlled-access accessions in artifact names, member names and readable member text and `steward release manifest --version X.Y.Z` (hashes of what ships). R-42 checks them;
  `steward check --final` requires them.
- **Asset bundles:** `steward release bundle NAME --paths …` writes a byte-identical zip, recorded by the manifest.
- **Containers:** follow the `container-release` skill: audit build contexts and compose files (R-64, R-65), build
  under limits, package, record images and archives, then `steward release verify bundle/`.
- **Upgrading a pinned dependency:** the `dependency-upgrade` skill and R-66.
- **Release notices:** `steward exchange announce vX.Y.Z` tells each declared consumer, with the changelog section,
  its known issues and upgrade notes ([multi-project governance](multi-project.md)). Items that a public changelog cannot
  name go in `development/exchange-delivered.toml`, committed before you announce: `[delivered]`, then `"1.2.0" = ["ABC-REQ-007"]`.
- An independent review is recorded before a release (R-43; the `red-team-review` skill). When `review_required` is
  off, `steward check` surfaces this recommendation for `confirmatory` projects only, not `exploratory` ones.

The distribution audit names any missing, unreadable, symlinked or malformed configured term list as
`terms_unavailable` and exits 1 when distributions are present.

## Review waivers in gates

Run `steward check --summary` to see the finding ID and authorization tag for each signed waiver that applies
to a gate requiring R-43. In `steward check --format json`, the gate's `waived` entries include the rule, finding
ID as the subject, the status the waiver covers, and the `authorization` tag. Waivers are excluded from the
gate's blocking and passed counts. The gate still needs an unwaived passing rule and any configured minimum.

*Record — 2026-12-03 · 2026-12-03-s1 C3, edit-and-run · Codex (harness version unknown) · OpenAI ·
exact model ID unknown · Scope is JSON readiness facts and sprint targets.*

## A file the audit cannot read (1.8.0)
The audit reads text. A binary or very large file is checked by its name only, and R-42 says how many there are. To make each one a decision,
name the kinds you allow; any other unreadable file then fails R-42:

```toml
[release]
unreadable = ["**/*.png", "**/data/*.npz"]     # an empty list allows none; without the setting nothing changes
```
