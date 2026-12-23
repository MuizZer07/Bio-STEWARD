"""1.3 sprint 1 (PLAN_v1.3.0_sprints §4.1 – §4.2): Node 24 actions pinned by digest; the Marketplace by hand upload."""

import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).parents[1]
WF = REPO / ".github" / "workflows"
# The first major of each action that runs on Node 24 (the v1.2.0 run flagged the Node 20 ones).
NODE24_MAJOR = {"actions/checkout": 5, "actions/setup-python": 6, "actions/setup-node": 5,
                "actions/upload-artifact": 5, "actions/download-artifact": 5, "astral-sh/setup-uv": 7,
                "Azure/login": 3}

pytestmark = pytest.mark.skipif(not WF.is_dir(), reason="the source distribution excludes GitHub workflows")


def _load(name):
    # PyYAML reads the key `on` as True
    return yaml.safe_load((WF / name).read_text())


def test_every_action_is_pinned_by_digest_and_runs_on_node24():
    for path in sorted(WF.glob("*.yml")):
        for m in re.finditer(r"uses:\s*([\w.-]+/[\w.-]+)@(\S+)(?:\s*#\s*v(\d+)[\d.]*)?", path.read_text()):
            action, ref, major = m.group(1), m.group(2), m.group(3)
            assert re.fullmatch(r"[0-9a-f]{40}", ref), (path.name, action, ref)
            assert major, (path.name, action, "the pin needs a '# vX.Y.Z' comment")
            if action in NODE24_MAJOR:
                assert int(major) >= NODE24_MAJOR[action], (path.name, action, major)


def test_marketplace_job_runs_only_when_automated_and_is_otherwise_skipped():
    jobs = _load("publish.yml")["jobs"]
    assert "vars.MARKETPLACE_AUTOMATED == 'true'" in jobs["publish-marketplace"]["if"]
    # PyPI and Open VSX stay automated
    assert "MARKETPLACE_AUTOMATED" not in jobs["publish-pypi"]["if"]
    assert "MARKETPLACE_AUTOMATED" not in jobs["publish-openvsx"]["if"]
    # a skipped Marketplace job still lets the Release get its assets
    text = str(jobs["attach-cuts"])  # 1.5.0: the app packages are offered only once their package is on PyPI
    assert "publish-cuts" in jobs["attach-cuts"]["needs"] and "steward-cuts.mcpb" in text and "steward-cuts" not in str(jobs["attach"])
    assert "needs.publish-marketplace.result == 'skipped'" in jobs["attach"]["if"]


def test_verify_listings_is_manual_read_only_and_checks_all_three():
    wf = _load("verify-listings.yml")
    on = wf.get("on", wf.get(True))
    assert set(on) == {"workflow_dispatch"}
    assert set(on["workflow_dispatch"]["inputs"]) == {"cli-version", "extension-version"}
    assert wf["permissions"] == {} and wf["jobs"]["verify"]["permissions"] == {}
    run = wf["jobs"]["verify"]["steps"][0]["run"]
    for listing in ("pypi.org", "open-vsx.org", "marketplace.visualstudio.com"):
        assert listing in run
    assert "secrets." not in (WF / "verify-listings.yml").read_text()


# ---- the CI preview: any commit through the release scans, to a non-release branch, no tag (§4.1 step 3)
import subprocess  # noqa: E402

from test_v0120_features import gsh, xproj  # noqa: E402, F401
from test_v0190_publish import _dev  # noqa: E402


def _preview_commit(xproj):
    (xproj / "src/new.py").write_text("print('unreleased')\n")
    with open(xproj / "CHANGELOG.md", "a") as f:
        f.write("\n## Unreleased\n- Work for ABC-REQ-031.\n")
    gsh(xproj, "git", "add", "-A")
    gsh(xproj, "git", "commit", "-qm", "unreleased work")
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=xproj, capture_output=True, text=True).stdout.strip()


@pytest.mark.usefixtures("confirm_release")
def test_preview_exports_a_non_tag_commit_with_the_release_redaction(cli, xproj, tmp_path):
    from steward import publish as pb
    from steward.models import load_config

    _dev(xproj, tmp_path)
    sha = _preview_commit(xproj)
    got, files, removed, findings = pb.build_commit(xproj, load_config(xproj), "HEAD")
    assert got == sha and findings == [] and "src/new.py" in files
    assert "development/DECISIONS.md" not in files
    assert b"ABC-REQ-031" not in files["CHANGELOG.md"] and removed >= 1
    code, out, err = cli("release", "preview", "HEAD", "--out", str(tmp_path / "exp"))
    assert code == 0 and (tmp_path / "exp/src/new.py").is_file(), err
    assert not (tmp_path / "exp/development").exists()


