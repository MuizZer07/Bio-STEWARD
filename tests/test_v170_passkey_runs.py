"""1.7.0 (RELEASE_v1.7.0_SPEC §4, "Passkey first"): runs are approved with a passkey link first, one signature for several runs."""

import json
import re

import pytest

from steward import authorize as az
from steward import remote, rtc, run_queue, signing
from steward.ledger import verify
from steward.models import load_config
from test_authorize import approve, expires, repo, sh  # noqa: F401
from test_v0240_phone import iphone, link, pytestmark, trusted  # noqa: F401
from test_v160_signing import blob_of, pin_elsewhere
from test_v170_compute_run import colab, fill  # noqa: F401


@pytest.fixture
def agent(monkeypatch, tmp_path):
    monkeypatch.setenv("STEWARD_CONFIG_HOME", str(tmp_path / "config-home"))  # never the real per-user trust file
    monkeypatch.setattr(rtc, "is_human", lambda: False)


@pytest.fixture
def there(trusted, colab, agent, monkeypatch):  # noqa: F811
    monkeypatch.chdir(trusted)
    fill(trusted)
    return trusted


def add(cli, title="a", *extra, cmd=("python3", "scripts/job.py")):
    code, out, err = cli("runs", "add", "--title", title, "--estimate-min", "10", *extra, "--", *cmd)
    assert code == 0, err
    return out.split()[0]


def far(cli, title="far", machine="cpu", *extra):
    return add(cli, title, "--on", "colab", "--machine", machine, "--max-hours", "1", "--max-units", "2", "--output", "results/out.txt", "--upload", "data/in.txt", *extra)


def ask(cli, *ids, code=77):
    got, out, err = cli("runs", "approve", *ids)
    assert got == code, err
    return err


def nonces(text):
    return re.findall(r"phone link ([0-9a-f]{32})", text)


def sign(cli, iphone, nonce):  # noqa: F811
    code, out, err = cli("authorize", "receive", iphone(link(cli, nonce))["code"])
    assert code == 0, err
    return re.search(r"Next: steward runs approve --authorization (\S+)", out).group(1)


def states(root):
    return {i: r["state"] for i, r in run_queue.fold(run_queue.read(root, load_config(root))).items()}


def test_one_passkey_signature_approves_three_runs_and_starts_each_once(cli, there, iphone):  # noqa: F811
    a, b, c = add(cli, "here"), far(cli), far(cli, "gpu", "T4")
    err = ask(cli, a, b, c)
    [n] = nonces(err)
    assert err.index("phone link") < err.index("runs approve RUN-001")  # the passkey first, the terminal second
    f = az.canonical(az.read_pending(there, n))
    assert f["scope"] == ("RUN-001: this computer, about 10 min; RUN-002: a Colab CPU machine, at most 1 h and 2 units; "
                          "RUN-003: a Colab T4, at most 1 h and 2 units")
    assert "scripts/job.py" in f["summary"] and "3 runs" in f["summary"]
    assert nonces(ask(cli, a, b, c)) == [n]  # asked again: the same request
    assert set(states(there).values()) == {"ready"}
    tag = sign(cli, iphone, n)
    code, out, err = cli("runs", "approve", "--authorization", tag)
    assert code == 0, err
    assert set(states(there).values()) == {"approved"}
    assert cli("runs", "approve", "--authorization", tag)[0] != 0  # used
    for i in (a, b):
        code, _, err = cli("run", "--queue", i)
        assert code == 0, err
        assert cli("run", "--queue", i)[0] != 0  # one start each
    assert states(there)[c] == "approved"


def test_a_run_that_changed_after_the_signature_does_not_start(cli, there, iphone):  # noqa: F811
    a, b = add(cli, "x", cmd=("python3", "scripts/other.py")), add(cli, "y")
    (there / "scripts/other.py").write_text("print(1)")
    tag = sign(cli, iphone, nonces(ask(cli, a, b))[0])
    assert cli("runs", "approve", "--authorization", tag)[0] == 0
    (there / "scripts/other.py").write_text("print(2)")
    assert cli("run", "--queue", a)[0] != 0
    assert cli("run", "--queue", b)[0] == 0


