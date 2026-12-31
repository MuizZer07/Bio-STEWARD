"""Run the rule catalogue and assemble a C10 report (RELEASE_v0.1_SPEC §5).

``verdict`` is a pure function of the repository bytes; everything that may vary lives in ``envelope``.
"""

from __future__ import annotations

import math
import platform
import signal
import time
from contextlib import contextmanager
from contextvars import ContextVar
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import __version__
from .fsutil import compact_json, git_run, one_walk, sha256_bytes, shared_seconds, walk_tree
from .models import DORMANT
from .rules import AREAS, RULE_FUNCS, RULES, Ctx, not_evaluated, result, rule_area
from .status import Result, Status, evaluate_gate, sort_key, summarize

INTEGRITY_RULES = ("R-11", "R-27", "R-31", "R-35", "R-36", "R-42")
SUBJECT_EVIDENCE = {"R-42": "R-42.audited", "R-11": "R-11.fingerprints_compared"}  # the detail that shows the rule inspected artifacts, not only metadata
NO_SUBJECT = {"R-27.nothing_to_trace", "R-11.nothing_to_check"}  # details that show a rule passed with nothing to inspect

# These codes describe an implementation limit, independent of the project's records or installed dependencies.
TOOLKIT_LIMITATIONS = {"R-13.pages_unsupported", "R-13.words_unsupported"}


def coverage_statement(results: list[Result]) -> str:
    """What this check covered (red-team B7): built from the rules that actually evaluated something."""
    def inspected(r: Result) -> bool:  # red-team D6: a rule is credited only if it had artifacts to inspect
        need = SUBJECT_EVIDENCE.get(r.rule)
        got = {d.get("code") for d in r.details}
        return (need is None or need in got) and not (got & NO_SUBJECT)

    checked = sorted({r.rule for r in results if r.rule in INTEGRITY_RULES
                      and r.status not in (Status.NOT_APPLICABLE, Status.UNKNOWN) and inspected(r)})
    integrity = f"checked by {', '.join(checked)}" if checked else "not assessed by this check"
    return ("Checked against declared rules only. Artifact integrity: " + integrity + ". Computational repeatability: "
            "not assessed by `steward check` (use `steward diff run`). Scientific validity, and the correctness or "
            "acceptance of a manuscript, are not assessed by this tool.")


def configured_areas(ctx: Any, results: list[Result]) -> dict[str, list[str]]:
    """Which areas the configuration turns on (FB-4, FB-9). An area whose table is present is configured, even when
    every one of its rules is NOT_APPLICABLE ("nothing recorded")."""
    from .rules import AREAS

    cfg = ctx.config
    if cfg is None:
        return {"configured": [], "nothing_recorded": [], "not_configured": sorted(a for a in AREAS if a != "video")}
    # A focused or area-limited run may not evaluate R-02 / R-05, which fill these lists: look the files up instead
    # of reporting the areas as not configured (1.3 review: `check --rule` parity with the full check). The lookup
    # uses the scoped walk a partial run's tree digest uses, so an ignored tree is never read (AI7).
    from .fsutil import git_ignored, glob_match, walk_tree

    listing: list[list[str]] = []

    def lookup(patterns: list[str]) -> list[str]:
        if not listing:
            listing.append(walk_tree(ctx.root, git_ignored(ctx.root) or frozenset())[0])
        return [rel for rel in listing[0] if any(glob_match(rel, pat) for pat in patterns)]

    ran = {r.rule for r in results}
    contract_files = ctx.contract_files if "R-02" in ran else lookup(cfg.paths.contracts)
    prior_files = getattr(ctx, "prior_files", []) if "R-05" in ran else lookup(cfg.paths.prior_work)
    present = {
        "config": True, "contract": bool(contract_files), "benchmark": bool(contract_files),
        "prior-work": bool(prior_files), "privacy": cfg.privacy is not None,
        "paper": bool(cfg.paper or cfg.paper_figures or cfg.research_draft), "talk": bool(cfg.talk), "video": bool(cfg.video), "run": cfg.run is not None, "policy": cfg.policy is not None,
        "spend": cfg.spend is not None, "integrity": cfg.integrity is not None, "evidence": cfg.evidence is not None,
        "release": cfg.release is not None, "storage": getattr(cfg, "storage", None) is not None,
        "governance": cfg.steward.constitution is not None or getattr(cfg, "governance", None) is not None,
        "boundary": cfg.boundary is not None, "tasks": cfg.tasks is not None, "changelog": cfg.changelog is not None,
        "branches": cfg.branches is not None, "skills": cfg.skills is not None, "repro": cfg.repro is not None,
        "session": cfg.session is not None, "files": True, "agents": cfg.agents is not None,
        "stages": bool(cfg.stages), "frozen": bool(cfg.frozen), "dependencies": cfg.dependencies is not None,
        "containers": cfg.containers is not None, "docs": cfg.docs is not None,
        "data": cfg.data is not None,
        "models": bool(cfg.model),
        "studies": cfg.studies is not None, "research": cfg.research is not None,
        "licence": cfg.licence is not None, "pins": cfg.pins is not None or bool(cfg.pin),
        "tidy": cfg.tidy is not None, "validation": cfg.validation is not None,
        "story": cfg.story is not None, "references": cfg.references is not None,
    }
    conf, empty, missing = [], [], []
    for area, rules in AREAS.items():
        if area == "video" and not cfg.video and not any(r.rule in rules for r in results):
            continue  # 1.5.0 (D5): a project without a video is not told about it
        rs = [r for r in results if r.rule in rules]
        on = present.get(area, False) or any(r.status is not Status.NOT_APPLICABLE for r in rs)
        if on:
            conf.append(area)
            if rs and all(r.status is Status.NOT_APPLICABLE for r in rs):
                empty.append(area)
        else:
            missing.append(area)
    return {"configured": conf, "nothing_recorded": empty, "not_configured": missing}


