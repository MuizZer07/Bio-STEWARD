# Overnight runs: keep a long run for later

Some runs are too long to start now. Put them in the run queue, look at what is ready in the evening, approve the ones
you want, and start them.

```mermaid
flowchart LR
  A[runs add] --> B{needs anything?}
  B -- yes --> W[waiting] -- runs ready --> R[ready]
  B -- no --> R
  R -- a person: runs approve --> P[approved, 24 h, one start]
  P -- run --queue ID --> S[started]
  S -- runs done --> D[done: actual against estimate]
  S -- failed: approve again --> P
```

| You want to | Command |
|---|---|
| see whether an estimate is likely to hold | `steward runs estimate --estimate-min 90 --label embed` |
| keep a run for later (starts nothing) | `steward runs add --title "Embed the corpus" --estimate-min 90 --mem 8000 --slot local-model -- python embed.py` |
| see every entry | `steward runs list` (`--table FILE` also writes a table to commit) |
| plan the night | `steward runs tonight` |
| approve | `steward runs approve RUN-001 RUN-004` |
| start an approved run | `steward run --queue RUN-001` |
| close it | `steward runs done RUN-001`, or `steward runs drop RUN-001 --reason "..."` |

## Settings

```toml
[run]
ask_over_min = 30       # an agent asks "now, or later?" above this
queue_mem_mb = 24000    # memory that runs planned side by side may use (default: 75 % of the machine)

[run.slots]
local-model = 1         # one local model at a time
```

## What `runs tonight` tells you

- **Only ready entries.** An entry with `--needs "..."` waits until `steward runs ready ID`; one with `--after ID` waits
  until that entry is done.
- **An order, with reasons.** Runs that others wait for come first, then the oldest.
- **What can run together.** Two runs on one single-permit slot are never planned together, and the memory of runs side
  by side stays under the limit. A run without a time or memory figure is planned alone.
- **The total time, twice.** By the estimates, and by what earlier runs like them took. The second figure needs five
  finished runs with the same label or command.

The plan is advice. Nothing starts by itself: you or an agent start each run.

## Who approves

A person approves, at a terminal. An agent that tries is refused. With a [signing key](signing-ahead.md), one entry can
be approved by a signature instead (action `run.approve`; the refusal prints the exact command).

An approval covers one start of exactly the run you were shown, for 24 hours: the command, the folder, and the content of
every file the command names. If one of them changes, approve again. Files that a program finds by itself (imports,
`python -m`) are not covered. For a runbook, only a command written in it can start. A paid run (`--cost paid`) also needs a signed
spend: `steward run --queue RUN-002 --authorization TAG`.

**How far to trust an approval at a terminal.** It is a record that anyone with access to the files could write. The tool refuses an agent that it recognises, but
a program that writes the queue file by hand, or restores an older copy, can imitate one. Use a signature where that
matters. You can [sign on your phone](sign-on-your-phone.md).

## Files a run reads

`steward run` lists the repository files that the command names and that you did not declare with `--input`. Add
`--infer-inputs` to record them with their hashes. They are marked as inferred, and no rule counts them as declared
inputs.
