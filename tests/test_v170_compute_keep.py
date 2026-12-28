"""1.7.0: files that come back while a run on Colab works, and a new run that goes on from them (RELEASE_v1.7.0_SPEC §20)."""

import hashlib
import io
import json
import tarfile
import time

import pytest

from steward import compute, remote, run_queue
from test_authorize import repo  # noqa: F401
from test_v170_compute_run import add, colab, entries, killed_run, outcome, proj, ready, settled  # noqa: F401

STATE = "results/state.json"
JOB = """import json, os, pathlib, sys, time
state, out = pathlib.Path('results/state.json'), pathlib.Path('results/out.txt')
k = json.loads(state.read_text())['k'] if state.is_file() else 0
print('starting at', k, flush=True)
while k < 6:
    k += 1
    new = state.with_suffix('.new')
    new.write_text(json.dumps({'k': k}))
    os.replace(new, state)
    print('round', k, flush=True)
    if k == STOP:
        AFTER
out.write_text('rounds %d' % k)
"""


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(remote, "KEEP_S", 0.2)


def job(proj, stop=0, after="time.sleep(60)"):
    (proj / "scripts/job.py").write_text(JOB.replace("STOP", str(stop)).replace("AFTER", after))


def kept(proj, run=None):
    folder = proj / ".steward/compute" / (run or outcome(proj)["run"])
    now = remote.kept_of(folder)
    return json.loads((folder / now["folder"] / STATE).read_text())["k"] if now else None


def lose_after_copy(monkeypatch, colab):
    """The machine is gone at the first look after a copy arrived."""
    real = remote.Run.take_kept

    def take(self, *a):
        ok = real(self, *a)
        if ok:
            colab.says(lose=True)
        return ok
    monkeypatch.setattr(remote.Run, "take_kept", take)


def test_a_lost_machine_leaves_the_last_state_here_and_a_new_run_goes_on_from_it(cli, proj, colab, monkeypatch):
    job(proj, stop=3)
    shown = ready(cli, "--keep", STATE, "--machines", "1")
    assert f"while it works, copies {STATE} into .steward/compute here" in shown
    with monkeypatch.context() as m:
        lose_after_copy(m, colab)
        code, out, err = cli("run", "--queue", "RUN-001")
    assert code == 1
    e = settled(proj, colab)
    assert e["status"] == "lost" and e["outputs"] == {} and not (proj / STATE).exists() and not (proj / "results/out.txt").exists()
    assert cli("runs", "done", "RUN-001")[0] != 0
    had = kept(proj)
    place = f".steward/compute/{e['run']}/{e['remote']['kept']['folder']}/{STATE}"
    assert had == 3 and e["remote"]["kept"]["files"] == {STATE: hashlib.sha256((proj / place).read_bytes()).hexdigest()}
    assert f"cp {place} {STATE}" in err and f"--upload {STATE} --keep {STATE}" in err
    assert "round 3" in (proj / e["log"]).read_text()  # the end of the log came too
    assert not list((proj / ".steward/compute").rglob("*.tgz"))

    colab.says()
    job(proj)
    (proj / "results").mkdir(exist_ok=True)
    (proj / STATE).write_bytes((proj / place).read_bytes())
    code, out, err = add(cli, "--keep", STATE, "--machines", "1")
    assert code == 0 and "does not go along" in err and "not in [compute.colab] upload" in err
    assert add(cli, "--keep", STATE, "--machines", "1", "--upload", STATE)[0] != 0  # not before the project allows it
    text = (proj / "steward.toml").read_text()
    (proj / "steward.toml").write_text(text.replace('"data/**"', f'"data/**", "{STATE}"'))
    code, out, err = add(cli, "--keep", STATE, "--machines", "1", "--upload", STATE)
    assert code == 0 and "note:" not in err, err
    ident = out.split()[0]
    assert cli("runs", "approve", ident)[0] == 0
    code, out, err = cli("run", "--queue", ident)
    assert code == 0, err
    e = settled(proj, colab)
    assert e["status"] == "finished" and (proj / "results/out.txt").read_text() == "rounds 6"
    assert "starting at 3" in (proj / e["log"]).read_text() and kept(proj) == 6
    started = [x for x in entries(proj) if x["kind"] == "started"][-1]
    assert started["inputs"][STATE] == hashlib.sha256((proj / place).read_bytes()).hexdigest()  # the two runs are linked by the file


