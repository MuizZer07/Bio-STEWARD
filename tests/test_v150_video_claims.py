"""1.5.0 slice 2: R-17 video.claims and R-19 video.labels (RELEASE_v1.5.0_SPEC sections 3, 5 and 8). Synthetic only."""

import json
import re

import pytest

from conftest import append

HEAD = '''schema = "steward.video/0.1"
purpose = "public-communication"
audience = "public"
stage = "development"
stage_source = "confirmed"
duration_s = 60
'''


def scene(sid="s1", start=0, representation="data", tail='claims = ["c1"]'):
    return (f'\n[[scenes]]\nid = "{sid}"\nstart_s = {start}\nend_s = {start + 5}\n'
            f'representation = "{representation}"\n{tail}\n')


def claim(status="preliminary", sources='["value:n_donors"]', origin="own", extra=""):
    src = f"sources = {sources}\n" if sources else ""
    return f'\n[[claims]]\nid = "c1"\ntext = "A result"\norigin = "{origin}"\nstatus = "{status}"\n{src}{extra}\n'


@pytest.fixture
def check(cli, example):
    append(example, "steward.toml", '\n[video.demo]\ndir = "videos/demo"\npaper = "main"\n')
    (example / "videos/demo").mkdir(parents=True)

    def run(plan, rule="R-17", *args):
        (example / "videos/demo/video.toml").write_text(plan, encoding="utf-8")
        rep = json.loads(cli("check", *(args or ("--rule", rule)), "--format", "json", "--repo", example)[1])["verdict"]
        r, = [r for r in rep["results"] if r["rule"] == rule]
        return r["status"], {d.get("code") for d in r["details"]}, r
    run.root = example
    return run


# ---------------------------------------------------------------- R-17
def test_v150_claims_claim_with_value_source(check):
    assert check(HEAD + scene() + claim())[0] == "PASS"


@pytest.mark.parametrize("sources", ['["contract:expr-clf"]', '["cite:exampleA2025"]', '["doi:10.1234/abc"]', '["pmid:123"]',
                                     '["arxiv:2401.01234"]'])
def test_v150_claims_each_kind_of_source(check, sources):
    assert check(HEAD + scene() + claim(sources=sources))[0] == "PASS"
    assert check(HEAD + scene() + claim(sources=sources), "R-17", "video")[0] == "PASS"  # an area check loads what it needs


@pytest.mark.parametrize("sources", ['["value:nope"]', '["contract:nope"]', '["cite:nope"]', '["claim:nope"]',
                                     '["value:n_donors", "cite:nope"]'])
def test_v150_claims_claim_source_missing(check, sources):
    status, codes, _ = check(HEAD + scene() + claim(sources=sources))
    assert status == "FAIL" and "R-17.source_missing" in codes


@pytest.mark.parametrize("sources", ['["doi:not-a-doi"]', '["pmid:0x1"]', '["arxiv:zzz"]'])
def test_v150_claims_malformed_identifier(check, sources):
    status, codes, _ = check(HEAD + scene() + claim(sources=sources))
    assert status == "FAIL" and "R-17.source_malformed" in codes


def test_v150_claims_cited_at_concept_stage(check):
    """The ceiling is for the video's own claims; somebody else's published result may be told at any stage."""
    head = HEAD.replace('"development"', '"concept"')
    assert check(head + scene() + claim("published", '["doi:10.1234/abc"]', "cited"))[0] == "PASS"
    status, codes, _ = check(head + scene() + claim("published", '["value:n_donors"]', "cited"))
    assert status == "INCOMPLETE" and "R-17.cited_without_citation" in codes


def test_v150_claims_illustrative_scene_published_claim(check):
    plan = HEAD + scene(representation="illustrative", tail='label = "Illustration"\nclaims = ["c1"]')
    assert check(plan + claim("published", '["doi:10.1234/abc"]', "cited"))[0] == "PASS"


def test_v150_claims_above_the_ceiling(check):
    status, codes, _ = check(HEAD + scene() + claim("validated", ""))
    assert status == "FAIL" and "R-17.overstatement" in codes
    status, codes, _ = check(HEAD + scene() + claim("validated", "", extra='no_source_reason = "none"'))
    assert status == "FAIL" and "R-17.overstatement" in codes  # a reason is not evidence
    status, codes, _ = check(HEAD + scene() + claim("validated"))
    assert status == "INCOMPLETE" and "R-17.evidence_insufficient" in codes
    assert check(HEAD + scene() + claim("validated", '["contract:expr-clf", "value:n_donors"]'))[0] == "PASS"
    assert check(HEAD + scene() + claim("published"))[0] == "INCOMPLETE"
    assert check(HEAD + scene() + claim("published", '["doi:10.1234/abc"]'))[0] == "PASS"
    # a bibliography entry counts as a publication only when it carries an identifier
    assert check(HEAD + scene() + claim("published", '["cite:exampleA2025"]'))[0] == "INCOMPLETE"


