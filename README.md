<h1 align="center">
  <img src="docs/assets/logo-wordmark.svg" alt="Bio-STEWARD" width="460">
</h1>

<p align="center">
  <b>Scientific Toolkit for Engineering, Workflow Assurance, Reproducibility, and Development</b> <!-- lint: allow (the name) --><br>
  <i>The engineering and integrity layer for agentic computational biology.</i>
</p>

<p align="center">
  <a href="https://github.com/MuizZer07/Bio-STEWARD/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/MuizZer07/Bio-STEWARD/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="version" src="https://img.shields.io/badge/version-1.8.1%20stable-1d7a4e">
  <a href="https://pypi.org/project/bio-steward/"><img alt="PyPI" src="https://img.shields.io/pypi/v/bio-steward?label=PyPI&color=1d7a4e"></a>
  <a href="https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward"><img alt="VS Code extension" src="https://img.shields.io/badge/VS%20Code-Marketplace-0b6f72"></a>
  <a href="https://www.youtube.com/@ArtificiallyScientific"><img alt="YouTube: Artificially Scientific" src="https://img.shields.io/badge/YouTube-Artificially%20Scientific-4b4fd8?logo=youtube&logoColor=white"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.11%2B-0b6f72">
  <a href="https://doi.org/10.5281/zenodo.24548977"><img alt="DOI" src="https://zenodo.org/badge/DOI/10.5281/zenodo.24548977.svg"></a>
  <img alt="licence" src="https://img.shields.io/badge/licence-MIT-1d7a4e">
  <img alt="tests" src="https://img.shields.io/badge/tests-5000%2B-1d7a4e">
  <img alt="agent skills" src="https://img.shields.io/badge/Agent%20Skills-31-a6550f">
  <img alt="rules" src="https://img.shields.io/badge/deterministic%20rules-98-1d2330">
</p>

<p align="center">
  <a href="#-quick-start">Quick start</a> ·
  <a href="docs/index.md">User guide</a> ·
  <a href="docs/capabilities.md">Checks, commands and skills</a> ·
  <a href="docs/guides/vscode.md">VS Code extension</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="#-cite">Cite</a>
</p>

**AI agents now write the code, run the analysis and draft the paper. They are fast, and they make mistakes that look right.**
Bio-STEWARD is a command-line tool that checks their work against rules you set, asks for your signature before the steps that
matter, and keeps the record. It runs on your own computer, with any coding agent.

<p align="center">
  <img src="docs/assets/hero.svg" alt="Your agents do the science; Bio-STEWARD keeps it checkable" width="100%">
</p>

## 🔎 1. It catches the mistakes that look right
One command, `steward check`, reads the files and records that your project declares. It says what is wrong, where, and which rule found it.
The rules are plain code; no AI judges the result.

<p align="center"><img src="docs/assets/demo.svg" alt="steward check catching a leaked donor, a changed GEO input, and test cases published before the model's stated cutoff" width="92%"></p>

| | What goes wrong | How it is caught |
|---|---|---|
| 🧪 | **The same donor is in training and test** | donor numbers are compared across the splits you declare |
| 🔢 | **The abstract says 0.91, the result file says 0.87** | each number that you link to its result file is compared with it |
| 🧬 | **A downloaded dataset silently changed** | inputs have fingerprints, and the papers that use them are named |
| 📚 | **An AI made up a citation** | each DOI or PMID is looked up once and its title compared (optional) |
| 🤖 | **The LLM may have seen the test cases in training** | the date of each case is compared with the model's stated cutoff |

[All 98 rules](docs/reference/rules.md) · [the full list of what it offers](docs/capabilities.md)

## 🧬 2. Does that paper's number come back? Will your question hold?
Start with a paper and its public data. Your agent lists the numbers, each with the sentence it comes from; you look at them and at the samples. The plan is fixed **before** any result. Then one command runs it, also with the settings that the paper leaves open, and one page shows what was printed, what was found, and a verdict.

