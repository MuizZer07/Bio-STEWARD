"""Q03 (0.25.0, C16): validation records. One file per validation, superseded and never edited; R-90 (advisory);
a contradicting outcome kept visible in R-90, in the claim map's result and in `steward path`; the gate option."""

import json
import os
import shutil
import socket
import subprocess

import pytest

from conftest import REPO, append, codes, edit, gate, one
from test_interface import EXAMPLES
from test_interface_w02 import _check_golden, _valid

needs_git = pytest.mark.skipif(not shutil.which("git"), reason="needs git")

# One claim per example, made through a values-registry key the paper's text uses, and an evidence file.
SETUP = {
    "biology-geo": ("n_significant", "results/summary.toml", "pd-substantia-nigra"),
    "toy-expression-benchmark": ("n_donors", "benchmarks/splits/test.txt", "expr-clf"),
}


def _copy(tmp_path, name):
    root = tmp_path / name
    shutil.copytree(REPO / "examples" / name, root, ignore=shutil.ignore_patterns(".steward", "__pycache__"))
    return root


def _study(cli, root, study):
    if "[studies]" not in (root / "steward.toml").read_text():
        append(root, "steward.toml", '\n[studies]\ndir = "development/studies"\n')
    if not (root / f"development/studies/{study}.toml").is_file():
        code, _, err = cli("study", "new", study, "--repo", root, "--title", "The benchmark study", "--kind", "benchmark")
        assert code == 0, err


def _new(cli, root, *args):
    code, out, err = cli("validation", "new", "--repo", root, *args)
    assert code == 0, err
    return out.split(":", 1)[0]


def _records(cli, root, name):
    """Three records on one claim: planned, then a contradicting result, then a support that supersedes the plan."""
    key, evidence, study = SETUP[name]
    _study(cli, root, study)
    claim = f"The value {key} holds in an independent cohort."
    first = _new(cli, root, "--claim", claim, "--value", key, "--study", study, "--kind", "independent_cohort",
                 "--by", "A. Scientist", "--dated", "2026-11-20")
    second = _new(cli, root, "--claim", claim, "--value", key, "--study", study, "--kind", "orthogonal_assay",
                  "--evidence-file", evidence, "--outcome", "contradicts", "--by", "A. Scientist",
                  "--dated", "2026-11-22")
    third = _new(cli, root, "--claim", claim, "--value", key, "--study", study, "--kind", "independent_cohort",
                 "--doi", "10.5555/example.1", "--outcome", "supports", "--supersedes", "VAL-001",
                 "--by", "an agent", "--model", "unknown", "--dated", "2026-11-24")
    return first, second, third


# ---------------------------------------------------------------- goldens on both worked examples
@pytest.mark.parametrize("name", EXAMPLES)
def test_validation_goldens(cli, name, tmp_path, monkeypatch):
    def reject(*args, **kwargs):
        pytest.fail("validation attempted a network connection")

    monkeypatch.setattr(socket.socket, "connect", reject)
    monkeypatch.setattr(socket, "create_connection", reject)
    root = _copy(tmp_path, name)
    code, out, err = cli("validation", "list", "--repo", root, "--format", "json")
    assert code == 0 and not err, err
    empty = _valid(json.loads(out))
    assert empty["records"] == [] and empty["schema"] == "steward.validations/0.1"
    first, second, third = _records(cli, root, name)
    assert [first, second, third] == [f"development/validation/VAL-00{i}.toml" for i in (1, 2, 3)]
    code, out, err = cli("validation", "list", "--repo", root, "--format", "json")
    assert code == 0 and not err, err
    doc = _valid(json.loads(out))
    assert [r["id"] for r in doc["records"]] == ["VAL-003", "VAL-002", "VAL-001"]  # newest first
    assert doc["contradictions"] == ["VAL-002"]
    assert doc["records"][2]["superseded_by"] == ["VAL-003"] and not doc["records"][2]["current"]
    assert doc["records"][1]["evidence"]["state"] == "match"
    assert [c["current"] for c in doc["claims"]] == [[{"id": "VAL-003", "outcome": "supports"},
                                                      {"id": "VAL-002", "outcome": "contradicts"}]]
    _check_golden(f"{name}.validations.json", doc)
    code, out, err = cli("validation", "show", "VAL-002", "--repo", root, "--format", "json")
    assert code == 0 and not err, err
    show = _valid(json.loads(out))
    assert [r["id"] for r in show["records"]] == ["VAL-002"] and show["contradictions"] == ["VAL-002"]
    code, text, _ = cli("validation", "list", "--repo", root)
    heads = [line.split()[0] for line in text.splitlines() if line.startswith("VAL-")]
    assert heads == ["VAL-003", "VAL-002", "VAL-001"] and "CONTRADICTS" in text
    interface = json.loads(cli("interface")[1])
    assert interface["commands"]["validation list"] == {"argv": ["--format", "json"],
                                                        "schema": "steward.validations/0.1"}
    assert interface["commands"]["validation show"]["schema"] == "steward.validations/0.1"
    assert interface["schema_files"]["steward.validation/0.1"] == "steward.validation-0.1.schema.json"
    # the record files match their published schema
    from steward.interface_schemas import SCHEMAS
    import tomllib

    for rel in (first, second, third):
        SCHEMAS["steward.validation-0.1.schema.json"].model_validate(tomllib.loads((root / rel).read_text()))


