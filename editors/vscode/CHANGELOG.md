# Changelog: Bio-STEWARD for VS Code

Each version names the command-line tool it was tested with. It is on the
[Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward) and on
[Open VSX](https://open-vsx.org/extension/MuizZer07/bio-steward). Newest first.

## 1.8.1 (2027-01-01): the pages name the sections as the sidebar does

This extension requires `bio-steward` 1.0.0 or newer and is tested against CLI 1.8.1. It works as 1.8.0 did; only texts and pictures changed.

- The README, the help and the pictures use the names that the sidebar shows: **Preflight** for the checks, **Clearances** for the
  requests that wait for your signature, and also the **RTC Board** and the **Hangar**.

## 1.8.0 (2026-12-31): the Hangar, and signing without a code

This extension requires `bio-steward` 1.0.0 or newer and is tested against CLI 1.8.0. The new parts need CLI 1.8.0.

- **Hangar**, a new section: at most three tools that would help in this project, each with the file that caused it; which tools are on; and all others, by goal, with a search. **How it works** explains one on one page.
  Each button first shows what would change. Only then can you say yes, and the CLI writes exactly what was shown, or nothing. **Not for me** has an Undo.
- Today shows one suggestion at most, at the end. **Show no suggestions in this project** in the Hangar switches it off.
- **Sign with passkey** on the same computer: the page brings the signature back by itself and the box closes. From another device, on a remote machine, or with an older CLI, you paste the code as before.

## 1.7.0 (2026-12-28): runs on Google Colab

This extension requires `bio-steward` 1.0.0 or newer and is tested against CLI 1.7.0.

- **A rented machine that nobody looks after** is a red row at the top of Today, with one step: stop it, or bring its results back. The command is put in a terminal; you press Enter.
- **Tonight** says where each run goes: this computer, or a Colab machine with its most units, and the second choice if you named one.
- Signing in to Google stays in Google's own program. The extension never handles it.

## 1.6.0 (2026-12-23): your passkey first

This extension requires `bio-steward` 1.0.0 or newer and is tested against CLI 1.6.0.

- With CLI 1.6.0, an approval card shows **Sign with passkey** first when this project trusts your passkey, and **Sign in terminal**
  second. Without one, the card names the command that adds it. With an older CLI the card is as before.

## 1.5.0 (2026-12-23): tested with CLI 1.5.0

This extension requires `bio-steward` 1.0.0 or newer and is tested against CLI 1.5.0.

- The extension itself works as in 1.4.1. The video commands and Steward Cuts of CLI 1.5.0 have no views here.

## 1.4.1 (2026-12-22): a video on the extension's page

This extension requires `bio-steward` 1.0.0 or newer and is tested against CLI 1.4.1.

- The page shows a 1-minute video and links the YouTube channel Artificially Scientific. The extension itself works as
  in 1.4.0.

## 1.4.0 (2026-12-22): Tonight, refused pushes, fewer views

This extension requires `bio-steward` 1.0.0 or newer and tests its new views against CLI 1.4.0.

- **Tonight** in Today lists the long runs that are ready, in order, with the total time (CLI 1.4.0). Click a run to
  read and approve it in a terminal. An approved run is typed in your own terminal, and you press Enter.
- **Sign with passkey** is on every approval card next to **Sign in terminal** (CLI 1.4.0). It opens the signing page
  in your browser, or copies the link for another device; you sign with Face ID, your fingerprint or a security key
  and paste the code back. The command-line tool checks the code and stores the signature, or says why it refuses.
- **Push refused** is one row in Today with the cause. It opens the file to fix and clears after a push that passes.
- `bioSteward.agents.mcpServer` offers the read-only record server (`steward mcp`) to the AI agents in VS Code. It is
  off by default, and never offered in an untrusted workspace.
- The extension has 18 views. Tokens includes Trend. Timeline includes Milestones and Drift. Work includes Past sprints.
- Open milestones appear soonest due first. Empty sections are hidden. The old commands still work.

## 1.3.0 (2026-12-18): Preflight, the RTC board, clearances, story and debrief

This extension requires `bio-steward` 1.0.0 or newer and tests its new views against CLI 1.3.0. The cockpit adds Preflight GO/NO-GO, clearances, the Resource Traffic Control board, research story and debrief. The PDF viewer reuses page placeholders and its observer across layout changes. Older CLIs show an unavailable view for features their interface does not offer.

## 1.2.0 (2026-12-04): every row for a person, Worker Availability

It requires `bio-steward` 1.0.0 or newer; Worker Availability needs 1.2.0. **Update:** from the Marketplace
(Extensions, Bio-STEWARD, Update, or `code --install-extension MuizZer07.bio-steward --force`), and the command-line
tool from PyPI (`uv tool upgrade bio-steward` or `pipx upgrade bio-steward`).

Every row, link and button was walked by two independent audits; each now lands on something a person can read.

- **Worker Availability** (Tools, Agents, or the Work toolbar): blackouts with their reason, local expiry and time
  left, "Resume required" when the time is over, and the workers running now. Needs `bio-steward` 1.2.0; with an
  older tool the view offers the update. Work and Needs you say when the sprint watchdog paused or stopped a task,
  with the memory readings.
- **Nine smaller fixes from a second opinion** (S3). Where am I? links to the saved handoff when it cannot show it;
  an approval summary has its own "See exactly what you approve" link; an order-drift row opens the milestone whose
  work started early; a handoff option of an older CLI opens the handoff instead of posing as a question; the full
  skills list links each skill; token windows without a title show when they started; build and export help names
  the README it opens; a stale release checklist link says what to do; a sprint task tries the next log when the
  first cannot be opened.
- **A check result about a binary file** (a data file, for example) opens it in VS Code's own editor, which says it
  is binary, instead of failing to open it as text. Found by walking every row on real projects.

- **No row opens a machine file.** Sprint items in Needs you, Sprint activity, Work, Timeline, Sprint History,
  Release Readiness and Where am I? open one sprint summary: a closed sprint opens its saved report; a task shows
  its title, state, agent, checks, recorded commit and whether the report records a merge. The raw ledger is only
  behind "Open raw ledger" under Technical details. The diff action only copies the command.
- **Today, Checks, Work and Approvals.** "Run a new check" runs the check; an approval opens the same card from
  Today, the list, a toast or its details, with a plain summary and a separate exact-request view; milestone rows
  open the milestone clicked; a handoff decision shows its question and options; a finding that points at machine
  data shows the finding and its evidence; Explain a Check searches by name; the unused grouping button is gone.
- **Papers & Talks and the Tools panel.** Build, readiness, submission, export and layout rows open readable status
  pages with next steps; review rounds show comments, impact and the submitted inventory readably; the publication
  path shows its stages; drift and timeline rows name milestones and dates; map runs, skills and token rows do what
  they say on a click.

## 1.1.0 (2026-12-01): the human-first cockpit

Built from a long review by a person using the extension in another project. Everything is quieter, in plain
sentences, and each row opens something real or does something. It requires `bio-steward` 1.0.0 or newer; 1.1.0 adds
the reply choices and approval cleanup it can use. **Update:** from the Marketplace (Extensions, Bio-STEWARD,
Update, or `code --install-extension MuizZer07.bio-steward --force`; this also replaces a `.vsix` pilot build), and
the command-line tool from PyPI (`uv tool upgrade bio-steward`, `pipx upgrade bio-steward`, or
`python3 -m pip install --upgrade bio-steward`).

- **Five views, plain names.** Today, Checks, Work, Approvals and Papers & Talks, each shown only when it has something
  to show. The other twenty tools move to a **Bio-STEWARD Tools** panel at the bottom, one at a time, opened from
  **More tools…**. Release Readiness and Where am I? open as editor tabs.
- **Today** answers "what needs me?": one Getting started row by state (install, set up, first check, all caught up),
  where you left off in a sentence, one inbox (**Needs you**, three rows and See all) and Tidy up.
- **Actions run, not copied.** **Reply…** picks from the replies the CLI allows and asks for the note, **Record as
  noted** clears routine responses (a group in one go), **Pull messages** brings a local peer's messages in. Each asks
  first, and the CLI writes.
- **Checks** starts with the verdict in a sentence, then blockers that open at their line. **Work** puts blocked and
  review-ready work first. **Approvals** shows only what waits, with **Clean up** for history. An unverified approval
  says why and is never offered for signing.
- **A targeted check is shown, not hidden.** Running one rule or area adds a **Latest targeted check** section to
  Checks; it never replaces the verdict, and the next full check clears it.
- **Papers & Talks** shows the publication path once per project, not again under every paper. In a window with
  several projects, Work names the project on the sprint and milestone rows, and **Clean up** asks which project.
- **One status-bar item** in words ("Bio-STEWARD: 2 problems"); the bell appears only with unread items; nothing opens
  or takes focus by itself, and nothing pops up on a first visit.
- **A new Marketplace page**: what it catches, three steps to a first check, and figures of the 1.1 sidebar; the full
  reference moves to docs/guides/vscode.md. Today's first section reads **Project status** once a check has run, and
  two Checks rows with the same name say which file each is about.
- **Plain words everywhere.** Labels, titles, empty states and messages read as sentences: no command lines, rule IDs,
  hashes or settings syntax in a first line (they stay in tooltips, details and the log). One set of status words
  (Passed, Failed, Needs more information, Could not be checked, Does not apply), and "command-line tool" for the CLI.
- **Fixed:** "Mark all read" holds after a refresh; Today's buttons appear and work; a message row opens the message; the copy message for a diff command no longer shows a local path.

## 1.0.3 (2026-11-29): where to get each piece

Documentation only. The README (the Marketplace page) names every piece and links each: the CLI on PyPI
(`bio-steward`), this extension on the Visual Studio Marketplace and Open VSX, the source on GitHub and the citation on
Zenodo. The manifest gains `homepage` (the guide) and `bugs`. It requires `bio-steward` 1.0.0 or newer and is tested
with 1.0.0.

## 1.0.2 (2026-11-29): the Marketplace release

The first release on the Visual Studio Marketplace and Open VSX, after the resource audit
(development/assessment/2026-11-29-resource-audit-v1.0.1.md). It requires `bio-steward` 1.0.0 or newer and is tested
with 1.0.0; it reads what CLI 1.0.1 (on PyPI: `uv tool install bio-steward`) adds.

### Fixed
- **Refresh All ran up to 77 CLI processes at once on three projects** (resource audit). A refresh you ask for still
  goes ahead of every background read, but all of them together now run at most six processes (background reads
  stay at three). Refresh All takes about as long (about 6 s on three projects) with a twelfth of the processes.
- **The README's links on the Marketplace** (AI12): the guide, the changelog (the extension's own) and the
  third-party notices now resolve, and the banner names this version.
