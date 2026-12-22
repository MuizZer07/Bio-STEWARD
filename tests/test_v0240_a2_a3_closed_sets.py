"""1.4.0 A2 (replaced sets) and A3 (retired sets): history is listed, never checked, and cannot be forged."""

import json
import sys
from datetime import datetime, timedelta, timezone

import pytest

from steward import integrity as ig
from steward import ledger as lg

from conftest import codes, one, results
from test_authorize import approve, pytestmark, repo, sh  # noqa: F401
from test_freeze_supersede import freeze_confirmatory
from test_integrity import DECISION, _cfg, irepo  # noqa: F401

PROTOCOL, PARAMS = "proto/protocol.md", "proto/params.toml"


@pytest.fixture
def clock(monkeypatch):
    """Every ledger entry is ten seconds after the one before it."""
    t = [datetime.now(timezone.utc)]

    def now():
        t[0] += timedelta(seconds=10)
        return t[0].strftime("%Y-%m-%dT%H:%M:%SZ")
    monkeypatch.setattr(lg, "_now", now)


def r35(cli, root):
    return {r["subject"]: r for r in results(cli.check(root)[1], "R-35")}


def current(root, name):
    return ig.state(root, _cfg(root)).frozen[name]


def retire(cli, root, name):
    tag = approve(cli, root, action="freeze.retire", obj=ig.retire_object(name, current(root, name)))
    return cli("integrity", "retire", name, "--authorization", tag, "--decision", DECISION)


def append(root, kind, body):
    ig.ledger(root, _cfg(root)).append(kind, body)


# ---------------------------------------------------------------- A2
def test_a_replaced_set_is_history_and_no_longer_compared(cli, irepo):
    assert cli("freeze", "v1", "--files", PROTOCOL)[0] == 0
    (irepo / PROTOCOL).write_text("version 2\n")
    assert cli("freeze", "v2", "--files", PROTOCOL)[0] == 0
    assert r35(cli, irepo)["v1"]["status"] == "FAIL"
    assert cli("integrity", "replace", "v1", "--by", "v2", "--dry-run")[0] == 0
    assert r35(cli, irepo)["v1"]["status"] == "FAIL"  # a dry run records nothing
    code, out, err = cli("integrity", "replace", "v1", "--by", "v2")
    assert code == 0 and "replaced by 'v2'" in out, err
    got = r35(cli, irepo)
    assert got["v1"]["status"] == "NOT_APPLICABLE" and "replaced by 'v2'" in got["v1"]["reason"]
    assert got["v2"]["status"] == "PASS"
    _, out, _ = cli("integrity", "status")
    assert "replaced v1: by v2" in out
    _, out, _ = cli("integrity", "status", "--format", "json")
    assert json.loads(out)["history"][0]["state"] == "replaced"
    assert cli("integrity", "replace", "v1", "--by", "v2")[0] == 1


def test_replace_refuses_confirmatory_unknown_and_itself(cli, irepo):
    freeze_confirmatory(cli, irepo)
    assert cli("freeze", "B", "--files", PARAMS)[0] == 0
    before = len(ig.state(irepo, _cfg(irepo)).entries)
    code, _, err = cli("integrity", "replace", "A", "--by", "B")
    assert code == 1 and "confirmatory" in err and "integrity retire A" in err
    assert cli("integrity", "replace", "B", "--by", "nothing")[0] == 1
    assert cli("integrity", "replace", "B", "--by", "B")[0] == 1
    assert cli("integrity", "replace", "nothing", "--by", "B")[0] == 1
    assert len(ig.state(irepo, _cfg(irepo)).entries) == before


