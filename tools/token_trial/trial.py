"""Quality and savings trial for the 1.3 token work (DESIGN_token_optimization_v1.3 §5, §6.3). Python 3.11+, stdlib.

    python tools/token_trial/trial.py setup    --out DIR
    python tools/token_trial/trial.py run      --out DIR --agent claude|codex|antigravity|fake --arm C|O --task ID [--repeat N]
    python tools/token_trial/trial.py report   --out DIR [--format text|json]
    python tools/token_trial/trial.py plan     --out DIR [--agents claude,codex] [--repeat 1] [--rounds N]
    python tools/token_trial/trial.py selftest --out DIR

Arms: C = bio-steward 1.2.0 from PyPI with the RTK paragraph removed from its using-steward skill; O = this checkout,
built as a wheel. Agents run headless through their own CLI on the owner's plan (no API keys); never in CI.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASKS = HERE / "tasks"
CHECKOUT = HERE.parents[1]
ARMS = ("C", "O")
AGENTS = ("claude", "codex", "antigravity", "fake")
C_VERSION = "1.2.0"
RTK_START = "- **Optional, routine output only:**"
RTK_END = "claim no savings."
CLAUDE_TOOLS = ["Read", "Glob", "Grep", "Edit", "Write", "Bash"]
SKILL_DIRS = {"claude": ".claude/skills", "codex": ".agents/skills", "antigravity": ".agents/skills",
              "fake": ".claude/skills"}
AGY_MODEL = "gemini-4-neon-high"
# Antigravity headless denies every tool and command not allowed beforehand. The trial gives it the reach the other
# agents have (Claude: Bash and the file tools; Codex: workspace-write): any command, inside --sandbox, and the file
# tools. The same settings in both arms.
AGY_SETTINGS = {"permissions": {"allow": ["command(*)", *(f"{t}(*)" for t in (
    "read_file", "view_file", "list_dir", "find_by_name", "grep_search", "write_file", "create_file", "edit_file",
    "replace_file_content", "multi_replace_file_content"))]}}
# A run that hits the provider's quota measures nothing about the arms: it is discarded and retried after the reset.
QUOTA_WORDS = ("429", "RESOURCE_EXHAUSTED", "quota", "rate limit", "Rate limit")
AGY_MIN_LEFT = 10  # percent of the five-hour or weekly limit below which no new run starts
# Variables a parent Claude Code session sets; a nested headless run must not inherit them.
PARENT_SESSION_VARS = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT")


# ----------------------------------------------------------------------------------------------------------- helpers
def now() -> datetime:
    return datetime.now(timezone.utc)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def sh(argv, cwd=None, env=None, check=True, timeout=None) -> subprocess.CompletedProcess:
    p = subprocess.run([str(a) for a in argv], cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if check and p.returncode != 0:
        raise SystemExit(f"command failed ({p.returncode}): {' '.join(map(str, argv))}\n{p.stdout}\n{p.stderr}")
    return p


def task_ids() -> list[str]:
    return sorted(p.name for p in TASKS.iterdir() if (p / "prompt.md").is_file())


def load_arms(out: Path) -> dict:
    path = out / "arms.json"
    if not path.is_file():
        raise SystemExit(f"{path} missing: run `trial.py setup --out {out}` first")
    return json.loads(path.read_text())


def arm_bin(out: Path, arm: str) -> Path:
    return out / "arms" / arm / "bin"


def remove_rtk(text: str) -> tuple[str, bool]:
    """Drop the optional RTK paragraph of the 1.2.0 using-steward skill: from the line starting RTK_START through the
    line ending RTK_END. Returns the text and whether the paragraph was found."""
    lines = text.splitlines(keepends=True)
    start = next((i for i, l in enumerate(lines) if l.lstrip().startswith(RTK_START)), None)
    if start is None:
        return text, False
    end = next((i for i in range(start, len(lines)) if lines[i].rstrip().endswith(RTK_END)), None)
    if end is None:
        return text, False
    return "".join(lines[:start] + lines[end + 1:]), True


def has_rtk(text: str) -> bool:
    return RTK_START in text or "RTK" in text


# ------------------------------------------------------------------------------------------------------------- setup
def install_skills(steward: Path, repo: Path, skills_dir: str, arm: str) -> dict:
    """steward init with the arm's own steward: its skills and AGENTS block; for C, the RTK paragraph removed."""
    p = sh([steward, "init", "--skills", skills_dir, "--agents-md", "--no-prompt"], cwd=repo, check=False)
    if p.returncode != 0:
        raise SystemExit(f"steward init failed in {repo}:\n{p.stdout}\n{p.stderr}")
    skill = repo / skills_dir / "using-steward" / "SKILL.md"
    if not skill.is_file():
        raise SystemExit(f"{skill} missing after steward init")
    text = skill.read_text()
    removed = False
    if arm == "C":
        text, removed = remove_rtk(text)
        if not removed:
            raise SystemExit(f"arm C: the RTK paragraph was not found in {skill}; the 1.2.0 skill changed?")
        skill.write_text(text)
    rtk_left = has_rtk(text)
    if rtk_left:
        raise SystemExit(f"arm {arm}: RTK guidance still present in {skill}")
    return {"skill_sha256": sha256(skill), "agents_md_sha256": sha256(repo / "AGENTS.md"),
            "rtk_paragraph_removed": removed, "rtk_present": rtk_left}


