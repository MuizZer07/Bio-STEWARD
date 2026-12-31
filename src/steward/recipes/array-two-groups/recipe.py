"""Two groups of samples in a normalised expression table: SAM (Tusher, Tibshirani and Chu, 2001) with its open choices, the
Mann-Whitney test, or a plain Z (difference of the means over its standard error, each group with its own spread).

Runs in the recipe's own environment, never inside Steward: python -I recipe.py JOB.json OUT.json"""

import gzip
import itertools
import json
import math
import sys

import numpy as np

MOST_REGROUPINGS = 1000


def table(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as f:
        lines = [line.rstrip("\r\n") for line in f if line.strip() and not line.startswith("!")]
    sep = "\t" if "\t" in lines[0] else ","
    head, *body = [[cell.strip().strip('"') for cell in line.split(sep)] for line in lines]
    if any(len(row) != len(head) for row in body):
        raise SystemExit("the table has rows of different lengths")

    def num(cell):
        return float(cell) if cell not in ("", "NA", "NaN", "null", "NULL") else math.nan
    return head[1:], [row[0] for row in body], np.array([[num(c) for c in row[1:]] for row in body])


def regroupings(n, k, rng):
    """Every way to choose k of n samples, or 1,000 drawn at random where there are more. The first row is not special."""
    if math.comb(n, k) <= MOST_REGROUPINGS:
        chosen = np.array(list(itertools.combinations(range(n), k)))
    else:
        chosen = np.array([rng.permutation(n)[:k] for _ in range(MOST_REGROUPINGS)])
    member = np.zeros((len(chosen), n))
    member[np.arange(len(chosen))[:, None], chosen] = 1
    return member


def differences(x, member):
    """Difference of the means and its pooled standard error, for each row and each grouping."""
    n, k = x.shape[1], int(member[0].sum())
    total, squares, inside = x.sum(1, keepdims=True), (x**2).sum(1, keepdims=True), x @ member.T
    m1, m0 = inside / k, (total - inside) / (n - k)
    rest = squares - k * m1**2 - (n - k) * m0**2
    return m1 - m0, np.sqrt(np.maximum(rest, 0) / (n - 2) * (1 / k + 1 / (n - k)))


def tusher(r, s):
    """The constant s0 that makes the spread of d depend least on s."""
    best, group = (math.inf, 0.0), np.searchsorted(np.quantile(s, np.linspace(0, 1, 101))[1:-1], s)
    for share in [None, *np.arange(0, 1.01, 0.05)]:
        s0 = 0.0 if share is None else float(np.quantile(s, min(share, 1)))
        with np.errstate(divide="ignore", invalid="ignore"):
            d = r / (s + s0)
        spread = np.array([np.median(np.abs(d[group == g] - np.median(d[group == g]))) / 0.6745 for g in range(100) if (group == g).any()])
        if not np.isfinite(spread).all() or spread.mean() == 0:
            continue
        cv = spread.std(ddof=1) / spread.mean()
        if cv < best[0] - 1e-12:
            best = (cv, s0)
    return best[1]


def sam(x, case, member, all_r, all_s, run):
    r, s = (v[:, 0] for v in differences(x, case[None, :]))
    s0 = {"tusher": lambda: tusher(r, s), "zero": lambda: 0.0, "median": lambda: float(np.median(s))}[run["constant"]]()
    floor = 1e-6                                  # far below the spread of any measured row; it only keeps rounding from deciding
    d, null = r / np.maximum(s + s0, floor), np.sort(all_r / np.maximum(all_s + s0, floor), axis=0)
    expected, order = null.mean(1), np.argsort(d, kind="stable")
    ranked, q25, q75 = d[order], *np.quantile(null, [0.25, 0.75])
    unchanged = min(1.0, float(((d > q25) & (d < q75)).mean() / 0.5))
    gap, middle, cut = ranked - expected, int(np.searchsorted(expected, 0)), None
    for delta in np.arange(0.05, 6, 0.01):
        up, down = np.where(gap[middle:] >= delta)[0], np.where(gap[:middle] <= -delta)[0]
        high = ranked[middle + up[0]] if len(up) else math.inf
        low = ranked[down[-1]] if len(down) else -math.inf
        called = int((d >= high).sum() + (d <= low).sum())
        if not called:
            break
        false = (null >= high).sum(0) + (null <= low).sum(0)
        false = false.mean() if run["false_calls"] == "mean" else np.median(false)
        if unchanged * false / called < float(run["fdr"]):
            cut = (high, low)
            break
    if cut is None:
        return [], []
    fold, least = folds(x, case, run), math.log2(float(run["fold"]))
    return np.where((d >= cut[0]) & (fold >= least))[0], np.where((d <= cut[1]) & (fold <= -least))[0]


def share_below(z):
    """Two-sided p of a normal Z."""
    return np.vectorize(math.erfc, otypes=[float])(np.abs(z) / math.sqrt(2))


def mann_whitney(x, side):
    """(sign, two-sided p) by the normal approximation, with ties and the correction for continuity."""
    n, k = x.shape[1], int(side.sum())
    order = np.argsort(x, axis=1, kind="stable")
    ranked = np.take_along_axis(x, order, axis=1)
    new = np.concatenate([np.ones((len(x), 1), bool), ranked[:, 1:] != ranked[:, :-1]], axis=1)
    group = np.cumsum(new, axis=1) - 1 + (np.arange(len(x)) * n)[:, None]        # a number for every run of equal values
    size = np.bincount(group.ravel(), minlength=len(x) * n).astype(float)
    total = np.bincount(group.ravel(), weights=np.tile(np.arange(1, n + 1), len(x)), minlength=len(x) * n)
    ranks = np.empty_like(x)
    np.put_along_axis(ranks, order, (total / np.maximum(size, 1))[group], axis=1)
    ties = (size**3 - size).reshape(len(x), n).sum(1)
    off = ranks[:, side == 1].sum(1) - k * (n + 1) / 2
    spread = np.sqrt(k * (n - k) / 12 * (n + 1 - ties / (n * (n - 1))))
    return np.sign(off), share_below(np.maximum(np.abs(off) - 0.5, 0) / np.maximum(spread, 1e-12))


def plain_z(x, side):
    a, b = x[:, side == 1], x[:, side == 0]
    z = (a.mean(1) - b.mean(1)) / np.maximum(np.sqrt(a.var(1, ddof=1) / a.shape[1] + b.var(1, ddof=1) / b.shape[1]), 1e-12)
    return np.sign(z), share_below(z)


def false_share(p):
    """Benjamini and Hochberg's adjusted p-values."""
    order = np.argsort(p)
    out = np.empty_like(p)
    out[order] = np.minimum(np.minimum.accumulate((p[order] * len(p) / np.arange(1, len(p) + 1))[::-1])[::-1], 1)
    return out


def ranked_test(x, side, run):
    sign, p = {"mann-whitney": mann_whitney, "z": plain_z}[run["test"]](x, side)
    called = false_share(p) < float(run["fdr"]) if run["cutoff"] == "fdr" else p * len(p) <= float(run["expected_false"])
    fold, least = folds(x, side, run), math.log2(float(run["fold"]))
    return np.where(called & (sign > 0) & (fold >= least))[0], np.where(called & (sign < 0) & (fold <= -least))[0]


def folds(x, side, run):
    if run["fold_change"] == "raw":
        return np.log2((2 ** x[:, side == 1]).mean(1) / (2 ** x[:, side == 0]).mean(1))
    return x[:, side == 1].mean(1) - x[:, side == 0].mean(1)


def shuffled(label, rng, most):
    """Different wrong groupings: never the true one, nor the same two groups with their names exchanged."""
    def key(side):
        return frozenset([frozenset(np.where(side == g)[0].tolist()) for g in (0, 1)])
    seen, out = {key(label)}, []
    for _ in range(200 * most):
        side = rng.permutation(label)
        if len(out) < most and key(side) not in seen:
            seen.add(key(side))
            out.append(side)
    return out


def main(job):
    names, rows, x = table(job["inputs"]["table"])
    case, control = job["groups"]["case"], job["groups"]["control"]
    missing = [s for s in [*case, *control] if s not in names]
    if missing:
        raise SystemExit(f"not a column of the table: {', '.join(missing[:5])}")
    x = x[:, [names.index(s) for s in [*control, *case]]]
    whole = np.isfinite(x).all(1)
    flat = whole & (np.ptp(np.where(np.isfinite(x), x, 0), axis=1) == 0)
    x, rows = x[whole & ~flat], [r for r, ok in zip(rows, whole & ~flat) if ok]
    if len(rows) < 100:
        raise SystemExit(f"{len(rows)} complete rows are too few for this test")
    label, rng = np.array([0] * len(control) + [1] * len(case)), np.random.default_rng(job["seed"])
    member, largest, notes = regroupings(len(label), len(case), rng), x.max(), []
    if largest > 40:                              # as Affymetrix's own software gives them
        if x.min() < 0:
            raise SystemExit(f"values from {x.min():.0f} to {largest:.0f} are neither log2 values nor plain ones")
        notes.append(f"the table holds plain values up to {largest:.0f}: their log2 was taken, with 1 as the lowest value")
        x = np.log2(np.maximum(x, 1))
    tests = {run["test"] for run in job["runs"]}
    if tests - {"sam"} and min(len(case), len(control)) < 10:
        raise SystemExit("the Mann-Whitney test and Z are used here with ten samples or more on each side; below that their p-values are not to be trusted")
    ready = {}

    def table_for(run):
        """The rows and values that this setting keeps, and SAM's regroupings of them."""
        key = (run["per_sample"], run["least"])
        if key not in ready:
            keep = np.ones(len(x), bool)
            if float(run["least"]) > 0:
                enough = x >= math.log2(max(float(run["least"]), 1))
                keep = (enough[:, label == 1].mean(1) >= 0.5) | (enough[:, label == 0].mean(1) >= 0.5)
            y = x - np.median(x, axis=0) + np.median(x) if run["per_sample"] == "yes" else x
            y = y[keep]
            if len(y) < 100:
                raise SystemExit(f"{len(y)} rows reach {run['least']}, too few for this test")
            ready[key] = (y, np.where(keep)[0], *(differences(y, member) if "sam" in tests else (None, None)))
        return ready[key]

    def called(run, side):
        y, _, all_r, all_s = table_for(run)
        return sam(y, side, member, all_r, all_s, run) if run["test"] == "sam" else ranked_test(y, side, run)
    out, listed = [], []
    for run in job["runs"]:
        up, down = called(run, label)
        kept = table_for(run)[1]
        out.append({"up": len(up), "down": len(down), "changed": len(up) + len(down), "rows": len(kept)})
        if len(out) == 1:
            listed = [{"id": rows[kept[i]], "direction": w} for w, found in (("up", up), ("down", down)) for i in found]
    found = [sum(map(len, called(job["runs"][0], side))) for side in shuffled(label, rng, job["control_runs"])]
    notes += [f"{len(rows)} rows, {int((~whole).sum())} left out for missing values, {int(flat.sum())} because all samples are the same", f"control: {len(found)} different wrong groupings"]
    if "sam" in tests:
        notes.append(f"{len(member)} regroupings" + ("" if math.comb(len(label), len(case)) > MOST_REGROUPINGS else ", all there are"))
    names = {"sam": "SAM", "mann-whitney": "Mann-Whitney test", "z": "Z test"}
    return {"program": f"{', '.join(names[t] for t in names if t in tests)} in NumPy {np.__version__}", "values": out, "control": found, "notes": notes,
            "tables": {"called.csv": listed}}


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        result = main(json.load(f))
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(result, f)