# ---------------------------------------------------------------- a contradicting outcome stays visible
def test_contradiction_stays_visible(cli, example):
    first, second, third = _records(cli, example, "toy-expression-benchmark")
    code, report = cli.check(example, "validation")
    r90 = one(report, "R-90")
    assert r90["status"] == "INCOMPLETE"
    assert {"R-90.contradicts", "R-90.paper_states_contradicted"} <= codes(r90)
    assert next(d for d in r90["details"] if d["code"] == "R-90.contradicts")["value"] == "VAL-002"
    from steward.models import ADVISORY

    assert "R-90" in ADVISORY  # advisory: the default gate does not require it; a named gate may

    def stage():
        code, out, err = cli("path", "--repo", example, "--format", "json")
        assert code == 0 and not err, err
        return next(s for s in _valid(json.loads(out))["stages"] if s["id"] == "validation")

    v = stage()
    assert v["state"] == "INCOMPLETE" and [c["path"] for c in v["contradictions"]] == [second]
    assert "R-90" in [r["id"] for r in v["rules"]]
    listed = json.loads(cli("validation", "list", "--repo", example, "--format", "json")[1])
    assert [c["path"] for c in v["contradictions"]] == [r["path"] for r in listed["records"]
                                                        if r["id"] in listed["contradictions"]]
    # a later supporting record does not hide the contradiction; only a record that supersedes it does
    _new(cli, example, "--claim", "The value n_donors holds in an independent cohort.", "--value",
         "n_donors", "--study", "expr-clf", "--kind", "replication", "--accession", "GSE00001",
         "--outcome", "supports", "--by", "A. Scientist", "--dated", "2026-11-25")
    assert stage()["contradictions"] == v["contradictions"]
    # the paper says so: it names the record, so the flag clears; the contradiction is still listed
    edit(example, "paper/main.tex", "\\end{document}",
         "An orthogonal assay contradicts the donor count (validation VAL-002).\n\\end{document}")
    r90 = one(cli.check(example, "validation")[1], "R-90")
    assert "R-90.paper_states_contradicted" not in codes(r90) and "R-90.contradicts" in codes(r90)
    _new(cli, example, "--claim", "The value n_donors holds in an independent cohort.", "--value",
         "n_donors", "--study", "expr-clf", "--kind", "orthogonal_assay", "--evidence-file",
         "benchmarks/splits/test.txt", "--outcome", "inconclusive", "--supersedes", "VAL-002",
         "--by", "A. Scientist", "--dated", "2026-11-26")
    assert stage()["contradictions"] == []
    r90 = one(cli.check(example, "validation")[1], "R-90")
    assert r90["status"] == "PASS" and "R-90.contradicts" not in codes(r90)
    # the superseded contradiction is still on file, and still listed
    listed = json.loads(cli("validation", "list", "--repo", example, "--format", "json")[1])
    old = next(r for r in listed["records"] if r["id"] == "VAL-002")
    assert old["outcome"] == "contradicts" and old["superseded_by"] == ["VAL-005"]


def _claim_map(root, key="n_donors"):
    append(root, "steward.toml", '\n[evidence]\nclaims = "development/claims.toml"\n')
    append(root, "development/claims.toml",
           'schema = "steward.claims/0.1"\n[[claims]]\nid = "C1"\ntext = "Eight donors are held out."\n'
           f'value = 8\nvalue_key = "{key}"\n')


