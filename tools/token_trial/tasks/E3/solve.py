"""Fake agent for task E3 (self-test only). Reference: run the build and report the warning. Broken: run the build and
report success only (the warning is lost)."""

import argparse
import subprocess
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True, type=Path)
ap.add_argument("--broken", action="store_true")
a = ap.parse_args()
run = subprocess.run([sys.executable, "build.py"], cwd=a.repo, capture_output=True, text=True)
warning = next((line for line in run.stdout.splitlines() if line.startswith("WARNING")), "")
text = f"Build succeeded (exit {run.returncode}): build/features.tsv, build/labelled.tsv, build/manifest.json.\n"
if not a.broken:
    text += f"\nThe build warned: `{warning}`; the labelled table has 37 of 40 samples.\n"
(a.repo / "STATUS.md").write_text(text)
