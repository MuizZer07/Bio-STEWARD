"""Counts for each gene: PyDESeq2 for each comparison, with the choices that papers often leave out.

Runs in the recipe's own environment, never inside Steward: python -I recipe.py JOB.json OUT.json"""

import csv
import gzip
import itertools
import json
import math
import sys

import numpy as np
import pandas as pd
import pydeseq2
from pydeseq2.dds import DeseqDataSet
from pydeseq2.ds import DeseqStats


def table(path):
    """The table with its genes as names, also when R wrote it and nothing stands above the genes."""
    with open(path, "rb") as raw:
        packed = raw.read(2) == b"\x1f\x8b"
    with (gzip.open if packed else open)(path, "rt", encoding="utf-8-sig", errors="replace", newline="") as f:
        first = f.readline().rstrip("\r\n")
        sep = next((s for s in "\t,;" if s in first), None)
        head = next(csv.reader([first], delimiter=sep)) if sep else next(csv.reader([" ".join(first.split())], delimiter=" "))
        raw = pd.read_csv(f, sep=sep or r"\s+", header=None, dtype={0: str}, na_values=[], keep_default_na=False)
    if len(head) == raw.shape[1] - 1:
        head = ["", *head]
    if len(head) != raw.shape[1]:
        raise SystemExit(f"the first line of the table has {len(head)} names for {raw.shape[1]} columns")
    genes, raw.columns = raw[0].tolist(), head
    raw = raw.iloc[:, 1:]
    raw.index = genes
    return raw


def fit(counts, groups, reference, few, donors=None):
    """`groups`: sample -> group. The reference group comes first, so that its coefficients can be shrunk.
    `donors`: sample -> donor, when each donor is compared with themselves."""
    x = counts.loc[list(groups)]
    if few:
        x = x.loc[:, x.sum() >= 10]
    order = [reference, *sorted(set(groups.values()) - {reference})]
    about = pd.DataFrame({"group": pd.Categorical(list(groups.values()), categories=order)}, index=list(groups))
    if donors:
        about["donor"] = pd.Categorical([f"d{donors[s]}" for s in groups])       # names, also when they look like numbers
    dds = DeseqDataSet(counts=x, metadata=about, design="~donor + group" if donors else "~group", quiet=True, n_cpus=2)
    dds.deseq2()
    return dds


def compare(dds, case, control, alpha, shrink):
    stats = DeseqStats(dds, contrast=["group", case, control], alpha=alpha, quiet=True, n_cpus=2)
    stats.summary()
    if shrink:
        stats.lfc_shrink(coeff=f"group[T.{case}]")
    return stats.results_df


def called(res, fdr, fold):
    least = math.log2(fold)
    return (set(res.index[(res.padj < fdr) & (res.log2FoldChange > least)]), set(res.index[(res.padj < fdr) & (res.log2FoldChange < -least)]))


