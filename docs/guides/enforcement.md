# What the checks and controls can enforce

A PASS means a deterministic rule's declared conditions hold for its recorded inputs. Gate GO means the selected requirements passed or were inapplicable under that gate's rules. Scientific validity, novelty, benchmark design, experimental success and the truth of a manuscript require their own evidence and review.

| Surface | Enforced within its declared boundary |
|---|---|
| Checks and evidence | Schema, declared files and recorded hashes, values, contracts, manifests and evidence links. Missing or unreadable inputs are reported explicitly. |
| Runs and resources | Runs launched through Steward acquire configured permits and use declared limits. RTC describes active holders, holding jobs and ground stops from their records. |
| Signed controls | Amendments, unsealing and release clearance verify signed, scoped authorizations. An isolated owner signer and protected executor are required for release effects. |
| Agents and hooks | The rules apply when the tool is invoked. Keep trusted enforcement in CI and the owner-controlled environment. An agent with direct access to Git, credentials or an editable trust root can circumvent controls outside that boundary. |

The CLI records checks and explicit actions. It cannot observe undeclared file reads by arbitrary programs or establish that a signed message was understood by its signer. Protect credentials, trust roots, the executor clock and append-only records under separate owner control. See [Release clearance](publish.md) and the [constitution](https://github.com/MuizZer07/Bio-STEWARD/blob/main/CONSTITUTION.md).
