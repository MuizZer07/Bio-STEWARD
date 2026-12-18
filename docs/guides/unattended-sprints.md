# Unattended sprints (1.3)

A sprint can keep working while you sleep or step away. Bio-STEWARD keeps three rules while you are gone. Only the
work you approved runs. Anything that needs you waits as a **decision**, and the other work goes on. Nothing you
alone may decide is decided for you.

![Evening: approve the envelope; night: the dispatcher runs inside it and queues decisions; morning: the debrief and your answers](../assets/unattended-sprints.svg)

| Word | Plain meaning | Command |
|---|---|---|
| available | you answer; the usual behaviour | `steward researcher available` |
| away | you are gone until a time; nothing waits on you while other eligible work exists | `steward researcher away --until 08:00` |
| overnight | away, and one sprint runs inside the execution envelope you approved | `steward researcher overnight --sprint ID` |
| paused: ground stop (this project) | no new task of this project starts; running tasks continue | `steward researcher pause` |
| overdue | the time you gave has passed; you are expected back, not confirmed back | (read only) |
| holding (waiting) | a task that may not start yet | `steward sprint status ID` |
| execution envelope | what the sprint may do while you are away | `[sprint.unattended]` |
| decision | something only you can answer, written as a record | `steward researcher decisions` |
| debrief (morning briefing) | what the records say happened, for your return | `steward researcher debrief` |

## Say where you are

```bash
steward researcher status                       # anyone may read it; --format json (steward.researcher_status/0.1)
steward researcher away --until "tomorrow 08:00" --note "conference"
steward researcher available                    # you are back: ends away, overnight or a pause
```

The state lives in `.steward/availability.json` in each project. It is not committed, because it is personal and
changes often. If a project has none, a default for the machine applies. Set it with `--machine`. It is kept
owner-only beside the coworker blackouts and the RTC record (`$XDG_STATE_HOME/bio-steward`, else
`~/.local/state/bio-steward`). A project's own setting always wins. Each project keeps its own state, so two
projects can run at once, one overnight and one away.

**Only you set it.** These commands run only at a terminal, the same check as `steward rtc ground-stop`. An agent
can read your availability, but it can never set it. Setting `overnight` widens what runs while you are away, so it is
your decision.

**Reaching the time changes nothing.** At 08:00 the state reads `overdue: expected back at 08:00; not confirmed`, in
`steward researcher status` and in `steward next`. The sprint still runs only what the envelope already allowed. No
permission is extended and no decision counts as approved. Only `steward researcher available` ends the absence.

Each change is also written to the ledger of every open sprint in the project: the mode, the times and who set it.
Your free-text note stays in the local file.

## Pause this project (a ground stop for its dispatcher)

```bash
steward researcher pause
```

The sprint dispatcher of this project starts nothing new. It prints `holding: ground stop for this project`, and
running tasks finish. A dispatcher started with `--watch` keeps holding. Without `--watch` it ends. Lift the pause
with `steward researcher available`. The machine-wide ground stop, which covers every project and every run, is still
`steward rtc ground-stop` (see [Resource Traffic Control](rtc.md)).

## Approve an overnight sprint: the execution envelope

Add the envelope to the sprint file:

```toml
[sprint.unattended]
approved_by = "the researcher"    # a name; the approval itself is recorded by the command below
max_hours = 10                    # no new task starts after this many hours
retry_limit = 1                   # automatic retries of a failed task, only inside an approved overnight
stop_when = ["no-eligible-work"]  # end when only you can move the sprint on
human_decisions = "queue"         # queue: record and continue; stop: record and stop starting tasks
allow = ["run the benchmark"]     # optional words for what it may do, shown in the debrief
```

Then approve it and go:

```bash
steward researcher overnight --sprint 2026-12-14-night --until "tomorrow 08:00"
steward sprint start 2026-12-14-night --watch
```

`overnight` records an `envelope_approved` event in the sprint ledger, holding the SHA-256 of the envelope. If the
envelope changes after you approve it, the approval no longer counts: retries stop, and the limits still apply.

**Profiles.** You can name an envelope once in `steward.toml` and approve sprints that use it:

```toml
[unattended.profiles.overnight]
max_hours = 9
stop_when = ["no-eligible-work"]
```

