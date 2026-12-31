# Connect Google Colab

If you have Google Colab, Steward can show what you have left there and which machines are still running. It is an
add-on: without Colab, everything else works the same.

```mermaid
flowchart LR
  A["1. Install<br/>Google's colab program"] --> B["2. Sign in<br/>in your own terminal"]
  B --> C["3. Accept Colab's terms<br/>once, in the browser"]
  C --> D["4. Turn it on<br/>in steward.toml"]
  D --> E["compute status"]
```

```bash
steward compute setup colab      # the steps, and which are done; it changes nothing
steward compute status           # units left, the rate now, machines still running
```

Whether you accepted Colab's terms cannot be seen from here. Google shows that only when a machine is first asked for.

**Tried for real (1.7.0):** a six-hour statistics job, approved once with a passkey, ran on three machines, one after another. It took
5 h 57 min and 0.47 Colab units, and no finished step was lost. We calculated 3 of its 40 results again on a laptop: identical. The job has to
save its own state, and a Colab CPU machine can be much slower than your laptop, so compare both first (`steward compute options`).

## Before you sign in

Google's program asks for wide access: your Google Cloud data and the files it makes in your Drive, besides Colab itself.
Decide whether that is fine for the account you use. The sign-in stays in Google's program. Steward never reads or keeps it.

One sign-in serves every project on the computer. `colab whoami` shows the account, and `colab logout` ends the sign-in.

## Turn it on in a project

```toml
[compute.colab]
upload = ["scripts/**", "data/public/**"]   # the only files that may leave this computer
accelerators = ["cpu", "T4"]                # other machines are refused
max_hours = 6
```

An empty `upload` list, the default, lets nothing leave.

A steward older than 1.7.0 cannot read a `steward.toml` with this section: upgrade it everywhere you use the project, also for its git hooks and the editor, before you add it.
Where your settings are signed, adding the section needs your signature.

## Here or there?

```bash
steward compute options --estimate-min 180 --output results/out.csv -- python scripts/simulate.py
```

It lists this computer and each Colab machine that can do the job, with the time for waiting, set-up and work, the units, and one recommendation with its reason.
**You choose.** It starts nothing.

- Every figure says where it comes from: measured, estimated or unknown. **If one part is unknown, there is no total.**
- `--gpu`, `--gpu-mem MB`, `--mem MB` and `--larger-model` say what the job needs. `--stay "REASON"` says that its data may not leave this computer.
- `--prefer fastest` or `--prefer units` changes what matters. Without it, long work goes to Colab to take load off this computer, and short work stays here.
- **Waiting times are this computer's own history.** Google publishes none. A range appears after 20 requests on at least 3 days.
- `steward compute check T4` asks Google now. It rents a machine and releases it at once, so only a person can start it.

## Run a job there

```mermaid
flowchart LR
  A["runs add --on colab"] --> B["you sign with your passkey:<br/>files, machine, hours, units"]
  B --> C["run --queue ID"]
  C --> D["rent"] --> E["set up"] --> F["job"] --> G["bring back,<br/>compare hashes"] --> H["stop,<br/>confirm it is gone"]
```

```bash
steward runs add --title "Embed the corpus" --estimate-min 90 --on colab --machine T4 \
  --upload "data/public/*.csv" --requirements requirements.txt --output results/embeddings.npz -- python scripts/embed.py
steward runs approve RUN-001        # gives the link that you sign with your passkey
steward run --queue RUN-001
```

