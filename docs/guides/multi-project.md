# Multi-project governance

For a lab or team running several projects and agents. Each project keeps its own repository; they share one
process.

- **One constitution** (`steward constitution`): the same rules on authority, records, change, review, releases,
  continuity and privacy in every project (R-51).
- **Requests between projects** (`exchange/`): items with IDs, a state machine and an append-only ledger. A project
  files a request in its outbox; the other `steward exchange pull`s it from the committed revision, `respond`s, and
  the requester sees the decision as an observation. Projects without Bio-STEWARD get a one-way item to export
  (R-53, R-54).
  - **Outgoing screening.** Before filing a request, response, one-way item or release notice, Steward screens
    the rendered bytes and destination path against all configured term lists, local user paths and controlled-access
    accessions. Restoring a historical outbox item also passes this outbound check. A refusal writes neither the
    item nor its filed event. `steward exchange export ID` screens the complete rendered export again, so edits
    are checked before export. Missing, unreadable or malformed term lists refuse the operation. An inline
    R-07 marker has no effect on these screens. Term hits are identified by list name and line number.
  - **Your recipient's public term lists (1.3):** for an item addressed to a peer declared under
    `[exchange] peers`, `exchange new`, the pre-commit hook and R-53 also apply the peer's committed term lists
    marked `public = true`, for the path the item will have in the peer's `inbox/`. The peer would refuse such a hit
    on receipt. A hit refuses the commit and names file:line and the peer's list:line, never the term. Reword the
    line: name projects by their exchange code and give paths repository-relative. An undeclared or unreadable peer
    (or one reachable only by URL: checks never fetch) is reported as "recipient terms not checked": an advisory
    detail in R-53 and a notice at commit. Only items not yet committed are checked.
  - **Your own term lists first:** `receive` and `pull` check an incoming item against this project's R-07 term
    lists and local-path check, for the path it would have in `inbox/` (and, for your own item imported from the
    peer's inbox, at its `outbox/` path). On a hit, nothing is written for that item and the lines are named, never a
    private list's term (an ID that matches one is withheld too). An item holding a NUL byte is refused: R-07 would
    skip it as binary. Ask the sender to re-file it in generic words, or take it anyway with `--allow-terms`
    (recorded in its receipt).
  - **Superseded or withdrawn:** a received request, defect, feedback or question still open can be closed as
    `steward exchange state ID superseded --by NEW-ID` (another item received from the same sender) or
    `withdrawn --note WHY` (also through `respond`). Release notices and received responses cannot. When its receipt
    holds the file's hash (items received since 0.9.0), the command says the file may go: remove it with `git rm`;
    the ledger keeps the receipt and R-53 accepts the gap, and the sender's copy is never received again. Close it
    later with `state ID closed`.
  - **What the other side reported:** `steward exchange status` shows, for each of your own items, the furthest
    state the receiver reported (shipped beats a later accepted) and the latest one when it differs.
- **Release notices:** a library `announce`s each release to its declared consumers, who acknowledge, then adopt
  (after their parity check) or decline.
- **Reference notices (1.3):** a registry project that supersedes a shared reference snapshot files one `reference`
  notice (`REF`) per consumer, with the same states; adopting needs the re-pin to pass R-92. See
  [Share reference snapshots](reference-snapshots.md).
- **Agent attribution:** `steward agents attempt|score|event` records which model did what, and no attempt is scored
  by its author (R-62). `steward agents list` shows it per task. See [The agents ledger](#the-agents-ledger).
- **Shared run slots:** `[run] slots_dir` lets several checkouts share one limit on heavy jobs; see
  [Resource Traffic Control](rtc.md).

## Clearances: what the states are called (1.3)

`steward exchange status` shows each state in words a person reads at a glance. They are display words only: `--format
json`, the ledger and every peer keep the `steward.exchange/1` states, so no project needs to upgrade.

| Wire state | Shown as | Meaning |
|---|---|---|
| filed | Filed | the item is on the board |
| acknowledged | Acknowledged, or **Assigned** when a task names it (its `**From:**` line) | received; someone owns it |
| verified | Verified | reproduced or confirmed |
| accepted | **Go-ahead** | will be done in a named version |
| deferred | Holding | not now; retargeted |
| declined | Declined | not done, with the reason |
| shipped | Delivered | in a release |
| adopted | Adopted | the requester runs it |

## Readback (1.3)

As a controller's instruction is read back by the pilot, the receiver of a request can restate its Verify lines in
its own words, so a misread request is found when it is acknowledged, not at release:

```bash
steward exchange readback APP-REQ-001 --verify "the report names the file" --verify "exit code 0" --verify "…"
```

Give `--verify` once for each Verify line, in order. It writes a response (`## Readback`, and the sha256 of the bytes
read) and changes no state on either side. When the sender pulls it, `exchange status` shows `[read back 3/3]`, or
`[readback MISMATCH]` when the request changed after it was read back or a line was not restated. The sender then
checks the restatements by eye: readback is a conversation, not a gate.

## Record a state for several messages

`steward exchange state ID [ID ...] STATE` accepts one or more message IDs followed by the new state.
Steward checks and reports each transition in argument order. A failed transition produces a nonzero exit
code. Successful transitions are recorded even when another ID fails. Options such as `--note` apply to each
ID, and each transition still needs to meet the usual requirements.

## Exchange delivery

Set a peer's ref once in `steward.toml`. Use its shared branch for exchange records, so pulls can find committed
items while the peer's checkout is on a feature branch.

```toml
[exchange]
code = "ABC"
peers = { DEF = { path = "../peer", ref = "dev" } }
delivery_days = 14
```

A short ref such as `dev` names a branch. A full ref such as `refs/remotes/origin/dev` names a locally available
ref. A peer can also use `url = "https://git.example.org/team/peer.git"` with a ref. URL checks fetch the ref
into a temporary repository. A plain path such as `DEF = "../peer"` still reads the checkout's committed `HEAD`.

Steward also reads the machine's project registry. It looks at the committed `HEAD` of registered checkouts that
declare `[exchange]` and name this project as a peer or send it an item. It also checks registered recipients for
receipts. Declare the path and ref if multiple registered checkouts use the same code.
Set `STEWARD_NO_REGISTRY=1` to use declared peers only.

`steward session start` and `steward exchange status` show which items are waiting in each direction. Use
`steward exchange pull [PEER]` to receive them and commit the new inbox files and ledger so the sender can see
the receipts. Steward checks the receiver's ledger chain and compares the receipt hash with the item's bytes.
Older acknowledgements recorded before receipt hashes still count. If a ledger cannot be read or its chain has
a break, status marks the delivery as unchecked.

Use `steward exchange respond ID STATE --note TEXT` to file a reply and record the state. Every reply is titled
`Re: <peer item ID>`, so it can be matched to the inbox item by ID. The full outgoing response and its path
still pass through the outgoing term scan. If the scan refuses the response, it names the field that matched,
such as the title or note, and identifies the term list entry without printing the term.

A response is a decision on an existing item. To record your next step after receiving a response, use
`steward exchange state ID STATE --note TEXT` with your own outbox item's ID.

To retract a response you sent, run `steward exchange state RESPONSE_ID withdrawn --note "Reason"`.
Keep the response file and commit the ledger entry. The peer's next `steward exchange pull` records the
withdrawal, including for a response it already received. The withdrawn response stays in the exchange
history. R-53 reports it as information and no longer checks its target or answer binding.

R-53 reports an advisory when an outbox item is older than `delivery_days` and has no matching receipt. The
default is 14 days. Check the receiver's ref and ask the receiver to pull and commit its receipt.

**An item edited after the peer received it** (0.22.0): when one of your outbox items differs from the bytes the
peer's committed receipt records, R-53 is INCOMPLETE at once with `R-53.receipt_mismatch`, whatever the item's age
and before any response arrives. The message names both sha256 hashes and the commit the peer received. There are
two ways out:

```mermaid
sequenceDiagram
  participant A as This project (outbox)
  participant B as Peer (inbox, ledger)
  A->>B: item ABC-REQ-001 filed and committed
  B->>B: exchange pull: receipt records its sha256 and the commit
  A->>A: item edited
  Note over A: steward check: R-53.receipt_mismatch (INCOMPLETE), at once
  alt restore the received bytes
    A->>A: git show <commit>:exchange/outbox/ABC-REQ-001.md
    Note over A: R-53 clears
  else file the revision anew
    A->>A: restore, then file ABC-REQ-002 with the revision
  end
```

- restore the received bytes (`git show <commit>:exchange/outbox/<ID>.md > exchange/outbox/<ID>.md`), which clears
  it;
- or restore them and file the revision as a new item with a new ID.

## Files that are not part of the exchange

R-53 checks the fixed layout of `exchange/`: an unknown entry is a FAIL (`R-53.unknown_entry`). Since 0.22.0 it
leaves out an entry that is **untracked** and either

- ignored by git (one `git check-ignore`, run with the same safe git settings as every other git call), or
- an OS metadata file: `.DS_Store`, `Thumbs.db`, `desktop.ini` (any case) or an AppleDouble `._*` file.

```mermaid
flowchart LR
  E[an entry R-53 does not know] --> T{tracked by git?}
  T -- yes --> F[🔴 FAIL R-53.unknown_entry]
  T -- no --> G{ignored by git, or an OS metadata name?}
  G -- yes --> S[⚪ left out]
  G -- no --> F
```

A file manager that writes `.DS_Store` into `exchange/` no longer blocks the gate or the pre-commit hook. A tracked
unknown file, or an unknown file that is neither ignored nor an OS metadata file, still FAILs. A tracked `._ID.md`
file is read as an item, as before. Outside a git repository nothing is tracked or ignored, so only the OS metadata
names are left out.

## The agents ledger

`[agents]` in `steward.toml` turns on an append-only ledger (`development/agents.jsonl`) of who attempted each task
and who scored it. Since 0.22.0 it can also say **who may score whom**, and hold what a performance ledger needs.

```toml
[agents]
# scorer = [the authors whose attempts it may score]
may_score = { final = ["impl"] }   # the final reviewer scores implementers; never the reverse
```

| Setting | Who may score an attempt by `impl` | Who may score an attempt by `final` |
|---|---|---|
| no `may_score` (as before 0.22.0) | any agent but `impl` | any agent but `final` |
| `may_score = { final = ["impl"] }` | `final` | no one |
| `may_score = {}` | no one | no one |

The author never scores its own attempt, whatever the table says. `steward agents score` refuses a score outside
the table (exit 64) and writes nothing; R-62 FAILs a hand-written one (`R-62.not_permitted`). An override
(`--override REASON`) is checked against the table too.

**What an attempt can record.** Each option is optional; an attempt without them is recorded exactly as before.

| Option | Recorded as |
|---|---|
| `--estimate-file FILE` | `estimate`: the JSON object in FILE (assumptions, effort, cost, tokens: any fields) |
| `--harness`, `--harness-version` | the harness that ran the agent, beside `--provider` and `--model` |
| `--suggested` | the model suggested for the task (as before), next to the one used |
| `--parent TASK` | the parent task |
| `--status` | the task's status at this attempt |

**Milestones.** `steward agents event TASK --kind KIND --time T` records when a task was `assigned`, `implemented`,
`reviewed`, `merged` or `verified`. T is an ISO 8601 time with a time zone (`2026-11-27T10:00:00Z`). Record each
reassignment as another `assigned` event, or as a new attempt by the new agent.

```mermaid
flowchart LR
  AS[assigned] --> AT["agents attempt<br/>(estimate, harness, parent, status)"]
  AT --> IM[implemented] --> RV[reviewed]
  RV --> SC["agents score<br/>(only a scorer may_score allows)"]
  RV --> MG[merged] --> VF[verified]
```

```bash
steward agents attempt T-7 --agent impl --provider p --model m --estimate-file estimate.json --harness h --harness-version 1.2
steward agents event T-7 --kind implemented --time 2026-11-27T11:00:00Z
steward agents score T-7 --attempt 1 --scorer final --score 4 --rubric review-v1
steward agents list
```

`steward agents list [TASK]` prints each task with its attempts (their estimates and scores) and events. Every list
is newest first: tasks by their newest record, attempts by number, scores by when they were recorded, events by
their time. `--format json` writes the same as a `steward.agents_list/0.1` document, in the same order; a field an
attempt did not record is `null`. `steward tokens report` reads attempts as before; events and the new fields do not
change its windows.

## Report a toolkit defect

`steward issue "…"` or `steward issue --from-last-error` files a screened defect item in `exchange/outbox/`,
addressed to `STW` (or `[report] to`); the toolkit side groups what it receives with `steward issues inbox`. Filing
needs no network. See [Report a toolkit defect](report-a-defect.md).

## Correct a response you sent
A sent response is never edited. `steward exchange respond ABC-REQ-007 --correct XYZ-RSP-012 --note "The version is 1.2.1."`
writes a new response that names the wrong one. It works for a finished item too, and no state changes.
