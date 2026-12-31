"""1.8.0 (STW-103): each donor compared with themselves. The made-up table has 1,500 genes and five donors who differ a lot; the drug
raises 60 genes twofold and halves 40. Donors have numbers as names, and stand in another order on the two sides."""

import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest

from steward import recipes_r as rx
from steward import recipes_run as rr
from steward import study_go, study_paper
from test_v0120_features import xproj  # noqa: F401
from test_v180_recipes import fixed, stand_in, study  # noqa: F401

DATA = Path(__file__).parent / "fixtures/pairs"
SIX = '''groups.vehicle = ["v1", "v2", "v3"]
groups.treated = ["t2", "t3", "t1"]
donors.1 = ["v1", "t1"]
donors.2 = ["v2", "t2"]
donors.3 = ["t3", "v3"]'''
WHY = '\ndonors_why = "the paper says nothing about it"'


@pytest.fixture
def paired(study):  # noqa: F811
    p, table = study / "studies/s/claims.toml", study / "counts.tsv"
    old = table.read_bytes()
    table.write_text("gene\tv1\tv2\tv3\tt1\tt2\tt3\ng1\t1\t2\t3\t4\t5\t6\n")
    t = p.read_text().replace(hashlib.sha256(old).hexdigest(),
                              hashlib.sha256(table.read_bytes()).hexdigest())
    p.write_text(t.replace('groups.vehicle = ["a", "b"]\ngroups.treated = ["c", "d"]', SIX + WHY))
    return study


def _step(root):
    from steward.models import load_config

    return study_paper.check(root, load_config(root), "s")[0]


def test_a_plan_without_donors_is_the_same_as_before(cli, study):  # noqa: F811
    claims = _step(study)
    assert "donors" not in json.dumps(claims.model_dump(mode="json", exclude_defaults=True))
    step, recipe = claims.steps[0], rr.load("rnaseq-counts")
    job, _ = study_go._job(study, study, claims, step, recipe, claims.runs())
    assert "donors" not in job and rx.files(job, "t")["samples.tsv"].splitlines()[0] == "sample\tgroup"
    before = json.dumps([[s.id, s.groups, [c.model_dump() for c in s.comparisons], {k: i.sha256 for k, i in s.inputs.items()}] for s in claims.steps], sort_keys=True)
    assert study_go.samples_of(claims) == hashlib.sha256(before.encode()).hexdigest()


def test_the_donors_reach_the_recipe_the_person_and_the_page(cli, paired):
    fixed(cli)
    out = cli("study", "samples", "s")[1]
    assert "v1  donor 1" in out and "t3  donor 3" in out and "compared with themselves" in out
    assert "3 donors, each compared with themselves" in cli("study", "go", "s")[1]
    code, _, err = cli("study", "go", "s", "--yes", "me")
    assert code == 0, err
    job = json.loads(next((paired / ".steward/studies").rglob("genes/job.json")).read_text())
    assert job["donors"] == {"1": ["v1", "t1"], "2": ["v2", "t2"], "3": ["t3", "v3"]}
    assert rx.files(job, "t")["samples.tsv"].splitlines()[:2] == ["sample\tgroup\tdonor", "v1\tvehicle\td001"]
    res = json.loads(next((paired / "studies/s/results").glob("*.json")).read_text())
    assert cli("study", "page", "s")[0] == 0
    page = next((paired / "studies/s").rglob("page.md"), None) or next((paired / "studies/s").rglob("*.md"))
    assert "3 donors, each compared with themselves (the donor is in the model). Why: the paper says nothing" in page.read_text()
    assert "exchanged for half of the donors" in res["control_text"] and "on either side" not in res["control_text"]


def test_other_donors_need_another_look_at_the_samples(cli, paired):
    first = study_go.samples_of(_step(paired))
    p = paired / "studies/s/claims.toml"
    p.write_text(p.read_text().replace('donors.1 = ["v1", "t1"]\ndonors.2 = ["v2", "t2"]', 'donors.1 = ["v1", "t2"]\ndonors.2 = ["v2", "t1"]'))
    assert study_go.samples_of(_step(paired)) != first