| Option | What it does |
|---|---|
| `--machine cpu`, `T4` or `L4`, `--high-mem` | the machine. You choose; Steward uses no other |
| `--upload GLOB` | files to take along, at most 100 MB together. Files that the command names go by themselves |
| `--fetch PATH URL sha256:...` | a large public input that the machine fetches itself and checks |
| `--requirements FILE`, `--apt PACKAGE` | what to install there first |
| `--output PATH` | a file to bring back, from the repository folder; all of them at most 100 MB packed. **Everything else is lost** when the machine stops, and a run that does not write all of them counts as failed |
| `--keep PATH` | a file to copy here about every 5 minutes **while the job works**, so that a lost machine costs minutes and [the next machine goes on from it](#long-jobs-several-machines-one-approval); at most 25 MB together |
| `--machines N` | with `--keep`: how many machines may work on the run, one after another, inside the same hours and units |
| `--max-hours`, `--max-units` | the most this run may use. Usual units: 8 for a T4 run, 2 for a CPU run |
| `--larger-model` | the job uses a larger model than your local one |

Write paths in the command from the repository folder: the machine has another folder. A folder that the command names needs its own `--upload "FOLDER/**"`. An output that
exists here already is replaced when the run finishes, and `runs add` says so; name it with `--upload` as well if the job should go on from it.

**Whose approval?** You approve [with your passkey](overnight-runs.md#who-approves); one signature can cover several CPU and T4 runs, and at a terminal you can answer `y` instead.
An L4, or a larger model on any machine, needs a signature of its own each time.
Units you already have, used inside the limit you approved, do not count as spending. Steward never buys units.

**No machine free?** Steward asks again at growing intervals until the approval ends. Nothing is rented meanwhile. `--wait-timeout SECONDS` ends the wait sooner, and
Ctrl-C ends it now. **The approval still counts** if no machine was rented; once one was, the approval is used up.

**A second choice** is part of what you approve: `--else here --else-after 3` runs the job on this computer if no machine was free within 3 hours. `--else cpu`, `T4` or `L4`
names another machine. Without `--else`, the job never moves.
`--else here` does not go with `--fetch`, `--requirements` or `--apt`: Steward fetches and installs only on the rented machine.

**Several projects** share your units. Steward sets the units of a running job aside on this computer, so two projects cannot be promised the same ones.

**If this computer sleeps or goes offline,** the job goes on. Results wait on the machine until the approved hours or units are used up; then the machine
is asked to release itself, and what was not brought back is lost. If the steward process ended, `steward compute resume RUN_ID` takes the run up again.

**Colab can take a machine back at any time,** with everything on it, long before the approved hours are over. Outputs come back only when the job ends.
In our own tests two jobs of two hours finished, and a T4 was gone after 23 minutes. **Two CPU machines, approved for eight hours, were both gone about 3 hours after they started.** We do not
know the rule behind it. So a long job works in parts, and Steward looks after them:

## Long jobs: several machines, one approval

Name the file in which the job saves its state with `--keep`. You sign once; Steward does the rest.

```mermaid
flowchart LR
  S(["you sign once"]) --> M1["machine 1"]
  M1 -->|"state, every 5 min"| K[("the last state,<br/><b>on your computer</b>")]
  M1 -->|"about 2.5 h of work,<br/>or machine lost"| G{"Colab confirms:<br/>machine gone?"}
  G -->|yes| M2["machine 2<br/>goes on from the state"]
  K --> M2
  M2 --> R(["result, checked"])
  style S fill:#dcfce7,stroke:#16a34a
  style R fill:#dcfce7,stroke:#16a34a
  style K fill:#dbeafe,stroke:#2563eb
```

```bash
steward runs add --title "Long test" --estimate-min 360 --max-hours 8 --on colab --machine cpu --output results/out.json --keep results/state.json \
  -- python scripts/long_job.py results/out.json results/state.json
```

| What happens | What Steward does |
|---|---|
| a machine has worked for about 2.5 hours | stops the job, brings the last state here, stops the machine, starts the next one |
| Colab takes a machine back | goes on from the last copy: **some minutes of work are done again** |
| this computer was offline | goes on when the connection is back, first with the question whether the old machine is gone |
| the job itself fails, or you press Ctrl-C | ends the run. No further machine |
| two machines in a row saved nothing new | ends the run: more machines would not help |
| the steward process ended, or this computer restarted | nothing by itself. `steward next` shows the command: `steward compute resume RUN_ID` |

**You approve the whole:** the number of machines, and the hours and units of all of them together. There are never two at once, and none is asked for after the approval has ended (24 hours).
Give some hours more than the estimate, because about ten minutes of each machine are kept free for bringing the files back. `--machines N` sets the number, and `--machines 1` turns this off. An L4, a larger model and
`--else` always mean one machine.

Your part:

- **The job does the saving.** It writes its state to a second file and then renames that file, so that it is never half written, and **it starts from the state file when there is one**. One state file is
  better than several: several are copied one after the other and need not fit together. What was done since the last saved state is done again.
- **Copies arrive only while this computer is awake and online.** The first one comes after about 5 minutes. A Mac does not fall asleep by itself while Steward follows such a run; closing the lid still puts it to sleep.
- **The project can change meanwhile.** Every machine gets the files as you approved them.
- **A kept file is not a result.** It lies under `.steward/compute/RUN_ID/kept`, the newest copy and the one before it. To get the same file as a result too, name it with `--output` as well.
- **When the run ends without a result,** Steward says where the last state is and which commands go on from it. That is a new run with a new approval, and the state file must then be allowed by `upload` in `steward.toml`.

A long job that cannot save its state is better split into runs of an hour or less, each with its own `--output`.

**Ctrl-C stops the job and the machine.** Limits of this computer (memory, silence) do not apply there.

**What the unit limit cannot do:** if this computer is offline and the machine cannot release itself, units go on being used until Google stops it.

## Try a larger model on a batch of prompts

```mermaid
flowchart LR
  P["prompts.jsonl"] --> A["your local model<br/><b>here</b>"] --> C["compare"]
  P --> B["a larger model<br/><b>on Colab</b>"] --> C
  C --> R["report: right answers,<br/>time, how many prompts<br/>tell the two apart"]
```

A recipe, not a command: copy [model_batch.py](files/model_batch.py) into your project and change it as you like. Prompts go in as a file and answers come back as a file.
Ollama runs on the rented machine and only that machine can reach it.

```bash
# one line for each prompt: {"id": "1", "prompt": "...", "expect": "..."}     ("expect" may be missing)
python scripts/model_batch.py run prompts.jsonl results/local.jsonl --model qwen3.5:9b

steward runs add --title "Larger model, 200 prompts" --estimate-min 60 --on colab --machine T4 --larger-model \
  --output results/larger.jsonl -- python scripts/model_batch.py run prompts.jsonl results/larger.jsonl --model NAME --install

python scripts/model_batch.py compare prompts.jsonl results/local.jsonl results/larger.jsonl results/report.md
```

- **One model for each run.** A lost machine then costs one model's answers, not all of them.
- **A model larger than the card** (about 15 GB on a T4) uses the machine's memory for the rest: ask for `--high-mem`. A 17.7 GB model worked that way.
- **Compare first,** on a small set that you choose, before you trust a larger model with the work. The report says when too few prompts tell the two apart.
- **The model's digest** says which file its name stood for. It is saved with every answer, and answers without one are not compared. Add `--digest` to refuse any other file.
  The same name can be another file on a Mac than on Linux, so the two can differ in more than size.
- **Stopped?** Each answer is saved when it is made; run it again with the same answers file and only the missing prompts are asked. To go on with an answers file on Colab, name it with
  `--upload results/larger.jsonl` too; without that, the job starts anew and replaces the file. It must be allowed by `upload` in `steward.toml`, as the prompts are. The answers come back when the job ends; those of a job that failed are in the `partial` folder that Steward names. For a long batch add `--keep results/larger.jsonl`: then the answers so far are here even if the machine is lost.
- A study design that names a model keeps that model. Changing it is an amendment.

## Reading the status

| It says | It means | Do this |
|---|---|---|
| units left, used now | from Google, at this moment | nothing |
| a machine, "not started by this project" | it runs and uses units; another project or you started it | stop it in Colab if you do not need it |
| machines: unknown | Colab's two answers did not agree | try again, or open **Runtime, Manage sessions** in Colab |
| "may still be running" | Colab did not confirm that a machine stopped, or nobody looks after its run | the command it names: `steward compute stop RUN_ID` or `steward compute resume RUN_ID` |
| Next: ... | the one step that is missing | that step |

**Unknown is never zero.** When Steward cannot tell whether a machine is running, it says so and the command ends with exit code 3.

For scripts, `--format json` gives the same facts (`steward.compute_status/0.1`).
