"""The storyteller (1.3, C9; PLAN_v1.3.0_sprints_r3 §3): a living, plain-language STORY.md of a project, kept honest by
its records.

- `steward story` prints the facts the records hold, each with its source, grouped by the story's sections; it never
  prints a fact without a source and never writes the story (the storyteller skill writes it, in a person's words).
- `steward story stamp` writes the story's sources block: every local file the story links, with its SHA-256.
- R-94 (advisory) reports the story as stale when a source changed since it was stamped (INCOMPLETE, never FAIL).
- `steward story check` reports missing sections, a missing signature, a factual line that links no record, and a
  number that its linked records do not contain (the number-crosscheck pattern).
- `steward story page` renders the file as one self-contained HTML page, only when asked; the same file gives the
  same page.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "steward.story/0.1"
DEFAULT_PATH = "development/STORY.md"
SECTIONS = (
    "The problem",
    "What it does",
    "How it works",
    "Inputs and outputs",
    "A worked example",
    "What it does not do",
    "How the claims are tested",
    "Where things stand",
    "Glossary",
)
# sections whose lines state facts about the project: each line links the record it comes from
FACTUAL = ("How it works", "Inputs and outputs", "How the claims are tested", "Where things stand")
AUDIENCES = {
    "newcomer": SECTIONS,
    "paper": ("What it does", "How the claims are tested", "Where things stand"),
    "talk": ("The problem", "What it does", "Where things stand"),
    "report": ("Where things stand",),
}
SOURCES_START = "<!-- steward:story sources"
SOURCES_END = "-->"
_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_NUMBER = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)(%?)(?![\w])")
_SOURCE_LINE = re.compile(r"^(\S+) sha256:([0-9a-f]{64})$")


def story_path(cfg: Any) -> str:
    sec = getattr(cfg, "story", None)
    return getattr(sec, "path", None) or DEFAULT_PATH


def _sha(p: Path) -> str | None:
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError:
        return None


def _inside(root: Path, p: Path) -> bool:
    try:
        p.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------- reading a story file
def sections(text: str) -> dict[str, list[tuple[int, str]]]:
    """`## Heading` -> its lines (1-based number, text); the heading matched by its start, so "What it does (one idea,
    one analogy)" is "What it does"."""
    out: dict[str, list[tuple[int, str]]] = {}
    current = None
    fence = False
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("```"):
            fence = not fence
        if not fence and line.startswith("## "):
            title = line[3:].strip()
            current = next((s for s in sorted(SECTIONS, key=len, reverse=True)
                            if title.lower().startswith(s.lower())), title)  # "What it does not do" before "What it does"
            out.setdefault(current, [])
            continue
        if current is not None:
            out[current].append((n, line))
    return out


def links(root: Path, story: Path, line: str) -> list[Path]:
    """Local files a line links (relative to the story file, as Markdown resolves them), inside the repository."""
    found = []
    for target in _LINK.findall(line):
        if "://" in target or target.startswith(("#", "mailto:")):
            continue
        p = (story.parent / target.split("#", 1)[0]).resolve()
        if _inside(root, p):
            found.append(p)
    return found


def sources(text: str) -> dict[str, str] | None:
    """The stamped sources block (path -> sha256), or None when the story has none."""
    if SOURCES_START not in text:
        return None
    block = text.split(SOURCES_START, 1)[1].split(SOURCES_END, 1)[0]
    return {m[1]: m[2] for line in block.splitlines() if (m := _SOURCE_LINE.match(line.strip()))}


def stamp(root: Path, story: Path) -> tuple[str, list[str]]:
    """The story with its sources block rewritten: every existing local file it links, with its SHA-256."""
    text = story.read_text(encoding="utf-8")
    body = text
    if SOURCES_START in text:
        before, rest = text.split(SOURCES_START, 1)
        body = before + rest.split(SOURCES_END, 1)[1].lstrip("\n")
    linked = sorted({p.relative_to(root.resolve()).as_posix() for line in body.splitlines()
                     for p in links(root, story, line) if p.is_file()})
    block = SOURCES_START + "\n" + "".join(f"{rel} sha256:{_sha(root / rel)}\n" for rel in linked) + SOURCES_END + "\n"
    lines = body.splitlines(keepends=True)
    at = 1 if lines and lines[0].startswith("# ") else 0  # under the title
    return "".join(lines[:at]) + ("\n" if at else "") + block + "".join(lines[at:]), linked


