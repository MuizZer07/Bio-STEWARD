"""Regression tests for R1 CLI first-run ergonomics (AH15 - AH18, AH27, AH28)."""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import tomllib
from pathlib import Path

from steward.cli import build_parser
from steward.init import bundles


def _fresh(tmp_path: Path, name: str = "proj") -> Path:
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def test_AH15_init_talk_appends_table_dry_run_symlink_and_quickstart(cli, tmp_path):
    """AH15: `init --talk NAME` appends [talk.NAME] to an existing steward.toml, previews on --dry-run, refuses a
    symlinked steward.toml, and lets docs/quickstart-talk.md run verbatim."""
    d = _fresh(tmp_path)
    assert cli("init", "--repo", d)[0] == 0
    before = (d / "steward.toml").read_text(encoding="utf-8")

    # --dry-run text preview writes nothing and shows the planned append
    code, out, err = cli("init", "--repo", d, "--talk", "lab-update", "--dry-run")
    assert code == 0, err
    assert "would append   steward.toml  [talk.lab-update]" in out
    assert "steward.toml is never edited" not in out
    assert not (d / "talks").exists()
    assert (d / "steward.toml").read_text(encoding="utf-8") == before

    # --dry-run --format json includes talk.lab-update in tables and writes nothing
    code, out, err = cli("init", "--repo", d, "--talk", "lab-update", "--dry-run", "--format", "json")
    assert code == 0, err
    assert "talk.lab-update" in json.loads(out)["tables"]
    assert not (d / "talks").exists()

    # docs/quickstart-talk.md verbatim on an already-initialized repo
    code, out, err = cli("init", "--repo", d, "--talk", "lab-update")
    assert code == 0, err
    assert "append         steward.toml  [talk.lab-update]" in out
    assert "steward.toml is never edited" not in out
    cfg = tomllib.loads((d / "steward.toml").read_text(encoding="utf-8"))
    assert "lab-update" in cfg.get("talk", {})
    assert (d / "talks/lab-update/talk.toml").is_file()
    assert (d / "talks/lab-update/slides.tex").is_file()

    # Running a second time is idempotent
    after_first = (d / "steward.toml").read_text(encoding="utf-8")
    code, out, err = cli("init", "--repo", d, "--talk", "lab-update")
    assert code == 0, err
    assert "append         steward.toml" not in out
    assert (d / "steward.toml").read_text(encoding="utf-8") == after_first

    # Quick start steps 2-4 work verbatim
    code, out, err = cli("check", "talk", "--repo", d, "--summary")
    assert code in (1, 2, 3), (code, out, err)
    assert "R-21" in out and "NOT_APPLICABLE (9)" not in out
    code, out, err = cli("check", "--repo", d, "--summary")
    assert "Gate default: NOT ELIGIBLE" in out
    code, out, err = cli("talk", "plan", "lab-update", "--repo", d, "--write-outline")
    assert code == 2 and "no [talk.<name>] table" not in err and "NOT CONFIRMED" in out

    # Symlinked steward.toml is refused before writing anything
    d_link = _fresh(tmp_path, "linked")
    external = tmp_path / "ext.toml"
    external.write_text(before, encoding="utf-8")
    (d_link / "steward.toml").symlink_to(external)
    code, _, err = cli("init", "--repo", d_link, "--talk", "lab-update")
    assert code == 65 and "link" in err
    assert not (d_link / "talks").exists()
    assert external.read_text(encoding="utf-8") == before


def test_AH16_init_delegation_prompt_tty_guard_and_no_prompt(cli, tmp_path, monkeypatch):
    """AH16: init's delegation prompt runs only when both stdin and stdout are terminals, and --no-prompt skips it."""
    from steward import delegation as dg

    monkeypatch.setattr(dg, "locate", lambda name: (Path("/usr/bin/codex"), "path") if name == "codex" else (None, None))

    class _FakeStream(io.StringIO):
        def __init__(self, tty: bool):
            super().__init__()
            self._tty = tty

        def isatty(self) -> bool:
            return self._tty

    def _run_case(name: str, stdin_tty: bool, stdout_tty: bool, extra: tuple[str, ...] = ()) -> tuple[int, int]:
        d = _fresh(tmp_path, name)
        asked = 0

        def _fake_input(prompt: str = "") -> str:
            nonlocal asked
            asked += 1
            return "n"

        monkeypatch.setattr(sys, "stdin", _FakeStream(stdin_tty))
        monkeypatch.setattr(sys, "stdout", _FakeStream(stdout_tty))
        monkeypatch.setattr("builtins.input", _fake_input)
        from steward.cli import main

        code = main(["init", "--repo", str(d), *extra])
        return code, asked

    # Piped stdout with TTY stdin must never prompt
    assert _run_case("tty_in_pipe_out", True, False) == (0, 0)
    # Piped stdin with TTY stdout must never prompt
    assert _run_case("pipe_in_tty_out", False, True) == (0, 0)
    # Both TTYs with --no-prompt must never prompt
    assert _run_case("both_tty_no_prompt", True, True, ("--no-prompt",)) == (0, 0)
    # Both TTYs without --no-prompt asks once
    assert _run_case("both_tty_prompt", True, True) == (0, 1)


