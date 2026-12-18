"""v1.3.0 (STW-075, C3): R-79 accepts an undecided licence (NOASSERTION) for an internal project only."""

import zipfile

from conftest import codes, results
from test_v0120_features import xproj  # noqa: F401
from test_v0190_licence import MIT, _lock, _pkg

CFF_MIT = 'cff-version: 1.2.0\nmessage: "cite"\ntitle: "fixture"\nauthors:\n  - name: "A"\nlicense: MIT\n'


def _write_licence(root, declared="NOASSERTION", distribution="internal", extra=""):
    with open(root / "steward.toml", "a", encoding="utf-8") as f:
        f.write(f'\n[licence]\ndeclared = "{declared}"\ndistribution = "{distribution}"\nlockfile = "uv.lock"\n{extra}')
    _pkg(root, "goodlib", "1.0", "MIT")
    _lock(root, [("goodlib", "1.0")])


def _build_wheel(root):
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    with zipfile.ZipFile(dist / "fixture-1.0.0-py3-none-any.whl", "w") as z:
        z.writestr("fixture/__init__.py", "x = 1\n")


def _r(rep, rule):
    return results(rep, rule)[0]


def test_r79_noassertion_internal_is_not_fail(cli, xproj):
    (xproj / "CITATION.cff").write_text(CFF_MIT, encoding="utf-8")
    _write_licence(xproj, declared="NOASSERTION", distribution="internal")
    _, cfg_rep = cli.check(xproj, "config")
    assert _r(cfg_rep, "R-01")["status"] == "PASS"
    _, rep = cli.check(xproj, "licence")
    r79 = _r(rep, "R-79")
    assert r79["status"] == "NOT_APPLICABLE"
    assert r79["reason"] == "licence not chosen yet (declared NOASSERTION, distribution internal)"
    assert r79["details"] == []


def test_r79_noassertion_public_fails_with_same_details(cli, xproj):
    (xproj / "CITATION.cff").write_text(CFF_MIT, encoding="utf-8")
    _write_licence(xproj, declared="NOASSERTION", distribution="public")
    _, rep = cli.check(xproj, "licence")
    r79 = _r(rep, "R-79")
    assert r79["status"] == "FAIL"
    assert {"R-79.no_licence_file", "R-79.mismatch", "R-79.undecided"} <= codes(r79)
    mismatch = next(d for d in r79["details"] if d["code"] == "R-79.mismatch")
    assert mismatch["path"] == "CITATION.cff" and mismatch["value"] == "MIT"
    undecided = next(d for d in r79["details"] if d["code"] == "R-79.undecided")
    assert "chosen before distribution" in undecided["message"]


def test_r79_noassertion_network_fails_with_same_details(cli, xproj):
    (xproj / "CITATION.cff").write_text(CFF_MIT, encoding="utf-8")
    _write_licence(xproj, declared="NOASSERTION", distribution="network")
    _, rep = cli.check(xproj, "licence")
    r79 = _r(rep, "R-79")
    assert r79["status"] == "FAIL"
    assert {"R-79.no_licence_file", "R-79.mismatch", "R-79.undecided"} <= codes(r79)
    mismatch = next(d for d in r79["details"] if d["code"] == "R-79.mismatch")
    assert mismatch["path"] == "CITATION.cff" and mismatch["value"] == "MIT"
    undecided = next(d for d in r79["details"] if d["code"] == "R-79.undecided")
    assert "chosen before distribution" in undecided["message"]