- **Version skew** (AI6): 1.0.1 already reads every report field a later 1.x CLI adds; the README now says to update
  the extension with the CLI, because 1.0.0 cannot read a 1.0.1 report that carries a gate's own evidence.

### Added
- **A resource-audit host test** on three projects: CLI processes at start-up (13 for three projects) and while idle
  (none in 30 s), the peak of concurrent CLI processes during Refresh All, and extension-host memory over ten Refresh
  All cycles.

## 1.0.1 (2026-11-29)

The R1 fix pass (sprint 2026-11-29-f1, E1 and E2; findings AH5 – AH7, AH9, AH19 – AH26, AH32).
It still requires `bio-steward` 1.0.0 or newer and is tested with 1.0.0; it reads the optional fields CLI 1.0.1 adds
when they are there.
Not published: install the `.vsix`.

### Fixed
- **Far fewer CLI processes** (AH5). Activation runs three light probes (the status bar, notifications, the upgrade
  check); every other panel reads when it is shown. At most three CLI processes run at once across all projects,
  and a panel's refresh button never waits behind them. The research map is read once for both of its views, Release
  Readiness (which runs a full check) only when its panel is shown, and Markdown changes refresh Tasks and Decisions
  only for the paths those panels read.
- **Sprints with `agent = "antigravity"` or `"auto"`** show in the Sprint view (AH6). **Exit 78** (no `steward.toml`)
  reads as "not configured", not as a failure (AH7).
- **The CLI's whole 1.0 surface:** the check areas `tidy`, `validation` and `review`, all six skill kits, and rule IDs
  of three digits (AH19).
- **Restricted Mode** ignores a workspace's values of the three window-level settings too (AH20).
- **PDF viewer:** files over 50 MiB open in another viewer instead; pdf.js's worker is read once; pages are sized
  from page 1 and corrected as they are drawn; the first page is drawn at once (AH21); previous, next and jump-to-page
  controls (Page Up, Page Down, `g`), with visible focus (AH25).
- **The Marketplace README's figures** point at the extension's folder in the public tree (AH22). The upgrade check
  says "No local release notice" when the CLI knows no newer version (AH32).
- **A named gate's R-90 blocker** opens that gate's own evidence (from CLI 1.0.1), or offers to rerun the check with
  that gate (AH9).

### Changed
- **A quieter sidebar** (AH24): the less used groups start collapsed, the Publication panels show only in a project
  that configures papers or talks, the map is **Research · Map**, the Command Palette has one **Refresh All** and one
  **Open Panel Help** in place of a refresh and a help command per panel, and Overview has one run button.
- **Themed, wrapping webviews** (AH25) with every Restricted Mode panel offering **Manage Workspace Trust**; the
  pages' one style block is allowed by its hash, so an Approvals card's links stay valid across redraws.
- **Hand to Agent and Dispatch** offer every agent, the project's `[delegation]` choice first (AH26).

