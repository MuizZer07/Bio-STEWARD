"""1.3.0 candidate review (engine, CLI, models, adoption): regressions for the confirmed findings."""
import json
import shutil
import signal
import threading
import tomllib

import pytest

from conftest import EXAMPLE, REPO, append, edit
from steward import engine
from steward.engine import run_check
from steward.models import DORMANT, StewardConfig, load_config
from steward.rules import AREAS, RULES

EXAMPLES = sorted(p for p in (REPO / "examples").iterdir() if (p / "steward.toml").is_file())


# ------------------------------------------------------------------ finding 1: an armed ITIMER_REAL in the process
def test_plain_check_with_a_prior_timer_runs_and_keeps_the_timer(cli, example):
    fired = []
    previous = signal.signal(signal.SIGALRM, lambda *_: fired.append(1))
    signal.setitimer(signal.ITIMER_REAL, 300)
    try:
        code, _, err = cli("check", "--repo", example, "--rule", "R-10")
        assert code != 70 and "internal error" not in err and "another process timer" not in err, (code, err)
        assert signal.getitimer(signal.ITIMER_REAL)[0] > 0  # the caller's timer is untouched
        assert signal.getsignal(signal.SIGALRM) is not signal.SIG_DFL
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def test_progress_alone_is_skipped_where_no_timer_can_be_used(monkeypatch, example):
    monkeypatch.delattr(signal, "setitimer")
    with engine.check_budget(None, lambda _: None):
        pass  # no ValueError
    with pytest.raises(engine.CheckBudgetUnavailable):
        with engine.check_budget(1.0, None):
            pass


# ------------------------------------------------------------------ finding 2: a budget that cannot be honoured
def test_explicit_budget_without_a_timer_is_a_usage_error(cli, example, monkeypatch):
    monkeypatch.delattr(signal, "setitimer")
    code, out, err = cli("check", "--repo", example, "--rule", "R-10", "--max-seconds", "5")
    assert code == 64 and "--max-seconds cannot be honoured" in err, (code, out, err)
    code, out, err = cli("check", "--repo", example, "--rule", "R-10", "--max-seconds", "5", "--format", "json")
    doc = json.loads(out)
    assert code == 64 and doc["code"] == "invalid_input" and doc["exit"] == 64


def test_configured_budget_without_a_timer_warns_and_checks(cli, example, monkeypatch):
    append(example, "steward.toml", "\n[check]\nmax_seconds = 600\n")
    monkeypatch.delattr(signal, "setitimer")
    code, out, err = cli("check", "--repo", example, "--rule", "R-10")
    assert code == 0 and out.startswith("PASS R-10"), (code, out, err)
    assert "warning: [check] max_seconds is ignored" in err


def test_configured_budget_off_the_main_thread_warns_and_checks(cli, example):
    append(example, "steward.toml", "\n[check]\nmax_seconds = 600\n")
    got = {}
    worker = threading.Thread(target=lambda: got.update(r=cli("check", "--repo", example, "--rule", "R-10")))
    worker.start()
    worker.join()
    code, out, err = got["r"]
    assert code == 0 and out.startswith("PASS R-10"), (code, out, err)
    assert "main thread" in err and "warning" in err


def test_explicit_budget_with_a_prior_timer_is_a_usage_error(cli, example):
    previous = signal.signal(signal.SIGALRM, lambda *_: None)
    signal.setitimer(signal.ITIMER_REAL, 300)
    try:
        code, _, err = cli("check", "--repo", example, "--rule", "R-10", "--max-seconds", "5")
        assert code == 64 and "another process timer is active" in err, (code, err)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


# ------------------------------------------------------------------ finding 3: focused and full verdicts agree
def _statuses(report, rule=None):
    out = {}
    for r in report["verdict"]["results"]:
        if rule is None or r["rule"] == rule:
            out.setdefault(r["rule"], []).append((r["subject"], r["status"], r["reason"]))
    return {k: sorted(v) for k, v in out.items()}


def _area_state(report, area):
    areas = report["verdict"]["coverage"]["areas"]
    return area in areas["configured"]


def _present_areas(root):
    """Areas configured by their table or files alone (no rule results): what any run must report as configured."""
    from steward.engine import configured_areas, evaluate_rules
    from steward.rules import Ctx

    ctx = Ctx(root=root)
    evaluate_rules(ctx, ["R-01", "R-02", "R-05"])
    return set(configured_areas(ctx, [])["configured"])


def _assert_parity(root):
    full = run_check(root)
    rows = _statuses(full)
    present = _present_areas(root)
    mismatches = []
    dormant = set() if load_config(root).video else set(DORMANT)  # 1.5.0 (D5): left out of a full check
    assert not dormant & set(rows)
    for rule in (r for r in RULES if r not in dormant):
        own = sorted(a for a, rs in AREAS.items() if rule in rs)
        focused = run_check(root, areas=own, rule=rule)
        if _statuses(focused, rule).get(rule) != rows.get(rule):
            mismatches.append((rule, rows.get(rule), _statuses(focused, rule).get(rule)))
        # AK3: every area configured by its table or files is configured in the focused run as well, whichever rule
        # ran. Documented exception (inherent): an area with no table counts as configured when any of its rules has
        # a result other than NOT_APPLICABLE; a focused run that did not evaluate those rules cannot know that (e.g.
        # `evidence` is on in the toy example only through R-41, so `--rule R-40` cannot see it). Such areas are
        # compared only when every one of their rules ran.
        configured = set(focused["verdict"]["coverage"]["areas"]["configured"])
        missing = present - configured
        if missing:
            mismatches.append((rule, sorted(missing), "configured by table or files, not configured in the focused run"))
        ran = {r["rule"] for r in focused["verdict"]["results"]}
        for area in own:
            if area in present or not set(AREAS[area]) <= ran:
                continue
            if _area_state(full, area) and not _area_state(focused, area):
                mismatches.append((rule, area, "not configured in the focused run"))
    assert not mismatches, mismatches


