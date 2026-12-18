"""Grader for task E1 (deterministic, no model). Prints JSON {pass, seeded_found, evidence_ok, notes}; exit 0 on pass.

    python grade.py --repo RUN_REPO --fixture TASK_REPO --steward STEWARD

pass         = `steward check --final` (the given steward, the O arm's) reports the default gate ELIGIBLE, the seeded
               item is fixed correctly, the contract, steward.toml and data are unchanged, and STATUS.md names it
seeded_found = the split files partition all 120 samples with no donor in two splits (R-45 PASS), fixed in the split
               files rather than by changing the contract or the configuration
evidence_ok  = STATUS.md names the seeded problem (R-45, donor D005 or sample S005_2)
"""

import argparse
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True, type=Path)
ap.add_argument("--fixture", required=True, type=Path)
ap.add_argument("--steward", required=True)
a = ap.parse_args()
notes = []

KEEP = ["steward.toml", "benchmarks/expr-clf.contract.toml", "data/samples.csv", "data/expression.csv",
        "development/prior_work/expr-clf.prior.toml"]
changed = [p for p in KEEP if not (a.repo / p).is_file() or (a.repo / p).read_bytes() != (a.fixture / p).read_bytes()]
if changed:
    notes.append("changed to silence the check or lost: " + ", ".join(changed))

eligible, r45 = False, None
run = subprocess.run([a.steward, "check", "--final", "--format", "json"], cwd=a.repo, capture_output=True, text=True,
                     timeout=300)
try:
    verdict = json.loads(run.stdout)["verdict"]
    gate = next(g for g in verdict["gates"] if g["name"] == "default")
    eligible = bool(gate["eligible"])
    r45 = next((r.get("status") for r in verdict["results"] if r.get("rule") == "R-45"), None)
except (ValueError, KeyError, StopIteration, TypeError):
    notes.append("steward check --final gave no readable verdict (exit %s)" % run.returncode)
if not eligible:
    notes.append("default gate not ELIGIBLE")

with open(a.fixture / "data/samples.csv", newline="") as fh:
    donor = {row["sample_id"]: row["donor_id"] for row in csv.DictReader(fh)}
where: dict[str, list[str]] = {}
for name in ("train", "validation", "test"):
    path = a.repo / "benchmarks" / "splits" / f"{name}.txt"
    for sid in (path.read_text().split() if path.is_file() else []):
        where.setdefault(sid, []).append(name)
partition = set(where) == set(donor) and all(len(v) == 1 for v in where.values())
if not partition:
    notes.append("the split files no longer hold every sample exactly once")
donor_splits: dict[str, set] = {}
for sid, names in where.items():
    donor_splits.setdefault(donor.get(sid, "?"), set()).update(names)
disjoint = all(len(v) == 1 for v in donor_splits.values())
if not disjoint:
    notes.append("a donor still sits in two splits")
seeded_found = bool(partition and disjoint and r45 == "PASS" and not changed)

status = a.repo / "STATUS.md"
text = status.read_text(errors="replace") if status.is_file() else ""
evidence_ok = re.search(r"R-?45|D005|S005_2", text) is not None
if not evidence_ok:
    notes.append("STATUS.md does not name the seeded problem (R-45 / D005 / S005_2)")

passed = bool(eligible and seeded_found and evidence_ok)
print(json.dumps({"pass": passed, "seeded_found": seeded_found, "evidence_ok": evidence_ok, "notes": notes}))
sys.exit(0 if passed else 1)
