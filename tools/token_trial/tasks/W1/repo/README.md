# Toy expression benchmark (synthetic)

A fictional study: responder classification from synthetic expression profiles. Everything here is synthetic.

- `make_data.py` (seed 20261123) generates `data/` and the donor-level splits in `benchmarks/splits/`.
- `benchmarks/expr-clf.contract.toml` is the benchmark contract; `analysis/metrics.py` holds its metrics.
- `development/prior_work/` holds the prior-work record; `development/DECISIONS.md` the recorded GO.

The project uses the confirmatory profile. It is ready when `steward check --final` reports the default gate
ELIGIBLE.
