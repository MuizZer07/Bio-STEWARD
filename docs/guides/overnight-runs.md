# Overnight runs: keep a long run for later

Some runs are too long to start now. Put them in the run queue, look at what is ready in the evening, approve the ones
you want, and start them.

```mermaid
flowchart LR
  A[runs add] --> B{needs anything?}
  B -- yes --> W[waiting] -- runs ready --> R[ready]
  B -- no --> R
  R -- a person signs with a passkey --> P[approved, 24 h, one start]
  R -. or answers y at a terminal .-> P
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
| approve | `steward runs approve RUN-001 RUN-004`: your agent gets a signing link for you; at a terminal you can also answer `y` |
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

You approve, with your [passkey](sign-on-your-phone.md). An agent can only ask.

```mermaid
sequenceDiagram
  participant A as Agent
  participant Y as You
  A->>Y: a link, for one run or several
  Note over Y: read the runs, machines, hours and units
  Y->>A: Face ID, then the code
  A->>A: authorize receive CODE, then runs approve --authorization TAG
```

- **One signature can cover several runs.** Each may start once. A run on an L4 or with a larger model always has a signature of its own.
- **Read "Applies to" on the page.** It lists every run with its machine, hours and units. Steward refuses a signature whose text is not the one it writes itself.
  Above it the page always says "Start one long run", also when the signature covers several.
- **At each start** Steward reads the signature again: its text, its 24 hours, and whether you took it back. The start is also recorded in your own folder,
  `~/.config/steward`, so an older copy of the queue or a second checkout cannot use the signature again. A program that can write in that folder could remove the record.
- **No passkey in this project yet?** Steward offers the one you already use elsewhere. You add it, sign that change and pin it once.
- **At a terminal** you can answer `y` instead, or add `--sign` to get the link.

An approval covers one start of exactly the run you were shown, for 24 hours: the command, the folder, and the content of
every file the command names. If one of them changes, approve again. Files that a program finds by itself (imports,
`python -m`) are not covered. For a runbook, only a command written in it can start. A paid run (`--cost paid`) also needs a signed
spend: `steward run --queue RUN-002 --authorization TAG`.

**How far to trust an approval at a terminal.** It is a record that anyone with access to the files could write. The tool refuses an agent that it recognises, but
a program that writes the queue file by hand, or restores an older copy, can imitate one. Use a signature where that
matters.

## While it runs

```mermaid
flowchart LR
  L[the job's output] --> R{plain rules}
  R -- the same failure 5 times --> F[flag: worth a look]
  R -- starts over before its end --> F
  R -- steps 3 times slower than at first --> F
  R -- no error code, many failures --> F
  F --> G[the run goes on;<br/>you or your agent look]
```

- **A flag never stops a run** and says nothing about the result. The limits in `[run]` still stop one.
- The rules read output only, here or on the rented machine. No model is used. They can miss trouble and can flag a harmless line.
- `steward runs watch RUN_ID` waits quietly and answers once: the run ended, was silent for 30 minutes (`--quiet-min`), or raised a flag. It then names the command to go on waiting.

## Files a run reads

`steward run` lists the repository files that the command names and that you did not declare with `--input`. Add
`--infer-inputs` to record them with their hashes. They are marked as inferred, and no rule counts them as declared
inputs.
