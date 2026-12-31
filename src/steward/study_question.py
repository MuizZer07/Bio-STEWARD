"""1.8.0 (STW-100): a study from a question: yes, no, or the data cannot say.

What each answer would mean is in the plan before any result, and the program decides which one it is. "Nothing found" is
no answer by itself: too few samples find nothing as well. It counts as a no only where the same run also found a result
that was known before (`known = true`)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import study_go
from .study_paper import Claims, Plan, Results, Row, StudyPaperError, _show, control_ok, first_sentence, folder, load_results, paired, ready, rows

YES, NO, CANNOT = "Yes", "No", "The data cannot say"
SAID = {"yes": "yes", "no": "no", "nothing": "nothing found", "between": "in between"}


class Check(Row):
    """One check of a question. Its verdict is what this number says alone; the answer needs all of them."""

    def _one(self, v: Any) -> str | None:
        c = self.claim
        if v is None:
            return None
        if c.kind == "direction":
            return "yes" if v == c.direction else "nothing" if v == "none" else "no"
        return "yes" if v >= (c.yes_from or 0) else "nothing" if c.no_up_to is not None and v <= c.no_up_to else "between"

    def _decide(self) -> tuple[str, str]:
        if self.claim.could_not_run or self.main is None:
            return "could not be run", self.claim.could_not_run or "the planned setting gave no value"
        got, total = self._one(self.main), 1 + sum(v is not None for v in self.others)
        self.matching = sum(self._one(v) == got for v in [self.main, *self.others])
        return SAID[got or ""], f"the same in {self.matching} of {total} settings" if total > 1 else ""

    @property
    def printed(self) -> str:
        c = self.claim
        if c.kind == "direction":
            return f"{c.direction}"
        return f"{_show(c.yes_from)} or more" + (f"; nothing: {_show(c.no_up_to)} or fewer" if c.no_up_to is not None else "")


def _covered(claims: Claims, asked: Any) -> bool:
    """Did the plan check a known result in the very groups that this check compares? Another group says nothing about them."""
    known = [c for c in claims.claims if c.known]
    want = study_go.places(claims, asked)
    return bool(want) and want <= {p for c in known for p in study_go.places(claims, c)}


def uncovered(claims: Claims) -> list[str]:
    """What a person should hear before the plan is fixed."""
    if claims.question is None:
        return []
    also = ', and give both the same groups = "…"'
    return [f"{c.text}: no known result is checked in the same groups, so finding nothing there can never be a no. Add one with known = true{'' if study_go.places(claims, c) else also}." for c in claims.claims if not c.known and not _covered(claims, c)]


def each_run(claims: Claims, table: list[Row]) -> list[tuple[str, str] | None]:
    """The answer of each run of the plan alone, the planned one first, and why. None where a check was left out by design (gene
    sets are tested on the planned list of genes only) and the others leave the planned answer open. Any other missing value is a
    check without a result: cannot say."""
    runs = claims.runs()

    def one(k: int) -> tuple[str, str] | None:
        got = [(r.claim, r._one(r.every[k][1])) for r in table]
        if gone := [c for c, v in got if v is None]:
            if not k or not all(study_go.not_made(claims, c, runs[k]) for c in gone):
                return CANNOT, "a check gave no value"
        if missing := [c.text for c, v in got if c.known and v not in ("yes", None)]:
            return CANNOT, f"a known result did not come out, so these data may be blind here: {'; '.join(missing)}"
        asked = {v for c, v in got if not c.known}
        if gone:                                                         # what can be seen may settle it already
            planned, seen = (one(0) or (CANNOT, ""))[0], asked - {None}
            if planned == YES and "no" in seen or planned == NO and "yes" in seen:
                return (NO if planned == YES else YES), ""
            if planned == YES and seen - {"yes"} or planned == NO and "between" in seen:
                return CANNOT, "the checks do not agree"
            return None
        if asked == {"yes"}:
            return YES, ""
        if asked <= {"no", "nothing"}:
            if blind := [c.text for c, v in got if not c.known and v == "nothing" and not _covered(claims, c)]:
                return CANNOT, f"nothing was found, and no known result was checked in the same groups that would show that these data can find something: {'; '.join(blind)}"
            return NO, ""
        return CANNOT, "a number lies between yes and no" if "between" in asked else "the checks do not agree"
    return [one(k) for k in range(min(len(r.every) for r in table))]


def answers(claims: Claims, table: list[Row]) -> list[tuple[str, str] | None]:
    """The same, with runs that differ only in a setting that nothing in them uses counted once."""
    out: dict[Any, tuple[str, str] | None] = {}
    for k, (run, now) in enumerate(zip(claims.runs(), each_run(claims, table))):
        key = study_go.distinct(claims, run)
        if key not in out or out[key] is None:
            out[key] = now
        elif now not in (None, out[key]):
            out[key, k] = now                                            # a program of their own can read more than ours
    return list(out.values())


def answer(claims: Claims, table: list[Row], ok: bool) -> tuple[str, str, int, int]:
    """(the answer, why, in how many settings it is the same, of how many that have one)."""
    each = [a for a in answers(claims, table) if a is not None]
    first, why = each[0]
    same, total = sum(a == first for a, _ in each), len(each)
    if not ok:
        return CANNOT, "the control found too much", same, total
    if first != CANNOT:
        if any(a == (NO if first == YES else YES) for a, _ in each):
            return CANNOT, f"the planned setting says {first.lower()} and another one says the opposite", same, total
        if 2 * same < total:
            return CANNOT, f"the planned setting says {first.lower()}, but only {same} of {total} settings do", same, total
    return first, why, same, total


def headline(claims: Claims, table: list[Row], ok: bool) -> str:
    assert claims.question is not None
    said, why, same, total = answer(claims, table, ok)
    means = {YES: claims.question.yes, NO: claims.question.no, CANNOT: claims.question.cannot_say}[said]
    left = len(answers(claims, table)) - total
    return f"{said}{f' ({why})' if why else ''}: {means}" + (f" The same answer in {same} of {total} settings." if total > 1 and not why else "") + (
        f" {left} more settings have no answer, because a pathway is tested on the planned list of genes only." if left and ok else "")


# ---------------------------------------------------------------- the page
def figure(claims: Claims, table: list[Row], ok: bool, title: str) -> str:
    """A tile for each check and setting, and the answer below: does it hang on one choice?"""
    from .study_page import _esc

    look = {"yes": ("#1d7a4e", "Y"), "no": ("#3b4fa0", "N"), "nothing": ("#8b93a3", "–"), "between": ("#c98a2b", "?"), None: ("#e3e6ec", "")}
    word = {YES: "yes", NO: "no", CANNOT: "between"}
    each = each_run(claims, table)
    lines = [(r.claim.text + (" (known)" if r.claim.known else ""), [r._one(v) for _, v in r.every]) for r in table]
    lines.append(("Answer", [None if a is None else word[a[0]] if ok else "between" for a in each]))
    left, top, high = 330, 74, 30
    wide = min(40.0, 366 / len(each))
    bottom = top + high * len(lines) + 8
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 {bottom + 40}" role="img" aria-label="What each check says in every setting. {_esc(title)}" font-family="Helvetica,Arial,sans-serif" font-size="13">',
           f'<rect width="720" height="{bottom + 40}" fill="#ffffff"/>', f'<text x="24" y="28" font-size="16" font-weight="bold" fill="#1d2330">{_esc(title)}</text>',
           '<text x="24" y="50" fill="#5b6475">One column for each setting. The planned one is first, with a frame</text>']
    for n, (label, values) in enumerate(lines):
        y = top + high * n + (8 if n == len(lines) - 1 else 0)
        short = label if len(label) <= 44 else label[:43] + "…"
        bold = ' font-weight="bold"' if n == len(lines) - 1 else ""
        out.append(f'<text x="24" y="{y + 18}" fill="#1d2330"{bold}>{_esc(short)}</text>')
        for k, v in enumerate(values):
            colour, sign = look[v]
            out.append(f'<rect x="{left + k * wide:.1f}" y="{y}" width="{max(wide - 2, 2):.1f}" height="{high - 5}" fill="{colour}"/>')
            if wide >= 14 and sign:
                out.append(f'<text x="{left + k * wide + (wide - 2) / 2:.1f}" y="{y + 17}" text-anchor="middle" font-size="12" fill="#ffffff">{sign}</text>')
    out.append(f'<rect x="{left - 2}" y="{top - 3}" width="{wide + 2:.1f}" height="{high * len(lines) + 9}" fill="none" stroke="#1d2330" stroke-width="1.5"/>')
    x = 24
    for key, text in (("yes", "yes"), ("no", "no"), ("nothing", "nothing found"), ("between", "cannot say"), (None, "no value")):
        out.append(f'<rect x="{x}" y="{bottom + 14}" width="12" height="12" fill="{look[key][0]}"/><text x="{x + 18}" y="{bottom + 25}" fill="#5b6475">{text}</text>')
        x += 46 + 7 * len(text)
    return "\n".join([*out, "</svg>"]) + "\n"


def blocks(study: str, claims: Claims, plan: Plan | None, results: list[tuple[str, Results]], earlier: int) -> list[tuple[str, Any]]:
    from .study_page import left_out, order, pairs, people, ran, tried, which

    q = claims.question
    assert q is not None
    out: list[tuple[str, Any]] = [("h1", q.text)]
    shown: list[tuple[Results | None, list[Row]]] = [(res, rows(claims, res)) for _, res in results] or [(None, rows(claims, None))]
    for res, _ in shown:
        said = first_sentence(claims, res)
        out.append(("lead", f"With {res.program}: {said}" if res is not None and len(shown) > 1 else said))
    out += [*people(claims, plan), *pairs(claims)]
    out += which(claims, plan)
    for n, (res, table) in enumerate(shown):
        if res is not None:
            out.append(("h2", f"With {res.program}"))
        head = ["Check", "Yes means", "Found", "Over all settings", "Says"]
        out.append(("table", (head, [[r.claim.text + (" (known, must come out)" if r.claim.known else "") + (f" ({r.claim.unit})" if r.claim.unit else ""), r.printed,
                                      _show(r.main) if r.main is not None else "–", r.spread or "–", r.verdict + (f": {r.why}" if r.why else "")] for r in table], [r.verdict for r in table])))
        if res is not None:
            out.append(("figure", (n, figure(claims, table, control_ok(claims, res), f"{study}: {res.program}"))))
            out += ran(claims, res)
    out += [("h2", "What each answer would mean, written before the result"), ("list", [f"Yes: {q.yes}", f"No: {q.no}", f"The data cannot say: {q.cannot_say}"])]
    if any(c.measure for c in claims.claims):
        out += [("p", "Which number each check reads:"), ("list", [f"{c.text}: {c.measure}" for c in claims.claims if c.measure])]
    out.append(("p", "The planned setting decides. A control that finds too much, a known result that does not come out, a setting that says the opposite, or an answer that fewer than half of the settings give: "
                     "then the data cannot say. Finding nothing is a no only where a known result came out in the same run and in the same groups."))
    out.append(("h2", "The data"))
    out.append(("list", [f"{'Taken' if d.taken else 'Not taken'}: {d.id}. {d.why}" for d in q.datasets]) if q.datasets else ("p", "The plan does not say how the data were chosen."))
    if claims.settings:
        out += [("h2", "The choices"), ("list", [f"{s.text}. Planned: {s.main}. Also run: {', '.join(o for o in s.options if o != s.main) or 'nothing else'}{left_out(s)}" for s in claims.settings])]
    out += tried(plan)
    out += [("h2", "How to read this"), *order(claims, plan, earlier)]
    out.append(("p", "The answer holds for these samples and this method. It is one attempt and not a review, and one study is not settled knowledge."))
    return out


# ---------------------------------------------------------------- the draft
def draft(root: Path, cfg: Any, study: str) -> list[str]:
    """A text with the answer. Every number that a run gave is a key of values.toml, which points into a result file (R-10)."""
    from . import values as v
    from .fsutil import safe_write
    from .study_page import _md as m

    claims, plan = ready(root, cfg, study, run=False)
    if claims.question is None:
        raise StudyPaperError("a draft is for a study with a question; the result of a paper study is its page")
    now = plan.plans[0].sha256
    current = [(rel, r) for rel, r in load_results(root, cfg, study) if r.plan == now]
    if not current:
        raise StudyPaperError("no results for this plan yet")
    base = f"{folder(cfg, study)}/draft"
    if (root / base / "draft.md").exists():
        raise StudyPaperError(f"{base}/draft.md exists; never overwritten. For a new one, move the folder {base} away first")
    rel, res = next(((p, r) for p, r in current if r.by == "steward" and r.r is None), current[0])
    table, q = rows(claims, res), claims.question
    said, why, same, total = answer(claims, table, control_ok(claims, res))
    controls = [(res.control_text or (claims.control.text if claims.control else ""), res.control), *((c.text, c.found) for c in res.more_controls)] if res.control else []
    made = {"schema": "steward.study_answer/0.1", "plan": now, "results": rel, "answer": said, "why": m(why), "same": same, "settings": total, "runs": len(res.runs),
            "controls": [{"text": t, "most_found": max(found, default=0)} for t, found in controls], "checks": [{"id": r.claim.id, "says": r.verdict, "same": r.matching, "of": 1 + len(r.others)} for r in table]}
    source, at = f"{folder(cfg, study)}/answer.json", next(k for k, r in enumerate(res.runs) if r.settings == claims.runs()[0])
    keys: dict[str, tuple[str, str]] = {"same": (source, "/same"), "settings": (source, "/settings"), "runs": (source, "/runs"), "answer": (source, "/answer")}
    if why:
        keys["why"] = (source, "/why")
    if controls:
        keys["control_most"] = (f"{folder(cfg, study)}/claims.toml", "/control/most")
        keys |= {f"control_{n + 1}": (source, f"/controls/{n}/most_found") for n in range(len(controls))}
    lines = []
    for n, r in enumerate(table):
        c, number = r.claim, claims.claims.index(r.claim)
        if r.main is None:
            lines.append(f"- {m(c.text)}: could not be run ({m(r.why)}).")
            continue
        key = f"check_{n + 1}"
        keys[key] = (rel, f"/runs/{at}/values/{c.id}")
        marks = f"yes would be {c.direction}"
        if c.kind != "direction":
            keys[f"{key}_yes"] = (f"{folder(cfg, study)}/claims.toml", f"/claims/{number}/yes_from")
            marks = f"yes from {{{{< var {key}_yes >}}}}"
            if c.no_up_to is not None:
                keys[f"{key}_no"] = (f"{folder(cfg, study)}/claims.toml", f"/claims/{number}/no_up_to")
                marks += f", nothing up to {{{{< var {key}_no >}}}}"
        lines.append(f"- {m(c.text)}{' (known before, had to come out)' if c.known else ''}: {{{{< var {key} >}}}}{f' {m(c.unit)}' if c.unit else ''}; {marks}.")
    toml = ["# Every number of the draft comes from a file. After a change: steward paper values --write", 'schema = "steward.values/0.1"']
    toml += [f"\n[values.{k}]\nsource = {json.dumps(s)}\npointer = {json.dumps(p)}" for k, (s, p) in keys.items()]
    means = {YES: q.yes, NO: q.no, CANNOT: q.cannot_say}[said]
    taken, left = [d for d in q.datasets if d.taken], [d for d in q.datasets if not d.taken]
    seen, earlier = study_go.confirmed(claims, plan), plan.plans[1:]
    order = "Before any result, the plan said" if not earlier else f"This is plan {len(plan.plans)}, fixed after {len(earlier)} earlier one{'s' if len(earlier) != 1 else ''} ({m(plan.plans[0].reason or '')}); the page of the study lists them. It said"
    body = [f"# {m(q.text)}", f"**{{{{< var answer >}}}}{' ({{< var why >}})' if why else ''}.** {m(means)}", "## What was asked",
            f"{order} what each answer would mean. Yes: {m(q.yes)} No: {m(q.no)} The data cannot say: {m(q.cannot_say)}", "## Data",
            *[f"- {m(d.id)}: {m(d.why)}" for d in taken], *([f"Not taken: {'; '.join(f'{m(d.id)} ({m(d.why)})' for d in left)}."] if left else []),
            *(["A person looked at the samples of each group." if seen else "No person has confirmed yet that the right samples are in each group."] if any(s.groups for s in claims.steps) else []),
            "## Method", f"Program: {m(res.program)}. {'; '.join(f'{m(s.text)}: {m(s.main)}' for s in claims.settings)}. All {{{{< var runs >}}}} combinations of the settings were run.", *[m(x) for x in paired(claims)],
            *[f"Control: {m(t)}. It found at most {{{{< var control_{n + 1} >}}}}; the plan allows a median of up to {{{{< var control_most >}}}}." for n, (t, _) in enumerate(controls)],
            "## Result", *lines, "{{< var same >}} of {{< var settings >}} settings give the same answer." + (" The others have none: a pathway is tested on the planned list of genes only." if total < len(res.runs) else ""), "## Limits",
            "Write here what these data cannot show: who the samples are, how many, and what else could give the same result.",
            {YES: "One study that says yes is a start. Say which other data could still contradict it.", NO: "A no is a result. Say how large a change these data would have shown.",
             CANNOT: "That the data cannot say is a result too. Say what would be needed: more samples, other cells, another design."}[said]]
    text = "\n\n".join(re.sub(r"^- ", "- ", b) for b in body).replace(".\n\n- ", ".\n- ") + "\n"
    safe_write(root, source, (json.dumps(made, indent=1, ensure_ascii=False) + "\n").encode())
    registry = "\n".join(toml) + "\n"
    import tomllib

    done = v.compute(root, v.ValuesFile.model_validate(tomllib.loads(registry)))
    if done.errors:
        raise StudyPaperError("; ".join(f"{k}: {m}" for k, (_, m) in done.errors.items()))
    safe_write(root, f"{base}/values.toml", registry.encode())
    safe_write(root, f"{base}/_variables.yml", v.emit(done.text, "quarto").encode())
    safe_write(root, f"{base}/draft.md", text.encode(), exclusive=True)
    return [f"{base}/draft.md", f"{base}/values.toml", f"{base}/_variables.yml", source]


# ---------------------------------------------------------------- the start
TEMPLATE = '''schema = "steward.study_claims/0.1"
# Fill this in before any result, then: steward study claims {id}
# An agent may propose; a person decides the question, the marks and the samples.

[question]
text = {text}
yes = "?"                  # what it would mean, in one sentence
no = "?"
cannot_say = "?"           # and what would then be needed

# Every dataset that was looked at, also the ones not taken.
# [[question.datasets]]
# id = "GSE000000"
# taken = true
# why = "Raw counts, four donors, the cells the question is about"

# An analysis that must find about nothing. `most`: how high the median of its counts may be.
# [control]
# text = "The same test with half of each group on either side"
# most = 5

# Every choice of the method: `main` decides, the others are run too.
# [[settings]]
# id = "genes-model"
# text = "One model of all samples, or one for each comparison"
# main = "one"
# options = ["one", "two"]

# What the program looks at. For a count: yes_from, and no_up_to for "nothing".
# [[claims]]
# id = "inflammation-down"
# text = "Genes of the TNF pathway go down"
# kind = "direction"       # count | measure | direction
# direction = "down"
# measure = "sets:drug.TNF_PATHWAY"
#
# A result that is known already. If it does not come out, these data are blind here and the answer is "cannot say".
# Without one in the same groups, finding nothing can never be a no: two kinds of cells need two.
# [[claims]]
# id = "drug-works"
# text = "The drug changes genes at all"
# kind = "count"
# unit = "genes"
# yes_from = 100
# no_up_to = 10
# measure = "genes:drug.up"
# known = true

# The recipes (steward recipes list, steward recipes show rnaseq-counts):
# [[steps]]
# id = "genes"
# recipe = "rnaseq-counts"
# inputs.table = {{ path = "data/counts.txt.gz", sha256 = "?" }}
# groups.drug = ["sample1", "sample2"]
# groups.vehicle = ["sample3", "sample4"]
# donors.D1 = ["sample1", "sample3"]   # only when the same donor gave a sample to both sides; then for every sample
# comparisons = [{{ id = "drug", case = "drug", control = "vehicle" }}]
'''


def start(root: Path, cfg: Any, study: str, question: str) -> list[str]:
    from .fsutil import safe_write
    from .study_paper import _record

    text, rel = " ".join(question.split()), f"{folder(cfg, study)}/claims.toml"
    if not text:
        raise StudyPaperError("the question is empty")
    if (root / rel).exists():
        raise StudyPaperError(f"{rel} exists; never overwritten")
    made = _record(root, cfg, study, text, "question")
    safe_write(root, rel, TEMPLATE.format(id=study, text=json.dumps(text, ensure_ascii=False)).encode("utf-8"), exclusive=True)
    return [*made, rel]
