"""1.8.0 (STW-097): `steward study go`: run a fixed plan with the tested recipes and take the numbers in.

The plan names each step: its recipe, its data by sha256, its samples and its settings. This module checks that nothing a
recipe leaves open is missing, says what it costs, waits for a person's yes, runs every setting under `steward run`, and
hands the numbers to the same door that `steward study results` uses."""

from __future__ import annotations

import fcntl
import gzip
import itertools
import json
import math
import re
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import recipes_r as rx
from . import recipes_run as rr
from .study_paper import Claims, ControlRun, Results, Step, StudyPaperError, Yes, _dump, _now, folder, keep, load_results, number, plain, ready


def _setting(claims: Claims, step: Step, wanted: str):
    """The study's setting for a recipe's: `genes-fdr` for the step `genes`, or `fdr` where that is enough."""
    by = {s.id.replace("_", "-"): s for s in claims.settings}
    return by.get(f"{step.id}-{wanted}".replace("_", "-")) or by.get(wanted.replace("_", "-"))


def value(kind: str, text: str) -> float | None:
    """The number a recipe gets for `5%`, `0.05` or `log2 1`; None when it cannot be one of this kind."""
    log2 = re.fullmatch(r"log2\s*(\S+)", plain(text), re.I) if kind == "fold" else None
    x = number(log2[1] if log2 else text)
    if x is None or x < 0 or log2 and x > 30:
        return None
    if kind == "share":
        x = x / 100 if "%" in text else x
        return x if 0 < x <= 1 else None
    if kind == "fold":
        x = 2**x if log2 else x
        return x if x >= 1 else None
    return x if kind == "number" or x.is_integer() else None


IS_A = {"number": "a number", "whole": "a whole number", "share": "a share, such as 0.05 or 5%", "fold": "a fold change of 1 or more, such as 1.5; for a log2 value write \"log2 1\""}
LOG2 = re.compile(r"\blog[\s_]*2?[\s(-]*(fold|fc\b|ratio|[\w-]+\s*/\s*[\w-]+)|\bl2?fc|lfc_?threshold", re.I)


def _log2_trouble(setting: Any) -> str | None:
    """A cut-off on the log2 scale taken for a plain one, or the other way round, changes every count."""
    said, main = plain(setting.quote or ""), setting.main.strip()
    log2 = re.fullmatch(r"log2\s*(\S+)", plain(main), re.I)
    figure = re.escape(log2[1] if log2 else plain(main))
    if log2:
        if re.search(rf"\blog[\s_]*2\s*\(\s*{figure}\s*\)", said, re.I):
            return f"its sentence says log2({log2[1]}), which is a plain fold change of {log2[1]}; write main = \"{log2[1]}\""
        return None
    if not LOG2.search(said) or re.search(rf"\blog[\s_]*2\s*\(\s*{figure}\s*\)|(?<![\d.]){figure}[\s-]*(fold|x\b|times)", said, re.I):
        return None
    return f"its sentence speaks of a log2 fold change; if {main} is the log2 value, write main = \"log2 {main}\" and the same option; if not, quote the sentence that gives the plain one"


def wanted(claims: Claims, step: Step, recipe: rr.Recipe) -> list[Any]:
    """The settings of a recipe that this step needs: a constant of SAM is no choice of a study that uses another test."""
    out: list[Any] = []
    for want in recipe.settings:
        def allows(other: str, values: list[str]) -> bool:
            s = _setting(claims, step, other)
            return any(w.id == other for w in out) and (s is None or bool(set(s.options) & set(values)))
        if not want.only or any(allows(k, v) for k, v in want.only.items()):
            out.append(want)
    return out


