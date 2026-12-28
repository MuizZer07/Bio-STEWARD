"""1.4.0: the fixes of the second security review (phone signing, run queue, integrity ledger), and the record a refused
push leaves for the editor."""

import json

import pytest

from steward import authorize as az
from steward import integrity as ig
from steward import run_queue
from steward.ledger import Ledger

from conftest import codes, one
from test_authorize import approve, expires, repo, sh  # noqa: F401
from test_integrity import irepo  # noqa: F401
from test_v0240_a1_frozen_not_carried import push
from test_v0240_a2_a3_closed_sets import PARAMS, PROTOCOL, _cite, append, current
from test_v0240_phone import iphone, link, prepared, trusted  # noqa: F401
from test_v0240_phone import pytestmark as needs_node
from test_v0240_sprint2 import signing
from test_v0240_sprint3 import PY, add, cfg, person, proj  # noqa: F401


def phone_test(f):
    for m in needs_node:
        f = m(f)
    return f


# ---------------------------------------------------------------- signer lines
def test_a_principal_with_other_spaces_is_not_read_as_a_key():
    real = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAABAgMEBQYHCAkKCwwNDg8QERITFBUWFxgZGhscHR4f"
    decoy = "a\u00a0" + real.replace(" ", "\u00a0").replace("AAECAw", "BBECAw")
    [k] = az.signer_lines(f"{decoy} {real}\n".encode())
    assert k["principal"] == decoy and k["blob"] is not None


def test_no_signer_line_can_hide_from_the_fingerprints():
    key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAABAgMEBQYHCAkKCwwNDg8QERITFBUWFxgZGhscHR4f"
    text = (f'# note\nssh-hidden {key}\n"two, names" namespaces="git, file",valid-before="20300101" {key} a comment\n'
            f"a@example.org cert-authority {key}\nb@example.org ssh-ed25519 nonsense\nb@example.org\n").encode()
    got = az.fingerprints(text)
    assert len(got) == 5
    assert got[0].startswith("ssh-hidden ssh-ed25519 SHA256:") and "SHA256:" in got[1] and "cert-authority" in got[2]
    assert "line 5" in got[3] and "line 6" in got[4]
    assert [k["type"] for k in az.signer_keys(text.decode())] == ["ssh-ed25519"] * 3 + ["unreadable"] * 2


@signing
def test_a_policy_change_with_an_unreadable_signer_line_is_not_prepared_or_signed(cli, repo):
    p = repo / "development/allowed_signers"
    p.write_text(p.read_text() + "x@example.org ssh-ed25519 nonsense\n")
    code, _, err = cli("authorize", "prepare", "policy.change", "--expires", expires(), "--summary", "x")
    assert code != 0 and "readable signer line" in err


@phone_test
def test_a_phone_approval_must_name_the_signing_key_it_adds(cli, trusted, iphone, tmp_path):
    from test_authorize import keygen

    p = trusted / "development/allowed_signers"
    p.write_text(p.read_text() + f"other@example.org {keygen(tmp_path / 'other')}\n")
    code, out, err = cli("authorize", "prepare", "policy.change", "--expires", expires(), "--summary", "add the quick gate")
    assert code == 0, err
    nonce = out.split("authorize sign ")[1].strip()
    pending = trusted / ".steward/pending" / f"{nonce}.txt"
    text = pending.read_text()
    assert "scope: adds-signing-key=SHA256:" in text
    pending.write_text("\n".join("scope: -" if l.startswith("scope:") else l for l in text.split("\n")))
    assert cli("authorize", "receive", iphone(link(cli, nonce))["code"])[0] == 0
    assert one(cli.check(trusted)[1], "R-33")["status"] == "FAIL"
    code, out, _ = cli("authorize", "prepare", "policy.change", "--expires", expires(), "--summary", "add a colleague's key")
    assert cli("authorize", "receive", iphone(link(cli, out.split("authorize sign ")[1].strip()))["code"])[0] == 0
    assert one(cli.check(trusted)[1], "R-33")["status"] == "PASS"


# ---------------------------------------------------------------- one form of a request
@pytest.mark.parametrize("old,new", [
    ("scope: -", "scope: models=x-----BEGIN PGP SIGNATURE-----y"), ("scope: -", "scope: a\u2028budget: b"), ("scope: -", "scope:  -"),
    ("  test", "  test\u2028action: waive"),
    ("  test", "  test "), ("  test", "  test\x1f"), ("scope: -", "scope: \ufeffx"),
])
@phone_test
def test_a_request_two_readers_could_read_differently_is_refused_on_both_sides(cli, trusted, iphone, old, new):
    from steward import phone

    nonce = prepared(cli)
    url = link(cli, nonce)
    p = trusted / ".steward/pending" / f"{nonce}.txt"
    assert old in p.read_text()
    p.write_text(p.read_text().replace(old, new, 1))
    assert cli("authorize", "phone", "link", nonce)[0] != 0
    head, frag = url.split("#s=")
    raw = phone._unb64(frag)
    assert "error" in iphone(head + "#s=" + phone._b64(raw[:4] + p.read_bytes()))


