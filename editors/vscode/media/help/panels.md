# Bio-STEWARD panels, in plain words

## Version 1.0 and the CLI it needs

Bio-STEWARD for VS Code 1.0 requires steward 1.0.0 or newer. If the panels say “Bio-STEWARD for VS Code 1.0 needs
steward 1.0.0 or newer”, select **Upgrade CLI** for the upgrade steps, upgrade `bio-steward` with the tool you
installed it with, then run **Bio-STEWARD: Re-detect CLI**.

![On the left, the Overview and the status bar with steward 1.0.0. On the right, an older steward: every panel and the status bar show the one requirement with Upgrade CLI. Below, the parts of the CLI's 1.0 contract the extension reads: commands, JSON documents and exit codes](../readme/cli-1.0.svg)

**What 1.0 promises:**
- **It reads only the CLI's 1.0 contract.** The commands `steward interface` lists, the `steward.<name>/0.1` JSON
  documents and the documented exit codes. The CLI keeps these until 2.0, so a steward 1.x newer than the tested one
  works; the Overview marks it “CLI newer than tested”.
- **It decides nothing.** Every number and state on screen comes from the CLI's output or a file in your project.
- **It calls no network and no AI model**, sends no telemetry, and runs nothing in a workspace you have not trusted.
- **It never signs or approves for you.** It never reads a key and never passes `--yes`. **✍ Sign** opens the CLI's
  own signing in a terminal after you confirm.

## The panels

Bio-STEWARD shows what the `steward` CLI found in your project. It does not check anything itself, it calls no AI
model and it uses no network. Every panel reads what the CLI prints (the report that **Run Check** produces, or
another of its outputs), or a file the CLI or you wrote. Nothing runs in a workspace you have not trusted.

The panels are grouped by the job they help with, in one Bio-STEWARD container:

| Group | Panel | Answers | Reads |
|---|---|---|---|
| **Now** | **Today** | what needs me, and what changed since I looked? | `steward notifications`, `steward next` |
| **Now** | **Approvals** | what waits for my signature? | `steward authorize pending --all-projects --format json` |
| **Quality** | **Release Readiness** | what needs attention before the next release? | `steward release readiness --format json` |
| **Quality** | **Overview**, **Results** | is this project's work checkable, and may it move on? | the report of **Run Check** |
| **Work** | **Tasks** | which tasks are open, and what changed last? | `steward task board` |
| **Work** | **Sprint** | what are the agents doing now? | the sprint file and its ledger, and `steward sprint status` |
| **Work** | **Tokens** | what did each task cost? | `steward tokens report` |
| **Direction** | **Plans** | how is each plan progressing, and where has it drifted? | `steward plans --format json` |
| **Direction** | **Milestones and Drift** | am I on plan? | `steward timeline` |
| **Direction** | **Decisions** | why did we decide what we did? | `steward decisions` and the log `steward.toml` names |
| **Direction** | **Timeline** | what happened when, and what is coming? | `steward timeline --events` (the Schedule page: `--format svg`) |
| **Direction** | **Validation** | which claims have been checked, and what were the outcomes? | `steward validation list --format json` |
| **Publication** | **Path** | which publication stages need attention? | `steward path` |
| **Publication** | **Papers** | is each paper built and ready to submit, and where is its PDF? | `steward paper status --format json` |
| **Publication** | **Review Rounds** | which reviewer comments are answered, and what changed? | `steward review status` and `steward review impact` |
| **Publication** | **Talks** | is each talk planned, exported and within its layout limits? | `steward talk status --format json` |
| **Research** | **Map** | how do the research records connect? | `steward research map` |
| **Research** | **Charts** | which figures can this project draw? | `steward charts` |
| **Research** | **Research Records** | which records need attention? | `steward research list --format json` |
| **Research** | **Studies** | what is the fingerprint verdict for each study? | `steward study list --format json` |
| **Agents** | **Agent Skills** | do my agents work by this project's rules? | the skill folders and rule R-60 |
| **Agents** | **Handoffs** | what did the last sessions leave for the next one? | `steward session history --format json` |
| **Agents** | **Sprint History** | how did each sprint go? | `steward sprint list --format json` |
| **Agents** | **Token Trends** | how does token use change by sprint, agent or day? | `steward tokens trend --format json` |

Panels use the versioned documents from the CLI.

**Every panel has a refresh button** (⟳) in its title bar. It runs that panel's CLI commands again at once, without
waiting for the panel's own timers, and shows a progress bar in the panel while they run. In the Command Palette,
**Bio-STEWARD: Refresh All** refreshes the panels, and **Bio-STEWARD: Open Panel Help** opens a panel's bundled help.
Today, Approvals, Overview and Results start expanded. The other panels start collapsed. Path, Papers and Review
Rounds appear when a trusted project has a paper configured. Talks appears when it has a talk configured.

Opening a panel loads its data on demand. The saved report is available in Overview and Results after CLI
detection. Use **Run Check** to update it. The milestone, notification and local upgrade probes also run at
startup. The extension runs up to three Steward CLI processes at a time across all projects.

**Newest first.** Every list puts the newest entry on top: by its date (the latest change), then by its ID, highest
first (`T10` comes before `T9`). Milestones are listed with the latest due date first; the countdown in the status
bar still names the nearest one. The dates and IDs are the CLI's (or a file's); the order is only how the list is
shown.

