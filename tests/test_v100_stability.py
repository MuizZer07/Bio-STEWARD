"""1.0.0 (C02): the stability files: the classifier, the upgrade guide, the README, and the guide's check.

The check runs here, in the test suite; the hook into tools/check_docs.py is left to the master (the task record)."""

import tomllib
from pathlib import Path

from steward import deprecations
from steward.deprecations import guide_problems

REPO = Path(__file__).parents[1]
GUIDE = REPO / deprecations.UPGRADE_GUIDE


def test_the_package_is_classified_production_stable():
    classifiers = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["classifiers"]
    assert "Development Status :: 5 - Production/Stable" in classifiers
    assert not any(c.startswith("Development Status :: 4") for c in classifiers)


def test_the_registry_holds_the_two_forms_the_specification_names():
    forms = [d.form for d in deprecations.DEPRECATED_FORMS]
    assert "--json" in forms and "[validation] require_validated" in forms
    assert len(forms) == len(set(forms))
    for d in deprecations.DEPRECATED_FORMS:
        assert d.kind in {"option", "setting"} and d.replacement and d.replacement != d.form
        assert (d.deprecated_in, d.removed_in) == ("1.0", "2.0")


def test_the_upgrade_guide_names_every_form_its_replacement_and_the_silencer():
    assert guide_problems(GUIDE) == []
    text = GUIDE.read_text()
    assert "STEWARD_NO_DEPRECATION_NOTICE=1" in text and "0.20" in text


def test_the_check_reports_a_form_the_guide_does_not_name(tmp_path, monkeypatch):
    guide = tmp_path / "guide.md"
    guide.write_text("Use `--format json`. Set `STEWARD_NO_DEPRECATION_NOTICE=1`.\n")
    found = guide_problems(guide)
    assert any("`--json`" in p for p in found) and any("`[validation] require_validated`" in p for p in found)
    assert not any("replacement for `--json`" in p for p in found)
    added = deprecations.DeprecatedForm(form="--old", kind="option", replacement="--new")
    monkeypatch.setattr(deprecations, "DEPRECATED_FORMS", (added, *deprecations.DEPRECATED_FORMS))
    found = guide_problems(GUIDE)
    assert found == ["docs/upgrading-to-1.0.md: does not name the deprecated option `--old`",
                     "docs/upgrading-to-1.0.md: does not name `--new`, the replacement for `--old`"]


def test_the_check_reports_a_missing_guide_and_a_missing_silencer(tmp_path):
    assert guide_problems(tmp_path / "none.md")[0].endswith("must name the 2 deprecated forms")
    guide = tmp_path / "guide.md"
    guide.write_text("`--json` `--format json` `[validation] require_validated` `[gates.<name>] require_validated = true`\n")
    assert guide_problems(guide) == [
        "docs/upgrading-to-1.0.md: does not say how to silence the notice (`STEWARD_NO_DEPRECATION_NOTICE=1`)"]


def test_the_readme_says_stable_and_links_the_promises():
    text = (REPO / "README.md").read_text()
    section = text.split("## 🔒 What 1.0 promises")[1].split("\n## ")[0]
    assert "**stable**" in section and "(docs/stability.md)" in section and "(docs/upgrading-to-1.0.md)" in section
    assert "Status: stable" in text and "Status: beta" not in text
    assert (REPO / "docs/stability.md").is_file()


def test_the_guide_and_the_stability_page_are_in_the_navigation():
    nav = (REPO / "mkdocs.yml").read_text()
    assert "Upgrade to 1.0: upgrading-to-1.0.md" in nav and "What 1.0 promises: stability.md" in nav