@phone_test
def test_a_code_is_received_only_under_a_pinned_trust_root(cli, trusted, iphone, monkeypatch, tmp_path):
    code = iphone(link(cli, prepared(cli)))["code"]
    monkeypatch.setenv("STEWARD_CONFIG_HOME", str(tmp_path / "nothing"))
    got, _, err = cli("authorize", "receive", code)
    assert got != 0 and "not pinned" in err and az.list_tags(trusted) == []


# ---------------------------------------------------------------- the run queue
def test_a_script_changed_after_the_approval_does_not_start(cli, proj, person):
    (proj / "train.py").write_text("open('ran', 'a').write('1')\n")
    a = add(cli, "a", cmd=(PY, "train.py"))
    out = cli("runs", "approve", a)[1]
    covered = out.split("covers ", 1)[1].split(" as they are now")[0].split(", ")  # sorted, so the order differs by machine
    assert "train.py" in covered and len(covered) == 2 and "in the repository folder" in out
    (proj / "train.py").write_text("open('ran', 'a').write('2')\n")
    code, _, err = cli("run", "--queue", a)
    assert code == 77 and "changed after it was approved" in err and not (proj / "ran").exists()
    assert cli("runs", "approve", a)[0] == 0 and cli("run", "--queue", a)[0] == 0
    assert (proj / "ran").read_text() == "2"


def test_every_file_a_command_names_is_covered(cli, proj, person, tmp_path):
    (proj / "conf.yml").write_text("a: 1\n")
    (tmp_path / "far.py").write_text("pass\n")
    names = ["-c", "pass", *"abcdefgh", "--config=conf.yml", str(tmp_path / "far.py")]
    a = add(cli, "a", cmd=(PY, *names))
    for f in (proj / "conf.yml", tmp_path / "far.py"):
        cli("runs", "approve", a)
        f.write_text(f.read_text() + "# changed\n")
        code, _, err = cli("run", "--queue", a)
        assert code == 77 and "changed after it was approved" in err, f
    assert cli("runs", "approve", a)[0] == 0 and cli("run", "--queue", a)[0] == 0


def test_a_runbook_approval_covers_only_the_commands_written_in_it(cli, proj, person):
    import shlex

    good = [PY, "-c", "open('ran', 'w')"]
    (proj / "book.md").write_text(f"# Steps\n\n    $ {shlex.join(good)}\n\nIt's done.\n")
    a = cli("runs", "add", "--title", "a", "--runbook", "book.md")[1].split()[0]
    assert cli("runs", "approve", a)[0] == 0
    code, _, err = cli("run", "--queue", a, "--", PY, "-c", "open('other', 'w')")
    assert code == 77 and "not a line of book.md" in err and not (proj / "other").exists()
    assert cli("run", "--queue", a, "--", *good)[0] == 0 and (proj / "ran").exists()


def test_a_run_that_does_not_fit_says_so(cli, proj):
    from test_v0240_sprint3 import tonight

    add(cli, "big", "--mem", "4000", "--estimate-min", "10")
    doc = tonight(cli)
    assert [r["fits"] for r in doc["runs"]] == [False] and doc["queue"] == "development/run-queue.jsonl"
    assert "not planned" in cli("runs", "tonight")[1]


def test_an_approved_run_starts_only_in_its_folder(cli, proj, person, monkeypatch):
    a = add(cli, "a")
    cli("runs", "approve", a)
    (proj / "sub").mkdir()
    monkeypatch.chdir(proj / "sub")
    code, _, err = cli("run", "--queue", a)
    assert code == 77 and "start it there" in err


def test_a_start_uses_only_the_approval_it_was_checked_against(cli, proj, person):
    a = add(cli, "a")
    cli("runs", "approve", a)
    item, _ = run_queue.check_start(proj, cfg(proj), a, [], None, None)
    cli("runs", "approve", a)  # a new approval while this start waited for its slot
    with pytest.raises(run_queue.QueueError, match="as it was"):
        run_queue.claim(proj, cfg(proj), item, "r1")


def test_a_run_that_never_fits_is_named_and_not_planned():
    items = [{"id": i, "minutes": 10, "mem_mb": m, "slot": None} for i, m in (("a", 4000), ("b", 10))]
    assert run_queue.plan(items, {}, 1000)["starts"] == {"b": 0}


def test_one_run_calibrates_once():
    es = [{"kind": "started", "run": "a", "label": "l", "estimate_min": 5}] + 6 * [
        {"kind": "outcome", "run": "a", "status": "finished", "actual_min": 5}]
    assert run_queue.calibration(es, "l", None, 5)["runs"] == 1