def test_release_audit_fails_noassertion_even_when_internal(cli, xproj):
    from steward import licence as li
    from steward.models import load_config

    (xproj / "CITATION.cff").write_text(CFF_MIT, encoding="utf-8")
    (xproj / "README.md").write_text("# fixture\n", encoding="utf-8")
    _write_licence(xproj, declared="NOASSERTION", distribution="internal")
    with open(xproj / "steward.toml", "a", encoding="utf-8") as f:
        f.write("\n[release]\n")
    _build_wheel(xproj)

    code, out, err = cli("release", "audit")
    assert code == 1, (out, err)
    assert "REFUSED" in out and "licence_undecided" in out

    _, rel_rep = cli.check(xproj, "release")
    r42 = _r(rel_rep, "R-42")
    assert r42["status"] == "FAIL" and "R-42.licence_undecided" in codes(r42)

    mcode, _, merr = cli("release", "manifest", "--version", "1.0.0")
    assert mcode == 65 and "NOASSERTION" in merr

    cfg = load_config(xproj)
    files = {
        "CITATION.cff": CFF_MIT.encode("utf-8"),
        "uv.lock": (xproj / "uv.lock").read_bytes(),
    }
    findings = li.release_findings(xproj, cfg, files)
    assert any("NOASSERTION" in f for f in findings)
    assert any("no LICENSE file" in f for f in findings)
    assert any("CITATION.cff states MIT" in f for f in findings)

    # Even with a LICENSE file and notices present, NOASSERTION still fails the release gate.
    cli("licence", "notices", "--write")
    files_with_lic = {
        "LICENSE": MIT.encode("utf-8"),
        "uv.lock": (xproj / "uv.lock").read_bytes(),
        "THIRD_PARTY_NOTICES.md": (xproj / "THIRD_PARTY_NOTICES.md").read_bytes(),
    }
    findings2 = li.release_findings(xproj, cfg, files_with_lic)
    assert any("NOASSERTION" in f for f in findings2)


def test_existing_declared_licences_unchanged(cli, xproj):
    from steward import licence as li
    from steward.models import load_config

    (xproj / "LICENSE").write_text(MIT, encoding="utf-8")
    (xproj / "pyproject.toml").write_text('[project]\nname = "fixture"\nversion = "1.0.0"\nlicense = "MIT"\n', encoding="utf-8")
    (xproj / "CITATION.cff").write_text(CFF_MIT, encoding="utf-8")
    (xproj / "README.md").write_text("# fixture\n", encoding="utf-8")
    _write_licence(xproj, declared="MIT", distribution="public")
    with open(xproj / "steward.toml", "a", encoding="utf-8") as f:
        f.write("\n[release]\n")
    cli("licence", "notices", "--write")
    _build_wheel(xproj)

    _, rep = cli.check(xproj, "licence")
    assert _r(rep, "R-79")["status"] == "PASS"

    code, out, err = cli("release", "audit")
    assert code == 0, (out, err)

    cfg = load_config(xproj)
    files = {
        "LICENSE": MIT.encode("utf-8"),
        "pyproject.toml": (xproj / "pyproject.toml").read_bytes(),
        "CITATION.cff": CFF_MIT.encode("utf-8"),
        "uv.lock": (xproj / "uv.lock").read_bytes(),
        "THIRD_PARTY_NOTICES.md": (xproj / "THIRD_PARTY_NOTICES.md").read_bytes(),
    }
    assert li.release_findings(xproj, cfg, files) == []

    # A mismatch in CITATION.cff still fails R-79 as before.
    (xproj / "CITATION.cff").write_text(CFF_MIT.replace("MIT", "Apache-2.0"), encoding="utf-8")
    _, rep = cli.check(xproj, "licence")
    r79 = _r(rep, "R-79")
    assert r79["status"] == "FAIL" and "R-79.mismatch" in codes(r79)

    # NOASSERTION is not a valid SPDX licence expression inside a compound expression.
    (xproj / "steward.toml").write_text(
        (xproj / "steward.toml").read_text(encoding="utf-8").replace('declared = "MIT"', 'declared = "NOASSERTION OR MIT"'),
        encoding="utf-8",
    )
    _, rep = cli.check(xproj, "licence")
    r79 = _r(rep, "R-79")
    assert r79["status"] == "FAIL" and "R-79.declared_invalid" in codes(r79)