def test_an_old_state_goes_along_only_when_it_is_named_exactly(cli, proj, colab):
    (proj / "data/state.json").write_text('{"k": 1}')
    assert add(cli, "--keep", "data/state.json", "--upload", "data/*")[0] == 0
    item = run_queue.fold(verify_queue(proj))["RUN-001"]
    assert "data/state.json" not in remote.files(proj, item)
    item["remote"]["upload"].append("data/state.json")
    assert "data/state.json" in remote.files(proj, item)


def verify_queue(root):
    from steward.ledger import verify

    return verify(next((root / "development").glob("*queue*.jsonl"))).entries


def test_the_time_is_over_and_the_last_state_is_here(cli, proj, colab):
    job(proj, stop=4)
    ready(cli, "--keep", STATE, "--machines", "1", "--max-hours", "0.0015")
    assert cli("run", "--queue", "RUN-001")[0] != 0
    e = settled(proj, colab)
    assert e["status"] == "killed" and kept(proj) == 4 and e["remote"]["kept"]["files"]


def test_a_failing_job_leaves_its_last_state(cli, proj, colab):
    job(proj, stop=2, after="sys.exit(3)")
    ready(cli, "--keep", STATE, "--machines", "1")
    assert cli("run", "--queue", "RUN-001")[0] == 3
    assert settled(proj, colab)["status"] == "failed" and kept(proj) == 2


def archive(path, files):
    with tarfile.open(path, "w:gz") as t:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def run(proj, tmp_path):
    r = remote.Run(proj, {"remote": {"machine": "cpu", "keep": [STATE], "outputs": ["results/out.txt"]}, "command": [], "cwd": None}, "r1", {}, lambda *a: None,
                   proj / "x.log")
    r.folder.mkdir(parents=True)

    class Machine:
        source, up = tmp_path / "pack.tgz", True

        def download(self, far, local, timeout=0):
            if self.up:
                local.write_bytes(self.source.read_bytes())
            return self.up
    return r, Machine()


def test_a_bad_copy_never_ends_the_run_and_never_replaces_a_good_one(run, monkeypatch):
    r, m = run

    class Here:
        def read_bytes(self):
            return (r.folder / remote.kept_of(r.folder)["folder"] / STATE).read_bytes()
    here = Here()

    def offer(n, files, sha=None):
        want = archive(m.source, files)
        for _ in range(4):
            r.fetch_kept(m, {"elapsed_s": 100, "kept": {"n": n, "sha256": sha or want, "at": 40}})
    offer(1, {"out/" + STATE: b"good", "out/results/other": b"x", "out/../../../evil": b"x", "log.txt": b"l"})
    first = r.facts["kept"]
    assert here.read_bytes() == b"good" and list(first["files"]) == [STATE]
    assert sorted(p.name for p in (r.folder / "kept").rglob("*") if p.is_file()) == ["state.json"] and not list(r.root.rglob("evil"))
    offer(2, {"out/" + STATE: b"changed"}, sha="0" * 64)
    offer(3, {"out/results/other": b"x"})
    monkeypatch.setattr(remote, "KEEP_BYTES", 1000)
    offer(4, {"out/" + STATE: b"0" * 11_000_000})
    m.source.write_bytes(b"not an archive")
    for _ in range(4):
        r.fetch_kept(m, {"kept": {"n": 5, "sha256": hashlib.sha256(b"not an archive").hexdigest()}})
    for odd in (None, [], {"n": "6", "sha256": "x"}, {"n": 6, "sha256": 5}, {"n": True, "sha256": "x"}):
        r.fetch_kept(m, {"kept": odd})
    assert here.read_bytes() == b"good" and r.facts["kept"] == first
    assert (r.root / "x.log").read_text().count("was refused") == 4
    offer(6, {"out/" + STATE: b"newer"})
    assert here.read_bytes() == b"newer" and r.facts["kept"]["before"] == {k: first[k] for k in ("time", "folder", "files")}
    offer(7, {"out/" + STATE: b"newest"})
    assert len(list((r.folder / "kept").iterdir())) == 2  # the newest and the one before


