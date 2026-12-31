"""Sign on the phone (1.4.0): a passkey on the person's phone signs the exact payload that `git tag -s` would sign.

The agent sends a link that holds the request. The page (docs/sign.html, one static file) shows it, asks for Face ID and
returns a code. `steward authorize receive` rebuilds the tag from the pending request and the code, verifies it against
the pinned signers and stores an ordinary signed tag. The code is a signature for one request, not a password: it may
pass through the agent. OpenSSH defines the signature type (webauthn-sk-ecdsa-sha2-nistp256@openssh.com) and
`ssh-keygen` verifies it; `check` below adds what ssh-keygen does not look at."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import struct
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import authorize as az
from .authorize import AuthError

DEFAULT_PAGE = "https://muizzer07.github.io/Bio-STEWARD/sign.html"
# 1.6.0: the 1.4.0 page stays byte for byte as it is, so `phone check` of 1.4 and 1.5 still passes. Actions it does not know
# go to a second page on the same host; a passkey belongs to the host, so the same one signs there.
SECOND_PAGE = "https://muizzer07.github.io/Bio-STEWARD/sign-2.html"
SECOND_PAGE_ACTIONS = ("release.preview",)
# 1.8.0: also goes back to the Steward that waits on the same computer (phone_wait.py), so that nobody copies a code.
THIRD_PAGE = "https://muizzer07.github.io/Bio-STEWARD/sign-3.html"
KEY_TYPE = b"sk-ecdsa-sha2-nistp256@openssh.com"
SIG_TYPE = b"webauthn-sk-ecdsa-sha2-nistp256@openssh.com"
TAGGER = "Steward phone signing <phone@localhost>"  # a name or address would travel in the link
LINK_MAX = 12_000  # characters; a chat or a phone may cut a longer link
PRESENT, VERIFIED = 1, 4  # WebAuthn flags: a person was there; Face ID, Touch ID or the passcode succeeded


# ---------------------------------------------------------------- bytes
def _str(b: bytes) -> bytes:
    return struct.pack(">I", len(b)) + b


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)


class _Reader:
    def __init__(self, data: bytes):
        self.data, self.at = data, 0

    def take(self, n: int) -> bytes:
        if self.at + n > len(self.data):
            raise AuthError("signature", "the signature is cut short")
        self.at += n
        return self.data[self.at - n:self.at]

    def string(self) -> bytes:
        return self.take(struct.unpack(">I", self.take(4))[0])

    def end(self) -> None:
        if self.at != len(self.data):
            raise AuthError("signature", "the signature has extra bytes")


def key_blob(point: bytes, host: str) -> bytes:
    return _str(KEY_TYPE) + _str(b"nistp256") + _str(point) + _str(host.encode())


def signed_blob(message: bytes) -> bytes:
    """What an SSH signature in the `git` namespace covers; it is also the passkey's challenge."""
    return b"SSHSIG" + _str(b"git") + _str(b"") + _str(b"sha512") + _str(hashlib.sha512(message).digest())


def tag_bytes(payload: bytes, when: int) -> bytes:
    """The tag object the person signs: on the payload's own baseline commit, so the page can build it too."""
    fields = az.canonical(payload)
    return (f"object {fields['baseline']}\ntype commit\ntag {az.tag_name(fields)}\ntagger {TAGGER} {when} +0000\n\n"
            ).encode() + payload


def fingerprint(blob: bytes) -> str:
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).rstrip(b"=").decode()


# ---------------------------------------------------------------- the checks ssh-keygen does not make
def check(armored: bytes) -> None:
    """Refuse a passkey signature without Face ID, Touch ID or the passcode, or collected by another site. The site is
    the one in the key itself, which the pinned signers hold. Signatures of other kinds are left to ssh-keygen."""
    m = re.fullmatch(rb"-----BEGIN SSH SIGNATURE-----\n(.*?)\n-----END SSH SIGNATURE-----\s*", armored, re.S)
    try:
        outer = _Reader(base64.b64decode(m.group(1).replace(b"\n", b""), validate=True)) if m else None
    except binascii.Error:
        outer = None
    if outer is None or outer.take(6) != b"SSHSIG":
        raise AuthError("signature", "not one SSH signature")
    outer.take(4)
    key = _Reader(outer.string())
    kind = key.string()
    for _ in range(3):  # namespace, reserved, hash
        outer.string()
    sig = _Reader(outer.string())
    outer.end()
    sig_kind = sig.string()
    if kind != KEY_TYPE:
        if sig_kind.startswith(b"webauthn-"):
            raise AuthError("signature", "a passkey signature of an unsupported kind")
        return
    key.string(), key.string()
    host = key.string().decode("utf-8", errors="replace")
    if sig_kind != SIG_TYPE:
        if not host.startswith("ssh:"):  # a passkey's key never makes a plain signature
            raise AuthError("signature", "a phone key must sign on its page")
        return
    sig.string()
    flags = sig.take(1)[0]
    sig.take(4)
    origin, client, extensions = sig.string(), sig.string(), sig.string()
    sig.end()
    if flags & (PRESENT | VERIFIED) != PRESENT | VERIFIED:
        raise AuthError("signature", "signed without Face ID, Touch ID or the passcode")
    want = f"https://{host}"

    def once(pairs):
        if len({k for k, _ in pairs}) != len(pairs):
            raise ValueError("a repeated key")
        return dict(pairs)
    try:
        doc = json.loads(client.decode("utf-8"), object_pairs_hook=once)
        same = (origin.decode() == want == doc["origin"] and doc["type"] == "webauthn.get"
                and doc.get("crossOrigin", False) is False and "topOrigin" not in doc)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        same = False
    if not same or extensions:
        raise AuthError("signature", f"signed on another page than {want}")


