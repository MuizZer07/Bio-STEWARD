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

## See where a release stands
`steward release plan v1.2.0` lists the steps in order, what is done, and what waits for your signature. It reads only this
checkout, so what happens on GitHub or in a package index is named, never claimed.

## Test unreleased work on the public CI
`steward release preview --push` sends the scanned export of a commit to a public test branch, never a tag or a release. It
always needs your signature, as a release does: run it once, and it refuses and prints the exact `release.preview` request. Sign that,
then run it again with `--authorization TAG`. The signature fits one commit, one scanned tree and one branch, and works once. The
push goes only to `[publish] remote`, and never to a website or release branch such as `gh-pages` or `main`.

A push stops when your git configuration changes its destination, for example with `url.….insteadOf` (HTTPS to SSH) or any
`remote.origin.*` setting, even a harmless one such as `prune`. For an https address it also stops when certificate checks are off
for that address, and for any web address when `http.curloptResolve` gives its host an address by hand. A setting whose address names another host, such as your company's
own server, does not stop it. Set `[publish] remote` to the address you really use. A push sends the release branch and the release's own tag, whatever `push.followTags` says.

These checks run in the staging folder and on the branch of the push, so a setting that `includeIf` limits to a folder or a branch
counts too. They run before your signature is used; for a release, its commit and tag are also built once. The check of the destination runs again right before the push. What only the
server can tell, such as a tag that is already public or a refused sign-in, is seen after the signature is used. One publication of a project runs
at a time; a second one stops before its signature is used. A preview is staged in a temporary folder.
A first push that is refused can leave an empty staging clone; it follows your settings when you correct them.

Use an https address: with `http://` nothing checks which computer answers. Steward cannot see a redirect made outside git, such as in your SSH configuration, a proxy, a certificate authority of your own, a
redirect that your server sends, or a replaced `git` program. It also does not check git settings that name a program for the connection (`core.sshCommand`,
`GIT_SSH_COMMAND`, `core.gitProxy`) or that add a header (`http.extraHeader`).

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

0. Before tagging, finalize the release commit: date both CHANGELOG headings and CITATION.cff, and make README.md
   name the release itself (the version badge `version-X.Y.Z stable` and the status line "latest release `vX.Y.Z`",
   with no candidate wording). The public repository shows that README until the next release.
   `python tools/check_release_identity.py --final` refuses the commit otherwise.
   If `docs/sign.html`, `docs/sign-2.html` or `docs/sign-3.html` is new or changed since the last release, also put it on the `gh-pages` branch
   of the public repository (it holds those files and an empty `.nojekyll` only). People sign on their phones at that address, and
   `steward authorize phone check` compares them with the pages the release ships.
1. Create the GitHub Release from the public tag. **Publish release** builds the Python distributions and the VSIX,
   records their SHA-256 checksums in the job summary and checks which versions are new.
2. Review the build summary and the version decisions. The maintainer reviews the `pypi` and `marketplace` deployments
   in GitHub Actions and approves the jobs that should publish: PyPI (Trusted Publishing) and Open VSX (token). Open
   VSX also uses the `marketplace` environment.
3. **Upload the VSIX to the VS Code Marketplace by hand** (about 2 minutes; 1.3 onwards). Marketplace personal access
   tokens ended on 2026-12-01, and the automated job needs Azure IDs, so the `publish-marketplace` job is skipped
   unless the repository variable `MARKETPLACE_AUTOMATED` is `true`.
   1. Download `bio-steward-X.Y.Z.vsix` and `bio-steward-X.Y.Z.vsix.sha256` from the GitHub Release.
   2. Check it: `shasum -a 256 -c bio-steward-X.Y.Z.vsix.sha256` (macOS) or `sha256sum -c bio-steward-X.Y.Z.vsix.sha256`.
   3. Sign in to the Marketplace publisher management page with the publisher's Microsoft account, open
      **bio-steward**, choose **⋯ → Update**, and upload that VSIX.
4. Verify all three listings: run **Verify listings** with the CLI and extension versions,
   `gh workflow run verify-listings.yml -f cli-version=X.Y.Z -f extension-version=X.Y.Z`. It fails unless PyPI, Open
   VSX and the Marketplace all show them. Dispatching **Publish release** on a tag whose versions are already live
   (`gh workflow run publish.yml --ref vX.Y.Z`) exercises the version checks without uploading.

