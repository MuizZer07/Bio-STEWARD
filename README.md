<h1 align="center">
  <img src="docs/assets/logo-wordmark.svg" alt="Bio-STEWARD" width="460">
</h1>

<p align="center">
  <b>Scientific Toolkit for Engineering, Workflow Assurance, Reproducibility, and Development</b> <!-- lint: allow (the name) --><br>
  <i>The engineering and integrity layer for agentic computational biology.</i>
</p>

<p align="center">
  <a href="https://github.com/MuizZer07/Bio-STEWARD/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/MuizZer07/Bio-STEWARD/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="version" src="https://img.shields.io/badge/version-1.7.0%20stable-1d7a4e">
  <a href="https://pypi.org/project/bio-steward/"><img alt="PyPI" src="https://img.shields.io/pypi/v/bio-steward?label=PyPI&color=1d7a4e"></a>
  <a href="https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward"><img alt="VS Code extension" src="https://img.shields.io/badge/VS%20Code-Marketplace-0b6f72"></a>
  <a href="https://www.youtube.com/@ArtificiallyScientific"><img alt="YouTube: Artificially Scientific" src="https://img.shields.io/badge/YouTube-Artificially%20Scientific-4b4fd8?logo=youtube&logoColor=white"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.11%2B-0b6f72">
  <a href="https://doi.org/10.5281/zenodo.24548977"><img alt="DOI" src="https://zenodo.org/badge/DOI/10.5281/zenodo.24548977.svg"></a>
  <img alt="licence" src="https://img.shields.io/badge/licence-MIT-1d7a4e">
  <img alt="tests" src="https://img.shields.io/badge/tests-3000%2B-1d7a4e">
  <img alt="agent skills" src="https://img.shields.io/badge/Agent%20Skills-30-a6550f">
  <img alt="rules" src="https://img.shields.io/badge/deterministic%20rules-98-1d2330">
</p>

<p align="center">
  <a href="#-get-bio-steward">Get it</a> ·
  <a href="docs/index.md">User guide</a> ·
  <a href="#-bio-steward-for-vs-code">VS Code extension</a> ·
  <a href="docs/capabilities.md">What it offers</a> ·
  <a href="docs/quickstart.md">Quick start</a> ·
  <a href="docs/works-with.md">Works with</a> ·
  <a href="docs/principles.md">Principles</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="CONTRIBUTING.md">Contributing</a> ·
  <a href="SECURITY.md">Security</a>
</p>