A sprint names it with `profile = "overnight"` under `[sprint.unattended]`. Any field set in the sprint file
overrides the profile's value.

**What an envelope can never contain.** Signing, waivers, amendments, scope changes, edits to frozen protocols and
releases. An `allow` entry that names one is refused when the file is read, with the reason, by `sprint check`,
`sprint start` and `researcher overnight`. The refusal uses the lists the authorization paths already keep, so you
are never asked to trust a new list.

**No new work while you are away.** While you are `away` or `overnight`, an agent's `steward sprint add` is
refused. Only you add tasks.

## The decision inbox

When a task needs you while the sprint is unattended, the dispatcher writes a decision record and continues with
every task that does not depend on it. "Unattended" means the sprint has an envelope, or you are away, overnight or
limited. Examples: a task failed, a task waits for an order, a worker's task waits for the master's review, or the
resource watchdog stopped the sprint.

```bash
steward researcher decisions            # every sprint; --format json (steward.researcher_decisions/0.1)
```

```
2 decisions wait in sprint 2026-12-14-night (.steward/sprints/2026-12-14-night/decisions.jsonl)
  c75f5697d254 [critical blocking] T2 failed: an acceptance command did not pass; blocks T3
      steward sprint go 2026-12-14-night T2 --retry  (orders it again on its branch, keeping its commits)
      steward sprint skip 2026-12-14-night T2 --reason TEXT  (skips it; the tasks that wait for it may start)
  4be0a19f2c11 [deferred human] T4 waits for an order
      steward sprint go 2026-12-14-night T4  (orders it to start)
```

Each record holds an ID, the sprint and task, and a class. The class is **critical blocking**, **deferred human**
or **delegable**, and the ledger decides it, never a model. The record also holds the reason and the options, each
with its consequence. It holds a recommendation or none: for failed, refused and review tasks Steward fills a default next step
marked `"by": "steward default"`, never presented as an agent's. It also holds the evidence paths. It lists the tasks it blocks, the tasks that continue, and the authorization needed (none or
signature). The file is append-only and hash-chained.

**You answer with the commands you already know**: `sprint go`, `skip`, `recheck`, `accept`, `rework` and `resume`.
The inbox only points at them and has no authority of its own. A decision is shown while its task has not moved
since it was written.

In **Needs you** (`steward next`), each sprint shows one row: `2 decisions wait in sprint X`. The row expands into
one line per decision, critical first.

With `stop_when = ["no-eligible-work"]`, the dispatcher ends when only you can move the sprint on. Before it ends,
it writes every decision. Without that setting, `--watch` would keep waiting until the window closes.

## The debrief (morning briefing)

```bash
steward researcher debrief              # the overnight sprint, else the latest; or name one
steward researcher briefing             # the same command, under its first name
```

```
Sprint 2026-12-14-night ran 7 h 40 min; 6 of 9 tasks are done (4 merged), 1 failed, 2 wait for you.
Researcher: overdue: expected back at 2026-12-15 08:00; not confirmed
Decisions waiting (2, critical first)
Tasks · Resource events · Tokens · Risks
The night's story (each fact with its source)
  02:14 T5: paused by the resource watchdog  [development/sprints/2026-12-14-night.jsonl:41]
```

The debrief is built from records only: the sprint ledger, the sprint file and report, the decisions file, the run
ledger (peak memory), and the watchdog's events. It names logs by path and never reads them. It never says the
sprint succeeded. It states what the checks and merges recorded. Tokens appear where a record holds them. Otherwise
it says where to read them (`steward tokens trend --by sprint`, from the local agent logs, on request).

**The night's story** is the window's facts in time order. Each fact has the same shape as a `steward story` fact
and gives its source as a record and line number.

## Boundaries

- Absence never authorizes anything. Signing, waivers, amendments, scope, frozen protocols and releases keep their
  own checks.
- The terminal check has a known limit (finding AI5): an agent running in your own terminal could answer it. The
  envelope is an agreement that the tool records. The tool enforces it only on the paths it controls: the sprint
  dispatcher, `sprint add` and the `researcher` commands.
- An agent that runs commands directly in a shell is outside these paths.
- Bio-STEWARD keeps state; it does not keep a machine awake. If the machine sleeps or reboots, nothing runs until
  someone runs `steward sprint resume ID`.