Click a Markdown file to preview it or another file to open it in the editor. Markdown opens in preview from every
panel, Plans and **Where am I?** included. Markdown rows offer **Open as Text** (the source) and **Copy Path**. Other file rows offer **Reveal in Explorer**. Click a record to open its read-only details, with
its source, what it means and what to do next. Hover a row to see its inline buttons. More actions are available in
the row's context menu.

**Hand to Agent** copies up to 16 KiB of CLI text and reports the number of bytes copied and any truncation.
Paste the brief into your agent when you are ready.

Statuses always come with a word:

| Mark | Word | Means |
|---|---|---|
| ✓ | PASS | the rule's check passed |
| ✗ | FAIL | the rule found a problem to fix |
| ◐ | INCOMPLETE | something the rule needs is missing (a record, a field, a file) |
| ? | UNKNOWN | the check could not decide (a tool is missing, a file cannot be read) |
| – | NOT APPLICABLE | the rule does not apply: its area is not set up in this project |

## Now

### Today

Today shows what waits for you and what your agents are on, so each session starts where the work is.

**What it is:** what is waiting, for this project or for every open project. It answers: where did I leave off,
what is due next, and what waits for you. Each row names its source; the first row, **Sources**, lists them.

- **Notifications** sits at the top of Today, fed by `steward notifications --format json` (CLI upgrades, open exchange
  items, sprint tasks finished, failed or waiting for an order, approvals waiting, gates turned not eligible, and
  milestones at risk or late). Only which items you have read is kept, locally on this machine, keyed by each item's
  ID and content hash, so the same item is not news twice and comes back as unread only when the CLI reports a change
  to it. Expanding **Notifications** (or opening the status-bar bell) marks every item it showed as read and drops the
  unread count. Read items stay in the list, dimmed, below unread ones, newest first in each group; they never count
  again and never toast again. Each row has **Mark Read** / **Mark Unread**, the list has **Mark All Read**, and
  clicking a row opens its read-only details page with the CLI's next command. System toasts appear only for the three
  urgent kinds (a gate turned not eligible, an approval waiting, or a sprint task failed); turn them off with
  `bioSteward.notifications.toasts`. *Source: `steward notifications`.*

Below Notifications, the rows come from `steward next --format json`.
- **Resume**: your last session handoff, how old it is, and whether it is committed; open it for its *Next* and *Open
  decisions* lines. Click it to read the handoff as written.
- **Since then**: what changed since the last session handoff (commits, decisions
  recorded, exchange items received, sprint events and releases), **newest first**, each naming its source. Click a
  decision, an exchange item or a sprint event to open its source file at the line the CLI names; a commit or a
  release names its ID and time in the tooltip.
- **Next milestone**: the next milestone, its days and state, and what blocks it (rules, tasks, exchange items,
  signatures), each with the command that moves it.
- **Waiting on you** (signatures, decisions, exchange items, sprint tasks waiting for your order) and **Waiting on
  agents** (sprint tasks running, ordered, finished or failed). **Newest first:** by time, then the highest ID. Hover
  a row for its source and its next step, the exact CLI command.
- **Needs tidying**: how many stale tasks, stale pages, leftovers and the like `steward tidy` would list. Agents name
  them and ask before archiving anything.
- The CLI's notes (a peer it could not check, for example).
- With several projects open, the project with the most waiting on you comes first, then the most waiting on agents.

If `steward next` gives no readable answer, Today shows the read status. Use **Refresh** to try again.

**Use it:** first thing in a session, to see what only you can do. Buttons: **Where am I?**, **Copy as Agent
Brief**, **Mark All Read**, **Refresh**.

### Where am I?

**What it is:** a one-page reset for a project you come back to. It is shown by itself, once, when you open a
project again after more than 3 days (the settings `bioSteward.whereAmI.showOnReopen`, on by default, and
`bioSteward.whereAmI.reopenAfterDays`). Run **Bio-STEWARD: Where am I?** any time. With several projects open, it
first lists them, in the Today order.

Each part of the page names where it comes from:

| Part | Source |
|---|---|
| Last open in VS Code | kept by the extension on this machine, never written to the repository |
| Where it stands (branch, versions, known issues) | `steward audit progress` |
| Gate | the last `steward check` report of this session, with its freshness |
| You left off | the session handoff, quoted as written |
| Next target | `steward timeline` |
| Since then, waiting on you, waiting on agents, needs tidying, notes | `steward next`, each with its next step or source |

**Copy as Agent Brief** copies the same page for a new agent session, with the handoff cut to its first 40 lines.
The page is read-only, and making it runs only read commands.

### Approvals

Approvals lists what your agents prepared that only you can sign, with the exact text you approve.

Approvals reads `steward authorize pending --all-projects --format json`. Each card shows the action, state,
expiry, summary, scope, budget, object and payload SHA-256 reported by the CLI. Click the action to open its details.
Open a peer's project to review its payload there.

1. **View exactly what you are approving** opens the local payload read-only. The extension checks that its
   SHA-256 matches the card and rereads the CLI queue and payload before offering to sign.
