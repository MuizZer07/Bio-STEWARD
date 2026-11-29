"""0.27.0 (A04): `steward release readiness [VERSION]`, the advisory checklist for the next release.

Goldens on both worked examples (each committed to a fresh git repository first); one seeded failure of each of the
ten kinds, on a project where every other item passes or does not apply; advisory (nothing written, tagged or
signed; no network). Rewrite the goldens with STEWARD_UPDATE_GOLDENS=1 pytest tests/test_v0270_release_readiness_a04.py
"""

import datetime as dt
import json
import os
import subprocess

import pytest

from test_interface import GOLDEN, _golden_bytes, machine_example  # noqa: F401
from test_interface_w02 import _valid
from test_v0240_timeline_events import _check_golden, no_network  # noqa: F401

IDS = ["versions", "changelog", "gate", "schemas", "sprints", "findings", "worktree", "tag", "public-release",
       "notices"]


def git(root, *args):
    # no global or system configuration (a personal ignore file must not hide the example's files from the commit)
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
                    "-c", "tag.gpgsign=false", *args], cwd=root, check=True, capture_output=True, env=env)


def commit(root, message="records"):
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", message)


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and ".git" not in p.relative_to(root).parts}


def readiness(cli, root, *extra):
    code, out, err = cli("release", "readiness", *extra, "--repo", root, "--format", "json")
    assert out, err
    doc = _valid(json.loads(out))
    assert doc["schema"] == "steward.release_readiness/0.1" and out == _golden_bytes(doc)
    assert [i["id"] for i in doc["items"]] == IDS
    assert code == {"ready": 0, "not ready": 1, "unknown": 3}[doc["state"]]
    return doc


def by_id(doc):
    return {i["id"]: i for i in doc["items"]}


# ---------------------------------------------------------------- goldens on both worked examples
def test_A04_readiness_goldens(cli, machine_example, monkeypatch, no_network):  # noqa: F811
    name, root = machine_example
    git(root, "init", "-q", "-b", "main")
    commit(root, "the worked example")
    before = snapshot(root)
    doc = readiness(cli, root, "1.0.0")
    _check_golden(GOLDEN / f"{name}.release-readiness.json", json.dumps(doc, ensure_ascii=False, indent=2,
                                                                       sort_keys=True) + "\n")
    assert snapshot(root) == before  # advisory: nothing written
    items = by_id(doc)
    assert items["worktree"]["state"] == "pass" and items["tag"]["state"] == "pass"
    for item in doc["items"]:
        assert (item["fix"] is None) == (item["state"] in ("pass", "not applicable")), item
    code, text, _ = cli("release", "readiness", "v1.0.0", "--repo", root)
    assert text.startswith(f"Release readiness for {doc['project']} 1.0.0 (v1.0.0): {doc['state'].upper()}")
    assert text.rstrip().endswith("Advisory: this signs nothing, tags nothing and writes nothing.")
    code, interface, _ = cli("interface", "--format", "json")
    entry = json.loads(interface)["commands"]["release readiness"]
    assert entry == {"argv": ["VERSION", "--format", "json"], "schema": "steward.release_readiness/0.1"}


# ---------------------------------------------------------------- one seeded failure of each kind
FINDINGS = ('schema = "steward.findings/0.1"\n[[reviews]]\nid = "R1"\nreviewer = "a reviewer"\nrevision = "HEAD"\n'
            '[[findings]]\nid = "F1"\nreview = "R1"\nseverity = "{severity}"\ntitle = "a finding"\nstatus = "{status}"\n')


def sprint_file(start, end):
    return ('schema = "steward.sprint/0.1"\n[sprint]\nid = "s1"\n'
            f"window = {{ start = {start}, end = {end} }}\n"
            '\n[[task]]\nid = "T1"\ntitle = "task T1"\nagent = "shell"\ncommand = "true"\n'
            'limits = { wall_minutes = 5 }\ndone = ["true"]\n')


