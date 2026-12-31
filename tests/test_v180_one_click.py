"""1.8.0 (STW-104): the signing page goes back to the Steward that waits on this computer, so nobody copies a code. The page's own script
runs in Node with a software passkey; the listener is spoken to as a browser would, and as somebody who should not get in."""

import base64
import hashlib
import http.client
import json
import re
import subprocess
import threading
import time
from pathlib import Path

import pytest

from steward import phone, phone_wait
from steward.models import load_config
from test_authorize import repo, sh  # noqa: F401
from test_v0240_phone import HOST, NODE, iphone, link, prepared, pytestmark, trusted  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
THIRD = ROOT / "docs/sign-3.html"


@pytest.fixture
def waiting(trusted, monkeypatch):  # noqa: F811
    """start(nonce, seconds) -> (the link, a function that gives the result); the wait runs in a thread."""
    monkeypatch.setattr(phone, "live_page", lambda url: THIRD.read_bytes())

    def start(nonce, seconds=20):
        got, said = {}, threading.Event()

        def say(address):
            got["link"] = address
            said.set()
        t = threading.Thread(target=lambda: got.update(out=phone_wait.wait(trusted, load_config(trusted), nonce, say, seconds)), daemon=True)
        t.start()
        assert said.wait(10)

        def end():
            t.join(30)
            assert not t.is_alive()
            return got["out"]
        return got["link"], end
    return start


def parts(address):
    port, word = re.search(r"&back=(\d+)\.([\w-]+)$", address).groups()
    return int(port), word


def get(port, path, host=None, method="GET", **headers):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request(method, path, headers={"Host": host or f"127.0.0.1:{port}", **headers})
    r = c.getresponse()
    return r.status, r.read().decode(), r.headers


def signed(iphone, address, **more):  # noqa: F811
    return iphone(address.partition("&back=")[0], page=THIRD, **more)["code"]


