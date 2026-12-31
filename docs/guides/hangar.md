# The Hangar: find the tool that you forgot

Steward can do many things, and nobody remembers them all. The Hangar looks at your project and says three things: which tool would help here,
which ones you already use, and what else there is.

![The Hangar in three parts: suggested for this project, on in this project, and available](../assets/hangar.svg)

```bash
steward hangar
```

You can also tell your agent: **"Look in the Hangar for tools that this project should use."** In VS Code it is [a section of its own](vscode.md#the-hangar-which-tool-would-help-here), with buttons.

## What it suggests, and why

At most three suggestions at one time, and each one names the file that caused it. They come from fixed signs in your files. No AI
looks at them, and nothing leaves your computer.

| It sees | It suggests |
|---|---|
| 📓 decisions with a date in your own notes or ADR files | copy them into the decision log |
| 🔢 a LaTeX paper with numbers typed into it | tie each number to its result file |
| 🧬 scripts that name public data, and no study record | keep a record of the data you use |
| ⏱️ a script that starts a long job with `nohup` or SLURM | start it with limits and a record |
| ⚖️ a licence and a list of packages, and nobody compares them | check that the licences fit |
| 📖 a long README and no short explanation | write a short story of the project |

A sign can be wrong: it does not know why you work in your own way. Say so once, and it is not suggested here again:

```bash
steward hangar no decisions          # not for me
steward hangar undo decisions        # suggest it again
steward hangar no all                # no suggestions at all
```

This is kept on your computer (`.steward/hangar.json`) and is not shared with others who work on the project. `steward next` shows the first suggestion in one line.

## Take over what you did by hand

Two tools can take in what you have. A decision counts when its heading starts with a date or ends with one in brackets, or when a line `Date:` stands below it. First you see every line that would be added, and the names of the new forms; nothing happens without `--yes`.

```bash
steward hangar import decisions          # shows it
steward hangar import decisions --yes    # does it
```

| | What is written | Your own file |
|---|---|---|
| 📓 `import decisions` | each decision with its date, its words, and the file and line that it came from. Headings inside a decision become bold lines | stays as it is |
| 🔢 `import paper` | the paper's settings, and `numbers-in-the-text.md` next to it: the numbers that stand in the text today, for you or your agent to tie to result files | stays as it is |

- New lines go to the end of your decision log. Nothing that already stands there changes.
- What is not taken is named with its reason: a decision whose status is not a clear yes, one without a date, a file that is not UTF-8 text, words outside the decisions.
- It is all or nothing: when one step fails, the others are taken back.
- After `import paper` the checks ask for what is still missing, so the gate can say NO-GO until the forms are filled in.

From then on, write in one place only: two lists that both grow soon say different things.

## Switch on, switch off

```mermaid
flowchart LR
    A(["steward hangar on NAME"]):::cmd --> B["shows the new files,<br>the settings and the cost"]
    B --> C{"--yes?"}
    C -->|no| D["nothing is written"]
    C -->|yes| E["the tool is on"]
    E --> F(["steward hangar off NAME"]):::cmd
    F --> G["our unchanged files go;<br>yours stay"]
    classDef cmd fill:#1d7a4e,color:#fff,stroke:#1d7a4e
```

- **On** copies what your agent needs to know (its skills) and adds the settings. It names the cost first: how many words your agent loads in every session, and what would be downloaded later.
- **Off** removes only the skill files that Steward wrote and nobody changed. Your records, your settings and every file that somebody changed stay.
- If your project signs its settings, a change to `steward.toml` needs your signature, as always.
- The checks and Steward itself are always on.

## Learn how one works

`steward hangar manual NAME` shows one tool on one screen: what goes in, what comes out, when to use it, what to say to your agent, and what it costs.

```console
$ steward hangar manual paper
Papers: the manual
Tie every number in a paper to the result file it comes from.

  your text and result files  →  compares each number, figure and citation  →  a list of what no longer agrees

When            You write a preprint, a paper or a thesis.
Tell your agent "Set up our paper with Steward, and tie its numbers to our results."
Or yourself     steward init --paper
```

For programs: `steward hangar --format json` and `steward hangar manual NAME --format json`. What `on`, `off` and `import` show ends with a plan number; `--plan NUMBER` does exactly that plan, or nothing ([JSON](../ci.md#discover-json-output)).