def test_what_leaves_the_computer_names_the_donors_link_and_never_their_names(cli, paired):
    said, _ = study_go.summary(paired, _step(paired), "colab")
    assert "which samples share a donor" in said and "which samples share a donor" in rx.ways(None)
    job, _ = study_go._job(paired, paired, _step(paired), _step(paired).steps[0].model_copy(update={"donors": {"PATIENT-77": ["v1", "t1"], "PATIENT-78": ["v2", "t2"], "PATIENT-79": ["v3", "t3"]}}), rr.load("rnaseq-counts"), _step(paired).runs())
    assert not any("PATIENT" in text for text in rx.files(job, "t").values())


def test_a_paper_study_says_why_and_the_order_of_samples_does_not_count(cli, paired):
    p = paired / "studies/s/claims.toml"
    first = study_go.samples_of(_step(paired))
    p.write_text(p.read_text().replace('donors.1 = ["v1", "t1"]', 'donors.1 = ["t1", "v1"]'))
    assert study_go.samples_of(_step(paired)) == first
    p.write_text(p.read_text().replace(WHY, ""))
    code, out, err = cli("study", "claims", "s")
    assert code != 0 and "donors_why" in out + err


@pytest.mark.parametrize("old, new, want", [
    ('donors.3 = ["t3", "v3"]', 'donors.3 = ["t3", "v3"]\ndonors.4 = []', "4 has no sample"),
    ('donors.3 = ["t3", "v3"]', "", "nobody is named for t3, v3"),
    ('donors.3 = ["t3", "v3"]', 'donors.3 = ["t3", "v3", "x9"]', "x9 is in no group"),
    ('donors.3 = ["t3", "v3"]', 'donors.3 = ["t3", "v3", "v1"]', "stands twice"),
    ('donors.3 = ["t3", "v3"]', 'donors.3 = ["t3"]\ndonors.4 = ["v3"]', "is on one side only"),
    ('donors.2 = ["v2", "t2"]\ndonors.3 = ["t3", "v3"]', 'donors.2 = ["v2", "t2", "t3", "v3"]', "two samples to one side"),
    (SIX, 'groups.vehicle = ["v1", "v2"]\ngroups.treated = ["t1", "t2"]\ndonors.1 = ["v1", "t1"]\ndonors.2 = ["v2", "t2"]', "three donors or more"),
])
def test_donors_that_do_not_pair_are_refused(cli, paired, old, new, want):
    p = paired / "studies/s/claims.toml"
    assert old in p.read_text()
    p.write_text(p.read_text().replace(old, new))
    code, out, err = cli("study", "claims", "s")
    assert code != 0 and want in out + err


def _more(own):
    """A second cell type: with donors of its own, or the same ones."""
    from steward.study_paper import Step

    d = {n: [f"v{n}", f"t{n}"] for n in "123"}
    for n in "123":
        d.setdefault(f"x{n}" if own else n, []).extend([f"w{n}", f"u{n}"])
    return Step.model_validate({"id": "genes", "recipe": "rnaseq-counts", "groups": {"a": ["v1", "v2", "v3"], "b": ["t1", "t2", "t3"], "c": ["w1", "w2", "w3"], "d": ["u1", "u2", "u3"]},
                                "donors": d, "comparisons": [{"id": "one", "case": "b", "control": "a"}, {"id": "two", "case": "d", "control": "c"}]})


