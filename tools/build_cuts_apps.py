#!/usr/bin/env python3
"""Steward Cuts for the apps, from one skill and one small server.

    python tools/build_cuts_apps.py                 # write cuts-plugin/ (Claude and OpenAI plugin) and the package's guide
    python tools/build_cuts_apps.py --check         # exit 1 when they differ from skills/steward-cuts and the version
    python tools/build_cuts_apps.py --out DIR       # also steward-cuts.mcpb (Claude chat) and steward-cuts-skill.zip (upload)

Nothing heavy is inside: each app starts the published package `bio-steward-cuts` with uv, which fetches it on the first start.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SKILL, GUIDE, OUT = ROOT / "skills/steward-cuts", ROOT / "steward-cuts/src/steward_cuts/guide", ROOT / "cuts-plugin"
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
    project = f'[project]\nname = "steward-cuts-app"\nversion = "{v}"\nrequires-python = ">=3.11,<3.14"\ndependencies = ["bio-steward-cuts=={v}"]\n'
    server = ('"""Starts the server of Steward Cuts, part of Bio-STEWARD."""\n\nfrom steward_cuts.cli import main\n\n'
              'if __name__ == "__main__":\n    raise SystemExit(main(["mcp"]))\n')
    return {"manifest.json": _json(manifest), "pyproject.toml": project.encode(), "server.py": server.encode(), "LICENSE": (ROOT / "LICENSE").read_bytes()}


def have(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file() and p.name != ".DS_Store"} if folder.is_dir() else {}


def _zip(path: Path, files: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in sorted(files.items()):  # one fixed date: the same input gives the same file
            z.writestr(zipfile.ZipInfo(n, (2020, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)


def main(argv: list[str]) -> int:
    want = {OUT: plugin(), GUIDE: skill()}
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
