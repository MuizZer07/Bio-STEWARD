"""1.4.0 sprint 4b: sign on the phone. The page's own script runs in Node with a software passkey, so both halves are
tested against each other and against the system's ssh-keygen. A real iPhone is a separate, manual acceptance step."""

import base64
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from steward import authorize as az
from steward import phone
from steward.models import load_config

from test_authorize import expires, repo, sh  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs/sign.html"
NODE = shutil.which("node")
pytestmark = [pytest.mark.skipif(not (shutil.which("git") and shutil.which("ssh-keygen")), reason="needs git and ssh-keygen"),
              pytest.mark.skipif(not NODE, reason="needs Node to run the page's script")]
HOST = "muizzer07.github.io"

HARNESS = r"""
const fs = require("fs"), vm = require("vm"), { webcrypto: wc, generateKeyPairSync, createPrivateKey, createPublicKey, sign } = require("crypto");
const o = JSON.parse(fs.readFileSync(0, "utf8"));
const page = fs.readFileSync(o.page, "utf8"), script = page.match(/<script>([\s\S]*)<\/script>/)[1];
if (!fs.existsSync(o.key)) fs.writeFileSync(o.key, generateKeyPairSync("ec", { namedCurve: "prime256v1" }).privateKey.export({ type: "sec1", format: "pem" }));
const key = createPrivateKey(fs.readFileSync(o.key)), sha = async (b) => Buffer.from(await wc.subtle.digest("SHA-256", b));
const credentials = {
  create: async ({ publicKey: k }) => { if (k.authenticatorSelection.userVerification !== "required") throw Error("uv");
    return { response: { getPublicKey: () => { const d = createPublicKey(key).export({ type: "spki", format: "der" }); return d.buffer.slice(d.byteOffset, d.byteOffset + d.length); } } }; },
  get: async ({ publicKey: k }) => { if (k.userVerification !== "required") throw Error("uv");
    const ch = o.challenge ? Buffer.from(o.challenge) : Buffer.from(k.challenge);
    const client = Buffer.from(`{"type":"webauthn.get","challenge":"${ch.toString("base64url")}","origin":"${o.origin}"${o.tail}`);
    const auth = Buffer.concat([await sha(Buffer.from(o.host)), Buffer.from([o.flags, 0, 0, 0, 0])]);
    return { response: { authenticatorData: auth, clientDataJSON: client, signature: sign("sha256", Buffer.concat([auth, await sha(client)]), key) } }; } };
const box = vm.createContext({ crypto: wc, TextEncoder, TextDecoder, btoa, atob, navigator: { credentials }, console });
vm.runInContext(script, box);
(async () => {
  try {
    const out = o.link ? await vm.runInContext("(l, h, g) => { const r = request(l.split('#s=')[1]); return sign(r, h, g).then((code) => ({ code, fields: r.fields })); }", box)(o.link, o.host, o.origin)
                       : await vm.runInContext("enrol", box)(o.host);
    console.log(JSON.stringify(out));
  } catch (e) { console.log(JSON.stringify({ error: e.message })); }
})();
"""


@pytest.fixture
def iphone(tmp_path):
    def run(link=None, *, host=HOST, origin=None, flags=5, tail=',"crossOrigin":false}', key="phone.pem", challenge=None, page=PAGE):
        doc = {"page": str(page), "key": str(tmp_path / key), "link": link, "host": host, "origin": origin or f"https://{host}",
               "flags": flags, "tail": tail, "challenge": challenge}
        p = subprocess.run([NODE, "-e", HARNESS], input=json.dumps(doc), capture_output=True, text=True, timeout=60)
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout)
    return run


@pytest.fixture
def trusted(cli, repo, iphone):
    """The phone's key is among the signers the person committed and pinned."""
    made = iphone()
    code, out, err = cli("authorize", "phone", "add", made["code"])
    assert code == 0, err
    assert made["fingerprint"] in out
    sh(repo, "git", "commit", "-q", "-am", "phone key")
    assert cli("authorize", "pin")[0] == 0
    return repo


def prepared(cli, action="amend", obj="approve.txt", summary="test"):
    code, out, err = cli("authorize", "prepare", action, "--object", obj, "--expires", expires(), "--summary", summary)
    assert code == 0, err
    return out.split("authorize sign ")[1].strip()


