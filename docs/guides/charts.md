# Find the charts a project can draw

The CLI draws its charts as SVG from the project's own records: the research schedule, the research map, runs side
by side, run duration, tokens per task and the token trend. `steward charts` lists them for this project, with the command that
prints each one and whether the records to draw it exist yet. It draws nothing itself, reads only local records and
opens no network connection.

![The chart index: six rows, newest first, the token trend on top. Each names the chart, the steward command that prints its SVG to standard output, and whether it is available, with the reason when not and the records it is drawn from](../assets/chart-index.svg)

## List the charts

```bash
steward charts                  # one block per chart, newest first
steward charts --format json    # steward.charts/0.1, for CI, scripts and agents
```

Each chart has:

| Field | What it holds |
|---|---|
| `id` | A stable name: `tokens-trend`, `research-map`, `research-schedule`, `tokens-per-task`, `runs-compared`, `run-duration`. |
| `title` | The chart's title. |
| `argv` | The exact `steward` command, as a list, that prints the SVG to standard output when run in the project. |
| `available` | Whether the project has the records to draw it, and this CLI the command. |
| `reason` | Why not, when `available` is false (for example "no runs yet"); null otherwise. |
| `source` | The repository-relative records it is drawn from. |

The charts come newest first, by the release that first drew each one:

| Chart | Command | Available when |
|---|---|---|
| Observed tokens by sprint (0.27.0) | `steward tokens trend --format svg` | `steward.toml` names agent logs under `[tokens]` |
| Research map (0.26.0) | `steward research map --format svg` | this CLI's `research` command has `map` (read from its parser) |
| Research schedule (0.24.0) | `steward timeline --events --format svg` | at least one record carries a date |
| Observed tokens by task (0.19.0) | `steward tokens report --svg` | `steward.toml` names agent logs under `[tokens]` |
| Runs compared: peak memory (0.18.0) | `steward diff runs --metric memory --svg -` | a run in the run ledger records its peak memory |
| Run duration (0.18.0) | `steward diff runs --metric duration --svg -` | a run in the run ledger records its duration |

For tokens per task and the token trend, `source` names `steward.toml`: the log files it lists may lie outside the repository, so they are
not repeated.

## Print a chart

Run the `argv` of an entry in the project. The SVG goes to standard output, so it can be saved or passed on:

```bash
steward diff runs --metric duration --svg - > figures/run-duration.svg
```

`steward diff runs --svg -` (0.26.0) prints the chart alone; without `-`, `--svg FILE` writes the file next to the
table, as before. `--svg -` cannot be combined with `--json` or `--format json`.

Each chart carries its own light and dark colours, a title and a text alternative, and no script.

## In CI

```bash
steward charts --format json > charts.json
```

A job can read `charts.json` and run the `argv` of each available chart to keep the figures as build artifacts. The
schema is in `schemas/steward.charts-0.1.schema.json`; `steward interface --format json` lists the command.