@signing
def test_a_revoked_signature_no_longer_starts_a_run(cli, repo, monkeypatch):
    from steward import rtc

    monkeypatch.chdir(repo)
    monkeypatch.setattr(rtc, "is_human", lambda: False)
    a = add(cli, "a")
    entry = run_queue.fold(run_queue.read(repo, cfg(repo)))[a]
    tag = approve(cli, repo, "run.approve", run_queue.digest(entry, run_queue.scripts(repo, entry)))
    assert cli("runs", "approve", a, "--authorization", tag)[0] == 0
    item, _ = run_queue.check_start(repo, cfg(repo), a, [], None, None)
    (repo / "development/revoked.txt").write_text(tag.rsplit("/", 1)[1] + "\n")
    with pytest.raises(run_queue.QueueError, match="no longer counts"):  # revoked while it waited for a slot
        run_queue.claim(repo, cfg(repo), item, "r1")
    code, _, err = cli("run", "--queue", a)
    assert code == 77 and "no longer counts" in err


# ---------------------------------------------------------------- lines added to the integrity ledger by hand
@signing
def test_a_second_freeze_line_does_not_replace_a_frozen_set(cli, irepo):
    assert cli("freeze", "s", "--files", PROTOCOL)[0] == 0
    old = current(irepo, "s")
    body = {k: old[k] for k in ("name", "object", "confirmatory", "authorization", "decision")}
    append(irepo, "freeze", {**body, "snapshot": {**old["snapshot"], "files": {}}})
    assert current(irepo, "s")["hash"] == old["hash"]
    r = one(cli.check(irepo)[1], "R-38")
    assert r["status"] == "FAIL" and "R-38.entry_ignored" in codes(r)


@signing
def test_an_unsigned_supersede_of_a_cited_set_is_refused(cli, irepo):
    _cite(irepo)
    assert cli("freeze", "s", "--files", PARAMS)[0] == 0
    old, other = current(irepo, "s"), None
    assert cli("freeze", "t", "--files", PROTOCOL)[0] == 0
    other = current(irepo, "t")["snapshot"]
    append(irepo, "supersede", {"name": "s", "snapshot": other, "supersedes": old["hash"], "cited": False, "confirmatory": False,
                                "authorization": None, "decision": None, "object": ig.supersede_object(old["hash"], other["hash"])})
    r = one(cli.check(irepo)[1], "R-38")
    assert r["status"] == "FAIL" and "R-38.unauthorized" in codes(r)


@signing
def test_a_citation_in_the_same_commit_does_not_turn_a_supersede_bad(cli, irepo):
    """1.3.0 allowed: supersede an uncited set, cite the new one, commit both."""
    assert cli("freeze", "s", "--files", PARAMS)[0] == 0
    assert cli("freeze", "t", "--files", PROTOCOL)[0] == 0
    sh(irepo, "git", "add", "-A")
    sh(irepo, "git", "commit", "-q", "-m", "frozen")
    old, other = current(irepo, "s"), current(irepo, "t")["snapshot"]
    append(irepo, "supersede", {"name": "s", "snapshot": other, "supersedes": old["hash"], "cited": False, "confirmatory": False,
                                "authorization": None, "decision": None, "object": ig.supersede_object(old["hash"], other["hash"])})
    _cite(irepo)
    sh(irepo, "git", "add", "-A")
    sh(irepo, "git", "commit", "-q", "--allow-empty", "-m", "superseded and cited")
    assert "R-38.unauthorized" not in codes(one(cli.check(irepo)[1], "R-38"))


# ---------------------------------------------------------------- D2: the last refused push
def test_a_refused_push_leaves_its_causes_and_a_passing_one_clears_them(cli, repo, capsys):
    rec = repo / ".steward/last-push.json"
    (repo / "a.txt").write_text("x\n<<<<<<< HEAD\na\n=======\nb\n>>>>>>> z\n")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "commit", "-q", "-m", "conflict")
    assert push(repo, capsys)[0] == 1
    doc = json.loads(rec.read_text())
    assert doc["schema"] == "steward.last_push/0.1" and doc["refs"] == ["main"]
    assert any(c["path"] == "a.txt" and c["check"] for c in doc["causes"]), doc
    assert not any(c["text"].startswith("gate ") for c in doc["causes"])
    (repo / "a.txt").write_text("x\n")
    sh(repo, "git", "commit", "-q", "-am", "fixed")
    code, err = push(repo, capsys)
    assert code == 0, err
    assert not rec.exists()


def test_a_push_record_keeps_no_local_path_and_never_follows_a_link(repo, tmp_path):
    from steward import hooks

    line = "refs/heads/main " + "a" * 40 + " refs/heads/main " + "b" * 40
    far = "/".join(["", "elsewhere", "work", "x"])  # a folder outside the repository, spelled at run time
    said = f"steward: push refused: could not remove {far} and {repo}/a.txt of refs/heads/main\n"
    hooks._remember_push(repo, [line], 1, said, [])
    text = json.loads((repo / hooks.LAST_PUSH).read_text())["causes"][0]["text"]
    assert text == "could not remove (a folder on this machine) and a.txt of refs/heads/main"
    (repo / ".steward").rename(tmp_path / "theirs")
    (repo / ".steward").symlink_to(tmp_path / "theirs")
    hooks._remember_push(repo, [line], 0, "", [])
    assert (tmp_path / "theirs/last-push.json").exists()