### Known issues in 1.0.1
From the second independent review (R2), left for a later release:
- **AI6:** extension 1.0.0 rejects a CLI 1.0.1 report that carries a gate's `results`, and 1.0.1's own report check
  would reject a field a later CLI adds the same way. Keep the extension and the CLI updated together.
- **AI8:** the PDF viewer lays out a placeholder for every page; open very long PDFs with another viewer
  (`bioSteward.pdf.viewer`).
- **AI12:** in the packaged README, the links to the guide, the changelog and the notices are broken, and the banner
  says 1.0.0.
- **AI13:** the bundled help files Review Rounds and Path under Quality and Direction instead of Publication.

## 1.0.0 (stable, 2026-11-29)

The S7 step of the roadmap to v1.0 (sprint 2026-11-28-s7, tasks E01 – E03): the extension's first stable version,
on the stable CLI. **It requires `bio-steward` 1.0.0** (`minimumCli` and `testedWithCli` are both 1.0.0); every
fallback for an older CLI is gone. Not published: install the `.vsix`. The Marketplace and Open VSX follow the
reviews R1 – R3.

### What 1.0 promises
- **It reads the CLI's 1.0 contract and nothing else:** the commands and options `steward interface` lists, the
  `steward.<name>/0.1` JSON documents (read with `--format json`) and the exit codes 0, 1, 2, 3 and 64. The CLI keeps
  these until 2.0, so a steward 1.x newer than 1.0.0 is read the same way; the Overview marks it "CLI newer than
  tested".
- **One state on an older CLI.** Below 1.0.0 every panel and the status bar say "Bio-STEWARD for VS Code 1.0 needs
  steward 1.0.0 or newer", with **Upgrade CLI** (the upgrade steps, then **Re-detect CLI**).
- **The rules of every earlier version stay:** every number and state comes from the CLI; no network call, no model
  call, no telemetry; nothing runs in Restricted Mode; it never signs, never reads a key and never passes `--yes`.

### Changed
- **CLI 1.0.0 only** (E01). The detection checks the version first, then the published interface. The fallback
  paths, the "needs steward 0.2x or newer" rows of single panels and the fallback rows of Today and Tasks are gone.
  Every reader uses `--format json`; no legacy `--json` argv remains (a unit test checks it). Approvals reads the
  one JSON queue and binds **✍ Sign** to the CLI's full nonce and payload hash.
- **An older handoff opens as committed** (E02). Clicking it runs the handoff's `show_argv`
  (`steward session history --show COMMIT`, allow-listed for exactly that form and that handoff's commit) and shows
  the file read-only in Markdown preview. Nothing in the working tree changes. When the CLI cannot print it, the
  details page opens with the CLI's reason.
- **Token Trends passes the machine's log settings** (E02): the `bioSteward.tokens.*Logs` files go to
  `steward tokens trend` as `--claude`, `--codex` and `--gemini`, as they go to `tokens report`. An **Agent logs**
  row says where the logs came from.
- **Sprint History shows closed sprints** (E02): a closed sprint's row starts with **closed**, with when and how it
  closed (`steward sprint close`, or stopped with every task done or skipped).
- **The bundled help** opens with what version 1.0 needs and promises, with a figure (E03), and its table of panels
  lists Handoffs, Sprint History and Token Trends.
- **Smaller:** the E01 removals took about 10 KB off the `.vsix`; the help's new figure adds about 5 KB.

### Known limits
- **Approvals orders local cards by their payload file's time.** The CLI 1.0.0 queue gives no preparation time, so
  cards with no readable local payload (peer cards) come after the dated ones.
- **Upgrade CLI on an older CLI shows steps; it runs nothing.** The automatic upgrade (`steward upgrade --to`, in a
  visible terminal after you confirm) needs a supported CLI's own check.
- **The Charts panel's `tokens-trend` chart** runs the CLI's fixed chart command, without the log settings; Token
  Trends passes them.
- **Token Trends reads the logs when the CLI is found**, not when its panel is first shown, as it did since 0.7.0.
- **Group By** in Token Trends applies to every open project for the window's session; it is not saved.
- **The `.vsix` is about 0.74 MB** (740 KB, 20 files; 745 KB in 0.7.0), almost all of it pdf.js.

### Development
- `npm run test:host` runs the host tests through `steward sprint serial` when the CLI offers it, so only one VS Code
  runs the tests at a time in a sprint (E02); `test:host:direct` runs them as before.
- The fixtures are regenerated from CLI 1.0.0. Tests of the removed fallback paths are gone (E01).
- A new figure, `cli-1.0`, drawn from the view model: the Overview on 1.0.0, the one state on an older CLI, and the
  contract the extension reads. It ships in the `.vsix` for the bundled help (E03).

## 0.7.0 (agent workspace, 2026-11-28)

The S6 step of the roadmap to v1.0 (sprint 2026-11-28-s6, tasks B01 – B03): the **Agents** group gains Handoffs,
Sprint History and Token Trends, the **Quality** group gains Release Readiness, and the PDF viewer sends pdf.js's
worker once per page. Tested with `bio-steward` 0.27.0 (`testedWithCli`); it still works from 0.20.6 on
(`minimumCli`), where the new panels say they need steward 0.27 or newer, with **Upgrade CLI**. Not published:
install the `.vsix`.

### Added
- **Handoffs** (B01, Agents), from `steward session history --format json`: every handoff committed to the
  project's handoff file, newest first, each with its **Next steps**, **Open decisions**, **Open items** and
  **Since then** (the commits, task records and decision records added since the handoff before, as the CLI counted
  them; each record opens its file). The newest opens the handoff file in Markdown preview.
- **Sprint History** (B01, Agents), from `steward sprint list --format json`: every sprint newest first by window
  start, with its task states, the agents and how many tasks each ran, merged, accepted and reworked counts, and the
  time from the first ledger entry to the last. A click opens the sprint's report (Markdown in preview), or its
  sprint file when no report was written.
- **Token Trends** (B01, Agents), from `steward tokens trend --format json`: the token totals by sprint, agent or day
  (**Group By** in the title bar; sprint by default), newest first. A count the logs do not record reads
  **unavailable** with the CLI's reason, never zero. **Open Token Trend Chart** shows the chart the CLI draws
  (`--format svg`) as an image in a page that runs no script.
- **Release Readiness** (B02, Quality), from `steward release readiness --format json`: the target tag, the CLI's
  advisory state (ready, not ready, unknown) and each checklist item in the CLI's order with its state, detail and
  fix. **Open Fix File** opens a file fix (Markdown in preview; a missing `CHANGELOG.md` as an unsaved draft).
  **Copy Fix Command** shows the exact command and the project folder in a confirmation, then copies it.
- ⟳ and ? in the title bar of each new panel; each new panel's bundled help opens with how it helps when developing
  with agents. Twenty-five panels in all, in seven groups.
- Figures for the guide, this README and the bundled help (B01, B03): the Agents group's history panels, the token
  trend chart the CLI draws, and Release Readiness. The help's figures ship in the `.vsix`, so the help shows them
  offline.

### Changed
- **The PDF viewer sends pdf.js's worker once per page** (B03). The extension host sends the worker's text (about
  1.3 MB) only with the first file after a page's `ready`, not with every open: opening a file that is already shown
  sends its bytes alone, and the page keeps the worker it started. A panel shown again after being hidden starts a
  new page, which asks with its own `ready` and gets the worker once more. The host sends one file at a time per
  panel, so the file that carries the worker always arrives first.
- **Charts** opens the CLI's new `tokens-trend` chart: the chart allow-list gains its one form,
  `steward tokens trend --format svg` (B01).
- `testedWithCli` is 0.27.0, and the fixtures are regenerated from it.

### Known limits
- **An older handoff opens its details page, not the file as committed.** The CLI gives its commit and path, and
  the extension runs no git but `check-ignore`, so the page shows every section the CLI parsed and the line
  `git show COMMIT:PATH` for you to run in a terminal.
- **Token Trends reads only the agent logs `steward.toml` names in `[tokens]`.** The Tokens panel's machine settings
  (`bioSteward.tokens.*Logs`) are not passed to `steward tokens trend`, which takes no log option, so a project whose
  logs are set only there shows tokens in Tokens and the CLI's "no agent logs" reason in Token Trends.
- **Sprint History lists the running sprint too**, with its counts so far: the CLI marks no sprint as running. Follow
  and order it in **Work · Sprint**; Sprint History offers no sprint action.
- **Group By** applies to every open project and lasts for the window's session; it is not saved.
- **Copy Fix Command copies; it does not open a terminal.** A fix the panel does not recognise is shown as text only,
  and a fix that is `steward release publish` is never offered to copy, not even with `--dry-run`. The panel never
  tags and never passes `--yes`.
- **The `.vsix` is about 0.74 MB** (0.7 MB in 0.6.0), almost all of it pdf.js.

### Development
- New fixtures from CLI 0.27.0: `session history` and `sprint list` on a workspace with three committed handoffs and
  a recorded sprint, `tokens trend` by sprint, agent and day (JSON and SVG), and `release readiness` on a copy of the
  toy example whose CHANGELOG is one version behind; a new host profile `trusted-geo-agents`.
- Unit tests for the three Agents panels, Release Readiness (including that `release publish` is never a copyable
  fix) and the PDF viewer's worker hand-off (once after each `ready`, never with a later open; the page waits for the
  worker text and lets it go once the worker runs). Host tests for each panel's clicks and refresh, and for the
  worker sent once over four opens of the same file and once more after the panel was hidden and shown.

