# Publish stable releases, keep development private

Steward supervises two repositories for a project: the **private development repository** (`origin`, where every
branch, record and review lives) and the **public repository**, which receives one clean commit per release.

```mermaid
flowchart LR
  subgraph Private["Private: development"]
    D[branches · development/ · exchange/ · reviews] --> T[tag vX.Y.Z]
  end
  T -->|steward release publish| S[staging clone<br/>export · scrub · licence gate]
  S -->|--push| P[(Public repository<br/>one commit per release)]
  P -->|steward channel use NAME stable| U[projects that use it]
  D -->|steward channel use NAME dev| U
```

## Set it up once
```bash
steward release setup            # asks: mirror (A) or open development (B), the public repository, the public author
# or, for an agent:
steward release setup --mode mirror --remote https://github.com/org/tool.git \
  --author "Name <your no-reply address>"
```
This writes a `[publish]` table. Your working checkout and its `origin` are never changed.

## Publish a release
```bash
steward release publish v1.2.0 --dry-run    # export the tag's public files and scan them; writes nothing
steward release publish v1.2.0              # commit and tag it in the staging clone (.steward/publish/)
steward release publish v1.2.0 --push       # push that commit and tag to the public repository
steward release status                      # the last public release; what is not yet published
```
What publishing does:
- exports the **tag** (never the working tree), keeping `[publish] include` minus `exclude`; `development/`,
  `exchange/` and `.steward/` are never published;
- removes private item IDs from the published changelog;
- refuses on configured term-list hits, local user paths, controlled-access accessions or open licence findings (R-79 – R-81);
- commits as the declared public author, so your private address never appears.

The public history reads one commit per release; the changelog is its timeline. Outside pull requests on the public
repository are carried back to the private one by hand.

## Bio-STEWARD release-day checklist

1. Create the GitHub Release from the public tag. **Publish release** builds the Python distributions and the VSIX,
   records their SHA-256 checksums in the job summary and checks which versions are new.
2. Review the build summary and the version decisions. The maintainer reviews the `pypi` and `marketplace` deployments
   in GitHub Actions and approves the jobs that should publish. Open VSX also uses the `marketplace` environment.
3. Verify the published versions and the VSIX and checksum attached to the GitHub Release. To exercise the version
   checks without uploading, dispatch **Publish release** on a tag whose versions are already live using
   `gh workflow run publish.yml --ref vX.Y.Z` from the public checkout.

If a publish job fails after another succeeds, use **Re-run failed jobs** to keep the original build and version
decisions. For a manual fallback, verify the checksums and use the same checked files. Upload the wheel and source
distribution with `twine` using an authorized PyPI credential, upload the VSIX through the Marketplace publisher
portal or with `vsce publish --azure-credential`, and upload the same VSIX to Open VSX with `ovsx publish`.

## Confirm a release or authorize it for CI

`release publish --push` and `release go-public --apply` show the release tag, the SHA-256 digest of the
scanned public tree, the destination remote and the branch. With both standard input and standard output attached
to a terminal, answer the `[y/N]` prompt to proceed. Enter, EOF or a negative answer cancels the operation.

For CI, configure `[policy]` and pin the maintainer's trust root outside the repository. Set
`STEWARD_TRUST_BASELINE` to the trusted policy commit and `STEWARD_TRUST_SIGNERS` to the maintainer's SSH allowed-signers
content or the path to that file. Use the same trust root in the maintainer's checkout when preparing and
reviewing the authorization. Keep the signing key with the maintainer.

1. Run the intended release command without a terminal and without `--authorization`. It prints the plan and the
   exact `steward authorize prepare` command, including the plan hash, scope and expiry, then exits 65 before using
   the remote. Run that prepare command in the release checkout.
2. Review the scope and the payload hash from `steward authorize pending --format json`. The maintainer runs
   `steward authorize sign NONCE --expect-sha256 HASH` in their own terminal. Make the signed
   `steward/auth/NONCE` tag available to the release checkout.
3. Run the intended release command again with `--authorization steward/auth/NONCE`. The authorization is checked
   against the freshly scanned export. For `go-public`, it also binds the owner, the public and development names,
   and the requested visibility.

Steward records consumption in the pinned baseline's authorization ledger before starting the operation. Use one
persistent release checkout or persist that ledger between CI jobs and serialize them against the same ledger.
Obtain a fresh authorization after a failed attempt that recorded consumption. For the signing key's confirmation
policy, see [Sign ahead, or sign later](signing-ahead.md).

## Use the stable or the development version
A project that uses another of your tools declares both sources once:
```toml
[[channel]]
name = "bio-steward"
stable = "git+https://github.com/org/tool.git"
dev = "git+ssh://…/tool-dev.git"   # the private development repository
installer = "uv-tool"     # or pipx, pip
```
```bash
steward channel use bio-steward stable --tag v1.2.0 --yes   # test the public release
steward channel use bio-steward dev --yes                   # back to development
steward channel status
```

## Check for a CLI upgrade

```bash
steward upgrade --check
steward upgrade --to 0.21.0
```

`steward upgrade --check` reports the installed and newest known versions, the install method (a stable or dev
channel when the install matches the `[[channel]]` declaration above) and the exact install command; `--to` runs it
after you confirm in the terminal. See [Upgrade the CLI](upgrade.md).

## Later: open development (model B)
`steward release setup --mode open` prints the plan: move `development/` and `exchange/` to a private records
repository (`[paths] records`), and the history's author addresses and commits with private content, with two
options: a fresh public history at the next release, or a rewrite (only with a signed approval). It moves, rewrites
and pushes nothing itself.

## Go public in one command

When a project that has been developed privately goes public with a release mirror, the whole procedure is one
command:

```bash
steward release go-public --owner OWNER --name NAME            # readiness and the plan; nothing changes
steward release go-public --owner OWNER --name NAME --apply    # run it
```

1. **Readiness.** The latest `v*` tag (or `--tag`) is exported and scanned exactly as `release publish` would: private
   item IDs and terms, local paths, controlled-access accessions, binary files, and the licence gate at public strictness. Each kind of finding
   comes with its fix. `--apply` refuses while any remains.
2. **The plan**, in order: rename the development repository to `NAME-dev` (it stays private; GitHub redirects the
   old address until the public repository takes the name), point `origin` at it, create the public repository
   `NAME` **private**, record `[publish] remote` if missing, and publish the tag.
3. **`--apply`** obtains release confirmation first, then runs the steps with `gh` and `git`. It stops at the first failure and says what was done. It refuses
   when the public repository exists already.
4. **Look, then make it public.** The release repository is created private, so you can check what strangers will see
   (the README, the files, the one release commit, the tag) before anyone can; the command prints the last step:
   `gh repo edit OWNER/NAME --visibility public --accept-visibility-change-consequences`. `--public` creates it public
   at once.

After it, every release is `steward release publish vX.Y.Z --push`; development continues in `NAME-dev`.
