## Research-engineering checks (steward)
This repository follows the Bio-STEWARD constitution (`steward constitution`): the top authority for how work is
proposed, decided, recorded, reviewed and released here. Before reporting work as ready:
1. Run `steward check --summary` and read the whole summary line. The `using-steward` skill explains each status.
2. A gate that is NOT ELIGIBLE is not ready. Fix FAIL, then INCOMPLETE. Report every UNKNOWN to the human
   verbatim; never treat it as a pass.
3. Never edit `steward.toml` to make a check pass without telling the human.
4. State the coverage: checks cover declared rules, not scientific validity.
