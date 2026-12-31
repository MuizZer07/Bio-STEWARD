---
name: studies
description: Reproduce a paper's numbers, or answer a question from public expression data, with the plan fixed first. Use when asked for either.
---

# Studies

Start by saying in one line that you are using this skill and why.

You propose; `steward study` checks, runs and decides; the person says yes. Never state a verdict or an answer of your own.

## How
1. **Begin.** A paper: `steward study from-paper ID --title "…" --doi … --text FILE` (or `--fetch` when it is open). A question: `steward study from-question ID "…?"`. Both make `claims.toml`.
2. **Look at the recipes first:** `steward recipes list`, then `steward recipes show NAME`. They take tables, not raw reads (`steward study files FOLDER` only checks those). Read what each one cannot use. If the same donors gave a sample to both sides, name them (`donors`, only `rnaseq-counts`): without that, a real effect can stay hidden. If none fits, say so and stop; never write a recipe during a study.
3. **Fill `claims.toml`.**
   - Paper: each number with the exact sentence, each setting that the text states with its sentence, and every option for each setting that it does not state. Unknown means unknown: do not guess what the authors did.
   - Question: propose what yes, no and "cannot say" mean; **the person decides**. Then the data you took, and the data you left out with the reason; a check whose result is already known (`known = true`) for **each** kind of cells or groups asked about.
   - Both: the public number at each data file (`study = "GSE…"`). Steward then looks up which tumour MC38 data hold; pass on what it says. "Not in the table" is no good news.
4. **Show the person the list and the samples.** `steward study claims ID`, then `steward study samples ID`. Ask them to look at who is in each group.
5. **Fix the plan before any result:** `steward study plan ID --fix`, then commit. If they have looked at the samples: `steward study samples ID --confirm "…"`, only with words they gave you.
6. **Run after a yes:** `steward study go ID` shows size, time and downloads. Pass their words with `--yes`. DESeq2 in R is a second check (`--r`); they choose where it runs.
7. **Report the page:** `steward study page ID`. Give its first sentence as it stands, then the control, how many settings gave an answer (a pathway is tested on the planned list of genes only), what the paper does not state, which earlier plans and settings were tried, and what nobody has confirmed.

## Never
- change a setting, a mark or a claim to make a number fit. A new plan is allowed, and the page shows that there was an older one;
- say that a paper is wrong because a number did not come back;
- call `study what-if` a result: it shows what depends on what.

A draft of a question's answer: `steward study draft ID`. Its numbers come from the results; do not type them.
