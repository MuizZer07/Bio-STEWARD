"""Read-only status for local coworker policy and live sprint providers."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import psutil

from . import blackouts, delegation, sprint
from .ledger import Ledger, LedgerError
from .models import load_config


def _live(event: dict) -> psutil.Process | None:
    pid, created = event.get("pid"), event.get("pid_created")
    if type(pid) is not int or pid <= 0 or not isinstance(created, (float, int)):
        return None
    try:
        process = psutil.Process(pid)
        if process.create_time() == created and process.status() != psutil.STATUS_ZOMBIE:
            return process
    except psutil.Error:
        pass
    return None


def _live_provider(event: dict, supervisor: dict) -> bool:
    process, parent = _live(event), _live(supervisor)
    try:
        return bool(process and parent and process.ppid() == parent.pid)
    except psutil.Error:
        return False


def _verified_entries(ledger: Ledger) -> list[dict]:
    checked = ledger.read_checked()
    genesis = checked.entries[0] if checked.entries else {}
    if (checked.errors or checked.torn_tail or genesis and
            (genesis.get("kind"), genesis.get("ledger"), genesis.get("repo_id")) !=
            ("genesis", ledger.name, ledger.repo_id)):
        raise ValueError("the project ledger could not be verified")
    return checked.entries


def _active(root: Path, cfg) -> list[dict]:
    folder = root / sprint.DIR
    if folder.is_symlink() or folder.parent.is_symlink():
        raise ValueError("the sprint folder is reached through a link")
    if not folder.is_dir():
        return []
    runs = sprint._run_ledger(root, cfg)
    if not runs.path.is_file() and not runs.path.is_symlink():
        return []
    providers, supervisors = {}, {}
    for event in _verified_entries(runs):
        run = event.get("run")
        if event["kind"] == "provider_started":
            providers[run] = event
        elif event["kind"] == "started":
            supervisors[run] = event
        elif event["kind"] in ("outcome", "interrupted"):
            providers.pop(run, None)
            supervisors.pop(run, None)
    rows = []
    for plan in folder.glob("*.toml"):
        sid = plan.stem
        if plan.is_symlink() or not sprint.SPRINT_ID.fullmatch(sid):
            continue
        sf, _ = sprint.validate_file(plan)
        if sf is None or sf.sprint.id != sid:
            continue
        ledger = Ledger(sprint.ledger_path(root, sid), "sprint", cfg.steward.repo_id, base=root)
        for task, state in sprint.states(sf, _verified_entries(ledger)).items():
            run = state.get("run")
            provider = providers.get(run)
            supervisor = supervisors.get(run)
            if (state["state"] in ("running", "paused") and provider and supervisor
                    and supervisor.get("label") == f"sprint:{sid}:{task}"
                    and provider.get("agent") == state.get("agent") and provider["agent"] in delegation.AGENTS
                    and _live_provider(provider, supervisor)):
                rows.append({"sprint": sid, "task": task, "agent": provider["agent"], "run": run,
                             "model": state.get("model"), "state": state["state"], "started": provider["started"]})
    return sorted(rows, key=lambda row: (row["started"], row["run"]), reverse=True)


def document(root: Path | None, now: dt.datetime) -> dict:
    policy = blackouts.snapshot(now)
    observed, active, notes = {}, [], []
    if root is not None and (root / "steward.toml").is_file():
        try:
            cfg = load_config(root)
        except (OSError, ValueError, RecursionError):
            notes.append("Project observations unavailable. Check steward.toml.")
        else:
            try:
                if (root / delegation.LEDGER).is_symlink():
                    raise ValueError("the observation ledger is a link")
                observed = {row["agent"]: row for row in delegation.status(root, cfg, now)["agents"]}
            except (OSError, ValueError):
                notes.append("Project observations unavailable. Check the agent observation ledger.")
            try:
                main, _ = sprint.serial_scope(root)
                active = _active(main, cfg if main == root else load_config(main))
            except (OSError, ValueError, LedgerError, RecursionError):
                notes.insert(0, "Active sprint attempts unavailable. Check the project run and sprint ledgers.")
    agents = []
    for agent in dict.fromkeys((*policy, *delegation.ORDER)):
        obs = observed.get(agent, {})
        agents.append({"agent": agent, "policy_state": policy.get(agent, {}).get("state", "AVAILABLE"),
                       "installed": obs["installed"] if obs else delegation.locate(agent)[1] is not None,
                       "observed_state": obs.get("state"), "observed_until": obs.get("until")})
    return {"as_of": now.isoformat(), "scope": blackouts.SCOPE, "blackouts": list(policy.values()),
            "active": active, "agents": agents, "notes": notes}


POLICY_WORDS = {"BLACKOUT": "blocked by a blackout", "RECOVERY_PENDING": "blocked until resumed",
                "AVAILABLE": "not blocked"}


def show(doc: dict) -> None:
    print(f"Coworker availability on this machine, as of {blackouts.local_time(doc['as_of'])}")
    if not doc["blackouts"]:
        print("No open blackouts.")
    for row in doc["blackouts"]:
        print(f"  {blackouts.describe(row)}")
    print("Workers:")
    for agent in doc["agents"]:
        observed = agent["observed_state"]
        if observed is None:
            observed = "installed" if agent["installed"] else "missing"
        until = f" until {blackouts.local_time(agent['observed_until'])}" if agent["observed_until"] else ""
        policy = POLICY_WORDS.get(agent["policy_state"], agent["policy_state"].lower())
        print(f"  {agent['agent']}: {policy}; last observed {observed.replace('_', ' ')}{until}")
    if doc["active"]:
        print("Running now:")
    for attempt in doc["active"]:
        print(f"  {attempt['agent']} on {attempt['sprint']}/{attempt['task']} ({attempt['state']}) "
              f"since {blackouts.local_time(attempt['started'])}")
    for note in doc["notes"]:
        print(note)
