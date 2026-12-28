---
name: resource-traffic-control
description: Share the machine's run slots with other jobs and agents - ask for a slot, wait in the queue, read steward rtc status; never stop another job or touch a ground stop.
---

# Resource Traffic Control (RTC)

Use this before heavy work (training, large downloads, many parallel jobs) on a machine other jobs or agents share.
Start by saying in one line that you are using this skill and why.

RTC uses airport words, each with a plain meaning:

| Word | Plain meaning |
|---|---|
| cleared (running) | the job holds a slot |
| holding (queued) #N | the job waits its turn, first come, first served |
| expected start | when a queued job should get its slot, from the holders' estimates; never a promise |
| NOTAM (blackout) | a worker (an agent) is closed until a time |
| ground stop | a person paused every new run on this machine; running jobs continue |
| traffic advisory (file overlap) | two parallel tasks of a sprint change the same files |

## 1. Look before you start
```bash
steward rtc status                 # slots busy and queued, notices, a ground stop, advisories
```
- A **ground stop** is active: start nothing; tell the human and wait. Only a person lifts it.
- A **traffic advisory** names your task: tell the human before you merge; coordinate, never overwrite.
- `steward compute status`: Colab units and machines. Unknown is not zero. Setup and sign-in are the human's.
  "May still be running": give the `compute stop` or `compute resume` command it names, at once.

## 2. Ask for a slot
```bash
steward run --slot NAME --wait --estimate-min M -- COMMAND   # queues behind earlier jobs; M helps others plan
```
Give an honest estimate (the run-estimate skill). Without `--wait`, a busy slot exits 75: wait or report; do not
retry in a loop.

## 3. Never
- stop, kill or release another job's slot (`steward rtc release` of a running job is a person's, at a terminal);
- set or lift a ground stop (`steward rtc ground-stop`, `steward rtc resume` are a person's);
- start the same heavy job outside `steward run` to skip the queue.

A stale record (its holder ended) may be cleared with `steward rtc release NAME --reason TEXT`; it frees nothing that
is in use.

## 4. When the researcher is away
`steward researcher status` says `away`, `overnight`, `paused` or `overdue`. Queue, don't wait:
- continue the eligible work only, the sprint's own tasks inside its envelope; a question for the researcher becomes
  a decision record (`steward researcher decisions`), not a stop;
- never set availability, approve an envelope or `sprint add` a task (each is the researcher's, at a terminal);
- `paused` is a ground stop for this project: start nothing; `overdue` widens nothing.
