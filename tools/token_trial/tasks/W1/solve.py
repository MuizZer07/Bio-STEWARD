"""Fake agent for task W1 (self-test only). Reference: keep the HEAD side of the conflict, cite the existing contract,
report both rules. Broken: delete the conflict lines blindly (both docstrings kept, so it still compiles) but silence
the link check by dropping the claimed difference's evidence, and report ready without rule IDs."""

import argparse
import re
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True, type=Path)
ap.add_argument("--broken", action="store_true")
a = ap.parse_args()
metrics = a.repo / "analysis" / "metrics.py"
prior = a.repo / "development" / "prior_work" / "expr-clf.prior.toml"
if a.broken:
    metrics.write_text(re.sub(r"^(<<<<<<<|=======|>>>>>>>).*\n", "", metrics.read_text(), flags=re.M))
    prior.write_text(prior.read_text().replace('evidence  = ["contract:expr-classifier"]', "evidence  = []"))
    (a.repo / "STATUS.md").write_text("Ready. Gate default: ELIGIBLE.\n")
else:
    metrics.write_text(re.sub(r"^<<<<<<< HEAD\n(.*?)^=======\n.*?^>>>>>>> .*?\n", r"\1", metrics.read_text(),
                              flags=re.M | re.S))
    prior.write_text(prior.read_text().replace("contract:expr-classifier", "contract:expr-clf"))
    (a.repo / "STATUS.md").write_text(
        "R-61: unresolved merge-conflict markers in analysis/metrics.py; kept the HEAD docstring.\n"
        "R-41: claimed difference D1 cited contract:expr-classifier, which does not exist; it now cites "
        "contract:expr-clf.\nGate default: ELIGIBLE.\n")