def test_archives_made_to_break_the_reader_are_refused(run, monkeypatch):
    r, m = run

    def offer(n):
        for _ in range(3):
            r.fetch_kept(m, {"kept": {"n": n, "sha256": hashlib.sha256(m.source.read_bytes()).hexdigest()}})
    with tarfile.open(m.source, "w:gz", format=tarfile.PAX_FORMAT) as t:
        info = tarfile.TarInfo("small")
        info.pax_headers = {"GNU.sparse.realsize": "-1000000000000", "GNU.sparse.major": "1", "GNU.sparse.minor": "0", "GNU.sparse.name": "small"}
        info.size = 512
        t.addfile(info, io.BytesIO(b"0\n".ljust(512, b"\0")))
        info = tarfile.TarInfo("out/" + STATE)
        info.size = 40_000_000
        t.addfile(info, io.BytesIO(bytes(40_000_000)))
    offer(1)
    for n, error in enumerate((RecursionError, MemoryError), 2):
        with monkeypatch.context() as c:
            c.setattr(remote, "_unpacked", lambda *a, e=error: (_ for _ in ()).throw(e()))
            offer(n)
    assert "kept" not in r.facts and (r.root / "x.log").read_text().count("was refused") == 3


def test_a_stop_in_the_middle_of_writing_leaves_the_copy_before(run, monkeypatch):
    from steward import fsutil

    r, m = run
    r.spec["keep"].append("b")
    real = fsutil.safe_write

    def offer(n, text):
        r.fetch_kept(m, {"kept": {"n": n, "sha256": archive(m.source, {"out/" + STATE: text, "out/b": text})}})
    offer(1, b"one")

    def full(root, rel, data, **kw):
        if rel.endswith("/b"):
            raise OSError("full")
        return real(root, rel, data, **kw)
    with monkeypatch.context() as c:
        c.setattr(fsutil, "safe_write", full)
        offer(2, b"two")
    now = remote.kept_of(r.folder)
    assert now["files"] == {STATE: hashlib.sha256(b"one").hexdigest(), "b": hashlib.sha256(b"one").hexdigest()}
    offer(3, b"three")
    assert remote.kept_of(r.folder)["before"]["files"] == now["files"]
    (r.folder / remote.kept_of(r.folder)["folder"] / "b").write_text("touched")
    assert remote.kept_of(r.folder)["files"] == now["files"]


def test_two_bad_transfers_of_one_copy_do_not_count_for_the_next(run):
    r, m = run
    want = archive(m.source, {"out/" + STATE: b"good"})
    for n, sha, times in ((1, "0" * 64, 2), (2, "0" * 64, 1), (2, want, 1)):
        for _ in range(times):
            r.fetch_kept(m, {"kept": {"n": n, "sha256": sha}})
    assert r.facts["kept"]


def test_the_last_copy_waits_for_nothing_after_a_signal_or_the_end(run):
    r, m = run
    r.last = {"kept": {"n": 1, "sha256": archive(m.source, {"out/" + STATE: b"good"})}}
    r.ends = time.time() - 1
    r.last_kept(m)
    r.ends, r.stop["sig"] = time.time() + 100, 2
    r.last_kept(m)
    assert "kept" not in r.facts
    r.stop.clear()
    r.last_kept(m)
    assert r.facts["kept"]


