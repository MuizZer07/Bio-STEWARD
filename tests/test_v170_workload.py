"""1.7.0 (RELEASE_v1.7.0_SPEC §4, workload): times and agents for the tasks left, from the project's own finished tasks, never a guess."""

import datetime as dt
import json

import pytest

from steward import sprint, workload
from steward.models import load_config
from test_authorize import repo  # noqa: F401

NOW = dt.datetime(2026, 12, 20, tzinfo=dt.timezone.utc)
PLAN = '''schema = "steward.sprint/0.1"
[sprint]
id = "{id}"
window = {{ start = 2026-12-01T00:00:00Z, end = 2026-12-31T00:00:00Z }}
max_parallel = 2
dispatch = "order"
'''
TASK = '''[[task]]
id = "{id}"
title = "Task {id}"
agent = "{agent}"
prompt = "do it"
limits = {{ wall_minutes = {wall} }}
done = ["true"]
'''


def write(root, sid, *tasks):
    folder = root / sprint.DIR
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{sid}.toml").write_text(PLAN.format(id=sid) + "".join(TASK.format(id=i, agent=a, wall=w) for i, a, w in tasks))
    sf, err = sprint.validate_file(folder / f"{sid}.toml")
    assert sf, err
    return sf


def past(root, monkeypatch, *attempts, sid="old"):
    """(task, agent, minutes, how it ended) one after another."""

    clock = [dt.datetime(2026, 12, 2, tzinfo=dt.timezone.utc)]
    events = []
    for task, agent, minutes, end in attempts:
        events.append((clock[0], {"task": task, "state": "running", "agent": agent}))
        clock[0] += dt.timedelta(minutes=minutes)
        events.append((clock[0], {"task": task, "state": end}))
    monkeypatch.setattr(sprint, "events", lambda root, s, at=None: [{"kind": "state", "time": t.strftime("%Y-%m-%dT%H:%M:%SZ"), **e} for t, e in events] if s == sid else [])
    (root / sprint.DIR).mkdir(parents=True, exist_ok=True)
    (root / sprint.DIR / f"{sid}.jsonl").write_text("")


@pytest.fixture
def root(repo):  # noqa: F811
    return repo


def test_too_few_tasks_say_unknown_and_give_no_sum(root, monkeypatch):
    past(root, monkeypatch, *[(f"T{n}", "codex", 10, "checking") for n in range(4)])
    said = workload.estimate(root, load_config(root), write(root, "new", ("A", "codex", 60)), NOW)
    assert "codex  unknown" in said and "together, one after another: unknown, because 1 of them is" in said and "4 finished attempts so far" in said


def test_ranges_come_from_finished_attempts_only(root, monkeypatch):
    past(root, monkeypatch, *[(f"T{n}", "codex", 10 + n, "checking") for n in range(11)], ("T0", "codex", 15, "checking"), ("X", "codex", 500, "failed"),
         ("Y", "antigravity", 300, "checking"))
    cfg = load_config(root)
    h = workload.history(root, cfg)
    assert len(h["codex"]["minutes"]) == 12 and max(h["codex"]["minutes"]) == 20 and (h["codex"]["tasks"], h["codex"]["again"]) == (11, 1)
    said = workload.estimate(root, cfg, write(root, "new", ("A", "codex", 60), ("B", "codex", 12)), NOW)
    assert "11 min to 19 min" in said and "22 min to 38 min" in said and "1 of 11 tasks needed more than one" in said and "tokens unknown" in said
    assert said.count("shorter than some earlier tasks took") == 1 and "At most 2 run at once" in said and "You choose" in said


def test_the_brief_tells_the_agent_only_when_there_is_enough(root, monkeypatch):
    cfg = load_config(root)
    past(root, monkeypatch, *[(f"T{n}", "codex", 10, "checking") for n in range(5)])
    assert "10 min each (5 attempts)" in workload.for_brief(root, cfg, "codex")
    assert workload.for_brief(root, cfg, "gemini") is None and workload.for_brief(root, cfg, "generic") is None


def test_the_command(cli, root):  # noqa: F811
    write(root, "new", ("A", "codex", 60))
    code, out, err = cli("sprint", "estimate", "new")
    assert code == 0 and "new: 1 task left" in out and "codex  unknown" in out, err
    assert json.dumps(out) and not (root / sprint.DIR / "new.jsonl").exists()  # it only reads


def test_a_broken_ledger_estimates_nothing(root):
    (root / sprint.DIR).mkdir(parents=True, exist_ok=True)
    (root / sprint.DIR / "bad.jsonl").write_text('{"kind": "state"}\nnope\n')
    assert workload.history(root, load_config(root)) == {}
