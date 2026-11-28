"""Read publication records, artifacts and existing check results for Q05."""

from pathlib import Path

from pydantic import ValidationError

from .engine import evaluate_rules
from .fsutil import escapes_root, inside, matching_files
from .models import PaperSection, PaperSpec, Venue
from .newest import newest_first
from .rules import AREAS, Ctx, _load_toml, _talk_plan
from .status import summarize
from .talk_sources import engine_of


def manifest_paths(root: Path, paper: PaperSection) -> set[str]:
    """Paths considered by the submission manifest, including missing inputs."""
    fixed = (paper.main, paper.resolved_pdf(), paper.spec, paper.venue, paper.values, paper.displays,
             paper.resolved_values_out(), "displays.lock")
    patterns = [*paper.resolved_sources(), "figures/**/*", "tables/**/*"]
    return {paper.rel(path) for path in fixed} | set(matching_files(root, [paper.rel(g) for g in patterns]))


def _file(root: Path, path: str) -> Path | None:
    if not escapes_root(path) and inside(root, path) and (root / path).is_file():
        return root / path
    return None


def _modified(root: Path, path: str) -> int | None:
    file = _file(root, path)
    if file is not None:
        try:
            return file.stat().st_mtime_ns
        except OSError:
            pass
    return None


def _record(ctx: Ctx, path: str, model: type[PaperSpec] | type[Venue]) -> dict | None:
    data, _ = _load_toml(ctx, path)
    if data is not None:
        try:
            return model.model_validate(data).model_dump(mode="json", by_alias=True)
        except ValidationError:
            pass
    return None


def _papers(ctx: Ctx) -> list[dict]:
    cfg = ctx.config
    assert cfg is not None
    root = ctx.root
    rows = []
    papers = newest_first(cfg.paper.items(), lambda item: _modified(root, item[1].rel(item[1].spec)),
                          lambda item: item[0])
    for name, paper in papers:
        check = Ctx(root, config=cfg.model_copy(update={"paper": {name: paper}}))
        results = evaluate_rules(check, list(AREAS["paper"]))
        spec, venue = paper.rel(paper.spec), paper.rel(paper.venue)
        pdf = paper.rel(paper.resolved_pdf())
        built = _file(root, pdf) is not None
        missing = newest_first(
            (path for path in manifest_paths(root, paper) if not (root / path).is_file()), lambda _: None, str,
        )
        rows.append({
            "name": name,
            "spec": {"path": spec, "record": _record(check, spec, PaperSpec)},
            "venue": {"path": venue, "record": _record(check, venue, Venue)},
            "build": {"state": "built" if built else "missing", "pdf": pdf if built else None},
            "readiness": {
                "summary": summarize(results),
                "results": [r.to_json() for r in results],
                "submission_manifest": {"state": "incomplete" if missing else "complete", "not_present": missing},
            },
        })
    return rows


def _talks(ctx: Ctx) -> list[dict]:
    cfg = ctx.config
    assert cfg is not None
    root = ctx.root
    rows = []
    talks = newest_first(cfg.talk.items(), lambda item: _modified(root, item[1].rel(item[1].plan)),
                         lambda item: item[0])
    for name, talk in talks:
        check = Ctx(root, config=cfg.model_copy(update={"talk": {name: talk}}))
        layout = evaluate_rules(check, ["R-28"])
        plan, _ = _talk_plan(check, name, talk)
        engine = engine_of(talk.main)
        pdf = talk.rel(talk.resolved_pdf())
        path = pdf if _file(root, pdf) is not None else None
        main = talk.rel(talk.main)
        if path is None and engine == "pptx" and _file(root, main) is not None:
            path = main
        rows.append({
            "name": name,
            "plan": {"path": talk.rel(talk.plan), "record": plan.model_dump(mode="json", by_alias=True) if plan else None},
            "engine": engine,
            "export": {"state": "available" if path else "missing", "path": path},
            "layout_checks": [r.to_json() for r in layout],
        })
    return rows


def document(root: Path, area: str) -> dict | None:
    ctx = Ctx(root)
    evaluate_rules(ctx, ["R-01"])
    if ctx.config is None:
        return None
    return {"papers": _papers(ctx)} if area == "paper" else {"talks": _talks(ctx)}


def render(doc: dict, area: str) -> str:
    lines = []
    if area == "paper":
        for paper in doc["papers"]:
            readiness = paper["readiness"]
            build = paper["build"]
            venue = paper["venue"]["record"]
            lines.append(f"paper {paper['name']} · {readiness['summary']['worst']} · {build['state']}")
            lines.append(f"  spec {paper['spec']['path']}")
            lines.append(f"  venue {venue['name'] if venue else 'unavailable'} ({paper['venue']['path']})")
            if build["pdf"]:
                lines.append(f"  PDF {build['pdf']}")
            manifest = readiness["submission_manifest"]
            lines.append(f"  submission manifest inputs {manifest['state']}")
            lines.extend(f"    missing {path}" for path in manifest["not_present"])
            lines.extend(_render_results(readiness["results"]))
    else:
        for talk in doc["talks"]:
            lines.append(f"talk {talk['name']} · {talk['engine']}")
            lines.append(f"  plan {talk['plan']['path']}")
            lines.append(f"  export {talk['export']['path'] or 'missing'}")
            lines.extend(_render_results(talk["layout_checks"]))
    return "\n".join(lines) or f"No {area}s configured."


def _render_results(results: list[dict]) -> list[str]:
    return [f"  {r['rule']} {r['status']} · {r['subject']} · {r['reason']}" for r in results]
