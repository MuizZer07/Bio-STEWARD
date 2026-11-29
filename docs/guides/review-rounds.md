# Answer a review round

When the reviews of a submitted paper come back, `steward review` keeps one file per reviewer comment, shows what has
changed in the paper since the version you submitted, and builds the response letter from the comment files. A round
is not eligible while any comment lacks a disposition or a response.

![A review round: the submitted manifest starts the round; each comment is one file with a disposition, links and a response; impact compares the paper now with the submitted manifest and flags each change no comment links; the gate is eligible when every comment is answered; the letter is built from the comment files](../assets/review-round.svg)

## 1. Record what you submitted

Write the submission manifest when you submit, and keep it with the submission:

```bash
steward paper manifest --output submitted.json
```

It records every file of the paper (sources, figures, tables, the generated values file, the PDF) with its size and
SHA-256, and the commit.

## 2. Start the round

```bash
steward review new r1 --manifest submitted.json --received 2026-11-20 --title "My paper"
```

This writes `development/reviews/r1/`:

| File | What it holds |
|---|---|
| `round.toml` | the paper, the date the reviews came, the manifest's digest, and the numbers as submitted |
| `submitted.json` | the manifest, byte for byte |
| `comments/<comment>.toml` | one reviewer comment and its answer (added next) |

The numbers as submitted are read from the generated values file (`values.tex`, `_variables.yml` or `values.json`)
whose bytes the manifest recorded. When that file has changed since, they are read from git at the manifest's commit.
When neither matches, `numbers_from = "unavailable"` and numbers are not compared; start the round before you change
anything to avoid that.

## 3. One file per comment

```bash
steward review new r1 R1.1 --reviewer "Reviewer 1" --text "Please report the held-out numbers again."
steward review new r1 R2.1 --reviewer "Reviewer 2"
```

Each file has the comment, then the fields you fill:

```toml
schema = "steward.review_comment/0.1"
id = "R1.1"
reviewer = "Reviewer 1"
comment = """
Please report the held-out numbers again.
"""
disposition = "accepted"      # accepted, partly or declined
reason = ""                   # required when declined
tasks = ["TASK-7"]
changes = ["value:n_test_samples", "display:splits_table"]
response = """
The numbers are reported again from the corrected split.
"""
```

Link the work a comment led to without editing the file:

```bash
steward review link r1 R1.1 --task TASK-7 --change value:n_test_samples --change display:splits_table
```

A change is `value:<key>` (a number in the values registry), `display:<id>` (a figure or table in `displays.toml`),
`file:<path>` (a paper file) or `commit:<sha>`.

## 4. What changed since submission

```bash
steward review impact r1
```

```text
round r1 (main): changed since development/reviews/r1/submitted.json
  number  value:n_test_samples  24 → 21  (by R1.1)
  number  value:n_train_samples  72 → 75  (UNEXPLAINED: no comment links it)
  figure  display:donors_figure  changed  (UNEXPLAINED: no comment links it)
  table   display:splits_table  changed  (by R1.1)
  build   file:paper/values.tex  changed  (built from the above)
2 change(s) no comment explains
```

It lists every changed number (the values registry computed from the result files now, against the numbers as
submitted), every changed figure and table (by display, or under `figures/` and `tables/`), and every other paper file
whose digest differs from the manifest. A change no comment links is flagged, and the command exits 1. Build outputs
(the PDF, the values file, `displays.lock`) are listed but never flagged: they follow from the changes above. A
comment that links a change that has not happened is noted too.

## 5. The gate and the letter

```bash
steward review status          # every round, newest first; exit 1 while one is not eligible
steward review letter r1 --output response.md
```

A round is **eligible** when it has at least one comment, every comment has a disposition (and a reason when declined)
and a response, and every comment file can be read. `review letter` refuses a round that is not eligible; `--draft`
builds it anyway, marked as a draft. The letter answers the comments in reviewer order, quotes each one, states its
disposition and linked changes, and ends with **Other changes since submission**: the changes no comment explains, so
they are reported, not hidden. Edit the comment files, not the letter, and build it again.

![R-91 reads a round's comment files (one accepted with a response, one with no disposition, one with no response) and the changes since submission (one linked by a comment, one linked by none) and reports INCOMPLETE: two comments unfinished, one change unexplained. It is advisory in the default gate, a named gate may require it, and steward path's review stage shows it](../assets/review-r91.svg)

`steward check --rule R-91` reports unfinished comments and unexplained changes together. The rule is advisory
for the default gate. To require it in a named gate, add `R-91` to the gate's `require` list. The review stage in
`steward path` shows its result.

## In CI and for agents

```bash
steward review status --format json      # steward.review_round/0.1
steward review impact r1 --format json   # steward.review_impact/0.1
```

Both documents have schemas in `schemas/`, as do the record files (`steward.review_round_file/0.1`,
`steward.review_comment/0.1`). `review status` exits 1 while a round is not eligible; `review impact` exits 1 while a
change is unexplained. Nothing here reaches the network.

A recorded disposition shows that a comment was answered and what it links; it cannot show that the answer is right.