def problems(root: Path, claims: Claims) -> list[str]:
    """What stands between this list and a run."""
    out: list[str] = []
    used: set[str] = set()
    by: dict[str, set[str]] = {}
    seen: dict[str, Step] = {}
    for step in claims.steps:
        where = f"step {step.id}"
        try:
            recipe = rr.load(step.recipe)
        except rr.RecipeError as e:
            out.append(f"{where}: {e}")
            continue
        if set(step.inputs) != set(recipe.inputs):
            out.append(f"{where}: {recipe.id} takes these inputs: {', '.join(recipe.inputs)}")
        for name, item in step.inputs.items():
            sha = _sha(root, item.path)
            if sha is None:
                out.append(f"{where}: {item.path} is missing, a link or outside the project")
            elif sha != item.sha256:
                out.append(f"{where}: {item.path} has another sha256 than the list says; it is {sha}")
        out += [f"{where}: {p}" for p in [*_samples(step, recipe), *_unknown(root, step)]]
        if step.donors and claims.paper and not step.donors_why:
            out.append(f"{where}: say what the paper says about comparing donors with themselves, or that it does not say: donors_why = \"…\"")
        for name, source in step.lists.items():
            before, _, table = source.partition(":")
            if before not in seen or table not in {f"{c.id}.csv" for c in seen[before].comparisons}:
                out.append(f"{where}: the list {name} is EARLIER-STEP:COMPARISON.csv, e.g. genes:treated.csv")
        if bool(step.lists) != recipe.lists:
            out.append(f"{where}: {recipe.id} " + ("needs [steps.lists]" if recipe.lists else "takes no lists"))
        for want in wanted(claims, step, recipe):
            s = _setting(claims, step, want.id)
            if s is None:
                out.append(f"{where}: no setting {want.id} ({want.text}); nothing that the recipe leaves open may be left out")
                continue
            used.add(s.id)
            if want.options and (odd := set(s.options) - set(want.options)):
                out.append(f"setting {s.id}: {', '.join(sorted(odd))} is not an option of {recipe.id}; there are: {', '.join(want.options)}")
            elif want.options and not s.stated and set(s.options) != set(want.options) and not s.left_out:
                out.append(f"setting {s.id}: {'the paper does not state it, so ' if claims.paper else ''}every option is run: {', '.join(want.options)}; or say why not: left_out = \"…\"")
            elif s.left_out and (not want.options or set(s.options) == set(want.options)):
                out.append(f"setting {s.id}: no option of {recipe.id} is left out here; take left_out away")
            elif not want.options and any(value(want.is_a, o) is None for o in s.options):
                out.append(f"setting {s.id}: {recipe.id} needs {IS_A[want.is_a]} here")
            elif want.is_a == "fold" and s.quote and (why := _log2_trouble(s)):
                out.append(f"setting {s.id}: {why}")
            by.setdefault(s.id, set()).add(recipe.id)
        if step.donors and step.groups and not _samples(step, recipe) and (s := _setting(claims, step, "model")) and "one" in s.options and not _in_one_model(step):
            out.append(f"{where}: its groups do not share donors, so one model of all samples cannot tell donors and groups apart; "
                       f"run setting {s.id} with \"two\" only, and say why in left_out")
        seen[step.id] = step
    if claims.steps and not out:
        out += [f"setting {s.id}: no step reads it; correct its name, or leave it out (steward recipes show)" for s in claims.settings if s.id not in used]
        out += [f"setting {i}: {' and '.join(sorted(r))} both read it, and it may mean something else in each; name one for each step, e.g. {claims.steps[0].id}-{i}" for i, r in by.items() if len(r) > 1]
        for c in claims.claims:
            if not c.could_not_run and (why := _measure(root, seen, c)):
                out.append(f"claim {c.id}: {why}")
    return out


def _sha(root: Path, rel: str) -> str | None:
    from .records import _sha_file

    return _sha_file(root, rel, None)


def _samples(step: Step, recipe: rr.Recipe) -> list[str]:
    out = []
    if recipe.lists:
        return ["it takes no samples"] if step.groups or step.comparisons or step.donors else []
    if recipe.groups and set(step.groups) != set(recipe.groups):
        out.append(f"{recipe.id} takes these groups: {', '.join(recipe.groups)}")
    every = [s for members in step.groups.values() for s in members]
    if len(set(every)) != len(every):
        out.append("a sample is there twice")
    if any(len(members) < 2 for members in step.groups.values()):
        out.append("each group needs two samples or more")
    if recipe.comparisons != bool(step.comparisons):
        out.append(f"{recipe.id} " + ("needs [[steps.comparisons]]" if recipe.comparisons else "takes no comparisons"))
    for c in step.comparisons:
        if c.case not in step.groups or c.control not in step.groups or c.case == c.control:
            out.append(f"comparison {c.id}: case and control are two of its groups")
    if len({c.id for c in step.comparisons}) != len(step.comparisons):
        out.append("two comparisons have the same id")
    return out or _donors(step, recipe)


