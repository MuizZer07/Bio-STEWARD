"""1.8.0 (STW-096): the result page of a study made from a paper: Markdown with its figure, and one HTML file to share."""

from __future__ import annotations

import hashlib
import html
import re
from pathlib import Path
from typing import Any

from . import identity as who
from .study_paper import (CLOSE, FEW_MATCH, MATCH, Claims, Plan, Results, Row, StudyPaperError, _show, check, control_ok, first_sentence, folder,
                          load_plan, load_results, number, rows, together)

COLOUR = {"matches": "#1d7a4e", "close": "#0b6f72", "only with an unstated setting": "#a6550f", "differs": "#b3372f",
          "not comparable": "#5b6475", "could not be run": "#5b6475",
          "yes": "#1d7a4e", "no": "#3b4fa0", "nothing found": "#5b6475", "in between": "#5b6475"}
NEVER = "A number that does not come back is not a sign that the paper is wrong. The page shows what its text and data were enough for."


def _md(text: Any) -> str:
    """Text from a paper or an agent, with nothing in it that Markdown or HTML would act on."""
    return re.sub(r"([\\`*_\[\]|~#])", r"\\\1", html.escape(" ".join(_clean(text).split()), quote=False))


def _clean(text: Any) -> str:
    """Without characters that no XML file may hold."""
    return re.sub("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]", "", str(text))


def _esc(text: Any) -> str:
    return html.escape(_clean(text))


def figure(table: list[Row], title: str) -> str | None:
    """Every setting's number divided by the paper's, one line for each claim. None when there is nothing to draw."""
    drawn = [r for r in table if r.claim.kind != "direction" and r.main is not None and r.claim.number and number(r.claim.number)]
    if not drawn:
        return None
    left, right, top, step = 330, 690, 92, 34

    def ratio(r: Row, v: Any) -> float:
        return float(v) / (number(r.claim.number or "") or 1.0)
    far = max([1.5, *(ratio(r, v) for r in drawn for v in [r.main, *r.others] if v is not None)])
    far = min(far * 1.05, 4.0)

    def x(q: float) -> float:
        return left + (right - left) * min(max(q, 0.0), far) / far

    def dot(q: float, y: float, size: int, look: str) -> str:
        """A dot, or a triangle at the edge that points to where the value lies."""
        if 0 <= q <= far:
            return f'<circle cx="{x(q):.1f}" cy="{y:.1f}" r="{size}" {look}/>'
        way = 1 if q > far else -1
        return f'<path d="M{x(q) + way * (size + 4):.1f} {y:.1f}l{-way * (size + 4)} {-size}v{2 * size}z" {look}/>'
    bottom = top + step * len(drawn)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 {bottom + 52}" role="img" aria-label="Each result found, divided by the number in the paper, for every setting. {_esc(title)}" '
           'font-family="Helvetica,Arial,sans-serif" font-size="13">',
           f'<rect width="720" height="{bottom + 52}" fill="#ffffff"/>',
           f'<text x="24" y="28" font-size="16" font-weight="bold" fill="#1d2330">{_esc(title)}</text>',
           '<text x="24" y="48" fill="#5b6475">Large: the planned setting. Small: the other settings. Green field: counts as a match. Triangle: off the scale</text>',
           f'<line x1="{x(1):.1f}" y1="{top - 14}" x2="{x(1):.1f}" y2="{bottom}" stroke="#1d7a4e" stroke-width="2"/>',
           f'<text x="{x(1):.1f}" y="{top - 20}" text-anchor="middle" fill="#1d7a4e">as in the paper</text>']
    band = 4  # under the line and the dots
    for n, r in enumerate(drawn):
        y = top + step * n + step / 2 - 6
        label = r.claim.text if len(r.claim.text) <= 30 else r.claim.text[:29] + "…"
        printed = number(r.claim.number or "") or 1.0
        slack = max(MATCH, FEW_MATCH / abs(printed)) if r.claim.kind == "count" else MATCH  # what counts as a match, for this number
        out.insert(band, f'<rect x="{x(1 - slack):.1f}" y="{y - 13:.1f}" width="{x(1 + slack) - x(1 - slack):.1f}" height="26" fill="#d5eadd"/>')
        out.append(f'<text x="24" y="{y + 4:.1f}" fill="#1d2330">{_esc(label)}</text>')
        out.append(f'<text x="{left - 14}" y="{y + 4:.1f}" text-anchor="end" fill="#5b6475">{_esc(r.printed)} → {_show(r.main)}</text>')
        out += [dot(ratio(r, v), y, 4, 'fill="#5b6475" fill-opacity="0.45"') for v in r.others if v is not None]
        out.append(dot(ratio(r, r.main), y, 7, f'fill="{COLOUR[r.verdict]}"'))
    out.append(f'<path d="M{left} {bottom}H{right}" stroke="#5b6475"/>')
    ticks = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0]
    out += [f'<text x="{x(t):.1f}" y="{bottom + 18}" text-anchor="middle" fill="#5b6475">{t:g}</text>' for t in ticks if t <= far]
    out.append(f'<text x="{(left + right) / 2}" y="{bottom + 40}" text-anchor="middle" fill="#1d2330">found, divided by the number in the paper</text></svg>')
    return "\n".join(out) + "\n"


