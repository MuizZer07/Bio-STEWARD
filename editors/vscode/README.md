<img src="icon.png" alt="Bio-STEWARD shield" width="64">

# Bio-STEWARD for VS Code

Release 1.8.0.

Keep research work checkable and monitor running work inside VS Code and jump straight to the files that need attention: a gene
symbol a spreadsheet turned into a date, a data table missing a required column, a record a paper still needs.
Start with **Quick setup**; you add checks for your own project as you go.
The same sidebar tells you what needs you today, what work is open and what waits for your approval.

![The Bio-STEWARD sidebar after a first check: Today says two check problems need attention, Checks names them, Work shows tasks in review or blocked, and the status bar says 2 problems](media/readme/sidebar.png)

## Watch: can you spot the three mistakes?

[![Watch on YouTube: Your AI Agent Made 3 Mistakes. Can You Spot Them? (1 minute)](media/readme/video.png)](https://youtu.be/mqwIC_NfBwI)

## Get started in three steps

**You need** desktop VS Code 1.100 or newer and Python 3.11 or newer. On Windows, open the project in WSL. Remote SSH
and dev containers work: install the tool in the VS Code terminal connected to your project. Browser-only workspaces
(vscode.dev, github.dev) are not supported.

### 1. Install the command-line tool

Bio-STEWARD's checks run in a small command-line tool on your machine. Use the installer you already have:

```sh
uv tool install bio-steward          # with uv
pipx install bio-steward             # with pipx
python3 -m pip install bio-steward   # with pip
```

Or open the Bio-STEWARD shield in the Activity Bar and choose **Install the Bio-STEWARD command-line tool** in
**Today**: it puts the command for your installer in a terminal, and **Re-detect** finds the tool when it finishes.
If it is still not found, set `bioSteward.cliPath` in your user settings to the full path of the `steward` program.

### 2. Set up your project

Open your project folder and trust the workspace. In **Today**, choose **Set up this project**, then **Quick setup**.
You see the files it will add before anything is written. It adds only files that are missing and never edits your
code or data.

### 3. Run your first check

Choose **Run your first check** in **Today**, or **Run Check** in the **Checks** toolbar. **Checks** opens with the
result in a sentence and the problems first. Click a problem to open the file at the line it names.

![Checks after a full check: a gene symbol that a spreadsheet turned into a date blocks the project, and clicking the problem opens results/top_genes.tsv at the reported line](media/readme/checks.png)

## What else you see

The cockpit uses these views:

| View | Answers |
|---|---|
| **Today** | What needs me now? |
| **Preflight** | Is the declared gate GO or NO-GO? |
| **Work** | Which tasks are in review, blocked or due? |
| **RTC Board** | Which permits are cleared, holding or stopped? |
| **Clearances** | Is a request waiting for my signature? (Only if your project uses signed approvals.) |
| **Papers & Talks** | Did the paper build, and are the slides exported? |
| **Hangar** | Which tool would help in this project, and what else can Steward do? (CLI 1.8.0) |

![Papers & Talks: the paper with its built PDF, readiness and submission manifest, and the talk with its exported slides](media/readme/publication.png)

**More tools…** opens plans, Timeline, decisions, research records and more, one at a time in the
bottom panel. **Where am I?** and **Prepare release** (a checklist of what still blocks a release) open as editor tabs.
**Open Research Story** and **Open Researcher Debrief** open local record-based views. Worker Availability lists coworker availability and blackouts.

There are 19 views. Tokens has a collapsed Trend section for measured usage over time. Group By is in the Tokens title bar. Timeline shows milestones and drift above the history. Work has a collapsed Past sprints section. Empty sections are hidden.

The [full guide](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/vscode.md) shows every view and tool.

## Safe by design

- **Local only.** No network requests, no telemetry, no AI calls.
- **Nothing runs in an untrusted workspace.** In Restricted Mode the extension runs no project commands.
- **You decide every change.** Setup, replies and skill installs ask before they write. Checks save their reports
  automatically.
- **Signing stays with you.** **Sign in terminal** shows the exact request first, then opens a visible terminal where
  you sign that one request with your own key. **Sign with passkey** (CLI 1.4.0) opens the signing page in your browser
  instead: you sign there with Face ID, your fingerprint or a security key and paste the code back.
- **The command-line tool decides every result**; the extension only shows it.

## Settings you may want

| Setting | Default | What it does |
|---|---|---|
| `bioSteward.check.onSave` | `false` | Run a check shortly after you save a project file. |
| `bioSteward.notifications.toasts` | `true` | Show pop-ups for urgent items (a check starts failing, an approval waits, a task fails). |
| `bioSteward.cliPath` | empty | The full path of the `steward` program, if it is not found by itself (user settings only). |

## Requirements

- The Bio-STEWARD command-line tool, `bio-steward` 1.0.0 or newer. Version 1.1 or newer lets you reply to messages
  from other projects without leaving VS Code.
- VS Code 1.100 or newer on the desktop, including Remote SSH, WSL and dev containers.

## Links

- [Full VS Code guide](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/vscode.md)
- [The command-line tool on PyPI](https://pypi.org/project/bio-steward/)
- [Changelog](CHANGELOG.md)
- [Videos on YouTube: Artificially Scientific](https://www.youtube.com/@ArtificiallyScientific), a channel on AI and biology that Muiz Khan makes for fun
- [Cite Bio-STEWARD · DOI 10.5281/zenodo.24548977](https://doi.org/10.5281/zenodo.24548977)
- [MIT licence](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
- [Source, releases and issues](https://github.com/MuizZer07/Bio-STEWARD)
- Listing: [Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward).

[Worked example: a seeded biological data fault and the RTC board](../../docs/assets/rtc-demo.svg) (recorded CLI timings, illustrative editor layout).