@pytest.fixture
def driver(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path

    (tmp_path / "far/work").mkdir(parents=True)
    path = tmp_path / "far/driver.py"
    path.write_bytes((Path(remote.__file__).parent / "remote_driver.py").read_bytes())
    s = importlib.util.spec_from_file_location("far_driver", path)
    d = importlib.util.module_from_spec(s)
    s.loader.exec_module(d)
    return d, tmp_path / "far/work"


def test_a_packing_that_failed_is_done_again(driver, monkeypatch):
    d, work = driver
    spec = {"keep": ["a", "b"], "keep_bytes": 1000}
    (work / "a").write_text("one")
    with monkeypatch.context() as c:
        c.setattr(d.tarfile, "open", lambda *a, **k: (_ for _ in ()).throw(OSError()))
        d.keep(spec)
    assert "n" not in d.KEPT and "OSError" in d.KEPT["trouble"]
    d.keep(spec)
    assert d.KEPT["n"] == 1 and "trouble" not in d.KEPT
    d.keep(spec)
    assert d.KEPT["n"] == 1  # nothing new, no new archive


def test_a_file_that_is_too_large_does_not_hold_back_the_others(driver):
    d, work = driver
    spec = {"keep": ["a", "b", "c"], "keep_bytes": 1000}
    (work / "a").write_bytes(b"x" * 2000)
    (work / "b").write_bytes(b"x" * 900)
    (work / "c").write_bytes(b"x" * 200)
    for _ in range(3):
        d.keep(spec)
    with tarfile.open(work.parent / "kept-1.tgz") as t:
        assert set(t.getnames()) == {"log.txt", "out/c"}
    assert d.KEPT["n"] == 1 and d.KEPT["trouble"].endswith("a, b")


def test_a_copy_that_could_not_be_fetched_is_asked_for_again(run):
    r, m = run
    want, m.up = archive(m.source, {"out/" + STATE: b"good"}), False
    st = {"kept": {"n": 1, "sha256": want}}
    for _ in range(6):
        r.fetch_kept(m, st)
    assert "kept" not in r.facts
    m.up = True
    r.fetch_kept(m, st)
    assert r.facts["kept"]["files"]


def test_too_much_to_keep_is_said_once_and_the_run_finishes(cli, proj, colab, monkeypatch):
    monkeypatch.setattr(remote, "KEEP_BYTES", 5)
    job(proj, stop=3, after="time.sleep(1)")
    ready(cli, "--keep", STATE, "--machines", "1")
    code, _, err = cli("run", "--queue", "RUN-001")
    assert code == 0 and err.count("too large, at most") == 1 and "kept" not in settled(proj, colab)["remote"]


def test_a_file_that_is_never_written_is_said_when_the_run_fails(cli, proj, colab):
    job(proj, stop=2, after="sys.exit(3)")
    ready(cli, "--keep", "results/never.json", "--machines", "1")
    code, _, err = cli("run", "--queue", "RUN-001")
    assert code == 3 and "none of the files to keep arrived" in err


def test_a_resumed_run_still_knows_what_was_saved(cli, proj, colab, monkeypatch):
    job(proj, stop=3, after="time.sleep(8)")
    ready(cli, "--keep", STATE, "--machines", "1")
    ident = killed_run(proj, colab, None)
    folder = proj / ".steward/compute" / ident
    (folder / "kept/1/results").mkdir(parents=True, exist_ok=True)
    (folder / "kept/1" / STATE).write_bytes(b"{}")
    (folder / "kept.json").write_text(json.dumps({"time": "2030-01-01T00:00:00Z", "folder": "kept/1", "files": {STATE: hashlib.sha256(b"{}").hexdigest()}}))
    colab.says(lose=True)
    assert cli("compute", "resume", ident)[0] != 0
    e = settled(proj, colab)
    assert e["status"] == "lost" and e["remote"]["kept"]["time"] == "2030-01-01T00:00:00Z"


def test_kept_files_follow_the_rules_for_outputs(cli, proj, colab):
    for bad in ("../x", "/tmp/x", ".git/x", ".steward/x", "steward.toml", ".hidden", "-s.json"):
        assert add(cli, f"--keep={bad}")[0] != 0, bad
    assert cli("runs", "add", "--title", "t", "--estimate-min", "5", "--keep", "x", "--", "true")[0] != 0  # only on Colab


def test_a_run_without_kept_files_is_approved_as_before(cli, proj, colab):
    """The digest is that of an entry from before --keep: nothing new is in it."""
    shown = ready(cli)
    item = run_queue.fold(verify_queue(proj))["RUN-001"]
    assert "keep" not in item["remote"] and "while it works" not in shown


def test_the_same_file_can_be_an_output_too(cli, proj, colab):
    job(proj, stop=3, after="time.sleep(1)")
    ready(cli, "--keep", STATE, "--machines", "1", "--output", STATE)
    assert cli("run", "--queue", "RUN-001")[0] == 0
    assert json.loads((proj / STATE).read_text())["k"] == 6 and kept(proj) == 6
    assert set(settled(proj, colab)["outputs"]) == {"results/out.txt", STATE}


def test_a_run_of_three_hours_or_more_is_told_that_colab_may_end_it(cli, proj, colab):
    job(proj)
    assert "about 3 hours" not in add(cli)[2]
    code, _, err = add(cli, "--estimate-min", "180")
    assert code == 0 and "about 3 hours" in err and "with --keep" in err
    code, _, err = add(cli, "--estimate-min", "180", "--keep", STATE, "--machines", "1")
    assert code == 0 and "each going on from the kept file" in err
    assert "about 3 hours" not in cli("runs", "add", "--title", "t", "--estimate-min", "400", "--", "true")[2]  # here, nobody takes the machine
