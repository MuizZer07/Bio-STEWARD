---
hide:
  - toc
---

![Bio-STEWARD](assets/logo-wordmark.svg){ width="420" }

# Bio-STEWARD

![Your agents do the science; Bio-STEWARD keeps it checkable](assets/hero.svg)

<p class="tagline"><b>Bio-STEWARD: Scientific Toolkit for Engineering, Workflow Assurance, Reproducibility, and
Development</b><br>The engineering and integrity layer for agentic computational biology. Your agents move fast. Your
science stays checkable.</p>

Cite it: [doi:10.5281/zenodo.24548977](https://doi.org/10.5281/zenodo.24548977) (every version; see
[CITATION.cff](https://github.com/MuizZer07/Bio-STEWARD/blob/main/CITATION.cff)).

AI agents now write the code, run the analysis and draft the paper. They are fast, and they make mistakes that look right.
Bio-STEWARD checks their work against rules you set, asks for your signature before the steps that matter, and keeps the record.
It checks files, never the science: a PASS means your files agree with the rules you declared.

## Start here: ask your assistant
In a repository with Bio-STEWARD installed, say to your coding agent (Claude Code, Codex, Cursor or similar):

> Run the using-steward skill.

The agent runs `steward check`, reads the result and tells you what is ready and what is not. Everything in this guide
is something your agent can do for you; the commands are shown so you can check it.

![steward check catching a leaked donor, a changed input and contaminated LLM test cases](assets/demo.svg)

## Watch: can you spot the three mistakes?
[![Watch on YouTube: Your AI Agent Made 3 Mistakes. Can You Spot Them? (1 minute)](https://raw.githubusercontent.com/MuizZer07/Bio-STEWARD/main/editors/vscode/media/readme/video.png)](https://youtu.be/mqwIC_NfBwI)

More videos and Shorts on AI and biology: [Artificially Scientific](https://www.youtube.com/@ArtificiallyScientific) on YouTube, a channel Muiz Khan makes
for fun. Fact stays fact, and fiction is labelled as fiction.

## Install
```bash
pipx install bio-steward                                                   # a development tool, from PyPI
# or pinned to a release tag: pipx install "git+https://github.com/MuizZer07/Bio-STEWARD.git@v1.8.1"
steward init --skills .agents/skills                                       # configuration, templates and skills
steward check --summary
```
It is never a runtime dependency of your project.

| | Where |
|---|---|
| The CLI | [PyPI: bio-steward](https://pypi.org/project/bio-steward/) |
| The VS Code extension | [Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward) · [Open VSX](https://open-vsx.org/extension/MuizZer07/bio-steward) · [the guide](guides/vscode.md) |
| Source, releases, issues | [GitHub: MuizZer07/Bio-STEWARD](https://github.com/MuizZer07/Bio-STEWARD) |
| Videos | [YouTube: Artificially Scientific](https://www.youtube.com/@ArtificiallyScientific) |
| Cite it | [doi:10.5281/zenodo.24548977](https://doi.org/10.5281/zenodo.24548977) |

## Find a paper's numbers again, or answer your own question
![A made-up paper: two of its numbers come back, one only with a setting that the paper does not state, one differs](assets/study-page.svg)

The plan is fixed before any result, the settings that a paper leaves open are tried too, and a fixed rule decides. Start with
[a paper's numbers](guides/reproduce-a-paper.md) or [a question of your own](guides/answer-a-question.md).
Not sure which tool fits? [The Hangar](guides/hangar.md) looks at your project and suggests.

## Sign from anywhere, and let long jobs run
![The agent sends a link, you read the request and use Face ID, the code goes back through the chat and Steward checks it](assets/phone-signing.svg)

When publishing a release, opening held-out data or going past a spending limit goes through Steward, it needs [your signature](guides/sign-on-your-phone.md): read the request on your phone or Mac and use Face ID
or Touch ID. Sign once for a long job, and it can run on [Google Colab](guides/colab.md) while your computer rests.

## Who it is for

<div class="grid cards" markdown>

-   :material-dna:{ .lg .middle } **Computational biologists**

    ---

    Reanalyse public data with every accession, annotation release and tool version on record, and know which
    papers go stale when an input changes.

    [:octicons-arrow-right-24: Keep the research record](guides/research-records.md)

-   :material-chart-scatter-plot:{ .lg .middle } **ML-in-biology researchers**

    ---

    Benchmarks fixed before results, donor and study leakage checked, LLM test sets dated against each model's
    cutoff.

    [:octicons-arrow-right-24: Plan a benchmark](guides/benchmark.md)

-   :material-robot-outline:{ .lg .middle } **AI engineers building research agents**

    ---

    Runs under limits, signed approvals agents cannot forge, spend guards, sprints and automatic
    [delegation to other agents](guides/delegation.md).

    [:octicons-arrow-right-24: Single-project governance](guides/single-project.md)

-   :material-account-group-outline:{ .lg .middle } **Lab leads and PIs**

    ---

    Decisions, reviews and dead ends on record; a Progress Audit and a timeline to the next deadline; one process
    across all the lab's projects.

    [:octicons-arrow-right-24: Multi-project governance](guides/multi-project.md)

</div>

## What it catches
| | Failure | Caught by |
|---|---|---|
| 🧪 | a split that leaks donors, patients or studies | benchmark contract, R-45, R-49 |
| 🔢 | a number in the abstract that no longer matches its result file | values registry, R-10, R-40 |
| 🧬 | a re-downloaded series that silently changed | study records, R-75 |
| 🤖 | LLM test cases public before the model's stated training cutoff | `[llm_eval]`, R-78 |
| 📚 | a citation that resolves to another paper | citation records, R-77 |
| 🔒 | a held-out set read early, a protocol changed after results | freeze and seal, R-35 – R-39 |
| 🧬 | a gene symbol that a spreadsheet turned into a date | data contracts, R-83 |
| 🧭 | decisions, reviews and dead ends lost in a chat | research records, R-76 |

## Where next
- [Upgrade to 1.0](upgrading-to-1.0.md) and [what 1.0 promises](stability.md): commands, JSON documents, exit codes,
  configuration keys and rule IDs keep their meaning until 2.0; the two deprecated forms and their replacements.
- [What leaves your computer](guides/what-leaves-your-computer.md): every way out, and how to avoid it.
- [Make a short video](guides/video.md) from an idea or a result, with Steward Cuts.
- See the agents' work over time: [release readiness](guides/release.md#release-readiness-one-checklist-before-you-tag),
  [token trends](guides/tokens.md#see-the-trend-0270), [sprint history](guides/sprint.md#browse-sprint-history) and
  [handoff history](guides/single-project.md#read-session-handoff-history).
- [Map the research record](guides/research-map.md): questions, studies, runs, results, validations and
  papers in one graph, drawn as an SVG; [the chart index](guides/charts.md) lists every chart the CLI draws.
- [Delegate to other agents](guides/delegation.md): set up a master and workers, with automatic fallback on usage limits.
- [Recipes](recipes.md): the common jobs, step by step.
- [Quick start](quickstart.md), then the [worked example](worked-example.md).
- [Works with](works-with.md): skill libraries, workflow engines, data versioning.
- [What a PASS does not mean](concepts.md#what-a-pass-does-not-mean).