def cmd_setup(a) -> int:
    out = a.out.resolve()
    arms = out / "arms"
    if arms.exists():
        shutil.rmtree(arms)
    arms.mkdir(parents=True)
    uv = shutil.which("uv") or sys.exit("uv not found on PATH")
    py = a.python or sys.executable
    info: dict = {"created": now().isoformat(timespec="seconds"), "python": py, "arms": {}}

    sh([uv, "venv", "-q", "--python", py, arms / "C"])
    sh([uv, "pip", "install", "-q", "--python", arms / "C" / "bin" / "python", f"bio-steward=={C_VERSION}"])

    wheel_dir = arms / "wheel"
    sh([uv, "build", "--wheel", "--out-dir", wheel_dir], cwd=CHECKOUT)
    wheels = sorted(wheel_dir.glob("*.whl"))
    if len(wheels) != 1:
        raise SystemExit(f"expected one wheel in {wheel_dir}, found {len(wheels)}")
    sh([uv, "venv", "-q", "--python", py, arms / "O"])
    sh([uv, "pip", "install", "-q", "--python", arms / "O" / "bin" / "python", wheels[0]])

    head = sh(["git", "rev-parse", "HEAD"], cwd=CHECKOUT, check=False).stdout.strip()
    dirty = sh(["git", "status", "--porcelain", "--", "src", "skills", "pyproject.toml"], cwd=CHECKOUT,
               check=False).stdout.strip()
    for arm in ARMS:
        steward = arm_bin(out, arm) / "steward"
        version = sh([steward, "--version"]).stdout.strip()
        with tempfile.TemporaryDirectory() as tmp:  # probe the guidance each arm installs
            probe = Path(tmp)
            skills = install_skills(steward, probe, ".claude/skills", arm)
        # 1.3 commands present? (the checkout's version string may not be bumped yet, so probe the commands)
        probes = {"outline": [steward, "outline", "--help"], "tokens profile": [steward, "tokens", "profile", "--help"]}
        has = {name: sh(argv, check=False).returncode == 0 for name, argv in probes.items()}
        if arm == "O" and not all(has.values()):
            raise SystemExit(f"arm O lacks 1.3 commands: {has}")
        entry = {"steward": str(steward), "version": version, "commands_1_3": has, **skills}
        if arm == "C":
            entry["source"] = f"PyPI bio-steward=={C_VERSION}"
        else:
            entry.update(source="this checkout, built as a wheel", wheel=wheels[0].name,
                         wheel_sha256=sha256(wheels[0]), commit=head, src_dirty=bool(dirty))
        info["arms"][arm] = entry

    measure = out / "measure"  # an empty steward project, so token reports read only the logs given
    if measure.exists():
        shutil.rmtree(measure)
    measure.mkdir()
    sh([arm_bin(out, "O") / "steward", "init", "--no-prompt"], cwd=measure)
    info["measure"] = str(measure)
    (out / "arms.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info, indent=2))
    return 0


# --------------------------------------------------------------------------------------------------------------- run
def copy_fixture(task: str, repo: Path) -> None:
    """The task's fixture, then its seed step if it has one: a seed that this repository's own checks would refuse
    if committed (W1's conflict markers, R-61) is applied to each run's copy only."""
    shutil.copytree(TASKS / task / "repo", repo, ignore=shutil.ignore_patterns("__pycache__", ".steward", "build", ".git"))
    if (TASKS / task / "seed.py").is_file():
        sh([sys.executable, TASKS / task / "seed.py", "--repo", repo])


def prepare_repo(out: Path, run_dir: Path, task: str, agent: str, arm: str) -> tuple[Path, dict]:
    repo = run_dir / "repo"
    copy_fixture(task, repo)
    git = ["git", "-c", "user.name=trial", "-c", "user.email=trial@localhost", "-c", "commit.gpgsign=false"]
    sh(["git", "init", "-q", "-b", "main"], cwd=repo)
    sh(["git", "config", "core.excludesFile", os.devnull], cwd=repo)  # the user's global ignores do not apply
    sh(["git", "add", "-A"], cwd=repo)
    sh([*git, "commit", "-q", "-m", f"fixture {task}"], cwd=repo)
    skills = install_skills(arm_bin(out, arm) / "steward", repo, SKILL_DIRS[agent], arm)
    sh(["git", "add", "-A"], cwd=repo)
    sh([*git, "commit", "-q", "-m", f"steward init (arm {arm})"], cwd=repo)
    return repo, skills


def agent_env(out: Path, arm: str) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in PARENT_SESSION_VARS}
    bin_dir = arm_bin(out, arm)
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    env["VIRTUAL_ENV"] = str(bin_dir.parent)
    env.pop("PYTHONHOME", None)
    return env


def agent_argv(agent: str, repo: Path, prompt: str, model: str | None, task: str, broken: bool) -> list[str]:
    if agent == "claude":
        argv = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
                "--permission-mode", "acceptEdits"]
        argv += ["--model", model] if model else []
        return argv + ["--allowedTools", *CLAUDE_TOOLS]
    if agent == "codex":
        return ["codex", "exec", "-s", "workspace-write", "--skip-git-repo-check", "--json", "-C", str(repo),
                *(["-m", model] if model else []), prompt]
    if agent == "antigravity":
        return [agy_path(), "-p", prompt, "--output-format", "stream-json", "--model", model or AGY_MODEL, "--sandbox",
                "--settings", str(repo.parent / "agy-settings.json")]
    return [sys.executable, str(TASKS / task / "solve.py"), "--repo", str(repo), *(["--broken"] if broken else [])]


def agy_path() -> str:
    return shutil.which("agy") or str(Path.home() / ".gemini" / "bin" / "agy")


class QuotaHit(Exception):
    """The provider refused for quota: the run is discarded, not counted."""


def agy_quota() -> list[dict]:
    """`agy usage`: one row per limit, with the percent left and when it resets (empty when unreadable)."""
    p = sh([agy_path(), "usage"], check=False, timeout=120)
    rows = []
    for line in p.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 4 and parts[2].rstrip("%").isdigit():
            rows.append({"models": parts[0], "limit": parts[1], "left": int(parts[2].rstrip("%")), "reset": parts[3]})
    return rows


def agy_wait(model: str | None = None, out=print) -> None:
    """Sleep until the limits of the model family the trial uses leave room for a run."""
    family = "Gemini" if (model or AGY_MODEL).startswith("gemini") else "Claude and GPT"
    while True:
        low = [r for r in agy_quota() if r["models"].startswith(family) and r["left"] < AGY_MIN_LEFT]
        if not low:
            return
        resets = []
        for r in low:
            try:
                resets.append(datetime.fromisoformat(r["reset"].replace("Z", "+00:00")))
            except ValueError:
                pass
        until = max(resets) if resets else None
        wait = max(300.0, (until - now()).total_seconds() + 120) if until and until.year > 1970 else 1800.0
        lows = ", ".join(f"{r['limit']} {r['left']}% left" for r in low)
        out(f"antigravity: {lows}; waiting "
            f"{round(wait / 60)} min (until {until.isoformat(timespec='minutes') if until else 'unknown'})", flush=True)
        time.sleep(wait)


def quota_refused(run_dir: Path, agent: str) -> bool:
    if agent != "antigravity":
        return False
    result = next((r.get("result") for r in jsonl(run_dir / "agent.stdout") if r.get("event") == "result"), None)
    if result is not None and result.get("status") == "SUCCESS":
        return False
    text = (run_dir / "agent.stderr").read_text(errors="replace")[-4000:] + json.dumps(result or {})
    return any(w in text for w in QUOTA_WORDS)