If a publish job fails after another succeeds, use **Re-run failed jobs** to keep the original build and version
decisions. For a manual fallback, verify the checksums and use the same checked files. Upload the wheel and source
distribution with `twine` using an authorized PyPI credential, upload the VSIX through the Marketplace publisher
portal (step 3), and upload the same VSIX to Open VSX with `ovsx publish`.

## Release clearance for mirror pushes and go-public

`release publish --push` and `release go-public --apply` require an owner-signed clearance in every terminal mode. Set up one protected executor per project with its own pinned trust root, persistent authorization ledger and publishing credentials. Its configuration, clock, credentials and records require isolation from the proposing agent. Use `steward authorize pin` in the trusted executor checkout. Environment-supplied CI trust does not grant release clearance.

1. Run the intended release command without `--authorization`. It prints the plan and the exact `steward authorize prepare` command, including the plan digest, scope and expiry, and exits 65 before protected effects.
2. Review the complete scope and payload hash from `steward authorize pending --format json`. The owner signs with `steward authorize sign NONCE --expect-sha256 HASH` from their separate trusted environment. Transfer the signed `steward/auth/NONCE` tag to the executor.
3. Run the intended release command with `--authorization steward/auth/NONCE`. The clearance binds the source tag commit, scanned tree, destination and branch. Go-public includes the exact external steps and visibility.

The executor reads its trust pin only from `~/.config/steward/trust.toml` in the home directory of the account it runs as; `STEWARD_CONFIG_HOME`, `XDG_CONFIG_HOME` and `HOME` are not followed. Pin with `steward authorize pin` as that account with neither variable set. The preflight runs after the signature verifies and before the clearance is reserved, so a predictable refusal leaves it unused. Consumption is recorded before external effects, in the checkout's authorization ledger and in `~/.config/steward/consumed/` of the executor account; either record refuses a replay, so restoring the checkout's ledger does not unlock a used clearance. Each consumed clearance reports its outcome: `completed`, `failed` (refused after consumption, before any external effect), or `unknown` (an effect may have started); none yet means pending. After interruption, inspect the destination and obtain a fresh clearance for the remaining operation. See [Sign ahead, or sign later](signing-ahead.md) for the signing policy. Run the executor as a principal separate from the agent, such as another operating-system account: the owner pin and the use records protect only while the agent cannot write to them. A same-user agent with access to publishing credentials or mutable executor records can bypass local controls.

### What is new, in the text you sign (1.8.0)
Steward writes the first part of every request to publish or preview a release. The agent cannot leave it out or change it: before the
release goes on, Steward finds the changes again and refuses a signature on another text. The agent's own words come last, each line
marked with `>`.

```text
New since v1.7.0, the last release recorded here as published (its files match its signed approval; the public repository was not asked):
Dependencies:
  + example-analytics>=2 (pyproject.toml)
New or changed files that cannot be read: none
Watched paths:
  docs/network.md: 1 lines added, 0 removed
    + `tool upload` sends the results to example.org
End of what Steward found. It lists changes; it does not say that they are safe.
Written by whoever prepared this request:
> Publish 1.8.0
```

Name the paths that matter to you (telemetry, sign-in, payments), and every change there is in the text:

```toml
[release]
watch = ["docs/network.md", "src/**/telemetry*"]
```

- It compares with the last release that this checkout recorded as published, and checks that record against your signed approval. Without a
  matching approval it says **NOT CONFIRMED**: compare with the public repository yourself. Without any record it takes an earlier tag and says so.
- A long list is shortened with a count, so that the signing link still works. `steward release plan TAG` shows all of it.
- `watch` counts as it is in your files **and** in the signed baseline, so an unsigned edit cannot shorten it.
- Files that are not public are not in the text, and a watched path that matches nothing public is named.
- **Read for dependencies:** `pyproject.toml`, requirements and constraints files, the lock files of uv, Poetry, PDM and npm, `pylock.toml`,
  `package.json`, the lists these point to, and the `# /// script` part of a Python file. Another version, source or recorded hash is shown.
- **Only named when it changed:** `environment.yml`, `Dockerfile`, workflows, `pixi.toml` and other kinds. Look at those yourself.
- It does not see a dependency that code downloads while it runs.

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