2. **✍ Sign** shows the action, summary, expiry, full nonce, hash and exact command in a modal. For high-stakes
   actions you also type the action's name.
3. After confirmation, a visible terminal runs `steward authorize sign NONCE --expect-sha256 HASH --repo ROOT`
   with the extension host's environment. The CLI checks the hash before your key's own prompt completes the
   signature. The Approvals panel refreshes when the terminal closes.

In Restricted Mode, select **Manage Workspace Trust** to review the workspace's trust settings.
Refresh the panel if the queue or the payload changed. A card whose queue item cannot be bound to the exact payload
bytes shows the reason and offers a read-only preview when the payload is available.

## Quality

### Release Readiness

Release Readiness shows what you and your agents still need to address before the next release.

![The Release Readiness panel for a project whose CHANGELOG is one version behind: the target tag v1.0.0, not ready, then each checklist item in the CLI's order with its state, and CHANGELOG.md as the fix of the one that fails](../readme/release-readiness.svg)

The summary shows the target tag and the CLI's advisory state. The items follow the CLI's fixed checklist order.
Each row shows the check's state and its suggested fix, when available. Click a row for the detail.

**Open Fix File** previews Markdown or opens another file in the editor. If the checklist names a missing
`CHANGELOG.md`, it opens an unsaved draft. **Copy Fix Command** shows the exact command and project folder for
confirmation, then copies the command to the clipboard. Review the command before using it in that folder.

Revealing the panel after startup or using **Refresh** runs `steward release readiness --format json`.
Use **Refresh** if VS Code restores the panel open at startup. With several open projects, each has its own checklist.

Readiness is advisory: the panel runs no fix itself, never tags, never passes `--yes` and never runs
`steward release publish`, not even with `--dry-run` (such a fix is shown, not offered to copy).

**Use it:** before you tag a release, to see what is left, and again after each fix.

### Overview

Overview shows whether your agents' work passes this project's checks and may move on.

**What it is:** the verdict for this project, on one screen.

- The CLI row shows the installed version and indicates when it is newer than the version the extension tested.
- **Upgrade CLI** appears when `steward upgrade --check --format json` finds a newer version from a local release
  notice (no network call by the extension). Clicking it shows the exact `steward upgrade --repo ROOT --to VERSION`
  command and the installer the CLI detected in a modal dialog. Only after you confirm does a visible terminal run
  `steward upgrade --to VERSION`, where the CLI asks `[y/N]` before running the installer. When the terminal closes,
  Bio-STEWARD re-detects the CLI and runs its contract check (interface, notifications, upgrade check and report
  schema). If the CLI has no local release notice, the command reports **No local release notice**.
- **Report** says how fresh the verdict is. *fresh* means made just now and nothing has changed since. *stale* means
  a project file changed: run the check again. *unknown* means the extension cannot tell (for example, a report from
  an earlier session).
- **Gate** is the question "may this project move on (merge, release, submit)?". **ELIGIBLE** means every result
  the gate requires passed or does not apply. **NOT ELIGIBLE** lists the **blocking** results; fix those first.
  **Waived** lists results someone signed off on. Open a blocker to read its gate's reason and evidence. If the
  report lacks that evidence, the row offers a rerun of the named gate and displays its latest detail separately.
- **Counts** and **Worst status** sum up every result. Hover the compact counts for the full status names.
- **Coverage** says which areas are set up and which were not checked. A green gate covers only what was checked; it
  never means the science is right.

**Use it:** after each agent turn, glance at the gate. Click a gate or blocking result for its details. Use
**Explain Rule**, **Open the Finding File**, **Hand to Agent** or **Run Check for Rule** on a result.
Use **Refresh** in the title bar to run `steward check` again. **Run Check** is also available in the Command Palette.
**Resume** opens the last session handoff, and **Copy for Agent** copies a short check summary.

### Results

Results lists every check result, so you can hand one problem at a time to an agent.

**What it is:** every individual result, one row per rule and subject. Group the rows by **status** (problems
first), by **gate**, or by **file**.

- Open a row for the rule's reason, its details (the codes it reported), the files it looked at, and the gates it
  blocks.
- **Explain Rule** describes the rule. **Hand to Agent** copies its `steward check --rule … --summary` output,
  **Run Check for Rule** evaluates it again, and **Open the Finding File** opens the file at the reported location.
- A result that names a file also appears in VS Code's **Problems** panel (FAIL as an error, INCOMPLETE as a
  warning), at the file and the line when the CLI gives one.
- **Refresh** runs `steward check` again. If the CLI reports that the project needs a `steward.toml`,
  Results shows the project setup state.

**Use it:** to work through the problems one by one, or to hand a single rule to your agent.

### Review Rounds

Review Rounds helps you and your agents track responses to reviewers and see what changed since submission.

This panel appears when a trusted project has a paper configured.

Rounds appear newest first by received date from `steward review status --format json`. Expand a round for
its comments, impact, round record and submitted manifest. Click a comment for its text, disposition, reason
and response. Expand it to open the comment file. The impact list comes from
`steward review impact ROUND --format json` and flags changes the CLI says no comment explains.

**Build Letter** on the round runs `steward review letter ROUND` and shows its Markdown source in a read-only
preview. If the CLI refuses because the round is ineligible, resolve the missing fields shown on the comments
and refresh the panel before trying again.

