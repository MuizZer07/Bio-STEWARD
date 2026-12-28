# Adopt Bio-STEWARD in an existing repository

Bio-STEWARD is a development tool. Your project keeps its own build, test commands, CI and code layout. Install it in a development environment and review the configuration and proposed files before adding them.

1. Begin from a clean working tree or record the exact pre-adoption files. Run `steward init --dry-run` and review the listed actions. Use `--skills .agents/skills` for portable agent skills, or choose your harness's skill directory.
2. Run `steward init --skills .agents/skills`. An existing `steward.toml` is preserved. Existing AGENTS instructions without a Steward block are preserved unless `--agents-md` is requested. Review the marked AGENTS and gitignore blocks and any newly created records. Configure document, dataset, run and gate settings for the layout you already use.
3. Run `steward check --summary`. Review the results against the project's existing checks. Add `steward check --summary` as an independent CI command only after reviewing the verdict and required gate. Existing CI remains the source of its own test results. Review any hooks before enabling them.

To bring a study with older freezes and runs from another repository, see [Move or close a study](move-or-close-a-study.md).

## Remove the integration

First export or retain project decisions, evidence, run records and signed authorization history so the work stays traceable after removal. Review the original dry-run list and the repository diff. Remove only configuration and copies that were introduced for this integration and that you no longer need. For the default setup this includes `steward.toml`, newly created `development/DECISIONS.md`, `development/templates/task.md`, optional contract/prior-work templates, and installed skill folders. The optional paper and talk goals also create their named scaffold files. Keep files that have since become research records.

If AGENTS.md or .gitignore already existed, remove only the text between the Steward begin and end markers, including the markers. Preserve existing user text. Remove only Steward-specific CI steps and hooks you previously added. Check and preserve any `.steward/` local records needed for past runs, then remove that local folder if no longer needed. Uninstall the development tool using the installer you used. Compare with the pre-adoption snapshot to confirm that code, data and existing CI were preserved.
