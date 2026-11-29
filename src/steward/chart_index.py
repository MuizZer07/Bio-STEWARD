"""The chart index (0.26.0, M02): `steward charts` lists the SVG charts this CLI already draws for a project.

Each entry names the exact `steward` command that prints the chart to standard output (`argv`), whether the project
has the records to draw it (`available`, with a `reason` when not), and the records it is drawn from (`source`,
repository-relative). The index draws nothing and reads only local records; it makes no network call."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

SCHEMA = "steward.charts/0.1"


def _has_research_map() -> bool:
    """Whether this CLI's `research` command has a `map` subcommand (read from the parser, not assumed)."""
    from .cli import build_parser

    for action in build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction) and "research" in action.choices:
            for sub in action.choices["research"]._actions:
                if isinstance(sub, argparse._SubParsersAction):
                    return "map" in sub.choices
    return False


def _existing(root: Path, rels: list[str]) -> list[str]:
    return [rel for rel in dict.fromkeys(r.rstrip("/") for r in rels if r) if (root / rel).exists()]


def _schedule(root: Path, cfg: Any) -> dict[str, Any]:
    from pydantic import ValidationError

    from . import timeline_events as te
    from .cockpit import parse_now

    entry = {"id": "research-schedule", "title": "Research schedule",
             "argv": ["steward", "timeline", "--events", "--format", "svg"]}
    try:
        doc = te.document(root, cfg, parse_now(None), explicit_now=False)
    except (ValidationError, ValueError, OSError):
        return {**entry, "available": False, "reason": "a timeline record could not be read", "source": []}
    # events are newest first; each source path is listed once, at its newest event
    source = [p for p in dict.fromkeys(e.get("path") for e in doc["events"]) if p and p != "."]
    if not doc["events"]:
        return {**entry, "available": False, "reason": "no dated records yet", "source": source}
    return {**entry, "available": True, "reason": None, "source": source}


def _research_map(root: Path, cfg: Any) -> dict[str, Any]:
    from .fsutil import matching_files
    from .models import RunSection

    rels = [cfg.research.dir if cfg.research else "development/research",
            cfg.studies.dir if cfg.studies else "development/studies",
            *matching_files(root, cfg.paths.contracts), (cfg.run or RunSection()).ledger,
            cfg.validation.dir if cfg.validation else "development/validation",
            *(cfg.paper[name].dir for name in sorted(cfg.paper)), *(cfg.talk[name].dir for name in sorted(cfg.talk))]
    entry = {"id": "research-map", "title": "Research map",
             "argv": ["steward", "research", "map", "--format", "svg"], "source": _existing(root, rels)}
    if not _has_research_map():
        return {**entry, "available": False, "reason": "this steward has no `research map` command"}
    return {**entry, "available": True, "reason": None}


def _tokens(root: Path, cfg: Any) -> dict[str, Any]:
    entry = {"id": "tokens-per-task", "title": "Observed tokens by task", "argv": ["steward", "tokens", "report", "--svg"],
             "source": ["steward.toml"]}
    logs = cfg.tokens is not None and any((cfg.tokens.claude, cfg.tokens.codex, cfg.tokens.gemini))
    if not logs:
        return {**entry, "available": False,
                "reason": "no agent logs named in steward.toml [tokens]"}
    return {**entry, "available": True, "reason": None}


def _tokens_trend(root: Path, cfg: Any) -> dict[str, Any]:
    """0.27.0 (A03): observed tokens per sprint, from the same agent logs as tokens per task."""
    entry = {"id": "tokens-trend", "title": "Observed tokens by sprint",
             "argv": ["steward", "tokens", "trend", "--format", "svg"], "source": ["steward.toml"]}
    logs = cfg.tokens is not None and any((cfg.tokens.claude, cfg.tokens.codex, cfg.tokens.gemini))
    if not logs:
        return {**entry, "available": False, "reason": "no agent logs named in steward.toml [tokens]"}
    return {**entry, "available": True, "reason": None}


def _runs(root: Path, cfg: Any) -> list[dict[str, Any]]:
    from .cli_research import run_rows
    from .models import RunSection

    ledger = (cfg.run or RunSection()).ledger
    source = _existing(root, [ledger])
    charts = [("runs-compared", "Runs compared: peak memory", "memory", "peak_rss_mb", "no run records peak memory yet"),
              ("run-duration", "Run duration", "duration", "duration_s", "no runs yet")]
    try:
        rows, why = run_rows(root, cfg), None
    except ValueError as e:
        rows, why = [], str(e)
    out = []
    for cid, title, metric, field, empty in charts:
        drawn = any(isinstance(r.get(field), (int, float)) for r in rows)
        reason = None if drawn else (why or (empty if rows else "no runs yet"))
        out.append({"id": cid, "title": title, "argv": ["steward", "diff", "runs", "--metric", metric, "--svg", "-"],
                    "available": drawn, "reason": reason, "source": source})
    return out


def document(root: Path, cfg: Any) -> dict[str, Any]:
    """The chart index, newest chart first (by the release that first drew it: the token trend in 0.27.0, the
    research map in 0.26.0, the research schedule in 0.24.0, tokens per task in 0.19.0, the run charts in 0.18.0)."""
    return {"schema": SCHEMA, "project": cfg.steward.project,
            "charts": [_tokens_trend(root, cfg), _research_map(root, cfg), _schedule(root, cfg), _tokens(root, cfg),
                       *_runs(root, cfg)]}


def render(doc: dict[str, Any]) -> str:
    charts = doc["charts"]
    ready = sum(c["available"] for c in charts)
    lines = [f"Charts for {doc['project']} ({ready} of {len(charts)} available, newest first)"]
    for c in charts:
        mark = "available" if c["available"] else f"unavailable: {c['reason']}"
        lines.append(f"  {c['id']:<18} {c['title']}  ({mark})")
        lines.append(f"    {' '.join(c['argv'])}")
        if c["source"]:
            more = f" (+{len(c['source']) - 3} more)" if len(c["source"]) > 3 else ""
            lines.append(f"    from: {', '.join(c['source'][:3])}{more}")
    return "\n".join(lines)
