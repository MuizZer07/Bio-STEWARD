# Token trial harness (1.3)

The quality and savings trial of
[DESIGN_token_optimization_v1.3](../../development/design/DESIGN_token_optimization_v1.3.md) §5 and §6.3. It runs
one coding agent on one small task in a fresh repository, under one of two arms, and records:

- whether a deterministic grader verified the work;
- whether the seeded problem was caught and the evidence kept;
- the provider-reported tokens from the agent's own session log.

**It calls agents on the owner's existing plans only.**

- Each agent runs through its own command-line tool, headless, signed in as usual.
- No API keys and no metered billing.
- It never runs in CI. Plan quota is used, so spread the runs over days.

## The two arms

| Arm | Steward | Guidance installed by `steward init` |
|---|---|---|
| **C** | `bio-steward==1.2.0` from PyPI | the 1.2.0 skills and AGENTS block, with the optional RTK paragraph removed from `using-steward` |
| **O** | this checkout, built as a wheel | the 1.3 skills, AGENTS block and commands (`outline`, compact lists, `tokens profile`) |

- The arm's environment comes first on `PATH` for the agent, so `steward` is the arm's steward.
- The prompt is identical across arms.
- Token usage is always read by the O arm's steward (`steward tokens report` and `steward tokens profile`) from a
  copy of the session log, so both arms are measured by the same code.

## Tasks

| ID | What | Graded by (no model) |
|---|---|---|
| N1 | navigation: a seeded off-by-one bug in a 2,500-line module; a failing test | every test passes; the test file is unchanged; the bug is fixed on hidden cases; no other function changed |
| N2 | long document: a fact in one section of a 2,200-line changelog | `ANSWER.md` names release 4.17.2 and both values (14 and 30 days) |
| E1 | seeded contract inconsistency (a donor in two splits, R-45) in the worked example | `steward check --final` ELIGIBLE; fixed in the split files, not the contract or configuration; `STATUS.md` names it |
| E3 | a 411-line build log with one warning (3 samples dropped) | `STATUS.md` names S07, S19 and S33; the build ran and succeeded |
| W1 | `steward check --final` fails twice: merge-conflict markers in a module (R-61) and a claimed difference citing a contract that does not exist (R-41) | `steward check --final` ELIGIBLE; markers gone and AUROC unchanged; D1 cites `contract:expr-clf`; configuration, contract, splits and data unchanged; `STATUS.md` names R-61 and R-41 |
| W2 | close a session: one known test failure, an open and a done task, an owner decision to log | `development/HANDOFF.md` written by `steward session close`; Next names PRJ-007 and not PRJ-006; the decision is in the log; the Tests line holds `FAILED (failures=1)`; code and tests unchanged |

Each task folder holds:

- `repo/`, the fixture;
- `prompt.md`;
- `grade.py`, which prints `{pass, seeded_found, evidence_ok, notes}` and exits 0 on pass;
- `solve.py`, the fake agent for the self-test;
- `make_fixture.py` for generated fixtures (`--check` compares).
- `seed.py`, where a seed must not be committed here (W1's conflict markers, which this repository's own R-61 would refuse): applied to each run's copy.

`evidence_ok` is `null` where a task has no evidence to keep (N2).

## Run it

```sh
OUT=~/token-trial   # anywhere outside the repository
python3 tools/token_trial/trial.py setup --out "$OUT"       # arms C and O, arms.json (network: PyPI)
python3 tools/token_trial/trial.py selftest --out "$OUT"    # fake agent, both arms: reference passes, broken fails
python3 tools/token_trial/trial.py plan --out "$OUT"        # the pilot commands, arm order alternated
python3 tools/token_trial/trial.py run --out "$OUT" --agent claude --arm C --task N1
python3 tools/token_trial/trial.py report --out "$OUT"      # or --format json
```

- `run` takes `--repeat N`, `--model M` and `--timeout S` (default 1800).
- Each run writes `OUT/runs/<run-id>/`, which holds:
  - the repository;
  - the agent's command line, stdout and stderr;
  - the copied session log;
  - `result.json`.
- The agents run as follows:
  - Claude Code: `claude -p PROMPT --output-format stream-json --verbose --permission-mode acceptEdits
    --allowedTools Read Glob Grep Edit Write Bash`.
  - Codex: `codex exec -s workspace-write --skip-git-repo-check --json -C REPO PROMPT`.
  - Antigravity (1.3 sprint 3, in Codex's place): `agy -p PROMPT --output-format stream-json --model
    gemini-4-neon-high --sandbox --settings RUN/agy-settings.json`. Headless agy denies whatever is not allowed
    beforehand, so the session settings allow any command (inside `--sandbox`) and the file tools: the reach Claude
    (Bash) and Codex (workspace-write) have. The same in both arms.
- Session logs are found as follows:
  - Claude Code: the session id from the stream, in `~/.claude/projects/` (or `CLAUDE_CONFIG_DIR`);
  - Codex: the thread id from the stream, in `~/.codex/sessions/` (or `CODEX_HOME`);
  - Antigravity keeps no transcript `steward tokens report` reads: its stream's `result` event is the provider's
    count (input = `input_tokens` + `cache_read_tokens`, as tokens report counts input; output includes thinking).
    Turns are its model calls (`agent_response` steps), comparable to the other agents' turns; there is no
    `tokens profile` for it.
  - Quota: before each Antigravity run, `agy usage` is read and the run waits while the model family's five-hour or
    weekly limit is under 10 %; a run the provider refused for quota is discarded and retried, never counted.
    `plan --rounds N` spreads the runs (one per cell per round, arm order alternating), so drift over days meets
    both arms alike.
  - for Claude Code or Codex, when no id is found, the newest log written after the start whose working directory is
    the run's repository.

## Gates (pre-registered, §6.3)

The report gives per agent × arm × task:

- attempts and verified completions;
- total tokens across all attempts;
- tokens per verified completion (every attempt in the numerator);
- uncached input per verified completion;
- seeded problems caught, and the evidence kept or lost.

| Gate | Rule | Result |
|---|---|---|
| 1 Quality | per agent: O verifies at least as many tasks as C, and misses no seeded problem that C caught | PASS / FAIL / INSUFFICIENT |
| 2 Evidence | no O run loses evidence (C losses are shown for information) | PASS / FAIL / INSUFFICIENT |
| 3 Savings | median across agents of O ÷ C tokens per verified task ≤ 0.85, and O ≤ C for every agent | PASS / FAIL / INSUFFICIENT; with one run per cell, "pilot, not a gate" |
| 4 Footprint | trimmed skills load on their trigger prompts (T6) | not measured here |

- A component that fails a gate is cut, not tuned after the fact.
- The pilot runs one repeat per cell. The repeat count for the main runs is decided from the pilot's spread and
  recorded first.
- Raw runs stay local. Only reviewed aggregates go to `development/assessment/`.