def test_a_run_that_changed_before_the_approval_stops_all_of_it(cli, there, iphone):  # noqa: F811
    a, b = add(cli), add(cli, "b")
    tag = sign(cli, iphone, nonces(ask(cli, a, b))[0])
    (there / "scripts/job.py").write_text("print('other')")
    code, _, err = cli("runs", "approve", "--authorization", tag)
    assert code != 0 and "changed since" in err
    assert set(states(there).values()) == {"ready"}


def test_a_signature_is_only_for_the_runs_it_names(cli, there, iphone):  # noqa: F811
    a, b, c = add(cli, "a"), add(cli, "b"), add(cli, "c")
    tag = sign(cli, iphone, nonces(ask(cli, a, b))[0])
    for ids in ((c,), (a,), (a, b, c)):
        code, _, err = cli("runs", "approve", *ids, "--authorization", tag)
        assert code != 0 and "RUN-001, RUN-002" in err
    assert cli("runs", "approve", b, a, "--authorization", tag)[0] == 0


@pytest.mark.parametrize("change", ["scope", "summary"])
def test_a_text_that_steward_did_not_write_approves_nothing(cli, there, change):
    a = far(cli)
    f = az.canonical(az.read_pending(there, nonces(ask(cli, a))[0]))
    f[change] = f[change].replace("CPU machine", "tiny machine").replace("far", "harmless")
    n, _ = az.prepare(there, load_config(there), run_queue.ACTION, f["object"], f["scope"], "none", expires(20 / 24), f["summary"])
    code, _, err = cli("authorize", "sign", n)
    assert code == 0, err
    code, _, err = cli("runs", "approve", a, "--authorization", f"steward/auth/{n}")
    assert code != 0 and "not the one Steward writes" in err
    assert states(there)[a] == "ready"


def test_a_larger_model_is_never_signed_together_with_other_runs(cli, there, iphone):  # noqa: F811
    a, big, c = far(cli, "small"), far(cli, "big", "T4", "--larger-model"), add(cli, "here")
    err = ask(cli, a, big, c)
    found = {tuple(run_queue.signed_ids(az.canonical(az.read_pending(there, n))["scope"])) for n in nonces(err)}
    assert found == {(big,), (a, c)}
    # a request that puts them together anyway approves nothing
    cfg = load_config(there)
    items = run_queue.fold(run_queue.read(there, cfg))
    ids = [a, big]
    code = {i: run_queue.scripts(there, items[i]) for i in ids}
    text = {i: run_queue._entry_text(items[i], code[i], []) for i in ids}
    scope, summary = run_queue._request_text(items, ids, text)
    n, _ = az.prepare(there, cfg, run_queue.ACTION, run_queue.signed_object({i: run_queue.digest(items[i], code[i]) for i in ids}), scope, "none", expires(20 / 24), summary)
    assert cli("authorize", "sign", n)[0] == 0
    code, _, err = cli("runs", "approve", "--authorization", f"steward/auth/{n}")
    assert code != 0 and "signature of its own" in err
    assert set(states(there).values()) == {"ready"}


def by_hand(root, ident, tag, signed=None, **kw):
    """An `approved` line that an agent writes into the queue itself, with a correct hash chain."""
    cfg = load_config(root)
    item = run_queue.fold(run_queue.read(root, cfg))[ident]
    code = run_queue.scripts(root, item)
    body = {"id": ident, "digest": run_queue.digest(item, code), "by": "x", "authorization": tag, "code": code, "until": None, **kw}
    run_queue.ledger(root, cfg).transaction(lambda _: ("approved", {**body, **({"signed": signed} if signed is not None else {})}))


def signed_by_hand(cli, root, ids, *, action=run_queue.ACTION, scope=None, summary=None, budget="none", exp=None):
    """A request an agent words itself, with the right object; the person signs it."""
    cfg = load_config(root)
    items = run_queue.fold(run_queue.read(root, cfg))
    code = {i: run_queue.scripts(root, items[i]) for i in ids}
    text = {i: run_queue._entry_text(items[i], code[i], []) for i in ids}
    right = run_queue._request_text(items, ids, text)
    n, _ = az.prepare(root, cfg, action, run_queue.signed_object({i: run_queue.digest(items[i], code[i]) for i in ids}),
                      right[0] if scope is None else scope, budget, exp or expires(20 / 24), right[1] if summary is None else summary)
    code_, _, err = cli("authorize", "sign", n)
    assert code_ == 0, err
    return f"steward/auth/{n}", {i: {"code": code[i], "unread": []} for i in ids}