def _donors(step: Step, recipe: rr.Recipe) -> list[str]:
    """STW-103: every sample has one donor, and every donor stands once on each side of each comparison."""
    if not step.donors:
        return []
    if recipe.control_pairs is None:
        return [f"{recipe.id} cannot compare a donor with themselves; take the donors away, or use another recipe"]
    out, of = [], {s: d for d, own in step.donors.items() for s in own}
    every, named = {s for members in step.groups.values() for s in members}, [s for own in step.donors.values() for s in own]
    if empty := [d for d, own in step.donors.items() if not own]:
        out.append(f"donors: {', '.join(empty[:5])} has no sample")
    if len(set(named)) != len(named):
        out.append("a sample stands twice among the donors")
    if odd := sorted(set(named) - every):
        out.append(f"donors: {', '.join(odd[:5])} is in no group")
    if odd := sorted(every - set(named)):
        out.append(f"donors: nobody is named for {', '.join(odd[:5])}; name the donor of every sample, or of none")
    if out:
        return out
    for c in step.comparisons:
        case, control = ([of[s] for s in step.groups[g]] for g in (c.case, c.control))
        if twice := sorted({d for side in (case, control) for d in side if side.count(d) > 1}):
            out.append(f"comparison {c.id}: donor {', '.join(twice[:5])} gave two samples to one side; one each, please")
        if alone := sorted(set(case) ^ set(control)):
            out.append(f"comparison {c.id}: donor {', '.join(alone[:5])} is on one side only")
        if len(set(case)) < 3:
            out.append(f"comparison {c.id}: comparing donors with themselves needs three donors or more")
    return out


def _in_one_model(step: Step) -> bool:
    """Can one model hold all groups and all donors? Only when shared donors link every group with every other."""
    of = {s: d for d, own in step.donors.items() for s in own}
    left = [{of[s] for s in members} for members in step.groups.values()]
    linked = left.pop()
    while near := next((g for g in left if g & linked), None):
        linked |= near
        left.remove(near)
    return not left


def _columns(path: Path) -> set[str]:
    """The names above the columns of a table, as the recipes read them; nothing when that is not clear."""
    try:
        with open(path, "rb") as raw:
            packed = raw.read(2) == b"\x1f\x8b"
        with (gzip.open if packed else open)(path, "rt", encoding="utf-8-sig", errors="replace") as f:  # type: ignore[operator]
            for line in itertools.islice(f, 5000):
                if line.strip() and not line.startswith("!"):
                    sep = next((s for s in "\t,;" if s in line), None)
                    return {c.strip('" \r\n') for c in line.split(sep)}
    except (OSError, EOFError):
        pass
    return set()


def _unknown(root: Path, step: Step) -> list[str]:
    if not step.groups or "table" not in step.inputs:
        return []
    there = _columns(root / step.inputs["table"].path)
    gone = [s for members in step.groups.values() for s in members if s not in there]
    return [f"not a sample of its table: {', '.join(gone[:5])}"] if there and gone else []


def _measure(root: Path, steps: dict[str, Step], claim: Any) -> str | None:
    """Why the claim's `measure` names no number of its step; None when it does."""
    step_id, _, name = (claim.measure or "").partition(":")
    if step_id not in steps:
        return "say which number of which step it is, e.g. measure = \"genes:treated.up\""
    step = steps[step_id]
    if step.lists:
        listed, _, wanted = name.partition(".")
        with open(root / step.inputs["gene_sets"].path, encoding="utf-8", errors="replace") as f:
            sets = {line.split("\t", 1)[0] for line in f}
        if listed not in step.lists or wanted not in sets:
            return f"{name} is not LIST.GENE_SET of step {step_id}"
        return None if claim.kind == "direction" else "a gene set goes up or down, so its kind is direction"
    ids = [c.id for c in step.comparisons]
    there = {f"{i}.{way}" for i in [*ids, *("+".join(p) for p in itertools.combinations(ids, 2))] for way in ("up", "down")} if ids else set(rr.load(step.recipe).measures)
    if name not in there:
        return f"{name} is not a number of step {step_id}; there are: {', '.join(sorted(there))}"
    return None if claim.kind == "count" else "this recipe counts, so its kind is count"


# ---------------------------------------------------------------- before the yes
def minutes_for(root: Path, claims: Claims, step: Step, recipe: rr.Recipe) -> int:
    """About how long: the recipe's own measured time, longer for a larger table and more settings of its own."""
    if recipe.lists:
        return recipe.minutes
    path, rows = root / step.inputs["table"].path, 0
    with open(path, "rb") as raw:
        packed = raw.read(2) == b"\x1f\x8b"
    try:
        with (gzip.open(path) if packed else open(path, "rb")) as f:
            while part := f.read(1 << 20):
                rows += part.count(b"\n")
    except (OSError, EOFError):
        raise StudyPaperError(f"{step.inputs['table'].path}: the packed file is damaged") from None
    return max(1, math.ceil(recipe.minutes * max(0.5, rows * sum(map(len, step.groups.values())) / recipe.cells)))