def link(cli, nonce):
    code, out, err = cli("authorize", "phone", "link", nonce)
    assert code == 0, err
    return re.search(r"https://\S+#s=\S+", out).group(0)


def test_the_page_is_one_self_contained_file_that_may_not_call_out():
    text = PAGE.read_text()
    script = re.search(r"<script>(.*)</script>", text, re.S).group(1)
    want = "sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"default-src 'none'; style-src 'unsafe-inline'; script-src '{want}'" in text  # tools/build_sign_page.py
    assert not re.search(r"fetch\(|XMLHttpRequest|sendBeacon|WebSocket|<link|src=|innerHTML|https?://", text)
    assert phone.shipped_page() == PAGE.read_bytes()
    build = ROOT / "tools/build_sign_page.py"
    if build.is_file():
        assert subprocess.run([sys.executable, build, "--check"]).returncode == 0


@pytest.mark.parametrize("action", ["amend", "release.publish", "release.go-public", "waive", "unseal", "run.approve"])
def test_a_phone_signature_is_an_ordinary_authorization(cli, trusted, iphone, action):
    nonce = prepared(cli, action, summary="Zürich ünï – line\nsecond line")
    signed = iphone(link(cli, nonce))
    assert signed["fields"]["action"] == action and signed["fields"]["summary"].endswith("> Zürich ünï – line\n> second line" if action.startswith("release.") else "Zürich ünï – line\nsecond line")
    assert action.startswith("release.") or signed["fields"]["summary"].startswith("Zürich")  # 1.8.0: Steward's own text first
    code, out, err = cli("authorize", "receive", signed["code"])
    assert code == 0, err
    tag = f"steward/auth/{nonce}"
    v = az.verify(trusted, load_config(trusted), tag, action=action, require_pinned=True)
    assert v.principal == "human@example.org"
    assert [q["state"] for q in az.pending(trusted)] == ["signed"]
    assert cli("authorize", "receive", signed["code"])[0] != 0  # nothing waits any more


def test_the_page_accepts_every_action_steward_knows():
    script = PAGE.read_text()
    listed = set(re.findall(r'^  "([a-z.-]+)": \[', script, re.M))
    assert listed == set(az.ACTIONS) - set(phone.SECOND_PAGE_ACTIONS)  # 1.6.0: the released page never changes
    assert set(re.search(r"const FIELDS = \[(.*?)\]", script).group(1).replace('"', "").split(", ")) == set(az.FIELDS)
    assert phone.TAGGER in script


def test_the_code_survives_a_chat_and_a_damaged_one_is_named(cli, trusted, iphone):
    signed = iphone(link(cli, prepared(cli)))["code"]
    code, _, err = cli("authorize", "receive", signed[:-3])
    assert code != 0 and "copy it again" in err
    assert cli("authorize", "receive", f" {signed[:40]}\n{signed[40:]} ")[0] == 0


@pytest.mark.parametrize("how,why", [
    ({"flags": 1}, "without Face ID"), ({"flags": 4}, "without Face ID"),
    ({"tail": ',"crossOrigin":true}'}, "another page"), ({"tail": ',"topOrigin":"https://evil.example"}'}, "another page"),
    ({"tail": f',"origin":"https://{HOST}"}}'}, "another page"),
    ({"key": "other.pem"}, "does not match"),
])
def test_what_steward_refuses(cli, trusted, iphone, how, why):
    got = iphone(link(cli, prepared(cli)), **how)
    code, _, err = cli("authorize", "receive", got["code"])
    assert code != 0 and why in err, err
    assert az.list_tags(trusted) == []


def test_a_code_from_another_site_or_browser_form_is_refused(cli, trusted, iphone):
    url = link(cli, prepared(cli))
    evil = iphone(url, host="evil.example")
    assert cli("authorize", "receive", evil["code"])[0] != 0
    assert "cannot check" in iphone(url, challenge="something else")["error"]
    assert az.list_tags(trusted) == []


def test_a_changed_request_is_refused(cli, trusted, iphone):
    nonce = prepared(cli)
    signed = iphone(link(cli, nonce))["code"]
    p = trusted / ".steward/pending" / f"{nonce}.txt"
    p.write_text(p.read_text().replace("action: amend", "action: waive"))
    code, _, err = cli("authorize", "receive", signed)
    assert code != 0 and "does not match" in err and az.list_tags(trusted) == []


