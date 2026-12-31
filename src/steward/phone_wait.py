"""One-click signing (1.8.0, STW-104): Steward waits on this computer, and the signing page brings the code back by itself.

After Face ID or Touch ID the page goes to http://127.0.0.1:PORT/WORD?c=CODE. This listener is reached from this computer only. It
takes one valid code for one request, checks it exactly as a pasted code (`phone.receive`), and ends. The code is a signature for
that request and no secret: a program that catches it can do nothing else with it."""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import re
import secrets
import subprocess
import threading
import time
from datetime import datetime
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from . import authorize as az
from . import phone
from .authorize import AuthError

MINUTES = 10
AT_ONCE = 40      # connections; more are closed at once
LONGEST = 8_000  # characters of a request line; a code has a few hundred
PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>:root {{ color-scheme: light dark }} body {{ font: 17px/1.45 -apple-system, system-ui, sans-serif; max-width: 34rem; margin: 0 auto; padding: 40px 16px }} h1 {{ font-size: 1.5rem }}</style>
<h1>{title}</h1><p>{text}</p>{more}</html>"""
# A browser lets this page close its own tab when the tab was opened for the link. A click, a key or the wheel keeps it open; the keys that only lead to another window do not.
SCRIPT = """const n = document.getElementById("n"), t = setTimeout(() => { close(); setTimeout(() => { n.textContent = "You can close this page now."; }, 700); }, 3000);
for (const sign of ["pointerdown", "keydown", "wheel"]) addEventListener(sign, (e) => { if (["Meta", "Control", "Alt", "Shift", "Tab"].includes(e.key)) return; clearTimeout(t); n.textContent = "This page stays open."; });"""
CLOSES = f'<p id="n">This page closes by itself in 3 seconds, if your browser allows it. Click it to keep it open.</p><script>{SCRIPT}</script>'
ALLOWED = "sha256-" + base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()


class _Desk:
    """What the listener knows: the one request, and what came of it."""

    def __init__(self, root: Path, cfg: Any, nonce: str):
        self.root, self.cfg, self.nonce, self.word = root, cfg, nonce, secrets.token_urlsafe(16)
        self.lock, self.done, self.signed, self.over = threading.Lock(), threading.Event(), None, False
        self.request = az.read_pending(root, nonce)          # what the wait is for; a changed file is another request

    def take(self, code: str) -> tuple[int, str, str]:
        with self.lock:
            if self.signed:
                return 200, "Signed", f"Steward has it already: {signed_name(self.root, self.cfg, self.signed[0], short=True)}."
            if self.over:
                return 400, "Not signed", "Steward no longer waits here. Go back, or open the link again: the page shows a code that you can paste."
            try:
                if phone._open(code, "SP1.")[:16].hex() != self.nonce:
                    raise AuthError("code", "this code is for another request")
                if az.read_pending(self.root, self.nonce) != self.request:
                    raise AuthError("code", "the request file changed while Steward waited")
                self.signed = phone.receive(self.root, self.cfg, code)
                name = signed_name(self.root, self.cfg, self.signed[0], short=True)
            except (AuthError, OSError, ValueError, subprocess.SubprocessError) as e:
                if state(self.root, self.nonce) == "signed":      # somebody pasted the code meanwhile
                    return 200, "Signed", "Steward has it already."
                why = e.message if isinstance(e, AuthError) else "the code could not be checked"
                return 400, "Not signed", f"Steward did not take this code: {why}. It approved nothing. Go back to where you started."
            self.done.set()
            return 200, "Signed", f"Steward has it: {name}. Your agent goes on."   # short: the page closes soon, and the signing page showed the rest


def named(f: dict[str, str], short: bool = False) -> str:
    """What was signed, for the person's last look: the same words in the browser and in the terminal."""
    more = [f[k] for k, empty in (("scope", "-"), ("budget", "none")) if f[k] != empty]
    return az.visible(" · ".join([f["action"], f["repo_id"], *([] if short else [f["object"]]), *more, f"request {f['nonce'][:8]}"]))[0].replace("\n", " ")


def signed_name(root: Path, cfg: Any, tag: str, short: bool = False) -> str:
    """Read from the stored tag with its signature checked, never from the request file, which anybody could have changed."""
    try:
        body = az._verify_ssh_tag_bytes(root, tag, az._verification_signers(root, cfg, require_pinned=True)[2])[1]
        return named(az.canonical(body.split(b"\n\n", 1)[1]), short)
    except (AuthError, OSError, ValueError, IndexError, subprocess.SubprocessError):
        return f"{tag} (look at it with: steward authorize list)"