def summary(root: Path, claims: Claims, r: str | None = None) -> tuple[str, list[str]]:
    """What a yes would cover, and what stands against it."""
    recipes = [rr.load(s.recipe) for s in claims.steps]
    in_r = [r is not None and x.id == rx.RECIPE for x in recipes]
    if r and not any(in_r):
        raise StudyPaperError(f"only the recipe {rx.RECIPE} has a check in R, and this plan does not use it")
    against = [w for x, other in zip(recipes, in_r) if not (other and r == "colab") and (w := rr.weak(x))]
    minutes = sum(minutes_for(root, claims, s, x) for s, x in zip(claims.steps, recipes))
    envs = {str(rr.environment(x)): x for x, other in zip(recipes, in_r) if not other}
    if minutes > rr.MOST_MINUTES or sum(x.download_mb for x in envs.values()) > rr.MOST_MB:
        against.append(f"it is over the limits of a study: {rr.MOST_MINUTES // 60} hours and {rr.MOST_MB / 1024:.0f} GB")
    out = [f"{len(claims.runs())} setting{'s' if len(claims.runs()) != 1 else ''} and a control, {'on a Colab machine' if r == 'colab' else 'on this computer'}; about {minutes} minute{'s' if minutes != 1 else ''} on a computer like ours, longer on a slower one. {'' if r == 'colab' else 'Nothing is uploaded and nothing is paid.'}".rstrip()]
    for s, x in zip(claims.steps, recipes):
        data = ", ".join(f"{i.path} ({(root / i.path).stat().st_size / 1e6:,.1f} MB)" for i in s.inputs.values())
        pairs = f"; {len(s.donors)} donors, each compared with themselves" if s.donors else ""
        out.append(f"  {s.id}: {x.title}{pairs} ({x.id} {x.version}{', with DESeq2 in R' if r and x.id == rx.RECIPE else ''}), data: {data}")
    out += [f"  {'packages' if len(envs) == 1 else 'packages for ' + x.id}: {rr.cost(x)}" for x in envs.values()]
    if r == "install":
        out.append(f"  R: {rx.cost()}")
        if rx.environment() is None:
            against.append("there is no package list for this kind of computer; see the other two ways: --r")
        elif not rx.is_ready(rx.environment()) and rx.rosetta_missing():
            against.append("this R is made for Intel; a Mac with an Apple chip needs Rosetta first: softwareupdate --install-rosetta")
    elif r == "here":
        found = rx.here()
        if not found["deseq2"]:
            against.append(rx.missing(found) + ". See the other two ways: --r")
        out.append(f"  R: your own, R {found['r']} with DESeq2 {found['deseq2']}")
    elif r == "colab":
        shared = ", and which samples share a donor (as numbers, not by the donors' names)" if any(s.donors for s in claims.steps) else ""
        out.append(f"  leaves this computer: {', '.join(i.path for s in claims.steps if s.recipe == rx.RECIPE for i in s.inputs.values())}, and the names of the samples and groups{shared}. Units: yours, at most what you sign")
    return "\n".join(out), list(dict.fromkeys(against))


# ---------------------------------------------------------------- the run
def _number_text(x: float | None) -> str:
    """15, never 15.0: a program that wants a whole number refuses that."""
    return str(int(x)) if x is not None and x.is_integer() else repr(x)


def _applies(claims: Claims, step: Step, recipe: rr.Recipe, run: dict[str, str]) -> set[str]:
    """The recipe's settings that this one run uses: a rank test takes no notice of SAM's constant."""
    out: set[str] = set()
    for want in wanted(claims, step, recipe):
        if not want.only or any(k in out and (s := _setting(claims, step, k)) is not None and run[s.id] in v for k, v in want.only.items()):
            out.add(want.id)
    return out


def _used(claims: Claims, step: Step, run: dict[str, str]) -> tuple[tuple[str, str], ...]:
    """What this run gives this step to do: (setting, value). Two runs with the same are one."""
    recipe = rr.load(step.recipe)
    applies = _applies(claims, step, recipe, run)
    return tuple(sorted((s.id, run[s.id]) for w in wanted(claims, step, recipe) if w.id in applies and (s := _setting(claims, step, w.id)) is not None))


def read_by(claims: Claims, claim: Any, run: dict[str, str]) -> tuple[Any, ...]:
    """The settings of this run that can change this claim's number; all of them when no step of the list says so."""
    step = next((s for s in claims.steps if claim.measure and s.id == claim.measure.partition(":")[0]), None)
    try:
        return _used(claims, step, run) if step else tuple(sorted(run.items()))
    except rr.RecipeError:
        return tuple(sorted(run.items()))


def distinct(claims: Claims, run: dict[str, str]) -> tuple[Any, ...]:
    """The whole run, without settings that nothing in it uses."""
    try:
        return tuple((s.id, _used(claims, s, run)) for s in claims.steps) or tuple(sorted(run.items()))
    except rr.RecipeError:
        return tuple(sorted(run.items()))


