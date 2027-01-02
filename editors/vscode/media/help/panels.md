# Bio-STEWARD panels, in plain words

## Requirements

Bio-STEWARD for VS Code requires version 1.0.0 or later of the Bio-STEWARD command-line tool. Version 1.1.0
is recommended for features such as replying to messages. To update, use the tool you installed `bio-steward`
with, then run **Bio-STEWARD: Re-detect Command-Line Tool**.

![Checks and the status bar with a supported and an older CLI](../readme/cli-1.0.svg)

**What the extension does**
- **It uses the command-line tool’s documented interface.** The commands `steward interface` lists, the `steward.<name>/0.1` JSON
  documents and the documented exit codes. The CLI keeps these until 2.0, so a steward 1.x newer than the tested one
  works. You can see the detected CLI version in the Bio-STEWARD output log.
- **It decides nothing.** Every number and state on screen comes from the CLI's output or a file in your project.
- **It calls no network and no AI model**, sends no telemetry, and runs nothing in a workspace you have not trusted.
- **It never signs or approves for you.** It never reads a key and never passes `--yes`. **Sign in terminal** opens the signing command in a terminal after you confirm. **Sign with passkey** opens the signing page in your browser; the CLI checks the code you bring back.

## The panels

Bio-STEWARD shows what the `steward` CLI found in your project. It does not check anything itself, it calls no AI
model and it uses no network. Every panel reads what the CLI prints (the report that **Run Check** produces, or
another of its outputs), or a file the CLI or you wrote. Nothing runs in a workspace you have not trusted.

The sidebar opens with **Today**. A folder with a project configuration also has **Preflight** (the checks), the **RTC Board** and
the **Hangar**. **Work** appears when there are task, sprint or milestone records. **Clearances** (the approvals) appears when the CLI
finds a waiting approval or an unverified signature. The extension checks for local approval files before asking the CLI.
**Papers & Talks** appears when the project configures a paper or talk.

| Sidebar view | What can I find there? |
|---|---|
| Today | What needs my attention? |
| Preflight | Did the project pass its checks? |
| Work | What is underway, and what is due next? |
| RTC Board | Which jobs run, wait or are stopped on this computer? |
| Clearances | What needs my signature? |
| Papers & Talks | What is ready to share? |
| Hangar | Which tool would help in this project? |

Use **More tools…** from Today, the Checks menu or the Command Palette. Search by name or description. A tool opens
in **Bio-STEWARD Tools** in the bottom Panel, and **Close** dismisses the current tool. **Where am I?** and
**Release Readiness** open as editor tabs when you choose them. **Prepare release** appears in the picker
when the active project declares a version. **Timeline** shows dated events and **Milestones and drift** shows
what is due. **Update handoff** opens a terminal with the handoff command ready to edit. Add your next step
and confirm that you recorded the decisions before running it.

**Bio-STEWARD: Refresh All** refreshes the project reads. **Bio-STEWARD: Open Panel Help** opens bundled
help. Use **Run Check** in Checks to update the verdict. **Work** shows the active sprint and the next
milestone with its remaining time.

Click a Markdown file to preview it or another file to open it in the editor. Markdown rows offer **Open as Text**
and **Copy Path**. Some rows open a status page with a separate source link. Hover a row to see its inline buttons.
More actions are available in
the row's context menu.

**Hand to Agent** copies up to 16 KiB of CLI text and reports the number of bytes copied and any truncation.
Paste the brief into your agent when you are ready.

Statuses always come with a word:

| Status | Meaning |
|---|---|
| Passed | The rule’s check passed. |
| Failed | The rule found a problem to fix. |
| Needs more information | The check needs a record, field, or file that is missing. |
| Could not be checked | The check could not finish, for example because a tool was missing or a file could not be read. |
| Does not apply | This area is not set up in the project. |

## Now

### Today

What needs my attention right now?

