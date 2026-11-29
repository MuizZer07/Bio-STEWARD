# Quick start: a talk that shares the paper's numbers

```bash
steward init --talk lab-update
steward check talk --summary
steward check --summary
```

In a repository that already has `steward.toml`, `steward init --talk lab-update` safely appends `[talk.lab-update]`
(use `--dry-run` to preview without writing) and creates `talks/lab-update/`.

Expected gate: `Gate default: NOT ELIGIBLE` until the plan is filled in: R-21 (the plan's `TBD` fields), R-22 (a
human confirms the research stage), R-23, R-25, R-26 and R-28 (they follow from the stage, the duration and the
structure).

1. `steward talk plan lab-update --write-outline` drafts the structure from `talks/lab-update/talk.toml`.
2. Slides use the same values registry as the paper, so a number cannot differ between them (R-15, R-24).
3. A human confirms the audience (R-22): what may be shown depends on it.

Ask your agent: *"Use the presentation-planning skill for the lab update."*

## See talk status

`steward talk status` lists the plans, exports and layout findings for all configured talks.
Use `steward talk status --format json` in scripts and CI to get `steward.talk_status/0.1`.
Talks appear newest first by plan file modification time. Paths are relative to the project root.

The export points to an existing configured or default PDF, or the deck itself for a PPTX talk
without a PDF. Layout findings come from R-28 and use the project's current preferences. The command
reads local files, and an unavailable export or a layout finding appears in the output.

![steward paper status and steward talk status on the toy benchmark example: the talk progress-update with its plan, its exported PDF and the R-28 layout check passing](assets/paper-talk-status.svg)
