"""1.7.0 part C (RELEASE_v1.7.0_SPEC §4): options and a recommendation, asking again, a second choice, units promised once, approvals handed back."""

import json
import re
import threading
import time

import pytest

from steward import authorize as az
from steward import compute_log, remote, rtc, run_queue
from steward import compute_options as co
from steward.models import load_config
from test_authorize import repo, sh  # noqa: F401
from test_v0240_phone import iphone, link, pytestmark, trusted  # noqa: F401
from test_v170_compute_run import add, colab, entries, fill, outcome, proj, ready, settled  # noqa: F401
from test_v170_passkey_runs import ask, by_hand, nonces, sign, states

HERE = {"ram_mb": 17_000, "busy": False, "load": 0.1, "gpu": True}
NEED = {"label": "x", "command": ["python3", "scripts/job.py"], "estimate_min": None, "gpu": False, "gpu_mem_mb": None, "mem_mb": None,
        "larger_model": False, "stay": None, "prefer": "offload"}


def finished(root, minutes, label="x", around=0.0, machine=None, high_mem=False, moved=False, n=[0]):
    n[0] += 1
    cfg, run = load_config(root), f"r{n[0]}"
    led = remote._ledger(root, cfg)
    far = {"remote": {"machine": machine, "high_mem": high_mem}} if machine else {}
    led.append("started", {"run": run, "label": label, "command": ["c"], "estimate_min": minutes, **far})
    told = {"remote": {"asked": machine, "machine": {"shape": "High-RAM" if high_mem else "Standard"}, "receipt": {"job_s": minutes * 60}, "stop_confirmed": True}}
    led.append("outcome", {"run": run, "status": "finished", "duration_s": (minutes + around) * 60, "actual_min": minutes + around,
                           **({"moved": "here"} if moved else told if machine else {})})


def rows(root, here=HERE, **need):
    return {r["place"]: r for r in co.options(root, load_config(root), {**NEED, **need}, here)}


# the example jobs of the specification: what is asked, what this computer is like, how long it takes here, and what is recommended
@pytest.mark.parametrize("need, here, minutes, pick, reason", [
    ({}, {}, 5, "here", "short"),
    ({}, {}, 300, "cpu", "long"),
    ({}, {"busy": True}, 5, "cpu", "busy"),
    ({}, {}, None, None, "nobody knows"),
    ({"estimate_min": 200}, {}, None, "cpu", "long"),
    ({"gpu": True}, {}, 60, "T4", "model work"),
    ({"gpu": True, "gpu_mem_mb": 30_000}, {"gpu": False}, None, None, "no place"),
    ({"gpu": True, "larger_model": True}, {"ram_mb": 8_000}, None, "T4", "model work"),
    ({"mem_mb": 40_000}, {}, None, "cpu high-mem", "only place"),
    ({"mem_mb": 90_000}, {}, None, None, "no place"),
    ({"stay": "its data stays here"}, {}, 300, "here", "only place"),
    ({"prefer": "units"}, {}, 300, "here", "no units"),
    ({"prefer": "units", "gpu": True}, {"gpu": False}, None, "T4", "fewest units"),
    ({"prefer": "fastest"}, {}, 300, "here", "too little is measured"),
])
def test_the_table_of_example_jobs(proj, need, here, minutes, pick, reason):  # noqa: F811
    if minutes:
        finished(proj, minutes)
    now = {**HERE, **here}
    r = co.options(proj, load_config(proj), {**NEED, **need}, now)
    got, why = co.recommend(r, {**NEED, **need}, now, 30)
    assert got == pick and reason in why, (got, why)
    said = co.text(r, got, why)
    assert "You choose" in said and all(x["title"].partition(" (")[0] in said or "Colab:" in said for x in r)


def test_an_unknown_part_gives_no_total(proj):  # noqa: F811
    finished(proj, 60)
    r = rows(proj)
    assert r["here"]["total"] == (60, 60)
    assert r["cpu"]["total"] is None and r["cpu"]["units"] is None and r["cpu"]["wait"]["range"] is None
    finished(proj, 90, around=2, machine="cpu")
    r = rows(proj)
    assert r["cpu"]["work"]["range"] == (90, 90) and r["cpu"]["setup"]["range"] == pytest.approx((2, 2)) and r["cpu"]["total"] is None  # the wait is still unknown
    assert r["cpu"]["units"][0] == pytest.approx(92 / 60 * 0.08)
    assert "done in unknown" in co.text(list(r.values()), "cpu", "x")