<p align="center"><img src="docs/assets/study-page.svg" alt="A made-up paper: two of its numbers come back, one comes back only with a setting that the paper does not state, one differs" width="80%"></p>

| | You ask | You get |
|---|---|---|
| 📄 | **"Can I find this paper's numbers again?"** | *matches*, *close*, *only with a setting the paper does not state*, *differs*, or *not comparable* |
| ❓ | **"Does this drug lower those genes?"** | *yes*, *no* or *the data cannot say*, by a rule that was fixed first. Finding nothing is a *no* only if a result that is already known does come out |
| 🔀 | **"What if I use a stricter cut-off?"** | each number and verdict before and after; the plan's own verdict stays |

It takes **tables** (expression arrays, RNA read counts) and gene sets, in Python; DESeq2 in R as a second check if you want it. For read counts it compares donors who gave a sample with and without the drug with themselves, if you name them. It cannot start from raw reads;
numbers from your own analysis can be taken in. **Tried on four published papers:** in none did every number come back at the first setting.
[A paper's numbers](docs/guides/reproduce-a-paper.md) · [your own question](docs/guides/answer-a-question.md) · [which of the four mouse tumours named MC38 is it?](docs/guides/reproduce-a-paper.md#which-tumour-is-it) · [are my read files usable?](docs/guides/reproduce-a-paper.md#are-the-read-files-usable)

## ✍️ 3. The important steps need your signature
Opening held-out data, changing a frozen protocol, going past a spending limit, publishing a release: when these go through Steward, an agent can ask, but only you can
sign. It sends you a link, you read exactly what you approve on your phone or Mac, and use Face ID or Touch ID. If your agent waits for it on the same computer, the page brings the signature back by itself. A "yes" in a chat never counts as a signature.

<p align="center"><img src="docs/assets/phone-signing.svg" alt="The agent sends a link, you read the request and use Face ID, the code goes back through the chat and Steward checks it" width="92%"></p>

**Long jobs, too:** sign once for the files, hours and cost, and let a job work on Google Colab. If it saves its own state, it goes on when a machine is lost: a six-hour job ran on three machines one after another.

[Sign on your phone](docs/guides/sign-on-your-phone.md) · [lock a plan, protect held-out data](docs/guides/integrity.md) ·
[what leaves your computer](docs/guides/what-leaves-your-computer.md) (the checks run locally) ·
[Google Colab](docs/guides/colab.md) · [overnight runs](docs/guides/overnight-runs.md) · [several agents at once](docs/guides/delegation.md)

## 🚀 Quick start
```bash
uv tool install bio-steward              # or: pipx install bio-steward
cd your-research-repo
steward init --skills .agents/skills     # Claude Code: --skills .claude/skills. Look first: --dry-run
steward check --summary
```
Then tell your coding agent: **"Run the using-steward skill."** It runs the checks, reads the result and tells you what is ready.
A new project has few checks at first: [switch on those for your work](docs/guides/adopt-existing.md). For the papers and questions of section 2, add `--kits core,research`.

**No project at hand?** Try it on a public Parkinson's disease dataset, then [break it on purpose](examples/biology-geo/):
```bash
steward example biology my-example && cd my-example && steward check --summary
```

| Result | Meaning |
|---|---|
| 🟢 **PASS** | the rule held |
| 🔴 **FAIL** | a rule is broken, or a file is malformed |
| 🟡 **INCOMPLETE** | something required is missing |
| ⚪ **UNKNOWN** | it could not be checked; never counted as a pass |
| ➖ **NOT_APPLICABLE** | the rule does not apply to your project |

## 🧰 What else is in it
**Not sure what you need?** `steward hangar` looks at your project and suggests at most three tools that would help here, shows which ones you use, and explains each on one screen ([the Hangar](docs/guides/hangar.md)).

| | |
|---|---|
| ✍️ **Writing** | papers whose numbers follow the results, submission checks, slides, a plain-language story of your project ([paper](docs/guides/paper.md), [talk](docs/quickstart-talk.md)) |
| 🗂️ **Records** | failed results, reviews, decisions, and [what an incident elsewhere means for you](docs/guides/research-records.md) |
| 🤝 **Several agents** | tasks with a yes before the start and a review by another agent ([how](docs/guides/delegation.md)) |
| 🔌 **Your own agent** | `steward check --format json`, `steward interface`, and a read-only server, `steward mcp` ([JSON](docs/ci.md#discover-json-output)) |

## 📦 Get Bio-STEWARD
| | Where |
|---|---|
| 🐍 **The CLI** (`steward`) | [PyPI: bio-steward](https://pypi.org/project/bio-steward/) |
| 🧩 **The VS Code extension** | [Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward) · [Open VSX](https://open-vsx.org/extension/MuizZer07/bio-steward) (VSCodium, Cursor) |
| 🤖 **For agents and CI** | 31 [Agent Skills](docs/capabilities.md) · [Claude Code plugin](plugin/) · [GitHub Action](action.yml) · [pre-commit hooks](.pre-commit-hooks.yaml) |
| 🗂️ **Source and releases** | [GitHub: MuizZer07/Bio-STEWARD](https://github.com/MuizZer07/Bio-STEWARD) · [releases](https://github.com/MuizZer07/Bio-STEWARD/releases) |

The extension shows the CLI's results where you work, so install both.

<p align="center"><img src="editors/vscode/media/readme/overview.png" alt="Bio-STEWARD for VS Code: the Preflight section with the gate verdict, the counts and the results, and the status bar" width="80%"></p>

## 🎬 Watch: can you spot the three mistakes?
<p align="center"><a href="https://youtu.be/mqwIC_NfBwI"><img src="editors/vscode/media/readme/video.png" alt="Watch on YouTube: Your AI Agent Made 3 Mistakes. Can You Spot Them? (1 minute)" width="66%"></a></p>

Made with Claude Opus 5.6 and **Steward Cuts**, the video maker that is part of Bio-STEWARD: your idea in, a finished short out, on your own
computer ([how to start](docs/guides/video.md)). More on [Artificially Scientific](https://www.youtube.com/@ArtificiallyScientific).

## ⚠️ What a PASS does not mean
- Your files agree with the rules you declared. That does not make a result true, a method new or a benchmark unbiased.
- **Only what goes through `steward` is enforced** ([where the border is](docs/guides/enforcement.md)). A process that detaches from `steward run`, a paid call
  made directly to a provider, or a commit made with hooks skipped is outside its view.
- **An approval is only as strong as your key.** Keep it away from agents, and pin the trust root outside the repository
  ([docs/ci.md](docs/ci.md)).

More: [concepts](docs/concepts.md) · [principles](docs/principles.md) · [works with your other tools](docs/works-with.md)

## 🔒 What 1.0 promises
Bio-STEWARD is **stable**: commands, JSON documents, exit codes, settings and rule IDs keep their meaning until 2.0. The full
contract is in [docs/stability.md](docs/stability.md); older projects start with [the upgrade guide](docs/upgrading-to-1.0.md).

## 📝 Cite

If you use Bio-STEWARD in your work, please cite it. GitHub's **Cite this repository** button gives the same entry, from [CITATION.cff](CITATION.cff):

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

> **Status: stable, latest release `v1.8.1`.** Tested (5000+ tests on macOS, and on Linux with Python 3.11 and
> 3.13). The CLI is on [PyPI](https://pypi.org/project/bio-steward/), the extension on the
> [VS Code Marketplace](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward). See the [changelog](CHANGELOG.md).

**Licence:** MIT; the table behind the tumour lookup also holds calls of others under CC BY 4.0 ([who](THIRD_PARTY_NOTICES.md)). Issues and ideas are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).
