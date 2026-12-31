"""`steward release plan TAG` (1.6.0): the steps of one release in order, and what each waits for. It reads this checkout
only, writes nothing and uses no network, so what happens on GitHub, PyPI or a marketplace is named, never claimed."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import authorize as az
from . import signing
from .fsutil import git_run
from .ledger import LedgerError

DONE, WAITS, NEXT, UNSEEN = "done", "waits for a signature", "to do", "not visible from here"


def _clearance(root: Path, cfg: Any, action: str, tag: str | None, commit: str | None) -> tuple[str, str]:
    """The newest clearance for this action, tag and commit: (state, what to do)."""
    if cfg.policy is None:
        return NEXT, "add [policy] and pin a signer first (steward authorize pin)"
    try:
        used, outcomes = az.consumed_nonces(root, cfg), az.release_outcomes(root, cfg)
    except (az.AuthError, LedgerError, OSError, ValueError) as e:
        return UNSEEN, f"the authorization ledger cannot be read: {e}"
    for q in az.newest_pending(root, az.pending(root)):
        if q["action"] != action:
            continue
        try:
            plan = json.loads(q["scope"])
        except ValueError:
            continue
        if not isinstance(plan, dict) or plan.get("tag_commit") != commit or (tag is not None and plan.get("tag") != tag):
            continue
        if q["nonce"] in used:
            end = outcomes.get(q["nonce"])
            if end == "completed":
                return DONE, "used"
            return NEXT, (f"the last one was used and its push did not complete ({end or 'no outcome recorded'}): "
                          "look at the public repository, then prepare a new one")
        if q["state"] == "waiting":
            return WAITS, signing.inline(root, cfg, q["nonce"])
        if q["state"] == "signed":
            return NEXT, f"signed: pass --authorization {q['tag']} (expires {q['expires']})"
    return NEXT, "none prepared"


def steps(root: Path, cfg: Any, tag: str) -> list[tuple[str, str, str]]:
    from . import publish as pb
    from .release_readiness import NA, PASS, notices

    got = git_run(root, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}", text=True)
    commit = got.stdout.strip() if got.returncode == 0 else None
    out = [("Tag the release", DONE if commit else NEXT, f"{tag} is {commit[:12]}" if commit else
            f"steward release readiness {tag.removeprefix('v')}, then a person tags {tag}")]
    if commit is None:
        return out
    try:
        st = pb.status(root, cfg) if cfg.publish is not None else None
    except pb.PublishError:
        st = None
    public = bool(st and st["last_public"] and st["last_public_pushed"] and tag not in st["unpublished"])
    if cfg.publish is not None and cfg.publish.mode == "mirror":
        state, what = _clearance(root, cfg, "release.preview", None, commit)
        out.append(("CI preview (optional)", state, what if what != "none prepared" else f"steward release preview {tag} --push"))
        state, what = _clearance(root, cfg, "release.publish", tag, commit)
        out.append(("Release clearance", DONE if public else state,
                    "used" if public else what if what != "none prepared" else f"steward release publish {tag} --push names the request"))
        out.append(("Push to the public repository", DONE if public else NEXT,
                    f"{tag} was pushed" if public else f"steward release publish {tag} --push --authorization TAG"))
    out.append(("Approve and upload where your release is listed", UNSEEN, "GitHub Release, package index, marketplaces"))
    n = notices(root, cfg, tag, [tag])
    if n["state"] != NA:
        out.append(("Tell the consumers", DONE if n["state"] == PASS else NEXT,
                    n["detail"] if n["state"] == PASS else f"steward exchange announce {tag}, once it is public"))
    return out


def text(root: Path, cfg: Any, tag: str) -> str:
    from . import release_news
    from .publish import PublishError, resolve_commit

    news = None
    if cfg.publish is not None:
        try:
            news = release_news.text(root, cfg, resolve_commit(root, f"refs/tags/{tag}"), tag, whole=True)
        except PublishError:
            try:  # a preview names a commit
                return release_news.text(root, cfg, resolve_commit(root, tag), whole=True)
            except PublishError:
                pass
    rows = [f"{i}. {name}: {state}\n     {what}" for i, (name, state, what) in enumerate(steps(root, cfg, tag), 1)]
    return f"Release {tag}, read from this checkout; nothing was changed\n" + "\n".join(rows) + (f"\n\n{news}" if news else "")