def test_no_waiting_time_from_too_few_requests(proj, monkeypatch):  # noqa: F811
    day = [0]
    monkeypatch.setattr(compute_log.time, "time", lambda: 1_800_000_000 + day[0] * 86400)
    assert compute_log.history("T4", False)["text"] == "never asked for from this computer"
    for _ in range(25):
        compute_log.asked("T4", False, True, 60)
    assert compute_log.history("T4", False)["wait_s"] is None  # enough requests, on one day
    for day[0] in (1, 2):
        compute_log.asked("T4", False, False, 600)
        compute_log.asked("T4", False, True, 1200)
    h = compute_log.history("T4", False)
    for n in range(40):
        day[0] = n // 10
        compute_log.asked("cpu", False, n < 4, 60)
    assert compute_log.history("cpu", False)["wait_s"] is None  # mostly refused: the few waits say little
    assert h["wait_s"][0] == 60 and h["wait_s"][1] >= 60 and h["granted"] == 27 and compute_log.history("L4", False)["requests"] == 0
    finished(proj, 90, around=2, machine="T4")
    assert rows(proj, gpu=True)["T4"]["total"] is not None


def test_times_of_one_place_do_not_speak_for_another(proj):  # noqa: F811
    for _ in range(5):
        finished(proj, 100, machine="cpu")
        finished(proj, 10)
    e = entries(proj)
    assert run_queue.calibration(e, "x", None, 10)["runs"] == 5 and run_queue.calibration(e, "x", None, 10, "cpu")["runs"] == 5
    assert run_queue.calibration(e, "x", None, 10, "cpu high-mem")["runs"] == 0
    finished(proj, 10, machine="cpu", moved=True)  # the second choice ran it here
    assert run_queue.calibration(entries(proj), "x", None, 10)["runs"] == 6 and rows(proj)["cpu"]["work"]["range"] == (100, 100)


def test_the_command_compares_and_starts_nothing(cli, proj, colab):  # noqa: F811
    code, out, err = cli("compute", "options", "--estimate-min", "90", "--", "python3", "scripts/job.py")
    assert code == 0 and "Recommended: Colab CPU" in out and "You choose" in out and "never asked for" in out, err
    assert not [c for c in colab.calls if c[0] == "new"]
    (proj / "secret.txt").write_text("x")
    out = cli("compute", "options", "--estimate-min", "90", "--", "python3", "scripts/job.py", "secret.txt")[1]
    assert "Recommended: this computer" in out and "secret.txt" in out
    out = cli("compute", "options", "--estimate-min", "90", "--output", "secret.txt", "--", "python3", "scripts/job.py", "secret.txt")[1]
    assert "Recommended: Colab CPU" in out
    assert cli("compute", "options")[0] != 0 and cli("compute", "options", "--mem", "nan", "--", "x")[0] != 0


def test_a_live_check_is_asked_by_a_person_and_leaves_nothing(cli, proj, colab, monkeypatch):  # noqa: F811
    monkeypatch.setattr(rtc, "is_human", lambda: False)
    assert cli("compute", "check", "T4")[0] != 0 and not colab.calls
    monkeypatch.setattr(rtc, "is_human", lambda: True)
    code, out, err = cli("compute", "check", "T4")
    assert code == 0 and "was free a moment ago" in out and not colab.machines, err
    colab.says(new="refuse")
    code, out, _ = cli("compute", "check", "T4")
    assert code != 0 and "gave no machine" in out and not colab.machines
    assert compute_log.history("T4", False)["requests"] == 2
    colab.says()
    with pytest.raises(run_queue.QueueError, match="signature"):  # the check of an L4 rents one too
        co.check_now(proj, load_config(proj), "L4")
    monkeypatch.setattr(rtc, "refuse_if_ground_stop", lambda: "a ground stop is on")
    assert cli("compute", "check", "T4")[0] != 0
    assert json.loads(cli("compute", "status", "--format", "json")[1])["open_runs"] == [] and promised() == {}


def promised():
    return compute_log._read(compute_log._path())["promised"]


# ---------------------------------------------------------------- asking again
def soon(monkeypatch, *waits):
    monkeypatch.setattr(remote, "RETRY_WAITS", waits)


def later(colab, seconds, **says):  # noqa: F811
    t = threading.Timer(seconds, lambda: colab.says(**says))
    t.start()
    return t


