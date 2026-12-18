"""Measure the toolkit's agent-facing footprint in words and bytes (DESIGN_v0.5 §3.1, TE-1/TE-2; PLAN_v1.3.0_sprints §6.2).

    python tools/measure_footprint.py                              # print always-loaded measurements as JSON
    python tools/measure_footprint.py --check                      # exit 1 if a budget (F2, regression limits) is exceeded
    python tools/measure_footprint.py --outputs                    # print measure A (routine CLI outputs) as JSON
    python tools/measure_footprint.py --outputs --baseline FILE    # print comparison table vs baseline (report-only, exit 0)
    python tools/measure_footprint.py --record FILE                # write measure A JSON to FILE

Tokens are not reported: tokenizers differ by provider, and an estimate would be invented (DESIGN_v0.5 §6).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

OUTPUT_SURFACES = (
    "check --summary",
    "next --brief",
    "exchange status",
    "session close --dry-run",
    "hooks pre-commit",
    "hooks pre-push",
)

_FIXTURE_TOML = """\
[steward]
schema = "steward.toml/0.2"
repo_id = "00000000-0000-4000-8000-000000000001"
project = "fixture"
profile = "exploratory"
constitution = "2"

[exchange]
code = "FIX"
"""

_ISO_TS_RE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b"
)
_ISO_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_DURATION_RE = re.compile(
    r"\b\d+(?:\.\d+)?(?:ms|us|µs|ns|s)\b|\b\d+(?:\.\d+)?\s+(?:ms|secs?|seconds?|mins?|minutes?)\b"
)
_SHA_FULL_RE = re.compile(r"\b[0-9a-f]{40}\b")
_SHA_COMMIT_RE = re.compile(r"(\bcommit\s+)[0-9a-f]{7,40}\b", re.I)
_SHA_PAREN_RE = re.compile(r"\(([0-9a-f]{7,12})\)")
_SHA_MIXED_RE = re.compile(r"\b(?=[0-9a-f]*[0-9])(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")

# Regression limits adopted 2026-11-23 (F2). Raising one is a recorded decision, not a convenience.
BUDGETS = {
    "agents_block_words": 100,  # 2026-12-04 T6 (DESIGN_token_optimization_v1.3; was 120); the trial cut the outline rule
    "skill_description_words": 35,  # 2026-11-23 growth guard (was 60)
    # Per-bundle description totals live in skills/BUNDLES.toml (H2, 2026-11-23; replaces G2's single 450 total).
    "skill_body_words": 900,
    "skill_body_lines": 200,
}


def _wb(text: str) -> dict[str, int]:
    return {"words": len(text.split()), "bytes": len(text.encode("utf-8")), "lines": len(text.splitlines())}


def description(skill_md: str) -> str:
    front = skill_md.split("---")[1]
    m = re.search(r"^description:\s*(.+)$", front, re.M)
    return m.group(1).strip() if m else ""


def measure(root: Path = ROOT) -> dict:
    skills = {}
    for d in sorted(p for p in (root / "skills").iterdir() if (p / "SKILL.md").is_file()):
        text = (d / "SKILL.md").read_text(encoding="utf-8")
        skills[d.name] = {"description": _wb(description(text)), "body": _wb(text)}
    bundles = tomllib.loads((root / "skills" / "BUNDLES.toml").read_text(encoding="utf-8"))
    return {
        "always_loaded": {
            "agents_block": _wb((root / "templates" / "agents_block.md").read_text(encoding="utf-8")),
            "bundles": {
                name: {"budget_words": b["budget_words"], "decision": b.get("decision"), "skills": b["skills"],
                       "description_words": sum(skills[n]["description"]["words"] for n in b["skills"] if n in skills)}
                for name, b in bundles.items()
            },
        },
        "skills": skills,
    }


def violations(m: dict) -> list[str]:
    out = []
    if m["always_loaded"]["agents_block"]["words"] > BUDGETS["agents_block_words"]:
        out.append(f"AGENTS block {m['always_loaded']['agents_block']['words']} words > {BUDGETS['agents_block_words']}")
    listed: list[str] = []
    for name, b in m["always_loaded"]["bundles"].items():
        listed += b["skills"]
        if b["description_words"] > b["budget_words"]:
            out.append(f"bundle {name}: descriptions {b['description_words']} words > {b['budget_words']}")
        out += [f"bundle {name}: unknown skill {s}" for s in b["skills"] if s not in m["skills"]]
    out += [f"skill {s} is in no bundle" for s in m["skills"] if s not in listed]
    decisions = (ROOT / "development" / "DECISIONS.md")
    text = decisions.read_text(encoding="utf-8") if decisions.is_file() else ""
    for name, b in m["always_loaded"]["bundles"].items():
        if not b.get("decision"):
            out.append(f"bundle {name}: budget has no decision reference")
        elif text and b["decision"] not in text:
            out.append(f"bundle {name}: decision {b['decision']!r} not found in development/DECISIONS.md")
    out += [f"skill {s} is in more than one bundle" for s in sorted(set(listed)) if listed.count(s) > 1]
    for name, s in m["skills"].items():
        if s["description"]["words"] > BUDGETS["skill_description_words"]:
            out.append(f"{name}: description {s['description']['words']} words > {BUDGETS['skill_description_words']}")
        if s["body"]["words"] > BUDGETS["skill_body_words"]:
            out.append(f"{name}: body {s['body']['words']} words > {BUDGETS['skill_body_words']}")
        if s["body"]["lines"] > BUDGETS["skill_body_lines"]:
            out.append(f"{name}: body {s['body']['lines']} lines > {BUDGETS['skill_body_lines']}")
    return out


def normalise_output(text: str, root: Path | str | None = None) -> str:
    """Replace volatile text (temp paths, ISO dates/timestamps, durations, commit SHAs) before counting."""
    if root is not None:
        candidates = sorted({str(root), str(Path(root).resolve())}, key=len, reverse=True)
        for prefix in candidates:
            if prefix:
                text = text.replace(prefix, "<ROOT>")
    text = _ISO_TS_RE.sub("<TIMESTAMP>", text)
    text = _ISO_DATE_RE.sub("<DATE>", text)
    text = _DURATION_RE.sub("<DURATION>", text)
    text = _SHA_FULL_RE.sub("<SHA>", text)
    text = _SHA_COMMIT_RE.sub(r"\1<SHA>", text)
    text = _SHA_PAREN_RE.sub("(<SHA>)", text)
    text = _SHA_MIXED_RE.sub("<SHA>", text)
    return text


def measure_outputs(steward_cmd: list[str] | None = None, *, root: Path = ROOT) -> dict:
    """Measure routine CLI outputs on a deterministic fixture project plus always-loaded words (measure A)."""
    cmd = [sys.executable, "-m", "steward.cli"] if steward_cmd is None else list(steward_cmd)
    al = measure(root)["always_loaded"]
    always_loaded_words = al["agents_block"]["words"] + al["bundles"]["core"]["description_words"]

    with tempfile.TemporaryDirectory(prefix="steward-measure-a-") as td:
        base = Path(td)
        fixture = base / "fixture"
        home = base / "home"
        fixture.mkdir()
        home.mkdir()

        env = os.environ.copy()
        env.update({
            "HOME": str(home),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "STEWARD_NO_REGISTRY": "1",
            "NO_COLOR": "1",
            "LC_ALL": "C",
            "TZ": "UTC",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.org",
            "GIT_COMMITTER_NAME": "Fixture",
            "GIT_COMMITTER_EMAIL": "fixture@example.org",
            "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
            "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
        })
        if "PYTHONPATH" in env and env["PYTHONPATH"]:
            env["PYTHONPATH"] = os.pathsep.join(
                os.path.abspath(p) if p else "" for p in env["PYTHONPATH"].split(os.pathsep)
            )
        elif steward_cmd is None:
            env["PYTHONPATH"] = str(root / "src")

        def run(args: list[str], *, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
            return subprocess.run(args, cwd=fixture, env=env, input=stdin, capture_output=True, text=True)

        init_git = run(["git", "init", "-q", "-b", "main"])
        if init_git.returncode != 0:
            raise RuntimeError(f"git init failed: {init_git.stderr.strip()}")
        (fixture / "steward.toml").write_text(_FIXTURE_TOML, encoding="utf-8")
        (fixture / "development").mkdir()
        (fixture / "development" / "DECISIONS.md").write_text("# Decisions\n", encoding="utf-8")

        for setup_args in (
            cmd + ["exchange", "init"],
            cmd + ["exchange", "new", "request", "--to", "PEER", "--title", "Sample request"],
            ["git", "add", "."],
            ["git", "commit", "-q", "-m", "initial"],
        ):
            res = run(setup_args)
            if res.returncode != 0:
                raise RuntimeError(f"fixture setup {setup_args!r} failed (exit {res.returncode}): {res.stderr.strip()}")

        sha_res = run(["git", "rev-parse", "HEAD"])
        if sha_res.returncode != 0:
            raise RuntimeError(f"git rev-parse HEAD failed: {sha_res.stderr.strip()}")
        head_sha = sha_res.stdout.strip()

        specs: list[tuple[str, list[str], str | None, bool]] = [
            ("check --summary", cmd + ["check", "--summary"], None, False),
            ("next --brief", cmd + ["next", "--brief"], None, False),
            ("exchange status", cmd + ["exchange", "status"], None, False),
            (
                "session close --dry-run",
                cmd + ["session", "close", "--decisions-logged", "--next", "continue work", "--dry-run", "--allow-dirty"],
                None,
                False,
            ),
            ("hooks pre-commit", cmd + ["hooks", "run", "pre-commit", "--gate", "default"], None, True),
            (
                "hooks pre-push",
                # as the installed hook script calls it: git's remote name and URL before the options (hooks.py)
                cmd + ["hooks", "run", "pre-push", "origin", "file:///dev/null", "--gate", "default", "--unconfigured",
                       "skip", "--protect", "main"],
                f"refs/heads/main {head_sha} refs/heads/main {'0' * 40}\n",
                True,
            ),
        ]

        surfaces: dict[str, dict[str, int] | None] = {}
        skipped: dict[str, str] = {}
        for name, args, stdin_data, is_hook in specs:
            try:
                res = run(args, stdin=stdin_data)
            except OSError as exc:
                if is_hook:
                    surfaces[name] = None
                    skipped[name] = str(exc)
                    continue
                raise
            combined = res.stdout + res.stderr
            if is_hook and res.returncode not in (0, 1):
                surfaces[name] = None
                skipped[name] = f"exit {res.returncode}: {normalise_output(combined, fixture).strip()[:200]}"
                continue
            surfaces[name] = _wb(normalise_output(combined, fixture))

    result: dict = {
        "always_loaded_words": always_loaded_words,
        "surfaces": surfaces,
    }
    if skipped:
        result["skipped"] = skipped
    return result


def _delta_pct(base: int, now: int) -> str:
    if base == 0:
        return "0.0%" if now == 0 else "n/a"
    if now == base:
        return "0.0%"
    return f"{(now - base) / base * 100:+.1f}%"


def format_comparison_table(baseline: dict, current: dict, baseline_label: str = "1.2.0") -> str:
    """Render a markdown table comparing measure A against a recorded baseline."""
    rows: list[tuple[str, str, str, str]] = []
    b_al = baseline.get("always_loaded_words")
    c_al = current.get("always_loaded_words")
    if isinstance(b_al, int) and isinstance(c_al, int):
        rows.append(("always_loaded (words)", str(b_al), str(c_al), _delta_pct(b_al, c_al)))

    b_surf = baseline.get("surfaces", {})
    c_surf = current.get("surfaces", {})
    ordered = list(OUTPUT_SURFACES)
    for k in sorted(set(b_surf) | set(c_surf)):
        if k not in ordered:
            ordered.append(k)

    b_total, c_total, all_present = 0, 0, True
    for name in ordered:
        bv = b_surf.get(name)
        cv = c_surf.get(name)
        if bv is None or cv is None:
            all_present = False
            b_str = "null" if bv is None else str(bv["bytes"])
            c_str = "null" if cv is None else str(cv["bytes"])
            rows.append((f"{name} (bytes)", b_str, c_str, "n/a"))
        else:
            b_total += bv["bytes"]
            c_total += cv["bytes"]
            rows.append((f"{name} (bytes)", str(bv["bytes"]), str(cv["bytes"]), _delta_pct(bv["bytes"], cv["bytes"])))

    if all_present and ordered:
        rows.append(("outputs total (bytes)", str(b_total), str(c_total), _delta_pct(b_total, c_total)))

    lines = [
        f"| surface | {baseline_label} | now | delta % |",
        "| --- | ---: | ---: | ---: |",
    ]
    for surface, b_col, c_col, d_col in rows:
        lines.append(f"| {surface} | {b_col} | {c_col} | {d_col} |")
    return "\n".join(lines)


def growth(baseline: dict, current: dict) -> list[str]:
    """What is larger than the baseline (PLAN_v1.3.0_sprints §6.4: A passes when no surface grows), or no longer
    measured. Empty when measure A passes."""
    out = []
    b_al, c_al = baseline.get("always_loaded_words"), current.get("always_loaded_words")
    if isinstance(b_al, int) and (not isinstance(c_al, int) or c_al > b_al):
        out.append(f"always_loaded: {c_al} words > {b_al}")
    for name, bv in sorted(baseline.get("surfaces", {}).items()):
        cv = current.get("surfaces", {}).get(name)
        if bv is None:
            continue
        if cv is None:
            out.append(f"{name}: not measured now ({current.get('skipped', {}).get(name, 'missing')})")
        elif cv["bytes"] > bv["bytes"]:
            out.append(f"{name}: {cv['bytes']} bytes > {bv['bytes']}")
    return out


def _arg_value(argv: list[str], flag: str) -> str | None:
    if flag not in argv:
        return None
    idx = argv.index(flag)
    if idx + 1 >= len(argv):
        raise SystemExit(f"measure_footprint.py: {flag} requires a path argument")
    return argv[idx + 1]


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    root_arg = _arg_value(argv, "--root")
    root = Path(root_arg).resolve() if root_arg else ROOT
    record_arg = _arg_value(argv, "--record")
    baseline_arg = _arg_value(argv, "--baseline")
    outputs_mode = "--outputs" in argv or record_arg is not None or baseline_arg is not None

    if outputs_mode:
        current = measure_outputs(root=root)
        if record_arg is not None:
            out_path = Path(record_arg)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(current, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if baseline_arg is not None:
            baseline = json.loads(Path(baseline_arg).read_text(encoding="utf-8"))
            print(format_comparison_table(baseline, current))
            if "--fail-on-growth" in argv:  # blocking from the sprint-3 decision (§6.4)
                grown = growth(baseline, current)
                for line in grown:
                    print(f"measure A: larger than the baseline: {line}")
                return 1 if grown else 0
            return 0
        if "--outputs" in argv or record_arg is None:
            print(json.dumps(current, indent=2, sort_keys=True))
        return 0

    m = measure(root)
    if "--check" in argv:
        for name, b in m["always_loaded"]["bundles"].items():
            if b["budget_words"] and b["description_words"] >= 0.9 * b["budget_words"]:
                print(f"warning: bundle {name} at {b['description_words']}/{b['budget_words']} words (>= 90%): "
                      "trim or merge before adding a skill")
        bad = violations(m)
        for b in bad:
            print(b)
        return 1 if bad else 0
    print(json.dumps(m, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