> **Your agents move fast. Your science stays checkable.** Bio-STEWARD (Scientific Toolkit for Engineering, Workflow
> Assurance, Reproducibility, and Development) is a small command-line tool (`steward`, on
> [PyPI](https://pypi.org/project/bio-steward/)), a [VS Code extension](#-bio-steward-for-vs-code) that shows its
> verdict in the editor, 30 portable [Agent Skills](https://agentskills.io/), a [GitHub Action](action.yml),
> [pre-commit hooks](.pre-commit-hooks.yaml) and a [Claude Code plugin](plugin/). It keeps a deterministic record of
> what was planned, run, frozen, found and claimed, and refuses the controlled operations (runs, unsealing, spend,
> policy changes) that you did not approve. **Everything it offers** (the agents it works with, its 30 skills by kit,
> its commands and its 98 rules) is on one page: [docs/capabilities.md](docs/capabilities.md).
>
> **Using Bio-STEWARD in your work? Please cite it:** [doi:10.5281/zenodo.24548977](https://doi.org/10.5281/zenodo.24548977)
> (BibTeX and details under [Cite](#-cite)).

<p align="center">
  <img src="docs/assets/hero.svg" alt="Your agents do the science; Bio-STEWARD keeps it checkable" width="100%">
</p>

<p align="center"><img src="docs/assets/demo.svg" alt="steward check catching a leaked donor, a changed GEO input and contaminated LLM test cases" width="92%"></p>

## 🎬 Watch: can you spot the three mistakes?
<p align="center"><a href="https://youtu.be/mqwIC_NfBwI"><img src="editors/vscode/media/readme/video.png" alt="Watch on YouTube: Your AI Agent Made 3 Mistakes. Can You Spot Them? (1 minute)" width="72%"></a></p>

**This video was made with Claude Opus 5.6 and Steward Cuts**, the video maker that is part of Bio-STEWARD. Give it your idea, say
yes to the script, and the finished short is made on your own computer. You can use it from anywhere you work: the Claude desktop
app, Claude Code, the ChatGPT desktop app, Codex or a terminal. [How to start](docs/guides/video.md).

More videos and Shorts on AI and biology: [Artificially Scientific](https://www.youtube.com/@ArtificiallyScientific) on YouTube, a channel Muiz Khan makes
for fun. Fact stays fact, and fiction is labelled as fiction.

## 📦 Get Bio-STEWARD
| | Where | Install |
|---|---|---|
| 🐍 **The CLI** (`steward`) | [PyPI: bio-steward](https://pypi.org/project/bio-steward/) | `uv tool install bio-steward` (or `pipx install bio-steward`) |
| 🧩 **The VS Code extension** | [Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward) · [Open VSX](https://open-vsx.org/extension/MuizZer07/bio-steward) (VSCodium, Cursor) | search **Bio-STEWARD** in the Extensions view, or `code --install-extension MuizZer07.bio-steward` |
| 🗂️ **Source, releases, issues** | [GitHub: MuizZer07/Bio-STEWARD](https://github.com/MuizZer07/Bio-STEWARD) · [releases](https://github.com/MuizZer07/Bio-STEWARD/releases) | `uv tool install "git+https://github.com/MuizZer07/Bio-STEWARD.git@v1.7.0"` |
| 🎬 **Videos** | [YouTube: Artificially Scientific](https://www.youtube.com/@ArtificiallyScientific) | [the first video (1 minute)](https://youtu.be/mqwIC_NfBwI) |
| 📑 **Cite it** | [Zenodo: doi:10.5281/zenodo.24548977](https://doi.org/10.5281/zenodo.24548977) (every version) | [BibTeX below](#-cite) |

The extension reads what the CLI writes and decides nothing itself, so install both: the CLI does the checking,
the extension shows it where you work.

## 🧩 Bio-STEWARD for VS Code
The verdict, every result and the rule behind it, in the editor: an **Overview** and **Results** with Problems on the
files they name, and **cockpit** panels for what waits for you (signatures to give, open tasks, token costs,
decisions, deadlines, papers and the research map). No AI inside, no network, no telemetry; in an untrusted
workspace it runs nothing. Get it from the
[Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward); the guide is
[Bio-STEWARD in VS Code](docs/guides/vscode.md).

<p align="center"><img src="editors/vscode/media/readme/overview.png" alt="Bio-STEWARD for VS Code: the Overview panel with the gate verdict, the counts and the results, and the status bar" width="88%"></p>

## ☁️ Long jobs on Google Colab, while your computer rests
New in 1.7.0. Approve a long job once, and Steward runs it on [Google Colab](https://colab.research.google.com/), on a CPU machine or a
GPU. Colab may take a machine away after a few hours, so Steward keeps the job's saved state on your computer and goes on with the next
machine by itself. You set the most hours and units before it starts. Steward never buys units.

<p align="center"><img src="docs/assets/colab-long-jobs.svg" alt="You approve once, up to several Colab machines work one after another, the state is saved on your computer, and the result comes back checked" width="92%"></p>

**Tried for real:** a six-hour statistics job, approved once with a passkey, ran on **three machines, one after another**. It took 5 h 57 min and
0.47 Colab units, and no finished step was lost. We calculated 3 of its 40 results again on a laptop: identical.

Good to know: the job has to save its own state, and a Colab CPU machine can be much slower than your laptop. `steward compute options` compares
both for your job, and you choose. Without Colab, everything else works the same. [How to connect it](docs/guides/colab.md).

## 📱 Sign from your phone
An agent works on while you are out, and then it needs your approval. It sends you a link. You read exactly what you
approve on your iPhone, use Face ID, and paste a code back. Steward checks the code against that one request. A "yes"
in a chat never counts, and your key stays in your own keychain, behind Face ID. New in 1.4.0:
[Sign on your phone](docs/guides/sign-on-your-phone.md).
New in 1.6.0: one passkey for all your projects, on your Mac too, and the signing link comes first wherever Steward asks.

<p align="center"><img src="docs/assets/phone-signing.svg" alt="The agent sends a link, you read the request and use Face ID, the code goes back through the chat and Steward checks it" width="92%"></p>

**Long runs wait for tonight.** `steward runs add` keeps a long run for later. In the evening, `steward runs tonight`
shows what is ready, what fits side by side and how long it takes. Only what you approve can start, once
([Overnight runs](docs/guides/overnight-runs.md)).

## 🔎 What it catches
| | Failure | How Bio-STEWARD catches it |
|---|---|---|
| 🧪 | **A split that leaks donors, patients or studies** | the benchmark contract fixes splits before results; group, ID and time overlap are checked (R-45, R-49) |
| 🔢 | **A number in the abstract that no longer matches the result file** | every reported number comes from a values registry tied to result files (R-10, R-40) |
| 🧬 | **A re-downloaded GEO series that silently changed** | study records fingerprint inputs and name every paper that cites a stale study (R-75) |
| 🤖 | **LLM test cases that were public before the model's training cutoff** | test cases dated against each model's stated cutoff (possible exposure, not proof of training); a study in tuning *and* test fails; no self-judging (R-78) |
| 📚 | **A citation an AI made up** | each DOI or PMID resolved once and its title recorded; a mismatched title fails (R-77, optional) |
| 🔒 | **A held-out set read too early, a protocol changed after results** | freeze and seal; amendments and unsealing need your signed approval (R-35 – R-39) |
| 💸 | **A paid API loop running overnight** | the spend guard refuses calls past the cap or your signed budget (R-34) |
| ⚖️ | **A claim a later experiment contradicted, still in the paper** | validation records are never edited; a current contradiction stays listed, and a paper that still states the claim is flagged (R-90) |
| 🧭 | **Decisions, reviews and dead ends lost in a chat** | research records: literature reviews, novelty maps, gaps and dead-end reviews, dated and checked (R-76) |

**The principle:** deterministic checks wherever possible; agentic reasoning wherever necessary; human judgment
wherever required.

## 🚀 Quick start
```bash
uv tool install bio-steward                  # from PyPI; or: pipx install bio-steward
# and in VS Code: the Bio-STEWARD extension (Marketplace), to see the verdict in the editor
cd your-research-repo
steward init --skills .agents/skills         # scaffold; never overwrites. Claude Code: --skills .claude/skills
steward check --summary
```
Then just ask your coding agent: **"Run the using-steward skill."** It runs the checks, reads the result and tells you
what is ready. It is a development tool, never a runtime dependency. Pinning in a requirements file:
`bio-steward==1.7.0`, or a tag of the public repository: `bio-steward @
git+https://github.com/MuizZer07/Bio-STEWARD.git@v1.7.0`.

**Try it on real data** (0.20.0): a public GEO series, GSE7621 (Parkinson's disease substantia nigra, 25 samples),
fetched with its checksum, its samples checked, a pre-written analysis run, its tables and paper numbers traced:
```bash
steward example biology my-example && cd my-example && steward check --summary
```

| Break it on purpose | The check says |
|---|---|
| 🧬 a spreadsheet turns a gene symbol into `7-Sep` | ❌ R-83: a gene symbol that looks like a date, row and column |
| 🧪 one sample's `control` becomes `Control` | ❌ R-75: a value not allowed for `condition` |
| 📄 the paper stops naming GSE7621 | ⚠️ R-85: the data-availability statement does not name GSE7621 |
| 🔁 the analysis threshold changes and is re-run | ❌ R-75 results changed · ❌ R-10 the paper's numbers no longer match |
| 💾 one byte of the downloaded matrix changes | ❌ R-75: differs from the sha256 recorded at fetch |

The synthetic [toy benchmark](examples/toy-expression-benchmark/) (contract, prior-work record, LaTeX preprint and
Beamer talk, committed fully built) shows the benchmark and paper kits:
`steward check --final --summary --repo examples/toy-expression-benchmark`.

## 🧩 Two halves: agentic engineering and research
<table>
<tr>
<th width="50%">🤖 Agentic engineering</th>
<th width="50%">🔬 Research and development</th>
</tr>
<tr valign="top">
<td>

- **Runs under limits**: `steward run` stops a whole process tree at memory, time, hang (no CPU progress) or disk
  limits and records the run in a hash-chained ledger.
- **Signed approvals**: spend, unsealing, amendments and policy changes are git tags signed with *your* SSH key;
  an agent can prepare one but never sign it.
- **Spend guard**, **supervised sprints**, **session handoffs**.
- **Delegation**: one master agent and its workers (`steward agents setup`); a task given to `auto` goes to the first
  worker that can run, moves on when a usage limit stops it, and waits for the master's review.
- **Dispatch briefs**: `steward task brief TASK --for codex|gemini|claude` turns a task into a self-contained
  prompt for another agent.
- **Many projects, one process**: requests and release notices between repositories, one constitution.
- **Release integrity**: manifests, distribution audits, pinned-dependency retirement.

</td>
<td>

- **Benchmark contracts**: splits, baselines and metrics fixed before results; leakage checked or declared.
- **Study records**: data accessions and fingerprints, genome and annotation releases, database versions, tools,
  and the papers each study feeds.
- **Research records**: literature reviews, novelty maps, gaps and flaws, dead-end reviews.
- **LLM-evaluation hygiene**: contamination by date, studies kept apart, frozen prompts, no self-judging.
- **PaperKit and PresentationKit**: numbers and figures from results; venue rules; talks within what the stage
  supports.
- **Freeze and seal**: protocols, cohorts and held-out data, changed only with your signature.

</td>
</tr>
</table>

```mermaid
flowchart LR
  A[Plan<br/>contract · study record] --> B[Run<br/>limits · ledger]
  B --> C[Evidence<br/>diff · impact · charts]
  C --> D[Paper & talk<br/>values · figures · citations]
  D --> E{Gate}
  E -- ELIGIBLE --> F[Release · submit]
  E -- blocking --> A
  R[Research records<br/>reviews · novelty · dead ends] -.-> A
  H((You)) -. signed approvals .-> B
  H -. decisions .-> E
```

## 📏 How it reports
Every check returns one of five statuses; a separate **gate** decides whether you are ready.

| Status | Meaning |
|---|---|
| 🟢 **PASS** | The declared rule held |
| 🔴 **FAIL** | A rule is violated, or an input is malformed |
| 🟡 **INCOMPLETE** | Something required is missing or marked `TBD` |
| ⚪ **UNKNOWN** | It could not be evaluated. It is never counted as a pass. |
| ➖ **NOT_APPLICABLE** | The configuration says the rule does not apply |

The same files always give the same verdict: the report's `verdict` object is byte-identical between runs (the
envelope also carries the time it was made, `created`, so compare `verdict`). `--summary` lists every non-PASS result and
nothing else, and never cuts one; `steward report FILE --rule R-xx` shows one rule's
evidence.

## Safe to leave running

The run watchdog supervises resource limits, and sprint worktree modes isolate changes. Coworker blackouts and Resource Traffic Control show cleared permits, holding jobs and ground stops. `steward sprint resume` resumes recorded work, and `steward freeze --supersede` changes a frozen design only with the appropriate authorization. Each release is checked by public CI before it is published.

![Unattended sprints, execution envelope and decision inbox](docs/assets/unattended-sprints.svg)

[Worked example: a 75-second playback of a seeded fault, with RTC board schematic](docs/assets/rtc-demo.svg).

The researcher controls availability, execution envelopes and release clearance. The cockpit's RTC board, Preflight, Clearances and research story read the same records as the CLI. [Enforcement boundaries](docs/guides/enforcement.md) · [Adopt in an existing project](docs/guides/adopt-existing.md).

## 🪙 Token cost, measured
Steward says what it costs a coding agent to read (measured on 1.3; a token is about
three quarters of a word):

| What the agent reads | Size |
|---|---|
| Always loaded: the AGENTS block and the core kit's skill descriptions | ~390 words (100 + 290) |
| `steward check --quiet` when nothing needs attention | 14 words |
| `steward check --summary` (a new project / the worked example) | 250 / 196 words (previous measurement) |
| `steward check --summary` (1.3 candidate measurement fixture) | 202 words |
| `steward next --brief` (same fixture) | 23 words |
| `steward check` (everything, for a human) | ~940 – 1,040 words |

Skills load their full text only when a task needs them; `--summary` lists every result that needs action and
nothing else, and never cuts one. `steward outline` lists a file's functions or sections with line ranges, when you
want one part of a large file. No token saving is claimed: in 1.3's trial the guidance to read less did not lower
tokens per task, so it was not shipped.
`steward tokens report` shows what your own sessions cost per task, and `steward tokens profile` shows where the
context went (reading files, searching, commands, re-reads), from your agents' own logs.

## 🧰 Kits and skills
| Kit | Skills | For |
|---|---|---|
| **core** | using-steward, task-lifecycle, benchmark-contract, prior-work-grounding, signature-and-attribution, negative-results, run-estimate, no-paid-tests, change-impact, red-team-review, container-release, dependency-upgrade | every project |
| **paper** | paper-kit, number-crosscheck, figures-and-tables, manuscript-drafting, manuscript-review, submission-readiness | manuscripts |
| **talk** | presentation-planning, presentation-building, presentation-review | talks |
| **video** (1.5) | video-ideas, video-planning, steward-cuts, video-review | short research videos, from an idea to a finished file: claims, numbers, captions and your own review |
| **research** | research-review | literature reviews, novelty, gaps, dead ends |
| **manage** | progress-audit | "Progress Audit" |
| **licence** | licence-compliance | dependency licences and third-party notices |

Install only the kits you use (`steward init --skills DIR --kits core,research`): agents preload every installed
skill's description, so each kit has a word budget checked in CI. Skills follow the open Agent Skills format and work
with any agent that reads `SKILL.md` or `AGENTS.md`.

## 🤝 Works with, does not replace
Bio-STEWARD is the process layer. It does not run analyses, track experiments, orchestrate workflows or write papers
for you; it downloads public data only through `steward data fetch`, to record where the data came from. Use it alongside **analysis-skill libraries** (they do the science; Bio-STEWARD
checks it), workflow engines (Nextflow, Snakemake), data versioning (DVC, DataLad), experiment trackers and LaTeX,
Quarto or Pandoc. See [docs/works-with.md](docs/works-with.md).

## 🔒 What 1.0 promises
Bio-STEWARD is **stable** from 1.0. Until 2.0, what scripts, CI jobs and agents read keeps its name and meaning:

| | Stays fixed until 2.0 |
|---|---|
| ⌨️ | every command and option `steward interface --format json` lists |
| 🧾 | every `steward.<name>/0.1` JSON document: its fields and their types (new fields are optional) |
| 🚦 | every exit code `steward interface` publishes (0, 1, 2, 3, 64, 65, 70, 73, 75, 77, 78, 124, 130), [each with its meaning](docs/stability.md) |
| ⚙️ | every `steward.toml` key (a renamed key keeps its old name as an alias) |
| 📏 | rule IDs, never reused, and each rule's default severity, never raised |

Two forms are deprecated and go in 2.0: the legacy `--json` option (use `--format json`) and `[validation]
require_validated` (use the gate field). Each prints one notice on standard error. The full contract:
[docs/stability.md](docs/stability.md); the steps from 0.20 or later: [docs/upgrading-to-1.0.md](docs/upgrading-to-1.0.md).

## ⚠️ What the checks do not mean
- A PASS means your files agree with the rules you declared. It does not establish the truth of a result, that a method
  is new, or a benchmark is unbiased.
- **Enforcement covers only what goes through `steward`.** A process that detaches from `steward run`, a paid call
  made directly to a provider, or a commit made with hooks skipped is outside its view. Such bypasses are detected
  later where a record makes that possible, and are stated as limits otherwise.
- **Approvals are only as strong as the trust root and the key.** Pin the trust root outside the repository
  (`steward authorize pin`, or in CI `STEWARD_TRUST_BASELINE` and `STEWARD_TRUST_SIGNERS`); keep approval keys away
  from agents. Step by step: [docs/ci.md](docs/ci.md).
- **A recorded hash names the bytes; it does not keep them.** A study record shows that an input changed; retrieving
  the old one is its retrieval note's job.
- **Leakage checks cover declared identifiers, groups and times**; contamination checks cover declared publication
  dates and the providers' stated cutoffs. Other kinds are *declared* in the contract, recorded and not verified.
- **The MCP server is read-only.** Approvals, runs, spend and anything that writes stay on the CLI.

<details>
<summary><b>📋 Commands</b></summary>

| Command | Purpose |
|---|---|
| `steward init [--for GOAL] [--paper] [--talk NAME] [--video NAME] [--skills DIR --kits …]` | Scaffold the configuration, templates and skills; never overwrites |
| `steward example biology DIR` | A real public GEO series, checked end to end, to try it on |
| `steward check [AREA…] [--rule R-xx] [--final] [--summary] [--output FILE]` | Evaluate the rules (read-only); `--rule` shows one rule with every detail |
| `steward report FILE [--format md\|text\|summary] [--rule R-xx]` | Render a saved report |
| `steward next` / `tidy` / `notifications` / `decisions` | Where you left off, what changed since the last handoff and what waits; what is stale; one feed of what changed; decisions and open questions |
| `steward interface --format json` | Every JSON command, its schema and the exit codes, for CI and agents; the frozen 1.0 surface, with each deprecated form marked |
| `steward upgrade --check [--online]` / `--to VERSION` | The newest known CLI and the exact install command; install after confirming |
| `steward issue` / `issues inbox` | Report a toolkit defect through the exchange, screened, with no network call |
| `steward run [limits] [--slot] [--input/--output/--metrics] -- CMD` | Controlled execution with a run record |
| `steward diff run A B` / `diff runs [--svg FILE\|-]` / `diff impact` | Repeatability; runs side by side and charted (`--svg -` prints the chart to standard output); change impact |
| `steward data fetch SOURCE:ACCESSION --study ID` | Download public data (GEO, ENA/SRA, ArrayExpress, Zenodo, URL) and record its provenance |
| `steward study new\|add-input\|list\|show\|fingerprint` | Study records: inputs, conventions, samples, references, tools, results, papers |
| `steward research map [--format text\|json\|svg]` | The research map: questions, research records, studies, benchmarks, runs, results, validations, papers and talks, with the references between them; dead ends and contradictions stay in, marked |
| `steward research new\|list` | Literature reviews, novelty maps, gaps, dead-end reviews |
| `steward agents setup\|status` | Find the installed agent CLIs and write `[delegation]` (master, workers, `on_limit`) after confirming; who can run now |
| `steward task brief\|template\|dispatch [--to auto]` | Dispatch briefs for Codex, Gemini, Claude, Muse Code or any agent; run one headless with Codex, Antigravity or Muse Code, or the first worker that can run |
| `steward session history [--limit N]` / `--show COMMIT` | Every committed handoff, newest first: its state, tests, next steps and open decisions, and the commits, tasks and decisions added since the one before; `--show` prints one handoff as committed, read-only |
| `steward sprint serial -- CMD…` | Run a command under the serial lock (the sprint's own, or one for the repository), so only one display host runs at a time |
| `steward sprint close ID` | Close a sprint: record the stop, write the report and record `closed`; refused while a task runs |
| `steward sprint list` | Sprint history, newest first: each sprint's window, tasks by state, agents, merged, accepted and reworked counts, report, elapsed time and whether it is closed |
| `steward sprint accept\|rework ID TASK` | The master's review of a worker's task: mark it done, or send it back with a note |
| `steward agents attempt\|score\|event\|list` | Who attempted each task and who scored it (`[agents] may_score`), estimates, milestones; newest first |
| `steward compare record` | Two pipelines side by side: agreement and every disagreement |
| `steward tokens trend [--by sprint\|agent\|day] [--claude\|--codex\|--gemini FILE] [--format text\|json\|svg]` | The token totals over time, by sprint, agent or day, from the `[tokens]` logs or the ones named; a count a log does not record is named, never shown as zero; the SVG draws the bars |
| `steward tokens report\|check` | Token use per task, from the agents' own logs, with sprint tasks, runs and each worker's attempts counted from their records |
| `steward licence inventory\|notices` | Licence governance: dependencies, copied code, notices |
| `steward path` | The project's path to publication in eight stages (prior work to review), each with its state, its records and its next step; `[path] hide` leaves a stage out |
| `steward review new\|status\|link\|impact\|letter` | Review rounds: one file per reviewer comment with its disposition and response; what changed since the submitted manifest, each unexplained change flagged (R-91, advisory); the response letter |
| `steward validation new\|list\|show` | Validation records of claims, newest first, never edited; a current contradiction stays listed (R-90); `[gates.<name>] require_validated` makes a gate require them |
| `steward paper status\|values\|displays\|citations\|manifest` | Each paper's readiness and built PDF, and the inputs changed since the saved submission manifest; values registry, display lock, citation record, submission manifest |
| `steward talk status\|plan\|prefs\|values\|export` | Each talk's plan, export and layout checks; talk planning and export |
| `steward video plan\|values\|package\|measure\|review\|status\|ideas\|idea` | A short video's plan, numbers, description draft, finished files and human review, and a private list of ideas; it renders nothing |
| `steward-cuts new\|script\|look\|preview\|make\|setup\|mcp` | **Steward Cuts**, part of Bio-STEWARD (`uv tool install --with-executables-from bio-steward-cuts "bio-steward[video]"`): an idea, a story, a case or a result becomes a finished short on your computer, after your yes to the script |
| `steward authorize pin\|prepare\|sign\|verify\|pending\|sign-pending` | Signed human approvals, now or later; `pending --format json` gives each waiting payload its exact `sign` command |
| `steward benchmark splits\|results CONTRACT` | Split overlaps; the results matrix |
| `steward freeze` / `amend` / `seal` / `unseal` / `integrity status\|access` | Research integrity; who may use a dataset for what |
| `steward spend check\|record\|status` | Spend guard |
| `steward docs init\|build` | A documentation site for your project, with charts and study cards |
| `steward charts` | The SVG charts the CLI draws for the project, each with the exact command that prints it and whether it is available yet |
| `steward plans` | Every plan (roadmap rows, release specifications, sprints, milestones) with its state, progress and drift, each at its file and line; newest first |
| `steward timeline [--events [--format svg] [--all-projects]]` | Deadlines; every dated record on one time axis, newest first, and the schedule as an SVG |
| `steward sprint …` / `audit progress` | Supervised sprints, the Progress Audit |
| `steward exchange …` / `constitution` | Requests and release notices between projects; the constitution |
| `steward release readiness [VERSION]` | One checklist for the next release (versions, CHANGELOG, gate, schemas, sprints, findings, clean tree, tag, last public release, notices), each item with its fix; advisory, signs and tags nothing |
| `steward release publish\|status\|go-public` | Publish releases to a public repository, development private (model A) |
| `steward stranger-test brief\|record` | A newcomer's first hour with a release, by an agent that has never seen it |
| `steward release …` / `pins …` / `storage …` / `hooks install\|status` / `session …` / `channel` / `mcp` | Release integrity, pinned dependencies, storage, git hooks (`status` says which are Steward's and executable), handoffs, install channels, the read-only MCP server |

</details>

<details>
<summary><b>📐 Rules (98)</b></summary>

| Area | Rules |
|---|---|
| Configuration and planning | R-01 config · R-02 – R-04 benchmark contract · R-05, R-06 prior-work record · R-07 private-term and controlled-access scan |
| Paper | R-08 spec and venue · R-09 placeholders · R-10 values · R-11 figures and tables · R-12 build log · R-13 venue rules · R-14 citations · R-15 consistency · R-77 citation records (optional) · R-85 data availability |
| Talk | R-21 – R-29: plan, stage, claim ceiling, numbers, limitations, structure, figures, visual checks, wording |
| Video | R-16 plan · R-17 claims, sources and stage ceiling · R-18 numbers, shown and spoken · R-19 on-screen labels · R-20 disclosures · R-30 captions · R-97 finished files · R-98 human review |
| Runs, approvals, spend | R-31 ledger · R-32 run records · R-33 policy baseline · R-34 spend |
| Research integrity | R-35 – R-39: frozen sets, dataset roles, sealed use, decisions, contract frozen before its first run |
| Benchmark | R-45 splits · R-46 dataset hashes · R-47 results · R-48 comparison provenance · R-49 leakage · R-67 power · R-78 LLM evaluation |
| Studies, data and models | R-75 study records (inputs, conventions, samples, confounding, reference preflight) · R-76 research records (advisory) · R-83 table data contracts (identifiers, statistics) · R-84 pipeline comparisons (advisory) · R-86 model records · R-92 shared reference snapshots match byte for byte · R-93 not behind a superseded snapshot (advisory) |
| Licences | R-79 declared licence · R-80 dependencies · R-81 copied code · R-82 provenance hints (advisory) |
| Review and story | R-91 review rounds (advisory) · R-94 the project's story is current (advisory) · R-95 figure quality (advisory) · R-96 research draft (advisory) |
| Evidence and release | R-40 claim map · R-41 prior-work links · R-42 release integrity · R-43 independent review · R-44 runtime fingerprint · R-87 stranger test (advisory) · R-90 validation records (advisory) |
| Process and projects | R-50 – R-74: storage, constitution, exchange, sessions, tasks, changelog, branches, skills, agents, stages, frozen sets, containers, dependencies, docs, milestones, sprints, pins · R-88 tidying (advisory) · R-89 delegation's agents installed (advisory) |

Every rule: `steward explain R-xx`. The full reference: [docs/reference/rules.md](docs/reference/rules.md).

</details>

## 📖 Documentation
- [The user guide](docs/index.md): quick starts, recipes, guides, concepts and the rule reference.
- The worked examples: [a public GEO series, checked end to end](examples/biology-geo/) and
  [the toy benchmark](examples/toy-expression-benchmark/), stage by stage.
- [CONSTITUTION.md](CONSTITUTION.md): one process for the toolkit and every project that adopts it.
- [What it offers](docs/capabilities.md): the agents, skills, commands and rules on one page.
- [What 1.0 promises](docs/stability.md) and [the upgrade to 1.0](docs/upgrading-to-1.0.md): the stable contract,
  and the deprecated forms with their replacements.
- The project develops in a private repository under its own process; each release is published here with its
  [changelog](CHANGELOG.md) entry, including what the independent reviews of that release found.

## 📝 Cite

If you use Bio-STEWARD in your work (a study, a benchmark, a paper, a thesis, or a pipeline built with it), please
cite it. GitHub's **Cite this repository** button gives the same entry, from [CITATION.cff](CITATION.cff):

> Khan, M. *Bio-STEWARD: Scientific Toolkit for Engineering, Workflow Assurance, Reproducibility, and Development.*
> Zenodo. [doi:10.5281/zenodo.24548977](https://doi.org/10.5281/zenodo.24548977)

```bibtex
@software{bio_steward,
  author    = {Khan, Muiz},
  title     = {{Bio-STEWARD: Scientific Toolkit for Engineering, Workflow Assurance, Reproducibility, and Development}},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.24548977},
  url       = {https://github.com/MuizZer07/Bio-STEWARD}
}
```

The DOI above always resolves to the latest version; each release also has its own DOI on its Zenodo page.

## 🛠️ Development
```bash
pip install -e ".[dev]"
pytest -q
python tools/lint_language.py            # wording rules for the toolkit's own text
python tools/measure_footprint.py --check
tools/ci_local.sh                        # the same checks in Linux containers, on a clean export of HEAD
```

> **Status: stable, latest release `v1.7.0`.** Tested (3000+ tests on macOS, and on Linux with Python 3.11 and
> 3.13). The CLI is on [PyPI](https://pypi.org/project/bio-steward/), the extension on the
> [VS Code Marketplace](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward). Commands, JSON documents, exit codes, configuration keys and rule IDs
> keep their meaning until 2.0 ([docs/stability.md](docs/stability.md)). See the [changelog](CHANGELOG.md).

**Licence:** MIT. Issues and ideas are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).