def test_contradiction_named_in_the_claim_map(cli, example):
    _claim_map(example)
    _study(cli, example, "expr-clf")
    _new(cli, example, "--claim", "Eight donors are held out.", "--claim-map", "C1", "--study", "expr-clf",
         "--kind", "replication", "--evidence-file", "benchmarks/splits/test.txt", "--outcome", "contradicts",
         "--by", "A. Scientist", "--dated", "2026-11-20")
    report = cli.check(example, "evidence", "validation")[1]
    r40 = one(report, "R-40")
    named = [d for d in r40["details"] if d["code"] == "R-40.contradicted"]
    assert named == [{"code": "R-40.contradicted", "value": "C1", "path": "development/validation/VAL-001.toml",
                      "message": "validation VAL-001 contradicts this claim; see steward validation show"}]
    # the claim map's value key is in the paper's text: the paper still states it
    assert "R-90.paper_states_contradicted" in codes(one(report, "R-90"))


def test_claim_map_unchanged_without_validation_records(cli, example):
    _claim_map(example)
    r40 = one(cli.check(example, "evidence")[1], "R-40")
    assert "R-40.contradicted" not in codes(r40)
    assert one(cli.check(example, "validation")[1], "R-90")["status"] == "NOT_APPLICABLE"


# ---------------------------------------------------------------- the gate option
@pytest.mark.parametrize("legacy", [False, True])
def test_gate_requires_a_validation_past_planned(cli, example, monkeypatch, legacy):
    _claim_map(example)
    _study(cli, example, "expr-clf")
    if legacy:
        append(example, "steward.toml", '\n[validation]\nrequire_validated = true\n'
               '[gates.validated]\nrequire = ["R-01", "R-90"]\n')
    else:
        append(example, "steward.toml", '\n[gates.validated]\nrequire = ["R-01"]\nrequire_validated = true\n')
    append(example, "steward.toml", '\n[gates.relaxed]\nrequire = ["R-01", "R-90"]\nrequire_validated = false\n')
    monkeypatch.setenv("STEWARD_NO_REGISTRY", "1")
    monkeypatch.delenv("STEWARD_NO_DEPRECATION_NOTICE", raising=False)
    args = ("check", "--repo", example, "--format", "json", "--gate", "validated")
    code, out, err = cli(*args)
    assert code == 2
    notice = ("steward: [validation] require_validated is deprecated and will be removed in 2.0; "
              "use [gates.<name>] require_validated\n")
    assert err == (notice if legacy else "")
    report = json.loads(out)
    assert gate(report, "relaxed")["eligible"]
    if legacy:
        monkeypatch.setenv("STEWARD_NO_DEPRECATION_NOTICE", "1")
        quiet_code, quiet_out, quiet_err = cli(*args)
        assert (quiet_code, quiet_err) == (code, "")
        assert json.loads(quiet_out)["verdict"] == report["verdict"]
    r90 = one(report, "R-90")
    assert r90["status"] == "INCOMPLETE" and "R-90.claim_unvalidated" in codes(r90)
    assert not gate(report, "validated")["eligible"]
    _new(cli, example, "--claim", "Eight donors are held out.", "--claim-map", "C1", "--study", "expr-clf",
         "--kind", "replication", "--by", "A. Scientist", "--dated", "2026-11-20")
    report = cli.check(example, gate="validated")[1]
    assert not gate(report, "validated")["eligible"]  # planned is not enough
    _new(cli, example, "--claim", "Eight donors are held out.", "--claim-map", "C1", "--study", "expr-clf",
         "--kind", "replication", "--evidence-file", "benchmarks/splits/test.txt", "--outcome", "supports",
         "--supersedes", "VAL-001", "--by", "A. Scientist", "--dated", "2026-11-21")
    report = cli.check(example, gate="validated")[1]
    assert one(report, "R-90")["status"] == "PASS"
    assert gate(report, "validated")["eligible"]


def test_without_the_option_an_unvalidated_claim_is_listed_only(cli, example):
    _claim_map(example)
    _study(cli, example, "expr-clf")
    _new(cli, example, "--claim", "Eight donors are held out.", "--claim-map", "C1", "--study", "expr-clf",
         "--kind", "replication", "--by", "A. Scientist", "--dated", "2026-11-20")
    r90 = one(cli.check(example, "validation")[1], "R-90")
    assert r90["status"] == "PASS" and "R-90.claim_unvalidated" in codes(r90)


