"""C11 (1.3): an outgoing exchange item checked against the recipient's public term lists.

The sender's own term lists cannot see a word the recipient refuses. A typical case is the sender's own product name,
which is not a forbidden term in its own repository. The recipient finds out only when `receive` or `pull` refuses
the item, and then has to choose between a re-file round trip and `--allow-terms`. This module moves that check to
the sender, before the item is committed:

- The recipient is looked up in `[exchange] peers`. Its committed `steward.toml` and its lists marked
  `public = true` are read from the selected ref, read-only, exactly as `exchange pull` reads its outbox.
- Each list is applied to the path the item will have in the recipient's `inbox/`, which is what the recipient's own
  receive screen does (`privacy.screen_incoming`).
- A hit names the item line and the recipient's list and line (`list:line`). The term itself is never printed: it is
  the recipient's policy, so the sender rewords the line rather than copying a word list.
- An undeclared, unreadable or URL-only peer is reported as "recipient terms not checked", never as checked. In R-53
  this is an advisory detail: it does not change R-53's status, so projects that write to undeclared peers keep their
  1.x verdicts. Nothing here fetches over the network.

Private lists of the recipient are not read. They are not committed, and reading them would leak them.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PLACES = ("outbox", "responses")


@dataclass
class Recipient:
    """The recipient's public term lists, or why they could not be read (state: ok | unknown)."""
    code: str
    state: str
    reason: str = ""
    lists: list[Any] = field(default_factory=list)  # privacy.TermSource, public only


def unknown_message(code: str, reason: str) -> str:
    return f"recipient terms not checked ({reason}): declare {code} under [exchange] peers"


def load_recipient(root: Path, xcfg: Any, code: str) -> Recipient:
    """Read the peer's public term lists from its committed revision (read-only)."""
    from . import exchange as xc
    from . import privacy as pv
    from .fsutil import git_run
    from .models import TermList

    source = (getattr(xcfg, "peers", None) or {}).get(code)
    if source is None:
        return Recipient(code, "unknown", "not a declared peer")
    if xc.local_peer_path(root, source) is None:  # checks and hooks never fetch (AF6)
        return Recipient(code, "unknown", "a URL peer is not fetched by this check")
    try:
        with xc.peer_revision(root, code, source) as (path, sha):
            cfg = git_run(path, "show", f"{sha}:steward.toml", timeout=10)
            if cfg.returncode != 0:
                return Recipient(code, "unknown", "no steward.toml at the selected ref")
            try:
                doc = tomllib.loads(cfg.stdout.decode("utf-8"))
            except (ValueError, UnicodeDecodeError, RecursionError):
                return Recipient(code, "unknown", "its steward.toml cannot be read")
            lists = []
            for raw in doc.get("terms") or []:
                try:
                    t = TermList.model_validate(raw)
                except ValueError:
                    return Recipient(code, "unknown", "a [[terms]] table in its steward.toml is invalid")
                if not t.public:
                    continue
                src = pv.TermSource(t.name, t.file, True, list(t.include), list(t.exclude), list(t.allow),
                                    t.case_sensitive, t.patterns)
                blob = git_run(path, "show", f"{sha}:{t.file}", timeout=10)
                if blob.returncode != 0:
                    return Recipient(code, "unknown", f"its public list {t.name} is not committed")
                try:
                    pv.parse(src, blob.stdout)
                except (UnicodeDecodeError, ValueError):
                    return Recipient(code, "unknown", f"its public list {t.name} cannot be read")
                if src.errors:
                    return Recipient(code, "unknown", f"its public list {t.name} has an invalid line")
                lists.append(src)
            return Recipient(code, "ok", lists=lists)
    except xc.PeerError as e:
        return Recipient(code, "unknown", str(e).split(": ", 1)[-1])