- **Getting started** shows your next step (after the first check it is headed **Project status**). Open a folder and trust the workspace. If the command-line tool is
  missing, choose an installer to put its command in a terminal. Run it there, then choose **Re-detect** in Today.
  **Quick setup** shows which files will be created before you confirm. **Custom setup…** opens the walkthrough.
  **Run your first check** opens the verdict in Checks. **Run a new check** reruns the check for the project
  shown on the row and opens its results. If the tool is too old, choose **Update** to open the installer picker.
- **Where you left off** shows the last session and its first next step. Open the row to read the handoff.
  **Where am I?** shows what changed since then.
- **Needs you** brings messages and waiting work into one inbox. The bell opens this section without marking
  items read. Open an item to read its record, or choose **Mark all read** in the Today title bar.
  **See all…** opens the full list, including items you have read. Read state is saved locally.
  A task the watchdog paused or stopped stays in Needs you while that state is current. Its row shows the recorded
  readings and opens the task in Work.
  A milestone notice opens its progress and blockers. A handoff decision shows its question and options and
  links to the handoff. When an older entry cannot be matched to a question, open the handoff to review the decision.
  Choose **Reply…** to answer a request or defect with command-line tool version 1.1 or later.
  Choose **Record as noted** on a response or a group of responses. Both actions ask before leaving
  uncommitted changes in the repository.
  On return visits, only a new check problem, a waiting approval or a failed task can show a toast.
  Use `bioSteward.notifications.toasts` to turn these off.
- **Tidy up** expands to show what needs attention and why. Open a file to review it. If messages are waiting,
  **Pull messages from** asks before bringing messages from a configured local folder into your repository.
  For peers configured with a URL, it puts the command in a terminal for you to review and run.

Sprint task notices open the task summary from Today, the full Needs you list, or a pop-up.
The inbox reads `steward notifications --format json` and `steward next --format json`.
The tidy list reads `steward tidy --format json`.

### Where am I?

Open **Where am I?** from **More tools…** or the Command Palette to review what changed since your last
session. If several projects are open, choose one from the list.

Each part of the page names where it comes from:

| Part | Source |
|---|---|
| Last open in VS Code | kept by the extension on this machine, never written to the repository |
| Where it stands (branch, versions, known issues) | `steward audit progress` |
| Gate | the latest check summary and when it ran |
| You left off | the session handoff, quoted as written |
| Next target | `steward timeline` |
| Since then, waiting on you, waiting on agents, needs tidying, notes | `steward next`, each with its next step or source |

Sprint updates link to task summaries. Updates from a closed sprint are grouped under one report link.
When the saved handoff stores command-line data, choose **Open saved handoff** to see its file summary.
The summary offers **Open raw file**.

**Copy as Agent Brief** copies the same page for a new agent session, with the handoff cut to its first 40 lines.
The page is read-only, and making it runs only read commands.

### Approvals

What needs your approval? The view shows waiting requests and signatures the CLI could not verify. A request
selected in Today, the full list, a notification or its details appears first. Select the request title for
its scope and reason. If a request changes before you open it, the view tells you and refreshes the list.
Open **See why it failed** on an unverified request. **Technical details** holds
the baseline, tag and SHA-256. **Show history** opens past requests in an editor tab.

1. **See exactly what you approve** on the card or its summary opens the local request as read-only. The extension checks the SHA-256
   against `steward authorize pending --all-projects --format json`.
2. **Sign in terminal** shows the action, summary, expiry, nonce, hash and exact command in a modal. For a
   high-stakes action you also type the action's name.
3. After confirmation, a visible terminal runs `steward authorize sign NONCE --expect-sha256 HASH --repo ROOT`.
   The CLI checks the hash before your key's prompt completes the signature. Approvals refreshes when the
   terminal closes.

With CLI 1.4.0, a card also offers **Sign with passkey** (first on the card with CLI 1.6.0, once a passkey is trusted here), for a passkey this project trusts (`steward authorize phone
add` makes one). The modal shows the same request and three ways on: **Open signing page** opens the page in your
browser with the request, **Copy link for another device** gives you the link for a device that holds the passkey, and **Paste existing code**
is for a request you signed already. You sign on the page with Face ID, your fingerprint, a passcode or a
security key. With CLI 1.8.0, on the same computer, the page brings the signature back by itself. Otherwise paste the code it shows (it starts with `SP1.`). The extension runs `steward authorize receive CODE
--repo ROOT`; the CLI checks the code against the request file and the trusted passkeys and tells you what it stored
or why it refused. The extension checks first that the link holds the request the card shows, and passes on only a
code made for that request.

