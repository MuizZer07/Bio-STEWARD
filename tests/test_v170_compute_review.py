"""1.7.0 (RELEASE_v1.7.0_SPEC §16): what the independent reading of the release found in runs on a rented machine, and one test for each check that
could be taken out before without a test noticing."""

import gzip
import importlib.util
import resource
import sys
import tarfile
import time
from pathlib import Path

import pytest

from steward import authorize, compute_log, remote, run_queue
from steward.models import load_config
from steward.run_queue import QueueError
from test_authorize import repo  # noqa: F401
from test_v170_compute_options import promised, soon
from test_v170_compute_run import JOB, add, child, colab, entries, killed_run, outcome, proj, ready, settled, with_integrity  # noqa: F401


def item(root):
    return run_queue.fold(run_queue.read(root, load_config(root)))["RUN-001"]


def allow(root, pattern):
    p = root / "steward.toml"
    p.write_text(p.read_text().replace('"data/**"', f'"data/**", "{pattern}"'))


# ---------------------------------------------------------------- going on where a run stopped
GO_ON = "import pathlib\np = pathlib.Path('results/out.txt')\np.parent.mkdir(exist_ok=True)\nold = p.read_text() if p.exists() else ''\np.write_text(old + 'more ')\n"


def test_an_output_named_with_upload_goes_along_and_the_job_goes_on(cli, proj, colab):  # noqa: F811
    allow(proj, "results/**")
    (proj / "results").mkdir()
    (proj / "results/out.txt").write_text("done ")
    (proj / "scripts/job.py").write_text(GO_ON)
    ready(cli, "--upload", "results/out.txt")
    assert cli("run", "--queue", "RUN-001")[0] == 0 and (proj / "results/out.txt").read_text() == "done more "


def test_an_output_that_is_here_is_named_before_it_is_replaced(cli, proj, colab):  # noqa: F811
    (proj / "results").mkdir()
    (proj / "results/out.txt").write_text("old")
    code, _, err = add(cli, "--upload", "data/**")
    assert code == 0 and "results/out.txt exists here. A finished run replaces it" in err
    assert remote.files(proj, item(proj)) == ["data/in.txt", "scripts/job.py"]


# ---------------------------------------------------------------- what may leave
@pytest.mark.parametrize("rel", ["data/res/x.csv", "data/RES/x.csv", "data/copy.csv"])
def test_sealed_data_and_its_copies_stay_here_in_any_case(cli, proj, rel):  # noqa: F811
    folder = "data/RES" if "RES" in rel else "data/res"
    (proj / folder).mkdir()
    (proj / folder / "x.csv").write_text("held back")
    (proj / "data/copy.csv").write_text("held back")
    with_integrity(proj, 'schema = "steward.datasets/0.1"\n[datasets.r]\nrole = "sealed"\nidentifier = "unknown"\npaths = ["data/res/**"]\n')
    code, _, err = add(cli, "--upload", rel)
    assert code != 0 and "sealed" in err, err


@pytest.mark.parametrize("name", [".netrc", "credentials.json", "id_ecdsa", ".npmrc"])
def test_common_key_files_are_never_uploaded(cli, proj, name):  # noqa: F811
    (proj / "data" / name).write_text("x")
    assert add(cli, "--upload", f"data/{name}")[0] != 0


@pytest.mark.parametrize("text", ["aws_secret_access_key = " + "a1B2" * 10, "xoxb-" + "1" * 12 + "-abcdefghij", "glpat-" + "a1" * 10])
def test_common_kinds_of_keys_are_seen(cli, proj, text):  # noqa: F811
    (proj / "data/in.txt").write_text(text)
    code, _, err = add(cli)
    assert code != 0 and "key or token" in err


def test_too_much_is_not_uploaded(cli, proj, monkeypatch):  # noqa: F811
    monkeypatch.setattr(remote, "MAX_BYTES", 2)
    code, _, err = add(cli)
    assert code != 0 and "are over" in err


def test_a_path_that_only_this_computer_has_is_refused_before_anything_is_rented(cli, proj):  # noqa: F811
    code, _, err = add(cli, cmd=("python3", str(proj.resolve() / "scripts/job.py")))
    assert code != 0 and "scripts/job.py" in err and "the machine has another folder" in err
    (proj / "more/sub").mkdir(parents=True)
    (proj / "more/sub/x.csv").write_text("1")
    code, _, err = add(cli, cmd=("python3", "scripts/job.py", "more/sub"))
    assert code != 0 and 'nothing in it goes along: add --upload "more/sub/**"' in err


