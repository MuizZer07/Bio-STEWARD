# Move or close a study

A study can outgrow its repository, or end. This page has the steps for both, and the commands that catch what is easily
lost on the way.

```mermaid
flowchart TD
  Q{What happens<br/>to the study?}
  Q -- "it goes on, in its own repository" --> M1["1. Commit it in the source"]
  M1 --> M2["2. Copy it, same paths"] --> M3["3. study import-record"] --> M4["4. git add,<br/>study import-check"]
  M4 -- "a file is hidden or missing" --> M2
  M4 -- "all match" --> M5["5. Push to a private remote"] --> M6["6. Check a fresh clone"]
  Q -- "it ends" --> C1["1. Copy what the result cites"]
  C1 --> C2["2. study deletion-list"] -- "still in use" --> C1
  C2 -- "list written" --> C3["3. You delete, by explicit path"] --> C4["4. Record that it is closed"]
```

| Command | What it does | What it never does |
|---|---|---|
| `steward study import-record` | writes `development/imports/ID.json` from a source commit | change the source, or copy a file |
| `steward study import-check` | compares this repository with the record | count an old freeze as one of this repository |
| `steward study deletion-list` | writes `development/closings/ID.json`: path, size, SHA-256 | delete anything |

## Move a study

| | Step | Why |
|---|---|---|
| A1 | **Decide and record.** Write down who approved it, what moves, what stays, and what must not be copied: drafts, letters, private terms. | The new repository may have other readers. |
| A2 | **Name the source commit.** Commit the study there first. | The record refuses uncommitted changes. |
| A3 | **Copy, do not move.** Same relative paths, byte for byte. | Frozen lists and scripts name files by path. |
| A4 | **Give the new repository its own Steward**, pinned, then `git init` and `steward init`. | It needs its own identity and ledgers. |
| A5 | **Write the import record.** | It keeps the hashes, the old freezes and the old runs. |
| A6 | **Do not join ledgers, and do not freeze again.** | A line of one ledger does not fit another, and a new freeze would give an old protocol a wrong date. |
| A7 | **List large data that stays behind**, with sizes and the scripts that name its path. | Someone will look for it. |
| A8 | **List what no longer works** in the new place: links, tools of the old project. | |
| A9 | **Add, check, commit.** Create the remote as private, look that it is private, then push. | |
| A10 | **Check a fresh clone**, not your working folder. Run the study's own tests there too. | A clone has only what git carried. |
| A11 | **Leave a pointer in the source.** The frozen originals stay. Work there ends. | |

```bash
# A3: in the new repository, copy the study from the commit. The folder must not exist there yet: tar replaces files.
test ! -e studies/alpha && git -C ../old archive COMMIT -- studies/alpha | tar -x -f - -C .

# A5: write the record (the source is only read)
steward study import-record alpha --from ../old --commit COMMIT --source OLD --path studies/alpha

# A9: add, check, commit
git add studies/alpha development/imports/alpha.json
steward study import-check alpha

# A10: after the push
git clone REMOTE /tmp/fresh && steward study import-check --repo /tmp/fresh
```

- `--source` is a neutral name, such as the project's exchange code. The folder of your computer is not written.
- `--path` may be given several times. `--leave-out PATH` names what you did not copy on purpose. The record keeps that name.
- A link or a submodule has no content to compare, so you must leave it out by name.
- Files kept in Git LFS cannot be compared: git holds only a pointer to them. Leave them out by name.
- **Private terms:** the record is checked against the private lists of both repositories, and refused if a path has such a term. A run label that has one is
  left out. Frozen files outside the study are counted, not named.
- Commit the source's ledgers first. If the source keeps them out of git, their history cannot be recorded, and the command says so.
- The configuration and the ledgers of the old repository cannot be imported.

### What the check says

```text
alpha: imported from OLD at 4f0c2a91d7be, recorded 2026-03-02
  files: 5 of 6 match and are in git
    studies/alpha/PROTOCOL.md: hidden by your own ignore rule *.md (~/.gitignore_global, line 3); add it with git add -f
  history: 1 freeze(s) of OLD; none is a freeze of this repository
    frozen 2024-03-05 at OLD at 4f0c2a91d7be  alpha-v1 (active): 1 file(s) as frozen, 1 missing, changed or not in git
```

| It says | What to do |
|---|---|
| `missing` | copy the file again: `git -C ../old show COMMIT:PATH > PATH`. The command in A3 leaves out files that `.gitattributes` marks `export-ignore` |
| `changed` | the bytes differ: an edit after the copy, or line endings that a `.gitattributes` rule (`eol`) changed. The same command brings the exact bytes |
| `right here, but git holds other bytes` | `git add` again. If it stays, git changes line endings: turn that off for these files (`-text` in `.gitattributes`) |
| `link` | put the file itself there |
| `hidden by … ignore rule` | `git add -f -- PATH` |
| `not added to git` | `git add -- PATH` |

The command ends with exit code 65 while anything is wrong. An old `[[frozen]]` set has no date of its own, so it shows the
date of the commit that recorded it.

### The trap: your own ignore rules

A rule in your global git settings, such as `*.md`, hides files in every repository. `git add` says nothing. The working
folder looks complete and the clone is not. Steward names each such file:

- when `steward init` has just created it (run `git init` first);
- when you freeze it, or record its frozen set;
- in `steward study import-check`;
- at `git push`, if the Steward push hook is installed: files that a frozen set or an import record names.

The push hook only warns. It does not stop the push for this.

## Close a study

| | Step | Why |
|---|---|---|
| B1 | **Copy small outputs that a result cites** into the repository, and let the result name the copy. | The result must stay readable. |
| B2 | **Write the deletion list.** | It keeps name, size and SHA-256 of what is gone. |
| B3 | **Delete by explicit path only.** You do this, from the list. | No pattern can take too much. |
| B4 | **Keep protocols and results.** Files of an active frozen set need a signed retirement first. | They are the record of a negative result. |
| B5 | **Record the state**: closed, pending or moved, with the reason. | |

```bash
steward study deletion-list alpha studies/alpha/raw data/alpha-large.h5
```

No list is written while something still names one of the files:

| Still in use when | Example |
|---|---|
| another study's record names it | an input that two studies share |
| an active frozen set names it | also a set that is declared but not recorded yet |
| a result names it or its folder, or it is one | a file or folder with `result` anywhere in its name, also one that git does not hold; a study's `results`, the claims file, `values.toml` |
| the import record of another study names it | the files of a study that moved here |
| it is sealed data, a ledger, the configuration or an earlier deletion list | |

**Only copies.** The list says for each file whether the last commit holds it as it is now (`in_git`), and the command names those it does not hold. Look at them before you delete.

Other files that name the path, such as scripts, are shown as a note. Look at them yourself. The search finds paths that are
written out as text. A result that is not plain text, such as a PDF or an image, cannot be fully searched and is named. The search does not find a path that a script puts together, or a use in another repository. Without
[study records](research-records.md), Steward cannot know what another study uses, and says so.

If the project keeps study records, B5 is in the study's file: take the deleted files out of its
`inputs`, set `status = "retired"`, and write the reason in `notes`. The deletion list keeps the names and hashes.

## Not built yet

These are put off until the steps above have been used more often:

- commands to `export` and `import` a study, which would copy the files too, with a dry run;
- a command to `close` a study, and a "moved to" state that a check could follow;
- comparing file permissions. Only the bytes are compared.
