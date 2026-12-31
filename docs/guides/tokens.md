# Track tokens per task

Mark the start and end of a task in the worktree where you do the work. Select session logs with the project's
`[tokens]` table or pass them on the command line. The commands work locally and make no network calls.

```sh
steward task start PROJ-042
steward tokens check --task PROJ-042 --claude "$CLAUDE_LOG"
steward task done PROJ-042
steward tokens report --task PROJ-042 --claude "$CLAUDE_LOG" --codex "$CODEX_LOG" --gemini "$GEMINI_LOG"
```

Set each variable to a log file for a session that worked on this project. Pass only the flags you need. Repeat a
flag for multiple files. Steward reads only the selected files and opens them read-only. A report shows unavailable
usage for unsupported formats or missing measurements. A partial result shows the observed subtotal. Keep any
session logs you want to use for later reports.

## Configure log files for a project

Put a `[tokens]` table in `steward.toml`.

```toml
[tokens]
claude = ["~/.claude/projects/project/session.jsonl"]
codex = [".steward/usage/rollout.jsonl"]
gemini = []
```

Each list accepts individual files. Absolute paths and `~` are supported, and relative paths resolve from the
project root. With no per-agent flags, `steward tokens report --format json` and `steward tokens check` use
these lists. Supplying any of `--claude`, `--codex` or `--gemini` selects only the supplied files for that
invocation. The Claude hook and status line use the transcript from their input.

| Agent | Supported local records |
| --- | --- |
| Claude Code | Session transcript JSONL in the Claude projects directory. Steward counts per-message usage and deduplicates repeated snapshots of an assistant message. |
| Codex | Rollout JSONL in the Codex sessions directory. Steward counts per-response usage from `token_count` events, ignores repeated cumulative values and flags gaps in the counters. |
| Gemini CLI | A saved chat JSON or JSONL file under the project's Gemini chats directory, with per-message `tokens` records. |

Usage is attributed by the recorded event timestamp, from the start inclusive to the end exclusive. You can reopen a
task to add another window. For concurrent tasks, give each start command its own session ID using `--session ID`.
If a record matches two task IDs, its usage is excluded from both totals. Task markers live in the worktree's local
`.steward/task-tokens.jsonl`. For task IDs without markers, Steward uses R-62 agent attempts with supported agent names
and zoned start and end timestamps. An attempt with only a start timestamp is treated as open.

## Windows from the records (0.22.0)

`steward tokens report` also takes the windows your records already hold, so a sprint task's tokens appear with no
step by you:

| Source | Window | Label in the report |
| --- | --- | --- |
| `task-tokens` | `steward task start` to `steward task done` (by hand) | the task ID |
| `agents` | an R-62 attempt's `started` to `ended` | the task ID |
| `sprint` | each attempt of a sprint task, from `running` to `done`, `failed` or a `skip` order, in `development/sprints/<id>.jsonl` | `sprint <id> <task>` |
| `run` | each `steward run`, from `started` to its outcome, in the run ledger | `run <run-id>` |

```mermaid
flowchart LR
  U[usage record] --> H{inside a window by hand<br/>or an agents attempt?}
  H -- yes --> A[that task, as before]
  H -- no --> S{inside a sprint task's window?}
  S -- yes --> B[sprint id task]
  S -- no --> R{inside a run's window?}
  R -- yes --> C[run run-id]
  R -- no --> D[no task]
```

- A record that falls in a window by hand belongs to it exactly as before; the record windows only take usage
  outside those. A sprint task with a window by hand, or an attempt in the agents ledger, keeps that one.
- A sprint task run by `claude-code` or `codex` counts that agent's logs only; a `shell` or `antigravity` task counts
  every selected log. Two sprint tasks of one agent running at once share their usage, so it is excluded from both
  (as for two windows by hand).
- A sprint task's own `steward run` is covered by its sprint window and is not listed again. A run in which no agent
  logged usage is left out, unless you name it with `--task "run <run-id>"`. A run with no recorded end is counted
  while its process lives; otherwise it is left out and the report says how many.