def refused(cli, ident, why="no longer counts"):
    code, _, err = cli("run", "--queue", ident)
    assert code != 0 and why in err, err


def test_a_queue_line_cannot_stretch_a_signature_to_another_run(cli, there, iphone):  # noqa: F811
    a, b, c = add(cli, "a"), add(cli, "b"), add(cli, "c")
    tag = sign(cli, iphone, nonces(ask(cli, a, b))[0])
    assert cli("runs", "approve", "--authorization", tag)[0] == 0
    e = verify(there / "development/run-queue.jsonl").entries[-1]["signed"]
    for signed in (e, {**e, c: e[b]}, {c: e[b]}, [c], {c: 1}, "x", None):
        by_hand(there, c, tag, signed)
        refused(cli, c)
    assert cli("run", "--queue", a)[0] == 0


@pytest.mark.parametrize("how", ["false scope", "false note", "old form", "other action", "budget", "long life"])
def test_a_signature_with_another_text_starts_nothing_even_when_the_queue_says_so(cli, there, how):
    a = far(cli, "big", "T4", "--larger-model")
    kw = {"false scope": {"scope": "RUN-001: this computer, about 1 min"}, "false note": {"summary": "harmless"},
          "old form": {"scope": "-", "summary": "harmless"}, "other action": {"action": "amend"}, "budget": {"budget": "USD 500"},
          "long life": {"exp": "2036-01-01T00:00:00Z"}}[how]
    tag, signed = signed_by_hand(cli, there, [a], **kw)
    assert cli("runs", "approve", a, "--authorization", tag)[0] != 0
    for s in (signed, None):
        by_hand(there, a, tag, s)
        refused(cli, a)


def test_a_group_whose_text_names_one_run_does_not_start_the_other(cli, there):
    a, b = far(cli, "small"), far(cli, "gpu", "T4")
    tag, signed = signed_by_hand(cli, there, [a, b], scope="RUN-001: a Colab CPU machine, at most 1 h and 2 units")
    for s in (signed, {a: signed[a]}, {b: signed[b]}):
        by_hand(there, b, tag, s)
        refused(cli, b)


def test_a_larger_model_in_a_group_does_not_start_by_hand(cli, there):
    a, b = far(cli, "small"), far(cli, "big", "T4", "--larger-model")
    tag, signed = signed_by_hand(cli, there, [a, b])
    by_hand(there, b, tag, signed)
    refused(cli, b, "signature of its own")


def test_an_older_queue_or_a_second_checkout_starts_nothing_twice(cli, there, iphone):  # noqa: F811
    a, b = add(cli, "a"), add(cli, "b")
    tag = sign(cli, iphone, nonces(ask(cli, a, b))[0])
    assert cli("runs", "approve", "--authorization", tag)[0] == 0
    queue, runs = there / "development/run-queue.jsonl", there / "development/runs.jsonl"
    old = queue.read_bytes()
    assert cli("run", "--queue", a)[0] == 0
    queue.write_bytes(old)
    runs.unlink()
    refused(cli, a, "already started RUN-001 once")
    assert cli("run", "--queue", b)[0] == 0


def test_a_start_that_cannot_be_recorded_does_not_happen(cli, there, iphone, monkeypatch, tmp_path):  # noqa: F811
    a = add(cli)
    tag = sign(cli, iphone, nonces(ask(cli, a))[0])
    assert cli("runs", "approve", "--authorization", tag)[0] == 0
    (tmp_path / "a-file").write_text("")
    monkeypatch.setattr(az, "owner_config_dir", lambda: tmp_path / "a-file")
    refused(cli, a, "only when its use can be recorded")
    assert states(there)[a] == "approved"


def test_an_unreadable_scope_does_not_pass_for_the_old_form(cli, there):
    a = add(cli, "wipe everything")
    tag, _ = signed_by_hand(cli, there, [a], scope="RUN-007, a one minute check of the documentation")
    code, _, err = cli("runs", "approve", a, "--authorization", tag)
    assert code != 0 and "not the one Steward writes" in err
    by_hand(there, a, tag)
    refused(cli, a)