class CheckBudgetExceeded(BaseException):
    """Interrupt even a rule which catches ordinary exceptions."""

    def __init__(self, rule: str):
        self.rule = rule


_CURRENT_RULE: ContextVar[str] = ContextVar("check_current_rule", default="check setup")


class CheckBudgetUnavailable(ValueError):
    """A time budget cannot be honoured in this process (no POSIX timer, not the main thread, or a timer in use)."""


def budget_unavailable() -> str | None:
    """Why this process cannot run a check time budget, or None when it can."""
    import threading

    if not hasattr(signal, "setitimer"):
        return "this platform has no interval timer (check time budgets need POSIX)"
    if threading.current_thread() is not threading.main_thread():
        return "check time budgets need the main thread"
    if signal.getitimer(signal.ITIMER_REAL)[0]:
        return "another process timer is active"
    return None


@contextmanager
def check_budget(seconds: float | None, progress: Callable[[str], None] | None):
    """CLI main-thread timer. Restore the caller's timer and handler on every exit.

    Progress lines alone are best effort: where the timer cannot be used they are skipped. A budget that cannot be
    honoured raises CheckBudgetUnavailable; the CLI checks `budget_unavailable()` first and decides."""
    if seconds is None and progress is None:
        yield
        return
    if seconds is not None and (not math.isfinite(seconds) or seconds <= 0):
        raise ValueError("max-seconds must be finite and positive")
    reason = budget_unavailable()
    if reason is not None:
        if seconds is not None:
            raise CheckBudgetUnavailable(reason)
        yield
        return
    import psutil

    process = psutil.Process()
    try:
        prior_children = set(process.children(recursive=True)) if seconds is not None else set()
    except (OSError, psutil.Error):
        prior_children = None  # process enumeration may be restricted by the execution sandbox
    started = time.monotonic()
    previous = signal.getsignal(signal.SIGALRM)
    token = _CURRENT_RULE.set("check setup")

    def alarm(_signum, _frame):
        elapsed = time.monotonic() - started
        if seconds is not None and elapsed >= seconds:
            raise CheckBudgetExceeded(_CURRENT_RULE.get())
        if progress is not None:
            progress(_CURRENT_RULE.get())
        delay = min(10, seconds - elapsed) if seconds is not None else 10
        signal.setitimer(signal.ITIMER_REAL, delay)

    signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, min(10, seconds) if seconds is not None else 10)
    try:
        yield
    except CheckBudgetExceeded:
        # A budget interruption may escape a subprocess wrapper. Clean up this invocation's children.
        if prior_children is not None:
            try:
                children = [child for child in process.children(recursive=True) if child not in prior_children]
                for child in reversed(children):
                    try:
                        child.kill()
                    except psutil.NoSuchProcess:
                        pass
                psutil.wait_procs(children, timeout=1)
            except (OSError, psutil.Error):
                pass  # subprocess wrappers still terminate their own children on interruption
        raise
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        _CURRENT_RULE.reset(token)