def launch(argv: list[str], repo: Path, env: dict, timeout: float, stdout: Path, stderr: Path) -> tuple[int, bool]:
    with open(stdout, "wb") as so, open(stderr, "wb") as se:
        proc = subprocess.Popen(argv, cwd=repo, env=env, stdin=subprocess.DEVNULL, stdout=so, stderr=se,
                                start_new_session=True)
        try:
            return proc.wait(timeout=timeout), False
        except subprocess.TimeoutExpired:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(proc.pid, sig)
                except ProcessLookupError:
                    break
                try:
                    proc.wait(timeout=10)
                    break
                except subprocess.TimeoutExpired:
                    continue
            return proc.returncode if proc.returncode is not None else -9, True


def jsonl(path: Path):
    try:
        with open(path, errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if line.startswith("{"):
                    try:
                        yield json.loads(line)
                    except ValueError:
                        continue
    except OSError:
        return


def claude_slug(path: Path) -> str:
    """Claude Code's project folder name: every character outside [A-Za-z0-9] becomes '-' (so '/' and '.' do)."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def claude_home() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def stdout_session(stdout: Path, agent: str) -> str | None:
    for row in jsonl(stdout):
        if agent == "claude" and row.get("session_id"):
            return str(row["session_id"])
        if agent == "codex" and row.get("type") == "thread.started" and row.get("thread_id"):
            return str(row["thread_id"])
    return None


def mentions_cwd(path: Path, repo: str, limit: int = 50) -> bool:
    for i, row in enumerate(jsonl(path)):
        if i >= limit:
            break
        cwd = row.get("cwd") or (row.get("payload") or {}).get("cwd") if isinstance(row, dict) else None
        if cwd and os.path.realpath(cwd) == repo:
            return True
    return False


def find_claude_logs(repo: Path, started: float, session: str | None, home: Path | None = None) -> list[Path]:
    """The session transcript (and any files in its own sub-folder): by session id from the stream, else the newest
    transcript in the repo's project folder modified after the start, else any transcript that names the repo."""
    projects = (home or claude_home()) / "projects"
    real = os.path.realpath(repo)
    main: Path | None = None
    if session:
        hits = sorted(projects.glob(f"*/{session}.jsonl"))
        main = hits[0] if hits else None
    if main is None:
        folder = projects / claude_slug(Path(real))
        cands = [p for p in folder.glob("*.jsonl") if p.stat().st_mtime >= started - 1]
        main = max(cands, key=lambda p: p.stat().st_mtime) if cands else None
    if main is None:
        cands = [p for p in projects.glob("*/*.jsonl") if p.stat().st_mtime >= started - 1 and mentions_cwd(p, real)]
        main = max(cands, key=lambda p: p.stat().st_mtime) if cands else None
    if main is None:
        return []
    extra = sorted(p for p in (main.parent / main.stem).rglob("*.jsonl")) if (main.parent / main.stem).is_dir() else []
    return [main, *extra]


def find_codex_logs(repo: Path, started: float, session: str | None, home: Path | None = None) -> list[Path]:
    """The rollout file: by thread id from the stream, else the newest rollout modified after the start whose
    session_meta cwd is the repo."""
    root = (home or codex_home()) / "sessions"
    real = os.path.realpath(repo)
    cands = [p for p in root.rglob("rollout-*.jsonl") if p.stat().st_mtime >= started - 1]
    if session:
        by_id = [p for p in cands if session in p.name]
        if by_id:
            return [max(by_id, key=lambda p: p.stat().st_mtime)]
    for p in sorted(cands, key=lambda p: p.stat().st_mtime, reverse=True):
        meta = next((r for r in jsonl(p) if r.get("type") == "session_meta"), None)
        cwd = ((meta or {}).get("payload") or {}).get("cwd")
        if cwd and os.path.realpath(cwd) == real:
            return [p]
    return []


def measure(out: Path, agent: str, logs: list[Path]) -> tuple[dict | None, dict | None, list[str], list[str]]:
    """Provider-reported usage and the profile by category, read by the O arm's steward from the copied logs."""
    issues: list[str] = []
    if not logs:
        return None, None, [], ["no agent log found"]
    steward = arm_bin(out, "O") / "steward"
    flags = [x for log in logs for x in (f"--{agent}", str(log))]
    cwd = out / "measure"
    usage, models = None, []
    rep = sh([steward, "tokens", "report", *flags, "--format", "json"], cwd=cwd, check=False)
    try:
        doc = json.loads(rep.stdout)
        task = next((t for t in doc.get("tasks", []) if t.get("task") == "all activity"), None) or doc["tasks"][0]
        rows = task.get("models") or []
        models = sorted({m.get("model") for m in rows if m.get("model")})
        if rows:
            def total(key):
                vals = [m.get(key) for m in rows]
                return None if any(v is None for v in vals) else sum(vals)
            usage = {"input": total("input"), "cached_input": total("cache_read"), "output": total("output"),
                     "tokens": task.get("tokens"), "cache_write": total("cache_write"), "source": "tokens report"}
        issues += [str(i) for i in task.get("issues", [])] + [str(i) for i in doc.get("issues", [])]
    except (ValueError, KeyError, IndexError, TypeError):
        issues.append(f"tokens report unreadable (exit {rep.returncode})")
    profile = None
    prof = sh([steward, "tokens", "profile", *flags, "--format", "json"], cwd=cwd, check=False)
    try:
        pdoc = json.loads(prof.stdout)
        profile = {"by_category": pdoc.get("by_category"), "agents": pdoc.get("agents"),
                   "rereads": len(pdoc.get("rereads") or [])}
        if usage is None and pdoc.get("agents"):
            ag = pdoc["agents"]
            usage = {"input": sum(x.get("input") or 0 for x in ag), "cached_input": sum(x.get("cached_input") or 0
                     for x in ag), "output": sum(x.get("output") or 0 for x in ag),
                     "tokens": sum(x.get("tokens") or 0 for x in ag), "source": "tokens profile"}
    except (ValueError, TypeError):
        issues.append(f"tokens profile unreadable (exit {prof.returncode})")
    return usage, profile, models, issues


def stream_facts(stdout: Path, agent: str) -> dict:
    """Cross-checks from the agent's own event stream (not the measurement): turns and the stream's usage."""
    facts: dict = {}
    if agent == "antigravity":
        steps, commands = 0, 0
        for row in jsonl(stdout):
            su = row.get("step_update") or {}
            if row.get("event") == "step_update" and su.get("state") == "DONE":
                if su.get("step_type") == "agent_response":
                    steps += 1  # comparable to the other agents' turns: one model call each
                elif su.get("tool_name") == "run_command":
                    commands += 1
            if row.get("event") == "result":
                res = row.get("result") or {}
                facts = {"stream_usage": res.get("usage"), "status": res.get("status"),
                         "num_turns": res.get("num_turns")}
        facts.update(turns=steps, commands=commands)
    elif agent == "claude":
        for row in jsonl(stdout):
            if row.get("type") == "result":
                facts = {"turns": row.get("num_turns"), "stream_usage": row.get("usage"),
                         "is_error": row.get("is_error"), "subtype": row.get("subtype")}
    elif agent == "codex":
        turns, usage = 0, {}
        for row in jsonl(stdout):
            if row.get("type") == "turn.completed":
                turns += 1
                for k, v in (row.get("usage") or {}).items():
                    if isinstance(v, int):
                        usage[k] = usage.get(k, 0) + v
            if row.get("type") == "item.completed" and (row.get("item") or {}).get("type") == "command_execution":
                facts["commands"] = facts.get("commands", 0) + 1
        facts.update(turns=turns, stream_usage=usage or None)
    return facts


def agy_usage(stdout: Path) -> tuple[dict | None, list[str], str | None]:
    """Antigravity keeps no transcript `steward tokens report` reads: its stream's result event is the provider's
    count. Its input_tokens exclude cache reads, so input = input_tokens + cache_read_tokens, as in tokens report;
    output_tokens include thinking."""
    model, session, usage = None, None, None
    for row in jsonl(stdout):
        if row.get("event") == "init":
            model = (row.get("init") or {}).get("model")
            session = row.get("conversation_id")
        if row.get("event") == "result":
            u = (row.get("result") or {}).get("usage") or {}
            if all(isinstance(u.get(k), int) for k in ("input_tokens", "output_tokens", "cache_read_tokens")):
                inp = u["input_tokens"] + u["cache_read_tokens"]
                usage = {"input": inp, "cached_input": u["cache_read_tokens"], "output": u["output_tokens"],
                         "tokens": inp + u["output_tokens"], "thinking": u.get("thinking_tokens"),
                         "provider_total": u.get("total_tokens"), "source": "stream result"}
    return usage, [model] if model else [], session


def grade(task: str, repo: Path, steward: Path) -> dict:
    p = sh([sys.executable, TASKS / task / "grade.py", "--repo", repo, "--fixture", TASKS / task / "repo",
            "--steward", steward], check=False, timeout=900)
    try:
        g = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"pass": False, "seeded_found": False, "evidence_ok": False,
                "notes": [f"grader crashed (exit {p.returncode}): {p.stderr.strip()[-400:]}"]}
    g["pass"] = bool(g.get("pass")) and p.returncode == 0
    return g


