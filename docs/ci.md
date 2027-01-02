# Bio-STEWARD in CI, and the approval key

Step by step, for a project that adopts the toolkit. Replace `X.Y.Z` with the version you pin. Each step says what happens when it
is missing. On GitHub, [the action](guides/integrations.md#github-action) does sections 1 and 2 for you.

## 1. Install in CI
The toolkit is public on PyPI, so no token is needed. Pin a version:
```bash
pipx install "bio-steward==X.Y.Z"
# or from a release tag: pipx install "git+https://github.com/MuizZer07/Bio-STEWARD.git@vX.Y.Z"
```

### From a private fork or mirror
Only if you install from a private copy, here `OWNER/REPO`: it needs a token. Use a fine-grained personal access token, never a classic one.

1. **Create the token** (GitHub → Settings → Developer settings → Fine-grained tokens):
   - resource owner: the account or organisation that owns `OWNER/REPO`;
   - repository access: only `OWNER/REPO`;
   - permissions: **Contents: read-only**, nothing else;
   - an expiry date (for example 90 days). Write it in your task board, so you rotate the token before it expires.
2. **Store it** as a secret of the adopting repository (Settings → Secrets and variables → Actions), for example
   `STEWARD_INSTALL_TOKEN`. Never commit it, and never print it in a log.
3. **Use it** only in the install line:
   ```bash
   pipx install "git+https://x-access-token:${STEWARD_INSTALL_TOKEN}@github.com/OWNER/REPO.git@vX.Y.Z"
   ```
4. **A missing or expired secret fails the job.** The install fails, so the check never runs; make the workflow fail
   rather than continue (the default for a failed step). Never let a missing token turn into a skipped gate.
5. **To rotate:** create the new token, replace the secret's value, run the workflow once, then delete the old token.


## 2. A workflow
```yaml
name: steward
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0        # full history: baseline ancestry, append-only checks and release tags need it
          fetch-tags: true      # authorization and anchor tags
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install the toolkit (isolated, pinned to a version)
        run: pipx install "bio-steward==X.Y.Z"
      - name: Check the gate
        env:   # only when [policy] is used (section 3): the trust root comes from secrets, not from the repository
          STEWARD_TRUST_BASELINE: ${{ secrets.STEWARD_TRUST_BASELINE }}
          STEWARD_TRUST_SIGNERS: ${{ secrets.STEWARD_TRUST_SIGNERS }}
        run: steward check --gate default --summary --output steward-report.json
```
The tool is installed apart from the project's own environment (pipx), so it is never a runtime dependency. The
exit code is the gate's: a step that ignores it ignores the gate. A FAIL outside the gate's rules leaves the exit
code at 0; add `--fail-on fail` (any FAIL) or `--fail-on incomplete` (anything not passing) when a step must stop on
those too.

## 3. The approval key (signed authorizations)
Only a human holds this key. It signs approvals (spend past a budget, amending a frozen design, unsealing held-out
data, policy changes); an agent never holds or uses it.

1. **Create a key used only for approvals.** A hardware key is recommended (`ed25519-sk`, with a PIN and touch):
   ```bash
   ssh-keygen -t ed25519-sk -O verify-required -C "approvals" -f ~/.ssh/steward_approvals
   ```
   Without a hardware key, use `-t ed25519` with a passphrase. A key that signs without a prompt makes an approval only
   a recorded decision; R-33 lists each signer's key type.
2. **Let git sign tags with it** (in your own git configuration, not the repository's):
   ```bash
   git config --global gpg.format ssh
   git config --global user.signingkey ~/.ssh/steward_approvals.pub
   ```
3. **Add the public key to `allowed_signers`** (default `development/allowed_signers`), one line:
   `PRINCIPAL namespaces="git" <contents of steward_approvals.pub>`, where `PRINCIPAL` is the name or address you
   sign as. Commit it on the policy baseline branch, and have it reviewed.
4. **Declare the policy** in `steward.toml`: `[policy]` (`baseline`, `allowed_signers`). Until steps 1 – 5 are done,
   `state = "pending"` keeps R-33 INCOMPLETE with these steps, instead of blocking other rules.
5. **Pin the trust root** on your own machine: `steward authorize pin`. It records the reviewed baseline commit
   outside the repository; set `state = "active"` (or remove `state`) afterwards.
6. **One round, to see it work:**
   ```bash
   steward authorize prepare spend --object development/budget.toml \
     --expires 2026-12-31T00:00:00Z --summary "first test approval"
   steward authorize sign <nonce>            # you, in your own terminal: the key prompt is the approval
   steward authorize verify <tag> --object development/budget.toml
   ```
7. **The CI trust root:** store the reviewed baseline commit SHA as `STEWARD_TRUST_BASELINE`, and the
   `allowed_signers` line (or a file path) as `STEWARD_TRUST_SIGNERS`, both as secrets (section 2). Without them, CI
   reads the trust root from the working tree and R-33 reports UNKNOWN: a checkout can edit its own policy.

## What this does not do
- A token or a pin protects what goes through `steward`; a push with hooks skipped, or a change to CI settings, is
  outside it. Branch protection on the default branch stays the enforcement point.
- A signature shows that someone with the key signed; it does not show that they read the payload.

## Discover JSON output

```mermaid
flowchart LR
    D(["steward interface --format json"]):::cmd --> C["commands: argv for JSON,<br/>schema ID"]
    D --> S["schema_files: ID → file<br/>(bundled in the wheel)"]
    D --> E["exit_codes, error_schema<br/>(78: not configured)"]
    C --> R(["steward CMD --format json"]):::cmd
    R --> V["validate against the schema;<br/>read the exit status"]
    S --> V
    E --> V
    classDef cmd fill:#1f6feb,color:#fff,stroke:#1f6feb
```

Run `steward interface --format json` from any directory. It returns a
`steward.interface/1` document with these fields.

| Field | How to use it |
|---|---|
| `interface_version` | Select the discovery format the client understands. |
| `commands` | Find the arguments to request JSON on stdout and the schema ID to expect. Supply any required command arguments separately. Empty `argv` means the command emits JSON by default. Where available, `legacy_argv` lists the deprecated JSON option and `deprecated` gives its scheduled removal version. |
| `schema_files` | Resolve a bundled schema ID to its file name. The source tree has these files in `schemas/`. The installed wheel has them in `steward/_bundled/schemas/`, which Python callers can locate with `steward.resources.schemas_dir()`. |
| `exit_codes` | Interpret exit codes defined by Steward. Commands that launch a child can also propagate the child's exit code. |
| `error_schema` | The schema ID of the error document that a command prints with `--format json` when it exits 78. |

Terminal users, CI and agents can use `--format json` with `audit progress`,
`benchmark results`, `benchmark splits`, `diff impact`, `diff run`, `diff runs`,
`exchange status`, `licence inventory`, `pins status`, `research list`,
`storage audit`, `storage scan`, `storage verify`, `study list`, `timeline`
and `tokens report`. For example, `steward timeline --format json` emits a
`steward.timeline/0.1` document. Choose one output flag per invocation. Existing
`--json` invocations retain their stdout bytes and emit a deprecation notice on
stderr. Set `STEWARD_NO_DEPRECATION_NOTICE=1` to silence the notice. In the tagged
exchange status document, `items` contains the exchange rows. The legacy flag emits an array
with the 1.0 row fields. The tagged format adds [reply options](stability.md#commands-and-json).

**List order (0.22.0).** The text views print the newest entry first (by date, then by ID, highest first; an
entry without a date last). The JSON documents keep the order they had before: each schema's `description` names
the order of its lists, so a script or editor sorts as it needs. For example, `steward.timeline/0.1` lists
milestones by due date, earliest first, while `steward timeline` prints the latest due first.

Read the exit status alongside stdout. Some commands return a complete document
and a nonzero exit status when the document describes a negative outcome.
Usage and input errors can report a diagnostic on stderr and leave stdout empty.
Discovery and the default read commands use local data. To query configured
remote peers explicitly, use `steward exchange status --fetch --format json`.

## Gate evidence and MCP output

In `steward.report/0.1`, `verdict.results` describes the selected gate's check. A gate entry
can include its own `results` for R-90 when its validation policy produces a result different
from the default or selected gate. Match a blocker by rule, subject and status, looking first
in that gate's `results` and then in `verdict.results`. See the
[1.0 stability contract](stability.md) for check exits and error documents.

The read-only MCP server requests `--format json` on every CLI invocation. Successful CLI-backed
tools return tagged JSON in `structuredContent.stdout`. The `report_rule` and `runs` tools
return arrays of rows. `report_rule` accepts registered rule IDs with two or more digits after
`R-`.

## Optional fields added in S7 (1.0)

Every schema stays `/0.1`; these fields are optional, so a reader of 0.27.0 output keeps working.

| Command | Schema | Added |
|---|---|---|
| `steward sprint list --format json` | `steward.sprints/0.1` | `closed: {time, via}` on a closed sprint only (`via` is `close` for `steward sprint close`, `stop` for a stopped sprint whose tasks are all done or skipped). See [Close a sprint](guides/sprint.md#close-a-sprint). |
| `steward sprint status ID --format json` | `steward.sprint_status/0.1` | The same `closed`, on a closed sprint only. |
| `steward session history --format json` | `steward.handoffs/0.1` | `show_argv` on each committed handoff: the argv of `steward session history --show COMMIT`, which prints that handoff as committed. |
| `steward tokens trend --format json` | `steward.tokens_trend/0.1` | No new field: the command takes `--claude`, `--codex` and `--gemini FILE`, as `tokens report` does. |
| `steward release readiness [VERSION] --format json` | `steward.release_readiness/0.1` | No new field: item 2 is `not applicable` without a CHANGELOG, and item 5 leaves closed sprints out. |
| `steward paper status --format json` | `steward.paper_status/0.1` | `since_submission` on each paper with a `manifest-submitted.json`: the inputs added, changed and removed since it was saved, or the error when it cannot be read. |
| `steward research map --format json` | `steward.research_map/0.1` | No new field: a benchmark contract's optional `study` and `prior_work` IDs appear as edges. |
| `steward check --format json` | `steward.report/0.1` | No new field: the result of R-91 (review rounds, advisory) in the new area `review`. |
| `steward interface --format json` | `steward.interface/1` | `"deprecated": "2.0"` beside each `legacy_argv`. |

Two commands print text for terminals, CI and agents alike: `steward sprint close ID` and
`steward sprint serial -- CMD`, which exits with CMD's exit code.

## More JSON documents (0.27.0)

| Command | Schema | What it holds |
|---|---|---|
| `steward authorize verify TAG --format json` | `steward.authorize_verify/0.1` | The result for an existing tag. On success it includes the action, object, signer, expiry and trust source. On rejection it includes the failed step and exits 1. |
| `steward constitution --format json` | `steward.constitution/0.1` | The bundled constitution version and article headings in descending article order. Use the text forms `steward constitution --version` and `steward constitution --changes` for the scalar version and version history. |
| `steward hooks status --format json` | `steward.hooks_status/0.1` | Local pre-commit and pre-push hook paths, ordered by modification time with missing hooks last. Each hook is managed, modified, unmanaged or missing. The executable field reports whether a regular file has an execute bit. |
| `steward integrity access DATASET --consumer STUDY --use develop --format json` | `steward.integrity_access/0.1` | The recorded policy verdict and its reason. A denial exits 1. |
| `steward study fingerprint ID --format json` | `steward.study_fingerprint/0.1` | Recorded and actual digests and the state of each file, newest first by modification time. Changed or missing files exit 65. |
| `steward talk values --format json` | `steward.talk_values/0.1` | The talk, linked paper, values registry path, computed values and per-value errors. A computation error exits 1. |
| `steward release readiness [VERSION] --format json` | `steward.release_readiness/0.1` | The checklist for the next release: `version`, `tag`, the `previous` release tag, the overall `state` (`ready`, `not ready` or `unknown`) and ten `items` in checklist order, each with its `id`, `title`, `state` (`pass`, `fail`, `unknown`, `not applicable`), `detail` and `fix` (the command or file to act on). Exits 0, 1 or 3 to match the state. Advisory: it signs, tags and writes nothing; no network call. See [Release software and containers](guides/release.md#release-readiness-one-checklist-before-you-tag). |
| `steward tokens trend --format json` | `steward.tokens_trend/0.1` | Observed tokens grouped by sprint (the default), agent or day (`--by`), newest first: each group's input, output, cache and reasoning tokens where the logs record them, the usage records counted and those missing, and the task count; a count the logs lack is null and named in `unavailable`, never zero. `--format svg` draws it. No network call. See [Track tokens per task](guides/tokens.md#see-the-trend-0270). |
| `steward charts --format json` | `steward.charts/0.1` | Additions only: the entry `tokens-trend` (`steward tokens trend --format svg`), first. |
| `steward sprint list --format json` | `steward.sprints/0.1` | Sprint plans by window start, newest first, with ledger state counts, agents and their task counts, merged, accepted and reworked counts, report paths and ledger times. See [Browse sprint history](guides/sprint.md#browse-sprint-history). |
| `steward session history --format json` | `steward.handoffs/0.1` | Parsed handoffs, newest first, with commit, task and decision counts between entries and the paths of added records. See [Read session handoff history](guides/single-project.md#read-session-handoff-history). |

Use `steward hooks status` for the terminal view of the current installation. It reads Git's effective hook
location, including `core.hooksPath`, and checks the local files without running them. Use
`steward check --rule R-31 --format json` for the configured ledgers' chain diagnostics.

## More JSON documents (0.26.0)

| Command | Schema | What it holds |
|---|---|---|
| `steward charts --format json` | `steward.charts/0.1` | The SVG charts the CLI draws for the project, newest first: each with its `id`, `title`, the `argv` that prints the SVG to standard output, `available` (with a `reason` when not) and the records it is drawn from (`source`). No network call. See [Find the charts a project can draw](guides/charts.md). |
| `steward research map --format json` | `steward.research_map/0.1` | The research map: nodes by kind (questions, research records, prior work, studies, benchmarks, runs, results, validations, papers, talks), newest first within a kind, each with its repository-relative `path`, `state` and `marks` (`dead-end`, `contradicts`, `superseded`, `stale`); the `edges` the records hold; and `dangling`, each reference to a missing file with the file that names it. `--format svg` draws it. No network call. See [Map the research record](guides/research-map.md). |

`steward diff runs --svg -` prints the run chart alone to standard output (no table), so a script can capture it;
with `--json` or `--format json` it exits 64. `--svg FILE` is unchanged.

## More JSON documents (0.25.0)

| Command | Schema | What it holds |
|---|---|---|
| `steward validation list --format json`, `validation show ID --format json` | `steward.validations/0.1` | The validation records, newest first, each with its evidence state, `supersedes`, `superseded_by` and `current`; the claims grouped by where they are made, with their current outcomes; the current `contradictions`; records that cannot be read (`invalid`). `show` exits 65 for an unknown or unreadable record. See [Record how a claim was validated](guides/validation-records.md). |
| `steward review status [ROUND] --format json` | `steward.review_round/0.1` | Each review round, newest first: its comments in reviewer order with their dispositions, links and responses, and the round's `gate`. Exits 1 while a shown round is not eligible. See [Answer a review round](guides/review-rounds.md). |
| `steward review impact ROUND --format json` | `steward.review_impact/0.1` | Every paper file, figure, table and number changed since the submitted manifest, each with the comments that link it; a change no comment links is flagged. Exits 1 while a change is unexplained. |
| `steward paper status --format json` | `steward.paper_status/0.1` | Each paper, newest first: its spec, venue, build state and PDF, its paper rule results, the inputs the submission manifest would mark missing, and optional `since_submission` changes from a saved manifest. See [Keep paper numbers true to results](guides/paper.md#see-paper-readiness). |
| `steward talk status --format json` | `steward.talk_status/0.1` | Each talk, newest first: its plan, its export and its layout checks (R-28). See [the talk quick start](quickstart-talk.md#see-talk-status). |
| `steward path --format json` | `steward.path/0.1` | The eight stages of the path to publication, from review back to prior work, each with its state, its next step, its rule results and its records (newest first). `[path] hide` leaves stages out. See [Follow a project's path to publication](guides/publication-path.md). |
| `steward check --format json` (and `--output FILE`) | `steward.report/0.1` | Additions only: R-90 (validation records, advisory) and its area `validation`. Without validation records it is one NOT_APPLICABLE result. |
| `steward sprint status --format json` | `steward.sprint_status/0.1` | Additions only: a check run under the serial lock carries `"serial": true`; a `done` item may be a `{command, serial}` table. See [Run a supervised sprint](guides/sprint.md). |

Use `steward check --rule R-91` to check both comment readiness and unexplained changes. The default gate treats
R-91 as advisory. A named gate can include R-91 in its `require` list. Set `require_validated = true` under
`[gates.<name>]` to require each claim in the claim map to have a current validation past `planned`. These checks
read local records.

## More JSON documents (0.24.0)

| Command | Schema | What it holds |
|---|---|---|
| `steward plans --format json` | `steward.plans/0.1` | Every plan of the project (roadmap rows of the index, release specifications, sprints, milestones), newest first, each with its `path` and `line`, its recorded state, its progress (the same counts as `steward sprint status` and `steward timeline`) and its drift. See [Plan to a deadline](guides/timeline.md#list-project-plans). |
| `steward timeline --events --format json` | `steward.timeline_events/0.1` | Every dated record on one time axis, newest first: milestones with their buffers and moved dates, decisions, releases (local `v*` tags), papers, reviews, research records, sprint windows and their tasks. Each event names its source file and line. `--all-projects` adds the projects the exchange names that are on disk. `--format svg` draws the schedule. No network call. See [Plan to a deadline](guides/timeline.md#the-research-timeline-and-the-schedule). |
| `steward next --format json` | `steward.next/0.1` | Additions only: `since`, what changed after the last session handoff (commits, decisions, exchange items received, sprint events, release tags), newest first, each with its `kind`, `id`, `title`, `source`, `line` and `time`. See [Where you are, what is next](guides/next-and-tidy.md). |
| `steward task board --format json` | `steward.task_board/0.1` | Additions only: each task's `owner`, `implementer`, `window`, and `stale` with `stale_reason` (the rule of `steward tidy`). |
| `steward authorize pending --format json` | `steward.authorize_pending/0.1` | Additions only: for a waiting payload, `sign_argv` and `sign_command`, the `sign` command bound to the payload's SHA-256 with `--expect-sha256`; null otherwise. See [Sign ahead, or sign later](guides/signing-ahead.md#sign-later-the-queue). |

In a gate, `steward plans --format json` shows which plan has drifted from its record, and `steward timeline --events
--format svg` draws the schedule as a build artifact; neither opens a network connection.

## More JSON documents (0.23.0)

| Command | Schema | What it holds |
|---|---|---|
| `steward agents status --format json` | `steward.agents_status/0.1` | Each agent CLI the delegation names (`claude-code`, `codex`, `antigravity`, `muse`): available, limited until a time, signed out or missing; its role (master or worker); its last record in the availability ledger. Read from the ledger and PATH; no agent is run. See [Delegate to other agents](guides/delegation.md). |
| `steward sprint status ID --format json` | `steward.sprint_status/0.1` | Additions only: a delegated task's row has `delegation` (its role, agent, `until`, the review brief and its attempts, newest first); `auto` is a task agent. |
| `steward next --format json` | `steward.next/0.1` | Additions only: the kinds `task_review` (a worker's task waiting for `steward sprint accept`) and `task_limited` (a task waiting for a reset time). |
| `steward tokens report --format json` | `steward.tokens_report/0.1` | Additions only: a delegated task's `attempts` (newest first), each with its agent, model, outcome and tokens. |

In a gate, `steward agents status --format json` tells a script which workers can take a task now; a task in review
appears in `steward next --format json` until the master accepts it.

## More JSON documents (0.21.0)

| Command | Schema | What it holds |
|---|---|---|
| `steward explain R-42 --format json` | `steward.explain/0.1` | The rule's name, version, area, what it checks, why, what a PASS does not mean, its fix, and every result code with a one-line description or its own fix (0.23.0: every code has one). `steward explain --all --format json` lists every rule. |
| `steward check --digest-only --against report.json --format json` | `steward.digest/0.1` | The present digest of the report's inputs, and `current`. No rule is evaluated. |
| `steward init --dry-run --format json` | `steward.init_plan/0.1` | What `init` would create, skip, update or print, the `steward.toml` tables it would append, and the next commands. Nothing is written. |
| `steward skills list --format json` | `steward.skills/0.1` | The bundled skills by bundle, with their descriptions. In a project with `[skills]`, the canonical folder, the skills in it and the state of each copy (the codes of R-60). |
| `steward next --format json` | `steward.next/0.1` | The resume pointer (the handoff's next steps and open decisions), the nearest milestone with its blockers, what waits on the human and on agents, and the tidy counts. Each item names its source record and one command. `--now TIME` evaluates at another time. |
| `steward tidy --format json` | `steward.tidy/0.1` | Stale tasks, contradicting statuses, stale pages, exchange items, leftovers and memory entries, with the thresholds used. Read-only. |
| `steward notifications --format json` | `steward.notifications/0.1` | One feed, newest first: each item's `id`, `time`, `kind`, `source`, `title`, `command` and `urgent`. `--against REPORT` adds the gates that turned not eligible since that report. No network call. |
| `steward decisions --format json` | `steward.decisions/0.1` | Dated decisions and open questions with their options, each linked to a local file and line. |
| `steward upgrade --check --format json` | `steward.upgrade/0.1` | The installed and newest known versions, their source, the install method and the exact install command. Local release notices only, unless `--online`. See [Upgrade the CLI](guides/upgrade.md). |
| `steward issues inbox --format json` | `steward.issues_inbox/0.1` | Received toolkit defect reports grouped by fingerprint. See [Report a toolkit defect](guides/report-a-defect.md). |
| `steward timeline --format json` | `steward.timeline/0.1` | Milestones plus date, scope and order drift and changes with or without a matching decision. |

### Status and record views

| Command | Schema | What it holds |
|---|---|---|
| `steward task board --format json` | `steward.task_board/0.1` | The board path, when configured, and task IDs, paths, statuses and closed and archived flags; each task's owner and implementer (from its header lines), its newest recorded window (`task-tokens`, `agents` or the sprint ledger, else null), and `stale` with `stale_reason`, by the same rule as `steward tidy`. `--now` evaluates staleness at another time. Without `[tasks]`, it searches `development/tasks/**/*.md`. |
| `steward authorize pending --format json` | `steward.authorize_pending/0.1` | Queued payloads include their nonce, action, scope, budget, expiry, object hash and payload SHA-256. Only items in state `waiting` carry a digest-bound signing command (`sign_command`, `sign_argv`). A tag that fails verification has state `unverified` and carries `reason`. The top-level `waiting` count includes both states. `--all-projects` includes local peers and reports skipped peers. Current payloads carry a repository ID, so `requester` is null. |
| `steward authorize list --format json` | `steward.authorize_list/0.1` | Authorization and anchor tags with verification results. |
| `steward authorize keys --format json` | `steward.authorize_keys/0.1` | The trust root in use, its commit, and the allowed signers with key types and fingerprints. |
| `steward sprint status ID --format json` | `steward.sprint_status/0.1` | The sprint window, dispatch mode and ordered task list with ledger state, limits, checks and recorded branch and commit. |
| `steward session start --format json` | `steward.session_start/0.1` | Constitution version and the configured handoff path, text and last commit details. The text is null when the handoff is absent. |
| `steward study show ID --format json` | `steward.study_show/0.1` | The study record, its path and its check status. |
| `steward integrity status --format json` | `steward.integrity_status/0.1` | Frozen snapshots, proposed amendments and recorded dataset roles. |
| `steward spend status --format json` | `steward.spend_status/0.1` | Call counts and recorded costs against the project cap. |
| `steward release status --format json` | `steward.release_status/0.1` | Public release status and unpublished tags from local Git records. |
| `steward channel status --format json` | `steward.channel_status/0.1` | Declared tools and their last recorded channel, tag and switch time. |
| `steward paper values --format json` | `steward.paper_values/0.1` | Computed registry values and per-value errors. |
| `steward paper displays --format json` | `steward.paper_displays/0.1` | Display IDs, labels, outputs and missing files. |
| `steward paper citations --format json` | `steward.paper_citations/0.1` | Local verification count, mismatches, unverified citations and bibliography problems. |
| `steward talk plan --format json` | `steward.talk_plan/0.1` | Stage, missing fields and the suggested pattern and slide count when the required fields are present. |
| `steward talk prefs --format json` | `steward.talk_prefs/0.1` | Resolved preferences and the source layer for each value. |

The pending queue's `object` identifies what is being authorized.
`payload_sha256` fingerprints the complete request for that authorization, including its scope and expiry.
The paper and talk JSON views are read-only. Use their text mode for `--write`, `--record`, `--fetch`,
`--write-outline` and `--set`. For token reports from configured local logs, see [Track tokens per task](guides/tokens.md).

### Is a saved report still current?

`steward check` writes the files it read into the report (`verdict.inputs`) beside
the `inputs_digest`, and a digest of the repository's file list (`verdict.tree_digest`).
`steward check --digest-only --against FILE` reads those again, hashes the same
files with the function the check uses, and lists the file names again. It
evaluates no rule.

```bash
steward check --output .steward/report.json
steward check --digest-only --against .steward/report.json --format json
```

`current` is `true` only when every listed input has the same bytes, no file was
added or removed, and the report was written by this version of Steward. The
`changed` list names the inputs that differ or cannot be read. Write the report
with `--output`: the check leaves that file out of the file list, and so does
`--digest-only` for the file given with `--against`. A report written before
0.21.0 lists no inputs; `--digest-only` exits 65 for it. Settings outside the
repository, such as the installed tools a rule calls, are not in the digest.

### Area and scope

Each result in a report names its `area`, the first area that lists its rule
(R-02 and R-03 are in `contract` and `benchmark` and name `contract`). The
report's `verdict.scope` says what the run covered: `full` is `true` for a run of
every area, `areas` lists the areas of a scoped run, and `rule` names the rule of
`steward check --rule R-xx`.

### Locations in result details

A detail that points into a file uses these keys.

| Key | Meaning |
|---|---|
| `path` | The file, relative to the repository root, with `/` separators. |
| `line` | A 1-based line of `path`. |
| `column` | With `line`: the 1-based character column on that line. With `row` (a table record, as in R-75 and R-83): the table's column. |
| `end_line` | The last line of a span that starts at `line`. |

A `line` without a `path` is not a location: R-28 names a PDF page that way.
`row` counts records of a table, which is not the same as a line when a cell
holds a line break. R-07, R-09 and R-57 gained locations in 0.21.0.

### Not configured (exit 78)

A command that needs a project exits 78 when no `steward.toml` is found, in this
folder or a parent. With `--format json` it also prints a `steward.error/0.1`
document on stdout (`code` is `not_configured`, with a `hint`). The prose on
stderr is unchanged. Before 0.21.0 the same case exited 64.

The same document, with `code` set to `invalid_input` and `exit` 65, is printed
when `steward notifications --against FILE --format json` is given a file that is
not a check report.

### Documents without a `--format` option

`steward interface --format json` also lists two commands that write JSON by
default: `paper manifest` (`steward.submission_manifest/0.1`) and `shards plan`
(`steward.shards/0.1`). Both schemas are in `schemas/`, like every other
schema the interface names.

2026-11-27 · W05 status reference · Codex CLI 0.171.0 · OpenAI · exact model ID unknown · verified with worked-example fixtures.