With several open projects, each has its own group.

## Work

### Tasks

Tasks lists every task your agents work on, the latest change first.

**What it is:** every task of the project, not only sprint tasks.

Tasks reads `steward task board --format json`. Each row shows the task's status, **owner**, **implementer**, newest
window and any **stale** mark the CLI reports. Open tasks come first, then Closed and Archived. In each group the most
recently changed file comes first, then the highest ID. Click to preview the task Markdown. **Hand to Agent** lets
you choose a brief format and copies the CLI's task brief. **Dispatch…** lets you choose Codex, Antigravity or
Auto, then copies the command after confirmation for you to run in your terminal. Both pickers put the first
compatible worker in the project's `[delegation]` order first, with the master as a fallback. The row menu also
offers **Start Task Window** and **Done Task Window**.
With several projects open, each has its own group.

A task's tokens and windows are in **Tokens**; what is stale is under **Needs tidying** in Today.

**Use it:** to see what is open across the project at a glance, and to open a task's file.

### Sprint

Sprint shows what each agent of a running sprint is doing and which of its checks passed.

**What it is:** a live view of a running sprint. A sprint is a list of agent tasks that `steward sprint` starts one
by one, when you give the order.

- Each task shows its state: *planned*, *ready* (waiting for your order), *running*, *checking*, *done*, *failed*,
  *held* or *skipped*. It also shows how long it has run against its time limit, and, when it ends, each acceptance
  command with its exit code. **The task is done only when those commands pass, never because the agent says so.**
- **Newest first:** the task whose ledger entry is the latest comes first, then the highest ID, as `steward sprint
  status` prints them. With several sprints, the one with the latest ledger entry comes first.
- A state marked *derived* was worked out from the plan (for example, "ready" because the tasks it waited for are
  done); the rest come straight from the sprint's ledger.
- Click a sprint, task, event or check for its details. **Show Run Log** opens the log referenced by the ledger.
  **Copy Order Command** and **Copy Hold Command** put a command on the clipboard for you to run. For a completed
  task, **Show Diff Range** displays a comparison command when the ledger contains both revisions.
- *incomplete* means a line of the ledger could not be read, so the view may be behind. It sends no "finished"
  notification from such a view.
- Each task also shows what `steward sprint status --format json` reads from git:
  its current step (the last tool call in its log), its **Commits** (newest first), its **Changed files**, what is
  still **Uncommitted**, and its task and run logs. The view itself still runs no git: the CLI does, at most every 10
  seconds while the ledger changes.
- **Refresh** reads the sprint file and the ledger again at once (otherwise at most once a second), and asks the CLI
  for the status again.

**Use it:** while agents work, to see what is running, what waits for you, and what passed.

### Tokens

Tokens shows what each agent task cost, counted from the agents' own logs on this machine.

**What it is:** how many tokens your agents used, **per task** and per model, read by `steward tokens report` from
the agents' own log files on this machine. The panel reads `steward tokens report --format json`.
Nothing leaves the machine, and the extension calls no model.

- **Two inputs.** A task's tokens are the usage logged in the agents' logs during that task's windows. When one is
  missing, the panel's first row says which, in one sentence, and clicking it opens the fix.
- **The logs, in one click.** The CLI reads only the logs it is given, from three user settings:
  `bioSteward.tokens.claudeLogs` (Claude Code), `bioSteward.tokens.codexLogs` (Codex) and
  `bioSteward.tokens.geminiLogs` (Gemini CLI). Where a setting is empty, the panel names that agent's usual folder for
  this project and offers **Use this folder**: `~/.claude/projects/<this project's path, with each character other
  than a letter or a digit as ->` for Claude Code, `~/.codex/sessions` for Codex, and `~/.gemini/tmp/<the SHA-256 of
  this project's path>` for Gemini CLI. The folder is worked out from names only: **nothing is read before you
  click**. The click writes that one setting in your user settings (machine scope; a repository cannot set it), then
  reads the report. You can also edit the settings yourself (**Agent log settings**); a folder gives its newest
  `.jsonl` and `.json` files, at most 50. These folders follow the agents' current log layouts, which may change.
- **Windows from the records.** Each sprint task's run is a window (from its sprint ledger: from
  *running* to *done*, *failed* or skipped), and so is each `steward run` (the run ledger), with no step by you. The
  agents ledger and the windows you start and close by hand count too. A window is also the time between
  `steward task start ID` and `steward task done ID`: **Start Task Window…** and **Done Task Window…** (title bar, a Tokens
  row, or a Tasks row) run those commands: the extension first shows the exact command line and runs it only when you
  confirm. The CLI records the time in `.steward/task-tokens.jsonl`. Before any window exists, the CLI reports **all
  activity**.
- **Each task** shows its total, the estimated cost where the CLI gives one (when `[spend]` prices every model of
  the task), and the CLI's status (*available*, *partial*: some records were missing or matched more than one task,
  *unavailable*: no counts in its windows). Hover it for what the total covers: its windows and their records, and
  the logs read. Open it for its tokens **by model** (input, output, cache read, cache write, and the model's
  estimated cost where given), its **Windows** (newest first, each with its record), and the files read most.
