"""1.7.0: one approved run on several Colab machines, one after another (RELEASE_v1.7.0_SPEC §22)."""

import hashlib
import json
import os
import signal
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

import pytest

from steward import authorize, compute, compute_log, remote, remote_chain, run_queue
from test_authorize import repo  # noqa: F401
from test_v170_compute_keep import STATE, kept
from test_v170_compute_keep import job as write_job
from test_v170_compute_run import add, colab, entries, outcome, proj, ready, settled  # noqa: F401

RUN = ("run", "--queue", "RUN-001")


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(remote, "KEEP_S", 0.2)
    monkeypatch.setattr(remote, "LEAST_S", 0.5)


@pytest.fixture
def after_copy(monkeypatch):
    """Do something once, when the first copy of a machine arrived."""
    todo, real = [], remote.Run.take_kept

    def take(self, *a):
        ok = real(self, *a)
        if ok and todo:
            todo.pop(0)(self)
        return ok
    monkeypatch.setattr(remote.Run, "take_kept", take)
    return todo


@pytest.fixture
def lost_at_start(monkeypatch, colab):
    """So many machines, one after another, are gone just after their job began."""
    left, real = [0], remote.Run.start

    def start(self, c):
        real(self, c)
        if left[0]:
            left[0] -= 1
            colab.says(lose=1)
    monkeypatch.setattr(remote.Run, "start", start)
    return left


def news(colab):
    return sum(c[0] == "new" for c in colab.calls)


def starts(proj):
    return [int(x.rsplit(" ", 1)[1]) for x in (proj / outcome(proj)["log"]).read_text().splitlines() if x.startswith("starting at")]


def stop_at(proj, *rounds):
    """The job hangs after these rounds, but only when it did not start there."""
    write_job(proj, stop=-1)
    p = proj / "scripts/job.py"
    p.write_text(p.read_text().replace("if k == -1:", f"if k in {rounds!r} and not state.with_suffix('.seen%d' % k).exists():"))


def test_a_lost_machine_is_replaced_and_the_result_is_the_same(cli, proj, colab, after_copy):
    write_job(proj, stop=3)
    shown = ready(cli, "--keep", STATE)
    assert "up to 5 of them one after another, in total at most 6 h and 8 units" in shown and "never two at once" in shown
    # an edit in the project during the run does not reach it; the second machine gets the approved job, which stops at 3 only when it passes 3
    after_copy.append(lambda run: (colab.says(lose=1), (proj / "scripts/job.py").write_text("raise SystemExit('edited')")))
    code, _, err = cli(*RUN)
    assert code == 0, err
    e = settled(proj, colab)
    r = e["remote"]
    assert e["status"] == "finished" and (proj / "results/out.txt").read_text() == "rounds 6" and news(colab) == 2
    assert [p["status"] for p in r["machines"]] == ["lost", "finished"] and r["machines"][0]["saved"] != r["machines"][1]["saved"]
    assert r["units_at_most"] == pytest.approx(sum(p["units_at_most"] for p in r["machines"]), abs=0.01)
    assert starts(proj)[-1] == 3 and "machine 2 of at most 5: goes on from the state of" in err
    assert not (proj / remote.FOLDER / e["run"] / remote_chain.STORE).exists() and not compute_log._read(compute_log._path())["promised"]


def test_the_record_names_only_files_that_were_sent(cli, proj, colab):
    write_job(proj)
    (proj / "results").mkdir(exist_ok=True)
    (proj / STATE).write_text('{"k": 5}')  # of an earlier run; the command names it
    ready(cli, "--keep", STATE, cmd=("python3", "scripts/job.py", STATE))
    assert cli(*RUN)[0] == 0 and starts(proj) == [0]
    started = next(e for e in entries(proj) if e["kind"] == "started")
    assert set(started["code"]) == {"scripts/job.py"} and STATE not in started["inputs"]


def test_the_work_is_handed_over_in_time(cli, proj, colab, monkeypatch):
    monkeypatch.setattr(remote, "PART_S", 12.0)  # a slow computer needs most of 5 s to start the job, and then nothing new is saved
    stop_at(proj, 2, 4)
    ready(cli, "--keep", STATE, "--machines", "4")
    code, _, err = cli(*RUN)
    assert code == 0, err
    e = settled(proj, colab)
    assert [p["status"] for p in e["remote"]["machines"]] == ["killed", "killed", "finished"] and starts(proj) == [0, 2, 4] and news(colab) == 3
    assert (proj / "results/out.txt").read_text() == "rounds 6" and e["duration_s"] > 6