def test_a_cited_set_needs_a_signature_made_for_the_replacement(cli, irepo):
    with (irepo / "steward.toml").open("a") as f:
        f.write('\n[paper.main]\ndir = "paper"\nmain = "main.tex"\n')
    (irepo / "paper").mkdir()
    (irepo / "paper/values.toml").write_text(
        f'schema = "steward.values/0.1"\n[values.alpha]\nsource = "{PARAMS}"\npointer = "/alpha"\n')
    assert cli("freeze", "v1", "--files", PARAMS)[0] == 0
    assert cli("freeze", "v2", "--files", PARAMS, PROTOCOL)[0] == 0
    code, _, err = cli("integrity", "replace", "v1", "--by", "v2")
    assert code == 1 and "--authorization" in err
    _, out, _ = cli("freeze", "v1", "--supersede", "--files", PROTOCOL, "--dry-run")
    other = approve(cli, irepo, action="freeze.supersede", obj=out.split("--object ")[1].split()[0])
    assert cli("integrity", "replace", "v1", "--by", "v2", "--authorization", other, "--decision", DECISION)[0] == 1
    _, out, _ = cli("integrity", "replace", "v1", "--by", "v2", "--dry-run")
    tag = approve(cli, irepo, action="freeze.supersede", obj=out.split("--object ")[1].split()[0])
    code, _, err = cli("integrity", "replace", "v1", "--by", "v2", "--authorization", tag, "--decision", DECISION)
    assert code == 0, err
    _, rep = cli.check(irepo)
    assert one(rep, "R-38")["status"] == "PASS"
    assert next(r for r in results(rep, "R-35") if r["subject"] == "v1")["status"] == "NOT_APPLICABLE"


def test_a_replacement_line_that_does_not_fit_has_no_effect(cli, irepo):
    freeze_confirmatory(cli, irepo)
    assert cli("freeze", "B", "--files", PARAMS)[0] == 0
    a, b = current(irepo, "A"), current(irepo, "B")
    append(irepo, "replace", {"name": "A", "closes": a["hash"], "by": "B", "object": ig.replace_object("A", a, "B", b),
                              "cited": False, "authorization": None})
    (irepo / PROTOCOL).write_text("changed\n")
    _, rep = cli.check(irepo)
    assert next(r for r in results(rep, "R-35") if r["subject"] == "A")["status"] == "FAIL"
    assert "R-38.entry_ignored" in codes(one(rep, "R-38"))


# ---------------------------------------------------------------- A3
def test_retire_needs_its_own_signature_and_works_on_a_changed_set(cli, irepo):
    freeze_confirmatory(cli, irepo)
    (irepo / PROTOCOL).write_text("the product moved on\n")
    assert cli("amend", "propose", "A", "--reason", "x")[0] == 0
    assert r35(cli, irepo)["A"]["status"] == "FAIL"
    code, _, err = cli("integrity", "retire", "A")
    assert code == 1 and "--authorization" in err
    obj = cli("integrity", "retire", "A", "--dry-run")[1].split("--object ")[1].split()[0]
    wrong = approve(cli, irepo, action="amend", obj=obj)
    assert cli("integrity", "retire", "A", "--authorization", wrong, "--decision", DECISION)[0] == 1
    tag = approve(cli, irepo, action="freeze.retire", obj=obj)
    assert cli("integrity", "retire", "A", "--authorization", tag, "--decision", "nobody wrote this")[0] == 1
    code, out, err = cli("integrity", "retire", "A", "--authorization", tag, "--decision", DECISION)
    assert code == 0 and "retired" in out, err
    _, rep = cli.check(irepo)
    r = one(rep, "R-35")
    assert r["status"] == "NOT_APPLICABLE" and "retired on" in r["reason"] and one(rep, "R-38")["status"] == "PASS"
    assert "A" not in ig.state(irepo, _cfg(irepo)).proposals
    assert cli("integrity", "retire", "A", "--authorization", tag, "--decision", DECISION)[0] == 1


@pytest.mark.parametrize("tag", [None, "steward/auth/none"])
def test_a_forged_retirement_leaves_the_set_checked(cli, irepo, tag):
    freeze_confirmatory(cli, irepo)
    a = current(irepo, "A")
    append(irepo, "retire", {"name": "A", "closes": a["hash"], "object": ig.retire_object("A", a), "authorization": tag,
                             "decision": DECISION})
    _, rep = cli.check(irepo)
    r = one(rep, "R-35")
    assert r["status"] == "FAIL" and "R-35.closing_unverified" in codes(r)
    assert one(rep, "R-38")["status"] == "FAIL"
    (irepo / PROTOCOL).write_text("changed\n")
    assert "protocol.drift" in codes(one(cli.check(irepo)[1], "R-35"))


