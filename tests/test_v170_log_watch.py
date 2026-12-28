"""1.7.0 (RELEASE_v1.7.0_SPEC §5): plain rules over the output of a running job. A flag asks for a look; it never stops anything."""

import json
import sys
import threading

import pytest

from steward import log_watch
from steward.log_watch import LogWatch
from steward.models import load_config
from test_authorize import repo  # noqa: F401
from test_v170_compute_run import add, colab, outcome, proj, ready  # noqa: F401


def kinds(text, exit_code=None, step=1.0, end=True):
    w = LogWatch()
    for n, line in enumerate(text.splitlines(keepends=True)):
        w.feed(line.encode(), n * step)
    if end:
        w.ended(exit_code)
    return [f["kind"] for f in w.flags]


@pytest.mark.parametrize("text", [
    "".join(f"epoch {e} batch {b}/20 loss 0.1\n" for e in range(5) for b in range(1, 21)),  # an ordinary loop in a loop
    "".join(f"{n} of 40 done\n" for n in (1, 3, 2, 5, 4, 7, 6, 9, 8, 11, 10, 12)),  # work done side by side
    "0 errors, 0 failed\n" * 30, "mean squared error 0.03\n" * 30, "validation error: 0.2\n" * 30, "timeout = 30\n" * 30, "no failures so far\n" * 30,
    '    except ValueError as e:\n+    raise RuntimeError("failed")\n{"status": "failed"},\nsrc/a.py:12: raise ValueError\n' * 20,  # printed source code
    "loading\n" * 100, "", "\x00\xff" * 500, "x" * 10_000_000,
])
def test_ordinary_output_raises_nothing(text):
    assert kinds(text, 0) == []


def test_repeated_failures_are_flagged_once():
    assert kinds("".join(f"2026-12-27 10:00:{n:02d} item {n} failed after 3 s\n" for n in range(30)), end=False) == ["failures"]
    varied = "".join(f"ok {n}\n" if n % 3 else f"{'abcdefghijklmnopqrstuvwxyz'[n % 26]}x: connection error\n" for n in range(60))
    assert kinds(varied, end=False) == ["failures"]


def test_an_exit_code_0_with_many_failures_is_worth_a_look():
    text = "".join(f"{'abcdefghij'[n]} {'failed' if n % 2 else 'done'}\n" for n in range(10))
    assert kinds(text, 0) == ["failures_at_exit_0"] and kinds(text, 1) == []


def test_restarts():
    again = "".join(f"step {b}/100\n" for _ in range(3) for b in range(1, 30))
    assert kinds(again) == ["restarts"]
    assert kinds("10:00:01 starting worker a\nsomething\n" * 6) == ["restarts"]


def test_steps_that_get_slower():
    def feed(seconds):
        w, t = LogWatch(), 0.0
        for n, s in enumerate(seconds, 1):
            t += s
            w.feed(f"\r{n}/100 [bar]\r".encode(), t)
        return [f["kind"] for f in w.flags]
    assert feed([1.1 ** n for n in range(60)]) == ["slower"]
    assert feed([1.0] * 90) == [] and feed([5.0] + [1.0] * 90) == []
    assert feed([1.0] * 40 + [30.0] + [1.0] * 40) == []  # one slow step is no trend
    assert feed([1.0, 3.0] * 45) == []


def test_pieces_of_a_line_and_colours_do_not_matter():
    w = LogWatch()
    for c in ("\x1b[31mitem 1 failed\x1b[0m\n" * 6).encode():
        w.feed(bytes([c]), 0)
    assert [f["kind"] for f in w.flags] == ["failures"]


def test_memory_stays_small():
    w = LogWatch()
    for n in range(3000):
        w.feed(f"{chr(97 + n % 26)}{chr(97 + n // 26 % 26)}{chr(97 + n // 676)} failed {n}/9999{n % 7}\n".encode(), n)
    assert len(w._same) <= log_watch.KEEP and len(w._counters) <= log_watch.KEEP


NOISY = "for i in range(40): print(f'item {i} failed', flush=True)"


def ran(root):
    return [e for e in map(json.loads, (root / "development/runs.jsonl").read_text().splitlines()) if e["kind"] == "outcome"][-1]


def test_a_flagged_run_goes_on_and_keeps_its_exit_code(cli, proj):  # noqa: F811
    code, _, err = cli("run", "--", sys.executable, "-c", NOISY)
    e = ran(proj)
    assert code == 0 and e["status"] == "finished" and {f["kind"] for f in e["flags"]} == {"failures", "failures_at_exit_0"} and "worth a look" in err
    assert cli("run", "--", sys.executable, "-c", "print('fine')")[0] == 0 and "flags" not in ran(proj)


def test_the_rules_also_work_on_the_rented_machine(cli, proj, colab):  # noqa: F811
    (proj / "scripts/job.py").write_text((proj / "scripts/job.py").read_text() + NOISY + "\n")
    ready(cli)
    code, _, err = cli("run", "--queue", "RUN-001")
    e = outcome(proj)
    assert code == 0 and "failures" in [f["kind"] for f in e["flags"]] and "worth a look" in err, err


def test_watch_waits_once_and_says_what_happened(cli, proj):  # noqa: F811
    cfg = load_config(proj)
    assert cli("runs", "watch", "nothing-here")[0] != 0 and cli("runs", "watch", "../x")[0] != 0
    slow = "import time\nfor i in range(12): print(f'item {i} failed', flush=True)\ntime.sleep(4)"
    t = threading.Thread(target=lambda: cli("run", "--", sys.executable, "-c", slow))
    t.start()
    ledger = proj / "development/runs.jsonl"
    while not (ledger.is_file() and '"started"' in ledger.read_text()):
        log_watch.time.sleep(0.05)
    run = next(json.loads(x)["run"] for x in ledger.read_text().splitlines() if '"kind":"started"' in x.replace(" ", ""))
    code, said = log_watch.wait(proj, cfg, run, 30, None, [], poll=0.05)
    assert code == 1 and "still running" in said and "--seen failures" in said
    code, said = log_watch.wait(proj, cfg, run, 0.01, None, ["failures"], poll=0.05)
    assert code == 1 and "said nothing" in said
    code, said = log_watch.wait(proj, cfg, run, 30, 0.01, ["failures"], poll=0.05)
    assert code == 1 and "after 0.01 min" in said
    code, said = log_watch.wait(proj, cfg, run, 30, None, ["failures"], poll=0.05)
    t.join()
    assert code == 1 and "ended: finished" in said and "without an error code" in said
    assert log_watch.wait(proj, cfg, run, 30, None, ["failures", "failures_at_exit_0"])[0] == 0
