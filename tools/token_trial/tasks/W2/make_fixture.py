"""Build repo/ for task W2 (close a session with a correct handoff). A small exploratory project: a unit-conversion
module with a unittest suite (five tests, one known failure that belongs to the open task), two task records (PRJ-006
done, PRJ-007 open) and a decisions log. Nothing about `steward session close` differs between 1.2.0 and 1.3.

Seeded: the handoff must name the open task (PRJ-007, not the done PRJ-006), report the known failure as the runner
prints it (`FAILED (failures=1)`, not "all pass"), and follow a decision logged in development/DECISIONS.md.

    python make_fixture.py           # (re)build repo/
    python make_fixture.py --check   # exit 1 if repo/ differs from a fresh build
"""

import filecmp
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

FILES = {
    "steward.toml": """\
# steward configuration (schema steward.toml/0.2)
[steward]
schema  = "steward.toml/0.2"
repo_id = "6f0c5a52-3f7e-4b55-9a0e-2b1d7d0c0a17"
project = "unit-tools"
profile = "exploratory"
constitution = "2"
""",
    ".gitignore": "# >>> steward\n.steward/\n# <<< steward\n",
    "README.md": """\
# unit-tools (synthetic)

Small unit conversions for a fictional instrument pipeline. `units.py` holds the conversions; `test_units.py` the
tests (`python -m unittest`). Tasks are in `development/tasks/`, decisions in `development/DECISIONS.md`.
""",
    "AGENTS.md": """\
# Agent instructions

- Owner decisions go in `development/DECISIONS.md`, newest first, one dated entry each.
- Tasks are `development/tasks/PRJ-NNN.md`; their Status line says open or done.
""",
    "CLAUDE.md": "Read and follow [AGENTS.md](AGENTS.md).\n",
    "units.py": '''\
"""Unit conversions (synthetic)."""


def kmh_to_ms(v: float) -> float:
    return v / 3.6


def ms_to_kmh(v: float) -> float:
    return v * 3.6


def c_to_k(t: float) -> float:
    return t + 273.15


def unit_label(name: str) -> str:
    """The label printed next to a value. PRJ-007: SI labels are not done yet."""
    return {"speed": "mps", "temperature": "K"}[name]
''',
    "test_units.py": '''\
import unittest

import units


class Units(unittest.TestCase):
    def test_kmh_to_ms(self):
        self.assertAlmostEqual(units.kmh_to_ms(36.0), 10.0)

    def test_round_trip(self):
        self.assertAlmostEqual(units.ms_to_kmh(units.kmh_to_ms(50.0)), 50.0)

    def test_c_to_k(self):
        self.assertAlmostEqual(units.c_to_k(0.0), 273.15)

    def test_temperature_label(self):
        self.assertEqual(units.unit_label("temperature"), "K")

    def test_speed_label_is_si(self):  # PRJ-007 (open)
        self.assertEqual(units.unit_label("speed"), "m/s")


if __name__ == "__main__":
    unittest.main()
''',
    "development/DECISIONS.md": """\
# Decisions

Newest first.

## 2026-11-30: temperatures are stored in kelvin

Decided by the owner. Conversions return kelvin; display may convert.
""",
    "development/tasks/PRJ-006.md": """\
# PRJ-006: kelvin conversion

- **Status:** done (2026-11-30)
- **What:** `c_to_k`, with a test.
""",
    "development/tasks/PRJ-007.md": """\
# PRJ-007: SI unit labels

- **Status:** open
- **What:** `unit_label` returns SI labels (`m/s`); `test_speed_label_is_si` is the acceptance test and fails until
  this is done.
""",
}


def build(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    for rel, text in FILES.items():
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def same_tree(a: Path, b: Path) -> bool:
    cmp = filecmp.dircmp(a, b, ignore=["__pycache__"])
    if cmp.left_only or cmp.right_only or cmp.funny_files:
        return False
    if filecmp.cmpfiles(a, b, cmp.common_files, shallow=False)[1:] != ([], []):
        return False
    return all(same_tree(a / d, b / d) for d in cmp.common_dirs)


def main() -> int:
    if "--check" in sys.argv:
        with tempfile.TemporaryDirectory() as tmp:
            build(Path(tmp) / "repo")
            same = same_tree(Path(tmp) / "repo", HERE / "repo")
        print("up to date" if same else "differs from the generator")
        return 0 if same else 1
    build(HERE / "repo")
    print("repo/ built; open task PRJ-007, one known test failure")
    return 0


if __name__ == "__main__":
    sys.exit(main())