def not_made(claims: Claims, claim: Any, run: dict[str, str]) -> bool:
    """Was this check left out by design? A gene set is tested on the planned list of genes only."""
    step = next((s for s in claims.steps if claim.measure and s.id == claim.measure.partition(":")[0]), None)
    if step is None or not step.lists:
        return False
    listed = step.lists.get(claim.measure.partition(":")[2].partition(".")[0], "")
    before, main = next((s for s in claims.steps if s.id == listed.partition(":")[0]), None), claims.runs()[0]
    try:
        return before is not None and _used(claims, before, run) != _used(claims, before, main)
    except rr.RecipeError:
        return False


def places(claims: Claims, claim: Any) -> set[Any]:
    """Which groups of samples a check compares: {(data, case, control)}. Nothing when no step says so."""
    step_id, _, name = (claim.measure or "").partition(":")
    step = next((s for s in claims.steps if s.id == step_id), None)
    ids = name.partition(".")[0].split("+")
    if step is not None and step.lists:
        source = step.lists.get(ids[0], "")
        step, ids = next((s for s in claims.steps if s.id == source.partition(":")[0]), None), [source.partition(":")[2].removesuffix(".csv")]
    if step is None or not step.groups:
        return {("said", " ".join(claim.groups.lower().split()))} if claim.groups else set()
    data = tuple(sorted(i.sha256 for i in step.inputs.values()))
    pairs = [(c.case, c.control) for c in step.comparisons if c.id in ids] if step.comparisons else [("case", "control")]
    return {(data, tuple(sorted(step.groups.get(a, []))), tuple(sorted(step.groups.get(b, [])))) for a, b in pairs}


def _projected(claims: Claims, step: Step, recipe: rr.Recipe, run: dict[str, str]) -> dict[str, str]:
    """What the recipe is given. A setting that this run does not use has its planned value, so that nothing is done twice."""
    out, applies, main = {}, _applies(claims, step, recipe, run), claims.runs()[0]
    for want in wanted(claims, step, recipe):
        chosen = (run if want.id in applies else main)[_setting(claims, step, want.id).id]
        out[want.id] = chosen if want.options else _number_text(value(want.is_a, chosen))
    return out


def _last_words(root: Path, cfg: Any, run_id: str) -> str:
    """What the program said last, and where the rest is."""
    rel = f"{(cfg.run.logs if cfg.run else '.steward/runs').rstrip('/')}/{run_id}.log"
    try:
        with open(root / rel, encoding="utf-8", errors="replace") as f:
            said = [line.strip() for line in f if line.strip()][-60:]
    except OSError:
        return f"see run {run_id}"
    line = next((x for x in reversed(said) if re.match(r"(Error|\w*(Error|Exit|Exception)\b)", x)), said[-1] if said else "it said nothing")
    after = said[said.index(line) + 1] if line.endswith(":") and line != said[-1] else ""
    return f"{line} {after}".strip()[:400] + f"  (all of it: {rel})"


def _run_step(root: Path, cfg: Any, study: str, step: Step, recipe: rr.Recipe, minutes: int, job: dict[str, Any], work: Path) -> tuple[dict[str, Any], str]:
    from .fsutil import safe_write
    from .runner import new_run_id

    rel = work.relative_to(root).as_posix()
    safe_write(root, f"{rel}/job.json", json.dumps(job, indent=1).encode())
    out, run_id = work / "out.json", new_run_id()
    out.unlink(missing_ok=True)
    cmd = [sys.executable, "-P", "-m", "steward.cli", "run", "--repo", str(root), "--label", f"study {study}: {step.id}", "--run-id", run_id,
           "--wall", str(min(rr.MOST_MINUTES, max(30, 6 * minutes)) * 60), "--mem", str(2 * recipe.memory_mb), "--estimate-min", str(minutes),
           *[x for i in step.inputs.values() for x in (f"--input={i.path}",)], "--", *rr.command_line(recipe, rr.environment(recipe), work / "job.json", out)]
    done = subprocess.run(cmd, cwd=root)
    if done.returncode:
        raise StudyPaperError(f"step {step.id} did not finish (exit {done.returncode}): {_last_words(root, cfg, run_id)}. Nothing was taken in")
    return rr.read_output(out, len(job["runs"])), run_id