def ran(claims: Claims, res: Results) -> list[tuple[str, Any]]:
    """The control, and who ran it."""
    out: list[tuple[str, Any]] = []
    if claims.control:
        each = [(res.control_text or claims.control.text, res.control), *((c.text, c.found) for c in res.more_controls)]
        said = " ".join(dict.fromkeys(f"Control: {t}. It found {', '.join(map(str, sorted(found)))}." for t, found in each))
        out.append(("p", f"{said} The median may be {claims.control.most}. " + ("Passed." if control_ok(claims, res) else "NOT PASSED: the numbers above decide nothing.")))
    return [*out, ("p", f"Run by Steward with its recipe {res.source}." if res.by == "steward" else f"Taken in from a file, not run by Steward: {res.source}.")]


def tried(plan: Plan | None) -> list[tuple[str, Any]]:
    """Other settings that somebody asked for after the result."""
    out: list[tuple[str, Any]] = []
    for mine, head, said in ((True, "Tried after the result", "Somebody asked for these settings when the result was known. They show what depends on what, and change no verdict above."),
                             (False, "Tried before this plan was fixed", "Somebody had seen these results of an earlier plan when this plan was fixed. So this plan did not come before every result.")):
        if these := [w for w in plan.what_if if (w.plan == plan.plans[0].sha256) is mine] if plan else []:
            out += [("h2", head), ("p", said), ("list", [f"{', '.join(f'{k} = {v}' for k, v in w.settings.items())}: {w.said} {' '.join(w.changes) or 'No verdict changes.'}" for w in these])]
    return out


def left_out(s: Any) -> str:
    return f". Not every option of the recipe was run: {s.left_out}" if s.left_out else ""


def people(claims: Claims, plan: Plan | None) -> list[tuple[str, Any]]:
    from .study_go import confirmed

    if not any(s.groups for s in claims.steps):
        return []
    seen = confirmed(claims, plan)
    return [("p", f"The samples of each group were looked at by a person. Written down on {seen.at}, not signed: “{seen.words}”" if seen else
             "No person has confirmed yet that the right samples are in each group. A wrong sample can change everything on this page.")]


def pairs(claims: Claims) -> list[tuple[str, Any]]:
    from .study_paper import paired

    return [("p", f"The plan names the donor of each sample. {said}") for said in paired(claims)]


def which(claims: Claims, plan: Plan | None) -> list[tuple[str, Any]]:
    """STW-099: what the lookup said about the data when the plan was fixed. No verdict depends on it."""
    from .study_paper import identity_said, identity_unknown

    if plan is None:
        return []
    seen = plan.plans[0].identity
    unknown = plan.plans[0].unknown or identity_unknown(claims, seen)
    if not seen and not unknown:
        return []
    out: list[tuple[str, Any]] = [("h2", "Which tumour is it?" if unknown or any(r.study for r in seen) else "What the table of tumours says"),
                                  ("list", [*identity_said(claims, seen), *unknown])]
    if claims.identity and claims.identity.why and who.different(seen):
        out.append(("p", f"The data hold different tumours. Why they stand in one study: {claims.identity.why}"))
    if seen:
        out.append(("p", f"Looked up in the table of {seen[0].tool} {seen[0].version} (sha256 {seen[0].table_sha256[:16]}…) when the plan was fixed. It changes no verdict. {who.OWNER}"))
    return out


def order(claims: Claims, plan: Plan | None, earlier: int) -> list[tuple[str, Any]]:
    """What came first, who agreed, and which plans there were."""
    if plan is None:
        return [("p", "No plan was fixed: nothing was run.")]
    out: list[tuple[str, Any]] = []
    now = plan.plans[0]
    commits = [k.plan_commit for k in plan.results if k.plan == now.sha256]
    out.append(("p", f"The plan was fixed on {now.at} (sha256 {now.sha256[:16]}…). "
                     + (f"It was already in commit {commits[-1]} when the first results were taken in." if commits and commits[-1] else
                        "It was not in a commit when the results were taken in, so only the times in this folder say that it came first." if commits else "")
                     + (f" {earlier} result file{'s' if earlier != 1 else ''} of earlier plans stay{'s' if earlier == 1 else ''} in the study's folder." if earlier else "")
                     + ("" if now.quotes_checked else " The sentences were not looked up in the paper's text.")))
    if agreed := next((y for y in plan.yes if y.plan == now.sha256), None):
        out.append(("p", f"A yes to the run was written down on {agreed.at}, not signed: “{agreed.words}”"))
    if len(plan.plans) > 1:
        before = [f"{p.at}: {p.reason or 'the first plan'}" + "".join(f" Its results ({k.file.rsplit('/', 1)[-1]}): {k.said}" for k in plan.results if k.plan == p.sha256 and p is not now)
                  for p in plan.plans]
        out.append(("p", f"There were {len(plan.plans)} plans. Each is here with its reason and what it gave, newest first:"))
        out.append(("list", before))
    return out