def stale(root: Path, text: str) -> list[dict[str, str]]:
    out = []
    for rel, sha in (sources(text) or {}).items():
        now = _sha(root / rel)
        if now is None:
            out.append({"path": rel, "message": "a source the story was written from is gone"})
        elif now != sha:
            out.append({"path": rel, "message": "changed since the story was written"})
    return out


def check(root: Path, story: Path) -> list[dict[str, Any]]:
    """What `story check` reports; empty when the story is complete, signed, linked and its numbers match."""
    text = story.read_text(encoding="utf-8")
    rel = story.relative_to(root.resolve()).as_posix() if _inside(root, story) else str(story)
    found: list[dict[str, Any]] = []
    secs = sections(text)
    for s in SECTIONS:
        if s not in secs:
            found.append({"code": "missing_section", "path": rel, "message": f"no '## {s}' section"})
    signed = re.search(r"^Signed:(.*)$", text, re.MULTILINE)
    if not signed or "YYYY" in signed[1] or not re.search(r"\d{4}-\d{2}-\d{2}", signed[1]):
        found.append({"code": "unsigned", "path": rel, "message": "no 'Signed:' line (date, author or model ID)"})
    for s in FACTUAL:
        for n, line in secs.get(s, []):
            stripped = line.strip()
            if not stripped.startswith(("- ", "* ")) and not re.match(r"\d+\. ", stripped):
                continue
            targets = links(root, story, line)
            if not targets:
                found.append({"code": "unlinked", "path": rel, "line": n,
                              "message": f"{s}: a factual line links no record"})
                continue
            missing_files = [t for t in targets if not t.is_file()]
            for t in missing_files:
                found.append({"code": "broken_link", "path": rel, "line": n,
                              "message": f"links {t.relative_to(root.resolve()).as_posix()}, which does not exist"})
            texts = [t.read_text(encoding="utf-8", errors="replace") for t in targets if t.is_file()]
            shown = re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", _LINK.sub("", line))  # link targets and list numbers are not claims
            for num, pct in _NUMBER.findall(shown):
                if texts and not any(re.search(rf"(?<![\w.]){re.escape(num)}(?![\w])", t) for t in texts):
                    found.append({"code": "number_not_in_source", "path": rel, "line": n,
                                  "message": f"{num}{pct} is not in the record(s) this line links"})
    return found


# ---------------------------------------------------------------- the facts the records hold
def _fact(section: str, text: str, source: str) -> dict[str, str]:
    return {"section": section, "text": text, "source": source}


def facts(root: Path, cfg: Any) -> list[dict[str, str]]:
    """Facts from the project's records, each with its source; a record that cannot be read gives no fact."""
    from . import session as ss

    out = [_fact("What it does", f"project: {cfg.steward.project} ({cfg.steward.profile} profile)", "steward.toml")]
    try:
        version = ss.project_version(root, cfg)
        if version and re.match(r"v?\d", version):
            out.append(_fact("Where things stand", f"version {version}", "pyproject.toml"))
    except Exception:  # noqa: BLE001 - a fact we cannot source is left out
        pass
    changelog = root / "CHANGELOG.md"
    if changelog.is_file():
        head = next((ln[3:].strip() for ln in changelog.read_text(encoding="utf-8", errors="replace").splitlines()
                     if ln.startswith("## ")), None)
        if head:
            out.append(_fact("Where things stand", f"latest changelog section: {head}", "CHANGELOG.md"))
    out += _runs(root, cfg)
    try:
        open_f = ss.open_findings(root, cfg)
        if open_f and open_f != ["none"]:
            out.append(_fact("Where things stand", f"open findings: {', '.join(open_f)}", "development/findings.toml"))
    except Exception:  # noqa: BLE001
        pass
    try:
        ex = ss.exchange_summary(root, cfg)
        if ex and not ex.startswith("not set up"):
            out.append(_fact("Where things stand", f"exchange: {ex}", "exchange/log.jsonl"))
    except Exception:  # noqa: BLE001
        pass
    out += _decisions(root, cfg)
    out += _tested(root, cfg)
    # never a fact without a source: one whose record is not in the repository is left out
    return [f for f in out if (root / re.sub(r":\d+$", "", f["source"])).exists()]


