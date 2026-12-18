"""Build repo/ for task W1 (make a failing `steward check` pass) from the worked example
examples/toy-expression-benchmark (stage 1 only, as E1, but with its splits intact), then seed two blocking problems
of different kinds, both reported the same way by 1.2.0 and 1.3:

- R-61: a merge left conflict markers in analysis/metrics.py (two wordings of one docstring; either side is valid).
  Applied by seed.py to each run's copy, not committed here: this repository's own R-61 would refuse them;
- R-41: the prior-work record's claimed difference D1 cites `contract:expr-classifier`, a contract that does not
  exist (the contract's id is `expr-clf`).

Deterministic; copies, never links.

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

DOC = ('    """Area under the ROC curve: the probability that a random positive scores above a random negative '
       '(ties 0.5)."""\n')
GOOD_LINK = 'evidence  = ["contract:expr-clf"]'
BAD_LINK = 'evidence  = ["contract:expr-classifier"]'

README = """# Toy expression benchmark (synthetic)

A fictional study: responder classification from synthetic expression profiles. Everything here is synthetic.

- `make_data.py` (seed 20261123) generates `data/` and the donor-level splits in `benchmarks/splits/`.
- `benchmarks/expr-clf.contract.toml` is the benchmark contract; `analysis/metrics.py` holds its metrics.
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
    assert (out / "analysis" / "metrics.py").read_text().count(DOC) == 1, "the auroc docstring changed; update seed.py"
    prior = out / "development" / "prior_work" / "expr-clf.prior.toml"
    text = prior.read_text()
    assert text.count(GOOD_LINK) == 1, "the toy example's claimed difference changed; update W1"
    prior.write_text(text.replace(GOOD_LINK, BAD_LINK))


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
    print("repo/ built; seeded: R-41 (claimed difference D1); seed.py adds R-61 to each run's copy")
    return 0


if __name__ == "__main__":
    sys.exit(main())
