# Find a paper's numbers again

Give Steward a paper. It runs the paper's analysis with a tested recipe, or takes in the numbers of your own. You get one page: each number of the paper beside yours, a verdict that was defined before the result, and what the paper does not say.

```mermaid
flowchart LR
  P[Paper] --> C[List its numbers<br/>each with its sentence]
  C --> F[Fix the plan<br/>marks, settings, control]
  F --> Y{Your yes<br/>size, time, data} --> R[Recipe runs<br/>every setting + control]
  R --> G[Page<br/>number beside number]
  classDef a fill:#e8f3ec,stroke:#2f9e66,color:#1d2330;
  class F,G a;
```

![A made-up example: four results of a paper. Two dots lie in the green field, one lies outside while another setting falls in it, and one is far away](../assets/study-page.svg)

*A made-up paper. The brown dot misses in the planned setting, and another setting that the paper does not state would match. The red one matches in no setting.*

## Do it

| Step | Command | What it does |
|---|---|---|
| 1 | `steward study from-paper ID --title "…" --doi … --fetch`, or `--text paper.pdf` | gets the open full text from PubMed Central, or reads your file; makes an empty list, `claims.toml` |
| 2 | your agent fills in the list, then `steward study claims ID` | looks for each sentence in the paper, and for each number in its sentence |
| 3 | **you read the list** | a sentence that is there can still be misunderstood; no program finds that |
| 4 | `steward study plan ID --fix`, then commit | fixes numbers, settings, marks and control before any result |
| 5 | `steward study go ID` | says what will run, its size and its time. Nothing happens until you add `--yes "your words"` |
| 6 | `steward study page ID` | writes `page.md`, `page.html` (one file to share) and the figure |

No recipe for it? Run the analysis yourself and give the numbers with `steward study results ID FILE`. The page says which of the two it was.

## The recipes

| Recipe | Does | Size, once | Open choices it runs |
|---|---|---|---|
| `array-two-groups` | SAM, Mann-Whitney or a plain Z on a table of expression arrays | about 40 MB | the test, the same median for each sample, fold change; for SAM its constant and false calls |
| `rnaseq-counts` | PyDESeq2 on a table of counts | about 270 MB | one model or two, alpha, filter, shrinking |
| `pathways` | GSEApy on the genes of `rnaseq-counts`, with your gene sets | shares the 270 MB | weight |

