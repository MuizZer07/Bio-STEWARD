<p align="center"><img src="icon.png" alt="Bio-STEWARD" width="96"></p>

# Bio-STEWARD for VS Code

**Bio-STEWARD** (Scientific Toolkit for Engineering, Workflow Assurance, Reproducibility, and Development) checks a
computational-biology repository against its declared rules. This extension shows what `steward check` says about
your repository (the gate verdict, every result, the files they name and the rule behind each one) inside VS Code,
and, in its **cockpit** panels, what waits for you: signatures, open tasks, token costs, decisions and deadlines.

> **0.7.0 development build, tested with CLI 0.27.0.** Not on the Marketplace: install the `.vsix` with **Extensions:
> Install from VSIX…**. It is sideloaded in the adopting projects until the Marketplace step after v1.0.

| | |
|---|---|
| 🧠 **No AI inside** | no model calls, no tokens; it works with any agent, or none |
| 📡 **No network, no telemetry** | the extension makes no network requests; reports stay on your machine |
| 🛡️ **The CLI decides** | every status, count and gate is read off the report; the extension computes no verdict |
| 🔒 **Restricted Mode runs nothing** | in an untrusted workspace no CLI command runs at all |
| ✍️ **It never signs for you** | no command signs, approves, publishes or spends by itself. The Approvals panel's **✍ Sign** asks you in a modal dialog first, then runs the CLI's own interactive signing in a terminal, where the CLI asks again and your key completes it |

![The Overview and the status bar for the GEO example with a seeded fault: gate default NOT ELIGIBLE, 2 blocking results](media/readme/overview.png)

## How it works

![VS Code runs your steward CLI through an allow-listed runner; the report is validated against the bundled schema and shown; nothing goes to the network](media/readme/how-it-works.png)

| Needs | |
|---|---|
| The CLI | the `bio-steward` package, **0.20.6 or newer** (tested with 0.27.0). The extension uses the `steward` program you installed; **Upgrade CLI** runs `steward upgrade --to VERSION` in a visible terminal only after you confirm the exact command |
| VS Code | 1.100 or newer: desktop, Remote-SSH, WSL and dev containers (the CLI runs where the files are). Not vscode.dev or github.dev. On Windows, use WSL |
| A project | a folder with a `steward.toml`; without one, the **Set up a Bio-STEWARD project** walkthrough runs `steward init` with a preview first |

Install the CLI (until it is on PyPI, from the release tag):

```bash
uv tool install "git+https://github.com/MuizZer07/Bio-STEWARD.git@v0.27.0"   # or pipx install "git+…@v0.27.0"
steward --version                                                          # steward 0.27.0
```

The extension looks for `steward` on `PATH`, then in the pipx and uv tool folders, or uses `bioSteward.cliPath` from
your **user** settings. A workspace cannot set that path, and a repository's own `.venv` is never picked.

## What you see