def test_an_old_retirement_does_not_close_a_set_frozen_again(cli, irepo):
    assert cli("freeze", "s", "--files", PARAMS)[0] == 0
    assert retire(cli, irepo, "s")[0] == 0
    entry = ig.state(irepo, _cfg(irepo)).history["s"]["entry"]
    assert cli("freeze", "s", "--files", PARAMS)[0] == 0
    assert r35(cli, irepo)["s"]["status"] == "PASS"
    append(irepo, "retire", {k: entry[k] for k in ("name", "closes", "object", "authorization", "decision")})
    _, rep = cli.check(irepo)
    assert one(rep, "R-35")["status"] == "PASS" and "R-38.entry_ignored" in codes(one(rep, "R-38"))


@pytest.fixture
def claims(cli, irepo, clock):
    text = (irepo / "steward.toml").read_text()
    (irepo / "steward.toml").write_text(text + "".join(f"\n[{t}]\n" for t in ("run", "evidence") if f"[{t}]" not in text))
    (irepo / "results").mkdir()

    def run():
        code, _, err = cli("run", "--contract", "expr-clf", "--output", "results/m.json", "--", sys.executable, "-c",
                           "open('results/m.json','w').write('{\"auroc\": 0.9}')")
        assert code == 0, err
        return err.split("run ")[1].split()[0]

    def judge(*runs):
        (irepo / "development/claims.toml").write_text('schema = "steward.claims/0.1"\n' + "".join(
            f'[[claims]]\nid = "c{i}"\ntext = "t"\nwhere = "results"\nsource = "results/m.json"\npointer = "/auroc"\nvalue = 0.9\n'
            f'runs = ["{r}"]\ncontract = "expr-clf"\n' for i, r in enumerate(runs)))
        _, rep = cli.check(irepo)
        r = one(rep, "R-40")
        return {d["value"]: d["code"] for d in r["details"]}, r, rep
    return run, judge


def test_runs_are_judged_by_when_the_contract_was_frozen(cli, irepo, claims):
    run, judge = claims
    freeze_confirmatory(cli, irepo)
    before = run()
    assert retire(cli, irepo, "A")[0] == 0
    during = run()
    found, r, rep = judge(before, during)
    assert found == {"c1": "R-40.contract_retired"} and r["status"] == "FAIL", r
    assert "R-39.run_after_retirement" in codes(one(rep, "R-39")) and one(rep, "R-39")["status"] == "PASS"
    args = ("freeze", "A2", "--files", PROTOCOL, "--contract", "expr-clf")
    snap = cli(*args, "--dry-run")[1].split()[1]
    tag = approve(cli, irepo, action="freeze.confirmatory", obj=snap)
    assert cli(*args, "--decision", DECISION, "--authorization", tag)[0] == 0
    after = run()
    found, _, _ = judge(before, during, after)
    assert found == {"c1": "R-40.contract_retired"}


def test_a_contract_stays_frozen_while_another_set_names_it(cli, irepo, claims):
    run, judge = claims
    freeze_confirmatory(cli, irepo)
    args = ("freeze", "second", "--files", PARAMS, "--contract", "expr-clf")
    tag = approve(cli, irepo, action="freeze.confirmatory", obj=cli(*args, "--dry-run")[1].split()[1])
    assert cli(*args, "--decision", DECISION, "--authorization", tag)[0] == 0
    assert retire(cli, irepo, "A")[0] == 0
    found, r, _ = judge(run())
    assert found == {} and r["status"] == "PASS", r


def test_a_contract_never_frozen_is_still_incomplete(cli, irepo, claims):
    run, judge = claims
    freeze_confirmatory(cli, irepo)
    st = ig.state(irepo, _cfg(irepo))
    assert ig.claimable(st, "other", "2026-01-01T00:00:00Z") == "not_frozen"
    assert ig.claimable(st, "expr-clf", "2020-01-01T00:00:00Z") == "yes"  # R-39 judges a run before the freeze


# ---------------------------------------------------------------- independent review of sprint 1 (2026-12-21)
def _cite(repo):
    with (repo / "steward.toml").open("a") as f:
        f.write('\n[paper.main]\ndir = "paper"\nmain = "main.tex"\n')
    (repo / "paper").mkdir()
    (repo / "paper/values.toml").write_text(
        f'schema = "steward.values/0.1"\n[values.alpha]\nsource = "{PARAMS}"\npointer = "/alpha"\n')