def state(root: Path, nonce: str) -> str:
    try:
        return next((q["state"] for q in az.pending(root) if q["nonce"] == nonce), "gone")
    except (AuthError, OSError, ValueError, subprocess.SubprocessError):
        return "unknown"


def _handler(desk: _Desk) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        timeout = 10            # a browser may open a connection and say nothing
        server_version, sys_version = "steward", ""

        def do_GET(self) -> None:
            port = self.server.server_address[1]
            at = urlsplit(self.path) if len(self.path) <= LONGEST else None
            # another web page, or a name that points to this computer, does not get this far: it does not know the word
            if (at is None or self.headers.get("Host") != f"127.0.0.1:{port}" or self.headers.get("Sec-Fetch-Mode", "navigate") != "navigate"
                    or not hmac.compare_digest(at.path.encode("utf-8", "replace"), f"/{desk.word}".encode())):
                return self._say(404, "Nothing here", "")
            code = parse_qs(at.query).get("c", [""])
            if len(code) != 1 or not re.fullmatch(r"SP1\.[A-Za-z0-9_-]+", code[0]):
                return self._say(400, "Not signed", "No code came with this address.")
            self._say(*desk.take(code[0]))

        def _say(self, status: int, title: str, text: str) -> None:
            body = PAGE.format(title=html.escape(title), text=html.escape(text), more=CLOSES if status == 200 else "").encode()
            self.send_response(status)
            for k, v in (("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                         ("Content-Security-Policy", f"default-src 'none'; style-src 'unsafe-inline'; script-src '{ALLOWED}'; frame-ancestors 'none'"), ("X-Content-Type-Options", "nosniff"), ("Connection", "close")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
            self.close_connection = True

        def log_message(self, *_: Any) -> None:
            """The address holds the word and the code; neither goes to the terminal."""
    return Handler


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def process_request(self, request: Any, client_address: Any) -> None:
        if threading.active_count() > AT_ONCE:
            return self.shutdown_request(request)
        super().process_request(request, client_address)

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A browser that hangs up is no news."""


def ready(cfg: Any) -> None:
    """The page that knows the way back must be there, byte for byte, before anybody is sent to it."""
    url = phone.third_page(cfg)
    try:
        live = phone.live_page(url)
    except (OSError, HTTPException) as e:
        raise AuthError("page", f"{url} cannot be read ({e}). Without --wait the link still works, and you paste the code") from None
    if live != phone.shipped_page("sign-3.html"):
        raise AuthError("page", f"{url} is not the page that this version ships as sign-3.html, so nobody is sent there. Without --wait you paste the code")


def wait(root: Path, cfg: Any, nonce: str, say: Any, seconds: float = MINUTES * 60) -> tuple[str, str] | None:
    """Listen, `say` the link, and give back (tag, signer) once the request is signed; None when the time is over. A code that
    somebody pastes meanwhile (`authorize receive`) ends the wait as well."""
    desk = _Desk(root, cfg, nonce)
    with _Server(("127.0.0.1", 0), _handler(desk)) as server:
        address = phone.link(root, cfg, nonce, back=f"{server.server_address[1]}.{desk.word}")
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        thread.start()
        try:
            say(address)
            fields = az.canonical(az.read_pending(root, nonce))
            left = datetime.fromisoformat(fields["expires"].replace("Z", "+00:00")).timestamp() - time.time()
            end, tag = time.monotonic() + min(seconds, left), f"refs/tags/{az.tag_name(fields)}"
            while not desk.done.wait(max(0.0, min(2.0, end - time.monotonic()))):
                try:
                    if az._git(root, "rev-parse", "--verify", "--quiet", tag).returncode == 0:
                        with desk.lock:   # our own thread may be the one that stored it
                            if desk.signed is None and state(root, nonce) == "signed":
                                name = tag.removeprefix("refs/tags/")
                                desk.signed = name, az.verify_ssh_tag(root, name, az._verification_signers(root, cfg, require_pinned=True)[2])[0]
                                break
                except (OSError, subprocess.SubprocessError):   # too many open files or a slow disk, for a moment: look again
                    pass
                if time.monotonic() >= end:
                    break
            if desk.signed:
                time.sleep(0.3)      # the browser gets its page before the listener goes
        finally:
            server.shutdown()
            thread.join(5)
    with desk.lock:                  # a code that came in the last moment is checked to its end; a later one is refused
        desk.over = True
        return desk.signed
