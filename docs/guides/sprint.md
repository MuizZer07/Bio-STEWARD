# Run a supervised sprint

A sprint is a list of tasks for a window of time (a day, an afternoon), each done by a coding agent or a command,
started one by one when you give the order. Steward supervises each through `steward run` (time and hang limits, the
run ledger), keeps each in its own branch, and decides that a task is done only when its commands pass. It never
merges, approves or signs for an agent.

![A sprint task's states: proposed, planned, ready, running, checking, then done or failed; a failed task is retried or rechecked](../assets/sprint-states.svg)

## Browse sprint history

```bash
steward sprint list
steward sprint list --format json
```

![This repository's sprint history, newest first: five finished sprints, each a row with one cell per task (done in green, skipped in grey), the elapsed time, the agents and how many tasks each ran, and the counts accepted by the master and merged](../assets/sprint-history.svg)

The command lists the plans in `development/sprints/` by window start, newest first. For each sprint it shows
the plan path, window, dispatch mode, parallel limit, and task counts. State counts come from the same ledger
state calculation as `steward sprint status`. Agent counts use recorded runs, newest agent activity first.
A task counts once per agent that ran it, even across retries. A task that moves between agents counts for
each agent that ran it.

Accepted and reworked totals count distinct tasks with the corresponding ledger events. The merged total
counts done tasks whose branch tip is in the sprint base, using the same local Git check as the sprint report.
The report path appears when the report exists. Started and finished are the timestamps of the first and last
ledger entries. The elapsed time is their difference in seconds. JSON uses `null` for a missing report or
missing ledger times.

The JSON document is tagged `steward.sprints/0.1`. Each entry in `sprints` carries `task_count` and
`state_counts`, `agents` with an agent and its task count, `merged`, `accepted`, `reworked`, `report`,
`started`, `finished`, and `elapsed_seconds` alongside the plan details. A closed sprint (see [Close a sprint](#close-a-sprint))
also carries `closed`, with the time and `via` (`close` or `stop`); the text marks its row `closed`. The command reads local files and Git
and makes no network calls. An invalid plan or ledger produces a diagnostic and exits with status 65.

## 1. Plan
```bash
steward sprint plan day1                       # from the board's open tasks
steward sprint plan day1 --from exchange       # from the open requests of other projects
steward sprint plan day1 --milestone ismb-2027 # from a milestone's open tasks
```
Edit `development/sprints/day1.toml`:

```toml
schema = "steward.sprint/0.1"
[sprint]
id = "day1"
window = { start = 2026-11-25T09:00:00+00:00, end = 2026-11-25T18:00:00+00:00 }
max_parallel = 2
dispatch = "order"          # tasks start only on `steward sprint go`; "auto" starts each when what it waits for is done

[[task]]
id = "T1"
title = "Fix the leakage check for grouped splits"
ref = "BP-110"
agent = "claude-code"        # claude-code | codex | antigravity | shell
model = "opus"
prompt = "Resolve BP-110. Write the regression test first."
permissions = "edit-and-run" # read-only | edit (the default) | edit-and-run
allow = ["make test"]        # command prefixes the agent may also run
deny = ["rm -rf"]            # added to the default deny list
requires = []                # what the run must offer: display, network
after = []
limits = { wall_minutes = 90, idle_minutes = 15 }
done = ["python -m pytest -q", "steward check --gate default"]
needs = ["spend"]            # signatures it will need: policy.change, spend, unseal, amend, waiver
```

**Checks that must not run together (0.25.0).** Some checks fail when two start at once: several editor test hosts
starting together, for example, abort during application registration on macOS. Mark such a command `serial`:

```toml
done = ["npm run lint", { command = "npm test", serial = true }]
```

A serial command waits for the sprint's serial lock (`.steward/sprints/<sprint>/serial.lock`) and holds it while it
runs, so parallel tasks run such checks one at a time; the other commands do not wait. Every done command of a task
with `requires = ["display"]` is serial without the mark. The dispatcher and `steward sprint recheck` take the same
lock. `sprint check` lists the serial commands (`serial: T1: npm test (marked serial; …)`), and each serial check's
result says `"serial": true` in `sprint status --format json`. A stop or the end of the window while a command waits
leaves it not run.

![Three tasks finish together: their plain commands run side by side, while their serial commands wait for the sprint's serial lock and run one after another, each holding the lock](../assets/serial-checks.svg)

The lock covers the done commands the sprint runs (the dispatcher's and `sprint recheck`'s). Tests an agent starts by
itself during its run take it through `steward sprint serial` (below). It is per sprint: two sprints running at once do
not share it.

**Run any command under the lock (S7).** `steward sprint serial -- CMD…` waits for the same serial lock, runs CMD with
the terminal's standard streams, and exits with CMD's exit code:

```bash
steward sprint serial -- npm run test:host    # one display host at a time across the sprint
```

![Which lock steward sprint serial takes: inside a sprint, an agent's own test run and the dispatcher's serial checks share the sprint's lock in the main checkout; outside a sprint it takes the repository's lock, .steward/serial.lock; a serial done command that already holds the lock (STEWARD_SERIAL_LOCK) runs at once. It exits with CMD's exit code, 127 for a missing command and 64 for none](../assets/sprint-serial.svg)

- **Inside a sprint** (`STEWARD_SPRINT_ID` is set, or the branch is `sprint/<sprint>/<task>`) it takes the sprint's
  lock in the main checkout, also from a task's worktree, so an agent's own test run and the dispatcher's serial
  checks never overlap.
- **Outside a sprint** it takes a repository-wide lock, `.steward/serial.lock`.
- A command already running under that lock (a serial done command; `STEWARD_SERIAL_LOCK` names the lock) runs at
  once, so a done command may call `sprint serial` itself.
- While it waits it says so once on standard error. A missing command exits 127.

The prompt of a task with `requires = ["display"]` tells its agent to run display hosts through `sprint serial`; any
other sprint prompt can say the same in its own words.

`steward sprint check day1` validates it (no cycles, every task has `done` commands), prints the permissions each task
runs with, and lists the signatures needed. Optional settings under `[sprint]`: `base = "main"` (the branch the work
starts from and merges into; default: the branch checked out) and `worktree_root = "~/wt"` (where the worktrees go;
default `.steward/sprints`). Tools with path limits fail in deep worktrees: a Unix socket path, for example, may be
at most about 104 characters, so a short `worktree_root` helps.

## Permissions
A headless agent refuses every tool that needs approval, so each adapter maps the task's `permissions` to the agent's
own flags:

| `permissions` | Claude Code | Codex | Antigravity |
|---|---|---|---|
| `read-only` | reads, read-only git; edits refused | `-s read-only` | read-only commands |
| `edit` (default) | `acceptEdits`; edits, `git add`, `git commit` | `-s workspace-write`; committed by the sprint after it exits | read-only commands, `git add`, `git commit` |
| `edit-and-run` | as `edit`, and any command | as `edit` (its sandbox runs commands either way) | as `edit`, and the build and test commands of `task dispatch` that an `allow` entry may name (never `env`, `python`, `python3`, `awk`, `uv` or `git` as a whole) |

Every agent task also gets the **default deny list**: `git push`, `git merge`, `git rebase`, `git reset`, `git tag`,
`git update-ref`, `git filter-branch`, `steward authorize|release|spend|unseal|sprint`, `gh release`, `gh pr merge` and
the publishing commands of npm, twine, uv and cargo. A task's `deny` adds to it; an `allow` entry that names one of
them makes the sprint file invalid. An `allow` entry is compared in a normal form: spaces collapsed, a program path
read as its name (`/usr/bin/git push` is `git push`), wrappers removed (`env`, `sh -c`, `bash -c`, `nohup`, `xargs`,
`uv run`), git's global options removed (`git -C dir push` is `git push`) and `python -m steward.cli` read as
`steward`, all in lower case (a case-insensitive file system runs `GIT` as `git`). An entry that covers a denied
command is refused too: `git`, `git*`, `steward`, `gh`, `env`. Name the exact prefix instead.

**What an `allow` entry may be.** Broad forms are refused outright rather than read option by option:

- its first word may not be a shell, a wrapper or a launcher: `env`, `sudo`, `doas`, `nohup`, `xargs`, `command`,
  `exec`, `time`, `nice`, `timeout`, `stdbuf`, `strace`, `script`, `sh`, `bash`, `zsh`, `dash`, `ksh`, `fish`,
  `csh`, `tcsh`, `uvx`, `npx`, `pipx`, `pnpx`, `bunx` and a few more of the same kind;
- it may not start with an interpreter, versioned or not (`python`, `python3.13`, `node`, `perl`, `ruby`, `awk`, …),
  except `python -m pytest` or `python3 -m pytest`, with no option before `-m`;
- a program that has a denied subcommand (`git`, `gh`, `npm`, `uv`, `cargo`, `twine`, `steward`) needs that
  subcommand named, with no option before it; subcommands that run other commands (`npm exec`, `uv tool`, `gh api`,
  `git config`, `steward run`, …) are refused;
- `uv run PROGRAM` is checked again on PROGRAM by these rules. Only `-q`, `--frozen`, `--locked`, `--offline`,
  `--no-sync`, `--all-extras`, `--dev`, `--no-dev`, `--extra X`, `--group X` and `--package X` may come before it;
- shell characters and globs (`; & | $ < > * ?`, backticks) are refused.

| Accepted | Refused (why) |
|---|---|
| `make test`, `npm test`, `npm run build` | `env -u HOME git push` (a wrapper) |
| `git status`, `git diff` | `bash -o errexit -c 'git push'` (a shell) |
| `pytest`, `python -m pytest`, `python3 -m pytest -q` | `python3.13`, `python3 -P -m steward.cli authorize` (an interpreter) |
| `uv run pytest`, `uv run --extra dev python -m pytest` | `uv --no-config publish`, `npm -s publish`, `cargo +nightly publish` (an option before the subcommand) |
| `gh pr view`, `cargo test`, `steward check` | `uvx twine upload`, `npx steward authorize` (a launcher); `GIT push` (a denied command) |

A command the agent may run can still run others through the project's own files (`make test` runs the Makefile,
`npm run build` the package's scripts). An `edit` task can change those files, so a reviewer reads them with the
branch.

Claude Code receives the lists as `--allowedTools` and `--disallowedTools` (a denied pattern wins over an allowed
one); Antigravity receives them in a session-only settings file. **Codex has no list of commands**: its prompt names
the denied commands, but nothing enforces them; its sandbox enforces only a read-only `.git` and, unless
`requires = ["network"]`, no network. With network on, publishing commands are not blocked. `sprint check` says so
for each Codex task. These are patterns, not a sandbox: a command can still be reached in a form no pattern names
(for example under an `edit-and-run` task's general `Bash`), so keep the branch protections on the remote.

**Claude Code's Edit and Write are not limited to the worktree.** With `edit` or `edit-and-run`, a Claude Code task
can write any file the user can, the sprint file and its ledger in the main checkout included; only its prompt asks
it not to. The dispatcher guards its own inputs (see *Changes to the sprint file while it runs* below), but run
such tasks inside an operating-system sandbox or a separate user account when the files outside the worktree matter.

Codex's sandbox cannot write `.git`, so a Codex task's work is committed after Codex exits, with the message
`TITLE (sprint ID, TASK; written by Codex, committed by the sprint task)`. That commit step runs outside Codex's
sandbox, so it runs git with no hooks (`core.hooksPath=/dev/null`, `--no-verify`), no fsmonitor and no
repository-selected programs. Codex's sandbox has no display: a task with
`requires = ["display"]` (GUI or editor-host tests) cannot use the codex adapter.

## 2. Signatures before you leave
For each signature the tasks need, `check` and `start` say how to handle it: **sign ahead** (spend, unsealing: a
budget and an expiry at the end of the window) or **sign later** (policy changes: they wait for
`steward authorize sign-pending`). See [Sign ahead, or sign later](signing-ahead.md).

## 3. Run
```bash
steward sprint go day1 T1          # the order for T1
steward sprint start day1          # dispatch what has its order; with none ordered yet, wait for one; then return when nothing more can start
steward sprint start day1 --watch  # stay: orders, retries and rechecks until every task is finished, the window ends or `sprint stop`
steward sprint status day1 [--format json]
steward sprint watch day1          # one line per new event; ends when nothing runs and nothing ordered waits
steward sprint hold day1 T2 / skip day1 T2 --reason "…" / go day1 T2 --retry
steward sprint recheck day1 T2     # a failed task whose work is fixed on its branch: run its done commands again
steward sprint add day1 T13        # a task written into the file after the sprint opened
steward sprint reload day1         # use an edit of the sprint file made while a task ran
steward sprint stop day1 [--now]   # --now also stops the running tasks (each run records its interruption)
steward sprint close day1          # S7: stop, write the report, record closed (refused while a task runs)
steward sprint serial -- CMD       # S7: run CMD under the sprint's serial lock (repository-wide outside a sprint)
steward sprint accept day1 T1      # 0.23.0: a worker's task in review, verified by the master: done
steward sprint rework day1 T1 --note "…"  # 0.23.0: send it back (to the same agent, or --to master)
```

**Delegated tasks (0.23.0).** With `[delegation]` in `steward.toml`, `agent = "auto"` gives a task to the first
available worker, and a worker that cannot run (a usage limit, not signed in, not installed, a sandbox that did not
start) hands it to the next one on the same branch (**redelegated**), or to the master, or makes it wait until the
earliest reset time (**waiting**), as `on_limit` says. A task that names a worker (`agent = "codex"` or
`"antigravity"`) moves the same way when that worker cannot run, and a Codex run stopped by a limit has its partial
work committed first. 0.25.0: a headless Antigravity run that ends because a command needed a permission it could not
ask for ("… permission … auto-denied") is a "cannot run" ending too: its uncommitted work is committed and the task
re-delegated. Auto tasks and re-delegated ones go only to an agent that can offer what the task `requires`:
Antigravity offers no network, so a task with `requires = ["network"]` goes to Codex or the master, and `sprint check`
says which agents a task's requirements rule out. A worker's task whose done commands pass ends in **review**
with a brief for the master, until `sprint accept` or `sprint rework`. See
[Delegate to other agents](delegation.md).

![A delegated task: a worker that cannot run hands it to the next worker or the master; a passing task waits in review for accept or rework](../assets/delegation-flow.svg)

Each task runs in `.steward/sprints/<sprint>/<task>` (or under `worktree_root`) on the branch `sprint/<sprint>/<task>`.
When its run ends, its `done` commands run there: all exit 0 and nothing uncommitted → **done**; otherwise **failed**
(an uncommitted change is named by its path), and what waits for it is **blocked**. Nothing starts outside the
window, or when it could not finish before the window ends; `status` says when the window is not open. Done commands
can use `STEWARD_SPRINT_BASE`, `STEWARD_SPRINT_BRANCH`, `STEWARD_SPRINT_TASK` and `STEWARD_SPRINT_ID` instead of
naming the base branch.

**Waiting for the first order (0.22.0).** `steward sprint start` with no task ordered yet waits: it says which tasks
wait (`waiting for orders: steward sprint go day1 T1 …`) and starts each as its `go` arrives, until the window ends or
`steward sprint stop day1`. Once it has started a task, it returns when nothing more can start, as before; `--watch`
also stays for retries and rechecks.

**R-71 in a task's worktree (0.22.0).** The dispatcher writes the sprint ledger in the main checkout, so a worktree's
committed copy can be older (after a `sprint add`, for example). On a task branch (`sprint/<sprint>/<task>`) in a
linked worktree, R-71 reads the main checkout's ledger and says so in its result. Anywhere else it reads the ledger in
the checkout it runs in.

**Newest first.** `steward sprint status day1` prints the task that changed last first. The JSON
(`--format json`) keeps the dispatch order; each document schema says its order.

### Changes to the sprint file while it runs
The dispatcher reads the sprint file again before each dispatch, **while no task runs**: an edit is printed, recorded
in the ledger, and used from then on (an invalid edit is not used). An edit made **while a task runs** (by you, or by
an agent that wrote outside its worktree) is recorded and not used, also after that task ends, until you order it:
`steward sprint reload day1` (an order by the human in the ledger). A running task always keeps the definition it
started with (its command, done commands and permissions): a change to it is recorded as refused and never run; its
next attempt (`go --retry`) uses the file as reloaded. Several worktrees and log folders are made one folder at a
time without following a link, so a linked `.steward/sprints` cannot move them outside the repository. A task added
to the file after the sprint opened waits as **proposed** until `steward sprint add` records it.

## Watch a running sprint
Each task's output goes to `.steward/sprints/<sprint>/<task>.log` (git-ignored, so never in a published export).
The agent adapters ask for their JSON event stream (Claude Code `--output-format stream-json`, Codex `--json`), so
`steward sprint status day1 --format json` (`steward.sprint_status/0.1`) can name, for each task, its run and logs,
its start and end, the commits and changed files on its branch, the last commit's subject, its checks with their exit
codes, and its last tool step: the tool and its command or path on one line, never a file's contents.
`steward sprint watch day1` prints the same as events:

```text
09:02:11 T1 running (claude-code) on sprint/day1/T1; log .steward/sprints/day1/T1.log
T1 step Bash: python -m pytest -q
T1 commit 3f2a1c9e0b4d Fix grouped splits
09:41:57 T1 checking
09:43:02 T1 done: 2 of 2 checks passed (python -m pytest -q -> 0; steward check --gate default -> 0)
```

Both read the ledger, git and the task logs; no model is called.

## Close a sprint

```bash
steward sprint close day1
```

![steward sprint close ID: while a task is running or checking it is refused with exit 65 and nothing recorded; otherwise it records a stop unless one is recorded, writes the report and records closed with the count of each task state. A stopped sprint whose tasks are all done or skipped is also closed, with no new record. sprint list and sprint status show closed with its time and via; release readiness item 5 leaves it out](../assets/sprint-close.svg)

`sprint close` ends a sprint for good, in three steps: it records a stop (unless one is recorded already), writes the
report (`development/sprints/day1-report.md`, as `sprint report` does), and records `closed` in the sprint ledger
with the report's path and the count of each task state. It is refused (exit 65, nothing recorded) while a task runs
or checks: wait for the task to end, or `steward sprint stop day1 --now`, then close. Closing a closed sprint records
nothing.

A sprint is **closed** when:

- `sprint close` recorded it (`via: "close"`), or
- a stop is recorded and every task of its plan is done or skipped (`via: "stop"`). A sprint stopped this way before
  `sprint close` existed counts as closed with no new record.

`sprint list` and `sprint status` show it: the text says `closed` with its time, and `--format json` adds
`closed: {time, via}` (the field is there only for a closed sprint). `steward release readiness` item 5 does not count
a closed sprint as open, whatever its window says.

## When to commit the ledgers
The sprint ledger (`development/sprints/<id>.jsonl`) and the run ledger are written in the main checkout while the
sprint runs, so `git status` shows them changed. Commit them with each merge of a task's branch, and once more with
the report.

## 4. Report and merge
`steward sprint report day1` writes `development/sprints/day1-report.md`: each task, its agent, its state, its
checks, whether its branch is merged (read from git), and the branches still waiting for your merge. Review and merge
them yourself.

For scripts that gate on `steward check`: its exit code is the gate's, so a FAIL outside every gate exits 0. Use
`steward check --fail-on fail` (or `--fail-on incomplete`) to exit non-zero on any such result.