@pytest.fixture
def ready(cli, tmp_path, monkeypatch, no_network):  # noqa: F811
    """A project on which every item passes or does not apply: version 1.0.0 everywhere, its CHANGELOG entry, an
    eligible gate, current schemas, a finished sprint, closed findings, a clean tree, the previous release v0.9.0
    public and announced."""
    from steward import publish

    root = tmp_path / "proj"
    root.mkdir()
    cli("init", "--repo", root)
    with (root / "steward.toml").open("a", encoding="utf-8") as f:
        f.write('\n[exchange]\ncode = "DEMO"\nconsumers = ["PEER"]\n[exchange.peers]\nPEER = "../peer"\n'
                '\n[publish]\nmode = "mirror"\nremote = "../public"\n')
    (root / "pyproject.toml").write_text('[project]\nname = "demo-tool"\nversion = "1.0.0"\n', encoding="utf-8")
    (root / "src/demo_tool").mkdir(parents=True)
    (root / "src/demo_tool/__init__.py").write_text('__version__ = "1.0.0"\n', encoding="utf-8")
    (root / "CITATION.cff").write_text('cff-version: 1.2.0\ntitle: "demo"\nversion: 1.0.0\n', encoding="utf-8")
    (root / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0 (2026-11-28)\n- the next\n\n## 0.9.0\n- before\n"
                                       "### Upgrade notes\nnone\n",
                                       encoding="utf-8")
    (root / "tools").mkdir()
    (root / "tools/regenerate_schemas.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    (root / "development/assessment").mkdir(parents=True)
    (root / "development/assessment/findings.toml").write_text(FINDINGS.format(severity="high", status="verified"),
                                                               encoding="utf-8")
    (root / "development/sprints").mkdir(parents=True, exist_ok=True)
    (root / "development/sprints/s1.toml").write_text(
        sprint_file("2026-11-01T00:00:00Z", "2026-11-02T00:00:00Z"), encoding="utf-8")
    monkeypatch.chdir(root)
    cli("exchange", "init", "--repo", root)
    git(root, "init", "-q", "-b", "main")
    commit(root)
    git(root, "tag", "v0.9.0")
    code, out, err = cli("exchange", "announce", "v0.9.0", "--repo", root)
    assert code == 0, (out, err)
    commit(root, "the notice")
    code, out, err = cli("check", "--repo", root, "--summary")
    assert code == 0, out
    monkeypatch.setattr(publish, "status", lambda root, cfg: {
        "mode": "mirror", "remote": "../public", "last_public": "v0.9.0", "last_public_pushed": True,
        "unpublished": [], "staging": ".steward/publish"})
    doc = readiness(cli, root)
    assert doc["version"] == "1.0.0" and doc["previous"] == "v0.9.0", doc  # VERSION defaults to pyproject.toml's
    states = {i["id"]: i["state"] for i in doc["items"]}
    assert states == dict.fromkeys(IDS, "pass"), [i for i in doc["items"] if i["state"] != "pass"]
    assert doc["state"] == "ready"
    return root


def _seed_versions(root, monkeypatch):
    (root / "CITATION.cff").write_text('cff-version: 1.2.0\ntitle: "demo"\nversion: 0.9.0\n', encoding="utf-8")
    return "CITATION.cff says 0.9.0"


def _seed_changelog(root, monkeypatch):
    (root / "CHANGELOG.md").write_text("# Changelog\n\n## 0.9.0\n- before\n", encoding="utf-8")
    return "the top entry of CHANGELOG.md is `0.9.0`"


def _seed_gate(root, monkeypatch):
    (root / "exchange/outbox/DEMO-REQ-009.md").write_text("not an exchange item\n", encoding="utf-8")  # R-53 fails
    return "NOT ELIGIBLE"


def _seed_schemas(root, monkeypatch):
    (root / "tools/regenerate_schemas.py").write_text("print('out of date: x.json')\nraise SystemExit(1)\n",
                                                      encoding="utf-8")
    return "exits 1: out of date: x.json"


def _seed_sprints(root, monkeypatch):
    from steward import sprint

    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    (root / "development/sprints/s2.toml").write_text(sprint_file(
        (now - dt.timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
        (now + dt.timedelta(hours=5)).isoformat().replace("+00:00", "Z")).replace('id = "s1"', 'id = "s2"'),
        encoding="utf-8")
    led = sprint.led(root, "s2", "fixture")
    led.append("opened", {"tasks": ["T1"]})
    led.append("state", {"task": "T1", "state": "running"})
    led.append("state", {"task": "T1", "state": "failed", "note": "seeded"})
    return "s2 T1 failed"


def _seed_findings(root, monkeypatch):
    (root / "development/assessment/findings.toml").write_text(FINDINGS.format(severity="high", status="open"),
                                                               encoding="utf-8")
    return "F1 (high, open)"


def _seed_worktree(root, monkeypatch):
    return None  # the seed is the uncommitted file itself, written after the commit below


def _seed_tag(root, monkeypatch):
    return None  # tagged after the commit below


def _seed_public_release(root, monkeypatch):
    from steward import publish

    monkeypatch.setattr(publish, "status", lambda root, cfg: {
        "mode": "mirror", "remote": "../public", "last_public": "v0.8.0", "last_public_pushed": True,
        "unpublished": ["v0.9.0"], "staging": ".steward/publish"})
    return "not yet published: v0.9.0 (last public: v0.8.0)"


def _seed_notices(root, monkeypatch):
    return None  # a newer release tag, v0.9.5, that was never announced: tagged after the commit below


@pytest.mark.parametrize("kind", IDS)
def test_A04_one_failing_item_of_each_kind(cli, ready, monkeypatch, kind):
    root = ready
    said = globals()[f"_seed_{kind.replace('-', '_')}"](root, monkeypatch)
    commit(root, f"seed {kind}")
    if kind == "worktree":
        (root / "notes.txt").write_text("not committed\n", encoding="utf-8")
        said = "1 uncommitted path(s): notes.txt"
    if kind == "tag":
        git(root, "tag", "v1.0.0")
        said = "v1.0.0 exists already"
    if kind == "notices":
        git(root, "tag", "v0.9.5")
        said = "no notice of v0.9.5 for PEER"
    doc = readiness(cli, root, "1.0.0")
    items = by_id(doc)
    failing = [i for i in doc["items"] if i["state"] != "pass"]
    assert [i["id"] for i in failing] == [kind], failing
    assert items[kind]["state"] == "fail" and said in items[kind]["detail"], items[kind]
    assert items[kind]["fix"], items[kind]
    assert doc["state"] == "not ready"


def test_A04_process_ledgers_do_not_dirty_the_tree(cli, ready):
    from steward import sprint

    sprint.led(ready, "s1", "fixture").append("opened", {"tasks": ["T1"]})
    commit(ready, "the ledger")
    sprint.led(ready, "s1", "fixture").append("state", {"task": "T1", "state": "running"})
    item = by_id(readiness(cli, ready, "1.0.0"))["worktree"]
    assert item["state"] == "pass" and item["detail"] == "clean (1 process ledger(s) changed)"


def test_A04_unknown_and_not_applicable(cli, ready):
    (ready / "development/assessment/findings.toml").write_text("not toml [", encoding="utf-8")
    commit(ready, "a broken findings record")
    doc = readiness(cli, ready, "1.0.0")
    assert by_id(doc)["findings"]["state"] == "unknown" and doc["state"] == "unknown"
    (ready / "development/assessment/findings.toml").unlink()
    commit(ready, "no findings record")
    doc = readiness(cli, ready, "1.0.0")
    assert by_id(doc)["findings"]["state"] == "not applicable" and doc["state"] == "ready"


def test_A04_no_version_anywhere_needs_VERSION(cli, tmp_path, monkeypatch):
    cli("init", "--repo", tmp_path)
    monkeypatch.chdir(tmp_path)
    code, out, err = cli("release", "readiness", "--repo", tmp_path)
    assert code == 64 and not out and "give VERSION" in err


def test_A04_default_run_and_agent_ledgers_do_not_dirty_the_tree(cli, ready):
    # Master fix: with no [run] or [agents] table the tools still write these two ledgers at their default paths.
    for rel in ("development/runs.jsonl", "development/agents.jsonl"):
        (ready / rel).write_text('{"seq": 1}\n', encoding="utf-8")
    commit(ready, "the ledgers")
    for rel in ("development/runs.jsonl", "development/agents.jsonl"):
        with (ready / rel).open("a", encoding="utf-8") as fh:
            fh.write('{"seq": 2}\n')
    item = by_id(readiness(cli, ready, "1.0.0"))["worktree"]
    assert item["state"] == "pass" and item["detail"] == "clean (2 process ledger(s) changed)", item


def test_A04_tags_older_than_the_last_public_release_are_not_pending(cli, ready, monkeypatch):
    # Master fix: tags made before a project published (older than its last public release) never go public.
    from steward import publish

    monkeypatch.setattr(publish, "status", lambda root, cfg: {
        "mode": "mirror", "remote": "../public", "last_public": "v0.9.0", "last_public_pushed": True,
        "unpublished": ["v0.2.0", "v0.8.1"], "staging": ".steward/publish"})
    item = by_id(readiness(cli, ready, "1.0.0"))["public-release"]
    assert item["state"] == "pass", item
