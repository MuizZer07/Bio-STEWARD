# Resource Traffic Control (1.3)

Many jobs and agents on one machine compete for the same memory, GPU and disk. **Resource Traffic Control (RTC)**
is how Bio-STEWARD shows who holds the machine's run slots, who waits for one, and how a person pauses everything
new. It works like air traffic control at an airport. Every aviation word has a plain meaning beside it, because you
are a researcher, not a pilot.

| RTC word | Plain meaning | What it is built on |
|---|---|---|
| airspace | the one slot table for this machine (a shared `slots_dir`), or this repository's when none is shared | `[run] slots_dir`, `STEWARD_SLOTS_DIR` |
| cleared (running) | the job holds a slot | a permit of `[run] slots` |
| holding (queued) #N | the job waits its turn, first come, first served | `steward run --slot NAME --wait` |
| expected start | when a queued job should get its slot, from the holders' `--estimate-min`; never a promise | the run's estimate |
| NOTAM (blackout) | a worker (an agent) is closed until a time | `steward agents blackout` |
| ground stop | a person paused every new run on this machine; running jobs continue | `steward rtc ground-stop` |
| RTC monitor (watchdog) | the sprint's memory and swap watchdog | `[sprint] watchdog` |
| traffic advisory (file overlap) | two parallel tasks of a sprint change the same files | the tasks' branches and worktrees |

Nothing you wrote is renamed: `[run] slots`, `slots_dir`, `[sprint] watchdog`, the recorded state `stopped by
watchdog` and every JSON key keep their names.

## See the board

```bash
steward rtc status                  # or --format json (steward.rtc_status/0.1)
```

```
RTC (Resource Traffic Control) · airspace: shared machine (~/slots)
gpu  1/1 busy · 1 queued
  gpu.0  cleared (running)  proj-a  run 20261207T090100Z-1a2b3c4d  since 09:01 (~40 min)
  #1  holding (queued)  pid 4821  expected start ~09:41
NOTAM (blackout)  codex closed until 2026-12-08 09:00 (usage limit)
```

Status reads the slot records; it never takes a slot's lock, so looking cannot make another job fail.

## Wait your turn

`steward run --slot NAME --wait` joins the queue and prints `holding (queued) for slot 'NAME', #N in line`. Jobs
start in arrival order. A run **without** `--wait` takes a free slot only when nobody is queued; otherwise it exits 75
with the number queued. `--wait-timeout S` leaves the queue after S seconds.

Give `--estimate-min M`: the queued jobs' expected start is computed from it.

Runs started by Bio-STEWARD before 1.3 leave no record and do not queue: while a job waits behind one, its slot
shows as `busy (holder unknown: a run from before 1.3)` and the expected start as unknown.

## Ground stop (a person's command)

```bash
steward rtc ground-stop --reason "disk nearly full"
steward rtc resume --reason "space freed"
```

While a ground stop is active, no new `steward run`, sprint attempt or coworker launch starts on this machine, in
any project; jobs already running continue. It is never lifted by itself. Both commands run only at a terminal: an
agent can neither set nor lift one. They are recorded in `rtc.jsonl` beside the blackouts record (owner-only), with a marker file: if the record is
removed or damaged, new runs are refused rather than the stop lifted.

## Release a slot

```bash
steward rtc release gpu --reason "stale record"          # clears records whose holder has ended
steward rtc release gpu.0 --reason "stuck job"           # a running holder: a person, at a terminal, confirms
```

A slot held by a running job cannot simply be unlocked: releasing it **stops that run**, after you confirm, with
the checks `session close --end` uses (the run's own lock in this repository, its process and start time). It works only for a run of the repository you are in;
otherwise it prints the process to stop there. Agents never release another job's slot.

## Traffic advisories

During a sprint, `rtc status` warns when two tasks that are running or in review change the same files:
`traffic advisory (file overlap): S T2 and T5 both change 3 file(s) (…)`. It is advice before merge, never a gate.

A 75-second playback of a planted fault, with the board: [the worked example](../assets/rtc-demo.svg).

## Agents

Install the `resource-traffic-control` skill (`--kits manage`): it tells an agent to read `rtc status` before
heavy work, to queue with `--wait`, and never to stop another job or touch a ground stop.
