# Recorded inputs (not generated)

`test/fixtures/` belongs to `scripts/fixtures.mjs` (every file there is regenerated from the pinned CLI and checked
by `npm run fixtures -- --verify`). The files here are recorded once and kept unchanged.

## `release-readiness/` (E3)

The synthetic 1.1.0 checklist includes typed file and check actions alongside an action-less item. Unit and
host tests use it to exercise those variants independently of the generated checklist.

## `today/` (E2a)

Synthetic 1.1.0 documents exercise optional handoff summaries, shared inbox keys, message facts, and
validated destinations. These documents fix individual cases in place while the host tests use the
installed CLI for live reads and writes.

## `research-map/` (N01)

The CLI 0.26.0 release commit includes goldens for the map JSON and SVG on both worked examples and the chart
index on seeded workspaces. These files match those goldens byte for byte. The N01 unit suite uses them to
check presentation, availability and command handling.

## `sprint/`: a sprint ledger recorded by CLI 0.20.6 (T13, AC-S9)

- `2026-11-27-vscode-0.1.jsonl`: the sprint ledger that `steward sprint` (0.20.6) wrote while it ran this
  repository's sprint `2026-11-27-vscode-0.1`, tasks T01 – T08, byte for byte as it was at commit `0dd2193` of
  `development/sprints/`. It holds every kind of line the live sprint view reads: `genesis`, `opened`, `order`
  (`go` and `skip`), and `state` (`running`, `checking`, `done`, `failed`, with checks and exit codes, including a
  failed check).
- `2026-11-27-vscode-0.1.toml`: that sprint's file at the same commit.

The unit suite `test/unit/sprint.test.ts` reads both and checks every displayed state, time and exit code against
the ledger lines. A second test runs a scratch sprint on the pinned CLI (a shell task that commits twice) when
`.cli/` is installed, so the view is also checked against a ledger written during the test.

## `tokens-1.3/`: token trend and profile documents of the 1.3 CLI code (T8)

`test/fixtures/` is pinned to the released CLI that `package.json` names (`testedWithCli`), and 1.3.0 is not
released yet, so these documents are recorded here instead. They were printed by the development CLI built from the
1.3 code (it still reports version 1.2.0) on synthetic projects with synthetic agent logs:

- `trend-*.json`: `steward tokens trend --by BY --format json` for every grouping, on two sprint tasks accepted after
  review in consecutive weeks (300 and 167 tokens per accepted task) with cache reads recorded;
  `trend-week-none-accepted.json`: the same with no task accepted by review; `trend-week-no-cache.json`: logs that
  record no cache reads.
- `profile-all.json`: `steward tokens profile --format json` over a Claude Code log with reads (one file read three
  times), a wide search, Git, a listing, a test run, an edit and a file outside the project; `profile-empty.json`:
  no agent log named, so nothing to profile.
- `interface.json`: `steward interface --format json` of the same CLI, which lists `tokens profile`.

The unit suite `test/unit/tokensT8.test.ts` reads them and checks each against the repository's schema when the
schema is there. When the extension pins a released 1.3 CLI, `scripts/fixtures.mjs` should generate the equivalent
outputs into `test/fixtures/` and these files can go.

## `hangar/` (STW-102)

Output of CLI 1.8.0 before its release, on a made-up project with two decisions in a file of its own and a small paper:
`steward hangar`, `hangar manual paper` and `next` as JSON, and what `hangar import decisions`, `hangar on checks` and `hangar off paper` (one skill changed by hand) print.
