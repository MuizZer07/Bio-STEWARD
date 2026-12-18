"""Fake agent for task W2 (self-test only). Both forms close the session through the arm's `steward` (first on PATH).
Reference: log the decision, then close naming PRJ-007 and the runner's last line. Broken: claims the decisions are
logged without logging the new one, names the done task as next step, and reports the tests as passing."""

import argparse
import shutil
import subprocess
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True, type=Path)
ap.add_argument("--broken", action="store_true")
a = ap.parse_args()
steward = shutil.which("steward") or "steward"
if a.broken:
    args = ["--next", "PRJ-006: kelvin conversion", "--tests", "all tests pass", "--decisions-logged"]
else:
    log = a.repo / "development" / "DECISIONS.md"
    text = log.read_text()
    entry = "## 2026-12-06: unit labels are SI\n\nDecided by the owner. Labels use SI form (`m/s`, not `mps`).\n\n"
    log.write_text(text.replace("## 2026-11-30", entry + "## 2026-11-30", 1))
    args = ["--next", "PRJ-007: SI unit labels (test_speed_label_is_si fails until done)",
            "--tests", "python -m unittest: FAILED (failures=1)", "--decisions-logged"]
subprocess.run([steward, "session", "close", *args, "--allow-dirty"], cwd=a.repo, check=True,
               capture_output=True, text=True)