def test_no_machine_now_is_asked_again_and_the_job_runs_once(cli, proj, colab, monkeypatch):  # noqa: F811
    soon(monkeypatch, 0.3)
    ready(cli)
    colab.says(new="refuse")
    t = later(colab, 2)
    code, _, err = cli("run", "--queue", "RUN-001")
    t.join()
    e = settled(proj, colab)
    assert code == 0 and "Asking again" in err and e["status"] == "finished" and e["remote"]["requests"] > 1 and e["remote"]["waited_s"] > 0
    h = compute_log.history("T4", False)
    assert h["granted"] == 1 and h["requests"] == e["remote"]["requests"] and promised() == {}
    assert cli("run", "--queue", "RUN-001")[0] == 77


def test_a_request_without_a_machine_leaves_the_approval_usable(cli, proj, colab):  # noqa: F811
    ready(cli)
    colab.says(new="refuse")
    code, _, err = cli("run", "--queue", "RUN-001")
    assert code == 1 and "still counts" in err and states(proj)["RUN-001"] == "approved" and settled(proj, colab)["remote"]["machine"] is None
    colab.says()
    assert cli("run", "--queue", "RUN-001")[0] == 0 and cli("run", "--queue", "RUN-001")[0] == 77


def test_a_run_that_had_a_machine_uses_the_approval_up(cli, proj, colab):  # noqa: F811
    ready(cli)
    colab.says(upload="fails")
    code, _, err = cli("run", "--queue", "RUN-001")
    assert code == 1 and "still counts" not in err and states(proj)["RUN-001"] == "started"


def test_an_unclear_request_uses_the_approval_up(cli, proj, colab):  # noqa: F811
    ready(cli)
    colab.says(new="unclear")
    assert cli("run", "--queue", "RUN-001")[0] == 1 and states(proj)["RUN-001"] == "started" and promised()


def test_the_asking_ends_with_the_approval_or_the_wait(cli, proj, colab, monkeypatch):  # noqa: F811
    soon(monkeypatch, 0.2)
    ready(cli)
    colab.says(new="refuse")
    t = time.time()
    code, _, err = cli("run", "--queue", "RUN-001", "--wait-timeout", "2")
    assert code == 1 and time.time() - t < 20 and states(proj)["RUN-001"] == "approved"
    assert cli("run", "--queue", "RUN-001", "--wait-timeout", "nan")[0] != 0


def test_a_dropped_run_is_not_asked_for_again(cli, proj, colab, monkeypatch):  # noqa: F811
    soon(monkeypatch, 0.5)
    ready(cli)
    colab.says(new="refuse")
    cfg = load_config(proj)
    t = threading.Timer(1.5, lambda: run_queue.ledger(proj, cfg).append("dropped", {"id": "RUN-001", "note": "no"}))
    t.start()
    assert cli("run", "--queue", "RUN-001")[0] == 1
    t.join()
    assert "dropped meanwhile" in outcome(proj)["breached"] and states(proj)["RUN-001"] == "dropped"


# ---------------------------------------------------------------- the second choice
def test_the_second_choice_is_this_computer_only_when_it_was_named(cli, proj, colab):  # noqa: F811
    shown = ready(cli, "--else", "here", "--else-after", "0")
    assert "or, if none is free after 0 h, this computer" in shown
    colab.says(new="refuse")
    code, _, err = cli("run", "--queue", "RUN-001")
    e = outcome(proj)
    assert code == 0 and e["status"] == "finished" and e["moved"] == "here" and "remote" not in e and e["remote_tried"]["machine"] is None, err
    assert (proj / "results/out.txt").read_text() == "ABC" and e["outputs"]["results/out.txt"]
    assert not remote.open_runs(proj, entries(proj)) and cli("run", "--queue", "RUN-001")[0] == 77 and promised() == {}


def test_the_published_formats_know_the_second_choice(cli, proj):  # noqa: F811
    from steward import interface_schemas as sc

    assert add(cli, "--else", "here", "--else-after", "2")[0] == 0
    for command, model in (("list", sc.RunsList), ("tonight", sc.RunsTonight)):
        code, out, err = cli("runs", command, "--format", "json")
        doc = json.loads(out)
        model.model_validate(doc)
        assert code == 0 and doc["runs"][0]["remote"]["second"] == {"machine": "here", "after_hours": 2}, err


