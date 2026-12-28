"""1.7.0 part B (RELEASE_v1.7.0_SPEC §3): a recorded run on a rented machine, with a fake `colab` program whose machines really run the
job. Whatever happens, the machine is stopped, or its run is named until it is."""

import hashlib
import json
import os
import signal
import subprocess
import sys
import time

import psutil
import pytest

from steward import compute, remote, rtc, run_queue
from steward.ledger import verify
from steward.models import load_config
from test_authorize import expires, repo, sh  # noqa: F401
from test_v0240_sprint2 import signing

from pathlib import Path

JOB = "import pathlib, sys\nprint('hello from the job')\npathlib.Path('results').mkdir(exist_ok=True)\npathlib.Path('results/out.txt').write_text(pathlib.Path('data/in.txt').read_text().upper())\n"
CONFIG = '\n[run]\n\n[compute.colab]\nupload = ["scripts/**", "data/**", "requirements.txt"]\naccelerators = ["cpu", "T4", "L4"]\n'


class Fake:
    def __init__(self, folder):
        self.folder = folder

    def says(self, **kw):
        (self.folder / "says.json").write_text(json.dumps(kw))

    @property
    def machines(self):
        p = self.folder / "machines.json"
        return json.loads(p.read_text()) if p.is_file() else {}

    @property
    def calls(self):
        p = self.folder / "calls.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.is_file() else []


def install(tmp_path, monkeypatch):
    folder = tmp_path / "bin"
    folder.mkdir()
    text = (Path(__file__).parent / "fake_colab.py").read_text()
    (folder / "colab").write_text(f"#!{sys.executable}\n{text}")
    (folder / "colab").chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    for name, value in (("POLL_S", 0.05), ("GONE_S", 0.02), ("STOP_WAITS", (0, 0, 0)), ("RETRY_WAITS", (10**9,)), ("ASK_WAITS", (0, 0, 0)), ("LATE_S", 0.5)):
        monkeypatch.setattr(remote, name, value)
    monkeypatch.setattr(compute, "_online", lambda: True)
    return Fake(folder)


@pytest.fixture
def colab(tmp_path, monkeypatch):
    fake = install(tmp_path, monkeypatch)
    yield fake
    for p in psutil.process_iter():  # no driver outlives its test
        try:
            if any(str(a).endswith("driver.py") for a in p.cmdline()) and str(tmp_path.resolve()) in p.cwd():
                p.kill()
        except (psutil.Error, SystemError):  # macOS: a process that is just ending
            pass


def fill(root):
    text = (root / "steward.toml").read_text()
    (root / "steward.toml").write_text(text + (CONFIG.replace("\n[run]\n", "") if "[run]" in text else CONFIG))
    (root / "scripts").mkdir()
    (root / "data").mkdir(exist_ok=True)
    (root / "scripts/job.py").write_text(JOB)
    (root / "data/in.txt").write_text("abc")