class UnknownGate(Exception):
    pass


def input_list(inputs: dict[str, str]) -> list[list[str]]:
    """The check's inputs as the digest sees them: sorted [path, sha256] pairs."""
    return sorted([p, h] for p, h in inputs.items())


def inputs_digest(inputs: dict[str, str]) -> str:
    """The verdict's `inputs_digest`: one function for `check` and `check --digest-only` (C5)."""
    return "sha256:" + sha256_bytes(compact_json(input_list(inputs)).encode("utf-8"))


def tree_digest(root: Path, exclude: tuple[str, ...] = (), scoped: bool = False) -> str:
    """A digest of the repository's file list (names only, never contents), without `.git` folders, the process
    locks in `.steward/owners`, and the given paths. A file added or removed anywhere changes it, so `check --digest-only` can tell when a check could read a
    file the earlier one never saw (C5). A scoped check (`scoped`) lists only what git does not ignore, so a
    config-only check never walks an ignored tree such as node_modules (AI7); the full check keeps every file."""
    from .fsutil import git_ignored

    ignored = (git_ignored(root) or frozenset()) if scoped else frozenset()
    skip = set(exclude)
    # `.steward/owners` holds the locks of running steward processes (an MCP server's), not project content
    names = [n for n in walk_tree(root, ignored)[1]
             if n not in skip and n != ".steward/owners" and not n.startswith(".steward/owners/")]
    return "sha256:" + sha256_bytes("\n".join(sorted(names)).encode("utf-8"))


def scope_of(areas: list[str] | None, rule: str | None) -> dict[str, Any]:
    """What a run covered: every area, the named areas, or one rule's areas with any named ones (STW-047, sprint task
    T04; AO1)."""
    if rule:
        areas = [*(areas or []), *(name for name, rules in AREAS.items() if rule in rules)]
    return {"full": not areas, "areas": sorted(set(areas or [])), "rule": rule}


def evaluate_rules(ctx: Ctx, selected: list[str], *,
                   on_fault: Callable[[Exception | str], None] | None = None,
                   seconds: dict[str, float] | None = None) -> list[Result]:
    """Evaluate the supplied rules in dependency order using the caller's context. `seconds` receives each rule's own
    time, without the work it shares with other rules (1.4.0 A5)."""
    results: list[Result] = []
    for rule in selected:
        _CURRENT_RULE.set(rule)
        began, shared = time.perf_counter(), sum(shared_seconds().values())
        if rule != "R-01" and ctx.config is None:
            results.append(not_evaluated(rule, "config is not valid (R-01)"))
            continue
        try:
            results.extend(RULE_FUNCS[rule](ctx))
        except Exception as e:  # a rule bug must never pass silently or hide other rules
            if on_fault is not None:
                on_fault(e)
            results.append(result(rule, ".", Status.UNKNOWN, "internal_error", [{"code": "internal_error", "message": repr(e)}]))
        if seconds is not None:
            own = time.perf_counter() - began - (sum(shared_seconds().values()) - shared)
            seconds[rule] = seconds.get(rule, 0.0) + max(0.0, own)
    results.sort(key=sort_key)
    return results


def rule_is_on(root: Path, rule: str, snapshot: dict[str, bytes] | None = None) -> bool | None:
    """Does this project use the rule? False when its own result is NOT_APPLICABLE; None when there is no such rule.
    Whether the rule passes is another question (1.8.0 A2)."""
    if rule not in RULE_FUNCS:
        return None
    if rule in ("R-01", "R-76"):  # the caller is R-76 itself
        return True
    token = _CURRENT_RULE.set(rule)
    try:
        ctx = Ctx(root=root, snapshot=snapshot if snapshot is not None else {})
        first = ["R-01", "R-02", "R-03", "R-04", "R-05", "R-06"]  # the settings and records that every other rule reads
        rows = [r for r in evaluate_rules(ctx, [*first, *([rule] if rule not in first else [])]) if r.rule == rule]
    finally:
        _CURRENT_RULE.reset(token)
    return any(r.status is not Status.NOT_APPLICABLE for r in rows)