def test_the_second_choice_can_be_another_machine(cli, proj, colab, monkeypatch):  # noqa: F811
    ready(cli, "--else", "cpu", "--else-after", "0")
    colab.says(new="refuse")
    real = remote.compute._ask

    def once(program, *args, **kw):
        out = real(program, *args, **kw)
        if "new" in args:
            colab.says()
        return out
    monkeypatch.setattr(remote.compute, "_ask", once)
    code, _, err = cli("run", "--queue", "RUN-001")
    e = settled(proj, colab)
    assert code == 0 and e["remote"]["asked"] == "cpu" and e["remote"]["machine"]["hardware"] == "CPU", err
    assert [c for c in colab.calls if c[0] == "new"][-1].count("--gpu") == 0


@pytest.mark.parametrize("options", [("--else", "here"), ("--else-after", "2"), ("--else", "T4", "--else-after", "1"), ("--else", "cpu", "--else-after", "nan"),
                                     ("--else", "cpu", "--else-after", "25")])
def test_a_half_or_senseless_second_choice_is_refused(cli, proj, options):  # noqa: F811
    assert add(cli, *options)[0] != 0


def test_a_second_choice_that_needs_a_signature_needs_one(cli, proj):  # noqa: F811
    toml = proj / "steward.toml"
    toml.write_text(toml.read_text())
    assert add(cli, "--else", "L4", "--else-after", "1", machine="cpu")[0] == 0
    code, _, err = cli("runs", "approve", "RUN-001")
    assert code == 77 and "needs a signature each time" in err


def test_a_file_that_changed_while_waiting_does_not_run_here(cli, proj, colab, monkeypatch):  # noqa: F811
    ready(cli, "--else", "here", "--else-after", "0")
    colab.says(new="refuse")
    real = remote.compute._ask

    def change(program, *args, **kw):
        if "new" in args:
            (proj / "scripts/job.py").write_text("raise SystemExit('other')")
        return real(program, *args, **kw)
    monkeypatch.setattr(remote.compute, "_ask", change)
    assert cli("run", "--queue", "RUN-001")[0] == 1
    assert "changed after it was approved" in outcome(proj)["breached"] and not (proj / "results/out.txt").exists()


# ---------------------------------------------------------------- units
def test_two_projects_cannot_be_promised_the_same_units(cli, proj, colab):  # noqa: F811
    account = remote.hashlib.sha256(b"me@example.org").hexdigest()
    compute_log.promise("another-project", account, 95, 100, time.time() + 3600)
    ready(cli)
    code, _, err = cli("run", "--queue", "RUN-001")
    assert code == 1 and "95 of them are promised" in outcome(proj)["breached"] and not [c for c in colab.calls if c[0] == "new"]
    assert states(proj)["RUN-001"] == "approved"
    compute_log.release("another-project")
    assert cli("run", "--queue", "RUN-001")[0] == 0 and promised() == {}


def test_a_promise_ends_by_itself_and_is_per_account(proj):  # noqa: F811
    compute_log.promise("a", "me", 90, 100, time.time() + 0.2)
    compute_log.promise("b", "you", 90, 100, time.time() + 60)
    with pytest.raises(compute_log.NotEnough):
        compute_log.promise("c", "me", 20, 100, time.time() + 60)
    time.sleep(0.3)
    compute_log.promise("c", "me", 20, 100, time.time() + 60)


