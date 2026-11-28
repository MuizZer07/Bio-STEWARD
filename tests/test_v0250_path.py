"""Q01 publication stages and the versioned output on both worked examples."""

import json
import os
import shutil
import socket

import pytest

from conftest import REPO, append
from test_interface import EXAMPLES, GOLDEN, _golden_bytes
from test_interface_w02 import _valid

STAGES = ["review", "submission", "manuscript", "validation", "runs-and-results", "benchmark",
          "data-and-studies", "prior-work"]


@pytest.mark.parametrize("name", EXAMPLES)
def test_path_goldens(cli, name, tmp_path, monkeypatch):
    def reject(*args, **kwargs):
        pytest.fail("path attempted a network connection")

    monkeypatch.setattr(socket.socket, "connect", reject)
    monkeypatch.setattr(socket, "create_connection", reject)
    root = tmp_path / name
    shutil.copytree(REPO / "examples" / name, root)
    # Pin the record ordering to the same checkout times on every test machine.
    for file in sorted(root.rglob("*")):
        if file.is_file():
            os.utime(file, (1_700_000_000, 1_700_000_000))
    code, out, err = cli("path", "--repo", root, "--format", "json")
    assert code == 0 and not err, err
    doc = _valid(json.loads(out))
    assert doc["schema"] == "steward.path/0.1" and out == _golden_bytes(doc)
    assert [row["id"] for row in doc["stages"]] == STAGES
    validation = next(row for row in doc["stages"] if row["id"] == "validation")
    assert validation["state"] == "NOT_APPLICABLE" and validation["records"] == []
    golden = GOLDEN / f"{name}.path.json"
    if os.environ.get("STEWARD_UPDATE_GOLDENS"):
        golden.write_text(out, encoding="utf-8", newline="\n")
    assert out == golden.read_text(encoding="utf-8")
    code, out, err = cli("path", "--repo", root)
    assert code == 0 and not err, err
    assert [line for line in out.splitlines() if not line.startswith(" ")] == [
        f"{row['state']}  {row['label']} · {row['summary']}" for row in doc["stages"]
    ]
    interface = json.loads(cli("interface")[1])
    assert interface["commands"]["path"] == {"argv": ["--format", "json"], "schema": "steward.path/0.1"}


def test_path_hide_and_usage(cli, example, tmp_path, monkeypatch):
    from steward.rules import RULE_FUNCS

    def reject(ctx):
        pytest.fail("a hidden stage ran its submission checks")

    monkeypatch.setitem(RULE_FUNCS, "R-12", reject)
    config = example / "steward.toml"
    original = config.read_text()
    config.write_text(original + '\n[path]\nhide = ["submission", "manuscript", "benchmark"]\n')
    code, out, err = cli("path", "--repo", example, "--format", "json")
    assert code == 0 and not err, err
    assert [row["id"] for row in json.loads(out)["stages"]] == [STAGES[i] for i in (0, 3, 4, 6, 7)]
    config.write_text(original + "\n[path]\nhide = " + json.dumps(STAGES) + "\n")
    assert cli("path", "--repo", example) == (0, "All publication stages are hidden.\n", "")
    assert json.loads(cli("path", "--repo", example, "--format", "json")[1])["stages"] == []
    config.write_text(original + '\n[path]\nhide = ["misspelled"]\n')
    assert cli("path", "--repo", example)[0] == 64
    assert cli("path", "--repo", example, "--json")[0] == 64
    code, out, _ = cli("path", "--repo", tmp_path, "--format", "json")
    assert code == 78 and _valid(json.loads(out))["code"] == "not_configured"


def test_path_records_and_state_changes(cli, example):
    manifest = example / "paper/manifest-submitted.json"
    assert cli("paper", "manifest", "--repo", example, "--output", manifest)[0] == 0
    append(example, "development/milestones.toml",
           'schema = "steward.milestones/0.1"\n[[milestone]]\nid = "round"\n'
           'title = "Review round"\nkind = "review"\ndue = 2027-01-01T12:00:00Z\n')
    code, _, err = cli("review", "new", "r1", "--repo", example, "--manifest", manifest, "--received", "2026-11-20")
    assert code == 0, err
    rnd = "development/reviews/r1/round.toml"
    template = ('schema = "steward.validation/0.1"\nid = "{}"\nstudy = "s"\nkind = "literature"\noutcome = "{}"\n'
                'dated = 2026-11-20\nby = "A. Scientist"\n[claim]\ntext = "The recorded claim"\nvalue = "n_donors"\n'
                '[evidence]\ndoi = "10.5555/x"\n')
    older = "development/validation/VAL-001.toml"
    newer = "development/validation/VAL-002.toml"
    append(example, "development/studies/s.toml", "")  # the study the records name (R-90 checks it exists)
    append(example, older, template.format("VAL-001", "contradicts"))
    append(example, newer, template.format("VAL-002", "contradicts"))
    os.utime(example / older, (1_700_000_000, 1_700_000_000))
    os.utime(example / newer, (1_700_000_001, 1_700_000_001))
    (example / "development/validation/outside.toml").symlink_to(manifest)

    def read_stages():
        code, out, err = cli("path", "--repo", example, "--format", "json")
        assert code == 0 and not err, err
        return {row["id"]: row for row in _valid(json.loads(out))["stages"]}

    stages = read_stages()
    assert set(stages["review"]["records"]) == {"development/milestones.toml", rnd}
    assert stages["review"]["state"] == "INCOMPLETE"  # the round has no comment yet, so its gate is not eligible
    assert "paper/manifest-submitted.json" in stages["submission"]["records"]
    assert stages["submission"]["state"] == "PASS"
    validation = stages["validation"]
    assert validation["state"] == "INCOMPLETE"
    assert validation["records"] == [newer, older]
    assert validation["contradictions"] == [{"path": p, "claim": "The recorded claim"} for p in (newer, older)]
    append(example, "development/validation/VAL-003.toml",
           template.format("VAL-003", "supports").replace("[claim]", 'supersedes = "VAL-002"\n[claim]'))
    manifest.write_text("{}")
    stages = read_stages()
    assert stages["submission"]["state"] == "FAIL"
    assert [row["path"] for row in stages["validation"]["contradictions"]] == [older]