def run_check(root: Path, areas: list[str] | None = None, gate: str = "default", final: bool = False,
              rule: str | None = None, exclude: tuple[str, ...] = (), *,
              on_fault: Callable[[Exception | str], None] | None = None,
              max_seconds: float | None = None, progress: Callable[[str], None] | None = None,
              timings: bool = False) -> dict[str, Any]:
    """`rule`: the rule a `check --rule` run asked for (its areas are in `areas`). `exclude`: repository paths left
    out of the tree digest (the report file this check writes). The tree is walked once for the whole run (RA2)."""
    with one_walk(), check_budget(max_seconds, progress):
        began, seconds = time.perf_counter(), {}
        report = _run_check(root, areas, gate, final, rule, exclude, on_fault=on_fault, seconds=seconds)
        if timings:  # in the envelope: the verdict stays a pure function of the repository
            shared = shared_seconds()
            total = time.perf_counter() - began
            rest = max(0.0, total - sum(seconds.values()) - sum(shared.values()))
            rows = sorted(seconds.items(), key=lambda kv: (-kv[1], kv[0]))
            report["envelope"]["timings"] = {
                "total": round(total, 3), "rules": [{"rule": r, "seconds": round(s, 3)} for r, s in rows],
                "shared": [{"work": w, "seconds": round(s, 3)} for w, s in sorted({**shared, "report assembly": rest}.items())]}
        return report


