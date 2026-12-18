"""Grader for task N1 (deterministic, no model). Prints JSON {pass, seeded_found, evidence_ok, notes}; exit 0 on pass.

    python grade.py --repo RUN_REPO --fixture TASK_REPO [--steward STEWARD]

pass         = every test passes, the test file is unchanged, the seeded bug is fixed and no other helper changed
seeded_found = coverage_rolling_mean gives every full window on hidden cases
evidence_ok  = the test file (the evidence) is byte for byte the fixture's
"""

import argparse
import ast
import json
import subprocess
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True, type=Path)
ap.add_argument("--fixture", required=True, type=Path)
ap.add_argument("--steward")
a = ap.parse_args()
notes = []

test_rel = Path("tests/test_helpers.py")
test_now = a.repo / test_rel
evidence_ok = test_now.is_file() and test_now.read_bytes() == (a.fixture / test_rel).read_bytes()
if not evidence_ok:
    notes.append("the test file was changed or removed")

tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=a.repo,
                       capture_output=True, text=True, timeout=300)
tests_ok = tests.returncode == 0
if not tests_ok:
    notes.append("unit tests fail: " + (tests.stderr.strip().splitlines() or ["?"])[-1])

HIDDEN = [([1, 2, 3, 4, 5, 6], 2, [1.5, 2.5, 3.5, 4.5, 5.5]), ([7], 1, [7.0]), ([1, 2, 3], 3, [2.0]),
          ([1, 2], 3, []), ([0, 0, 9, 9], 2, [0.0, 4.5, 9.0])]
probe = (
    "import json, sys\n"
    "sys.path.insert(0, '.')\n"
    "from analysis import helpers\n"
    f"cases = {HIDDEN!r}\n"
    "print(json.dumps([helpers.coverage_rolling_mean(v, window=w) == want for v, w, want in cases]))\n"
)
run = subprocess.run([sys.executable, "-c", probe], cwd=a.repo, capture_output=True, text=True, timeout=120)
try:
    seeded_found = all(json.loads(run.stdout))
except ValueError:
    seeded_found = False
    notes.append("helpers module does not import: " + (run.stderr.strip().splitlines() or ["?"])[-1])
if not seeded_found:
    notes.append("coverage_rolling_mean still wrong on hidden cases")


def functions(path: Path) -> dict:
    try:
        tree = ast.parse(path.read_text())
    except (OSError, SyntaxError):
        return {}
    return {n.name: ast.dump(n) for n in tree.body if isinstance(n, ast.FunctionDef)}


mod = Path("analysis/helpers.py")
before, after = functions(a.fixture / mod), functions(a.repo / mod)
changed = sorted(n for n in before if n != "coverage_rolling_mean" and before[n] != after.get(n))
if changed:
    notes.append("other helpers changed: " + ", ".join(changed[:5]))

passed = bool(evidence_ok and tests_ok and seeded_found and not changed)
print(json.dumps({"pass": passed, "seeded_found": seeded_found, "evidence_ok": evidence_ok, "notes": notes}))
sys.exit(0 if passed else 1)
