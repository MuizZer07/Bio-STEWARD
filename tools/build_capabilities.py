"""Write docs/capabilities.md: the agents Bio-STEWARD works with, its Agent Skills by kit, its commands by what you do
and its rule areas, all read from the toolkit itself so the page cannot drift (tests check it is current).

    python tools/build_capabilities.py           # write
    python tools/build_capabilities.py --check   # exit 1 when the page is out of date
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

AGENTS = [
    ("Claude Code", "the plugin (`plugin/`) or `steward init --skills .claude/skills`; `CLAUDE.md` points to `AGENTS.md`",
     "`steward task brief --for claude`"),
    ("Codex", "`steward init --skills .agents/skills`; reads `AGENTS.md`",
     "`steward task brief --for codex` (a self-contained prompt for `codex exec`)"),
    ("Gemini (CLI, Antigravity)", "`steward init --skills .agents/skills`; reads `AGENTS.md`",
     "`steward task brief --for gemini`"),
    ("Any agent that reads `AGENTS.md`", "`steward init` writes the steward block into `AGENTS.md`",
     "`steward task brief --for generic`"),
    ("CI", "the [GitHub Action](https://github.com/MuizZer07/Bio-STEWARD/blob/main/action.yml) and [pre-commit hooks](https://github.com/MuizZer07/Bio-STEWARD/blob/main/.pre-commit-hooks.yaml)", "—"),
    ("MCP clients", "`steward mcp`: a read-only server over the checks and records", "—"),
]



def _commands_cell(cmds: str) -> str:
    """`a · b · task (x · y)` -> each command in code; a parenthesised group lists one command's subcommands (AH31)."""
    out = []
    for m in re.finditer(r"([^·(]+?)\s*\(([^)]*)\)|([^·]+)", cmds):
        if m.group(1):
            subs = " · ".join(f"`{c.strip()}`" for c in m.group(2).split("·"))
            out.append(f"`{m.group(1).strip()}` ({subs})")
        elif m.group(3).strip():
            out.append(f"`{m.group(3).strip()}`")
    return " · ".join(out)

def skills() -> dict[str, str]:
    out = {}
    for f in sorted((ROOT / "skills").glob("*/SKILL.md")):
        head = f.read_text(encoding="utf-8").split("---", 2)[1]
        name = re.search(r"^name:\s*(.+)$", head, re.M).group(1).strip()
        desc = re.search(r"^description:\s*(.+)$", head, re.M).group(1).strip()
        out[name] = desc
    return out


def registry() -> dict:
    from steward import __version__
    from steward.cli import HELP_GROUPS
    from steward.rules import AREAS, RULES
    from steward.fsutil import canonical_json, sha256_bytes

    kits = tomllib.loads((ROOT / "skills/BUNDLES.toml").read_text(encoding="utf-8"))
    pilot = {"id": "run-recording", "aliases": ["run"], "name": "Supervised run recording",
             "purpose": "Record supervised research runs with inputs, outputs and terminal outcomes.",
             "commands": ["steward run"], "rules": ["R-32"], "skills": ["run-estimate"],
             "configuration": ["run.ledger"], "workflow_tags": ["research-run"], "introduced": None,
             "prerequisites": "configured run ledger and declared eligible workflow",
             "evidence": "explicitly selected eligible run with a verified, versioned start and terminal outcome",
             "limitations": "a recorded action does not establish scientific success or complete coverage"}
    assert all(rule in RULES for rule in pilot["rules"]) and all(skill in skills() for skill in pilot["skills"])
    doc = {"schema": "steward.capability_registry/0.1", "tool_version": __version__,
           "capabilities": [pilot], "inventory": {"skills": skills(), "kits": {k: v["skills"] for k, v in kits.items()},
           "command_groups": [ln for ln in HELP_GROUPS.splitlines()[1:] if ln.strip() and not ln.startswith("New here")], "rule_areas": {k: list(v) for k, v in AREAS.items()},
           "rules": {k: v[0] for k, v in RULES.items()}}}
    doc["digest"] = sha256_bytes(canonical_json(doc).encode())
    return doc


def page() -> str:
    catalog = registry()
    inventory = catalog["inventory"]
    kits = inventory["kits"]
    sk = inventory["skills"]
    lines = ["# What Bio-STEWARD offers", "",
             "Generated from the toolkit itself (`python tools/build_capabilities.py`); the counts are the installed ones.",
             "", "## Agents it works with", "", "| Agent | How it learns the checks | How it gets a task |",
             "|---|---|---|"]
    lines += [f"| {a} | {how} | {task} |" for a, how, task in AGENTS]
    lines += ["", f"## Agent Skills ({len(sk)}, in {len(kits)} kits)", "",
              "Install only the kits you use: `steward init --skills DIR --kits core,paper`. Each kit has a word budget, "
              "because agents preload every installed skill's description.", ""]
    for kit, members in kits.items():
        lines += [f"### {kit} ({len(members)})", "", "| Skill | Use it when |", "|---|---|"]
        lines += [f"| `{s}` | {sk[s]} |" for s in members]
        lines.append("")
    groups = inventory["command_groups"]
    lines += ["## Commands by what you do", "", "| Group | Commands |", "|---|---|"]
    for g in groups:
        name, cmds = g[:19].strip(), g[19:].strip()
        lines.append(f"| {name} | {_commands_cell(cmds)} |")
    lines += ["", "Every command: `steward COMMAND --help`; the full list: [the command reference](reference/commands.md).",
              "", f"## Rules ({len(inventory['rules'])}, by area)", "", "| Area | Rules |", "|---|---|"]
    for area, ids in inventory["rule_areas"].items():
        lines.append(f"| {area} | {' · '.join(f'{r} `' + inventory['rules'][r] + '`' for r in ids)} |")
    advisory = __import__("steward.models", fromlist=["ADVISORY"]).ADVISORY
    lines += ["", f"Advisory (reported, not in the default gate): {', '.join(advisory)}. What each rule checks: "
              "`steward explain R-xx`, or [the rule reference](reference/rules.md).", ""]
    lines += ["## Assessed capabilities", "", *[f"- `{item['id']}` — {item['purpose']} Use `steward adoption explain {item['id']}`." for item in catalog["capabilities"]], ""]
    return "\n".join(lines)


def main() -> int:
    out = ROOT / "docs/capabilities.md"
    from steward.fsutil import canonical_json
    text = page()
    target = ROOT / "src/steward/adoption_registry.json"
    registry_text = canonical_json(registry())
    if "--check" in sys.argv:
        current = out.read_text(encoding="utf-8") if out.is_file() else ""
        if current != text or not target.is_file() or target.read_text(encoding="utf-8") != registry_text:
            print("docs/capabilities.md is out of date: python tools/build_capabilities.py", file=sys.stderr)
            return 1
        return 0
    out.write_text(text, encoding="utf-8")
    target.write_text(registry_text, encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