_DATED = re.compile(r"^## (\d{4}-\d{2}-\d{2})\s*[·—–:-]+\s*(.+)$")


def _decisions(root: Path, cfg: Any) -> list[dict[str, str]]:
    """The five newest dated sections of the decision logs, by their headings."""
    from .integrity import decision_logs

    found = []
    try:
        for rel in decision_logs(root, cfg):
            p = root / rel
            if not p.is_file():
                continue
            for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if m := _DATED.match(line):
                    found.append((m[1], n, rel, m[2].strip()))
    except Exception:  # noqa: BLE001 - a fact we cannot source is left out
        return []
    found.sort(key=lambda f: (f[0], f[1]), reverse=True)
    return [_fact("Where things stand", f"decision {d}: {title}", f"{rel}:{n}") for d, n, rel, title in found[:5]]


def _runs(root: Path, cfg: Any) -> list[dict[str, str]]:
    from .models import RunSection

    rel = (getattr(cfg, "run", None) or RunSection()).ledger
    p = root / rel
    if not p.is_file():
        return []
    started = outcomes = 0
    bad: dict[str, int] = {}
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("kind") == "started":
            started += 1
        elif e.get("kind") == "outcome":
            outcomes += 1
            if e.get("status") != "finished":
                bad[e.get("status", "?")] = bad.get(e.get("status", "?"), 0) + 1
    if not started:
        return []
    tail = "; " + ", ".join(f"{n} {s}" for s, n in sorted(bad.items())) if bad else "; none failed"
    return [_fact("Where things stand", f"{started} recorded run(s) in the flight recorder{tail}", rel)]


def _tested(root: Path, cfg: Any) -> list[dict[str, str]]:
    out = []
    contracts = sorted(root.glob("benchmarks/*.contract.toml"))
    if contracts:
        out.append(_fact("How the claims are tested", f"{len(contracts)} benchmark contract(s)", "benchmarks/"))
    validation = sorted(root.glob("development/validation/*.toml"))
    if validation:
        out.append(_fact("How the claims are tested", f"{len(validation)} validation record(s)",
                         "development/validation/"))
    gates = getattr(cfg, "gates", None) or {}
    if gates:
        out.append(_fact("How the claims are tested", f"named gates: {', '.join(sorted(gates))}", "steward.toml"))
    return out


def document(root: Path, cfg: Any, audience: str = "newcomer") -> dict[str, Any]:
    wanted = AUDIENCES[audience]
    path = story_path(cfg)
    p = root / path
    doc = {"schema": SCHEMA, "project": cfg.steward.project, "for": audience, "sections": list(wanted),
           "facts": [f for f in facts(root, cfg) if f["section"] in wanted],
           "story": {"path": path, "exists": p.is_file(),
                     "stamped": p.is_file() and sources(p.read_text(encoding="utf-8")) is not None,
                     "stale": stale(root, p.read_text(encoding="utf-8")) if p.is_file() else []}}
    return doc


def render(doc: dict[str, Any]) -> str:
    lines = [f"The facts the records hold for {doc['project']}'s story (for a {doc['for']}); each with its source."]
    for s in doc["sections"]:
        rows = [f for f in doc["facts"] if f["section"] == s]
        if rows:
            lines.append(f"## {s}")
            lines += [f"- {f['text']} ({f['source']})" for f in rows]
    missing = [s for s in doc["sections"] if not any(f["section"] == s for f in doc["facts"])]
    if missing:
        lines.append(f"Not in the records (a person writes these): {', '.join(missing)}")
    st = doc["story"]
    if not st["exists"]:
        lines.append(f"No story yet at {st['path']}: the storyteller skill writes it from these facts "
                     f"(template: steward story template)")
    elif not st["stamped"]:
        lines.append(f"{st['path']} records no sources yet: steward story stamp")
    elif st["stale"]:
        lines.append(f"{st['path']} is stale: " + "; ".join(f"{x['path']} {x['message']}" for x in st["stale"]))
    else:
        lines.append(f"{st['path']}: current")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- the page, only on request
def _inline(text: str) -> str:
    t = html.escape(text, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
                  lambda m: f'<a href="{html.escape(m[2])}">{m[1]}</a>', t)


