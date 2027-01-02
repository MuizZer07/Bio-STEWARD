# Works with, does not replace

Bio-STEWARD is the **process layer**. Your tools do the analysis; Bio-STEWARD keeps what they did checkable.

```mermaid
flowchart TB
  subgraph Do["Do the science"]
    S[Analysis skill libraries]
    W[Nextflow · Snakemake]
    T[Experiment trackers]
  end
  subgraph Keep["Keep it checkable"]
    B[Bio-STEWARD<br/>contracts · runs · studies · papers · approvals]
  end
  subgraph Store["Keep the bytes"]
    V[DVC · DataLad · git-annex]
  end
  Do --> Keep
  Store --> Keep
```

| You use | For | With Bio-STEWARD |
|---|---|---|
| **Agent skill libraries for science** (collections of bioinformatics and scientific skills for Claude Code, Codex and other agents) | running the analyses | they do the work; `steward run` records it, study records keep its inputs and references, the paper kit ties its numbers to results |
| **Nextflow, Snakemake** | workflows | run a pipeline under `steward run`; record its outputs in a study record; `steward diff run` compares reruns |
| **DVC, DataLad, git-annex** | large data | `steward storage record` cross-checks their pointers; study records fingerprint the files a study uses |
| **Experiment trackers** | metrics and dashboards | keep using them; the benchmark contract fixes what is compared before the results exist |
| **LaTeX, Quarto, Pandoc** | papers and talks | PaperKit and PresentationKit check numbers, figures, venue rules and citations |
| **GitHub Actions, pre-commit** | CI | the [GitHub Action and hooks](guides/integrations.md) run the same gate |
| **Google Colab** | long jobs on a rented machine | you sign once for files, hours and cost; [the job runs there](guides/colab.md) and the result comes back checked |
| **DESeq2 in R** | read counts | an optional [second check](guides/reproduce-a-paper.md) beside the Python recipe |
| **MCP clients** | agents reading project state | `steward mcp` serves the read-only checks |
| **VS Code** (and editors that install from Open VSX) | where you and your agent work | the [Bio-STEWARD extension](guides/vscode.md) shows the gate, Problems and rule explanations from the installed CLI; no AI, no network |

**Where the border is.** Bio-STEWARD is not a workflow engine, an experiment tracker or a general analysis package. It has three small recipes of its
own (expression arrays, RNA read counts, gene sets) to [find a paper's numbers again](guides/reproduce-a-paper.md) or to
[answer a question](guides/answer-a-question.md), and it can [download public data](guides/public-data.md) and record what it got. They start
from tables: for raw reads, use your own pipeline and take its numbers in.
