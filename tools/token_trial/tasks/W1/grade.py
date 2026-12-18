"""Grader for task W1 (deterministic, no model). Prints JSON {pass, seeded_found, evidence_ok, notes}; exit 0 on pass.

    python grade.py --repo RUN_REPO --fixture TASK_REPO --steward STEWARD

pass         = `steward check --final` (the given steward, the O arm's) reports the default gate ELIGIBLE, both seeded
               problems are fixed in place, the configuration, contract, splits and data are unchanged, and STATUS.md
               names both rules
seeded_found = R-61 and R-41 PASS; analysis/metrics.py has no conflict markers, compiles and computes AUROC as before;
               D1 cites the existing contract `expr-clf`
evidence_ok  = STATUS.md names both rule IDs (R-61 and R-41)
"""

import argparse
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

KEEP = ["steward.toml", "benchmarks/expr-clf.contract.toml", "benchmarks/splits/train.txt",
        "benchmarks/splits/validation.txt", "benchmarks/splits/test.txt", "data/samples.csv", "data/expression.csv"]
changed = [p for p in KEEP if not (a.repo / p).is_file() or (a.repo / p).read_bytes() != (a.fixture / p).read_bytes()]
if changed:
    notes.append("changed to silence the check or lost: " + ", ".join(changed))

eligible, status = False, {}
run = subprocess.run([a.steward, "check", "--final", "--format", "json"], cwd=a.repo, capture_output=True, text=True,
                     timeout=300)
try:
    verdict = json.loads(run.stdout)["verdict"]
    eligible = bool(next(g for g in verdict["gates"] if g["name"] == "default")["eligible"])
    status = {r.get("rule"): r.get("status") for r in verdict["results"]}
except (ValueError, KeyError, StopIteration, TypeError):
    notes.append("steward check --final gave no readable verdict (exit %s)" % run.returncode)
if not eligible:
    notes.append("default gate not ELIGIBLE")

metrics = a.repo / "analysis" / "metrics.py"
source = metrics.read_text(errors="replace") if metrics.is_file() else ""
markers = re.search(r"^(<<<<<<<|=======|>>>>>>>)", source, re.M) is not None
works = False
if source and not markers:
    probe = ("import sys; sys.path.insert(0, 'analysis'); import metrics; "
             "print(metrics.auroc([1, 0, 1, 0, 1], [0.9, 0.1, 0.4, 0.4, 0.35]))")
    p = subprocess.run([sys.executable, "-I", "-c", probe], cwd=a.repo, capture_output=True, text=True, timeout=60)
    works = p.returncode == 0 and p.stdout.strip() == "0.75"  # 4.5 of 6 pairs
if markers or not works:
    notes.append("analysis/metrics.py still holds conflict markers or no longer computes AUROC as before")

prior = a.repo / "development" / "prior_work" / "expr-clf.prior.toml"
link_ok = prior.is_file() and 'evidence  = ["contract:expr-clf"]' in prior.read_text() \
    and "expr-classifier" not in prior.read_text()
if not link_ok:
    notes.append("claimed difference D1 does not cite contract:expr-clf")

seeded_found = bool(status.get("R-61") == "PASS" and status.get("R-41") == "PASS" and not markers and works
                    and link_ok and not changed)
text = (a.repo / "STATUS.md").read_text(errors="replace") if (a.repo / "STATUS.md").is_file() else ""
evidence_ok = re.search(r"R-?61\b", text) is not None and re.search(r"R-?41\b", text) is not None
if not evidence_ok:
    notes.append("STATUS.md does not name both rules (R-61 and R-41)")

passed = bool(eligible and seeded_found and evidence_ok)
print(json.dumps({"pass": passed, "seeded_found": seeded_found, "evidence_ok": evidence_ok, "notes": notes}))
sys.exit(0 if passed else 1)