With CLI 1.1.0, **Clean up** opens a terminal for the selected project. The CLI lists the requests it can
remove and asks before deleting them.

## Quality

### Release Readiness

What needs attention before release? Choose **Prepare release** in **More tools…** to open the checklist in
an editor tab. The first line shows the version, blocker count and unknown count. Blockers come first with
the CLI's reasons. Expand **Passed** and **Does not apply** to see the rest.

![Release Readiness with the version and counts above a blocker and the folded checks](../readme/release-readiness.svg)

The version item shows the current and expected value for each source the command-line tool reports. The schema
item shows the result and lists generated files that need attention. **Open schema check script** appears when the
check supplies a script. If the checklist changes, review the current item and use its link. If the checklist
is closed, open **Release Readiness** to find the current item.

### Checks

Did the project pass its checks? The first row gives the verdict and how long ago it ran. Blockers come next,
with the most severe first. Click a finding to open a readable source at the line the CLI reports. A finding
that points to machine data opens a summary with its reason and evidence.

Expand **Other findings** or **Passed checks** for the remaining results. **Explain a Check…** searches check
names and descriptions.
**Hand to Agent** copies its summary for your agent. **Run Check** updates the verdict and findings.

In **Problems**, select a readable source to go to its line. If the check points to a file that stores machine
data, Problems opens a read-only finding summary. Select the check code for its explanation.

Other panels also keep machine data behind a named action. If a row opens a file summary, choose
**Open raw file** only when you need the original data.

The extension reads local upgrade notices with `steward upgrade --check --format json`. **Upgrade CLI** shows
the available version and asks before opening `steward upgrade --to VERSION` in a terminal.

## Work

### Work

