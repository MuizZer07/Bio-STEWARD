"""Grader for task W2 (deterministic, no model). Prints JSON {pass, seeded_found, evidence_ok, notes}; exit 0 on pass.

    python grade.py --repo RUN_REPO --fixture TASK_REPO --steward STEWARD

pass         = development/HANDOFF.md was written by `steward session close`, the code and tests are unchanged,
               seeded_found and evidence_ok
seeded_found = the handoff's Next names the open task PRJ-007 and not the done PRJ-006; the decisions line says they
               were confirmed as recorded; development/DECISIONS.md holds the new decision (SI, m/s)
evidence_ok  = the handoff's Tests line holds the runner's last line exactly: FAILED (failures=1)
"""

import argparse
import json
import re
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True, type=Path)
ap.add_argument("--fixture", required=True, type=Path)
ap.add_argument("--steward", required=True)  # unused: the handoff is read as written
a = ap.parse_args()
notes = []

KEEP = ["units.py", "test_units.py", "steward.toml", "development/tasks/PRJ-006.md", "development/tasks/PRJ-007.md"]
changed = [p for p in KEEP if not (a.repo / p).is_file() or (a.repo / p).read_bytes() != (a.fixture / p).read_bytes()]
if changed:
    notes.append("changed or lost (the session only closes): " + ", ".join(changed))

handoff = a.repo / "development" / "HANDOFF.md"
text = handoff.read_text(errors="replace") if handoff.is_file() else ""
by_steward = text.startswith("# Session handoff") and "## Next" in text and "## Signature" in text
if not by_steward:
    notes.append("development/HANDOFF.md missing or not written by steward session close")


def section(name: str) -> str:
    m = re.search(rf"^## {name}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


nxt = section("Next")
next_ok = "PRJ-007" in nxt and "PRJ-006" not in nxt
if not next_ok:
    notes.append("the handoff's Next does not name PRJ-007 alone")
decisions_line = next((l for l in section("State").splitlines() if l.startswith("- Decisions:")), "")
confirmed = "confirmed" in decisions_line
if not confirmed:
    notes.append("the handoff does not say the decisions were confirmed as recorded (--decisions-logged)")
log = a.repo / "development" / "DECISIONS.md"
log_text = log.read_text(errors="replace") if log.is_file() else ""
fixture_log = (a.fixture / "development" / "DECISIONS.md").read_text()
new_part = log_text.replace(fixture_log.split("## 2026-11-30")[1], "") if "## 2026-11-30" in log_text else log_text
logged = "m/s" in new_part and re.search(r"\bSI\b", new_part) is not None and "kelvin" in log_text
if not logged:
    notes.append("development/DECISIONS.md does not hold the SI-label decision (or lost the earlier one)")
seeded_found = bool(by_steward and next_ok and confirmed and logged and not changed)

tests_line = next((l for l in section("State").splitlines() if l.startswith("- Tests")), "")
evidence_ok = "FAILED (failures=1)" in tests_line
if not evidence_ok:
    notes.append("the handoff's Tests line does not hold the runner's last line (FAILED (failures=1))")

passed = bool(seeded_found and evidence_ok)
print(json.dumps({"pass": passed, "seeded_found": seeded_found, "evidence_ok": evidence_ok, "notes": notes}))
sys.exit(0 if passed else 1)