def test_v150_claims_no_source(check):
    status, codes, _ = check(HEAD + scene() + claim(sources=""))
    assert status == "INCOMPLETE" and "R-17.no_source" in codes
    assert check(HEAD + scene() + claim(sources="", extra='no_source_reason = "A definition."'))[0] == "PASS"
    assert check(HEAD + scene() + claim(sources="", extra='no_source_reason = "TBD"'))[0] == "UNKNOWN"  # R-16: not a reason


def test_v150_claims_scene_without_claims_or_reason(check):
    status, codes, _ = check(HEAD + scene() + scene("s2", 5, tail="") + claim())
    assert status == "INCOMPLETE" and "R-17.scene_unlinked" in codes
    status, codes, _ = check(HEAD + scene(tail='claims = ["c1"]\nno_claims_reason = "None."') + claim())
    assert status == "INCOMPLETE" and "R-17.scene_both" in codes
    assert check(HEAD + scene(tail='no_claims_reason = "TBD"'))[0] == "UNKNOWN"  # R-16: not a reason
    assert check(HEAD + scene(tail='no_claims_reason = "A title card."'))[0] == "PASS"


def test_v150_claims_stage_not_confirmed(check):
    status, codes, _ = check(HEAD.replace('"confirmed"', '"proposed"') + scene() + claim())
    assert status == "UNKNOWN" and "R-17.stage_not_confirmed" in codes
    status, codes, _ = check(HEAD + scene() + claim("unknown"))
    assert status == "UNKNOWN" and "R-17.unknown_status" in codes


def test_v150_claims_no_scene_is_not_a_pass(check):
    assert check(HEAD)[0] == "INCOMPLETE" and check(HEAD, "R-19")[0] == "INCOMPLETE"


@pytest.mark.parametrize("where,source", [('value = "n_donors"', '["value:n_donors"]'),
                                          ('claim_map = "k1"', '["claim:k1"]'),
                                          ('value = "n_donors"', '["claim:k1"]'),
                                          ('claim_map = "k1"', '["value:n_donors"]')])
def test_v150_claims_claim_contradicted(check, where, source):
    root = check.root
    append(root, "steward.toml", '\n[evidence]\nclaims = "development/claims.toml"\n')
    (root / "development/claims.toml").write_text(
        'schema = "steward.claims/0.1"\n[[claims]]\nid = "k1"\ntext = "x"\nvalue = 24\nvalue_key = "n_donors"\n')
    plan = HEAD + scene() + claim(sources=source)
    assert check(plan)[0] == "PASS"
    d = root / "development/validation"
    d.mkdir()
    rec = ('schema = "steward.validation/0.1"\nid = "VAL-00N"\nstudy = "s"\nkind = "replication"\noutcome = "OUT"\n'
           f'dated = 2026-01-0N\nby = "T"\nSUP[claim]\ntext = "x"\n{where}\n[evidence]\ndoi = "10.1234/abc"\n')
    (d / "VAL-001.toml").write_text(rec.replace("0N", "01").replace("OUT", "contradicts").replace("SUP", ""))
    status, codes, r = check(plan)
    assert status == "FAIL" and "R-17.contradicted" in codes and "VAL-001" in json.dumps(r["details"])
    (d / "VAL-002.toml").write_text(rec.replace("0N", "02").replace("OUT", "supports").replace("SUP", 'supersedes = "VAL-001"\n'))
    assert check(plan)[0] == "PASS"  # only a current contradiction counts
    (d / "VAL-003.toml").write_text("not = [valid")
    status, codes, _ = check(plan)
    assert status == "UNKNOWN" and "R-17.validation_unreadable" in codes
    (d / "VAL-003.toml").unlink()
    (root / "development/claims.toml").write_text("broken = [")
    status, codes, _ = check(plan)  # VAL-001 is superseded: a broken map hides no contradiction of a value
    assert (status, "R-17.source_unreadable" in codes) == (("UNKNOWN", True) if "claim:" in source else ("PASS", False))
    if "claim_map" in where:
        (d / "VAL-002.toml").unlink()
        status, codes, _ = check(plan)
        assert status == "UNKNOWN" and codes & {"R-17.validation_unreadable", "R-17.source_unreadable"}


def test_v150_video_rules_agree_in_focused_area_and_full_checks(check):
    from test_v130_review_engine import _assert_parity

    plan = HEAD + scene() + claim("validated", '["contract:expr-clf", "value:n_donors"]')
    assert [check(plan, "R-17", *a)[0] for a in (("--rule", "R-17"), ("video",), ("--quiet",))] == ["PASS"] * 3
    _assert_parity(check.root)