@pytest.fixture
def proj(cli, tmp_path, monkeypatch, colab):
    root = tmp_path / "proj"
    root.mkdir()
    assert cli("init", "--repo", root)[0] == 0
    fill(root)
    monkeypatch.chdir(root)
    monkeypatch.setattr(rtc, "is_human", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    return root


def add(cli, *options, machine="T4", cmd=("python3", "scripts/job.py"), output="results/out.txt"):
    return cli("runs", "add", "--title", "job", "--estimate-min", "5", "--on", "colab", "--machine", machine, "--upload", "data/*.txt", "--output", output,
               *options, "--", *cmd)


def ready(cli, *options, **kw):
    code, out, err = add(cli, *options, **kw)
    assert code == 0, err
    code, out, err = cli("runs", "approve", out.split()[0])
    assert code == 0, err
    return out


def entries(root):
    return verify(root / "development/runs.jsonl").entries


def outcome(root):
    return next(e for e in reversed(entries(root)) if e["kind"] == "outcome")


def settled(root, fake):
    """In every case: the machine is gone and confirmed, or the run is named as open."""
    e = outcome(root)
    if fake.machines:
        assert e["remote"]["stop_confirmed"] is False and [r["run"] for r in remote.open_runs(root, entries(root))] == [e["run"]]
    else:
        assert e["remote"]["stop_confirmed"] in (True, None) and remote.open_runs(root, entries(root)) == []
    return e


def test_a_run_goes_out_comes_back_checked_and_the_machine_is_gone(cli, proj, colab):
    shown = ready(cli)
    assert "a Colab T4, at most 6 h and 8 units" in shown and "2 file(s) leave this computer" in shown and "brings back results/out.txt" in shown
    code, out, err = cli("run", "--queue", "RUN-001")
    assert code == 0, err
    assert (proj / "results/out.txt").read_text() == "ABC"
    e = settled(proj, colab)
    r = e["remote"]
    assert e["status"] == "finished" and r["stop_confirmed"] is True and r["stage"] == "done" and r["machine"]["hardware"] == "T4"
    assert r["units"] == 0 and r["rate_per_hour"] == 1.32 and r["receipt"]["machine"]["python"] and e["outputs"]["results/out.txt"] == hashlib.sha256(b"ABC").hexdigest()
    started = next(x for x in entries(proj) if x["kind"] == "started")
    assert set(started["inputs"]) == {"data/in.txt", "scripts/job.py"} and started["remote"]["max_units"] == 8 and started["limits"] == {}
    assert "hello from the job" in (proj / e["log"]).read_text()
    assert not list((proj / ".steward/compute").rglob("sessions*.json"))  # the machine's key does not stay
    assert cli("run", "--queue", "RUN-001")[0] == 77  # one approval, one start
    assert cli("runs", "done", "RUN-001")[0] == 0


@pytest.mark.parametrize("job, status, exit_code", [("import sys; print('x'); sys.exit(3)", "failed", 3), (JOB + "sys.exit(1)", "failed", 1)])
def test_a_failing_job_is_failed_and_its_output_stays_out_of_the_project(cli, proj, colab, job, status, exit_code):
    (proj / "scripts/job.py").write_text(job)
    ready(cli)
    assert cli("run", "--queue", "RUN-001")[0] == exit_code
    e = settled(proj, colab)
    assert (e["status"], e["exit_code"]) == (status, exit_code) and not (proj / "results/out.txt").exists() and not colab.machines
    assert bool(list((proj / ".steward/compute").glob("*/partial/results/out.txt"))) is (job != "import sys; print('x'); sys.exit(3)")


def test_a_set_up_that_fails_is_its_own_outcome(cli, proj, colab):
    (proj / "requirements.txt").write_text("./no-such-package\n")
    ready(cli, "--requirements", "requirements.txt")
    assert cli("run", "--queue", "RUN-001")[0] == 1
    e = settled(proj, colab)
    assert e["status"] == "failed" and e["remote"]["stage"] == "setup" and e["breached"].startswith("setup:") and not colab.machines


@pytest.mark.parametrize("expect, good", [("sha256:" + hashlib.sha256(b"abc").hexdigest(), True), ("size:3", True), ("sha256:" + "0" * 64, False), ("size:4", False)])
def test_a_fetched_input_must_be_the_expected_file(cli, proj, colab, expect, good):
    (colab.folder / "web").mkdir()
    (colab.folder / "web/big.txt").write_text("abc")
    (proj / "scripts/job.py").write_text(JOB.replace("data/in.txt", "data/big.txt"))
    ready(cli, "--fetch", "data/big.txt", "https://example.org/big.txt", expect)
    assert (cli("run", "--queue", "RUN-001")[0] == 0) is good
    e = settled(proj, colab)
    assert e["remote"]["stage"] == ("done" if good else "input") and not colab.machines


def test_the_approved_units_end_the_job(cli, proj, colab):
    (proj / "scripts/job.py").write_text("import time\nprint('start')\ntime.sleep(60)")
    colab.says(rate=1000)
    ready(cli, "--max-units", "1.2")  # about four seconds at this rate
    t = time.time()
    assert cli("run", "--queue", "RUN-001")[0] == 124 and time.time() - t < 30
    e = settled(proj, colab)
    assert e["status"] == "killed" and "time was over" in e["breached"] and not colab.machines


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
@pytest.mark.parametrize("step", ["usage", "new", "upload", "exec", "download"])
def test_a_signal_at_any_step_stops_the_machine(cli, proj, colab, monkeypatch, step, sig):
    (proj / "scripts/job.py").write_text("import time\ntime.sleep(60)")
    ready(cli)
    real, sent = compute._ask, []

    def ask(program, *args, **kw):
        if step in args and not sent:
            sent.append(1)
            os.kill(os.getpid(), sig)
        return real(program, *args, **kw)
    monkeypatch.setattr(compute, "_ask", ask)
    assert cli("run", "--queue", "RUN-001")[0] == 128 + sig
    e = settled(proj, colab)
    assert e["status"] == "interrupted" and not colab.machines


def test_a_lost_connection_changes_nothing(cli, proj, colab, monkeypatch):
    (proj / "scripts/job.py").write_text("import time\ntime.sleep(1.5)\n" + JOB)
    ready(cli)
    real, cut = compute._ask, []

    def ask(program, *args, **kw):
        if "download" in args and not cut:
            cut.append(1)
            colab.says(offline=6)
        return real(program, *args, **kw)
    monkeypatch.setattr(compute, "_ask", ask)
    assert cli("run", "--queue", "RUN-001")[0] == 0 and cut
    assert settled(proj, colab)["status"] == "finished"
    assert sum(c[0] == "new" for c in colab.calls) == 1


def test_a_machine_that_google_takes_back_is_lost_and_never_a_result(cli, proj, colab, monkeypatch):
    (proj / "scripts/job.py").write_text(JOB + "import time\ntime.sleep(60)")
    ready(cli)
    real = compute._ask

    def ask(program, *args, **kw):
        if "download" in args:
            colab.says(lose=True)
        return real(program, *args, **kw)
    monkeypatch.setattr(compute, "_ask", ask)
    assert cli("run", "--queue", "RUN-001")[0] == 1
    e = settled(proj, colab)
    assert e["status"] == "lost" and not (proj / "results/out.txt").exists()
    assert cli("runs", "done", "RUN-001")[0] != 0


@pytest.mark.parametrize("says, stage", [({"upload": "fails"}, "upload"), ({"upload": "changed"}, "upload"), ({"results": "changed"}, "collect")])
def test_files_that_do_not_arrive_as_sent_are_refused(cli, proj, colab, says, stage):
    ready(cli)
    colab.says(**says)
    assert cli("run", "--queue", "RUN-001")[0] == 1
    e = settled(proj, colab)
    assert e["status"] == "failed" and e["remote"]["stage"] == stage and not (proj / "results/out.txt").exists() and not colab.machines


@pytest.mark.parametrize("how, words", [("refuse", "Wait a little"), ("terms", "accept Colab's terms")])
def test_a_refused_request_rents_nothing_and_names_the_step(cli, proj, colab, monkeypatch, how, words):
    monkeypatch.setattr(remote, "SETTLE_S", 1)
    ready(cli)
    colab.says(new=how)
    code, _, err = cli("run", "--queue", "RUN-001")
    e = settled(proj, colab)
    assert code == 1 and words in e["breached"] and e["remote"]["stop_confirmed"] is None and e["remote"]["machine"] is None


def test_an_unclear_request_is_reported_and_no_machine_of_unknown_origin_is_stopped(cli, proj, colab, monkeypatch):
    ready(cli)
    colab.says(new="unclear")
    code, _, err = cli("run", "--queue", "RUN-001")
    e = settled(proj, colab)
    assert code == 1 and "MAY STILL BE RUNNING" in err and "m-1" in e["breached"] and colab.machines and not any(c[0] == "stop" for c in colab.calls)
    code, _, err = cli("compute", "stop", e["run"])
    assert code != 0 and "cannot match" in err and colab.machines
    colab.says(lose=True)  # the person stopped it in Colab
    code, _, err = cli("compute", "stop", e["run"])
    assert code != 0 and "can still succeed" in err
    monkeypatch.setattr(remote, "SETTLE_S", 0)
    assert cli("compute", "stop", e["run"])[0] == 0 and remote.open_runs(proj, entries(proj)) == []


def test_a_machine_given_without_an_answer_is_found_by_its_name(cli, proj, colab):
    ready(cli)
    colab.says(new="nothing-said")
    assert cli("run", "--queue", "RUN-001")[0] == 0
    assert settled(proj, colab)["status"] == "finished" and not colab.machines


def test_another_machine_than_the_approved_one_is_not_used(cli, proj, colab):
    ready(cli)
    colab.says(new="wrong")
    assert cli("run", "--queue", "RUN-001")[0] == 1
    e = settled(proj, colab)
    assert "not the one that was approved" in e["breached"] and not colab.machines and not any(c[0] == "upload" for c in colab.calls)


def test_a_stop_that_is_not_confirmed_is_repeated_everywhere_until_it_is(cli, proj, colab):
    ready(cli)
    colab.says(stop="fails")
    code, _, err = cli("run", "--queue", "RUN-001")
    e = settled(proj, colab)
    assert code == 0 and "MAY STILL BE RUNNING" in err and e["status"] == "finished" and colab.machines
    told = f"steward compute stop {e['run']}"
    for command in (["next"], ["runs", "tonight"], ["compute", "status"]):
        assert told in cli(*command)[1], command
    assert "not started by this project" not in cli("compute", "status")[1]
    assert json.loads(cli("compute", "status", "--format", "json")[1])["machines"][0]["name"].startswith("steward-")
    assert any(x["kind"] == "machine" for x in json.loads(cli("next", "--format", "json")[1])["waiting_on_human"])
    assert cli("compute", "stop", e["run"])[0] == 3
    colab.says()
    assert cli("compute", "stop", e["run"])[0] == 0 and not colab.machines
    for command in (["next"], ["runs", "tonight"], ["compute", "status"]):
        assert told not in cli(*command)[1]


def test_only_the_machine_of_this_run_is_ever_stopped(cli, proj, colab):
    (colab.folder / "machines.json").write_text(json.dumps({"other-1": {"hardware": "CPU", "shape": "Standard", "folder": str(colab.folder / "o"), "rate": 0.08}}))
    ready(cli)
    assert cli("run", "--queue", "RUN-001")[0] == 0
    e = outcome(proj)
    assert list(colab.machines) == ["other-1"] and e["remote"]["stop_confirmed"] is True and e["remote"]["units"] is None  # others used the account too
    assert not any("--all" in c for c in colab.calls)


def child(proj, **kw):
    """`steward run` in a process of its own. The person's own folder does not follow the environment, so it is replaced inside that process too."""
    from steward import authorize

    code = ("import pathlib, sys\nfrom steward import authorize, cli\n"
            f"authorize.owner_config_dir = lambda: pathlib.Path({str(authorize.owner_config_dir())!r})\n"
            "sys.exit(cli.main(['run', '--queue', 'RUN-001']))")
    env = {**os.environ, "PYTHONPATH": str(Path(remote.__file__).parents[1])}
    return subprocess.Popen([sys.executable, "-c", code], cwd=proj, env=env, **{"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, **kw})


def killed_run(proj, colab, job):
    """`steward run` in a process of its own, killed once the job is there."""
    p = child(proj)
    for _ in range(300):
        if list(colab.folder.glob("m-*/steward-*/status.json")):
            break
        time.sleep(0.1)
    p.kill()
    p.wait()
    return next(e["run"] for e in entries(proj) if e["kind"] == "started")


def test_a_run_whose_steward_ended_is_taken_up_again(cli, proj, colab):
    (proj / "scripts/job.py").write_text("import time\ntime.sleep(2)\n" + JOB)
    ready(cli)
    run = killed_run(proj, colab, JOB)
    assert colab.machines and f"steward compute resume {run}" in cli("next")[1]
    assert cli("run", "--recover")[0] == 0 and not any(e["kind"] == "interrupted" for e in entries(proj))  # Colab is asked first
    code, _, err = cli("compute", "resume", run)
    assert code == 0, err
    e = settled(proj, colab)
    assert e["status"] == "finished" and e["remote"]["resumed"] and (proj / "results/out.txt").read_text() == "ABC" and not colab.machines
    assert cli("compute", "resume", run)[0] != 0


def test_a_run_whose_steward_ended_can_be_stopped(cli, proj, colab):
    (proj / "scripts/job.py").write_text("import time\ntime.sleep(60)")
    ready(cli)
    run = killed_run(proj, colab, None)
    assert cli("compute", "stop", run)[0] == 0 and not colab.machines
    assert any(e["kind"] == "interrupted" and e["run"] == run for e in entries(proj)) and remote.open_runs(proj, entries(proj)) == []


# ---------------------------------------------------------------- what may be sent, and by whose approval
@pytest.mark.parametrize("change, words", [
    (lambda p: (p / "data/in.txt").write_text("-----BEGIN OPENSSH PRIVATE KEY-----"), "key or token"),
    (lambda p: (p / "data/in.txt").write_text("see /" + "Users/someone/file"), "local path"),
    (lambda p: ((p / "data/in.txt").unlink(), (p / "data/in.txt").symlink_to(p / "steward.toml")), "link"),
    (lambda p: (p / "steward.toml").write_text((p / "steward.toml").read_text().replace('"data/**", ', "")), "may not leave"),
    (lambda p: (p / "steward.toml").write_text((p / "steward.toml").read_text().replace('"T4", ', "")), "not in [compute.colab] accelerators"),
    (lambda p: (p / "steward.toml").write_text((p / "steward.toml").read_text().split("[compute.colab]")[0]), "Colab is off"),
])
def test_what_may_not_leave_is_refused_when_added_and_when_started(cli, proj, colab, change, words):
    ready(cli)
    change(proj)
    code, _, err = add(cli)
    assert code != 0 and words in err
    assert cli("run", "--queue", "RUN-001")[0] == 77 and not any(c[0] == "new" for c in colab.calls)


@pytest.mark.parametrize("options, words", [
    (["--fetch", "data/x", "http://example.org/x", "size:1"], "https"), (["--fetch", "data/x", "https://me:pw@example.org/x", "size:1"], "https"),
    (["--fetch", "data/x", "https://example.org/x", "md5:1"], "sha256"), (["--apt", "x;rm"], "package"), (["--output", "../x"], "inside the repository"),
    (["--output", ".GIT/config"], "inside the repository"), (["--output", "vendor/.git/config"], "inside the repository"),
    (["--output", "Steward.toml"], "own"), (["--output", "development/run-queue.jsonl"], "own"), (["--output", ".github/x"], "hidden"),
    (["--fetch", "scripts/./job.py", "https://example.org/x", "size:1"], "would replace"), (["--fetch", "results/out.txt", "https://example.org/x", "size:1"], "would replace"),
    (["--output", "hf_" + "a" * 34], "key or token"), (["--fetch", "Users/x/../../home/user/x", "https://example.org/x", "size:1"], "inside the repository"), (["--max-hours", "7"], "max_hours"), (["--max-units", "0"], "positive"),
    (["--upload", "../**"], "inside the repository"), (["--upload", "data/none*"], "matches no file"), (["--slot", "heavy"], "slot"),
])
def test_an_entry_that_cannot_be_right_is_refused(cli, proj, options, words):
    code, _, err = add(cli, *options)
    assert code != 0 and words in err


def test_colab_options_need_on_colab_and_the_person_names_the_machine(cli, proj):
    assert "--on colab" in cli("runs", "add", "--title", "x", "--machine", "T4", "--", "x")[2]
    assert "does not choose" in cli("runs", "add", "--title", "x", "--on", "colab", "--output", "o", "--", "x")[2]


def test_a_file_that_changes_or_appears_after_the_approval_needs_a_new_one(cli, proj, colab):
    ready(cli)
    (proj / "data/new.txt").write_text("new")
    assert cli("run", "--queue", "RUN-001")[0] == 77
    assert not any(c[0] == "new" for c in colab.calls)


def test_limits_of_this_computer_are_not_taken_for_a_colab_run(cli, proj, colab):
    ready(cli)
    assert cli("run", "--queue", "RUN-001", "--wall", "5")[0] == 64 and cli("run", "--queue", "RUN-001", "--output", "x")[0] == 64
    assert cli("run", "--queue", "RUN-001")[0] == 0


def test_more_units_than_usual_are_said_and_an_ordinary_entry_keeps_its_digest(cli, proj):
    assert "MORE UNITS THAN USUAL: 20" in ready(cli, "--max-units", "20")
    item = {k: None for k in run_queue.FIXED} | {"command": ["x"]}
    assert run_queue.digest(item, {}) == run_queue.digest({**item, "remote": None}, {})
    assert run_queue.digest({**item, "remote": {"max_units": 1}}, {}) != run_queue.digest({**item, "remote": {"max_units": 2}}, {})


@pytest.mark.parametrize("machine, options", [("L4", []), ("T4", ["--larger-model"]), ("cpu", ["--larger-model"])])
def test_a_larger_machine_or_model_is_not_approved_without_a_signature(cli, proj, colab, machine, options):
    code, out, err = add(cli, *options, machine=machine)
    assert code == 0, err
    code, _, err = cli("runs", "approve", "RUN-001")
    assert code == 77 and "needs a signature each time" in err and "units" in err
    assert cli("run", "--queue", "RUN-001")[0] == 77


@signing
def test_a_signature_lets_the_larger_machine_start_once(cli, repo, tmp_path, monkeypatch, colab):  # noqa: F811
    fill(repo)
    monkeypatch.chdir(repo)
    monkeypatch.setattr(rtc, "is_human", lambda: True)
    code, _, err = add(cli, machine="L4")
    assert code == 0, err
    asked = cli("runs", "approve", "RUN-001")[2]
    out = cli("authorize", "sign", asked.split("authorize sign ")[1].split()[0])[1]
    tag = out.split("--authorization ")[1].strip()
    code, _, err = cli("runs", "approve", "RUN-001", "--authorization", tag)
    assert code == 0, err
    assert cli("run", "--queue", "RUN-001")[0] == 0 and not colab.machines
    assert cli("run", "--queue", "RUN-001")[0] == 77


def test_a_colab_run_has_its_own_lane_tonight(cli, proj):
    ready(cli)
    assert cli("runs", "add", "--title", "local", "--estimate-min", "9", "--mem", "100", "--", "x")[0] == 0
    doc = json.loads(cli("runs", "tonight", "--format", "json")[1])
    assert doc["together"] == [["RUN-001", "RUN-002"]] and doc["runs"][0]["remote"]["machine"] == "T4" and "remote" not in doc["runs"][1]


# ---------------------------------------------------------------- after the security review of 2026-12-27
@pytest.mark.parametrize("how", ["late", "late503"])
def test_a_machine_granted_after_an_error_is_not_forgotten(cli, proj, colab, how):
    ready(cli)
    colab.says(new=how)
    assert cli("run", "--queue", "RUN-001")[0] == 1
    run = outcome(proj)["run"]
    assert outcome(proj)["remote"]["stop_confirmed"] is False and f"compute stop {run}" in cli("next")[1]
    assert "m-late" in outcome(proj)["breached"]
    assert colab.machines and "cannot match" in cli("compute", "stop", run)[2] and f"compute stop {run}" in cli("next")[1]


def test_a_steward_killed_while_it_asks_never_settles_early(cli, proj, colab):
    ready(cli)
    colab.says(slow=3)
    p = child(proj)
    while not any(c[0] == "new" for c in colab.calls):
        time.sleep(0.05)
    p.kill()
    p.wait()
    run = next(e["run"] for e in entries(proj) if e["kind"] == "started")
    code, out, err = cli("compute", "stop", run)
    assert code != 0 and "can still succeed" in err
    while not colab.machines:
        time.sleep(0.1)
    time.sleep(0.3)
    assert f"compute stop {run}" in cli("next")[1]
    assert cli("compute", "stop", run)[0] == 0 and not colab.machines


def test_a_damaged_run_ledger_does_not_hide_an_open_machine(cli, proj, colab):
    ready(cli)
    colab.says(stop="fails")
    cli("run", "--queue", "RUN-001")
    run = outcome(proj)["run"]
    p = proj / "development/runs.jsonl"
    p.write_text(p.read_text().replace('"finished"', '"finishex"'))
    for command in (["next"], ["runs", "tonight"], ["compute", "status"]):
        assert f"compute stop {run}" in cli(*command)[1], command
    colab.says()
    assert cli("compute", "stop", run)[0] == 0 and not colab.machines and f"compute stop {run}" not in cli("next")[1]


@pytest.mark.parametrize("text, words", [
    ('schema = "x"\nnonsense = [', "cannot be read"), ('[datasets.d]\nrole = "sealed"\npaths = ["data/**"]\nextra = 1\n', "cannot be read"),
])
def test_nothing_is_uploaded_when_the_sealed_data_file_cannot_be_read(cli, proj, text, words):
    with (proj / "steward.toml").open("a") as f:
        f.write('\n[integrity]\ndatasets = "development/datasets.toml"\n')
    (proj / "development/datasets.toml").write_text(text)
    code, _, err = add(cli)
    assert code != 0 and words in err


def test_another_account_is_not_taken_for_an_absent_machine(cli, proj, colab):
    ready(cli)
    colab.says(stop="fails")
    cli("run", "--queue", "RUN-001")
    run, kept = outcome(proj)["run"], (colab.folder / "machines.json").read_text()
    (colab.folder / "machines.json").write_text("{}")  # what another account sees
    colab.says(email="other@example.org")
    assert cli("compute", "stop", run)[0] == 3
    (colab.folder / "machines.json").write_text(kept)
    colab.says()
    assert cli("compute", "stop", run)[0] == 0 and not colab.machines
    assert "example.org" not in (proj / "development/runs.jsonl").read_text()


def test_a_rate_that_looks_too_low_does_not_stretch_the_time(cli, proj, colab):
    ready(cli, "--max-units", "1")
    colab.says(rate=0.05)
    assert cli("run", "--queue", "RUN-001")[0] == 0
    e = next(x for x in entries(proj) if x["kind"] == "remote_machine")
    s = next(x for x in entries(proj) if x["kind"] == "started")
    assert e["rate_per_hour"] == 1.32 and e["ends"] - remote._epoch(s["time"]) < 3600


def test_the_release_is_a_process_of_its_own_and_comes_in_time(tmp_path):
    (tmp_path / "google").mkdir()
    (tmp_path / "google/colab.py").write_text("class runtime:\n    @staticmethod\n    def unassign():\n        open('tried', 'a').write('x')\n        if len(open('tried').read()) < 3:\n            raise OSError('busy')\n        os._exit(0)\nimport os\n")
    driver = tmp_path / "driver.py"
    driver.write_text((Path(remote.__file__).parent / "remote_driver.py").read_text())
    t = time.time()
    subprocess.run([sys.executable, str(driver), "release", "1", "1"], cwd=tmp_path, env={**os.environ, "PYTHONPATH": str(tmp_path), "STEWARD_RELEASE_PAUSE": "0.1"}, check=True, timeout=20)
    assert (tmp_path / "tried").read_text() == "xxx" and 1 <= time.time() - t < 5


@pytest.mark.parametrize("job, limit", [("import pathlib\npathlib.Path('results/out.txt').write_bytes(bytes(3_000_000))", 1_000_000)])
def test_results_that_unpack_to_too_much_are_not_brought_back(cli, proj, colab, monkeypatch, job, limit):
    (proj / "scripts/job.py").write_text(job)
    monkeypatch.setattr(remote, "MAX_UNPACKED", limit)
    ready(cli)
    assert cli("run", "--queue", "RUN-001")[0] == 1
    e = settled(proj, colab)
    assert e["status"] == "failed" and "unpacked" in e["breached"] and not (proj / "results/out.txt").exists()


def test_a_missing_output_is_not_a_finished_run_and_an_old_file_is_not_its_result(cli, proj, colab):
    (proj / "results").mkdir()
    (proj / "results/out.txt").write_text("old")
    (proj / "scripts/job.py").write_text("print('nothing written')")
    ready(cli)
    assert cli("run", "--queue", "RUN-001", "--metrics", "other.json")[0] == 64
    assert cli("run", "--queue", "RUN-001", "--metrics", "results/out.txt")[0] == 1
    e = settled(proj, colab)
    assert e["status"] == "failed" and "without writing results/out.txt" in e["breached"] and e["outputs"] == {} and e["metrics_text"] is None
    assert (proj / "results/out.txt").read_text() == "old" and cli("runs", "done", "RUN-001")[0] != 0


def test_a_short_loss_of_the_connection_while_collecting_loses_nothing(cli, proj, colab, monkeypatch):
    ready(cli)
    real, cut = compute._ask, []

    def ask(program, *args, **kw):
        if any(str(a).endswith("results.tgz") for a in args) and len(cut) < 4:
            cut.append(1)
            return None, ""
        return real(program, *args, **kw)
    monkeypatch.setattr(compute, "_ask", ask)
    assert cli("run", "--queue", "RUN-001")[0] == 0 and len(cut) == 4 and settled(proj, colab)["status"] == "finished"


def test_a_resume_that_cannot_connect_records_nothing_and_can_be_tried_again(cli, proj, colab, monkeypatch):
    (proj / "scripts/job.py").write_text("import time\ntime.sleep(2)\n" + JOB)
    ready(cli)
    run = killed_run(proj, colab, None)
    with monkeypatch.context() as m:
        m.setattr(compute, "_ask", lambda *a, **k: (None, ""))
        assert "try again" in cli("compute", "resume", run)[2]
    assert not any(e["kind"] in ("outcome", "interrupted") for e in entries(proj))
    assert cli("compute", "resume", run)[0] == 0 and settled(proj, colab)["status"] == "finished"


def test_a_signature_counts_for_one_start_whatever_the_queue_says_later():
    item = {k: None for k in run_queue.FIXED} | {"id": "RUN-001", "command": ["x"], "remote": {"machine": "L4"}}
    now = "2030-01-01T00:00:00Z"
    approved = {"kind": "approved", "id": "RUN-001", "time": now, "authorization": "TAG", "code": {}, "digest": run_queue.digest(item, {}), "seq": 2}
    log = [{"kind": "added", "time": now, **item}, approved]
    at = run_queue._time(now)
    assert run_queue.fold(log, at)["RUN-001"]["state"] == "approved"
    log += [{"kind": "started", "id": "RUN-001", "run": "r"}, {**approved, "seq": 4}]
    assert run_queue.fold(log, at)["RUN-001"]["state"] == "started"


def test_text_in_another_encoding_is_searched_and_named(cli, proj):
    (proj / "data/in.txt").write_bytes("-----BEGIN PRIVATE KEY".encode("utf-16-le"))
    assert "key or token" in add(cli)[2]
    (proj / "data/in.txt").write_bytes("plain".encode("utf-16-le"))
    assert "could not read the text of data/in.txt" in ready(cli)


@pytest.mark.parametrize("name", ["KEY.PEM", ".ENV"])
def test_key_files_are_never_uploaded_in_any_case(cli, proj, name):
    (proj / "data" / name).write_text("x")
    assert "never uploaded" in add(cli, "--upload", "data/**")[2]


def test_what_the_machine_wrote_is_cleaned_before_it_is_shown_or_kept():
    doc = remote.clean({"why": "\x1b[2Jgone\ud800", "n": float("nan"), "deep": [[[[["x"]]]]], "long": "y" * 5000, "many": list(range(5000))})
    json.dumps(doc).encode()
    assert "\x1b" not in doc["why"] and doc["n"] is None and len(doc["long"]) == 300 and len(doc["many"]) == 400
    run = remote.Run(Path("."), {"remote": {"machine": "cpu"}}, "r", {}, print, Path("x"))
    assert [run.judge({"stage": "done", "exit": x})[1] for x in (0, 3, 256, -9, True, "0")] == [0, 3, 1, 137, None, None]


# ---------------------------------------------------------------- after the second reading of 2026-12-27
def with_integrity(root, text):
    with (root / "steward.toml").open("a") as f:
        f.write('\n[integrity]\ndatasets = "development/datasets.toml"\n')
    if text is not None:
        (root / "development/datasets.toml").write_text(text)


def test_a_seal_counts_when_the_file_that_names_its_data_is_gone(cli, proj):
    from steward.ledger import Ledger
    from steward.integrity import state

    with_integrity(proj, None)
    cfg = load_config(proj)
    assert add(cli)[0] == 0
    Ledger(proj / cfg.integrity.ledger, "integrity", cfg.steward.repo_id).append("seal", {"dataset": "held"})
    assert state(proj, cfg).roles["held"][0] == "sealed"
    assert "no longer says" in add(cli)[2]


def test_reserved_data_and_its_copies_stay_here_in_any_case(cli, proj):
    (proj / "data/RES").mkdir()
    (proj / "data/RES/x.csv").write_text("held back")
    (proj / "data/copy.csv").write_text("held back")
    with_integrity(proj, 'schema = "steward.datasets/0.1"\n[datasets.r]\nrole = "reserved"\nidentifier = "unknown"\npaths = ["data/res/**"]\n')
    for f in ("data/RES/x.csv", "data/copy.csv"):
        code, _, err = add(cli, "--upload", f)
        assert code != 0 and "reserved" in err, err
    assert add(cli)[0] == 0


def test_nothing_is_rented_when_the_account_is_not_known(cli, proj, colab):
    ready(cli)
    colab.says(email="none")
    assert cli("run", "--queue", "RUN-001")[0] == 1
    assert "which account" in outcome(proj)["breached"] and not any(c[0] == "new" for c in colab.calls)


def test_an_output_that_cannot_be_written_here_is_found_before_and_never_lost(cli, proj, colab, monkeypatch, tmp_path):
    (tmp_path / "else").mkdir()
    (proj / "results").symlink_to(tmp_path / "else")
    assert "cannot be written here" in add(cli)[2]
    (proj / "results").unlink()
    ready(cli)
    from steward import fsutil

    monkeypatch.setattr(fsutil, "safe_write", lambda *a, **k: (_ for _ in ()).throw(OSError("full")))
    assert cli("run", "--queue", "RUN-001")[0] == 1
    e = settled(proj, colab)
    assert "results.tgz" in e["breached"] and (proj / ".steward/compute" / e["run"] / "results.tgz").is_file() and not colab.machines


def test_a_receipt_without_results_is_judged_at_once(cli, proj, colab, monkeypatch):
    ready(cli)
    real = remote.Session.read

    def read(self, path):
        doc = real(self, path)
        if doc and path.endswith("receipt.json"):
            doc.pop("results_sha256", None)
            doc.update(stage="driver", why="no space left")
        return doc
    monkeypatch.setattr(remote.Session, "read", read)
    t = time.time()
    assert cli("run", "--queue", "RUN-001")[0] == 1 and time.time() - t < 20
    assert "no space left" in settled(proj, colab)["breached"] and not colab.machines


def test_a_receipt_that_cannot_be_read_does_not_keep_the_machine(cli, proj, colab, monkeypatch):
    ready(cli)
    real = remote.Session.read
    monkeypatch.setattr(remote.Session, "read", lambda self, path: None if path.endswith("receipt.json") else real(self, path))
    assert cli("run", "--queue", "RUN-001")[0] == 1
    assert "receipt cannot be read" in settled(proj, colab)["breached"] and not colab.machines


def test_too_many_outputs_are_refused_when_added(cli, proj):
    assert "at most 50" in add(cli, *[x for n in range(51) for x in ("--output", f"o{n}")])[2]


def test_stewards_own_files_are_refused_without_a_run_table(cli, proj):
    p = proj / "steward.toml"
    p.write_text(p.read_text().replace("\n[run]\n", "\n"))
    for o in ("development/run-queue.jsonl", "development/runs.jsonl", "development/authorizations.jsonl"):
        assert "own" in add(cli, "--output", o)[2], o


def test_a_higher_rate_shortens_the_time_on_the_machine_too(cli, proj, colab, monkeypatch):
    (proj / "scripts/job.py").write_text("import time\ntime.sleep(60)")
    ready(cli)
    monkeypatch.setattr(remote, "RATE_EVERY", 2)
    real, told = compute._ask, []

    def ask(program, *args, **kw):
        if "exec" in args:
            m = json.loads((colab.folder / "machines.json").read_text())
            next(iter(m.values()))["rate"] = 4000
            (colab.folder / "machines.json").write_text(json.dumps(m))
        out = real(program, *args, **kw)
        if any(str(a).endswith("ends.txt") for a in args):
            told.append(out[0])
        return out
    monkeypatch.setattr(compute, "_ask", ask)
    t = time.time()
    assert cli("run", "--queue", "RUN-001")[0] == 124 and time.time() - t < 40
    assert told[-1] == 0 and settled(proj, colab)["remote"]["rate_per_hour"] == 4000


def test_metrics_of_a_colab_run_are_the_ones_that_came_back(cli, proj, colab, monkeypatch):
    (proj / "sub/results").mkdir(parents=True)
    (proj / "sub/results/out.txt").write_text('{"auc": 0.99}')
    (proj / "scripts/job.py").write_text("open('../results/out.txt', 'w').write('{\"auc\": 0.1}')")
    monkeypatch.chdir(proj / "sub")
    ready(cli, cmd=("python3", "../scripts/job.py"))
    assert cli("run", "--queue", "RUN-001", "--metrics", "results/out.txt")[0] == 0
    assert outcome(proj)["metrics"] == {"auc": 0.1}


def test_only_a_person_says_that_a_strange_machine_belongs_to_something_else(cli, proj, colab, monkeypatch):
    ready(cli)
    colab.says(new="unclear")
    cli("run", "--queue", "RUN-001")
    run = outcome(proj)["run"]
    monkeypatch.setattr(remote, "SETTLE_S", 0)
    monkeypatch.setattr(rtc, "is_human", lambda: False)
    assert "only a person" in cli("compute", "stop", run, "--none-of-these")[2]
    monkeypatch.setattr(rtc, "is_human", lambda: True)
    code, out, _ = cli("compute", "stop", run, "--none-of-these")
    assert code == 0 and "a person said" in out and "Colab confirms" not in out
    assert next(e for e in entries(proj) if e["kind"] == "remote_stopped")["stop_confirmed"] is False
    assert colab.machines and remote.open_runs(proj, entries(proj)) == []


@pytest.mark.parametrize("where", ["output", "log"])
def test_results_that_arrived_survive_a_full_disk_and_the_later_stop(cli, proj, colab, monkeypatch, where):
    from steward import fsutil

    def full(*a, **k):
        raise OSError("no space left")
    ready(cli)
    colab.says(stop="fails")
    with monkeypatch.context() as m:
        m.setattr(*((fsutil, "safe_write", full) if where == "output" else (remote.shutil, "copyfileobj", full)))
        assert cli("run", "--queue", "RUN-001")[0] == 1
    e = settled(proj, colab)
    kept = proj / ".steward/compute" / e["run"] / "results.tgz"
    assert "results.tgz" in e["breached"] and kept.is_file() and colab.machines
    colab.says()
    assert cli("compute", "stop", e["run"])[0] == 0 and not colab.machines and kept.is_file()