def main(job):
    path = job["inputs"]["table"]
    raw = table(path)
    comparisons, groups = job["comparisons"], job["groups"]
    donors = {s: d for d, own in job.get("donors", {}).items() for s in own}
    samples = {s: g for g, members in groups.items() for s in members}
    missing = [s for s in samples if s not in raw.columns]
    if missing:
        raise SystemExit(f"not a column of the table: {', '.join(missing[:5])}")
    counts = raw[list(samples)]
    if not all(pd.api.types.is_numeric_dtype(t) for t in counts.dtypes) or (counts.to_numpy() < 0).any() or (counts.to_numpy() % 1 != 0).any():
        raise SystemExit("the table does not hold whole counts; this recipe cannot use normalised values")
    counts.index = [f"{n}.{k}" if k else str(n) for n, k in zip(counts.index, counts.groupby(level=0).cumcount())]
    counts, fits, tested, out, tables = counts.T.astype(int), {}, {}, [], {}
    for run in job["runs"]:
        few, shrink = run["filter"] == "yes", run["shrink"] == "yes"
        found, values = {}, {}
        for c in comparisons:
            part = samples if run["model"] == "one" else {s: g for s, g in samples.items() if g in (c["case"], c["control"])}
            key = (tuple(part), c["control"], few)
            if key not in fits:
                fits[key] = fit(counts, part, c["control"], few, donors)
            test = (*key, c["case"], run["alpha"], shrink)
            if test not in tested:
                tested[test] = compare(fits[key], c["case"], c["control"], float(run["alpha"]), shrink)
            res = tested[test]
            found[c["id"]] = called(res, float(run["fdr"]), float(run["fold"]))
            values |= {f"{c['id']}.up": len(found[c["id"]][0]), f"{c['id']}.down": len(found[c["id"]][1])}
            if not out:
                tables[f"{c['id']}.csv"] = [{"gene": g, "log2_fold_change": r.log2FoldChange, "statistic": r.stat, "p": r.pvalue, "adjusted_p": r.padj}
                                            for g, r in res.iterrows()]
        for a, b in itertools.combinations(found, 2):
            values |= {f"{a}+{b}.up": len(found[a][0] & found[b][0]), f"{a}+{b}.down": len(found[a][1] & found[b][1])}
        out.append(values)
        print(f"{len(out)} of {len(job['runs'])} settings done", flush=True)
    control = regrouped(counts, groups, comparisons[0], job, donors)
    return {"program": f"PyDESeq2 {pydeseq2.__version__}", "values": out, "control": control, "tables": tables,
            "notes": [f"{counts.shape[1]} genes, {counts.shape[0]} samples", f"control: {len(control)} different {'exchanges' if donors else 'regroupings'}",
                      *([f"{len(set(donors.values()))} donors, each compared with themselves"] if donors else [])]}


def exchanged(a, b, donors, rng, most):
    """The new "case" sides when half of the donors have their two samples exchanged. The mirror of a side is the same test."""
    one, two = ({donors[s]: s for s in side} for side in (a, b))
    who = sorted(one)
    if math.comb(len(who), len(who) // 2) <= 5000:
        halves = [frozenset(h) for h in itertools.combinations(who, len(who) // 2)]
        halves = [h for h in halves if 2 * len(h) < len(who) or who[0] in h]     # of two halves of the same size, one
        halves = [halves[i] for i in rng.permutation(len(halves))[:most]]
    else:
        halves = [frozenset(rng.permutation(who)[:len(who) // 2]) for _ in range(most)]
    return [([one[d] for d in who if d not in h], [two[d] for d in who if d in h]) for h in halves]


def regrouped(counts, groups, c, job, donors=None):
    """The first comparison with half of each group on either side: whatever the treatment did is spread over both.
    With donors, treated and untreated are exchanged within half of them, so that each still stands on both sides."""
    a, b = groups[c["case"]], groups[c["control"]]
    splits = [(x, y) for x in itertools.combinations(a, len(a) // 2) for y in itertools.combinations(b, len(b) - len(b) // 2)] \
        if math.comb(len(a), len(a) // 2) * math.comb(len(b), len(b) // 2) <= 5000 else []
    whole = {*a, *b}
    splits = list({frozenset([frozenset([*x, *y]), frozenset(whole - {*x, *y})]): (x, y) for x, y in splits}.values())   # exchanged sides are the same split
    rng, out, run = np.random.default_rng(job["seed"]), [], job["runs"][0]
    if donors:
        chosen = exchanged(a, b, donors, rng, job["control_runs"])
    elif splits:
        chosen = [splits[i] for i in rng.permutation(len(splits))[:job["control_runs"]]]
    else:
        chosen = [(rng.permutation(a)[:len(a) // 2], rng.permutation(b)[:len(b) - len(b) // 2]) for _ in range(job["control_runs"])]
    for x, y in chosen:
        side = {s: "case" if s in {*x, *y} else "control" for s in [*a, *b]}
        dds = fit(counts, side, "control", run["filter"] == "yes", donors)
        res = compare(dds, "case", "control", float(run["alpha"]), run["shrink"] == "yes")
        out.append(sum(map(len, called(res, float(run["fdr"]), float(run["fold"])))))
        print(f"control {len(out)} of {len(chosen)} done", flush=True)
    return out


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        result = main(json.load(f))
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(json.loads(json.dumps(result).replace("NaN", "null")), f)