`steward recipes show NAME` lists the settings, the control and **what it cannot do**. `steward recipes test NAME` runs a small made-up example with a known answer; `steward recipes remove NAME` frees the space.
Steward itself needs none of this. The packages go into a folder of their own in your cache, in exact versions, and need [uv](https://docs.astral.sh/uv/) to install.

Name the recipe in the plan, with its data and samples:

```toml
[[steps]]
id = "genes"
recipe = "rnaseq-counts"
inputs.table = { path = "data/counts.txt.gz", sha256 = "?" }   # steward study claims tells you what to put here
groups.vehicle = ["s1", "s2", "s3"]
groups.treated = ["s4", "s5", "s6"]
comparisons = [{ id = "drug", case = "treated", control = "vehicle" }]
```

Gene sets are tested on the genes of an earlier step:

```toml
[[steps]]
id = "sets"
recipe = "pathways"
inputs.gene_sets = { path = "data/hallmark.gmt", sha256 = "?" }
lists.drug = "genes:drug.csv"        # step "genes", comparison "drug", in the planned setting
```

| In the list | Write |
|---|---|
| which number a result is | `measure = "genes:drug.up"`, or `"sets:drug.HALLMARK_G2M_CHECKPOINT"` with `kind = "direction"` |
| a setting that two recipes read | one for each step: `genes-fdr`, `sets-fdr` |
| a share | `0.05` or `5%` |
| a fold change | `1.5`. **If the paper gives a log2 value, write `log2 1`**. `log2(1.5)` in a paper is a plain `1.5`. Steward compares both with the sentence, and the plan shows the fold change it understood |

If the paper compared each donor with themselves ("paired"), name the donors, and say what the paper says about it (`donors_why = "…"`): [the same donors on both sides](answer-a-question.md#the-same-donors-on-both-sides).

A setting that no step reads is refused, so a misspelt cut-off cannot go unnoticed. A gene set that the test left out for its size counts as "could not be run", not as a miss. **Check the samples of each group yourself:** a right label can hide wrong samples.

A PDF can lose a sign: "fold changes of z2" was printed as "≥2". Then a correct number is refused, and the message says so. Correct a copy of the text and give that with `--text`.

## Which tumour is it?
MC38 is the name of a mouse tumour that many labs use. It is at least **four different tumours**. Give the public number of your data, and Steward looks it up before the plan is fixed:

```toml
inputs.table = { path = "data/counts.txt.gz", sha256 = "?", study = "GSE295063" }
```

| The table says | Steward |
|---|---|
| MC38 tumour A, B, C or D, with each source and its own doubts | writes it into the plan and on the page |
| two different ones in one study | **stops** until you say why: `[identity]` with `why = "…"` |
| "other" or "mixed" | warns |
| nothing: the number is not in the table | says so. **That says nothing about your data** |

No recipe in your study? Put the numbers into `[identity]`: `numbers = ["GSE295063"]`. If a study speaks of MC38 and gives no number, the page says that nobody looked.

The table holds 527 studies and comes with Steward; nothing goes over the network. It is the table of [LineOrigin](https://github.com/MuizZer07/LineOrigin), which has the same owner. It rests on Costa 2026, Wilder 2026 and Rodrigues 2026. It never changes a verdict.

## Are the read files usable?
Before you spend hours on raw reads (FASTQ files), look at the folder. It takes seconds and starts nothing:

```console
$ steward study files data/reads
File              Pair    Read length  What is wrong
s1_R1.fastq.gz    pair 1  100
s1_R2.fastq.gz    pair 1  100
s2.fastq.gz       –       –            empty
```

It finds pairs and files without a partner, copies, empty files, both reads in one file, and single cells. It reads only the first 256 KB of each file: damage there is found, later damage is not. `gzip -t FILE` tests a whole file. No recipe of Steward works on reads yet.

## What if?

After the result, `steward study what-if ID SETTING=VALUE` shows what another cut-off or method would change. It never changes a verdict: see [From a question to a finished study](answer-a-question.md#what-if).

## A second check in R

The recipe for counts uses PyDESeq2, a rewrite of DESeq2 in Python. If the paper used DESeq2 itself, or a number does not come back, you can run the original too. `steward study go ID --r` shows three ways and what each needs on your computer. **You choose; nothing is chosen for you, and R is not part of Steward.**

```mermaid
flowchart LR
  Q{Second check<br/>in R?} --> H["--r here<br/>the R you have"]
  Q --> I["--r install<br/>a separate R"]
  Q --> C["--r colab<br/>a rented machine"]
  H --> P[Page: both programs,<br/>side by side]
  I --> P
  C --> P
  classDef a fill:#e8f3ec,stroke:#2f9e66,color:#1d2330;
  class P a;
```

| | Download | Leaves your computer | Good to know |
|---|---|---|---|
| `--r here` | nothing | nothing | needs DESeq2 in your R. Steward looks, names the versions, and installs nothing into it |
| `--r install` | about 310 MB on a Mac, 710 MB on Linux, once | nothing | R 4.3.3 with DESeq2 1.40.2 in a folder of its own, about 1.2 GB on a Mac. `steward recipes remove rnaseq-counts --r` deletes it |
| `--r colab` | nothing | the table of counts, the names of samples and groups, which samples share a donor (as numbers) | needs [Colab set up](colab.md), your approval of the run and some units |

For Colab, allow the files first: `upload = ["studies/ID/r-colab/**", "data/counts.txt.gz"]` under `[compute.colab]`. The command then prepares the run and says how to approve and start it. Give the same command again afterwards, to take the numbers in.
Gene sets are still tested in Python, on the genes that R ranked. With "shrink", R and Python shrink fold changes in different ways, so those numbers differ more.

## The list

```toml
[[settings]]                     # not stated in the paper: every reasonable option is run
id = "model"
text = "One model of all samples, or one for each comparison"
stated = false
main = "one"                     # the one you judge by, chosen before any result
options = ["one", "two"]

[[claims]]
id = "genes-up"
text = "Genes that go up"
kind = "count"                   # count, measure (a fold change, a share) or direction (up, down)
number = "1,353"
unit = "genes"
quote = "1,353 genes were up-regulated"
where = "Results, first paragraph"
```

Add a `[control]`: an analysis that must find about nothing, such as the same test with the groups shuffled. If it finds something, the page says that the other numbers decide nothing.

## The verdicts

| Verdict | When |
|---|---|
| **matches** | the planned setting is within 10 %, or within 2 for counts |
| **close** | within 25 %, or within 4 for counts |
| **only with an unstated setting** | the planned setting misses, and another one of the list, not found in the paper's text, matches |
| **differs** | no setting matches |
| **not comparable** | your number counts something else; you say what |
| **could not be run** | no data, code or recipe; you say why |

A number counts only the settings that can change it: a choice of the pathway test does not add to the count for genes.
The page also says how many settings match all numbers at once. No setting is recommended, and a number that does not come back is not a sign that the paper is wrong.

## The results file, without a recipe

One entry for each combination of settings, `null` where a run gave no value:

```json
{"schema": "steward.study_results/0.1", "program": "PyDESeq2 0.7.0", "source": "run on 2026-12-30 with scripts/de.py",
 "control": [0, 0, 1], "found": "the same",
 "runs": [{"settings": {"model": "one"}, "values": {"genes-up": 1290}},
          {"settings": {"model": "two"}, "values": {"genes-up": 1401}}]}
```

A second program gets its own file, and the page shows both.

## If the plan has to change

`steward study plan ID --fix --reason "…"` fixes a new plan, and everything is run again. The page lists every plan with its reason and what it gave.

`steward check` (R-75) reports a list that changed after the plan, results that no plan came before, and a results file that was changed or lost. **It cannot know what somebody saw before fixing the plan, or notice that a whole
study was deleted and begun again.** So commit the plan first: the page then names the commit, and otherwise says that there was none.
R-75 stays incomplete until the study record names its data (`steward study add-input`).

## What stays here

The paper's text is kept in `.steward/papers/`, on your computer, and git ignores it. With `--fetch`, NCBI sees the DOI. Short quotes are in the record. A PDF inside your project is yours to keep out of git; Steward points it out. A recipe uploads nothing. An agent that reads the paper for you does send it to
its company: see [What leaves your computer](what-leaves-your-computer.md).