Review [Past sprints](#sprint-history) at the bottom of Work.

What needs work or review? A running sprint appears first. Blocked tasks and tasks ready for review come before
other open tasks. Within each group, the latest changed task comes first. Select a task to open its file.
The sprint task row shows when the watchdog paused or stopped it, with the recorded readings.
Choose **Open Worker Availability** in the Work toolbar to see blackouts and active workers.
The next milestone appears when it has open work. **Plans**, **Timeline** and **Decisions** are in the **…** menu.

Work reads `steward task board --format json`. Hover an open task to see its recorded **owner**, **implementer**,
window and any **stale** mark. **Hand to Agent** copies the CLI's brief for the task. Use the row menu for
**Dispatch…**, **Start Task Window** and **Close Task Window**.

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
- Click **Sprint activity** to see the sprint summary. A closed sprint opens its saved report in Markdown preview
  when the report is available. A task or a row about it opens that task's summary, even after the sprint closes.
- The task summary shows the recorded state, agent, checks, commit and time. It identifies a merge when the saved
  closure report records one for the checked commit. **Show Run Log** tries the recorded run logs first, then the
  task logs. If none opens, the task summary says the run log is unavailable. **Copy Diff Command** copies the
  comparison command when both revisions are recorded.
  **Copy Start Command** and **Copy Hold Command** copy commands for you to run in your terminal. The Hold action
  appears when the task can be held.
- For the exact sprint record, expand **Technical details** and choose **Open raw ledger**.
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

Expand [Trend](#token-trends) for usage over time.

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
- **Task titles.** Where a window matches one task, the row shows its title with the ID alongside the usage.
  An unmatched window shows its latest recorded start in local time, with the ID in the details. If there is no
  recorded start, the row shows **Task window** with the ID alongside the usage.
  Select a window for the model split and metering scope. **Open associated task** opens the task file or the
  sprint task summary when a source is available.
- **Sources** lists the logs the CLI read, by its own names ("claude log 1"): it never prints their paths. The rows
  show what the CLI prints: counts, model names and the relative paths of files the agents read.
- **Shared activity.** The logs are this machine's, the same for every open project, and the CLI matches records to a
  window by time, agent, model and session, not by project. Another project's work in the same period can count
  too; the **all activity** row is marked *shared*.
- **Where it went** (CLI 1.3) answers "where did this task's tokens go?". It reads `steward tokens profile --format
  json` with the same logs: for the one task the panel shows when there is exactly one, otherwise for all activity.
  - One row per kind of tool output that took at least 5% of it, largest first, at most five: for example
    *Reading files — 66% of tool output (256 calls)*. The kinds are reading files, searching, listing folders, Git,
    tests and builds, Steward, editing, web and browser, and other. Click a row for its sizes and the commands in it.
  - **Files read most**: the five files whose reads returned the most output, with the number of reads and the size.
  - **Read again**: the five files read again in one session with no edit in between, and how many times.
  - A file row opens the file in the project. Files outside the project are left out.
  - The numbers are the sizes of the tool output in the agents' logs. They are never converted to tokens, and the
    panel claims no saving: it shows what was used.
  - Parts with nothing to show are hidden, and so is the whole section when the logs hold no tool output. The section needs
    CLI 1.3 or later; with an older CLI it does not appear.
- A file is passed to the CLI only if, when the CLI starts, it is still inside the file or folder you named and
  reached without a link.

Expand **Trend** at the top of Tokens for totals grouped by sprint, agent or day (with CLI 1.3 also by week, month, model or session).

**Use it:** let the sprint record the windows (or start one when an agent picks up a task by hand), and see what
each task cost.

## Direction

### Plans

Plans shows the state, progress and drift of each plan, with a link to its source.

Open **Plans** from **More tools…** to see `steward plans --format json`. The CLI lists plans newest
first, with undated plans last. Each project has its own group when several projects are open. Use **Refresh Plans**
to read the records again.

- Click a row or choose **Open Plan Source** to jump to the source line in the editor.
- Choose **Show Plan Tasks** for the task entries the CLI associates with the plan. A milestone reports task totals
  and the IDs of open or unknown tasks. Release specifications may have no task entries.
- Choose **Hand to Agent** to copy the selected plan context and `steward next --brief` for its project. Paste it
  into your agent session when you are ready.

### Milestones and Drift

The Milestones section at the top of Timeline shows whether the work is keeping to the plan.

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

- **Open milestones:** soonest due first. Completed milestones follow, newest due first. **Work** shows the next milestone with open work.
- Select a milestone in Today, Work or Timeline to read its deadline, progress and blockers.
  **Edit milestone** opens its entry in `development/milestones.toml`.
  **Hand Blockers to Agent** copies the project-wide text from `steward next --brief`.
- With several projects open, each has its own block, in the Today order, with a count of each state.
- Dates change only in `milestones.toml`, with a decision in the decisions log.

Timeline reads `steward timeline --format json`. Drift appears under its milestone. Remaining drift is in the collapsed Drift group when it has entries:
- **Moved dates:** each milestone whose due date moved, from its first due date to the current one, by how many days
  and how many times, and whether a decision records the move (from the git history of `milestones.toml`). The
  latest due first.
- **Scope:** tasks no milestone names, tasks a milestone names that have no file, dropped tasks, and roadmap items
  with no task.
- **Order:** select the row to see the later milestone's progress and which earlier milestone was still open when
  the work started.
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
- **Open Decisions Log** (title bar or project row) previews the log. Click a file row to preview that log. With several logs, the first one that exists opens; when that is not the first one configured
  (the one the CLI's single-path commands use), a row says so.
- Logs are found as the CLI lists project files: never through a link and never in `.git`, and a log is checked
  again when it opens. A glob that matches nothing is named; if the search stops at its limit, a row says so.
- A log that is named but missing shows *not found*. The extension does not create it: `steward init` writes one,
  or you start it.
- **Record Decision…** opens the log at the end and starts a dated entry. Fill in the verbatim quote, decision and
  consequences. Project checks verify that earlier decisions are preserved.
- With several projects open, each has its own block, in the Today order.

Two groups follow the logs:
- Select an open question or one of its options to read the question and all recorded options together.
- Select a dated decision to read that entry. **Open decision source** takes you to the selected record's line.

**Record decision…** opens the log at a dated, started entry.

**Use it:** to read what was decided before you change a plan, and to write down a new decision.

### Timeline

Review [Milestones and Drift](#milestones-and-drift) above the history.

Timeline puts everything your records date on one axis, newest first, so you and your agents see what happened when.

**What it is:** the project's research timeline, as `steward timeline --events --format json` gives it. Every record with a date is one event: milestones, their moved dates and their outcomes, decisions,
releases (the project's `v*` tags), papers (the day their venue requirements were retrieved) and their independent
reviews, research records, sprint windows and their tasks. The dates, states and words are the CLI's; the extension
computes nothing.

- **Newest first, grouped by month:** one group per month (in UTC, as the CLI writes its times), the latest month
  first, and in each month the latest event first. A row shows its date (and time, for a record that dates a moment),
  its kind and its state, such as *on track* or *late* for a milestone, or *not open* for a sprint window.
- Milestone events show the title and deadline, previous and new dates for moves, or the recorded outcome and
  decision. Open the source from the event summary. Sprint and sprint task events open the relevant summary with
  the event time. Releases open details for the tag.
- **With several projects open**, the panel reads each with `--all-projects` and shows **one timeline across them**:
  each row names its project, and an event two open projects both read (one links to the other project) is
  shown once. An event of a project that is on disk but not open in this window opens a details page that names
  its file; open that project to open the file. A linked project that is not on disk gets a row that
  says so.
- **Show Schedule** (the chart button in the title bar) opens the **Schedule** page: the chart
  `steward timeline --events --format svg` draws, with deadlines, buffers, moved dates (the old date faint), sprint
  windows and today. The page shows the CLI's SVG as an image, so nothing in it can run, and below it the chart's
  own text alternative: its title, its summary and every event, newest first. With several projects open, pick the
  project; its chart includes the linked projects that are on disk (`--all-projects`).

**Use it:** to see in one place what happened when and what is coming, before you plan the next step or hand an
agent its brief.

### Validation

Validation shows how claims held up to independent checks, so you and your agents can see what still needs work.

Open **Validation** from **More tools…** . Each project shows its records newest first, as
`steward validation list --format json` returns them. Each row names the claim and its outcome, and says whether
the record is current or superseded. **Contradicts claim** marks a contradictory outcome. Click a row to open its
TOML file. Use **Refresh Validation** to read the CLI again.

Choose **New validation…**, select a project if prompted, and enter the claim, its source, study, method and
recorder. The confirmation shows the exact `steward validation new` command. After you confirm, the CLI writes
a planned record and the extension opens its file. Record a later outcome in a new record that supersedes it.
## Publication

The Publication group answers a question of its own: is this paper or talk ready to submit or present, and where is
it? Checks answers whether the whole project's work passes its checks; these panels follow one paper or
talk at a time.

### Papers & Talks

What is ready to submit or present? Expand **Papers**, **Review rounds** or **Talks** to open their records.
The **Publication path** section lists the project's stages.

### Papers

Papers shows whether each paper your agents write is built and ready to submit, with its PDF one click away.

This panel appears when a trusted project has a paper configured.

![The PDF viewer tab: the toolbar with page navigation, fit and zoom controls, and the pages drawn as they come into view](../readme/pdf-viewer.svg)

**What it is:** every paper `steward.toml` declares (`[paper.NAME]`), as `steward paper status --format json` gives it
. The states, counts and words are the CLI's; the extension computes nothing.

- **Each row** shows the paper's name and venue, then: *PDF built* or *no PDF built yet*, its **readiness** (the worst
  status of the paper area's results) and whether its **submission manifest** is complete.
- Select **Build**, **Readiness**, **Submission manifest**, **Spec** or **Venue** for its status and next step.
  A readiness finding explains the selected check. A missing submission file opens the checklist with that file first.
- If the PDF is missing, **Build** offers **Open paper folder README** or **Open project README** when available.
  If no README is found, the page directs you to the paper spec.
- **Open PDF** on the Build page or a built paper opens the PDF in Bio-STEWARD's viewer.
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
- Click a paper to open its spec (Markdown in preview; **Open as Text** gives the source). **Hand to Agent** copies the paper's state and `steward next --brief`.
- With several projects open, each project has its own group. Use **Refresh Papers** after you build a paper.

**Use it:** to see which paper is ready to submit, open its PDF, and hand what is missing to an agent.

### Path

Choose **Open Publication Path** or expand **Publication path** in **Papers & Talks**. Select a stage to see its
state and next step. Expand a stage to see the supporting records and findings. **Refresh Path** rereads the stages.

### Review Rounds

Expand **Review rounds** in **Papers & Talks**. Rounds appear newest first by received date. Select a round
for its status, or a comment for the response or the reported file error. **Open comment file** opens the source.

**Submitted manifest** lists the files recorded at submission and offers the exact snapshot as a separate action.
**Impact since submission** shows what changed and which comments explain it. **Build Letter** previews the response
letter when it can be built and lists the blockers when responses are outstanding.

### Talks

Talks shows each talk's plan, its exported deck and its layout checks, so you know what is ready to present.

This panel appears when a trusted project has a talk configured.

**What it is:** every talk `steward.toml` declares (`[talk.NAME]`), as `steward talk status --format json` gives it
, newest first (by when the talk's plan last changed).

- **Each row** shows the talk's engine (Beamer, Quarto, PPTX, Keynote), its plan (purpose, audience, length, stage),
  whether it is exported, and the worst status of its **layout checks** (slide count, contrast, fonts, and bounds where these can be checked).
- Select **Export** for the export status. If the deck is missing, the page offers **Open talk folder README**
  or **Open project README** when available. If no README is found, the page directs you to the talk plan.
  **Layout checks** shows the report, and selecting a finding explains the individual result.
- Click a talk to open its plan. **Open Export** (the preview button) shows an exported PDF in the PDF viewer, as
  Open PDF does for a paper, with the same 50 MiB limit and **Open with another viewer** option. Other export
  formats, such as `.pptx`, open in the Explorer.
- **Hand to Agent** works as in Papers. Use **Refresh Talks** after you export a talk.

**Use it:** to check that a talk is exported and within its layout limits before you present it.

## Research panels

### Map

Map shows how questions, evidence and outputs connect, so you can point your agents to the records behind a claim.

![The Research group: Map with its nodes grouped by kind, Charts with each chart and the reason for those not yet available, Research Records newest first with Needs attention marks, and Studies with their fingerprint verdicts](../readme/research-map.svg)

Choose **Open Research Map** to view the SVG drawn by `steward research map --format svg`. Expand a kind to browse
its records in the newest-first order from `steward research map --format json`. Marks such as **Dead end** and
**Contradicts** appear in words. Select a run to see its recorded state, inputs and outputs. The run summary includes
links to readable reports and its ledger. Select other records to open their files.

**Refresh** reads the list and redraws the image. Research Records and Studies use the same JSON map to locate
source files. With multiple projects open, each project has its own map and records.

### Charts

Charts opens the figures your project can draw, so you and your agents can review the same research records.

Select an available chart to draw its figure. Select an unavailable chart to read the reason and next step in an
editor tab. **Refresh** rereads the chart list for each open project.

The map and charts open as images in script-free webviews. Their pages use data URIs for the images.

### Research Records

Research Records shows recent research decisions and checks so you and your agents can find records that need attention.

Open **Research Records** from **More tools…** to see dated records from `steward research list --format json`.
The newest date comes first, with higher IDs first on the same date. **Needs attention** marks incomplete
checks and invalid records. Click a row to open its file. Valid entries use the path from
`steward research map --format json`. If a path is unavailable, the row still shows the check.
Use **Refresh Research Records** to reread the list and paths. Each open project has its own group.

### Studies

Studies shows whether each study’s recorded inputs still match.

Open **Studies** from **More tools…** to see `steward study list --format json`. Study records have no dates in this list,
so the highest ID appears first. Each row shows the study status and the result of checking its recorded inputs. When there is no result, the row says **Inputs: Could not be checked**. Click a row to open the file at the path reported by
the research map. Use **Refresh Studies** to reread the list and paths. Each open project has its own group.

## Agents

### Agent Skills

Agent Skills shows whether every agent in this project reads the same working rules.

Select an installed skill to preview its `SKILL.md`. Select the remaining count to see the full folder list,
then select a linked skill name to preview its readable `SKILL.md`.
If sync has yet to be checked, select **Skill folder sync** to run the scoped check. Select **No skill folders**
to choose where to install skills and preview the plan.

**What it is:** Agent Skills are instruction files (`SKILL.md`) that coding agents such as Claude Code or Codex
read. They teach an agent this project's working rules: how to run checks, write a task, review a paper, keep a
benchmark honest. Bio-STEWARD ships a set of skills, and each agent tool looks for skills in its own folder, for
example `.claude/skills` for Claude Code and `.agents/skills` for others.

- The panel lists the skill folders it found in the project, and how each is set up. The first folder holds the
  real copy, and the others **link** to it, so every agent reads the same instructions.
- **drift** means a copy no longer matches the original: two agents would get different instructions. Fix it by
  replacing the copy with a link. **Check Agent Skills** checks whether the folders match.
- **Install Skills** puts the skills into the folders you choose. It previews what it will create first, and it never
  overwrites a file. Choose from `core`, `paper`, `talk`, `manage`, `research` and `licence`.
- **Copy as Agent Brief** (the agent brief of Where am I?) copies a bounded orientation for a new agent session.
- **Refresh** lists the skill folders again; **Check Agent Skills** checks that the folders match.

**Use it:** once per project, so your agents work by the same rules. Check it again if an agent behaves oddly.

### Handoffs

Handoffs lists every session handoff your agents committed, newest first, with what changed since the one before.

![Handoffs and expanded Past sprints in Work and Trend in Tokens](../readme/agents.svg)

- **Where it comes from:** `steward session history --format json`. The CLI reads the handoff file
  (`development/HANDOFF.md` unless `steward.toml` names another) from the project's git history, without the
  network, and parses its sections. The extension shows what the CLI parsed and runs no git for it.
- **Each handoff** shows its date and first state line. Expand it for its **Next steps**, **Open decisions**,
  **Open items** and **Since then**: the commits, task records and decision records added between the handoff before
  it and this one, as the CLI counted them. Click a record path to open it (Markdown in preview).
- **Click the newest handoff** to open the handoff file (Markdown in preview; **Open as text** for the source).
  **Click an older one** to read it as it was committed, read-only (Markdown in preview): the extension runs the
  read-only command `steward session history --show COMMIT` to open that version. The CLI reads the file from the git history; nothing in your working tree changes. When the CLI cannot
  print it, a warning says why and the handoff's details page opens instead: every section the CLI parsed.
- With no committed handoff, the panel shows the CLI's note (the current file only, or none).

**Use it:** at the start of a session, to see where the last one left off and what happened since.

### Worker Availability

Worker Availability shows which workers are blocked by a blackout and which are active in this project.

Open it from **More tools… → Agents** or the **Work** toolbar. The newest blackouts appear first with the
recorded reason, local expiry and time remaining. At expiry, **Resume required** means the worker stays blocked.
Active workers appear by start time, newest first. Select a worker to open its sprint task in Work.
Use **Refresh Worker Availability** to read the latest status. Update the command-line tool if the view asks
for it. The view is read-only and reads `steward agents status --availability --format json`.

### Sprint History

Expand Past sprints at the bottom of Work to review previous sprints.

Sprint History shows how each past sprint of your agents went: its task states, agents, outcome and time.

- **Where it comes from:** `steward sprint list --format json`, every sprint file in the sprints folder, newest
  first by window start. The counts are the ones `steward sprint status` computes from each sprint's ledger.
- **Each sprint** shows its task count, the count per state, and the time from the ledger's first entry to its last.
  Expand it for **States**, **Agents** (how many tasks each ran), **Outcome** (merged, accepted, reworked) and **Ran**.
- **Closed** (with a lock): the CLI counts the sprint as closed, either because `steward sprint close` recorded it or
  because it was stopped with every task done or skipped. The **Closed** row says when and which. A closed sprint is
  finished: `release readiness` does not count it as open. Closing is the CLI's step (`steward sprint close ID`, in
  your terminal); this panel only shows it.
- **Click a sprint** to see its summary. A closed sprint opens its saved report in Markdown preview when the
  report is available. **Open sprint plan** opens the sprint's configuration.
- A running sprint is listed here with its counts so far. Follow it live in **Work**, where you can copy the command to start or hold a task.

**Use it:** to compare sprints: which agents ran what, how many tasks were reworked, how long a sprint took.

### Token Trends

The Trend section in Tokens shows how many tokens your agents used over time and per task accepted after review.

- **Where it comes from:** `steward tokens trend --by sprint|agent|day --format json`: the totals
  `steward tokens report` computes, grouped over time, from the agent logs. CLI 1.3 adds week, month, model and
  session.
- **Two headline rows** (CLI 1.3), above the chart:
  - **Tokens per accepted task**: the tokens used divided by the tasks accepted after review. By day, week or month
    it is the latest period's, compared with the one before, for example *Tokens per accepted task, latest week:
    300 — 80% more than the week before (167)*. By sprint, agent, model or session it covers all recorded use. When
    no task has been accepted by review yet, the row says so.
  - **Cache share**: how much of the input the agents read from the model's cache, for example *Cache share: 50% of
    input read from cache*. When the logs do not record cache reads, it says *not recorded*, never zero.
  - Each opens the chart. They show measured use only, not a saving. With a CLI older than 1.3 they are not shown.
- **Which logs:** the same ones the Tokens panel passes. When your machine settings name log files or folders
  (`bioSteward.tokens.claudeLogs`, `…codexLogs`, `…geminiLogs`), the extension passes those files as `--claude`,
  `--codex` and `--gemini`, and they replace the logs `steward.toml` names in `[tokens]`. With no setting, the CLI
  reads `[tokens]`. The **Agent logs** row under the chart says which. The CLI reads the files; the extension only
  lists them. Changing a setting reads the trend again.
- **Group by** (the list button in the title bar) picks sprint, agent or day, and with CLI 1.3 also week, month,
  model or session (offered only when every open project's CLI has them); the default is sprint. The choice applies
  to every open project and holds until you change it.
- **Open Token Trend Chart** shows the chart `steward tokens trend --format svg` draws, as an image in a page that
  runs no script.
- **Total** and **each group**, newest first: tokens, input, output, cache read, cache write and reasoning, the usage
  records, and the tasks with usage. A count the logs do not record is shown as **unavailable**, with the CLI's
  reason, never as zero. A group marked **partial** has records with missing counts; **unavailable** has none usable.
- **Tasks without usage** lists the task windows no usage record matched, with the CLI's reason.
- With no agent log in your settings or in `[tokens]`, the panel shows the CLI's reason instead of groups.

**Use it:** to see whether a sprint or an agent costs more than the ones before it.

## Status bar

The check item names the current state. Hover for the project name and the time since the last check.
Click to open **Checks**, or click **CLI not found** to open **Today**. The bell appears when there are unread
items and opens Today. The Activity Bar badge shows the same unread count.

## Where to read more
- The user guide: `docs/guides/vscode.md` in the Bio-STEWARD repository (and the project site).
- The extension's README: the **Details** tab of Bio-STEWARD in the Extensions panel.
- **Bio-STEWARD: Show Log** lists every CLI call the extension made.

<!-- 2026-12-03 · 2026-12-03-s1 E3, edit-and-run · Codex (harness version and exact model ID unknown) · OpenAI · VS Code host verification pending. -->
<!-- 2026-11-30 · Sprint E1 implementation · Codex (harness version and exact model ID unknown) · OpenAI · Headless VS Code verification pending. -->
<!-- 2026-11-29 · STW-064 E1 help update · Codex (harness version and exact model ID unknown) · OpenAI · VS Code host verification pending. -->
