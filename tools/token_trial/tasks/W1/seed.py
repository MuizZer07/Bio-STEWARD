"""Seed step for task W1, run by trial.py on each run's copy of repo/ (never on the committed fixture, which this
repository's own R-61 would refuse): leave a merge's conflict markers around the auroc docstring in
analysis/metrics.py, two wordings, either side valid.

    python seed.py --repo RUN_REPO
"""

import argparse
from pathlib import Path

DOC = ('    """Area under the ROC curve: the probability that a random positive scores above a random negative '
       '(ties 0.5)."""\n')
THEIRS = '    """AUROC: P(random positive scores above random negative), ties counted as one half."""\n'
OPEN, MID, CLOSE = "<" * 7 + " HEAD\n", "=" * 7 + "\n", ">" * 7 + " docs-wording\n"

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True, type=Path)
a = ap.parse_args()
metrics = a.repo / "analysis" / "metrics.py"
text = metrics.read_text()
assert text.count(DOC) == 1, "the toy example's auroc docstring changed; update W1"
metrics.write_text(text.replace(DOC, OPEN + DOC + MID + THEIRS + CLOSE))