def blocks(study: str, claims: Claims, plan: Plan | None, results: list[tuple[str, Results]], earlier: int = 0, checked: bool = True) -> list[tuple[str, Any]]:
    """The page as (kind, content), so that both files say the same."""
    if claims.paper is None:
        from .study_question import blocks as answered

        return answered(study, claims, plan, results, earlier)
    out: list[tuple[str, Any]] = [("h1", claims.paper.title)]
    tables = [(res, rows(claims, res)) for _, res in results] or [(None, rows(claims, None))]
    for res, table in tables:
        said = first_sentence(claims, res)
        out.append(("lead", f"With {res.program}: {said[0].lower()}{said[1:]}" if res is not None and len(tables) > 1 else said))
    if claims.paper.doi:
        out.append(("doi", claims.paper.doi))
    if claims.paper.conclusion:
        out.append(("p", f"The paper's conclusion, in the words of the person or agent who read it: {claims.paper.conclusion}"))
    for n, (res, table) in enumerate(tables):
        if res is not None:
            out.append(("h2", f"With {res.program}"))
        head = ["Result in the paper", "Printed", "Found", "Over all settings", "Verdict"]
        out.append(("table", (head, [[r.claim.text + (f" ({r.claim.unit})" if r.claim.unit else ""), r.printed, _show(r.main) if r.main is not None else "–", r.spread or "–",
                                      r.verdict + (f": {r.why}" if r.why else "")] for r in table], [r.verdict for r in table])))
        if res is not None:
            if joint := together(table):
                out.append(("p", joint))
            if res.found:
                out.append(("p", f"The conclusion, against these results: {res.found}"))
            if svg := figure(table, f"{study}: {res.program}"):
                out.append(("figure", (n, svg)))
                if absent := [r.claim.text for r in table if r.claim.kind != "direction" and r.main is not None and not number(r.claim.number or "")]:
                    out.append(("p", f"Not in the figure, because the paper prints 0: {'; '.join(absent)}."))
            out += ran(claims, res)
    out += [*people(claims, plan), *pairs(claims)]
    out += which(claims, plan)
    out += tried(plan)
    open_ = [s for s in claims.settings if not s.stated]
    out.append(("h2", "What was not found in the paper's text"))
    out.append(("list", [f"{s.text}. Planned: {s.main}. Also run: {', '.join(o for o in s.options if o != s.main) or 'nothing else'}{left_out(s)}" for s in open_])
               if open_ else ("p", "Every setting of the list is stated in the paper." if claims.settings else "No settings are listed."))
    if open_:
        out.append(("p", "They may stand in a supplement that was not read, or be known to the authors."))
    if stated := [s for s in claims.settings if s.stated]:
        out.append(("h2", "What the paper states"))
        out.append(("quotes", [(f"{s.text}: {s.main}", s.quote, "") for s in stated]))
    out.append(("h2", "Where each result stands in the paper"))
    out.append(("quotes", [(c.text, c.quote, c.where) for c in claims.claims]))
    out.append(("h2", "How to read this"))
    out += order(claims, plan, earlier)
    if not checked:
        out.append(("p", "The paper's text was not on this computer when this page was written, so the sentences were not looked up again."))
    out.append(("p", f"Matches: within {MATCH:.0%} of the paper in the planned setting. Close: within {CLOSE:.0%}. For small counts a difference of 2 still matches and one of 4 is close. "
                     "All settings are shown and none is recommended. " + NEVER))
    out.append(("p", "The list of results was read from the paper by an agent or a person and can hold a misunderstanding. A page is a record of one attempt, not a review."))
    return out