- **Order:** newest first: the task whose latest window started last comes first, then the highest label.
- **Total** is the sum of the tasks' totals, each the CLI's, added up by the extension, with the estimated cost of
  the tasks the CLI priced; tasks without counts add nothing and are named.
- **Row actions.** **Show the Per-Model Split** opens the CLI's input, output, cache read, cache write and available
  cost; **Open the Task** previews the matching task file.
- **Sources** lists the logs the CLI read, by its own names ("claude log 1"): it never prints their paths. The rows
  show what the CLI prints: counts, model names and the relative paths of files the agents read.
- **Shared activity.** The logs are this machine's, the same for every open project, and the CLI matches records to a
  window by time, agent, model and session, not by project. Another project's work in the same period can count
  too; the **all activity** row is marked *shared*.
- A file is passed to the CLI only if, when the CLI starts, it is still inside the file or folder you named and
  reached without a link.

Open **Token Trends** for totals grouped by sprint, agent or day.

**Use it:** let the sprint record the windows (or start one when an agent picks up a task by hand), and see what
each task cost.

## Direction

### Path

Path shows which records and checks support each publication stage so you can direct your agents to the next step.

This panel appears when a trusted project has a paper configured.

`steward path --format json` lists the visible stages from review back to prior work. Click a stage to read
its state, supporting records and next step. Expand it to open the records, contradictions and check results
the CLI lists. The CLI applies the project's hidden-stage setting and orders the dated records newest first.

With several open projects, each has its own group.

### Plans

Plans shows the state, progress and drift of each plan, with a link to its source.

Open **Direction · Plans** to see `steward plans --format json`. The CLI lists plans newest
first, with undated plans last. Each project has its own group when several projects are open. Use **Refresh Plans**
to read the records again.

- Click a row or choose **Open Plan Source** to jump to the source line in the editor.
- Choose **Show Plan Tasks** for the task entries the CLI associates with the plan. A milestone reports task totals
  and the IDs of open or unknown tasks. Release specifications may have no task entries.
- Choose **Hand to Agent** to copy the selected plan context and `steward next --brief` for its project. Paste it
  into your agent session when you are ready.

### Milestones and Drift

Milestones and Drift shows whether the work your agents do keeps to the plan, the latest target first.

**What it is:** whether the project is keeping to its plan. Each row is a milestone of `development/milestones.toml`
with its state **in the CLI's own words**, as `steward timeline --format json` gives it, and its days left or ago. The
extension computes nothing.

