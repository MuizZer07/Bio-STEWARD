# Where you are, what is next, what is stale

Three read-only commands answer the questions a person or an agent asks at the start of a session. Every line comes
from the project's own records (git, the ledgers, the exchange folder, the signing queue), never from a guess, and
none of them opens a network connection.

```mermaid
flowchart LR
    H[session handoff] --> N
    M[milestones.toml] --> N
    Q[signing queue] --> N
    X[exchange/] --> N
    S[sprint ledgers] --> N
    T[steward tidy] --> N
    N(["steward next"]):::cmd --> P["a person: what do I do now?"]
    N --> A["an agent: --brief, a few hundred tokens"]
    X --> F(["steward notifications"]):::cmd
    S --> F
    Q --> F
    M --> F
    F --> B["a feed: what changed or waits"]
    classDef cmd fill:#1f6feb,color:#fff,stroke:#1f6feb
```

| Command | Answers | JSON |
|---|---|---|
| `steward next` | Where did I leave off, what is due, what waits on me, what are the agents doing, what has gone stale? | `steward.next/0.1` |
| `steward tidy` | Which tasks, pages, exchange items, branches and memory entries look stale? | `steward.tidy/0.1` |
| `steward notifications` | What changed or waits: a newer CLI, new exchange items, sprint tasks, approvals, gates, milestones? | `steward.notifications/0.1` |

## `steward next`

```console
$ steward next
Where you left off: development/HANDOFF.md (3 days old)
  1. Run the baseline under the frozen contract
  2. Draft the methods
Since last handoff (3)
  sprint       Sprint s1 · Prepare inputs completed (2026-11-26)  [development/sprints/s1.jsonl]
  commit       milestone (2026-11-26)  [git]
  decision     2026-11-20: keep cohort C (2026-11-20)  [development/DECISIONS.md:6]
Next milestone: preprint "Preprint" · 6 days · AT RISK
  blocking: task PRJ-001, signature spend
Waiting on you (2)
  signature    spend (scope task=PRJ-001, expires 2026-12-31T00:00:00Z)
               -> steward authorize sign-pending
  decision     P4: drop cohort C?
               -> steward session start
Waiting on agents (0): nothing
Needs tidying (2): 1 stale task, 1 stale page -> steward tidy
```

- **Where you left off** is the "Next" list of the session handoff (`steward session close` writes it).
- **Since last handoff** is what changed after the handoff was last written, newest first, each with its source:
  commits (up to 50), decisions recorded, exchange items received, sprint ledger events and release tags (`v*`).
  When the handoff is committed and unchanged, "after" means after its commit; otherwise after its file's time.
  Sprint history shows task titles and outcomes. A closure entry opens the saved Markdown report recorded in the
  ledger when that file is available. Otherwise the entry opens the sprint.
- **Next milestone** is the soonest milestone without an outcome, with what blocks it: the gate's blocking rules,
  open tasks, exchange items and signatures that wait (the same reading as `steward timeline`).
- **Waiting on you** includes queued signatures and unverified authorizations, open decisions in the handoff,
  exchange items awaiting a decision, and sprint tasks awaiting an order, retry or review. An accepted task or a
  task in a closed or stopped sprint leaves this queue. An unverified authorization shows the reason and points to
  `steward authorize pending`.
- **Waiting on agents:** sprint tasks running, checking, or ordered and not yet started.
- **Needs tidying:** the counts of `steward tidy`.
- **A tool for this:** at most one suggestion from [the Hangar](hangar.md). `steward hangar no all` switches it off. `--brief` leaves it out.

```mermaid
flowchart LR
  H["session handoff<br/>its commit, or its file's time"] --> W{"after it?"}
  C["commits<br/>(up to 50)"] --> W
  D["decisions<br/>recorded"] --> W
  X["exchange items<br/>received"] --> W
  P["sprint ledger<br/>events"] --> W
  T["release tags<br/>v*"] --> W
  W -- yes --> S["Since last handoff<br/>newest first, each with its source"]
  W -- no --> O["left out"]
  classDef ok fill:#e8f3ec,stroke:#2f9e66,color:#1d2330;
  class S ok;
```

`steward next --brief` prints the same, shorter, for an agent starting a session. Its first line (1.3) counts each
section that has something in it: the changes since the last handoff, what waits on you, what waits on agents, what
blocks the milestone, and what needs tidying (`Open: nothing waiting, nothing to tidy` when none has). An empty section
is left out. `--brief` never shortens what waits on you, the milestone's blockers or the handoff's next steps.
It lists three of the changes and three agent tasks, each section with its count. `steward next --format json` holds
every field, each item with its source record and one command; `since` holds the changes since the handoff, each
with its `kind`, `id`, `title`, `source`, `line` (or null) and `time`. `--now 2026-12-01T09:00:00Z` evaluates at another
time, so a state (a milestone at risk) can be reproduced; `steward timeline --now` does the same.

## `steward tidy`

| Finding | How it is decided |
|---|---|
| Stale task | an open board task whose file, runs and sprint events have not moved for `stale_days` |
| Contradiction | the board says open while a sprint ledger says done; an own exchange item still open after its response arrived |
| Stale page | the handoff is older than `handoff_days`; the handoff or the index names no version as recent as the latest tag |
| Exchange | received and not acknowledged in time; not received by the peer in time; in a local peer's outbox, not received here |
| Leftover | a sprint branch merged into the main branch, and its worktree |
| Memory | in each folder of `[tidy] memory`: entries not changed for `memory_days`, entries naming paths that no longer exist here, duplicates |

Unpulled messages in a local peer's outbox appear newest first by filing date. Each finding shows the peer's
unpulled message count, the item ID, kind and title, and the command to pull from that peer.