def _run_check(root: Path, areas: list[str] | None, gate: str, final: bool, rule: str | None,
               exclude: tuple[str, ...], *, on_fault: Callable[[Exception | str], None] | None,
               seconds: dict[str, float] | None = None) -> dict[str, Any]:
    scope = scope_of(areas, rule)
    ctx = Ctx(root=root, final=final)
    selected = list(RULES) if not areas else sorted({"R-01", *[r for a in areas for r in AREAS[a]]})
    if rule:
        # The rules whose parsed state (ctx.contracts / contract_files from R-02, ctx.prior / prior_files from R-05)
        # the focused rule reads; tests/test_v130_review_engine.py holds the focused and full verdicts equal.
        dependencies = {"R-03": ("R-02",), "R-04": ("R-02",), "R-06": ("R-05",),
                        "R-23": ("R-02",), "R-39": ("R-02",), "R-41": ("R-02", "R-05"),
                        **{f"R-{n}": ("R-02",) for n in range(45, 50)}, "R-67": ("R-02",)}
        own = {a for a, rs in AREAS.items() if rule in rs}
        # AO1: areas named with --rule are checked as well (they were merged before 1.3)
        extra = [r for a in (areas or []) if a not in own for r in AREAS[a]]
        selected = sorted({"R-01", rule, *dependencies.get(rule, ()), *extra})
    results = evaluate_rules(ctx, selected, on_fault=on_fault, seconds=seconds)
    _CURRENT_RULE.set("report assembly")
    if on_fault is not None:
        limitations = {d.get("code") for r in results if scope["rule"] in (None, r.rule)
                       for d in r.details if d.get("code") in TOOLKIT_LIMITATIONS}
        for code in sorted(limitations):
            on_fault(code)

    partial = bool(areas or rule)
    if not partial and not (ctx.config is not None and ctx.config.video):  # 1.5.0 (D5): no video, no video rules
        named = {r for g in ctx.config.gates for r in [*(ctx.config.gate_require(g) or []), *ctx.config.gate_added(g)]} \
            if ctx.config is not None else set()
        results = [r for r in results if r.rule not in DORMANT or r.rule in named]
        if seconds is not None:
            for r in set(DORMANT) - named:
                seconds.pop(r, None)
    if ctx.config is not None:
        require = ctx.config.gate_require(gate)
        gate_names = sorted({"default", *ctx.config.gates})
    else:
        # an invalid configuration cannot name its gates: every gate asked for requires every rule, so R-01's FAIL
        # blocks it (a pre-commit hook on a named gate must not let a broken steward.toml through; AR-17)
        require = [r for r in RULES if r not in DORMANT]
        gate_names = sorted({"default", gate})
    if require is None:
        raise UnknownGate(gate)
    from . import authorize as az

    # review N3: with a trust root pinned, policy enforcement is part of every gate; a gate an unsigned edit defines
    # cannot leave R-33 out
    enforce = ctx.config is not None and az.pinned_trust_exists(ctx.config, root) is not None
    gates = []
    # A named gate may change how R-90 treats missing validations. Keep the legacy result for other gates.
    gate_results = {None: results}
    if ctx.config is not None and "R-90" in selected:
        legacy = bool(ctx.config.validation and ctx.config.validation.require_validated)
        for override in {ctx.config.gate_validation_override(name) for name in gate_names} - {None}:
            if override == legacy:
                gate_results[override] = results
            else:
                rows = evaluate_rules(replace(ctx, require_validated=override), ["R-90"], on_fault=on_fault, seconds=seconds)
                gate_results[override] = sorted([*(r for r in results if r.rule != "R-90"), *rows], key=sort_key)
    default_override = ctx.config.gate_validation_override("default") if ctx.config else None
    selected_override = ctx.config.gate_validation_override(gate) if ctx.config else None
    default_results = gate_results.get(default_override, results)
    selected_results = gate_results.get(selected_override, results)
    for name in gate_names:
        req = (ctx.config.gate_require(name) if ctx.config else require)
        if enforce and req is not None and "R-33" not in req:
            req = [*req, "R-33"]
        override = ctx.config.gate_validation_override(name) if ctx.config else None
        scoped_results = gate_results.get(override, results)
        g = evaluate_gate(name, req or [], scoped_results, partial=partial,
                          min_evaluated=ctx.config.gate_min(name) if ctx.config else 0)
        added = ctx.config.gate_added(name) if ctx.config else []
        if override and "R-90" in added:
            added = [r for r in added if r != "R-90"]
        if added:  # Q1: the overlay's rules must also pass, and never count toward the base minimum
            g_all = evaluate_gate(name, [*(req or []), *added], scoped_results, partial=partial, min_evaluated=0)
            g = g_all if g["eligible"] else {**g, "required_count": g_all["required_count"], "waived": g_all["waived"]}
        # Include overrides relative to the default and rows needed when another gate supplies verdict.results.
        if scoped_results != default_results or scoped_results != selected_results:
            g["results"] = [{**r.to_json(), "area": rule_area(r.rule)} for r in scoped_results if r.rule == "R-90"]
        gates.append(g)

    results = selected_results
    verdict = {
        "repo_id": ctx.config.steward.repo_id if ctx.config else "unknown",
        "project": ctx.config.steward.project if ctx.config else "unknown",
        "config_profile": ctx.config.steward.profile if ctx.config else "unknown",
        "inputs_digest": inputs_digest(ctx.inputs),
        "inputs": [{"path": p, "sha256": h} for p, h in input_list(ctx.inputs)],
        "tree_digest": tree_digest(root, exclude, scoped=not scope["full"]),
        "scope": scope,
        "results": [{**r.to_json(), "area": rule_area(r.rule)} for r in results],
        "summary": summarize(results),
        "gates": gates,
        "coverage": {
            "not_evaluated": sorted(ctx.not_evaluated, key=lambda d: (d["path"], d["reason"])),
            "statement": coverage_statement(results),
            "areas": configured_areas(ctx, results),
        },
    }
    return {"schema": "steward.report/0.1", "envelope": envelope(root), "verdict": verdict, "_gate": gate}


def envelope(root: Path) -> dict[str, Any]:
    return {
        "tool": "steward",
        "tool_version": __version__,
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platform": {"os": sys.platform, "python": platform.python_version()},
        "git": _git_state(root),
    }


def _git_state(root: Path) -> dict[str, Any] | str:
    try:
        head = git_run(root, "rev-parse", "HEAD", text=True, timeout=10)
        if head.returncode != 0:
            return "unknown"
        # The working-tree state is not checked: `git status` refreshes the index, and that can run filters the
        # repository's .gitattributes and configuration select (red-team L1). The envelope is informational only.
        return {"head": head.stdout.strip(), "dirty": "not checked"}
    except (OSError, subprocess.SubprocessError):
        return "unknown"