def test_the_page_brings_the_signature_and_the_wait_ends(cli, trusted, iphone, waiting):  # noqa: F811
    nonce = prepared(cli)
    address, end = waiting(nonce)
    assert address.startswith(phone.THIRD_PAGE + "#s=")
    port, word = parts(address)
    status, body, headers = get(port, f"/{word}?c={signed(iphone, address)}", **{"Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "cross-site"})
    assert status == 200 and "Steward has it: amend · " in body and f"request {nonce[:8]}" in body 
    assert body.count("<script>") == 1 and phone_wait.SCRIPT in body and "SP1." not in body                 # one fixed script: it only closes the tab
    own = base64.b64encode(hashlib.sha256(re.search(r"<script>(.*?)</script>", body, re.S)[1].encode()).digest()).decode()
    assert f"script-src 'sha256-{own}'" in headers["Content-Security-Policy"] and "script-src 'unsafe" not in headers["Content-Security-Policy"]
    assert headers["Referrer-Policy"] == "no-referrer" and headers["Cache-Control"] == "no-store" and "default-src 'none'" in headers["Content-Security-Policy"]
    tag, who = end()
    assert tag == f"steward/auth/{nonce}" and who and cli("authorize", "verify", tag)[0] == 0
    with pytest.raises(OSError):
        get(port, f"/{word}")


def test_whoever_should_not_get_in_does_not_and_the_wait_goes_on(cli, trusted, iphone, waiting):  # noqa: F811
    nonce, other = prepared(cli), prepared(cli, summary="another one")
    address, end = waiting(nonce)
    port, word = parts(address)
    code = signed(iphone, address)
    for path, more in (("/", {}), (f"/{word[:-1]}?c={code}", {}), (f"/x/{word}?c={code}", {}), (f"/{word}?c={code}", {"host": "evil.example"}), (f"/{word}?c={code}", {"host": f"localhost:{port}"}),
                       (f"/{word}?c={code}", {"Sec-Fetch-Mode": "no-cors"}), (f"/{word}?c={'A' * 9000}", {})):
        assert get(port, path, **more)[0] == 404, path[:60]
    assert get(port, f"/{word}?c={code}", method="POST")[0] == 501
    assert get(port, f"/{word}?c=<script>")[0] == 400
    status, body, _ = get(port, f"/{word}?c={signed(iphone, link(cli, other))}")
    assert status == 400 and "another request" in body
    status, body, _ = get(port, f"/{word}?c={signed(iphone, address, key='another.pem')}")
    assert status == 400 and "It approved nothing" in body
    assert get(port, f"/{word}?c={signed(iphone, address, flags=1)}")[0] == 400       # no Face ID
    assert subprocess.run(["git", "tag", "--list", "steward/auth/*"], cwd=trusted, capture_output=True, text=True).stdout == ""
    assert get(port, f"/{word}?c={code}")[0] == 200 and end()[0].endswith(nonce)


def test_a_silent_connection_holds_nobody_up(cli, trusted, iphone, waiting):  # noqa: F811
    import socket

    address, end = waiting(prepared(cli))
    port, word = parts(address)
    idle = [socket.create_connection(("127.0.0.1", port)) for _ in range(4)]
    began = time.monotonic()
    assert get(port, f"/{word}?c={signed(iphone, address)}")[0] == 200 and end() and time.monotonic() - began < 8
    [s.close() for s in idle]


def test_it_listens_on_this_computer_only(cli, trusted, monkeypatch):  # noqa: F811
    monkeypatch.setattr(phone, "live_page", lambda url: THIRD.read_bytes())
    seen = []
    whole = phone_wait._Server.__init__
    monkeypatch.setattr(phone_wait._Server, "__init__", lambda self, at, h: (seen.append(at), whole(self, at, h))[1])
    assert phone_wait.wait(trusted, load_config(trusted), prepared(cli), lambda a: None, 0.2) is None and seen == [("127.0.0.1", 0)]


def test_a_pasted_code_ends_the_wait_too(cli, trusted, iphone, waiting):  # noqa: F811
    nonce = prepared(cli)
    address, end = waiting(nonce)
    assert cli("authorize", "receive", signed(iphone, address))[0] == 0
    assert end()[0] == f"steward/auth/{nonce}"


def test_a_code_that_was_pasted_first_is_not_called_refused(cli, trusted, iphone):  # noqa: F811
    nonce = prepared(cli)
    code = signed(iphone, link(cli, nonce))
    desk = phone_wait._Desk(trusted, load_config(trusted), nonce)
    assert cli("authorize", "receive", code)[0] == 0
    assert desk.take(code)[:2] == (200, "Signed")


def test_a_request_file_that_changed_during_the_wait_is_refused_and_the_name_comes_from_the_tag(cli, trusted, iphone):  # noqa: F811
    nonce = prepared(cli)
    desk = phone_wait._Desk(trusted, load_config(trusted), nonce)
    file = next((trusted / ".steward/pending").glob(f"{nonce}*"))
    whole = file.read_bytes()
    file.write_bytes(whole.replace(b"action: amend", b"action: waive"))
    assert "changed while Steward waited" in desk.take(signed(iphone, link(cli, nonce)))[2] and phone_wait.state(trusted, nonce) == "waiting"
    file.write_bytes(whole)
    assert desk.take(signed(iphone, link(cli, nonce)))[0] == 200
    file.write_bytes(whole.replace(b"action: amend", b"action: waive"))
    assert phone_wait.signed_name(trusted, load_config(trusted), desk.signed[0]).startswith("amend · ")
    file.unlink()
    assert phone_wait.signed_name(trusted, load_config(trusted), desk.signed[0]).startswith("amend · ")


def test_nothing_is_taken_after_the_wait(cli, trusted, iphone):  # noqa: F811
    nonce = prepared(cli)
    desk = phone_wait._Desk(trusted, load_config(trusted), nonce)
    desk.over = True
    status, title, text = desk.take(signed(iphone, link(cli, nonce)))
    assert (status, title) == (400, "Not signed") and "no longer waits" in text and phone_wait.state(trusted, nonce) == "waiting"


def test_a_flood_of_connections_ends_nothing(cli, trusted, iphone, waiting):  # noqa: F811
    import socket

    address, end = waiting(prepared(cli))
    port, word = parts(address)
    many = []
    for _ in range(80):
        many.append(socket.create_connection(("127.0.0.1", port)))
    time.sleep(0.5)
    assert threading.active_count() < phone_wait.AT_ONCE + 5
    [s.close() for s in many]
    time.sleep(0.5)
    assert get(port, f"/{word}?c={signed(iphone, address)}")[0] == 200 and end()


def test_the_command_that_waits(cli, trusted, monkeypatch):  # noqa: F811
    nonce, pages = prepared(cli), {"live": b"another page"}
    monkeypatch.setattr(phone, "live_page", lambda url: pages["live"])
    code, out, err = cli("authorize", "phone", "link", nonce, "--wait")
    assert code == 1 and "nobody is sent there" in err and "https://" not in out
    pages["live"] = THIRD.read_bytes()
    code, out, err = cli("authorize", "phone", "link", nonce, "--wait", "--minutes", "0.005")
    assert code == 1 and "NOT SIGNED" in err and "sign-3.html#s=" in out and "It still waits" in err
    assert cli("authorize", "phone", "link", nonce, "--wait", "--minutes", "90")[0] == 64 and cli("authorize", "phone", "link", nonce, "--minutes", "5")[0] == 64
    monkeypatch.setattr(phone_wait, "wait", lambda *a: (f"steward/auth/{nonce}", "me"))
    code, out, _ = cli("authorize", "phone", "link", nonce, "--wait")
    assert code == 0 and f"signed steward/auth/{nonce} by me" in out


# ---------------------------------------------------------------- the page
def page_says(expression, navigator="{userAgent:'Macintosh Safari',platform:'MacIntel',maxTouchPoints:0}"):
    run = ("const fs=require('fs'),vm=require('vm');const s=fs.readFileSync(process.argv[1],'utf8').match(/<script>([\\s\\S]*)<\\/script>/)[1];"
           f"const b=vm.createContext({{TextEncoder,TextDecoder,btoa,atob,crypto:{{}},navigator:{navigator}}});vm.runInContext(s,b);"
           "let o;try{o=vm.runInContext(process.argv[2],b)}catch(e){o='ERROR '+e.message}console.log(JSON.stringify(o))")
    p = subprocess.run([NODE, "-e", run, str(THIRD), expression], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


WORD = "A" * 22


def test_the_page_goes_to_this_computer_and_nowhere_else():
    assert page_says(f"wayBack(split('abc&back=50123.{WORD}').back, 'SP1.x')") == f"http://127.0.0.1:50123/{WORD}?c=SP1.x"
    assert page_says(f"split('abc%26back%3D50123.{WORD}').back.port") == 50123
    assert page_says("split('abc')") == {"head": "abc", "back": None}
    for bad in (f"80.{WORD}", f"99999.{WORD}", f"50123.{WORD}@evil.example", f"50123@evil.example.{WORD}", "50123.short", f"50123.{WORD}/../x", f"50123.{WORD}&back=50124.{WORD}", ""):
        assert page_says(f"split({json.dumps('abc&back=' + bad)})").startswith("ERROR"), bad
    text = THIRD.read_text()
    assert set(re.findall(r"https?://[^`\"'\s<]*", text)) == {"http://127.0.0.1:${back.port}/${back.word}?c=${text}"}
    assert 'addEventListener("hashchange", changed)' in text and "filter((k) => k !== null));" in text
    assert not re.search(r"fetch\(|XMLHttpRequest|sendBeacon|WebSocket|<link|src=|innerHTML", text)


def test_a_phone_shows_the_code_instead():
    back = "waits({port: 50123, word: 'x'})"
    assert page_says(back) is True and page_says("waits(null)") is False
    for nav in ("{userAgent:'iPhone Mobile',platform:'iPhone',maxTouchPoints:5}", "{userAgent:'Macintosh',platform:'MacIntel',maxTouchPoints:5}", "{userAgent:'Android',platform:'Linux',maxTouchPoints:5}"):
        assert page_says(back, nav) is False


def test_the_check_knows_the_third_page(cli, trusted, monkeypatch):  # noqa: F811
    pages = {phone.DEFAULT_PAGE: "sign.html", phone.SECOND_PAGE: "sign-2.html", phone.THIRD_PAGE: "sign-3.html"}
    monkeypatch.setattr(phone, "live_page", lambda u: phone.shipped_page(pages[u]))
    assert cli("authorize", "phone", "check")[0] == 0
    pages[phone.THIRD_PAGE] = "sign-2.html"
    assert cli("authorize", "phone", "check")[0] == 1


def test_the_last_look_names_the_spending_limit_too():
    from steward import phone

    page = phone.shipped_page("sign-3.html").decode()
    look = page[page.index("You signed: "):]
    assert 'row("Spending limit", f.budget)' in look[:look.index("goes back to Steward")]


def test_a_device_that_shows_a_code_says_so_before_the_signature():
    from steward import phone

    page = phone.shipped_page("sign-3.html").decode()
    assert page.index("One step follows: after you sign, this page shows a code, already copied") < page.index("Not what you expected? Close this page.")


def test_the_code_is_copied_by_itself_only_where_a_code_is_needed():
    from steward import phone

    page = phone.shipped_page("sign-3.html").decode()
    click = page[page.index("go.onclick = async"):page.index("const signed = (text, title)")]
    assert click.index("waits(back) || tried ? null : copyLater(words)") < click.index("await signing")           # asked for at the tap: a phone's rule
    assert click.index("if (!same()) { refuse(); return changed(); }") < click.index("give(text)")         # nothing of a changed link is copied
    assert click.index("goBack(back, text, safe)") < click.index("give(text)")                 # the way back never gets here
    assert click.index("await copied || await copyNow(text)") < click.index("Signed and copied. Now paste it")


def test_only_a_page_that_is_done_closes_itself(cli, trusted, iphone, waiting):  # noqa: F811
    address, _ = waiting(prepared(cli))
    port, word = parts(address)
    status, body, _ = get(port, f"/{word}?c=SP1.x", **{"Sec-Fetch-Mode": "navigate"})
    assert status == 400 and "<script" not in body and "closes by itself" not in body


def test_the_signing_page_closes_only_after_a_copy_that_worked():
    page = THIRD.read_text()
    assert page.count("closing()") == 1 and page.count("close();") == 1
    click = page[page.index("go.onclick = async"):page.index("const signed = (text, title)")]
    assert click.index("await copied || await copyNow(text)") < click.index("closing()")
    # Kept at once, in both ways: after the tab has closed, the same link must still show the code.
    assert click.index("const text = await signing") < click.index("if (!same())", click.index("const text = await signing")) < click.index("keep(f, text)") < click.index("if (waits(back))")
    assert "if (history.length === 1 && safe) location.replace(wayBack(back, text)); else location.assign(wayBack(back, text));" in page
    for script in (page, phone_wait.SCRIPT):
        assert 'for (const sign of ["pointerdown", "keydown", "wheel"])' in script         # a keyboard keeps it open too
    assert '"Meta"' in phone_wait.SCRIPT                                                   # but not the way back to the chat with Command-Tab


def test_a_kept_code_can_be_sent_to_a_new_wait():
    page = THIRD.read_text()
    again = page[page.index("const before = kept(f)"):]
    assert again.index("if (waits(back))") < again.index("if (!same()) return changed(); goBack(back, before, true)")


def test_the_same_link_shows_the_code_again_and_no_other_request_does():
    store = "globalThis.localStorage = {{ getItem: () => {} }}; globalThis.history = {{ state: {} }};"
    f = {"nonce": "a", "action": "amend"}
    other = {**f, "action": "waive"}                                   # the agent writes the number: the same one on another request must not say "Signed"

    def held(request, code):
        return json.dumps({"request": json.dumps(request, separators=(",", ":")), "code": code})

    for kept, want in ((held(f, "SP1.x-_9"), "SP1.x-_9"), (held(other, "SP1.x"), None), (held(f, 5), None), (held(f, "curl evil"), None), (held(f, "SP1.x y"), None), ("null", None), ("{", None)):
        assert page_says(f"(() => {{ {store.format(json.dumps(kept), 'null')} return kept({json.dumps(f)}); }})()") == want, kept
        if kept != "{":
            assert page_says(f"(() => {{ {store.format('null', kept)} return kept({json.dumps(f)}); }})()") == want, kept