@pytest.mark.parametrize("example_dir", EXAMPLES, ids=[p.name for p in EXAMPLES])
def test_every_rule_focused_matches_the_full_check_on_the_examples(example_dir, tmp_path):
    root = tmp_path / example_dir.name
    shutil.copytree(example_dir, root, ignore=shutil.ignore_patterns(".steward", "__pycache__"))
    _assert_parity(root)


def test_r67_focused_matches_the_full_check_with_a_minimum_units_contract(example):
    # The examples declare no minimum_units, so R-67 is NOT_APPLICABLE either way there; this fixture exercises it.
    edit(example, "benchmarks/expr-clf.contract.toml", 'analysis = "confirmatory"',
         'analysis = "confirmatory"\nminimum_units = 4')
    full = next(r for r in run_check(example)["verdict"]["results"] if r["rule"] == "R-67")
    assert full["status"] == "INCOMPLETE", full
    focused = run_check(example, areas=["benchmark"], rule="R-67")
    row = next(r for r in focused["verdict"]["results"] if r["rule"] == "R-67")
    assert (row["status"], row["reason"]) == (full["status"], full["reason"])
    assert "benchmark" in focused["verdict"]["coverage"]["areas"]["configured"]
    _assert_parity(example)


def test_focused_run_reports_contract_areas_as_configured(example):
    report = run_check(example, areas=["paper"], rule="R-10")
    assert {"contract", "benchmark"} <= set(report["verdict"]["coverage"]["areas"]["configured"])


# ------------------------------------------------------------------ finding 4: [paper.research_draft] in 1.x
def _config(text):
    return StewardConfig.model_validate(tomllib.loads(text))


def test_paper_research_draft_with_dir_is_a_named_paper(example):
    base = (example / "steward.toml").read_text(encoding="utf-8")
    named = _config(base + '\n[paper.research_draft]\ndir = "paper"\nmain = "main.tex"\n')
    assert named.research_draft is None and "research_draft" in named.paper
    assert named.paper["research_draft"].dir == "paper"
    settings = _config(base + '\n[paper.research_draft]\npath = "draft.tex"\nresults = []\n')
    assert settings.research_draft is not None and settings.research_draft.path == "draft.tex"
    assert "research_draft" not in settings.paper
    dumped = named.model_dump(by_alias=True)
    assert dumped["paper"]["research_draft"]["dir"] == "paper"


def test_config_schema_accepts_both_research_draft_shapes():
    import jsonschema

    schema = json.loads((REPO / "schemas" / "steward.toml-0.2.schema.json").read_text(encoding="utf-8"))
    branches = schema["properties"]["paper"]["properties"]["research_draft"]["anyOf"]
    assert len(branches) == 2
    for shape in ({"dir": "paper", "main": "main.tex"}, {"path": "draft.tex"}):
        valid = [jsonschema.Draft202012Validator({**b, "$defs": schema.get("$defs", {})}).is_valid(shape) for b in branches]
        assert valid.count(True) >= 1, shape


# ------------------------------------------------------------------ finding 5: --area with --rule
def test_named_areas_are_checked_with_a_rule(cli, example):
    code, out, err = cli("check", "paper", "--repo", example, "--rule", "R-02", "--format", "json")
    report = json.loads(out)
    got = {r["rule"] for r in report["verdict"]["results"]}
    assert "R-02" in got and got & set(AREAS["paper"]), got
    assert "paper" in report["verdict"]["scope"]["areas"] and "contract" in report["verdict"]["scope"]["areas"]
    assert report["verdict"]["scope"]["rule"] == "R-02"


def test_rule_with_its_own_area_selects_only_the_rule():
    report_rules = run_check(EXAMPLE, areas=["contract"], rule="R-03")["verdict"]["results"]
    assert {r["rule"] for r in report_rules} == {"R-01", "R-02", "R-03"}


# ------------------------------------------------------------------ finding 7: adoption status
def test_adoption_blank_line_is_skipped(example, cli):
    from steward import __version__

    append(example, "steward.toml", "\n[run]\n")
    path = example / ".steward/adoption.jsonl"
    path.parent.mkdir(exist_ok=True)
    row = json.dumps({"schema": "steward.adoption_declaration/0.1", "id": "x", "toolkit_version": __version__,
                      "capability": "run-recording", "from": "2000-01-01", "to": "2100-01-01",
                      "applicability": "applicable", "runs": []})
    path.write_text("\n" + row + "\n\n")
    code, out, err = cli("adoption", "status", "--repo", example, "--from", "2000-01-01", "--to", "2100-01-01",
                         "--format", "json")
    assert code == 0, (out, err)


def test_adoption_text_error_goes_to_stderr(example, cli):
    append(example, "steward.toml", "\n[run]\n")
    path = example / ".steward/adoption.jsonl"
    path.parent.mkdir(exist_ok=True)
    path.write_text("{not json}\n")
    code, out, err = cli("adoption", "status", "--repo", example, "--from", "2000-01-01", "--to", "2100-01-01")
    assert code == 65 and "adoption assessment unavailable" in err and "adoption assessment" not in out


def test_check_budget_still_restores_the_handler(example):
    before = signal.getsignal(signal.SIGALRM)
    run_check(example, areas=["config"], rule="R-01", max_seconds=60, progress=lambda _: None)
    assert signal.getsignal(signal.SIGALRM) is before and signal.getitimer(signal.ITIMER_REAL)[0] == 0