## 0.6.0 (research map, 2026-11-28)

The S5 step of the roadmap to v1.0 (sprint 2026-11-28-s5, tasks N01 – N04): a **Research map** group with the
research map, the charts the CLI draws, research records and studies, and a light built-in **PDF viewer** for Open
PDF and Open Export. Tested with `bio-steward` 0.26.0 (`testedWithCli`); it still works from 0.20.6 on
(`minimumCli`), where the new panels say which CLI version they need. Not published: install the `.vsix`.

### Added
- **The Research map group** (N01, N02), a seventh group between Publication and Agents. It answers its own
  question: how do the research records connect, which figures can this project draw, and which records need
  attention? Twenty-one panels in all, in seven groups.
- **Research map** (N01), from `steward research map --format json`: the map's nodes grouped by kind (questions,
  research records, prior work, studies, benchmarks, runs, results, validations, papers, talks), newest first within
  each kind, with the CLI's state and the marks **Dead end**, **Contradicts**, **Superseded** and **Stale** in words.
  Each node opens its file (Markdown in preview). **Open Research Map** shows the SVG that
  `steward research map --format svg` draws, as an image in a webview whose CSP allows data images only, so no
  script in the SVG runs.
- **Charts** (N01), from `steward charts --format json`: one row per chart the CLI can draw, in the CLI's order
  (newest first). Opening an available chart runs its `argv` through the CLI runner, which accepts only a command
  that starts with `steward`, and shows the SVG as an image; an unavailable chart shows the CLI's reason.
- **Research Records** (N02), from `steward research list --format json`: each research record newest first by its
  date, then the highest ID, with its kind and check; a check that is INCOMPLETE, FAIL or UNKNOWN and an invalid file
  are marked
  **Needs attention**. Each row opens its file.
- **Studies** (N02), from `steward study list --format json`: each study, highest ID first (the list has no dates),
  with its status and **Fingerprint** verdict. Each row opens its file.
- **The PDF viewer** (N03): **Open PDF** (Papers) and **Open Export** (Talks, a PDF) show the file in a read-only,
  offline viewer, one tab per file and reused when the file opens again: *Page n of N*, **Fit width** (the default),
  **Fit page**, **−** and **+**. Pages are drawn as they scroll into view and released off screen. The extension host
  reads the bytes; the page has a strict nonce-bound CSP and no network source, and pdf.js runs with scripting, XFA
  and forms off. The library is `pdfjs-dist` 6.5.438 (Apache-2.0, pinned; core and worker only, loaded on the first
  PDF), named in THIRD_PARTY_NOTICES.md.
- **`bioSteward.pdf.viewer`** (N03): `builtin` (the default) or `vscode`, which hands the PDF to VS Code and the
  PDF viewer extension you installed, as 0.5.0 did.
- ⟳ and ? in the title bar of each new panel; every new panel's bundled help opens with how it helps when developing
  with agents.
- Figures for the guide, this README and the bundled help (N04): the Research map group, the map the CLI draws, and
  the PDF viewer. The help's two figures ship in the `.vsix`, so the help shows them offline.

### Changed
- `testedWithCli` is 0.26.0.
- The panels figure shows seven groups, and Overview and Results are redrawn from the 0.26.0 fixtures.

### Removed
- The 0.5.0 known limit "Open PDF needs a PDF viewer extension": the built-in viewer needs none.

### Known limits
- **The PDF viewer has no search and no text selection.** It ships pdf.js's core and worker only, so a PDF that
  relies on fonts it does not embed is drawn with substitutes, and CJK text that needs a CMap or JPEG 2000 and JBIG2
  images may not draw correctly. Set `bioSteward.pdf.viewer` to `vscode` for such a file.
- **The `.vsix` is larger:** about 0.7 MB, from about 0.2 MB in 0.5.0, almost all of it pdf.js.
- **A `.pptx` export is still revealed in the Explorer**, not opened.
- Research Records and Studies also read `steward research map --format json`, because the 0.26.0 lists give no
  file path for a valid record; a row with no path says **File unavailable** and keeps its verdict.
- The Research map group reads the CLI after it is detected and when you press ⟳, not on every file change.

### Development
- New fixtures from CLI 0.26.0: `research map` (JSON and SVG) and `charts` on both worked examples, and
  `research list`, `study list` and the record paths on a seeded workspace, with parity tests for each panel.