# ---------------------------------------------------------------- the phone's key
def _open(code: str, prefix: str) -> bytes:
    """The bytes of a code copied from a chat, or AuthError when it is damaged."""
    text = "".join(code.split())
    m = re.fullmatch(re.escape(prefix) + r"([A-Za-z0-9_-]+)", text)
    try:
        data = _unb64(m.group(1)) if m else b""
    except binascii.Error:
        data = b""
    if len(data) < 5 or hashlib.sha256(data[:-4]).digest()[:4] != data[-4:]:
        raise AuthError("code", f"not a whole {prefix}… code; copy it again from the phone")
    return data[:-4]


def signer_line(code: str, principal: str) -> tuple[str, str, str]:
    """An enrolment code -> the allowed-signers line, its fingerprint and the site it is bound to."""
    data = _open(code, "SK1.")
    point, host = data[:65], data[65:].decode("utf-8", errors="replace")
    if len(point) != 65 or point[0] != 4 or not re.fullmatch(r"[a-z0-9.-]{3,253}", host):
        raise AuthError("code", "not a phone key")
    if not re.fullmatch(r"[^\s\"*?!,#]+", principal):
        raise AuthError("code", "the signer's name must be one plain word, such as an email address")
    blob = key_blob(point, host)
    line = f'{principal} namespaces="git" {KEY_TYPE.decode()} {base64.b64encode(blob).decode()} steward-phone'
    return line, fingerprint(blob), host


def phone_keys(signers: bytes) -> list[tuple[bytes, str]]:
    """(key blob, site) of each passkey in an allowed-signers text."""
    out = []
    for k in az.signer_lines(signers):
        if k["type"] != KEY_TYPE.decode():
            continue
        try:
            r = _Reader(k["blob"])
            r.string(), r.string(), r.string()
            host = r.string().decode()
        except (AuthError, UnicodeDecodeError):
            continue
        if not host.startswith("ssh:"):
            out.append((k["blob"], host))
    return out


# ---------------------------------------------------------------- link and code
def page(cfg: Any, action: str | None = None) -> str:
    own = cfg.policy.signing_page if cfg.policy else None
    url = own or (SECOND_PAGE if action in SECOND_PAGE_ACTIONS else DEFAULT_PAGE)
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.query or parts.fragment or parts.port:
        raise AuthError("page", "[policy] signing_page must be a plain https:// address")
    return url


def third_page(cfg: Any) -> str:
    """The page that can go back to this computer: the owner's own, or the third one."""
    return page(cfg) if cfg.policy and cfg.policy.signing_page else THIRD_PAGE


def link(root: Path, cfg: Any, nonce: str, when: int | None = None, back: str = "") -> str:
    """`back`: PORT.WORD of a Steward that waits on this computer; the page adds the address, always 127.0.0.1."""
    data = az.read_pending(root, nonce)
    fields = az.canonical(data)
    if fields["nonce"] != nonce:
        raise AuthError("sign", "the payload's nonce is not the one named")
    az.check_repo_id(fields, cfg.steward.repo_id, root)
    url = (third_page(cfg) if back else page(cfg, fields["action"])) + "#s=" + _b64(struct.pack(">I", int(time.time()) if when is None else when) + data)
    url += f"&back={back}" if back else ""
    if len(url) > LINK_MAX:
        raise AuthError("page", "the request is too long for a link; shorten its summary")
    return url


