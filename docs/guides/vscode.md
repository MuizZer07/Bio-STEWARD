# Bio-STEWARD in VS Code

The extension shows the results of your project checks, open work and waiting approvals beside your code.
It runs the Bio-STEWARD command-line tool you installed. The tool supplies the results and the extension presents them.

<picture>
  <source srcset="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/sidebar.png">
  <img src="../../editors/vscode/media/readme/sidebar.png" alt="The Bio-STEWARD sidebar sections and the check status in the status bar">
</picture>

## Install and run your first check

Use VS Code 1.100 or newer on desktop, with Remote SSH, WSL or a dev container if needed. On Windows, use WSL.
The tool runs on the host where the files live. Browser-only workspaces such as vscode.dev and github.dev cannot run it.

1. Install `bio-steward`. The extension works with 1.0.0 or newer; a view that needs a newer tool says so. The newest version is best:
   the Hangar and signing without a code need 1.8.0.

   ```sh
   uv tool install bio-steward
   # or
   pipx install bio-steward
   # or
   python3 -m pip install bio-steward
   ```

2. Open your project folder in VS Code, trust the workspace and select the Bio-STEWARD shield in the Activity Bar.
   In **Today**, choose **Set up this project** and **Quick setup** to preview the files with defaults.
   Confirm the preview to create them. **Custom setup…** opens the setup walkthrough, where you can choose goals,
   a workflow profile and optional Agent Skills before confirming. If the folder already has `steward.toml`, skip setup.
3. Choose **Run your first check** from **Today**. A completed run opens **Preflight**. Custom setup runs the first
   check for you. After that, use **Run Check** in the Preflight toolbar.

If Today offers to install the tool, choose an installer to put the command in a visible terminal for review and
execution. Select **Re-detect** when it finishes. The extension looks on `PATH` and in pipx and uv tool folders unless
you supply `bioSteward.cliPath` in user settings. It skips repository-local virtual environments during automatic detection.

## Sidebar views

