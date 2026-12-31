# Keep the research record: studies, reviews, novelty, dead ends

Most of what decides a research project happens in conversation: which dataset, which annotation release, what the
literature says, whether a result is new, what to do after a negative result. Bio-STEWARD keeps those as small TOML
records next to the code, checks them, and shows them on the project's site.

```mermaid
flowchart LR
  D[(Public data<br/>GEO · SRA · Zenodo)] --> S[Study record<br/>inputs · references · tools]
  S --> R[Results]
  R --> P[Paper]
  L[Literature review] --> N[Novelty map]
  N --> P
  R -. negative .-> X[Dead-end review] --> S
  classDef rec fill:#e8f3ec,stroke:#2f9e66,color:#1d2330;
  class S,L,N,X rec;
```

## Study records (`[studies]`, R-75)
One file per study: a GEO reanalysis, an experiment, a claim and its plan.

```bash
steward study new gse5281-ad --title "GSE5281 Alzheimer's reanalysis" --kind reanalysis
# fill in inputs, references, tools, results, papers
steward study fingerprint gse5281-ad --write   # records each file's sha256
steward study show gse5281-ad                  # the study card
```

```toml
[[inputs]]
id = "GSE5281"
source = "GEO"
accession = "GSE5281"
retrieved = 2026-11-20
files = [{ path = "data/GSE5281_series_matrix.txt", sha256 = "…" }]

[references]
genome = "GRCh38"
annotation = "GPL570 annotation, 2026-10"
id_namespace = "Entrez"
databases = { GO = "2026-10-01", Reactome = "v90" }
```

What R-75 catches:

| You did | R-75 says |
|---|---|
| Re-downloaded a series and the file changed | **FAIL** `file_changed`, and every study that builds on it is **stale**, with the papers that cite them |
| Used the same input in two studies | listed as `duplicate_input`: the same raw file (for example one microarray `.CEL` file deposited in two GEO series) counted twice |
| Mixed GRCh37 and GRCh38 across studies (`consistent = ["genome"]`) | **INCOMPLETE** `inconsistent_references` |
| Froze a study with a file not fingerprinted | **FAIL** |

A study that moves to its own repository, or ends: [Move or close a study](move-or-close-a-study.md).

## Research-direction records (`[research]`, R-76, advisory)
| Kind | For | Command |
|---|---|---|
| 📚 `review` (`literature-review`) | a literature review: question, date, method, every source and why | `steward research new review ID --title …` |
| ✨ `novelty` | each contribution, its nearest prior work (also your own papers), how it differs | `steward research new novelty ID …` |
| 🧩 `gaps` | gaps, flaws, limitations, threats, each with its decision | `steward research new gaps ID …` |
| 🧭 `dead-end` | negative results, the options with evidence, the decision | `steward research new dead-end ID …` |
| 🚨 `incident` (1.8.0) | something that happened elsewhere: facts with sources, what covers it here, gaps, lessons | `steward research new incident ID … --report FILE` |

An `ID` is lower case: letters, digits, `.`, `_` or `-`, for example `steward research new review rv001 --title "…"`.

R-76 is advisory: the default gate never requires it (a gate you name can). It says when a review is older than `stale_days`, when a contribution names no nearest
work, and when a dead end has no decision. New records start as `status = "draft"` and R-76 says so until the template's examples are replaced. The
**research-review** skill tells an agent how to fill them; the human decides.

To see these records with the studies, runs, results, validations and papers they connect to, run `steward research
map` (0.26.0): dead ends stay in the map, marked. See [Map the research record](research-map.md).

## 🚨 Learn from an incident (1.8.0)
A package had a security hole, a paper was retracted, a tool did something in secret. What does it mean for **your** project?

```mermaid
flowchart LR
  F[You drop a report<br/>in the incident folder] --> N[steward next shows it<br/>at the next session]
  N --> B[An agent checks the facts<br/>and your own exposure]
  B --> R[Incident record:<br/>facts, covered, gaps, lessons]
  R --> D{You decide<br/>each lesson}
  D -- adopt --> T[task]
  D -- decline or defer --> L[kept, with the decision]
```

1. Name a folder for reports. `steward next` then lists each report that has no record, and each record with a lesson you have not decided. Nothing is fetched and no job runs in the background.

   ```toml
   [research]
   incidents = "development/incidents"
   ```
2. Hand the first look to an agent: `steward task template incident-review`. It opens each source and fills the record.
3. Ask whether your project uses the thing. Put packages, accessions or DOIs in `names`, then:

   ```bash
   steward research affected ID       # reads lock files, study records, citations, pins and reference snapshots; offline
   ```
   A miss reads **"not found in the records searched"**, with the list. It does not mean that you are safe: installed packages and code are not searched.
4. Decide each lesson: adopt (with a task), decline or defer, with the decision in your decisions log.

R-76 reports a fact with neither a source nor `inference = true`, a protection that names a rule or test that does not exist **or is switched off here**, a gap that does not say what was
checked, and a lesson without a decision. A PASS means that the record is complete, not that its facts are right.

## Hand the work to another agent: briefs
```bash
steward task template analysis-review > development/tasks/AR-001.md       # or review, reverification, literature-review, novelty-check, figure-check, incident-review
steward task brief development/tasks/AR-001.md --for codex --output brief.md   # codex | gemini | claude | generic
```
The brief is generated from the task file: the goal, scope, rules, acceptance criteria and the repository state, with
the agent's own conventions. Use `--output BRIEF.md` to write only the prompt to a file (with the `How to run:` line on
stderr), and `--strict` to exit `64` if template placeholders remain. If a configured term list is missing,
unreadable, symlinked or malformed, the command exits 65 and names the file before printing or writing the brief.

## Compare runs, and see them
```bash
steward diff runs --label "model-*" --svg runs.svg     # a table, and a chart of duration (or --metric memory)
steward diff runs --label "model-*" --svg - > runs.svg # 0.26.0: the chart alone, on standard output
```
The project site's **Runs** page draws the same chart; **Studies** and **Research records** pages show the cards.
Add them with `[docs] publish = ["overview", "runs", "studies", "research"]`.

## Evaluating language models (`[llm_eval]`, R-78)
In a benchmark contract:
```toml
[llm_eval]
cases = "benchmarks/cases.csv"    # id, published, group, split (tune | dev | test)
prompts = "prompts"               # a [[frozen]] set
[[llm_eval.models]]
name = "model-x"
training_cutoff = 2025-12-31
[[llm_eval.models]]
name = "judge-y"
role = "judge"
```
R-78 fails a study (group) in both tuning and test, a case recorded twice with different splits, and a model judging
itself. It reports test cases public before a candidate's *stated* cutoff (possible exposure; a cutoff is the
provider's statement, not evidence of what the model saw), unknown cutoffs, missing evidence, and prompts whose
[[frozen]] set is not recorded and intact (R-63).

## Citation verification (optional, R-77)
For a paper whose citations must be checked, add `citations = "citations.toml"` to its `[paper.NAME]` table and run
`steward paper citations NAME --fetch`: each DOI (Crossref) or PMID (PubMed) is resolved once and its title recorded.
R-77 then fails any citation whose recorded title is not the cited one. Checks never use the network.