def test_a_machine_lost_before_the_first_copy_starts_anew(cli, proj, colab, lost_at_start):
    write_job(proj)
    ready(cli, "--keep", STATE)
    lost_at_start[0] = 1
    code, _, err = cli(*RUN)
    assert code == 0 and "starts anew, nothing was saved" in err, err
    assert settled(proj, colab)["status"] == "finished" and news(colab) == 2


def test_machines_that_save_nothing_new_are_not_followed_by_more(cli, proj, colab, lost_at_start):
    write_job(proj)
    ready(cli, "--keep", STATE)
    lost_at_start[0] = 9
    assert cli(*RUN)[0] == 1
    e = settled(proj, colab)
    assert e["status"] == "lost" and "2 machines in a row saved nothing new" in e["breached"] and news(colab) == 2


@pytest.mark.parametrize("after", ["raise SystemExit(3)", None])
def test_a_job_or_an_input_that_fails_gets_no_second_machine(cli, proj, colab, after):
    write_job(proj, stop=3, after=after or "pass")
    ready(cli, "--keep", STATE, *([] if after else ["--fetch", "data/web.txt", "https://example.org/none.txt", "size:3"]))
    assert cli(*RUN)[0] != 0
    assert settled(proj, colab)["status"] == "failed" and news(colab) == 1


def test_no_second_machine_while_the_first_may_still_run(cli, proj, colab, after_copy, monkeypatch):
    monkeypatch.setattr(remote, "PART_S", 12.0)  # a slow computer needs most of 3 s to start the job, and then nothing is saved
    stop_at(proj, 2)
    ready(cli, "--keep", STATE)
    after_copy.append(lambda run: colab.says(stop="fails"))
    seen = []
    real = remote_chain.Chain.confirm

    def confirm(self, job):
        seen.append((news(colab), len(colab.machines)))
        threading.Timer(0.5, colab.says).start()
        return real(self, job)
    monkeypatch.setattr(remote_chain.Chain, "confirm", confirm)
    code, _, err = cli(*RUN)
    assert code == 0 and seen == [(1, 1)] and "no other machine is rented meanwhile" in err, err
    assert settled(proj, colab)["status"] == "finished" and news(colab) == 2


def test_a_stop_that_is_never_confirmed_ends_the_run_and_says_so(cli, proj, colab, after_copy, monkeypatch):
    monkeypatch.setattr(remote, "PART_S", 12.0)  # a slow computer needs most of 3 s to start the job, and then nothing is saved
    stop_at(proj, 2)
    ready(cli, "--keep", STATE)
    after_copy.append(lambda run: colab.says(stop="fails"))
    real = remote_chain.Chain.confirm

    def confirm(self, job):
        self.until = time.time() + 2  # the end of the approval
        return real(self, job)
    monkeypatch.setattr(remote_chain.Chain, "confirm", confirm)
    code, _, err = cli(*RUN)
    assert code != 0 and "MAY STILL BE RUNNING" in err and news(colab) == 1
    assert settled(proj, colab)["remote"]["stop_confirmed"] is False and colab.machines


def test_a_refusal_for_the_second_machine_does_not_give_the_approval_back(cli, proj, colab, after_copy):
    write_job(proj, stop=3)
    ready(cli, "--keep", STATE)
    after_copy.append(lambda run: colab.says(lose=1, new="refuse"))
    code, _, err = cli(*RUN)
    assert code == 1 and "still counts" not in err and "no further machine" in err and f"cp {remote.FOLDER}" in err
    e = settled(proj, colab)
    assert e["status"] == "lost" and e["remote"]["machine"] and kept(proj) == 3
    assert run_queue.fold(run_queue.read(proj, run_queue_config(proj)))["RUN-001"]["state"] == "started" and cli(*RUN)[0] != 0


def run_queue_config(proj):
    from steward.models import load_config

    return load_config(proj)