def test_one_model_needs_donors_that_link_all_groups(cli, paired):
    assert not study_go._samples(_more(True), rr.load("rnaseq-counts")) and not study_go._in_one_model(_more(True)) and study_go._in_one_model(_more(False))
    p = paired / "studies/s/claims.toml"
    t = p.read_text().replace(SIX, SIX + '\ngroups.w = ["w1", "w2", "w3"]\ngroups.u = ["u1", "u2", "u3"]\ndonors.x1 = ["w1", "u1"]\ndonors.x2 = ["w2", "u2"]\ndonors.x3 = ["w3", "u3"]')
    t = t.replace('comparisons = [{ id = "drug", case = "treated", control = "vehicle" }]', 'comparisons = [{ id = "drug", case = "treated", control = "vehicle" }, { id = "other", case = "u", control = "w" }]')
    (paired / "counts.tsv").write_text("gene\t" + "\t".join(f"{g}{n}" for g in "vtwu" for n in "123") + "\ng1" + "\t1" * 12 + "\n")
    sha = hashlib.sha256((paired / "counts.tsv").read_bytes()).hexdigest()
    p.write_text(re.sub(r'(path = "counts.tsv", sha256 = ")\w+', rf"\g<1>{sha}", t))
    code, out, err = cli("study", "claims", "s")
    assert code != 0 and "cannot tell donors and groups apart" in out + err and "left_out" in out + err
    p.write_text(p.read_text().replace('main = "one"\noptions = ["one", "two"]\nstated = false', 'main = "two"\noptions = ["two"]\nstated = false\nleft_out = "each cell type has its own donors"'))
    code, out, err = cli("study", "claims", "s")
    assert code == 0, out + err


def test_a_recipe_that_cannot_pair_says_so():
    step = _more(False).model_copy(update={"recipe": "array-two-groups"})
    assert any("cannot compare a donor with themselves" in x for x in study_go._donors(step, rr.load("array-two-groups")))


# ---------------------------------------------------------------- the real programs, where they are installed
def _job(donors):
    job = json.loads((DATA / "job.json").read_text())
    job["inputs"]["table"] = str(DATA / "counts.tsv")
    if not donors:
        job.pop("donors")
    return job


def test_python_finds_what_was_put_in_only_with_the_donors(tmp_path):
    env = rr.environment(rr.load("rnaseq-counts"))
    if not rr.is_ready(env):
        pytest.skip("the recipe's environment is not installed (steward recipes install)")
    got = {}
    for donors in (True, False):
        (tmp_path / "job.json").write_text(json.dumps(_job(donors)))
        subprocess.run(rr.command_line(rr.load("rnaseq-counts"), env, tmp_path / "job.json", tmp_path / "out.json"), check=True, capture_output=True)
        got[donors] = json.loads((tmp_path / "out.json").read_text())
    assert abs(got[True]["values"][0]["drug.up"] - 59) <= 1 and abs(got[True]["values"][0]["drug.down"] - 41) <= 1
    hits = {r["gene"] for r in got[True]["tables"]["drug.csv"] if r["adjusted_p"] is not None and r["adjusted_p"] < 0.05}
    assert len([g for g in hits if int(g[1:]) <= 100]) >= 90 and len([g for g in hits if int(g[1:]) > 100]) <= 9
    assert sum(got[False]["values"][0].values()) <= 2
    assert len(got[True]["control"]) == 10 and max(got[True]["control"]) <= 2 and "10 different exchanges" in " ".join(got[True]["notes"])


def test_r_agrees(tmp_path):
    env = rx.environment()
    if env is None or not rx.is_ready(env):
        pytest.skip("our R is not installed (steward recipes install rnaseq-counts --r)")
    job = _job(True)
    for name, text in rx.files(job, job["inputs"]["table"]).items():
        (tmp_path / name).write_text(text)
    command, setting = rx.program("install")
    subprocess.run([*command, str(rx.script()), str(tmp_path)], env=setting, check=True, capture_output=True)
    out = rx.read_output(tmp_path, job)
    assert abs(out["values"][0]["drug.up"] - 59) <= 2 and abs(out["values"][0]["drug.down"] - 38) <= 2
    assert len(out["control"]) == 10 and max(out["control"]) <= 2 and "each compared with themselves" in " ".join(out["notes"])