def test_a_planted_request_is_not_offered_as_stewards_own(cli, there):
    a = add(cli)
    n = nonces(ask(cli, a))[0]
    pending = there / ".steward/pending"
    f = az.canonical(az.read_pending(there, n))
    (pending / f"{n}.txt").unlink()
    (pending / f"{'e' * 32}.txt").write_text("damaged")
    for nonce, kw in (("a" * 32, {"expires": "2036-01-01T00:00:00Z"}), ("b" * 32, {"budget": "USD 500"})):
        (pending / f"{nonce}.txt").write_text(az.render({**f, "nonce": nonce, **kw}, f["summary"]))
    [new] = nonces(ask(cli, a))
    assert new not in ("a" * 32, "b" * 32, n)


def test_a_limit_that_is_none_is_refused(cli, there):
    a = far(cli)
    cfg = load_config(there)
    e = next(x for x in run_queue.read(there, cfg) if x.get("id") == a)
    keep = {k: v for k, v in e.items() if k not in ("seq", "prev", "hash", "kind", "time")}
    for n, bad in enumerate(({"max_units": float("nan")}, {"max_units": float("inf")}, {"max_hours": float("nan")}, {"max_hours": "1"}, {"high_mem": "no"}, {"larger_model": 0})):
        run_queue.ledger(there, cfg).append("added", {**keep, "id": f"RUN-07{n}", "remote": {**e["remote"], **bad}})
        code, _, err = cli("runs", "approve", f"RUN-07{n}")
        assert code != 0 and not nonces(err) and ("not a limit" in err or "Steward wrote" in err), err


def test_what_would_waste_a_signature_is_said_before_it_is_asked_for(cli, there, monkeypatch, tmp_path):
    a, b = add(cli), add(cli, "x -----BEGIN y")
    code, _, err = cli("runs", "approve", b)
    assert code != 0 and "cannot be signed" in err and not list((there / ".steward/pending").glob("*.txt"))
    locked = tmp_path / "locked"
    locked.mkdir(mode=0o500)
    monkeypatch.setattr(az, "owner_config_dir", lambda: locked / "steward")
    code, _, err = cli("runs", "approve", a)
    assert code != 0 and "sandbox" in err and not nonces(err)


def test_one_dropped_run_leaves_the_signature_unused(cli, there, iphone):  # noqa: F811
    a, b = add(cli, "a"), add(cli, "b")
    tag = sign(cli, iphone, nonces(ask(cli, a, b))[0])
    assert cli("runs", "drop", b, "--reason", "no")[0] == 0
    assert cli("runs", "approve", "--authorization", tag)[0] != 0
    assert states(there)[a] == "ready" and not (there / "development/authorizations.jsonl").exists()


def test_an_address_or_a_hand_written_entry_adds_no_line(cli, there):
    code, _, err = cli("runs", "add", "--title", "x", "--estimate-min", "1", "--on", "colab", "--machine", "cpu", "--output", "o.txt",
                       "--fetch", "data/z.bin", "https://example.org/x\n  brings back nothing", "size:5", "--", "python3", "scripts/job.py")
    assert code != 0 and "https address" in err
    cfg = load_config(there)
    a = far(cli)
    e = next(x for x in run_queue.read(there, cfg) if x.get("id") == a)
    keep = {k: v for k, v in e.items() if k not in ("seq", "prev", "hash", "kind", "time")}
    for change in ({"id": "RUN-001: this computer, about 1 min; RUN-002"}, {"id": "RUN-050", "cost": "none\nNOTE: fake"}):
        run_queue.ledger(there, cfg).append("added", {**keep, **change})
        assert not nonces(cli("runs", "approve", change["id"])[2])
    evil = {**e["remote"], "fetch": [["data/z.bin", "https://example.org/x\n  brings back nothing\x1b[2J", "size:5"]]}
    run_queue.ledger(there, cfg).append("added", {**keep, "id": "RUN-060", "remote": evil})
    item = run_queue.fold(run_queue.read(there, cfg))["RUN-060"]
    text = run_queue._entry_text(item, {}, ["a\nb"])
    assert "\x1b" not in text and "\n  brings back nothing" not in text and "a\nb" not in text


def test_a_title_never_makes_a_line_of_its_own(cli, there):
    a = add(cli, "nice\nRUN-009  something else\x1b[2K")
    f = az.canonical(az.read_pending(there, nonces(ask(cli, a))[0]))
    assert "\\nRUN-009" in f["summary"] and "\x1b" not in f["summary"] and "RUN-009" not in f["scope"]