def hits(recipient: Recipient, item_id: str, text: str) -> list[dict[str, Any]]:
    """The recipient-list hits for one item's text: [{line, list}] (list = 'name:line' of the recipient's list)."""
    from . import exchange as xc
    from . import privacy as pv

    rel = f"{xc.FOLDER}/inbox/{item_id}.md"
    terms = [t for s in recipient.lists if s.applies(rel) for t in s.terms]
    if not terms:
        return []
    found, _ = pv.scan_text(text, terms, False, honour_marker=False, rel=rel)
    return [{"line": h["line"], "list": h["term"].label} for h in found if h["kind"] == "term"]


class Checker:
    """One check run: each recipient is read once."""

    def __init__(self, root: Path, xcfg: Any):
        self.root, self.xcfg = root, xcfg
        self._cache: dict[str, Recipient] = {}

    def recipient(self, code: str) -> Recipient:
        if code not in self._cache:
            self._cache[code] = load_recipient(self.root, self.xcfg, code)
        return self._cache[code]

    def check(self, text: str) -> tuple[Recipient | None, list[dict[str, Any]]]:
        """(recipient, hits) for an item's text, or (None, []) when it is not an item addressed to a peer."""
        from . import exchange as xc

        try:
            head, _ = xc.parse(text)
            it = xc.Item.model_validate(head)
        except (ValueError, RecursionError):
            return None, []  # R-53 reports an invalid item
        if it.from_ != self.xcfg.code or not it.to or it.to == self.xcfg.code:
            return None, []
        rec = self.recipient(it.to)
        return rec, (hits(rec, it.id, text) if rec.state == "ok" else [])


def pending(root: Path) -> set[str]:
    """Outgoing item paths that are new or changed since HEAD: what a commit would still send."""
    from . import exchange as xc
    from .fsutil import git_run

    out = git_run(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all", "--",
                  *[f"{xc.FOLDER}/{p}" for p in PLACES], timeout=30)
    if out.returncode != 0:
        return set()
    names = set()
    for entry in out.stdout.decode("utf-8", "replace").split("\0"):
        if len(entry) > 3 and entry[3:].endswith(".md") and entry[:2] != " D" and entry[:2] != "D ":
            names.add(entry[3:])
    return names


def describe(rel: str, h: dict[str, Any], code: str) -> str:
    return f"{rel}:{h['line']}: matches {code}'s public term list {h['list']}"


def staged(root: Path) -> tuple[str | None, list[str]]:
    """Pre-commit: (refusal, notices) for the staged outgoing items. A hit refuses; an unchecked recipient is a
    notice only, because a project need not declare every peer it writes to."""
    from . import exchange as xc
    from .hooks import _staged_git
    from .models import load_config

    try:
        cfg = load_config(root)
    except Exception:  # noqa: BLE001  the gate reports a broken configuration (R-01)
        return None, []
    if getattr(cfg, "exchange", None) is None:
        return None, []
    names = _staged_git(root, "diff", "--cached", "--name-only", "-z", "--no-renames", "--diff-filter=AM", "HEAD",
                        "--", *[f"{xc.FOLDER}/{p}" for p in PLACES])
    if names.returncode != 0:  # the first commit
        names = _staged_git(root, "diff", "--cached", "--name-only", "-z", "--no-renames", "--diff-filter=AM",
                            "4b825dc642cb6eb9a060e54bf8d69288fbee4904", "--", *[f"{xc.FOLDER}/{p}" for p in PLACES])
    checker = Checker(root, cfg.exchange)
    found, notices = [], []
    for rel in sorted(n for n in names.stdout.split("\0") if n.endswith(".md")):
        blob = _staged_git(root, "cat-file", "blob", f":{rel}", text=False)
        if blob.returncode != 0:
            continue
        rec, hs = checker.check(blob.stdout.decode("utf-8", "replace"))
        if rec is None:
            continue
        if rec.state != "ok":
            notices.append(f"steward: {rel}: {unknown_message(rec.code, rec.reason)}")
        found += [describe(rel, h, rec.code) for h in hs]
    if found:
        return ("steward: commit blocked: an outgoing exchange item uses a word its recipient refuses on receipt.\n"
                + "\n".join(f"  {line}" for line in found)
                + "\nReword those lines (name projects by exchange code, paths repository-relative), or skip "
                  "consciously with --no-verify."), notices
    return None, notices