- An attempt still running ends, at the latest, when the sprint's window ends.
- `--format json` gives each task a `windows` list (oldest first) naming each window's `source`, `ledger`, `start`
  and `end`. The legacy `--json` output and `steward tokens check` use the windows by hand and the agents ledger
  only, as in 0.21.
- **Delegated sprint tasks (0.23.0).** With `[delegation]`, the sprint supervisor records each attempt in the agents
  ledger as task `<sprint>/<task>`, with its agent (`claude-code`, `codex`, `antigravity`), model and outcome. The
  report then lists that task with an `attempts` list (newest first): each attempt's number, agent, model, outcome
  (`redelegated`, `review`, `done`, `failed`), the reason of a re-delegation, and the tokens its agent's logs recorded
  inside it. The text report prints one `attempt N` line per attempt. See
  [Hand a task to whoever can run it](dispatch.md#hand-a-task-to-whoever-can-run-it-0230).
- The text report lists the task whose latest window started last first.

## Check a budget

Add a positive integer to the header of the Markdown task file next to its ID.

```md
- **ID:** PROJ-042
- **tokens_budget:** 200000
```

Steward searches the task specs and archive globs from `[tasks]` or, by default, Markdown files under
`development/tasks/`. `steward tokens check` shows open tasks by default. Pass `--task ID` to include a closed task.
The check warns when observed tokens reach 80% and again at 100%. Input, including cache reads and writes, and
output, including recorded reasoning, count toward the budget. The warning is advisory and can appear again on
later checks.

To show the warning in Claude Code, add this example to your local settings or merge it into your existing hook
configuration. Run Claude from the worktree you want to measure, with `steward` on its command path.

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {"type": "command", "command": "steward tokens check --claude-hook"}
        ]
      }
    ]
  },
  "statusLine": {
    "type": "command",
    "command": "steward tokens check --claude-statusline"
  }
}
```

Use `PostToolUse` in place of `Stop` for a check after each tool call. Each integration uses the transcript path and
session ID supplied by Claude Code. It covers that session only. For a custom status line, pass the same JSON input
to `steward tokens check --claude-statusline`. The hook returns a warning as a `systemMessage` without blocking the
session. [Claude Code hooks reference](https://code.claude.com/docs/en/hooks) · [Claude Code status line reference](https://code.claude.com/docs/en/statusline)

## Report usage and cost

The usage report withholds source paths and model names that contain controlled-access accessions.

`steward tokens report` shows task, agent and model totals with a terminal chart. Use `--since YYYY-MM-DD` to
count only events on or after midnight UTC on that date. Use `--json` for the report data or redirect `--svg` output
to a chart file.

```sh
steward tokens report --claude "$CLAUDE_LOG" --svg > task-tokens.svg
```

Cost is estimated using the project's exact model keys in `[spend.prices]`. Set `cache_read_per_1k` and
`cache_write_per_1k` for the rates that apply to recorded cache activity. The report shows unavailable cost when a
required count, rate or model is missing. The estimate uses the table as configured at report time. Provider invoices remain
the billing record.

The report ranks up to ten tool outputs by recorded bytes and up to ten paths by read count. JSON includes the log
path, timestamp in Unix milliseconds, session ID and any recorded file paths for each ranked output. These metrics
cover tool results and structured file-read records the adapters recognize. The same file can appear under multiple
path spellings. Output size counts UTF-8 bytes for text and compact JSON bytes for structured results. The saved
output may already be truncated. Steward returns counts, identifiers and paths. Prompt text, model replies, shell
commands and tool result contents stay out of the report.

## See the trend (0.27.0)

`steward tokens trend` groups the totals `tokens report` computes over time: per sprint, per agent or per day, and from
1.3 per ISO week, per month, per model or per agent session. The usage is attributed to tasks exactly as the report attributes it (the same windows, in the same order of
precedence), so the trend's total equals the sum of the report's task totals.

```sh
steward tokens trend                        # per sprint (the default), newest first
steward tokens trend --by day               # per UTC day
steward tokens trend --by agent             # per agent: claude, codex, gemini
steward tokens trend --by week              # per ISO week (UTC), such as 2026-W49 (1.3)
steward tokens trend --by month             # per month (UTC), such as 2026-12 (1.3)
steward tokens trend --by model             # per model ID as the log names it (1.3)
steward tokens trend --by session           # per agent session, such as claude:session-1a2b3c4d (1.3)
steward tokens trend --format json          # steward.tokens_trend/0.1, for CI, scripts and agents
steward tokens trend --by day --format svg > token-trend.svg
```

![Observed tokens per day as columns, oldest on the left: each column is split into input tokens (blue) and output tokens (green); a legend in the top right corner names the two](../assets/tokens-trend.svg)

Each group, and the totals, carries:

| Field | What it holds |
|---|---|
| `key`, `label` | The sprint ID, agent, day, week, month, model or session. Usage outside every sprint has the key null and the label `outside sprints`; usage whose log names no model or session has the key null and the label `not recorded`. A session is named by its agent and the short hash `tokens report` shows, never the raw ID. |
| `first`, `last` | The times of the group's first and last usage records. |
| `tokens`, `input`, `output` | Observed tokens; input includes cache reads and writes. |
| `cache_read`, `cache_write`, `reasoning` | Where the logs record them. Reasoning tokens are part of output; Codex and Gemini logs record them, Claude Code transcripts do not. |
| `records`, `unknown_records` | The usage records counted, and those that were missing or incomplete. |
| `tasks` | The tasks with usage in the group. |
| `unavailable` | Each count a usage record lacks: its `field`, how many `records` lack it, and the `reason` (which agents' logs). |
| `status`, `issues` | `available`, `partial` (a record was missing, or a task's coverage has a gap) or `unavailable`, with the gaps named. |
| `cache_share` | 1.3: cache reads ÷ all input, from 0 to 1. Null (shown as `not recorded`) when a usage record in the group does not count cache reads. |
| `accepted_tasks` | 1.3: the sprint tasks the master accepted after review (`steward sprint accept`) whose acceptance falls in the group: its sprint, the agent that did it, or its day, week or month. A task done by its checks alone is not counted. Null by model or session: a task is accepted as a whole, not per model or session. |
| `tokens_per_accepted_task`, `tokens_per_accepted_task_reason` | 1.3: observed tokens (input + output) ÷ accepted tasks, rounded to a whole token; when null, the reason (no task accepted, no usable counts, or not attributable). |
| `previous` | 1.3, by day, week or month only: the tokens per accepted task of the period of equal length just before (null when that period has no usage or no accepted task). |

A count a log does not record is null and named in `unavailable`; it is never shown as zero. The text view prints it
as, for example, `reasoning unavailable [3 of 3 usage records do not record it (claude)]`. The document also lists the
tasks that have a window but no usage (`tasks_without_usage`, newest first), the log `sources` as the report names
them, and a `reason` when there is nothing to draw (no agent logs named in `[tokens]`, or no usage matched). Groups
are newest first, by their last usage record. The SVG draws the columns oldest on the left, so time runs left to
right; its text alternative lists the groups newest first. A group with no usable count is drawn as an empty dashed
column marked n/a.

The trend reads the logs `[tokens]` names. Like `tokens report`, it also takes `--claude FILE`, `--codex FILE` and
`--gemini FILE` (each may be repeated): logs named on the command line replace those of `[tokens]`, so a machine's own
log paths need not be written into `steward.toml`. `--by sprint` stays the default:

```bash
steward tokens trend --claude ~/.claude/projects/demo/session.jsonl --codex ~/.codex/sessions/rollout.jsonl
```

It reads only local files and makes no network call. `steward charts` lists it as `tokens-trend`.

### The headline (1.3)

The text view, the SVG and the JSON (`headline`) open with two numbers: the tokens per accepted task, and the cache
share. By day, week or month they are the newest period's, with the period before and the relative change; otherwise
they cover all usage (`period` is `all`).

```text
Tokens per accepted task (2026-W50): 300; previous week (2026-W49) 167, change +79.6%
Cache share (2026-W50): 50.0% of input tokens read from cache
```

| `headline` field | What it holds |
|---|---|
| `period` | The newest group's key by day, week or month, else `all`. |
| `tokens_per_accepted_task`, `reason` | The figure for the period, or null and why. |
| `previous`, `change` | The previous period's figure, and the change as a fraction (0.25 is a quarter more tokens per accepted task); null when either is missing, and always null when the grouping is not by time. |
| `cache_share` | The period's cache share, or null where the logs do not record cache reads. |

The newest period may still be running, so its figure can move. `tokens report` shows the same cache share for each
task (`cache_share` in its JSON, with an overall `cache_share`; the legacy `--json` output is unchanged). Prices are
not downloaded: estimated cost stays the dated prices of `[spend]`.

## Where the tokens went (1.3)

`steward tokens profile` reads the same logs as `tokens report` and shows where an agent's context went: which tools,
command families and files filled it, which files were read again, and which searches came back wide. It takes the
same log options (`[tokens]`, or `--claude`, `--codex` and `--gemini FILE`, each repeatable), `--task ID` for one
task's windows and `--since YYYY-MM-DD`.

```sh
steward tokens profile                                  # all activity in the logs [tokens] names
steward tokens profile --task PROJ-042                  # only that task's windows, as tokens report counts them
steward tokens profile --since 2026-12-01 --claude "$CLAUDE_LOG" --codex "$CODEX_LOG"
steward tokens profile --format json                    # steward.tokens_profile/0.1, for scripts and the extension
steward tokens profile --format svg > tokens-profile.svg
```

```mermaid
flowchart LR
  L[local agent logs<br/>Claude · Codex · Gemini] --> U[usage records] --> T[Totals: provider-reported tokens]
  L --> R[tool results: sizes only] --> C[category · tool · command family]
  R --> F[files read · re-reads]
  R --> W[wide searches · largest results]