def _write_tables(root: Path, work: Path, tables: dict[str, list[dict[str, Any]]]) -> None:
    import csv
    import io

    from .fsutil import safe_write

    for name, body in tables.items():
        text = io.StringIO()
        if body:
            w = csv.DictWriter(text, list(body[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(body)
        safe_write(root, f"{work.relative_to(root).as_posix()}/{name}", text.getvalue().encode())


IN_R = {"here": "in the person's own R", "install": "in R, installed by Steward", "colab": "in R, on a Colab machine", None: ""}


def _job(root: Path, base: Path, claims: Claims, step: Step, recipe: rr.Recipe, runs: list[dict[str, str]]) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """What a step has to do, each of its own settings once; and for each run of the plan which of them it is."""
    each = [_projected(claims, step, recipe, run) for run in runs]
    own = [json.loads(t) for t in dict.fromkeys(json.dumps(p, sort_keys=True) for p in each)]
    inputs = {k: str(root / i.path) for k, i in step.inputs.items()} | {k: str(base / v.replace(":", "/", 1)) for k, v in step.lists.items()}
    return {"inputs": inputs, "groups": step.groups, "comparisons": [c.model_dump() for c in step.comparisons], "runs": own, "seed": 1, "control_runs": recipe.control_runs,
            **({"donors": step.donors} if step.donors else {})}, each


def _run_r(root: Path, cfg: Any, study: str, step: Step, minutes: int, job: dict[str, Any], work: Path, way: str, now: str) -> tuple[dict[str, Any], str]:
    """The step in R: here, or what a Colab machine brought back. The tables end in the work folder either way."""
    import os
    import shutil

    from .fsutil import safe_write
    from .runner import new_run_id

    if way == "colab":
        from . import study_colab

        back, run_id = study_colab.collect(root, cfg, study, step, job, now)
        work.mkdir(parents=True, exist_ok=True)
        for c in step.comparisons:
            shutil.copyfile(back / f"{c.id}.csv", work / f"{c.id}.csv")
        return rx.read_output(back, job), run_id
    rel, run_id = work.relative_to(root).as_posix(), new_run_id()
    for name in (*rx.ANSWERS, *(f"{c.id}.csv" for c in step.comparisons)):
        (work / name).unlink(missing_ok=True)
    for name, text in rx.files(job, job["inputs"]["table"]).items():
        safe_write(root, f"{rel}/{name}", text.encode())
    command, env = rx.program(way)
    print(f"{step.id}: {len(job['runs'])} setting(s) and up to {job['control_runs']} control runs, in R", flush=True)
    recipe = rr.load(rx.RECIPE)
    done = subprocess.run([sys.executable, "-P", "-m", "steward.cli", "run", "--repo", str(root), "--label", f"study {study}: {step.id} in R", "--run-id", run_id,
                           "--wall", str(min(rr.MOST_MINUTES, max(30, 6 * minutes)) * 60), "--mem", str(2 * recipe.memory_mb), "--estimate-min", str(minutes),
                           *(f"--input={i.path}" for i in step.inputs.values()), "--", *command, str(rx.script()), str(work)], cwd=root,
                          env=env | {k: v for k, v in os.environ.items() if k.startswith(("PYTHONPATH", "STEWARD_"))})
    if done.returncode:
        raise StudyPaperError(f"step {step.id} did not finish in R (exit {done.returncode}): {_last_words(root, cfg, run_id)}. Nothing was taken in")
    return rx.read_output(work, job, exact=way != "here"), run_id


def go(root: Path, cfg: Any, study: str, words: str, r: Any = None) -> str:
    """Everything after the yes: the environments, each step for every setting, the control, and the numbers taken in."""
    from .fsutil import safe_write

    claims, plan = _able(root, cfg, study, r)
    now = plan.plans[0].sha256
    plan.yes.insert(0, Yes(at=_now(), plan=now, words=words))
    safe_write(root, f"{folder(cfg, study)}/plan.json", _dump(plan))
    return keep(root, cfg, study, run_all(root, cfg, study, claims, now, now[:8] + (f"-r-{r}" if r else ""), r), by="steward")


def run_all(root: Path, cfg: Any, study: str, claims: Claims, now: str, place: str, r: Any = None) -> Results:
    """Each step for every setting, and the control. Nothing is recorded in the study here."""
    base, runs = root / ".steward" / "studies" / study / place, claims.runs()
    values: list[dict[str, Any]] = [{} for _ in runs]
    programs, ids, controls, made = [], [], [], []
    recipes = {s.id: rr.load(s.recipe) for s in claims.steps}
    for x in recipes.values():
        if not (r and x.id == rx.RECIPE) and not rr.is_ready(rr.environment(x)):
            print(f"Building the environment of {x.id}: {rr.cost(x)}", flush=True)
            rr.build(x)
    if r == "install" and not rx.is_ready(rx.environment()):
        print(f"Installing R: {rx.cost()}", flush=True)
        rx.build()
    for step in claims.steps:
        recipe, work = recipes[step.id], base / step.id
        job, each = _job(root, base, claims, step, recipe, runs)
        own = job["runs"]
        if r and recipe.id == rx.RECIPE:
            out, run_id = _run_r(root, cfg, study, step, minutes_for(root, claims, step, recipe), job, work, r, now)
        else:
            print(f"{step.id}: {len(own)} setting(s) and up to {recipe.control_runs} control runs", flush=True)
            out, run_id = _run_step(root, cfg, study, step, recipe, minutes_for(root, claims, step, recipe), job, work)
            _write_tables(root, work, out.get("tables", {}))
        # a list comes from the planned setting of an earlier step, so it says nothing about that step's other settings
        above = {v.partition(":")[0] for v in step.lists.values()}
        first = {u: _projected(claims, _step(claims, u), recipes[u], runs[0]) for u in above}
        for i, run in enumerate(runs):
            fits = all(_projected(claims, _step(claims, u), recipes[u], run) == first[u] for u in above)
            got = out["values"][own.index(each[i])]
            for c in claims.claims:
                step_id, _, name = (c.measure or "").partition(":")
                if step_id == step.id and not c.could_not_run:
                    values[i][c.id] = got.get(name) if fits else None
        programs.append(out["program"])
        controls.append(ControlRun(text=(recipe.control_pairs if step.donors else None) or recipe.control, found=out["control"]))
        ids.append(run_id)
        made.append(f"{recipe.id} {recipe.version} ({IN_R[r] + '; ' if r and recipe.id == rx.RECIPE else ''}{'; '.join(out.get('notes', []))})")
    changed = [i.path for s in claims.steps for i in s.inputs.values() if _sha(root, i.path) != i.sha256]
    if changed:
        raise StudyPaperError(f"{', '.join(changed)} changed while it ran. Nothing was taken in")
    return Results.model_validate({"schema": "steward.study_results/0.1", "plan": now, "program": " and ".join(dict.fromkeys(programs)), "source": f"{' and '.join(dict.fromkeys(made))}; runs {', '.join(ids)}",
                                  "runs": [{"settings": r, "values": v} for r, v in zip(runs, values)], "control": controls[0].found,
                                  "r": r, "control_text": controls[0].text, "more_controls": [c.model_dump() for c in controls[1:]]})


# ---------------------------------------------------------------- the samples, for a person
def _titles(path: Path) -> dict[str, str]:
    """What a GEO series matrix says about each sample: its title and its characteristics."""
    lines: dict[str, list[list[str]]] = {}
    try:
        with open(path, "rb") as raw:
            packed = raw.read(2) == b"\x1f\x8b"
        with (gzip.open if packed else open)(path, "rt", encoding="utf-8", errors="replace") as f:  # type: ignore[operator]
            for line in itertools.islice(f, 2000):
                if line.startswith("!Sample_"):
                    key, *cells = line.rstrip("\r\n").split("\t")
                    lines.setdefault(key, []).append([c.strip('" ') for c in cells])
                elif line.strip() and not line.startswith("!"):
                    break
    except (OSError, EOFError):
        return {}
    names = lines.get("!Sample_geo_accession", [[]])[0]
    said = [*lines.get("!Sample_title", [])[:1], *lines.get("!Sample_source_name_ch1", [])[:1], *lines.get("!Sample_characteristics_ch1", [])[:3]]
    return {n: "; ".join(dict.fromkeys(row[i] for row in said if i < len(row) and row[i])) for i, n in enumerate(names)}


def samples_of(claims: Claims) -> str:
    """The fingerprint of who is in which group, and of the data."""
    import hashlib

    return hashlib.sha256(json.dumps([[s.id, s.groups, [c.model_dump() for c in s.comparisons], {k: i.sha256 for k, i in s.inputs.items()}, *([{d: sorted(own) for d, own in s.donors.items()}] if s.donors else [])] for s in claims.steps],
                                     sort_keys=True).encode()).hexdigest()


def samples(root: Path, cfg: Any, study: str, words: str | None) -> str:
    from .fsutil import safe_write
    from .study_paper import Samples

    from .study_paper import check

    claims, wrong, _ = check(root, cfg, study)                         # looking comes before the plan is fixed, too
    if not any(s.groups for s in claims.steps):
        raise StudyPaperError("the plan names no samples")
    if wrong:
        raise StudyPaperError("; ".join(wrong))
    if words is not None:
        claims, plan = ready(root, cfg, study)
        if not words.strip():
            raise StudyPaperError("--confirm needs the words: who looked at the samples, and what they said")
        plan.samples.insert(0, Samples(at=_now(), of=samples_of(claims), words=words))
        safe_write(root, f"{folder(cfg, study)}/plan.json", _dump(plan))
        return "Written down. The page names it."
    out = []
    for step in claims.steps:
        about = {n: t for i in step.inputs.values() for n, t in _titles(root / i.path).items()} if step.groups else {}
        of = {s: d for d, own in step.donors.items() for s in own}
        for group, members in step.groups.items():
            out.append(f"{step.id}, {group}: {len(members)} samples")
            out += [f"  {m}  {f'donor {of[m]}  ' if m in of else ''}{about.get(m, '')}".rstrip() for m in members]
        if step.donors:
            out.append(f"{step.id}: each donor is compared with themselves. Is each sample from the donor named beside it?")
    return "\n".join([*out, "Are these the right samples, and is anybody in both groups? A right label can hide wrong samples.",
                      f"An agent asks the person, and writes down their answer: steward study samples {study} --confirm \"WHO LOOKED, AND THEIR WORDS\""])


def confirmed(claims: Claims, plan: Any) -> Any:
    return next((s for s in plan.samples if s.of == samples_of(claims)), None) if plan else None


def _step(claims: Claims, step_id: str) -> Step:
    return next(s for s in claims.steps if s.id == step_id)


def _able(root: Path, cfg: Any, study: str, with_r: Any = None):
    claims, plan = ready(root, cfg, study)
    if not claims.steps:
        raise StudyPaperError("the plan names no recipe ([[steps]] in claims.toml); run it yourself and use steward study results")
    if any(r.plan == plan.plans[0].sha256 and r.by == "steward" and (r.r == with_r if with_r != "ask" else False) for _, r in load_results(root, cfg, study)):
        raise StudyPaperError(f"this plan was already run{f' in R (--r {with_r})' if with_r else ''}; see steward study page {study}")
    return claims, plan


def second_check(root: Path, cfg: Any, study: str, claims: Claims) -> str | None:
    """Why DESeq2 itself may be worth a look: a count of the Python run does not match. The person decides."""
    from .study_paper import load_plan, rows

    plan = load_plan(root, cfg, study)
    genes = {s.id for s in claims.steps if s.recipe == rx.RECIPE}
    last = [r for _, r in load_results(root, cfg, study) if r.by == "steward" and r.r is None and plan and r.plan == plan.plans[0].sha256]
    off = [r.claim.text for r in rows(claims, last[-1]) if (r.claim.measure or "").partition(":")[0] in genes and r.verdict in ("close", "differs", "only with an unstated setting")] if last else []
    return f"Not the same as in the paper: {', '.join(off[:5])}. If the paper used DESeq2 in R, the same program can be run as a second check: steward study go {study} --r" if off else None


@contextmanager
def _alone(root: Path, study: str) -> Iterator[None]:
    """One run of a study at a time; a second one would do the same work and write the same file."""
    base = root / ".steward" / "studies"
    base.mkdir(parents=True, exist_ok=True)
    with open(base / f".{study}.lock", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise StudyPaperError("this study is running already") from None
        yield


def command(args: Any, root: Path, cfg: Any) -> None:
    r = args.r
    claims, plan = _able(root, cfg, args.id, r)
    if r == "ask":
        summary(root, claims, r)                                        # refuses a plan that has nothing to check in R
        print(rx.ways(getattr(cfg.compute, "colab", None)) + f"\nNothing was started. To go on: steward study go {args.id} --r here, --r install or --r colab. An agent asks the person which.")
        return
    text, against = summary(root, claims, r)
    print(text)
    if against:
        raise StudyPaperError("; ".join(against))
    if args.yes is not None and not args.yes.strip():
        raise StudyPaperError("--yes needs the words: who agreed, and what they said")
    if confirmed(claims, plan) is None:
        print(f"No person has confirmed the samples of each group yet: steward study samples {args.id}")
    if not args.yes:
        print(f"Nothing was downloaded or run. To go on: steward study go {args.id}{f' --r {r}' if r else ''} --yes \"WHO AGREED, AND THEIR WORDS\"\nAn agent asks the person first.")
        return
    with _alone(root, args.id):
        if r == "colab":
            from . import study_colab

            if said := study_colab.prepare(root, cfg, args.id, claims, plan.plans[0].sha256):
                print(said)
                return
        rel = go(root, cfg, args.id, args.yes, r)
    print(f"{rel}: recorded. Next: steward study page {args.id}")
    if r is None and (why := second_check(root, cfg, args.id, claims)):
        print(why)