def page(text: str, title: str) -> str:
    """One self-contained HTML page from the story file (no script, no external resource). Deterministic."""
    body, in_list, fence = [], False, False
    if SOURCES_START in text:
        before, rest = text.split(SOURCES_START, 1)
        text = before + rest.split(SOURCES_END, 1)[1]
    for line in text.splitlines():
        if line.startswith("```"):
            body.append("</pre>" if fence else "<pre>")
            fence = not fence
            continue
        if fence:
            body.append(html.escape(line))
            continue
        item = re.match(r"\s*(?:[-*]|\d+\.)\s+(.*)", line)
        if in_list and not item:
            body.append("</ul>")
            in_list = False
        if line.startswith("# "):
            body.append(f"<h1>{_inline(line[2:])}</h1>")
        elif line.startswith("## "):
            body.append(f"<h2>{_inline(line[3:])}</h2>")
        elif line.startswith("### "):
            body.append(f"<h3>{_inline(line[4:])}</h3>")
        elif item:
            if not in_list:
                body.append("<ul>")
                in_list = True
            body.append(f"<li>{_inline(item[1])}</li>")
        elif line.startswith("|") and not re.fullmatch(r"[|\s:-]+", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            body.append("<div class=row>" + "".join(f"<span>{_inline(c)}</span>" for c in cells) + "</div>")
        elif line.strip() and not re.fullmatch(r"[|\s:-]+", line):
            body.append(f"<p>{_inline(line)}</p>")
    if in_list:
        body.append("</ul>")
    style = ("body{font:16px/1.55 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#1d2b24}"
             "h1{font-size:1.9rem}h2{margin-top:2rem;border-bottom:2px solid #2e7d4f;padding-bottom:.2rem}"
             "code{background:#eef4f0;padding:0 .25rem;border-radius:3px}a{color:#2e7d4f}"
             ".row{display:grid;grid-template-columns:repeat(auto-fit,minmax(8rem,1fr));gap:.5rem;"
             "border-bottom:1px solid #dde7e1;padding:.3rem 0}"
             "@media(prefers-color-scheme:dark){body{background:#121a16;color:#e4ede8}code{background:#1f2c25}"
             "a{color:#7fd1a0}}")
    return ("<!DOCTYPE html>\n<html lang=en>\n<head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>{style}</style></head>\n<body>\n"
            + "\n".join(body) + "\n<footer><p><small>Built from the story file by steward story page; edit the file, "
            "not this page.</small></p></footer>\n</body>\n</html>\n")


def template(project: str) -> str:
    from .resources import template as tpl

    return tpl("STORY.md").replace("{project}", project)


# ---------------------------------------------------------------- R-94 (advisory)
def r94(ctx: Any) -> list:
    """The story is current: every record it was stamped from is unchanged. Stale is INCOMPLETE, never FAIL."""
    from .rules import result
    from .status import Status

    cfg = ctx.config
    rel = story_path(cfg) if cfg is not None else DEFAULT_PATH
    p = ctx.root / rel
    if not p.is_file():
        if cfg is not None and getattr(cfg, "story", None) is not None:
            return [result("R-94", rel, Status.INCOMPLETE, "no story yet (steward story template --write)")]
        return [result("R-94", ".", Status.NOT_APPLICABLE, "no story (development/STORY.md or [story] path)")]
    text = (ctx.read(rel) or b"").decode("utf-8", errors="replace")
    srcs = sources(text)
    if srcs is None:
        return [result("R-94", rel, Status.INCOMPLETE,
                       "the story records no sources, so a change cannot be seen (steward story stamp)")]
    for src in srcs:
        if (ctx.root / src).is_file():
            ctx.read(src)  # recorded, so `check --digest-only` sees a change
    gone = stale(ctx.root, text)
    if not gone:
        return [result("R-94", rel, Status.PASS, f"current: its {len(srcs)} source(s) are unchanged")]
    details = [{"code": "R-94.stale", "path": g["path"], "message": g["message"]} for g in gone]
    return [result("R-94", rel, Status.INCOMPLETE,
                   f"stale: {len(gone)} of its {len(srcs)} source(s) changed (update it with the storyteller skill, "
                   "then steward story stamp)", details)]