- Unit tests for the viewer's message protocol, CSP, page script and packaging; host tests for a fixture PDF's page
  count, the bytes unchanged, the panel disposed on close, and ten open/close cycles leaving no panel.

## 0.5.0 (to publication, 2026-11-28)

The S4 step of the roadmap to v1.0 (sprint 2026-11-28-s4, tasks W01 – W04): a **Publication** group with Path,
Papers, Review Rounds and Talks, Validation in the Direction group, and Markdown in preview by default from every
panel. Tested with `bio-steward` 0.25.0 (`testedWithCli`); it still works from 0.20.6 on (`minimumCli`), where the
new panels say which CLI version they need. Not published: install the `.vsix`.

### Added
- **The Publication group** (W01, W02), a sixth group between Direction and Agents. It answers its own question: is
  this paper or talk ready to submit or present, and where is the work on its way to publication? Seventeen panels in
  all, in six groups.
- **Path** (W02), from `steward path --format json`: each publication stage, from review back to prior work, with
  the CLI's state, summary and next step. Expand a stage for the records, contradictions and check results behind it;
  each record opens its file.
- **Papers** (W01), from `steward paper status --format json`: each paper with its venue, build state, readiness
  (each result) and submission manifest (each file not present). **Open PDF** opens the built PDF in a VS Code tab;
  nothing writes to it. **Pin** puts a paper first; pins are kept on this machine only, in VS Code's own storage,
  never in the repository and never synchronised. Pinned papers come first, then the rest newest first.
- **Review Rounds** (W02), from `steward review status --format json` and `steward review impact ROUND --format json`:
  each round newest first by its received date, with its comments, their dispositions, reasons and responses, and the
  changes since submission (the ones no comment explains are flagged). **Build Letter** runs
  `steward review letter ROUND` and shows the letter in a read-only Markdown preview.
- **Talks** (W01), from `steward talk status --format json`: each talk with its plan, export and layout checks,
  newest first. A click opens the plan; **Open Export** opens the exported deck.
- **Validation** (W03), in the Direction group, from `steward validation list --format json`: each validation record
  newest first, naming the claim, its outcome and whether the record is current or superseded. A contradicting
  outcome is marked **Contradicts claim**. Each row opens its record. **New validation…** asks for the claim, where
  it is made, the study, the method and who records it, shows the exact `steward validation new` command, and after
  your confirmation the CLI writes a planned record, which the extension opens.
- ⟳ and ? in the title bar of each new panel; every new panel's bundled help opens with how it helps when developing
  with agents.
- Figures for the guide and this README: the Publication group (Path, Papers, Review Rounds, Talks), the panels
  grouped in six groups, and Overview and Results redrawn from the 0.25.0 reports.

### Changed
- **Markdown opens in preview by default from every panel** (Muiz, 2026-11-28), including Plans (which opened the
  source before) and **Where am I?** (now shown as a preview). **Open as Text** on the row gives the source.
- The Direction group has five panels: Plans, Milestones and Drift, Decisions, Timeline, Validation.
- `testedWithCli` is 0.25.0.

### Known limits
- **Open PDF needs a PDF viewer extension.** VS Code has no built-in PDF viewer: the PDF is handed to VS Code's own
  open command, so it shows in the viewer you installed. Without one, VS Code says it cannot display the binary file.
- **A `.pptx` export is revealed in the Explorer**, not opened: VS Code cannot show it, and the extension does not
  launch an outside program. A PDF export opens in VS Code like Open PDF.
- Papers, Talks, Path, Review Rounds and Validation read the CLI after it is detected and when you press ⟳, not on
  every file change: after building a paper or exporting a talk in a terminal, refresh the panel.

### Development
- New fixtures from CLI 0.25.0 on both worked examples: `paper status`, `talk status`, `path`, `review status` and
  `validation list`, with parity tests for each panel.

## 0.4.0 (plans and time, 2026-11-28)

The S3 step of the roadmap to v1.0 (sprint 2026-11-28-s3, tasks V01 – V04): a research timeline with the CLI's
schedule chart, a Plans panel, and the items carried from S1 and S2 (Since then, task owners and stale marks, ✍ Sign
bound to the JSON item). Tested with `bio-steward` 0.24.0 (`testedWithCli`); it still works from 0.20.6 on
(`minimumCli`), where the new panels say which CLI version they need. Not published: install the `.vsix`.

### Added
- **Timeline** (V01), in the Direction group, from `steward timeline --events --format json`: every dated record
  (milestones and their moves, decisions, releases, papers and reviews, research records, sprint windows and their
  tasks) newest first, grouped by month, each opening its source file at its line. With several projects open, each
  is read with `--all-projects` and the events are merged into one timeline (an event read twice is shown once, and
  each row names its project). A project the exchange names that is not on disk gets its own row.
- **The Schedule page** (V01): the chart button in the Timeline's title bar shows the SVG the CLI draws
  (`--format svg`) as an image, so no script in it can run, with the CLI's text alternative below it as a list.
- **Plans** (V02), in the Direction group, from `steward plans --format json`: each roadmap row, release
  specification, sprint and milestone with its state, progress and drift, in the CLI's order (newest first). A row
  opens its file at its line; **Show Plan Tasks** opens its tasks as a details page; **Hand to Agent** copies the
  plan's context and `steward next --brief`. ⟳ and ? in its title bar.
- **Since then** in Today and Where am I? (V03), from `steward next`'s `since`: the commits, decisions, exchange
  items, sprint events and releases since the last session handoff, newest first. Decisions, exchange items and sprint
  events open their source file; a commit or a release shows its ID and time.
- **Tasks: owner, implementer and stale marks** (V03), from `steward task board --format json`: each task's owner,
  implementer and task window in its row and tooltip, and a stale mark with the CLI's reason (the rule `steward tidy`
  uses).
