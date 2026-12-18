"""Sign-off checks for the 1.3 token work (DESIGN_token_optimization_v1.3 §5 Q2, Q7; §3 T6, T7)."""

import ast
import tomllib

from conftest import REPO

NEW_MODULES = ["outline.py", "tokens_profile.py", "tokens_trend.py", "token_logs.py", "tokens.py"]
NETWORK = {"socket", "ssl", "http", "urllib", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "subprocess"}


def test_Q7_runtime_dependencies_unchanged_since_1_2_0():
    deps = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["dependencies"]
    assert deps == ["pydantic>=2.6,<3", "psutil>=5.9"]


def test_Q7_token_modules_import_nothing_networked_and_run_no_process():
    for name in NEW_MODULES:
        tree = ast.parse((REPO / "src/steward" / name).read_text())
        imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        imported |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        allowed = {"subprocess"} if name == "outline.py" else set()  # outline lists tracked files with `git ls-files`
        assert not imported & NETWORK - allowed, (name, imported & NETWORK)
    # outline runs git only to find the top level and list tracked files (read-only), and nothing else
    source = ast.parse((REPO / "src/steward/outline.py").read_text())
    calls = [n for n in ast.walk(source) if isinstance(n, ast.Call)]
    assert not [c for c in calls if isinstance(c.func, ast.Attribute) and getattr(c.func.value, "id", "") == "subprocess"]
    git = [c.args[1].value for c in calls if getattr(c.func, "id", "") == "git_run"]
    assert git and set(git) <= {"rev-parse", "ls-files"}, git


def test_Q7_no_hook_or_command_rewriting_was_added():
    text = "\n".join((REPO / "src/steward" / n).read_text() for n in NEW_MODULES)
    for word in ("PreToolUse", "rewrite_command", "settings.json"):
        assert word not in text


def test_T7_stripped_rtk_removed_and_no_reading_guidance():
    """§6.4 strip (DECISIONS 2026-12-07): the 1.2.0 text without the RTK paragraph; the trialled "read less" guidance
    is not shipped. The outline and token tools stay, opt-in."""
    skill = (REPO / "skills/using-steward/SKILL.md").read_text()
    assert "RTK" not in skill
    for phrase in ("Read less", "steward outline", "grep -l", "after compaction"):
        assert phrase not in skill, phrase
    plugin = (REPO / "plugin/skills/using-steward/SKILL.md").read_text()
    assert plugin == skill  # the plugin copy is rebuilt from the skill


def test_T6_budgets_match_the_recorded_decision():
    bundles = tomllib.loads((REPO / "skills/BUNDLES.toml").read_text())
    assert bundles["core"]["budget_words"] == 290
    assert '"agents_block_words": 100' in (REPO / "tools/measure_footprint.py").read_text()
