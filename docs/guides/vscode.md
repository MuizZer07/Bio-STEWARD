# Bio-STEWARD in VS Code

The Bio-STEWARD extension for VS Code shows what `steward check` says about your repository where you write the
code: the gate verdict in the status bar, every result in a tree, the files they name in **Problems**, and the rule
behind each one a click away. It uses the `steward` program you installed; it decides nothing itself.

!!! note "Version 0.7.0, sideloaded"
    This development build is tested with CLI 0.27.0 and installed from a `.vsix` file. Marketplace and Open VSX
    publication follows v1.0, when both the CLI and the extension are stable.

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/overview.png" alt="The Overview and the status bar for the GEO example with a seeded fault: gate default NOT ELIGIBLE, 2 blocking results" width="92%"></p>

| | |
|---|---|
| 🧠 **No AI inside** | no model calls and no tokens; it works with any agent, or none |
| 📡 **No network, no telemetry** | the extension makes no network requests; reports stay on your machine |
| 🛡️ **The CLI decides** | every status, count and gate is read off the report |
| 🔒 **Restricted Mode runs nothing** | in an untrusted workspace no CLI command runs |
| ✍️ **It never signs for you** | no command signs, approves, publishes or spends by itself. **✍ Sign** in the Approvals panel asks you first, then starts the CLI's own signing in a terminal, where the CLI asks again and your key completes it |

**New in 0.7.0** (agent workspace, with CLI 0.27)

