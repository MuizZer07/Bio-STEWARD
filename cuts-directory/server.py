"""Starts the server of Steward Cuts, part of Bio-STEWARD. The code is the package bio-steward-cuts, pinned in uv.lock."""

import os

from steward_cuts.cli import main

if __name__ == "__main__":
    if os.path.isdir(folder := os.environ.get("CLAUDE_PROJECT_DIR", "")):
        os.chdir(folder)  # a Steward project keeps its videos in the project
    raise SystemExit(main(["mcp"]))
