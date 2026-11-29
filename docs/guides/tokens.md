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

`steward tokens trend` groups the totals `tokens report` computes over time: per sprint, per agent or per day. The
usage is attributed to tasks exactly as the report attributes it (the same windows, in the same order of
precedence), so the trend's total equals the sum of the report's task totals.

```sh
steward tokens trend                        # per sprint (the default), newest first
steward tokens trend --by day               # per UTC day
steward tokens trend --by agent             # per agent: claude, codex, gemini
steward tokens trend --format json          # steward.tokens_trend/0.1, for CI, scripts and agents
steward tokens trend --by day --format svg > token-trend.svg
```

![Observed tokens per day as columns, oldest on the left: each column is split into input tokens (blue) and output tokens (green); a legend in the top right corner names the two](../assets/tokens-trend.svg)

Each group, and the totals, carries:

| Field | What it holds |
|---|---|
| `key`, `label` | The sprint ID, agent or day. Usage outside every sprint has the key null and the label `outside sprints`. |
| `first`, `last` | The times of the group's first and last usage records. |
| `tokens`, `input`, `output` | Observed tokens; input includes cache reads and writes. |
| `cache_read`, `cache_write`, `reasoning` | Where the logs record them. Reasoning tokens are part of output; Codex and Gemini logs record them, Claude Code transcripts do not. |
| `records`, `unknown_records` | The usage records counted, and those that were missing or incomplete. |
| `tasks` | The tasks with usage in the group. |
| `unavailable` | Each count a usage record lacks: its `field`, how many `records` lack it, and the `reason` (which agents' logs). |
| `status`, `issues` | `available`, `partial` (a record was missing, or a task's coverage has a gap) or `unavailable`, with the gaps named. |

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

[Claude token accounting](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) · [Codex usage event definitions](https://github.com/openai/codex/blob/main/codex-rs/protocol/src/protocol.rs) · [Gemini CLI session record definitions](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/services/chatRecordingTypes.ts)

---

2026-11-25 · STW-018 · implementation · Codex (installed CLI 0.171.0) · OpenAI · exact model ID unknown · verified with fixture logs and simulated Claude integration input.

2026-11-27 · W05 documentation · Codex CLI 0.171.0 · OpenAI · exact model ID unknown · verified with worked-example fixtures.
