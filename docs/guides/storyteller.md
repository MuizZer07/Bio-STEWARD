# Tell the project's story (1.3)

A project's records say what was decided, run and found, but nobody reads them start to finish. **The story** is a
plain-language `STORY.md` that a newcomer, a co-author or a funder reads first. It is never a second source of truth:
every factual line links the record it comes from, and rule **R-94** says when the story has fallen behind.

![The storyteller: records feed steward story; the skill writes STORY.md; check and stamp keep it honest; R-94 reports it stale](../assets/storyteller.svg)

## 1. See what the records hold

```bash
steward story                       # every section; --for paper | talk | report selects sections
steward story --format json         # steward.story/0.1
```

```
The facts the records hold for my-project's story (for a newcomer); each with its source.
## Where things stand
- version 0.4.0 (pyproject.toml)
- 38 recorded run(s) in the flight recorder; 2 failed (development/runs.jsonl)
- decision 2026-11-20: the second dataset is held out (development/DECISIONS.md:84)
Not in the records (a person writes these): The problem, A worked example, What it does not do, Glossary
No story yet at development/STORY.md: the storyteller skill writes it from these facts
```

`steward story` never prints a fact without its source, and never writes the story itself.

## 2. Write it

```bash
steward story template --write      # the nine sections at [story] path (default development/STORY.md)
```

| Section | What goes in it |
|---|---|
| The problem | who has it, and what it costs them today |
| What it does | one idea in one sentence, and one analogy |
| How it works | the steps, each linked to its record |
| Inputs and outputs | what goes in and what comes out, linked |
| A worked example | one real user, start to finish |
| What it does not do | what is out of scope, and who does it instead |
| How the claims are tested | each claim and the check or record that tests it, linked |
| Where things stand | version, open work, unknowns written as unknown, linked |
| Glossary | every term, in plain words |

The **storyteller** skill (kit `story`: `steward init --kits core,story`) writes it in plain words, from
`steward story` and the records it opened, signs it with the date, author and model ID, and includes failed runs and
dead ends. No claim is stronger than its records.

## 3. Check it, then stamp it

```bash
steward story check                 # sections, signature, links, numbers; exit 1 when anything is found
steward story stamp                 # record the SHA-256 of every file the story links
```

`story check` reports a missing section, a missing or placeholder `Signed:` line, a factual line that links no record,
a link to a file that does not exist, and a number its linked records do not contain (the number-crosscheck
pattern). `story stamp` writes a sources block under the title; from then on `steward check story` (R-94) is PASS
until one of those files changes, and then INCOMPLETE (never FAIL) until you update the story and stamp it again.

## 4. A page, only when asked

```bash
steward story page --output story.html
```

One self-contained HTML page (no script, no external resource), built from the file: the same file gives the same
page. Edit the file, never the page. Before a story leaves the project, run the release export's privacy scans.

## Settings

```toml
[story]
path = "development/STORY.md"   # where the story is kept
```
