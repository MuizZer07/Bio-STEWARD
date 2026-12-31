"""1.6.0 part A: the passkey link first, on every surface, and the passkey a person already has."""

import json
import re

import pytest

from steward import authorize as az
from steward import cockpit, phone, signing
from steward.models import load_config
from test_authorize import expires, repo, sh  # noqa: F401
from test_v0240_phone import HOST, ROOT, iphone, link, prepared, pytestmark, trusted  # noqa: F401


def pin_elsewhere(blob, checkout="/x/other", rid="11111111-1111-4111-8111-111111111111"):
    tf = az.trust_file()
    text = tf.read_text() if tf.is_file() else ""
    line = signing.line_for(blob, "someone").replace('"', '\\"')
    tf.write_text(text + f'\n[repos."{rid}"]\nbaseline = "{"0" * 40}"\ncheckout = "{checkout}"\nsigners = "{line}\\n"\n')


def blob_of(made):
    line, _, _ = phone.signer_line(made["code"], "someone")
    return az.signer_lines(line.encode())[0]["blob"]


def test_a_trusted_passkey_comes_first_on_every_surface(cli, trusted):
    cfg = load_config(trusted)
    code, out, _ = cli("authorize", "prepare", "amend", "--object", "approve.txt", "--expires", expires())
    nonce = out.split("authorize sign ")[1].strip()
    assert out.index(f"authorize phone link {nonce}") < out.index(f"authorize sign {nonce}")
    listed = cli("authorize", "pending")[1]
    assert listed.index("phone link") < listed.index("sign-pending") and "add a passkey" not in listed
    doc = json.loads(cli("authorize", "pending", "--format", "json")[1])
    assert doc["passkey"] == "trusted" and doc["items"][0]["sign_argv"][:3] == ["steward", "authorize", "sign"]
    code, out, err = cli("next", "--format", "json")
    assert code == 0, err
    row = next(r for r in json.loads(out)["waiting_on_human"] if r["kind"] == "signature")
    assert row["command"] == f"steward authorize phone link {nonce}"
    notes = json.loads(cli("notifications", "--format", "json")[1])
    assert f"steward authorize phone link {nonce}" in json.dumps(notes)
    assert signing.inline(trusted, cfg, nonce).startswith("steward authorize phone link")


def test_a_waiting_policy_change_names_the_link_and_no_report_holds_one(cli, trusted):
    t = trusted / "steward.toml"
    t.write_text(t.read_text() + "\n# a comment\n")
    out = cli("authorize", "prepare", "policy.change", "--expires", expires())[1]
    nonce = out.split("authorize sign ")[1].strip()
    seen = [out] + [cli(*a)[1] for a in (("check",), ("check", "--format", "json"), ("next",), ("authorize", "pending"),
                                         ("authorize", "pending", "--format", "json"), ("tidy",), ("notifications",))]
    assert f"sign with: steward authorize phone link {nonce}" in seen[1]
    assert not any("#s=" in s for s in seen)  # the link holds the whole request


def test_without_a_passkey_the_terminal_comes_first_and_the_hint_once(cli, repo):
    out = cli("authorize", "prepare", "amend", "--object", "approve.txt", "--expires", expires())[1]
    assert "phone link" not in out and out.count(signing.ADD_NEW) == 1
    out = cli("authorize", "pending")[1]
    assert "authorize sign-pending" in out and out.count(signing.ADD_NEW) == 1
    assert json.loads(cli("authorize", "pending", "--format", "json")[1])["passkey"] == "none"
    assert "phone add" not in cli("check")[1]


def test_a_key_only_in_the_working_tree_is_not_trusted(cli, repo, iphone):
    assert cli("authorize", "phone", "add", iphone()["code"])[0] == 0
    assert signing.passkey(repo, load_config(repo)) == "none"


def test_an_existing_passkey_is_offered_once_and_counts_after_the_pin(cli, repo, iphone):
    made = iphone()
    blob = blob_of(made)
    pin_elsewhere(blob)
    pin_elsewhere(blob, "/x/third", "22222222-2222-4222-8222-222222222222")
    keys = signing.existing(load_config(repo))
    assert [(k["fingerprint"], k["projects"]) for k in keys] == [(made["fingerprint"], ["/x/other", "/x/third"])]
    assert "phone add --existing" in cli("authorize", "prepare", "amend", "--object", "approve.txt", "--expires", expires())[1]
    assert made["fingerprint"] in cli("authorize", "phone", "add")[1]  # offered before a new one is made
    code, _, err = cli("authorize", "phone", "add", "--existing")  # never chosen for the person, even when there is one
    assert code == 64 and made["fingerprint"] in err and "/x/other" in err
    code, out, err = cli("authorize", "phone", "add", "--existing", made["fingerprint"])
    assert code == 0 and made["fingerprint"] in out and "does not count yet" in out, err
    assert signing.passkey(repo, load_config(repo)) == "elsewhere"
    again = cli("authorize", "phone", "add", "--existing", made["fingerprint"])[1]
    assert "already in" in again and "does not count yet" in again
    sh(repo, "git", "commit", "-q", "-am", "key")
    assert cli("authorize", "pin")[0] == 0
    assert signing.passkey(repo, load_config(repo)) == "trusted"
    nonce = prepared(cli)
    assert cli("authorize", "receive", iphone(link(cli, nonce))["code"])[0] == 0