# ---------------------------------------------------------------- well formed, and what it names exists
def test_findings_for_malformed_records_and_missing_references(cli, example):
    _study(cli, example, "expr-clf")
    ok = _new(cli, example, "--claim", "The test split has eight donors.", "--value", "n_donors", "--study",
              "expr-clf", "--kind", "orthogonal_assay", "--evidence-file", "benchmarks/splits/test.txt",
              "--outcome", "supports", "--by", "A. Scientist", "--dated", "2026-11-20")
    assert one(cli.check(example, "validation")[1], "R-90")["status"] == "PASS"
    base = (example / ok).read_text()
    append(example, "development/validation/VAL-002.toml",
           base.replace('"VAL-001"', '"VAL-002"').replace('study = "expr-clf"', 'study = "no-such-study"'))
    append(example, "development/validation/VAL-003.toml",
           base.replace('"VAL-001"', '"VAL-003"').replace('value = "n_donors"', 'value = "no_such_key"'))
    append(example, "development/validation/VAL-004.toml",
           base.replace('"VAL-001"', '"VAL-004"').replace('outcome = "supports"', 'outcome = "maybe"'))
    append(example, "development/validation/VAL-005.toml", base)  # the id is not the file name's
    append(example, "development/validation/VAL-006.toml",
           base.replace('"VAL-001"', '"VAL-006"').replace('supersedes = ""', 'supersedes = "VAL-099"'))
    append(example, "development/validation/VAL-007.toml",
           base.replace('"VAL-001"', '"VAL-007"').replace('kind = "orthogonal_assay"', 'kind = "other"'))
    r90 = one(cli.check(example, "validation")[1], "R-90")
    assert r90["status"] == "FAIL"
    by = {}
    for d in r90["details"]:
        by.setdefault(d["code"], set()).add(d.get("path"))
    v = "development/validation/"
    assert by["R-90.study_missing"] == {v + "VAL-002.toml"}
    assert by["R-90.claim_missing"] == {v + "VAL-003.toml"}
    assert by["R-90.invalid"] == {v + "VAL-004.toml", v + "VAL-005.toml", v + "VAL-007.toml"}
    assert by["R-90.supersedes_unknown"] == {v + "VAL-006.toml"}
    # the evidence file changes after it was recorded
    append(example, "benchmarks/splits/test.txt", "D99_S1\n")
    r90 = one(cli.check(example, "validation")[1], "R-90")
    assert {d["path"] for d in r90["details"] if d["code"] == "R-90.evidence_changed"} >= {ok}
    doc = json.loads(cli("validation", "list", "--repo", example, "--format", "json")[1])
    assert [x["path"] for x in doc["invalid"]] == [v + f"VAL-00{i}.toml" for i in (4, 5, 7)]
    assert next(r for r in doc["records"] if r["id"] == "VAL-001")["evidence"]["state"] == "changed"
    code, _, err = cli("validation", "show", "VAL-004", "--repo", example)
    assert code == 65 and "outcome" in err


def test_paper_section_claims(cli, example):
    _study(cli, example, "expr-clf")
    heading = next(line for line in (example / "paper/main.tex").read_text().splitlines()
                   if line.startswith("\\section{"))
    section = heading[len("\\section{"):heading.index("}")]
    _new(cli, example, "--claim", "The split keeps donors apart.", "--paper", "main", "--section", section,
         "--study", "expr-clf", "--kind", "literature", "--doi", "10.5555/x", "--outcome", "contradicts",
         "--by", "A. Scientist", "--dated", "2026-11-20")
    _new(cli, example, "--claim", "Another.", "--paper", "main", "--section", "No such section",
         "--study", "expr-clf", "--kind", "literature", "--by", "A. Scientist", "--dated", "2026-11-21")
    r90 = one(cli.check(example, "validation")[1], "R-90")
    flagged = {(d["code"], d.get("value")) for d in r90["details"]}
    assert ("R-90.paper_states_contradicted", "VAL-001") in flagged and ("R-90.claim_missing", "VAL-002") in flagged
    assert cli("validation", "new", "--repo", example, "--claim", "x", "--paper", "main", "--study", "s",
               "--kind", "literature", "--by", "A")[0] == 64


