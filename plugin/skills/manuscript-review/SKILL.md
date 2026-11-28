---
name: manuscript-review
description: Review a draft with deterministic checks first, then advisory scientific, methodological and editorial comments kept apart; also structure responses to peer review. Use when asked to review a draft or answer reviewers.
---

# Manuscript review

Start by saying in one line that you are using this skill and why.

A review separates what a tool can establish from what needs judgment. Objective failures come from `steward
check`; everything else is a recommendation the authors may accept or reject. The authors remain responsible for
the claims, the authorship and the submission.

## 1. Objective checks first
```bash
steward check paper --summary --output .steward/review.json      # --final if the draft is meant to be final
steward report .steward/review.json --format text --rule R-10    # details for each non-PASS rule
```
List every FAIL, INCOMPLETE and UNKNOWN verbatim under **Verification results**. Do not soften or reinterpret them.

## 2. Advisory review (label each item)
Under **Recommendations**, each item names its kind and its location (section, line, display):
- **Scientific:** does each claim follow from its evidence? Is strength matched to the spec? Overstatement
  (preliminary sounding certain) and understatement (validated work hedged into vagueness) both count.
- **Methodological:** are baselines appropriate and equally tuned? Could leakage, confounding or multiple comparisons
  explain a result? Are uncertainty and negative results reported?
- **Literature:** is the closest work cited and compared on equal terms? (`prior-work-grounding`)
- **Editorial:** structure, repetition across text, figures and tables, clarity, consistent names, figure legibility.

Mark confidence (high, medium, low) and never present a recommendation as a verification result.

## 3. Responding to peer review (review rounds)
Track each round of peer review with the CLI (`steward review`), anchored to the submitted manifest (`steward
paper manifest`):
```bash
steward review new r1 --manifest FILE    # start a round from the submitted manifest
steward review new r1 R1.1 --reviewer 1 # add one comment's file to the round
steward review status                   # check open comments, missing dispositions or responses
steward review link                     # link a comment to its tasks and changed files
steward review impact                   # list every number, figure and table changed since submission
steward review letter                   # assemble the response letter from the per-comment files
```

Follow these rules for every review round:
- **One file per comment:** give every reviewer and editor point its own comment file, quoting the comment
  verbatim. Never silently merge, group or drop a point.
- **One disposition per comment:** record an explicit disposition for each comment — `accepted`, `partly` or
  `declined` (with a reason) — together with its linked tasks and changes (`steward review link`). A round's gate is
  not eligible while any comment lacks a disposition or a response.
- **Draft each response in its comment file:** state what changed (section and line in the revised manuscript, or
  "no change" with the reason) and cite the supporting evidence (registered values, displays, runs or citations).
  New or revised numbers go through the values registry and new or revised figures through the display manifest,
  followed by `steward check`.
- **Report every unexplained change since submission:** run `steward review impact` against the submitted manifest.
  Every changed number, figure or table that no comment explains must be reported to the authors, never hidden or
  omitted. Ask the authors whether to link it to a comment, disclose it explicitly in the response, or revert it.
- **Assemble the letter with `steward review letter`:** build the response letter from the per-comment files rather
  than maintaining a separate hand-edited copy that can drift from the records.
- Keep the tone factual. The authors approve every disposition, response and the assembled letter before sending.

## Never
- Present the review as an acceptance prediction or a certificate of correctness.
- Edit the authors' text silently during a review; propose changes.
- Hide, gloss over or drop a change since submission that no reviewer comment explains.
- Merge or omit reviewer comments silently, or hand-edit a response letter out of sync with the per-comment files.
