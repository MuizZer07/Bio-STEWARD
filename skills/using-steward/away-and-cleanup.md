# Storage cleanup, and approvals while the human is away

## When the human asks to clean up storage
Run `steward storage scan` and show its table: what, where, which disk, size, and who else uses it. Ask which classes
to clean. `steward storage clean --plan` writes a plan; only the human runs `steward storage clean --apply PLAN`, in a
terminal, where it asks per location. Never delete files yourself, and never suggest deleting a shared cache.

## When the human will be away
Before long work, offer three options:
- **Sign ahead:** spend, runs and unsealing, with a budget and an expiry at the end of the window.
- **Sign later:** a policy change is prepared (`steward authorize prepare policy.change …`); R-33 shows
  "awaiting signature" until the human signs (`steward authorize pending` names the way; `--all-projects` for several).
- **Sign with a passkey** (always offer this first when one is trusted): prepare the request, run `steward authorize phone link --wait` in the background, and send
  the human the link it prints with one plain sentence on what it approves. Carry on with work that does not need it. Exit code 0
  means signed, and it names what; anything else is not signed. If it refuses, or this is a remote machine, send the link without `--wait`. If they paste a code instead (signed on a phone), run `steward authorize receive CODE`. A chat "yes" is never a signature. No passkey here yet:
  `steward authorize phone add --existing` uses one they have in another project; `steward authorize phone add` makes one.

Never prepare an approval broader than the work needs, and never sign one yourself.
