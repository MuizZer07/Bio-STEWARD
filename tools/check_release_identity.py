"""Check release metadata and public channel links against release_identity.toml.

    python tools/check_release_identity.py           # the candidate: versions, markers and channel links agree
    python tools/check_release_identity.py --final   # also: the release is dated, with no release-candidate wording

The PyPI page (docs/pypi.md) and the Marketplace page (editors/vscode/README.md) become the published descriptions,
so their version line is release-neutral ("Release 1.3.0.") and passes both before and after publication. --final
adds what only a release being published has: the 1.3.0 headings in CHANGELOG.md and editors/vscode/CHANGELOG.md
carry no "release candidate" wording, CITATION.cff's date-released matches the date in CHANGELOG.md's heading, and
README.md (the public repository's front page) names the release itself: the version badge and the status line say
`version`, never the previous release or a candidate (1.3.0 shipped a README naming 1.2.0; Muiz, 2026-12-18).
Between releases the README names `published_version`, the last public release.
"""
from __future__ import annotations

import argparse
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Channels a page does not list. The extension page linked no Open VSX listing in 1.2.0 and does not now.
NOT_LISTED = {"editors/vscode/README.md": {"open_vsx"}}


def _heading(text: str, version: str) -> str | None:
    match = re.search(rf"^## {re.escape(version)}\b.*$", text, re.MULTILINE)
    return match.group(0) if match else None


def final_problems(root: Path, version: str) -> list[str]:
    found = []
    dates = {}
    for name in ("CHANGELOG.md", "editors/vscode/CHANGELOG.md"):
        heading = _heading((root / name).read_text(), version)
        if heading is None:
            found.append(f"{name}: no {version} heading")
            continue
        if re.search(r"release candidate|\(candidate\)", heading, re.IGNORECASE):
            found.append(f"{name}: the {version} heading still says release candidate")
        date = re.match(rf"## {re.escape(version)} \((\d{{4}}-\d{{2}}-\d{{2}})\)", heading)
        if date:
            dates[name] = date.group(1)
        elif name == "CHANGELOG.md":
            found.append(f"{name}: the {version} heading has no release date (## {version} (YYYY-MM-DD))")
    readme = (root / "README.md").read_text()
    if f"badge/version-{version}%20stable" not in readme:
        found.append(f"README.md: the version badge does not name {version} (the public front page of this release)")
    if f"latest release `v{version}`" not in readme:
        found.append(f"README.md: the status line does not say latest release `v{version}`")
    if re.search(r"candidate under review|release candidate", readme, re.IGNORECASE):
        found.append("README.md: still calls a release a candidate")
    released = re.search(r"^date-released:\s*['\"]?(\d{4}-\d{2}-\d{2})['\"]?\s*$",
                         (root / "CITATION.cff").read_text(), re.MULTILINE)
    if not released:
        found.append("CITATION.cff: no date-released")
    elif "CHANGELOG.md" in dates and released.group(1) != dates["CHANGELOG.md"]:
        found.append(f"CITATION.cff: date-released {released.group(1)} differs from CHANGELOG.md's "
                     f"{dates['CHANGELOG.md']}")
    return found


def problems(root: Path = ROOT, final: bool = False) -> list[str]:
    identity = tomllib.loads((root / "release_identity.toml").read_text())
    version, published = identity["version"], identity["published_version"]
    channels = identity["channels"]
    pyproject = tomllib.loads((root / "pyproject.toml").read_text())["project"]
    editor = json.loads((root / "editors/vscode/package.json").read_text())
    lock = json.loads((root / "editors/vscode/package-lock.json").read_text())
    plugin = json.loads((root / "plugin/.claude-plugin/plugin.json").read_text())
    found = []
    for name, observed in {"pyproject.toml": pyproject["version"], "extension": editor["version"],
                           "extension lock": lock["version"], "extension lock root": lock["packages"][""]["version"],
                           "CLI tested version": editor["bioSteward"]["testedWithCli"], "plugin": plugin["version"]}.items():
        if observed != version:
            found.append(f"{name}: expected {version}, found {observed}")
    for name, marker in {"src/steward/__init__.py": f'__version__ = "{version}"',
                         "CITATION.cff": f"\nversion: {version}\n",
                         "docs/pypi.md": f"\nRelease {version}.\n", "editors/vscode/README.md": f"\nRelease {version}.\n",
                         "SECURITY.md": channels["github"] + "/security"}.items():
        if marker not in (root / name).read_text():
            found.append(f"{name}: missing or inconsistent version/channel marker")
    readme = (root / "README.md").read_text()
    # the release commit names the new version before it is published; between releases the last public one
    if not any(f"latest release `v{v}`" in readme for v in ({version} if final else {version, published})):
        found.append("README.md: missing or inconsistent version/channel marker")
    for name in ("docs/pypi.md", "editors/vscode/README.md"):
        if re.search(rf"release candidate|Release {re.escape(version)} candidate", (root / name).read_text(), re.IGNORECASE):
            found.append(f"{name}: becomes a published page; it must not call the release a candidate")
    for name in ("README.md", "docs/pypi.md", "editors/vscode/README.md", "CITATION.cff"):
        text = (root / name).read_text()
        for channel, url in channels.items():
            if channel in NOT_LISTED.get(name, ()):
                continue
            if channel == "doi" and url.removeprefix("https://doi.org/") in text:
                continue
            if url not in text:
                found.append(f"{name}: missing {channel} URL")
    if pyproject["keywords"] != identity["keywords"] or editor["keywords"] != identity["keywords"]:
        found.append("PyPI and extension keywords differ from release_identity.toml")
    if editor["bioSteward"]["minimumCli"] != identity["minimum_cli"]:
        found.append("extension minimum CLI differs from release_identity.toml")
    if final:
        found.extend(final_problems(root, version))
    return found


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--final", action="store_true",
                        help="also require a dated release: no candidate wording, CITATION date-released set")
    issues = problems(final=parser.parse_args().final)
    for issue in issues:
        print(issue)
    raise SystemExit(bool(issues))