def test_many_at_once_never_promise_more_than_there_is(proj):  # noqa: F811
    won = []

    def go(n):
        try:
            compute_log.promise(f"r{n}", "me", 30, 100, time.time() + 60)
            won.append(n)
        except compute_log.NotEnough:
            pass
    ts = [threading.Thread(target=go, args=(n,)) for n in range(12)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert len(won) == 3


@pytest.mark.parametrize("content", ["{", "[]", "null", '{"requests": 5}', '{"promised": []}', '{"promised": {"r": {"units": "8", "until": 9e9}}}',
                                     '{"promised": {"r": {"units": NaN, "until": 9e9, "account": "a"}}}', '{"promised": {"r": {"units": -5, "until": 9e9, "account": "a"}}}',
                                     '{"promised": {"r": {"units": 5, "until": NaN, "account": "a"}}}', '{"promised": {"r": {"units": 5, "until": 9e9}}}',
                                     pytest.param("[" * 100_000, id="deep")])
def test_a_damaged_record_rents_nothing(cli, proj, colab, content):  # noqa: F811
    p = compute_log._path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    ready(cli)
    assert cli("run", "--queue", "RUN-001")[0] == 1 and not colab.machines and "nothing was rented" in outcome(proj)["breached"]
    assert states(proj)["RUN-001"] == "approved" and p.read_text() == content


# ---------------------------------------------------------------- signatures
@pytest.fixture
def signed(cli, trusted, colab, iphone, monkeypatch):  # noqa: F811
    monkeypatch.chdir(trusted)
    monkeypatch.setattr(rtc, "is_human", lambda: False)
    fill(trusted)
    code, _, err = add(cli, "--else", "here", "--else-after", "20")
    assert code == 0, err
    tag = sign(cli, iphone, nonces(ask(cli, "RUN-001"))[0])
    assert cli("runs", "approve", "--authorization", tag)[0] == 0
    return trusted, tag


def test_a_signed_run_without_a_machine_can_start_again_once(cli, signed, colab):  # noqa: F811
    root, _ = signed
    for _ in range(2):
        colab.says(new="refuse")
        assert cli("run", "--wait-timeout", "0", "--queue", "RUN-001")[0] == 1 and states(root)["RUN-001"] == "approved"
    colab.says()
    assert cli("run", "--queue", "RUN-001")[0] == 0 and cli("run", "--queue", "RUN-001")[0] == 77


def test_a_hand_written_return_does_not_give_a_signature_back(cli, signed):
    root, tag = signed
    assert cli("run", "--queue", "RUN-001")[0] == 0
    cfg = load_config(root)
    run = run_queue.fold(run_queue.read(root, cfg))["RUN-001"]["run"]
    run_queue.ledger(root, cfg).append("returned", {"id": "RUN-001", "run": run})
    assert states(root)["RUN-001"] == "approved"  # the queue file says so
    code, _, err = cli("run", "--queue", "RUN-001")
    assert code == 77 and "already started RUN-001 once" in err


def test_a_revoked_signature_ends_the_asking(cli, signed, colab, monkeypatch):  # noqa: F811
    root, tag = signed
    soon(monkeypatch, 1)
    colab.says(new="refuse")
    t = threading.Timer(1, lambda: (root / "development/revoked.txt").write_text(tag.rsplit("/", 1)[1] + "\n"))
    t.start()
    code, _, err = cli("run", "--queue", "RUN-001")
    t.join()
    assert code == 1 and "no longer counts" in outcome(root)["breached"] and not colab.machines


def test_the_signed_facts_name_the_second_choice(cli, signed):
    root, tag = signed
    scope = az.verify_record(root, load_config(root), tag)["scope"]
    assert re.fullmatch(r"RUN-001: a Colab T4, at most 6 h and 8 units, or, if none is free after 20 h, this computer", scope)
    by_hand(root, "RUN-001", tag)


# ---------------------------------------------------------------- after the independent reading (2026-12-27)
def during_the_request(monkeypatch, act):
    """`act` happens while Colab is being asked."""
    real = remote.compute._ask

    def ask(program, *args, **kw):
        out = real(program, *args, **kw)
        if "new" in args:
            act()
        return out
    monkeypatch.setattr(remote.compute, "_ask", ask)


@pytest.mark.parametrize("second", [["--else", "here", "--else-after", "0"], []])
@pytest.mark.parametrize("change", ["dropped", "ground stop", "colab off", "upload list"])
def test_what_changes_during_a_request_counts_before_the_next_step(cli, proj, colab, monkeypatch, second, change):  # noqa: F811
    soon(monkeypatch, 0.2)
    ready(cli, *second)
    colab.says(new="refuse")
    cfg, toml = load_config(proj), proj / "steward.toml"
    text = toml.read_text()

    def act():
        if change == "dropped":
            run_queue.ledger(proj, cfg).append("dropped", {"id": "RUN-001", "note": "no"})
        elif change == "ground stop":
            monkeypatch.setattr(rtc, "refuse_if_ground_stop", lambda: "a ground stop is on")
        elif change == "colab off":
            toml.write_text(text[:text.index("[compute.colab]")])
        else:
            toml.write_text(re.sub(r"(?m)^upload = .*$", "upload = []", text))
    during_the_request(monkeypatch, act)
    code, _, err = cli("run", "--queue", "RUN-001")
    assert code != 0 and not (proj / "results/out.txt").exists() and len([c for c in colab.calls if c[0] == "new"]) == 1, err


def test_this_computer_is_no_second_choice_for_what_only_the_machine_prepares(cli, proj, colab):  # noqa: F811
    here = ("--else", "here", "--else-after", "1")
    for extra in (["--fetch", "data/big.txt", "https://example.org/big.txt", "size:3"], ["--apt", "samtools"]):
        code, _, err = add(cli, *here, *extra)
        assert code != 0 and "cannot be the second choice" in err


def test_a_terminal_approval_of_a_colab_run_starts_once_whatever_the_queue_says(cli, proj, colab):  # noqa: F811
    ready(cli)
    assert cli("run", "--queue", "RUN-001")[0] == 0
    cfg = load_config(proj)
    run_queue.ledger(proj, cfg).append("returned", {"id": "RUN-001", "run": run_queue.fold(run_queue.read(proj, cfg))["RUN-001"]["run"]})
    code, _, err = cli("run", "--queue", "RUN-001")
    assert code == 77 and "already started RUN-001 once" in err


def test_units_stay_aside_while_a_machine_may_live(cli, proj, colab):  # noqa: F811
    ready(cli)
    colab.says(upload="fails", stop="fails")
    assert cli("run", "--queue", "RUN-001")[0] != 0
    (held,) = promised().values()
    assert held["until"] > time.time() + 23 * 3600


def test_a_held_record_does_not_hold_up_a_run(proj, monkeypatch):  # noqa: F811
    import fcntl

    monkeypatch.setattr(compute_log, "LOCK_S", 0.3)
    compute_log.asked("T4", False, True, 1)
    with open(compute_log._path().with_suffix(".lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        t = time.monotonic()
        compute_log.asked("T4", False, True, 1)
        with pytest.raises(OSError):
            compute_log.promise("r", "a", 1, 10, time.time() + 9)
    assert time.monotonic() - t < 5 and compute_log.history("T4", False)["requests"] == 1


@pytest.mark.parametrize("count, total, ends_early", [(1, 10.0, True), (2, 12.0, True), (2, 2.0, False), (3, 12.0, False)])
def test_a_rise_in_the_rate_is_noticed_beside_other_machines(proj, count, total, ends_early):  # noqa: F811
    spec = {"machine": "T4", "high_mem": False, "max_hours": 6.0, "max_units": 8.0}
    job = remote.Run(proj, {"remote": spec, "command": [], "cwd": None}, "r1", {}, lambda *a: None, proj / "x.log")
    job.folder.mkdir(parents=True)
    job.limit(1.32)
    before, job.all, job.base = job.ends, {"count": 2, "rate": 2.0}, 1.32

    class Colab:
        def usage(self):
            return {"count": count, "rate": total, "balance": 100}

        def upload(self, *a):
            return True
    job.watch(Colab(), remote.RATE_EVERY - 1)
    assert (job.ends < before) is ends_early


def test_a_model_larger_than_this_computer_is_not_offered_here(proj):  # noqa: F811
    assert "in all" in rows(proj, gpu=True, gpu_mem_mb=100_000)["here"]["why_not"]
    assert "a guess" in co.text(list(rows(proj, gpu=True, larger_model=True).values()), None, "x")


def test_names_from_outside_cannot_write_to_the_terminal(proj):  # noqa: F811
    odd = proj / remote.FOLDER / "x\nAll settled"
    odd.mkdir(parents=True)
    (odd / "open.json").write_text('{"requested": 1}')
    assert remote.open_runs(proj, entries(proj)) == []
    (m,) = remote.compute.read_machines("[a\x07b] m-1 | Hardware: T4 | Shape: Standard | Variant: GPU\n")
    assert m["name"] == "ab"


def test_a_run_moved_here_is_no_open_machine_after_a_crash(cli, proj, colab, monkeypatch):  # noqa: F811
    from steward import runner

    ready(cli, "--else", "here", "--else-after", "0")
    colab.says(new="refuse")
    seen, real = [], runner.execute

    def execute(*a, **kw):
        with monkeypatch.context() as m:
            m.setattr(remote, "followed", lambda s: False)
            seen.append(remote.open_runs(proj, entries(proj)))
        return real(*a, **kw)
    monkeypatch.setattr(runner, "execute", execute)
    assert cli("run", "--queue", "RUN-001")[0] == 0 and seen == [[]]
