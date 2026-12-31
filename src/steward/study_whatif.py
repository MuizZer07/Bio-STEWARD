"""1.8.0 (STW-100): `steward study what-if`: after the result, what does another setting change?

A setting that the plan has run already is read from its results. Another value is run with the plan's own data and
recipes, after a person's yes. Neither changes a verdict of the plan: the page lists them apart, as tried after the result."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from . import recipes_run as rr
from . import study_go
from .study_paper import (Claims, Results, Row, Setting, StudyPaperError, WhatIf, _dump, _kind, _now, _show, control_ok, folder, headline, load_results,
                          ready, rows)


def _wanted(claims: Claims, change: list[str]) -> dict[str, str]:
    known, out = {s.id for s in claims.settings}, {}
    for text in change:
        name, sign, value = (p.strip() for p in text.partition("="))
        if not sign or not value or name not in known:
            raise StudyPaperError(f"{text!r} is not SETTING=VALUE; the settings are: {', '.join(sorted(known)) or 'none'}")
        if name in out:
            raise StudyPaperError(f"{name} is there twice")
        out[name] = value
    main = {s.id: s.main for s in claims.settings}
    if all(main[k] == v for k, v in out.items()):
        raise StudyPaperError("that is the planned setting")
    return out


def _with(claims: Claims, want: dict[str, str]) -> Claims:
    """The same plan with one value for every setting."""
    one = [Setting.model_construct(id=s.id, text=s.text, main=(v := want.get(s.id, s.main)), options=[v], stated=True, quote=None) for s in claims.settings]
    return claims.model_copy(update={"settings": one})


def _verdicts(claims: Claims, values: dict[str, Any], ok: bool) -> tuple[list[Row], str]:
    from .study_question import headline as answered

    table = [_kind(claims)(c, values.get(c.id), []) for c in claims.claims]
    return table, answered(claims, table, ok) if claims.question else headline(table, ok)


def command(root: Path, cfg: Any, study: str, change: list[str], words: str | None) -> str:
    from .fsutil import safe_write

    claims, plan = ready(root, cfg, study)
    want, now = _wanted(claims, change), plan.plans[0].sha256
    if words is not None and not words.strip():
        raise StudyPaperError("--yes needs the words: who agreed, and what they said")
    done = [r for _, r in load_results(root, cfg, study) if r.plan == now and r.r is None]
    if not done:
        raise StudyPaperError(f"first the plan itself: steward study go {study}. Another setting is for after the result")
    res = next((r for r in done if r.by == "steward"), done[0])
    before = rows(claims, res)
    full = {s.id: s.main for s in claims.settings} | want
    kept = next((r.values for r in res.runs if r.settings == full), None)
    source = "one of the planned runs, not run again"
    if kept is None:
        if not claims.steps:
            raise StudyPaperError("the plan names no recipe, so Steward cannot run another value; fix a new plan with it, and a reason")
        changed = _with(claims, want)
        if wrong := study_go.problems(root, changed):
            raise StudyPaperError("; ".join(wrong))
        text, against = study_go.summary(root, changed)
        if against:
            raise StudyPaperError("; ".join(against))
        if words is None:
            return f"{text}\nThe plan did not run this value. To go on, add --yes \"WHO AGREED, AND THEIR WORDS\". An agent asks the person first."
        place = f"{now[:8]}-if-{hashlib.sha256(json.dumps(full, sort_keys=True).encode()).hexdigest()[:8]}"
        for s in claims.steps:
            if not rr.is_ready(rr.environment(rr.load(s.recipe))):
                raise StudyPaperError(f"the environment of {s.recipe} is gone: steward recipes install {s.recipe}")
        with study_go._alone(root, study):
            res = study_go.run_all(root, cfg, study, changed, now, place)
        kept, source = res.runs[0].values, res.source
    table, said = _verdicts(claims, kept, control_ok(claims, res))
    before, _ = _verdicts(claims, {r.claim.id: r.main for r in before}, True)      # one setting beside one setting
    skipped = {c.id for c in claims.claims if kept.get(c.id) is None and study_go.not_made(claims, c, full)}
    if skipped:
        why = "a pathway is tested on the planned list of genes only, and this setting makes another list"
        said = f"No answer: {why}." if claims.question else f"{headline([r for r in table if r.claim.id not in skipped], control_ok(claims, res))} Not every number was tested: {why}."
    changes = [f"{a.claim.text}: {_value(b)}, {b.verdict} (planned: {_value(a)}, {a.verdict})." for a, b in zip(before, table) if a.verdict != b.verdict and b.claim.id not in skipped]
    entry = WhatIf(at=_now(), plan=now, words=words, settings=want, source=source, said=said, changes=changes)
    claims, plan = ready(root, cfg, study)                              # it may have run for an hour
    if plan.plans[0].sha256 != now:
        raise StudyPaperError("the plan changed while it ran. Nothing was written down")
    plan.what_if = [entry, *(w for w in plan.what_if if (w.plan, w.settings) != (now, want))]
    safe_write(root, f"{folder(cfg, study)}/plan.json", _dump(plan))
    out = [f"{', '.join(f'{k} = {v}' for k, v in want.items())} ({source.split(';')[0]})", said]
    out += [f"  {b.claim.text}: not tested with this list" if b.claim.id in skipped else f"  {b.claim.text}: {_value(a)} → {_value(b)}" + (f"   {a.verdict} → {b.verdict}" if a.verdict != b.verdict else f"   {b.verdict}") for a, b in zip(before, table)]
    return "\n".join([*out, f"{len(changes) or 'No'} verdict{'s' if len(changes) != 1 else ''} change{'s' if len(changes) == 1 else ''}. "
                            f"The plan's own verdicts stay. The page lists this as tried after the result: steward study page {study}"])


def _value(r: Row) -> str:
    return _show(r.main) if r.main is not None else "no value"
