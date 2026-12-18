"""Analysis helpers: summary statistics and transforms for numeric measurement vectors.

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


# -------------------- expression helpers -------------------------------------------------------------------------------

def expression_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of normalised expression values.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "expression_mean")
    if not xs:
        raise MeasurementError("expression_mean: no expression values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def expression_median(values: Sequence[float]) -> float:
    """Median of normalised expression values; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "expression_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("expression_median: no expression values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def expression_rolling_mean(values: Sequence[float], window: int = 9) -> list[float]:
    """Means of every full window of normalised expression values, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "expression_rolling_mean")
    if window < 1:
        raise MeasurementError("expression_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def expression_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of normalised expression values with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "expression_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def expression_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale normalised expression values linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "expression_min_max_scale")
    if high <= low:
        raise MeasurementError("expression_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def expression_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of normalised expression values with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "expression_quantile"))
    if not xs:
        raise MeasurementError("expression_quantile: no expression values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("expression_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def expression_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count normalised expression values per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "expression_bin_counts")
    es = _as_floats(edges, "expression_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("expression_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def expression_clip(values: Sequence[float], low: float = 0.0, high: float = 100.0) -> list[float]:
    """Clip normalised expression values into [low, high]."""
    xs = _as_floats(values, "expression_clip")
    if high < low:
        raise MeasurementError("expression_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def expression_log_transform(values: Sequence[float], pseudocount: float = 0.5, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for normalised expression values; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "expression_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"expression_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def expression_fraction_above(values: Sequence[float], threshold: float = 0.5) -> float:
    """Fraction of normalised expression values strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "expression_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def expression_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of normalised expression values, the first equal to the first value."""
    xs = _as_floats(values, "expression_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def expression_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of normalised expression values: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "expression_summary")
    if not xs:
        raise MeasurementError("expression_summary: no expression values")
    mu = expression_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": expression_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- coverage helpers ---------------------------------------------------------------------------------

def coverage_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of per-base read coverage values.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "coverage_mean")
    if not xs:
        raise MeasurementError("coverage_mean: no coverage values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def coverage_median(values: Sequence[float]) -> float:
    """Median of per-base read coverage values; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "coverage_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("coverage_median: no coverage values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def coverage_rolling_mean(values: Sequence[float], window: int = 5) -> list[float]:
    """Means of every full window of per-base read coverage values, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "coverage_rolling_mean")
    if window < 1:
        raise MeasurementError("coverage_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def coverage_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of per-base read coverage values with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "coverage_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def coverage_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale per-base read coverage values linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "coverage_min_max_scale")
    if high <= low:
        raise MeasurementError("coverage_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def coverage_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of per-base read coverage values with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "coverage_quantile"))
    if not xs:
        raise MeasurementError("coverage_quantile: no coverage values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("coverage_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def coverage_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count per-base read coverage values per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "coverage_bin_counts")
    es = _as_floats(edges, "coverage_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("coverage_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def coverage_clip(values: Sequence[float], low: float = 0.0, high: float = 1000.0) -> list[float]:
    """Clip per-base read coverage values into [low, high]."""
    xs = _as_floats(values, "coverage_clip")
    if high < low:
        raise MeasurementError("coverage_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def coverage_log_transform(values: Sequence[float], pseudocount: float = 0.5, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for per-base read coverage values; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "coverage_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"coverage_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def coverage_fraction_above(values: Sequence[float], threshold: float = 2.0) -> float:
    """Fraction of per-base read coverage values strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "coverage_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def coverage_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of per-base read coverage values, the first equal to the first value."""
    xs = _as_floats(values, "coverage_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def coverage_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of per-base read coverage values: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "coverage_summary")
    if not xs:
        raise MeasurementError("coverage_summary: no coverage values")
    mu = coverage_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": coverage_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- methylation helpers ------------------------------------------------------------------------------

def methylation_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of per-site methylation fractions.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "methylation_mean")
    if not xs:
        raise MeasurementError("methylation_mean: no methylation values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def methylation_median(values: Sequence[float]) -> float:
    """Median of per-site methylation fractions; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "methylation_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("methylation_median: no methylation values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def methylation_rolling_mean(values: Sequence[float], window: int = 5) -> list[float]:
    """Means of every full window of per-site methylation fractions, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "methylation_rolling_mean")
    if window < 1:
        raise MeasurementError("methylation_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def methylation_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of per-site methylation fractions with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "methylation_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def methylation_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale per-site methylation fractions linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "methylation_min_max_scale")
    if high <= low:
        raise MeasurementError("methylation_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def methylation_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of per-site methylation fractions with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "methylation_quantile"))
    if not xs:
        raise MeasurementError("methylation_quantile: no methylation values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("methylation_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def methylation_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count per-site methylation fractions per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "methylation_bin_counts")
    es = _as_floats(edges, "methylation_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("methylation_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def methylation_clip(values: Sequence[float], low: float = -5.0, high: float = 1000.0) -> list[float]:
    """Clip per-site methylation fractions into [low, high]."""
    xs = _as_floats(values, "methylation_clip")
    if high < low:
        raise MeasurementError("methylation_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def methylation_log_transform(values: Sequence[float], pseudocount: float = 1.0, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for per-site methylation fractions; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "methylation_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"methylation_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def methylation_fraction_above(values: Sequence[float], threshold: float = 0.1) -> float:
    """Fraction of per-site methylation fractions strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "methylation_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def methylation_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of per-site methylation fractions, the first equal to the first value."""
    xs = _as_floats(values, "methylation_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def methylation_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of per-site methylation fractions: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "methylation_summary")
    if not xs:
        raise MeasurementError("methylation_summary: no methylation values")
    mu = methylation_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": methylation_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- abundance helpers --------------------------------------------------------------------------------

def abundance_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of relative taxon abundances.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "abundance_mean")
    if not xs:
        raise MeasurementError("abundance_mean: no abundance values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def abundance_median(values: Sequence[float]) -> float:
    """Median of relative taxon abundances; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "abundance_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("abundance_median: no abundance values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def abundance_rolling_mean(values: Sequence[float], window: int = 7) -> list[float]:
    """Means of every full window of relative taxon abundances, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "abundance_rolling_mean")
    if window < 1:
        raise MeasurementError("abundance_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def abundance_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of relative taxon abundances with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "abundance_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def abundance_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale relative taxon abundances linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "abundance_min_max_scale")
    if high <= low:
        raise MeasurementError("abundance_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def abundance_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of relative taxon abundances with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "abundance_quantile"))
    if not xs:
        raise MeasurementError("abundance_quantile: no abundance values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("abundance_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def abundance_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count relative taxon abundances per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "abundance_bin_counts")
    es = _as_floats(edges, "abundance_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("abundance_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def abundance_clip(values: Sequence[float], low: float = -5.0, high: float = 1.0) -> list[float]:
    """Clip relative taxon abundances into [low, high]."""
    xs = _as_floats(values, "abundance_clip")
    if high < low:
        raise MeasurementError("abundance_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def abundance_log_transform(values: Sequence[float], pseudocount: float = 1.0, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for relative taxon abundances; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "abundance_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"abundance_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def abundance_fraction_above(values: Sequence[float], threshold: float = 0.5) -> float:
    """Fraction of relative taxon abundances strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "abundance_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def abundance_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of relative taxon abundances, the first equal to the first value."""
    xs = _as_floats(values, "abundance_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def abundance_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of relative taxon abundances: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "abundance_summary")
    if not xs:
        raise MeasurementError("abundance_summary: no abundance values")
    mu = abundance_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": abundance_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- quality helpers ----------------------------------------------------------------------------------

def quality_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of per-read mean base qualities.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "quality_mean")
    if not xs:
        raise MeasurementError("quality_mean: no quality values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def quality_median(values: Sequence[float]) -> float:
    """Median of per-read mean base qualities; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "quality_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("quality_median: no quality values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def quality_rolling_mean(values: Sequence[float], window: int = 9) -> list[float]:
    """Means of every full window of per-read mean base qualities, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "quality_rolling_mean")
    if window < 1:
        raise MeasurementError("quality_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def quality_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of per-read mean base qualities with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "quality_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def quality_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale per-read mean base qualities linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "quality_min_max_scale")
    if high <= low:
        raise MeasurementError("quality_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def quality_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of per-read mean base qualities with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "quality_quantile"))
    if not xs:
        raise MeasurementError("quality_quantile: no quality values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("quality_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def quality_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count per-read mean base qualities per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "quality_bin_counts")
    es = _as_floats(edges, "quality_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("quality_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def quality_clip(values: Sequence[float], low: float = -5.0, high: float = 1.0) -> list[float]:
    """Clip per-read mean base qualities into [low, high]."""
    xs = _as_floats(values, "quality_clip")
    if high < low:
        raise MeasurementError("quality_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def quality_log_transform(values: Sequence[float], pseudocount: float = 1.0, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for per-read mean base qualities; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "quality_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"quality_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def quality_fraction_above(values: Sequence[float], threshold: float = 10.0) -> float:
    """Fraction of per-read mean base qualities strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "quality_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def quality_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of per-read mean base qualities, the first equal to the first value."""
    xs = _as_floats(values, "quality_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def quality_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of per-read mean base qualities: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "quality_summary")
    if not xs:
        raise MeasurementError("quality_summary: no quality values")
    mu = quality_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": quality_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- depth helpers ------------------------------------------------------------------------------------

def depth_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of per-sample sequencing depths.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "depth_mean")
    if not xs:
        raise MeasurementError("depth_mean: no depth values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def depth_median(values: Sequence[float]) -> float:
    """Median of per-sample sequencing depths; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "depth_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("depth_median: no depth values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def depth_rolling_mean(values: Sequence[float], window: int = 5) -> list[float]:
    """Means of every full window of per-sample sequencing depths, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "depth_rolling_mean")
    if window < 1:
        raise MeasurementError("depth_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def depth_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of per-sample sequencing depths with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "depth_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def depth_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale per-sample sequencing depths linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "depth_min_max_scale")
    if high <= low:
        raise MeasurementError("depth_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def depth_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of per-sample sequencing depths with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "depth_quantile"))
    if not xs:
        raise MeasurementError("depth_quantile: no depth values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("depth_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def depth_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count per-sample sequencing depths per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "depth_bin_counts")
    es = _as_floats(edges, "depth_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("depth_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def depth_clip(values: Sequence[float], low: float = 0.0, high: float = 1000.0) -> list[float]:
    """Clip per-sample sequencing depths into [low, high]."""
    xs = _as_floats(values, "depth_clip")
    if high < low:
        raise MeasurementError("depth_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def depth_log_transform(values: Sequence[float], pseudocount: float = 1.0, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for per-sample sequencing depths; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "depth_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"depth_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def depth_fraction_above(values: Sequence[float], threshold: float = 2.0) -> float:
    """Fraction of per-sample sequencing depths strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "depth_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def depth_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of per-sample sequencing depths, the first equal to the first value."""
    xs = _as_floats(values, "depth_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def depth_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of per-sample sequencing depths: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "depth_summary")
    if not xs:
        raise MeasurementError("depth_summary: no depth values")
    mu = depth_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": depth_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- intensity helpers --------------------------------------------------------------------------------

def intensity_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of per-spot fluorescence intensities.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "intensity_mean")
    if not xs:
        raise MeasurementError("intensity_mean: no intensity values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def intensity_median(values: Sequence[float]) -> float:
    """Median of per-spot fluorescence intensities; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "intensity_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("intensity_median: no intensity values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def intensity_rolling_mean(values: Sequence[float], window: int = 5) -> list[float]:
    """Means of every full window of per-spot fluorescence intensities, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "intensity_rolling_mean")
    if window < 1:
        raise MeasurementError("intensity_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def intensity_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of per-spot fluorescence intensities with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "intensity_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def intensity_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale per-spot fluorescence intensities linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "intensity_min_max_scale")
    if high <= low:
        raise MeasurementError("intensity_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def intensity_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of per-spot fluorescence intensities with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "intensity_quantile"))
    if not xs:
        raise MeasurementError("intensity_quantile: no intensity values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("intensity_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def intensity_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count per-spot fluorescence intensities per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "intensity_bin_counts")
    es = _as_floats(edges, "intensity_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("intensity_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def intensity_clip(values: Sequence[float], low: float = -1.0, high: float = 1.0) -> list[float]:
    """Clip per-spot fluorescence intensities into [low, high]."""
    xs = _as_floats(values, "intensity_clip")
    if high < low:
        raise MeasurementError("intensity_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def intensity_log_transform(values: Sequence[float], pseudocount: float = 0.5, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for per-spot fluorescence intensities; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "intensity_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"intensity_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def intensity_fraction_above(values: Sequence[float], threshold: float = 0.1) -> float:
    """Fraction of per-spot fluorescence intensities strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "intensity_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def intensity_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of per-spot fluorescence intensities, the first equal to the first value."""
    xs = _as_floats(values, "intensity_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def intensity_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of per-spot fluorescence intensities: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "intensity_summary")
    if not xs:
        raise MeasurementError("intensity_summary: no intensity values")
    mu = intensity_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": intensity_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- signal helpers -----------------------------------------------------------------------------------

def signal_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of per-bin chromatin signal values.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "signal_mean")
    if not xs:
        raise MeasurementError("signal_mean: no signal values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def signal_median(values: Sequence[float]) -> float:
    """Median of per-bin chromatin signal values; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "signal_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("signal_median: no signal values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def signal_rolling_mean(values: Sequence[float], window: int = 3) -> list[float]:
    """Means of every full window of per-bin chromatin signal values, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "signal_rolling_mean")
    if window < 1:
        raise MeasurementError("signal_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def signal_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of per-bin chromatin signal values with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "signal_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def signal_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale per-bin chromatin signal values linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "signal_min_max_scale")
    if high <= low:
        raise MeasurementError("signal_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def signal_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of per-bin chromatin signal values with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "signal_quantile"))
    if not xs:
        raise MeasurementError("signal_quantile: no signal values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("signal_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def signal_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count per-bin chromatin signal values per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "signal_bin_counts")
    es = _as_floats(edges, "signal_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("signal_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def signal_clip(values: Sequence[float], low: float = -1.0, high: float = 1000.0) -> list[float]:
    """Clip per-bin chromatin signal values into [low, high]."""
    xs = _as_floats(values, "signal_clip")
    if high < low:
        raise MeasurementError("signal_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def signal_log_transform(values: Sequence[float], pseudocount: float = 0.5, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for per-bin chromatin signal values; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "signal_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"signal_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def signal_fraction_above(values: Sequence[float], threshold: float = 10.0) -> float:
    """Fraction of per-bin chromatin signal values strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "signal_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def signal_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of per-bin chromatin signal values, the first equal to the first value."""
    xs = _as_floats(values, "signal_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def signal_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of per-bin chromatin signal values: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "signal_summary")
    if not xs:
        raise MeasurementError("signal_summary: no signal values")
    mu = signal_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": signal_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- count helpers ------------------------------------------------------------------------------------

def count_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of per-feature read counts.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "count_mean")
    if not xs:
        raise MeasurementError("count_mean: no count values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def count_median(values: Sequence[float]) -> float:
    """Median of per-feature read counts; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "count_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("count_median: no count values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def count_rolling_mean(values: Sequence[float], window: int = 5) -> list[float]:
    """Means of every full window of per-feature read counts, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "count_rolling_mean")
    if window < 1:
        raise MeasurementError("count_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def count_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of per-feature read counts with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "count_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def count_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale per-feature read counts linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "count_min_max_scale")
    if high <= low:
        raise MeasurementError("count_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def count_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of per-feature read counts with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "count_quantile"))
    if not xs:
        raise MeasurementError("count_quantile: no count values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("count_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def count_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count per-feature read counts per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "count_bin_counts")
    es = _as_floats(edges, "count_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("count_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def count_clip(values: Sequence[float], low: float = -5.0, high: float = 1000.0) -> list[float]:
    """Clip per-feature read counts into [low, high]."""
    xs = _as_floats(values, "count_clip")
    if high < low:
        raise MeasurementError("count_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def count_log_transform(values: Sequence[float], pseudocount: float = 0.5, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for per-feature read counts; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "count_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"count_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def count_fraction_above(values: Sequence[float], threshold: float = 0.5) -> float:
    """Fraction of per-feature read counts strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "count_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def count_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of per-feature read counts, the first equal to the first value."""
    xs = _as_floats(values, "count_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def count_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of per-feature read counts: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "count_summary")
    if not xs:
        raise MeasurementError("count_summary: no count values")
    mu = count_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": count_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- ratio helpers ------------------------------------------------------------------------------------

def ratio_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of per-gene allelic ratios.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "ratio_mean")
    if not xs:
        raise MeasurementError("ratio_mean: no ratio values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def ratio_median(values: Sequence[float]) -> float:
    """Median of per-gene allelic ratios; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "ratio_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("ratio_median: no ratio values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def ratio_rolling_mean(values: Sequence[float], window: int = 3) -> list[float]:
    """Means of every full window of per-gene allelic ratios, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "ratio_rolling_mean")
    if window < 1:
        raise MeasurementError("ratio_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def ratio_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of per-gene allelic ratios with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "ratio_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def ratio_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale per-gene allelic ratios linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "ratio_min_max_scale")
    if high <= low:
        raise MeasurementError("ratio_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def ratio_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of per-gene allelic ratios with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "ratio_quantile"))
    if not xs:
        raise MeasurementError("ratio_quantile: no ratio values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("ratio_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def ratio_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count per-gene allelic ratios per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "ratio_bin_counts")
    es = _as_floats(edges, "ratio_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("ratio_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def ratio_clip(values: Sequence[float], low: float = -5.0, high: float = 1.0) -> list[float]:
    """Clip per-gene allelic ratios into [low, high]."""
    xs = _as_floats(values, "ratio_clip")
    if high < low:
        raise MeasurementError("ratio_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def ratio_log_transform(values: Sequence[float], pseudocount: float = 0.5, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for per-gene allelic ratios; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "ratio_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"ratio_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def ratio_fraction_above(values: Sequence[float], threshold: float = 10.0) -> float:
    """Fraction of per-gene allelic ratios strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "ratio_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def ratio_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of per-gene allelic ratios, the first equal to the first value."""
    xs = _as_floats(values, "ratio_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def ratio_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of per-gene allelic ratios: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "ratio_summary")
    if not xs:
        raise MeasurementError("ratio_summary: no ratio values")
    mu = ratio_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": ratio_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- fragment helpers ---------------------------------------------------------------------------------

def fragment_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of sequenced fragment lengths.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "fragment_mean")
    if not xs:
        raise MeasurementError("fragment_mean: no fragment values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def fragment_median(values: Sequence[float]) -> float:
    """Median of sequenced fragment lengths; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "fragment_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("fragment_median: no fragment values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def fragment_rolling_mean(values: Sequence[float], window: int = 5) -> list[float]:
    """Means of every full window of sequenced fragment lengths, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "fragment_rolling_mean")
    if window < 1:
        raise MeasurementError("fragment_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def fragment_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of sequenced fragment lengths with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "fragment_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def fragment_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale sequenced fragment lengths linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "fragment_min_max_scale")
    if high <= low:
        raise MeasurementError("fragment_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def fragment_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of sequenced fragment lengths with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "fragment_quantile"))
    if not xs:
        raise MeasurementError("fragment_quantile: no fragment values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("fragment_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def fragment_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count sequenced fragment lengths per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "fragment_bin_counts")
    es = _as_floats(edges, "fragment_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("fragment_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def fragment_clip(values: Sequence[float], low: float = 0.0, high: float = 100.0) -> list[float]:
    """Clip sequenced fragment lengths into [low, high]."""
    xs = _as_floats(values, "fragment_clip")
    if high < low:
        raise MeasurementError("fragment_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def fragment_log_transform(values: Sequence[float], pseudocount: float = 1.0, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for sequenced fragment lengths; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "fragment_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"fragment_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def fragment_fraction_above(values: Sequence[float], threshold: float = 10.0) -> float:
    """Fraction of sequenced fragment lengths strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "fragment_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def fragment_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of sequenced fragment lengths, the first equal to the first value."""
    xs = _as_floats(values, "fragment_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def fragment_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of sequenced fragment lengths: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "fragment_summary")
    if not xs:
        raise MeasurementError("fragment_summary: no fragment values")
    mu = fragment_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": fragment_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- alignment helpers --------------------------------------------------------------------------------

def alignment_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of per-read alignment scores.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "alignment_mean")
    if not xs:
        raise MeasurementError("alignment_mean: no alignment values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def alignment_median(values: Sequence[float]) -> float:
    """Median of per-read alignment scores; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "alignment_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("alignment_median: no alignment values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def alignment_rolling_mean(values: Sequence[float], window: int = 5) -> list[float]:
    """Means of every full window of per-read alignment scores, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "alignment_rolling_mean")
    if window < 1:
        raise MeasurementError("alignment_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def alignment_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of per-read alignment scores with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "alignment_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def alignment_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale per-read alignment scores linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "alignment_min_max_scale")
    if high <= low:
        raise MeasurementError("alignment_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def alignment_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of per-read alignment scores with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "alignment_quantile"))
    if not xs:
        raise MeasurementError("alignment_quantile: no alignment values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("alignment_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def alignment_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count per-read alignment scores per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "alignment_bin_counts")
    es = _as_floats(edges, "alignment_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("alignment_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def alignment_clip(values: Sequence[float], low: float = 0.0, high: float = 1000.0) -> list[float]:
    """Clip per-read alignment scores into [low, high]."""
    xs = _as_floats(values, "alignment_clip")
    if high < low:
        raise MeasurementError("alignment_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def alignment_log_transform(values: Sequence[float], pseudocount: float = 0.5, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for per-read alignment scores; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "alignment_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"alignment_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def alignment_fraction_above(values: Sequence[float], threshold: float = 2.0) -> float:
    """Fraction of per-read alignment scores strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "alignment_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def alignment_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of per-read alignment scores, the first equal to the first value."""
    xs = _as_floats(values, "alignment_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def alignment_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of per-read alignment scores: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "alignment_summary")
    if not xs:
        raise MeasurementError("alignment_summary: no alignment values")
    mu = alignment_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": alignment_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- gc helpers ---------------------------------------------------------------------------------------

def gc_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of per-window GC fractions.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "gc_mean")
    if not xs:
        raise MeasurementError("gc_mean: no gc values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def gc_median(values: Sequence[float]) -> float:
    """Median of per-window GC fractions; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "gc_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("gc_median: no gc values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def gc_rolling_mean(values: Sequence[float], window: int = 5) -> list[float]:
    """Means of every full window of per-window GC fractions, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "gc_rolling_mean")
    if window < 1:
        raise MeasurementError("gc_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def gc_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of per-window GC fractions with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "gc_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def gc_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale per-window GC fractions linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "gc_min_max_scale")
    if high <= low:
        raise MeasurementError("gc_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def gc_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of per-window GC fractions with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "gc_quantile"))
    if not xs:
        raise MeasurementError("gc_quantile: no gc values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("gc_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def gc_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count per-window GC fractions per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "gc_bin_counts")
    es = _as_floats(edges, "gc_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("gc_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def gc_clip(values: Sequence[float], low: float = -5.0, high: float = 100.0) -> list[float]:
    """Clip per-window GC fractions into [low, high]."""
    xs = _as_floats(values, "gc_clip")
    if high < low:
        raise MeasurementError("gc_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def gc_log_transform(values: Sequence[float], pseudocount: float = 0.5, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for per-window GC fractions; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "gc_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"gc_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def gc_fraction_above(values: Sequence[float], threshold: float = 0.5) -> float:
    """Fraction of per-window GC fractions strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "gc_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def gc_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of per-window GC fractions, the first equal to the first value."""
    xs = _as_floats(values, "gc_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def gc_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of per-window GC fractions: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "gc_summary")
    if not xs:
        raise MeasurementError("gc_summary: no gc values")
    mu = gc_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": gc_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }

# -------------------- mapping helpers ----------------------------------------------------------------------------------

def mapping_mean(values: Sequence[float]) -> float:
    """Arithmetic mean of per-read mapping qualities.

    Raises MeasurementError for an empty vector, a non-numeric item or a NaN.
    """
    xs = _as_floats(values, "mapping_mean")
    if not xs:
        raise MeasurementError("mapping_mean: no mapping values")
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)

def mapping_median(values: Sequence[float]) -> float:
    """Median of per-read mapping qualities; the mean of the two middle values for an even count."""
    xs = sorted(_as_floats(values, "mapping_median"))
    n = len(xs)
    if n == 0:
        raise MeasurementError("mapping_median: no mapping values")
    mid = n // 2
    if n % 2 == 1:
        return xs[mid]
    return (xs[mid - 1] + xs[mid]) / 2.0

def mapping_rolling_mean(values: Sequence[float], window: int = 3) -> list[float]:
    """Means of every full window of per-read mapping qualities, left to right.

    A vector of n values gives n - window + 1 means; a window longer than the vector gives no means.
    """
    xs = _as_floats(values, "mapping_rolling_mean")
    if window < 1:
        raise MeasurementError("mapping_rolling_mean: window must be at least 1")
    if window > len(xs):
        return []
    means = []
    for start in range(len(xs) - window + 1):
        chunk = xs[start:start + window]
        means.append(sum(chunk) / window)
    return means

def mapping_zscores(values: Sequence[float]) -> list[float]:
    """Z-scores of per-read mapping qualities with the population standard deviation.

    A constant vector gives all zeros rather than a division by zero.
    """
    xs = _as_floats(values, "mapping_zscores")
    if not xs:
        return []
    mu = sum(xs) / len(xs)
    var = sum((x - mu) ** 2 for x in xs) / len(xs)
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0 for _ in xs]
    return [(x - mu) / sd for x in xs]

def mapping_min_max_scale(values: Sequence[float], low: float = 0.0, high: float = 1.0) -> list[float]:
    """Rescale per-read mapping qualities linearly onto [low, high]; a constant vector maps to low."""
    xs = _as_floats(values, "mapping_min_max_scale")
    if high <= low:
        raise MeasurementError("mapping_min_max_scale: high must exceed low")
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi == lo:
        return [low for _ in xs]
    span = hi - lo
    return [low + (x - lo) / span * (high - low) for x in xs]

def mapping_quantile(values: Sequence[float], q: float) -> float:
    """The q-quantile of per-read mapping qualities with linear interpolation between order statistics (q in [0, 1])."""
    xs = sorted(_as_floats(values, "mapping_quantile"))
    if not xs:
        raise MeasurementError("mapping_quantile: no mapping values")
    if not 0.0 <= q <= 1.0:
        raise MeasurementError("mapping_quantile: q must be within [0, 1]")
    pos = q * (len(xs) - 1)
    lower = int(math.floor(pos))
    upper = min(lower + 1, len(xs) - 1)
    frac = pos - lower
    return xs[lower] + (xs[upper] - xs[lower]) * frac

def mapping_bin_counts(values: Sequence[float], edges: Sequence[float]) -> list[int]:
    """Count per-read mapping qualities per half-open bin [edges[i], edges[i + 1]); the last bin also takes its right edge."""
    xs = _as_floats(values, "mapping_bin_counts")
    es = _as_floats(edges, "mapping_bin_counts edges")
    if len(es) < 2 or any(b <= a for a, b in zip(es, es[1:])):
        raise MeasurementError("mapping_bin_counts: edges must be at least two increasing values")
    counts = [0] * (len(es) - 1)
    for x in xs:
        for i in range(len(es) - 1):
            last = i == len(es) - 2
            if es[i] <= x < es[i + 1] or (last and x == es[i + 1]):
                counts[i] += 1
                break
    return counts

def mapping_clip(values: Sequence[float], low: float = 0.0, high: float = 1000.0) -> list[float]:
    """Clip per-read mapping qualities into [low, high]."""
    xs = _as_floats(values, "mapping_clip")
    if high < low:
        raise MeasurementError("mapping_clip: high must not be below low")
    clipped = []
    for x in xs:
        if x < low:
            clipped.append(low)
        elif x > high:
            clipped.append(high)
        else:
            clipped.append(x)
    return clipped

def mapping_log_transform(values: Sequence[float], pseudocount: float = 0.5, base: float = 2.0) -> list[float]:
    """log_base(x + pseudocount) for per-read mapping qualities; values must stay positive after the pseudocount."""
    xs = _as_floats(values, "mapping_log_transform")
    out = []
    for i, x in enumerate(xs):
        shifted = x + pseudocount
        if shifted <= 0.0:
            raise MeasurementError(f"mapping_log_transform: item {i} is not positive after the pseudocount")
        out.append(math.log(shifted, base))
    return out

def mapping_fraction_above(values: Sequence[float], threshold: float = 2.0) -> float:
    """Fraction of per-read mapping qualities strictly above threshold; 0.0 for an empty vector."""
    xs = _as_floats(values, "mapping_fraction_above")
    if not xs:
        return 0.0
    above = 0
    for x in xs:
        if x > threshold:
            above += 1
    return above / len(xs)

def mapping_cumulative_sum(values: Sequence[float]) -> list[float]:
    """Running totals of per-read mapping qualities, the first equal to the first value."""
    xs = _as_floats(values, "mapping_cumulative_sum")
    out = []
    running = 0.0
    for x in xs:
        running += x
        out.append(running)
    return out

def mapping_summary(values: Sequence[float]) -> dict[str, float]:
    """Summary of per-read mapping qualities: n, mean, median, minimum, maximum and population standard deviation."""
    xs = _as_floats(values, "mapping_summary")
    if not xs:
        raise MeasurementError("mapping_summary: no mapping values")
    mu = mapping_mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
    return {
        "n": float(len(xs)),
        "mean": mu,
        "median": mapping_median(xs),
        "min": min(xs),
        "max": max(xs),
        "sd": sd,
    }


HELPERS = {
    "expression": {
        "mean": expression_mean,
        "median": expression_median,
        "rolling_mean": expression_rolling_mean,
        "zscores": expression_zscores,
        "min_max_scale": expression_min_max_scale,
        "quantile": expression_quantile,
        "bin_counts": expression_bin_counts,
        "clip": expression_clip,
        "log_transform": expression_log_transform,
        "fraction_above": expression_fraction_above,
        "cumulative_sum": expression_cumulative_sum,
        "summary": expression_summary,
    },
    "coverage": {
        "mean": coverage_mean,
        "median": coverage_median,
        "rolling_mean": coverage_rolling_mean,
        "zscores": coverage_zscores,
        "min_max_scale": coverage_min_max_scale,
        "quantile": coverage_quantile,
        "bin_counts": coverage_bin_counts,
        "clip": coverage_clip,
        "log_transform": coverage_log_transform,
        "fraction_above": coverage_fraction_above,
        "cumulative_sum": coverage_cumulative_sum,
        "summary": coverage_summary,
    },
    "methylation": {
        "mean": methylation_mean,
        "median": methylation_median,
        "rolling_mean": methylation_rolling_mean,
        "zscores": methylation_zscores,
        "min_max_scale": methylation_min_max_scale,
        "quantile": methylation_quantile,
        "bin_counts": methylation_bin_counts,
        "clip": methylation_clip,
        "log_transform": methylation_log_transform,
        "fraction_above": methylation_fraction_above,
        "cumulative_sum": methylation_cumulative_sum,
        "summary": methylation_summary,
    },
    "abundance": {
        "mean": abundance_mean,
        "median": abundance_median,
        "rolling_mean": abundance_rolling_mean,
        "zscores": abundance_zscores,
        "min_max_scale": abundance_min_max_scale,
        "quantile": abundance_quantile,
        "bin_counts": abundance_bin_counts,
        "clip": abundance_clip,
        "log_transform": abundance_log_transform,
        "fraction_above": abundance_fraction_above,
        "cumulative_sum": abundance_cumulative_sum,
        "summary": abundance_summary,
    },
    "quality": {
        "mean": quality_mean,
        "median": quality_median,
        "rolling_mean": quality_rolling_mean,
        "zscores": quality_zscores,
        "min_max_scale": quality_min_max_scale,
        "quantile": quality_quantile,
        "bin_counts": quality_bin_counts,
        "clip": quality_clip,
        "log_transform": quality_log_transform,
        "fraction_above": quality_fraction_above,
        "cumulative_sum": quality_cumulative_sum,
        "summary": quality_summary,
    },
    "depth": {
        "mean": depth_mean,
        "median": depth_median,
        "rolling_mean": depth_rolling_mean,
        "zscores": depth_zscores,
        "min_max_scale": depth_min_max_scale,
        "quantile": depth_quantile,
        "bin_counts": depth_bin_counts,
        "clip": depth_clip,
        "log_transform": depth_log_transform,
        "fraction_above": depth_fraction_above,
        "cumulative_sum": depth_cumulative_sum,
        "summary": depth_summary,
    },
    "intensity": {
        "mean": intensity_mean,
        "median": intensity_median,
        "rolling_mean": intensity_rolling_mean,
        "zscores": intensity_zscores,
        "min_max_scale": intensity_min_max_scale,
        "quantile": intensity_quantile,
        "bin_counts": intensity_bin_counts,
        "clip": intensity_clip,
        "log_transform": intensity_log_transform,
        "fraction_above": intensity_fraction_above,
        "cumulative_sum": intensity_cumulative_sum,
        "summary": intensity_summary,
    },
    "signal": {
        "mean": signal_mean,
        "median": signal_median,
        "rolling_mean": signal_rolling_mean,
        "zscores": signal_zscores,
        "min_max_scale": signal_min_max_scale,
        "quantile": signal_quantile,
        "bin_counts": signal_bin_counts,
        "clip": signal_clip,
        "log_transform": signal_log_transform,
        "fraction_above": signal_fraction_above,
        "cumulative_sum": signal_cumulative_sum,
        "summary": signal_summary,
    },
    "count": {
        "mean": count_mean,
        "median": count_median,
        "rolling_mean": count_rolling_mean,
        "zscores": count_zscores,
        "min_max_scale": count_min_max_scale,
        "quantile": count_quantile,
        "bin_counts": count_bin_counts,
        "clip": count_clip,
        "log_transform": count_log_transform,
        "fraction_above": count_fraction_above,
        "cumulative_sum": count_cumulative_sum,
        "summary": count_summary,
    },
    "ratio": {
        "mean": ratio_mean,
        "median": ratio_median,
        "rolling_mean": ratio_rolling_mean,
        "zscores": ratio_zscores,
        "min_max_scale": ratio_min_max_scale,
        "quantile": ratio_quantile,
        "bin_counts": ratio_bin_counts,
        "clip": ratio_clip,
        "log_transform": ratio_log_transform,
        "fraction_above": ratio_fraction_above,
        "cumulative_sum": ratio_cumulative_sum,
        "summary": ratio_summary,
    },
    "fragment": {
        "mean": fragment_mean,
        "median": fragment_median,
        "rolling_mean": fragment_rolling_mean,
        "zscores": fragment_zscores,
        "min_max_scale": fragment_min_max_scale,
        "quantile": fragment_quantile,
        "bin_counts": fragment_bin_counts,
        "clip": fragment_clip,
        "log_transform": fragment_log_transform,
        "fraction_above": fragment_fraction_above,
        "cumulative_sum": fragment_cumulative_sum,
        "summary": fragment_summary,
    },
    "alignment": {
        "mean": alignment_mean,
        "median": alignment_median,
        "rolling_mean": alignment_rolling_mean,
        "zscores": alignment_zscores,
        "min_max_scale": alignment_min_max_scale,
        "quantile": alignment_quantile,
        "bin_counts": alignment_bin_counts,
        "clip": alignment_clip,
        "log_transform": alignment_log_transform,
        "fraction_above": alignment_fraction_above,
        "cumulative_sum": alignment_cumulative_sum,
        "summary": alignment_summary,
    },
    "gc": {
        "mean": gc_mean,
        "median": gc_median,
        "rolling_mean": gc_rolling_mean,
        "zscores": gc_zscores,
        "min_max_scale": gc_min_max_scale,
        "quantile": gc_quantile,
        "bin_counts": gc_bin_counts,
        "clip": gc_clip,
        "log_transform": gc_log_transform,
        "fraction_above": gc_fraction_above,
        "cumulative_sum": gc_cumulative_sum,
        "summary": gc_summary,
    },
    "mapping": {
        "mean": mapping_mean,
        "median": mapping_median,
        "rolling_mean": mapping_rolling_mean,
        "zscores": mapping_zscores,
        "min_max_scale": mapping_min_max_scale,
        "quantile": mapping_quantile,
        "bin_counts": mapping_bin_counts,
        "clip": mapping_clip,
        "log_transform": mapping_log_transform,
        "fraction_above": mapping_fraction_above,
        "cumulative_sum": mapping_cumulative_sum,
        "summary": mapping_summary,
    },
}


def helper(domain: str, name: str):
    """Look up a helper by measurement domain and operation, e.g. helper("coverage", "median")."""
    try:
        return HELPERS[domain][name]
    except KeyError as exc:
        raise MeasurementError(f"no helper {name!r} for domain {domain!r}") from exc
