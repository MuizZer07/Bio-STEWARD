# Share reference snapshots across projects (1.3)

Several projects often analyse against the same external reference data: pathway gene sets, identifier maps,
annotations. Some sources serve only their current release, so a copy taken once must be kept. **Reference
snapshots** name those bytes once, in a registry project, and check that every project that pins them reads exactly
those bytes. Rule **R-92** checks the bytes, rule **R-93** reports a project still on a superseded snapshot, and the
release audit keeps files that may not be redistributed out of a release.

![Reference snapshots: the registry records a snapshot and keeps its files in a store outside git; each project pins it and R-92 checks the bytes; supersede sends a notice to each consumer, who adopts after re-pinning or declines with a reason; R-93 reports behind; the release audit refuses non-redistributable files by hash](../assets/reference-snapshots.svg)

## 1. Record a snapshot (in the registry project)

The registry is an ordinary Bio-STEWARD project you choose. It has no service and no server.

```bash
steward references snapshot fetched/pathways --id pathways-2026-11 --reference pathways \
  --store ~/references/sha256 \
  --source "pathway database" --url https://example.org/pathways --version 89 \
  --licence CC-BY-4.0 --terms-url https://example.org/terms --redistribute yes
```

```
wrote references/pathways-2026-11.toml: 2 file(s), content ID sha256:5c1f…; 2 copied into the store
```

- The record `references/<id>.toml` (`steward.reference_snapshot/1`) lists every file with its SHA-256 and size,
  the sources with their licence and terms, and where the bytes are kept (`[[location]]`).
- The **content ID** is the SHA-256 of the sorted file list (name, hash, size). Sources, places and dates are left
  out, so the same bytes always get the same content ID. An existing ID with other bytes is refused; the same bytes
  under a second ID are allowed, and `references status` names both.
- The files are copied into a **content-addressed store** outside the project: `<store>/<sha256[:2]>/<sha256>`.
  There is no default store. Give `--store` the first time; the answer is written into the record's `[[location]]`
  and used from then on. On a terminal the command asks; off a terminal it refuses and says to pass `--store`. A
  store inside the project's working tree is refused, because it is not a durable copy. Add more durable copies
  with `--location-url URL` (a lab server, an archive deposit).
- `--redistribute` is `yes`, `no` or `unknown` (the default). Anything but `yes` keeps the files out of a release.

```bash
steward references verify pathways-2026-11   # every store reachable offline, against the hashes
steward references status                    # records, pinned roles, notices sent
```

## 2. Pin it (in each project)

```bash
steward references pin pathways-2026-11 --from ../registry/references/pathways-2026-11.toml
```

This writes a byte-identical copy of the record to `development/references/`, so the checks run offline. Then name it
in `steward.toml` and put the files (copied or linked from the store) in the role's folder:

```toml
[references]
registry = "REG"                                    # the registry's exchange code (informational)
uses = { pathways = "pathways-2026-11" }            # the reference name is the role
paths = { pathways = "data/references/pathways" }   # where this project reads the files
```

`steward check references` then runs **R-92** for each role:

| Finding | Status |
|---|---|
| a file's bytes differ from the record (names the file, the recorded and the actual hash) | FAIL |
| a file of the snapshot is missing from the folder | INCOMPLETE |
| a file in the folder is not in the snapshot (a stray copy mixes snapshots) | FAIL |
| the record copy is missing, invalid or does not give its content ID | FAIL |
| every file matches | PASS |

OS metadata files (`.DS_Store`, `Thumbs.db`, `._*`) are ignored. Every `steward check` reads the files again; within
one long-running process (the MCP server) hashes are cached by device, inode, size and modification times.

### Two snapshots of one reference

When the reference version is itself an analysis factor, pin named roles. Each role is checked on its own.

```toml
[references]
uses = { pathways = { current = "pathways-2026-11", previous = "pathways-2026-05" } }
paths = { "pathways.current" = "data/ref/pw-current", "pathways.previous" = "data/ref/pw-previous" }
frozen = ["pathways.previous"]   # compared against on purpose: never reported behind
```

## 3. Supersede it, and adopt or decline

In the registry, after recording the newer snapshot:

```bash
steward references supersede pathways-2026-05 pathways-2026-11
```

This writes `superseded_by` into the old record and files one **reference notice** (`REG-REF-001`, …) to each
project in `[exchange] consumers`: two-way when the consumer is a reachable peer, one-way otherwise. The notice
carries both snapshot IDs, the new content ID and the new record. Running it again files nothing twice.

Each consumer pulls the notice (`steward exchange pull REG`). Until it acts, **R-93** reports the pinned role
INCOMPLETE ("pinned to pathways-2026-05, superseded by pathways-2026-11 on DATE"), and `steward next` and
`steward notifications` list the notice with its action. R-93 is advisory: it blocks only a gate that requires it.

- **Adopt:** re-pin, then answer.

  ```bash
  steward references pin pathways-2026-11 --from REG-REF-001   # the record, from the notice
  # name pathways-2026-11 in [references] uses and put its files in the role's folder
  steward exchange respond REG-REF-001 adopted --note "re-pinned"
  ```

  `adopted` is refused until `uses` names the new snapshot, its record copy carries the notice's content ID, and
  R-92 passes for it. The ledger entry records the content ID.

- **Decline** with a reason, for example a paper frozen on the old snapshot:

  ```bash
  steward exchange respond REG-REF-001 declined --note "the paper is frozen on the old snapshot"
  ```

  R-93 then reports PASS for that pair, quoting the reason.

A record copy whose `superseded_by` is set is behind too, notice or not.

## 4. Licence: keep restricted files out of a release

A snapshot is not redistributable when any source says `redistribute = "no"` or `"unknown"`, or when it records no
source. `steward release audit` and R-42 (the same function) compare every file in `dist/`, and every member of its
wheels, zips and tarballs, by hash with those files. A match is refused with `reference_not_redistributable`, naming
the file, the member, the snapshot and the source. Matching by hash catches a renamed copy.

What it cannot see: a file **derived** from a restricted source (a filtered table) has other bytes, so the audit does
not find it. Bio-STEWARD records no lineage for derived files, and does not claim to.

## What it does not do

- It never downloads: verification is by hash against kept copies, because some sources serve only their current
  release.
- It never puts reference files into git.
- Study records do not cite a role yet (`@pathways.previous`), and the extension has no view of references.
