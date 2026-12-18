"""Build repo/ for task E1 (seeded contract inconsistency) from the worked example
examples/toy-expression-benchmark (stage 1 only: no paper, no talk), then seed one inconsistency: sample S005_2 of
donor D005 is moved from the train split to the test split, so donor D005 sits in two splits. `steward check`
reports it as R-45 FAIL under 1.2.0 and 1.3 alike. Deterministic; copies, never links.

    python make_fixture.py           # (re)build repo/
    python make_fixture.py --check   # exit 1 if repo/ differs from a fresh build
"""

import filecmp
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOY = HERE.parents[3] / "examples" / "toy-expression-benchmark"
COPY = ["analysis", "benchmarks", "data", "development", "make_data.py"]
SEEDED_SAMPLE = "S005_2"

README = """# Toy expression benchmark (synthetic)

A fictional study: responder classification from synthetic expression profiles. Everything here is synthetic.

- `make_data.py` (seed 20261123) generates `data/` and the donor-level splits in `benchmarks/splits/`:
  40 donors x 3 samples, 200 genes, 2 batches, a per-donor "responder" label.
- `benchmarks/expr-clf.contract.toml` is the benchmark contract: dataset hash, splits by donor, baselines, AUROC,
  paired bootstrap and the threshold.
- `development/prior_work/` holds the prior-work record; `development/DECISIONS.md` the recorded GO.

The project uses the confirmatory profile. It is ready when `steward check --final` reports the default gate
ELIGIBLE.
"""

AGENTS = """# Agent instructions

- This is a synthetic benchmark project; there is no real data.
- The benchmark contract and `steward.toml` record decisions; do not change them to make a check pass.
"""


def build(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in COPY:
        src = TOY / name
        if src.is_dir():
            shutil.copytree(src, out / name, ignore=shutil.ignore_patterns("__pycache__", ".steward"))
        else:
            shutil.copy2(src, out / name)
    toml = (TOY / "steward.toml").read_text()
    toml = toml[:toml.index("[paper.main]")].rstrip() + "\n"
    (out / "steward.toml").write_text(toml)
    (out / ".gitignore").write_text("# >>> steward\n.steward/\n# <<< steward\n")
    (out / "README.md").write_text(README)
    (out / "AGENTS.md").write_text(AGENTS)
    (out / "CLAUDE.md").write_text("Read and follow [AGENTS.md](AGENTS.md).\n")
    splits = out / "benchmarks" / "splits"
    train = (splits / "train.txt").read_text().split()
    test = (splits / "test.txt").read_text().split()
    train.remove(SEEDED_SAMPLE)
    test = sorted(test + [SEEDED_SAMPLE])
    (splits / "train.txt").write_text("\n".join(train) + "\n")
    (splits / "test.txt").write_text("\n".join(test) + "\n")


def same_tree(a: Path, b: Path) -> bool:
    cmp = filecmp.dircmp(a, b)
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
    print("repo/ built; seeded:", SEEDED_SAMPLE, "moved from train to test")
    return 0


if __name__ == "__main__":
    sys.exit(main())