# ---------------------------------------------------------------- approval
def test_an_approval_without_the_needed_signature_starts_nothing(cli, proj, colab, monkeypatch):  # noqa: F811
    with monkeypatch.context() as m:
        m.setattr(remote, "needs_signature", lambda _: False)  # as a line written by hand would look
        ready(cli, machine="L4")
    code, _, err = cli("run", "--queue", "RUN-001")
    assert code != 0 and "needs a signature" in err and not any(c[0] == "new" for c in colab.calls)


def test_an_approval_that_ended_does_not_stand(cli, proj, monkeypatch):  # noqa: F811
    ready(cli)
    it = item(proj)
    run_queue.still_approved(proj, load_config(proj), it)
    end = run_queue._until(it["approval"])
    monkeypatch.setattr(run_queue, "_now", lambda: end)
    monkeypatch.setattr(run_queue, "fold", lambda _: {"RUN-001": {**it, "closed": None}})
    with pytest.raises(QueueError, match="has ended"):
        run_queue.still_approved(proj, load_config(proj), it)


def test_the_signature_is_read_again_when_the_approval_is_used(cli, proj, monkeypatch):  # noqa: F811
    ready(cli)
    it = item(proj)

    def revoked(*a, **k):
        raise QueueError("the signature was revoked")
    monkeypatch.setattr(run_queue, "signature_stands", revoked)
    with pytest.raises(QueueError, match="revoked"):
        run_queue.claim(proj, load_config(proj), it, "r1")
    assert item(proj)["state"] == "approved"


def test_a_run_in_another_process_leaves_its_record_in_the_folder_of_the_test(cli, proj, colab):  # noqa: F811
    (proj / "scripts/job.py").write_text("import time\ntime.sleep(60)")
    ready(cli)
    killed_run(proj, colab, None)
    mine = authorize.owner_config_dir()
    assert str(mine).startswith(str(proj.parent)) and list((mine / "consumed").glob("runs-*.jsonl"))


# ---------------------------------------------------------------- time, units, and a steward that ends
def test_after_a_sleep_the_wait_that_was_set_is_over(cli, proj, colab, monkeypatch):  # noqa: F811
    soon(monkeypatch, 1)
    ready(cli)
    colab.says(new="refuse")
    real, ahead = time.time, [0]
    monkeypatch.setattr(remote.time, "time", lambda: real() + ahead[0])

    def sleep(self, seconds):
        ahead[0] = 3600
        colab.says()
    monkeypatch.setattr(remote.Run, "rest", sleep)
    code, _, err = cli("run", "--queue", "RUN-001", "--wait-timeout", "60")
    assert code != 0 and "the wait you set is over" in err and sum(c[0] == "new" for c in colab.calls) == 1


def test_units_stay_aside_when_steward_ends(cli, proj, colab):  # noqa: F811
    (proj / "scripts/job.py").write_text("import time\ntime.sleep(60)")
    ready(cli, "--max-hours", "0.01")
    run = killed_run(proj, colab, None)
    assert promised()[run]["until"] > time.time() + 20 * 3600


def test_a_promise_that_was_dropped_is_made_again(proj):  # noqa: F811
    compute_log.promise("r1", "me", 60, 100, time.time() + 0.05)
    time.sleep(0.1)
    compute_log.promise("r2", "me", 30, 100, time.time() + 60)
    assert "r1" not in promised()
    compute_log.extend("r1", time.time() + 86400, "me", 60)
    assert promised()["r1"]["units"] == 60
    with pytest.raises(compute_log.NotEnough):
        compute_log.promise("r3", "me", 20, 100, time.time() + 60)


def test_a_steward_that_ends_while_it_waits_leaves_no_alarm(cli, proj, colab):  # noqa: F811
    import subprocess

    ready(cli)
    colab.says(new="refuse")
    p = child(proj, stderr=subprocess.PIPE, text=True)
    # the child has the real waits between its looks and requests, so it is still waiting when it is ended
    for line in p.stderr:
        if "Asking again" in line:
            break
    p.kill()
    p.wait()
    assert remote.open_runs(proj, entries(proj)) == []
    assert cli("run", "--recover")[0] == 0 and entries(proj)[-1]["kind"] == "interrupted"


