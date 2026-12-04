"""Replace a frozen file list while preserving its history."""

import json
import shutil
from pathlib import Path

import pytest

from steward import integrity

from conftest import one, results

from test_integrity import DECISION, _cfg, approve, irepo, pytestmark, repo, sh  # noqa: F401

PROTOCOL = "proto/protocol.md"
PARAMS = "proto/params.toml"


def freeze_confirmatory(cli, root):
    example = Path(__file__).resolve().parents[1] / "examples/toy-expression-benchmark/benchmarks"
    (root / "benchmarks").mkdir()
    shutil.copy(example / "expr-clf.contract.toml", root / "benchmarks")
    args = ("freeze", "A", "--files", PROTOCOL, "--contract", "expr-clf")
    rc, out, err = cli(*args, "--dry-run")
    assert rc == 0, err
    tag = approve(cli, root, action="freeze.confirmatory", obj=out.split()[1])
    assert cli(*args, "--decision", DECISION, "--authorization", tag)[0] == 0


def test_s3_freeze_supersede_clears_overlap(cli, irepo):
    freeze_confirmatory(cli, irepo)
    assert cli("freeze", "B", "--files", PROTOCOL, PARAMS)[0] == 0
    cfg = _cfg(irepo)
    initial = integrity.state(irepo, cfg).frozen["B"]
    (irepo / PROTOCOL).write_text("Revised protocol\n")
    rc, out, err = cli("amend", "propose", "A", "--reason", "Revise the protocol")
    assert rc == 0, err
    tag = approve(cli, irepo, action="amend", obj=out.split("--object ")[1].split()[0])
    assert cli("amend", "apply", "A", "--decision", DECISION, "--authorization", tag)[0] == 0

    def verdicts():
        _, report = cli.check(irepo)
        return {r["subject"]: r["status"] for r in results(report, "R-35")}

    assert verdicts() == {"A": "PASS", "B": "FAIL"}
    assert cli("amend", "propose", "B", "--reason", "Review drift before narrowing")[0] == 0
    assert cli("freeze", "B", "--supersede", "--files", PARAMS)[0] == 0
    assert verdicts() == {"A": "PASS", "B": "PASS"}
    state = integrity.state(irepo, cfg)
    assert state.intact
    new, old = [e for e in reversed(state.entries) if e.get("name") == "B" and "object" in e]
    assert old == initial
    assert new["supersedes"] == old["hash"]
    assert new == state.frozen["B"]
    assert "B" not in state.proposals
    assert set(new["snapshot"]["files"]) == {PARAMS}
    _, out, _ = cli("integrity", "status", "--format", "json")
    assert next(row for row in json.loads(out)["frozen"] if row["name"] == "B") == {
        "name": "B", "sha256": new["snapshot"]["hash"], "confirmatory": False, "amendment_proposed": False,
    }


def test_freeze_supersede_refuses_confirmatory(cli, irepo):
    freeze_confirmatory(cli, irepo)
    cfg = _cfg(irepo)
    before = integrity.state(irepo, cfg).entries
    rc, _, err = cli("freeze", "A", "--supersede", "--files", PARAMS)
    assert rc == 1 and "confirmatory" in err and "steward amend propose A" in err
    assert integrity.state(irepo, cfg).entries == before


@pytest.mark.parametrize("removed", [True, False])
def test_freeze_supersede_cited_needs_signed_authorization(cli, irepo, removed):
    with (irepo / "steward.toml").open("a") as file:
        file.write('\n[paper.main]\ndir = "paper"\nmain = "main.tex"\n')
    (irepo / "paper").mkdir()
    values = irepo / "paper/values.toml"
    values.write_text(f'schema = "steward.values/0.1"\n[values.alpha]\nsource = "{PARAMS}"\npointer = "/alpha"\n')
    assert cli("freeze", "B", "--files", PROTOCOL, PARAMS)[0] == 0
    if removed:
        sh(irepo, "git", "add", "-f", "paper/values.toml", "steward.toml")
        sh(irepo, "git", "commit", "-qm", "Declare paper value")
        sh(irepo, "git", "rm", "-q", "paper/values.toml")
        config = irepo / "steward.toml"
        config.write_text(config.read_text().split("\n[paper.main]")[0])
        sh(irepo, "git", "commit", "-qam", "Remove paper configuration")
    args = ("freeze", "B", "--supersede", "--files", PROTOCOL)
    cfg = _cfg(irepo)
    before = integrity.state(irepo, cfg).entries
    rc, _, err = cli(*args)
    assert rc == 1 and "--decision" in err and "--authorization" in err
    rc, out, err = cli(*args, "--dry-run")
    assert rc == 0, err
    obj = out.split("--object ")[1].split()[0]
    tag = approve(cli, irepo, action="freeze.supersede", obj=obj)
    wrong_tag = approve(cli, irepo, action="freeze.supersede", obj="sha256:" + "0" * 64)
    assert cli(*args, "--authorization", tag)[0] == 1
    assert cli(*args, "--authorization", tag, "--decision", "no decision")[0] == 1
    rc, _, err = cli(*args, "--authorization", wrong_tag, "--decision", DECISION)
    assert rc == 1 and "NOT AUTHORIZED" in err and "object" in err
    assert integrity.state(irepo, cfg).entries == before
    assert cli(*args, "--authorization", tag, "--decision", DECISION)[0] == 0
    entry = integrity.state(irepo, cfg).frozen["B"]
    assert entry["authorization"] == tag and entry["object"] == obj and entry["cited"]
    _, report = cli.check(irepo)
    audited = one(report, "R-38")
    assert audited["status"] == "PASS" and "1 gated action(s)" in audited["reason"]
    rc, _, err = cli("freeze", "B", "--supersede", "--files", PARAMS, "--cohort", PROTOCOL)
    assert rc == 1 and "--authorization" in err


def test_freeze_warns_when_file_is_already_frozen(cli, irepo):
    assert cli("freeze", "A", "--files", PROTOCOL)[2] == ""
    rc, out, err = cli("freeze", "B", "--files", "./" + PROTOCOL, PARAMS)
    assert rc == 0 and "frozen 'B'" in out
    assert "warning:" in err and PROTOCOL in err and "'A'" in err and PARAMS not in err
    rc, _, err = cli("freeze", "B", "--supersede", "--files", PARAMS)
    assert rc == 0 and err == ""


def test_freeze_supersede_requires_an_existing_set_and_a_different_file_list(cli, irepo):
    assert cli("freeze", "B", "--supersede", "--files", PROTOCOL)[0] == 1
    assert cli("freeze", "B", "--files", PROTOCOL, PARAMS)[0] == 0
    assert cli("freeze", "B", "--supersede")[0] == 1
    rc, _, err = cli("freeze", "B", "--supersede", "--files", PARAMS, "./" + PROTOCOL)
    assert rc == 1 and "different file list" in err