Nothing is changed. Thresholds are per project:

```toml
[tidy]
stale_days = 14       # an open task untouched for longer is stale
handoff_days = 7      # a handoff committed longer ago is stale
memory_days = 30      # a memory entry not changed for longer is listed
memory = ["~/.claude/projects/my-project/memory"]   # a harness's folders for this project (read, never changed)
index = "development/INDEX.md"
archive = "development/archive"
```

With `[tidy]` declared, R-88 (advisory: no gate requires it unless you name it) reports the same counts in
`steward check`, except memory and what only a peer's checkout shows (items not delivered are R-53's), which are
outside the repository.

**Nothing is archived or deleted unasked.** The owner decides, for each project, whether a stale task is archived,
deleted or kept. `steward tidy --archive PRJ-001` moves that task file into the archive folder as one change ready to
commit (with `git mv` when the file is tracked); add the folder to `[tasks] archive`. An ID named twice, or two
task files that would land on the same name in the archive folder, is refused before anything moves (exit 65).
Memory belongs to the harness:
the owner, or the agent on the owner's word, cleans it there. The `task-lifecycle` and `progress-audit` skills tell
agents to name the stale items for each project and ask before acting.

## `steward notifications`

```console
$ steward notifications --format json
```

Each item has an `id` (stable while its cause lasts, so a reader can remember what it has read), a `time`, a `kind`,
its `source` record, a `title`, its next `command`, and `urgent`:

| Kind | When | Urgent |
|---|---|---|
| `watchdog_stop`, `watchdog_pause` | a sprint watchdog stopped dispatch or a task reached the pause alert time within the last `--days` days. The notice includes the readings | yes |
| `upgrade` | a received Bio-STEWARD release notice names a version newer than this CLI (the same test as `steward upgrade --check`, prereleases included) | no |
| `exchange` | a received item has no decision yet. Routine responses appear for 14 days after receipt | no |
| `task_finished`, `task_failed` | an active sprint task ended in the last `--days` days (default 14). Accepted or merged completions leave the feed | failed: yes |
| `task_waiting` | a sprint task is ready and waits for its order | no |
| `approval` | a prepared authorization waits for a signature or an existing tag needs attention after verification failed | yes |
| `gate` | a gate eligible in the report given with `--against` is not eligible now (this runs a check) | yes |
| `milestone` | a milestone is at risk or late. At risk uses the internal date, or null when unknown. Late uses the due date and has a distinct ID | no |

Older routine responses remain in the inbox. Unresolved requests and defects stay in the feed at any age.
`--days` sets the sprint completion and failure window.
Only recent watchdog alerts remain in the notification feed after a sprint closes or stops.
Sprint activity remains in the `next.since` history.
Tasks still awaiting an order or review in active sprints appear in `next.waiting_on_human`.

The feed decides nothing for you and keeps no state: which items you have read is the reader's to keep.

`steward notifications --summary` (1.3) is the compact form, one line per item that needs action, each with its
command. An item needs action when it is urgent, when `next` also lists it as waiting on you (`approval`, `exchange`,
`upgrade`, `task_failed`, `task_waiting` or `task_finished`), or when it is a late milestone. Release notices newer
than this CLI share one line that names each notice. A milestone at risk is counted on one line per kind;
`steward timeline --summary` lists each one in full. The first line gives the total and how many need action, and the
last line points to the full feed. The exit code is the full form's. With `--format json`, `--summary` exits 64.

`--against` takes a report written by `steward check --format json`. A file that is not such a report (no
`verdict` object, or `gates` that is not a list) exits 65; with `--format json`, stdout holds a `steward.error/0.1`
document with the code `invalid_input`.

## JSON for cockpit clients

`next.resume.summary` gives a brief account of where the last session stopped and its first next step. The
`read_first` array contains the handoff's reading list as project-relative paths. On received messages,
`excerpt` contains the first sentence of the Decision or Need section, capped at 200 characters. `decision`
contains the first word of a response's Decision section, in lowercase. Either value can be null when the
source does not supply it.

Use `item_key` to recognize the same record in `next` and `notifications`, including a release notice that
appears as an upgrade notification. Use the existing notification `id` to track changes in the feed.

Waiting and unverified approvals use the request nonce as their destination in both feeds.
`next.milestone` gives the selected milestone's `id`, `title` and blockers. Milestone notices carry
`milestone_id` and `milestone_title` alongside the notification's display title.
Open decision rows in `next.waiting_on_human` carry the handoff `question`, its `options` in handoff
order and the one-based `line` in `source`. The action target matches that row's `id`.

An optional `action` describes a destination or a specific operation. Its `kind` and `target` belong together.

| Kind | Target |
|---|---|
| `open_run` | Recorded run ID |
| `open_decision` | Open handoff decision row ID |
| `open_milestone` | Milestone ID |
| `open_file` | Project-relative file path |
| `open_message`, `reply`, `record_noted` | Message ID |
| `run_check` | Check gate name, such as `default` |
| `pull_peer` | Peer code |
| `review_approval` | Approval nonce |
| `open_sprint` | Sprint ID or `sprint/task` |

Some records, such as a merged branch in Tidy or a release tag in Readiness, have no destination in this
set. The new fields are optional under the [1.x stability contract](../stability.md). Existing command and fix
strings remain available as display text. Clients should build arguments from the typed action and ask before
writing records.

*Record — 2026-12-03 · 2026-12-03-s1 C3, edit-and-run · Codex (harness version unknown) · OpenAI ·
exact model ID unknown · Scope is CLI JSON destinations and display fields.*