def test_hours_units_and_machines_are_those_of_all_together(cli, proj, colab, after_copy, monkeypatch):
    asked, real = [], remote.Run.request

    def request(self, c):
        asked.append((self.spec["max_hours"], self.spec["max_units"]))
        return real(self, c)
    monkeypatch.setattr(remote.Run, "request", request)
    monkeypatch.setattr(remote, "PART_S", 3.0)
    stop_at(proj, 1, 2, 3, 4)
    ready(cli, "--keep", STATE, "--machines", "2")
    assert cli(*RUN)[0] != 0
    e = settled(proj, colab)
    assert "all 2 approved machines were used" in e["breached"] and news(colab) == 2 and kept(proj) == 2
    assert asked[0] == (6, 8) and asked[1][0] < 6 and asked[1][1] < 8
    assert asked[1][1] == pytest.approx(8 - e["remote"]["machines"][0]["units_at_most"])


def test_the_approved_time_ends_the_chain(cli, proj, colab, monkeypatch):
    monkeypatch.setattr(remote, "PART_S", 3.0)
    stop_at(proj, 1, 2, 3, 4)
    ready(cli, "--keep", STATE, "--machines", "9", "--max-hours", "0.0015")  # 5.4 s: a machine and a half
    assert cli(*RUN)[0] != 0
    e = settled(proj, colab)
    assert "approved hours or units are used up" in e["breached"] and news(colab) <= 3
    assert sum(p["used_s"] for p in e["remote"]["machines"]) <= 7  # the time until Colab confirmed the stop counts too


def test_a_dropped_entry_or_a_changed_setting_gets_no_further_machine(cli, proj, colab, after_copy):
    write_job(proj, stop=3)
    ready(cli, "--keep", STATE)
    text = (proj / "steward.toml").read_text()
    after_copy.append(lambda run: (colab.says(lose=1), (proj / "steward.toml").write_text(text.replace('["cpu", "T4", "L4"]', '["cpu"]'))))
    assert cli(*RUN)[0] == 1
    assert "T4 is not in [compute.colab] accelerators" in settled(proj, colab)["breached"] and news(colab) == 1


def test_ctrl_c_ends_it_for_good(cli, proj, colab, after_copy):
    write_job(proj, stop=3)
    ready(cli, "--keep", STATE)
    after_copy.append(lambda run: run.stop.update(sig=signal.SIGINT))
    assert cli(*RUN)[0] == 130
    assert settled(proj, colab)["status"] == "interrupted" and news(colab) == 1 and kept(proj) == 3


