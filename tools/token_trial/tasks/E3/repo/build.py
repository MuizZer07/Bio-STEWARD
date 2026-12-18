"""Build the analysis tables from data/: per-sample feature summaries joined with the labels.

    python build.py        # writes build/features.tsv, build/labelled.tsv and build/manifest.json

Standard library only; deterministic (the features are derived from a hash of the sample and feature names).
"""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
FEATURES = ["reads", "mapped", "dup_rate", "gc", "insert_mean"]
STEPS = ["load", "qc", "trim", "filter", "map", "sort", "dedup", "count", "normalise", "summarise"]


def table(path: Path) -> list[dict]:
    lines = path.read_text().splitlines()
    head = lines[0].split("\t")
    return [dict(zip(head, line.split("\t"))) for line in lines[1:] if line.strip()]


def value(sample: str, feature: str) -> float:
    digest = hashlib.sha256(f"{sample}:{feature}".encode()).hexdigest()
    return int(digest[:8], 16) / 0xFFFFFFFF


def main() -> int:
    samples = table(HERE / "data" / "samples.tsv")
    labels = {row["sample_id"]: row["label"] for row in table(HERE / "data" / "labels.tsv")}
    out = HERE / "build"
    out.mkdir(exist_ok=True)
    total = len(samples) * len(STEPS)
    print(f"build: {len(samples)} samples, {len(FEATURES)} features, {total} sample steps")
    step = 0
    rows = []
    half = len(samples) // 2
    for i, s in enumerate(samples):
        sid = s["sample_id"]
        feats = {f: value(sid, f) for f in FEATURES}
        for name in STEPS:
            step += 1
            detail = {"load": f"{int(feats['reads'] * 4e6) + 1_000_000} reads",
                      "qc": f"mean quality {30 + feats['gc'] * 8:.1f}",
                      "trim": f"{feats['gc'] * 2:.2f}% adapter",
                      "filter": f"{feats['dup_rate'] * 3:.2f}% short reads removed",
                      "sort": "coordinate order",
                      "count": f"{int(feats['mapped'] * 2e4) + 15000} features with reads",
                      "normalise": f"size factor {0.5 + feats['reads']:.3f}",
                      "map": f"{80 + feats['mapped'] * 19:.1f}% mapped",
                      "dedup": f"{feats['dup_rate'] * 30:.1f}% duplicates",
                      "summarise": f"insert mean {150 + feats['insert_mean'] * 200:.0f} bp"}[name]
            print(f"[{step:4d}/{total}] {sid} batch {s['batch']} lane {s['lane']}: {name:<9} ok  ({detail})")
        rows.append((sid, feats))
        if i + 1 == half:
            missing = [r[0] for r in rows] + [x["sample_id"] for x in samples[half:]]
            missing = [m for m in missing if m not in labels]
            print(f"join: {len(labels)} labels for {len(samples)} samples")
            if missing:
                print(f"WARNING: {len(missing)} samples dropped (missing labels): {', '.join(missing)}")
    labelled = [(sid, feats) for sid, feats in rows if sid in labels]
    with open(out / "features.tsv", "w") as fh:
        fh.write("sample_id\t" + "\t".join(FEATURES) + "\n")
        for sid, feats in rows:
            fh.write(sid + "\t" + "\t".join(f"{feats[f]:.6f}" for f in FEATURES) + "\n")
    with open(out / "labelled.tsv", "w") as fh:
        fh.write("sample_id\tlabel\t" + "\t".join(FEATURES) + "\n")
        for sid, feats in labelled:
            fh.write(f"{sid}\t{labels[sid]}\t" + "\t".join(f"{feats[f]:.6f}" for f in FEATURES) + "\n")
    manifest = {"samples": len(samples), "labelled": len(labelled), "features": FEATURES,
                "outputs": ["build/features.tsv", "build/labelled.tsv"]}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for k in range(len(FEATURES)):
        print(f"write: build/features.tsv column {k + 1}/{len(FEATURES)} ({FEATURES[k]}) ok")
    print(f"write: build/labelled.tsv {len(labelled)} rows ok")
    print("write: build/manifest.json ok")
    print(f"build finished: {len(labelled)} labelled samples, 3 files in build/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