| View | When it appears | What it shows |
|---|---|---|
| **Today** | Always | A next step, a refused push, your last handoff, unread items under **Needs you**, **Tonight** and **Tidy up**. |
| **Preflight** (the checks) | After setup | The full check verdict and its age, blockers first, then folded **Other findings** and **Passed checks** when present. |
| **Work** | Tasks, a sprint or milestones are present | A running sprint, blocked or review-ready tasks before other open tasks, and the next milestone if available. |
| **RTC Board** | After setup | Jobs that run, wait or are stopped on this computer ([Resource Traffic Control](rtc.md)). |
| **Clearances** (the approvals) | An approval waits or a signature could not be verified | Requests to review, with actions for signing, history and cleanup. |
| **Papers & Talks** | A paper or talk is configured | Paper builds and readiness, review rounds, and talk plans, exports and layout checks. |
| **Hangar** | After setup, with CLI 1.8.0 | [Which tool would help here](#the-hangar-which-tool-would-help-here). |

Some messages and commands still say **Checks** for Preflight and **Approvals** for Clearances. They mean the same sections.

### Today and Where am I?

**Getting started** follows the project's state from installation through the first check. After the first check the
same row is headed **Project status**. **Run a new check** runs the named project's full check and opens Preflight.
When the command-line tool is too old, **Update** opens the guided installer picker. **Where you left off** opens the handoff. **Needs you** shows up to three unread
items ordered by urgency, with **See all…** for the full list, including read items. Related adoption responses can
share a row. Opening a message marks it read. Use **Mark All Read** in the Today toolbar to clear the unread list.
Read state is stored locally and survives refresh and reload. Pop-ups can appear on return visits for newly blocked
checks, waiting approvals and failed sprint tasks. Sprint task notices open the task summary. A handoff question
shows its options and links to the handoff. When an older option cannot be matched to a question, open the handoff
to review the decision. Needs you also shows current watchdog pauses and stops with their recorded readings.
Select one to open its task in Work.

**Push refused** appears after the pre-push hook stops a push. The row names the cause and opens the file to fix. It
clears after a push that passes.

**Tonight** lists the long runs that are ready in the [run queue](overnight-runs.md), in the suggested order, with
their total time. Click a run to read it in a terminal and answer y or n. Click an approved run to have its start
command typed for you, then press Enter. Tonight is hidden when nothing is ready.

Today reads `steward next`, `steward notifications`, `steward tidy` and `steward runs tonight`. Expand the count under **Tidy up** to see
the files or messages that need attention. **Reply…** lets you pick an allowed response and enter a note.
**Record as noted** can record a group of responses together. **Pull messages** brings in messages from a local peer
after confirming. For a peer configured with a URL, the extension puts the pull command in a visible terminal for
you to review and run.

**Where am I?** opens an editor tab from **More tools…** or the Command Palette. It shows the last session and what
changed since then. Sprint updates link to their summaries or a saved closure report. If the handoff stores
command-line data, **Open saved handoff** opens a file summary with an **Open raw file** link.
**Copy brief for your agent** copies project context and next steps. **Update handoff** opens a
terminal to record where you left off. The tab opens on request.

### Preflight, Problems and the status bar

The status bar summarizes the selected group of checks (called a gate in the command-line tool). Select it to open
**Preflight**. If the tool is missing, it takes you to **Today**. The bell appears only when unread items are waiting
and opens **Needs you**. Check summaries use plain words. Detailed gate labels use **Passed** and **Blocked**.

<picture>
  <source srcset="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/checks.png">
  <img src="../../editors/vscode/media/readme/checks.png" alt="A targeted check and the last full check's blockers, with the file and line for a finding">
</picture>

Findings can open at the reported file and line. A finding linked to machine data opens a summary with the reason
and reported evidence. Expand a finding with several locations to choose one. Use **Explain a Check…** to search
by check name or description. **Hand to Agent** copies a brief you can share.
Click a row to open its readable source. **Reveal in Explorer** selects that source in the Explorer. Both
actions show a summary for files that store machine data. Choose **Open raw file** from the summary to inspect
the original data. Machine evidence in **Problems** opens a read-only finding summary, and the rule code opens
the check explanation.

VS Code's **Problems** panel shows located failures as errors, incomplete checks as warnings, and unknown results
at the severity you set. A report opened from storage may need a new full check. Changes to project files can also
make the last result out of date.

**Re-check Areas…** and **Re-check One Rule…** produce a partial report. **Latest targeted check** shows those
results separately and the status bar asks for a new full check. A full check replaces the full verdict and
clears the targeted section.

### Work

Work reads the task board and the recorded sprint and milestone files. Tasks waiting for review or blocked by
something come first, then other open tasks by latest change. A task on the board opens its specification.
**Sprint activity** opens a summary, or the saved report if the sprint was closed and its report is available.
Click a sprint task or one of its activity rows to see the task's state, agent, checks, recorded commit and time.
The summary identifies a merge when the saved closure report records it. **Open run log** tries the recorded run
logs first, then the task logs. **Copy Diff Command** and **Copy Start Command** copy commands for you to run in your terminal.
**Open raw ledger** is under **Technical details**. Work shows when the watchdog paused or stopped a task,
along with the readings recorded at that event.

**Past sprints** holds earlier sprints with their task states, agents, outcomes and time (`steward sprint list`).

**Start Task Window…** and **Close Task Window…** record task timing after confirmation. Find **Plans**,
**Timeline** and **Decisions** in **More tools…**.

### Worker Availability

Open **Worker Availability** from **More tools… → Agents** or the Work toolbar. It shows local blackouts and
the selected project's active sprint workers, newest first in each list. A blackout shows its recorded reason,
local expiry with offset and time remaining. When the countdown ends, **Resume required** means the worker stays
blocked until you explicitly resume it. Select an active worker to open its task in Work. The view reads
`steward agents status --availability --format json`. It asks you to update the command-line tool when that
response is missing from its interface.

### Clearances

The view reads `steward authorize pending --all-projects --format json`. Today, the full inbox, and notification actions open the
same approval card. The request title opens a summary with the scope and reason. If a request changes, the
extension tells you and refreshes the view. **See exactly what you approve** on either page opens the
local request read-only. **Technical details** holds fields such as the hash and tag. An unverified signature
offers **See why it failed**. Open a peer's project to review and sign its local request.

<picture>
  <source srcset="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/approvals.png">
  <img src="../../editors/vscode/media/readme/approvals.png" alt="Approvals with request preview and Sign in terminal actions">
</picture>

1. Review the request and choose **Sign in terminal**. The extension rereads the local request and checks it
   against the command-line tool's queue.
2. The confirmation shows the action, expiry, full nonce, request hash and exact command. For high-stakes actions,
   type the action's name as well.
3. The visible terminal runs the hash-bound signing command. Complete the command-line tool's prompt with your own
   key. If the request changed, the command-line tool refuses to sign it.

**Or sign with a passkey.** When the project trusts your passkey, the card shows **Sign with passkey** first. The signing page opens in your
browser, and you sign with Face ID, your fingerprint or a security key. With CLI 1.8.0 the page brings the signature back by itself on
the same computer; from another device, paste the code it shows. [Set up a passkey](sign-on-your-phone.md).

**Show history** opens past approvals in an editor tab. **Clean up** starts the command-line tool's interactive
cleanup in a visible terminal. It lists the pending request files it can remove and asks before deletion.

### Papers & Talks

| Section | What it shows | Source |
|---|---|---|
| **Papers** | Build, venue, readiness and missing submission files. Open the PDF or pin a paper. | `steward paper status --format json` |
| **Review rounds** | Comments, dispositions, responses, and changes since submission. Use **Build Letter** to see the response letter. | `steward review status`, `steward review impact`, `steward review letter` |
| **Talks** | The plan, export and layout checks. Open an export or reveal a PPTX in the Explorer. | `steward talk status --format json` |

Choose **Open Publication Path** to see the stages in **Papers & Talks**. Each stage opens a summary with its next
step. Expand the stage to read its supporting records.

Select a paper or talk status row for the relevant check, artifact or recovery instructions. If a PDF or export is
missing, the recovery page names the folder or project README it found. If there is no README, it names the spec or
plan where you can continue. Review comments show
the response or file error, with a separate source link. The submitted manifest shows what was sent. **Build Letter**
shows outstanding blockers when a response letter is unavailable.

<picture>
  <source srcset="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/publication.png">
  <img src="../../editors/vscode/media/readme/publication.png" alt="Papers and Talks with a paper build and a talk export shown">
</picture>

**Open PDF** and **Open Export** open PDFs in the built-in, offline viewer, with page navigation, zoom and one tab per
file. Pages render as you scroll to them. The viewer uses bundled pdf.js and prevents PDF scripts, forms and links
from running. Set `bioSteward.pdf.viewer` to `vscode` to use your installed PDF viewer. Files over 50 MiB are
handed to VS Code instead.

## More tools…

Open the searchable **More tools…** picker from the sidebar or the Command Palette. **Bio-STEWARD Tools** opens
in the bottom panel and shows one tool at a time. Use its **Close** action to dismiss the tool. Where am I? and
Release Readiness open in editor tabs. Markdown files usually open in preview. Use **Open as Text** where offered
to see the source.

| Tool | What it shows | Source |
|---|---|---|
| **Plans** | Roadmaps, release specifications, sprints and milestones with state, progress and drift. Open the source at its line or view the plan's tasks. | `steward plans --format json` |
| **Timeline** | **Milestones**, soonest due first, with changes to dates, scope and order. Select one for progress and blockers; **Edit milestone** opens its definition. Below them, dated records grouped by month, newest first. Select a milestone or sprint event for its title, dates and recorded outcome. **Show Schedule** opens the schedule image. | `steward timeline --format json`, with `--events`, or `--format svg` |
| **Decisions** | Open questions with all their options and dated decisions with a link to the selected entry. | `steward decisions --format json` and the configured log |
| **Validation** | Claim outcomes and contradictions, with links to the records. **New validation…** creates a planned record after you confirm. | `steward validation list --format json` |
| **Map** | Research records and their connections. Select a run for its state, inputs and outputs. **Open Research Map** opens the map image. | `steward research map --format json` or `--format svg` |
| **Charts** | Draw a figure or open an explanation of why it is unavailable. | `steward charts --format json` and each chart's command |
| **Research Records** | Recent records and checks that need attention. | `steward research list --format json` |
| **Studies** | Recorded inputs and each study's fingerprint verdict. | `steward study list --format json` |
| **Agent Skills** | Preview a skill, check folder sync or preview an installation plan. | Skill folders and the result of the skills check |
| **Handoffs** | Committed handoffs and changes between them. Older entries open read-only as committed. | `steward session history --format json` |
| **Tokens** | Task titles where available, with usage and per-model counts. Setup rows open the relevant settings or task window picker. **Trend** shows usage over time, with missing counts identified and a chart. **Group By** is in the title bar. | `steward tokens report --format json`, `steward tokens trend --format json` or `--format svg`, and user-selected logs |

### Your records for the editor's agents

Turn on `bioSteward.agents.mcpServer` in your user settings to offer the read-only record server (`steward mcp`) to the
AI agents in VS Code. They can then look up decisions, tasks and check results, and change nothing. It is off by
default, and never offered in an untrusted workspace.

### Release Readiness

**Prepare release** is offered in **More tools…** when the project declares a version. It opens the
**Release Readiness** editor tab and reads `steward release readiness --format json`. The checklist puts blockers
first and folds passed checks and checks that do not apply. The version item lists the current and expected versions
that the command-line tool reports. The schema item shows the check result, affected files and a script link when
available. **Run check** reruns the indicated gate. When the checklist changes, review the current item and use
its link. If the checklist is closed, open **Release Readiness** to find the current item.

<picture>
  <source srcset="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/release-readiness.png">
  <img src="../../editors/vscode/media/readme/release-readiness.png" alt="Release Readiness with blockers, an Open file action and folded checks">
</picture>

## Commands

Search **Bio-STEWARD** in the Command Palette. Tool and row actions are also available in their own views.

| Command or action | What it does |
|---|---|
| **Run Check** | Runs `steward check --format json --output FILE`. |
| **Re-check Areas…** / **Re-check One Rule…** | Runs `steward check AREA …` or `steward check --rule RULE …`. |
| **Copy Summary for Agent** | Copies the summary from `steward check --summary` and the re-check command. |
| **Explain a Check…** | Searches the check catalogue and opens the selected check's explanation. |
| **Refresh All** | Refreshes the views and reruns the active project's check. Individual views and tools also have refresh commands. |
| **Open Panel Help** | Opens the selected view's bundled help. |
| **Set Up Project…** / **Install Agent Skills…** | Runs `steward init` with a dry run first. Applying the preview requires confirmation. |
| **Open Last Session Handoff** | Opens the configured handoff read-only. |
| **Where am I?** / **Copy as Agent Brief** | Opens the session tab or copies the project's summary and next steps. |
| **Hand to Agent** | Copies a brief for a finding, task, milestone or plan. The text is limited to 16 KiB. |
| **Dispatch…** | Copies an agent terminal command for you to review. |
| **Start Task Window…** / **Close Task Window…** | Confirms and records task timing with `steward task start` or `steward task done`. |
| **Mark All Read** | Updates read state for the Today inbox. |
| **More tools…** / **Open Release Readiness** | Opens the tool picker or the checklist tab directly. |
| **Show history** / **Clean up** | Opens approval history or starts interactive approval cleanup. |
| **Re-detect Command-Line Tool** | Searches again for `steward` and probes its version and supported commands. |
| **Update Command-Line Tool…** | Checks local release notices and offers the exact upgrade command in a visible terminal. |
| **Show Log** | Opens the Bio-STEWARD output channel, with command errors and check exit codes. |

## Where the report goes

| `bioSteward.report.location` | Full report |
|---|---|
| `auto` (default) | `.steward/report.json` if Git ignores the file, otherwise extension storage. |
| `repository` | `.steward/report.json`. |
| `extension` | Extension storage. |

Targeted reports always use extension storage. A check with a valid report and an exit code from 0 through 3
can replace the saved report in one rename. A cancelled or failed check leaves the saved report in place.
With checks on save enabled, the extension waits two seconds after the last save and queues checks for each project.
Saves under `.steward/` and `.git/` do not trigger a check.

## Settings

| Setting | Default | Scope | Purpose |
|---|---|---|---|
| `bioSteward.cliPath` | Empty | User | Absolute path to `steward`. Empty enables detection. |
| `bioSteward.gate` | `default` | Project | Selects the gate summarized in Checks and the status bar. |
| `bioSteward.check.onSave` | `false` | Project | Checks the project shortly after a file save. |
| `bioSteward.report.location` | `auto` | Project | Chooses where to save full reports. |
| `bioSteward.diagnostics.unknownSeverity` | `information` | Project | Sets the Problems severity for checks that could not be decided. |
| `bioSteward.timeoutSeconds` | `120` | User | Stops a command-line tool run after this long. |
| `bioSteward.registry` | `respect` | User | Set `disable` to run with `STEWARD_NO_REGISTRY=1`. |
| `bioSteward.tokens.claudeLogs`, `bioSteward.tokens.codexLogs`, `bioSteward.tokens.geminiLogs` | Empty lists | User | Selects local session logs or folders for token reports. |
| `bioSteward.notifications.toasts` | `true` | User | Enables pop-ups for newly blocked checks, waiting approvals and failed sprint tasks. |
| `bioSteward.pdf.viewer` | `builtin` | Window | Uses the built-in viewer or your installed PDF extension (`vscode`). |

Token logs are local to the machine and can be shared across projects. The command-line tool matches usage to
recorded task windows and labels totals that cover all activity. Folder selections read up to the 50 newest log files per agent. Workspace settings cannot select the executable
or the token log folders. Restricted Mode ignores workspace values for the restricted settings. The old `bioSteward.whereAmI.showOnReopen`
and `bioSteward.whereAmI.reopenAfterDays` settings are deprecated. Open the tab from **More tools…** or the
Command Palette.

## Security

- The extension makes no network requests, sends no telemetry and makes no AI calls. A command you choose to
  run in a terminal, such as a package install or a pull from a URL, can use the network.
- In Restricted Mode, the extension runs no command-line tool or Git commands and does not read project records.
- Background commands use typed argument builders on an allow-list, without a shell, with timeouts and the project
  set explicitly. Report paths are checked against the project boundary before opening. Sensitive project files
  are checked for symlinks, and report text is rendered as text.
- For automatic report storage, the extension uses read-only `git check-ignore` with a clean environment and
  repository hooks, fsmonitor and the untracked cache disabled. The Sprint view reads its recorded files.
- Project changes such as setup, task windows, installing skills and message actions ask first. Checks save their
  reports automatically. Setup and skills previews show the proposed changes before confirmation.
- Most webviews use a script-free content policy with escaped text. Charts render the tool's SVG as an image.
  The PDF viewer uses bundled scripts with a restricted content policy and a 50 MiB input limit.
- **Sign in terminal** runs only in a visible terminal after confirmation. The extension checks the request against the queue
  and passes its expected SHA-256 to the tool. The terminal handles your key's passphrase, agent prompt or hardware touch.

## What it does not do

The report states what the checks cover. A passed check means the declared conditions hold within that coverage.
The extension cannot assess scientific validity, enforce policy for an agent running outside VS Code, or protect
a signing key independently of the key's own confirmation. The command-line tool supplies the check outcomes.

## Troubleshooting

| What you see | What to do |
|---|---|
| The command-line tool was not found | Install it, or set `bioSteward.cliPath` in user settings, then re-detect it. |
| The command-line tool is too old | Update to `bio-steward` 1.0.0 or newer. |
| The workspace is in Restricted Mode | Use **Manage Workspace Trust** if you trust the project. |
| This folder is not set up yet | Open **Today** and choose **Set up this project**. |
| A check could not read the configuration or report | Use **Show Log** and compare with `steward check` in a terminal. |

## Development

Use Node 22 or newer. Run these commands from `editors/vscode/`.

| Command | What it does |
|---|---|
| `npm ci --ignore-scripts` | Installs the locked dependencies with install scripts disabled. |
| `npm run cli:install` | Installs the pinned command-line tool under `.cli/` for the contract tests. |
| `npm run check` | Runs lint, the build and the unit suite. |
| `npm run test:host` | Runs integration tests in VS Code. Set `BIOSTEWARD_VSCODE_TEST_CACHE` to choose the shared test cache. The sprint serial lock is used when supported. |
| `npm run test:host:direct` | Runs host tests without the sprint serial lock. |
| `npm run fixtures` | Regenerates fixtures from the pinned command-line tool. Add `-- --verify` to check them. |
| `npm run figures` | Draws figures from view models and fixtures. Install `rsvg-convert` for PNGs. The unit suite verifies the SVGs. |
| `npm run package` | Builds a VSIX locally. Add `-- --twice` to compare two builds. |

The extension uses the installed command-line tool and its versioned contracts. It has no dependency on the
repository's Python source tree.

## Links

- [Marketplace listing](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward)
- [Extension README](https://github.com/MuizZer07/Bio-STEWARD/blob/main/editors/vscode/README.md)
- [Extension changelog](https://github.com/MuizZer07/Bio-STEWARD/blob/main/editors/vscode/CHANGELOG.md)
- [Command-line tool on PyPI](https://pypi.org/project/bio-steward/)
- [Cite Bio-STEWARD · DOI 10.5281/zenodo.24548977](https://doi.org/10.5281/zenodo.24548977)
- [MIT licence](https://github.com/MuizZer07/Bio-STEWARD/blob/main/editors/vscode/LICENSE) · [Third-party notices](https://github.com/MuizZer07/Bio-STEWARD/blob/main/editors/vscode/THIRD_PARTY_NOTICES.md)

<!-- 2026-12-03 · 2026-12-03-s1 E3, edit-and-run · Codex (harness version and exact model ID unknown) · OpenAI · VS Code host verification pending. -->
<!-- 2026-12-01 · UX-16 full reference · Codex (version unknown) · OpenAI · Model ID unknown · Fixture-based drawings and local verification. -->

## The Hangar: which tool would help here
With CLI 1.8.0 the **Hangar** section shows what [`steward hangar`](hangar.md) finds.

| You see | You can click |
|---|---|
| 💡 **Suggested for this project**: three at most, each with its reason | **Preview**, **How it works**, **Not for me** (with Undo) |
| ✅ **On in this project**: what you use, and since when | **How it works**, **Switch off…** |
| 🧰 **Available**: all others, by goal | **How it works**, **Switch on…**, and a search over all of them |

A button shows first what would change. After your yes the CLI writes exactly that, or nothing if the project changed meanwhile. The new lines are uncommitted changes, so you can look at them again.
Today shows the first suggestion as its last row. **Show no suggestions in this project** at the end of the section switches this off.

## Resource Traffic Control, story and debrief
The **RTC Board** shows the CLI's slots, cleared permits, holding jobs with expected start when recorded, blackouts and ground stops. Refresh from its toolbar. Preflight shows GO/NO-GO with the fresh gate verdict. **Open Research Story** and **Open Researcher Debrief** are read-only commands from the Command Palette. Their content comes from the local CLI.