def test_a_run_is_taken_up_from_the_note_when_the_ledger_has_no_machine(cli, proj, colab):  # noqa: F811
    (proj / "scripts/job.py").write_text("import sys, time\ntime.sleep(2)\n" + JOB + "for _ in range(40):\n    print('ERROR: it failed')\n")
    ready(cli)
    run = killed_run(proj, colab, None)
    p = proj / "development/runs.jsonl"
    p.write_text("".join(x for x in p.read_text().splitlines(keepends=True) if '"remote_machine"' not in x))
    code, _, err = cli("compute", "resume", run)
    e = settled(proj, colab)
    assert code == 0 and e["status"] == "finished" and e["remote"]["rate_per_hour"] == 1.32, err
    assert e["flags"] and cli("runs", "watch", run)[0] == 1  # what the rules flagged is not lost either


def test_units_that_others_used_are_not_counted(cli, proj, colab, monkeypatch):  # noqa: F811
    ready(cli)
    real = remote.compute._ask

    def ask(program, *a, **k):
        if "exec" in a:
            colab.says(balance=90)  # another project's machine came and went
        return real(program, *a, **k)
    monkeypatch.setattr(remote.compute, "_ask", ask)
    assert cli("run", "--queue", "RUN-001")[0] == 0
    assert outcome(proj)["remote"]["units"] is None


def test_the_approved_time_ends_the_following(tmp_path):
    run = remote.Run(tmp_path, {"remote": {"machine": "cpu", "outputs": []}, "command": ["x"], "cwd": None}, "r1", {}, lambda *a: None, tmp_path / "log")
    run.machine, run.ends = "m1", time.time() - remote.LATE_S - 1

    class Quiet:
        def here(self, ident):
            return True

        def read(self, name):
            return {"phase": "job"}
    with pytest.raises(remote.Ended, match="the approved time was over"):
        run.follow(Quiet())


# ---------------------------------------------------------------- the machine, and what comes back
def test_the_machine_gets_its_own_process_that_releases_it(cli, proj, colab):  # noqa: F811
    ready(cli)
    colab.says(stop="fails")
    cli("run", "--queue", "RUN-001")
    assert list(colab.folder.glob("m-*/steward-*/release.log"))


@pytest.mark.parametrize("change, says", [({"run": "another"}, "not of this run"), ({"outputs": {"results/out.txt": "0" * 64}}, "is not what the machine wrote")])
def test_a_receipt_that_does_not_fit_is_refused(cli, proj, colab, monkeypatch, change, says):  # noqa: F811
    ready(cli)
    real = remote.Session.read

    def read(self, name):
        doc = real(self, name)
        return {**doc, **change} if doc and name.endswith("receipt.json") else doc
    monkeypatch.setattr(remote.Session, "read", read)
    assert cli("run", "--queue", "RUN-001")[0] == 1
    e = settled(proj, colab)
    assert says in e["breached"] and not (proj / "results/out.txt").exists()


def test_the_machine_checks_what_was_uploaded(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("a_driver", Path(remote.__file__).parent / "remote_driver.py")
    driver = importlib.util.module_from_spec(spec)
    monkeypatch.setattr(sys, "argv", ["driver.py", "work", "60", "60"])
    monkeypatch.syspath_prepend(str(Path(remote.__file__).parent))
    spec.loader.exec_module(driver)
    monkeypatch.setattr(driver, "WORK", str(tmp_path))
    (tmp_path / "a.txt").write_text("changed")
    with pytest.raises(driver.Stage, match="changed on its way"):
        driver.work({"fetch": [], "files": {"a.txt": "0" * 64}, "requirements": None, "apt": []}, {})


def test_a_small_archive_cannot_use_up_the_memory(tmp_path):
    pack, size = tmp_path / "results.tgz", 300 * 10**6
    with gzip.open(pack, "wb") as g:
        head = tarfile.TarInfo("x")
        head.type, head.size = tarfile.XHDTYPE, size
        g.write(head.tobuf(tarfile.USTAR_FORMAT))
        for _ in range(size // (1 << 20) + 1):
            g.write(bytes(1 << 20))
    run = remote.Run(tmp_path, {"remote": {"machine": "cpu", "outputs": ["o"]}, "command": ["x"], "cwd": None}, "r1", {}, lambda *a: None, tmp_path / "log")
    run.bring = lambda c, want: pack
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with pytest.raises(remote.Ended, match="not an archive that Steward packed"):
        run.collect(None, {"run": "r1", "results_sha256": "x", "outputs": {}, "stage": "done", "exit": 0})
    unit = 1 if sys.platform == "darwin" else 1024
    assert (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before) * unit < 100 * 10**6
