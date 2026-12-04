"""Sprint checkout and resource policies, exercised with local Git and injected resource readings."""

import sys
from types import SimpleNamespace

import pytest

from steward import sprint as sp
from steward.models import load_config
from test_w08_sprint import events, repo, sh, states, task, write_sprint  # noqa: F401

MB = 1024 * 1024


@pytest.fixture(autouse=True)
def resources(monkeypatch):
    monkeypatch.setattr(sp, "_resource_readings", lambda _: (100_000 * MB, 90_000 * MB, 16_000 * MB),
                        raising=False)


@pytest.fixture
def checkout(repo):
    (repo / "src").mkdir()
    (repo / "src/small.txt").write_text("small")
    (repo / "data").mkdir()
    (repo / "data/big.bin").write_bytes(b"x" * (2 * MB))
    sh(repo, "git", "add", "src", "data")
    sh(repo, "git", "commit", "-qm", "fixture")
    return repo


@pytest.fixture
def local_worker(monkeypatch):
    """Let the real dispatcher spawn a local shell while capturing the supervisor's arguments."""
    real_popen = sp.subprocess.Popen
    launches = []

    def popen(argv, *args, **kwargs):
        if argv[:4] == [sys.executable, "-m", "steward.cli", "run"]:
            launches.append(argv)
            argv = argv[argv.index("--") + 1:]
        return real_popen(argv, *args, **kwargs)

    monkeypatch.setattr(sp.subprocess, "Popen", popen)
    return launches


def memory_task(tid, mem, command="true", extra=""):
    return task(tid, command, extra=extra).replace("wall_minutes = 5", f"wall_minutes = 5, mem_mb = {mem}")


def test_s3_preflight_refuses_with_numbers(cli, checkout, monkeypatch):
    measured = []

    def readings(directory):
        measured.append(directory)
        return 100 * MB, MB, 300 * MB

    monkeypatch.setattr(sp, "_resource_readings", readings)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    write_sprint(checkout, memory_task("T1", 200),
                 meta='worktree_root = "trees/new"\n[sprint.resources]\nmin_free_mem_mb = 150')
    (checkout / "trees").mkdir()
    code, out, err = cli("sprint", "start", "day1")
    assert code == 65
    message = out + err
    assert "checkout" in message and "1.00 MB free" in message and "10 MB floor" in message
    assert "200 MB declared" in message and "300.00 MB available" in message and "150 MB floor" in message
    assert measured == [checkout / "trees"]
    assert not sp.ledger_path(checkout, "day1").exists()
    assert not (checkout / "trees/new").exists()
    code, out, err = cli("sprint", "start", "day1", "--force")
    assert code == 64 and "terminal" in out + err
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sp, "_dispatch", lambda *args: 0)
    assert cli("sprint", "start", "day1", "--force")[0] == 0


def test_s3_preflight_sparse_and_none_estimate_small(cli, checkout, monkeypatch):
    from steward import fsutil

    real_git = fsutil.git_run

    def large_checkout(root, *args, **kwargs):
        result = real_git(root, *args, **kwargs)
        if args[0] == "ls-tree":
            result.stdout = result.stdout.replace(b"2097152\tdata/big.bin\0", b"1342177280\tdata/big.bin\0")
        return result

    monkeypatch.setattr(sp, "_dispatch", lambda *args: 0)
    monkeypatch.setattr(fsutil, "git_run", large_checkout)
    monkeypatch.setattr(sp, "_resource_readings", lambda _: (100 * MB, 11 * MB, 3000 * MB))
    tasks = "".join(task(f"T{i}", extra='paths = ["src"]') for i in range(5, 0, -1))
    for mode, expected in (("none", 0), ("sparse", 1), ("full", 6401)):
        write_sprint(checkout, tasks, meta=f'worktree = "{mode}"')
        code, out, err = cli("sprint", "start", "day1")
        assert code == (65 if mode == "full" else 0), out + err
        assert f"{expected} MB checkout" in out


def test_s3_sparse_worktree_has_only_task_paths(cli, checkout, local_worker, monkeypatch):
    monkeypatch.setattr(sp, "_on_macos", lambda: True, raising=False)
    write_sprint(checkout, task("T1", done='["test -f src/small.txt && test ! -e data/big.bin"]',
                                extra='paths = ["src"]'), meta='worktree = "sparse"')
    code, out, err = cli("sprint", "start", "day1")
    assert code == 0, out + err
    assert states(cli)["T1"]["state"] == "done", out + err
    wt = sp.worktree_dir(checkout, sp.load(checkout, "day1"), "T1")
    assert (wt / "src/small.txt").exists() and not (wt / "data").exists()
    assert (checkout / "data/big.bin").exists()
    assert (wt / ".metadata_never_index").is_file()
    assert (checkout / ".steward/.metadata_never_index").is_file()
    assert not (checkout / ".git/info/sparse-checkout").exists()


