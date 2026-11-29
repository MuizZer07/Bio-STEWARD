"""Session history goldens on three committed handoffs in each worked example."""

import json
import subprocess

import pytest

from steward.fsutil import git_env
from test_interface import GOLDEN, _golden_bytes, machine_example  # noqa: F401
from test_interface_w02 import _valid
from test_v0240_timeline_events import _check_golden, no_network  # noqa: F401

CONFIG = ('[steward]\nschema = "steward.toml/0.2"\nproject = "Fixture"\n'
          'repo_id = "00000000-0000-4000-8000-000000000001"\n')


def _git(root, *args, date="2026-11-24"):
    stamp = f"{date}T12:00:00+00:00"
    return subprocess.run(
        ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
         "-c", "commit.gpgSign=false", "-c", "core.hooksPath=/dev/null", *args],
        cwd=root, env={**git_env(), "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp},
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def _write(root, path, text):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _commit(root, date, message, files):
    for path, content in files.items():
        _write(root, path, content)
    _git(root, "add", "--", *files)
    _git(root, "commit", "-qm", message, date=date)
    return _git(root, "rev-parse", "HEAD")


def _handoff(phase):
    return f"""# Session handoff

## State
- {phase}
- Tests (as reported): {phase} checks passed.

## Next
1. Review the {phase} records.
2. Record the outcome.

## Open decisions
- Choose the next milestone.

## Open items
- Review pending.

## Working agreements
- Record decisions in the log.

## Read first
- `development/INDEX.md`
- [Procedures](development/PROCEDURES.md)

## Signature
Fixture · {phase} handoff
"""


def test_a01_history_goldens(cli, machine_example, monkeypatch, no_network):  # noqa: F811
    name, root = machine_example
    _git(root, "init", "-q", "--template=", "--object-format=sha1", "-b", "main")
    decision_path = "development/DECISIONS.md"
    handoff_path = "development/HANDOFF.md"
    if name == "biology-geo":
        handoff_path = "notes/SESSION [history].md"
        with (root / "steward.toml").open("a", encoding="utf-8") as config:
            config.write(f'\n[session]\nhandoff = "{handoff_path}"\n'
                         '\n[integrity]\ndecisions = ["development/*DECISIONS.md"]\n')

    oldest = _commit(root, "2026-11-24", "First handoff", {
        handoff_path: _handoff("First"),
        decision_path: "## 2026-11-24 — Plan\nPrivate decision contents.\n",
        "development/tasks/first.md": "First task.\n",
    })
    prior_decisions = (root / decision_path).read_text(encoding="utf-8")
    _commit(root, "2026-11-25", "Add a task and record decisions", {
        decision_path: prior_decisions + "\n## 2026-11-25 — Schedule\nDetails.\n\n## 2026-11-25 · Review\n",
        "development/tasks/second.md": "Second task.\n",
        "development/tasks/first.md": "First task revised.\n",
    })
    middle = _commit(root, "2026-11-26", "Second handoff", {
        handoff_path: _handoff("Second"),
        "development/tasks/nested/third.md": "Third task.\n",
    })
    newest = _commit(root, "2026-11-27", "Third handoff", {
        handoff_path: _handoff("Third"),
        decision_path: (root / decision_path).read_text(encoding="utf-8").replace("Details.", "Clarified wording."),
    })
    _commit(root, "2026-11-28", "Work after the latest handoff", {"development/tasks/fourth.md": "Fourth task.\n"})
    _write(root, handoff_path, _handoff("Uncommitted"))
    _write(root, decision_path, "## 2026-11-28 — Uncommitted decision\n")
    working_state = _git(root, "status", "--porcelain")
    monkeypatch.setenv("GIT_DIR", str(root / "unrelated.git"))

    code, out, err = cli("session", "history", "--repo", root, "--format", "json")
    assert code == 0 and not err, err
    doc = _valid(json.loads(out))
    assert out == _golden_bytes(doc) and doc["schema"] == "steward.handoffs/0.1"
    assert doc["note"] is None and doc["path"] == handoff_path
    assert "Private decision contents" not in out and "Uncommitted" not in out
    assert [entry["commit"] for entry in doc["handoffs"]] == [newest, middle, oldest]
    assert doc["handoffs"][1]["since_previous"] == {
        "commits": 2,
        "tasks": {"count": 2, "paths": ["development/tasks/nested/third.md", "development/tasks/second.md"]},
        "decisions": {"count": 2, "paths": [decision_path]},
    }
    assert doc["handoffs"][0]["since_previous"] == {
        "commits": 1, "tasks": {"count": 0, "paths": []}, "decisions": {"count": 0, "paths": []},
    }
    assert doc["handoffs"][2]["since_previous"] is None
    _check_golden(GOLDEN / f"{name}.handoffs.json", out)

    code, text, err = cli("session", "history", "--repo", root)
    assert code == 0 and not err, err
    _check_golden(GOLDEN / f"{name}.handoffs.txt", text)
    code, limited, err = cli("session", "history", "--repo", root, "--limit", "1", "--format", "json")
    assert code == 0 and not err, err
    assert json.loads(limited) == {**doc, "handoffs": doc["handoffs"][:1]}
    assert _git(root, "status", "--porcelain") == working_state


@pytest.mark.parametrize("repository", ["none", "unborn", "committed"])
def test_a01_current_file_fallback(cli, tmp_path, repository):
    _write(tmp_path, "steward.toml", CONFIG)
    path = "development/HANDOFF.md"
    if repository != "none":
        _git(tmp_path, "init", "-q", "--template=", "-b", "main")
    if repository == "committed":
        _git(tmp_path, "add", "steward.toml")
        _git(tmp_path, "commit", "-qm", "Configure the project")
    code, out, err = cli("session", "history", "--repo", tmp_path, "--format", "json")
    assert code == 0 and not err, err
    doc = _valid(json.loads(out))
    assert doc["handoffs"] == [] and doc["note"] == "No committed handoffs and no current handoff file."
    _write(tmp_path, path, _handoff("Current"))
    code, out, err = cli("session", "history", "--repo", tmp_path, "--format", "json")
    assert code == 0 and not err, err
    doc = _valid(json.loads(out))
    assert doc["note"] == "No committed handoffs. Showing the current file."
    entry, = doc["handoffs"]
    assert entry["commit"] is entry["date"] is entry["since_previous"] is None
    assert entry["path"] == path and entry["state"] == ["Current"]
    code, text, err = cli("session", "history", "--repo", tmp_path)
    assert code == 0 and not err and doc["note"] in text
    code, out, err = cli("session", "history", "--repo", tmp_path, "--limit", "0")
    assert code == 64 and not out and "--limit" in err


def test_a01_nested_project_reads_merged_revisions_and_skips_deletion(cli, tmp_path):
    root = tmp_path / "project"
    handoff = "project/development/HANDOFF.md"
    _git(tmp_path, "init", "-q", "--template=", "-b", "main")
    first = _commit(tmp_path, "2026-11-24", "First handoff", {
        "project/steward.toml": CONFIG, handoff: _handoff("First"),
    })
    _git(tmp_path, "switch", "-qc", "side")
    second = _commit(tmp_path, "2026-11-25", "Second handoff", {
        handoff: _handoff("Second"), "project/development/tasks/second.md": "A task.\n",
    })
    _git(tmp_path, "switch", "-q", "main")
    main = _commit(tmp_path, "2026-11-26", "Separate work", {"README.md": "Another path.\n"})
    tree = _git(tmp_path, "rev-parse", f"{second}^{{tree}}")
    inherited = _git(tmp_path, "commit-tree", tree, "-p", main, "-p", second, "-m", "Inherit the handoff",
                     date="2026-11-26")
    _git(tmp_path, "switch", "--detach", inherited)
    _git(tmp_path, "rm", "--", handoff)
    _git(tmp_path, "commit", "-qm", "Remove the handoff", date="2026-11-27")

    code, out, err = cli("session", "history", "--repo", root, "--format", "json")
    assert code == 0 and not err, err
    doc = _valid(json.loads(out))
    assert [entry["commit"] for entry in doc["handoffs"]] == [second, first]
    assert doc["handoffs"][0]["since_previous"]["tasks"] == {
        "count": 1, "paths": ["development/tasks/second.md"],
    }
