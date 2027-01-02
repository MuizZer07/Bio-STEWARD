#!/usr/bin/env python3
"""Steward Cuts for the apps, from one skill and one small server.

    python tools/build_cuts_apps.py                 # write cuts-plugin/, cuts-directory/ and the package's guide
    python tools/build_cuts_apps.py --check         # exit 1 when they differ from skills/steward-cuts and the version
    python tools/build_cuts_apps.py --lock          # first pin the packages of cuts-directory/ anew (needs uv and the network)
    python tools/build_cuts_apps.py --out DIR       # also steward-cuts.mcpb (Claude chat) and steward-cuts-skill.zip (upload)

Nothing heavy is inside: each app starts the published package `bio-steward-cuts` with uv, which fetches it on the first start.
cuts-directory/ is the same plugin in the form that Claude's plugin directory checks: every package is pinned by hash in uv.lock.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SKILL, GUIDE, OUT = ROOT / "skills/steward-cuts", ROOT / "steward-cuts/src/steward_cuts/guide", ROOT / "cuts-plugin"
DIRECTORY = ROOT / "cuts-directory"
README, ICON, PRIVACY = ROOT / "tools/cuts-directory-README.md", ROOT / "docs/assets/logo-1024.png", "https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/steward-cuts-privacy.md"
INSTALL = 'install it after their yes: the command\n(`uv tool install --with-executables-from bio-steward-cuts "bio-steward[video]"`), FFmpeg, espeak-ng, 120 MB of voice files.'
ABOUT = ("Steward Cuts, part of Bio-STEWARD: finished short videos from an idea, a story, a case, a description or a research result, made on your "
         "own computer after your yes to the script.")
HOME = "https://github.com/MuizZer07/Bio-STEWARD"
WORDS = ["video", "shorts", "storytelling", "science-communication", "local"]


def version() -> str:
    text = (ROOT / "steward-cuts/src/steward_cuts/__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]+)"', text).group(1)  # type: ignore[union-attr]


def _json(d: Any) -> bytes:
    return (json.dumps(d, indent=2, ensure_ascii=False) + "\n").encode()


def skill() -> dict[str, bytes]:
    files = sorted(SKILL.glob("*"))
    if any(p.is_symlink() for p in files):
        raise SystemExit("skills/steward-cuts holds a link; refused")
    return {p.name: p.read_bytes() for p in files if p.suffix == ".md"}


def plugin() -> dict[str, bytes]:
    v = version()
    run = {"command": "uvx", "args": ["--python", "3.12", "--from", f"bio-steward-cuts=={v}", "steward-cuts", "mcp"]}
    base = {"name": "steward-cuts", "version": v, "description": ABOUT, "author": {"name": "Muiz Khan"}, "homepage": HOME, "license": "MIT", "keywords": WORDS}
    openai = {**base, "skills": "./skills/", "mcpServers": "./mcp.json",
              "interface": {"displayName": "Steward Cuts", "shortDescription": "Short videos from an idea, on your computer", "longDescription": ABOUT,
                            "developerName": "Bio-STEWARD", "category": "Creativity", "websiteURL": HOME,
                            "defaultPrompt": ["Make a 30-second story video about a door that was not there yesterday."]}}
    return {".claude-plugin/plugin.json": _json(base), ".mcp.json": _json({"mcpServers": {"steward-cuts": run}}),
            "plugin.json": _json(openai), ".codex-plugin/plugin.json": _json(openai),
            "mcp.json": _json({"mcpServers": {"steward-cuts": {"type": "stdio", **run, "startup_timeout_sec": 180, "tool_timeout_sec": 120}}}),
            "LICENSE": (ROOT / "LICENSE").read_bytes(), **{f"skills/steward-cuts/{n}": b for n, b in skill().items()}}


def project() -> str:
    v = version()
    return f'[project]\nname = "steward-cuts-app"\nversion = "{v}"\nrequires-python = ">=3.11,<3.14"\ndependencies = ["bio-steward-cuts=={v}"]\n'


SERVER = '''"""Starts the server of Steward Cuts, part of Bio-STEWARD. The code is the package bio-steward-cuts, pinned in uv.lock."""

import os

from steward_cuts.cli import main

if __name__ == "__main__":
    if os.path.isdir(folder := os.environ.get("CLAUDE_PROJECT_DIR", "")):
        os.chdir(folder)  # a Steward project keeps its videos in the project
    raise SystemExit(main(["mcp"]))
'''


def lock() -> bytes:
    """The pinned packages: made anew from PyPI."""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "pyproject.toml").write_text(project(), encoding="utf-8")
        subprocess.run(["uv", "lock", "--no-config", "--default-index", "https://pypi.org/simple", "--directory", d], check=True)
        return (Path(d) / "uv.lock").read_bytes()


def directory(pins: bytes) -> dict[str, bytes]:
    root = "${CLAUDE_PLUGIN_ROOT}"
    run = {"command": "uv", "args": ["run", "--directory", root, "--project", root, "--frozen", "--isolated", "--no-dev", "--no-build", "--no-config",
                                     "--no-python-downloads", f"{root}/server.py"]}
    both = plugin()
    manifest = {**json.loads(both[".claude-plugin/plugin.json"]), "displayName": "Steward Cuts", "icon": "./.claude-plugin/icon.png", "privacyPolicyUrl": PRIVACY,
                "supportUrl": f"{HOME}/issues", "documentationUrl": "https://github.com/MuizZer07/Bio-STEWARD/blob/main/docs/quickstart-video.md",
                "network": {"hosts": ["pypi.org", "files.pythonhosted.org", "github.com", "release-assets.githubusercontent.com"]}}
    files = {n: b for n, b in both.items() if n == "LICENSE" or n.startswith("skills/")}
    text = files["skills/steward-cuts/SKILL.md"].decode()
    if INSTALL not in text:
        raise SystemExit("skills/steward-cuts/SKILL.md: the sentence on installing changed; correct INSTALL")
    files["skills/steward-cuts/SKILL.md"] = text.replace(INSTALL, "ask them to install it: FFmpeg and espeak-ng. The 120 MB of voice files come with `cuts_start`, after their yes.").encode()
    return {**files, ".claude-plugin/plugin.json": _json(manifest), ".claude-plugin/icon.png": ICON.read_bytes(), ".mcp.json": _json({"mcpServers": {"steward-cuts": run}}),
            "README.md": README.read_bytes(), "pyproject.toml": project().encode(), "server.py": SERVER.encode(), "uv.lock": pins}


def mcpb() -> dict[str, bytes]:
    v = version()
    manifest = {
        "manifest_version": "0.4", "name": "steward-cuts", "display_name": "Steward Cuts", "version": v, "description": ABOUT,
        "author": {"name": "Muiz Khan"}, "homepage": HOME, "license": "MIT", "keywords": WORDS,
        "server": {"type": "uv", "entry_point": "server.py", "mcp_config": {
            "command": "uv", "args": ["run", "--directory", "${__dirname}", "server.py"], "env": {"STEWARD_CUTS_FOLDER": "${user_config.folder}"}}},
        "user_config": {"folder": {"type": "directory", "title": "Folder for your videos", "required": False,
                                   "description": "Leave it empty for the folder Steward Cuts in your Movies or Videos folder."}},
        "compatibility": {"platforms": ["darwin", "linux"], "runtimes": {"python": ">=3.11,<3.14"}}}
    server = ('"""Starts the server of Steward Cuts, part of Bio-STEWARD."""\n\nfrom steward_cuts.cli import main\n\n'
              'if __name__ == "__main__":\n    raise SystemExit(main(["mcp"]))\n')
    return {"manifest.json": _json(manifest), "pyproject.toml": project().encode(), "server.py": server.encode(), "LICENSE": (ROOT / "LICENSE").read_bytes()}


def have(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file() and p.name != ".DS_Store"} if folder.is_dir() else {}


def _zip(path: Path, files: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in sorted(files.items()):  # one fixed date: the same input gives the same file
            z.writestr(zipfile.ZipInfo(n, (2020, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)


def main(argv: list[str]) -> int:
    pins = DIRECTORY / "uv.lock"
    pinned = lock() if "--lock" in argv else pins.read_bytes() if pins.is_file() else b""
    if f'name = "bio-steward-cuts"\nversion = "{version()}"'.encode() not in pinned:
        # a lockfile can only name a published package, so this folder follows after the release and may not stop it
        print("cuts-directory/ still pins another version and was left as it is; after the release run python tools/build_cuts_apps.py --lock")
        want = {OUT: plugin(), GUIDE: skill()}
    else:
        want = {OUT: plugin(), GUIDE: skill(), DIRECTORY: directory(pinned)}
    if "--check" in argv:
        old = [str(d.relative_to(ROOT)) for d, files in want.items() if have(d) != files]
        if old:
            print(f"{', '.join(old)}: out of date; run python tools/build_cuts_apps.py")
        return 1 if old else 0
    for folder, files in want.items():
        if folder.is_symlink():
            raise SystemExit(f"{folder} is a link; refused")
        if folder.exists():
            shutil.rmtree(folder)
        for n, data in files.items():
            (folder / n).parent.mkdir(parents=True, exist_ok=True)
            (folder / n).write_bytes(data)
    if "--out" in argv:
        out = Path(argv[argv.index("--out") + 1])
        out.mkdir(parents=True, exist_ok=True)
        _zip(out / "steward-cuts.mcpb", mcpb())
        _zip(out / "steward-cuts-skill.zip", {f"steward-cuts/{n}": b for n, b in skill().items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
