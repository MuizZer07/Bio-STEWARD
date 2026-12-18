---
name: storyteller
description: Write and keep a project's plain-language STORY.md from its records, every fact linked to its source. Use when asked to explain the project, write its story, or brief a newcomer.
---

# Storyteller

Start by saying in one line that you are using this skill and why.

A project's records say what was decided, run and found, but nobody reads them start to finish. The story is the
plain-language account a newcomer, a co-author or a funder reads first. It is never a second source of truth: every
factual line links the record it comes from, and R-94 reports the story stale when one of them changes.

## How
1. **Gather the facts:** `steward story` (or `--for paper | talk | report`) lists what the records hold, each with
   its source. Use only these and records you opened yourself; never state a fact from memory.
2. **Start from the template** if there is no story: `steward story template --write` (the nine sections, at
   `[story] path`, default `development/STORY.md`).
3. **Write for a person new to the field.** Short sentences; one analogy in "What it does"; define each term in the
   Glossary. In "How it works", "Inputs and outputs", "How the claims are tested" and "Where things stand", each
   bullet links its record (`[DECISIONS](DECISIONS.md)`), and each number in it appears in that record.
4. **Say what is not known and what failed.** Unknowns are written as unknown; failed runs and dead ends belong in the
   story. No claim is stronger than its records; call a result novel only when a record says so.
5. **Sign it:** a version row and `Signed: date · author · model ID`.
6. **Check, then stamp:** `steward story check` (sections, signature, links, numbers), fix every line it names, then
   `steward story stamp` records the SHA-256 of each linked file. `steward check story` (R-94) then stays PASS until a
   source changes.
7. **A page only on request:** `steward story page --output story.html` builds one self-contained page from the
   file. Edit the file, never the page.

Before a story leaves the project, run the release export's privacy scans; respect the project's denylists.