def receive(root: Path, cfg: Any, code: str) -> tuple[str, str]:
    """Verify a code from the phone and store the signed tag. Returns the tag and the signer."""
    data = _open(code, "SP1.")
    if len(data) < 89:
        raise AuthError("code", "not a whole signing code")
    nonce, when = data[:16].hex(), struct.unpack(">I", data[16:20])[0]
    flags, counter, r, s, tail = data[20:21], data[21:25], data[25:57], data[57:89], data[89:]
    payload = az.read_pending(root, nonce)
    waiting = next((q for q in az.pending(root) if q["nonce"] == nonce), None)
    if waiting is None or waiting["state"] != "waiting":
        raise AuthError("code", f"request {nonce} is {waiting['state'] if waiting else 'not readable'}, not waiting")
    fields = az.canonical(payload)
    az.check_repo_id(fields, cfg.steward.repo_id, root)
    message = tag_bytes(payload, when)
    _, _, signers = az._verification_signers(root, cfg, require_pinned=True)
    keys = phone_keys(signers)
    if not keys:
        raise AuthError("allowed_signers", "no phone key is trusted here yet (steward authorize phone add)")
    challenge = _b64(signed_blob(message))
    refusal = AuthError("signature", "the code does not match this request and a trusted phone key; nothing stored")
    for blob, host in keys:
        origin = f"https://{host}"
        client = f'{{"type":"webauthn.get","challenge":"{challenge}","origin":"{origin}"'.encode() + tail
        ecdsa = _str(_mpint(r) + _mpint(s))
        sig = _str(SIG_TYPE) + ecdsa + flags + counter + _str(origin.encode()) + _str(client) + _str(b"")
        whole = b"SSHSIG" + struct.pack(">I", 1) + _str(blob) + _str(b"git") + _str(b"") + _str(b"sha512") + _str(sig)
        b = base64.b64encode(whole)
        armored = (b"-----BEGIN SSH SIGNATURE-----\n" + b"\n".join(b[i:i + 70] for i in range(0, len(b), 70))
                   + b"\n-----END SSH SIGNATURE-----\n")
        try:
            principal = az._check_signature(message, armored, signers)
        except AuthError as e:
            if e.message.startswith("signed "):  # Face ID or the page: say which
                refusal = e
            continue
        return _store(root, az.tag_name(fields), message + armored), principal
    raise refusal


def _mpint(b: bytes) -> bytes:
    b = b.lstrip(b"\0") or b"\0"
    return _str(b"\0" + b if b[0] & 0x80 else b)


def _store(root: Path, tag: str, data: bytes) -> str:
    made = az._git(root, "hash-object", "-t", "tag", "-w", "--stdin", input=data)
    oid = made.stdout.decode().strip()
    if made.returncode != 0:
        raise AuthError("sign", "git could not store the tag")
    if az._git(root, "update-ref", f"refs/tags/{tag}", oid, "0" * len(oid)).returncode != 0:
        raise AuthError("sign", f"{tag} already exists; nothing replaced")
    return tag


def names_added_keys(root: Path, cfg: Any, verified: Any, obj: str) -> None:
    """A policy change signed on the phone must name, in its signed scope, each signing key it adds: the page cannot open
    the policy files, so an unnamed key would be approved unseen."""
    if SIG_TYPE not in _signature_of(root, verified.tag):
        return
    named = {w[len(az.ADDS_KEY):] for w in verified.payload["scope"].split() if w.startswith(az.ADDS_KEY)}
    added = {f.rsplit(" SHA256:", 1)[1].split()[0] for f in az.added_keys(root, cfg, obj)}
    if added - named:
        raise AuthError("allowed_signers", "signed on the phone, and the request did not name the signing key it adds")


def _signature_of(root: Path, tag: str) -> bytes:
    raw = az._git(root, "cat-file", "tag", f"refs/tags/{tag}").stdout
    body = raw.partition(az.SSH_BEGIN)[2].partition(b"-----END")[0]
    try:
        return base64.b64decode(b"".join(body.split()))
    except binascii.Error:
        return b""


# ---------------------------------------------------------------- the page itself
def pages(cfg: Any) -> list[tuple[str, tuple[bytes, ...]]]:
    """Each address this project's links use, with the shipped bytes that may stand there. A person's own copy may be
    any of them; only the third one knows every action and the way back to the computer."""
    first, second, third = shipped_page(), shipped_page("sign-2.html"), shipped_page("sign-3.html")
    if cfg.policy and cfg.policy.signing_page:
        return [(page(cfg), (third, second, first))]
    return [(DEFAULT_PAGE, (first,)), (SECOND_PAGE, (second,)), (THIRD_PAGE, (third,))]


def shipped_page(name: str = "sign.html") -> bytes:
    pkg = Path(__file__).resolve().parent
    for p in (pkg / "_bundled" / name, pkg.parents[1] / "docs" / name):
        if p.is_file():
            return p.read_bytes()
    raise AuthError("page", "this installation does not hold the signing page")


def live_page(url: str) -> bytes:
    from urllib.request import Request, urlopen

    with urlopen(Request(url, headers={"User-Agent": "steward", "Cache-Control": "no-cache"}), timeout=20) as r:  # noqa: S310 - https only (page())
        if r.geturl() != url:
            raise AuthError("page", f"{url} sends the browser to another address")
        return r.read(2_000_000)
