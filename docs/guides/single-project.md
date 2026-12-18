# Single-project governance

One repository, one owner, one or more agents. What it gives you:

- **Decisions recorded where they are made:** the decisions log is append-only (R-38); several logs are possible
  (a programme log and one per study).
- **Tasks with IDs that never collide:** task specs and a board (R-57); the `task-lifecycle` skill. Each task's **GO
  reference** names the `development/DECISIONS.md` entry giving the human go-ahead before work starts.
- **Runs you can trace:** `steward run` with limits, slots and a record for every run (R-31, R-32). The run ledger
  is the project's **flight recorder**: every run is recorded, so a failure can be replayed and compared afterwards
  (`steward diff run`).
- **Branch and changelog discipline:** R-59 and R-58 (advisory unless a gate requires it).
- **Hooks that block what the gate blocks:** `steward hooks install` (or `--chain` beside your own hooks);
  `steward hooks status` (0.27.0) says whether each hook is Steward's, changed, someone else's or missing, and
  whether it is executable.
- **Session continuity:** `steward session close` writes one short handoff, the **relief briefing** (as a
  controller hands a sector to the next with a checklist); the next session starts with
  `steward session start`. Use `steward session history` to see earlier handoffs and the work recorded between them.
- **Private overlays:** `steward.local.toml` can add requirements on a private branch, never remove them.

## Preflight: GO or NO-GO (1.3)

`steward preflight` is `steward check --summary` followed by one line that answers "can I go?":

```
Gate default: ELIGIBLE (71 required: 8 passed, 63 not applicable) · GO
…
GO: gate default is eligible; nothing blocks
```

or `NO-GO: FAIL R-48 contracts/a.toml — no run recorded (+1 more); steward explain R-48`, naming the first result
that blocks the gate. Every gate line of `check` ends with `· GO` or `· NO-GO`, and `steward release readiness` has a
GO / NO-GO line under its title. These are display words: JSON keeps `eligible` and `state`, and exit codes are
unchanged.

## Read decisions and open questions

Run `steward decisions` for a summary or `steward decisions --format json` for `steward.decisions/0.1`: the dated
decisions from the logs and the open questions from the project index and the session handoff, each with its file
and line. See [Read decisions and open questions](decisions.md).

## Set up a project with defaults

Run `steward init --no-prompt` for the default exploratory setup. It prints the file plan before applying it.
Add `--dry-run` to print the plan and leave the repository as it is. With redirected input or output, plain
`steward init` also skips the interactive question.

## Close a session

`steward session close` starts the handoff with “Where things stand”, two sentences based on the recorded state
and the first `--next` step. It keeps the detailed sections below the summary. The Open items section counts open
messages by location and shows up to five, newest first. Use `steward exchange status` for the full list.

## Read session handoff history

Session handoff screening checks for controlled-access accessions alongside the project's configured terms and local user paths.

```sh
steward session history
steward session history --limit 3 --format json
steward session history --show 6ac262bb0c21     # one handoff as committed, read-only
```

![This repository's three committed handoffs on a time line, newest first. Each card names its commit, date, version, next steps and open decisions; beside it, the work recorded since the handoff before it: 28 commits, 7 task records and 2 decisions; then 384 commits, 137 task records and 55 decisions; the oldest has no interval](../assets/handoff-history.svg)

History reads committed versions of the configured `[session] handoff` file, which defaults to
`development/HANDOFF.md`. It follows local Git history reachable from the checked-out commit, newest first in Git
date order, with descendants before their ancestors. Each entry gives the full commit ID, commit date, file path,
state, reported tests, next steps, open decisions, open items, working agreements, read-first paths and signature.
Lists within a handoff keep the order the author wrote them in.

The interval runs from the previous handoff's commit (exclusive) through the displayed handoff's commit
(inclusive). It counts commits, task files newly present at the end of the interval, and new dated entries in
the configured decision logs. The task and decision paths are listed once each, most recently changed first.
The oldest handoff has no interval. A positive `--limit` caps the displayed entries and still includes the interval
for the last displayed handoff when an older one exists.

The command reads local data without changing the repository or contacting a remote. If there are no committed
handoffs, it reports that and shows the current file, if present. JSON uses `steward.handoffs/0.1` and includes
`note` for this case. The current file's `commit`, `date` and `since_previous` are null.

`--show COMMIT` prints the handoff file exactly as it was committed at COMMIT (a commit ID, 4 to 64 hexadecimal
digits) to standard output, read from the Git objects: nothing in the working tree or the index changes. A commit
that did not change the handoff shows it as it stood there; a commit without the file exits 65. In the JSON each
committed handoff gives `show_argv`, the argv that prints it (`["steward", "session", "history", "--show", COMMIT]`),
so a script, a CI job or an agent can open an older handoff without building the command itself.
