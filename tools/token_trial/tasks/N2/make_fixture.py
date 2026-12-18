"""Generate repo/CHANGELOG.md for task N2 (long document): about 2,000 lines of release notes for a fictional data
pipeline, with exactly one section that states the fact the task asks for. Deterministic.

    python make_fixture.py           # write the changelog
    python make_fixture.py --check   # exit 1 if the committed changelog differs from the generated one
"""

import datetime as dt
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "repo" / "CHANGELOG.md"
SEED = 20261204
SEEDED_VERSION = "4.17.2"
SEEDED_LINE = ("- Archive backend: cached index files are now kept for 30 days by default (previously 14 days). "
               "`--retain-days` still overrides the default.")

BACKENDS = ["local", "scratch", "remote", "object-store"]
COMMANDS = ["ingest", "align", "quantify", "merge", "export", "validate", "report", "prune", "index", "resume"]
FORMATS = ["TSV", "Parquet", "JSON lines", "BAM", "CRAM", "FASTQ", "VCF", "HDF5"]
OPTIONS = ["--threads", "--chunk-size", "--min-quality", "--output-dir", "--sample-sheet", "--resume-from",
           "--max-memory", "--keep-temp", "--strict", "--dry-run"]

ADDED = [
    "- `{cmd}` accepts `{opt}`; the default is unchanged.",
    "- {fmt} output for `{cmd}`, written next to the existing outputs.",
    "- A progress line for long `{cmd}` runs (every {n} records).",
    "- `{cmd} --explain` prints the plan without running it.",
    "- {backend} backend: a health check that `validate` runs before writing.",
    "- Sample sheets may carry a `{col}` column; it is copied to every output row.",
]
CHANGED = [
    "- `{cmd}` now writes {fmt} by default; pass `--format` to keep the previous format.",
    "- {backend_cap} backend: cached index files are now kept for {new} days by default (previously {old} days).",
    "- `{opt}` defaults to {n} (previously {m}).",
    "- `{cmd}` sorts its output by sample, then by position.",
    "- Archive backend: the default compression level is {n} (previously {m}).",
    "- Archive backend: uploads are split into chunks of {n} MiB (previously {m} MiB).",
    "- Log lines carry the run identifier and the step name.",
]
FIXED = [
    "- `{cmd}` no longer drops the last record of a file without a trailing newline.",
    "- `{cmd}` with `{opt}` and an empty sample sheet exits with a clear message instead of a traceback.",
    "- {fmt} headers keep the column order of the sample sheet.",
    "- {backend_cap} backend: a retry after a timeout no longer writes a partial file.",
    "- `resume` skips steps whose outputs are complete, also after a crash during `{cmd}`.",
    "- Archive backend: checksums are compared after the upload, not before.",
    "- Memory use of `{cmd}` stays below `--max-memory` on files with long lines.",
]
COLUMNS = ["batch", "donor", "tissue", "library", "lane", "run_date"]


def versions(rng: random.Random) -> list[str]:
    out = []
    for major, minors in ((1, 9), (2, 14), (3, 16), (4, 21), (5, 6)):
        for minor in range(minors):
            patches = rng.choice([1, 1, 2, 2, 3, 4])
            if (major, minor) == (4, 17):
                patches = 4
            out += [f"{major}.{minor}.{p}" for p in range(patches)]
    return out


def bullet(rng: random.Random, template: str) -> str:
    backend = rng.choice(BACKENDS)
    old = rng.choice([3, 5, 7, 10, 14, 21])
    m = rng.choice([2, 4, 8, 16, 32, 64])
    return template.format(cmd=rng.choice(COMMANDS), opt=rng.choice(OPTIONS), fmt=rng.choice(FORMATS),
                           backend=backend.capitalize() if template.startswith("- {backend}") else backend,
                           backend_cap=backend.capitalize(), new=old * 2, old=old, n=m * 2, m=m,
                           col=rng.choice(COLUMNS))


def generate() -> str:
    rng = random.Random(SEED)
    vs = versions(rng)
    day = dt.date(2019, 2, 4)
    sections = []
    for v in vs:
        day += dt.timedelta(days=rng.randint(4, 15))
        lines = [f"## {v} ({day.isoformat()})", ""]
        for title, pool, k in (("Added", ADDED, rng.randint(0, 3)), ("Changed", CHANGED, rng.randint(1, 3)),
                               ("Fixed", FIXED, rng.randint(1, 4))):
            items = [bullet(rng, rng.choice(pool)) for _ in range(k)]
            if v == SEEDED_VERSION and title == "Changed":
                items.insert(1 if items else 0, SEEDED_LINE)
            if items:
                lines += [f"### {title}", "", *items, ""]
        sections.append("\n".join(lines))
    head = ("# Changelog\n\nAll notable changes to the pipeline, newest first. Versions follow semantic versioning; "
            "dates are release dates.\n\n")
    text = head + "\n".join(reversed(sections))
    for line in text.splitlines():
        low = line.lower()
        if "archive" in low and "days" in low and line != SEEDED_LINE:
            raise SystemExit(f"generator produced a second archive retention line: {line}")
    assert text.count(SEEDED_LINE) == 1
    return text


def main() -> int:
    text = generate()
    if "--check" in sys.argv:
        same = TARGET.exists() and TARGET.read_text() == text
        print("up to date" if same else "differs from the generator")
        return 0 if same else 1
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(text, newline="\n")
    print(f"{TARGET.relative_to(HERE)}: {text.count(chr(10))} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
