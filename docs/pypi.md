<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/docs/assets/logo-wordmark.png" alt="Bio-STEWARD" width="420"></p>

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/docs/assets/hero.svg" alt="Your agents do the science; Bio-STEWARD keeps it checkable" width="100%"></p>

# Bio-STEWARD

Release 1.8.1.

**Scientific Toolkit for Engineering, Workflow Assurance, Reproducibility, and Development:** the engineering and
integrity layer for agentic computational biology. Your agents move fast; your science stays checkable.

[![PyPI](https://img.shields.io/pypi/v/bio-steward?label=PyPI&color=1d7a4e)](https://pypi.org/project/bio-steward/)
[![VS Code extension](https://img.shields.io/badge/VS%20Code-Marketplace-0b6f72)](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24548977.svg)](https://doi.org/10.5281/zenodo.24548977)

**AI agents now write the code, run the analysis and draft the paper. They are fast, and they make mistakes that look right.**
`steward` checks their work against rules you set, asks for your signature before the steps that matter, and keeps the record.
It runs on your own computer, with any coding agent. 98 rules in plain code; no AI judges the result. It comes with 31 portable
Agent Skills, a GitHub Action, pre-commit hooks and a Claude Code plugin.

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/docs/assets/demo.svg" alt="steward check catching a leaked donor, a changed GEO input and contaminated LLM test cases" width="92%"></p>

## Watch: can you spot the three mistakes?

<p align="center"><a href="https://youtu.be/mqwIC_NfBwI"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/video.png" alt="Watch on YouTube: Your AI Agent Made 3 Mistakes. Can You Spot Them? (1 minute)" width="72%"></a></p>

More videos and Shorts on AI and biology: [Artificially Scientific](https://www.youtube.com/@ArtificiallyScientific) on YouTube, a channel Muiz Khan makes
for fun. Fact stays fact, and fiction is labelled as fiction.

## Does that paper's number come back?

New in 1.8.0. Start with a paper and its public data. Your agent lists the numbers with their sentences, and you look at them and at the samples. The plan is fixed before any result, one command runs it, also with the settings that the paper leaves open, and one page shows each printed number beside the one found. It also takes a question of your own, and answers yes, no, or "the data cannot say"; finding nothing is a "no" only if a result that is already known does come out. It takes tables (expression arrays, RNA read counts) and gene sets, not raw reads. For mouse data named MC38 it looks up [which of the four tumours of that name](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/reproduce-a-paper.md#which-tumour-is-it) they hold. [A paper's numbers](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/reproduce-a-paper.md) · [your own question](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/answer-a-question.md).

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/docs/assets/study-page.svg" alt="A made-up paper: two of its numbers come back, one only with a setting that the paper does not state, one differs" width="80%"></p>

## Long jobs on Google Colab, while your computer rests

Approve a long job once, and Steward runs it on Google Colab, on a CPU machine or a GPU. If a machine ends, the next one goes on from the state saved on your computer. You set the most hours and units before it starts. Tried for real: a six-hour job, approved once, ran on three machines one after another, and no finished step was lost. [How to connect it](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/colab.md).

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/docs/assets/colab-long-jobs.svg" alt="You approve once, up to several Colab machines work one after another, the state is saved on your computer, and the result comes back checked" width="92%"></p>

## Sign from your phone or your Mac

An agent that needs your approval sends you a link. You read exactly what you approve, on your iPhone or your Mac, and use Face ID or Touch ID. On the computer where the agent waits, the page brings the signature back by itself (new in 1.8.0); from a phone you paste a code. Steward checks it against that one request and stores an ordinary signature. One passkey can serve all your projects. [How it works](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/sign-on-your-phone.md).

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/docs/assets/phone-signing.svg" alt="The agent sends a link, you read the request and use Face ID, the code goes back through the chat and Steward checks it" width="92%"></p>

Long runs can wait in a queue. In the evening, `steward runs tonight` shows what is ready, and only what you approve can start.

## Safe to leave running

- **Several agents at once:** tasks with your yes before the start and a review by another agent ([how](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/delegation.md)).
- **Limits:** a run stops at the memory, time, hang or disk limit you set, and jobs on one computer wait for a free slot ([how](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/rtc.md)).
- **While you are away:** questions wait in one list, and a debrief says what happened ([how](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/unattended-sprints.md)).

## What it catches
| Failure | Caught by |
|---|---|
| A split that leaks donors, patients or studies | benchmark contracts (R-45, R-49) |
| A number in the abstract that no longer matches its result file | the paper's values registry (R-10, R-40) |
| A re-downloaded dataset that silently changed | study records (R-75) |
| LLM test cases public before the model's stated training cutoff | `[llm_eval]` (R-78) |
| A citation that resolves to another paper | citation records (R-77) |
| A held-out set read early, a protocol changed after results | freeze and seal with signed approvals (R-35 – R-39) |
| A paid API loop running overnight | the spend guard (R-34) |
| Reviews, decisions and dead ends lost in a chat | research records (R-76) |

Not sure what you need? `steward hangar` (new in 1.8.0) looks at your project and suggests [the tools that would help](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/hangar.md).

## Get Bio-STEWARD
| | Where |
|---|---|
| **The CLI** (`steward`, this package) | `uv tool install bio-steward` or `pipx install bio-steward` |
| **The VS Code extension** (the verdict, results and cockpit panels in the editor) | [Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward) · [Open VSX](https://open-vsx.org/extension/MuizZer07/bio-steward) |
| **Source, releases, issues** | [GitHub: MuizZer07/Bio-STEWARD](https://github.com/MuizZer07/Bio-STEWARD) |
| **Videos** | [YouTube: Artificially Scientific](https://www.youtube.com/@ArtificiallyScientific) |
| **Cite it** | [doi:10.5281/zenodo.24548977](https://doi.org/10.5281/zenodo.24548977) |

<p align="center"><img src="https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/overview.png" alt="Bio-STEWARD for VS Code: the Preflight section with the gate verdict, counts and results, and the status bar" width="88%"></p>

## Quick start
```bash
pipx install bio-steward
cd your-research-repo
steward init --skills .agents/skills
steward check --summary
```
Then ask your coding agent: **"Run the using-steward skill."**

A PASS means your files agree with the rules you declared; it does not establish that a result holds. Bio-STEWARD is
a development tool, never a runtime dependency.

**Private by default:** [what leaves your computer, and when](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/guides/what-leaves-your-computer.md).

**Links:** [documentation](https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/index.md) ·
[VS Code extension](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward) ·
[changelog](https://github.com/MuizZer07/Bio-STEWARD/blob/main/CHANGELOG.md) ·
[source](https://github.com/MuizZer07/Bio-STEWARD) · MIT licence; one table in it is partly CC BY 4.0, see THIRD_PARTY_NOTICES.md