| Where | What |
|---|---|
| ⛉ **Status bar** | the gate you chose (`bioSteward.gate`): ELIGIBLE or NOT ELIGIBLE, the blocking count, and the report's freshness. Click for the Overview |
| **Overview** | the CLI; the report; every gate with its blocking and waived lists; the five counts; the worst status; the coverage statement |
| **Results** | every result, grouped by status, gate or file (**Group Results By…**), with its details and the gates it blocks |
| **Problems** | FAIL as errors, INCOMPLETE as warnings, UNKNOWN as information, at the file and line the CLI reports |
| **Explain Rule…** | the CLI's `steward explain R-xx` text, shown as it prints it |
| **Agent Skills** | the skill folders on disk, R-60's drift codes, and **Install Agent Skills…** with the CLI's dry-run plan first |
| **Sprint** | a running sprint's tasks, states, times against their limits, done-commands with exit codes, and the commit the ledger records when a task ends, read only from the sprint file and its ledger (no git). Commits and changed files *during* a task are not shown yet; they come later from the CLI |
| **Today**, **Approvals**, **Tasks**, **Tokens**, **Milestones and Drift**, **Decisions** | the cockpit: see [below](#the-cockpit) |

![The Results view grouped by status for the toy benchmark with seeded faults: FAIL, INCOMPLETE, UNKNOWN, PASS and NOT APPLICABLE groups](media/readme/results.png)

Statuses are always a word with a glyph (✓ PASS · ✗ FAIL · ◐ INCOMPLETE · ? UNKNOWN · – NOT APPLICABLE), never colour
alone, and each tree row's accessible label carries the words.

### The status bar, state by state

![Eight status-bar states: eligible and fresh; not eligible with 2 blocking, fresh, stale and unknown; no report; CLI not found; Restricted Mode](media/readme/status-bar.png)

**A scoped run never changes a gate badge.** **Run Check for Area…** and **Run Check for Rule…** produce a *partial
run*: its gates read NOT EVALUATED BY THIS RUN, and the status bar keeps the last full verdict, marked *stale*.

### Is the report still fresh?

![Freshness: fresh after a run; stale once a project file, the CLI or a newer scoped run changes things; unknown when the extension cannot tell](media/readme/freshness.png)

The word **current** is never used: this version of the extension cannot show that a report still matches the files.

## The cockpit

The panels are grouped by the job they help with: **Now**, **Quality**, **Work**, **Direction**, **Publication**,
**Research map** and **Agents**. With
several projects open, each panel has one block per project, the most urgent first, except **Timeline**, which shows
one timeline across them. Every panel has a **refresh**
button in its title bar (it runs that panel's CLI commands again at once, with a progress bar), and every list shows
the **newest entry first** (latest change, then the highest ID; milestones by the latest due date, while the
countdown names the nearest). Each panel's first row names its source.

![The panels grouped as Now, Quality, Work, Direction, Publication, Research map and Agents, each with the sentence its empty state and ? help open with](media/readme/panels.png)

**Release Readiness** (Quality, CLI 0.27 or newer) shows what is left before the next release: the target tag, the
CLI's advisory state and each checklist item in the CLI's order with its state and fix. **Open Fix File** opens a file
fix; **Copy Fix Command** shows the exact command in a confirmation, then copies it. The panel runs no fix, never tags,
and never offers `steward release publish`.

![The Release Readiness panel for a project whose CHANGELOG is one version behind: the target tag, not ready, and each checklist item with its state, CHANGELOG.md as the fix of the one that fails](media/readme/release-readiness.png)

**Agents** (CLI 0.27 or newer for its history panels) shows how your agents work: **Handoffs** lists every committed
session handoff, newest first, with its next steps, open decisions and what was added since the one before; **Sprint
History** shows each sprint's task states, agents, outcome and time, opening its report or sprint file; **Token
Trends** groups token use by sprint, agent or day, names every count the logs do not record, and shows the chart the
CLI draws as an image.

![The Agents group's history panels: Handoffs newest first with the current handoff's next steps and what was added since, Sprint History with the recorded sprint's states, agent, outcome and time, and Token Trends by sprint with the unavailable counts named](media/readme/agents.png)

A Markdown file opens in **preview** from every panel, Plans and **Where am I?** included; **Open as Text** on the row
gives the source.

**Publication** (CLI 0.25 or newer) follows the work on its way to publication: **Path** lists each stage from review
back to prior work with the CLI's state and next step; **Papers** shows each paper's build, readiness and submission
manifest, with **Open PDF** and **Pin**; **Review Rounds** shows each round's comments, dispositions and responses and
what changed since submission, with **Build Letter**; **Talks** shows each talk's plan, export and layout checks.
**Validation** (Direction) lists how claims held up, newest first, and starts a record with **New validation…**.

![The Publication group with both worked examples open: Path's stages with the toy example's Submission stage open, the toy paper pinned and built, the GEO paper with three submission files not present, no review rounds yet, and the toy talk exported with its layout check passed](media/readme/publication.png)

**Open PDF** and **Open Export** (a PDF) show the file in Bio-STEWARD's own **PDF viewer**, so no other extension is
needed: read-only and offline, one tab per file, *Page n of N*, **Fit width**, **Fit page**, **−** and **+**. Pages
are drawn as you scroll to them and released when they leave the view. The viewer is pdf.js (Apache-2.0), loaded
only when you first open a PDF; the extension reads the file and hands the page its bytes, and the page loads
nothing from the network and runs no script, form or link from the PDF. Set `bioSteward.pdf.viewer` to `vscode` to
use the PDF viewer extension you installed instead. A `.pptx` export is revealed in the Explorer, since VS Code
cannot show it.

![The PDF viewer tab: the toolbar with Page n of N, Fit width, Fit page, minus and plus, and the pages drawn as they come into view](media/readme/pdf-viewer.png)

**Research map** (CLI 0.26 or newer) shows how the research connects: **Research map** lists the map's nodes by kind
(questions, research records, studies, results, papers and the rest), newest first, with dead ends and contradictions
marked in words, and **Open Research Map** shows the map the CLI draws, as an image; **Charts** lists every chart the
CLI can draw and shows one as an image, or says why it is not available yet; **Research Records** and **Studies**
list each record newest first with what needs attention, and each study with its fingerprint verdict. Every row
opens its file.

![The Research map group: the map's nodes grouped by kind with Open Research Map on top, Charts with the reason for each chart not yet available, Research Records newest first with Needs attention marks, and Studies with their fingerprint verdicts](media/readme/research-map.png)

![The research map of the GEO example as the CLI draws it: a question, a study, three results and a paper in columns by kind, with the references between them](media/readme/research-map-image.png)

**Timeline** (Direction, CLI 0.24 or newer) puts every dated record on one axis, newest first and grouped by month;
each event opens its source at its line. **Show Schedule** shows the chart the CLI draws, as an image, with its text
alternative.

![The Timeline panel with two projects open: one timeline across them, months newest first, each event with its project, date, kind and state](media/readme/timeline.png)

**Plans** (Direction, CLI 0.24 or newer) lists each roadmap row, release specification, sprint and milestone with
its state, progress and drift, in the CLI's order; a row opens its file at its line.

![The Plans panel with two projects open: each plan with its kind, state, progress and drift in the CLI's order, newest first](media/readme/plans.png)

With CLI 0.21 or newer each panel shows its **full form**, read from the versioned documents the CLI publishes
(`steward interface` lists them). With an older CLI each panel reads what that CLI offers, and a row says what needs
a newer one.

| Group | Panel | Answers | Reads |
|---|---|---|---|
| Now | **Today** | what waits, and for whom? **Notifications** at the top (unread first, read ones dimmed), then Resume, **Since then** (commits, decisions, exchange items, sprint events and releases since the last handoff, newest first; CLI 0.24), the next milestone and what blocks it, what waits on you and on your agents (each with its next step), what needs tidying | `steward notifications --format json`, `steward next --format json` (older CLI: `steward audit progress --json`, `steward timeline --json`, the session handoff) |
| Now | **Where am I?** | the same as one page, shown once when you reopen a project after 3 days; **Copy as Agent Brief** | the same |
| Now | **Approvals** | what waits for your signature: one card per payload, with scope, budget, object and who asked, **View exactly what you are approving** and **✍ Sign** | `steward authorize pending --all-projects` (text and `--format json`) and `.steward/pending/<nonce>.txt` |
| Quality | **Release Readiness** | what is left before the next release: the target tag, the advisory state, and each checklist item with its state and fix; **Open Fix File**, **Copy Fix Command** after a confirmation | `steward release readiness --format json` (CLI 0.27) |
| Work | **Tasks** | every task with its status in the CLI's words, its owner, implementer and window, and a stale mark with the CLI's reason (CLI 0.24), open first, then Closed and Archived, the latest change first; **Hand to Agent** copies its brief | `steward task board --format json` (older CLI: the task files' `Status:` lines, as written) |
| Work | **Tokens** | each task's total, its tokens by model (input, output, cache read, cache write) and the estimated cost where the CLI gives one; windows from the sprint and run records; **Use this folder** where a log setting is empty | `steward tokens report --format json` over the agent logs you select |
| Direction | **Plans** | plan state, progress and drift, newest first, with source, tasks and a brief for your agent | `steward plans --format json` (CLI 0.24) |
| Direction | **Milestones and Drift** | each milestone's state in the CLI's words, the latest due first, then moved dates, scope, order and changes without a decision | `steward timeline --format json` |
| Direction | **Decisions** | **Open DECISIONS.md**, the open questions with their options, and every decision, newest first | `steward decisions --format json` and the log `steward.toml` names |
| Direction | **Timeline** | every dated record on one axis, newest first by month, each opening its source; one timeline across open projects; **Show Schedule** | `steward timeline --events --format json` (`--all-projects` with several projects; the Schedule: `--format svg`; CLI 0.24) |
| Direction | **Validation** | claim outcomes newest first, with contradictions marked and a file behind each row. **New validation…** creates a planned record after confirmation | `steward validation list --format json` (CLI 0.25) |
| Publication | **Path** | publication stages with their state, supporting records and next step | `steward path --format json` (CLI 0.25) |
| Publication | **Papers** | each paper's venue, build state, readiness and submission manifest; pinned papers first, then newest first; **Open PDF** and **Pin** | `steward paper status --format json` (CLI 0.25) |
| Publication | **Review Rounds** | reviewer comments, dispositions and responses, changes since submission, and **Build Letter** | `steward review status`, `steward review impact` and `steward review letter` (CLI 0.25) |
| Publication | **Talks** | each talk's plan, export and layout checks, newest first; **Open Export** | `steward talk status --format json` (CLI 0.25) |
| Research map | **Research map** | the map's nodes by kind, newest first, with their state and marks (Dead end, Contradicts, Superseded, Stale); each opens its file; **Open Research Map** shows the CLI's SVG as an image | `steward research map --format json` and `--format svg` (CLI 0.26) |
| Research map | **Charts** | every chart the CLI can draw, in its order; an available one opens as an image, an unavailable one shows the CLI's reason | `steward charts --format json`, then the chart's own `steward` command (CLI 0.26) |
| Research map | **Research Records** | research records newest first with their kind and check; **Needs attention** on an INCOMPLETE, FAIL or UNKNOWN check and on an invalid file | `steward research list --format json`, paths from `steward research map --format json` (CLI 0.26) |
| Research map | **Studies** | each study, highest ID first, with its status and fingerprint verdict | `steward study list --format json`, paths from `steward research map --format json` (CLI 0.26) |
| Agents | **Handoffs** | every committed handoff newest first, with next steps, open decisions, open items and what was added since the one before; the newest opens the file, an older one its details page | `steward session history --format json` (CLI 0.27) |
| Agents | **Sprint History** | each sprint newest first: task states, agents, merged, accepted and reworked, and time; opens its report or sprint file | `steward sprint list --format json` (CLI 0.27) |
| Agents | **Token Trends** | tokens by sprint, agent or day (**Group By**), newest first, unavailable counts named; **Open Token Trend Chart** | `steward tokens trend --format json` and `--format svg` (CLI 0.27) |

Overview and Results (Quality), Sprint (Work) and Agent Skills (Agents) are described [above](#what-you-see). Every
row opens something: Markdown in preview, other files in the editor, and a record that is not a file a read-only
details page (what it is, where it comes from, what it means, the next step).

The status bar carries a **bell** with the unread count. Opening it, or the Notifications list in Today, marks what it
showed as read; **Mark Read**, **Mark Unread** and **Mark All Read** do it by hand. Read state is kept on this machine
only, by each notification's ID and content hash, so an item is news again only when the CLI reports a change to it.
Toasts appear only for the three urgent kinds (a gate turned not eligible, an approval waiting, a task failed).

![The Today panel and the status-bar bell on CLI 0.24: Notifications at the top, then steward next's Resume, next milestone, what waits on you and what needs tidying](media/readme/today.png)

### Approvals and ✍ Sign

![The Approvals panel: one card per payload line of steward authorize pending, with View exactly what you are approving and Sign on the waiting card of this project; a peer's card has no buttons](media/readme/approvals.png)

**✍ Sign** never signs. In plain words:

1. Bio-STEWARD reads the payload file, the queue and the file again. It goes on only if the link is a card of the
   page now shown, the file still has the SHA-256 the card shows, and the queue holds exactly one line for it, in
   this project, that is the line the CLI prints for those bytes. Otherwise the card is **display only**: it says
   why and offers no ✍ Sign (a summary over several lines, a peer with the same nonce prefix, a changed file).
2. A **modal dialog** shows the action, summary, expiry and payload SHA-256, all from that one read of the file, and
   the exact command. It says plainly that **the CLI's own prompt in the terminal is the review of record**. Only a
   person can answer it (**Sign in a Terminal** or **Cancel**).
3. For `unseal`, `freeze.confirmatory`, `policy.change`, `waive`, `pin.retire` and `amend` you also **type the
   action's name**. Any other text stops here.
4. A new terminal runs the CLI's own signing command, with an environment Bio-STEWARD gives in full: yours, as VS
   Code started, without a workspace's `terminal.integrated.env.*` settings or any extension's additions. With CLI
   0.24 or newer it is the command the CLI gives in `authorize pending --format json`, checked word for word:
   `steward authorize sign NONCE --expect-sha256 HASH --repo ROOT`, so **the CLI refuses to sign if the payload's
   bytes are not the ones the card showed**. With an older CLI it is `steward authorize sign-pending --repo ROOT`,
   which prints the exact bytes of each waiting payload of the project and asks *Sign …? [y/N]* before each
   signature. Read them there.
5. **Your key's own prompt** (a passphrase, an agent confirmation or a hardware touch) completes it. When the
   terminal closes, the card turns ✓ Signed if the CLI says so.

Which program signs is the CLI's business. CLI 0.20.7 signs with the pinned `ssh-keygen` (`gpg.format=ssh`, no
`gpg.ssh.defaultKeyCommand`) whatever the repository's git configuration says (STW-057). With 0.20.6, `git tag -s`
takes its signing program and key from your git configuration, the repository's own `.git/config` included, so a
repository can choose them; use 0.20.7 or later for signing.

![Sign step by step, the modal dialog as the extension words it, and the box that asks for a high-stakes action's name](media/readme/sign-flow.png)

### Tasks, Tokens, Milestones and Drift, Decisions

![The Tasks, Tokens, Decisions, and Milestones and Drift panels in their full forms on CLI 0.24: the task board, tokens per task and model with the estimated cost, open questions and decisions newest first, and the drift groups](media/readme/cockpit.png)

### With a newer CLI

This version is tested with CLI 0.27.0 and works from 0.20.6 on. It reads the interface a CLI publishes
(`steward interface`) to choose each panel's form, and names a CLI newer than the tested one in the log ("CLI newer
than tested"). When a newer release notice is on this machine, the bell and Overview offer **Upgrade CLI**.
Explain, Agent Skills, Initialize Project and freshness work the same way on every version. Their richer forms (structured explanations, a skills inventory, an init file list, *current* by digest), which CLI 0.22.0 can
give, come in a later release of the extension.

## Commands

| Command | What it runs |
|---|---|
| **Run Check** (▷) | `steward check --format json --output FILE` |
| **Run Check for Area…** / **for Rule…** | `steward check AREA …` / `steward check --rule R-xx …` (a partial run) |
| **Copy Summary for Agent** | puts `steward check --summary` on the clipboard, unchanged, with the re-check command and its size in bytes |
| **Explain Rule…** | `steward explain R-xx` |
| **Show Milestones** | `steward timeline --json`; the next one is the status-bar countdown `⌚ preprint · 12.3 days left` |
| **Resume: Show the Last Session Handoff** | opens the `[session] handoff` file read-only, its text unchanged |
| **Initialize Project…** | `steward init … --dry-run` first; runs `steward init …` after you confirm the exact command |
| **Install Agent Skills…** | `steward init --skills … --dry-run` first; runs it after you confirm |
| **Copy Order Command** (Sprint view) | puts `steward sprint go ID TASK` on the clipboard; it never starts a task |
| **Refresh Today** / **Where am I?** | `steward notifications --format json` and `steward next --format json` (older CLI: `steward audit progress --json`, `steward timeline --json`, the handoff) |
| **Copy as Agent Brief** | puts the Where am I? page on the clipboard (the handoff cut to 40 lines) |
| **Refresh Tasks** | `steward task board --format json` (older CLI: reads the task files; runs nothing) |
| **Refresh Tokens** | `steward tokens report --format json --claude …` with the logs you selected |
| **Use this folder** (Tokens) | writes one empty log setting in your user settings to the folder the panel names for that agent and project; nothing is read before the click |
| **Hand to Agent** | copies `steward check --rule … --summary` (a result), `steward task brief … --for codex` (a task) or `steward next --brief` (a milestone; a plan, with the plan's own context), at most 16 KiB, and says its size |
| **Start Task Window…** / **Done Task Window…** | `steward task start ID` / `steward task done ID`, after you confirm the exact command |
| **Refresh Approvals** | `steward authorize pending --all-projects` |
| **View Exactly What You Are Approving** (card) | opens `.steward/pending/<nonce>.txt` read-only, unchanged |
| **✍ Sign…** (card) | a modal dialog, then `steward authorize sign NONCE --expect-sha256 HASH --repo ROOT` (older CLI: `steward authorize sign-pending --repo ROOT`) in a new terminal (see above) |
| **Open DECISIONS.md** | opens the decisions log in the editor; runs nothing |
| **Refresh Decisions** | `steward decisions --format json` |
| **Refresh Drift** | `steward timeline --format json` (older CLI: `--json`) |
| **Refresh Plans** | `steward plans --format json` |
| **Open Plan Source** / **Show Plan Tasks** | opens the plan's file at its line / its tasks as a details page; runs nothing |
| **Refresh Timeline** | `steward timeline --events --format json` (with several projects open: `--all-projects` in each) |
| **Show Schedule** | `steward timeline --events --format svg`, shown as an image with its text alternative |
| ⟳ in any panel's title bar | runs that panel's CLI commands again at once, past the debounce, with a progress bar in the panel |
| **Notifications** (status-bar bell) | opens the feed of `steward notifications --format json` and marks every item it showed as read; read items stay dimmed under unread ones, newest first, keyed locally by ID and content hash |
| **Mark Read** / **Mark Unread** / **Mark All Read** | updates local per-machine read state for one notification or all shown notifications |
| **Upgrade CLI…** | runs `steward upgrade --check --format json` (local only), shows the exact command in a modal, runs `steward upgrade --to VERSION` in a visible terminal, then re-detects the CLI and runs its contract check |

Every command in the background runs through an allow-list of typed builders, without a shell, with `--repo` set to
the project, a timeout and a single run at a time. Three kinds of command write, each only after you confirm:

| Writes | How |
|---|---|
| **Initialize Project…**, **Install Agent Skills…** (project files) | allow-listed; the CLI's dry run and the exact command line first, then a modal |
| **Start / Done Task Window…** (a line in `.steward/task-tokens.jsonl`) | allow-listed; a modal with the exact command line |
| **✍ Sign** (a signed git tag) | **not** on the allow-list and never run in the background: a modal (and the typed name for high-stakes actions), then the CLI's own interactive signing in a visible terminal, where the CLI asks again and your key completes it |

With `bioSteward.check.onSave` on, saving a file runs **Run Check** for its project 2 s after the last save. Saves
during a run ask for one more run after it, never a second run at once; a save under `.steward/` or `.git/` never
runs a check; in Restricted Mode nothing runs.

Each check writes its report to a new file of its own. Only a check that exits 0 – 3 with a valid report replaces the
saved report, in one step (a rename), and only a newer check's report is ever shown over an older one. A cancelled
or failed check leaves the saved report as it was.

## Where the report goes

| `bioSteward.report.location` | Report file |
|---|---|
| `auto` (default) | `.steward/report.json` when git ignores it (as `steward init` sets up), so you and your agents read one report; otherwise the extension's own storage |
| `repository` | always `.steward/report.json` |
| `extension` | always the extension's storage; nothing is written to the repository |

`auto` asks git one read-only question (`git check-ignore`) with the repository's fsmonitor and hooks forced off. It
is the only git command the extension runs (see [Security](#security)). A scoped run's report always goes to the
extension's storage, never to the shared file.

## Settings

| Setting | Default | Set by | Purpose |
|---|---|---|---|
| `bioSteward.cliPath` | "" | you only | the `steward` program to use |
| `bioSteward.gate` | `default` | any level | the gate the status bar shows |
| `bioSteward.check.onSave` | `false` | any level | run the check 2 s after a save, one run at a time per project; never for `.steward/` or `.git/` |
| `bioSteward.report.location` | `auto` | any level | `auto`, `repository` or `extension` |
| `bioSteward.diagnostics.unknownSeverity` | `information` | any level | Problems severity for UNKNOWN |
| `bioSteward.timeoutSeconds` | `120` | you only | stop a CLI run after this long |
| `bioSteward.registry` | `respect` | you only | `disable` runs the CLI with `STEWARD_NO_REGISTRY=1` |
| `bioSteward.whereAmI.showOnReopen` | `true` | any level | show Where am I? once when a project is reopened |
| `bioSteward.whereAmI.reopenAfterDays` | `3` | any level | how many days away count as "reopened" |
| `bioSteward.tokens.claudeLogs` / `codexLogs` / `geminiLogs` | none | you only | the agents' log files or folders `steward tokens report` reads. Each file must still be inside the file or folder you named, reached without a link, when the CLI starts. The panel shows the CLI's counts, model names and the relative paths of files the agents read; when a log path cannot be used, the setup row names it |
| `bioSteward.notifications.toasts` | `true` | you only | show VS Code notification toasts for the three urgent notification kinds (gate turned not eligible, approval waiting, task failed); turn off to keep notifications only in the bell and Today |
| `bioSteward.pdf.viewer` | `builtin` | any level | where **Open PDF** and **Open Export** show a PDF: `builtin` (Bio-STEWARD's read-only viewer) or `vscode` (the PDF viewer extension you installed) |

In an untrusted workspace VS Code ignores the workspace's values of the "any level" settings.

## Security

| Concern | What the extension does |
|---|---|
| Untrusted workspaces | Restricted Mode: no CLI command and no git command runs, and no sprint, task, decisions or payload file is read |
| Running programs | only the `steward` you installed and `git` from `PATH`, never one inside a workspace folder; no shell; every argument from a typed builder on an allow-list. The two commands outside the allow-list are the signing line below (`authorize sign-pending`) and **Upgrade CLI** (`upgrade --to VERSION`), and each runs only in a visible terminal after a modal dialog, with an environment the extension sets in full (`strictEnv`) |
| git | one command only, `git check-ignore -q -- .steward/report.json`, with fsmonitor, hooks and the untracked cache forced off and a cleaned environment: `PATH`, `HOME` and `GIT_CONFIG_NOSYSTEM=1`, every other variable (all `GIT_*` among them) dropped. A test shows that a repository's own `filter.*.clean` and `filter.*.process` programs never run during it. The Sprint view runs no git at all, because `git status` can start such a filter program |
| Reading project files | sprint files and ledgers are opened without following links and without blocking, read up to a size limit, and must be valid UTF-8; nesting, task count, dependencies and ledger entries are bounded per refresh. Task files and decisions logs are found as the CLI lists project files (no link on the way, never in `.git`), and a row checks its file again when you click it. A payload file is read only if, after the read, `.steward`, `.steward/pending` and the file are still the same entries, none of them a link |
| Shared token logs | the agent logs are this machine's, the same for every open project, and the CLI matches records to a task window by time, agent, model and session, not by project. The Tokens panel labels the CLI's "all activity" row as shared |
| Webviews | four: Explain, Init Preview, Skills Preview and the Approvals panel. Each has `default-src 'none'`, no scripts and no local resources, and escapes all CLI and repository text. Explain and the previews each enable exactly **one** command link; Explain's copies `steward explain R-xx`. The Approvals panel enables **two**: **View exactly what you are approving** and **✍ Sign** |
| The one exception | Init Preview's **Review command and confirm…** (`bioSteward.applyInit`) and Skills Preview's (`bioSteward.applySkillsInstall`) are command links that lead to a write. That is a narrow, recorded exception to the design's rule that webview links are read-only (owner decision, 2026-11-26). Each link only opens a modal dialog with the exact command line; nothing runs until you confirm, and the plan is made again after you confirm, so what runs is what you saw |
| Signing (Approvals) | each card link carries only the full nonce, the project index and the generation of the page it is on; a link of an earlier page, or one that names no card of the page now shown, does nothing. The handler reads the payload file, runs `steward authorize pending` again (a read that is superseded or fails refuses) and reads the file once more; both reads must have the SHA-256 the card shows, and ✍ Sign also needs exactly one queue line for that nonce prefix, under this project's own code, equal to the line the CLI prints for those bytes. **View exactly what you are approving** reads `.steward/pending/<nonce>.txt` inside the project, never through a link, up to 1 MiB, and shows it unchanged in a read-only document named by the project's canonical folder, the full nonce and the SHA-256. **✍ Sign** shows a modal dialog (action, summary, expiry, payload SHA-256, all from that one read); for unseal, freeze.confirmatory, policy.change, waive, pin.retire and amend you also type the action's name. Only then, in the same call, a new terminal runs `steward authorize sign-pending --repo ROOT` as its own process (no shell, nothing typed into it, its environment set in full by the extension). The dialog is a snapshot: the CLI's own prompt is the review of record. It prints the bytes and asks before each signature, and the key's own prompt completes it. The extension never adds the CLI's flag that skips that question and never reads a key. A command an agent sends reaches the same dialog, which only a person can accept |

## What it does not do

- It does not decide anything: statuses, eligibility and reasons are the CLI's.
- It does not enforce anything outside Bio-STEWARD's interfaces. An agent with a shell can run the CLI, or anything
  else, without the extension; protecting a signing key is the key's job (a passphrase, agent confirmation or a
  hardware touch), not the extension's.
- It does not assess scientific validity. The coverage statement in every report says what was checked.

## More

- The guide: [Bio-STEWARD in VS Code](../../docs/guides/vscode.md)
- Changes: [CHANGELOG.md](CHANGELOG.md)
- Cite Bio-STEWARD: [doi:10.5281/zenodo.24548977](https://doi.org/10.5281/zenodo.24548977)

## Development

Node 22 or newer; everything runs from this folder.

| Command | What it does |
|---|---|
| `npm ci --ignore-scripts` | install the exact toolchain from the lockfile, install scripts disabled |
| `npm run check` | lint, type check and bundle, unit tests |
| `npm run test:host` | the tests inside a VS Code test host (VS Code is downloaded once into a shared folder; `BIOSTEWARD_VSCODE_TEST_CACHE` chooses it) |
| `npm run cli:install` | put the pinned CLI in `.cli/`; then `npm run check` also runs the unit suite against it |
| `npm run fixtures` | regenerate `test/fixtures/` from the pinned CLI; `-- --verify` fails if the committed files differ |
| `npm run figures` | redraw this README's figures from the view model and the fixture reports (`rsvg-convert` makes the PNGs); `-- --verify` checks the SVGs, and the unit suite runs that check |
| `npm run package` | build `bio-steward-<version>.vsix` (never publishes): the same commit gives the same bytes; `-- --twice` builds twice and compares |

The extension lives apart from the CLI: nothing here imports or runs the repository's `src/`.

## Licence

MIT. Bundled third-party code: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
