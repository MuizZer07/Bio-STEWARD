"""Wrote counts.tsv and job.json here. Made-up counts: 1500 genes, 5 donors who differ a lot, 60 genes up twofold and 40 down twofold by the drug."""
import json, numpy as np, sys
rng=np.random.default_rng(7); G,D=1500,5
base=rng.lognormal(5,1,G); donor=np.exp(rng.normal(0,.8,(G,D))); eff=np.ones(G); eff[:60]=2.0; eff[60:100]=.5
names=[];cols=[];who={}
order=[3,1,5,2,4]
for side,ds in (("veh",[1,2,3,4,5]),("drug",order)):
    for d in ds:
        mu=base*donor[:,d-1]*(eff if side=="drug" else 1); n=20.0
        names.append(f"{side}_{d}"); cols.append(rng.negative_binomial(n,n/(n+mu))); who.setdefault(str(d),[]).append(names[-1])
with open("counts.tsv","w") as f:
    f.write("gene\t"+"\t".join(names)+"\n")
    for i in range(G): f.write(f"g{i+1:04d}\t"+"\t".join(str(c[i]) for c in cols)+"\n")
runs=[dict(model="one",alpha="0.1",filter="no",shrink="no",fdr="0.05",fold="1.2")]
job=dict(inputs={"table":"counts.tsv"},groups={"veh":names[:5],"drug":names[5:]},comparisons=[dict(id="drug",case="drug",control="veh")],runs=runs,seed=1,control_runs=10)
json.dump(job|{"donors":who},open("job.json","w"))
