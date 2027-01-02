# Troubleshooting

1. **Read the code, not only the reason.** Every detail has a code such as `R-42.no_manifest`.
2. **`steward explain R-42`** prints what the rule checks, each of its codes with a one-line description (0.23.0:
   every code has one), and the fix.
3. **`steward report .steward/report.json --format text --rule R-42`** shows one rule's full evidence
   (after `steward check --output .steward/report.json`).
4. **An `internal_error`** is a toolkit defect: report it with the command and the code.

Common first findings:

| Code | Usually | Fix |
|---|---|---|
| `R-07.local_path` | a home path in a committed file | use a relative path, or mark a deliberate example line `steward: allow R-07` |
| `R-33.*` UNKNOWN | the trust root is not pinned | `steward authorize pin` (once, on your machine) |
| `R-38.decisions_rewritten` | an earlier decision was edited | restore it; add a new entry instead |
| `R-42.no_manifest` | built but no manifest | `steward release manifest` |
| `R-61.conflict_marker` | a merge left markers | resolve the conflict |

Every code with its fix: the [rule reference](reference/rules.md).

## Installing without network access

`uv tool install bio-steward` downloads the tool and its dependencies (pydantic, psutil and what they need) from PyPI. In a sandbox
without network, point uv at a cache that already holds them (`UV_CACHE_DIR=… uv pip install --offline …`), or
install from a wheel built where the network is available (`uv build --wheel`, then `uv pip install dist/*.whl`).

## Command-line tool missing from PATH

**Symptom.** `steward --version` returns command not found, or the editor says the tool is missing.

**Cause and fix.** Install with a tool installer (`uv tool install bio-steward` or `pipx install bio-steward`) and reopen the terminal after updating PATH. Check the version in the terminal connected to the project. On the extension's Today view, choose Re-detect. If detection still fails, set the full executable path in the user setting `bioSteward.cliPath`.

## Python version

**Symptom.** The installer rejects the package's Python requirement.

**Cause and fix.** Use Python 3.11 or newer. Run `python3 --version` in the environment that will install the tool. Use the installer with a supported interpreter and recheck its version.

## The extension cannot find a working CLI

**Symptom.** The command works in one terminal, and Today says unavailable.

**Cause and fix.** The extension runs on the workspace's host. Install in that host's terminal, use the user-level CLI setting, and select Re-detect. A CLI from an older supported release may omit newer views. Update using the approved installation channel when you need them.

## Windows and WSL

**Symptom.** The CLI cannot start in a Windows project, or Linux paths are inaccessible.

**Cause and fix.** Open the project through VS Code's WSL remote connection. Use a Linux terminal in that connection to install the CLI, then open the project folder there. Native Windows is outside the supported CLI platform set.

## Remote SSH and dev containers

**Symptom.** The local CLI works and a remotely opened project cannot find it.

**Cause and fix.** Install the CLI and extension in the workspace host, then verify the remote terminal's version. The remote host needs the project's files and the executable and its dependencies. Signed operations still require access to the owner's trusted signing environment.

## Workspace trust

**Symptom.** Panels display restricted or unavailable and Run Check is disabled.

**Cause and fix.** The extension runs no project commands in Restricted Mode. Inspect the folder and its code and use VS Code's Manage Workspace Trust only when you trust it. Browser-only VS Code workspaces are unsupported.