@pytest.mark.usefixtures("confirm_release")
def test_preview_refuses_a_private_term_like_a_release(cli, xproj, tmp_path):
    (xproj / "development").mkdir(exist_ok=True)
    (xproj / "development/terms.txt").write_text("Zebrafinch\n")
    with open(xproj / "steward.toml", "a") as f:
        f.write('\n[[terms]]\nname = "products"\nfile = "development/terms.txt"\n')
    _dev(xproj, tmp_path)
    (xproj / "src/leak.py").write_text("# for the Zebrafinch pipeline\n")
    gsh(xproj, "git", "add", "-A")
    gsh(xproj, "git", "commit", "-qm", "x")
    code, out, err = cli("release", "preview", "HEAD", "--out", str(tmp_path / "exp"))
    assert code == 65 and "REFUSED  src/leak.py:1: term list products:1" in out and "Zebrafinch" not in out + err
    assert not (tmp_path / "exp").exists()


@pytest.mark.usefixtures("confirm_release")
def test_preview_push_lands_only_on_the_preview_branch_with_no_tag(xproj, tmp_path):
    from steward import publish as pb
    from steward.models import load_config

    pub = _dev(xproj, tmp_path)
    _preview_commit(xproj)
    cfg = load_config(xproj)
    with pytest.raises(pb.PublishError, match="not confirmed"):
        pb.preview(xproj, cfg, "HEAD", push=True, confirm_branch=None)
    res = pb.preview(xproj, cfg, "HEAD", push=True, confirm_branch="ci-preview")
    assert res["pushed"] and res["findings"] == []
    refs = subprocess.run(["git", "for-each-ref", "--format=%(refname)"], cwd=pub, capture_output=True,
                          text=True).stdout.split()
    assert refs == ["refs/heads/ci-preview"]  # no tag, release branch untouched
    tree = subprocess.run(["git", "ls-tree", "-r", "--name-only", "ci-preview"], cwd=pub, capture_output=True,
                          text=True).stdout.split()
    assert "src/new.py" in tree and not any(p.startswith("development/") for p in tree)
    parents = subprocess.run(["git", "rev-list", "--parents", "-n", "1", "ci-preview"], cwd=pub, capture_output=True,
                             text=True).stdout.split()
    assert len(parents) == 1  # one parentless commit: no development history
    assert not (xproj / ".steward/publish").exists()  # the release staging clone is not touched


@pytest.mark.usefixtures("confirm_release")
@pytest.mark.parametrize("branch", ["main", "master", "v1.3.0", "1.3", "refs/heads/x", "a..b", "-f", "CI", ""])
def test_preview_refuses_release_and_odd_branch_names(xproj, tmp_path, branch):
    from steward import publish as pb
    from steward.models import load_config

    _dev(xproj, tmp_path)
    with pytest.raises(pb.PublishError, match="refused"):
        pb.preview(xproj, load_config(xproj), "HEAD", branch=branch)


def test_preview_push_from_the_cli_needs_a_signature_also_at_a_terminal(cli, xproj, tmp_path, monkeypatch):
    """1.6.0: a program can answer a question at a terminal, so none is asked; no [policy] is a refusal, not a way round."""
    pub = _dev(xproj, tmp_path)
    monkeypatch.setattr("sys.stdin", type("T", (), {"isatty": lambda s: True, "readline": lambda s: "ci-preview\n"})())
    monkeypatch.setattr("builtins.input", lambda *a: "ci-preview")
    code, out, err = cli("release", "preview", "HEAD", "--push")
    assert code != 0 and "release authorization refused" in err and "authorize prepare release.preview" in err
    assert subprocess.run(["git", "for-each-ref"], cwd=pub, capture_output=True, text=True).stdout == ""


@pytest.mark.usefixtures("confirm_release")
@pytest.mark.parametrize("ref", ["-n", "HEAD --all", "no-such-ref"])
def test_preview_refuses_options_and_unknown_refs(xproj, tmp_path, ref):
    from steward import publish as pb
    from steward.models import load_config

    _dev(xproj, tmp_path)
    with pytest.raises(pb.PublishError):
        pb.preview(xproj, load_config(xproj), ref)