def test_a_line_that_denies_the_citation_leaves_the_set_checked(cli, irepo):
    _cite(irepo)
    assert cli("freeze", "v1", "--files", PARAMS)[0] == 0
    assert cli("freeze", "v2", "--files", PARAMS, PROTOCOL)[0] == 0
    a, b = current(irepo, "v1"), current(irepo, "v2")
    append(irepo, "replace", {"name": "v1", "closes": a["hash"], "by": "v2", "cited": False, "authorization": None,
                              "object": ig.replace_object("v1", a, "v2", b)})
    r = r35(cli, irepo)["v1"]
    assert r["status"] == "FAIL" and "R-35.closing_unverified" in codes(r)


def test_a_citation_made_after_the_replacement_changes_nothing(cli, irepo):
    assert cli("freeze", "v1", "--files", PARAMS)[0] == 0
    assert cli("freeze", "v2", "--files", PARAMS, PROTOCOL)[0] == 0
    assert cli("integrity", "replace", "v1", "--by", "v2")[0] == 0
    sh(irepo, "git", "add", "-A", "-f", "development/integrity.jsonl")
    sh(irepo, "git", "commit", "-qm", "replace")
    _cite(irepo)
    sh(irepo, "git", "add", "-A")
    sh(irepo, "git", "commit", "-qm", "cite")
    assert r35(cli, irepo)["v1"]["status"] == "NOT_APPLICABLE"


def test_a_used_retirement_signature_does_not_close_the_same_files_again(cli, irepo):
    assert cli("freeze", "s", "--files", PARAMS)[0] == 0
    assert retire(cli, irepo, "s")[0] == 0
    old = ig.state(irepo, _cfg(irepo)).history["s"]["entry"]
    assert cli("freeze", "s", "--files", PARAMS)[0] == 0
    new = current(irepo, "s")
    append(irepo, "retire", {"name": "s", "closes": new["hash"], "object": ig.retire_object("s", new),
                             "authorization": old["authorization"], "decision": DECISION})
    r = r35(cli, irepo)["s"]
    assert r["status"] == "FAIL" and "R-35.closing_unverified" in codes(r)


def test_freezing_the_name_again_does_not_bury_a_forged_retirement(cli, irepo):
    freeze_confirmatory(cli, irepo)
    a = current(irepo, "A")
    append(irepo, "retire", {"name": "A", "closes": a["hash"], "object": ig.retire_object("A", a),
                             "authorization": None, "decision": DECISION})
    assert cli("freeze", "A", "--files", PARAMS)[0] == 0
    (irepo / PROTOCOL).write_text("changed\n")
    got = r35(cli, irepo)
    assert got["A"]["status"] == "PASS"
    assert next(r for n, r in got.items() if n.startswith("A (ledger entry"))["status"] == "FAIL"


def test_an_amendment_cannot_bring_a_closed_set_back_or_carry_another_snapshot(cli, irepo):
    freeze_confirmatory(cli, irepo)
    a = current(irepo, "A")
    forged = {**a["snapshot"], "files": {PROTOCOL: "0" * 64}}
    body = {"name": "A", "snapshot": forged, "object": a["snapshot"]["hash"], "authorization": a["authorization"],
            "decision": DECISION}
    assert retire(cli, irepo, "A")[0] == 0
    append(irepo, "amend", body)
    _, rep = cli.check(irepo)
    assert one(rep, "R-35")["status"] == "NOT_APPLICABLE"
    assert {"R-38.entry_ignored", "R-38.snapshot_mismatch"} <= codes(one(rep, "R-38"))


@pytest.mark.parametrize("bad", [{"name": ["A"]}, {"time": "tomorrow"}, {"object": 7}, {"closes": None}])
def test_malformed_closing_lines_never_crash_the_check(cli, irepo, bad, monkeypatch):
    freeze_confirmatory(cli, irepo)
    a = current(irepo, "A")
    append(irepo, "retire", {"name": "A", "closes": a["hash"], "object": ig.retire_object("A", a), "authorization": None,
                             "decision": DECISION, **bad})
    _, rep = cli.check(irepo)
    assert one(rep, "R-35")["status"] == "PASS" or one(rep, "R-35")["status"] == "FAIL"
    assert "internal_error" not in codes(one(rep, "R-35")) | codes(one(rep, "R-38"))
