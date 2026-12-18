"""1.3 sprint 3: the steward-centric trial tasks W1 and W2 (tools/token_trial). Each fixture matches its generator;
the fake agent's reference passes the grader, its broken form and the untouched fixture fail. No agent is called."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import REPO

TASKS = REPO / "tools" / "token_trial" / "tasks"
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def _repo(task: str, tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    shutil.copytree(TASKS / task / "repo", repo, ignore=shutil.ignore_patterns("__pycache__"))
    if (TASKS / task / "seed.py").is_file():  # as trial.py's copy_fixture
        subprocess.run([sys.executable, TASKS / task / "seed.py", "--repo", repo], check=True)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
    for args in (["git", "init", "-q", "-b", "main"], ["git", "config", "core.excludesFile", os.devnull],
                 ["git", "add", "-A"], [*git, "commit", "-q", "-m", "fixture"]):
        subprocess.run(args, cwd=repo, check=True, capture_output=True)
    return repo


def _env() -> dict:
    env = dict(os.environ, PYTHONPATH=str(REPO / "src"))
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    return env


def _grade(task: str, repo: Path) -> dict:
    steward = shutil.which("steward", path=str(Path(sys.executable).parent)) or "steward"
    p = subprocess.run([sys.executable, TASKS / task / "grade.py", "--repo", repo, "--fixture", TASKS / task / "repo",
                        "--steward", steward], capture_output=True, text=True, env=_env())
    g = json.loads(p.stdout)
    assert (p.returncode == 0) == g["pass"]
    return g


@pytest.mark.parametrize("task", ["W1", "W2"])
def test_fixture_matches_its_generator(task):
    p = subprocess.run([sys.executable, TASKS / task / "make_fixture.py", "--check"], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr


@needs_git
@pytest.mark.parametrize("task", ["W1", "W2"])
@pytest.mark.parametrize("form", ["reference", "broken", "untouched"])
def test_grader_passes_only_the_reference(task, form, tmp_path):
    repo = _repo(task, tmp_path)
    if form != "untouched":
        subprocess.run([sys.executable, TASKS / task / "solve.py", "--repo", repo,
                        *(["--broken"] if form == "broken" else [])], check=True, env=_env())
    g = _grade(task, repo)
    assert g["pass"] == (form == "reference"), g
    if form == "broken":
        assert not g["seeded_found"] and not g["evidence_ok"], g