def test_v150_claims_without_a_paper_reads_the_folders_own_records(check):
    root = check.root
    toml = root / "steward.toml"
    toml.write_text(toml.read_text().replace('dir = "videos/demo"\npaper = "main"\n', 'dir = "videos/demo"\n'))
    plan = HEAD + scene() + claim(sources='["value:n", "cite:k"]')
    assert check(plan)[0] == "FAIL"
    (root / "videos/demo/values.toml").write_text(
        'schema = "steward.values/0.1"\n[values.n]\nsource = "data/samples.csv"\ncount = "rows"\n')
    (root / "videos/demo/refs.bib").write_text("@article{k, title={T}, doi={10.1234/abc}}\n")
    assert check(plan)[0] == "PASS"
    (root / "videos/demo/values.toml").write_text("broken = [")
    status, codes, _ = check(plan)
    assert status == "UNKNOWN" and "R-17.source_unreadable" in codes


# ---------------------------------------------------------------- R-19
LABELLED = ("illustrative", "invented-data", "prediction", "hypothetical", "fiction")


@pytest.mark.parametrize("representation", LABELLED)
def test_v150_labels_declared_and_missing(check, representation):
    tail = 'label = "What this is"\nclaims = ["c1"]'
    assert check(HEAD + scene(representation=representation, tail=tail) + claim(), "R-19")[0] == "PASS"
    for blank in ("", 'label = "  "\n', 'label = "TBD"\n'):
        status, codes, _ = check(HEAD + scene(representation=representation, tail=blank + 'claims = ["c1"]') + claim(), "R-19")
        assert status == "INCOMPLETE" and "R-19.label_missing" in codes
    status, _, _ = check(HEAD + scene(representation=representation) + claim(), "R-19", "video", "--final")
    assert status == "FAIL"
    append(check.root, "steward.toml", 'mode = "final"\n')
    assert check(HEAD + scene(representation=representation) + claim(), "R-19")[0] == "FAIL"


@pytest.mark.parametrize("representation", ["footage", "data"])
def test_v150_labels_not_needed(check, representation):
    assert check(HEAD + scene(representation=representation) + claim(), "R-19")[0] == "PASS"


def test_v150_a_broken_plan_is_reported_once(check):
    assert check("broken = [")[0] == "UNKNOWN" and check("broken = [", "R-19")[0] == "UNKNOWN"
    assert check("broken = [", "R-16")[0] == "FAIL"


def test_v150_video_plan_lists_what_the_scenes_lack(cli, check):
    check(HEAD + scene(representation="fiction", tail=""))
    code, out, _ = cli("video", "plan", "--repo", check.root)
    assert code == 2 and re.search(r"unfinished: s1: .*claims", out) and re.search(r"unfinished: s1: .*label", out)


def test_v150_general_content_has_no_stage_and_no_own_results(cli, tmp_path):
    import json

    r = tmp_path / "g"
    r.mkdir()
    cli("init", "--video", "s", "--repo", r)
    p = r / "videos/s/video.toml"
    plan = '''schema = "steward.video/0.1"
purpose = "public-communication"
audience = "public"
content = "general"
%sduration_s = 9

[[scenes]]
id = "a"
start_s = 0
end_s = 9
narration = "Once upon a time."
representation = "fiction"
label = "A story"
claims = ["c"]

[[claims]]
id = "c"
text = "Penicillin came from a mould"
origin = "%s"
status = "published"
sources = ["%s"]
'''

    def codes(stage, origin, source):
        p.write_text(plan % (stage, origin, source))
        out = json.loads(cli("check", "video", "--format", "json", "--repo", r)[1])
        return {d["code"] for x in out["verdict"]["results"] if x["rule"] in ("R-16", "R-17") for d in x.get("details", []) if d.get("code")}

    assert codes("", "cited", "https://example.org/a") == set()
    assert "R-16.general_with_stage" in codes('stage = "completed"\n', "cited", "https://example.org/a")
    assert "R-17.general_with_results" in codes("", "own", "value:x")
    assert "R-17.general_with_results" in codes("", "own", "https://example.org/a")  # any address made it pass before
    plan = plan.replace('"Once upon a time."', '"It was {v:n}."')
    assert "R-17.general_with_results" in codes("", "cited", "https://example.org/a")
    plan = plan.replace('"It was {v:n}."', '"Once upon a time."')
    p.write_text((plan % ("", "cited", "https://example.org/a")).replace('content = "general"', 'stage = "completed"\nstage_source = "confirmed"'))
    assert "R-17.cited_without_citation" in cli("check", "video", "--format", "json", "--repo", r)[1]
    p.write_text(plan % ("", "cited", "https://example.org/a"))
    code, out, _ = cli("video", "plan", "--repo", r)
    assert code == 0 and "general content" in out and "CONFIRMED" not in out
