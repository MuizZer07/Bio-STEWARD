"""Old review findings that a re-verification on 2026-12-30 found closed only in part (N3, P1, AE2, AE3, AE4, AF7)."""

import uuid

import pytest

from conftest import codes, one, results
from steward import authorize as az
from steward import hooks as hk
from steward import licence as li
from steward import records as rc
from test_authorize import repo, sh  # noqa: F401
from test_v0120_features import xproj  # noqa: F401
from test_v0180_records import _cfg, _llm


@pytest.fixture
def linked(repo, tmp_path):
    """A second checkout of a pinned repository (`git worktree add`)."""
    wt = tmp_path / "wt"
    sh(repo, "git", "worktree", "add", "-q", str(wt), "-b", "w")
    return wt


@pytest.mark.parametrize("drop_policy", [False, True])
def test_N3_a_linked_worktree_cannot_detach_the_pin(cli, linked, drop_policy):
    text = (linked / "steward.toml").read_text()
    old = text.split('repo_id = "')[1].split('"')[0]
    text = text.replace(old, str(uuid.uuid4())) + '\n[gates.quick]\nrequire = ["R-01"]\n'
    if drop_policy:
        text = text.replace('[policy]\nbaseline = "main"\n', "")
        assert "[policy]" not in text
    (linked / "steward.toml").write_text(text)
    code, rep = cli.check(linked, gate="quick")
    assert "R-33.repo_id_changed" in codes(one(rep, "R-33")) and code == 1
    assert not next(g for g in rep["verdict"]["gates"] if g["name"] == "quick")["eligible"]


def test_N3_the_pin_may_be_made_in_a_linked_worktree(cli, repo, linked, monkeypatch):
    monkeypatch.chdir(linked)
    assert cli("authorize", "pin")[0] == 0
    assert az.pin_for_checkout(repo) == az.pin_for_checkout(linked) is not None


def test_N3_another_repository_is_not_this_one(repo, tmp_path):
    other = tmp_path / "other"
    sh(tmp_path, "git", "clone", "-q", str(repo), str(other))
    assert az.pin_for_checkout(other) is None
    assert az.pin_for_checkout(tmp_path) is None  # not a repository at all


def test_P1_a_linked_worktree_refuses_an_unconfigured_tip(linked, capsys):
    base = sh(linked, "git", "rev-parse", "HEAD").strip()
    sh(linked, "git", "rm", "-q", "steward.toml")
    sh(linked, "git", "commit", "-qm", "no configuration")
    tip = sh(linked, "git", "rev-parse", "HEAD").strip()
    assert hk.run_pre_push(linked, "default", [], "skip", [f"refs/heads/w {tip} refs/heads/w {base}"]) == 1
    assert "pinned" in capsys.readouterr().err


@pytest.mark.parametrize("page", ["timeline", "exchange"])
def test_AE2_a_protected_term_in_a_title_is_refused(xproj, page):
    from steward import docsite
    from steward.models import load_config
    _cfg(xproj, f'\n[docs]\npublish = ["{page}"]\n\n[[terms]]\nname = "products"\nfile = "development/terms.txt"\n')
    (xproj / "development/terms.txt").write_text("secret_cohort\nA|B\n")
    if page == "timeline":
        (xproj / "development/milestones.toml").write_text(
            'schema = "steward.milestones/0.1"\n[[milestone]]\nid = "m1"\ntitle = "submit the secret_cohort paper"\ndue = 2027-01-31T00:00:00Z\n')
    else:
        (xproj / "exchange/outbox").mkdir(parents=True, exist_ok=True)
        (xproj / "exchange/outbox/AAA-REQ-009.md").write_text('+++\nid = "AAA-REQ-009"\nkind = "request"\ntitle = "the A|B data"\n+++\n')
    with pytest.raises(docsite.DocsError) as e:
        docsite.build_pages(xproj, load_config(xproj))
    assert "products" in str(e.value) and "secret_cohort" not in str(e.value)


@pytest.mark.parametrize("dates", [("2026-03-01", "2024-03-01"), ("2024-03-01", "2026-03-01")])
def test_AE3_two_dates_for_one_case_are_a_contradiction(cli, example, dates):
    _llm(example, [f"c1,{d},GSE1,test" for d in dates], [("m", "2025-12-31", "candidate")])
    cli("frozen", "record", "prompts", "--repo", example)
    r = results(cli.check(example, "benchmark")[1], "R-78")[0]
    assert r["status"] == "FAIL" and "R-78.id_conflict" in codes(r)


@pytest.mark.parametrize("a, b", [("किताब", "कुतुब"), ("दिल", "दाल"), ("ข่าว", "ขาว"), ("が", "か"), ("நிலம்", "நீலம்")])
def test_AE4_vowel_signs_and_tone_marks_are_part_of_the_word(a, b):
    assert rc.norm_title(a) != rc.norm_title(b) and rc.norm_title(a)


@pytest.mark.parametrize("a, b", [("Café", "cafe"), ("Ἀθήνα", "Αθηνα"), ("ё", "е"), ("كِتَاب", "كتاب"), ("שָׁלוֹם", "שלום"),
                                  ("naïve {T} cells", "naive t cells"), ("が", "か\u3099")])
def test_AE4_accents_and_optional_points_still_do_not_decide(a, b):
    assert rc.norm_title(a) == rc.norm_title(b) != ""


@pytest.mark.parametrize("text, rel", [("--requirem other.txt\n", "requirements.txt"), ("numpy==1.0\n--edit .\n", "requirements.txt"),
                                       ('{"lockfileVersion": 3, "packages": {}}\n', "package-lock.json"), ("???\n", "requirements.txt")])
def test_AF7_a_line_that_is_not_understood_is_not_an_empty_inventory(text, rel):
    with pytest.raises(ValueError):
        li.lock_packages(text, rel)


def test_AF7_what_pip_tools_and_uv_write_is_still_read():
    text = ("#\n# made by pip-compile\n--index-url https://example.org/simple\n-i https://example.org/simple\n--no-binary :all:\n--pre\n\n"
            "numpy==2.1.0 ; python_version >= \"3.8\" \\\n    --hash=sha256:aa \\\n    --hash=sha256:bb\n    # via pandas\npandas[test]==2.0\n")
    assert li.lock_packages(text, "requirements.txt") == [("numpy", "2.1.0"), ("pandas", "2.0")]