- Today words and icons for the two sprint-delegation kinds `steward next` 0.24 reports (a task waiting for the
  master's review, a task stopped by a usage limit).
- Figures for the guide and this README: Timeline, the Schedule (the CLI's own SVG), and Plans; Today, the cockpit,
  Approvals and the panels redrawn on CLI 0.24.

### Changed
- **✍ Sign binds to the JSON item** (V03). The card is built from `authorize pending --format json`: the full nonce,
  the payload's SHA-256 and the CLI's `sign_argv` / `sign_command`. After the modal (and the typed name for
  high-stakes actions) a visible terminal runs `steward authorize sign NONCE --expect-sha256 HASH --repo ROOT`, so the
  CLI refuses to sign if the payload's bytes changed after you reviewed them. The extension checks the CLI's command
  word for word before it runs it. Every U09 safeguard stays: a fresh read in the same call, one exact item of this
  project, the hash of the bytes read before and after, `strictEnv`, no text sent to a terminal, no `--yes`, no key
  read. On a CLI without `sign_argv` the card still runs `authorize sign-pending --repo ROOT`.
- The Direction group has four panels: Plans, Milestones and Drift, Decisions, Timeline (eleven panels in all).
- `testedWithCli` is 0.24.0.

### Development
- New fixtures from CLI 0.24.0: `timeline --events` (both worked examples, the cockpit workspace, and across it and its
  peer), the schedule SVG, `plans` (both worked examples, the cockpit workspace and the recorded sprint), and `next`,
  `task board` and `authorize pending` with their 0.24 fields. Run-specific values (commit IDs, another project's
  folder) are normalised; `manifest.json` says how.
- A parity test runs the Plans panel on every `plans` fixture.

## 0.3.0 (the MVP, 2026-11-27)

The first version on the roadmap to v1.0 (sprint 2026-11-28-s1, tasks E01 – E05): every panel in its full form on
CLI 0.22, grouped by job, with a refresh button, newest first, a notifications bell, Upgrade CLI and token counts that
work. Tested with `bio-steward` 0.22.0 (`testedWithCli`); it still works from 0.20.6 on (`minimumCli`), where each
panel shows what that CLI offers and says what needs a newer one. Not published: install the `.vsix`.

### Added
- **The notifications bell** (E03): a status-bar bell with the unread count, and **Notifications** at the top of
  Today, from `steward notifications --format json`. Opening the bell or the list marks what it showed as read; **Mark
  Read**, **Mark Unread** and **Mark All Read** do it by hand. Read items stay, dimmed, under the unread ones, newest
  first. Read state is kept on this machine only, by each item's ID and content hash, so an item is news again only
  when the CLI reports a change to it. Toasts only for the three urgent kinds (a gate turned not eligible, an approval
  waiting, a sprint task failed); `bioSteward.notifications.toasts` turns them off.
- **Upgrade CLI** (E03): when `steward upgrade --check --format json` finds a newer release notice on this machine
  (the extension asks nothing of the network), the bell and Overview offer it. A modal shows the exact
  `steward upgrade --repo ROOT --to VERSION` and the CLI's installer command; on your confirmation a visible terminal
  runs it, and the CLI asks before installing. When the terminal closes, the extension detects the new CLI and runs
  its contract check.
- **The full forms** (E04), from the documents CLI 0.21 / 0.22 publish (`steward interface` lists them):
  - **Today** and **Where am I?** from `steward next`: Resume, the next milestone and what blocks it, what waits on you
    and on your agents with each row's next step, what needs tidying.
  - **Tasks** from `steward task board`: the status in the CLI's words; Closed and Archived groups.
  - **Approvals** cards add scope, budget, object, who asked, peer, baseline, the CLI's payload hash and the signed
    tag from `authorize pending --format json`.
  - **Decisions** adds the open questions with their options and every decision, newest first.
  - **Milestones and Drift** adds moved dates, scope, order and changes without a decision.
  - **Sprint** adds each task's step, commits (newest first), changed files, uncommitted files and logs from
    `sprint status --format json`.
- **Token counts that work** (E04): windows come from the records (the sprint ledger, runs, the agents ledger, and the
  hand-made windows). Each task shows its total, its tokens by model (input, output, cache read, cache write) and the
  estimated cost where the CLI gives one, and says which windows and logs it covers. Where a log setting is empty, the
  panel names that agent's usual folder for the project and offers **Use this folder**, which writes only that user
  setting; nothing is read before the click. An empty panel says in one sentence which input is missing, with the
  button that fixes it.
- **Every item does something** (E02): Markdown opens in preview (with **Open as Text** and **Copy Path**), other
  files in the editor (with **Reveal in Explorer**), and a record that is not a file opens a read-only details page:
  what it is, where it comes from, what it means and the next step. Row actions per panel, among them **Hand to
  Agent**, which copies `steward check --rule … --summary`, `steward task brief … --for codex` or `steward next
  --brief`, at most 16 KiB, and says its size.
- **A refresh button (⟳) in every panel's title bar** (E01): it runs that panel's CLI commands again at once, past the
  debounce and the Sprint pacing, with a progress bar in the panel.
- Figures for the guide and this README: the panels by job, Today with the bell, and the cockpit in its full forms.

### Changed
- **Panels by job** (E01): the ten panels sit in one container, in five groups, each header named with its group:
  *Now* (Today, Approvals), *Quality* (Overview, Results), *Work* (Tasks, Sprint, Tokens), *Direction* (Milestones and
  Drift, Decisions), *Agents* (Agent Skills). Each empty state and each `?` help opens with one sentence on how the
  panel helps when developing with agents.
- **Newest first in every list** (E01): tasks by the latest change, then the ID, highest first; decisions,
  notifications, exchange items, sprints and their tasks, runs and token windows likewise; milestones the latest due
  first, while the status-bar countdown still names the nearest. The order is made from the CLI's dates and IDs.
- **"Reduced" is gone** from every string (E01). Where the installed CLI cannot give something, the row says what is
  missing and how to get it ("… needs steward 0.21 or newer: Upgrade CLI").
- `testedWithCli` is 0.22.0. Feature detection reads the interface CLI 0.21+ publishes (`interface_version` and its
  `commands` map).
- The version is 0.3.0: the roadmap to v1.0 made this release the MVP (the 0.0.x numbering was for the builds before
  it).

### Development
- `npm run cli:install` installs the pinned CLI from the release tag `v<testedWithCli>` of the enclosing repository
  (`git archive`) when it has it, and otherwise from PyPI, then the public tag; `--source local|pypi|tag` chooses one,
  and the output names the source used. `npm run fixtures` reads the same tag. The tests no longer clone the public
  repository.
- New fixtures from CLI 0.22.0: the full-form documents, a recorded sprint with stand-in agent logs for the token
  totals.

## 0.0.5 (pilot build, 2026-11-27)

### Fixed after the independent review (U09)
- **✍ Sign's terminal** gets its whole environment from the extension (`strictEnv`): a workspace's
  `terminal.integrated.env.*` settings and other extensions' environment collections no longer reach the CLI.
- **Cards are bound to one snapshot.** A card link carries the full nonce, the project index and the page's
  generation; a link of an earlier page does nothing. The handler reads the file, a fresh `authorize pending` (a
  superseded or failed read refuses) and the file again; the card's, both reads' SHA-256 must agree, and ✍ Sign needs
  exactly one queue line for the prefix, under this project's code, equal to the line the CLI prints for those bytes.
  Otherwise the card is display-only and says why (a summary over several lines, a peer's duplicate prefix, a changed
  file). The modal's action, expiry and summary come from the same read as its SHA-256.
- The modal says plainly that **the CLI's own prompt is the review of record**. Preview documents are named by the
  project's canonical folder, the full nonce and the SHA-256, so two projects of the same name never share one.
- The **payload read** checks, after the read, that `.steward`, `.steward/pending` and the file are still the same
  entries and none is a link (Node has no directory-relative open).
- **Tokens:** each log keeps the file or folder its setting named; just before the CLI starts, the file must still be
  inside it and reached without a link. The **all activity** row is marked *shared* (the logs are the machine's).
- **Tasks and Decisions** find files as the CLI lists them (no link on the way to a glob's folder, never `.git`), match
  globs as Python does (`**` stops at a line break, `?` is one code point), name a glob unmatched only when it matches
  no file, say when the search stopped at its limit, and check a file again when a row or **Open DECISIONS.md** opens
  it. A row says when **Open DECISIONS.md** opens a log other than the first one configured.
- **Tasks** shows the physical line that holds the `**Status:**` label, unchanged; the open / closed grouping uses
  R-57's rule (the value as the CLI's pattern reads it, normalised against `statuses`, then checked against `closed`)
  and is labelled a display grouping.

The cockpit, in its reduced forms: the panels of extension 0.2.0 built from what CLI 0.20.6 already prints (sprint
2026-11-27-vscode-0.2, U01 – U05, U04b, U07). Each reduced panel says "Reduced form" on its first row and names its
source on every row; its full form waits for the newer "cockpit" CLI. Tested with `bio-steward` 0.20.6.

### Added
- **Today** (reduced): what waits, and for whom, from `steward audit progress --json`, `steward timeline --json` and
  the session handoff: **Resume**, the next milestone, signatures waiting, exchange items open here, this project's
  own requests still open, sprints with open tasks and every milestone, each item as the CLI wrote it. With several
  projects open, one block per project, ordered by the counts audit progress reports.
- **Where am I?** (reduced): the same as one page, each part labelled with its source; shown once when a project is
  reopened after 3 days (`bioSteward.whereAmI.showOnReopen`, `bioSteward.whereAmI.reopenAfterDays`). **Copy as Agent
  Brief** copies it with the handoff cut to 40 lines.
- **Tasks** (reduced): every task file (the `[tasks]` table, or `development/tasks/**/*.md`) with its `Status:` line
  exactly as written, labelled *read from the file*; open first, closed ones in their own group. A file without a
  Status line shows nothing.
- **Tokens**: `steward tokens report --json` per task window and model, with a total, over the agent logs you select
  in your user settings (`bioSteward.tokens.claudeLogs`, `codexLogs`, `geminiLogs`). **Start / Done Task Window…**
  runs `steward task start` / `task done` after you confirm the exact command.
- **Approvals** (reduced, design v0.8): one card per payload line of `steward authorize pending --all-projects`, with
  the payload's SHA-256 read from `.steward/pending/<nonce>.txt` and the line as printed. **View exactly what you are
  approving** opens the payload file read-only, unchanged. **✍ Sign** re-reads the queue, shows a modal dialog
  (action, summary, expiry, hash, the exact command), asks you to type the action's name for unseal,
  freeze.confirmatory, policy.change, waive, pin.retire and amend, and only then runs the CLI's own
  `steward authorize sign-pending --repo ROOT` in a new terminal. The CLI prints the bytes and asks before each
  signature; the key's own prompt completes it. A peer's card has no buttons.
- **Decisions** (reduced): **Open DECISIONS.md** opens the log `steward.toml` names (or the CLI's default) as it is.
  The extension never creates or writes a decision.
- **Drift** (reduced): each milestone's state from `steward timeline --json` in the CLI's own words, with its days
  left or ago; nothing computed.
- A **?** help for each new panel, in `media/help/panels.md`, with a table of every panel, what it answers and what
  it reads.
- Four figures drawn by `npm run figures` from the panels' view models and the cockpit fixtures: Today, Approvals,
  the ✍ Sign steps with the modal dialog, and Tasks / Tokens / Decisions / Drift. The README and the guide
  (`docs/guides/vscode.md`, "The cockpit") show them.
- Fixtures for the reduced forms (`test/fixtures/cockpit/`), generated from CLI 0.20.6 (U01).

### Changed
- The modal dialog's and the typed-name box's words live in the view model (`signDialog`, `typedNamePrompt`), so the
  figure draws exactly what the dialog says; the dialog itself is unchanged.
- The "how it works" figure lists the new panels and says the extension never signs: your key does, in a terminal.

### Security
- Signing is the only new write path, and the extension does not sign: no code path runs the signing command
  without the modal accepted in that call, no text is typed into a terminal, the CLI's flag that skips its question
  is never built, and no key is read. The card links carry only the full nonce, a project index and the page's
  generation, and are checked against the page now shown, a fresh read of the queue and two reads of the file (U09). The Approvals webview has no scripts and enables exactly two
  command links. In Restricted Mode no new panel reads or runs anything.

## 0.0.4 (pilot build, 2026-11-26)

### Changed
- The publisher is `MuizZer07`, matching the GitHub account, so the extension ID is `muizzer07.bio-steward`
  (Muiz's decision, before any publication). Uninstall `repertoire0f1ife.bio-steward` (0.0.2, 0.0.3) before installing
  this build; VS Code treats the two IDs as different extensions.

## 0.0.3 (pilot build, 2026-11-26)

The first pilot finding, and help for each panel.

### Changed
- The setup guide ("Set up a Bio-STEWARD project") is offered only when no open folder is a Bio-STEWARD project.
  **Initialize Project** in a folder that already has a `steward.toml` now says so and offers **Run Check** and
  **Show Overview**, instead of asking for another folder.

### Added
- A **?** button on each panel (Overview, Results, Agent Skills, Sprint) opens a plain-language explanation of that
  panel: what it shows, what its words mean and when to use it. The help ships with the extension
  (`media/help/panels.md`), so it works offline.

## 0.0.2 (pilot build, 2026-11-26)

The build for the pilot in the adopting projects: everything below, after the independent review (T11) and its
fix pass (T12). Tested with `bio-steward` 0.20.6.

### Added
- Freshness (S1): *fresh* right after a run, *stale* within about a second of a project file change (no check is
  run), *unknown* when the extension cannot tell (a report found at start-up, a change during the run). File
  watchers only downgrade; `.steward/` and git's bookkeeping are not watched. A CLI version change makes the
  report stale. Problems are tagged "from a stale report" / "from a freshness-unknown report".
- Several projects in one window (S2): every workspace folder with a `steward.toml` is a project with its own
  runs, report, watcher, countdown and Problems; the views and the status bar follow the active editor's project;
  **Select Project…**.
- Countdown (S3): the next milestone in the status bar, from `steward timeline --json`, with what blocks it in the
  tooltip and every milestone on click (**Show Milestones**).
- Resume (S4): **Resume: Show the Last Session Handoff** opens the `[session] handoff` file as a read-only document,
  its text unchanged.
- `bioSteward.report.location = auto` follows VX5 (S10): `.steward/report.json` when git ignores it, otherwise the
  extension's storage. Decided by one read-only `git check-ignore` with `core.fsmonitor`, hooks and the untracked
  cache forced off, on its own allow-list. It is the only git command the extension runs.
- At start-up, the report last written at the report location is shown, marked *unknown*.
- Copy for agent (S5): **Copy Summary for Agent** puts the CLI's own `steward check --summary` text on the clipboard,
  unchanged, followed by the command that re-checks it and the text's size in bytes. From a result's context menu
  it copies `steward check --rule R-xx --summary` instead. Nothing is written and nothing goes to a terminal.
- Agent Skills (S7): an **Agent Skills** view lists the skill folders R-60 names and the known harness folders
  (`.agents/skills`, `.claude/skills`) as they are on disk (a folder, a link and its target, a pointer file, or
  missing), with the folders each holds, and the R-60 `skills.copies` result with its codes (linked, copy, drift, …)
  as the CLI reports them. **Install Agent Skills…** picks the folders (the first holds the copy, the others link)
  and kits, shows the `steward init --skills … --dry-run` plan unchanged, and runs it after a confirmation that
  shows the exact command; a plan that would create nothing new, or reach outside the project, is blocked. The CLI
  never edits `steward.toml`, so the view says to add the `[skills]` table it prints (**Copy Table**).
  **Check Skills** re-checks R-60 as a partial run.
- Scoped re-check (S8): **Run Check for Area…** (`steward check AREA …`) and **Run Check for Rule…**
  (`steward check --rule R-xx`, also from a result's context menu). The report is a partial run: its gates read
  NOT EVALUATED BY THIS RUN, the status bar keeps the last full verdict, marked stale, and the report is written to
  the extension's storage, never to the shared `.steward/report.json`. A scope the CLI rejects (exit 64) is
  reported and changes nothing.
- Live sprint view, minimal (S9; design v0.4 VX22): a **Sprint** view shows each running sprint of the active
  project, read only from its sprint file and its ledger (`development/sprints/<id>.toml` / `.jsonl`), never git:
  every task in the dispatcher's order with its state in the CLI's words (READY · ORDER NEEDED, RUNNING 12 min,
  DONE, …; the states the view derives, such as READY and BLOCKED, are labelled as derived), the minutes used of
  its wall limit, its branch, and, once it ends, each done-command with its exit code and the commit the ledger
  records; then the last ten events. Commits and changed files during a task come in a later release, from the
  CLI. The status bar shows `▶ T01 12 min · 1/12` while a task runs. Three notifications: a task finished (done
  or failed), a task waits for an order, the watchdog stopped a task (`steward run exited 124`). **Copy Order
  Command** puts `steward sprint go ID TASK` on the clipboard; the view orders, starts and writes nothing, calls no
  model, and reads again at most once a second when a watched file changes. A ledger line that is not an entry is
  shown as *unreadable*, and every surface then marks the states *incomplete* (no notification is sent from
  them); the hash chain is the CLI's to verify. In Restricted Mode it reads nothing.
- `bioSteward.check.onSave` (off by default): a save runs **Run Check** for its project 2 s after the last save, one
  run at a time per project; a save under `.steward/` or `.git/` never does; trusted workspaces only.
- The Marketplace icon (`icon.png`, 128 px): the view container's shield.
- The README rewritten around five figures (the Overview and status bar, Results, the status bar state by state,
  how the extension works, freshness) and the guide page `docs/guides/vscode.md` in the doc site.
- `npm run figures` draws those figures from the extension's own view model and the fixture reports, so each shows
  what the extension draws for that report; they are drawings, not screenshots, and say so. `-- --verify` compares
  the committed SVGs, and the unit suite runs that comparison. The PNGs are made with `rsvg-convert` when it is on
  `PATH`.

### Changed
- With a CLI newer than 0.20.6, the extension says so ("CLI newer than tested") but works as it does on 0.20.6:
  Explain, Agent Skills, Initialize Project and freshness do not yet use the newer CLI. Their richer forms arrive
  in a later release, once the CLI offers them (requests C1 – C8).
- Each check writes its report to a private file; only a check that exits 0 – 3 with a valid report replaces the
  saved report (atomically), only a newer check's report replaces an older one, and a cancelled or failed check
  leaves the saved report as it was (T11-05).
- The sprint file is validated as the pinned CLI validates it (window order, cycles, `max_parallel` 1 – 16, unknown
  fields, adapters, done-commands), and ledger entries before they are folded. The TOML reader refuses a trailing
  comma in an inline table, a table redefined after a dotted key and invalid calendar dates, and bounds nesting
  (T11-04). A timeline gate without a readable verdict is shown as *unavailable* (T11-09).
- `npm run package` gives the same `.vsix` bytes for the same commit: it sets `SOURCE_DATE_EPOCH` to the commit
  time of `HEAD`, which `vsce` uses for every zip entry. `npm run package -- --twice` builds twice and fails if the
  two differ. It still never publishes.

### Security
- Hardening (T09): a host test shows Restricted Mode makes no CLI call, also through direct commands; workspace
  values of machine settings are ignored; a saved report reached through a link that leaves its folder is not read;
  report text is rendered as plain text; a host test with networking blocked shows the extension makes no network
  connection (VS Code's own built-in connections are counted apart). Activation to an interactive sidebar took
  about 73 ms on macOS arm64.
- The independent review's fixes (T12): the live sprint view's three git reads (`status`, `log`, `diff`) are
  removed, because `git status` could start a filter program defined in the repository's own config (T11-01) and
  object reads could fetch (T11-02). `git check-ignore` now runs with `PATH`, `HOME` and `GIT_CONFIG_NOSYSTEM=1`
  only; a test shows a repository's `filter.*.clean` and `filter.*.process` programs never run during it. Sprint
  files are read through one descriptor, without following links or blocking, up to a size limit, as valid UTF-8,
  with bounded work per refresh (T11-03). The two confirmation-gated **Review command and confirm…** links of Init
  Preview and Skills Preview are a documented exception to the read-only webview-link rule; a host test shows each
  of the three webviews enables exactly its one command and escapes CLI and repository text (T11-08).

## 0.0.1 (alpha.1)

### Added
- The extension's scaffold: manifest (workspace trust limited, activation on `steward.toml`, the settings),
  toolchain, `npm run cli:install` for the pinned CLI (`bio-steward` 0.20.6), and the unit and host test suites.
- `npm run fixtures`: the test corpus (reports of both worked examples and their seeded faults) and the copy of the
  report schema, generated from the pinned CLI and its release tag; `--verify` checks the committed copies.
- The verdict views (M3, M4): the Overview and Results trees in a Bio-STEWARD view container, and the status bar
  for the gate set by `bioSteward.gate`, built by pure view models from the validated report. A scoped run never
  changes a gate badge. Commands **Run Check**, **Show Overview**, **Group Results By…** and **Re-detect CLI**;
  explicit empty states (Restricted Mode, CLI not found, no report, unreadable output, …). Unit tests check every
  displayed number against every fixture report; host tests run the pinned CLI on a fresh copy of the GEO example.
- File findings in Problems (M5), with reported locations, gate tags and related evidence. The Explain view (M6)
  opens from a problem code, a result's context menu or **Explain Rule…**, and shows the CLI's explanation.
