# From a question to a finished study

Ask a question that public data can answer. Before any result, you write what **yes**, **no** and **the data cannot say** would mean. Steward runs the analysis with every setting of your plan, decides by the rule below, and writes a page and a draft.

```mermaid
flowchart LR
  Q[Question] --> M[Say what yes, no and<br/>cannot say would mean]
  M --> D[Choose data and checks<br/>you look at the samples]
  D --> F[Fix the plan] --> R[Run every setting<br/>+ control]
  R --> A{Answer} --> P[Page]
  A --> T[Draft, numbers<br/>from the files]
  classDef a fill:#e8f3ec,stroke:#2f9e66,color:#1d2330;
  class F,A a;
```

![A made-up example: three checks and the answer below them, one column for each setting; the planned setting has a frame](../assets/study-question.svg)

*A made-up question. One column is one setting. The answer is the same in 10 of 12, so it does not hang on one choice.*

## Do it

Once for each project, in `steward.toml`:

```toml
[studies]
dir = "studies"
```

| Step | Command | What it does |
|---|---|---|
| 1 | `steward study from-question ID "…?"` | makes the study and an empty plan, `claims.toml` |
| 2 | your agent proposes data and checks; **you decide** what yes and no mean | also the datasets that were not taken, with the reason |
| 3 | `steward study samples ID` | shows who is in each group. **Look yourself.** For a table of counts it can show the names only; look at the dataset's own page then |
| 4 | `steward study claims ID`, then `steward study plan ID --fix`, then commit | checks the plan and fixes it before any result |
| 5 | `steward study samples ID --confirm "your words"` | writes down that you looked, for this plan |
| 6 | `steward study go ID`, then the same with `--yes "your words"` | says size and time; runs after your yes |
| 7 | `steward study page ID`, `steward study draft ID` | the answer with its reasons, and a draft text |

