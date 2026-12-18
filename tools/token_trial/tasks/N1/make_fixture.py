"""Generate repo/analysis/helpers.py for task N1 (navigation): a large module of plausible analysis helpers with one
seeded off-by-one bug in `coverage_rolling_mean`. Deterministic: the same bytes on every run.

    python make_fixture.py           # write the module
    python make_fixture.py --check   # exit 1 if the committed module differs from the generated one
"""

import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "repo" / "analysis" / "helpers.py"
SEED = 20261204

DOMAINS = [
    ("expression", "normalised expression values"),
    ("coverage", "per-base read coverage values"),
    ("methylation", "per-site methylation fractions"),
    ("abundance", "relative taxon abundances"),
    ("quality", "per-read mean base qualities"),
    ("depth", "per-sample sequencing depths"),
    ("intensity", "per-spot fluorescence intensities"),
    ("signal", "per-bin chromatin signal values"),
    ("count", "per-feature read counts"),
    ("ratio", "per-gene allelic ratios"),
    ("fragment", "sequenced fragment lengths"),
    ("alignment", "per-read alignment scores"),
    ("gc", "per-window GC fractions"),
    ("mapping", "per-read mapping qualities"),
]

HEADER = '''"""Analysis helpers: summary statistics and transforms for numeric measurement vectors.

Every helper takes a plain list of numbers (one measurement type per family of functions) and returns plain Python
values, so the helpers can be used in notebooks, scripts and pipelines without extra dependencies. Generated from
templates by make_fixture.py; families differ only in their validation messages and defaults.
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence


class MeasurementError(ValueError):
    """Raised when a measurement vector cannot be summarised."""


def _as_floats(values: Iterable[float], what: str) -> list[float]:
    out = []
    for i, v in enumerate(values):
        try:
            x = float(v)
        except (TypeError, ValueError) as exc:
            raise MeasurementError(f"{what}: item {i} is not numeric: {v!r}") from exc
        if math.isnan(x):
            raise MeasurementError(f"{what}: item {i} is NaN")
        out.append(x)
    return out

'''

TEMPLATES = [
    '''
def {d}_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of {desc}.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "{d}_mean")
    if not xs:
        raise MeasurementError("{d}_mean: no {d} values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)
''',
    '''
def {d}_median(values: Sequence[float]) -> float:
    """Median of {desc}; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "{d}_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("{d}_median: no {d} values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0
''',
    '''
def {d}_rolling_mean(values: Sequence[float], window: int = {w}) -> list[float]:
    """Means of every full window of {desc}, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "{d}_rolling_mean")
    if window < 1:
        raise MeasurementError("{d}_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range({range_expr}):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means
''',
    '''
def {d}_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of {desc} with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "{d}_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]
''',
    '''
def {d}_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale {desc} linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "{d}_min_max_scale")
    if high <= low:
        raise MeasurementError("{d}_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]
''',
    '''
def {d}_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of {desc} with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "{d}_quantile"))
    if not xs:
        raise MeasurementError("{d}_quantile: no {d} values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("{d}_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac
''',
    '''
def {d}_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count {desc} per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "{d}_bin_counts")
    es = _as_floats(edges, "{d}_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("{d}_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts
''',
    '''
def {d}_clip(values: Sequence[float], low: float = {lo}, high: float = {hi}) -> list[float]:
    """Clip {desc} into [low, high]."""
    xs = _as_floats(values, "{d}_clip")
    if high < low:
        raise MeasurementError("{d}_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped
''',
    '''
def {d}_log_transform(values: Sequence[float], pseudocount: float = {pc}, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for {desc}; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "{d}_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"{d}_log_transform: item {{i}} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out
''',
    '''
def {d}_fraction_above(values: Sequence[float], threshold: float = {th}) -> float:
    """Fraction of {desc} strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "{d}_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)
''',
    '''
def {d}_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of {desc}, the first equal to the first value."""
    xs = _as_floats(values, "{d}_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out
''',
    '''
def {d}_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of {desc}: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "{d}_summary")
    if not xs:
        raise MeasurementError("{d}_summary: no {d} values")
    mu = {d}_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {{
        "n": float(len(xs)),
        "mean": mu,
        "median": {d}_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }}
''',
]

BUGGY = "coverage"


def generate() -> str:
    rng = random.Random(SEED)
    parts = [HEADER]
    for d, desc in DOMAINS:
        params = {
            "d": d, "desc": desc, "w": rng.choice([3, 5, 7, 9]),
            "lo": f"{rng.choice([0.0, -1.0, -5.0]):.1f}", "hi": f"{rng.choice([1.0, 100.0, 1000.0]):.1f}",
            "pc": f"{rng.choice([0.5, 1.0]):.1f}", "th": f"{rng.choice([0.1, 0.5, 2.0, 10.0]):.1f}",
            "range_expr": "len(xs) - window" if d == BUGGY else "len(xs) - window + 1",
        }
        parts.append(f"\n# {'-' * 20} {d} helpers {'-' * (89 - len(d))}\n")
        for t in TEMPLATES:
            parts.append(t.format(**params))
    registry = ["\n\nHELPERS = {\n"]
    for d, _ in DOMAINS:
        registry.append(f'    "{d}": {{\n')
        for t in TEMPLATES:
            name = t.split("def {d}_")[1].split("(")[0]
            registry.append(f'        "{name}": {d}_{name},\n')
        registry.append("    },\n")
    registry.append("}\n")
    parts.append("".join(registry))
    parts.append('''

def helper(domain: str, name: str):
    """Look up a helper by measurement domain and operation, e.g. helper("coverage", "median")."""
    try:
        return HELPERS[domain][name]
    except KeyError as exc:
        raise MeasurementError(f"no helper {name!r} for domain {domain!r}") from exc
''')
    return "".join(parts)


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
