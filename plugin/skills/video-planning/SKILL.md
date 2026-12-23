---
name: video-planning
description: Plan a short research video from its claims, sources and confirmed stage before writing or rendering it. Use when asked for a video, short or script.
---

# Video planning

Start by saying in one line that you are using this skill and why.

A short video leaves no room for caveats, so the claims are settled before the script. The kit plans and checks. Any tool may
make the file; `steward-cuts` does it on this computer.

## 1. Set up
```bash
steward init --video <name>        # videos/<name>/video.toml and a [video.<name>] table
steward video plan <name>          # what is missing, the claim ceiling, the scene times
```
The folder is private: publishing leaves it out. Never copy a script, title or prompt from it into a public file.

## 2. The stage is confirmed by a person
Propose the research stage with your reasons and ask. Set `stage_source = "confirmed"` only after they answer.
Never confirm the stage yourself.

## 3. Claims before scenes
- Write each `[[claims]]` with its `status` and `sources` (`value:`, `claim:`, `cite:`, `contract:`, `doi:`, `pmid:`,
  `arxiv:`). A claim above the stage's ceiling needs evidence (R-17). Someone else's result is `origin = "cited"`.
- Open every source yourself. Steward checks that a source exists, not that it supports the claim.
- Each scene names its claims, or gives a `no_claims_reason`. If the narration states something no claim covers, add
  the claim or cut the sentence.

## 4. Numbers and pictures
- Register each result in `values.toml` (`source`, `pointer`), or set `paper` to share the paper's registry.
- `{v:auroc|ninety-one percent}` for a result, `{i:14|fourteen}` for an invented number, `{n:3|three}` for a plain
  count. Never type a result by hand (R-18). `steward video values <name>` lists them.
- `representation` says what the picture is. Everything except `footage` and `data` needs an on-screen `label` (R-19).
- A quiz scene leaves real time to think: `question_end_s`, `answer_at_s`, `min_pause_s`.

## 5. Disclosures
Ask about AI voice, AI visuals, the person's own interest and the platform's question on altered content. Leave `TBD` until
they answer. Then `steward video package <name> --write` drafts the description (R-20).

Finish with `steward check video --summary`. Report each FAIL, INCOMPLETE and UNKNOWN as it is. Show the person the claims
and the script, and wait for their agreement before anything is rendered. Then use `steward-cuts` or another tool, and
`video-review`.
