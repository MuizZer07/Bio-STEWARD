# What leaves your computer

Bio-STEWARD has no account, no server of its own and no usage data. `steward check`, `init` and `report` work without a
network. **Some commands do connect**, each one because you or your coding agent ran it. They are all on this page.

```mermaid
flowchart LR
  S["steward on your computer"] --> L["check · init · report<br/>next · paper values · freeze"]
  S --> A["task dispatch · sprint"] --> AI["the company of<br/>the coding agent"]
  S --> C["runs on Colab"] --> G["Google"]
  S --> P["release publish · preview"] --> R["your public repository"]
  S --> D["data fetch · citations<br/>upgrade · exchange"] --> O["archives, PyPI,<br/>another project's git server"]
  L --> N["nothing goes out"]
  classDef stay fill:#e8f3ec,stroke:#2f9e66,color:#1d2330;
  classDef out fill:#fff3e2,stroke:#d28a2e,color:#1d2330;
  class L,N stay;
  class AI,G,R,O out;
```

**The largest one is easy to miss:** `steward task dispatch` and `steward sprint` give your project's text to the company
that runs the coding agent. So does the agent you work with yourself, with everything it reads.

Every request also shows the other side your internet address, as any request does.

## To the company of a coding agent

The project text goes to Anthropic (Claude Code), OpenAI (Codex), Google (Antigravity) or Meta (Muse Code), under your agreement with that company. Do not dispatch a project whose data or terms forbid it.

| What goes out | To | When | How to avoid it |
|---|---|---|---|
| The task's brief, and then every file the agent reads in its copy of the project | The company of the agent named with `--to`; `auto` picks one from `[delegation]` | `steward task dispatch` | `steward task brief` only writes the text; `--dry-run` starts nothing; `--inline` sends only the documents the task names |
| The same, for every task of the sprint, also while you are away if you approved an unattended sprint | The company of each task's agent | `steward sprint start`, after your go | Give no go; `agent = "shell"` runs a command without a coding agent |
| A question about its version and whether you are signed in. The agent's own program answers, and may ask its company | The program of each installed agent | `steward agents setup` | Do not use delegation |
| What Steward prints, and each file the agent opens | The company of the agent you work with | A coding agent runs `steward`, or uses its MCP server | Run `steward` yourself in a terminal |

## To Google Colab

No file and no job goes there until you add `[compute.colab]` to `steward.toml`. See [Connect Google Colab](colab.md).

| What goes out | To | When | How to avoid it |
|---|---|---|---|
| The files the run names (for `steward study go --r colab`: the table of counts, the names of samples and groups, which samples share a donor, the settings), if `[compute.colab] upload` allows them and no private term is found in them; and the command to run | A rented Google machine | `steward run --queue`, after you approved the run | Keep `upload` empty (the default), or leave out `[compute.colab]`; `--stay` keeps one job here |
| Questions about units left and machines running, and requests to rent or stop a machine. Google's program handles the sign-in | Google | `steward compute setup`, `status`, `stop` and `check`; runs on Colab, also between two machines of one approved run | Leave out `[compute.colab]`; only `steward compute setup colab` asks before that, to see whether you are signed in |
| From the rented machine, not from yours: the public inputs and Python packages that the run names | The addresses in the approved run; PyPI | A run on Colab starts | Name no `--fetch` and no `--requirements` |

## To your public repository

Each push needs a signature that fits exactly these files. The files are first searched for private terms, local paths and licence problems. See [Publish stable releases](publish.md).

| What goes out | To | When | How to avoid it |
|---|---|---|---|
| The public files of a tag, as one commit, and the tag | The repository in `[publish] remote` | `steward release publish TAG --push` | Leave out `--push`: the release is then only built on your computer |
| The public files of a commit that is not released yet | A branch of the same repository. Anyone can read it until you delete it | `steward release preview COMMIT --push` | Leave out `--push` |
| Requests to make or rename a repository and, with `--public`, to make it public; then the release | GitHub, through its program `gh` | `steward release go-public --apply` | Without `--apply` it only shows the plan |

## Lookups and downloads

| What goes out | To | When | How to avoid it |
|---|---|---|---|
| The accession or address, and an ordinary download | GEO, ENA, ArrayExpress, Zenodo, or the address you give | `steward data fetch`, also with `--dry-run`, which asks for the list of files | Download the files yourself and record them in the study |
| The DOI of one paper, to get its open full text | NCBI (PubMed Central) | `steward study from-paper --fetch` | Download the paper yourself and use `--text` |
| The names of the packages a recipe needs, as with any installation. Nothing about your study | PyPI, and GitHub when uv has to fetch Python itself | `steward recipes install --yes` and `steward study go --yes`, the first time | Leave out `--yes`; run the analysis yourself and use `steward study results` |
| The names of the packages for DESeq2 in R, as with any installation. Nothing about your study | Anaconda.org (the conda-forge and bioconda channels) and Bioconductor.org | `steward study go --r install --yes` and `steward recipes install --r --yes`, the first time | Leave out `--yes`, or use `--r here` |
| The DOI or PubMed ID of each work the paper cites. Together they say what an unpublished paper is about | Crossref and NCBI | `steward paper citations --fetch` | Leave out `--fetch`, and record the titles by hand |
| A git fetch, with the sign-in that git or SSH already has for that server | The git server of a project in `[exchange.peers]` that has a `url` | `steward exchange pull`, `receive` and `announce`; `steward exchange status --fetch`; a notice about a reference snapshot | Give the peer a `path` on your computer instead of a `url` |
| A question about the newest version | PyPI | `steward upgrade --check --online` | Leave out `--online` |
| An ordinary install | PyPI, or the source you wrote in `[[channel]]` | `steward upgrade --to`, after a yes in the terminal; `steward channel use --yes` | Run your package manager yourself |
| A request for the signing page. The text you sign stays in the part of the link that a browser does not send | GitHub Pages, or your own `[policy] signing_page` | You open a signing link; `steward authorize phone check`; `steward authorize phone link --wait`. If you send yourself the link in a chat, that chat's company gets the text too; the link also stays in the browser's history | `steward authorize sign` in a terminal |

## Steward Cuts, the video maker

A separate program with its own [privacy page](../steward-cuts-privacy.md).

| What goes out | To | When | How to avoid it |
|---|---|---|---|
| An ordinary download of the voice files, about 120 MB, once | GitHub | The first video with a voice, after your yes | Say no; there is then no voice |

## What this page does not cover

- **Your own commands.** `steward run`, `steward stage`, the checks and commands of a sprint, `pins restore` and the test command of a
  release start what you or your project wrote. What those programs send is up to them.
- **Hidden code.** A test reads Bio-STEWARD's own source and stops when a new network call, a new program or a new place that
  starts a program is not in the list behind this page. It does not read the packages we depend on, and it would not find
  code written to be missed.
- **The VS Code extension** makes no network request of its own; a test blocks its network. It starts `steward`, so this page counts
  for the commands you start there.

This page is built from [`tools/ways_out.toml`](https://github.com/MuizZer07/Bio-STEWARD/blob/main/tools/ways_out.toml).
Something missing? [Report it](https://github.com/MuizZer07/Bio-STEWARD/issues).