| State (the CLI's word) | Means |
|---|---|
| *on track* | open work remains (or the milestone tracks nothing), and the internal deadline (due minus its buffer) has not passed |
| *at risk* | work is still open after the internal deadline, or, in its last week, more than three pieces of open work a day remain |
| *late* | the due time has passed with work still open |
| *due (record its outcome)* | the due time has passed and no work is open: record what happened (met, moved, dropped) |
| *ready* | nothing is open and the due time is ahead |
| *met*, *moved*, *dropped* | the outcome recorded in `milestones.toml` |

- **Newest first:** the latest due date comes first. The countdown in the status bar still names the nearest
  milestone without an outcome.
- Click a row for its due date, internal deadline, open work and outcome. **Open the Milestones File** opens
  `development/milestones.toml`. **Show What Blocks This Milestone** displays the CLI's blocker details.
  **Hand Blockers to Agent** copies the project-wide text from `steward next --brief`.
- With several projects open, each has its own block, in the Today order, with a count of each state.
- Dates change only in `milestones.toml`, with a decision in the decisions log.

The panel reads `steward timeline --format json` and adds its drift fields after the
milestones, one group each, in the CLI's words:
- **Moved dates:** each milestone whose due date moved, from its first due date to the current one, by how many days
  and how many times, and whether a decision records the move (from the git history of `milestones.toml`). The
  latest due first.
- **Scope:** tasks no milestone names, tasks a milestone names that have no file, dropped tasks, and roadmap items
  with no task.
- **Order:** a later milestone whose work started while an earlier one is still open.
- **Changes without a decision:** plan changes in the history with no recorded decision, newest first.

A note says when the history is shallow or partial.

**Use it:** to see which target needs attention first.

### Decisions

Decisions keeps the owner's decisions one click away, so you and your agents work from the same record.

**What it is:** where the project's owner decisions are written down: its **decisions log**. The panel names the log
and opens it. It also lists what `steward decisions --format json` reads (see below).

- The row is the decisions log, as `steward.toml` names it: `[integrity] decisions` (a path, a list or globs). Without
  an `[integrity]` table, the CLI uses `DECISIONS.md` in the `[paths] records` folder, which is `development` unless
  you set it, so the default is `development/DECISIONS.md`. Several logs keep the configured order.
- **Open DECISIONS.md** (title bar or project row) previews the log. Click a file row to preview that log. With several logs, the first one that exists opens; when that is not the first one configured
  (the one the CLI's single-path commands use), a row says so.
- Logs are found as the CLI lists project files: never through a link and never in `.git`, and a log is checked
  again when it opens. A glob that matches nothing is named; if the search stops at its limit, a row says so.
- A log that is named but missing shows *not found*. The extension does not create it: `steward init` writes one,
  or you start it.
- **Record Decision…** opens the log at the end and starts a dated entry. Fill in the verbatim quote, decision and
  consequences. R-38 checks that earlier entries are preserved.
- With several projects open, each has its own block, in the Today order.

Two groups follow the logs:
- **Open decisions (n):** the questions still open in the records (the index page and the handoff), each with its
  options.
- **Decisions (n):** every dated decision in the log, **newest first** (the latest date; on one date, the entry
  written later first), with its decision line; hover for the whole entry and its place (file and line). Click one to
  open its log.

**Record decision…** opens the log at a dated, started entry.

**Use it:** to read what was decided before you change a plan, and to write down a new decision.

### Timeline

Timeline puts everything your records date on one axis, newest first, so you and your agents see what happened when.

**What it is:** the project's research timeline, as `steward timeline --events --format json` gives it. Every record with a date is one event: milestones, their moved dates and their outcomes, decisions,
releases (the project's `v*` tags), papers (the day their venue requirements were retrieved) and their independent
reviews, research records, sprint windows and their tasks. The dates, states and words are the CLI's; the extension
computes nothing.

- **Newest first, grouped by month:** one group per month (in UTC, as the CLI writes its times), the latest month
  first, and in each month the latest event first. A row shows its date (and time, for a record that dates a moment),
  its kind and its state, such as *on track* or *late* for a milestone, or *not open* for a sprint window.
- **Each event opens its source:** click a row to open the file it comes from at its line, a Markdown file in
  preview. **Open as Text**, **Copy Path** and **Reveal in Explorer** work as in the other panels. A release has no
  file (its source is the tag), so its row opens a details page instead.
- **With several projects open**, the panel reads each with `--all-projects` and shows **one timeline across them**:
  each row names its project, and an event two open projects both read (one names the other in its exchange) is
  shown once. An event of a project that is on disk but not open in this window opens a details page that names
  its file; open that project to open the file. A project the exchange names that is not on disk gets a row that
  says so.
- **Show Schedule** (the chart button in the title bar) opens the **Schedule** page: the chart
  `steward timeline --events --format svg` draws, with deadlines, buffers, moved dates (the old date faint), sprint
  windows and today. The page shows the CLI's SVG as an image, so nothing in it can run, and below it the chart's
  own text alternative: its title, its summary and every event, newest first. With several projects open, pick the
  project; its chart includes the projects its exchange names that are on disk (`--all-projects`).

**Use it:** to see in one place what happened when and what is coming, before you plan the next step or hand an
agent its brief.

### Validation

Validation shows how claims held up to independent checks, so you and your agents can see what still needs work.

Open **Direction · Validation** . Each project shows its records newest first, as
`steward validation list --format json` returns them. Each row names the claim and its outcome, and says whether
the record is current or superseded. **Contradicts claim** marks a contradictory outcome. Click a row to open its
TOML file. Use **Refresh Validation** to read the CLI again.

Choose **New validation…**, select a project if prompted, and enter the claim, its source, study, method and
recorder. The confirmation shows the exact `steward validation new` command. After you confirm, the CLI writes
a planned record and the extension opens its file. Record a later outcome in a new record that supersedes it.
## Publication

The Publication group answers a question of its own: is this paper or talk ready to submit or present, and where is
it? Overview and Results answer whether the whole project's work passes its checks; these panels follow one paper or
talk at a time.

### Papers

Papers shows whether each paper your agents write is built and ready to submit, with its PDF one click away.

This panel appears when a trusted project has a paper configured.

![The PDF viewer tab: the toolbar with page navigation, fit and zoom controls, and the pages drawn as they come into view](../readme/pdf-viewer.svg)

**What it is:** every paper `steward.toml` declares (`[paper.NAME]`), as `steward paper status --format json` gives it
. The states, counts and words are the CLI's; the extension computes nothing.

- **Each row** shows the paper's name and venue, then: *PDF built* or *no PDF built yet*, its **readiness** (the worst
  status of the paper area's results) and whether its **submission manifest** is complete.
- **Expand a paper** for its **Build** (the built PDF's path), its **Readiness** (each paper-area result with its
  status and reason; a result opens its details page), its **Submission manifest** (each file the manifest names that
  is not there yet), and its **Spec** and **Venue** files.
- **Open PDF** (the PDF button on a built paper, or a click on its Build row) shows the built PDF in Bio-STEWARD's
  own **PDF viewer**, with no other extension needed. The extension only shows it and never writes to it.
  - **The viewer:** one tab per file, reused when you open the file again (it then shows the file as it is now).
    Use **Previous** and **Next** (or Page Up and Page Down), or enter a page and press Enter or choose **Go**.
    Press `g` to focus the page field. Zoom with **Fit width** (the default), **Fit page**, **−** and **+**.
  - **Light:** the viewer uses page 1's dimensions to lay out the document, measures and draws pages as they come
    into view, and releases those canvases when they leave. The extension reads the bundled pdf.js worker once
    and reuses it across tabs.
  - **File size:** the built-in viewer opens PDFs up to 50 MiB. For a larger PDF, choose **Open with another viewer**
    to hand the file to VS Code.
  - **Safe:** read-only and offline. The extension reads the file and hands the page its bytes; the page loads
    nothing from the network and runs no script, form or link from the PDF.
  - **Your own viewer:** set `bioSteward.pdf.viewer` to `vscode` to hand the PDF to VS Code instead, which shows it
    with the PDF viewer extension you installed.
- **Pin** (the pin button) puts a paper on top. Pinned papers come first, then the others; each group keeps the CLI's
  order, newest first (by when the paper's spec last changed). Pins are kept on this machine only, in VS Code's own
  storage: nothing is written to the repository, and pins are not synchronised. **Unpin** puts the paper back in
  order.
- Click a paper to open its spec (Markdown in preview; **Open as Text** gives the source). **Show Details** opens a
  page with the paper's state in words. **Hand to Agent** copies the paper's state and `steward next --brief`.
- With several projects open, each project has its own group. Use **Refresh Papers** after you build a paper.

**Use it:** to see which paper is ready to submit, open its PDF, and hand what is missing to an agent.

### Talks

Talks shows each talk's plan, its exported deck and its layout checks, so you know what is ready to present.

This panel appears when a trusted project has a talk configured.

**What it is:** every talk `steward.toml` declares (`[talk.NAME]`), as `steward talk status --format json` gives it
, newest first (by when the talk's plan last changed).

- **Each row** shows the talk's engine (Beamer, Quarto, PPTX, Keynote), its plan (purpose, audience, length, stage),
  whether it is exported, and the worst status of its **layout checks** (rule R-28: slide count, contrast, fonts and
  bounds where the CLI can assess them).
- **Expand a talk** for its **Plan** (opens the plan file), its **Export** and its **Layout checks**, each with its
  status and reason.
- Click a talk to open its plan. **Open Export** (the preview button) shows an exported PDF in the PDF viewer, as
  Open PDF does for a paper, with the same 50 MiB limit and **Open with another viewer** option. Other export
  formats, such as `.pptx`, open in the Explorer.
- **Show Details** and **Hand to Agent** work as in Papers. Use **Refresh Talks** after you export a talk.

**Use it:** to check that a talk is exported and within its layout limits before you present it.

## Research panels

### Map

Map shows how questions, evidence and outputs connect, so you can point your agents to the records behind a claim.

![The Research group: Map with its nodes grouped by kind, Charts with each chart and the reason for those not yet available, Research Records newest first with Needs attention marks, and Studies with their fingerprint verdicts](../readme/research-map.svg)

Choose **Open Research Map** to view the SVG drawn by `steward research map --format svg`. Expand a kind to browse
its records in the newest-first order from `steward research map --format json`. Marks such as **Dead end** and
**Contradicts** appear in words. Click a record to open its file. Markdown opens in preview.

**Refresh** reads the list and redraws the image. Research Records and Studies use the same JSON map to locate
source files. With multiple projects open, each project has its own map and records.

### Charts

Charts opens the figures your project can draw, so you and your agents can review the same research records.

Select a chart to run its SVG command from `steward charts --format json` and view the returned image. The index
shows the CLI's reason for each unavailable chart. **Refresh** rereads the index. Select a chart again to redraw
its figure. Each open project has its own chart list.

The map and charts open as images in script-free webviews. Their pages use data URIs for the images.

### Research Records

Research Records shows recent research decisions and checks so you and your agents can find records that need attention.

Open **Research · Research Records** to see dated records from `steward research list --format json`.
The newest date comes first, with higher IDs first on the same date. **Needs attention** marks incomplete
checks and invalid records. Click a row to open its file. Valid entries use the path from
`steward research map --format json`. If a path is unavailable, the row still shows the check.
Use **Refresh Research Records** to reread the list and paths. Each open project has its own group.

### Studies

Studies shows the CLI fingerprint verdict for each study so you and your agents can check its recorded inputs.

Open **Research · Studies** to see `steward study list --format json`. Study records have no dates in this list,
so the highest ID appears first. Each row shows the study status and its **Fingerprint** verdict. When the CLI
gives no verdict, the row says **Fingerprint: unavailable**. Click a row to open the file at the path reported by
the research map. Use **Refresh Studies** to reread the list and paths. Each open project has its own group.

## Agents

### Agent Skills

Agent Skills shows whether every agent in this project reads the same working rules.

Click a folder, skill or finding to see its details. The R-60 finding offers rule explanation, a scoped re-check
and a CLI brief for your agent.

**What it is:** Agent Skills are instruction files (`SKILL.md`) that coding agents such as Claude Code or Codex
read. They teach an agent this project's working rules: how to run checks, write a task, review a paper, keep a
benchmark honest. Bio-STEWARD ships a set of skills, and each agent tool looks for skills in its own folder, for
example `.claude/skills` for Claude Code and `.agents/skills` for others.

- The panel lists the skill folders it found in the project, and how each is set up. The first folder holds the
  real copy, and the others **link** to it, so every agent reads the same instructions.
- **drift** means a copy no longer matches the original: two agents would get different instructions. Fix it by
  replacing the copy with a link (the CLI's rule R-60 reports this).
- **Install Skills** puts the skills into the folders you choose. It previews what it will create first, and it never
  overwrites a file. Choose from `core`, `paper`, `talk`, `manage`, `research` and `licence`.
- **Copy as Agent Brief** (the agent brief of Where am I?) copies a bounded orientation for a new agent session.
- **Refresh** lists the skill folders again; **Check Skills** runs the CLI's R-60.

**Use it:** once per project, so your agents work by the same rules. Check it again if an agent behaves oddly.

### Handoffs

Handoffs lists every session handoff your agents committed, newest first, with what changed since the one before.

![The Agents group's history panels: Handoffs newest first with the current handoff's next steps and what was added since the one before, Sprint History with each sprint's task states, agents, outcome and time, and Token Trends by sprint with the total, each group's counts and the unavailable ones named](../readme/agents.svg)

- **Where it comes from:** `steward session history --format json`. The CLI reads the handoff file
  (`development/HANDOFF.md` unless `steward.toml` names another) from the project's git history, without the
  network, and parses its sections. The extension shows what the CLI parsed and runs no git for it.
- **Each handoff** shows its date and first state line. Expand it for its **Next steps**, **Open decisions**,
  **Open items** and **Since then**: the commits, task records and decision records added between the handoff before
  it and this one, as the CLI counted them. Click a record path to open it (Markdown in preview).
- **Click the newest handoff** to open the handoff file (Markdown in preview; **Open as text** for the source).
  **Click an older one** to read it as it was committed, read-only (Markdown in preview): the extension runs the
  `show_argv` the CLI gave with it, `steward session history --show COMMIT`, and nothing else (any other command line
  is refused). The CLI reads the file from the git history; nothing in your working tree changes. When the CLI cannot
  print it, a warning says why and the handoff's details page opens instead: every section the CLI parsed.
- With no committed handoff, the panel shows the CLI's note (the current file only, or none).

**Use it:** at the start of a session, to see where the last one left off and what happened since.

### Sprint History

Sprint History shows how each past sprint of your agents went: its task states, agents, outcome and time.

- **Where it comes from:** `steward sprint list --format json`, every sprint file in the sprints folder, newest
  first by window start. The counts are the ones `steward sprint status` computes from each sprint's ledger.
- **Each sprint** shows its task count, the count per state, and the time from the ledger's first entry to its last.
  Expand it for **States**, **Agents** (how many tasks each ran), **Outcome** (merged, accepted, reworked) and **Ran**.
- **Closed** (with a lock): the CLI counts the sprint as closed, either because `steward sprint close` recorded it or
  because it was stopped with every task done or skipped. The **Closed** row says when and which. A closed sprint is
  finished: `release readiness` does not count it as open. Closing is the CLI's step (`steward sprint close ID`, in
  your terminal); this panel only shows it.
- **Click a sprint** to open its report (Markdown in preview) when one was written, otherwise its sprint file. Both
  are also rows of their own.
- A running sprint is listed here with its counts so far. Follow it live, and order or hold its tasks, in
  **Work · Sprint**; this panel is the history and offers no sprint action.

**Use it:** to compare sprints: which agents ran what, how many tasks were reworked, how long a sprint took.

### Token Trends

Token Trends shows how many tokens your agents used over time, by sprint, agent or day, counted from their own logs.

- **Where it comes from:** `steward tokens trend --by sprint|agent|day --format json`: the totals
  `steward tokens report` computes, grouped over time, from the agent logs.
- **Which logs:** the same ones the Tokens panel passes. When your machine settings name log files or folders
  (`bioSteward.tokens.claudeLogs`, `…codexLogs`, `…geminiLogs`), the extension passes those files as `--claude`,
  `--codex` and `--gemini`, and they replace the logs `steward.toml` names in `[tokens]`. With no setting, the CLI
  reads `[tokens]`. The **Agent logs** row under the chart says which. The CLI reads the files; the extension only
  lists them. Changing a setting reads the trend again.
- **Group by** (the list button in the title bar) picks sprint, agent or day; the default is sprint. The choice
  applies to every open project and holds until you change it.
- **Open Token Trend Chart** shows the chart `steward tokens trend --format svg` draws, as an image in a page that
  runs no script.
- **Total** and **each group**, newest first: tokens, input, output, cache read, cache write and reasoning, the usage
  records, and the tasks with usage. A count the logs do not record is shown as **unavailable**, with the CLI's
  reason, never as zero. A group marked **partial** has records with missing counts; **unavailable** has none usable.
- **Tasks without usage** lists the task windows no usage record matched, with the CLI's reason.
- With no agent log in your settings or in `[tokens]`, the panel shows the CLI's reason instead of groups.

**Use it:** to see whether a sprint or an agent costs more than the ones before it.

## Status bar

The shield item shows one gate (`bioSteward.gate`, default `default`), whether it is ELIGIBLE, the number of
blocking results and the freshness. Click it to open the Overview. A second item counts down to the nearest
milestone of `steward timeline`. A third appears while a sprint runs. The **bell** item shows the unread notification
count from `steward notifications --format json` across open projects; clicking it opens the notifications list and
marks every item it showed as read.

## Where to read more
- The user guide: `docs/guides/vscode.md` in the Bio-STEWARD repository (and the project site).
- The extension's README: the **Details** tab of Bio-STEWARD in the Extensions panel.
- **Bio-STEWARD: Show Log** lists every CLI call the extension made.

<!-- 2026-11-29 · STW-064 E1 help update · Codex (harness version and exact model ID unknown) · OpenAI · VS Code host verification pending. -->