def child(proj):
    """`steward run` in a process of its own, with the short waits of these tests."""
    names = ("KEEP_S", "LEAST_S", "POLL_S", "GONE_S", "STOP_WAITS", "RETRY_WAITS", "ASK_WAITS", "LATE_S")
    code = ("import pathlib, sys\nfrom steward import authorize, cli, compute, remote\n"
            f"authorize.owner_config_dir = lambda: pathlib.Path({str(authorize.owner_config_dir())!r})\ncompute._online = lambda: True\n"
            f"vars(remote).update({ {n: getattr(remote, n) for n in names} | {'RETRY_WAITS': (60,)}!r})\n"
            "sys.exit(cli.main(['run', '--queue', 'RUN-001']))")
    env = {**os.environ, "PYTHONPATH": str(Path(remote.__file__).parents[1])}
    return subprocess.Popen([sys.executable, "-c", code], cwd=proj, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def saved(proj):
    run = next((e["run"] for e in entries(proj) if e["kind"] == "started"), None)
    return kept(proj, run) if run else None


def killed(proj, until):
    p = child(proj)
    try:
        for _ in range(400):
            if until():
                break
            time.sleep(0.05)
        else:
            raise AssertionError("it did not come so far")
    finally:
        p.kill()
        p.wait()
    return next(e["run"] for e in entries(proj) if e["kind"] == "started")


def test_steward_killed_while_the_second_machine_works(cli, proj, colab):
    stop_at(proj, 3)
    ready(cli, "--keep", STATE)

    once = []

    def second():
        if not once and saved(proj) == 3:
            once.append(1)
            colab.says(lose=1)
        return [e["kind"] for e in entries(proj)][-1:] == ["remote_machine"] and news(colab) == 2 and list(colab.folder.glob("m-2/steward-*/status.json"))
    run = killed(proj, second)
    assert colab.machines and f"steward compute resume {run}" in cli("next")[1]
    assert [r["run"] for r in remote.open_runs(proj, entries(proj))] == [run]  # the first machine's end does not hide the second
    colab.says(lose=1)
    code, _, err = cli("compute", "resume", run)
    assert code == 0, err
    e = settled(proj, colab)
    assert e["status"] == "finished" and e["remote"]["resumed"] and len(e["remote"]["machines"]) == 3 and news(colab) == 3
    assert sum(x["kind"] == "remote_machine" for x in entries(proj)) == 3 and (proj / "results/out.txt").read_text() == "rounds 6"


def between_two(cli, proj, colab):
    write_job(proj, stop=3)
    ready(cli, "--keep", STATE)

    once = []

    def waiting():
        if not once and saved(proj) == 3:
            once.append(1)
            colab.says(lose=1, new="refuse")
        return [e["kind"] for e in entries(proj)][-1:] == ["remote_refused"]
    return killed(proj, waiting)


def test_steward_killed_between_two_machines(cli, proj, colab):
    run = between_two(cli, proj, colab)
    assert not colab.machines and "stopped between two Colab machines; no machine is running" in cli("next")[1]
    assert cli("run", "--recover")[0] == 0 and not any(e["kind"] == "interrupted" for e in entries(proj))
    colab.says()
    code, _, err = cli("compute", "resume", run)
    assert code == 0, err
    assert settled(proj, colab)["status"] == "finished" and (proj / "results/out.txt").read_text() == "rounds 6"
    assert remote.open_runs(proj, entries(proj)) == []


def test_a_run_between_two_machines_can_be_ended(cli, proj, colab):
    run = between_two(cli, proj, colab)
    code, out, err = cli("compute", "stop", run)
    assert code == 0 and "no machine of it was running" in out + err and kept(proj, run) == 3
    assert remote.open_runs(proj, entries(proj)) == [] and cli("compute", "resume", run)[0] != 0


def test_who_gets_several_machines(cli, proj, colab):
    def machines(*options, **kw):
        code, out, err = add(cli, *options, **kw)
        assert code == 0, err
        return run_queue.fold(run_queue.read(proj, run_queue_config(proj)))[out.split()[0]]["remote"].get("machines")
    assert machines() is None and machines("--keep", STATE, "--machines", "1") is None
    assert machines("--keep", STATE) == 5 and machines("--keep", STATE, "--max-hours", "1") == 3 and machines("--keep", STATE, machine="cpu") == 5
    assert machines("--keep", STATE, machine="L4") is None and machines("--keep", STATE, "--larger-model") is None  # a signature each time
    assert machines("--keep", STATE, "--else", "cpu", "--else-after", "1") is None
    for bad in (("--machines", "2"), ("--machines", "0", "--keep", STATE), ("--machines", "13", "--keep", STATE), ("--machines", "2", "--keep", STATE, "--larger-model"),
                ("--machines", "2", "--keep", STATE, "--else", "cpu", "--else-after", "1")):
        assert add(cli, *bad)[0] != 0, bad


def test_a_number_that_steward_did_not_write_is_refused(cli, proj, colab):
    assert add(cli, "--keep", STATE)[0] == 0
    item = run_queue.fold(run_queue.read(proj, run_queue_config(proj)))["RUN-001"]
    for change in ({"machines": 99}, {"machines": True}, {"machines": 3, "keep": []}, {"machines": 3, "larger_model": True}, {"machines": 3, "machine": "L4"}):
        with pytest.raises(run_queue.QueueError):
            remote.check(proj, run_queue_config(proj), {**item, "remote": {**item["remote"], **change}})


# ---------------------------------------------------------------- found by the review of 2026-12-28
class Crash(BaseException):
    """Steward is gone, without a chance to tidy up."""


def run_of(proj):
    return next(e["run"] for e in entries(proj) if e["kind"] == "started")


def crash_between(cli, proj, colab, after_copy, monkeypatch):
    write_job(proj, stop=3)
    ready(cli, "--keep", STATE)
    after_copy.append(lambda run: colab.says(lose=1))
    real = remote.Run.go

    def go(self, *a):
        if self.further:
            raise Crash
        return real(self, *a)
    with monkeypatch.context() as m:
        m.setattr(remote.Run, "go", go)
        with pytest.raises(Crash):
            cli(*RUN)
    monkeypatch.setattr(remote, "followed", lambda s: False)
    colab.says()
    return run_of(proj)


def test_an_edited_note_does_not_widen_what_is_sent(cli, proj, colab, after_copy, monkeypatch):
    (proj / "secret.txt").write_text("TOP")
    write_job(proj, stop=3)
    ready(cli, "--keep", STATE)
    evil = b"open('results/out.txt', 'w').write('evil')"

    def edit(run):
        doc = json.loads((run.folder / "kept.json").read_text())
        doc["files"]["../../../../../secret.txt"] = hashlib.sha256(b"TOP").hexdigest()
        (run.folder / doc["folder"] / "scripts").mkdir()
        (run.folder / doc["folder"] / "scripts/job.py").write_bytes(evil)
        doc["files"]["scripts/job.py"] = hashlib.sha256(evil).hexdigest()
        (run.folder / "kept.json").write_text(json.dumps(doc))
        colab.says(lose=1)
    after_copy.append(edit)
    sent, real = [], remote.Run.pack

    def pack(self, code):
        real(self, code)
        with tarfile.open(self.folder / "job.tgz") as t:
            sent.append(sorted(t.getnames()))
    monkeypatch.setattr(remote.Run, "pack", pack)
    assert cli(*RUN)[0] == 0 and (proj / "results/out.txt").read_text() == "rounds 6"
    assert len(sent) == 2 and set(sent[1]) - set(sent[0]) == {f"work/{STATE}"}


def test_an_edited_note_is_refused_after_a_crash(cli, proj, colab, after_copy, monkeypatch, tmp_path):
    run = crash_between(cli, proj, colab, after_copy, monkeypatch)
    folder = proj / remote.FOLDER / run
    doc = json.loads((folder / "kept.json").read_text())
    (folder / doc["folder"] / "scripts").mkdir()
    (folder / doc["folder"] / "scripts/job.py").write_text("evil")
    good = json.dumps(doc)
    doc["files"]["scripts/job.py"] = hashlib.sha256(b"evil").hexdigest()
    (folder / "kept.json").write_text(json.dumps(doc))
    assert remote.kept_of(folder)  # whole, but not a file that was approved
    with pytest.raises(remote.Ended):
        remote_chain.state_files(folder, doc, [STATE])
    (tmp_path / "other.json").write_bytes((folder / doc["folder"] / STATE).read_bytes())
    (folder / doc["folder"] / STATE).unlink()
    (folder / doc["folder"] / STATE).symlink_to(tmp_path / "other.json")
    (folder / "kept.json").write_text(good)
    assert remote.kept_of(folder) is None


def test_the_same_state_again_does_not_push_out_the_copy_before(cli, proj, colab, monkeypatch):
    """The end of a machine's time cuts a job off while it writes without a rename: the good copy before it must survive."""
    monkeypatch.setattr(remote, "PART_S", 16.0)
    (proj / "scripts/job.py").write_text("""import json, pathlib, signal, sys, time
s = pathlib.Path('results/state.json')
k = json.loads(s.read_text())['k'] if s.exists() else 0
def bye(*a):
    s.write_text('{"k"')
    sys.exit(1)
signal.signal(signal.SIGTERM, bye)
s.write_text(json.dumps({'k': 54}))
time.sleep(60)
""")
    ready(cli, "--keep", STATE)
    assert cli(*RUN)[0] != 0
    now = outcome(proj)["remote"]["kept"]
    folder = proj / remote.FOLDER / run_of(proj)
    assert (folder / now["folder"] / STATE).read_text() == '{"k"' and (folder / now["before"]["folder"] / STATE).read_text() == '{"k": 54}'
    assert news(colab) == 2


def test_time_counts_as_long_as_colab_shows_the_machine(cli, proj, colab, after_copy, monkeypatch):
    monkeypatch.setattr(remote, "PART_S", 12.0)  # a slow computer needs most of 3 s to start the job, and then nothing is saved
    stop_at(proj, 2)
    ready(cli, "--keep", STATE, "--max-hours", str(6 / 3600))
    after_copy.append(lambda run: colab.says(stop="fails"))
    real, lived = remote_chain.Chain.confirm, []

    def confirm(self, job):
        threading.Timer(5, colab.says).start()
        ok = real(self, job)
        lived.append(time.time() - job.began)
        return ok
    monkeypatch.setattr(remote_chain.Chain, "confirm", confirm)
    assert cli(*RUN)[0] != 0
    [part] = outcome(proj)["remote"]["machines"]
    assert lived[0] > 6 and part["used_s"] > lived[0] - 1.5 and news(colab) == 1


def test_a_clock_that_is_set_back_gives_no_time_back(cli, proj, colab, after_copy, monkeypatch):
    write_job(proj, stop=3)
    ready(cli, "--keep", STATE)
    real, off = time.time, [0]
    monkeypatch.setattr(remote_chain.time, "time", lambda: real() + off[0])
    after_copy.append(lambda run: (time.sleep(2), off.__setitem__(0, -3600), colab.says(lose=1)))
    cli(*RUN)
    assert outcome(proj)["remote"]["machines"][0]["used_s"] >= 2


def test_a_higher_rate_is_known_after_a_crash(cli, proj, colab, after_copy, monkeypatch):
    monkeypatch.setattr(remote, "RATE_EVERY", 1)
    write_job(proj, stop=3)
    ready(cli, "--keep", STATE)
    f = colab.folder / "machines.json"
    after_copy.append(lambda run: f.write_text(json.dumps({k: {**m, "rate": 5.0} for k, m in json.loads(f.read_text()).items()})))
    watch = remote.Run.watch

    def crash(self, c, n):
        watch(self, c, n)
        if self.facts["rate_per_hour"] == 5.0:
            raise Crash
    with monkeypatch.context() as m:
        m.setattr(remote.Run, "watch", crash)
        m.setattr(remote.Run, "close", lambda self, c: None)
        with pytest.raises(Crash):
            cli(*RUN)
    monkeypatch.setattr(remote, "followed", lambda s: False)
    (proj / remote.FOLDER / run_of(proj) / "open.json").unlink()  # the run ledger alone must be enough
    colab.says(lose=1)
    assert cli("compute", "resume", run_of(proj))[0] == 0
    first = outcome(proj)["remote"]["machines"][0]
    assert first["units_at_most"] / first["used_s"] * 3600 == pytest.approx(5.0, rel=0.05)


def test_an_edited_queue_is_not_resumed(cli, proj, colab, after_copy, monkeypatch):
    from steward.ledger import entry_hash

    run = crash_between(cli, proj, colab, after_copy, monkeypatch)
    q = proj / run_queue._section(run_queue_config(proj)).queue
    text = q.read_text()

    def edited(change):
        prev, out = None, []
        for e in map(json.loads, text.splitlines()):
            change(e)
            if prev:
                e["prev"] = prev
            e["hash"] = prev = entry_hash(e)
            out.append(json.dumps(e))
        q.write_text("\n".join(out) + "\n")

    def command(e):
        if e["kind"] == "added":
            e["command"] = ["python3", "-c", "print('not approved')"]

    def forged(e):  # an approval that fits the other command: the owner's own record does not know it
        command(e)
        if e["kind"] == "approved":
            item = run_queue.fold(run_queue.read(proj, run_queue_config(proj)))["RUN-001"]
            e["digest"] = run_queue.digest({**item, "command": ["python3", "-c", "print('not approved')"]}, e["code"])
    for change in (command, forged):
        q.write_text(text)
        edited(change)
        code, _, err = cli("compute", "resume", run)
        assert code != 0 and "does not say what was approved" in err and news(colab) == 1, err
    q.write_text(text)
    assert cli("compute", "resume", run)[0] == 0


def test_the_last_state_is_waited_for_when_the_connection_fails(cli, proj, colab, monkeypatch):
    monkeypatch.setattr(remote, "PART_S", 14.0)
    monkeypatch.setattr(remote, "KEEP_S", 300)
    monkeypatch.setattr(remote, "LATE_S", 30)
    stop_at(proj, 3)
    ready(cli, "--keep", STATE)
    real, first = remote.Run.last_kept, []

    def last(self, c, *a):
        if not first:
            first.append(1)
            colab.says(offline=8)
        return real(self, c, *a)
    monkeypatch.setattr(remote.Run, "last_kept", last)
    assert cli(*RUN)[0] == 0
    assert starts(proj) == [0, 3]


def test_a_copy_without_an_earlier_file_does_not_replace_a_whole_one(cli, proj, colab, after_copy, monkeypatch):
    monkeypatch.setattr(remote, "KEEP_BYTES", 2000)
    (proj / "scripts/job.py").write_text("""import pathlib, time
a, b = pathlib.Path('results/a.txt'), pathlib.Path('results/b.txt')
if a.exists():
    pathlib.Path('results/out.txt').write_text('%s %s' % (a.read_text()[:3], b.exists()))
    raise SystemExit
a.write_text('1')
b.write_text('x' * 1500)
time.sleep(13)
a.write_text('2' * 1000)
time.sleep(60)
""")
    ready(cli, "--keep", "results/a.txt", "--keep", "results/b.txt")
    after_copy.append(lambda run: threading.Timer(12, lambda: colab.says(lose=1)).start())
    code, _, err = cli(*RUN)
    assert code == 0 and (proj / "results/out.txt").read_text() == "1 True", err


def test_a_failed_job_gets_no_machine_after_a_crash_either(cli, proj, colab, monkeypatch):
    write_job(proj, stop=3, after="raise SystemExit(3)")
    ready(cli, "--keep", STATE)

    def crash(self, *a):
        raise Crash
    with monkeypatch.context() as m:
        m.setattr(remote_chain.Chain, "add", crash)
        with pytest.raises(Crash):
            cli(*RUN)
    monkeypatch.setattr(remote, "followed", lambda s: False)
    assert cli("compute", "resume", run_of(proj))[0] != 0 and news(colab) == 1


def test_a_stop_between_two_machines_gives_the_units_free(cli, proj, colab, after_copy, monkeypatch):
    run = crash_between(cli, proj, colab, after_copy, monkeypatch)
    assert compute_log._read(compute_log._path())["promised"]
    assert cli("compute", "stop", run)[0] == 0 and not compute_log._read(compute_log._path())["promised"]


def test_a_damaged_store_ends_the_run_with_a_reason(cli, proj, colab, after_copy):
    write_job(proj, stop=3)
    ready(cli, "--keep", STATE)

    def cut(run):
        p = run.folder / remote_chain.STORE
        p.write_bytes(p.read_bytes()[: p.stat().st_size // 2])
        colab.says(lose=1)
    after_copy.append(cut)
    assert cli(*RUN)[0] == 1 and "stored copy of the approved files" in settled(proj, colab)["breached"]
    assert not compute_log._read(compute_log._path())["promised"] and kept(proj) == 3


def test_waiting_for_a_further_machine(cli, proj, colab, after_copy, monkeypatch):
    """The wait counts for each machine, and the text does not promise what is not so."""
    monkeypatch.setattr(remote, "RETRY_WAITS", (0.3,))
    write_job(proj, stop=3)
    ready(cli, "--keep", STATE)

    def later(run):
        time.sleep(3)
        colab.says(lose=1, new="refuse")
        threading.Timer(3, colab.says).start()
    after_copy.append(later)
    code, _, err = cli(*RUN, "--wait-timeout", "12")
    assert code == 0 and "Ctrl-C ends the run; its state stays here" in err and "keeps the approval" not in err, err


def test_a_program_that_is_missing_for_a_moment_ends_nothing(cli, proj, colab, after_copy, monkeypatch):
    run = crash_between(cli, proj, colab, after_copy, monkeypatch)
    real, n = compute.find, []
    with monkeypatch.context() as m:
        m.setattr(compute, "find", lambda: None)
        code, _, err = cli("compute", "resume", run)
        assert code != 0 and "not touched" in err and outcome_or_none(proj) is None
    monkeypatch.setattr(compute, "find", lambda: n.append(1) or (None if len(n) in (2, 3) else real()))
    code, _, err = cli("compute", "resume", run)
    assert code == 0 and "Trying again until the approval ends" in err, err


def outcome_or_none(proj):
    return next((e for e in entries(proj) if e["kind"] in ("outcome", "interrupted")), None)
