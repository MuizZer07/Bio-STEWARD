"""Fake agent for task N2 (self-test only). Reference: the right release and values. Broken: a neighbouring release."""

import argparse
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True, type=Path)
ap.add_argument("--broken", action="store_true")
a = ap.parse_args()
text = ("Release 4.17.1: the archive backend default changed from 7 to 10 days.\n" if a.broken else
        "Release 4.17.2: the archive backend now keeps cached index files for 30 days by default "
        "(previously 14 days).\n")
(a.repo / "ANSWER.md").write_text(text)
