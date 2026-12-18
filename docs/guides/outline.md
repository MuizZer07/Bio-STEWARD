# Outline a file before reading it

`steward outline` lists a file's symbols or sections with their line ranges, so an agent (or you) reads only the part
it needs instead of the whole file. It is read-only and deterministic: standard library only, no index on disk, no
language server, no network. It needs no `steward.toml`; paths are shown relative to the repository.

```bash
steward outline src/steward/tokens.py docs/guides/tokens.md
```

```text
src/steward/tokens.py  683 lines
  class TokenError     34-35
  class Window         42-66
    def tier           56-60
    def matches        62-66
  def _windows         108-135
  ...
docs/guides/tokens.md  207 lines
  # Track tokens per task                 1-207   (1918 words)
    ## Configure log files for a project  18-45   (259 words)
    ## Windows from the records (0.22.0)  46-88   (473 words)
```

Then read the range you need (lines 108 – 135 for `_windows`), not the 683 lines.

## The rule

1. **Outline a file over about 300 lines** before reading it, then read the ranges you need.
2. **Widen the read** when an expected caller, import or warning is missing from the range.
3. **Read evidence and short files whole:** check results, tests named in a task's acceptance, runs, data outputs,
   approvals and manuscript claims are never read in part.

## What it understands

| File type | How | Exactness |
|---|---|---|
| Python (`.py`, `.pyi`) | `ast`: classes and functions, methods one level in; a range starts at the first decorator | exact |
| Markdown (`.md`, `.markdown`, `.qmd`, `.Rmd`) | ATX headings outside fenced code and front matter; a section runs to the next heading of the same or higher level, with its word count | exact |
| TOML | tables and arrays of tables, found by a line scan and checked with `tomllib` | exact (approximate when the file does not parse) |
| JSON | top-level keys; a minified one-line file gives every key the range 1-1 | exact |
| YAML (`.yml`, `.yaml`) | top-level keys, by indentation | approximate |
| TypeScript, JavaScript, R, shell | top-level function, class, interface, type, export and arrow-constant patterns; an item runs to the line before the next | approximate |
| Anything else | the line count and "read it whole"; a binary file is named binary | none |

Approximate outlines say so on the file's line (`(approximate)`), and a file that does not parse says that too.

## Directories and definitions

```bash
steward outline src/steward             # the tracked files under it, with line counts (sorted)
steward outline --find Window           # where Window is defined, across the tracked files
steward outline --find Window.matches   # a method, by its class
steward outline --find helper scripts/  # only under scripts/
```

A directory with more than 200 tracked files prints only the count: name a narrower path. `--find` prints each
definition as `path:start-end kind name`, marking matches outside Python `(approximate)`; it exits 1 when there is none.

## Paths and links

A path outside the repository, a link that leads out of it, or a missing path is refused (exit 65) and named; the other
paths are still outlined. Files are opened beneath the repository root without following links, and nothing is
written.

## For scripts and agents

```bash
steward outline src/steward/tokens.py --format json   # steward.outline/0.1
```

Each file carries `path`, `lines` (null for a binary file), `kind`, `exactness` (`exact`, `approximate` or `none`),
`status` and `items`; each item has `kind`, `name`, `start`, `end`, `depth` and, for Markdown, `words`. Directories,
`--find` matches and refused paths have their own lists. The schema is in `schemas/steward.outline-0.1.schema.json`;
`steward interface --format json` lists the command.