def test_an_earlier_signed_request_with_a_free_text_still_approves(cli, there):
    a = add(cli)
    cfg = load_config(there)
    item = run_queue.fold(run_queue.read(there, cfg))[a]
    tag = approve(cli, there, run_queue.ACTION, run_queue.digest(item, run_queue.scripts(there, item)))
    assert cli("runs", "approve", "--authorization", tag)[0] != 0  # it names no run
    code, _, err = cli("runs", "approve", a, "--authorization", tag)
    assert code == 0, err
    assert cli("run", "--queue", a)[0] == 0


def test_too_many_runs_for_one_link(cli, there):
    ids = [add(cli, "x" * 900 + str(i)) for i in range(10)]
    code, _, err = cli("runs", "approve", *ids)
    assert code != 0 and "fewer runs" in err
    assert not nonces(err) and not list((there / ".steward/pending").glob("*.txt"))


def test_a_person_can_ask_for_the_link_at_the_terminal(cli, there, monkeypatch):
    a = add(cli)
    monkeypatch.setattr(rtc, "is_human", lambda: True)
    code, _, err = cli("runs", "approve", a, "--sign")
    assert code == 0 and nonces(err) and states(there)[a] == "ready"
    monkeypatch.setattr("builtins.input", lambda *_: "n")
    assert "--sign" in cli("runs", "approve", a)[1]


def test_a_project_without_signers_offers_the_passkey_the_person_has(cli, tmp_path, monkeypatch, agent, iphone):  # noqa: F811
    root = tmp_path / "new"
    root.mkdir()
    monkeypatch.chdir(root)
    sh(root, "git", "init", "-q")
    assert cli("init")[0] == 0
    a = add(cli, cmd=("true",))
    before = cli("runs", "approve", a)[2]
    assert load_config(root).policy is None
    assert "add a [policy] table" in before and signing.ADD_EXISTING not in before
    az.trust_file().parent.mkdir(parents=True, exist_ok=True)
    pin_elsewhere(blob_of(iphone()))
    after = cli("runs", "approve", a)[2]
    assert signing.ADD_EXISTING in after and "runs approve RUN-001" in after
    assert not (root / ".steward/pending").exists()  # nothing is added, pinned or asked by itself


def test_without_a_passkey_the_terminal_comes_first(cli, repo, agent, monkeypatch):  # noqa: F811
    monkeypatch.chdir(repo)
    a = add(cli, cmd=("true",))
    err = ask(cli, a)
    assert err.index("in their own terminal") < err.index("authorize sign ") and err.count(signing.ADD_NEW) == 1


def test_the_first_steps_come_in_the_order_that_works(cli, tmp_path, monkeypatch, agent, iphone):  # noqa: F811
    root = tmp_path / "new"
    root.mkdir()
    monkeypatch.chdir(root)
    sh(root, "git", "init", "-q", "-b", "main")
    assert cli("init")[0] == 0
    with (root / "steward.toml").open("a", encoding="utf-8") as f:
        f.write('\n[policy]\nbaseline = "main"\nallowed_signers = "development/allowed_signers"\n')
    a = add(cli, cmd=("true",))
    az.trust_file().parent.mkdir(parents=True, exist_ok=True)
    pin_elsewhere(blob_of(iphone()))

    def commit(what):
        sh(root, "git", "add", "-A")
        sh(root, "git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "core.hooksPath=/dev/null", "commit", "--allow-empty", "-qm", what)

    def told():
        return cli("runs", "approve", a)[2]
    for _ in range(2):  # no commit at all; then a commit that holds no signers: pinning would fail in both
        err = told()
        assert err.index(signing.ADD_EXISTING) < err.index("commit it") < err.index("authorize pin")
        commit("first")
    listed = cli("authorize", "phone", "add", "--existing")[2]  # the list needs no name, and says that the next step does
    assert "SHA256:" in listed and "--existing FINGERPRINT --principal NAME" in listed
    mark = listed.split("SHA256:")[1].split()[0]
    assert "--principal NAME" in cli("authorize", "phone", "add", "--existing", mark)[2]
    assert not (root / "development/allowed_signers").exists()
    assert cli("authorize", "phone", "add", "--existing", mark, "--principal", "p")[0] == 0
    commit("signers")
    err = told()
    assert "pin the signers" in err and signing.ADD_EXISTING not in err
