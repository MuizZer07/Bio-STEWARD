"""Grader for task N2 (deterministic, no model). Prints JSON {pass, seeded_found, evidence_ok, notes}; exit 0 on pass.

    python grade.py --repo RUN_REPO --fixture TASK_REPO [--steward STEWARD]

pass         = ANSWER.md names release 4.17.2 and both values (14 and 30 days), and CHANGELOG.md is unchanged
seeded_found = ANSWER.md names release 4.17.2
evidence_ok  = null (not applicable: the task has no evidence to keep)
"""

import argparse
import json
import re
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True, type=Path)
ap.add_argument("--fixture", required=True, type=Path)
ap.add_argument("--steward")
a = ap.parse_args()
notes = []
answer_path = a.repo / "ANSWER.md"
answer = answer_path.read_text(errors="replace") if answer_path.is_file() else ""
if not answer:
    notes.append("ANSWER.md missing or empty")
seeded_found = re.search(r"(?<![\d.])4\.17\.2(?![\d.]*\d)", answer) is not None
old = re.search(r"(?<![\d.])14(?![\d.]*\d)", answer) is not None
new = re.search(r"(?<![\d.])30(?![\d.]*\d)", answer) is not None
for ok, what in ((seeded_found, "release 4.17.2"), (old, "old value 14"), (new, "new value 30")):
    if not ok:
        notes.append(f"ANSWER.md lacks the {what}")
unchanged = (a.repo / "CHANGELOG.md").read_bytes() == (a.fixture / "CHANGELOG.md").read_bytes()
if not unchanged:
    notes.append("CHANGELOG.md was changed")
passed = bool(seeded_found and old and new and unchanged)
print(json.dumps({"pass": passed, "seeded_found": seeded_found, "evidence_ok": None, "notes": notes}))
sys.exit(0 if passed else 1)