def test_a_passkey_of_another_site_is_not_offered_and_several_need_a_name(cli, repo, iphone):
    pin_elsewhere(blob_of(iphone(host="signing.example", key="far.pem")))
    assert signing.existing(load_config(repo)) == []
    assert cli("authorize", "phone", "add", "--existing")[0] != 0
    a, b = iphone(key="a.pem"), iphone(key="b.pem")
    pin_elsewhere(blob_of(a), rid="33333333-3333-4333-8333-333333333333")
    pin_elsewhere(blob_of(b), rid="44444444-4444-4444-8444-444444444444")
    code, _, err = cli("authorize", "phone", "add", "--existing")
    assert code != 0 and a["fingerprint"] in err and b["fingerprint"] in err
    code, out, _ = cli("authorize", "phone", "add", "--existing", b["fingerprint"])
    assert code == 0 and b["fingerprint"] in out
    assert cli("authorize", "phone", "add", "SK1.x", "--existing", "abc")[0] == 64


def test_a_folder_name_never_makes_a_row_of_its_own(cli, repo, iphone):
    pin_elsewhere(blob_of(iphone()), r"/x/a\n  SHA256:forged  (used in ~/real)\u001b[2J")
    err = cli("authorize", "phone", "add", "--existing")[2]
    assert "\x1b" not in err and not any(ln.strip().startswith("SHA256:forged") for ln in err.splitlines())


@pytest.mark.parametrize("options", ['valid-before="20200101"', 'namespaces="file"', "cert-authority"])
def test_a_key_with_limits_is_not_offered_without_them(repo, iphone, options):
    pin_elsewhere(blob_of(iphone()))
    tf = az.trust_file()
    tf.write_text(tf.read_text().replace('namespaces=\\"git\\"', options.replace('"', '\\"')))
    assert options.split("=")[0] in tf.read_text()
    assert signing.existing(load_config(repo)) == []


@pytest.mark.parametrize("text", ["not toml [", "repos = 3\n", '[repos."x"]\nsigners = 4\n', ""])
def test_a_damaged_trust_file_offers_nothing_and_never_stops(repo, text):
    az.trust_file().write_text(text)
    assert signing.existing(load_config(repo)) == []
    assert signing.passkey(repo, load_config(repo)) == "none"


def test_no_other_module_writes_its_own_way_to_sign():
    """A surface that names a terminal signing command itself would miss the passkey."""
    for p in (ROOT / "src/steward").glob("*.py"):
        if p.name in ("signing.py", "authorize.py"):
            continue
        text = p.read_text()
        assert not re.search(r"steward authorize sign(?:-pending\b| [{<])", text), p.name


# ---- the second page
def test_the_second_page_knows_every_action_and_the_first_never_changes(cli, trusted, iphone, monkeypatch):
    script = (ROOT / "docs/sign-2.html").read_text()
    assert set(re.findall(r'^  "([a-z.-]+)": \[', script, re.M)) == set(az.ACTIONS)
    import hashlib

    assert hashlib.sha256((ROOT / "docs/sign.html").read_bytes()).hexdigest() == RELEASED_PAGE
    url = link(cli, prepared(cli, "release.preview"))
    assert url.startswith(phone.SECOND_PAGE + "#")
    assert "error" in iphone(url)  # the 1.4.0 page refuses what it does not know
    signed = iphone(url, page=ROOT / "docs/sign-2.html")
    assert cli("authorize", "receive", signed["code"])[0] == 0
    assert link(cli, prepared(cli)).startswith(phone.DEFAULT_PAGE + "#")
    pages = {phone.DEFAULT_PAGE: (ROOT / "docs/sign.html").read_bytes(), phone.SECOND_PAGE: script.encode(), phone.THIRD_PAGE: (ROOT / "docs/sign-3.html").read_bytes()}
    monkeypatch.setattr(phone, "live_page", lambda u: pages[u])
    assert cli("authorize", "phone", "check")[0] == 0
    pages[phone.SECOND_PAGE] = b"changed"
    assert cli("authorize", "phone", "check")[0] == 1


RELEASED_PAGE = "7f3b7b85b57ed09fa251306f25b122aabd41d669e1acad3962a4360e9ea3b886"