The recipes, the settings and the results file are the same as for a paper: [Find a paper's numbers again](reproduce-a-paper.md).

## How the answer is decided

No agent decides it. The program does, by this rule:

| The run shows | Answer |
|---|---|
| every check says yes | **Yes** |
| every check says no | **No** |
| nothing found, or a mix of "no" and "nothing found", and a **known result came out in the same groups** | **No** |
| nothing found, and nothing known was checked in the same groups | the data cannot say |
| the known result did not come out | the data cannot say: they may be blind here |
| the checks disagree, or a number lies between yes and no | the data cannot say |
| a check has no value | the data cannot say |
| the control finds too much | the data cannot say |
| another setting says the opposite, or fewer than half of the settings agree | the data cannot say |

**Why a known result?** Too few samples also find nothing. If the same data show something that everybody expects, such as "the drug changes genes at all", finding nothing else means more. It counts only for the groups that it was seen in: a drug that works in skin cells says nothing about blood cells. Ask about two kinds of cells, and each needs its own known result; `steward study claims` says where one is missing. Without a recipe, give both checks the same `groups = "…"`.

A count can say "yes" or "nothing found", never "no" by itself: too few samples give few genes too. Runs that differ only in a setting that nothing uses are counted once.

??? example "A complete claims.toml"

    ```toml
    schema = "steward.study_claims/0.1"

    [question]
    text = "Does the drug lower inflammation genes in skin cells?"
    yes = "The drug lowers them in these cells."
    no = "It does not lower them, although it works in these cells."
    cannot_say = "It would need more donors."

    [[question.datasets]]               # also those that you did not take
    id = "GSE000000"
    taken = true
    why = "Raw counts, four samples a side, the cells the question is about"

    [control]
    text = "Half of each group on either side"
    most = 5                            # a higher median, and the study says nothing

    [[claims]]                          # what is asked
    id = "inflammation"
    text = "Inflammation pathway goes down"
    kind = "direction"
    direction = "down"                  # down says yes, up says no, neither is "nothing found"
    measure = "sets:drug.INFLAMMATION"

    [[claims]]                          # what is known
    id = "drug-works"
    text = "The drug raises genes at all"
    kind = "count"
    unit = "genes"
    yes_from = 50                       # 50 or more: yes
    no_up_to = 10                       # 10 or fewer: nothing. Between them: cannot say
    measure = "genes:drug.up"
    known = true

    [[settings]]
    id = "model"
    text = "One model of all samples, or one for each comparison"
    main = "one"
    options = ["one", "two"]

    [[settings]]
    id = "alpha"
    text = "The alpha that decides which genes are filtered"
    main = "0.05"
    options = ["0.1", "0.05"]

    [[settings]]
    id = "filter"
    text = "Genes with fewer than 10 reads removed first"
    main = "yes"
    options = ["no", "yes"]

    [[settings]]
    id = "shrink"
    text = "Fold changes shrunk"
    main = "no"
    options = ["no", "yes"]

    [[settings]]
    id = "genes-fdr"
    text = "Adjusted p-value of a gene"
    main = "0.05"
    options = ["0.05"]

    [[settings]]
    id = "fold"
    text = "Fold change of a gene"
    main = "1.5"
    options = ["1.5"]

    [[settings]]
    id = "weight"
    text = "How much the size of the statistic counts"
    main = "1"
    options = ["1", "0"]

    [[settings]]
    id = "min-size"
    text = "Smallest pathway"
    main = "15"
    options = ["15"]

    [[settings]]
    id = "max-size"
    text = "Largest pathway"
    main = "500"
    options = ["500"]

    [[settings]]
    id = "sets-fdr"
    text = "False discovery rate of a pathway"
    main = "0.05"
    options = ["0.05"]

    [[steps]]
    id = "genes"
    recipe = "rnaseq-counts"
    inputs.table = { path = "data/counts.txt.gz", sha256 = "0000000000000000000000000000000000000000000000000000000000000000" }
    groups.drug = ["d1", "d2", "d3", "d4"]
    groups.vehicle = ["v1", "v2", "v3", "v4"]
    comparisons = [{ id = "drug", case = "drug", control = "vehicle" }]

    [[steps]]
    id = "sets"
    recipe = "pathways"
    inputs.gene_sets = { path = "data/sets.gmt", sha256 = "0000000000000000000000000000000000000000000000000000000000000000" }
    lists.drug = "genes:drug.csv"
    ```

`main` decides; the other `options` are run too. An option that makes no sense for your data can stay out, with `left_out = "the reason"` in that setting; the page prints it. `steward recipes show rnaseq-counts` lists the settings of a recipe and what it **cannot** use.

## What if?

After the result, try another cut-off or method. It works for a paper too:

```sh
steward study what-if ID fdr=0.01
steward study what-if ID fold="log2 1" model=two --yes "your words"
```

It shows each number before and after, and which verdicts change. A setting that the plan has run already is only looked up. **The answer of the plan stays:** the page lists what you tried under "Tried after the result", also when you fix another plan later.

## The draft

`steward study draft ID` writes `draft/draft.md`. Every number that a run gave is a key such as `{{< var check_1 >}}`, filled from the result files, so no number is typed. To let `steward check` watch them (R-10), add:

```toml
[paper.ID]
dir = "studies/ID/draft"
main = "draft.md"
```

The checks for a paper then watch this folder too, and say what a paper still needs, such as its authors (R-08). A draft is never written over. After a new plan, move the old folder away first.

[Quarto](https://quarto.org) turns it into a PDF or web page; it wants a `_quarto.yml` in that folder, which can be empty. The section on limits is yours to write.

## The same donors on both sides

People differ from each other, often more than a drug changes them. If each donor gave one sample with the drug and one without, name them. Then each donor is compared with themselves.

```mermaid
flowchart LR
  A["Donor 1<br/>without → with"] --> D{The drug's effect}
  B["Donor 2<br/>without → with"] --> D
  C["Donor 3<br/>without → with"] --> D
  classDef a fill:#e8f3ec,stroke:#2f9e66,color:#1d2330;
  class D a;
```

```toml
groups.drug = ["s2", "s4", "s6"]
groups.vehicle = ["s1", "s3", "s5"]
donors.D1 = ["s1", "s2"]
donors.D2 = ["s3", "s4"]
donors.D3 = ["s5", "s6"]
```

| Rule | Why |
|---|---|
| Every sample has a donor, and every donor stands once on each side | a donor on one side only cannot be compared with themselves |
| Three donors or more | with two, too little is left to measure how much the answer varies |
| Cell types with donors of their own: setting `model` with `two` only, and `left_out = "…"` | one model of all samples cannot tell such donors and cell types apart |
| Name them before the result is known | trying it with and without donors and keeping the nicer answer is the mistake that a fixed plan prevents |

The control exchanges "with" and "without" for half of the donors. With four donors there are only three ways to do that, and the page says how many were run.

**What it can change:** in our own trial with four donors, 18 genes went up in blood vessel cells without the donors named, and 228 with them. We saw that after the result, so the trial's own answer stays "the data cannot say".

## What it cannot do

- **Compare a person with themselves in array data.** For read counts it can: see [the same donors on both sides](#the-same-donors-on-both-sides).
- **Try a pathway in every setting.** A pathway is tested on the planned list of genes only, so only the pathway's own settings are compared. The page says how many settings gave an answer.
- It cannot know whether the checks ask what you asked, or whether a sample is what its label says. You look at both.
- One study is one attempt. A yes here is not settled knowledge.
- The confirmation of the samples and the yes to the run are written down, not signed.