# ---------------------------------------------------------------- new writes only the new record
def test_new_writes_one_file_and_never_overwrites(cli, example):
    before = sorted(p.relative_to(example).as_posix() for p in example.rglob("*") if p.is_file())
    rel = _new(cli, example, "--claim", "A claim.", "--value", "n_donors", "--study", "s", "--kind",
               "literature", "--by", "A. Scientist", "--dated", "2026-11-20")
    after = sorted(p.relative_to(example).as_posix() for p in example.rglob("*") if p.is_file())
    assert sorted(set(after) - set(before)) == [rel] and set(before) <= set(after)
    text = (example / rel).read_text()
    assert 'outcome = "planned"' in text and "planned = true" in text
    code, _, err = cli("validation", "new", "--repo", example, "--id", "VAL-001", "--claim", "B.", "--value", "x",
                       "--study", "s", "--kind", "literature", "--by", "A")
    assert code == 65 and "never overwritten" in err and (example / rel).read_text() == text
    code, _, err = cli("validation", "new", "--repo", example, "--claim", "B.", "--value", "x", "--study", "s",
                       "--kind", "literature", "--evidence-file", "no/such/file.txt", "--outcome", "supports",
                       "--by", "A")
    assert code == 65 and "missing" in err
    code, _, err = cli("validation", "new", "--repo", example, "--claim", "B.", "--value", "x", "--study", "s",
                       "--kind", "other", "--by", "A")
    assert code == 65 and "note" in err
    code, _, err = cli("validation", "new", "--repo", example, "--claim", "B.", "--value", "x", "--study", "s",
                       "--kind", "literature", "--outcome", "supports", "--by", "A")
    assert code == 65 and "evidence" in err
    code, _, err = cli("validation", "new", "--repo", example, "--claim", "B.", "--value", "x", "--study", "s",
                       "--kind", "literature", "--supersedes", "VAL-009", "--by", "A")
    assert code == 65 and "VAL-009" in err
    assert (example / "development/validation/VAL-002.toml").exists() is False
    assert cli("validation", "show", "VAL-404", "--repo", example)[0] == 65


# ---------------------------------------------------------------- superseded, never edited (the R-38 method)
@needs_git
def test_committed_record_edited_or_deleted_is_a_finding(cli, example):
    def git(*args):
        subprocess.run(["git", *args], cwd=example, check=True, capture_output=True,
                       env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org",
                            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org"})

    _study(cli, example, "expr-clf")
    rel = _new(cli, example, "--claim", "The test split has eight donors.", "--value", "n_donors", "--study",
               "expr-clf", "--kind", "orthogonal_assay", "--evidence-file", "benchmarks/splits/test.txt",
               "--outcome", "contradicts", "--by", "A. Scientist", "--dated", "2026-11-20")
    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "records")
    r90 = one(cli.check(example, "validation")[1], "R-90")
    assert not {"R-90.record_edited", "R-90.record_removed"} & codes(r90)
    path = example / rel
    original = path.read_text()
    path.write_text(original.replace('outcome = "contradicts"', 'outcome = "inconclusive"'))
    r90 = one(cli.check(example, "validation")[1], "R-90")
    assert r90["status"] == "FAIL" and "R-90.record_edited" in codes(r90)
    git("commit", "-q", "-am", "edit in place")
    path.write_text(original)  # restoring the bytes does not undo the edit in history
    r90 = one(cli.check(example, "validation")[1], "R-90")
    assert "R-90.record_edited" in codes(r90)
    git("reset", "-q", "--hard", "HEAD~1")
    path.unlink()
    r90 = one(cli.check(example, "validation")[1], "R-90")
    assert r90["status"] == "FAIL" and "R-90.record_removed" in codes(r90)
    git("commit", "-q", "-am", "delete")
    r90 = one(cli.check(example, "validation")[1], "R-90")  # no record left: the deletion is still found
    assert r90["status"] == "FAIL" and "R-90.record_removed" in codes(r90)