def run_one(out: Path, agent: str, arm: str, task: str, *, model=None, timeout=1800.0, broken=False,
            label: str | None = None, runs: Path | None = None) -> dict:
    load_arms(out)
    if task not in task_ids():
        raise SystemExit(f"unknown task {task}; tasks: {', '.join(task_ids())}")
    runs = runs or out / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    cell = f"{agent}-{arm}-{task}"
    repeat = 1 + sum(1 for r in runs.glob(f"{cell}-r*/result.json")
                     if json.loads(r.read_text()).get("broken", False) == broken)
    stamp = now().strftime("%Y%m%dT%H%M%S")
    run_id = f"{cell}-r{repeat}{'-broken' if broken else ''}-{stamp}"
    run_dir = runs / run_id
    run_dir.mkdir()
    repo, skills = prepare_repo(out, run_dir, task, agent, arm)
    prompt = (TASKS / task / "prompt.md").read_text().strip()
    argv = agent_argv(agent, repo, prompt, model, task, broken)
    if agent == "antigravity":
        (run_dir / "agy-settings.json").write_text(json.dumps(AGY_SETTINGS, indent=1) + "\n")
    if agent != "fake" and shutil.which(argv[0]) is None:
        raise SystemExit(f"{argv[0]} not found on PATH")
    env = agent_env(out, arm)
    cli_version = None
    if agent not in ("fake", "antigravity"):  # agy has no --version; its model is in the stream's init event
        cli_version = sh([argv[0], "--version"], env=env, check=False).stdout.strip() or None
    (run_dir / "argv.json").write_text(json.dumps(argv, indent=1) + "\n")

    started = now()
    t0 = time.time()
    code, timed_out = launch(argv, repo, env, timeout, run_dir / "agent.stdout", run_dir / "agent.stderr")
    wall = round(time.time() - t0, 1)
    if quota_refused(run_dir, agent):
        shutil.rmtree(run_dir)
        raise QuotaHit(f"{run_id}: the provider refused for quota; discarded")

    logs: list[Path] = []
    session = None
    if agent in ("claude", "codex"):
        session = stdout_session(run_dir / "agent.stdout", agent)
        found = (find_claude_logs if agent == "claude" else find_codex_logs)(repo, t0, session)
        for i, src in enumerate(found):
            dst = run_dir / ("session.jsonl" if i == 0 else f"session-extra-{i}.jsonl")
            shutil.copy2(src, dst)
            logs.append(dst)
        (run_dir / "log_sources.json").write_text(json.dumps([str(p) for p in found], indent=1) + "\n")
    if agent == "antigravity":
        usage, models, session = agy_usage(run_dir / "agent.stdout")
        profile, issues = None, ([] if usage else ["no usage in the stream's result event"])
    elif agent != "fake":
        usage, profile, models, issues = measure(out, agent, logs)
    else:
        usage, profile, models, issues = None, None, [], []

    g = grade(task, repo, arm_bin(out, "O") / "steward")
    result = {
        "run_id": run_id, "agent": agent, "arm": arm, "task": task, "repeat": repeat, "broken": broken,
        "label": label, "model": ", ".join(models) or None, "model_requested": model, "agent_cli": cli_version,
        "session": session, "started": started.isoformat(timespec="seconds"), "wall_s": wall, "exit_code": code,
        "timed_out": timed_out, "grade": g, "usage": usage,
        "profile": {"by_category": profile.get("by_category"), "rereads": profile.get("rereads")} if profile else None,
        "stream": stream_facts(run_dir / "agent.stdout", agent), "measure_issues": issues,
        "arm_setup": skills, "logs": [p.name for p in logs],
    }
    (run_dir / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def cmd_run(a) -> int:
    out = a.out.resolve()
    if a.agent != "fake" and a.fake_broken:
        raise SystemExit("--fake-broken applies to the fake agent only")
    done = 0
    while done < a.repeat:
        if a.agent == "antigravity":
            agy_wait(a.model)
        try:
            r = run_one(out, a.agent, a.arm, a.task, model=a.model, timeout=a.timeout, broken=a.fake_broken)
        except QuotaHit as e:
            print(e, flush=True)
            time.sleep(600)  # agy_wait decides how long once the limit shows
            continue
        done += 1
        g = r["grade"]
        tok = (r["usage"] or {}).get("tokens")
        print(f"{r['run_id']}: pass={g.get('pass')} seeded={g.get('seeded_found')} evidence={g.get('evidence_ok')} "
              f"tokens={tok if tok is not None else 'n/a'} wall={r['wall_s']}s exit={r['exit_code']}"
              + (" TIMEOUT" if r["timed_out"] else "") + (f"  notes: {'; '.join(g['notes'])}" if g.get("notes") else ""))
    return 0


# ------------------------------------------------------------------------------------------------------------ report
def load_results(runs: Path) -> list[dict]:
    rows = []
    for p in sorted(runs.glob("*/result.json")):
        r = json.loads(p.read_text())
        if not r.get("broken"):
            rows.append(r)
    return rows


def cell_stats(runs: list[dict]) -> dict:
    tokens = [(r.get("usage") or {}).get("tokens") for r in runs]
    uncached = [None if not r.get("usage") or r["usage"].get("input") is None or r["usage"].get("cached_input") is None
                else r["usage"]["input"] - r["usage"]["cached_input"] for r in runs]
    verified = sum(1 for r in runs if r["grade"].get("pass"))
    known = all(t is not None for t in tokens) and bool(runs)
    total = sum(tokens) if known else None
    unc_total = sum(uncached) if known and all(u is not None for u in uncached) else None
    ev = [r["grade"].get("evidence_ok") for r in runs]
    return {
        "attempts": len(runs), "verified": verified,
        "tokens_total": total, "tokens_unknown": sum(1 for t in tokens if t is None),
        "tokens_per_verified": round(total / verified) if total is not None and verified else None,
        "uncached_per_verified": round(unc_total / verified) if unc_total is not None and verified else None,
        "seeded_found": sum(1 for r in runs if r["grade"].get("seeded_found")),
        "evidence_ok": sum(1 for e in ev if e is True), "evidence_lost": sum(1 for e in ev if e is False),
        "evidence_na": sum(1 for e in ev if e is None),
        "wall_s": round(sum(r.get("wall_s") or 0 for r in runs), 1),
        "models": sorted({r["model"] for r in runs if r.get("model")}),
    }


def build_report(out: Path, runs: Path | None = None) -> dict:
    results = load_results(runs or out / "runs")
    agents = sorted({r["agent"] for r in results})
    tasks = sorted({r["task"] for r in results})
    cells = {}
    for ag in agents:
        for arm in ARMS:
            for t in tasks:
                runs = [r for r in results if (r["agent"], r["arm"], r["task"]) == (ag, arm, t)]
                if runs:
                    cells[f"{ag}/{arm}/{t}"] = cell_stats(runs)
    per_agent, ratios = {}, {}
    pilot = any(s["attempts"] < 2 for s in cells.values()) if cells else True
    for ag in agents:
        arm_runs = {arm: [r for r in results if r["agent"] == ag and r["arm"] == arm] for arm in ARMS}
        st = {arm: cell_stats(arm_runs[arm]) for arm in ARMS}
        both = all(arm_runs[arm] for arm in ARMS)
        tasks_c = {r["task"] for r in arm_runs["C"]}
        tasks_o = {r["task"] for r in arm_runs["O"]}
        misses = sorted(t for t in tasks_c
                        if any(r["grade"].get("seeded_found") for r in arm_runs["C"] if r["task"] == t)
                        and not any(r["grade"].get("seeded_found") for r in arm_runs["O"] if r["task"] == t))
        if not both or tasks_c != tasks_o:
            g1 = "INSUFFICIENT"
        else:
            g1 = "PASS" if st["O"]["verified"] >= st["C"]["verified"] and not misses else "FAIL"
        lost_o = st["O"]["evidence_lost"]
        g2 = "INSUFFICIENT" if not arm_runs["O"] else ("PASS" if lost_o == 0 else "FAIL")
        tc, to = st["C"]["tokens_per_verified"], st["O"]["tokens_per_verified"]
        ratio = round(to / tc, 3) if tc and to is not None else None
        if ratio is not None:
            ratios[ag] = ratio
        elif tc and st["O"]["verified"] == 0 and st["O"]["tokens_total"] is not None:
            ratios[ag] = float("inf")  # O spent tokens and verified nothing where C verified: worse than any ratio
        per_agent[ag] = {
            "C": st["C"], "O": st["O"], "seeded_missed_by_O": misses, "o_over_c_tokens_per_verified": ratio,
            "gate1_quality": g1, "gate1_detail": f"O verified {st['O']['verified']} vs C {st['C']['verified']}; "
            f"seeded caught by C but missed by O: {', '.join(misses) or 'none'}",
            "gate2_evidence": g2, "gate2_detail": f"O runs with evidence lost: {lost_o}; "
            f"C runs with evidence lost (information): {st['C']['evidence_lost']}",
        }
    real = [ag for ag in agents if ag != "fake"]
    rated = [ratios[ag] for ag in real if ag in ratios]
    if not real or len(rated) < len(real):
        g3 = "INSUFFICIENT"
        g3_detail = "tokens per verified task missing for: " + (", ".join(ag for ag in real if ag not in ratios)
                                                                 or "no real agent")
    else:
        med = statistics.median(rated)
        ok = med <= 0.85 and all(x <= 1.0 for x in rated)
        g3 = "PASS" if ok else "FAIL"
        g3_detail = f"median O/C {med:.3f} (gate <= 0.85; inf = O verified none); per agent " + ", ".join(
            f"{ag} {ratios[ag]:.3f}" for ag in real) + " (each must be <= 1.0)"
    if pilot and g3 != "INSUFFICIENT":
        g3_detail += "; pilot (a cell has fewer than 2 runs): reported, not a gate"
        g3 = f"{g3} (pilot, not a gate)"
    g1_all = [per_agent[ag]["gate1_quality"] for ag in real]
    g2_all = [per_agent[ag]["gate2_evidence"] for ag in real]
    overall = {
        "gate1_quality": "INSUFFICIENT" if not g1_all or "INSUFFICIENT" in g1_all else
        ("PASS" if all(x == "PASS" for x in g1_all) else "FAIL"),
        "gate2_evidence": "INSUFFICIENT" if not g2_all or "INSUFFICIENT" in g2_all else
        ("PASS" if all(x == "PASS" for x in g2_all) else "FAIL"),
        "gate3_savings": g3, "gate3_detail": g3_detail, "pilot": pilot,
        "gate4_footprint": "not measured by this harness (T6 trigger prompts)",
    }
    arms = json.loads((out / "arms.json").read_text()) if (out / "arms.json").is_file() else {}
    return {"schema": "steward.token_trial_report/0.1", "generated": now().isoformat(timespec="seconds"),
            "arms": {k: {x: v.get(x) for x in ("version", "source", "commit", "wheel_sha256")}
                     for k, v in arms.get("arms", {}).items()},
            "runs": len(results), "cells": cells, "agents": per_agent, "gates": overall}


def fmt(v) -> str:
    return "n/a" if v is None else (f"{v:,}" if isinstance(v, int) else str(v))


def print_report(rep: dict) -> None:
    print(f"Token trial report ({rep['runs']} runs)")
    for arm, a in rep["arms"].items():
        print(f"  arm {arm}: {a.get('version')} ({a.get('source')}"
              + (f", commit {str(a.get('commit'))[:10]}, wheel {str(a.get('wheel_sha256'))[:12]}" if arm == "O" else "")
              + ")")
    print()
    head = f"{'agent/arm/task':<20} {'att':>3} {'ok':>3} {'tokens':>12} {'tok/verified':>13} {'uncached/ver':>13} " \
           f"{'seeded':>6} {'evid ok/lost/na':>15} {'wall s':>8}  model"
    print(head)
    print("-" * len(head))
    for key, s in rep["cells"].items():
        print(f"{key:<20} {s['attempts']:>3} {s['verified']:>3} {fmt(s['tokens_total']):>12} "
              f"{fmt(s['tokens_per_verified']):>13} {fmt(s['uncached_per_verified']):>13} {s['seeded_found']:>6} "
              f"{str(s['evidence_ok']) + '/' + str(s['evidence_lost']) + '/' + str(s['evidence_na']):>15} "
              f"{s['wall_s']:>8}  {', '.join(s['models']) or '-'}")
    print()
    for ag, d in rep["agents"].items():
        print(f"{ag}: C {d['C']['verified']}/{d['C']['attempts']} verified, {fmt(d['C']['tokens_per_verified'])} "
              f"tokens per verified; O {d['O']['verified']}/{d['O']['attempts']} verified, "
              f"{fmt(d['O']['tokens_per_verified'])} tokens per verified; O/C {fmt(d['o_over_c_tokens_per_verified'])}")
        print(f"  gate 1 quality:  {d['gate1_quality']}  ({d['gate1_detail']})")
        print(f"  gate 2 evidence: {d['gate2_evidence']}  ({d['gate2_detail']})")
    g = rep["gates"]
    print()
    print(f"Gate 1 quality (every agent):  {g['gate1_quality']}")
    print(f"Gate 2 evidence (every agent): {g['gate2_evidence']}")
    print(f"Gate 3 savings:                {g['gate3_savings']}  ({g['gate3_detail']})")
    print(f"Gate 4 footprint:              {g['gate4_footprint']}")
    print("Fake-agent rows (self-test) carry no usage and never count toward gate 3.")


def cmd_report(a) -> int:
    rep = build_report(a.out.resolve())
    if a.format == "json":
        print(json.dumps(rep, indent=2))
    else:
        print_report(rep)
    return 0


def cmd_plan(a) -> int:
    """The pilot's commands, arm order alternated per task and agent (C first, then O first, ...). With --rounds N,
    N rounds of one run per cell (arm order alternating per round too): runs spread over days, as a quota-limited
    agent's are, meet the same drift in both arms."""
    out = a.out.resolve()
    me = Path(sys.argv[0]).resolve()
    if a.rounds:
        i = 0
        for rnd in range(a.rounds):
            for ag in a.agents.split(","):
                for t in task_ids():
                    order = ARMS if (i + rnd) % 2 == 0 else tuple(reversed(ARMS))
                    i += 1
                    for arm in order:
                        extra = f" --model {a.model}" if a.model else ""
                        print(f"python3 {me} run --out {out} --agent {ag} --arm {arm} --task {t} --repeat 1{extra}")
        return 0
    i = 0
    for ag in a.agents.split(","):
        for t in task_ids():
            order = ARMS if i % 2 == 0 else tuple(reversed(ARMS))
            i += 1
            for arm in order:
                extra = f" --model {a.model}" if a.model else ""
                print(f"python3 {me} run --out {out} --agent {ag} --arm {arm} --task {t} --repeat {a.repeat}{extra}")
    return 0


# ---------------------------------------------------------------------------------------------------------- selftest
def selftest_logs(out: Path) -> list[tuple[str, bool, str]]:
    """Log location and measurement on synthetic Claude and Codex logs (no agent is run)."""
    checks = []
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tmp = Path(tmp)
        repo = tmp / "runs" / "x.y" / "repo"
        repo.mkdir(parents=True)
        real = os.path.realpath(repo)
        t0 = time.time()
        # Claude: session id from the stream, slug folder, and the cwd fallback
        chome = tmp / "claude"
        folder = chome / "projects" / claude_slug(Path(real))
        folder.mkdir(parents=True)
        sid = "11111111-2222-3333-4444-555555555555"
        rows = [
            {"type": "user", "sessionId": sid, "cwd": real, "timestamp": "2026-12-04T10:00:00.000Z",
             "message": {"role": "user", "content": "hi"}},
            {"type": "assistant", "sessionId": sid, "cwd": real, "timestamp": "2026-12-04T10:00:01.000Z",
             "message": {"id": "msg_1", "model": "claude-test-model", "role": "assistant",
                         "content": [{"type": "tool_use", "id": "tu1", "name": "Read",
                                      "input": {"file_path": f"{real}/a.py"}}],
                         "usage": {"input_tokens": 100, "cache_read_input_tokens": 900,
                                   "cache_creation_input_tokens": 0, "output_tokens": 50}}},
            {"type": "user", "sessionId": sid, "cwd": real, "timestamp": "2026-12-04T10:00:02.000Z",
             "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "tu1",
                                                       "content": "x = 1\n" * 40}]}},
            {"type": "assistant", "sessionId": sid, "cwd": real, "timestamp": "2026-12-04T10:00:03.000Z",
             "message": {"id": "msg_2", "model": "claude-test-model", "role": "assistant", "content": [],
                         "usage": {"input_tokens": 20, "cache_read_input_tokens": 1000,
                                   "cache_creation_input_tokens": 30, "output_tokens": 70}}},
        ]
        log = folder / f"{sid}.jsonl"
        log.write_text("".join(json.dumps(r) + "\n" for r in rows))
        stream = tmp / "claude.stdout"
        stream.write_text(json.dumps({"type": "system", "subtype": "init", "session_id": sid}) + "\n")
        got = stdout_session(stream, "claude")
        checks.append(("claude: session id from the stream", got == sid, str(got)))
        checks.append(("claude: log by session id", find_claude_logs(repo, t0, sid, chome) == [log], ""))
        checks.append(("claude: log by slug folder", find_claude_logs(repo, t0, None, chome) == [log], ""))
        other = chome / "projects" / "elsewhere"
        other.mkdir()
        shutil.move(str(log), other / log.name)
        checks.append(("claude: log by cwd fallback",
                       find_claude_logs(repo, t0, None, chome) == [other / log.name], ""))
        usage, profile, models, issues = measure(out, "claude", [other / log.name])
        want = {"input": 2050, "cached_input": 1900, "output": 120, "tokens": 2170}
        checks.append(("claude: usage via steward tokens report",
                       bool(usage) and all(usage.get(k) == v for k, v in want.items()) and models == ["claude-test-model"],
                       f"{usage} {models} {issues}"))
        checks.append(("claude: profile by category", bool(profile and profile.get("by_category")), str(profile)[:200]))
        # Codex: thread id in the file name, and the session_meta cwd fallback
        xhome = tmp / "codex"
        day = xhome / "sessions" / "2026" / "12" / "04"
        day.mkdir(parents=True)
        tid = "0199aaaa-bbbb-7ccc-8ddd-eeeeffff0000"
        crow = [
            {"timestamp": "2026-12-04T10:00:00.000Z", "type": "session_meta", "payload": {"id": tid, "cwd": real}},
            {"timestamp": "2026-12-04T10:00:00.100Z", "type": "turn_context", "payload": {"model": "codex-test-model"}},
            {"timestamp": "2026-12-04T10:00:01.000Z", "type": "event_msg", "payload": {"type": "token_count", "info": {
                "total_token_usage": {"input_tokens": 1000, "cached_input_tokens": 600, "output_tokens": 40,
                                      "reasoning_output_tokens": 10, "total_tokens": 1040},
                "last_token_usage": {"input_tokens": 1000, "cached_input_tokens": 600, "output_tokens": 40,
                                     "reasoning_output_tokens": 10, "total_tokens": 1040}}}},
            {"timestamp": "2026-12-04T10:00:02.000Z", "type": "event_msg", "payload": {"type": "token_count", "info": {
                "total_token_usage": {"input_tokens": 2500, "cached_input_tokens": 1800, "output_tokens": 100,
                                      "reasoning_output_tokens": 20, "total_tokens": 2600},
                "last_token_usage": {"input_tokens": 1500, "cached_input_tokens": 1200, "output_tokens": 60,
                                     "reasoning_output_tokens": 10, "total_tokens": 1560}}}},
        ]
        clog = day / f"rollout-2026-12-04T10-00-00-{tid}.jsonl"
        clog.write_text("".join(json.dumps(r) + "\n" for r in crow))
        decoy = day / "rollout-2026-12-04T10-00-05-0199ffff-0000-7000-8000-000000000000.jsonl"
        decoy.write_text(json.dumps({"type": "session_meta", "payload": {"id": "z", "cwd": "/elsewhere"}}) + "\n")
        cstream = tmp / "codex.stdout"
        cstream.write_text(json.dumps({"type": "thread.started", "thread_id": tid}) + "\n")
        got = stdout_session(cstream, "codex")
        checks.append(("codex: thread id from the stream", got == tid, str(got)))
        checks.append(("codex: log by thread id", find_codex_logs(repo, t0, tid, xhome) == [clog], ""))
        checks.append(("codex: log by session_meta cwd", find_codex_logs(repo, t0, None, xhome) == [clog], ""))
        usage, profile, models, issues = measure(out, "codex", [clog])
        want = {"input": 2500, "cached_input": 1800, "output": 100, "tokens": 2600}
        checks.append(("codex: usage via steward tokens report",
                       bool(usage) and all(usage.get(k) == v for k, v in want.items()) and models == ["codex-test-model"],
                       f"{usage} {models} {issues}"))
    return checks