```

An example, from three short sessions:

```text
Where the tokens went: Demo (all activity)
Provider-reported tokens: 413; input 374 (cached 115, cache write not recorded)  output 39 (reasoning not recorded)
  claude  330; input 310 (cached 100, cache write 10)  output 20 (reasoning not recorded)
  codex  48; input 40 (cached 10, cache write not recorded)  output 8 (reasoning 3)
Tool results: 17 calls, 24,464 bytes, 1,493 words (sizes of the recorded output; never converted to tokens)
By category
  searching     ############################ 18,254 bytes  74.6%  2 call(s)
  reading       ######## 5,281 bytes  21.6%  6 call(s)
  tests_builds  # 369 bytes  1.5%  3 call(s)
By command family (top 15)
  rg  8,139 bytes  1 call(s)  [searching]
  nl  949 bytes  1 call(s)  [reading]
Files read most (top 10, by bytes)
       4,756 bytes    4 read(s)  src/big.py
          92 bytes    1 read(s)  (outside)/outside.txt
Re-read in one session with no edit between
  2 reads, 1,269 bytes again  src/big.py
Wide searches (2)
  10,115 bytes, 300 lines  Grep  (lines > 200)
```

![Tool output by category as horizontal bars, largest first: searching, then reading, then tests and builds, listing, git and the rest](../assets/tokens-profile.svg)

| Section | What it holds |
|---|---|
| Totals | Input (cached input included), cached input, cache writes, output and reasoning tokens, overall and per agent, from the providers' usage records only. A count a log lacks is `not recorded` (null in JSON, and named in `not_recorded`), never zero. |
| By category | Bytes, words, share and calls of tool output per category (below). |
| By tool, by command | The same per harness tool (`Read`, `Bash`, `exec_command`, `read_file` …) and per command family (`git diff`, `rg`, `uv run pytest`; the 15 largest). |
| Files | The 10 files read most, by bytes, with their read counts. Repository-relative; a file outside the repository shows as `(outside)/NAME`. |
| Re-reads | A file read again in one session with no edit or write to it between: the reads in such runs and the bytes of the reads after the first. |
| Wide searches | Searches that returned more than 200 lines; where a log does not record lines, more than 16 KiB (the `rule` says which). |
| Largest | The 10 largest single tool results: tool, command family, category and bytes. |

| Category | Tools and commands |
|---|---|
| `reading` | `Read`, `read_file`; `cat`, `sed`, `head`, `tail`, `less`, `nl`; a command Codex parsed as a read |
| `searching` | `Grep`, `Glob`, `search_file_content`; `grep`, `rg`, `find`; a Codex search |
| `listing` | `LS`, `list_directory`; `ls`, `tree`; a Codex file listing |
| `git` | every `git` command |
| `tests_builds` | `pytest`, `npm`, `npx`, `tsc`, `make`, `cargo`, `uv run pytest`, `python -m pytest` … |
| `steward` | `steward …`, `uv run steward`, `python -m steward` |
| `editing` | `Edit`, `Write`, `apply_patch`, `replace`, `write_file` |
| `web` | `WebFetch`, `WebSearch`, `web_fetch`, `google_web_search` |
| `other` | everything else, and a result whose tool the log does not record |

What it measures and what it never prints:

- **Tokens come only from the providers' usage records.** Tool output is measured in bytes, lines and words and is
  never converted to tokens: there is no estimate from characters.
- **No content.** Prompts, replies and tool output stay in the logs. A shell command appears only as its family: the
  program, plus the subcommand for `git`, `npm`, `uv`, `steward` and the like, or the module of `python -m`. Its
  arguments, paths and values are never kept.
- **What a log does not record is named.** Claude Code transcripts carry every tool result with its tool and command.
  Codex logs carry them for function calls, shell runs and the newer JavaScript exec calls (the first command of a call
  sets its family). Gemini CLI chats carry them for tool calls. A result whose tool is missing is counted under
  `tool not recorded` (null in JSON).

It reads only local files and makes no network call.

## What Steward itself costs to read
Measured on 1.3; a token is about three quarters of a word.

| What the agent reads | Size |
|---|---|
| Always loaded: the AGENTS block and the core kit's skill descriptions | ~390 words (100 + 290) |
| `steward check --quiet` when nothing needs attention | 14 words |
| `steward check --summary` (a new project / the worked example) | 250 / 196 words (previous measurement) |
| `steward check --summary` (1.3 candidate measurement fixture) | 202 words |
| `steward next --brief` (same fixture) | 23 words |
| `steward check` (everything, for a human) | ~940 – 1,040 words |

Skills load their full text only when a task needs them; `--summary` lists every result that needs action and
nothing else, and never cuts one. `steward outline` lists a file's functions or sections with line ranges, when you
want one part of a large file. No token saving is claimed: in 1.3's trial the guidance to read less did not lower
tokens per task, so it was not shipped.
`steward tokens report` shows what your own sessions cost per task, and `steward tokens profile` shows where the
context went (reading files, searching, commands, re-reads), from your agents' own logs.

[Claude token accounting](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) · [Codex usage event definitions](https://github.com/openai/codex/blob/main/codex-rs/protocol/src/protocol.rs) · [Gemini CLI session record definitions](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/services/chatRecordingTypes.ts)

---

2026-11-25 · STW-018 · implementation · Codex (installed CLI 0.171.0) · OpenAI · exact model ID unknown · verified with fixture logs and simulated Claude integration input.

2026-11-27 · W05 documentation · Codex CLI 0.171.0 · OpenAI · exact model ID unknown · verified with worked-example fixtures.

2026-12-04 · T5 implementation (1.3) · Claude Code (harness version unknown) · Anthropic · claude-opus-5-5 · verified with synthetic agent logs and sprint ledgers; the newest period may still be running.
