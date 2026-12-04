# Delegate to other agents

Each project names one **master** agent and an ordered list of **workers**. The master hands self-contained,
specified subtasks to the workers; steward skips any worker that hits a usage limit, is signed out, is missing, or
cannot start its sandbox, and hands the task to the next worker or back to the master on the same branch. A worker's
passing task enters **review** until the master verifies and accepts it. Nothing merges, signs or publishes by itself.

![Delegation flow: an auto task starts on worker 1; a limited or unavailable worker redelegates to the next worker or the master; a worker's passing task enters review until the master accepts or asks for rework](../assets/delegation-flow.svg)

## 1. Configure the master and workers

Run `steward agents setup` once in the project:

```bash
steward agents setup                       # finds claude, codex, agy and muse; shows the diff; asks before writing
steward agents setup --yes                 # writes without asking (scripts, CI)
steward agents setup --master claude-code  # choose a specific master
```

It writes `[delegation]` (and `[delegation.models]` when a worker has a default model) to `steward.toml`:

```toml
[delegation]
master = "claude-code"                 # reviews, fixes and merges; fallback when no worker can run
workers = ["codex", "antigravity"]     # tried in order
on_limit = "next"                      # "next" | "master" | "wait"

[delegation.models]
antigravity = "gemini-4-neon-high"
```

- **Local only.** Setup looks for `claude`, `codex`, `agy` and `muse` on `PATH` and in their known install folders (for
  example `~/.gemini/bin/agy`, `~/.local/bin/muse`). It reads `--version` and each CLI's local sign-in status subcommand (`claude auth status`,
  `codex login status`) only when `--help` lists it; Muse Code's only account command (`muse usage`) asks its provider,
  so its sign-in shows as not known until a run says otherwise. No prompt is passed, no model is called, and steward opens no
  network connection.
- **AGENTS block.** When `AGENTS.md` carries steward's delimited block (`<!-- >>> steward -->`), `steward agents setup`
  and `steward init` update it to name the project's master and workers so every agent session sees the same roles.
- **Onboarding and checks.** `steward init` offers `steward agents setup` when it finds an installed agent CLI and no
  `[delegation]` table, and asks interactively only when both stdin and stdout are terminals (pass `--no-prompt` to
  skip the prompt). With `[delegation]` declared, `steward check agents` runs advisory rule **R-89**, reporting any
  configured agent that is not installed.

## 2. Check who can run

```bash
steward agents status --availability                # local blackouts and active sprint workers
steward agents status --availability --format json  # steward.agents_availability/0.1
steward agents status                               # project observations
steward agents status --format json                 # steward.agents_status/0.1
```

Steward learns availability from what actually happened, never from a paid probe. When a worker run ends because of a
usage or rate limit, sign-out, missing executable, or sandbox start failure, steward reads only the end of the log (and
only error events of a JSON-lines log) against one table of endings per agent, extracts any printed reset time (default
one hour when none is printed), and appends the record to the hash-chained local availability ledger
`.steward/agents/availability.jsonl`. Any other exit is a task failure and is not re-delegated.

### Pause a coworker on this machine

Run these commands on the CLI host. Replace the example expiry with a future instant and use the ID printed by
`blackout` when you resume.

```bash
steward agents blackout codex --until 2027-07-01T14:00:00-04:00 --reason "Subscription hold"
steward agents resume codex --id BLACKOUT_ID --reason "Ready to run again"
```

The timestamp needs an explicit UTC offset. Give a short operational reason and keep credentials, account
identifiers, file paths and provider output out of it. The policy uses the canonical coworker across projects,
linked worktrees and model choices on the same CLI host. `claude` names `claude-code`, and `agy` and `gemini`
name `antigravity`. Use `agents status --availability` to see open blackouts and active sprint providers, each
newest first. The response includes the clock used for the countdown, expiry, reason and remaining seconds.
`AVAILABLE` indicates eligibility under the local policy. Project observations such as usage limits and sign-out
appear separately. Status reads local state and performs no provider calls.

At expiry the countdown reaches zero and status says **Resume required**. The worker stays blocked until you
resolve that ID. Resume works before or after expiry. A repeat can report a newer restriction, and leaves that
restriction in force. Resuming a worker leaves any project usage hold in effect. A provider already in flight
can finish, even if the availability screen shows a blackout next to it.

The owner-only store is in `$XDG_STATE_HOME/bio-steward` or `~/.local/state/bio-steward`. It contains
`blackouts.jsonl` and `blackouts.initialized`. The store uses a hash chain checked against its recorded head.
If the CLI reports damaged, linked or unreadable state, governed launches refuse. Inspect the local diagnostic
and restore both files together from a known-good backup with directory mode `0700` and file mode `0600`.
After interrupted first initialization, confirm any restrictions that need to be entered before setting both
files aside and re-entering those restrictions. Project configuration cannot select another store.

## 3. When the master delegates, and what it keeps

| Role | Responsibility |
|---|---|
| **Workers** | Self-contained, specified subtasks with clear file scope and checkable acceptance commands (`done` commands or a review brief) |
| **Master** | Reviewing worker output, fixing or asking for rework, running `steward sprint accept`, merging branches, and anything that needs a human signature (spend, policy changes, unsealing, releases) |

Both the `using-steward` and `task-lifecycle` skills carry these rules so the master delegates routinely instead of
doing every subtask itself.

## 4. Delegate a brief or a sprint task