def test_AH17_broken_config_summary_folds_dependent_rules(cli, tmp_path):
    """AH17: when R-01 fails, check --summary prints R-01 and one line for dependent UNKNOWN rules; JSON and expanded
    outputs keep every finding."""
    from steward.models import DORMANT
    from steward.rules import RULES
    dependent_count = len(RULES) - 1 - len(DORMANT)  # 1.5.0: the video rules are left out without a video
    d = _fresh(tmp_path)
    assert cli("init", "--repo", d)[0] == 0
    cfg = d / "steward.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "\n[broken\n", encoding="utf-8")

    code, summary, err = cli("check", "--repo", d, "--summary")
    assert code == 1, err
    assert "FAIL R-01" in summary
    assert f"UNKNOWN ({dependent_count}): not evaluated until R-01 passes" in summary
    assert sum(1 for line in summary.splitlines() if line.startswith("UNKNOWN R-")) == 0
    assert len(summary.split()) < 250

    # --summary --all keeps every dependent UNKNOWN row
    code_all, expanded_sum, _ = cli("check", "--repo", d, "--summary", "--all")
    assert code_all == 1
    assert sum(1 for line in expanded_sum.splitlines() if line.startswith("UNKNOWN R-")) == dependent_count

    # Expanded text output keeps every dependent UNKNOWN row
    code_txt, text, _ = cli("check", "--repo", d)
    assert code_txt == 1
    assert sum(1 for line in text.splitlines() if line.startswith("UNKNOWN")) == dependent_count

    # JSON output keeps every dependent UNKNOWN result
    code_json, raw, _ = cli("check", "--repo", d, "--format", "json")
    assert code_json == 1
    results = json.loads(raw)["verdict"]["results"]
    assert sum(1 for r in results if r["status"] == "UNKNOWN") == dependent_count
    assert any(r["rule"] == "R-01" and r["status"] == "FAIL" for r in results)


def test_AH18_task_brief_output_sections_strict_and_verdict(cli, tmp_path):
    """AH18: task brief --output writes the launch line to stderr only; no task sections exits 64; placeholders warn
    and with --strict exit 64; wrapper and review template agree on verdict placement."""
    d = _fresh(tmp_path)
    assert cli("init", "--repo", d)[0] == 0

    # A file with no task sections exits 64 and writes nothing
    empty = d / "empty.md"
    empty.write_text("# Task: nothing here\n\nJust a paragraph without sections.\n", encoding="utf-8")
    out_empty = d / "empty_brief.md"
    code, out, err = cli("task", "brief", empty, "--repo", d, "--for", "codex", "--output", out_empty)
    assert code == 64 and "no task sections" in err and not out and not out_empty.exists()

    # A file with only skipped/empty sections also exits 64
    skipped_only = d / "skipped.md"
    skipped_only.write_text("# Task: log only\n\n## Goal\n\n## Work log\n- entry\n", encoding="utf-8")
    code, _, err = cli("task", "brief", skipped_only, "--repo", d, "--for", "codex")
    assert code == 64 and "no task sections" in err

    # Review template with placeholders: warns by default, exits 64 with --strict
    rev = d / "development/tasks/RV-001.md"
    assert cli("task", "template", "review", "--repo", d, "--output", rev)[0] == 0

    strict_out = d / "strict_brief.md"
    code, out, err = cli("task", "brief", rev, "--repo", d, "--for", "codex", "--strict", "--output", strict_out)
    assert code == 64 and "placeholders" in err and not out and not strict_out.exists()

    brief_file = d / "BRIEF.md"
    code, out, err = cli("task", "brief", rev, "--repo", d, "--for", "codex", "--output", brief_file)
    assert code == 0
    assert "warning:" in err and "placeholders" in err
    assert "How to run:" in err and f"$(cat {brief_file})" in err
    body = brief_file.read_text(encoding="utf-8")
    assert "How to run:" not in body
    assert "Open with a short verdict" in body and "End with a short verdict" not in body
    assert "opening with a one-paragraph **Verdict**" in body

    # Filled task passes --strict and keeps launch line on stderr only
    filled = d / "development/tasks/RV-002.md"
    filled.write_text(
        rev.read_text(encoding="utf-8")
        .replace("VERSION", "1.0.1")
        .replace("… (unique, e.g. `ABC-042`)", "`RV-002`")
        .replace("… (the `development/DECISIONS.md` entry giving the human go-ahead for this task)", "DECISIONS.md 2026-11-29")
        .replace("… (and the base it is compared with)", "main..review")
        .replace("… · **Approver:** …", "Owner · **Approver:** Owner")
        .replace("BASE..BRANCH", "v1.0.0..HEAD")
        .replace("DATE", "2026-11-29")
        .replace("SHA", "abc1234"),
        encoding="utf-8",
    )
    clean_out = d / "clean_brief.md"
    code, out, err = cli("task", "brief", filled, "--repo", d, "--for", "codex", "--strict", "--output", clean_out)
    assert code == 0, err
    assert "warning:" not in err and "How to run:" in err and f"$(cat {clean_out})" in err
    assert "How to run:" not in clean_out.read_text(encoding="utf-8")


def test_AH27_help_clean_r75_next_singular_detail_r01_schema_alias_and_kits(cli, tmp_path):
    """AH27: no pre-1.0 version tags or v0.1 in help; R-75 next names real study ID and path; '1 detail'; R-01 names
    the declared schema; research new accepts literature-review; init --help lists every kit."""
    # 1. No pre-1.0 version tags or v0.1 anywhere in CLI help
    bad_help: list[tuple[str, str]] = []

    def _walk(parser: argparse.ArgumentParser, prefix: tuple[str, ...] = ()) -> None:
        for line in parser.format_help().splitlines():
            if re.search(r"\bv?0\.\d+", line):
                bad_help.append((" ".join(prefix) or "steward", line.strip()))
        for action in parser._actions:  # noqa: SLF001
            if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
                for name, child in action.choices.items():
                    _walk(child, (*prefix, name))

    _walk(build_parser())
    assert bad_help == [], bad_help

    # 2. init --help lists every kit from BUNDLES.toml
    code, init_help, _ = cli("init", "--help")
    assert code == 0
    for kit in bundles():
        assert kit in init_help, (kit, init_help)

    # 3. R-01 names the schema declared in steward.toml, and uses singular '1 detail'
    d = _fresh(tmp_path)
    assert cli("init", "--repo", d)[0] == 0
    orig = (d / "steward.toml").read_text(encoding="utf-8")
    (d / "steward.toml").write_text(orig + "\n[gates.submission]\nrequire_validated = true\n", encoding="utf-8")
    code, out, _ = cli("check", "config", "--repo", d, "--summary")
    assert code == 1
    assert "config violates schema steward.toml/0.2 (1 detail)" in out
    assert "(1 details)" not in out

    # Also honours steward.toml/0.1 when declared
    (d / "steward.toml").write_text(
        orig.replace('schema  = "steward.toml/0.2"', 'schema  = "steward.toml/0.1"')
        + "\n[gates.submission]\nrequire_validated = true\n",
        encoding="utf-8",
    )
    code, out, _ = cli("check", "config", "--repo", d, "--summary")
    assert code == 1 and "config violates schema steward.toml/0.1 (1 detail)" in out
    (d / "steward.toml").write_text(orig, encoding="utf-8")

    # 4. R-75 next hint names the real study ID and file path
    assert cli("init", "--repo", d, "--for", "reanalysis")[0] == 0
    assert cli("study", "new", "geo-demo", "--repo", d, "--title", "GEO demo", "--kind", "reanalysis")[0] == 0
    (d / "data").mkdir()
    (d / "data/matrix.tsv").write_text("gene\ts1\nG1\t1\n", encoding="utf-8")
    assert cli("study", "add-input", "geo-demo", "--repo", d, "--source", "GEO", "--accession", "GSE999",
               "--file", "data/matrix.tsv")[0] == 0
    (d / "data/matrix.tsv").write_text("gene\ts1\nG1\t2\n", encoding="utf-8")
    code, out, _ = cli("check", "--repo", d, "--rule", "R-75")
    assert code == 1
    assert "git checkout -- data/matrix.tsv" in out
    assert "steward study fingerprint geo-demo --accept data/matrix.tsv" in out
    assert "fingerprint ID" not in out and "--accept PATH" not in out

    # 5. research new accepts literature-review as an alias of review
    code, out, err = cli("research", "new", "literature-review", "lit-demo", "--repo", d, "--title", "Data reuse review")
    assert code == 0, err
    rec_path = d / "development/research/lit-demo.toml"
    assert rec_path.is_file()
    assert tomllib.loads(rec_path.read_text(encoding="utf-8"))["kind"] == "review"


def test_AH28_scoped_check_and_fresh_project_scope_note(cli, tmp_path):
    """AH28: fresh project puts a short scope note beside the first ELIGIBLE gate; scoped runs print 'Checked in scope:'
    instead of 'Configured: N of 41 areas'."""
    d = _fresh(tmp_path)
    assert cli("init", "--repo", d)[0] == 0

    # Fresh project: short scope note beside Gate default: ELIGIBLE
    code, out, err = cli("check", "--repo", d, "--summary")
    assert code == 0, err
    gate_line = next(line for line in out.splitlines() if line.startswith("Gate default: ELIGIBLE"))
    assert "3 basic checks passed;" in gate_line
    assert any(line.startswith("Configured: 3 of ") for line in out.splitlines())

    # Configure [studies], then run a scoped check on benchmark
    assert cli("init", "--repo", d, "--for", "reanalysis")[0] == 0
    code, scoped, err = cli("check", "benchmark", "--repo", d, "--summary")
    assert code == 0, err
    assert any(line.startswith("Checked in scope:") for line in scoped.splitlines())
    assert not any(line.startswith("Configured:") for line in scoped.splitlines())
    assert "nothing project-specific is checked yet" not in scoped

    # Once a project-specific area is configured, full check does not print the fresh-project note
    code, full_out, _ = cli("check", "--repo", d, "--summary")
    assert "basic checks passed;" not in full_out
