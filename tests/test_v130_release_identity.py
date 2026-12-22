"""1.3.0 release identity: versions, published-page wording and channel links agree (tools/check_release_identity.py).

The candidate passes the plain check; --final additionally needs a dated release with no candidate wording, which
the candidate does not have yet and a finalized copy does.
"""
import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "check_release_identity.py"
FILES = ("release_identity.toml", "pyproject.toml", "editors/vscode/package.json", "editors/vscode/package-lock.json",
         "plugin/.claude-plugin/plugin.json", "src/steward/__init__.py", "CITATION.cff", "README.md", "docs/pypi.md",
         "editors/vscode/README.md", "SECURITY.md", "CHANGELOG.md", "editors/vscode/CHANGELOG.md")


def _tool():
    spec = importlib.util.spec_from_file_location("check_release_identity", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _copy(tmp_path: Path) -> Path:
    for name in FILES:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / name, tmp_path / name)
    return tmp_path


def test_release_identity_check_passes_on_the_repository():
    r = subprocess.run([sys.executable, str(TOOL)], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_published_pages_use_release_neutral_wording(tmp_path):
    root = _copy(tmp_path)
    page = root / "docs" / "pypi.md"
    page.write_text(re.sub(r"^Release (\S+)\.$", r"Release candidate \1.", page.read_text(), count=1, flags=re.MULTILINE))
    found = _tool().problems(root)
    assert any(issue.startswith("docs/pypi.md") for issue in found), found


def _set_heading(root: Path, version: str, suffix: str) -> None:
    for name in ("CHANGELOG.md", "editors/vscode/CHANGELOG.md"):
        path = root / name
        path.write_text(re.sub(rf"^## {re.escape(version)}\b.*$", f"## {version} {suffix}", path.read_text(),
                               count=1, flags=re.MULTILINE))


def _set_released(root: Path, date: str) -> None:
    citation = root / "CITATION.cff"
    text = re.sub(r"^date-released:.*\n", "", citation.read_text(), flags=re.MULTILINE)
    citation.write_text(re.sub(r"^(version: .+)$", rf"\1\ndate-released: {date}", text, count=1, flags=re.MULTILINE))


def test_the_release_commit_may_name_its_version_before_it_is_published(tmp_path):
    tool = _tool()
    root = _copy(tmp_path)
    identity = root / "release_identity.toml"
    version = re.search(r'^version = "(.+)"$', identity.read_text(), re.MULTILINE).group(1)
    identity.write_text(re.sub(r'^published_version = ".*"$', 'published_version = "0.9.0"', identity.read_text(), flags=re.MULTILINE))
    assert tool.problems(root) == []
    readme = root / "README.md"
    readme.write_text(readme.read_text().replace(f"latest release `v{version}`", "latest release `v0.8.0`"))
    assert tool.problems(root) == ["README.md: missing or inconsistent version/channel marker"]


def test_final_needs_a_dated_release_matching_citation(tmp_path):
    tool = _tool()
    root = _copy(tmp_path)
    version = re.search(r'^version = "(.+)"$', (root / "release_identity.toml").read_text(), re.MULTILINE).group(1)
    _set_heading(root, version, "(release candidate)")
    found = tool.problems(root, final=True)
    assert "CHANGELOG.md: the 1.3.0 heading still says release candidate".replace("1.3.0", version) in found, found
    _set_heading(root, version, "(2026-12-20)")
    _set_released(root, "2026-12-21")
    found = tool.problems(root, final=True)
    assert found == ["CITATION.cff: date-released 2026-12-21 differs from CHANGELOG.md's 2026-12-20"], found
    _set_released(root, "2026-12-20")
    assert tool.problems(root, final=True) == []


def test_final_needs_the_readme_to_name_the_release(tmp_path):
    """1.3.0 shipped a README naming 1.2.0 as the latest release; --final now refuses that."""
    tool = _tool()
    root = _copy(tmp_path)
    identity = (root / "release_identity.toml").read_text()
    version = re.search(r'^version = "(.+)"$', identity, re.MULTILINE).group(1)
    _set_heading(root, version, "(2026-12-20)")
    _set_released(root, "2026-12-20")
    readme = root / "README.md"
    text = readme.read_text()
    readme.write_text(text.replace(f"version-{version}%20stable", "version-0.9.0%20stable")
                      .replace(f"latest release `v{version}`.**", "latest release `v0.9.0`.** Candidate under review."))
    (root / "release_identity.toml").write_text(re.sub(r'^published_version = ".*"$', 'published_version = "0.9.0"',
                                                       identity, count=1, flags=re.MULTILINE))
    found = tool.problems(root, final=True)
    assert any("version badge" in f for f in found), found
    assert any("status line" in f for f in found), found
    assert any("candidate" in f for f in found), found
    readme.write_text(text)
    assert tool.problems(root, final=True) == []