@pytest.mark.parametrize("command", [
    "echo task >> data/big.bin",
    "echo task >> data/big.bin && git add data/big.bin && git commit -qm task",
])
def test_s3_none_mode_guard_fails_on_unlisted_tracked_edit(cli, checkout, local_worker, command):
    (checkout / "data/big.bin").write_text("already dirty\n")
    write_sprint(checkout, task("T1", command, extra='paths = ["src"]'), meta='worktree = "none"')
    code, out, err = cli("sprint", "start", "day1")
    assert code == 0, out + err
    assert states(cli)["T1"]["state"] == "failed"
    assert "outside its allowed paths" in out and "data/big.bin" in out
    assert not (checkout / ".steward/sprints/day1/T1").exists()


def test_s3_none_mode_refuses_parallel(cli, repo):
    write_sprint(repo, task("T1"), meta='worktree = "none"\nmax_parallel = 2')
    code, out, err = cli("sprint", "start", "day1")
    assert code == 65 and "none" in out + err and "max_parallel" in out + err
    assert not sp.ledger_path(repo, "day1").exists()


def test_s3_none_mode_allows_listed_paths_and_new_files_across_serial_tasks(cli, checkout, local_worker):
    (checkout / "data/big.bin").write_text("keep this dirty edit")
    tasks = task("T1", "echo changed > src/small.txt && touch new.txt", extra='paths = ["src/small.txt"]')
    tasks += task("T2", done='["test -f new.txt && test -f src/small.txt"]', extra='after = ["T1"]')
    write_sprint(checkout, tasks, meta='worktree = "none"')
    assert cli("sprint", "start", "day1")[0] == 0
    assert {row["state"] for row in states(cli).values()} == {"done"}
    assert sh(checkout, "git", "branch", "--list") == "* main"
    assert (checkout / "data/big.bin").read_text() == "keep this dirty edit"
    _, out, _ = cli("sprint", "report", "day1")
    assert "main checkout" in out and "waiting for your merge" not in out


def test_s3_none_mode_guard_checks_done_commands(cli, checkout, local_worker):
    write_sprint(checkout, task("T1", done='["echo test >> data/big.bin"]'), meta='worktree = "none"')
    assert cli("sprint", "start", "day1")[0] == 0
    row = states(cli)["T1"]
    assert row["state"] == "failed" and "data/big.bin" in row["note"]
    assert cli("sprint", "recheck", "day1", "T1")[0] == 65


def run_parallel_cases(repo, tasks, local_worker, meta):
    write_sprint(repo, tasks, meta=f"max_parallel = 3\n{meta}")
    assert sp.dispatch(repo, load_config(repo), sp.load(repo, "day1"), poll=0.02) == 0
    timeline = [(e["task"], e["state"]) for e in events(repo) if e.get("state") in ("running", "done")]
    assert timeline.index(("T2", "running")) > timeline.index(("T1", "done"))
    assert timeline.index(("T3", "running")) < timeline.index(("T1", "done"))
    assert len(local_worker) == 3


def test_s3_mem_budget_holds_a_task_back(repo, local_worker):
    tasks = memory_task("T1", 700, "sleep 0.3") + memory_task("T2", 700) + memory_task("T3", 300)
    run_parallel_cases(repo, tasks, local_worker, "[sprint.resources]\nmem_budget_mb = 1000")
    assert [args[args.index("--mem") + 1] for args in local_worker] == ["700.0", "300.0", "700.0"]


def test_s3_same_slot_never_parallel(repo, local_worker):
    tasks = task("T1", "sleep 0.3", extra='slot = "gpu"') + task("T2", extra='slot = "gpu"')
    run_parallel_cases(repo, tasks + task("T3", extra='slot = "other"'), local_worker, "")


def test_s3_preflight_counts_only_parallel_memory_and_new_checkouts(cli, checkout, monkeypatch):
    """Master review: memory is the largest caps that can run together (max_parallel), and a task whose checkout
    already exists adds no disk."""
    monkeypatch.setattr(sp, "_dispatch", lambda *args: 0)
    tasks = memory_task("T3", 300) + memory_task("T2", 200) + memory_task("T1", 100)
    write_sprint(checkout, tasks, meta="max_parallel = 2")
    code, out, err = cli("sprint", "start", "day1")
    assert code == 0, out + err
    assert "500 MB declared" in out  # 300 + 200, never all three
    sf = sp.load(checkout, "day1")
    before = int(out.split(" MB checkout")[0].rsplit(" ", 1)[-1])
    sp.worktree_dir(checkout, sf, "T3").mkdir(parents=True)
    code, out, err = cli("sprint", "start", "day1")
    after = int(out.split(" MB checkout")[0].rsplit(" ", 1)[-1])
    assert code == 0 and after < before, out + err