| | |
|---|---|
| 🤝 **Handoffs** | every committed session handoff, newest first, with its next steps, open decisions and what was added since the one before ([Handoffs, Sprint History and Token Trends](#handoffs-sprint-history-and-token-trends)) |
| 🏁 **Sprint History** | each sprint's task states, agents, outcome and time, newest first; opens its report or sprint file |
| 📉 **Token Trends** | token use by sprint, agent or day, unavailable counts named with the CLI's reason; the chart the CLI draws, as an image |
| ✅ **Release Readiness** | the next release's checklist in the Quality group, each item with its state and fix; it never tags and never runs `release publish` ([Release Readiness](#release-readiness)) |
| 📄 **A lighter PDF viewer** | pdf.js's worker (about 1.3 MB) goes to a viewer page once, not with every open of a file ([The PDF viewer](#the-pdf-viewer)) |

**New in 0.6.0** (research map, with CLI 0.26)

| | |
|---|---|
| 🕸️ **The Research map group** | Research map, Charts, Research Records and Studies in a seventh group ([the cockpit](#the-cockpit)) |
| 🗺️ **Research map** | the map's nodes by kind, newest first, dead ends and contradictions marked in words; **Open Research Map** shows the map the CLI draws, as an image ([Research map and Charts](#research-map-and-charts)) |
| 📊 **Charts** | every chart the CLI can draw; an available one opens as an image, an unavailable one says why |
| 🗃️ **Research Records and Studies** | records newest first with **Needs attention**; each study with its fingerprint verdict ([Research Records and Studies](#research-records-and-studies)) |
| 📄 **A built-in PDF viewer** | Open PDF and Open Export show a PDF with no other extension: read-only, offline, pages drawn as you scroll ([The PDF viewer](#the-pdf-viewer)) |

**New in 0.5.0** (to publication, with CLI 0.25)

| | |
|---|---|
| 📚 **The Publication group** | Path, Papers, Review Rounds and Talks in a sixth group ([the cockpit](#the-cockpit)) |
| 🧭 **Path** | each publication stage, from review back to prior work, with its state, records and next step ([Path and Review Rounds](#path-and-review-rounds)) |
| 📄 **Papers** | build, readiness and submission manifest; **Open PDF** (needs a PDF viewer extension) and **Pin**, kept on this machine ([Papers and Talks](#papers-and-talks)) |
| ✉️ **Review Rounds** | comments, dispositions, responses and what changed since submission; **Build Letter** previews `steward review letter` |
| 🎤 **Talks** | plan, export and layout checks; **Open Export** (a `.pptx` is revealed in the Explorer) |
| 🔬 **Validation** | how claims held up, newest first, contradictions marked; **New validation…** after a confirmation ([Validation](#validation)) |
| 👁️ **Markdown in preview** | every panel opens Markdown in preview, Plans and Where am I? included; **Open as Text** gives the source |

**New in 0.4.0** (plans and time, with CLI 0.24)

| | |
|---|---|
| 🕰️ **Research timeline** | every dated record on one axis, newest first by month, each opening its source; one timeline across open projects ([Timeline](#timeline-and-the-schedule-page)) |
| 📈 **The Schedule page** | the chart the CLI draws, shown as an image so nothing in it can run, with its text alternative |
| 🗺️ **Plans** | each roadmap row, release specification, sprint and milestone with its state, progress and drift ([Plans](#plans)) |
| 🔁 **Since then** | Today lists what changed since your last handoff: commits, decisions, exchange items, sprint events, releases ([Today](#today-and-where-am-i)) |
| 👤 **Owners and stale marks** | Tasks shows each task's owner, implementer and window, and marks stale tasks with the CLI's reason |
| 🔏 **✍ Sign bound to the payload** | the terminal runs `authorize sign NONCE --expect-sha256 HASH`, so the CLI refuses bytes you did not review ([✍ Sign](#what-sign-does-step-by-step)) |

**New in 0.3.0**

| | |
|---|---|
| 🗂️ **Panels by job** | panels in five groups: Now, Quality, Work, Direction, Agents ([the cockpit](#the-cockpit)) |
| ⟳ **Refresh in every panel** | runs that panel's CLI commands again at once, with a progress bar |
| ⬆️ **Newest first** | every list puts the latest entry on top; milestones the latest due first |
| 🔔 **Notifications bell** | unread count in the status bar; read once seen; toasts only for urgent items |
| 🧾 **Full forms on CLI 0.22** | Today from `steward next`, the task board, decisions, drift, approval details, sprint commits |
| 🔢 **Token counts that work** | windows from the sprint and run records; tokens by model with the estimated cost; **Use this folder** |
| 👉 **Every item opens something** | Markdown in preview, files in the editor, records as details pages; **Hand to Agent** |
| ⬆ **Upgrade CLI** | the exact command in a modal, then the CLI's own upgrade in a visible terminal |

## How it works

```mermaid
flowchart LR
  V["VS Code<br/>Bio-STEWARD views"] -->|Run Check| R["allow-listed runner<br/>no shell · --repo · timeout"]
  R -->|steward check --format json| C["your steward CLI<br/>bio-steward ≥ 0.20.6"]
  C -->|writes| F[("report JSON")]
  F -->|read| S{"schema check<br/>steward.report/0.1"}
  S -->|readable| V
  S -->|"oversized or invalid"| U["unreadable:<br/>nothing shown"]
```

The extension runs a short, fixed list of `steward` commands, each built from typed arguments and started without a
shell. It reads the report, checks it against the report schema it carries, and draws the views from it. Every
number on screen is a number in the report.

## 1. Install

| Step | Do |
|---|---|
| 1. The CLI | `uv tool install "git+https://github.com/MuizZer07/Bio-STEWARD.git@v0.27.0"` (or `pipx install …` with the same address). The package is `bio-steward`; its `--version` must read 0.20.6 or newer (this extension is tested with 0.27.0) |
| 2. The extension | in VS Code, **Extensions: Install from VSIX…** and pick `bio-steward-0.7.0.vsix` (about 0.74 MB, most of it the PDF viewer; built from `editors/vscode` with `npm run package`, and the same commit gives the same bytes) |
| 3. A project | open a folder with a `steward.toml`. Without one, the **Set up a Bio-STEWARD project** walkthrough runs `steward init` for you, after showing the CLI's dry run |
| 4. Trust | trust the workspace when VS Code asks. In Restricted Mode the extension runs nothing |

The extension finds `steward` on `PATH`, then in the pipx and uv tool folders. To use another program, set
`bioSteward.cliPath` in your **user** settings; a workspace cannot set it, and a repository's own `.venv` is never
picked.

| Works in | Does not work in |
|---|---|
| VS Code 1.100 or newer on macOS and Linux; Remote-SSH (cluster nodes), WSL, dev containers | vscode.dev and github.dev (no local processes); Windows without WSL |

## 2. Your first check, step by step

```mermaid
sequenceDiagram
  actor You
  participant VS as VS Code
  participant CLI as steward
  You->>VS: open the project folder
  VS-->>You: status bar: default ? · no report
  You->>VS: Run Check (▷)
  VS->>CLI: steward check --format json --output …
  CLI-->>VS: report
  VS-->>You: default ✗ NOT ELIGIBLE · 2 blocking · fresh
  You->>VS: open the problem in Problems
  You->>VS: Explain Rule (the code R-83.excel_date)
  VS->>CLI: steward explain R-83
  You->>You: fix the file
  VS-->>You: … · stale (no check is run)
  You->>VS: Run Check
  VS-->>You: default ✓ ELIGIBLE · fresh
```

1. **Open the folder.** The extension activates when the workspace holds a `steward.toml`. The status bar shows the
   gate named in `bioSteward.gate` (`default` unless you change it).
2. **Run Check** (the ▷ button on the Overview or Results view, or the command palette). The CLI runs
   `steward check --format json --output .steward/report.json`, or writes to the extension's storage (see
   [Where the report goes](#where-the-report-goes)).
3. **Read the verdict.** The Overview lists each gate with its blocking and waived lists, the five counts, the worst
   status and the coverage statement.
4. **Go to the file.** A FAIL with a file appears in **Problems** at the reported line (or line 1). In the GEO
   example with a seeded fault, R-83 reports `'7-Sep' looks like a spreadsheet date` in `results/top_genes.tsv`.
5. **Explain the rule.** Select the problem's code, or **Explain Rule…** from a result's context menu. The text is
   `steward explain R-83`, shown as the CLI prints it.
6. **Fix and check again.** As soon as you save, the report reads *stale*; no check runs on its own unless you turn
   on `bioSteward.check.onSave` (then a check runs 2 s after the last save, one at a time per project, never for a
   save under `.steward/` or `.git/`). **Run Check** makes it *fresh* again.

## 3. What each view shows

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/results.png" alt="The Results view grouped by status for the toy benchmark with seeded faults" width="92%"></p>

| View | Shows | Read off |
|---|---|---|
| ⛉ Status bar | one gate: ELIGIBLE or NOT ELIGIBLE, the blocking count, freshness; the countdown to the next milestone; the notifications bell with unread count | `gates[]`, `summary`; `steward timeline --json`; `steward notifications --format json` |
| Overview | the CLI (and **Upgrade CLI** when a newer local release notice exists); the report (freshness, project, profile, time); gates with blocking and waived lists; counts; worst status; coverage | the report's `verdict`; `steward upgrade --check --format json` |
| Results | every result by status, gate or file, with its details and the gates it blocks | `results[]` |
| Problems | FAIL → error, INCOMPLETE → warning, UNKNOWN → information (or warning, by setting) | results that name a file |
| Explain | the CLI's text for a rule | `steward explain R-83` |
| Agent Skills | skill folders on disk, R-60's codes (linked, copy, drift…), install with a dry run first | R-60 and the folders |
| Sprint | a running sprint's tasks, newest first, their states (derived ones labelled), times, done-commands with exit codes; with steward 0.21 or newer also each task's step, its commits (newest first), changed and uncommitted files and logs | the sprint file and its ledger (no git); `steward sprint status --format json`, where the CLI reads git |

Each panel has a **?** button that opens a plain-language explanation of it, bundled with the extension, and a
**refresh** button (⟳) that runs that panel's CLI commands again at once, with a progress bar in the panel. The
cockpit panels (Today, Approvals, Tasks, Tokens, Milestones and Drift, Decisions) have
[their own section](#the-cockpit).

Click a file row to open it. Markdown opens in preview, with **Open as Text** and **Copy Path** on the row.
Other files open in the editor and offer **Reveal in Explorer**. Record rows open read-only details with the CLI
source and next step. The inline buttons and context menu carry out the actions for that record.

Statuses always carry a word: ✓ PASS · ✗ FAIL · ◐ INCOMPLETE · ? UNKNOWN · – NOT APPLICABLE. Colour is never the only
signal.

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/status-bar.png" alt="Eight status-bar states, from eligible and fresh to Restricted Mode" width="92%"></p>

## 4. Fresh, stale, unknown

```mermaid
stateDiagram-v2
  direction LR
  [*] --> unknown: a report found at start-up
  [*] --> fresh: Run Check
  [*] --> unknown: Run Check, and a file changed during the run
  fresh --> stale: a project file changed · the CLI changed · a newer scoped run
  stale --> fresh: Run Check (a full run)
  unknown --> fresh: Run Check (a full run)
```

| Word | Means |
|---|---|
| **fresh** | the extension made this report and no project file changed since |
| **stale** | something changed since; run the check again |
| **unknown** | the extension cannot tell (a report it did not make, or a change during the run) |

File changes only ever downgrade. Changes under `.steward/` and git's own bookkeeping do not count; a moved branch
does. The word *current* is not used: this version of the extension cannot show that a report still matches the
files.

**The CLI version.** The extension is tested with CLI 0.27.0 and works from 0.20.6 on. It reads the interface a CLI
publishes (`steward interface`) to choose each panel's form, and says "CLI newer than tested" in the log for a newer
one. When a newer release notice is on this machine, **Upgrade CLI** offers the upgrade (see
[Today](#today-and-where-am-i)). Explain, Agent Skills,
Initialize Project and freshness work the same way on every version; their richer forms (structured explanations, a
skills inventory, an init file list, *current* shown by a digest), which CLI 0.22.0 can give, come in a later release
of the extension.

**A scoped run never changes a gate badge.** **Run Check for Area…** (`steward check data`) and **Run Check for
Rule…** (`steward check --rule R-83`) are partial runs: their gates read NOT EVALUATED BY THIS RUN, the full verdict
stays in the status bar marked *stale*, and their report never replaces the shared one.

## The cockpit

The check panels above answer "may this project move on?". The cockpit panels answer the questions of a working
day: *what waits, and for whom? what do I sign? which tasks are open, and what did they cost? which target needs
attention?*

**Panels by job.** The panels sit in one Bio-STEWARD container, grouped by the job they help with; each panel's
header names its group (*Work · Tasks*, for example).

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/panels.png" alt="The panels grouped as Now, Quality, Work, Direction, Publication, Research map and Agents, with refresh and help buttons in every title bar" width="92%"></p>

| Group | Panels | The question it answers |
|---|---|---|
| **Now** | Today, Approvals | What needs me, and what changed since I looked? |
| **Quality** | Release Readiness, Overview, Results | Is this project's work checkable and eligible to move on? |
| **Work** | Tasks, Sprint, Tokens | What are my agents doing, what did it cost, and what's next? |
| **Direction** | Plans, Milestones and Drift, Decisions, Timeline, Validation | Am I on plan, why did we decide what we did, and what happened when? |
| **Publication** | Path, Papers, Review Rounds, Talks | Where is this work on its way to publication, is each paper or talk ready, and are reviewers answered? |
| **Research map** | Research map, Charts, Research Records, Studies | How do the research records connect, which figures are available, which records need attention, and what are the study fingerprint verdicts? |
| **Agents** | Agent Skills (with **Copy as Agent Brief**), Handoffs, Sprint History, Token Trends | Do my agents work by this project's rules, where did the last session leave off, and how did past sprints and their token use go? |

**Newest first.** Every list puts the newest entry on top: by its latest change, then by its ID, highest first
(`T10` before `T9`). Milestones come with the latest due date first, while the status-bar countdown still names the
nearest. The dates and IDs are the CLI's (or a file's); the order is only how the list is shown.

Each panel's first row names its source, and each row says where it comes from. Nothing is guessed to fill a gap.

Each panel reads the versioned documents it needs when they appear in `steward interface`. If a command is missing,
the panel uses the available output or tells you which CLI version to install.

| Panel | Answers | Reads (steward 0.21 or newer) | With an older CLI |
|---|---|---|---|
| **Today** | what waits, and for whom? | `steward notifications --format json` and `steward next --format json`: resume pointer, since then (0.24+), next milestone and its blockers, waiting on you, waiting on agents, needs tidying, each row with its next step | `steward audit progress --json`, `steward timeline --json`, the session handoff |
| **Where am I?** | where did I leave off? | the same, as one page | the same, as one page |
| **Approvals** | what waits for my signature? | `steward authorize pending --all-projects` (text and `--format json`), with scope, budget, object, who asked, hashes, and (0.24+) per-card `authorize sign --expect-sha256` binding | the text and the payload files |
| **Tasks** | which tasks are open, and what changed last? | `steward task board --format json`: each task's status in the CLI's words, owner, implementer, window, stale mark (0.24+), closed, archived | the task files' `Status:` lines, as written |
| **Sprint** | what are my agents doing now? | the sprint file and ledger, plus each task's step, commits, changed files and logs from `steward sprint status --format json` | the sprint file and ledger |
| **Tokens** | what did each task cost? | `steward tokens report --format json`: each task's windows from the records, its total, its tokens by model, the estimated cost where given | `steward tokens report --json` |
| **Review Rounds** | which reviewer comments are answered, and what changed? | `steward review status --format json` and `steward review impact ROUND --format json` | requires steward 0.25 or newer |
| **Path** | which publication stages need attention? | `steward path --format json` | requires steward 0.25 or newer |
| **Milestones and Drift** | am I on plan? | `steward timeline --format json`: each milestone's state, then moved dates, scope, order and changes without a decision | `steward timeline --json`: each milestone's state |
| **Decisions** | why did we decide what we did? | the log `steward.toml` names, plus the open questions and every decision, newest first, from `steward decisions --format json` | the log, opened as it is |
| **Plans** | how is each plan progressing, and where has it drifted? | `steward plans --format json` (steward 0.24 or newer): each roadmap row, release specification, sprint and milestone with its state, progress and drift, newest first | a row says it needs steward 0.24, with **Upgrade CLI** |
| **Timeline** | what happened when, and what is coming? | `steward timeline --events --format json` (steward 0.24 or newer): every dated record, newest first, by month; **Show Schedule** shows the chart `--format svg` draws | a row says it needs steward 0.24, with **Upgrade CLI** |
| **Validation** | which claims have been checked, and what were the outcomes? | `steward validation list --format json` (steward 0.25 or newer): claim outcomes newest first, with links to their records | a row says it needs steward 0.25 |
| **Papers** | is each paper built and ready to submit, and where is its PDF? | `steward paper status --format json` (steward 0.25 or newer): each paper's venue, build state, built PDF, readiness and submission manifest; pinned papers first, then newest first | a row says it needs steward 0.25, with **Upgrade CLI** |
| **Talks** | is each talk planned, exported and within its layout limits? | `steward talk status --format json` (steward 0.25 or newer): each talk's engine, plan, export and layout checks, newest first | a row says it needs steward 0.25, with **Upgrade CLI** |
| **Research map** | how do the questions, records, studies, results and papers connect? | `steward research map --format json` (steward 0.26 or newer): nodes by kind, newest first, with state and marks; **Open Research Map** shows `--format svg` as an image | a row says it needs steward 0.26 |
| **Charts** | which figures can this project draw? | `steward charts --format json` (steward 0.26 or newer), then the chart's own `steward` command for its SVG | a row says it needs steward 0.26 |
| **Research Records** | which research records need attention? | `steward research list --format json` (steward 0.26 or newer), newest first, with paths from `steward research map --format json` | a row says it needs a CLI that offers `steward research list --format json` |
| **Studies** | what is each study's fingerprint verdict? | `steward study list --format json` (steward 0.26 or newer), highest ID first, with paths from `steward research map --format json` | a row says it needs a CLI that offers `steward study list --format json` |
| **Handoffs** | where did each session leave off, and what happened since? | `steward session history --format json` (steward 0.27 or newer): every committed handoff, newest first, with its next steps, open decisions and what was added since the one before | a row says it needs steward 0.27, with **Upgrade CLI** |
| **Sprint History** | how did each past sprint go? | `steward sprint list --format json` (steward 0.27 or newer): each sprint's task states, agents, outcome and time, newest first | a row says it needs steward 0.27, with **Upgrade CLI** |
| **Token Trends** | how did token use change over time? | `steward tokens trend --by sprint\|agent\|day --format json` (steward 0.27 or newer), and the chart `--format svg` draws | a row says it needs steward 0.27, with **Upgrade CLI** |

With several projects open, every panel except Timeline shows one block per project and never mixes their rows.
Timeline is one time axis, so it shows one timeline across the projects, each row naming its project. Projects come in
the Today order: the most waiting on you first, then the most waiting on agents (from `steward next`; with an older
CLI, more signatures waiting first, then open exchange items, your own open requests, then sprints with open
tasks). That is a plain order of counts, not a judgement.

### Release Readiness

Open **Quality · Release Readiness** to see what you and your agents still need to address before the next
release. The panel reads `steward release readiness --format json` (steward 0.27 or newer). It shows the
target tag, the CLI's advisory readiness state, and each check's state and suggested fix in checklist order.
Click a row for the check's detail. Each open project has its own checklist.

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/release-readiness.png" alt="The Release Readiness panel on CLI 0.27 for a copy of the toy example whose CHANGELOG is one version behind: the target tag v1.0.0, not ready; the version check passes, the CHANGELOG check fails with CHANGELOG.md as its fix, the gate, working tree and tag checks pass, and the schemas, sprints, findings, last release and notices are not applicable" width="88%"></p>

Use **Open Fix File** to preview a Markdown file or open another file in the editor. A missing
`CHANGELOG.md` opens as an unsaved draft. For a command fix, **Copy Fix Command** shows the exact command
and project folder in a confirmation dialog. After confirming, review the copied command before using it in
that folder. Use **Refresh** to rerun the checklist after addressing fixes.

Readiness is advisory. The panel runs no fix itself, never tags and never passes `--yes`. A fix that is
`steward release publish`, even with `--dry-run`, is shown as text and not offered to copy; a fix the panel does not
recognise is shown the same way.

### Today and Where am I?

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/today.png" alt="The Today panel and the status-bar bell on CLI 0.24: Notifications at the top, two unread and one read item dimmed below, then Resume, Since then, the next milestone, seven items waiting on you newest first, nothing waiting on agents, and what needs tidying" width="88%"></p>

**Today** is the first panel of the Bio-STEWARD sidebar. At its top, **Notifications** lists the items of
`steward notifications --format json` (CLI upgrades, exchange items, sprint task updates, approvals waiting, gates
turned not eligible, milestones at risk or late), unread first and read dimmed underneath, newest first in each. Below
it, with steward 0.21 or newer, Today reads `steward next`: **Resume**
(your last handoff, its age, and its next lines), **Since then** (with steward 0.24 or newer: commits, decisions,
exchange items received, sprint events and releases since the last handoff, newest first; a decision, an exchange
item or a sprint event opens its source file), **Next milestone** with what blocks it, **Waiting on you** and
**Waiting on agents** (newest first, each row with its next step, the exact CLI command), **Needs tidying**, and the
CLI's notes. With an older CLI, from the top: **Resume** opens your last session handoff as
written; **Next milestone** is the status bar's countdown; then the lists of the "Pending" part of
`steward audit progress`, item by item: signatures waiting (only you can give those), exchange items open here, this
project's own requests still open, sprints with open tasks, and every milestone. Items with IDs come highest ID
first, milestones the latest due first; signatures keep the CLI's order, as it gives them no date.

**Notifications bell and read state.** The status bar carries a **bell** showing the unread count across open
projects. Read state is kept locally on this machine, keyed by each notification's ID and content hash, so the same
item stays read until the CLI reports a change to it. Opening the bell or expanding **Notifications** in Today marks
every item it showed as read and drops the count; each item also has **Mark Read** / **Mark Unread**, the list has
**Mark All Read**, and clicking an item opens its read-only Markdown details page. System toasts appear only for the
three urgent kinds (a gate turned not eligible, an approval waiting, or a sprint task failed) and can be turned off
with `bioSteward.notifications.toasts`.

**Upgrade CLI.** When `steward upgrade --check --format json` finds a newer version from a local release notice (no
network call by the extension), the bell shows it and Overview offers **Upgrade CLI**. Clicking it shows the exact
`steward upgrade --repo ROOT --to VERSION` command and the CLI's detected installer command in a modal dialog; on
confirmation, a visible terminal runs `steward upgrade --to VERSION` with a clean environment, where the CLI asks
`[y/N]` before running its installer. When the terminal closes, the extension re-detects the CLI and runs its
contract check.

**Where am I?** is the same information as one page, for a project you come back to. It opens by itself once when
you reopen a project after more than 3 days (`bioSteward.whereAmI.showOnReopen`, `bioSteward.whereAmI.reopenAfterDays`),
or from the Today title bar. **Copy as Agent Brief** puts that page on the clipboard for a new agent session, with
the handoff cut to its first 40 lines. Making it runs only read commands.

### Approvals: what waits for your signature

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/approvals.png" alt="The Approvals panel: an expired card, a waiting card with View exactly what you are approving and a Sign button, a skipped peer, and a peer's waiting card without buttons" width="88%"></p>

An agent can prepare a request for your signature (`steward authorize prepare`) but never sign it. The Approvals
panel turns each line of `steward authorize pending --all-projects` into a **card**: the action and its icon, the
project, the payload's short ID and its state (*waiting*, *signed*, *expired*), the summary and expiry as the CLI
printed them, and the payload's SHA-256, worked out from the payload file `.steward/pending/<nonce>.txt`. The line
itself is shown underneath, exactly as printed. The cards keep the CLI's order, the newest prepared payload first.
With steward 0.21 or newer each card also shows the payload's scope, budget, object, who asked, the peer, the
baseline, the CLI's payload hash and the tag a signature makes, from `steward authorize pending --format json`. With
steward 0.24 or newer, each waiting card also shows the CLI's signing command (`sign_command`) and **✍ Sign** binds
directly to the JSON item (full nonce, `--expect-sha256` and `steward authorize sign NONCE --expect-sha256 HASH --repo
ROOT`, verified against the payload file). The title of a card opens a read-only details page.

- **View exactly what you are approving** opens that payload file read-only, unchanged. It is read inside the
  project only, never through a link, up to 1 MiB.
- **✍ Sign** appears on a waiting card of this project whose queue line matches its file. A peer project's card has
  no buttons: open that project to sign it.
- A card is **display only** (View, no ✍ Sign, and the reason) when its queue line cannot be tied to its file without
  doubt: a summary over several lines, another line with the same short ID (a peer's, for example), a line under
  another project's code, or a file that no longer gives the line the CLI printed.

### What ✍ Sign does, step by step

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/sign-flow.png" alt="Six steps of Sign, the modal dialog with the action, summary, expiry, payload hash and exact command, and the box that asks for the action's name for high-stakes actions" width="96%"></p>

```mermaid
sequenceDiagram
  actor You
  participant P as Approvals panel
  participant CLI as steward (in a terminal)
  participant K as your key
  You->>P: ✍ Sign on a waiting card
  P->>P: read the file, steward authorize pending, the file again (same bytes? one line that matches them?)
  P-->>You: modal dialog: action, summary, expiry, SHA-256 (one read), the exact command
  You->>P: Sign in a Terminal (or Cancel: nothing runs)
  opt unseal, freeze.confirmatory, policy.change, waive, pin.retire, amend
    P-->>You: type the action's name
    You->>P: unseal (anything else: nothing runs)
  end
  alt steward 0.24 or newer
    P->>CLI: a new terminal runs steward authorize sign NONCE --expect-sha256 HASH --repo ROOT
    CLI->>CLI: the payload's bytes on disk still have that SHA-256? (otherwise it refuses)
  else an older CLI
    P->>CLI: a new terminal runs steward authorize sign-pending --repo ROOT
    CLI-->>You: the exact bytes of each waiting payload, then "Sign …? [y/N]"
    You->>CLI: y (or n)
  end
  CLI->>K: sign
  K-->>You: its own prompt: passphrase, agent confirmation or touch
  P->>P: terminal closed: read the queue again; the card turns ✓ Signed
```

1. **The card is checked again.** The button carries only the payload's nonce, the project's place in the window and
   the page it is on. Bio-STEWARD reads the payload file, the queue and the file again, and goes on only if the card
   is on the page now shown, the file still has the SHA-256 the card shows, and exactly one queue line, in this
   project, is the line the CLI prints for those bytes.
2. **A modal dialog asks you.** It shows the action, the summary, the expiry and the payload's SHA-256, all from that
   one read of the file, and the exact command it will run. It says plainly that the dialog is a snapshot and **the
   CLI's own prompt in the terminal is the review of record**. Only a person can answer it: **Sign in a Terminal** or
   **Cancel**. Cancel runs nothing and opens no terminal.
3. **For a high-stakes action you type its name.** For `unseal`, `freeze.confirmatory`, `policy.change`, `waive`,
   `pin.retire` and `amend`, a box asks you to type the action's name exactly. Any other text stops here.
4. **The CLI checks the hash or asks in a terminal.** A new terminal runs the CLI with your environment as VS Code
   started; a workspace's `terminal.integrated.env.*` settings and other extensions' additions do not reach it. With
   steward 0.24 or newer, the terminal runs `steward authorize sign NONCE --expect-sha256 HASH --repo ROOT` for that
   one card: the CLI verifies `--expect-sha256` against the bytes on disk before signing and refuses if anything
   changed. With an older CLI, the terminal runs `steward authorize sign-pending --repo ROOT`, which prints the exact
   bytes of each waiting payload of this project and asks *Sign …? [y/N]* before each signature; answer no to anything
   you do not mean to approve, and closing the terminal at that question signs nothing.
5. **Your key's prompt completes it.** The key's own confirmation (a passphrase, an SSH agent that asks, a hardware
   touch) completes each signature. When the terminal closes, the panel reads the queue again and the card turns
   **✓ Signed** if the CLI says so.

The extension never signs, never reads a key, and never adds the CLI's flag that skips its question. A command an
agent sends reaches the same dialog, which only a person can accept.

Which program signs is the CLI's business. CLI 0.20.7 signs with the pinned `ssh-keygen` whatever the repository's
git configuration says. With 0.20.6, `git tag -s` takes its signing program and key from your git configuration,
the repository's own `.git/config` included; use 0.20.7 or later for signing.

### Tasks, Tokens, Milestones and Drift, Decisions

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/cockpit.png" alt="The Tasks, Tokens, Decisions, and Milestones and Drift panels in their full forms on CLI 0.24: the task board with owners and stale marks, tokens per task and model with the estimated cost, open questions and decisions newest first, and moved dates, scope, order and changes without a decision" width="88%"></p>

| Panel | In plain words |
|---|---|
| **Tasks** | every task of the project. With steward 0.21 or newer, the rows come from `steward task board`: `ID · file`, the status in the CLI's words, owner, implementer, newest recorded window and stale mark (0.24+, from the same rule as `steward tidy`), open first, then **Closed** and **Archived**. With an older CLI: every task file (the `[tasks]` table of `steward.toml`, or `development/tasks/**/*.md`), with the line that holds its `**Status:**` label **exactly as written**, marked *read from the file*. Open tasks first; closed ones under **Closed**, a display grouping by the rule of the CLI's R-57; in each, the file changed last comes first, then the highest ID. A file without a Status line shows nothing beside it. Files are found as the CLI lists them (no link, never `.git`); click to open the file, which is checked again first |
| **Tokens** | how many tokens your agents used **per task** and per model, newest first, read by `steward tokens report` from the agents' own log files on this machine. **Windows come from the records**: each sprint task's run (its sprint ledger), each `steward run`, the agents ledger, and the windows you start by hand (**Start Task Window…** and **Done Task Window…** run `steward task start ID` and `steward task done ID` after showing you the exact command). **Logs in one click**: where a log setting (`bioSteward.tokens.claudeLogs`, `…codexLogs`, `…geminiLogs`) is empty, the panel names that agent's usual folder for this project and offers **Use this folder**, which writes the setting in your user settings; nothing is read before you click. Each task shows its total, then its tokens by model (input, output, cache read, cache write), with the estimated cost where the CLI gives one, and says which windows and logs it covers. An empty panel says in one sentence which input is missing. **Total** is the sum of the tasks' totals. The logs are shared by every open project and the CLI matches them by time, not by project, so the **all activity** row is marked *shared* |
| **Decisions** | where the owner's decisions are written: the log `steward.toml` names (`[integrity] decisions`), or the CLI's default `development/DECISIONS.md`. **Open DECISIONS.md** opens it as it is (the first log that exists; a row says when that is not the first one configured, which the CLI's single-path commands use). With steward 0.21 or newer, **Open decisions** lists the questions still open with their options, and **Decisions** every dated decision, newest first; click one to open its log. The extension never writes a decision; you do, in your own words |
| **Milestones and Drift** | each milestone of `development/milestones.toml` with its state **in the CLI's own words** (*on track*, *at risk*, *late*, *due (record its outcome)*, *ready*, *met*, *moved*, *dropped*) and its days left or ago, the latest due date first. Click a row to open the milestones file. With steward 0.21 or newer, the drift follows: **Moved dates** (from the first due date to the current one, and whether a decision records it), **Scope**, **Order** and **Changes without a decision**. Dates change only in the milestones file, with a decision |

### Timeline and the Schedule page

**Timeline** (in *Direction*, steward 0.24 or newer) puts everything the project's records date on one time axis, as
`steward timeline --events --format json` gives it: milestones, their moved dates and outcomes, decisions, releases
(the `v*` tags), papers and their reviews, research records, sprint windows and their tasks.

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/timeline.png" alt="The Timeline panel with two projects open: a note naming steward timeline --events --all-projects, a row for a project the exchange names that is not on disk, then months newest first (January 2100 down to January 2000), three of them open, each event with its project, date, kind and state in the CLI's words" width="88%"></p>

| What you see | In plain words |
|---|---|
| **Months, newest first** | one group per month (UTC, as the CLI writes its times), the latest first; in each, the latest event first. A row shows the date (and the time for a record that dates a moment), the kind and the CLI's state, such as *on track* or *not open* |
| **Click an event** | opens its source file at the line the CLI names (a Markdown file in preview). **Open as Text**, **Copy Path** and **Reveal in Explorer** work as in the other panels. A release's source is its tag, so its row opens a details page |
| **Several projects open** | each project is read with `--all-projects`, and the panel shows **one timeline across them**. An event two open projects both read (one names the other in its exchange) appears once, opening in the project it belongs to. An event of a project that is on disk but not open opens a details page naming its file; a project the exchange names that is not on disk gets a row that says so |
| **Show Schedule** | the chart button in the title bar opens the **Schedule** page: the SVG `steward timeline --events --format svg` draws (deadlines, buffers, moved dates with the old date faint, sprint windows, today), shown **as an image, so nothing in it can run**, and below it the chart's own text alternative: its title, summary and every event, newest first. With several projects open, you pick the project, and its chart includes the projects its exchange names that are on disk |

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/schedule.png" alt="The schedule the CLI draws for the cockpit example: lanes for milestones, sprints, decisions, and papers and reviews on a time axis from 2000 to 2100, with today marked; the Schedule page shows this image and its text alternative" width="92%"></p>

### Path and Review Rounds

In **Publication · Path**, click a stage to see its state, supporting records and next step. Expand the stage to
open the records and check results the CLI lists. The CLI supplies the stage order, from review back to prior
work, and respects the project's hidden-stage setting.

In **Publication · Review Rounds**, the latest received round comes first. Expand it to inspect comments and
changes since submission. Click a comment to see its disposition, reason and response. Expand it to open
the source file. The impact rows show which changes the CLI flags as unexplained.

Use **Build Letter** on a round to run `steward review letter ROUND`. The read-only preview shows the Markdown
source from stdout. If the CLI refuses the build, check the round's missing fields and the Bio-STEWARD log.
Use the panel's refresh button after updating the comments or manuscript.

### Plans

**Direction · Plans** shows roadmaps, release specifications, sprints and milestones, newest first within each
project. It reads state, progress and drift from `steward plans --format json` (CLI 0.24). Use **Refresh Plans**
to read the CLI again.

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/plans.png" alt="The Plans panel with two projects open: the cockpit example's milestones and planned sprint, and the recorded sprint, each with its kind, state, tasks done and drift (order findings, a moved deadline) in the CLI's order, newest first" width="88%"></p>

| What you see | In plain words |
|---|---|
| **A row** | `ID · title`, then the plan's kind (*roadmap*, *release*, *sprint*, *milestone*), its state in the CLI's words, its progress (tasks done, the gate's required rules, items settled, signatures waiting, or a release's tag) and its drift (moved deadlines, scope, order, changes, unplanned or missing sprint tasks, a specification changed since its tag) |
| **Order** | the CLI's: newest first by the plan's date. With several projects open, one block per project |
| **Older CLI** | a row says Plans needs steward 0.24, with **Upgrade CLI** |

Click a plan or choose **Open Plan Source** to open its file at the reported line. **Show Plan Tasks** displays
the task data returned for that plan. For milestones, this is the task totals and open or unknown IDs. **Hand to
Agent** copies the selected plan context and the project-wide brief from `steward next --brief` to the clipboard.

### Research Records and Studies

**Research map · Research Records** lists each project's research records newest first. It reads the date, kind and
check from `steward research list --format json` and marks incomplete checks and invalid files **Needs attention**.

**Research map · Studies** shows the study status and fingerprint verdict from `steward study list --format json`.
Studies are ordered by highest ID because the list has no dates. **Fingerprint: unavailable** means the CLI gave
no verdict for that study.

Click a row to open the record file. The extension uses `steward research map --format json` (CLI 0.26 or newer)
for valid record paths, and the list's own paths for invalid records. A row with no path still shows the CLI verdict.
With several open projects, records stay grouped by project. Use the refresh button in either panel to reread its list
and paths.

### Validation

**Direction · Validation** shows each project's validation records newest first. Each row names the claim,
its outcome and whether the record is current or superseded. A contradictory outcome is marked
**Contradicts claim**. Click a row to open its TOML file, or use **Refresh Validation** to reread
`steward validation list --format json`.

**New validation…** asks where the claim is made, which study it comes from, how it will be checked and who is
recording it. The confirmation shows the exact `steward validation new` command. After confirmation, the CLI
writes a planned record and the extension opens it. Record a later outcome by superseding the earlier record.
### Papers and Talks

The **Publication** group follows one paper or talk at a time: is it ready to submit or present, and where is it?
Overview and Results answer a different question, whether the whole project's work passes its checks, so the two
panels have a group of their own. Both read the CLI (steward 0.25 or newer) and compute nothing.

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/publication.png" alt="The Publication group with both worked examples open: Path's stages from review back to prior work, the toy example's Submission stage open with its records and rules; the toy paper pinned and built, readiness PASS, manifest complete; the GEO paper with no PDF yet and three files its submission manifest names not present; no review round recorded in either; the toy talk exported with its layout check passed; the GEO example with no talk" width="88%"></p>

**Publication · Papers** reads `steward paper status --format json`: every `[paper.NAME]` in `steward.toml`.

| What you see | In plain words |
|---|---|
| **A row** | the paper's name and venue, then *PDF built* or *no PDF built yet*, its **readiness** (the worst status of the paper area's results) and its **submission manifest** (*complete*, or how many files it names are not there yet) |
| **Expanded** | **Build** (the built PDF's path), **Readiness** (each paper-area result with its status and reason), **Submission manifest** (each missing file), **Spec** and **Venue** (each opens its file) |
| **Open PDF** | the PDF button on a built paper, or a click on its Build row: the built PDF opens in Bio-STEWARD's own **PDF viewer** ([below](#the-pdf-viewer)), with no other extension needed. The extension never writes to it |
| **Pin / Unpin** | a pinned paper comes first. Pinned papers keep the CLI's order between them, as do the others: newest first, by when the spec last changed. Pins are kept on this machine only, in VS Code's own storage; nothing is written to the repository and nothing is synchronised |
| **Click** | opens the paper's spec. **Show Details** opens a page with its state in words; **Hand to Agent** copies that state and `steward next --brief` |

**Publication · Talks** reads `steward talk status --format json`: every `[talk.NAME]` in `steward.toml`, newest
first by when its plan last changed.

| What you see | In plain words |
|---|---|
| **A row** | the talk's engine (Beamer, Quarto, PPTX, Keynote), its plan (purpose, audience, length, stage), whether it is exported, and the worst status of its layout checks (rule R-28) |
| **Expanded** | **Plan** (opens the plan file), **Export** (the exported deck's path) and **Layout checks** (each with its status and reason) |
| **Open Export** | an exported PDF opens in the PDF viewer as Open PDF does; an export that is not a PDF, such as a `.pptx`, is revealed in the Explorer |
| **Click** | opens the talk's plan; **Show Details** and **Hand to Agent** work as in Papers |

Use **Refresh Papers** after you build a paper and **Refresh Talks** after you export a talk. With several projects
open, each project has its own block.

#### The PDF viewer

Open PDF and Open Export show a PDF inside VS Code with no PDF extension installed: read-only, offline and light.

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/pdf-viewer.png" alt="The PDF viewer tab: the toolbar with Page n of N, Fit width (pressed), Fit page, minus, the zoom and plus; page 1 drawn at fit width, page 2 drawn as it comes into view; pages far from the view are empty boxes" width="80%"></p>

| | |
|---|---|
| 📄 **One tab per file** | opening the same file again brings its tab forward and shows the file as it is now, so a rebuilt paper shows its new pages |
| 🔎 **Toolbar** | *Page n of N*, then **Fit width** (the default), **Fit page**, **−** and **+** (also the `-` and `+` keys), from 25 % to 400 % |
| 🪶 **Light** | pages are drawn as you scroll to them and released when they leave the view; a hidden tab keeps no pages; closing the tab frees everything. The viewer's code loads only when you first open a PDF, and pdf.js's worker (about 1.3 MB) goes to a viewer page once, when the page starts: opening the same file again sends its bytes alone |
| 🔒 **Safe** | the extension reads the file and hands the page its bytes (the page has no file access); a strict Content Security Policy lets the page load only its own scripts from the extension and nothing from the network; pdf.js runs with eval, scripting and forms off, and the page draws pixels only, with no links |
| ⚙️ **Your own viewer** | set `bioSteward.pdf.viewer` to `vscode` to hand PDFs to VS Code, which shows them with the PDF viewer extension you installed (as in 0.5.0) |

The viewer is pdf.js (Mozilla, `pdfjs-dist`, Apache-2.0): its core library
and worker only, at the version pinned in the extension's `package-lock.json` and named in its
`THIRD_PARTY_NOTICES.md`. It has no search and no text selection yet.

### Research map and Charts

The **Research map** group answers how the research connects: which questions, records, studies and results lead to
a paper or talk, which figures the project can draw, and which records need attention.

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/research-map.png" alt="The Research map group: Research map with the GEO example's question, three research records, two studies, three results and the paper grouped by kind, Open Research Map on top; Charts with the research map and schedule available and three charts with the CLI's reason (no agent logs, no runs yet); Research Records newest first, one INCOMPLETE and one invalid file marked Needs attention; Studies with Fingerprint FAIL and PASS" width="88%"></p>

In **Research map · Research map**, choose **Open Research Map** to see the SVG from
`steward research map --format svg`. The tree uses `steward research map --format json` to group records by kind,
newest first within each group. Marks such as **Dead end** and **Contradicts** appear in words. Select a record to
open its source file. Markdown opens in preview. **Refresh** rereads the records and redraws the map.

In **Research map · Charts**, the rows follow the newest-first order of `steward charts --format json`. Select an
available chart to run the CLI command listed for it and display the resulting SVG. Unavailable rows show the
CLI's reason. **Refresh** rereads the index. Select a chart again to redraw it.

Both panels use steward 0.26 or newer and group records and charts by project when several projects are open. The
SVG pages display data URI images in script-free webviews. This is the map **Open Research Map** shows for the GEO
example:

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/research-map-image.png" alt="The research map of the GEO example as the CLI draws it: a question, a study, three results and a paper in columns by kind, with the references between them" width="92%"></p>
 See the [research map guide](research-map.md) and
[chart index guide](charts.md) for their CLI forms.

### Handoffs, Sprint History and Token Trends

Three panels of the **Agents** group show the agent workspace's history. Each reads one CLI document and shows it as
it is: every count, state and reason is the CLI's (steward 0.27 or newer).

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/agents.png" alt="The Agents group's history panels on CLI 0.27: Handoffs newest first, the current handoff expanded with its next steps, open decisions and the task record added since the one before; Sprint History with the recorded sprint's twelve tasks, their states, the agent, the outcome and two hours nine minutes; Token Trends by sprint with the total, the sprint's counts, reasoning unavailable with the CLI's reason, and five tasks without usage" width="88%"></p>

| Panel | What a row shows | Click |
|---|---|---|
| **Handoffs** | each handoff `steward session history` found in the git history of the handoff file, newest first: its date and first state line; expand for **Next steps**, **Open decisions**, **Open items** and **Since then** (the commits, task records and decision records added since the handoff before, as the CLI counted them) | the newest opens the handoff file (Markdown in preview); an older one opens its details page with every parsed section and the `git show COMMIT:PATH` line that prints it as committed, for you to run in a terminal; a record under **Since then** opens its file |
| **Sprint History** | each sprint `steward sprint list` found, newest first by window start: its task count and states, then **Agents** (tasks each ran), **Outcome** (merged, accepted, reworked) and **Ran** (first to last ledger entry, and the time between) | the sprint's report (Markdown in preview) when one was written, otherwise its sprint file |
| **Token Trends** | `steward tokens trend`, by sprint, agent or day (**Group By** in the title bar; sprint by default): the **Total**, then each group newest first with tokens, input, output, cache read, cache write and reasoning; a count the logs do not record says **unavailable** with the CLI's reason, never zero; **Tasks without usage** | **Open Token Trend Chart** shows the chart `--format svg` draws, as an image in a page that runs no script |

The running sprint stays in **Work · Sprint**, where you follow, order and hold its tasks; **Sprint History** is the
record and offers no sprint action. **Token Trends** reads the agent logs `steward.toml` names in `[tokens]`; the
Tokens panel's log settings are for `steward tokens report` and are not passed to the trend. Without a log named
there, the panel shows the CLI's reason. Each panel has **Refresh** and a **?** help in its title bar, and groups its
rows by project when several projects are open. This is the chart for the same workspace:

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/token-trend.png" alt="The token trend chart the CLI draws by sprint: one column for the recorded sprint, split into input and output tokens, with a legend and a value grid" width="80%"></p>

See the [single-project guide](single-project.md) (handoffs), the [sprint guide](sprint.md) and the
[tokens guide](tokens.md) for the CLI forms.

## 5. Working with agents

| You want | Use |
|---|---|
| your agent to see what failed | **Copy Summary for Agent**: the CLI's `steward check --summary` text with its re-check command. Use **Hand to Agent** on a result for `steward check --rule … --summary`, on a task for `steward task brief --for codex` or on a milestone for `steward next --brief`. Each copy is capped at 16 KiB and reports its size |
| a new agent session to pick up where the last one stopped | **Copy as Agent Brief** (Today): the Where am I? page, with the handoff's first 40 lines |
| to know what a task cost | run it as a sprint task (its window is recorded) or open a task window by hand, and choose **Use this folder** for your agent once (Tokens) |
| you and your agents to read one verdict | `bioSteward.report.location = auto` (the default) writes `.steward/report.json` when git ignores it, as `steward init` sets up |
| the next sprint task started | the Sprint view's **Copy Order Command** puts `steward sprint go ID TASK` on the clipboard; you run it |

Nothing the extension copies is typed into a terminal for you.

## Where the report goes

| `bioSteward.report.location` | File |
|---|---|
| `auto` (default) | `.steward/report.json` when git ignores it; otherwise the extension's own storage |
| `repository` | `.steward/report.json` |
| `extension` | the extension's storage only; nothing is written to the repository |

`auto` asks git one read-only question, `git check-ignore`, with the repository's fsmonitor and hooks forced off and
only `PATH`, `HOME` and `GIT_CONFIG_NOSYSTEM=1` in its environment. It is the only git command the extension runs.

Each check writes its report to a new file of its own; only a check that ends with a verdict (exit 0 – 3) and a
valid report replaces the saved one, in one step. A cancelled or failed check leaves the saved report as it was.

## Safety and its limits

| The extension | How |
|---|---|
| runs only listed commands | typed builders, no shell, `--repo` set, a timeout, one run at a time, the whole process tree stopped on cancel |
| shows nothing it cannot read | a report that fails the schema, or is too large, shows as *unreadable*, never as a partial dashboard |
| keeps paths inside the project | a path in a report that leaves the project (or a link that does) is not opened |
| renders report text as text | reasons and messages are never rendered as HTML or markdown links |
| runs git once, confined | only `git check-ignore`; a repository's own filter, fsmonitor and hook programs never run (tested). The Sprint view runs no git |
| keeps webview links few | Explain, Init Preview and Skills Preview each enable one command link. Two of them, **Review command and confirm…** in the previews, lead to a write: a documented exception that only opens a confirmation showing the exact command. The Approvals panel enables two: **View exactly what you are approving** and **✍ Sign**. Every webview has no scripts |
| never signs | no command signs, approves, unseals, spends or publishes by itself. **✍ Sign** opens a modal dialog first; only after you accept does a terminal run `steward authorize sign-pending --repo ROOT`, which asks again, and your key completes it |

The extension cannot stop an agent that has a shell from running the CLI, or anything else, itself. A signing key
is protected by the key's own confirmation (a passphrase, an SSH agent that asks, a hardware touch) and by the
[constitution](https://github.com/MuizZer07/Bio-STEWARD/blob/main/CONSTITUTION.md), not by the extension.

## Troubleshooting

| The view says | Do |
|---|---|
| No steward CLI was found | install `bio-steward`, or set `bioSteward.cliPath` in your user settings; **Re-detect CLI** |
| The CLI found is older than this extension supports | upgrade `bio-steward` to 0.20.6 or newer |
| This workspace is not trusted | **Manage Workspace Trust**; in Restricted Mode nothing runs |
| This folder has no steward.toml | **Initialize** opens the setup walkthrough |
| The output of the last run was unreadable | **Show Log** for the CLI's error output; run the check in a terminal to compare |
| The CLI found no steward.toml it accepts here | fix `steward.toml`; `steward check` in a terminal names the problem |

The **Bio-STEWARD** output channel (**Show Log**) holds the CLI found, the check commands the extension ran with
their exit codes, and the CLI's error output.

## More

- The extension's [README](https://github.com/MuizZer07/Bio-STEWARD/blob/main/editors/vscode/README.md): every
  command and setting.
- Its [changelog](https://github.com/MuizZer07/Bio-STEWARD/blob/main/editors/vscode/CHANGELOG.md).
- Cite Bio-STEWARD: [doi:10.5281/zenodo.24548977](https://doi.org/10.5281/zenodo.24548977).
