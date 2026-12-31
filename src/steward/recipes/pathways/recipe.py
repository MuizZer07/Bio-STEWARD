"""Gene sets that sit at the top or the bottom of a ranked list of genes: GSEApy's preranked test.

Runs in the recipe's own environment, never inside Steward: python -I recipe.py JOB.json OUT.json"""

import json
import sys

import gseapy
import numpy as np
import pandas as pd


def test(ranked, sets, run, seed):
    done = gseapy.prerank(rnk=ranked, gene_sets=sets, min_size=int(run["min_size"]), max_size=int(run["max_size"]), permutation_num=1000,
                          weight=float(run["weight"]), outdir=None, no_plot=True, seed=seed, threads=2, verbose=False).res2d
    out = {name: None for name in sets}           # not tested: outside the size limits, which is not the same as no change
    for r in done.itertuples():
        there = float(r[done.columns.get_loc("FDR q-val") + 1]) < float(run["fdr"])
        out[r.Term] = ("up" if float(r.NES) > 0 else "down") if there else "none"
    return out


def main(job):
    lists, sets = {}, {}
    for name, path in job["inputs"].items():
        if name == "gene_sets":
            with open(path, encoding="utf-8") as f:
                sets = {p[0]: p[2:] for p in (line.rstrip("\n").split("\t") for line in f) if len(p) > 2}
        else:
            t = pd.read_csv(path).dropna(subset=["statistic"])
            lists[name] = t.set_index("gene").statistic.astype(float).sort_values(ascending=False, kind="stable")
    if not sets or not lists:
        raise SystemExit("this recipe needs gene_sets (a GMT file) and at least one ranked list")
    known = {g for members in sets.values() for g in members}
    for name, ranked in lists.items():
        share = len(known & set(ranked.index)) / len(known)
        if share < 0.3:
            raise SystemExit(f"only {share:.0%} of the genes in the sets are in {name}: other names, or another species")
    out = []
    for run in job["runs"]:
        out.append({f"{name}.{s}": d for name, ranked in lists.items() for s, d in test(ranked, sets, run, job["seed"]).items()})
    rng, first, found = np.random.default_rng(job["seed"]), next(iter(lists.values())), []
    for _ in range(job["control_runs"]):
        mixed = pd.Series(first.to_numpy(), index=rng.permutation(first.index))
        found.append(sum(d in ("up", "down") for d in test(mixed, sets, job["runs"][0], job["seed"]).values()))
    return {"program": f"GSEApy {gseapy.__version__}", "values": out, "control": found, "tables": {},
            "notes": [f"{len(sets)} gene sets, {sum(v is None for v in out[0].values())} of them not tested in one or more lists"]}


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        result = main(json.load(f))
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(result, f)