def selftest_agy(out: Path) -> list[tuple[str, bool, str]]:
    """Antigravity's stream on a synthetic run (the format of agy 2026-12: init, step_update, result)."""
    checks = []
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        run = Path(tmp)
        rows = [{"event": "init", "conversation_id": "c1", "init": {"model": "gemini-4-neon-high"}},
                {"event": "step_update", "step_update": {"state": "DONE", "step_type": "agent_response",
                                                         "usage": {"input_tokens": 100}}},
                {"event": "step_update", "step_update": {"state": "DONE", "step_type": "tool",
                                                         "tool_name": "run_command"}},
                {"event": "step_update", "step_update": {"state": "DONE", "step_type": "agent_response"}},
                {"event": "result", "result": {"status": "SUCCESS", "num_turns": 1, "usage": {
                    "input_tokens": 1000, "output_tokens": 50, "thinking_tokens": 20, "cache_read_tokens": 4000,
                    "total_tokens": 1050}}}]
        (run / "agent.stdout").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        (run / "agent.stderr").write_text("")
        usage, models, session = agy_usage(run / "agent.stdout")
        checks.append(("antigravity: usage from the result, cache reads counted as input",
                       usage == {"input": 5000, "cached_input": 4000, "output": 50, "tokens": 5050, "thinking": 20,
                                 "provider_total": 1050, "source": "stream result"}
                       and models == ["gemini-4-neon-high"] and session == "c1", json.dumps(usage)))
        f = stream_facts(run / "agent.stdout", "antigravity")
        checks.append(("antigravity: turns are model calls (2), commands counted (1)",
                       f["turns"] == 2 and f["commands"] == 1 and f["num_turns"] == 1, json.dumps(f)))
        checks.append(("antigravity: a successful run is not a quota refusal", not quota_refused(run, "antigravity"), ""))
        (run / "agent.stdout").write_text(json.dumps({"event": "init", "conversation_id": "c2"}) + "\n")
        (run / "agent.stderr").write_text("error: 429 RESOURCE_EXHAUSTED: quota exceeded\n")
        checks.append(("antigravity: a 429 without a result is a quota refusal", quota_refused(run, "antigravity"), ""))
        argv = agent_argv("antigravity", run / "repo", "do it", None, "N1", False)
        checks.append(("antigravity: argv headless, sandboxed, session settings beside the repo",
                       argv[1:3] == ["-p", "do it"] and "--sandbox" in argv and "stream-json" in argv
                       and argv[-1] == str(run / "agy-settings.json") and AGY_MODEL in argv, json.dumps(argv)))
    return checks