The privacy screen refuses to export a task brief that contains a controlled-access accession.

**Headless brief dispatch (`--to auto`):**

```bash
steward task dispatch development/tasks/T-007.md --to auto
```

Steward tries the configured headless workers (`codex`, `antigravity`, `muse`) in order and skips workers who
are blacked out, limited, signed out or missing. If a run ends in "cannot run", steward records the ending in `.steward/agents/availability.jsonl`
and runs the next worker. When no worker can run, it exits `75` and explains the block. A manual blackout
requires explicit resume, including with `on_limit = "wait"`. See [Dispatch a task to another agent](dispatch.md) for brief templates and
`--inline`.

**Supervised sprint tasks (`agent = "auto"`):**

```toml
[[task]]
id = "T1"
title = "Add the contig check"
agent = "auto"                    # first available worker in [delegation]
prompt = "…"
permissions = "edit-and-run"
done = ["python -m pytest -q"]
```

```bash
steward sprint check day1                      # prints the order each auto task will try and who can run now
steward sprint start day1                      # dispatches each ordered task to the first available worker
steward sprint status day1 --format json       # shows review, waiting until, redelegated, and attempts newest first
```

When a worker cannot run, the supervisor records `redelegated` (with the worker, reason and reset time) in both the
sprint ledger and `.steward/agents/availability.jsonl`, then starts the next available worker on the **same branch**,
keeping any earlier commits. A limited worker is skipped until its reset time passes.

The CLI checks manual policy before preparing a checkout and again while starting the provider. Automatic
selection filters blackouts during normal dispatch, retry, rework, re-delegation and master fallback. A named
launch refuses and waits for a new explicit attempt. A refusal consumes no worker attempt or token spend.
A task awaiting independent review stays in review until an eligible independent reviewer can verify it.
Keep using governed dispatch when a worker is blocked. Raw provider clients, generic `steward run`, shell
tasks and externally launched briefs fall outside identity-aware enforcement.

**What counts as "cannot run" (0.25.0 additions).** Besides a limit, signing out, a missing CLI or a sandbox that did
not start: a headless Antigravity run that ends because a tool needed a permission it could not prompt for
("… permission … auto-denied"). Its uncommitted work is committed to the task branch (as Codex's is after a limit),
the ending is recorded with state `refused`, and the next agent takes the task. A refused command says nothing about
the agent's availability, so Antigravity stays available for other tasks.

**Muse Code (`muse`, 1.1.0, beta).** Meta's terminal agent runs with `muse exec`, its own sandbox and approval check on
(steward never passes `--yolo` or `--disable-sandbox`); a review adds `--disable-write`, and like Codex a writing
sprint task is committed by the sprint after it exits. `--no-foreign-personal-context` keeps another agent's personal
rules out of its run. Steward reads its "not signed in" ending (`missing meta credentials …`) and moves the task on.
Its usage-limit text is not recorded yet, so until a later release a Muse Code limit ends the task as a failure
rather than re-delegating it. It is a beta: checked with Muse's offline `echo` provider, not yet on real model runs.

**What a task requires decides who may take it.** `agent = "auto"` and every re-delegation skip an agent that cannot
offer what the task `requires`:

| Agent | Offers |
|---|---|
| Claude Code | display, network |
| Codex | network |
| Antigravity | nothing (no network, no display) |
| Muse Code | network (its sandbox network is `restricted` unless a task requires network) |

So a task with `requires = ["network"]` (one that runs `npm ci` or fetches fixtures, for example) never goes to
Antigravity, and one with `requires = ["display"]` goes only to Claude Code. `steward sprint check` prints the agents
each task's requirements rule out (`delegation: T1 requires network: never given to antigravity (cannot offer
network)`).

| `on_limit` | When a worker cannot run | When no worker can run |
|---|---|---|
| `"next"` (default) | Try the next available worker | The master runs the task |
| `"master"` | The master runs the task at once | The master runs the task |
| `"wait"` | Try the next available worker | Task enters `waiting` until the earliest reset time, shown in `steward sprint status` and `steward next` |

## 5. Review, accept or rework

A worker task whose `done` commands exit 0 ends in **review**, not `done`. Steward writes a review brief at
`.steward/sprints/<sprint>/<task>.review.md` containing the diff summary, commits newest first, each check's exit code
and output tail, any re-delegations, and the deviations sections of any task records the branch changed.

```bash
steward next                                          # lists tasks waiting in review and tasks waiting on a reset
steward sprint accept day1 T1                         # master verified the branch: mark done
steward sprint rework day1 T1 --note "…"              # send back to the last agent with the note in its prompt
steward sprint rework day1 T1 --note "…" --to master  # hand rework to the master
```

A task run by the master ends directly in `done` when its checks pass. Steward never merges branches: merging remains
the master's step under the project's rules. See [Run a supervised sprint](sprint.md) for the full sprint lifecycle.

## 6. Records and token tracking

With `[delegation]` configured, the sprint supervisor records each attempt in `development/agents.jsonl` under task
`<sprint>/<task>` with its agent, provider, model, timestamps and outcome. `steward tokens report` reports each attempt
of the task—including re-delegated ones—with the tokens recorded in that agent's session logs. See
[Track tokens per task](tokens.md).

*Record — 2026-12-03 · S3 C3, edit-and-run · Codex (harness version unknown) · OpenAI · exact model ID unknown · Scope covers CLI coworker policy and status.*
