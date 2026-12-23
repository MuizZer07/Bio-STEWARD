"""How to sign a waiting request (1.6.0): one answer for every surface. A person whose passkey this project trusts gets
the signing link first and the terminal command second; anyone else gets the terminal command, and a hint.

"Trusted" is read from the pinned trust root, never from the working tree: `authorize receive` checks a code against the
pinned signers, so a link for a key that is only in the working tree would lead to a refusal. The link itself is printed
only by `authorize phone link`: it holds the whole request, so no report, check or log carries it."""

from __future__ import annotations

import base64
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import authorize as az
from . import phone
from .cleanup import tilde

TRUSTED, ELSEWHERE, NONE = "trusted", "elsewhere", "none"
ADD_EXISTING = "steward authorize phone add --existing"
ADD_NEW = "steward authorize phone add"


def _host(cfg: Any) -> str | None:
    try:
        return urlsplit(phone.page(cfg)).hostname
    except az.AuthError:
        return None


def passkey(root: Path, cfg: Any) -> str:
    """`trusted`: a passkey for this project's signing page is in the pinned trust root. `elsewhere`: only another pinned
    project has one. `none`: neither. Never raises; what cannot be read is not trusted."""
    if getattr(cfg, "policy", None) is None:
        return NONE
    host = _host(cfg)
    trust = az.resolve_trust(root, cfg)
    if host and trust.source in ("user", "env") and any(h == host for _, h in phone.phone_keys(trust.signers or b"")):
        return TRUSTED
    return ELSEWHERE if existing(cfg) else NONE


def existing(cfg: Any) -> list[dict[str, Any]]:
    """Passkeys the person's own trust file holds for other projects, made for this project's signing page. The trust file
    stores signer keys by value, written by `authorize pin`; the machine's project list is not used, because any
    checkout registers itself there. A line with any limit (an end date, another namespace) is not offered: its limits
    would be lost. Pinning asks for no proof of a person, so the caller shows the whole path and never picks a key."""
    host, tf = _host(cfg), az.trust_file()
    if host is None or not tf.is_file():
        return []
    try:
        repos = tomllib.loads(tf.read_text(encoding="utf-8")).get("repos", {})
    except (OSError, ValueError, RecursionError):
        return []
    found: dict[bytes, dict[str, Any]] = {}
    for rid, entry in sorted(repos.items()) if isinstance(repos, dict) else []:
        if rid == cfg.steward.repo_id or not isinstance(entry, dict) or not isinstance(entry.get("signers"), str):
            continue
        project = tilde(str(entry.get("checkout") or rid))
        plain = "\n".join(k for n, k in enumerate(entry["signers"].split("\n"), 1) if n in _unlimited(entry["signers"]))
        for blob, site in phone.phone_keys(plain.encode()):
            if site == host:
                row = found.setdefault(blob, {"blob": blob, "host": site, "fingerprint": phone.fingerprint(blob), "projects": []})
                if project not in row["projects"]:
                    row["projects"].append(project)
    return list(found.values())


def _unlimited(signers: str) -> set[int]:
    return {k["line"] for k in az.signer_lines(signers.encode()) if k["options"] in ("", 'namespaces="git"')}


def line_for(blob: bytes, principal: str) -> str:
    return f'{principal} namespaces="git" {phone.KEY_TYPE.decode()} {base64.b64encode(blob).decode()} steward-phone'


def terminal(nonce: str | None = None) -> str:
    return f"steward authorize sign {nonce}" if nonce else "steward authorize sign-pending"


def link(nonce: str | None = None) -> str:
    return "steward authorize phone link" + (f" {nonce}" if nonce else "")


def command(root: Path, cfg: Any, nonce: str | None = None, *, state: str | None = None) -> str:
    """The first command for a surface with room for one: the signing link, or the terminal queue."""
    return link(nonce) if (state or passkey(root, cfg)) == TRUSTED else terminal()


def inline(root: Path, cfg: Any, nonce: str) -> str:
    """Both ways in one line."""
    if passkey(root, cfg) == TRUSTED:
        return f"{link(nonce)} (or in a terminal: {terminal(nonce)})"
    return f"{terminal(nonce)} (or {terminal()})"


def hint(state: str) -> str | None:
    if state == ELSEWHERE:
        return f"You already have a passkey in another project. Use it here too: {ADD_EXISTING}"
    if state == NONE:
        return f"To sign from your phone or browser, add a passkey once: {ADD_NEW}"
    return None


def steps(root: Path, cfg: Any, nonce: str) -> str:
    """What `prepare` and `anchor` print below a payload."""
    state = passkey(root, cfg)
    if state == TRUSTED:
        return (f"Read the payload above. To approve it with your passkey, open the link from:  {link(nonce)}\n"
                f"Or run in your own terminal:  {terminal(nonce)}")
    return f"{hint(state)}\nRead the payload above. To approve it, run in your own terminal:  {terminal(nonce)}"