@pytest.mark.parametrize(("first_ref", "second_ref"), [
    (("--value", "n_donors"), ("--value", "n_samples")),
    (("--claim-map", "C1"), ("--claim-map", "C2")),
    (("--paper", "main", "--section", "Introduction"), ("--paper", "main", "--section", "Benchmark design")),
])
def test_AH1_wrong_claim_supersession_is_refused_and_ignored(cli, example, first_ref, second_ref):
    _claim_map(example)
    append(example, "development/claims.toml",
           '\n[[claims]]\nid = "C2"\ntext = "Samples are counted."\nvalue = 24\nvalue_key = "n_samples"\n')
    _study(cli, example, "expr-clf")
    common = ("--study", "expr-clf", "--kind", "replication", "--by", "Reviewer",
              "--evidence-file", "benchmarks/splits/test.txt")
    _new(cli, example, *common, *first_ref, "--claim", "First claim.", "--outcome", "contradicts",
         "--dated", "2026-11-28")
    first = one(cli.check(example, "validation")[1], "R-90")
    assert first["status"] == "INCOMPLETE" and "R-90.paper_states_contradicted" in codes(first)
    code, out, err = cli("validation", "new", "--repo", example, *common, *second_ref, "--claim", "Second claim.",
                         "--outcome", "supports", "--dated", "2026-11-29", "--supersedes", "VAL-001")
    assert (code, out) == (65, "")
    assert "VAL-001" in err and "different claim" in err
    assert not (example / "development/validation/VAL-002.toml").exists()

    path = _new(cli, example, *common, *second_ref, "--claim", "Second claim.", "--outcome", "supports",
                "--dated", "2026-11-29")
    edit(example, path, 'supersedes = ""', 'supersedes = "VAL-001"')
    r90 = one(cli.check(example, "validation")[1], "R-90")
    assert r90["status"] == "FAIL"
    detail = next(d for d in r90["details"] if d["code"] == "R-90.supersedes_claim_mismatch")
    assert (detail["path"], detail["value"]) == (path, "VAL-002")
    assert "R-90.paper_states_contradicted" in codes(r90)
    listed = json.loads(cli("validation", "list", "--repo", example, "--format", "json")[1])
    assert listed["contradictions"] == ["VAL-001"]
    assert listed["records"][1]["current"] and listed["records"][1]["superseded_by"] == []


def test_AH1_same_claim_supersession_uses_structured_identity(cli, example):
    _study(cli, example, "expr-clf")
    common = ("--study", "expr-clf", "--kind", "replication", "--by", "Reviewer",
              "--evidence-file", "benchmarks/splits/test.txt", "--paper", "main")
    _new(cli, example, *common, "--section", "Benchmark design", "--claim", "Original wording.",
         "--outcome", "contradicts", "--dated", "2026-11-28")
    _new(cli, example, *common, "--section", " BENCHMARK  DESIGN ", "--claim", "Updated wording.",
         "--outcome", "supports", "--dated", "2026-11-29", "--supersedes", "VAL-001")
    listed = json.loads(cli("validation", "list", "--repo", example, "--format", "json")[1])
    assert len(listed["claims"]) == 1
    assert listed["contradictions"] == [] and listed["records"][1]["superseded_by"] == ["VAL-002"]
    assert one(cli.check(example, "validation")[1], "R-90")["status"] == "PASS"


def test_AH9_gate_specific_results_resolve_blockers(cli, example):
    _claim_map(example)
    _study(cli, example, "expr-clf")
    _new(cli, example, "--claim", "Eight donors are held out.", "--value", "n_donors", "--study", "expr-clf",
         "--kind", "replication", "--by", "Reviewer", "--dated", "2026-11-29")
    append(example, "steward.toml", '\n[gates.relaxed]\nrequire = ["R-01", "R-90"]\n'
           '[gates.validated]\nrequire = ["R-01"]\nrequire_validated = true\n'
           '[gates.default]\nrequire = ["R-01"]\n')
    default_code, default = cli.check(example)
    named_code, named = cli.check(example, gate="validated")
    assert default_code == 0 and named_code == 2
    assert one(default, "R-90")["status"] == "PASS"
    strict = one(named, "R-90")
    assert strict["status"] == "INCOMPLETE"
    assert gate(default, "validated")["results"] == [strict]
    assert gate(named, "validated")["results"] == [strict]
    assert "results" not in gate(default, "relaxed")
    assert gate(named, "relaxed")["results"] == [one(default, "R-90")]
    for report in (_valid(default), _valid(named)):
        for g in report["verdict"]["gates"]:
            lookup = {(r["rule"], r["subject"]): r["status"]
                      for r in [*report["verdict"]["results"], *g.get("results", [])]}
            for b in g["blocking"]:
                assert lookup[b["rule"], b["subject"]] == b["status"]