def markdown(items: list[tuple[str, Any]], figures: dict[int, str]) -> str:
    out = []
    for kind, c in items:
        if kind in ("h1", "h2"):
            out.append(f"{'#' if kind == 'h1' else '##'} {_md(c)}")
        elif kind == "lead":
            out.append(f"**{_md(c)}**")
        elif kind == "doi":
            out.append(f"Paper: {_md(c)}")
        elif kind == "table":
            head, body, _ = c
            out.append("\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(_md(x) for x in row) + " |" for row in body)]))
        elif kind == "figure":
            label = re.search('aria-label="([^"]*)"', c[1])
            out.append(f"![{_md(label[1] if label else '')}]({figures[c[0]]})")
        elif kind == "list":
            out.append("\n".join(f"- {_md(x)}" for x in c))
        elif kind == "quotes":
            out.append("\n".join(f"- {_md(t)}: “{_md(q)}”{f' ({_md(w)})' if w else ''}" for t, q, w in c))
        else:
            out.append(_md(c))
    return "\n\n".join(out) + "\n"


STYLE = """body{font:16px/1.55 system-ui,sans-serif;max-width:52rem;margin:2rem auto;padding:0 1rem;color:#1d2330;background:#fff}
h1{font-size:1.6rem;line-height:1.25}h2{font-size:1.15rem;margin-top:2rem}.lead{font-size:1.15rem;font-weight:600}
.wide{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.45rem .6rem;border-bottom:1px solid #d9dee7;vertical-align:top}
svg{width:100%;height:auto}blockquote{margin:.3rem 0 1rem;padding-left:.8rem;border-left:3px solid #d9dee7;color:#454e5f}"""


def page_html(items: list[tuple[str, Any]]) -> str:
    e = _esc
    out = []
    title = next(c for k, c in items if k == "h1")
    for kind, c in items:
        if kind in ("h1", "h2"):
            out.append(f"<{kind}>{e(c)}</{kind}>")
        elif kind == "lead":
            out.append(f'<p class="lead">{e(c)}</p>')
        elif kind == "doi":
            bare = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", c, flags=re.I)
            out.append(f'<p>Paper: <a href="https://doi.org/{e(bare)}">{e(bare)}</a></p>' if re.fullmatch(r"10\.\d{4,9}/\S+", bare) else f"<p>Paper: {e(c)}</p>")
        elif kind == "table":
            head, body, verdicts = c
            cells = "".join("<tr>" + "".join(f"<td>{e(x)}</td>" for x in row[:-1]) + f'<td style="color:{COLOUR[v]};font-weight:600">{e(row[-1])}</td></tr>'
                            for row, v in zip(body, verdicts))
            out.append(f'<div class="wide"><table><thead><tr>{"".join(f"<th>{e(h)}</th>" for h in head)}</tr></thead><tbody>{cells}</tbody></table></div>')
        elif kind == "figure":
            out.append(c[1])
        elif kind == "list":
            out.append("<ul>" + "".join(f"<li>{e(x)}</li>" for x in c) + "</ul>")
        elif kind == "quotes":
            out.append("".join(f"<p>{e(t)}{', ' + e(w) if w else ''}</p><blockquote>{e(q)}</blockquote>" for t, q, w in c))
        else:
            out.append(f"<p>{e(c)}</p>")
    return (f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{e(title)}</title><style>{STYLE}</style></head><body>\n" + "\n".join(out) + "\n</body></html>\n")


def write(root: Path, cfg: Any, study: str) -> list[str]:
    """Write the page. Refused when the results do not belong to the plan as it stands, or when something that can run was not run."""
    from .fsutil import safe_write

    plan, results = load_plan(root, cfg, study), load_results(root, cfg, study)
    claims, problems, checked = check(root, cfg, study, run=not results)
    if problems:
        raise StudyPaperError("the claims are not ready: " + "; ".join(problems))
    kept = {k.file: k.sha256 for k in plan.results} if plan else {}
    for rel, r in results:
        if kept.get(rel) != hashlib.sha256((root / rel).read_bytes()).hexdigest():
            raise StudyPaperError(f"{rel} is not the file that was taken in with steward study results")
    if gone := sorted(set(kept) - {rel for rel, _ in results}):
        raise StudyPaperError(f"results that were taken in are gone: {', '.join(gone)}")
    if plan is None and results or plan is not None and not plan.plans[0].fits(claims):
        raise StudyPaperError("the claims are not the ones that were fixed before the results; put them back, or fix a new plan with a reason and run it")
    current = [(rel, r) for rel, r in results if plan is not None and r.plan == plan.plans[0].sha256]
    if not current and not all(c.could_not_run for c in claims.claims):
        raise StudyPaperError("no results for this plan yet; a claim that cannot be run says why in could_not_run")
    items = blocks(study, claims, plan, current, len(results) - len(current), checked)
    base, figures, out = folder(cfg, study), {}, []
    for kind, c in items:
        if kind == "figure":
            figures[c[0]] = f"page-{c[0] + 1}.svg"
            safe_write(root, f"{base}/{figures[c[0]]}", c[1].encode())
            out.append(f"{base}/{figures[c[0]]}")
    safe_write(root, f"{base}/page.md", markdown(items, figures).encode())
    safe_write(root, f"{base}/page.html", page_html(items).encode())
    return [f"{base}/page.md", f"{base}/page.html", *out]