def test_an_untrusted_phone_key_signs_nothing(cli, repo, iphone):
    nonce = prepared(cli)
    code, out, err = cli("authorize", "phone", "link", nonce)
    assert code == 0 and "no phone key is trusted" in err
    signed = iphone(re.search(r"https://\S+#s=\S+", out).group(0))["code"]
    cli("authorize", "phone", "add", iphone()["code"])  # in the working tree only: not signed, not pinned
    code, _, err = cli("authorize", "receive", signed)
    assert code != 0 and "no phone key is trusted" in err


def test_an_imported_tag_without_face_id_is_refused_wherever_it_is_verified(cli, trusted, iphone, monkeypatch):
    nonce = prepared(cli)
    got = iphone(link(cli, nonce), flags=1)["code"]
    with monkeypatch.context() as m:  # what an older Steward, or plain git, would have stored
        m.setattr(phone, "check", lambda armored: None)
        assert cli("authorize", "receive", got)[0] == 0
    with pytest.raises(az.AuthError, match="without Face ID"):
        az.verify(trusted, load_config(trusted), f"steward/auth/{nonce}", action="amend")


def test_a_plain_signature_naming_a_phone_key_is_refused():
    blob = phone.key_blob(b"\x04" + b"\1" * 64, HOST)
    s = phone._str
    sig = s(phone.KEY_TYPE) + s(s(b"\1") + s(b"\1")) + b"\5" + b"\0" * 4
    whole = b"SSHSIG" + struct.pack(">I", 1) + s(blob) + s(b"git") + s(b"") + s(b"sha512") + s(sig)
    armored = b"-----BEGIN SSH SIGNATURE-----\n" + base64.b64encode(whole) + b"\n-----END SSH SIGNATURE-----\n"
    with pytest.raises(az.AuthError, match="on its page"):
        phone.check(armored)
    with pytest.raises(az.AuthError):
        phone.check(armored + armored)


def test_the_page_refuses_a_request_it_cannot_read_whole(cli, trusted, iphone):
    url = link(cli, prepared(cli))
    head, frag = url.split("#s=")
    raw = phone._unb64(frag)
    for bad in (raw.replace(b"action: amend", b"action: owner"), raw.replace(b"summary: |", b"extra: x\nsummary: |"),
                raw + b"hidden: yes\n", raw.replace(b"action: amend", b"action: amend\naction: amend"), raw[:60], raw + b"\xff"):
        assert "error" in iphone(head + "#s=" + phone._b64(bad)), bad


def test_the_link_needs_https_and_a_short_request(cli, trusted):
    nonce = prepared(cli, summary="x" * 20_000)
    code, _, err = cli("authorize", "phone", "link", nonce)
    assert code != 0 and "too long" in err
    t = trusted / "steward.toml"
    t.write_text(t.read_text().replace("[policy]\n", '[policy]\nsigning_page = "http://example.org/sign.html"\n'))
    assert cli("authorize", "phone", "link", nonce)[0] != 0


def test_the_live_page_is_compared_with_the_shipped_one(cli, trusted, monkeypatch):
    monkeypatch.setattr(phone, "live_page", lambda url: (PAGE.parent / url.rsplit("/", 1)[1]).read_bytes())
    code, out, _ = cli("authorize", "phone", "check")
    assert code == 0 and "is the page this version ships" in out
    monkeypatch.setattr(phone, "live_page", lambda url: PAGE.read_bytes() + b" ")
    code, _, err = cli("authorize", "phone", "check")
    assert code != 0 and "do not sign" in err.lower()


def test_signing_a_policy_change_names_the_keys_it_adds(cli, repo, iphone):
    made = iphone()
    assert cli("authorize", "phone", "add", made["code"])[0] == 0
    code, out, err = cli("authorize", "prepare", "policy.change", "--expires", expires(), "--summary", "add my phone")
    assert code == 0, err
    code, out, err = cli("authorize", "sign", out.split("authorize sign ")[1].strip())
    assert code == 0, err
    assert "adds the signing key human@example.org sk-ecdsa" in out and made["fingerprint"] in out