def selftest_report(out: Path) -> list[tuple[str, bool, str]]:
    """The gate arithmetic on synthetic results of two agents (no agent is run)."""
    checks = []

    def write(runs: Path, agent, arm, task, rep, tokens, ok=True, seeded=True, evidence=True):
        d = runs / f"{agent}-{arm}-{task}-r{rep}"
        d.mkdir(parents=True)
        r = {"run_id": d.name, "agent": agent, "arm": arm, "task": task, "repeat": rep, "broken": False,
             "model": f"{agent}-model", "wall_s": 1.0, "grade": {"pass": ok, "seeded_found": seeded,
                                                                  "evidence_ok": evidence, "notes": []},
             "usage": {"input": tokens - 100, "cached_input": tokens // 2, "output": 100, "tokens": tokens}}
        (d / "result.json").write_text(json.dumps(r))

    with tempfile.TemporaryDirectory(dir=out) as tmp:
        runs = Path(tmp)
        for ag, c, o in (("claude", 1000, 700), ("codex", 2000, 1800)):
            for t in ("N1", "E3"):
                for rep in (1, 2):
                    write(runs, ag, "C", t, rep, c)
                    write(runs, ag, "O", t, rep, o)
        rep = build_report(out, runs)
        g = rep["gates"]
        # claude O/C 0.7, codex 0.9: median 0.8 <= 0.85 and both <= 1
        checks.append(("report: gate 3 PASS on median 0.80", g["gate3_savings"] == "PASS"
                       and rep["agents"]["claude"]["o_over_c_tokens_per_verified"] == 0.7, json.dumps(g)))
        checks.append(("report: gates 1 and 2 PASS", g["gate1_quality"] == "PASS" and g["gate2_evidence"] == "PASS",
                       json.dumps(g)))
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        runs = Path(tmp)
        for ag, c, o in (("claude", 1000, 700), ("codex", 2000, 2100)):
            write(runs, ag, "C", "E3", 1, c)
            write(runs, ag, "O", "E3", 1, o, ok=ag == "claude", seeded=ag == "claude", evidence=ag == "claude")
        rep = build_report(out, runs)
        g = rep["gates"]
        checks.append(("report: O misses a seeded warning -> gate 1 FAIL, gate 2 FAIL",
                       g["gate1_quality"] == "FAIL" and g["gate2_evidence"] == "FAIL"
                       and rep["agents"]["codex"]["seeded_missed_by_O"] == ["E3"], json.dumps(g)))
        checks.append(("report: O verifies none -> savings FAIL, marked pilot (one run per cell)",
                       g["gate3_savings"] == "FAIL (pilot, not a gate)", json.dumps(g)))
    return checks


def cmd_selftest(a) -> int:
    out = a.out.resolve()
    arms = load_arms(out)
    runs = out / "selftest-runs"  # kept apart from out/runs, so a real trial's report never sees fake runs
    if runs.exists():
        shutil.rmtree(runs)
    results = []
    print("arms:", ", ".join(f"{k} = {v['version']} ({v['source']})" for k, v in arms["arms"].items()))
    for task in task_ids():
        if (TASKS / task / "make_fixture.py").is_file():
            p = sh([sys.executable, TASKS / task / "make_fixture.py", "--check"], check=False)
            results.append((f"fixture {task} matches its generator", p.returncode == 0, p.stdout.strip()))
    for task in task_ids():
        for arm in ARMS:
            for broken in (False, True):
                r = run_one(out, "fake", arm, task, broken=broken, timeout=600, runs=runs)
                want = not broken
                ok = r["grade"]["pass"] == want and r["exit_code"] == 0
                results.append((f"{task} arm {arm} {'broken' if broken else 'reference'} -> "
                                f"{'fail' if broken else 'pass'}", ok,
                                f"grade {json.dumps(r['grade'])}"))
                rtk_ok = (r["arm_setup"]["rtk_paragraph_removed"] == (arm == "C")) and not r["arm_setup"]["rtk_present"]
                if not broken:
                    results.append((f"{task} arm {arm} guidance (RTK removed in C, absent in O)", rtk_ok,
                                    json.dumps(r["arm_setup"])))
    # the untouched fixture must fail every grader (the task is not already solved)
    for task in task_ids():
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            repo = Path(tmp) / "repo"
            copy_fixture(task, repo)
            g = grade(task, repo, arm_bin(out, "O") / "steward")
            results.append((f"{task} untouched fixture -> fail", not g["pass"], json.dumps(g)))
    results += selftest_logs(out)
    results += selftest_agy(out)
    results += selftest_report(out)
    rep = build_report(out, runs)
    fake = rep["agents"].get("fake", {})
    results.append(("report: fake agent gates 1-2 PASS, gate 3 INSUFFICIENT (no real agent)",
                    fake.get("gate1_quality") == "PASS" and fake.get("gate2_evidence") == "PASS"
                    and rep["gates"]["gate3_savings"] == "INSUFFICIENT", json.dumps(rep["gates"])))
    width = max(len(n) for n, _, _ in results)
    for name, ok, detail in results:
        print(f"{'ok  ' if ok else 'FAIL'} {name:<{width}}" + ("" if ok else f"  {detail}"))
    failed = sum(1 for _, ok, _ in results if not ok)
    print(f"selftest: {len(results) - failed} ok, {failed} failed")
    return 1 if failed else 0


# -------------------------------------------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="trial.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup", help="build the C and O arm environments")
    s.add_argument("--out", required=True, type=Path)
    s.add_argument("--python", help="interpreter for the arm venvs (default: this one)")
    s.set_defaults(fn=cmd_setup)
    s = sub.add_parser("run", help="run one task with one agent under one arm")
    s.add_argument("--out", required=True, type=Path)
    s.add_argument("--agent", required=True, choices=AGENTS)
    s.add_argument("--arm", required=True, choices=ARMS)
    s.add_argument("--task", required=True)
    s.add_argument("--repeat", type=int, default=1)
    s.add_argument("--model")
    s.add_argument("--timeout", type=float, default=1800.0, help="seconds per run (default 1800)")
    s.add_argument("--fake-broken", action="store_true", help="fake agent: apply the broken solution")
    s.set_defaults(fn=cmd_run)
    s = sub.add_parser("report", help="aggregate the runs and evaluate the gates")
    s.add_argument("--out", required=True, type=Path)
    s.add_argument("--format", choices=("text", "json"), default="text")
    s.set_defaults(fn=cmd_report)
    s = sub.add_parser("plan", help="print the run commands, arm order alternated")
    s.add_argument("--out", required=True, type=Path)
    s.add_argument("--agents", default="claude,codex")
    s.add_argument("--repeat", type=int, default=1)
    s.add_argument("--rounds", type=int, help="N rounds of one run per cell, arm order alternating (spread runs)")
    s.add_argument("--model")
    s.set_defaults(fn=cmd_plan)
    s = sub.add_parser("selftest", help="every task with the fake agent under both arms (setup first)")
    s.add_argument("--out", required=True, type=Path)
    s.set_defaults(fn=cmd_selftest)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
