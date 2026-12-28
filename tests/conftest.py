"""Shared fixtures. Every fixture is synthetic: a copy of the toy example (stage 1) with one small mutation per test."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from steward.cli import main

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "examples" / "toy-expression-benchmark"
CONTRACT = "benchmarks/expr-clf.contract.toml"
PRIOR = "development/prior_work/expr-clf.prior.toml"


@pytest.fixture
def example(tmp_path: Path) -> Path:
    dest = tmp_path / "toy"
    # Copy as a clean clone would have it: no local state, no git-ignored LaTeX by-products (red-team A5 / C2).
    shutil.copytree(EXAMPLE, dest, ignore=shutil.ignore_patterns(
        ".steward", "__pycache__", ".DS_Store", "*.aux", "*.bbl", "*.blg", "*.fdb_latexmk", "*.fls", "*.out", "*.nav",
        "*.snm", "*.toc"))
    return dest


def edit(root: Path, rel: str, old: str, new: str) -> None:
    p = root / rel
    text = p.read_text(encoding="utf-8")
    assert old in text, f"fixture mutation target not found in {rel}: {old!r}"
    p.write_text(text.replace(old, new, 1), encoding="utf-8")


def append(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(text)


@pytest.fixture(autouse=True)
def _room_on_the_disk(monkeypatch: pytest.MonkeyPatch) -> None:
    """1.6.0: the sprint pre-flight wants a tenth of the disk free. That is about the computer, not about the code under
    test, so tests see a half-empty disk. A test of the floor itself sets its own readings."""
    from steward import sprint

    real = sprint._resource_readings

    def readings(directory: Path) -> tuple[int, int, int]:
        total, free, memory = real(directory)
        return total, max(free, total // 2), memory
    monkeypatch.setattr(sprint, "_resource_readings", readings)


class Cli:
    def __init__(self, capsys: pytest.CaptureFixture[str]):
        self.capsys = capsys

    def __call__(self, *argv: str | Path) -> tuple[int, str, str]:
        self.capsys.readouterr()
        code = main([str(a) for a in argv])
        out = self.capsys.readouterr()
        return code, out.out, out.err

    def check(self, root: Path, *areas: str, gate: str | None = None) -> tuple[int, dict]:
        args = ["check", "--repo", root, "--format", "json", *areas]
        if gate:
            args += ["--gate", gate]
        code, out, err = self(*args)
        assert out, f"no report on stdout (exit {code}): {err}"
        return code, json.loads(out)


@pytest.fixture
def cli(capsys: pytest.CaptureFixture[str]) -> Cli:
    return Cli(capsys)


def results(report: dict, rule: str) -> list[dict]:
    return [r for r in report["verdict"]["results"] if r["rule"] == rule]


def one(report: dict, rule: str) -> dict:
    rs = results(report, rule)
    assert len(rs) == 1, rs
    return rs[0]


def codes(result: dict) -> set[str]:
    return {d.get("code") for d in result["details"]}


def gate(report: dict, name: str = "default") -> dict:
    return next(g for g in report["verdict"]["gates"] if g["name"] == name)


@pytest.fixture(autouse=True)
def _mcp_read_only_reset():
    """The MCP server switches off signature verification for its own process; tests that build one in-process
    must not leak that into other tests."""
    yield
    from steward import authorize
    authorize.READ_ONLY = False


@pytest.fixture(autouse=True)
def _no_machine_registry(monkeypatch):
    """0.13.0: tests never write the machine's project registry (the registry tests turn it on in a temporary home)."""
    monkeypatch.setenv("STEWARD_NO_REGISTRY", "1")


@pytest.fixture
def confirm_release(monkeypatch):
    """Stub clearance only in transport tests; signature and plan checks have separate tests."""
    from steward import cli_research

    monkeypatch.setattr(cli_research, "_confirm_release", lambda *args, **kwargs: None)


@pytest.fixture(autouse=True)
def _local_blackout_store(monkeypatch, tmp_path):
    """Keep governed launches isolated from the operator’s local policy."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path.resolve() / "user-state"))


@pytest.fixture(autouse=True)
def _own_use_records(request, monkeypatch, tmp_path):
    """The start of a signed run is recorded in the person's own folder: never the real one in a test."""
    if request.node.name != "test_owner_config_dir_does_not_follow_the_environment":
        from steward import authorize

        monkeypatch.setattr(authorize, "owner_config_dir", lambda: tmp_path / "owner-config")


@pytest.fixture(autouse=True, scope="session")
def _no_personal_ignore_rules(tmp_path_factory):
    """The tester's own global ignore file would change what steward warns about (1.7.0). Everything else in their git settings stays."""
    mine = os.environ.get("GIT_CONFIG_GLOBAL") or os.path.expanduser("~/.gitconfig")
    path = tmp_path_factory.mktemp("git") / "config"
    path.write_text(f'[include]\n\tpath = "{mine}"\n[core]\n\texcludesFile = {os.devnull}\n')
    with pytest.MonkeyPatch.context() as m:
        m.setenv("GIT_CONFIG_GLOBAL", str(path))
        yield
